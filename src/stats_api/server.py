"""Run the Courtside stats API as an HTTP server: ``python3 server.py``.

Listens on env ``PORT`` (default 8080) on all interfaces (env ``HOST`` to change
that), one thread per request. On SIGTERM (what systemd, ECS and an Auto Scaling
scale-in send) it stops accepting new connections, lets requests in flight
finish, and exits 0. One log line per request goes to stdout, which ends up in
journald on EC2 and in CloudWatch Logs on Fargate.

``STARTUP_DELAY_S`` makes it wait before it starts listening, so health checks
fail for that long: a lab uses it to show why warm-up and grace periods exist.
"""

from __future__ import annotations

import os
import signal
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    server_version = "courtside-stats/1"
    protocol_version = "HTTP/1.0"  # one request per connection: simple, and shutdown never waits on idle keep-alives

    def _serve(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(min(length, 1_000_000)) if length else b""
        path, _, query = self.path.partition("?")
        started = time.perf_counter()
        status, headers, payload = app.dispatch(self.command, path, query, body)
        self._elapsed_ms = (time.perf_counter() - started) * 1000  # send_response() logs, so set it first
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_PUT = do_POST = do_DELETE = do_HEAD = do_PATCH = _serve

    def log_request(self, code="-", size="-") -> None:
        elapsed = getattr(self, "_elapsed_ms", 0.0)
        sys.stdout.write(f'{self.address_string()} "{self.requestline}" {code} {elapsed:.1f}ms\n')
        sys.stdout.flush()


class Server(ThreadingHTTPServer):
    daemon_threads = False   # wait for requests in flight on shutdown
    block_on_close = True
    allow_reuse_address = True


def main() -> int:
    host = os.environ.get("HOST", "0.0.0.0")  # noqa: S104 - a server behind a load balancer listens on all interfaces
    port = int(os.environ.get("PORT", "8080"))
    delay = app.startup_delay()
    if delay:
        print(f"waited STARTUP_DELAY_S={delay:g}s before listening", flush=True)
    app.season()  # fail fast if season.json is missing
    httpd = Server((host, port), Handler)

    def stop(signum, _frame):
        print(f"signal {signum}: finishing requests in flight, then exiting", flush=True)
        threading.Thread(target=httpd.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(f"courtside stats API ({app.compute_label()}) listening on {host}:{httpd.server_address[1]}", flush=True)
    try:
        httpd.serve_forever(poll_interval=0.5)
    finally:
        httpd.server_close()
    print("stopped", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
