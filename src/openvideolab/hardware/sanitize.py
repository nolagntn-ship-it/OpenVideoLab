"""Redaction of identifying information before diagnostics are shared.

Profiles never collect environment variable values, tokens or hostnames on
purpose; this module is a second line of defense applied on export:

* the home directory prefix is replaced by ``~``;
* the current user name and host name are replaced by placeholders;
* values under keys that look sensitive (token, secret, password, ...) are
  replaced by ``<redacted>``.
"""

from __future__ import annotations

import getpass
import platform
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REDACTED = "<redacted>"
_SENSITIVE_KEY = re.compile(
    r"(token|secret|passw|credential|api[_-]?key|auth|cookie|session[_-]?id)", re.I
)
# Short or generic account names would cause false-positive replacements.
_GENERIC_NAMES = frozenset({"root", "user", "admin", "jovyan", "localhost"})
_MIN_NAME_LEN = 3


@dataclass(frozen=True, slots=True)
class Redactions:
    home: str | None
    username: str | None
    hostname: str | None

    @classmethod
    def from_environment(cls) -> Redactions:
        try:
            home = str(Path.home())
        except (RuntimeError, KeyError, OSError):
            home = None
        try:
            username = getpass.getuser()
        except (KeyError, OSError, ImportError):
            username = None
        hostname = platform.node() or None
        return cls(home=home, username=username, hostname=hostname)


def _usable(name: str | None) -> bool:
    return bool(name) and len(name) >= _MIN_NAME_LEN and name.lower() not in _GENERIC_NAMES


def sanitize_text(text: str, redactions: Redactions | None = None) -> str:
    r = redactions or Redactions.from_environment()
    if r.home and len(r.home) > 1:
        for variant in {r.home, r.home.replace("\\", "/")}:
            text = re.sub(re.escape(variant), "~", text, flags=re.I)
    if _usable(r.username):
        text = re.sub(rf"(?<![\w-]){re.escape(r.username)}(?![\w-])", "<user>", text, flags=re.I)
    if _usable(r.hostname):
        text = re.sub(rf"(?<![\w-]){re.escape(r.hostname)}(?![\w-])", "<host>", text, flags=re.I)
    return text


def sanitize(obj: Any, redactions: Redactions | None = None) -> Any:
    """Return a redacted deep copy of plain data (dicts, lists, tuples, scalars)."""
    r = redactions or Redactions.from_environment()
    if isinstance(obj, dict):
        return {
            k: (REDACTED if isinstance(k, str) and _SENSITIVE_KEY.search(k) else sanitize(v, r))
            for k, v in obj.items()
        }
    if isinstance(obj, list | tuple):
        return [sanitize(v, r) for v in obj]
    if isinstance(obj, str):
        return sanitize_text(obj, r)
    return obj
