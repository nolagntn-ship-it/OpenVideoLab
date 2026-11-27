"""Conservative hardware tier classification.

Tiers describe raw resources only. They do NOT state that any model runs on
the hardware; model recommendations require measured inference benchmarks
(planned for a later phase).

The tier uses the VRAM of the **single largest device**. VRAM is never summed
across GPUs: multiple GPUs do not form a unified memory pool.

Thresholds (GiB of device-reported total memory, which is below the marketed
size, e.g. a "16 GB" T4 reports about 15 GiB):

* ``gpu_limited``  : < 12 GiB  (typical 6-11 GB consumer cards)
* ``gpu_standard`` : 12 to < 20 GiB  (16 GB class: T4, P100, many 16 GB cards)
* ``gpu_high``     : >= 20 GiB  (24 GB class and above; the cut-off sits below
  24 so that 24 GB cards reporting ~22-23.5 GiB are included)
"""

from __future__ import annotations

from collections.abc import Sequence

from openvideolab.hardware.profile import Classification, GpuDevice

GIB = 1024**3
LIMITED_BELOW_BYTES = 12 * GIB
HIGH_FROM_BYTES = 20 * GIB
DISCLAIMER = (
    "Resource tier only. It does not imply verified compatibility or performance "
    "with any specific model."
)


def classify(gpus: Sequence[GpuDevice]) -> Classification:
    count = len(gpus)
    multi = count > 1
    if count == 0:
        return Classification(
            tier="cpu_only",
            multi_gpu=False,
            gpu_count=0,
            largest_device_memory_bytes=None,
            rationale=("no CUDA-capable NVIDIA GPU detected",),
            disclaimer=DISCLAIMER,
        )

    known = [g.memory_total_bytes for g in gpus if g.memory_total_bytes is not None]
    largest = max(known) if known else None
    rationale: list[str] = []
    if multi:
        rationale.append(
            f"{count} GPUs detected; tier uses the largest single device "
            "because VRAM is not pooled across GPUs"
        )
    if largest is None:
        tier = "gpu_unknown"
        rationale.append("GPU memory size could not be determined")
    elif largest < LIMITED_BELOW_BYTES:
        tier = "gpu_limited"
        rationale.append(f"largest device {largest / GIB:.1f} GiB < 12 GiB")
    elif largest < HIGH_FROM_BYTES:
        tier = "gpu_standard"
        rationale.append(f"largest device {largest / GIB:.1f} GiB in [12, 20) GiB")
    else:
        tier = "gpu_high"
        rationale.append(f"largest device {largest / GIB:.1f} GiB >= 20 GiB")
    if known and len(known) < count:
        rationale.append("memory size unknown for some devices")
    return Classification(
        tier=tier,
        multi_gpu=multi,
        gpu_count=count,
        largest_device_memory_bytes=largest,
        rationale=tuple(rationale),
        disclaimer=DISCLAIMER,
    )
