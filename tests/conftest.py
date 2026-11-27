"""Shared test helpers: fixture loading and a fake command runner."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from openvideolab.hardware.commands import CommandResult

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def ok(stdout: str) -> CommandResult:
    return CommandResult(("x",), "ok", stdout=stdout, returncode=0)


NOT_FOUND = CommandResult(("x",), "not_found", detail="not found on PATH")
TIMEOUT = CommandResult(("x",), "timeout", detail="timed out after 15s")


class FakeRunner:
    """Returns canned results keyed by the command's first two arguments.

    Unknown commands report ``not_found``. All calls are recorded.
    """

    def __init__(self, responses: dict[tuple[str, ...], CommandResult] | None = None) -> None:
        self.responses = responses or {}
        self.calls: list[tuple[tuple[str, ...], float]] = []

    def __call__(self, args: Sequence[str], timeout: float) -> CommandResult:
        argv = tuple(args)
        self.calls.append((argv, timeout))
        for length in (2, 1):
            key = argv[:length]
            if key in self.responses:
                return self.responses[key]
        return NOT_FOUND


def smi_query_key(legacy: bool = False) -> tuple[str, str]:
    from openvideolab.hardware.nvidia import GPU_QUERY_FIELDS, LEGACY_GPU_QUERY_FIELDS

    fields = LEGACY_GPU_QUERY_FIELDS if legacy else GPU_QUERY_FIELDS
    return ("nvidia-smi", f"--query-gpu={','.join(fields)}")


def nvidia_runner(csv_fixture: str | None, header: bool = True) -> FakeRunner:
    responses: dict[tuple[str, ...], CommandResult] = {}
    if csv_fixture is not None:
        responses[smi_query_key()] = ok(fixture_text(csv_fixture))
        if header:
            responses[("nvidia-smi",)] = ok(fixture_text("nvidia_smi_header.txt"))
    return FakeRunner(responses)


@pytest.fixture
def no_gpu_runner() -> FakeRunner:
    return FakeRunner()
