"""Numeric precision capability assessment.

Three independent axes are recorded for each (GPU, precision) pair:

1. **Hardware-native support**, derived from the CUDA compute capability
   using NVIDIA's published architecture features. This says whether the
   hardware has native arithmetic / tensor-core support, nothing more.
2. **Software availability**: whether the installed PyTorch exposes the dtype
   or math mode.
3. **Functional test** (optional, opt-in): a tiny computation on the device
   compared with a float64 CPU reference. A passing test proves the dtype
   *works*, possibly through emulation or upcasting. It is never treated as
   evidence of native acceleration, and no timing is measured.

The derived ``assessment`` combines these axes conservatively.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import partial
from types import ModuleType
from typing import Any

from openvideolab.hardware.nvidia import parse_compute_capability
from openvideolab.hardware.profile import PrecisionCapability

PRECISIONS: tuple[str, ...] = ("fp32", "tf32", "fp16", "bf16", "fp8")

#: Maximum normalized error (max|out - ref| / max|ref|) for a functional pass.
#: Loose enough for the format's mantissa width with a K=64 reduction.
TOLERANCES: dict[str, float] = {"fp32": 1e-4, "fp16": 1e-2, "bf16": 5e-2, "fp8": 1e-1}
_MATRIX_SIZE = 64


@dataclass(frozen=True, slots=True)
class FunctionalResult:
    status: str  # "passed", "failed", "error", "not_run"
    max_relative_error: float | None = None
    detail: str | None = None


NOT_RUN = FunctionalResult("not_run")


def hardware_native(compute_capability: str | None, precision: str) -> tuple[str, tuple[str, ...]]:
    """Native support from compute capability: ("yes"|"no"|"unknown", notes)."""
    cc = parse_compute_capability(compute_capability)
    if cc is None:
        return "unknown", ("compute capability unknown",)
    if precision == "fp32":
        return "yes", ()
    if precision == "fp16":
        if cc >= (7, 0):
            return "yes", ("FP16 tensor cores (compute capability >= 7.0)",)
        if cc == (6, 1):
            return "yes", ("native FP16 arithmetic but very low throughput on GP10x (CC 6.1)",)
        if cc >= (5, 3):
            return "yes", ("native FP16 arithmetic, no tensor cores",)
        return "no", ("no native FP16 arithmetic before compute capability 5.3",)
    if precision in {"bf16", "tf32"}:
        note = f"native {precision.upper()} tensor-core support starts at compute capability 8.0"
        return ("yes" if cc >= (8, 0) else "no"), (note,)
    if precision == "fp8":
        note = "FP8 tensor-core support starts at compute capability 8.9"
        return ("yes" if cc >= (8, 9) else "no"), (note,)
    raise ValueError(f"unknown precision: {precision}")


def software_available(dtypes_available: tuple[str, ...] | None, precision: str) -> str:
    if dtypes_available is None:
        return "unknown"
    return "yes" if precision in dtypes_available else "no"


def derive_assessment(native: str, test: FunctionalResult, precision: str) -> str:
    if test.status in {"failed", "error"}:
        return "failed"
    # An FP8 cast round-trip only proves storage/conversion, never FP8 compute.
    passed = test.status == "passed" and precision != "fp8"
    if native == "yes":
        return "native_verified" if passed else "native_unverified"
    if native == "no":
        return "fallback_verified" if passed else "not_native"
    return "unknown"


def assess_device(
    device_index: int,
    compute_capability: str | None,
    dtypes_available: tuple[str, ...] | None,
    functional: dict[str, FunctionalResult] | None = None,
) -> list[PrecisionCapability]:
    functional = functional or {}
    results: list[PrecisionCapability] = []
    for precision in PRECISIONS:
        native, notes = hardware_native(compute_capability, precision)
        test = functional.get(precision, NOT_RUN)
        extra: list[str] = []
        if precision == "tf32":
            extra.append("TF32 is a math mode for FP32 operations; no functional test is run")
        if precision == "fp8" and test.status == "passed":
            extra.append("FP8 test is a cast round-trip only: not evidence of FP8 compute")
        if native == "no" and test.status == "passed" and precision != "fp8":
            extra.append("works in software but without native hardware support")
        if test.detail:
            extra.append(test.detail)
        results.append(
            PrecisionCapability(
                device_index=device_index,
                precision=precision,
                hardware_native=native,
                software_available=software_available(dtypes_available, precision),
                functional_test=test.status,
                max_relative_error=test.max_relative_error,
                assessment=derive_assessment(native, test, precision),
                notes=(*notes, *extra),
            )
        )
    return results


def run_functional_tests(torch: ModuleType, torch_index: int) -> dict[str, FunctionalResult]:
    """Run tiny on-device checks for fp32/fp16/bf16 matmul and an fp8 cast.

    Allocates a few kilobytes on the device. TF32 is disabled during the FP32
    test so that the result reflects true FP32 math; flags are restored after.
    """
    results: dict[str, FunctionalResult] = {}
    try:
        device = torch.device("cuda", torch_index)
        gen = torch.Generator(device="cpu").manual_seed(0)
        a = torch.randn(_MATRIX_SIZE, _MATRIX_SIZE, generator=gen, dtype=torch.float64)
        b = torch.randn(_MATRIX_SIZE, _MATRIX_SIZE, generator=gen, dtype=torch.float64)
        reference = a @ b
    except Exception as exc:
        detail = f"setup failed: {type(exc).__name__}: {str(exc)[:200]}"
        return {
            p: FunctionalResult("error", detail=detail) for p in ("fp32", "fp16", "bf16", "fp8")
        }

    matmul_flags = torch.backends.cuda.matmul
    previous_tf32 = matmul_flags.allow_tf32
    try:
        for precision, attr in (("fp32", "float32"), ("fp16", "float16"), ("bf16", "bfloat16")):
            if not hasattr(torch, attr):
                results[precision] = FunctionalResult("not_run", detail="dtype not in PyTorch")
                continue
            if precision == "fp32":
                matmul_flags.allow_tf32 = False
            dtype = getattr(torch, attr)
            results[precision] = _check(
                torch,
                partial(_device_matmul, torch, a, b, device, dtype),
                reference,
                TOLERANCES[precision],
                device,
            )
            matmul_flags.allow_tf32 = previous_tf32
        if hasattr(torch, "float8_e4m3fn"):
            results["fp8"] = _check(
                torch,
                lambda: (
                    a.to(device, torch.float32)
                    .to(torch.float8_e4m3fn)
                    .to(torch.float32)
                    .to("cpu", torch.float64)
                ),
                a,
                TOLERANCES["fp8"],
                device,
            )
        else:
            results["fp8"] = FunctionalResult("not_run", detail="float8 dtype not in PyTorch")
    finally:
        matmul_flags.allow_tf32 = previous_tf32
    return results


def _device_matmul(torch: ModuleType, a: Any, b: Any, device: Any, dtype: Any) -> Any:
    return (a.to(device, dtype) @ b.to(device, dtype)).to("cpu", torch.float64)


def _check(
    torch: ModuleType, compute: Any, reference: Any, tol: float, device: Any
) -> FunctionalResult:
    try:
        out = compute()
        torch.cuda.synchronize(device)
        err = float((out - reference).abs().max() / reference.abs().max())
    except Exception as exc:
        return FunctionalResult("error", detail=f"{type(exc).__name__}: {str(exc)[:200]}")
    if not math.isfinite(err):
        return FunctionalResult("failed", None, "non-finite result")
    return FunctionalResult("passed" if err <= tol else "failed", err)
