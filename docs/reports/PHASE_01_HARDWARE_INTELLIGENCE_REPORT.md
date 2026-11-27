# Phase 01 — Hardware Intelligence & Kaggle Environment Audit: Technical Report

| Item | Value |
| --- | --- |
| Phase | 01 — Hardware Intelligence |
| Date | 2026-11-27 |
| Base commit | `984267e` (`main`, equal to `origin/main`) |
| Package version | `0.1.0.dev0` (unchanged) |
| **Status** | **Technically complete — PENDING KAGGLE VALIDATION** |
| Commit / push | Not done (awaiting owner authorization) |

## 1. Executive summary

Phase 01 implements hardware and environment detection with no mandatory
dependencies. It includes:

- a serializable `HardwareProfile` (schema 1.0);
- probes for the OS, Python, CPU, RAM (including container limits), disk,
  NVIDIA GPUs (one entry per device), the CUDA driver and toolkit, and
  PyTorch if it is already installed;
- a three-axis precision assessment with optional functional tests;
- conservative resource tiers;
- redaction of identifying data on export;
- a provider abstraction with Kaggle and Local adapters;
- a CLI (`python -m openvideolab.diagnostics`) and a Kaggle audit notebook.

101 automated tests pass without a GPU on Python 3.11 and 3.14. Lint and
format checks pass. The development machine has no NVIDIA GPU, so only the
CPU-only path was exercised on real hardware.

**No real Kaggle profile has been obtained yet.** The last acceptance
criterion is therefore open. The phase is classified *pending Kaggle
validation*, and no Kaggle environment fact in this report is claimed as
observed.

## 2. Initial repository state

- `main` at `984267e chore: establish Phase 00 project foundation`, equal to
  `origin/main` after `git fetch`. Working tree clean.
- `pyproject.toml` and `.gitignore` were identical to the committed versions.
- Local tools: Python 3.11.9 (`.venv`), Python 3.14.5 (`py`), Ruff 0.17.6,
  pytest 9.2.0, GitHub CLI. No `nvidia-smi`, PyTorch or `psutil`.
- Local GPU: AMD Radeon 610M (integrated). There is no NVIDIA/CUDA device.

## 3. CI verification status

Checked with `gh run view 45912665450` on the push of `984267e`:

| Job | Result |
| --- | --- |
| Lint and format | ✅ passed (8 s) |
| Tests (Python 3.11) | ✅ passed (10 s) |
| Tests (Python 3.12) | ✅ passed (11 s) |
| Tests (Python 3.13) | ✅ passed (8 s) |
| Tests (Python 3.14) | ✅ passed (9 s) |

The run had five annotations: Node.js 20 deprecation notices for
`actions/checkout@v4` and `actions/setup-python@v5`. Phase 01 bumps both to
`@v7`. The latest releases are checkout v7.0.1 and setup-python v7.1.0, both
running on `node24`, and both `v7` tags exist (checked with the GitHub API).
The Phase 01 changes themselves have **not** run in CI because nothing has
been pushed.

## 4. Architecture decisions

1. **Layering.** `openvideolab.hardware` is platform-independent and never
   imports `providers`. Provider adapters produce plain data (`ProviderInfo`,
   storage paths). `openvideolab.diagnostics` is the only wiring point. This
   follows the dependency rule in `ARCHITECTURE.md` §2.
2. **Provider interface adjusted** (documented in `ARCHITECTURE.md` §4.3).
   `detect(context) -> ProviderInfo | None` replaces the `is_active()` sketch,
   so detection can report which signals matched and with what confidence.
   `storage_paths()` replaces `paths()` for now. `get_secret` and
   `session_limits` stay *proposed*, since no Phase 01 feature needs them.
   Providers are single modules (`kaggle.py`, `local.py`) rather than the
   subpackages sketched earlier, because each is small.
3. **`nvidia-smi` first, PyTorch second.** `nvidia-smi` needs no Python package
   and creates no CUDA context. PyTorch only fills gaps and supplies its
   device index. Devices are matched by UUID, or by position (with a warning)
   only when both report the same count.
