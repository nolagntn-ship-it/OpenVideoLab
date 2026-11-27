"""Kaggle Notebooks provider adapter.

Detection signals (none is relied upon alone):

=========================  ===========  ============================================
Signal                     Category     Reliability
=========================  ===========  ============================================
``KAGGLE_KERNEL_RUN_TYPE``  environment  Widely observed in Kaggle kernels; unverified
                                         by official documentation.
``KAGGLE_URL_BASE``         environment  Observed; unverified.
``KAGGLE_DATA_PROXY_URL``   environment  Observed; unverified.
``KAGGLE_KERNEL_INTEGRATIONS``  environment  Observed; unverified.
``/kaggle/input``           filesystem   Documented location of attached datasets.
``/kaggle/working``         filesystem   Documented output directory of notebooks.
``kaggle_secrets`` module   package      Kaggle's preinstalled secrets client; may
                                         change between image versions.
=========================  ===========  ============================================

Rule: Kaggle is detected only if at least one environment signal **and** at
least one filesystem signal match. Confidence is "high" when two or more
environment signals and a filesystem signal match, otherwise "medium". A
partial match is reported as a note on the fallback provider, not as Kaggle.

Only the *names* of matched signals are recorded. The single value kept is the
run type, and only if it is a plain word (e.g. "Interactive", "Batch").

These signals must be confirmed by the Phase 01 audit on a real Kaggle session.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

from openvideolab.hardware.profile import ProviderInfo
from openvideolab.providers.base import DetectionContext, Provider

ENV_SIGNALS: tuple[str, ...] = (
    "KAGGLE_KERNEL_RUN_TYPE",
    "KAGGLE_URL_BASE",
    "KAGGLE_DATA_PROXY_URL",
    "KAGGLE_KERNEL_INTEGRATIONS",
)
PATH_SIGNALS: tuple[str, ...] = ("/kaggle/input", "/kaggle/working")
MODULE_SIGNALS: tuple[str, ...] = ("kaggle_secrets",)

KAGGLE_WORKING = "/kaggle/working"
KAGGLE_INPUT = "/kaggle/input"
_SAFE_RUN_TYPE = re.compile(r"[A-Za-z]{1,32}")


def match_signals(context: DetectionContext) -> tuple[list[str], list[str], list[str]]:
    env = [name for name in ENV_SIGNALS if name in context.env]
    paths = [p for p in PATH_SIGNALS if context.path_exists(Path(p))]
    modules = [m for m in MODULE_SIGNALS if context.module_exists(m)]
    return env, paths, modules


class KaggleProvider(Provider):
    name = "kaggle"

    def detect(self, context: DetectionContext) -> ProviderInfo | None:
        env, paths, modules = match_signals(context)
        if not env or not paths:
            return None
        details: dict[str, str] = {}
        run_type = context.env.get("KAGGLE_KERNEL_RUN_TYPE", "")
        if _SAFE_RUN_TYPE.fullmatch(run_type):
            details["run_type"] = run_type
        confidence = "high" if len(env) >= 2 else "medium"
        return ProviderInfo(
            name=self.name,
            confidence=confidence,
            signals=tuple(
                [f"env:{n}" for n in env]
                + [f"path:{p}" for p in paths]
                + [f"module:{m}" for m in modules]
            ),
            details=details,
        )

    def runtime_root(self) -> str:
        # Not /kaggle/working: that directory is saved as notebook output.
        return str(Path(tempfile.gettempdir()) / "openvideolab")

    def storage_paths(self) -> dict[str, str]:
        return {
            "working": KAGGLE_WORKING,
            "input": KAGGLE_INPUT,
            "temp": tempfile.gettempdir(),
        }
