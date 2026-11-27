"""Lock record: what was provisioned, from where, and what changed."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from openvideolab.hardware.sanitize import sanitize

LOCK_SCHEMA_VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class PackageRecord:
    name: str
    version: str
    license: str | None = None


@dataclass(frozen=True, slots=True)
class RuntimeLock:
    schema_version: str
    created_at: str
    comfyui: dict[str, str]
    #: "venv" or "current".
    environment_mode: str
    python_executable: str
    python_version: str
    requirements_sha256: str
    #: Protected packages (PyTorch family, CUDA wheels) before and after.
    protected_before: dict[str, str]
    protected_after: dict[str, str]
    #: Packages pip planned to install, with license metadata from the index.
    installed: tuple[PackageRecord, ...]
    #: Packages whose version differs between before and after (name -> [old, new]).
    changed: dict[str, list[str | None]]
    #: Wall-clock seconds per step in this run (observations, not benchmarks).
    step_seconds: dict[str, float] = field(default_factory=dict)

    @property
    def protected_unchanged(self) -> bool:
        return self.protected_before == self.protected_after

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["protected_unchanged"] = self.protected_unchanged
        return data

    def to_json(self) -> str:
        return json.dumps(sanitize(self.to_dict()), indent=2)

    def write(self, path: Path) -> None:
        path.write_text(self.to_json() + "\n", encoding="utf-8")


def read_lock(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def diff_versions(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str | None]]:
    names = sorted(set(before) | set(after))
    return {n: [before.get(n), after.get(n)] for n in names if before.get(n) != after.get(n)}
