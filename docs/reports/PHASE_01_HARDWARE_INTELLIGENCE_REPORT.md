# Phase 01 — Hardware Intelligence & Kaggle Environment Audit: Technical Report

| Item | Value |
| --- | --- |
| Phase | 01 — Hardware Intelligence |
| Date | 2026-11-27 |
| Base commit | `984267e` (`main`, equal to `origin/main`) |
| Package version | `0.1.0.dev0` (unchanged) |
| **Status** | **Complete: validated on a real Kaggle GPU T4 x2 session (2026-11-27)** |
| Commits | `ec2846d` (implementation, pushed, CI green); post-validation changes uncommitted (§18) |

## 1. Executive summary

Phase 01 implements hardware and environment detection with no mandatory
dependencies. It includes:

- a serializable `HardwareProfile`;
- probes for the OS, Python, CPU, RAM (including container limits), disk,
  NVIDIA GPUs (one entry per device), the CUDA driver and toolkit, and
  PyTorch if it is already installed;
- a three-axis precision assessment with optional functional tests;
- conservative resource tiers;
- redaction of identifying data on export;
- a provider abstraction with Kaggle and Local adapters;
- a CLI (`python -m openvideolab.diagnostics`) and a Kaggle audit notebook.

**Real Kaggle validation succeeded.** The owner ran the audit notebook in an
interactive Kaggle session with two Tesla T4 GPUs and sent back the exported
profile. It is archived unmodified as
[`data/kaggle_t4x2_2026-11-27.json`](data/kaggle_t4x2_2026-11-27.json) and
reviewed in §13:

- Kaggle was detected with high confidence (all 7 expected signals present).
- Both GPUs were reported separately (15.0 GiB each, never pooled).
- All functional precision tests ran on real CUDA hardware. FP32 and FP16
  are natively verified; BF16 works without native support (fallback); FP8 is
  conversion-only; TF32 is not native.
- There were zero probe failures.

The review led to two small fixes, described in §18: an FP8 note wording fix,
and flagging of storage locations that share a filesystem (schema 1.1). After
these, 103 tests pass.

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

**Not covered by automated tests:** `precision.run_functional_tests` runs real
tensor math on CUDA, so CI cannot exercise it. It has since been executed
successfully on two T4 GPUs on Kaggle (§13.2).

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

**VALIDATED** for the *GPU T4 x2* accelerator, in one interactive session on
2026-11-27 (`detected_at` 00:36:43 UTC). Source: the owner-supplied sanitized
profile, archived as
[`data/kaggle_t4x2_2026-11-27.json`](data/kaggle_t4x2_2026-11-27.json).
The review found no credentials, user names or home paths in it. The only
"secret" string is the module name `kaggle_secrets`.

### 13.1 Observed environment facts

Everything below comes from probes in that session. Values may change
whenever Kaggle updates its image.

