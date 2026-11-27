"""Pinned third-party sources fetched at runtime (never vendored).

A pin is changed only deliberately, after reviewing the upstream release, its
license and its requirements. Record each review in the phase report.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SourcePin:
    name: str
    repository: str
    tag: str
    #: Full commit SHA the tag pointed to when reviewed; the checkout is
    #: verified against this value, not against the (movable) tag.
    commit: str
    #: License identifier as reported by the upstream repository.
    license: str
    #: How and when the license was checked.
    license_evidence: str


COMFYUI = SourcePin(
    name="ComfyUI",
    repository="https://github.com/Comfy-Org/ComfyUI.git",
    tag="v0.46.0",
    commit="a277b5bf213e8a44fa34817b7770b54f86ef4cea",
    license="GPL-3.0",
    license_evidence=(
        "LICENSE file at v0.46.0 is the GNU GPL v3 text; GitHub reports GPL-3.0 "
        "(reviewed 2026-11-27)"
    ),
)
