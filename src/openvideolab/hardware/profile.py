"""Serializable data model describing a detected execution environment.

All values come from probes. A value that could not be determined is ``None``
and, where relevant, the reason is recorded in ``HardwareProfile.probe_failures``.
Nothing is filled in from assumptions about a provider or a GPU model.

Memory and disk sizes are always integers in bytes.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

#: Version of the serialized profile layout. Bump on incompatible changes.
#: 1.1: added ``StorageInfo.same_filesystem_as`` (additive).
SCHEMA_VERSION = "1.1"


@dataclass(frozen=True, slots=True)
class ProbeFailure:
    """A probe that could not produce (complete) information."""

    probe: str
    #: One of: "not_found", "timeout", "command_failed", "parse_error",
    #: "unavailable", "error".
    kind: str
    detail: str = ""


@dataclass(frozen=True, slots=True)
class ProviderInfo:
    """Result of provider detection (produced by a provider adapter)."""

    name: str
    #: "high", "medium" or "fallback" (no specific provider matched).
    confidence: str
    #: Names of the detection signals that matched (never their values).
    signals: tuple[str, ...] = ()
    #: Allow-listed, non-sensitive details (e.g. Kaggle run type).
    details: dict[str, str] = field(default_factory=dict)
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SystemInfo:
    os_name: str | None
    os_release: str | None
    os_pretty_name: str | None
    architecture: str | None
    in_container: bool | None


@dataclass(frozen=True, slots=True)
class PythonInfo:
    version: str
    implementation: str
    executable: str
    in_virtualenv: bool
    #: Allow-listed distribution name -> installed version (None if absent).
    packages: dict[str, str | None] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class CudaInfo:
    #: NVIDIA driver version reported by nvidia-smi.
    driver_version: str | None = None
    #: Highest CUDA version the driver supports ("CUDA Version" in the
    #: nvidia-smi header). This is NOT the CUDA runtime used by PyTorch.
    driver_max_cuda_version: str | None = None
    #: CUDA toolkit version from ``nvcc --version``, if a toolkit is installed.
    toolkit_nvcc_version: str | None = None
    cuda_visible_devices: str | None = None


@dataclass(frozen=True, slots=True)
class TorchInfo:
    installed: bool
    version: str | None = None
    #: CUDA version PyTorch was built against (``torch.version.cuda``).
    cuda_build_version: str | None = None
    hip_version: str | None = None
    cudnn_version: int | None = None
    cuda_available: bool | None = None
    device_count: int | None = None
    tf32_matmul_allowed: bool | None = None
    tf32_cudnn_allowed: bool | None = None
    #: Precision names whose dtype/flag exists in this PyTorch build.
    dtypes_available: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class RuntimeInfo:
    python: PythonInfo
    cuda: CudaInfo
    torch: TorchInfo


@dataclass(frozen=True, slots=True)
class CpuInfo:
    logical_cores: int | None
    #: Logical cores this process may run on (scheduler affinity), if known.
    usable_logical_cores: int | None
    physical_cores: int | None
    model_name: str | None


@dataclass(frozen=True, slots=True)
class MemoryInfo:
    total_bytes: int | None
    available_bytes: int | None
    #: Container (cgroup) memory limit, if one is set. May be lower than
    #: ``total_bytes``, which typically reports host memory inside containers.
    cgroup_limit_bytes: int | None
    source: str | None


@dataclass(frozen=True, slots=True)
class StorageInfo:
    label: str
    path: str
    exists: bool
    total_bytes: int | None = None
    free_bytes: int | None = None
    #: Label of an earlier entry on the same filesystem (same device ID), if
    #: any. Such entries share one free-space pool: never add them up.
    same_filesystem_as: str | None = None


@dataclass(frozen=True, slots=True)
class GpuDevice:
    """One physical GPU. Devices are never merged into a pooled VRAM figure."""

    index: int
    name: str | None
    #: Truncated SHA-256 of the device UUID: distinguishes devices without
    #: publishing the raw hardware identifier.
    uuid_fingerprint: str | None
    pci_bus_id: str | None
    compute_capability: str | None
    architecture: str | None
    memory_total_bytes: int | None
    memory_free_bytes: int | None
    #: Index of this device as seen by PyTorch (may differ from ``index``).
    torch_index: int | None = None
    #: Which probes reported this device ("nvidia-smi", "torch").
    sources: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PrecisionCapability:
    """Assessment of one numeric precision on one GPU.

    The axes are kept separate on purpose: a dtype that *works* (software
    support, passing functional test) is not evidence of native hardware
    acceleration.
    """

    device_index: int
    #: "fp32", "tf32", "fp16", "bf16" or "fp8".
    precision: str
    #: Native hardware support derived from compute capability:
    #: "yes", "no" or "unknown".
    hardware_native: str
    #: Whether the installed PyTorch exposes the dtype/mode: "yes", "no", "unknown".
    software_available: str
    #: "passed", "failed", "error" or "not_run".
    functional_test: str
    max_relative_error: float | None
    #: Derived summary: "native_verified", "native_unverified",
    #: "fallback_verified", "not_native", "failed" or "unknown".
    assessment: str
    notes: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Classification:
    """Conservative hardware tier. Says nothing about any specific model."""

    #: "cpu_only", "gpu_limited", "gpu_standard", "gpu_high" or "gpu_unknown".
    tier: str
    multi_gpu: bool
    gpu_count: int
    #: VRAM of the single largest device (never a sum across devices).
    largest_device_memory_bytes: int | None
    rationale: tuple[str, ...]
    disclaimer: str


@dataclass(frozen=True, slots=True)
class HardwareProfile:
    schema_version: str
    #: UTC timestamp, ISO 8601.
    detected_at: str
    provider: ProviderInfo
    system: SystemInfo
    runtime: RuntimeInfo
    cpu: CpuInfo
    memory: MemoryInfo
    storage: tuple[StorageInfo, ...]
    gpus: tuple[GpuDevice, ...]
    precision: tuple[PrecisionCapability, ...]
    classification: Classification
    warnings: tuple[str, ...]
    probe_failures: tuple[ProbeFailure, ...]

    def to_dict(self) -> dict[str, Any]:
        """Plain-data representation (not sanitized; see :meth:`to_json`)."""
        return asdict(self)

    def to_json(self, *, indent: int | None = 2) -> str:
        """Sanitized JSON suitable for sharing (home paths, user and host redacted)."""
        from openvideolab.hardware.sanitize import sanitize

        return json.dumps(sanitize(self.to_dict()), indent=indent, sort_keys=False)
