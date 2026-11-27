"""Assemble a :class:`HardwareProfile` from the individual probes.

This module is platform-independent: provider knowledge (which provider is
active, which storage paths matter) is passed in as data by the caller.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path

from openvideolab.hardware import nvidia, precision, system
from openvideolab.hardware.classification import classify
from openvideolab.hardware.commands import CommandRunner, run_command
from openvideolab.hardware.nvidia import RawGpu, normalize_uuid
from openvideolab.hardware.profile import (
    SCHEMA_VERSION,
    CudaInfo,
    GpuDevice,
    HardwareProfile,
    MemoryInfo,
    PrecisionCapability,
    ProbeFailure,
    ProviderInfo,
    RuntimeInfo,
    TorchInfo,
)
from openvideolab.hardware.torch_probe import TorchReport, probe_torch


def collect_hardware_profile(
    provider: ProviderInfo,
    storage_paths: Mapping[str, str],
    *,
    runner: CommandRunner = run_command,
    use_torch: bool = True,
    run_precision_tests: bool = False,
    torch_report: TorchReport | None = None,
    env: Mapping[str, str] | None = None,
    root: Path = Path("/"),
) -> HardwareProfile:
    """Probe the current machine and return a profile.

    Args:
        provider: detection result from a provider adapter.
        storage_paths: label -> path of locations whose free space matters.
        runner: command runner (replaced by a fake in tests).
        use_torch: probe PyTorch if it is installed (never installs it).
        run_precision_tests: run tiny on-GPU functional precision checks.
        torch_report: precomputed PyTorch probe result (tests).
        env: environment mapping; only ``CUDA_VISIBLE_DEVICES`` is read.
        root: filesystem root for /proc and /sys reads (tests).
    """
    env = os.environ if env is None else env
    failures: list[ProbeFailure] = []
    warnings: list[str] = []

    sys_info = system.probe_system(root)
    python_info = system.probe_python()
    cpu, f = system.probe_cpu(runner, root)
    failures += f
    memory, f = system.probe_memory(root)
    failures += f
    storage, f = system.probe_storage(storage_paths)
    failures += f

    smi = nvidia.probe_nvidia_smi(runner)
    failures += smi.failures
    nvcc_version, nvcc_failure = nvidia.probe_nvcc(runner)
    if nvcc_failure is not None:
        failures.append(nvcc_failure)

    if torch_report is None:
        torch_report = (
            probe_torch(read_free_memory=not smi.available)
            if use_torch
            else TorchReport(TorchInfo(installed=False))
        )
        if not use_torch:
            failures.append(ProbeFailure("torch", "unavailable", "PyTorch probe disabled"))
    failures += torch_report.failures
    torch_info = torch_report.info

    gpus, merge_warnings = merge_gpus(smi.gpus, torch_report.gpus)
    warnings += merge_warnings

    precision_caps: list[PrecisionCapability] = []
    dtypes = torch_info.dtypes_available if torch_info.installed else None
    for gpu in gpus:
        functional: dict[str, precision.FunctionalResult] = {}
        if run_precision_tests and torch_report.module is not None and gpu.torch_index is not None:
            functional = precision.run_functional_tests(torch_report.module, gpu.torch_index)
        precision_caps += precision.assess_device(
            gpu.index, gpu.compute_capability, dtypes, functional
        )

    warnings += _environment_warnings(gpus, smi, torch_info, memory, run_precision_tests)

    return HardwareProfile(
        schema_version=SCHEMA_VERSION,
        detected_at=datetime.now(UTC).isoformat(timespec="seconds"),
        provider=provider,
        system=sys_info,
        runtime=RuntimeInfo(
            python=python_info,
            cuda=CudaInfo(
                driver_version=smi.driver_version,
                driver_max_cuda_version=smi.driver_max_cuda_version,
                toolkit_nvcc_version=nvcc_version,
                cuda_visible_devices=env.get("CUDA_VISIBLE_DEVICES"),
            ),
            torch=torch_info,
        ),
        cpu=cpu,
        memory=memory,
        storage=tuple(storage),
        gpus=tuple(gpus),
        precision=tuple(precision_caps),
        classification=classify(gpus),
        warnings=tuple(warnings),
        probe_failures=tuple(failures),
    )


def merge_gpus(
    smi_gpus: list[RawGpu], torch_gpus: list[RawGpu]
) -> tuple[list[GpuDevice], list[str]]:
    """Combine nvidia-smi and PyTorch views into one entry per physical GPU.

    Devices are matched by UUID. If UUIDs are unavailable, devices are matched
    by position only when both probes report the same count, with a warning.
    Unmatched devices are kept as separate entries; nothing is aggregated.
    """
    warnings: list[str] = []
    if not smi_gpus:
        return [_to_device(t, None, t.index, ("torch",)) for t in torch_gpus], warnings

    torch_by_uuid = {normalize_uuid(t.uuid): t for t in torch_gpus if normalize_uuid(t.uuid)}
    matched: dict[int, RawGpu] = {}
    for s in smi_gpus:
        t = torch_by_uuid.get(normalize_uuid(s.uuid))
        if t is not None:
            matched[s.index] = t
    if not matched and torch_gpus and len(torch_gpus) == len(smi_gpus):
        matched = {s.index: t for s, t in zip(smi_gpus, torch_gpus, strict=True)}
        warnings.append(
            "nvidia-smi and PyTorch devices matched by position (UUIDs unavailable); "
            "ordering may differ"
        )
    if torch_gpus and len(torch_gpus) != len(smi_gpus):
        warnings.append(
            f"nvidia-smi reports {len(smi_gpus)} GPU(s) but PyTorch sees {len(torch_gpus)} "
            "(check CUDA_VISIBLE_DEVICES)"
        )

    devices = []
    for s in smi_gpus:
        t = matched.get(s.index)
        sources = ("nvidia-smi", "torch") if t else ("nvidia-smi",)
        devices.append(_to_device(s, t, t.index if t else None, sources))
    return devices, warnings


def _to_device(
    primary: RawGpu, secondary: RawGpu | None, torch_index: int | None, sources: tuple[str, ...]
) -> GpuDevice:
    """Build a device from one probe, filling gaps from the other probe if present."""
    other = secondary or RawGpu(index=primary.index)
    cc = primary.compute_capability or other.compute_capability
    total = primary.memory_total_bytes
    free = primary.memory_free_bytes
    return GpuDevice(
        index=primary.index,
        name=primary.name or other.name,
        uuid_fingerprint=nvidia.uuid_fingerprint(primary.uuid or other.uuid),
        pci_bus_id=primary.pci_bus_id,
        compute_capability=cc,
        architecture=nvidia.architecture_from_compute_capability(cc),
        memory_total_bytes=total if total is not None else other.memory_total_bytes,
        memory_free_bytes=free if free is not None else other.memory_free_bytes,
        torch_index=torch_index,
        sources=sources,
    )


def _environment_warnings(
    gpus: list[GpuDevice],
    smi: nvidia.NvidiaSmiReport,
    torch_info: TorchInfo,
    memory: MemoryInfo,
    precision_tests: bool,
) -> list[str]:
    warnings: list[str] = []
    if not gpus:
        warnings.append("no NVIDIA GPU detected (nvidia-smi and PyTorch report none)")
    if len(gpus) > 1:
        warnings.append("multiple GPUs: VRAM is per device and must not be treated as pooled")
    if not torch_info.installed:
        warnings.append("PyTorch not available: software precision support is unknown")
    elif gpus and torch_info.cuda_available is False:
        warnings.append("PyTorch is installed but reports CUDA unavailable")
    if gpus and not precision_tests:
        warnings.append("functional precision tests were not run (hardware table only)")
    if any(g.compute_capability is None for g in gpus):
        warnings.append("compute capability unknown for some GPUs: precision support unknown")
    total, limit = memory.total_bytes, memory.cgroup_limit_bytes
    if total and limit and limit < total:
        warnings.append("container memory limit is lower than reported system RAM")
    return warnings
