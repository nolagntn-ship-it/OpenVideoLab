"""Execution provider adapters (Kaggle, local; Colab and RunPod planned)."""

from __future__ import annotations

from dataclasses import replace

from openvideolab.hardware.profile import ProviderInfo
from openvideolab.providers.base import DetectionContext, Provider
from openvideolab.providers.kaggle import KaggleProvider
from openvideolab.providers.kaggle import match_signals as kaggle_signals
from openvideolab.providers.local import LocalProvider

__all__ = [
    "DetectionContext",
    "KaggleProvider",
    "LocalProvider",
    "Provider",
    "detect_provider",
]

#: Specific providers, checked in order. LocalProvider is the fallback.
#: Future adapters (ColabProvider, RunPodProvider) are added here.
SPECIFIC_PROVIDERS: tuple[type[Provider], ...] = (KaggleProvider,)


def detect_provider(context: DetectionContext | None = None) -> tuple[Provider, ProviderInfo]:
    """Return the active provider and its detection details."""
    context = context or DetectionContext.from_environment()
    for provider_cls in SPECIFIC_PROVIDERS:
        provider = provider_cls()
        info = provider.detect(context)
        if info is not None:
            return provider, info

    local = LocalProvider()
    info = local.detect(context)
    env, paths, modules = kaggle_signals(context)
    if env or paths or modules:
        partial = [*env, *paths, *modules]
        info = replace(
            info,
            notes=(f"partial Kaggle signals ignored (need env + path): {', '.join(partial)}",),
        )
    return local, info
