# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project intends to adhere to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) once releases begin.

## [Unreleased]

### Added

- Phase 02 runtime engineering:
  - `openvideolab.dependencies`: ComfyUI pin (v0.46.0 by commit SHA), safe
    requirements parsing, protected-package policy (PyTorch, triton, xformers
    and `nvidia-*` wheels are never installed or changed), `venv` (default)
    and `current` modes, dry-run planning with license metadata, and the
    `comfyui-lock.json` lock record.
  - `openvideolab.execution.comfyui`: loopback-only ComfyUI process start,
    `/system_stats` readiness and health check, stop; custom nodes disabled.
  - `python -m openvideolab.runtime provision|check`.
  - `Provider.runtime_root()` (Kaggle `/tmp/openvideolab`; local user cache).
  - `notebooks/kaggle_comfyui_runtime.ipynb`, `docs/RUNTIME.md`,
    `docs/THIRD_PARTY_LICENSES.md` and the Phase 02 report.
  - Tests with simulated git/pip and a fake ComfyUI server.

- Phase 01 hardware intelligence: `openvideolab.hardware` (serializable
  `HardwareProfile` schema 1.0; probes for OS, Python, CPU, RAM, cgroup memory
  limit, disk, NVIDIA GPUs via `nvidia-smi`, CUDA driver/toolkit, optional
  PyTorch; precision assessment with optional functional tests; conservative
  resource tiers; export sanitization).
- `openvideolab.providers`: `Provider` interface, `KaggleProvider` (multi-signal
  detection) and `LocalProvider` fallback.
- `python -m openvideolab.diagnostics` command-line diagnostics.
- `notebooks/kaggle_hardware_audit.ipynb` Kaggle audit notebook.
- `docs/HARDWARE_DETECTION.md` and the Phase 01 report.
- Fixture-based tests for probes, providers, precision, classification,
  serialization and sanitization; GPU integration test marked `gpu`.

- Real Kaggle *GPU T4 x2* hardware profile archived in
  `docs/reports/data/kaggle_t4x2_2026-11-27.json`. Phase 01 is validated.
- `StorageInfo.same_filesystem_as` flags storage locations that share a
  filesystem, so their free space is never added up. Profile schema is now 1.1.

### Fixed

- A passing FP8 cast round-trip no longer carries the note "works in software",
  which overstated a conversion-only test.

### Changed

- CI uses `actions/checkout@v7` and `actions/setup-python@v7` (Node 24
  runtime; the v4/v5 actions triggered Node 20 deprecation notices).
- Architecture: the provider interface uses `detect()` (signals and confidence)
  instead of the `is_active()` sketch; `get_secret` and `session_limits` remain
  proposed.

### Phase 00

- Phase 00 project foundation: repository structure, Apache 2.0 license,
  README, contribution, conduct and security policies.
- Project brief, proposed architecture, roadmap and development guide in `docs/`.
- Minimal `openvideolab` Python package (src layout) with `pyproject.toml`
  (Hatchling build, pytest and Ruff configuration).
- Foundation tests, GitHub Actions CI workflow (lint + tests), issue and pull
  request templates.
- `CLAUDE.md` engineering rules for AI-assisted development sessions.
- Phase 00 technical report in `docs/reports/`.
