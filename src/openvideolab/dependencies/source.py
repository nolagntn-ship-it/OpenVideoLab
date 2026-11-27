"""Fetch a pinned upstream source tree with git, verified by commit SHA."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from openvideolab.dependencies.environment import ProvisioningError
from openvideolab.dependencies.pins import SourcePin
from openvideolab.hardware.commands import CommandRunner

GIT_TIMEOUT_S = 60.0
GIT_FETCH_TIMEOUT_S = 600.0


@dataclass(frozen=True, slots=True)
class Checkout:
    path: str
    commit: str
    reused: bool


def _git(runner: CommandRunner, args: list[str], timeout: float = GIT_TIMEOUT_S) -> str:
    result = runner(["git", *args], timeout)
    if not result.ok:
        subcommand = args[2] if args[:1] == ["-C"] else args[0]
        raise ProvisioningError(f"git {subcommand} failed ({result.status}: {result.detail})")
    return result.stdout.strip()


def ensure_checkout(dest: Path, pin: SourcePin, runner: CommandRunner) -> Checkout:
    """Make ``dest`` a clean checkout of ``pin.commit``.

    An existing directory is reused only if it is a clean checkout of exactly
    the pinned commit. Anything else is reported, never deleted.
    """
    if dest.exists():
        if not (dest / ".git").exists():
            raise ProvisioningError(f"{dest} exists and is not a git checkout; not touching it")
        head = _git(runner, ["-C", str(dest), "rev-parse", "HEAD"])
        if head != pin.commit:
            raise ProvisioningError(
                f"{dest} is at {head[:12]}, expected {pin.commit[:12]}; remove it to re-fetch"
            )
        if _git(runner, ["-C", str(dest), "status", "--porcelain"]):
            raise ProvisioningError(f"{dest} has local modifications; remove it to re-fetch")
        return Checkout(str(dest), head, reused=True)

    dest.parent.mkdir(parents=True, exist_ok=True)
    _git(runner, ["init", "--quiet", str(dest)])
    _git(runner, ["-C", str(dest), "remote", "add", "origin", pin.repository])
    _git(
        runner,
        ["-C", str(dest), "fetch", "--quiet", "--depth", "1", "origin", pin.commit],
        GIT_FETCH_TIMEOUT_S,
    )
    _git(runner, ["-C", str(dest), "checkout", "--quiet", "--detach", "FETCH_HEAD"])
    head = _git(runner, ["-C", str(dest), "rev-parse", "HEAD"])
    if head != pin.commit:
        raise ProvisioningError(f"checked out {head[:12]}, expected {pin.commit[:12]}")
    return Checkout(str(dest), head, reused=False)
