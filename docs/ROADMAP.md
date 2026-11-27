# OpenVideoLab — Roadmap

This roadmap is a plan, not a commitment. Each phase ends with a technical
report in `docs/reports/` and must meet its acceptance criteria before the next
phase begins. Scope may be adjusted based on measured results.

| Phase | Name | Status |
| --- | --- | --- |
| 00 | Project foundation | Complete |
| 01 | Hardware intelligence (hardware and environment detection) | Complete (validated on Kaggle T4 x2) |
| 02 | Runtime engineering (ComfyUI provisioning and control) | Implemented — pending Kaggle validation |
| 03 | Model registry and model management | Planned |
| 04 | Workflow execution — first Wan 2.2 5B run | Planned |
| 05 | Memory optimization and benchmark engine | Planned |
| 06 | Storage, persistence and video processing | Planned |
| 07 | Additional providers | Planned |

## Phase 00 — Project foundation

Repository structure, license, governance documents, architecture, roadmap,
development tooling (pyproject, Ruff, pytest, CI), `CLAUDE.md`.
No video generation.

## Phase 01 — Hardware intelligence

- `HardwareProfile` data model and probes (GPU count/model/VRAM per device,
  compute capability, driver, CPU, RAM, disk, Python/PyTorch/CUDA, precision
  support), JSON export with sanitization.
- `Provider` interface; Kaggle and Local detection adapters.
- Kaggle audit notebook (`notebooks/kaggle_hardware_audit.ipynb`).
- Verification on a real Kaggle GPU session of the Kaggle assumptions listed in
  `ARCHITECTURE.md` §4.3, recorded in the phase report.
- Exit: a capability report runs on CPU-only machines, local GPU (if available)
  and Kaggle T4, with tests using fixtures. **Status:** complete. A real Kaggle
  T4 x2 profile was obtained on 2026-11-27 and reviewed (see the Phase 01
  report).

## Phase 02 — Runtime engineering (ComfyUI provisioning and control)

- Pinned, headless ComfyUI installation at runtime; lock record output.
- Decision on reusing vs. installing PyTorch on Kaggle, based on measurement.
  **Decided:** reuse and protect the preinstalled PyTorch (Phase 01 observed
  2.11.0+cu130 on Kaggle).
- ComfyUI process lifecycle and health check (localhost only, no tunnels).
- License review of ComfyUI and each allowed custom node
  (`docs/THIRD_PARTY_LICENSES.md`; no custom nodes are allowed yet).
- **Status:** implemented and tested without GPU; real Kaggle run pending
  (`notebooks/kaggle_comfyui_runtime.ipynb`).

## Phase 03 — Model registry and model management

- Registry schema and the model license registry.
- Wan 2.2 5B entry: exact files, checksums, sizes and license confirmed from
  upstream sources.
- Download with resume, checksum verification, disk-space checks, placement via
  ComfyUI model path configuration; tokens retrieved via provider secrets.

## Phase 04 — Workflow execution: first Wan 2.2 5B run

- Versioned Wan 2.2 5B workflow template and parameter binding.
- ComfyUI execution adapter: submit, monitor, collect outputs.
- Thin Kaggle notebook as entry point.
- Exit: a documented, reproducible generation on Kaggle T4 (or a documented
  finding that it is not feasible with the tested settings).

## Phase 05 — Memory optimization and benchmark engine

- Benchmark engine with raw result records.
- Optimization profiles (precision, offloading, quantization, tiling) validated
  by measurement on T4-class hardware.
- First published benchmark results, with full reproduction details.

## Phase 06 — Storage, persistence and video processing

- Provider-aware output persistence and metadata sidecars.
- Handling of session time limits (resumable jobs).
- Video encoding and basic post-processing.

## Phase 07 — Additional providers

- Colab, local NVIDIA GPU and RunPod adapters, each verified against the
  provider's documentation and terms of service.

## Later candidates (unscheduled)

- Additional models (subject to license review and hardware feasibility).
- A command-line interface.
- Verified multi-GPU strategies for specific models.
