"""Local machine provider: the fallback when no specific provider is detected."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from openvideolab.hardware.profile import ProviderInfo
from openvideolab.providers.base import DetectionContext, Provider


class LocalProvider(Provider):
    name = "local"

    def detect(self, context: DetectionContext) -> ProviderInfo:
        return ProviderInfo(
            name=self.name,
            confidence="fallback",
            signals=("no specific provider detected",),
        )

    def runtime_root(self) -> str:
        """Per-user cache directory (``%LOCALAPPDATA%`` on Windows, XDG cache otherwise)."""
        if os.name == "nt" and os.environ.get("LOCALAPPDATA"):
            base = Path(os.environ["LOCALAPPDATA"])
        elif os.environ.get("XDG_CACHE_HOME"):
            base = Path(os.environ["XDG_CACHE_HOME"])
        else:
            base = Path.home() / ".cache"
        return str(base / "openvideolab")

    def storage_paths(self) -> dict[str, str]:
        return {"cwd": str(Path.cwd()), "temp": tempfile.gettempdir()}