4. **Missing data is explicit.** Unknown values are `None`, and each gap
   becomes a `ProbeFailure(probe, kind, detail)`. Nothing is guessed.
5. **Three-axis precision model**, so that "works" never reads as "native"
   (see §9).
6. **Tiers use the largest single device.** VRAM is never pooled, and a test
   checks that the summed value does not appear anywhere in a multi-GPU
   profile.
7. **No new dependencies.** Standard library only. `psutil` is used only if
   already installed.
8. **No raw hardware identifiers.** GPU UUIDs are reduced to a 12-hex SHA-256
   fingerprint. Only *names* of environment variables are checked, never
   values (except the allow-listed Kaggle run type).
9. **Roadmap naming.** Phase 01 was renamed "Hardware intelligence" to match
   the directive. The other phase names were left unchanged (see §16).

## 5. Implemented components

| Component | Module | Notes |
| --- | --- | --- |
| Profile data model | `hardware/profile.py` | Frozen dataclasses, `SCHEMA_VERSION = "1.0"`, `to_dict()`, sanitized `to_json()` |
| Safe command runner | `hardware/commands.py` | Argument lists only (strings rejected), `shutil.which`, no shell, timeouts, errors returned as data |
| NVIDIA probes | `hardware/nvidia.py` | CSV query (with fallback for drivers lacking `compute_cap`), header CUDA version, `nvcc`, architecture table, UUID fingerprint |
| System probes | `hardware/system.py` | OS/distro/container, Python and package versions (metadata only), CPU logical/usable/physical, RAM, cgroup v1/v2 limit, disk |
| PyTorch probe | `hardware/torch_probe.py` | Lazy, optional; version, CUDA build, cuDNN, availability, device properties, TF32 flags, available dtypes |
| Precision assessment | `hardware/precision.py` | Hardware table, software availability, optional functional tests |
| Classification | `hardware/classification.py` | `cpu_only` / `gpu_limited` / `gpu_standard` / `gpu_high` / `gpu_unknown` plus a `multi_gpu` flag |
| Sanitization | `hardware/sanitize.py` | Replaces home, user and host; redacts sensitive keys |
| Profile assembly | `hardware/collect.py` | Merges GPU views, adds warnings |
| Providers | `providers/` | `Provider` ABC, `DetectionContext`, `KaggleProvider`, `LocalProvider`, `detect_provider()` |
| Entry point / CLI | `diagnostics.py` | `build_hardware_profile()`, `format_summary()`, `main()` |
| Kaggle audit | `notebooks/kaggle_hardware_audit.ipynb` | 25 cells (12 code), outputs cleared |

## 6. Files created and modified

**Created:**

- Source: `src/openvideolab/diagnostics.py`, `src/openvideolab/hardware/`
  (10 modules), `src/openvideolab/providers/` (4 modules).
- Tests: `tests/conftest.py`, `tests/fakes.py`, 10 test modules,
  `tests/gpu/test_gpu_integration.py`, and `tests/fixtures/` (7 synthetic
  fixtures plus a README stating they are synthetic).
- Docs and notebook: `notebooks/kaggle_hardware_audit.ipynb`,
  `docs/HARDWARE_DETECTION.md`, this report.

In total, 3,566 lines in new files.

**Modified** (8 files, +134 / −71):

- `.github/workflows/ci.yml`: action versions bumped to v7.
- `README.md`: status, capabilities, roadmap table.
- `docs/ARCHITECTURE.md`: implementation status, §3 layout note, §4.2, §4.3.
- `docs/ROADMAP.md`: Phase 00 complete, Phase 01 renamed and status updated.
- `docs/DEVELOPMENT.md`: commands, testing approach, layout.
- `notebooks/README.md`: notebook table.
- `CHANGELOG.md`: Phase 01 entries.
- `tests/test_package.py`: the import-weight test now covers the new modules
  and runs in a fresh interpreter.

