"""Target Python environment for ComfyUI and protected package handling.

Policy (Phase 02 decision): OpenVideoLab never installs, upgrades or removes
PyTorch, its companion packages or the CUDA libraries shipped as Python wheels.
It reuses what the provider preinstalled. Every pip operation receives a
constraints file pinning the installed versions of those packages, and the
versions are compared before and after installation.

Default mode ``venv`` creates a virtual environment with
``--system-site-packages``: the provider's PyTorch stays visible, while every
package OpenVideoLab adds lands inside the venv and the base environment is
left untouched. Mode ``current`` installs into the running interpreter and must
be requested explicitly.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from openvideolab.dependencies.requirements import normalize_name
from openvideolab.hardware.commands import CommandRunner

PROTECTED_PACKAGES: frozenset[str] = frozenset(
    {"torch", "torchvision", "torchaudio", "triton", "xformers"}
)
PIP_LIST_TIMEOUT_S = 120.0
VENV_TIMEOUT_S = 300.0
PIP_PLAN_TIMEOUT_S = 900.0
PIP_INSTALL_TIMEOUT_S = 1800.0
_PIP_FLAGS = ("--disable-pip-version-check", "--no-input")


class ProvisioningError(RuntimeError):
    """A provisioning step failed or would violate the dependency policy."""


@dataclass(frozen=True, slots=True)
class TargetEnvironment:
    #: "venv" or "current".
    mode: str
    python: str


@dataclass(frozen=True, slots=True)
class PlannedPackage:
    name: str
    version: str
    license: str | None


def is_protected(name: str) -> bool:
    norm = normalize_name(name)
    return norm in PROTECTED_PACKAGES or norm.startswith("nvidia-")


def venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def ensure_venv(venv_dir: Path, base_python: str, runner: CommandRunner) -> TargetEnvironment:
    python = venv_python(venv_dir)
    if not python.exists():
        result = runner(
            [base_python, "-m", "venv", "--system-site-packages", str(venv_dir)], VENV_TIMEOUT_S
        )
        if not result.ok:
            raise ProvisioningError(
                f"could not create virtual environment ({result.status}: {result.detail}). "
                "Re-run with mode 'current' to install into the running interpreter."
            )
    return TargetEnvironment(mode="venv", python=str(python))


def installed_packages(python: str, runner: CommandRunner) -> dict[str, str]:
    """Normalized name -> version of every distribution visible to ``python``."""
    result = runner([python, "-m", "pip", "list", "--format=json", *_PIP_FLAGS], PIP_LIST_TIMEOUT_S)
    if not result.ok:
        raise ProvisioningError(f"pip list failed ({result.status}: {result.detail})")
    try:
        rows = json.loads(result.stdout)
        return {normalize_name(r["name"]): str(r["version"]) for r in rows}
    except (ValueError, KeyError, TypeError) as exc:
        raise ProvisioningError(f"unexpected pip list output: {exc}") from exc


def protected_versions(installed: Mapping[str, str]) -> dict[str, str]:
    return {name: v for name, v in sorted(installed.items()) if is_protected(name)}


def missing_protected(required: Iterable[str], installed: Mapping[str, str]) -> list[str]:
    """Protected packages the requirements need but the environment lacks."""
    return sorted({n for n in required if is_protected(n) and n not in installed})


def constraints_text(protected: Mapping[str, str]) -> str:
    return "".join(f"{name}=={version}\n" for name, version in sorted(protected.items()))


def _license_of(metadata: Mapping[str, object]) -> str | None:
    expression = metadata.get("license_expression")
    if isinstance(expression, str) and expression.strip():
        return expression.strip()
    classifiers = metadata.get("classifier") or []
    if isinstance(classifiers, list):
        found = [c.split("::")[-1].strip() for c in classifiers if str(c).startswith("License ::")]
        if found:
            return "; ".join(found)
    text = metadata.get("license")
    if isinstance(text, str) and text.strip():
        first_line = text.strip().splitlines()[0]
        return first_line[:80]
    return None


def parse_pip_report(text: str) -> list[PlannedPackage]:
    """Parse ``pip install --dry-run --report`` JSON into planned installs."""
    try:
        report = json.loads(text)
        entries = report["install"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ProvisioningError(f"unexpected pip report: {exc}") from exc
    planned = []
    for entry in entries:
        metadata = entry.get("metadata", {})
        planned.append(
            PlannedPackage(
                name=normalize_name(str(metadata.get("name", "?"))),
                version=str(metadata.get("version", "?")),
                license=_license_of(metadata),
            )
        )
    return sorted(planned, key=lambda p: p.name)


def plan_install(
    python: str,
    requirements: Path,
    constraints: Path,
    report_path: Path,
    runner: CommandRunner,
) -> list[PlannedPackage]:
    result = runner(
        [
            python,
            "-m",
            "pip",
            "install",
            "--dry-run",
            "--quiet",
            *_PIP_FLAGS,
            "--report",
            str(report_path),
            "-r",
            str(requirements),
            "-c",
            str(constraints),
        ],
        PIP_PLAN_TIMEOUT_S,
    )
    if not result.ok:
        raise ProvisioningError(f"pip dry-run failed ({result.status}: {result.detail})")
    try:
        text = report_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ProvisioningError(f"pip report not written: {exc}") from exc
    planned = parse_pip_report(text)
    touched = [p.name for p in planned if is_protected(p.name)]
    if touched:
        raise ProvisioningError(
            f"refusing to install: plan would change protected packages {touched}"
        )
    return planned


def install(python: str, requirements: Path, constraints: Path, runner: CommandRunner) -> None:
    result = runner(
        [
            python,
            "-m",
            "pip",
            "install",
            "--quiet",
            "--progress-bar",
            "off",
            *_PIP_FLAGS,
            "-r",
            str(requirements),
            "-c",
            str(constraints),
        ],
        PIP_INSTALL_TIMEOUT_S,
    )
    if not result.ok:
        raise ProvisioningError(f"pip install failed ({result.status}: {result.detail})")
