"""Minimal, conservative parsing of a pip requirements file."""

from __future__ import annotations

import re

_NAME = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)")


class UnsupportedRequirementsError(ValueError):
    """The file uses pip options (e.g. ``--index-url``, ``-r``) or unparsable lines."""


def normalize_name(name: str) -> str:
    """PEP 503 normalization: case-insensitive, runs of ``-_.`` become ``-``."""
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_requirement_names(text: str) -> list[str]:
    """Return normalized distribution names, in file order.

    Option lines are rejected rather than ignored: an upstream change adding an
    extra index or a nested file must be reviewed before it can take effect.
    """
    names: list[str] = []
    for line_no, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if line.startswith("-"):
            raise UnsupportedRequirementsError(f"line {line_no}: pip option not allowed: {line}")
        match = _NAME.match(line)
        if match is None:
            raise UnsupportedRequirementsError(f"line {line_no}: cannot parse: {line}")
        names.append(normalize_name(match.group(1)))
    return names
