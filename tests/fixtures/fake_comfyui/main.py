"""Stand-in for ComfyUI's main.py used by lifecycle tests (no PyTorch needed).

Serves a minimal ``GET /system_stats`` on the requested loopback port.
Behaviour is controlled by environment variables:

* ``FAKE_COMFY_EXIT``: exit immediately with this code (simulates a crash).
* ``FAKE_COMFY_DELAY``: seconds to wait before serving (slow startup).
* ``FAKE_COMFY_VERSION``: version string to report (default 0.46.0).
"""

import argparse
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

parser = argparse.ArgumentParser()
parser.add_argument("--listen", default="127.0.0.1")
parser.add_argument("--port", type=int, default=8188)
args, _unknown = parser.parse_known_args()

print("fake ComfyUI starting", flush=True)
if os.environ.get("FAKE_COMFY_EXIT"):
    print("fake ComfyUI crashing on purpose", flush=True)
    sys.exit(int(os.environ["FAKE_COMFY_EXIT"]))
time.sleep(float(os.environ.get("FAKE_COMFY_DELAY", "0")))

STATS = {
    "system": {
        "os": sys.platform,
        "ram_total": 32 * 1024**3,
        "ram_free": 30 * 1024**3,
        "comfyui_version": os.environ.get("FAKE_COMFY_VERSION", "0.46.0"),
        "python_version": sys.version,
        "pytorch_version": "2.11.0+cu130",
        "argv": sys.argv,
    },
    "devices": [
        {
            "name": "cuda:0 Tesla T4",
            "type": "cuda",
            "index": 0,
            "vram_total": 15 * 1024**3,
            "vram_free": 14 * 1024**3,
        }
    ],
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/system_stats":
            self.send_error(404)
            return
        body = json.dumps(STATS).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


HTTPServer((args.listen, args.port), Handler).serve_forever()
