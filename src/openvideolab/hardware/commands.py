"""Safe execution of fixed system diagnostic commands.

Commands are passed as argument lists (never through a shell), resolved to an
absolute executable path, and always run with a timeout. Failures are returned
as data instead of raised, so callers can record them and continue.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass

DEFAULT_TIMEOUT_S = 10.0
_MAX_DETAIL_CHARS = 300


@dataclass(frozen=True, slots=True)
class CommandResult:
    args: tuple[str, ...]
    #: "ok", "not_found", "timeout", "failed" (non-zero exit) or "error".
    status: str
    stdout: str = ""
    stderr: str = ""
    returncode: int | None = None
    detail: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "ok"


#: Signature of a command runner; tests substitute a fake implementation.
CommandRunner = Callable[[Sequence[str], float], CommandResult]


def failure_kind(status: str) -> str:
    """Map a command status to a ``ProbeFailure.kind``."""
    return "command_failed" if status == "failed" else status


def _short(text: str) -> str:
    text = text.strip()
    return text if len(text) <= _MAX_DETAIL_CHARS else text[:_MAX_DETAIL_CHARS] + "..."


def run_command(args: Sequence[str], timeout: float = DEFAULT_TIMEOUT_S) -> CommandResult:
    """Run a diagnostic command given as an argument list.

    A plain string is rejected to rule out shell-style command construction.
    """
    if isinstance(args, str) or not args or not all(isinstance(a, str) for a in args):
        raise TypeError("args must be a non-empty sequence of strings, not a command string")
    argv = tuple(args)
    executable = shutil.which(argv[0])
    if executable is None:
        return CommandResult(argv, "not_found", detail=f"{argv[0]} not found on PATH")
    try:
        # Fixed argument list, resolved executable, no shell: not untrusted input.
        proc = subprocess.run(  # noqa: S603
            [executable, *argv[1:]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return CommandResult(argv, "timeout", detail=f"timed out after {timeout:g}s")
    except OSError as exc:
        return CommandResult(argv, "error", detail=f"{type(exc).__name__}: {_short(str(exc))}")
    if proc.returncode != 0:
        return CommandResult(
            argv,
            "failed",
            stdout=proc.stdout,
            stderr=proc.stderr,
            returncode=proc.returncode,
            detail=f"exit code {proc.returncode}: {_short(proc.stderr or proc.stdout)}",
        )
    return CommandResult(argv, "ok", stdout=proc.stdout, stderr=proc.stderr, returncode=0)
