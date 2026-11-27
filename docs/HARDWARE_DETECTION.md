# Hardware Detection

> **Status: implemented and validated in Phase 01.** The automated tests use
> synthetic fixtures. Real runs: a CPU-only Windows machine, and a Kaggle
> *GPU T4 x2* session on 2026-11-27
> ([archived profile](reports/data/kaggle_t4x2_2026-11-27.json); see
> `reports/PHASE_01_HARDWARE_INTELLIGENCE_REPORT.md` §13).

OpenVideoLab builds a `HardwareProfile` describing what the current machine
really provides. Later phases (dependency provisioning, memory optimization)
will choose settings from this profile instead of from assumptions.

## Usage

```bash
python -m openvideolab.diagnostics                     # human-readable summary
python -m openvideolab.diagnostics --precision-tests   # + tiny on-GPU checks
python -m openvideolab.diagnostics --output profile.json
python -m openvideolab.diagnostics --json --no-torch
```

```python
from openvideolab.diagnostics import build_hardware_profile, format_summary

profile = build_hardware_profile(run_precision_tests=False)
print(format_summary(profile))
profile.to_json()  # sanitized JSON string
```

On Kaggle, use [`notebooks/kaggle_hardware_audit.ipynb`](../notebooks/kaggle_hardware_audit.ipynb).

## Module layout

| Module | Role | Platform knowledge |
| --- | --- | --- |
| `hardware/profile.py` | Frozen dataclasses, JSON export, schema version | none |
| `hardware/commands.py` | Safe command runner (argument lists, no shell, timeouts) | none |
| `hardware/nvidia.py` | `nvidia-smi` / `nvcc` probes and parsers, architecture table | none |
| `hardware/system.py` | OS, Python, CPU, RAM, cgroup limit, disk | OS only |
| `hardware/torch_probe.py` | Optional PyTorch probe (lazy import) | none |
| `hardware/precision.py` | Precision assessment, optional functional tests | none |
| `hardware/classification.py` | Conservative resource tiers | none |
| `hardware/sanitize.py` | Redaction before export | none |
| `hardware/collect.py` | Assembles the profile; receives provider data as input | none |
| `providers/` | `Provider` interface, `KaggleProvider`, `LocalProvider` | **only here** |
| `diagnostics.py` | Entry point wiring a provider to the probes; CLI | none |

`hardware/` never imports `providers/`. Provider adapters produce plain data
(`ProviderInfo`, storage paths) consumed by `collect_hardware_profile`.

## Detection methodology

| Information | Primary source | Fallback | When unavailable |
| --- | --- | --- | --- |
| OS, architecture | `platform` | — | `None` |
| Linux distribution | `/etc/os-release` | — | `None` |
| Container | `/.dockerenv`, `/proc/1/cgroup` (Linux) | — | `None` |
| Python version/executable | `sys`, `platform` | — | always available |
| Package versions | `importlib.metadata` (nothing imported) | — | `None` per package |
| Logical cores | `os.cpu_count()` | — | `None` |
| Usable cores | `os.sched_getaffinity` (Linux) | — | `None` |
| Physical cores | `/proc/cpuinfo` (unique physical id, core id) | `sysctl` (macOS), CIM via PowerShell (Windows), `psutil` if installed | `None` + probe failure |
| RAM total/available | `/proc/meminfo` | `GlobalMemoryStatusEx` (Windows), `psutil` | `None` + probe failure |
| Container memory limit | cgroup v2 `memory.max`, v1 `memory.limit_in_bytes` | — | `None` (no limit / unknown) |
| Disk | `shutil.disk_usage` on provider paths; `st_dev` to detect shared filesystems | — | `exists: false` or failure |
| GPUs, VRAM, driver, compute capability | `nvidia-smi --query-gpu` | PyTorch device properties | empty list |
| Driver's max CUDA version | `nvidia-smi` header | — | `None` |
| CUDA toolkit | `nvcc --version` | — | `None` (normal on many images) |
| PyTorch, CUDA build, cuDNN | `torch` (only if installed) | — | `installed: false` |

Rules:

* **No fabricated values.** Anything unknown is `None`, and the reason is
  appended to `probe_failures` (`not_found`, `timeout`, `command_failed`,
  `parse_error`, `unavailable`, `error`).
* **Per-device GPUs.** Each GPU is a separate `GpuDevice`. No field sums VRAM
  across devices; a test asserts the pooled total never appears in the profile.
* **nvidia-smi first.** It needs no Python package and does not create a CUDA
  context. PyTorch fills gaps (e.g. compute capability on old drivers) and
  reports PyTorch's device index. Devices are matched by UUID; if UUIDs are
  missing, by position only when counts match (with a warning).
* **Driver CUDA ≠ runtime CUDA.** `driver_max_cuda_version` is the highest CUDA
  the driver supports; `torch.cuda_build_version` is what PyTorch was built
  with. They are reported separately.
* **Commands** run as fixed argument lists resolved with `shutil.which`, never
  through a shell, with explicit timeouts (10–20 s). A command string is
  rejected with `TypeError`.
* **Side effects.** Querying PyTorch device properties initializes the CUDA
  runtime in the current process. Free VRAM is read through PyTorch only if
  `nvidia-smi` is unavailable. Nothing is installed or modified.

## Provider detection methodology