`pyproject.toml` is unchanged: there are no new dependencies.

## 7. Hardware detection methodology

The full table of sources, fallbacks and failure behavior is in
[`docs/HARDWARE_DETECTION.md`](../HARDWARE_DETECTION.md). In brief:

- **GPUs:** `nvidia-smi --query-gpu=index,name,uuid,pci.bus_id,memory.total,memory.free,driver_version,compute_cap --format=csv,noheader,nounits`.
  The query is retried without `compute_cap` on older drivers. `[N/A]` and
  similar values become `None`. Malformed lines become `parse_error` failures
  and are skipped rather than guessed.
- **CUDA:** the driver version and the driver's maximum CUDA version (from the
  `nvidia-smi` header) are reported separately from PyTorch's CUDA build
  version, because they are different things. `nvcc` is optional.
- **Memory:** `/proc/meminfo`, plus the cgroup v2 `memory.max` or v1
  `memory.limit_in_bytes`. Containers often report host RAM in
  `/proc/meminfo`, so the cgroup limit is recorded and compared.
- **CPU:** `os.cpu_count`, `sched_getaffinity` for usable cores, and unique
  (physical id, core id) pairs from `/proc/cpuinfo` for physical cores.
- **Timeouts:** 15 s for `nvidia-smi`/`nvcc`, 10–20 s for other commands.
- **Side effects:** reading PyTorch device properties initializes the CUDA
  runtime. `mem_get_info` (which creates a context per device) is used only
  when `nvidia-smi` is unavailable.

## 8. Provider detection methodology

Kaggle is detected only when **at least one environment signal and at least
one filesystem signal** match. One environment variable alone never suffices.

- Environment signals (presence only): `KAGGLE_KERNEL_RUN_TYPE`,
  `KAGGLE_URL_BASE`, `KAGGLE_DATA_PROXY_URL`, `KAGGLE_KERNEL_INTEGRATIONS`.
  These are taken from community observation and are **unverified** against
  official documentation.
- Filesystem signals: `/kaggle/input`, `/kaggle/working`.
- Package signal: the `kaggle_secrets` module, located with `find_spec` and
  not imported. It only raises confidence.
- Confidence is `high` with two or more environment signals plus a path,
  otherwise `medium`. A partial match falls back to `local`, with a note
  naming the signals found.

The audit notebook prints the *names* of every `KAGGLE_*` variable present, so
the signal list can be confirmed or corrected from a real session.

## 9. Precision assessment methodology

Each (GPU, precision) pair records three axes:

- **Hardware-native**, from compute capability: FP32 always; FP16 from CC 5.3
  (tensor cores from 7.0); BF16 and TF32 from 8.0; FP8 from 8.9.
- **Software availability**, from whether the dtype or flag exists in the
  installed PyTorch. This is `unknown` when PyTorch is absent.
- **Optional functional test**: a 64×64 matmul compared with a float64 CPU
  reference, measuring max relative error. Tolerances are FP32 1e-4 (with
  TF32 disabled during the test and restored after), FP16 1e-2 and
  BF16 5e-2. FP8 is tested only by a `float8_e4m3fn` cast round-trip
  (tolerance 1e-1). No timing is measured.

The derived assessment is one of `native_verified`, `native_unverified`,
`fallback_verified` (works without native support), `not_native`, `failed`
or `unknown`. Two rules keep it honest:

- A passing test on non-native hardware is reported as fallback, never as
  native.
- The FP8 cast test can never produce `native_verified`, because a cast
  proves storage and conversion, not FP8 compute.

The expected result for a T4 (CC 7.5) is: FP32 and FP16 native; BF16, TF32
and FP8 not native. This expectation comes from NVIDIA architecture
documentation and is **not yet observed**.

## 10. Test coverage