| Area | Observed |
| --- | --- |
| Provider | `kaggle`, confidence **high**. All 4 env signals (`KAGGLE_KERNEL_RUN_TYPE`, `KAGGLE_URL_BASE`, `KAGGLE_DATA_PROXY_URL`, `KAGGLE_KERNEL_INTEGRATIONS`), both paths and the `kaggle_secrets` module present; run type `Interactive` |
| OS | Ubuntu 24.04.4 LTS, kernel 6.18.55+, x86_64, in a container |
| Python | **3.13.16**, system interpreter `/usr/bin/python3`, no virtualenv |
| PyTorch | **2.11.0+cu130** (CUDA build 13.0), cuDNN 9.27.0 (`92700`), `cuda_available: true`, 2 devices |
| Related packages | torchvision 0.26.0+cu130, torchaudio 2.11.0+cu130, triton 3.6.0, numpy 2.1.3, safetensors 0.8.0, accelerate 1.15.0, diffusers 0.42.0, transformers 5.20.2, psutil 5.9.5; **xformers not installed** |
| NVIDIA driver / CUDA | Driver 580.178.04; driver max CUDA 13.0; `nvcc` 13.0 present; `CUDA_VISIBLE_DEVICES` unset |
| GPUs | **2 × Tesla T4**, compute capability 7.5 (Turing), PCI `00:04.0` and `00:05.0`. Matched between nvidia-smi and PyTorch by UUID (PyTorch indices 0 and 1) |
| VRAM per GPU | **15.0 GiB** total (15,360 MiB) each; 14.56 GiB free at probe time (448 MiB already in use per device before any OpenVideoLab allocation) |
| TF32 defaults | matmul TF32 **disabled**, cuDNN TF32 enabled (PyTorch defaults) |
| CPU | Intel Xeon @ 2.00 GHz: **4 logical / 4 usable / 2 physical** cores |
| RAM | `/proc/meminfo` 31.35 GiB total, 29.78 GiB available; **cgroup limit 30.00 GiB** (the effective cap) |
| `/kaggle/working` | 19.52 GiB total, 19.50 GiB free |
| `/kaggle/input` | Identical totals to `/kaggle/working`: almost certainly the same filesystem (not provable with schema 1.0; see §18) |
| `/tmp` | Reports 8,157 GiB total / 2,513 GiB free: a large host-level filesystem. The per-session usable share is **unknown**; do not rely on this figure |
| Probe failures | **none** |
| Warnings | multi-GPU (VRAM not pooled); container memory limit below reported RAM |

### 13.2 Precision results (identical on both GPUs)

| Precision | Native (CC 7.5) | Functional test | Max rel. error | Assessment |
| --- | --- | --- | --- | --- |
| FP32 | yes | passed | 1.34e-7 | `native_verified` |
| FP16 | yes | passed | 6.97e-4 | `native_verified` |
| BF16 | no | passed | 4.77e-3 | `fallback_verified` |
| TF32 | no | not run (math mode) | — | `not_native` |
| FP8 (`e4m3fn`) | no | cast round-trip passed | 3.50e-2 | `not_native` (conversion only) |

This is the first execution of `run_functional_tests` on real CUDA hardware.
It ran without errors on both devices, and all errors are within tolerance.
No timing was measured.

### 13.3 Observed vs. documented vs. assumed

| Statement | Basis |
| --- | --- |
| The 4 Kaggle env variables, `/kaggle/input`, `/kaggle/working` and `kaggle_secrets` exist in an interactive GPU session | **Observed** (one session). Batch ("Save & Run All") sessions not yet observed |
| `/kaggle/working` is the persisted output directory; `/kaggle/input` holds attached data read-only | **Kaggle documentation**, not tested by the audit |
| T4 lacks native BF16/TF32/FP8 | **NVIDIA architecture documentation**, consistent with the observed functional results |
| Session time limit and weekly GPU quota | **Not observed**: not detectable by code and not yet reported manually |
| Other accelerators (e.g. P100) | **Not observed** |
| Same results in future sessions | **Assumption**: Kaggle images change; re-run the audit when the image changes |

### 13.4 Implications for later phases (inputs, not decisions)

- **Python 3.13 and PyTorch 2.11 / CUDA 13.0** are what ComfyUI and its custom
  nodes must work with if the preinstalled stack is reused (Phase 02).
- **CUDA 13 and older GPUs.** NVIDIA's CUDA 13.0 release notes drop support for
  architectures older than Turing. If that applies to Kaggle's build, the
  preinstalled `cu130` PyTorch would not run on a P100 (Pascal). *To check*: run
  the audit with the P100 accelerator before supporting it.
- **xformers is absent.** Attention must not assume xformers; PyTorch SDPA is
  the default candidate. Any xformers install would be a Phase 02 decision.
- **FP16 is the only verified fast reduced precision on T4.** BF16 works only
  as a fallback, and no performance claim is made. Models published in BF16
  need FP16 numerical validation (Phase 05).
- **15.0 GiB per GPU, not 30 GiB.** Using the second T4 requires a
  model-specific, verified strategy.
- **30 GiB effective RAM and 2 physical CPU cores** limit CPU offloading and
  CPU-side processing; actual cost is to be measured.
