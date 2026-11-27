"""Hardware diagnostics entry point.

Wires a provider adapter to the platform-independent hardware probes and
produces a sanitized, shareable profile.

Command line::

    python -m openvideolab.diagnostics [--precision-tests] [--no-torch] [--output FILE]
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from openvideolab.hardware import collect_hardware_profile
from openvideolab.hardware.commands import CommandRunner, run_command
from openvideolab.hardware.profile import HardwareProfile
from openvideolab.hardware.sanitize import sanitize_text
from openvideolab.providers import DetectionContext, detect_provider

_GIB = 1024**3


def build_hardware_profile(
    *,
    use_torch: bool = True,
    run_precision_tests: bool = False,
    extra_paths: dict[str, str] | None = None,
    context: DetectionContext | None = None,
    runner: CommandRunner = run_command,
) -> HardwareProfile:
    """Detect the provider, probe the hardware and return a profile."""
    provider, info = detect_provider(context)
    paths = {**provider.storage_paths(), **(extra_paths or {})}
    return collect_hardware_profile(
        info,
        paths,
        runner=runner,
        use_torch=use_torch,
        run_precision_tests=run_precision_tests,
    )


def _gib(value: int | None) -> str:
    return "unknown" if value is None else f"{value / _GIB:.2f} GiB"


def _val(value: object) -> str:
    return "unknown" if value is None else str(value)


def format_summary(profile: HardwareProfile) -> str:
    """Human-readable summary. Values are sanitized like the JSON export."""
    p = profile
    rt = p.runtime
    lines = [
        f"OpenVideoLab hardware profile (schema {p.schema_version}, {p.detected_at})",
        f"Provider      : {p.provider.name} (confidence: {p.provider.confidence})",
        f"OS            : {_val(p.system.os_pretty_name or p.system.os_name)} "
        f"[{_val(p.system.architecture)}], container: {_val(p.system.in_container)}",
        f"Python        : {rt.python.version} ({rt.python.implementation})",
        f"CPU           : {_val(p.cpu.model_name)}; logical {_val(p.cpu.logical_cores)}, "
        f"usable {_val(p.cpu.usable_logical_cores)}, physical {_val(p.cpu.physical_cores)}",
        f"RAM           : total {_gib(p.memory.total_bytes)}, "
        f"available {_gib(p.memory.available_bytes)}, "
        f"cgroup limit {_gib(p.memory.cgroup_limit_bytes) if p.memory.cgroup_limit_bytes else '-'}",
    ]
    for s in p.storage:
        state = f"free {_gib(s.free_bytes)} of {_gib(s.total_bytes)}" if s.exists else "missing"
        if s.same_filesystem_as:
            state += f" (same filesystem as {s.same_filesystem_as})"
        lines.append(f"Disk {s.label:<9}: {s.path} - {state}")
    lines.append(
        f"NVIDIA driver : {_val(rt.cuda.driver_version)} "
        f"(max CUDA {_val(rt.cuda.driver_max_cuda_version)}); "
        f"nvcc {_val(rt.cuda.toolkit_nvcc_version)}"
    )
    t = rt.torch
    if t.installed:
        lines.append(
            f"PyTorch       : {_val(t.version)}, CUDA build {_val(t.cuda_build_version)}, "
            f"CUDA available {_val(t.cuda_available)}, devices {_val(t.device_count)}"
        )
    else:
        lines.append("PyTorch       : not installed")
    lines.append(f"GPUs          : {len(p.gpus)} (listed per device, never pooled)")
    for g in p.gpus:
        lines.append(
            f"  [{g.index}] {_val(g.name)} | CC {_val(g.compute_capability)} "
            f"({_val(g.architecture)}) | VRAM {_gib(g.memory_total_bytes)} total, "
            f"{_gib(g.memory_free_bytes)} free | sources {','.join(g.sources)}"
        )
        for cap in (c for c in p.precision if c.device_index == g.index):
            err = "" if cap.max_relative_error is None else f", err {cap.max_relative_error:.2e}"
            lines.append(
                f"      {cap.precision:<4}: {cap.assessment} (native {cap.hardware_native}, "
                f"software {cap.software_available}, test {cap.functional_test}{err})"
            )
    c = p.classification
    lines.append(f"Tier          : {c.tier} (multi-GPU: {c.multi_gpu}) - {'; '.join(c.rationale)}")
    lines.append(f"                {c.disclaimer}")
    for w in p.warnings:
        lines.append(f"Warning       : {w}")
    for f in p.probe_failures:
        lines.append(f"Probe failure : {f.probe} [{f.kind}] {f.detail}")
    return sanitize_text("\n".join(lines))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m openvideolab.diagnostics",
        description="Detect hardware and runtime environment; print a summary and export JSON.",
    )
    parser.add_argument("--output", type=Path, help="write the sanitized JSON profile to FILE")
    parser.add_argument(
        "--precision-tests",
        action="store_true",
        help="run tiny functional precision checks on each GPU (requires PyTorch with CUDA)",
    )
    parser.add_argument("--no-torch", action="store_true", help="do not import PyTorch")
    parser.add_argument("--json", action="store_true", help="print JSON instead of the summary")
    args = parser.parse_args(argv)

    profile = build_hardware_profile(
        use_torch=not args.no_torch, run_precision_tests=args.precision_tests
    )
    print(profile.to_json() if args.json else format_summary(profile))
    if args.output:
        args.output.write_text(profile.to_json() + "\n", encoding="utf-8")
        print(f"\nProfile written to {sanitize_text(str(args.output))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
