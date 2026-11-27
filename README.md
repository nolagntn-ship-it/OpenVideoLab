# OpenVideoLab

**Generate AI videos. Own your workflow.**

> **Status: Phase 02 — Runtime Engineering (pending Kaggle validation).**
> OpenVideoLab does not generate videos yet. It provides hardware diagnostics
> and pinned ComfyUI provisioning with a local health check. Everything described under *Planned
> capabilities* is planned, not implemented.

---

## Overview

OpenVideoLab is an open-source infrastructure project that aims to make modern
open-weight AI video generation models usable on free and affordable cloud
GPUs, starting with Kaggle notebooks.

It is **not** a new foundation model and **not** a fork of ComfyUI. OpenVideoLab
is an orchestration layer: it is intended to install, configure, optimize and
drive existing open tools — with [ComfyUI](https://github.com/comfyanonymous/ComfyUI)
as the execution engine — in a reproducible, hardware-aware way.

The first target model is **Wan 2.2 5B**, and the first target hardware is the
NVIDIA T4-class GPU (16 GB VRAM) available on Kaggle.

## Problem statement

Open video generation models are increasingly capable, but running them is hard
for anyone without a high-end local GPU:

- Setup is fragile: drivers, PyTorch/CUDA versions, ComfyUI, custom nodes and
  model files must line up exactly.
- Free and low-cost GPUs (for example T4-class cards) have limited VRAM, short
  sessions and ephemeral storage, so default configurations often fail.
- Each notebook or tutorial reinvents installation and tuning, with little
  reproducibility and little clarity about licensing.
- Benchmarks are often anecdotal, making it difficult to know what actually
  works on a given machine.

## Mission

Provide a modular, transparent and reproducible layer that lets anyone run open
video generation workflows on accessible hardware — while respecting upstream
projects, model licenses and cloud provider terms of service.

## Core architectural principles

1. **Orchestrate, don't fork.** ComfyUI and model code remain independently
   maintained upstream dependencies.
2. **Provider-agnostic core.** The core package never depends on Kaggle-specific
   APIs; providers (Kaggle, Colab, RunPod, local) are adapters.
3. **Hardware-aware by detection, not assumption.** Capabilities such as BF16,
   FP8, quantization support or multi-GPU execution are probed, never assumed.
4. **Lightweight core.** Heavy dependencies (PyTorch, CUDA, ComfyUI, weights)
   are provisioned at runtime and are never mandatory package dependencies.
5. **Reproducible.** Versions of ComfyUI, custom nodes, models and workflows are
   pinned and recorded.
6. **Evidence-based.** Performance claims come only from documented, repeatable
   benchmarks.
7. **License- and policy-aware.** Third-party licenses are tracked; platform
   quotas and policies are respected, never circumvented.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full design.

## Planned capabilities

Implemented (Phase 01, validated by tests and on a real Kaggle T4 x2 session):

- Hardware and environment detection: per-GPU model, VRAM and compute
  capability, CPU, RAM, disk, Python/PyTorch/CUDA versions, precision support
  assessment, sanitized JSON export. See
  [docs/HARDWARE_DETECTION.md](docs/HARDWARE_DETECTION.md).
- Provider detection for Kaggle and local machines.

Implemented (Phase 02, validated by tests; real Kaggle validation pending):

- Pinned ComfyUI provisioning (v0.46.0, verified by commit SHA). The
  provider's PyTorch is never reinstalled, packages are installed into an
  isolated environment, and a lock record with licenses is written.
- ComfyUI start, health check and stop on a loopback address only. See
  [docs/RUNTIME.md](docs/RUNTIME.md).

Not implemented yet:

- Colab and RunPod provider adapters.
- Reviewed custom nodes (none allowed yet).
- A model registry with checksums and license metadata.
- Model download, caching and placement management.
- Versioned ComfyUI workflow templates, starting with Wan 2.2 5B.
- Headless workflow execution through the ComfyUI API.
- Memory optimization profiles (precision, offloading, quantization, tiling)
  chosen from detected hardware.
- Output storage and basic video post-processing.
- A benchmark engine producing reproducible, reportable measurements.

## Target execution platforms

| Platform          | Status                       |
| ----------------- | ---------------------------- |
| Kaggle (T4-class) | Initial target — not yet supported |
| Google Colab      | Future                       |
| RunPod            | Future                       |
| Local NVIDIA GPU  | Future                       |

## Initial roadmap

| Phase | Focus                                              | Status      |
| ----- | -------------------------------------------------- | ----------- |
| 00    | Project foundation                                 | Complete    |
| 01    | Hardware intelligence (hardware/environment detection) | Complete    |
| 02    | Runtime engineering (ComfyUI provisioning/control) | Pending Kaggle validation |
| 03    | Model registry and model management                | Planned     |
| 04    | Workflow execution — first Wan 2.2 5B run on Kaggle | Planned     |
| 05    | Memory optimization and benchmark engine           | Planned     |
| 06    | Storage, persistence and video processing          | Planned     |
| 07    | Additional providers                               | Planned     |

Details: [docs/ROADMAP.md](docs/ROADMAP.md).

## Current development status

- Phases 00 (foundation) and 01 (hardware intelligence) are complete. Phase 01
  was validated on a real Kaggle GPU T4 x2 session.
- User-facing tools: `python -m openvideolab.diagnostics`,
  `python -m openvideolab.runtime`, and the Kaggle notebooks
  [kaggle_hardware_audit.ipynb](notebooks/kaggle_hardware_audit.ipynb) and
  [kaggle_comfyui_runtime.ipynb](notebooks/kaggle_comfyui_runtime.ipynb).
- Phase 02 (runtime engineering) awaits validation on a Kaggle GPU session.
- The package is not published on PyPI. There is no video generation.
- Contributors can set up a development environment as described in
  [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Contributing

Contributions are welcome once the foundation is in place. Please read:

- [CONTRIBUTING.md](CONTRIBUTING.md) — workflow and conventions
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community standards
- [SECURITY.md](SECURITY.md) — how to report vulnerabilities

## License

OpenVideoLab's original source code is licensed under the
[Apache License 2.0](LICENSE).

## Disclaimers

- **Experimental software.** OpenVideoLab is in early development. Interfaces,
  behavior and documentation will change without notice. Nothing here is
  production-ready.
- **Third-party licenses.** ComfyUI, custom nodes, model weights (including
  Wan 2.2) and other dependencies are distributed under their own licenses,
  which may differ from Apache 2.0 and may restrict use. OpenVideoLab does not
  redistribute model weights. You are responsible for reviewing and complying
  with the license of every model and component you use.
- **Generated content.** You are responsible for how you use generated media
  and for complying with applicable laws and model usage policies.
- **Cloud providers.** OpenVideoLab is not affiliated with Kaggle, Google,
  RunPod, NVIDIA, the ComfyUI project or any model publisher. Use of any cloud
  platform must comply with its terms of service; OpenVideoLab does not and
  will not provide mechanisms to bypass quotas, session limits, network
  restrictions or platform policies.
- **No performance guarantees.** No performance figures are published until
  they are backed by reproducible benchmarks.
