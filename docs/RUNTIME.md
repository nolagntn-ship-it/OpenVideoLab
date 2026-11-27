# Runtime: ComfyUI Provisioning and Control

> **Status: implemented in Phase 02.** Validated by automated tests with
> simulated git/pip and a fake ComfyUI process, and by a real local run
> against GitHub (fetch, verification, venv creation, PyTorch refusal).
> **Real Kaggle validation is pending** (see
> `reports/PHASE_02_RUNTIME_ENGINEERING_REPORT.md`).

## Usage

```bash
python -m openvideolab.runtime provision --dry-run   # fetch ComfyUI, plan installs
python -m openvideolab.runtime provision             # install, write lock record
python -m openvideolab.runtime check --output health.json   # start, health-check, stop
```

```python
from openvideolab import runtime

root = runtime.resolve_runtime_root()
result = runtime.provision_comfyui(root)  # mode="venv" by default
report = runtime.check_comfyui(root, timeout_s=600)
```

On Kaggle, use [`notebooks/kaggle_comfyui_runtime.ipynb`](../notebooks/kaggle_comfyui_runtime.ipynb).

## What gets installed, and where

| Item | Value |
| --- | --- |
| ComfyUI | `v0.46.0`, commit `a277b5bf213e8a44fa34817b7770b54f86ef4cea`, from `https://github.com/Comfy-Org/ComfyUI.git` (`dependencies/pins.py`) |
| Runtime root | `--root`, else `$OPENVIDEOLAB_HOME`, else the provider default: Kaggle `/tmp/openvideolab` (ephemeral, outside saved output); local `%LOCALAPPDATA%\openvideolab` or `~/.cache/openvideolab` |
| Layout | `comfyui/<commit12>/` checkout, `venv/`, `data/` (ComfyUI base directory), `logs/`, `constraints.txt`, `pip-plan.json`, `comfyui-lock.json` |

## Dependency policy

1. **PyTorch is never installed by OpenVideoLab.** `torch`, `torchvision`,
   `torchaudio`, `triton`, `xformers` and every `nvidia-*` wheel are
   *protected*. If ComfyUI requires a protected package that the environment
   lacks, provisioning stops with an error. On Kaggle the preinstalled
   PyTorch (2.11.0+cu130, observed in Phase 01) is reused.
2. **Constraints.** Every pip call receives `constraints.txt`, which pins the
   installed versions of protected packages.
3. **Plan first.** `pip install --dry-run --report` lists what would be
   installed, with license metadata. A plan that touches a protected package
   is refused.
4. **Verify after.** Protected versions are compared before and after the
   install. Any difference is an error, and the lock records it.
5. **Isolation (default `venv` mode).** A virtual environment created with
   `--system-site-packages` sees the provider's PyTorch, while new packages
   land only in the venv, leaving the base environment untouched. `current`
   mode (install into the running interpreter) must be requested explicitly,
   e.g. if `venv` is unavailable.
6. **Requirements file safety.** ComfyUI's `requirements.txt` may contain
   package names only. Pip options such as `--index-url`, `-r` or `-e` are
   rejected until reviewed.
7. **Source verification.** ComfyUI is fetched with `git fetch --depth 1` **by
   commit SHA**, and `HEAD` is verified. An existing checkout is reused only
   if it is clean and at exactly that commit; otherwise nothing is deleted
   and an error is raised.

## Process control

- ComfyUI is started as a separate process with
  `main.py --listen 127.0.0.1 --port <free port> --disable-auto-launch
  --disable-all-custom-nodes --base-directory <root>/data`.
- **Loopback only.** Any non-loopback host is rejected. Extra flags cannot
  override `--listen`/`--port` or enable the manager, CORS or TLS.
- **No custom nodes.** Custom nodes are disabled; the allow-list is empty in
  Phase 02.
- **No tunnel.** Nothing is exposed outside the machine. The web UI is not
  offered.
- **Readiness.** `GET /system_stats` is polled until it answers or a timeout
  expires (default 300 s, notebook 600 s). An early process exit is reported
  with the log tail. The reported `comfyui_version` must match the pin.
- **Stop.** The process is terminated, then killed if needed. Logs are kept in
  `<root>/logs/`.

## Lock record (`comfyui-lock.json`, schema 1.0)

The lock record contains:

- the ComfyUI repository, tag, commit and license;
- the environment mode, Python version and executable (sanitized);
- the SHA-256 of `requirements.txt`;
- protected package versions before and after, and `protected_unchanged`;
- the planned packages with license metadata;
- every version change (`changed`);
- per-step wall-clock seconds. These are single-run observations, not
  benchmarks.

## Not yet implemented

- Workflow submission and output collection (Phase 04).
- Model paths (`extra_model_paths.yaml`) and model downloads (Phase 03).
- Custom node allow-list (empty).
- Session-level orchestration beyond provision + health check.
