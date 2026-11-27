# Phase 02 — Runtime Engineering (ComfyUI Provisioning and Control): Technical Report

| Item | Value |
| --- | --- |
| Phase | 02 — Runtime Engineering |
| Date | 2026-11-27 |
| Base commit | `f863200` (local `main`; one commit ahead of `origin/main`, not pushed) |
| **Status** | **Implemented and tested locally — PENDING KAGGLE VALIDATION** |
| Commit / push | Not done (awaiting owner authorization) |

## 1. Executive summary

Phase 02 makes OpenVideoLab able to **install and control ComfyUI** without
disturbing the provider's environment:

- **Pinned source.** ComfyUI **v0.46.0** is pinned by commit SHA, fetched at
  runtime and verified.
- **PyTorch policy.** OpenVideoLab never installs, upgrades or removes
  PyTorch, triton, xformers or the CUDA wheels. These *protected* packages
  are enforced by a constraints file, a dry-run plan check and a
  before/after comparison.
- **Isolation.** New packages go into a venv that still sees the provider's
  PyTorch.
- **Lock record.** Each run records the commit, versions, a requirements hash
  and each package's license.
- **Process control.** ComfyUI starts on **loopback only**, with custom nodes
  disabled and no tunnel. Readiness is checked through `GET /system_stats`,
  the reported version must match the pin, and the process is stopped
  cleanly.
- **Interfaces.** A CLI (`python -m openvideolab.runtime provision|check`)
  and a Kaggle notebook.

Verification:

- **170 tests pass** without a GPU on Python 3.11 and 3.14. They include real
  process start, crash and timeout cases against a fake ComfyUI server.
- **Real run against GitHub:** a dry-run provisioning on this machine fetched
  the real ComfyUI by SHA and created the venv. It then refused to continue
  because no PyTorch is installed, which is the intended safety behavior.
- **Not yet verified:** actual package installation and a real ComfyUI start.
  Both need PyTorch (i.e. Kaggle). The phase is therefore *pending Kaggle
  validation*.

## 2. Initial repository state

- `main` at `f863200` (Phase 01 validated), one commit ahead of `origin/main`
  (`ec2846d`). The working tree was clean.
- The latest CI run (on `ec2846d`) passed all five jobs. `f863200` has not
  run in CI because it has not been pushed.
- Kaggle facts available from the Phase 01 audit: Python 3.13.16, PyTorch
  2.11.0+cu130, no xformers, 2 × T4 at 15.0 GiB, a 30 GiB RAM limit and
  about 19.5 GiB in `/kaggle/working`.

## 3. Scope and naming

`ROADMAP.md` called this phase "Dependency management and ComfyUI
provisioning". The owner's roadmap image calls it "Runtime Engineering —
installation et contrôle de ComfyUI". The scopes match, so Phase 02 was
renamed **Runtime engineering (ComfyUI provisioning and control)**. Later
phases keep their current names until the owner decides.

Out of scope, as planned: model paths and downloads (Phase 03), workflow
submission (Phase 04) and custom nodes (none allowed yet).

## 4. Upstream review (ComfyUI v0.46.0)

Facts below were checked against GitHub and PyPI on 2026-11-27:

| Item | Finding |
| --- | --- |
| Repository | `Comfy-Org/ComfyUI` (the former `comfyanonymous/ComfyUI` redirects there); default branch `master`; not archived |
| Release | `v0.46.0`, published 2026-11-18, latest non-prerelease; tag → commit `a277b5bf213e8a44fa34817b7770b54f86ef4cea` |
| License | `LICENSE` at the tag is the GNU GPL v3; GitHub reports `GPL-3.0` |
| Python | `requires-python >=3.10`; the README says 3.13 is "very well supported" and that 3.14 works with caveats |
| CUDA builds | The README's portable build uses PyTorch CUDA 13.0. A separate CUDA 12.6 build is offered for "Nvidia 10 series and older". This supports Phase 01's concern that a `cu130` PyTorch may not run on a P100 |
| Requirements | 33 names, including `torch` and `torchvision` (no versions), `numpy>=1.25.0`, `transformers>=4.50.3`, `av>=17.0.0`, and pinned `comfyui-frontend-package==1.59.6`, `comfy-kitchen==0.2.41`, `comfy-aimdo==0.6.0`. No pip options |
| CLI flags used | `--listen` (default `127.0.0.1`), `--port`, `--disable-auto-launch`, `--disable-all-custom-nodes`, `--base-directory`: all present in `comfy/cli_args.py` at the tag |
| Health endpoint | `GET /system_stats` returns `system` (incl. `comfyui_version`, `python_version`, `pytorch_version`, RAM) and `devices` (name, type, index, VRAM) |
| Startup side effects | `main.py` installs nothing (it only *suggests* a pip command for `--enable-manager`, which OpenVideoLab forbids) |
| Spot-checked deps | No requirement pins PyTorch; `kornia` needs `torch>=2.5.1` and `spandrel` needs `torch`, both satisfied by 2.11 |

