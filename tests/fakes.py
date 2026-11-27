"""A minimal stand-in for the parts of the ``torch`` API read by the probe.

It models metadata only (versions, device properties); it performs no math.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

T4_UUIDS = (
    "11111111-2222-3333-4444-555555555555",
    "66666666-7777-8888-9999-aaaaaaaaaaaa",
)


def fake_torch(
    *,
    devices: int = 1,
    cuda_available: bool = True,
    name: str = "Tesla T4",
    capability: tuple[int, int] = (7, 5),
    total_memory: int = 15 * 1024**3 + 600 * 1024**2,
    uuids: tuple[str | None, ...] | None = T4_UUIDS,
    with_fp8: bool = True,
) -> Any:
    def props(i: int) -> SimpleNamespace:
        return SimpleNamespace(
            name=name,
            major=capability[0],
            minor=capability[1],
            total_memory=total_memory,
            uuid=(uuids[i] if uuids else None),
        )

    module = SimpleNamespace(
        __version__="2.9.0+cu126",
        version=SimpleNamespace(cuda="12.6", hip=None),
        float32=object(),
        float16=object(),
        bfloat16=object(),
        backends=SimpleNamespace(
            cuda=SimpleNamespace(matmul=SimpleNamespace(allow_tf32=False)),
            cudnn=SimpleNamespace(allow_tf32=True, version=lambda: 91002),
        ),
        cuda=SimpleNamespace(
            is_available=lambda: cuda_available,
            device_count=lambda: devices,
            get_device_properties=props,
            mem_get_info=lambda i: (total_memory - 100 * 1024**2, total_memory),
        ),
    )
    if with_fp8:
        module.float8_e4m3fn = object()
    return module
