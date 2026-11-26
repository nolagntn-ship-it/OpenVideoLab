# CLAUDE.md — Engineering rules for AI-assisted sessions

These rules apply to every Claude Code (or other AI assistant) session working
on OpenVideoLab. They are binding unless the project owner explicitly overrides
them in the conversation.

## Project in one paragraph

OpenVideoLab is an open-source orchestration layer (Python, Apache 2.0) for
running open video generation models on free/affordable cloud GPUs. ComfyUI is
the execution engine and stays an upstream dependency (not forked). Kaggle
T4-class GPUs (16 GB VRAM each) are the initial target; Wan 2.2 5B is the first
model. Read `docs/PROJECT_BRIEF.md`, `docs/ARCHITECTURE.md` and
`docs/ROADMAP.md` before making changes.

## Phases and scope

- Development is **incremental and phase-based** (`docs/ROADMAP.md`). Work only
  on the current phase. Do not start the next phase without explicit approval.
- Every phase ends with a technical report:
  `docs/reports/PHASE_XX_<NAME>_REPORT.md` (summary, changes, decisions,
  validation commands and *actual* results, risks, open questions,
  limitations, next phase, acceptance checklist).
- **No unauthorized architectural changes.** Changes to component boundaries,
  interfaces or the dependency rule in `docs/ARCHITECTURE.md` require owner
  approval and an update of that document.

## Architecture rules

- Modular components with clear interfaces; see `docs/ARCHITECTURE.md`.
- The core package must **never import provider-specific APIs** (e.g. Kaggle)
  — only provider adapters may contain provider knowledge.
- `import openvideolab` must stay lightweight: heavy libraries (torch, ComfyUI,
  diffusers…) are imported lazily inside the components that need them. A test
  enforces this.
- ComfyUI is driven through its API as a separate process bound to localhost.
  Do not patch or vendor ComfyUI. No external network tunnels in the core.
- Never treat multiple GPUs as one memory pool. Never assume BF16, FP8,
  quantization or multi-GPU support — detect and verify.
- Do not create placeholder modules with fake implementations. Create a
  subpackage only in the phase that implements it.
- Prefer the simplest design that works. No speculative abstractions.

## Code and documentation

- English for all code, comments, docs, commit messages.
- Python ≥ 3.11, src layout, type hints on public functions.
- Lint/format with Ruff; test with pytest. Before declaring work done, run:
  `ruff check .`, `ruff format --check .`, `pytest`.
- **Tests before declaring functionality complete.** GPU/network/slow tests
  must use the `gpu`, `network`, `slow` markers.
- Never report a check as passed unless it was actually executed and passed.
  If something could not be verified (no GPU, no network), say so explicitly.
- Never present planned features as implemented in README or docs.

## Dependencies and reproducibility

- Verify every dependency before adding it: purpose, maintenance status,
  license, version constraint. Prefer the standard library.
- No heavy AI dependency (PyTorch, CUDA, ComfyUI, weights) in mandatory core
  dependencies. Never install them locally unless the current phase requires it
  and the owner agreed.
- Pin third-party code (ComfyUI, custom nodes) to explicit versions/commits;
  record checksums of model files. Configurations must be reproducible.
- **Document assumptions explicitly** (in code docstrings, docs, or the phase
  report), and mark which are verified and which are not.

## Benchmarks and claims

- **No fabricated or estimated benchmark numbers.** Only publish measurements
  that were actually run, with hardware, software versions, workflow, settings
  and raw results.
- Do not state that a model "runs on a T4" (or similar) until it has been
  demonstrated and recorded.

## Security

- **Never expose secrets.** Never commit, print or log tokens, API keys,
  `kaggle.json`, `.env` files or credentials. Secrets are read at runtime via
  the provider secret mechanism or environment variables.
- Never commit model weights, generated videos, checkpoints or datasets
  (see `.gitignore`).
- Prefer `safetensors`; treat pickle-based weights and custom nodes as
  untrusted code.

## Licensing and provider compliance

- Original code: Apache 2.0. Third-party models, weights, custom nodes and
  dependencies keep their own licenses; record them (model license registry)
  and review compatibility before distributing anything third-party.
- Respect cloud provider terms of service. Never design or implement
  mechanisms to bypass GPU quotas, session limits, network restrictions or
  platform policies.

## Git

- Do not commit or push unless the project owner explicitly asks.
- Never force push. Never rewrite published history.
- Never modify global Git configuration.
- Use Conventional Commits; keep `CHANGELOG.md` (*Unreleased*) up to date.
