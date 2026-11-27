# notebooks

Thin entry-point notebooks for supported providers (starting with Kaggle) will
live here. Notebooks must stay thin: logic belongs in the `openvideolab`
package so it can be tested.

Commit notebooks with outputs cleared.

| Notebook | Purpose |
| --- | --- |
| [`kaggle_comfyui_runtime.ipynb`](kaggle_comfyui_runtime.ipynb) | Phase 02: provisions pinned ComfyUI in `/tmp/openvideolab` (reusing Kaggle's PyTorch), starts it on loopback, health-checks and stops it, and exports a sanitized report. No model weights, no tunnel. |
| [`kaggle_hardware_audit.ipynb`](kaggle_hardware_audit.ipynb) | Phase 01: records the real hardware and software of a Kaggle GPU session and exports a sanitized JSON profile. Installs only the dependency-free `openvideolab` package; never reinstalls PyTorch/CUDA or downloads models. |
