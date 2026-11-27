"""Local machine provider: the fallback when no specific provider is detected."""

from __future__ import annotations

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

    def storage_paths(self) -> dict[str, str]:
        return {"cwd": str(Path.cwd()), "temp": tempfile.gettempdir()}
