"""ComfyUI process lifecycle and HTTP health check.

ComfyUI runs as a separate process, bound to a loopback address only, and is
reached through its HTTP API. No external tunnel is created or required.
Phase 02 implements start, readiness/health and stop; workflow submission is
planned for Phase 04.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
#: Flags OpenVideoLab controls itself or does not allow (network exposure, manager).
FORBIDDEN_EXTRA_FLAGS = frozenset(
    {"--listen", "--port", "--enable-cors-header", "--enable-manager", "--tls-keyfile"}
)
DEFAULT_START_TIMEOUT_S = 300.0


class ComfyUIError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ComfyDevice:
    name: str | None
    type: str | None
    index: int | None
    vram_total: int | None
    vram_free: int | None


@dataclass(frozen=True, slots=True)
class SystemStats:
    comfyui_version: str | None
    python_version: str | None
    pytorch_version: str | None
    os: str | None
    ram_total: int | None
    ram_free: int | None
    devices: tuple[ComfyDevice, ...]


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _str(value: Any) -> str | None:
    return value if isinstance(value, str) else None


def parse_system_stats(data: Any) -> SystemStats:
    """Tolerant parse of ``GET /system_stats``; unknown fields become ``None``."""
    if not isinstance(data, dict):
        raise ComfyUIError("system_stats is not a JSON object")
    system = data.get("system") if isinstance(data.get("system"), dict) else {}
    devices = data.get("devices") if isinstance(data.get("devices"), list) else []
    return SystemStats(
        comfyui_version=_str(system.get("comfyui_version")),
        python_version=_str(system.get("python_version")),
        pytorch_version=_str(system.get("pytorch_version")),
        os=_str(system.get("os")),
        ram_total=_int(system.get("ram_total")),
        ram_free=_int(system.get("ram_free")),
        devices=tuple(
            ComfyDevice(
                name=_str(d.get("name")),
                type=_str(d.get("type")),
                index=_int(d.get("index")),
                vram_total=_int(d.get("vram_total")),
                vram_free=_int(d.get("vram_free")),
            )
            for d in devices
            if isinstance(d, dict)
        ),
    )


def require_loopback(host: str) -> str:
    if host not in LOOPBACK_HOSTS:
        raise ValueError(f"ComfyUI may only bind to a loopback address, not {host!r}")
    return host


def find_free_port(host: str = "127.0.0.1") -> int:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.socket(family, socket.SOCK_STREAM) as sock:
        sock.bind((require_loopback(host), 0))
        return int(sock.getsockname()[1])


def build_launch_args(
    *,
    host: str,
    port: int,
    base_directory: str,
    extra_args: Sequence[str] = (),
    main_script: str = "main.py",
) -> list[str]:
    """Arguments after the Python executable. Custom nodes are disabled."""
    require_loopback(host)
    for arg in extra_args:
        if arg.split("=", 1)[0] in FORBIDDEN_EXTRA_FLAGS:
            raise ValueError(f"flag not allowed in extra_args: {arg}")
    return [
        main_script,
        "--listen",
        host,
        "--port",
        str(port),
        "--disable-auto-launch",
        "--disable-all-custom-nodes",
        "--base-directory",
        base_directory,
        *extra_args,
    ]


class ComfyUIClient:
    """Minimal JSON client for a loopback ComfyUI server (standard library only)."""

    def __init__(self, host: str, port: int, timeout_s: float = 5.0) -> None:
        require_loopback(host)
        display = f"[{host}]" if ":" in host else host
        self.base_url = f"http://{display}:{port}"
        self.timeout_s = timeout_s

    def get_json(self, path: str) -> Any:
        if not path.startswith("/"):
            raise ValueError("path must start with '/'")
        # Loopback HTTP URL built from validated parts; no user-supplied scheme.
        with urllib.request.urlopen(self.base_url + path, timeout=self.timeout_s) as resp:  # noqa: S310
            return json.loads(resp.read().decode("utf-8"))

    def system_stats(self) -> SystemStats:
        return parse_system_stats(self.get_json("/system_stats"))


class ComfyUIServer:
    """Start, health-check and stop a ComfyUI process. Usable as a context manager."""

    def __init__(
        self,
        *,
        python: str,
        comfyui_dir: Path,
        base_directory: Path,
        log_path: Path,
        host: str = "127.0.0.1",
        port: int | None = None,
        extra_args: Sequence[str] = (),
        main_script: str = "main.py",
    ) -> None:
        self.python = python
        self.comfyui_dir = comfyui_dir
        self.base_directory = base_directory
        self.log_path = log_path
        self.host = require_loopback(host)
        self.port = port or find_free_port(host)
        self.args = build_launch_args(
            host=self.host,
            port=self.port,
            base_directory=str(base_directory),
            extra_args=extra_args,
            main_script=main_script,
        )
        self.client = ComfyUIClient(self.host, self.port)
        self._process: subprocess.Popen[bytes] | None = None
        self._log: TextIO | None = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start(self) -> None:
        if self._process is not None:
            raise ComfyUIError("already started")
        self.base_directory.mkdir(parents=True, exist_ok=True)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = self.log_path.open("w", encoding="utf-8")
        env = {**os.environ, "PYTHONUNBUFFERED": "1"}
        # Fixed argument list; the executable is the provisioned interpreter.
        self._process = subprocess.Popen(  # noqa: S603
            [self.python, *self.args],
            cwd=self.comfyui_dir,
            stdout=self._log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            env=env,
        )

    def wait_until_ready(
        self, timeout_s: float = DEFAULT_START_TIMEOUT_S, poll_s: float = 1.0
    ) -> SystemStats:
        if self._process is None:
            raise ComfyUIError("not started")
        deadline = time.monotonic() + timeout_s
        last_error = "no response yet"
        while time.monotonic() < deadline:
            code = self._process.poll()
            if code is not None:
                raise ComfyUIError(f"ComfyUI exited with code {code}; log tail:\n{self.log_tail()}")
            try:
                return self.client.system_stats()
            except (urllib.error.URLError, OSError, ValueError) as exc:
                last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(poll_s)
        raise ComfyUIError(
            f"ComfyUI not ready after {timeout_s:g}s ({last_error}); log tail:\n{self.log_tail()}"
        )

    def stop(self, timeout_s: float = 20.0) -> int | None:
        process, self._process = self._process, None
        try:
            if process is None:
                return None
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=timeout_s)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=timeout_s)
            return process.returncode
        finally:
            if self._log is not None:
                self._log.close()
                self._log = None

    def log_tail(self, lines: int = 30) -> str:
        if self._log is not None:
            self._log.flush()
        try:
            text = self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return "(no log)"
        return "\n".join(text.splitlines()[-lines:])

    def __enter__(self) -> ComfyUIServer:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()