| Provider | Detection rule | Status |
| --- | --- | --- |
| `KaggleProvider` | ≥ 1 Kaggle environment variable **and** ≥ 1 Kaggle path | implemented |
| `LocalProvider` | fallback when no specific provider matches | implemented |
| `ColabProvider`, `RunPodProvider` | — | planned (add to `SPECIFIC_PROVIDERS`) |

Kaggle signals (presence only; values are not recorded). Batch ("Save & Run
All") sessions have not been audited yet:

| Signal | Kind | Reliability |
| --- | --- | --- |
| `KAGGLE_KERNEL_RUN_TYPE` | env | observed in an interactive T4 x2 session (2026-11-27); value `Interactive`; not officially documented |
| `KAGGLE_URL_BASE` | env | observed in an interactive T4 x2 session (2026-11-27) |
| `KAGGLE_DATA_PROXY_URL` | env | observed in an interactive T4 x2 session (2026-11-27) |
| `KAGGLE_KERNEL_INTEGRATIONS` | env | observed in an interactive T4 x2 session (2026-11-27) |
| `/kaggle/input` | path | documented dataset mount point; observed in an interactive T4 x2 session (2026-11-27) |
| `/kaggle/working` | path | documented notebook output directory; observed in an interactive T4 x2 session (2026-11-27) |
| `kaggle_secrets` module | package | Kaggle's preinstalled secrets client, located with `find_spec` only (not imported); observed in an interactive T4 x2 session (2026-11-27) |

Confidence: `high` with ≥ 2 environment signals plus a path, otherwise
`medium`. A partial match (only env, or only paths) falls back to `local` with
a note. The only value retained is the run type, when it is a plain word.

## Precision assessment methodology

Each (GPU, precision) pair records three independent axes and a derived
assessment:

| Axis | Values | Source |
| --- | --- | --- |
| `hardware_native` | yes / no / unknown | compute capability (table below) |
| `software_available` | yes / no / unknown | dtype or flag exists in installed PyTorch (unknown without PyTorch) |
| `functional_test` | passed / failed / error / not_run | optional tiny on-device test |

| Precision | Native from compute capability | Functional test |
| --- | --- | --- |
| FP32 | all | 64×64 matmul vs float64 reference, TF32 disabled, tolerance 1e-4 |
| TF32 | ≥ 8.0 (Ampere) | none (math mode, not a dtype) |
| FP16 | ≥ 5.3 (tensor cores ≥ 7.0; CC 6.1 has very low throughput) | matmul, tolerance 1e-2 |
| BF16 | ≥ 8.0 | matmul, tolerance 5e-2 |
| FP8 | ≥ 8.9 (Ada, Hopper, Blackwell) | `float8_e4m3fn` cast round-trip only, tolerance 1e-1 |

Error metric: `max|out − ref| / max|ref|`. No timing is measured.

Derived `assessment`:

| Native | Test passed | Assessment |
| --- | --- | --- |
| yes | yes | `native_verified` |
| yes | not run | `native_unverified` |
| no | yes | `fallback_verified` (works, but not hardware-accelerated) |
| no | not run | `not_native` |
| any | failed / error | `failed` |
| unknown | any | `unknown` |

A passing test is never interpreted as native acceleration. The FP8 cast test
can never yield `native_verified`, because a cast proves storage/conversion
only, not FP8 compute. Example: on a T4 (CC 7.5), BF16 may pass functionally
through PyTorch's fallback paths; it is reported as `fallback_verified`.

## Classification

Tiers use the **largest single device**; VRAM is never pooled.

| Tier | Rule | Examples (device-reported memory) |
| --- | --- | --- |
| `cpu_only` | no CUDA-capable NVIDIA GPU | |
| `gpu_limited` | < 12 GiB | 6–11 GB consumer cards |
| `gpu_standard` | 12 – < 20 GiB | T4 / P100 16 GB (report ≈ 15–16 GiB) |
| `gpu_high` | ≥ 20 GiB | 24 GB class (report ≈ 22–23.5 GiB) and above |
| `gpu_unknown` | GPUs present, memory unknown | |

`multi_gpu` is a separate flag. Tiers say nothing about any model's
compatibility; model guidance requires measured benchmarks (later phase).

## Profile schema (version 1.1)

Top-level keys: `schema_version`, `detected_at` (UTC ISO 8601), `provider`,
`system`, `runtime` (`python`, `cuda`, `torch`), `cpu`, `memory`, `storage`,
`gpus`, `precision`, `classification`, `warnings`, `probe_failures`.
Sizes are integers in bytes. See `src/openvideolab/hardware/profile.py`.

Version 1.1 (additive) adds `storage[].same_filesystem_as`: the label of an
earlier entry on the same filesystem. Such entries share one free-space pool
and must not be added up (on Kaggle, `/kaggle/working` and `/kaggle/input`
reported identical sizes).

## Privacy and sanitization

Never collected: environment variable values (except an allow-listed run
type), tokens, credentials, hostnames, raw GPU UUIDs (only a 12-hex-character
SHA-256 fingerprint). On export (`to_json`, `format_summary`, CLI output):

* home directory → `~`; user name → `<user>`; host name → `<host>`;
* values under keys matching token/secret/password/credential/api key/auth/
  cookie/session id → `<redacted>` (defense in depth).
