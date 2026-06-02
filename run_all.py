#!/usr/bin/env python3
"""Launch all three services for the desktop demo, then wait.

    python run_all.py

Starts the PMU simulator, the gateway, and the static web server as child
processes, prints where to point your browser, and shuts them all down cleanly
on Ctrl-C. Pure stdlib -- no install step required.
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time

PYTHON = sys.executable
WEB_PORT = 8088
PMU_PORT = 9009
WS_PORT = 8765

SERVICES = [
    ("simulator", [PYTHON, "-m", "simulator.pmu_sim", "--port", str(PMU_PORT), "--rate", "50"]),
    ("gateway", [PYTHON, "-m", "gateway.server", "--pmu-port", str(PMU_PORT), "--ws-port", str(WS_PORT)]),
    ("webapp", [PYTHON, "-m", "webapp.static_server", "--port", str(WEB_PORT)]),
]


def main() -> int:
    procs: list[tuple[str, subprocess.Popen]] = []
    try:
        for name, cmd in SERVICES:
            procs.append((name, subprocess.Popen(cmd)))
            time.sleep(0.4)  # let each bind its port before the next starts

        print("\n" + "=" * 58)
        print("  C37.118 gateway demo is running")
        print(f"  -> open  http://localhost:{WEB_PORT}/  in your browser")
        print("  Press Ctrl-C to stop everything.")
        print("=" * 58 + "\n")

        # Block until interrupted, surfacing any child that dies early.
        while True:
            for name, proc in procs:
                if proc.poll() is not None:
                    print(f"[run_all] '{name}' exited with code {proc.returncode}")
                    return 1
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\n[run_all] shutting down…")
        return 0
    finally:
        for _name, proc in procs:
            if proc.poll() is None:
                proc.send_signal(signal.SIGINT)
        for _name, proc in procs:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    raise SystemExit(main())
