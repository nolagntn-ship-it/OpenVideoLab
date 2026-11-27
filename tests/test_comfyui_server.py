"""ComfyUI launcher: argument safety, response parsing and a real process lifecycle
against a fake ComfyUI (no PyTorch, no network beyond loopback)."""

import sys
from pathlib import Path

import pytest

from conftest import FIXTURES
from openvideolab.execution.comfyui import (
    ComfyUIClient,
    ComfyUIError,
    ComfyUIServer,
    build_launch_args,
    find_free_port,
    parse_system_stats,
    require_loopback,
)

FAKE_DIR = FIXTURES / "fake_comfyui"


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.10", "example.com", ""])  # noqa: S104
def test_non_loopback_hosts_are_refused(host: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        require_loopback(host)
    with pytest.raises(ValueError):
        ComfyUIClient(host, 8188)


def test_launch_args_are_safe_by_default() -> None:
    args = build_launch_args(host="127.0.0.1", port=8190, base_directory="/tmp/x")  # noqa: S108
    assert args[:5] == ["main.py", "--listen", "127.0.0.1", "--port", "8190"]
    assert "--disable-all-custom-nodes" in args
    assert "--disable-auto-launch" in args


@pytest.mark.parametrize("flag", ["--listen", "--listen=0.0.0.0", "--port", "--enable-manager"])
def test_forbidden_extra_flags(flag: str) -> None:
    with pytest.raises(ValueError, match="not allowed"):
        build_launch_args(host="127.0.0.1", port=1, base_directory="x", extra_args=[flag])


def test_allowed_extra_flags_pass_through() -> None:
    args = build_launch_args(host="127.0.0.1", port=1, base_directory="x", extra_args=["--cpu"])
    assert args[-1] == "--cpu"


def test_parse_system_stats_tolerates_missing_fields() -> None:
    stats = parse_system_stats({"system": {"comfyui_version": "0.46.0"}, "devices": [{"name": 3}]})
    assert stats.comfyui_version == "0.46.0"
    assert stats.ram_total is None
    assert stats.devices[0].name is None
    with pytest.raises(ComfyUIError):
        parse_system_stats(["not", "a", "dict"])


def test_find_free_port_is_loopback_only() -> None:
    assert 0 < find_free_port() < 65536
    with pytest.raises(ValueError):
        find_free_port("0.0.0.0")  # noqa: S104


def _server(tmp_path: Path) -> ComfyUIServer:
    return ComfyUIServer(
        python=sys.executable,
        comfyui_dir=FAKE_DIR,
        base_directory=tmp_path / "data",
        log_path=tmp_path / "logs" / "comfyui.log",
    )


def test_real_lifecycle_start_ready_stop(tmp_path: Path) -> None:
    with _server(tmp_path) as server:
        stats = server.wait_until_ready(timeout_s=30, poll_s=0.2)
        assert server.running
        assert stats.comfyui_version == "0.46.0"
        assert stats.devices[0].type == "cuda"
    assert not server.running
    assert "fake ComfyUI starting" in (tmp_path / "logs" / "comfyui.log").read_text()


def test_crash_during_startup_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_COMFY_EXIT", "3")
    server = _server(tmp_path)
    server.start()
    try:
        with pytest.raises(ComfyUIError, match="exited with code 3") as info:
            server.wait_until_ready(timeout_s=30, poll_s=0.2)
        assert "crashing on purpose" in str(info.value)
    finally:
        server.stop()


def test_startup_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_COMFY_DELAY", "30")
    server = _server(tmp_path)
    server.start()
    try:
        with pytest.raises(ComfyUIError, match="not ready after"):
            server.wait_until_ready(timeout_s=1.0, poll_s=0.2)
    finally:
        assert server.stop(timeout_s=10) is not None
    assert not server.running


def test_stop_is_idempotent(tmp_path: Path) -> None:
    server = _server(tmp_path)
    assert server.stop() is None
    with pytest.raises(ComfyUIError):
        server.wait_until_ready(timeout_s=1)
