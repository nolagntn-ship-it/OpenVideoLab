# Phase 00 — Project Foundation: Technical Report

| Item | Value |
| --- | --- |
| Phase | 00 — Project Foundation |
| Date | 2026-11-27 |
| Branch | `main` (no commits; all work uncommitted, pending owner review) |
| Package version | `0.1.0.dev0` |
| Status | Complete, pending owner review |

## 1. Executive summary

Phase 00 set up the foundation of OpenVideoLab: the repository structure,
the Apache 2.0 license (canonical text), community and security policies, the
project brief, a proposed component architecture, a phased roadmap, a
development guide, a minimal src-layout Python package with no runtime
dependencies, pytest/Ruff configuration, a GitHub Actions CI workflow, issue/PR
templates and the `CLAUDE.md` engineering rules.

No video generation, provider, model or runtime functionality was implemented,
and no heavy dependency (PyTorch, CUDA, ComfyUI, model weights) was installed.
All local checks (lint, format, tests on Python 3.11 and 3.14, package build,
ignore rules, secret scan) were run and passed. Nothing was committed or pushed.

## 2. Initial repository state

Inspected before any change:

- Working directory contained only `.git/` (no files).
- Branch `main`, **no commits**, clean status.
- Remote `origin` → `https://github.com/nolagntn-ship-it/OpenVideoLab.git`
  (fetch/push).
- Local toolchain: Python 3.11.9 (default `python`), Python 3.14.5 (via `py`),
  pip 26.3, pytest 9.2.0 installed globally; Ruff and uv not installed; GitHub
  CLI present.
- Git configuration was read but **not modified** (neither global nor local).

## 3. Files created and modified

No pre-existing files were modified (the repository was empty). Created:

| Path | Purpose |
| --- | --- |
| `LICENSE` | Canonical Apache 2.0 text from apache.org (SHA-256 `cfc7749b…3d30`, 202 lines, unmodified) |
| `README.md` | Overview, problem, mission, principles, planned capabilities, platforms, roadmap, status, contributing, license, disclaimers |
| `CONTRIBUTING.md` | Workflow, commit convention, engineering rules, inbound licensing (Apache 2.0 §5) |
| `CODE_OF_CONDUCT.md` | Adopts Contributor Covenant 2.1 by reference; reporting via GitHub |
| `SECURITY.md` | Private vulnerability reporting, security principles |
| `CHANGELOG.md` | Keep a Changelog format, *Unreleased* entry |
| `CLAUDE.md` | Engineering rules for AI-assisted sessions |
| `pyproject.toml` | Metadata, Hatchling build, `dev` extra, pytest, Ruff |
| `.gitignore` | Secrets, weights, media, datasets, checkpoints, deps, runtime, IDE |
| `.gitattributes` | LF normalization; binary formats *(addition, see §4)* |
| `.editorconfig` | Editor conventions |
| `.github/workflows/ci.yml` | Lint + format check + tests (Python 3.11–3.14) |
| `.github/ISSUE_TEMPLATE/{bug_report,feature_request,config}.yml` | Issue forms |
| `.github/pull_request_template.md` | PR checklist *(addition)* |
| `docs/PROJECT_BRIEF.md` | Scope, out-of-scope, users, success criteria |
| `docs/ARCHITECTURE.md` | Proposed architecture of the 12 components, constraints, compliance |
| `docs/ROADMAP.md` | Phases 00–07 |
| `docs/DEVELOPMENT.md` | Dev setup, Python version policy, dependency policy, tooling |
| `docs/reports/PHASE_00_FOUNDATION_REPORT.md` | This report |
| `src/openvideolab/__init__.py` | Package docstring and `__version__` only |
| `tests/test_package.py` | 3 foundation tests |
| `configs/`, `notebooks/`, `workflows/`, `benchmarks/`, `examples/` `README.md` | Explain each reserved directory (used instead of `.gitkeep`) |

Local, untracked and Git-ignored: `.venv/` (dev environment), `.pytest_cache/`,
`.ruff_cache/`.

## 4. Architecture decisions

1. **Orchestration layer, ComfyUI as upstream process.** ComfyUI is installed
   at runtime, pinned, run headless on `127.0.0.1` and driven via its HTTP API
   behind an `ExecutionBackend` interface. Not vendored, not forked, no tunnels.
2. **Provider abstraction with a strict dependency rule.** Only provider
   adapters contain platform knowledge; the core never imports Kaggle APIs.
3. **Detection over assumption.** A `HardwareProfile` built from probes;
   per-GPU reporting; no pooling of multi-GPU memory; BF16/FP8/quantization
   only after verification.
4. **Lightweight core.** Zero runtime dependencies; heavy libraries imported
   lazily; enforced by `test_import_does_not_pull_heavy_dependencies`.
5. **Model Registry includes the model license registry** (license metadata
   for every model, node and third-party component).
