# OpenVideoLab — Architecture

> **Status: partly implemented.** Implemented: Hardware Detection and the
> Provider Abstraction (Phase 01, validated on Kaggle T4 x2); the Dependency
> Manager for ComfyUI and the ComfyUI adapter's start/health/stop (Phase 02,
> Kaggle validation pending). Everything else
> is a design sketch to guide future phases; it will be refined when
> implemented and may change. Each section states its implementation status.

## 1. Goals and non-goals

**Goals**

- Run open video generation workflows reproducibly on constrained, ephemeral
  cloud GPUs, starting with Kaggle T4-class hardware.
- Keep the core provider-agnostic and free of heavy dependencies.
- Choose runtime settings from *detected* hardware capabilities.
- Treat ComfyUI as an independently maintained upstream engine.

**Non-goals**

- Training models, forking ComfyUI, redistributing weights, operating a hosted
  service, or circumventing provider limits and policies.

## 2. Layered overview

```
┌────────────────────────────────────────────────────────────────────┐
│ Entry points (thin):  provider notebooks · future CLI · Python API │
└───────────────────────────────┬────────────────────────────────────┘
                                │
┌───────────────────────────────▼────────────────────────────────────┐
│ Runtime Manager  — orchestrates a session end to end               │
└──┬──────────┬──────────┬───────────┬───────────┬──────────┬────────┘
   │          │          │           │           │          │
┌──▼───────┐┌─▼────────┐┌▼─────────┐┌▼─────────┐┌▼────────┐┌▼─────────┐
│ Hardware ││Dependency││  Model   ││ Workflow ││ Memory  ││Benchmark │
│Detection ││ Manager  ││ Manager  ││ Manager  ││Optimizer││  Engine  │
└──────────┘└──────────┘└──┬───────┘└──┬───────┘└─────────┘└──────────┘
                           │           │
                     ┌─────▼────┐ ┌────▼───────────────┐
                     │  Model   │ │ ComfyUI Execution  │
                     │ Registry │ │ Adapter            │──► ComfyUI (upstream,
                     └──────────┘ └────────────────────┘    separate process)
┌────────────────────────────────────────────────────────────────────┐
│ Storage Manager · Video Processing                                 │
└────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────┐
│ Provider Abstraction  (Kaggle | Colab | RunPod | Local)            │
│ — the ONLY layer allowed to contain provider-specific knowledge    │
└────────────────────────────────────────────────────────────────────┘
```

**Dependency rule:** core components depend on abstract interfaces
(`Provider`, `ExecutionBackend`, …), never on concrete providers. Provider
adapters depend on the core, not the reverse. Heavy libraries (PyTorch, ComfyUI)
are imported lazily inside the components that need them, so `import
openvideolab` stays lightweight (enforced by a Phase 00 test).

## 3. Proposed package layout

```
src/openvideolab/
├── runtime/        # Runtime Manager, session lifecycle
├── hardware/       # Hardware Detection, capability model
├── providers/      # Provider interface + kaggle/, colab/, runpod/, local/
├── dependencies/   # Dependency Manager (pinned installs, lock records)
├── models/         # Model Registry + Model Manager
├── workflows/      # Workflow Manager (templates, parameter binding)
├── execution/      # ExecutionBackend interface + ComfyUI adapter
├── optimization/   # Memory optimization profiles
├── storage/        # Storage Manager
├── video/          # Video Processing
└── benchmarks/     # Benchmark Engine
```

Implemented today: `hardware/`, `providers/` (`base.py`, `kaggle.py`,
`local.py` as modules rather than subpackages, since each adapter is small),
`dependencies/` (`pins.py`, `requirements.py`, `environment.py`, `source.py`,
`lock.py`), `execution/comfyui.py`, and the entry points `diagnostics.py` and
`runtime.py`. The latter is a single module for now, providing provisioning
and health-check orchestration, not the full Runtime Manager. Other subpackages are created in the phase
that implements them, not before (no placeholder modules with fake code).

## 4. Components

### 4.1 Runtime Manager — *partially implemented (Phase 02: provision + health check in `runtime.py`)*

Coordinates a session: detect provider → probe hardware → select profile →
provision dependencies → resolve models → run workflow → persist outputs →
record benchmark data. Owns session state and a structured, secret-free
session log. Must handle provider session time limits by checkpointing progress
(e.g. completed jobs, downloaded models) through the Storage Manager.

### 4.2 Hardware Detection — *implemented (Phase 01); validated on Kaggle T4 x2*

Produces an immutable, JSON-serializable `HardwareProfile` from actual probes
(`nvidia-smi`, `/proc`, `platform`, optional PyTorch). Nothing is assumed from
the provider's name. Precision support is assessed on three separate axes
(hardware-native from compute capability, software availability, optional
functional test). Methodology, sources, thresholds and schema:
[HARDWARE_DETECTION.md](HARDWARE_DETECTION.md).

Rules:

- Each GPU is reported separately. **Multiple GPUs are never summed into one
  memory pool.** A model either fits on one device, or a model-specific,
  verified multi-GPU strategy is required.
