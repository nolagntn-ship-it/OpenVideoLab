import sys

import pytest

from openvideolab.hardware.commands import failure_kind, run_command


def test_rejects_command_strings() -> None:
    with pytest.raises(TypeError):
        run_command("nvidia-smi --query-gpu=name")  # type: ignore[arg-type]


def test_rejects_empty_args() -> None:
    with pytest.raises(TypeError):
        run_command([])


def test_missing_executable_is_reported_not_raised() -> None:
    result = run_command(["openvideolab-no-such-binary-xyz"])
    assert result.status == "not_found"
    assert not result.ok


def test_successful_command() -> None:
    result = run_command([sys.executable, "-c", "print('hello')"])
    assert result.ok
    assert result.stdout.strip() == "hello"


def test_nonzero_exit_is_failed() -> None:
    result = run_command([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert result.status == "failed"
    assert result.returncode == 3
    assert failure_kind(result.status) == "command_failed"


def test_timeout_is_reported() -> None:
    result = run_command([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.5)
    assert result.status == "timeout"
