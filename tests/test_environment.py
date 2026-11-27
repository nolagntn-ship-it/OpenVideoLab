import json
from pathlib import Path

import pytest

from conftest import FakeRunner, ok
from openvideolab.dependencies import environment as env
from openvideolab.dependencies.environment import ProvisioningError
from openvideolab.hardware.commands import CommandResult

KAGGLE_LIKE = {
    "torch": "2.11.0+cu130",
    "torchvision": "0.26.0+cu130",
    "triton": "3.6.0",
    "nvidia-cublas-cu13": "13.0.0.19",
    "numpy": "2.1.3",
}


@pytest.mark.parametrize(
    ("name", "protected"),
    [
        ("torch", True),
        ("Torch", True),
        ("torchvision", True),
        ("triton", True),
        ("xformers", True),
        ("nvidia-cudnn-cu13", True),
        ("nvidia_nccl_cu13", True),
        ("torchsde", False),
        ("numpy", False),
    ],
)
def test_is_protected(name: str, protected: bool) -> None:
    assert env.is_protected(name) is protected


def test_protected_versions_and_constraints() -> None:
    protected = env.protected_versions(KAGGLE_LIKE)
    assert "numpy" not in protected
    text = env.constraints_text(protected)
    assert "torch==2.11.0+cu130\n" in text
    assert "nvidia-cublas-cu13==13.0.0.19\n" in text
    assert text.count("\n") == 4


def test_missing_protected() -> None:
    required = ["torch", "torchvision", "numpy", "einops"]
    assert env.missing_protected(required, KAGGLE_LIKE) == []
    assert env.missing_protected(required, {"numpy": "2.1.3"}) == ["torch", "torchvision"]


def test_installed_packages_parses_pip_list() -> None:
    rows = [{"name": "Torch", "version": "2.11.0"}, {"name": "typing_extensions", "version": "4"}]
    runner = FakeRunner({("py", "-m"): ok(json.dumps(rows))})
    assert env.installed_packages("py", runner) == {"torch": "2.11.0", "typing-extensions": "4"}


def test_installed_packages_errors() -> None:
    with pytest.raises(ProvisioningError):
        env.installed_packages("py", FakeRunner({("py", "-m"): ok("not json")}))
    with pytest.raises(ProvisioningError):
        env.installed_packages("py", FakeRunner())  # python not found


def _report(*entries: dict) -> str:
    return json.dumps({"version": "1", "install": [{"metadata": m} for m in entries]})


def test_parse_pip_report_licenses() -> None:
    planned = env.parse_pip_report(
        _report(
            {"name": "einops", "version": "0.8.1", "license_expression": "MIT"},
            {
                "name": "kornia",
                "version": "0.8",
                "classifier": ["License :: OSI Approved :: Apache Software License"],
            },
            {"name": "mystery", "version": "1.0"},
        )
    )
    by_name = {p.name: p for p in planned}
    assert by_name["einops"].license == "MIT"
    assert by_name["kornia"].license == "Apache Software License"
    assert by_name["mystery"].license is None


def test_parse_pip_report_rejects_garbage() -> None:
    with pytest.raises(ProvisioningError):
        env.parse_pip_report("{}")


def _plan_runner(report_path: Path, report: str) -> FakeRunner:
    class Runner(FakeRunner):
        def __call__(self, args, timeout):
            self.calls.append((tuple(args), timeout))
            report_path.write_text(report, encoding="utf-8")
            return ok("")

    return Runner()


def test_plan_install_returns_packages(tmp_path: Path) -> None:
    report_path = tmp_path / "plan.json"
    runner = _plan_runner(report_path, _report({"name": "einops", "version": "0.8.1"}))
    planned = env.plan_install("py", tmp_path / "r.txt", tmp_path / "c.txt", report_path, runner)
    assert [p.name for p in planned] == ["einops"]
    args = runner.calls[0][0]
    assert "--dry-run" in args
    assert "-c" in args


def test_plan_install_refuses_protected_changes(tmp_path: Path) -> None:
    report_path = tmp_path / "plan.json"
    runner = _plan_runner(report_path, _report({"name": "torch", "version": "2.12.0"}))
    with pytest.raises(ProvisioningError, match="protected"):
        env.plan_install("py", tmp_path / "r.txt", tmp_path / "c.txt", report_path, runner)


def test_install_failure_is_reported(tmp_path: Path) -> None:
    failed = CommandResult(("py",), "failed", returncode=1, detail="exit code 1: no matching dist")
    with pytest.raises(ProvisioningError, match="pip install failed"):
        env.install("py", tmp_path / "r", tmp_path / "c", FakeRunner({("py", "-m"): failed}))


def test_venv_creation_failure_suggests_current_mode(tmp_path: Path) -> None:
    failed = CommandResult(("py",), "failed", returncode=1, detail="ensurepip is not available")
    with pytest.raises(ProvisioningError, match="mode 'current'"):
        env.ensure_venv(tmp_path / "venv", "py", FakeRunner({("py", "-m"): failed}))


def test_existing_venv_is_reused(tmp_path: Path) -> None:
    python = env.venv_python(tmp_path / "venv")
    python.parent.mkdir(parents=True)
    python.write_text("")
    runner = FakeRunner()
    target = env.ensure_venv(tmp_path / "venv", "py", runner)
    assert target.mode == "venv"
    assert runner.calls == []
