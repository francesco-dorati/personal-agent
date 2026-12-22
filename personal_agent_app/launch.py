"""Start the app for the Mac window: pick a free port, run Reflex in production
mode on this computer only, and print `READY <url>` once the page answers.

    .venv/bin/python -m personal_agent_app.launch

PA_PORT fixes the port. PA_PUBLIC_URL is the address your phone opens (the Tailscale Serve
address, see jetson/install.sh): the page then talks to that address, and only pages from it
may connect. The app itself still listens on this computer only.

Stops Reflex when it is stopped itself, or when the Mac app that started it goes away.
"""
from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def main() -> None:
    port = int(os.environ.get("PA_PORT") or free_port())
    url = f"http://127.0.0.1:{port}/"
    reflex = Path(sys.executable).with_name("reflex.exe" if os.name == "nt" else "reflex")
    env = {**os.environ, "PA_PICS": "1"}              # one port: the pages can ask for /pic (pics.py)
    public = env.get("PA_PUBLIC_URL", "").rstrip("/")
    if public:
        env["REFLEX_API_URL"] = env["REFLEX_DEPLOY_URL"] = public
    proc = subprocess.Popen(
        [str(reflex), "run", "--env", "prod", "--single-port", "--frontend-port", str(port),
         "--backend-host", "127.0.0.1", "--loglevel", "warning"],
        cwd=REPO, env=env, stdout=sys.stderr, stderr=sys.stderr,
        start_new_session=(os.name != "nt"),
    )

    def stop(*_: object) -> None:
        if proc.poll() is None:
            try:
                if os.name != "nt":
                    os.killpg(proc.pid, signal.SIGTERM)
                else:
                    proc.terminate()
                proc.wait(timeout=8)
            except Exception:
                if os.name != "nt":
                    os.killpg(proc.pid, signal.SIGKILL)
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    if os.environ.get("PA_APP_CHILD"):              # the Mac app quit without stopping us
        parent = os.getppid()

        def watch() -> None:
            while True:
                time.sleep(1)
                if os.getppid() != parent:
                    stop()
        threading.Thread(target=watch, daemon=True).start()

    # The first start installs the page's packages and can take a few minutes.
    deadline = time.time() + 900
    while time.time() < deadline and proc.poll() is None:
        if answers(url):
            print(f"READY {url}", flush=True)
            break
        time.sleep(0.4)
    else:
        print("The app didn't start: see the log above.", file=sys.stderr)
        stop()
    proc.wait()


if __name__ == "__main__":
    main()
