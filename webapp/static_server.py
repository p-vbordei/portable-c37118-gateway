"""Serve the single-page visualization over plain HTTP.

This is the third service. On the desktop it is a separate process; on the
ESP32-S3 this responsibility folds back into the firmware (which serves the page
from flash *and* runs the WebSocket). Keeping it tiny and dependency-free makes
that future merge trivial.

Run:  python -m webapp.static_server --port 8000
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import socketserver

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):  # keep the console focused on the gateway
        pass


class _ReusableServer(socketserver.TCPServer):
    # Set on the class so it takes effect *before* bind -- avoids "address
    # already in use" on a quick restart while the old socket is in TIME_WAIT.
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Static host for the phasor UI")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8088)
    args = parser.parse_args()

    handler = functools.partial(_QuietHandler, directory=_THIS_DIR)
    try:
        httpd = _ReusableServer((args.host, args.port), handler)
    except OSError as exc:
        print(f"[webapp] cannot bind {args.host}:{args.port} ({exc}). "
              f"Is the port in use? Try --port <other>.")
        raise SystemExit(1)
    with httpd:
        print(f"[webapp] serving {_THIS_DIR} on http://{args.host}:{args.port}")
        print(f"[webapp] open http://localhost:{args.port}/ in your browser")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n[webapp] stopped")


if __name__ == "__main__":
    main()
