"""Optional PyTorch probe.

PyTorch is never a dependency of OpenVideoLab. If it is already installed
(as on Kaggle images), it is imported lazily to read its CUDA view of the
system. Any import or runtime error is recorded, not raised.

Note: querying device properties initializes the CUDA runtime in the current
process. Free VRAM is read through PyTorch only when nvidia-smi is unavailable,
because ``torch.cuda.mem_get_info`` creates a CUDA context on each device.
"""

from __future__ import annotations

import importlib
import importlib.util
from collections.abc import Callable
from dataclasses import dataclass, field
from types import ModuleType
from typing import Any

from openvideolab.hardware.nvidia import RawGpu
from openvideolab.hardware.profile import ProbeFailure, TorchInfo

ImportModule = Callable[[str], ModuleType]
FindSpec = Callable[[str], Any]


@dataclass(slots=True)
class TorchReport:
    info: TorchInfo
    gpus: list[RawGpu] = field(default_factory=list)
    failures: list[ProbeFailure] = field(default_factory=list)
    #: The imported module, for optional functional precision tests.
    module: ModuleType | None = None


def _err(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {str(exc)[:200]}"


def probe_torch(
    *,
    read_free_memory: bool = False,
    import_module: ImportModule = importlib.import_module,
    find_spec: FindSpec = importlib.util.find_spec,
) -> TorchReport:
    try:
        spec = find_spec("torch")
    except (ImportError, ValueError):
        spec = None
    if spec is None:
        return TorchReport(
            TorchInfo(installed=False),
            failures=[ProbeFailure("torch", "not_found", "PyTorch is not installed")],
        )
    try:
        torch = import_module("torch")
    except Exception as exc:  # broken installs raise many exception types
        return TorchReport(
            TorchInfo(installed=True),
            failures=[ProbeFailure("torch", "error", f"import failed: {_err(exc)}")],
        )

    failures: list[ProbeFailure] = []
    version_mod = getattr(torch, "version", None)
    dtypes = tuple(
        name
        for name, attr in (
            ("fp32", "float32"),
            ("fp16", "float16"),
            ("bf16", "bfloat16"),
            ("fp8", "float8_e4m3fn"),
        )
        if hasattr(torch, attr)
    )
    matmul = getattr(getattr(getattr(torch, "backends", None), "cuda", None), "matmul", None)
    cudnn = getattr(getattr(torch, "backends", None), "cudnn", None)
    tf32_matmul = getattr(matmul, "allow_tf32", None)
    tf32_cudnn = getattr(cudnn, "allow_tf32", None)
    if tf32_matmul is not None:
        dtypes = (*dtypes, "tf32")

    cudnn_version = None
    try:
        cudnn_version = cudnn.version() if cudnn is not None else None
    except Exception as exc:
        failures.append(ProbeFailure("torch", "error", f"cudnn.version(): {_err(exc)}"))

    cuda_available: bool | None = None
    device_count: int | None = None
    gpus: list[RawGpu] = []
    try:
        cuda_available = bool(torch.cuda.is_available())
        device_count = int(torch.cuda.device_count()) if cuda_available else 0
    except Exception as exc:
        failures.append(ProbeFailure("torch", "error", f"torch.cuda: {_err(exc)}"))

    for index in range(device_count or 0):
        try:
            props = torch.cuda.get_device_properties(index)
            free = None
            if read_free_memory:
                free, _total = torch.cuda.mem_get_info(index)
            uuid = getattr(props, "uuid", None)
            gpus.append(
                RawGpu(
                    index=index,
                    name=getattr(props, "name", None),
                    uuid=str(uuid) if uuid is not None else None,
                    memory_total_bytes=int(props.total_memory),
                    memory_free_bytes=int(free) if free is not None else None,
                    compute_capability=f"{props.major}.{props.minor}",
                )
            )
        except Exception as exc:
            failures.append(ProbeFailure("torch", "error", f"device {index}: {_err(exc)}"))

    info = TorchInfo(
        installed=True,
        version=str(getattr(torch, "__version__", "")) or None,
        cuda_build_version=getattr(version_mod, "cuda", None),
        hip_version=getattr(version_mod, "hip", None),
        cudnn_version=cudnn_version,
        cuda_available=cuda_available,
        device_count=device_count,
        tf32_matmul_allowed=tf32_matmul if isinstance(tf32_matmul, bool) else None,
        tf32_cudnn_allowed=tf32_cudnn if isinstance(tf32_cudnn, bool) else None,
        dtypes_available=dtypes,
    )
    return TorchReport(info, gpus, failures, torch)
