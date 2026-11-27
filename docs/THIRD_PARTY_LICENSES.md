# Third-Party Components and Licenses

This registry lists third-party components that OpenVideoLab **fetches or
uses at runtime**. OpenVideoLab's own code is Apache-2.0. Each component
listed here keeps its own license.

> This document records facts and the project's reasoning. It is **not legal
> advice**. Obtain a legal review before distributing any bundle (e.g. a
> container image or archive) that includes third-party components.

## Distribution model

OpenVideoLab redistributes no third-party code or model weights. The user's
own session downloads them directly from upstream (GitHub, PyPI) when the
user runs provisioning. The repository and the `openvideolab` wheel contain
only original Apache-2.0 code (verified: the wheel holds only `openvideolab/`
modules and the license).

## Runtime components

| Component | Version / pin | License | Evidence | How OpenVideoLab uses it |
| --- | --- | --- | --- | --- |
| ComfyUI | `v0.46.0` @ `a277b5bf213e8a44fa34817b7770b54f86ef4cea` | GPL-3.0 | `LICENSE` at the tag is the GNU GPL v3 text; GitHub reports `GPL-3.0` (checked 2026-11-27) | Fetched at runtime by the user's session; run as a **separate process**; controlled only over its local HTTP API. OpenVideoLab does not import, link, modify or ship ComfyUI code |
| ComfyUI's Python requirements | resolved per run | various | Each installed package and its license metadata are recorded in `comfyui-lock.json` | Installed into the runtime venv from PyPI by the user's session |
| PyTorch and CUDA wheels | provider-preinstalled (Kaggle: torch 2.11.0+cu130) | BSD-3-Clause (PyTorch); NVIDIA wheels under NVIDIA licenses | Provider image | Reused as-is, never installed or redistributed |
| Custom nodes | none | — | Allow-list empty in Phase 02 | Disabled (`--disable-all-custom-nodes`) |
| Model weights | none yet | — | Model license registry planned for Phase 03 | — |

### Spot-checked ComfyUI dependencies (PyPI metadata, 2026-11-27)

These were checked because they are ComfyUI-specific or new:

| Package | License (PyPI) |
| --- | --- |
| comfy-kitchen 0.2.41 | Apache-2.0 |
| comfy-angle | BSD-3-Clause |
| spandrel | MIT |
| kornia | Apache-2.0 |
| comfy-aimdo 0.6.0, comfyui-frontend-package 1.59.6 | not declared in PyPI metadata: **to review** |

The lock record's `installed` list gives the full set for a given run.
Entries with `license: null` must be reviewed before any distribution.

## GPL-3.0 considerations (ComfyUI)

- OpenVideoLab communicates with ComfyUI as a separate program over HTTP and
  does not combine code with it. Under the project's current understanding,
  this keeps OpenVideoLab's own code under Apache-2.0. This point should be
  confirmed by legal review if the distribution model changes.
- If OpenVideoLab ever ships ComfyUI itself (for example in a container
  image), that bundle must comply with GPL-3.0: provide source, keep license
  notices, and use GPL-compatible terms for the combined distribution where
  applicable. Apache-2.0 code may be included in GPL-3.0 works, but not the
  reverse.
- Changes to ComfyUI must not be made in this repository. Upstream fixes go to
  upstream.

## Review procedure for a new or updated component

1. Identify the exact version or commit and read its license file at that
   version.
2. Record it in this table, with evidence and date.
3. For Python dependencies, inspect the dry-run plan and lock record. Resolve
   unknown licenses before relying on the package by default.
4. Note any usage restrictions (e.g. model licenses with acceptable-use
   clauses) and surface them to users.
