from pathlib import Path

import pytest

from conftest import ok
from openvideolab.dependencies.environment import ProvisioningError
from openvideolab.dependencies.pins import COMFYUI, SourcePin
from openvideolab.dependencies.source import ensure_checkout
from openvideolab.hardware.commands import CommandResult

PIN = SourcePin("X", "https://example.invalid/x.git", "v1", "a" * 40, "MIT", "test")


class FakeGit:
    """Simulates git; ``head`` is what rev-parse reports, ``dirty`` drives status."""

    def __init__(self, head: str = PIN.commit, dirty: str = "", fail: str | None = None) -> None:
        self.head, self.dirty, self.fail = head, dirty, fail
        self.calls: list[tuple[str, ...]] = []

    def __call__(self, args, timeout):
        argv = tuple(args)
        self.calls.append(argv)
        sub = argv[3] if argv[1] == "-C" else argv[1]
        if sub == self.fail:
            return CommandResult(argv, "failed", returncode=128, detail="fatal: simulated")
        if sub == "init":
            Path(argv[-1], ".git").mkdir(parents=True)
        if sub == "rev-parse":
            return ok(self.head + "\n")
        if sub == "status":
            return ok(self.dirty)
        return ok("")


def test_fresh_checkout_fetches_pinned_commit(tmp_path: Path) -> None:
    git = FakeGit()
    result = ensure_checkout(tmp_path / "src", PIN, git)
    assert result.commit == PIN.commit
    assert not result.reused
    fetch = next(c for c in git.calls if "fetch" in c)
    assert fetch[-1] == PIN.commit  # fetched by SHA, not by tag
    assert fetch[fetch.index("--depth") : fetch.index("--depth") + 2] == ("--depth", "1")


def test_fresh_checkout_verifies_head(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="expected"):
        ensure_checkout(tmp_path / "src", PIN, FakeGit(head="b" * 40))


def test_fetch_failure_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="git fetch failed"):
        ensure_checkout(tmp_path / "src", PIN, FakeGit(fail="fetch"))


def _existing(tmp_path: Path) -> Path:
    dest = tmp_path / "src"
    (dest / ".git").mkdir(parents=True)
    return dest


def test_existing_clean_checkout_is_reused(tmp_path: Path) -> None:
    git = FakeGit()
    result = ensure_checkout(_existing(tmp_path), PIN, git)
    assert result.reused
    assert not any("fetch" in c for c in git.calls)


def test_existing_checkout_at_other_commit_is_not_touched(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="remove it"):
        ensure_checkout(_existing(tmp_path), PIN, FakeGit(head="c" * 40))


def test_dirty_checkout_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ProvisioningError, match="local modifications"):
        ensure_checkout(_existing(tmp_path), PIN, FakeGit(dirty=" M main.py\n"))


def test_non_git_directory_is_refused(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    with pytest.raises(ProvisioningError, match="not a git checkout"):
        ensure_checkout(tmp_path / "src", PIN, FakeGit())


def test_comfyui_pin_is_a_full_sha() -> None:
    assert len(COMFYUI.commit) == 40
    assert all(c in "0123456789abcdef" for c in COMFYUI.commit)
    assert COMFYUI.repository.startswith("https://github.com/")
