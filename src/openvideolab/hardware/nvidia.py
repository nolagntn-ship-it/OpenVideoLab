"""NVIDIA GPU and CUDA environment probes based on command-line utilities.

``nvidia-smi`` is used as the primary GPU source because it needs no Python
dependency and does not create a CUDA context. Every GPU is reported as a
separate device.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field

from openvideolab.hardware.commands import CommandRunner, failure_kind, run_command
from openvideolab.hardware.profile import ProbeFailure

NVIDIA_SMI_TIMEOUT_S = 15.0
GPU_QUERY_FIELDS: tuple[str, ...] = (
    "index",
    "name",
    "uuid",
    "pci.bus_id",
    "memory.total",
    "memory.free",
    "driver_version",
    "compute_cap",
)
# Older drivers do not know the compute_cap field; the query is retried without it.
LEGACY_GPU_QUERY_FIELDS: tuple[str, ...] = tuple(f for f in GPU_QUERY_FIELDS if f != "compute_cap")
_MISSING_VALUES = frozenset(
    {"", "n/a", "[n/a]", "[not supported]", "not supported", "[unknown error]"}
)
_MIB = 1024 * 1024

# Compute capability (major, minor) -> architecture. ``None`` minor = any minor.
_ARCHITECTURES: tuple[tuple[int, int | None, str], ...] = (
    (3, None, "Kepler"),
    (5, None, "Maxwell"),
    (6, None, "Pascal"),
    (7, 0, "Volta"),
    (7, 2, "Volta"),
    (7, 5, "Turing"),
    (8, 0, "Ampere"),
    (8, 6, "Ampere"),
    (8, 7, "Ampere"),
    (8, 9, "Ada Lovelace"),
    (9, 0, "Hopper"),
    (10, None, "Blackwell"),
    (11, None, "Blackwell"),
    (12, None, "Blackwell"),
)


@dataclass(frozen=True, slots=True)
class RawGpu:
    """GPU as reported by one probe, before merging and anonymization."""

    index: int
    name: str | None = None
    uuid: str | None = None
    pci_bus_id: str | None = None
    memory_total_bytes: int | None = None
    memory_free_bytes: int | None = None
    driver_version: str | None = None
    compute_capability: str | None = None


@dataclass(slots=True)
class NvidiaSmiReport:
    gpus: list[RawGpu] = field(default_factory=list)
    driver_version: str | None = None
    driver_max_cuda_version: str | None = None
    failures: list[ProbeFailure] = field(default_factory=list)
    #: True when nvidia-smi ran successfully (even if it reported zero GPUs).
    available: bool = False


def parse_compute_capability(value: str | None) -> tuple[int, int] | None:
    if not value:
        return None
    match = re.fullmatch(r"\s*(\d+)\.(\d+)\s*", value)
    return (int(match.group(1)), int(match.group(2))) if match else None


def architecture_from_compute_capability(value: str | None) -> str | None:
    cc = parse_compute_capability(value)
    if cc is None:
        return None
    for major, minor, name in _ARCHITECTURES:
        if cc[0] == major and (minor is None or cc[1] == minor):
            return name
    return None


def uuid_fingerprint(uuid: str | None) -> str | None:
    """Stable, non-reversible short identifier for a GPU UUID."""
    norm = normalize_uuid(uuid)
    return hashlib.sha256(norm.encode()).hexdigest()[:12] if norm else None


def normalize_uuid(uuid: str | None) -> str | None:
    if not uuid:
        return None
    norm = uuid.strip().lower()
    for prefix in ("gpu-", "mig-"):
        if norm.startswith(prefix):
            norm = norm[len(prefix) :]
    return norm or None


def _clean(value: str) -> str | None:
    value = value.strip()
    return None if value.lower() in _MISSING_VALUES else value


def parse_gpu_query_csv(
    text: str, fields: tuple[str, ...] = GPU_QUERY_FIELDS
) -> tuple[list[RawGpu], list[ProbeFailure]]:
    """Parse ``nvidia-smi --query-gpu=... --format=csv,noheader,nounits`` output."""
    gpus: list[RawGpu] = []
    failures: list[ProbeFailure] = []
    for line_no, row in enumerate(csv.reader(io.StringIO(text), skipinitialspace=True), 1):
        if not row or all(not cell.strip() for cell in row):
            continue
        if len(row) != len(fields):
            failures.append(
                ProbeFailure(
                    "nvidia-smi",
                    "parse_error",
                    f"line {line_no}: expected {len(fields)} fields, got {len(row)}",
                )
            )
            continue
        values = {f: _clean(v) for f, v in zip(fields, row, strict=True)}
        try:
            index = int(values["index"] or "")
        except ValueError:
            failures.append(
                ProbeFailure("nvidia-smi", "parse_error", f"line {line_no}: invalid GPU index")
            )
            continue
        gpus.append(
            RawGpu(
                index=index,
                name=values.get("name"),
                uuid=values.get("uuid"),
                pci_bus_id=values.get("pci.bus_id"),
                memory_total_bytes=_mib_to_bytes(values.get("memory.total"), failures, line_no),
                memory_free_bytes=_mib_to_bytes(values.get("memory.free"), failures, line_no),
                driver_version=values.get("driver_version"),
                compute_capability=(
                    values.get("compute_cap")
                    if parse_compute_capability(values.get("compute_cap"))
                    else None
                ),
            )
        )
    return gpus, failures


def _mib_to_bytes(value: str | None, failures: list[ProbeFailure], line_no: int) -> int | None:
    if value is None:
        return None
    try:
        mib = float(value)
    except ValueError:
        failures.append(
            ProbeFailure("nvidia-smi", "parse_error", f"line {line_no}: invalid memory '{value}'")
        )
        return None
    if mib < 0:
        return None
    return int(mib * _MIB)


def parse_driver_cuda_version(text: str) -> str | None:
    """Extract "CUDA Version: X.Y" from the default ``nvidia-smi`` header."""
    match = re.search(r"CUDA Version:\s*([0-9]+(?:\.[0-9]+)*)", text)
    return match.group(1) if match else None


def parse_nvcc_version(text: str) -> str | None:
    match = re.search(r"release\s+([0-9]+(?:\.[0-9]+)*)", text)
    return match.group(1) if match else None


def probe_nvidia_smi(runner: CommandRunner = run_command) -> NvidiaSmiReport:
    report = NvidiaSmiReport()
    fields = GPU_QUERY_FIELDS
    result = runner(_query_args(fields), NVIDIA_SMI_TIMEOUT_S)
    if result.status == "failed" and "compute_cap" in (result.stderr + result.stdout):
        fields = LEGACY_GPU_QUERY_FIELDS
        result = runner(_query_args(fields), NVIDIA_SMI_TIMEOUT_S)
        report.failures.append(
            ProbeFailure(
                "nvidia-smi",
                "unavailable",
                "driver does not support the compute_cap query field",
            )
        )
    if not result.ok:
        report.failures.append(
            ProbeFailure("nvidia-smi", failure_kind(result.status), result.detail)
        )
        return report

    report.available = True
    gpus, failures = parse_gpu_query_csv(result.stdout, fields)
    report.gpus = gpus
    report.failures.extend(failures)
    drivers = {g.driver_version for g in gpus if g.driver_version}
    if len(drivers) == 1:
        report.driver_version = drivers.pop()

    header = runner(["nvidia-smi"], NVIDIA_SMI_TIMEOUT_S)
    if header.ok:
        report.driver_max_cuda_version = parse_driver_cuda_version(header.stdout)
        if report.driver_max_cuda_version is None:
            report.failures.append(
                ProbeFailure("nvidia-smi", "parse_error", "CUDA Version not found in header")
            )
    else:
        report.failures.append(
            ProbeFailure("nvidia-smi", failure_kind(header.status), header.detail)
        )
    return report


def probe_nvcc(runner: CommandRunner = run_command) -> tuple[str | None, ProbeFailure | None]:
    result = runner(["nvcc", "--version"], NVIDIA_SMI_TIMEOUT_S)
    if not result.ok:
        return None, ProbeFailure("nvcc", failure_kind(result.status), result.detail)
    version = parse_nvcc_version(result.stdout)
    if version is None:
        return None, ProbeFailure("nvcc", "parse_error", "release version not found")
    return version, None


def _query_args(fields: tuple[str, ...]) -> list[str]:
    return ["nvidia-smi", f"--query-gpu={','.join(fields)}", "--format=csv,noheader,nounits"]
