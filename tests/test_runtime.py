"""End-to-end provisioning and health check with simulated git/pip and a fake ComfyUI."""

import json
import shutil
from pathlib import Path

import pytest

from conftest import FIXTURES, ok
from openvideolab import runtime
from openvideolab.dependencies.environment import ProvisioningError
from openvideolab.dependencies.pins import COMFYUI
from openvideolab.hardware.commands import CommandResult

REQUIREMENTS = "torch\ntorchvision\neinops\nnumpy>=1.25.0\n"
BASE = {"torch": "2.11.0+cu130", "torchvision": "0.26.0+cu130", "numpy": "2.1.3"}


class Simulator:
    """Scripted git + venv + pip behaviour for provisioning tests."""

    def __init__(self, *, installed=None, plan=None, after=None) -> None:
        self.installed = dict(BASE if installed is None else installed)
        self.plan = (
            plan
            if plan is not None
            else [{"name": "einops", "version": "0.8.1", "license_expression": "MIT"}]
        )
        self.after = after
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, args, timeout):
        argv = tuple(args)
        self.calls.append(argv)
        if argv[0] == "git":
            sub = argv[3] if argv[1] == "-C" else argv[1]
            if sub == "init":
                Path(argv[-1], ".git").mkdir(parents=True)
                (Path(argv[-1]) / "requirements.txt").write_text(REQUIREMENTS)
            if sub == "rev-parse":
                return ok(COMFYUI.commit)
            return ok("")
        if argv[1:3] == ("-m", "venv"):
            return ok("")
        if "list" in argv:
            return ok(json.dumps([{"name": n, "version": v} for n, v in self.installed.items()]))
        if "--dry-run" in argv:
            report = argv[argv.index("--report") + 1]
            Path(report).write_text(json.dumps({"install": [{"metadata": m} for m in self.plan]}))
            return ok("")
        if "install" in argv:
            self.installed = (
                dict(self.after)
                if self.after is not None
                else {
                    **self.installed,
                    **{m["name"]: m["version"] for m in self.plan},
                }
            )
            return ok("")
        return CommandResult(argv, "not_found")


def test_dry_run_plans_without_installing(tmp_path: Path) -> None:
    sim = Simulator()
    result = runtime.provision_comfyui(tmp_path, dry_run=True, runner=sim, base_python="py")
    assert result.dry_run
    assert [p.name for p in result.planned] == ["einops"]
    assert result.lock is None
    assert not any("install" in c and "--dry-run" not in c for c in sim.calls if "pip" in c)
    constraints = (tmp_path / "constraints.txt").read_text()
    assert "torch==2.11.0+cu130" in constraints
    assert "numpy" not in constraints


def test_full_provisioning_writes_lock(tmp_path: Path) -> None:
    result = runtime.provision_comfyui(tmp_path, runner=Simulator(), base_python="py")
    lock = json.loads((tmp_path / runtime.LOCK_FILE).read_text())
    assert result.lock is not None
    assert lock["protected_unchanged"] is True
    assert lock["comfyui"]["commit"] == COMFYUI.commit
    assert lock["comfyui"]["license"] == "GPL-3.0"
    assert lock["environment_mode"] == "venv"
    assert lock["installed"] == [{"name": "einops", "version": "0.8.1", "license": "MIT"}]
    assert lock["changed"] == {"einops": [None, "0.8.1"]}
    assert set(lock["step_seconds"]) == {"checkout", "environment", "plan", "install"}


def test_current_mode_does_not_create_venv(tmp_path: Path) -> None:
    sim = Simulator()
    runtime.provision_comfyui(tmp_path, mode="current", runner=sim, base_python="py")
    assert not any(c[1:3] == ("-m", "venv") for c in sim.calls)


def test_missing_pytorch_is_refused(tmp_path: Path) -> None:
    sim = Simulator(installed={"numpy": "2.1.3"})
    with pytest.raises(ProvisioningError, match="never installs PyTorch"):
        runtime.provision_comfyui(tmp_path, runner=sim, base_python="py")
    assert not any("--dry-run" in c for c in sim.calls)


def test_plan_touching_torch_is_refused(tmp_path: Path) -> None:
    sim = Simulator(plan=[{"name": "torch", "version": "2.12.0"}])
    with pytest.raises(ProvisioningError, match="protected"):
        runtime.provision_comfyui(tmp_path, runner=sim, base_python="py")


def test_protected_change_after_install_is_detected(tmp_path: Path) -> None:
    sim = Simulator(after={**BASE, "torch": "2.12.0", "einops": "0.8.1"})
    with pytest.raises(ProvisioningError, match="changed during installation"):
        runtime.provision_comfyui(tmp_path, runner=sim, base_python="py")
    lock = json.loads((tmp_path / runtime.LOCK_FILE).read_text())
    assert lock["protected_unchanged"] is False


def test_invalid_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        runtime.provision_comfyui(tmp_path, mode="system", runner=Simulator())


def _provisioned_root(tmp_path: Path) -> Path:
    """A runtime root whose 'checkout' is the fake ComfyUI, in 'current' mode."""
    runtime.provision_comfyui(tmp_path, mode="current", runner=Simulator(), base_python="py")
    target = runtime.checkout_dir(tmp_path)
    shutil.copy(FIXTURES / "fake_comfyui" / "main.py", target / "main.py")
    return tmp_path


def test_check_runs_health_check_and_stops(tmp_path: Path) -> None:
    report = runtime.check_comfyui(_provisioned_root(tmp_path), timeout_s=30)
    assert report.ok, report.error
    assert report.stats is not None
    assert report.stats.comfyui_version == "0.46.0"
    assert report.startup_seconds is not None
    assert report.stop_returncode is not None
    data = json.loads(report.to_json())
    assert data["expected_version"] == "0.46.0"


def test_check_detects_version_mismatch(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_COMFY_VERSION", "0.45.0")
    report = runtime.check_comfyui(_provisioned_root(tmp_path), timeout_s=30)
    assert not report.ok
    assert "expected 0.46.0" in (report.error or "")


def test_check_reports_crash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_COMFY_EXIT", "2")
    report = runtime.check_comfyui(_provisioned_root(tmp_path), timeout_s=30)
    assert not report.ok
    assert "exited with code 2" in (report.error or "")


def test_check_requires_provisioning(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="provision"):
        runtime.check_comfyui(tmp_path)


def test_runtime_root_resolution(tmp_path: Path) -> None:
    assert runtime.resolve_runtime_root(str(tmp_path)) == tmp_path
    assert runtime.resolve_runtime_root(None, {"OPENVIDEOLAB_HOME": "/x"}) == Path("/x")
    assert runtime.resolve_runtime_root(None, {}).name == "openvideolab"


def test_cli_dry_run_error_path(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # Real tools: without a matching checkout or PyTorch the CLI fails cleanly.
    (tmp_path / "comfyui" / COMFYUI.commit[:12]).mkdir(parents=True)
    code = runtime.main(["--root", str(tmp_path), "provision", "--dry-run"])
    assert code == 1
    assert "ERROR:" in capsys.readouterr().out