| Requirement | Tests |
| --- | --- |
| Environment without GPU | `test_collect::test_environment_without_gpu`, `test_classification::test_cpu_only` |
| Single NVIDIA GPU | `test_nvidia::test_parse_single_t4`, `test_collect::test_single_t4_without_pytorch` |
| Multiple NVIDIA GPUs | `test_nvidia::test_parse_two_gpus_reported_separately`, `test_collect::test_two_t4_with_pytorch_are_separate_devices` |
| Missing nvidia-smi | `test_nvidia::test_probe_missing_nvidia_smi`, `test_collect::test_missing_nvidia_smi_but_pytorch_sees_gpu` |
| Missing PyTorch | `test_torch_probe::test_missing_pytorch_is_reported`, `…test_broken_pytorch_import_is_reported` |
| Malformed command output | `test_nvidia::test_malformed_output_is_reported_not_guessed`, cgroup/cpuinfo parsers |
| Command timeout | `test_commands::test_timeout_is_reported` (real subprocess), `test_nvidia::test_probe_timeout`, `test_collect::test_nvidia_smi_timeout_is_recorded` |
| Partial hardware information | `test_collect::test_partial_gpu_information`, `…test_partial_nvidia_smi_filled_from_pytorch`, `test_torch_probe::test_device_property_error_is_partial_not_fatal` |
| Kaggle provider detection | `test_providers` (high/medium confidence, env-only and path-only rejection) |
| Local provider detection | `test_providers::test_plain_machine_is_local_fallback` |
| Profile serialization | `test_collect::test_profile_json_serialization`, `test_diagnostics::test_cli_writes_sanitized_json` |
| Precision uncertainty | `test_precision` (unknown CC, missing PyTorch, fallback vs native, FP8 cast rule) |
| No VRAM aggregation | `test_collect::test_vram_is_never_aggregated`, `test_classification::test_two_t4_are_not_pooled` |
| Sanitized output | `test_sanitize`, `test_providers::test_env_values_are_never_recorded`, `test_collect::test_raw_gpu_uuid_not_in_export`, CLI test |
| Lightweight import | `test_package::test_import_does_not_pull_heavy_dependencies` (fresh interpreter) |
| Real GPU | `tests/gpu/test_gpu_integration.py`, marked `gpu` and skipped without CUDA |

Fixtures and the fake PyTorch module are synthetic (see
`tests/fixtures/README.md`).

**Not covered by tests:** `precision.run_functional_tests` executes real
tensor math on CUDA. It cannot run without PyTorch and an NVIDIA GPU, and
installing PyTorch locally was out of scope. Only the `gpu`-marked test and
the Kaggle notebook exercise it.

## 11. Actual test results

All commands were run on 2026-11-27, Windows 11, from the repository root.

| Check | Command | Result |
| --- | --- | --- |
| Lint | `ruff check .` | ✅ `All checks passed!` |
| Format | `ruff format --check .` | ✅ `48 files already formatted` (after fixes below) |
| Tests, CI selection (3.11.9) | `pytest -m "not gpu"` | ✅ `101 passed, 1 deselected` |
| Tests, all (3.11.9) | `pytest -rs` | ✅ `101 passed, 1 skipped` (GPU test: "requires PyTorch with CUDA") |
| Tests (3.14.5) | `pytest -m "not gpu"` in a throwaway venv | ✅ `101 passed, 1 deselected` |
| Wheel build | `pip wheel . --no-deps` | ✅ contains the 16 package modules plus metadata and LICENSE only |
| Notebook structure | JSON load, compile every code cell | ✅ nbformat 4.5, 25 cells, outputs cleared, all code compiles |
| Notebook execution | all 12 code cells executed locally (option B, local source) | ✅ completed on the CPU-only path; JSON exported and valid |
| Notebook content scan | search for `shell=True`, tunnels, torch installs, weight downloads | ✅ none present |
| Unsafe calls in `src/` | search for `shell=True`, `os.system`, `os.popen`, `eval(` | ✅ none; one `subprocess.run` site (`commands.py`) |
| Secret patterns | token and private-key regexes over changed files | ✅ none |
| Personal identifiers | user name / e-mail search | ✅ only the public repository URL |
| Markdown links | relative link check | ✅ 0 broken |

