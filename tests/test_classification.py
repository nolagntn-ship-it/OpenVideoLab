from openvideolab.hardware.classification import GIB, classify
from openvideolab.hardware.profile import GpuDevice

MIB = 1024 * 1024


def gpu(index: int, memory: int | None) -> GpuDevice:
    return GpuDevice(
        index=index,
        name="GPU",
        uuid_fingerprint=None,
        pci_bus_id=None,
        compute_capability="7.5",
        architecture="Turing",
        memory_total_bytes=memory,
        memory_free_bytes=None,
    )


def test_cpu_only() -> None:
    c = classify([])
    assert c.tier == "cpu_only"
    assert c.gpu_count == 0
    assert c.largest_device_memory_bytes is None


def test_single_t4_is_standard() -> None:
    c = classify([gpu(0, 15360 * MIB)])
    assert c.tier == "gpu_standard"
    assert not c.multi_gpu


def test_two_t4_are_not_pooled() -> None:
    c = classify([gpu(0, 15360 * MIB), gpu(1, 15360 * MIB)])
    assert c.multi_gpu
    assert c.gpu_count == 2
    # The tier must not move up because two 15 GiB devices "sum" to 30 GiB.
    assert c.tier == "gpu_standard"
    assert c.largest_device_memory_bytes == 15360 * MIB


def test_limited_and_high_thresholds() -> None:
    assert classify([gpu(0, 8 * GIB)]).tier == "gpu_limited"
    assert classify([gpu(0, 12 * GIB)]).tier == "gpu_standard"
    assert classify([gpu(0, 22 * GIB + 512 * MIB)]).tier == "gpu_high"  # 24 GB class
    assert classify([gpu(0, 80 * GIB)]).tier == "gpu_high"


def test_unknown_memory() -> None:
    c = classify([gpu(0, None)])
    assert c.tier == "gpu_unknown"
    assert c.largest_device_memory_bytes is None


def test_partially_known_memory_is_flagged() -> None:
    c = classify([gpu(0, 15360 * MIB), gpu(1, None)])
    assert c.tier == "gpu_standard"
    assert any("unknown for some devices" in r for r in c.rationale)


def test_disclaimer_is_always_present() -> None:
    assert "does not imply" in classify([gpu(0, 80 * GIB)]).disclaimer