## 5. Architecture decisions

1. **Reuse and protect the provider's PyTorch** (the open question from
   Phase 00). This follows from Phase 01: Kaggle ships a matching PyTorch
   2.11/CUDA 13.0 stack, reinstalling it would cost gigabytes of downloads,
   and changing it risks breaking the image. If a protected package is
   missing, provisioning stops with an error. It never falls back to
   installing PyTorch.
2. **venv with `--system-site-packages` by default.** It leaves Kaggle's base
   environment unmodified, in the spirit of the Phase 01 rule to preserve the
   Kaggle environment. `current` mode exists as an explicit fallback if
   `venv`/`ensurepip` is unavailable on the image (not yet observed).
3. **Pin by commit SHA, fetch by SHA.** A tag can move; the commit cannot.
   An existing directory is never deleted automatically.
4. **Requirements files may not contain pip options.** An upstream change that
   adds an extra index or nested file must be reviewed first.
5. **Loopback-only and no custom nodes**, enforced in code (host validation
   and forbidden-flag list), not only by default flags.
6. **No `ExecutionBackend` protocol yet.** Only one backend exists and
   submission comes in Phase 04. The protocol will be extracted then, to avoid
   a speculative abstraction. Documented in `ARCHITECTURE.md` §4.8.
7. **`Provider.runtime_root()`** keeps provider knowledge in adapters. On
   Kaggle it is `/tmp/openvideolab`, so third-party code is never saved into
   the notebook output in `/kaggle/working`.
8. **Standard library only.** HTTP uses `urllib`. Still no runtime
   dependency in `pyproject.toml`.

## 6. Implemented components

| Component | Module | Notes |
| --- | --- | --- |
| Source pin | `dependencies/pins.py` | `SourcePin`, `COMFYUI` with license evidence |
| Requirements parser | `dependencies/requirements.py` | PEP 503 names; rejects options and unparsable lines |
| Environment policy | `dependencies/environment.py` | Protected set, venv creation, `pip list`, constraints, dry-run plan with license extraction, install |
| Source fetch | `dependencies/source.py` | `git init` / `fetch --depth 1 <sha>` / `checkout --detach`, HEAD and cleanliness checks |
| Lock record | `dependencies/lock.py` | `RuntimeLock` (schema 1.0), version diff, sanitized JSON |
| ComfyUI control | `execution/comfyui.py` | Launch-argument builder, loopback validation, free port, `ComfyUIServer` (start / wait_until_ready / stop / log tail), `ComfyUIClient`, tolerant `SystemStats` parser |
| Orchestration and CLI | `runtime.py` | `resolve_runtime_root`, `provision_comfyui`, `check_comfyui`, `HealthReport`, `main` |
| Provider hook | `providers/{base,kaggle,local}.py` | `runtime_root()` |
| Kaggle notebook | `notebooks/kaggle_comfyui_runtime.ipynb` | 17 cells; each step is recorded and never aborts the run; exports a sanitized report |

About 940 lines of new source code.

## 7. Files created and modified

**Created:**

- Source: `src/openvideolab/dependencies/` (6 files),
  `src/openvideolab/execution/` (2 files), `src/openvideolab/runtime.py`.
- Tests: `tests/test_requirements.py`, `test_environment.py`,
  `test_source.py`, `test_comfyui_server.py`, `test_runtime.py`, and
  `tests/fixtures/fake_comfyui/main.py`.
- Docs and notebook: `notebooks/kaggle_comfyui_runtime.ipynb`,
  `docs/RUNTIME.md`, `docs/THIRD_PARTY_LICENSES.md`, this report.

**Modified:**

- `src/openvideolab/providers/{base,kaggle,local}.py`: `runtime_root()`.
- `tests/test_providers.py`, `tests/test_package.py`: new runtime-root test;
  the import-weight test now covers the new packages.
