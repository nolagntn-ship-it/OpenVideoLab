import pytest

from conftest import (
    NOT_FOUND,
    TIMEOUT,
    FakeRunner,
    fixture_text,
    nvidia_runner,
    ok,
    smi_query_key,
)
from openvideolab.hardware.commands import CommandResult
from openvideolab.hardware.nvidia import (
    LEGACY_GPU_QUERY_FIELDS,
    architecture_from_compute_capability,
    normalize_uuid,
    parse_driver_cuda_version,
    parse_gpu_query_csv,
    parse_nvcc_version,
    probe_nvcc,
    probe_nvidia_smi,
    uuid_fingerprint,
)

MIB = 1024 * 1024


def test_parse_single_t4() -> None:
    gpus, failures = parse_gpu_query_csv(fixture_text("nvidia_smi_t4_single.csv"))
    assert failures == []
    assert len(gpus) == 1
    gpu = gpus[0]
    assert gpu.index == 0
    assert gpu.name == "Tesla T4"
    assert gpu.memory_total_bytes == 15360 * MIB
    assert gpu.memory_free_bytes == 15095 * MIB
    assert gpu.compute_capability == "7.5"
    assert gpu.driver_version == "550.54.15"


def test_parse_two_gpus_reported_separately() -> None:
    gpus, failures = parse_gpu_query_csv(fixture_text("nvidia_smi_t4_dual.csv"))
    assert failures == []
    assert [g.index for g in gpus] == [0, 1]
    assert all(g.memory_total_bytes == 15360 * MIB for g in gpus)
    assert gpus[0].uuid != gpus[1].uuid


def test_not_available_values_become_none() -> None:
    gpus, _ = parse_gpu_query_csv(fixture_text("nvidia_smi_partial.csv"))
    assert gpus[0].memory_total_bytes is None
    assert gpus[0].memory_free_bytes is None
    assert gpus[0].compute_capability is None
    assert gpus[0].name == "Tesla T4"


def test_malformed_output_is_reported_not_guessed() -> None:
    gpus, failures = parse_gpu_query_csv(fixture_text("nvidia_smi_malformed.csv"))
    # Line 1: wrong field count; line 2: bad index; line 3: bad memory value.
    assert len(gpus) == 1
    assert gpus[0].index == 1
    assert gpus[0].memory_total_bytes is None
    assert len(failures) == 3
    assert all(f.kind == "parse_error" for f in failures)


def test_probe_with_header() -> None:
    report = probe_nvidia_smi(nvidia_runner("nvidia_smi_t4_single.csv"))
    assert report.available
    assert report.driver_version == "550.54.15"
    assert report.driver_max_cuda_version == "12.4"
    assert report.failures == []


def test_probe_missing_nvidia_smi() -> None:
    report = probe_nvidia_smi(FakeRunner())
    assert not report.available
    assert report.gpus == []
    assert report.failures[0].kind == "not_found"


def test_probe_timeout() -> None:
    report = probe_nvidia_smi(FakeRunner({smi_query_key(): TIMEOUT}))
    assert not report.available
    assert report.failures[0].kind == "timeout"


def test_probe_header_failure_keeps_gpu_data() -> None:
    runner = FakeRunner(
        {smi_query_key(): ok(fixture_text("nvidia_smi_t4_single.csv")), ("nvidia-smi",): TIMEOUT}
    )
    report = probe_nvidia_smi(runner)
    assert len(report.gpus) == 1
    assert report.driver_max_cuda_version is None
    assert any(f.kind == "timeout" for f in report.failures)


def test_legacy_driver_without_compute_cap_field() -> None:
    legacy_csv = "0, Tesla T4, GPU-1, 00000000:00:04.0, 15360, 15000, 418.67\n"
    rejected = CommandResult(
        ("nvidia-smi",),
        "failed",
        stdout='Field "compute_cap" is not a valid field to query.',
        returncode=2,
        detail="exit code 2",
    )
    runner = FakeRunner({smi_query_key(): rejected, smi_query_key(legacy=True): ok(legacy_csv)})
    report = probe_nvidia_smi(runner)
    assert len(report.gpus) == 1
    assert report.gpus[0].compute_capability is None
    assert any("compute_cap" in f.detail for f in report.failures)
    assert len(LEGACY_GPU_QUERY_FIELDS) == 7


def test_no_devices_found() -> None:
    failed = CommandResult(("nvidia-smi",), "failed", stdout="No devices were found", returncode=6)
    report = probe_nvidia_smi(FakeRunner({smi_query_key(): failed}))
    assert report.gpus == []
    assert report.failures[0].kind == "command_failed"


def test_parse_driver_cuda_version() -> None:
    assert parse_driver_cuda_version(fixture_text("nvidia_smi_header.txt")) == "12.4"
    assert parse_driver_cuda_version("no version here") is None


def test_nvcc() -> None:
    text = "nvcc: NVIDIA (R) Cuda compiler driver\nCuda compilation tools, release 12.4, V12.4.131"
    assert parse_nvcc_version(text) == "12.4"
    version, failure = probe_nvcc(FakeRunner({("nvcc", "--version"): ok(text)}))
    assert version == "12.4"
    assert failure is None
    version, failure = probe_nvcc(FakeRunner({("nvcc", "--version"): NOT_FOUND}))
    assert version is None
    assert failure is not None
    assert failure.kind == "not_found"


@pytest.mark.parametrize(
    ("cc", "arch"),
    [
        ("6.0", "Pascal"),
        ("7.0", "Volta"),
        ("7.5", "Turing"),
        ("8.0", "Ampere"),
        ("8.6", "Ampere"),
        ("8.9", "Ada Lovelace"),
        ("9.0", "Hopper"),
        ("12.0", "Blackwell"),
        ("7.9", None),
        (None, None),
        ("garbage", None),
    ],
)
def test_architecture_mapping(cc: str | None, arch: str | None) -> None:
    assert architecture_from_compute_capability(cc) == arch


def test_uuid_fingerprint_hides_raw_uuid() -> None:
    raw = "GPU-11111111-2222-3333-4444-555555555555"
    fp = uuid_fingerprint(raw)
    assert fp is not None
    assert len(fp) == 12
    assert "1111" not in fp
    # nvidia-smi and PyTorch spellings of the same UUID give the same fingerprint.
    assert fp == uuid_fingerprint("11111111-2222-3333-4444-555555555555")
    assert normalize_uuid(None) is None
    assert uuid_fingerprint(None) is None
