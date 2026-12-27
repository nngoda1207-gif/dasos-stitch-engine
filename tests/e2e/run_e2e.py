"""Starts the browser preview server on a free port and runs the Node E2E suite against it.
Usage: python tests/e2e/run_e2e.py   (needs node and `npm install` in tests/e2e once)"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main() -> int:
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    server = subprocess.Popen([sys.executable, str(ROOT / "webapp" / "server.py"), "--port", str(port)],
                              cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(url + "api/health", timeout=1)
                break
            except OSError:
                time.sleep(0.1)
        env = {**os.environ, "DASOS_BASE_URL": url}
        results = []
        for script in ("phase1_preview.mjs", "phase2_flow.mjs"):
            r = subprocess.run(["node", script], cwd=HERE, env=env)
            results.append((script, r.returncode))
        for script, code in results:
            print(f"{script}: {'PASS' if code == 0 else 'FAIL'}")
        return 0 if all(c == 0 for _, c in results) else 1
    finally:
        server.terminate()


if __name__ == "__main__":
    raise SystemExit(main())