- `README.md`, `CHANGELOG.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`,
  `docs/DEVELOPMENT.md`, `notebooks/README.md`.

`pyproject.toml` is unchanged.

## 8. Test coverage

| Area | Tests | Highlights |
| --- | --- | --- |
| Requirements parsing | 8 | Order, normalization, comments; `--extra-index-url`, `-r`, `-e` rejected |
| Environment policy | 20 | Protected detection (incl. `nvidia-*`), constraints, missing PyTorch, `pip list` parsing and errors, license extraction (expression / classifier / none), plan refusing protected changes, install failure, venv failure message, venv reuse |
| Source fetch | 8 | Fresh fetch by SHA with depth 1, HEAD verification, fetch failure, reuse of a clean checkout, refusal of a wrong commit, dirty tree or non-git dir; pin is a full SHA |
| ComfyUI control | 17 | Non-loopback hosts refused (5 cases), safe default args, forbidden extra flags (4), tolerant stats parsing, loopback-only free port, **real process**: start → ready → stop, crash with log tail, startup timeout, idempotent stop |
| Orchestration | 13 | Dry run (no install, constraints content), full run lock contents, `current` mode, missing PyTorch refused before any plan, plan touching torch refused, protected change after install detected (lock still written), invalid mode, **real** health check against the fake server (ok, version mismatch, crash), missing lock, root resolution, CLI error path |
| Providers / package | 9 + 3 | Runtime roots outside `/kaggle/working`; heavy-import test extended |

Simulations: a scripted git/venv/pip runner, and
`tests/fixtures/fake_comfyui/main.py` (serves `/system_stats`; crash, delay
and version are controlled by environment variables). Both are test
doubles, not observations.

## 9. Actual test results

All commands were run on 2026-11-27, Windows 11, from the repository root:

| Check | Result |
| --- | --- |
| `ruff check .` | ✅ `All checks passed!` |
| `ruff format --check .` | ✅ `66 files already formatted` (after formatting one code sample in `docs/RUNTIME.md`) |
| `pytest -m "not gpu"` (Python 3.11.9) | ✅ `170 passed, 1 deselected` |
| `pytest -m "not gpu"` (Python 3.14.5, throwaway venv) | ✅ `170 passed, 1 deselected` |
| `pytest` (all) | ✅ 170 passed, 1 skipped (GPU test: no CUDA) |
| Wheel build | ✅ 29 entries, all under `openvideolab/` or its dist-info, including the new packages |
| Unsafe calls in `src/` (`shell=True`, `os.system`, `os.popen`, `eval(`, `0.0.0.0`) | ✅ none |
| Subprocess sites | ✅ 2: `commands.run_command` (argument list, timeout) and `ComfyUIServer.start` (argument list) |
| Secret patterns | ✅ none |
| Markdown links | ✅ 0 broken |
| Notebooks | ✅ both compile, outputs cleared, no tunnel and no PyTorch install |

**Real local run against GitHub** (`python -m openvideolab.runtime --root <scratch> provision --dry-run`):

| Observation | Result |
| --- | --- |
| Fetch of `Comfy-Org/ComfyUI` by SHA (`--depth 1`) | ✅ `HEAD = a277b5bf213e8a44fa34817b7770b54f86ef4cea`, clean (0 changes) |
| Real `requirements.txt` passed the option-rejecting parser | ✅ |
| venv created with system site packages | ✅ |
| Refusal without PyTorch | ✅ `protected packages required by ComfyUI are not installed: ['torch', 'torchvision']`, exit code 1, before any pip plan |
| Second run | ✅ checkout reused (no re-fetch); same refusal |
| Elapsed time (first run, this machine) | 32 s (single observation, includes network) |

**Runtime notebook executed locally** (all 9 code cells, local source): the
hardware step succeeded, planning failed with the expected refusal,
install/health steps were skipped, the base environment was unchanged, and a
sanitized report was exported with no user name in it.

**Not verified (requires PyTorch, i.e. Kaggle):**

- `pip install --dry-run --report` against the real dependency set and the
  constraints file;
- the real installation and the before/after protected-version check;
- a real ComfyUI start and `/system_stats`, including startup time and CUDA
  device reporting;
- whether `venv` works on Kaggle's Python 3.13 image (ensurepip).

## 10. Kaggle validation status

