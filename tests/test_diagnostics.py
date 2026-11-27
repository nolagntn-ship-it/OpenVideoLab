import json
from pathlib import Path

import pytest

from conftest import nvidia_runner
from openvideolab import diagnostics
from openvideolab.diagnostics import build_hardware_profile, format_summary
from openvideolab.providers import DetectionContext


def kaggle_context() -> DetectionContext:
    return DetectionContext(
        env={"KAGGLE_KERNEL_RUN_TYPE": "Interactive", "KAGGLE_URL_BASE": "x"},
        path_exists=lambda p: p.as_posix() in {"/kaggle/input", "/kaggle/working"},
        module_exists=lambda m: False,
    )


def test_build_profile_on_simulated_kaggle() -> None:
    profile = build_hardware_profile(
        use_torch=False,
        context=kaggle_context(),
        runner=nvidia_runner("nvidia_smi_t4_dual.csv"),
    )
    assert profile.provider.name == "kaggle"
    assert {s.label for s in profile.storage} == {"working", "input", "temp"}
    assert len(profile.gpus) == 2
    summary = format_summary(profile)
    assert "Provider      : kaggle" in summary
    assert "[0] Tesla T4" in summary
    assert "[1] Tesla T4" in summary
    assert "never pooled" in summary


def test_cli_writes_sanitized_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "profile.json"
    assert diagnostics.main(["--no-torch", "--output", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["schema_version"]
    printed = capsys.readouterr().out
    assert "OpenVideoLab hardware profile" in printed
    home = str(Path.home())
    assert home not in out.read_text(encoding="utf-8")
    assert home not in printed