Issues found and fixed during validation (not hidden):

1. **The CLI printed an unsanitized path.** "Profile written to <path>" showed
   the home directory. Caught by `test_cli_writes_sanitized_json`; the path is
   now sanitized.
2. **The notebook's raw `nvidia-smi` cell crashed when the tool was missing.**
   It now uses the safe runner.
3. **CRLF line endings.** Files written on Windows had CRLF, which made Ruff's
   Markdown formatter report spurious diffs. All files were normalized to LF.
   `git diff` confirms only the intended changes remain.
4. Minor lint findings (unused `noqa`, B008, import order) were fixed.

## 12. Local hardware diagnostics

Observed on the development machine with
`python -m openvideolab.diagnostics` (sanitized, no PyTorch):

```
Provider      : local (confidence: fallback)
OS            : Windows build 10.0.26200 [AMD64], container: unknown
Python        : 3.11.9 (CPython)
CPU           : AMD64 Family 23 Model 160 Stepping 0, AuthenticAMD; logical 8, usable unknown, physical 4
RAM           : total 5.83 GiB, available 0.48 GiB, cgroup limit -
Disk cwd      : ~\Documents\PersonnalProject\OpenVideoLab - free 72.50 GiB of 474.72 GiB
NVIDIA driver : unknown (max CUDA unknown); nvcc unknown
PyTorch       : not installed
GPUs          : 0 (listed per device, never pooled)
Tier          : cpu_only (multi-GPU: False) - no CUDA-capable NVIDIA GPU detected
Probe failure : nvidia-smi [not_found] / nvcc [not_found] / torch [not_found]
```

This confirms that missing tools degrade gracefully on a real machine. The
integrated AMD GPU is correctly *not* reported as a CUDA device. On Windows,
"usable cores" is unknown because `sched_getaffinity` is Linux-only.

## 13. Kaggle validation status

**PENDING.** Kaggle cannot be accessed from this development environment, and
no Kaggle session has been run. **No Kaggle fact in this report is
observed.**

| To establish | Expected source | Status |
| --- | --- | --- |
| Available GPU types | notebook run per accelerator plus manual notes | not observed |
| VRAM per GPU | `gpus[].memory_total_bytes` | not observed |
| Python version | `runtime.python.version` | not observed (believed 3.11 or later; unverified) |
| Preinstalled PyTorch | `runtime.torch.version`, `cuda_build_version` | not observed |
| CUDA availability | `runtime.torch.cuda_available` | not observed |
| Precision compatibility | `precision[]` with functional tests | not observed |
| System RAM and container limit | `memory` | not observed |
| Storage | `storage` (`working`, `input`, `temp`) | not observed |
| Detection signals | provider `signals` plus the `KAGGLE_*` name list | not observed |
| Session and quota limits | manual observation from the Kaggle UI | not observed |

### Execution instructions (for the project owner)

1. Commit and push the Phase 01 changes. The notebook installs from GitHub,
   so the code must be on GitHub first. Note the commit SHA.
2. In Kaggle: **Create → New Notebook → File → Import Notebook**, then upload
   `notebooks/kaggle_hardware_audit.ipynb`.
3. **Settings → Accelerator:** *GPU T4 x2*. **Settings → Internet:** *On*.
   (Internet requires a phone-verified Kaggle account.)
4. In the configuration cell, set `OVL_REF` to the pushed commit SHA. `"main"`
   also works but is less reproducible.
5. **Run All.** Expected duration is under a minute after the session starts.
   The notebook installs only `openvideolab` with `--no-deps` and prints
   whether the PyTorch version is unchanged.
6. Download `openvideolab_hardware_profile.json` from the Output panel
   (`/kaggle/working`), review it, and share it together with:
   - the accelerator selected;
   - the session time limit and remaining weekly GPU quota shown by Kaggle;
   - whether this was an interactive session;
   - the commit SHA used.