**PENDING.** No Kaggle run of Phase 02 has happened. The notebook is ready.

### Instructions for the project owner

1. Push the Phase 02 commit once it is committed. The notebook installs
   OpenVideoLab from GitHub.
2. In Kaggle, import `notebooks/kaggle_comfyui_runtime.ipynb`. Set
   **Accelerator: GPU T4 x2** and **Internet: On**.
3. Set `OVL_REF` to the pushed commit SHA, then **Run All**. Every step records
   success or error and the run never aborts midway. The duration is unknown
   until observed: installation downloads ComfyUI's Python requirements from
   PyPI.
4. If the `plan` step reports that the virtual environment could not be
   created, set `MODE = "current"` and run again.
5. Download `openvideolab_runtime_report.json` from *Output* and share it,
   with the commit SHA.

The validation will establish:

- whether protected packages stayed unchanged in both the venv and the base
  environment;
- which packages were installed, with their licenses;
- ComfyUI's reported version, Python, PyTorch and devices;
- startup time and log tail;
- whether `venv` mode works on the image.

## 11. Known limitations

- Only provisioning and health checks exist. ComfyUI cannot yet run a
  workflow (Phase 04).
- `check` launches ComfyUI with default memory settings. GPU selection
  (`--cuda-device`) and VRAM flags are deliberately not chosen yet
  (Phase 05).
- Licenses come from PyPI metadata. Packages without metadata are recorded as
  `null` and need manual review (e.g. `comfy-aimdo`,
  `comfyui-frontend-package`).
- pip's resolver may still reject the plan if some requirement conflicts with
  the protected versions. That outcome is reported as an error, never worked
  around.
- The runtime under `/tmp/openvideolab` is ephemeral on Kaggle. Each new
  session re-provisions, at a time cost to be measured.
- Windows support for the ComfyUI process exists (tests run on Windows), but
  real ComfyUI on Windows was not tried.

## 12. Security considerations

- ComfyUI is never exposed beyond loopback: host validation, no tunnel, and
  `--enable-manager`, `--enable-cors-header` and `--tls-keyfile` forbidden.
- Custom nodes (arbitrary Python) are disabled.
- Third-party code is fetched by commit SHA, verified, and never modified;
  dirty or mismatched checkouts are refused.
- Pip receives no extra index. Option lines in the requirements are rejected.
  Constraints prevent changes to the GPU stack.
- Subprocesses use argument lists only and timeouts (pip install up to
  1800 s, fetch 600 s).
- Lock records and health reports are sanitized (home, user, host redacted;
  sensitive keys redacted).

## 13. Risks and recommendations

| Risk | Recommendation |
| --- | --- |
| `venv` unavailable on Kaggle's Python 3.13 build | `current` fallback exists; record which mode works |
| A ComfyUI requirement conflicts with protected versions | Provisioning stops with pip's message; evaluate pinning an older ComfyUI or a reviewed exception |
| Install time is significant against the session limit | Measure in the Kaggle run (`step_seconds`); consider caching via a Kaggle dataset in Phase 03 within Kaggle's terms |
| Upstream ComfyUI moves fast (weekly releases) | Bump the pin deliberately, re-running the review in §4 |
| GPL-3.0 if ComfyUI is ever bundled | No bundling; legal review before any distribution (`THIRD_PARTY_LICENSES.md`) |
| Roadmap naming for phases 03–07 | Owner decision still open |

## 14. Acceptance checklist

| Criterion | Status |
| --- | --- |
| Pinned, headless ComfyUI installation at runtime with lock record | ✅ implemented and tested; real install ⏳ Kaggle |
| PyTorch reuse vs. install decided from measurement | ✅ reuse and protect (Phase 01 data), enforced in code |
| Process lifecycle and health check, localhost only, no tunnel | ✅ real process tests (fake server); real ComfyUI ⏳ Kaggle |
| License review of ComfyUI and allowed custom nodes | ✅ ComfyUI GPL-3.0 reviewed; no custom nodes allowed |
| No mandatory heavy dependency; core import lightweight | ✅ |
| Automated tests, lint, format | ✅ 170 passed (3.11, 3.14) |
| Kaggle notebook ready | ✅ executed locally (CPU-only path) |
| Real Kaggle provisioning + health check obtained and reviewed | ⏳ **pending** |

**Phase classification: IMPLEMENTED — PENDING KAGGLE VALIDATION.**
