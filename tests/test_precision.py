import pytest

from openvideolab.hardware.precision import (
    PRECISIONS,
    FunctionalResult,
    assess_device,
    derive_assessment,
    hardware_native,
)


def _by_precision(caps):
    return {c.precision: c for c in caps}


@pytest.mark.parametrize(
    ("cc", "expected"),
    [
        # Turing (T4): FP16 tensor cores; no native BF16, TF32 or FP8.
        ("7.5", {"fp32": "yes", "fp16": "yes", "bf16": "no", "tf32": "no", "fp8": "no"}),
        # Pascal P100.
        ("6.0", {"fp32": "yes", "fp16": "yes", "bf16": "no", "tf32": "no", "fp8": "no"}),
        # Ampere A100.
        ("8.0", {"fp32": "yes", "fp16": "yes", "bf16": "yes", "tf32": "yes", "fp8": "no"}),
        # Ada (L4, RTX 40xx).
        ("8.9", {"fp32": "yes", "fp16": "yes", "bf16": "yes", "tf32": "yes", "fp8": "yes"}),
        ("5.0", {"fp32": "yes", "fp16": "no", "bf16": "no", "tf32": "no", "fp8": "no"}),
    ],
)
def test_hardware_native_table(cc: str, expected: dict[str, str]) -> None:
    assert {p: hardware_native(cc, p)[0] for p in PRECISIONS} == expected


def test_unknown_compute_capability_is_unknown_for_every_precision() -> None:
    caps = assess_device(0, None, ("fp32", "fp16", "bf16"))
    assert {c.hardware_native for c in caps} == {"unknown"}
    assert {c.assessment for c in caps} == {"unknown"}


def test_without_pytorch_software_support_is_unknown() -> None:
    caps = assess_device(0, "7.5", None)
    assert {c.software_available for c in caps} == {"unknown"}
    assert {c.functional_test for c in caps} == {"not_run"}


def test_untested_native_precision_is_not_claimed_verified() -> None:
    caps = _by_precision(assess_device(0, "7.5", ("fp32", "fp16", "bf16")))
    assert caps["fp16"].assessment == "native_unverified"
    assert caps["bf16"].assessment == "not_native"
    assert caps["bf16"].software_available == "yes"


def test_bf16_working_on_turing_is_fallback_not_native() -> None:
    functional = {"bf16": FunctionalResult("passed", 0.004)}
    caps = _by_precision(assess_device(0, "7.5", ("bf16",), functional))
    bf16 = caps["bf16"]
    assert bf16.assessment == "fallback_verified"
    assert bf16.hardware_native == "no"
    assert any("without native hardware support" in n for n in bf16.notes)


def test_fp8_cast_never_counts_as_compute_verification() -> None:
    passed = FunctionalResult("passed", 0.03)
    assert derive_assessment("yes", passed, "fp8") == "native_unverified"
    assert derive_assessment("no", passed, "fp8") == "not_native"
    caps = _by_precision(assess_device(0, "8.9", ("fp8",), {"fp8": passed}))
    assert any("cast round-trip" in n for n in caps["fp8"].notes)


def test_failed_or_errored_functional_test() -> None:
    assert derive_assessment("yes", FunctionalResult("failed", 0.5), "fp16") == "failed"
    assert derive_assessment("no", FunctionalResult("error", detail="x"), "bf16") == "failed"


def test_verified_native() -> None:
    assert derive_assessment("yes", FunctionalResult("passed", 1e-6), "fp32") == "native_verified"


def test_fp8_cast_pass_is_not_described_as_working_compute() -> None:
    passed = FunctionalResult("passed", 0.035)
    caps = _by_precision(assess_device(0, "7.5", ("fp8",), {"fp8": passed}))
    assert caps["fp8"].assessment == "not_native"
    assert not any("works in software" in n for n in caps["fp8"].notes)