- BF16, FP8 and quantization formats are reported as supported only after a
  capability check. Example: T4 (Turing, compute capability 7.5) has FP16
  tensor cores but no native BF16 or FP8 tensor-core support; the profile must
  reflect this from probes, not from a hard-coded "T4" entry.
- Detection degrades gracefully: missing tools yield "unknown", not crashes.

### 4.3 Provider Abstraction — *partially implemented (Phase 01)*

Encapsulates everything platform-specific: detection, filesystem layout,
persistent vs. ephemeral paths, secret retrieval, session limits.

Implemented in Phase 01 (`openvideolab.providers`):

```python
class Provider(ABC):
    name: str

    # Return detection details (matched signal names, confidence) or None.
    def detect(self, context: DetectionContext) -> ProviderInfo | None: ...

    # Label -> path of locations whose capacity matters on this provider.
    def storage_paths(self) -> dict[str, str]: ...
```

Phase 02 adds `runtime_root() -> str`: where runtime-downloaded code and
environments live (Kaggle: `/tmp/openvideolab`, outside the saved notebook
output; local: the per-user cache directory).

`detect()` replaces the earlier `is_active()` sketch so that detection reports
*which* signals matched and with what confidence. Adapters: `KaggleProvider`
(requires an environment signal and a filesystem signal) and `LocalProvider`
(fallback). Colab and RunPod adapters are planned.

Still proposed, to be added only when a phase needs them:

```python
# PROPOSED — NOT IMPLEMENTED
    def get_secret(self, key: str) -> str | None: ...  # provider secret mechanism
    def session_limits(self) -> SessionLimits: ...     # "unknown" allowed
```

Kaggle facts **observed** in the Phase 01 audit (interactive *GPU T4 x2*
session, 2026-11-27; details in `reports/PHASE_01_HARDWARE_INTELLIGENCE_REPORT.md` §13):
all four environment signals, `/kaggle/input`, `/kaggle/working` and the
`kaggle_secrets` module are present. Also observed: 2 × T4 at 15.0 GiB each,
Python 3.13, preinstalled PyTorch 2.11 with CUDA 13.0, a 30 GiB container
memory limit, and about 19.5 GiB in `/kaggle/working` (same filesystem as
`/kaggle/input`).

Still **documented or assumed, not observed**: that `/kaggle/working` is
persisted and `/kaggle/input` is read-only; Kaggle Secrets for tokens; session
duration limits and GPU quotas; other accelerators; batch sessions.

The Kaggle adapter is the only place such knowledge may live. The core never
imports Kaggle packages.

### 4.4 Dependency Manager — *implemented for ComfyUI (Phase 02); Kaggle validation pending*

Installs runtime dependencies in a pinned, recorded way. Details:
[RUNTIME.md](RUNTIME.md).

- ComfyUI pinned to a release **and** commit SHA (`v0.46.0`), fetched at
  runtime by SHA and verified (never vendored).
- **PyTorch policy (decision):** the provider's preinstalled PyTorch, CUDA
  wheels and companions are reused and *protected*. They are never installed,
  upgraded or removed; this is enforced with a constraints file, a dry-run
  plan check and a before/after comparison.
- Default isolation: a `--system-site-packages` venv, so new packages do not
  modify the provider's base environment.
- Lock record with versions, commit, requirements hash and per-package
  licenses.
- Custom-node allow-list: designed, empty in Phase 02 (custom nodes disabled).

### 4.5 Model Registry — *proposed (Phase 03)*

Declarative, versioned manifest of known models and files:

```yaml
# PROPOSED SCHEMA — NOT IMPLEMENTED
id: wan2.2-ti2v-5b
family: wan2.2
files:
  - role: diffusion_model
    source: huggingface:<repo>/<path>   # exact repo/file to be confirmed
    sha256: <to be recorded>
    size_bytes: <to be recorded>
    format: safetensors
license:
  spdx: <to be confirmed from upstream>
  url: <upstream license URL>
  redistribution: false                 # OpenVideoLab never redistributes weights
requirements:
  min_vram_gb_per_device: <measured, not guessed>
```

The registry includes the **model license registry**: every model, custom node
and third-party component must have its license identified and linked before
it can be used by default. Unknown or restrictive licenses are flagged to the
user.

### 4.6 Model Manager — *proposed (Phase 03)*

Resolves registry entries to local files: checks disk space first, downloads
with resume support from the declared source using user-provided credentials
where needed, verifies checksums, places files where ComfyUI expects them
(e.g. via ComfyUI's `extra_model_paths` configuration rather than modifying
ComfyUI), and caches across runs where the provider allows.

### 4.7 Workflow Manager — *proposed (Phase 04)*

Stores versioned ComfyUI workflows (API format) in `workflows/` with metadata:
required models, required nodes, tunable parameters and their valid ranges.
Binds user parameters (prompt, seed, resolution, frames, steps) and applies
optimization profile overrides, producing a concrete workflow graph.

### 4.8 ComfyUI Execution Adapter — *start/health/stop implemented (Phase 02); submission planned (Phase 04)*

