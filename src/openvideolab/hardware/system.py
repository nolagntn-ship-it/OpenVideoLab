"""Operating system, Python, CPU, memory and storage probes (standard library only).

``psutil`` is used opportunistically when it is already installed; it is not a
dependency. Linux is the primary target (Kaggle); Windows and macOS are
supported on a best-effort basis for local development.
"""

from __future__ import annotations

import ctypes
import importlib.metadata
import os
import platform
import re
import shutil
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

from openvideolab.hardware.commands import CommandRunner, failure_kind, run_command
from openvideolab.hardware.profile import (
    CpuInfo,
    MemoryInfo,
    ProbeFailure,
    PythonInfo,
    StorageInfo,
    SystemInfo,
)
from openvideolab.hardware.sanitize import sanitize_text

#: Distributions whose installed version is reported (read from package
#: metadata; nothing is imported).
REPORTED_PACKAGES: tuple[str, ...] = (
    "torch",
    "torchvision",
    "torchaudio",
    "xformers",
    "triton",
    "numpy",
    "safetensors",
    "accelerate",
    "diffusers",
    "transformers",
    "psutil",
    "openvideolab",
)

# cgroup v1 reports "no limit" as a very large number (close to 2**63).
_CGROUP_UNLIMITED_THRESHOLD = 1 << 60
_PROBE_TIMEOUT_S = 10.0


# --- Pure parsers (unit-tested with fixtures) ---------------------------------


def parse_meminfo(text: str) -> dict[str, int]:
    """Parse /proc/meminfo into bytes (``kB`` values are converted)."""
    values: dict[str, int] = {}
    for line in text.splitlines():
        match = re.match(r"^(\w+):\s+(\d+)(?:\s+kB)?\s*$", line)
        if match:
            values[match.group(1)] = int(match.group(2)) * 1024
    return values


def parse_cgroup_memory_limit(text: str) -> int | None:
    """Parse cgroup v2 ``memory.max`` or v1 ``memory.limit_in_bytes``."""
    value = text.strip()
    if not value or value == "max":
        return None
    try:
        limit = int(value)
    except ValueError:
        return None
    return None if limit >= _CGROUP_UNLIMITED_THRESHOLD or limit <= 0 else limit


def parse_cpuinfo(text: str) -> tuple[int | None, str | None]:
    """Return (physical core count, model name) from /proc/cpuinfo.

    Physical cores are counted as unique (physical id, core id) pairs. If those
    fields are absent (common in some VMs), the count is unknown (``None``).
    """
    cores: set[tuple[str, str]] = set()
    model: str | None = None
    physical_id = core_id = None
    for line in [*text.splitlines(), ""]:
        if not line.strip():
            if physical_id is not None and core_id is not None:
                cores.add((physical_id, core_id))
            physical_id = core_id = None
            continue
        key, _, value = line.partition(":")
        key, value = key.strip(), value.strip()
        if key == "physical id":
            physical_id = value
        elif key == "core id":
            core_id = value
        elif key == "model name" and model is None:
            model = value or None
    return (len(cores) or None), model


# --- Probes ------------------------------------------------------------------


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _optional_psutil() -> ModuleType | None:
    try:
        import psutil
    except ImportError:
        return None
    return psutil


def probe_system(root: Path = Path("/")) -> SystemInfo:
    os_name = platform.system() or None
    pretty: str | None = None
    in_container: bool | None = None
    if os_name == "Linux":
        try:
            pretty = platform.freedesktop_os_release().get("PRETTY_NAME")
        except OSError:
            pretty = None
        cgroup = _read_text(root / "proc/1/cgroup") or ""
        in_container = (root / ".dockerenv").exists() or bool(
            re.search(r"docker|containerd|kubepods|lxc", cgroup)
        )
    elif os_name == "Windows":
        # platform.platform() reports "Windows-10" on Windows 11 with older
        # Pythons; the build number is unambiguous (>= 22000 is Windows 11).
        pretty = f"Windows build {platform.version()}"
    elif os_name == "Darwin":
        pretty = platform.platform(terse=True)
    return SystemInfo(
        os_name=os_name,
        os_release=platform.release() or None,
        os_pretty_name=pretty,
        architecture=platform.machine() or None,
        in_container=in_container,
    )


def probe_python() -> PythonInfo:
    packages: dict[str, str | None] = {}
    for name in REPORTED_PACKAGES:
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    return PythonInfo(
        version=platform.python_version(),
        implementation=platform.python_implementation(),
        executable=sanitize_text(sys.executable),
        in_virtualenv=sys.prefix != sys.base_prefix,
        packages=packages,
    )


