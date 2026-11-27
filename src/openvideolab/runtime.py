"""Runtime provisioning and health check for ComfyUI (Phase 02).

Command line::

    python -m openvideolab.runtime provision [--dry-run] [--mode venv|current] [--root DIR]
    python -m openvideolab.runtime check [--root DIR] [--timeout SECONDS] [--output FILE]

Layout under the runtime root (``--root``, ``$OPENVIDEOLAB_HOME`` or the
provider's default)::

    comfyui/<commit[:12]>/   pinned ComfyUI checkout
    venv/                    virtual environment (mode "venv")
    data/                    ComfyUI base directory (models, input, output, user)
    logs/                    ComfyUI process logs
    constraints.txt          pins for protected packages
    comfyui-lock.json        lock record of the last successful provisioning
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
import time
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from openvideolab.dependencies import environment as envmod
from openvideolab.dependencies.environment import PlannedPackage, ProvisioningError
from openvideolab.dependencies.lock import (
    LOCK_SCHEMA_VERSION,
    PackageRecord,
    RuntimeLock,
    diff_versions,
    read_lock,
)
from openvideolab.dependencies.pins import COMFYUI, SourcePin
from openvideolab.dependencies.requirements import parse_requirement_names
from openvideolab.dependencies.source import ensure_checkout
from openvideolab.execution.comfyui import ComfyUIError, ComfyUIServer, SystemStats
from openvideolab.hardware.commands import CommandRunner, run_command
from openvideolab.hardware.sanitize import sanitize, sanitize_text
from openvideolab.providers import detect_provider

LOCK_FILE = "comfyui-lock.json"
HOME_ENV = "OPENVIDEOLAB_HOME"


def resolve_runtime_root(override: str | None = None, env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if override:
        return Path(override)
    if env.get(HOME_ENV):
        return Path(env[HOME_ENV])
    provider, _ = detect_provider()
    return Path(provider.runtime_root())


def checkout_dir(root: Path, pin: SourcePin = COMFYUI) -> Path:
    return root / "comfyui" / pin.commit[:12]


@dataclass(slots=True)
class ProvisionResult:
    root: str
    dry_run: bool
    planned: list[PlannedPackage]
    lock: RuntimeLock | None = None
    step_seconds: dict[str, float] = field(default_factory=dict)


def provision_comfyui(
    root: Path,
    *,
    mode: str = "venv",
    dry_run: bool = False,
    runner: CommandRunner = run_command,
    base_python: str = sys.executable,
    pin: SourcePin = COMFYUI,
) -> ProvisionResult:
    """Fetch the pinned ComfyUI and install its requirements without touching PyTorch."""
    if mode not in {"venv", "current"}:
        raise ValueError("mode must be 'venv' or 'current'")
    root.mkdir(parents=True, exist_ok=True)
    timings: dict[str, float] = {}

    def timed(name: str, start: float) -> None:
        timings[name] = round(time.monotonic() - start, 2)

    t = time.monotonic()
    checkout = ensure_checkout(checkout_dir(root, pin), pin, runner)
    timed("checkout", t)
    requirements = Path(checkout.path) / "requirements.txt"
    req_text = requirements.read_text(encoding="utf-8")
    required = parse_requirement_names(req_text)

    t = time.monotonic()
    if mode == "venv":
        target = envmod.ensure_venv(root / "venv", base_python, runner)
    else:
        target = envmod.TargetEnvironment(mode="current", python=base_python)
    timed("environment", t)

    before = envmod.installed_packages(target.python, runner)
    protected_before = envmod.protected_versions(before)
    missing = envmod.missing_protected(required, before)
    if missing:
        raise ProvisioningError(
            f"protected packages required by ComfyUI are not installed: {missing}. "
            "OpenVideoLab never installs PyTorch or CUDA packages; use an environment "
            "that provides them (e.g. a Kaggle GPU session)."
        )
    constraints = root / "constraints.txt"
    constraints.write_text(envmod.constraints_text(protected_before), encoding="utf-8")

    t = time.monotonic()
    planned = envmod.plan_install(
        target.python, requirements, constraints, root / "pip-plan.json", runner
    )
    timed("plan", t)
    if dry_run:
        return ProvisionResult(str(root), True, planned, None, timings)

    t = time.monotonic()
    envmod.install(target.python, requirements, constraints, runner)
    timed("install", t)
    after = envmod.installed_packages(target.python, runner)
    protected_after = envmod.protected_versions(after)

    lock = RuntimeLock(
        schema_version=LOCK_SCHEMA_VERSION,
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        comfyui={
            "repository": pin.repository,
            "tag": pin.tag,
            "commit": checkout.commit,
            "license": pin.license,
            "checkout_reused": str(checkout.reused).lower(),
        },
        environment_mode=target.mode,
        python_executable=sanitize_text(target.python),
        python_version=platform.python_version(),
        requirements_sha256=hashlib.sha256(req_text.encode("utf-8")).hexdigest(),
        protected_before=protected_before,
        protected_after=protected_after,
        installed=tuple(PackageRecord(p.name, p.version, p.license) for p in planned),
        changed=diff_versions(before, after),
        step_seconds=timings,
    )
    lock.write(root / LOCK_FILE)
    if not lock.protected_unchanged:
        raise ProvisioningError(
            "protected packages changed during installation: "
            f"{diff_versions(protected_before, protected_after)}"
        )
    return ProvisionResult(str(root), False, planned, lock, timings)


@dataclass(slots=True)
class HealthReport:
    ok: bool
    comfyui_commit: str | None
    expected_version: str
    stats: SystemStats | None
    startup_seconds: float | None
    stop_returncode: int | None
    error: str | None = None
    log_tail: str = ""

    def to_json(self) -> str:
        return json.dumps(sanitize(asdict(self)), indent=2)


def check_comfyui(
    root: Path, *, timeout_s: float = 300.0, extra_args: Sequence[str] = ()
) -> HealthReport:
    """Start the provisioned ComfyUI on loopback, wait for /system_stats, then stop it."""
    lock_path = root / LOCK_FILE
    if not lock_path.exists():
        raise ProvisioningError(f"{lock_path} not found: run 'provision' first")
    lock: dict[str, Any] = read_lock(lock_path)
    commit = lock["comfyui"]["commit"]
    expected = lock["comfyui"]["tag"].lstrip("v")
    if lock["environment_mode"] == "venv":
        python = str(envmod.venv_python(root / "venv"))
    else:
        python = sys.executable
    server = ComfyUIServer(
        python=python,
        comfyui_dir=root / "comfyui" / commit[:12],
        base_directory=root / "data",
        log_path=root / "logs" / f"comfyui-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.log",
        extra_args=extra_args,
    )
    started = time.monotonic()
    stats: SystemStats | None = None
    error: str | None = None
    elapsed: float | None = None
    try:
        server.start()
        stats = server.wait_until_ready(timeout_s)
        elapsed = round(time.monotonic() - started, 2)
    except ComfyUIError as exc:
        error = str(exc)
    finally:
        tail = server.log_tail()
        code = server.stop()
    if stats is not None and stats.comfyui_version != expected:
        error = f"ComfyUI reports version {stats.comfyui_version}, expected {expected}"
    return HealthReport(
        ok=error is None,
        comfyui_commit=commit,
        expected_version=expected,
        stats=stats,
        startup_seconds=elapsed,
        stop_returncode=code,
        error=error,
        log_tail=tail,
    )


def _print(text: str) -> None:
    print(sanitize_text(text))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m openvideolab.runtime")
    parser.add_argument("--root", help=f"runtime root (default: ${HOME_ENV} or provider default)")
    sub = parser.add_subparsers(dest="command", required=True)
    p_prov = sub.add_parser("provision", help="fetch pinned ComfyUI and install its requirements")
    p_prov.add_argument("--dry-run", action="store_true", help="plan only, install nothing")
    p_prov.add_argument("--mode", choices=["venv", "current"], default="venv")
    p_check = sub.add_parser("check", help="start ComfyUI on loopback, health-check, stop")
    p_check.add_argument("--timeout", type=float, default=300.0)
    p_check.add_argument("--output", type=Path, help="write the sanitized health report JSON")
    args = parser.parse_args(argv)

    root = resolve_runtime_root(args.root)
    try:
        if args.command == "provision":
            result = provision_comfyui(root, mode=args.mode, dry_run=args.dry_run)
            _print(f"Runtime root: {root}")
            _print(
                f"{len(result.planned)} package(s) {'planned' if result.dry_run else 'installed'}:"
            )
            for p in result.planned:
                _print(f"  {p.name}=={p.version}  [{p.license or 'license unknown'}]")
            if result.lock is not None:
                _print(f"Protected packages unchanged: {result.lock.protected_unchanged}")
                _print(f"Lock written to {root / LOCK_FILE}")
            _print(f"Step durations (s): {result.step_seconds}")
            return 0
        report = check_comfyui(root, timeout_s=args.timeout)
    except (ProvisioningError, ValueError) as exc:
        _print(f"ERROR: {exc}")
        return 1
    _print(report.to_json())
    if args.output:
        args.output.write_text(report.to_json() + "\n", encoding="utf-8")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
