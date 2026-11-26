# OpenVideoLab — Project Brief

| Item                     | Value                                                    |
| ------------------------ | -------------------------------------------------------- |
| Project                  | OpenVideoLab                                             |
| Tagline                  | Generate AI videos. Own your workflow.                   |
| Repository               | https://github.com/nolagntn-ship-it/OpenVideoLab (public) |
| License (original code)  | Apache License 2.0                                       |
| Primary language         | Python                                                   |
| Initial execution platform | Kaggle notebooks (NVIDIA T4-class, 16 GB VRAM per GPU) |
| Execution engine         | ComfyUI (upstream dependency, not forked)                |
| Initial target model     | Wan 2.2 5B                                               |
| Current phase            | Phase 00 — Project Foundation                            |

## Purpose

OpenVideoLab is an open-source orchestration layer that makes open-weight AI
video generation models practical on free and affordable cloud GPUs. It handles
the parts that are repetitive, fragile and hardware-sensitive — environment
detection, dependency provisioning, model management, workflow execution,
memory optimization, storage and benchmarking — while delegating actual
inference to ComfyUI and the upstream model implementations.

## In scope

- Detecting the runtime environment and hardware capabilities.
- Abstracting execution providers (Kaggle first; Colab, RunPod and local GPUs
  later).
- Reproducible, pinned provisioning of ComfyUI and reviewed custom nodes.
- A model registry (sources, checksums, sizes, licenses) and model manager.
- Versioned ComfyUI workflow templates and headless execution.
- Hardware-driven memory optimization profiles.
- Output storage, persistence and light video post-processing.
- A benchmark engine producing reproducible, honest measurements.

## Out of scope

- Training or fine-tuning a new foundation video model.
- Forking or re-implementing ComfyUI.
- Redistributing model weights.
- Any mechanism that bypasses GPU quotas, session limits, network restrictions
  or the terms of service of a cloud provider.
- A hosted service. OpenVideoLab runs in the user's own environment.

## Target users

- Creators and researchers without a high-end local GPU.
- Developers who want a reproducible, scriptable video generation pipeline.
- Contributors interested in optimizing open video models for constrained
  hardware.

## Success criteria (project level)

1. A user can run a pinned Wan 2.2 5B workflow on a Kaggle T4 session from a
   thin notebook, with hardware-appropriate settings chosen automatically.
2. Every published performance number is reproducible from recorded settings.
3. Every third-party component used has its license recorded.
4. Adding a new provider requires implementing an adapter, not changing the core.

Whether criterion 1 is achievable on a 16 GB T4, and with which trade-offs
(resolution, frame count, offloading, quantization), is an open technical
question to be answered by measurement in Phases 04–05.

## Guiding constraints

- English for code and documentation.
- Incremental, phase-based development with a technical report per phase.
- Lightweight core package; heavy dependencies provisioned at runtime.
- Assumptions are documented and verified, not silently relied upon.