6. **Subpackages created only when implemented.** The proposed package layout
   is documented; no placeholder modules with fake code were created.
7. **Justified structural additions:** `.gitattributes` (consistent LF endings
   across Windows/Linux contributors, since the contributor's OS should not
   matter), `.github/pull_request_template.md`, and README files in reserved
   directories instead of empty `.gitkeep` files (they also document purpose).
8. **`.gitignore` anchoring:** directory patterns such as `models/`,
   `runtime/` and `data/` are anchored to the repo root (`/models/`) so they do
   not accidentally ignore future source subpackages like
   `src/openvideolab/models/` or `src/openvideolab/runtime/` (verified, §7).
   `secrets.*` was narrowed to `secrets.{json,yaml,yml,toml}` for the same
   reason (a future `providers/secrets.py` must stay tracked).
9. **Code of Conduct by reference.** The Contributor Covenant 2.1 is adopted by
   link with a short original summary, rather than copying the full text.

## 5. Development environment

- **Python range `>=3.11`, CI 3.11–3.14.** Python 3.10 reached end of life in
  October 2026; 3.11 is the oldest supported CPython and is believed to match
  recent Kaggle images (unverified, see §9). Full rationale in
  `docs/DEVELOPMENT.md`. An initial draft used `>=3.10`; it was raised during
  this phase once the EOL date was taken into account.
- **Build:** Hatchling ≥ 1.27 (needed for PEP 639 `license = "Apache-2.0"` +
  `license-files`); version single-sourced from `src/openvideolab/__init__.py`.
- **Dev extra:** `pytest>=8.0`, `ruff>=0.6`. Installed versions in the local
  venv: pytest 9.2.0, Ruff 0.17.6.
- **Ruff:** line length 100, target py311, rule sets E, W, F, I, B, UP, SIM,
  C4, PTH, RUF, S (bandit); `S101` allowed in tests; formatter with LF endings.
  Note: Ruff 0.17 also formats Python code blocks inside Markdown files.
- **Pytest:** `testpaths = ["tests"]`, strict markers/config, markers `gpu`,
  `network`, `slow`.
- Nothing heavy installed: the local `.venv` contains only openvideolab
  (editable), pytest, ruff and their small dependencies (colorama, iniconfig,
  packaging, pluggy, Pygments).

## 6. Validation procedures

All run locally on Windows 11, from the repository root:

| # | Check | Command |
| --- | --- | --- |
| V1 | TOML validity | `python -c "import tomllib; tomllib.load(open('pyproject.toml','rb'))"` |
| V2 | Editable install | `.venv/Scripts/python -m pip install -e ".[dev]"` |
| V3 | Lint | `ruff check .` |
| V4 | Format | `ruff format --check .` |
| V5 | Tests (3.11) | `python -m pytest` and `pytest -m "not gpu"` |
| V6 | Tests (3.14) | Same suite in a throwaway venv outside the repo |
| V7 | Import | `python -c "import openvideolab"`; checked `torch` not in `sys.modules` |
| V8 | Build | `pip wheel . --no-deps`; inspected wheel contents and METADATA |
| V9 | YAML validity | `yaml.safe_load` over `.github/**/*.yml` |
| V10 | Ignore rules | `git check-ignore` over 16 representative paths |
| V11 | Secret scan | Regex scan of all untracked candidate files for token/key/private-key patterns and personal e-mail |
| V12 | Large files | Size scan for files > 100 kB |
| V13 | Docs consistency | Relative Markdown link check; grep for stale version references |
| V14 | Git state | `git status --short -uall`, `git status --ignored` |

## 7. Actual test results

| # | Result |
| --- | --- |
| V1 | Pass: parsed, `requires-python = ">=3.11"` |
| V2 | Pass |
| V3 | Pass: `All checks passed!` |
| V4 | **Failed at first**, then passed. Ruff reformatted a Python sketch in `docs/ARCHITECTURE.md` (long inline comments). Block rewritten; re-run: `17 files already formatted` |
| V5 | Pass: `3 passed` (Python 3.11.9) |
| V6 | Pass: `3 passed` (Python 3.14.5) |
| V7 | Pass: version `0.1.0.dev0`; `torch` not imported |
| V8 | Pass: `openvideolab-0.1.0.dev0-py3-none-any.whl` contains only `openvideolab/__init__.py`, METADATA (`License-Expression: Apache-2.0`, `License-File: LICENSE`) and `licenses/LICENSE` |
| V9 | Pass: all 4 YAML files parse |
| V10 | Pass. Ignored: `.env`, `kaggle.json`, `models/x.safetensors`, `a.ckpt`, `outputs/a.mp4`, `ComfyUI/main.py`, `configs/a.local.yaml`, `notebooks/.ipynb_checkpoints/x.ipynb`, `benchmarks/results/r.json`, `data/x.csv`, `.vscode/settings.json`, `secrets.json`. Not ignored (as intended): `.env.example`, `src/openvideolab/models/__init__.py`, `src/openvideolab/runtime/__init__.py`, `src/openvideolab/providers/secrets.py`, `workflows/wan.json`, `configs/default.yaml` |
| V11 | Pass: no matches |
| V12 | Pass: no file over 100 kB |
| V13 | Pass: 0 broken relative links; the only remaining "3.10" mention is the intentional EOL note |
| V14 | 28 untracked files including this report (1,928 lines added in total), no tracked changes; ignored: `.venv/`, `.pytest_cache/`, `.ruff_cache/` |

