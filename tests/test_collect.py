"""End-to-end profile assembly with fake commands and a fake PyTorch probe."""

import json
from pathlib import Path

from conftest import TIMEOUT, FakeRunner, nvidia_runner, smi_query_key
from fakes import fake_torch
from openvideolab.hardware.collect import collect_hardware_profile, merge_gpus
from openvideolab.hardware.nvidia import RawGpu
from openvideolab.hardware.profile import SCHEMA_VERSION, ProviderInfo, TorchInfo
from openvideolab.hardware.torch_probe import TorchReport, probe_torch

MIB = 1024 * 1024
LOCAL = ProviderInfo(name="local", confidence="fallback")
NO_TORCH = TorchReport(TorchInfo(installed=False))


def torch_report(**kwargs) -> TorchReport:
    module = fake_torch(**kwargs)
    return probe_torch(find_spec=lambda n: object(), import_module=lambda n: module)


def collect(runner, report=NO_TORCH, tmp_path: Path | None = None, **kwargs):
    paths = {"tmp": str(tmp_path)} if tmp_path else {}
    return collect_hardware_profile(
        LOCAL, paths, runner=runner, torch_report=report, env={}, **kwargs
    )


def test_environment_without_gpu(no_gpu_runner: FakeRunner) -> None:
    profile = collect(no_gpu_runner)
    assert profile.gpus == ()
    assert profile.precision == ()
    assert profile.classification.tier == "cpu_only"
    kinds = {(f.probe, f.kind) for f in profile.probe_failures}
    assert ("nvidia-smi", "not_found") in kinds
    assert any("no NVIDIA GPU" in w for w in profile.warnings)


def test_single_t4_without_pytorch() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_single.csv"))
    (gpu,) = profile.gpus
    assert gpu.name == "Tesla T4"
    assert gpu.architecture == "Turing"
    assert gpu.memory_total_bytes == 15360 * MIB
    assert gpu.sources == ("nvidia-smi",)
    assert gpu.torch_index is None
    assert profile.runtime.cuda.driver_max_cuda_version == "12.4"
    assert profile.classification.tier == "gpu_standard"
    caps = {c.precision: c for c in profile.precision}
    assert caps["bf16"].hardware_native == "no"
    assert caps["bf16"].software_available == "unknown"
    assert any("PyTorch not available" in w for w in profile.warnings)


def test_two_t4_with_pytorch_are_separate_devices() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_dual.csv"), torch_report(devices=2))
    assert [g.index for g in profile.gpus] == [0, 1]
    assert [g.torch_index for g in profile.gpus] == [0, 1]
    assert all(g.sources == ("nvidia-smi", "torch") for g in profile.gpus)
    assert profile.gpus[0].uuid_fingerprint != profile.gpus[1].uuid_fingerprint
    assert len(profile.precision) == 2 * 5
    assert profile.classification.multi_gpu
    assert any("not be treated as pooled" in w for w in profile.warnings)


def test_vram_is_never_aggregated() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_dual.csv"), torch_report(devices=2))
    pooled = 2 * 15360 * MIB
    data = profile.to_dict()

    def numbers(obj):
        if isinstance(obj, dict):
            for v in obj.values():
                yield from numbers(v)
        elif isinstance(obj, list | tuple):
            for v in obj:
                yield from numbers(v)
        elif isinstance(obj, int) and not isinstance(obj, bool):
            yield obj

    assert pooled not in set(numbers(data))
    assert profile.classification.largest_device_memory_bytes == 15360 * MIB


def test_missing_nvidia_smi_but_pytorch_sees_gpu(no_gpu_runner: FakeRunner) -> None:
    profile = collect(no_gpu_runner, torch_report(devices=1))
    (gpu,) = profile.gpus
    assert gpu.sources == ("torch",)
    assert gpu.compute_capability == "7.5"
    assert gpu.memory_total_bytes is not None
    assert profile.runtime.cuda.driver_version is None


def test_nvidia_smi_timeout_is_recorded() -> None:
    profile = collect(FakeRunner({smi_query_key(): TIMEOUT}))
    assert profile.gpus == ()
    assert any(f.kind == "timeout" for f in profile.probe_failures)


def test_partial_gpu_information() -> None:
    profile = collect(nvidia_runner("nvidia_smi_partial.csv"))
    (gpu,) = profile.gpus
    assert gpu.memory_total_bytes is None
    assert gpu.compute_capability is None
    assert profile.classification.tier == "gpu_unknown"
    assert {c.hardware_native for c in profile.precision} == {"unknown"}
    assert any("compute capability unknown" in w for w in profile.warnings)


def test_partial_nvidia_smi_filled_from_pytorch() -> None:
    profile = collect(nvidia_runner("nvidia_smi_partial.csv"), torch_report(devices=1))
    (gpu,) = profile.gpus
    assert gpu.compute_capability == "7.5"
    assert gpu.memory_total_bytes is not None
    assert profile.classification.tier == "gpu_standard"


def test_device_count_mismatch_warning() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_dual.csv"), torch_report(devices=1))
    assert any("CUDA_VISIBLE_DEVICES" in w for w in profile.warnings)
    assert [g.torch_index for g in profile.gpus] == [0, None]


def test_merge_by_position_when_uuids_missing() -> None:
    smi = [RawGpu(index=0, name="Tesla T4"), RawGpu(index=1, name="Tesla T4")]
    torch = [RawGpu(index=0, name="Tesla T4"), RawGpu(index=1, name="Tesla T4")]
    devices, warnings = merge_gpus(smi, torch)
    assert [d.torch_index for d in devices] == [0, 1]
    assert any("matched by position" in w for w in warnings)


def test_precision_tests_not_run_without_request() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_single.csv"), torch_report(devices=1))
    assert {c.functional_test for c in profile.precision} == {"not_run"}
    assert any("functional precision tests were not run" in w for w in profile.warnings)


def test_profile_json_serialization(tmp_path: Path) -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_dual.csv"), torch_report(devices=2), tmp_path)
    data = json.loads(profile.to_json())
    assert data["schema_version"] == SCHEMA_VERSION == "1.1"
    assert data["detected_at"].endswith("+00:00")
    expected_keys = {
        "schema_version",
        "detected_at",
        "provider",
        "system",
        "runtime",
        "cpu",
        "memory",
        "storage",
        "gpus",
        "precision",
        "classification",
        "warnings",
        "probe_failures",
    }
    assert set(data) == expected_keys
    assert len(data["gpus"]) == 2
    assert data["storage"][0]["exists"] is True
    assert data["runtime"]["torch"]["version"] == "2.9.0+cu126"


def test_raw_gpu_uuid_not_in_export() -> None:
    profile = collect(nvidia_runner("nvidia_smi_t4_single.csv"))
    assert "11111111-2222" not in profile.to_json()