- **About 19.5 GiB in `/kaggle/working`** must hold any persisted outputs, and
  is shared with `/kaggle/input` usage. Large model caches need a plan in
  Phase 03 (e.g. ephemeral `/tmp`, whose real quota is unverified).

### 13.5 Re-running the audit

1. In Kaggle: *File → Import Notebook* → `notebooks/kaggle_hardware_audit.ipynb`.
2. *Settings*: choose the accelerator, and set Internet to *On*. (Option B
   without Internet: attach the repository as a dataset and set
   `LOCAL_SRC_PATH`.)
3. Set `OVL_REF` to the commit to audit, then *Run All*.
4. Download `openvideolab_hardware_profile.json` from *Output* and share it,
   together with the accelerator name, the displayed session/quota limits and
   the commit SHA.

## 14. Known limitations

- Functional precision tests are validated on Turing (T4) only.
- Kaggle signals are confirmed for interactive sessions only, from one observation.
- Only the T4 x2 accelerator has been audited.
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
| Kaggle image changes (Python, PyTorch, CUDA, driver) | Re-run the audit; compare against the archived profile before relying on versions |
| CUDA 13 build may exclude pre-Turing GPUs (P100) | Audit the P100 accelerator before supporting it (§13.4) |
| Batch sessions may expose different signals | Audit a "Save & Run All" run once |
| Session time limits and quota are unknown | Owner to record what Kaggle displays; needed for Phase 06 resumability |
| `/tmp` capacity figure is not a real quota | Never size downloads from it; test actual write capacity in Phase 03 |
| BF16-native models on FP16-only hardware | FP16 numerical validation in Phase 05 |
| Roadmap naming mismatch | The owner's roadmap image names later phases differently (e.g. 02 "Runtime Engineering", 06 "Advanced Video Studio"). **Owner decision needed** before Phase 02 |

## 17. Acceptance checklist

| Criterion | Status |
| --- | --- |
| Hardware detection works without mandatory heavy dependencies | ✅ zero dependencies; fresh-interpreter import test |
| Multiple GPUs reported separately | ✅ observed on Kaggle (2 × T4, 15.0 GiB each, not pooled) |
| Missing hardware information handled correctly | ✅ fixtures; real CPU-only machine |
| Kaggle and local providers can be detected | ✅ Kaggle observed (high confidence); local observed |
| Hardware profiles exported as JSON | ✅ real Kaggle export |
| Diagnostics do not expose secrets | ✅ tests, scans and review of the real profile |
| Automated tests pass | ✅ 103 passed locally; CI green on `ec2846d` |
| Kaggle audit notebook ready | ✅ executed on Kaggle without errors |
| Real Kaggle hardware profile obtained and reviewed | ✅ T4 x2, 2026-11-27 (§13) |

**Phase classification: COMPLETE** for the Kaggle T4 x2 environment. Pending
owner sign-off, plus three optional follow-ups: manual session/quota
observations, a P100 audit, and a batch-session audit.

## 18. Post-validation changes (uncommitted)

Changes made after reviewing the real profile:

1. **Storage locations that share a filesystem are flagged.** The Kaggle
   profile showed `/kaggle/working` and `/kaggle/input` with identical sizes,
   which risks counting the same free space twice (the disk equivalent of
   pooling VRAM). `StorageInfo` gains `same_filesystem_as` (the label of an
   earlier entry with the same `st_dev`). This is an additive change, so
   `SCHEMA_VERSION` becomes **1.1**. It is shown in the CLI summary and in the
   notebook. A test was added.
2. **FP8 note fixed.** A passing FP8 cast round-trip no longer adds the note
   "works in software but without native hardware support", which overstated
   a conversion test. A test was added.
3. **Kaggle profile archived** under `docs/reports/data/`.
4. Documentation updated with observed facts: this report,
   `HARDWARE_DETECTION.md`, `ARCHITECTURE.md` §4.3, `DEVELOPMENT.md` (Python
   policy), `ROADMAP.md`, `README.md` and `CHANGELOG.md`.

Validation after these changes: `ruff check .`, `ruff format --check .` and
`pytest` re-run with 103 passed, 1 skipped (GPU test, no CUDA locally).