def probe_cpu(
    runner: CommandRunner = run_command, root: Path = Path("/")
) -> tuple[CpuInfo, list[ProbeFailure]]:
    failures: list[ProbeFailure] = []
    logical = os.cpu_count()
    usable: int | None = None
    if hasattr(os, "sched_getaffinity"):
        try:
            usable = len(os.sched_getaffinity(0))
        except OSError:
            usable = None
    physical: int | None = None
    model: str | None = None
    system = platform.system()

    if system == "Linux":
        text = _read_text(root / "proc/cpuinfo")
        if text is None:
            failures.append(ProbeFailure("cpu", "unavailable", "/proc/cpuinfo not readable"))
        else:
            physical, model = parse_cpuinfo(text)
    elif system == "Darwin":
        physical = _sysctl_int(runner, "hw.physicalcpu", failures)
        model = _sysctl_str(runner, "machdep.cpu.brand_string", failures)
    elif system == "Windows":
        model = platform.processor() or None
        physical = _windows_physical_cores(runner, failures)

    if physical is None:
        psutil = _optional_psutil()
        if psutil is not None:
            physical = psutil.cpu_count(logical=False)
    if physical is None:
        failures.append(ProbeFailure("cpu", "unavailable", "physical core count unknown"))
    return CpuInfo(logical, usable, physical, model), failures


def probe_memory(root: Path = Path("/")) -> tuple[MemoryInfo, list[ProbeFailure]]:
    failures: list[ProbeFailure] = []
    total = available = None
    source: str | None = None
    system = platform.system()

    if system == "Linux":
        text = _read_text(root / "proc/meminfo")
        if text is not None:
            info = parse_meminfo(text)
            total, available = info.get("MemTotal"), info.get("MemAvailable")
            source = "/proc/meminfo"
    elif system == "Windows":
        total, available = _windows_memory()
        source = "GlobalMemoryStatusEx" if total is not None else None

    if total is None:
        psutil = _optional_psutil()
        if psutil is not None:
            vm = psutil.virtual_memory()
            total, available, source = int(vm.total), int(vm.available), "psutil"
    if total is None:
        failures.append(ProbeFailure("memory", "unavailable", "system memory size unknown"))

    cgroup_limit = None
    if system == "Linux":
        for rel in ("sys/fs/cgroup/memory.max", "sys/fs/cgroup/memory/memory.limit_in_bytes"):
            text = _read_text(root / rel)
            if text is not None:
                cgroup_limit = parse_cgroup_memory_limit(text)
                break
    return MemoryInfo(total, available, cgroup_limit, source), failures


def probe_storage(paths: Mapping[str, str]) -> tuple[list[StorageInfo], list[ProbeFailure]]:
    """Free space per location, flagging locations that share a filesystem."""
    results: list[StorageInfo] = []
    failures: list[ProbeFailure] = []
    first_label_by_device: dict[int, str] = {}
    for label, raw_path in paths.items():
        path = Path(raw_path)
        shown = sanitize_text(str(path))
        if not path.exists():
            results.append(StorageInfo(label, shown, exists=False))
            continue
        try:
            usage = shutil.disk_usage(path)
        except OSError as exc:
            failures.append(ProbeFailure("storage", "error", f"{label}: {type(exc).__name__}"))
            results.append(StorageInfo(label, shown, exists=True))
            continue
        shared_with = None
        try:
            device = path.stat().st_dev
        except OSError:
            device = None
        if device is not None:
            shared_with = first_label_by_device.setdefault(device, label)
            if shared_with == label:
                shared_with = None
        results.append(
            StorageInfo(label, shown, True, int(usage.total), int(usage.free), shared_with)
        )
    return results, failures


# --- Platform helpers ----------------------------------------------------------


def _sysctl_str(runner: CommandRunner, key: str, failures: list[ProbeFailure]) -> str | None:
    result = runner(["sysctl", "-n", key], _PROBE_TIMEOUT_S)
    if not result.ok:
        failures.append(ProbeFailure("cpu", failure_kind(result.status), result.detail))
        return None
    return result.stdout.strip() or None


def _sysctl_int(runner: CommandRunner, key: str, failures: list[ProbeFailure]) -> int | None:
    value = _sysctl_str(runner, key, failures)
    return int(value) if value and value.isdigit() else None


def _windows_physical_cores(runner: CommandRunner, failures: list[ProbeFailure]) -> int | None:
    # Fixed command text; no user input is interpolated.
    script = "(Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum"
    result = runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], 20.0)
    if not result.ok:
        failures.append(ProbeFailure("cpu", failure_kind(result.status), result.detail))
        return None
    value = result.stdout.strip()
    if not value.isdigit():
        failures.append(ProbeFailure("cpu", "parse_error", "unexpected core count output"))
        return None
    return int(value)


def _windows_memory() -> tuple[int | None, int | None]:
    class _MemoryStatusEx(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    status = _MemoryStatusEx()
    status.dwLength = ctypes.sizeof(_MemoryStatusEx)
    try:
        ok = ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return None, None
    if not ok:
        return None, None
    return int(status.ullTotalPhys), int(status.ullAvailPhys)