Implemented: `execution.comfyui.ComfyUIServer` (process start on a loopback
address only, readiness through `GET /system_stats`, stop) and
`ComfyUIClient` (standard-library HTTP). The abstract `ExecutionBackend`
protocol below is not introduced yet. It will be extracted when Phase 04 adds
submission, to avoid a speculative abstraction with one implementation.

```python
# PROPOSED INTERFACE — NOT IMPLEMENTED AS A PROTOCOL
class ExecutionBackend(Protocol):
    def start(self, config: BackendConfig) -> None: ...
    def health(self) -> BackendHealth: ...
    def submit(self, graph: WorkflowGraph) -> JobId: ...
    def wait(self, job: JobId, timeout_s: float) -> JobResult: ...
    def stop(self) -> None: ...
```

The ComfyUI implementation launches ComfyUI headless as a separate process
bound to `127.0.0.1`, submits workflows through its HTTP API, tracks progress
and collects outputs. **No external network tunnel is required or created.**
Isolating ComfyUI behind this interface keeps the rest of the system
independent of ComfyUI internals and allows other backends later.

### 4.9 Memory Optimization — *proposed (Phase 05)*

Selects an optimization profile from the `HardwareProfile` and the model's
measured requirements. Candidate levers (each must be validated per model and
hardware): FP16 vs. FP32 precision, weight quantization formats supported by
the installed stack, VAE tiling, model/CPU offloading, attention
implementation choice, resolution/frame-count limits. Offloading increases
system RAM pressure and runtime; profiles must account for available CPU RAM,
not only VRAM. Profiles are data (config files), not hard-coded branches.

### 4.10 Storage Manager — *proposed (Phase 06)*

Distinguishes ephemeral scratch space, cache (models, wheels) and persisted
outputs per provider. Checks disk before large operations, writes outputs with
metadata sidecars (workflow, parameters, seed, versions), and supports
resumable sessions given provider time limits.

### 4.11 Video Processing — *proposed (Phase 06)*

Light post-processing of generated frames/videos: encoding/container selection,
frame-rate handling, concatenation and thumbnails, using FFmpeg where available
(availability detected, not assumed).

### 4.12 Benchmark Engine — *proposed (Phase 05)*

Runs defined workloads and records: hardware profile, software lock record,
workflow and parameters, wall-clock per stage (provisioning, model load,
sampling, decode), peak VRAM per device, peak system RAM, success/failure and
error class. Results are raw data first; summaries are derived. No benchmark
number is published without the raw record that produced it.

## 5. Hardware constraints (initial target)

| Constraint | Design response |
| --- | --- |
| T4-class GPUs, 16 GB VRAM each | Profiles sized per device; offloading/quantization when needed |
| Multi-GPU sessions | Never treated as pooled memory; multi-GPU only with model-specific verified strategies |
| Precision support varies | Precision chosen from probes (e.g. no BF16/FP8 assumption on Turing) |
| Limited CPU RAM | Offloading decisions consider system RAM |
| Limited / ephemeral disk | Disk checks before downloads; caches and outputs placed per provider paths |
| Session duration limits | Checkpointing of progress and outputs; resumable steps |
| Output persistence | Only provider-persisted paths are treated as durable |

Feasibility of Wan 2.2 5B on a single 16 GB T4, and its achievable resolution,
length and speed, is **unknown** until measured.

## 6. Configuration

Layered configuration, later values overriding earlier ones: package defaults →
hardware profile presets (`configs/`) → provider adapter → user config →
explicit call arguments. Secrets are never part of configuration files; they
are fetched at runtime via `Provider.get_secret` or environment variables.

## 7. Licensing and compliance architecture

- OpenVideoLab original code: Apache 2.0.
- ComfyUI, custom nodes, model weights and Python dependencies keep their own
  licenses. They are fetched at runtime by the user's session, not
  redistributed in this repository.
- Before any third-party component is distributed or bundled (e.g. in a
  container image), its license compatibility must be reviewed and documented.
  ComfyUI is understood to be GPL-3.0 licensed; this must be confirmed and its
  implications reviewed before any distribution model that bundles it.
- The Model Registry carries license metadata and surfaces it to users.
- Provider terms of service are respected: no quota/session-limit evasion, no
  required tunnels, no automated account or session cycling.

## 8. Testing strategy

- Pure-Python logic (registry parsing, profile selection, workflow binding)
  is unit-tested on CPU in CI.
- Hardware detection is tested with recorded probe fixtures.
- GPU and provider integration tests are marked (`gpu`, `network`, `slow`) and
  run manually on the target provider, with results captured in phase reports.

## 9. Open design questions

1. Wan 2.2 5B workflow nodes (Phase 04). ComfyUI is pinned to v0.46.0 (Phase 02).
2. ~~Reuse the provider's PyTorch or install a pinned one?~~ Decided in Phase 02:
   reuse and protect.
3. Caching strategy for multi-GB models across Kaggle sessions within policy
   (e.g. user-owned Kaggle datasets/models as inputs), to be evaluated against
   Kaggle terms.
4. Minimum viable memory profile for Wan 2.2 5B on a single T4.
5. Public Python API shape vs. CLI as primary user interface.
