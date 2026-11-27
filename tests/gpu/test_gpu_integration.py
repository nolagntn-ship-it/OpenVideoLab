"""Real-hardware checks. Run on a CUDA machine: ``pytest -m gpu``.

Skipped automatically when PyTorch or a CUDA device is unavailable; excluded
in CI with ``-m "not gpu"``.
"""

import pytest

from openvideolab.diagnostics import build_hardware_profile

pytestmark = pytest.mark.gpu


def _cuda_available() -> bool:
    try:
        import torch
    except ImportError:
        return False
    return bool(torch.cuda.is_available())


requires_cuda = pytest.mark.skipif(not _cuda_available(), reason="requires PyTorch with CUDA")


@requires_cuda
def test_real_profile_with_precision_tests() -> None:
    profile = build_hardware_profile(run_precision_tests=True)
    assert profile.gpus, "CUDA is available but no GPU was profiled"
    for gpu in profile.gpus:
        assert gpu.memory_total_bytes is not None
        assert gpu.compute_capability is not None
    fp32 = [c for c in profile.precision if c.precision == "fp32"]
    assert fp32
    assert all(c.functional_test == "passed" for c in fp32)