7. Optional: repeat with other accelerators offered (e.g. *GPU P100*).

If Internet cannot be enabled: upload the repository as a private Kaggle
dataset, set `LOCAL_SRC_PATH = "/kaggle/input/<dataset>/src"`, and run again.

After the profile is reviewed, the following will be updated: this report's
§13, the Kaggle signal table, and the assumptions in `ARCHITECTURE.md` §4.3.
Phase 01 can then be marked complete.

## 14. Known limitations

- Functional precision tests are not validated on any GPU yet (§10).
- Kaggle environment-variable signals are unverified.
- Physical core count on Windows needs PowerShell/CIM; macOS needs `sysctl`.
  Both are best effort and only lightly exercised (Windows only).
- Only NVIDIA/CUDA GPUs are detected. AMD/ROCm (`torch.version.hip` is
  recorded) and Apple MPS are not profiled as devices.
- MIG partitions and vGPU slices are not specifically modeled.
- cgroup CPU quotas (`cpu.max`) are not read; "usable cores" reflects
  scheduler affinity only.
- Session time limits and GPU quotas cannot be detected from inside the
  session. They are recorded manually.
- There is no `from_dict()` deserializer. Profiles are exported as JSON;
  reading them back was not needed in this phase.
- On Python 3.11, `platform.platform()` reports Windows 11 as "Windows-10",
  so the build number is reported instead.

## 15. Security considerations

- One subprocess call site. It takes fixed argument lists resolved via
  `shutil.which`, never uses a shell, always has a timeout, and rejects
  string commands.
- Environment-variable *values* are never stored. Only the Kaggle run type is
  kept, and only if it matches `[A-Za-z]{1,32}`. A test confirms that URLs
  and token-like values are absent.
- Raw GPU UUIDs are never exported (fingerprint only). The hostname is never
  collected and is redacted defensively.
- Export redacts the home directory, user name and host, and any value under
  a sensitive-looking key.
- Nothing is installed, upgraded or modified. The notebook uses
  `pip install --no-deps` for `openvideolab` only and checks that the PyTorch
  version is unchanged.
- No tunnels, no model downloads, and no mechanism that interacts with Kaggle
  quotas or limits.

## 16. Risks and recommendations

| Risk | Recommendation |
| --- | --- |
| Kaggle env signals differ from assumptions | Confirm with the audit's `KAGGLE_*` name list and adjust `providers/kaggle.py` |
| Functional precision code fails on real CUDA (untested path) | Run the notebook with `RUN_PRECISION_TESTS = True`; errors are captured per precision, not raised |
| Kaggle Python older than 3.11 | The pip install would refuse with a clear error; re-evaluate `requires-python` if observed |
| `/proc/meminfo` shows host RAM in containers | The cgroup limit is recorded; verify which value reflects reality on Kaggle |
| Roadmap naming mismatch | The owner's roadmap image names later phases differently (e.g. 02 "Runtime Engineering", 06 "Advanced Video Studio: first/last frame, upscale, interpolation"). `ROADMAP.md` keeps its existing scopes; **owner decision needed** before Phase 02 |

## 17. Acceptance checklist

| Criterion | Status |
| --- | --- |
| Hardware detection works without mandatory heavy dependencies | ✅ zero dependencies; fresh-interpreter import test |
| Multiple GPUs reported separately | ✅ (fixture-based) |
| Missing hardware information handled correctly | ✅ (fixtures and real CPU-only machine) |
| Kaggle and local providers can be detected | ✅ local observed; Kaggle fixture-based only |
| Hardware profiles exported as JSON | ✅ |
| Diagnostics do not expose secrets | ✅ tests and scans |
| Automated tests pass | ✅ 101 passed (3.11, 3.14); CI not yet run on these changes |
| Kaggle audit notebook ready | ✅ executed locally on the CPU-only path |
| Real Kaggle hardware profile obtained and reviewed | ⏳ **pending**: requires the owner to run the notebook |

**Phase classification: PENDING KAGGLE VALIDATION.**
