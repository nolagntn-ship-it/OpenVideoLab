from fakes import fake_torch
from openvideolab.hardware.torch_probe import probe_torch

_SPEC = object()


def _probe(module=None, *, spec=_SPEC, raise_on_import=None, **kwargs):
    def find_spec(name: str):
        return spec

    def import_module(name: str):
        if raise_on_import is not None:
            raise raise_on_import
        return module

    return probe_torch(find_spec=find_spec, import_module=import_module, **kwargs)


def test_missing_pytorch_is_reported() -> None:
    report = _probe(spec=None)
    assert report.info.installed is False
    assert report.info.version is None
    assert report.gpus == []
    assert report.module is None
    assert report.failures[0].kind == "not_found"


def test_broken_pytorch_import_is_reported() -> None:
    report = _probe(raise_on_import=OSError("libcudart.so: cannot open shared object"))
    assert report.info.installed is True
    assert report.info.cuda_available is None
    assert report.failures[0].kind == "error"
    assert "libcudart" in report.failures[0].detail


def test_pytorch_with_two_gpus() -> None:
    report = _probe(fake_torch(devices=2))
    info = report.info
    assert info.version == "2.9.0+cu126"
    assert info.cuda_build_version == "12.6"
    assert info.cuda_available is True
    assert info.device_count == 2
    assert info.cudnn_version == 91002
    assert info.tf32_matmul_allowed is False
    assert set(info.dtypes_available) == {"fp32", "fp16", "bf16", "fp8", "tf32"}
    assert [g.index for g in report.gpus] == [0, 1]
    assert all(g.compute_capability == "7.5" for g in report.gpus)
    # Free memory is not read unless requested (avoids creating CUDA contexts).
    assert all(g.memory_free_bytes is None for g in report.gpus)


def test_free_memory_read_on_request() -> None:
    report = _probe(fake_torch(), read_free_memory=True)
    assert report.gpus[0].memory_free_bytes is not None


def test_pytorch_without_cuda() -> None:
    report = _probe(fake_torch(cuda_available=False))
    assert report.info.cuda_available is False
    assert report.info.device_count == 0
    assert report.gpus == []


def test_old_pytorch_without_fp8_dtype() -> None:
    report = _probe(fake_torch(with_fp8=False))
    assert "fp8" not in report.info.dtypes_available


def test_device_property_error_is_partial_not_fatal() -> None:
    torch = fake_torch(devices=2)

    def flaky(i: int):
        if i == 1:
            raise RuntimeError("CUDA error: unknown error")
        return fake_torch().cuda.get_device_properties(0)

    torch.cuda.get_device_properties = flaky
    report = _probe(torch)
    assert len(report.gpus) == 1
    assert any("device 1" in f.detail for f in report.failures)
