"""Provider abstraction.

A provider adapter is the only place where knowledge of a specific execution
platform (Kaggle, Colab, RunPod, local machine) may live. The core receives
the adapter's results as plain data (:class:`ProviderInfo`, storage paths).

Implemented: detection, storage locations (Phase 01) and the runtime root
where downloaded dependencies live (Phase 02). Secrets access and
session-limit handling are deferred to the phases that need them.
"""

from __future__ import annotations

import importlib.util
import os
from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from openvideolab.hardware.profile import ProviderInfo


def _module_exists(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True)
class DetectionContext:
    """Inputs for provider detection, injectable for tests.

    Detection only checks whether environment variables are *present*; their
    values are not stored (except allow-listed, non-sensitive ones).
    """

    env: Mapping[str, str]
    path_exists: Callable[[Path], bool] = Path.exists
    module_exists: Callable[[str], bool] = _module_exists

    @classmethod
    def from_environment(cls) -> DetectionContext:
        return cls(env=os.environ)


class Provider(ABC):
    #: Stable identifier, e.g. "kaggle" or "local".
    name: str

    @abstractmethod
    def detect(self, context: DetectionContext) -> ProviderInfo | None:
        """Return detection details if this provider is active, else ``None``."""

    @abstractmethod
    def storage_paths(self) -> dict[str, str]:
        """Label -> path of locations whose capacity matters on this provider."""

    @abstractmethod
    def runtime_root(self) -> str:
        """Directory for runtime-downloaded code and environments (e.g. ComfyUI).

        Must not be a location the provider publishes or persists as user
        output, so that third-party code is never saved with results.
        """
