# Development Guide

This guide covers setting up a **development** environment. The only
user-facing functionality so far is hardware diagnostics.

## Requirements

- Git
- Python 3.11 or newer (see the version policy below)
- No GPU is required for current development. Do **not** install PyTorch,
  CUDA, ComfyUI or model weights for development; diagnostics only *probe*
  PyTorch and NVIDIA tools if they are already present.

## Setup

```bash
git clone https://github.com/nolagntn-ship-it/OpenVideoLab.git
cd OpenVideoLab
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

## Everyday commands

```bash
ruff check .            # lint
ruff format .           # format (use --check in CI)
pytest                  # run tests
pytest -m "not gpu"     # skip GPU-only tests (what CI runs)
pytest -m gpu           # real-GPU checks; skipped without PyTorch + CUDA

python -m openvideolab.diagnostics             # hardware/environment summary
python -m openvideolab.diagnostics --output profile.json
python -m openvideolab.runtime --root <dir> provision --dry-run   # needs git + network
```

`runtime provision` refuses to run without a preinstalled PyTorch. This is
intentional: OpenVideoLab never installs PyTorch. Locally it therefore stops
after fetching ComfyUI. The ComfyUI lifecycle tests use a fake ComfyUI script
(`tests/fixtures/fake_comfyui/main.py`) that serves `/system_stats` on
loopback.

Tests use synthetic fixtures (`tests/fixtures/`), a fake command runner and a
fake PyTorch module, so the full non-GPU suite runs without any GPU, PyTorch or
NVIDIA tools.

## Project layout

- `src/openvideolab/` — the Python package (src layout prevents accidentally
  importing the working tree instead of the installed package):
  `hardware/` (platform-independent probes), `providers/` (provider adapters),
  `diagnostics.py` (entry point).
- `tests/` — pytest suite.
- `configs/`, `workflows/`, `notebooks/`, `benchmarks/`, `examples/` —
  reserved for later phases; each contains a README describing its purpose.
- `docs/` — brief, architecture, roadmap, this guide and phase reports.

## Python version policy

`requires-python = ">=3.11"`; CI tests 3.11–3.14.

Rationale:

- **Supported CPython only.** Python 3.10 reached end of life in October 2026
  (per the CPython release schedule); 3.11 is the oldest version still
  receiving security fixes.
- **Provider images.** Kaggle and Colab ship a preinstalled Python that is not
  chosen by the user and is upgraded periodically. The Phase 01 audit
  **observed Python 3.13.16** on Kaggle (2026-11-27), inside the supported
  range. Colab's version has not been observed. Revisit the floor if a
  provider image ever ships an older Python.
- **Ecosystem compatibility.** ComfyUI and current PyTorch releases target
  modern CPython 3.x versions. The exact versions supported by the pinned
  ComfyUI/PyTorch must be verified in Phase 02. This range applies to the
  lightweight `openvideolab` package itself; the GPU runtime may be narrower.
- **Standard library.** 3.11 provides `tomllib` (TOML config parsing without a
  dependency) as well as `X | Y` unions and pattern matching.
- No upper bound is declared: upper caps on `requires-python` cause resolver
  problems. Incompatibilities with new Python versions are handled by CI.

## Dependency policy

- The core package has **no mandatory runtime dependencies** today.
- Heavy AI dependencies are never mandatory core dependencies. They will be
  provisioned at runtime by the Dependency Manager or exposed as optional
  extras.
- Any new dependency requires: a reason, a license check, and a version
  constraint. Prefer the standard library.

## Tooling choices

| Tool | Purpose | Why |
| --- | --- | --- |
| Hatchling | Build backend | Standard PEP 517 backend, simple src-layout support, single-sourced version |
| pytest | Tests | De facto standard, markers for `gpu`/`network`/`slow` |
| Ruff | Lint + format | One fast tool replacing flake8/isort/black; includes security rules (`S`) |
| GitHub Actions | CI | Native to the hosting platform |

## Notebooks

Notebooks are thin entry points; logic lives in the package. Clear outputs
before committing. Never hard-code tokens; use the provider's secret mechanism.

## Phase reports

Each phase ends with `docs/reports/PHASE_XX_<NAME>_REPORT.md` describing what
was done, how it was verified (with actual results), risks, limitations and
the recommended next phase.