**Not verified:**

- The GitHub Actions workflow has **not run** (nothing pushed). Its YAML
  parses, but runner execution, the 3.12/3.13 matrix entries and action
  versions are unverified until the first push.
- Python 3.12 and 3.13 were not tested locally.
- Markdown rendering on GitHub (tables, issue forms) was not visually checked.
- No GPU, Kaggle or ComfyUI checks were run. None were in scope.

## 8. Identified risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Wan 2.2 5B may not fit or be practical on a single 16 GB T4 | High: core use case | Measure in Phases 04–05; offloading/quantization profiles; document honestly if infeasible |
| T4 (Turing) lacks native BF16/FP8 support; model may expect BF16 | Medium | Detect precisions; FP16 profiles; verify numerical stability |
| Kaggle environment changes (Python, PyTorch, CUDA, limits) | Medium | Probe at runtime; record versions; pin where possible |
| Reinstalling PyTorch on Kaggle is slow/large; mismatches break ComfyUI | Medium | Phase 02 decision based on measurement |
| ComfyUI API/node changes upstream | Medium | Pin commits; adapter isolation |
| Licensing: ComfyUI believed GPL-3.0; model/node licenses vary | Medium (distribution) | No bundling; license registry; review before any distribution |
| Multi-GB downloads per session vs. disk/time/provider policy | Medium | Disk checks; policy-compliant caching to be evaluated |
| Untrusted custom nodes / pickle weights | High (security) | Allow-list, pinning, safetensors preference |

## 9. Outstanding questions (for the project owner)

1. **Copyright and authorship.** Who should be named as copyright holder (for
   example in a `NOTICE` file) and as author/maintainer in `pyproject.toml`?
   Both were left out on purpose so that nothing was invented.
2. **Security contact.** Should GitHub private vulnerability reporting be
   enabled on the repository (`SECURITY.md` relies on it)? Is there a contact
   address for Code of Conduct reports?
3. **Python floor.** Confirm `>=3.11` once the current Kaggle image's Python
   version has been observed (Phase 01).
4. **Branch protection / CI.** Should `main` require passing CI and pull
   requests after the initial commit?
5. **Primary interface.** Is the initial user interface a Kaggle notebook only,
   or a notebook plus a CLI/Python API?

## 10. Known limitations

- No functionality beyond package import; this is a foundation only.
- The architecture is a proposal. Interfaces are unvalidated sketches.
- Kaggle-specific facts in `ARCHITECTURE.md` §4.3 are listed as assumptions to
  verify, not as verified facts.
- Wan 2.2 5B file names, sizes, checksums and license are **not** yet recorded.
  They are deferred to Phase 03 and must come from upstream sources.
- CI has not been executed on GitHub.
- The Code of Conduct has no dedicated reporting e-mail yet.

## 11. Recommended next phase

**Phase 01 — Runtime and hardware detection** (see `docs/ROADMAP.md`):
`HardwareProfile` model and probes (per-GPU VRAM, compute capability, driver,
RAM, disk, precision support via functional checks), the `Provider` interface
with Kaggle and Local detection, fixture-based tests, and a real Kaggle T4
session that records the Kaggle environment facts (Python/PyTorch/CUDA
versions, paths, GPU options, limits) in the Phase 01 report.

Prerequisites: owner review of this phase, answers to §9 (at least questions 1
and 2), and an initial commit made with the owner's approval.

## 12. Final acceptance checklist

| Criterion | Status |
| --- | --- |
| Foundational repository structure exists | ✅ |
| Project documentation internally consistent | ✅ (link check and version grep, V13) |
| Python package configuration valid | ✅ (V1, V2, V8) |
| Security and contribution guidelines exist | ✅ `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` |
| License correctly established | ✅ Canonical Apache 2.0 text; SPDX metadata in wheel |
| Development rules documented | ✅ `CLAUDE.md`, `docs/DEVELOPMENT.md` |
| No heavy model dependencies installed | ✅ (V2 package list) |
| No credentials or model weights present | ✅ (V10–V12) |
| Phase report accurately reflects the work | ✅ This document |
| Changes committed/pushed | ⏸ Intentionally not done; awaiting owner authorization |
| CI executed on GitHub | ⏸ Pending first push |
