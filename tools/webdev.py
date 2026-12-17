"""Local preview server for the Courtside web app.

Serves ``src/web/`` as static files and answers ``GET /api/...`` from the fixture
data under ``src/web/dev-fixtures/<panel>/``, so a panel can be written and looked
at without any AWS. Standard library only; binds to 127.0.0.1.

    python tools/webdev.py                      # http://127.0.0.1:8770/
    python tools/webdev.py --latency-ms 600     # every /api answer waits 0.6 s
    python tools/webdev.py --missing plays,film # those panels' routes answer 404

Fixture format (also documented in src/web/README.md): each panel directory holds a
``routes.json`` that maps a route pattern to a JSON file in the same directory:

    {
      "/api/scores": "scores.json",
      "/api/scores/{game_id}": "game-{game_id}.json",
      "/api/scores/g099": {"status": 503, "file": "unavailable.json"}
    }

``{name}`` in a pattern matches one path segment of letters, digits, ``_`` or ``-``
and is substituted into the file name. A value may also be an object with ``file``
(optional) and ``status`` (default 200) to preview an error. Literal patterns win
over patterns with parameters. Anything unmatched, or a file that does not exist,
answers 404 ``{"message": "Not Found"}``, as API Gateway does for a missing route.
Fixtures are re-read on every request, so edits show on the next reload.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import threading
import time
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import unquote, urlsplit

REPO = Path(__file__).resolve().parent.parent
WEB_ROOT = REPO / "src" / "web"
FIXTURES = WEB_ROOT / "dev-fixtures"
DEFAULT_PORT = 8770
HOST = "127.0.0.1"

SEGMENT = re.compile(r"^[A-Za-z0-9_-]+$")
NOT_FOUND = {"message": "Not Found"}


class Route:
    """One ``routes.json`` entry: a pattern such as ``/api/scores/{game_id}`` and what it answers."""

    def __init__(self, panel: str, pattern: str, target, base: Path):
        self.panel = panel
        self.pattern = pattern
        self.base = base
        if isinstance(target, str):
            target = {"file": target}
        if not isinstance(target, dict):
            raise ValueError(f"{panel}/routes.json: {pattern!r} must map to a file name or an object")
        self.file: Optional[str] = target.get("file")
        self.status = int(target.get("status", 200))
        self.parts = [p for p in pattern.strip("/").split("/")]
        self.params = sum(1 for p in self.parts if p.startswith("{") and p.endswith("}"))

    def match(self, parts: list) -> Optional[dict]:
        if len(parts) != len(self.parts):
            return None
        values = {}
        for want, got in zip(self.parts, parts):
            if want.startswith("{") and want.endswith("}"):
                if not SEGMENT.match(got):
                    return None
                values[want[1:-1]] = got
            elif want != got:
                return None
        return values

    def resolve(self, values: dict) -> Optional[Path]:
        """The fixture file for these parameter values, or None if it does not exist."""
        if not self.file:
            return None
        name = self.file
        for key, value in values.items():
            name = name.replace("{" + key + "}", value)
        path = (self.base / name).resolve()
        if self.base.resolve() not in path.parents or not path.is_file():
            return None
        return path


def load_routes(fixtures: Path, missing: Iterable[str] = ()) -> list:
    """Every route from every ``<fixtures>/<panel>/routes.json``, most specific first.

    Panels named in ``missing`` are skipped, so their routes answer 404.
    """
    skip = set(missing)
    routes = []
    if not fixtures.is_dir():
        return routes
    for panel_dir in sorted(p for p in fixtures.iterdir() if p.is_dir()):
        if panel_dir.name in skip:
            continue
        spec = panel_dir / "routes.json"
        if not spec.is_file():
            continue
        try:
            table = json.loads(spec.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"webdev: ignoring {spec}: {exc}", file=sys.stderr)
            continue
        for pattern, target in table.items():
            if pattern.startswith("$"):  # "$comment" and friends
                continue
            try:
                routes.append(Route(panel_dir.name, pattern, target, panel_dir))
            except (ValueError, TypeError) as exc:
                print(f"webdev: {exc}", file=sys.stderr)
    # Literal routes before parameterised ones; otherwise keep file order (stable sort).
    routes.sort(key=lambda r: r.params)
    return routes


def answer(path: str, fixtures: Path, missing: Iterable[str] = ()) -> tuple:
    """``(status, body_bytes, panel_or_None)`` for ``GET <path>`` under ``/api/``."""
    parts = [unquote(p) for p in urlsplit(path).path.strip("/").split("/")]
    for route in load_routes(fixtures, missing):
        values = route.match(parts)
        if values is None:
            continue
        if route.file is None:
            return route.status, json.dumps({"message": HTTPStatus(route.status).phrase}).encode(), route.panel
        file = route.resolve(values)
        if file is None:
            return 404, json.dumps(NOT_FOUND).encode(), route.panel
        return route.status, file.read_bytes(), route.panel
    return 404, json.dumps(NOT_FOUND).encode(), None


class Handler(SimpleHTTPRequestHandler):
    """Static files from the web root; ``/api/...`` from fixtures."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml"}

    def __init__(self, *args, fixtures: Path, latency_ms: int, missing: frozenset, quiet: bool, **kwargs):
        self.fixtures = fixtures
        self.latency_ms = latency_ms
        self.missing = missing
        self.quiet = quiet
        super().__init__(*args, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def is_api(self) -> bool:
        p = urlsplit(self.path).path
        return p == "/api" or p.startswith("/api/")

    def send_json(self, status: int, body: bytes):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if not self.is_api():
            return super().do_GET()
        if self.latency_ms:
            time.sleep(self.latency_ms / 1000)
        status, body, _ = answer(self.path, self.fixtures, self.missing)
        self.send_json(status, body)

    def do_HEAD(self):
        if not self.is_api():
            return super().do_HEAD()
        status, body, _ = answer(self.path, self.fixtures, self.missing)
        self.send_json(status, body)

    def refuse(self):
        if self.is_api():
            self.send_json(405, json.dumps({"message": "webdev answers GET only; writes need the real API"}).encode())
        else:
            self.send_json(405, json.dumps({"message": "Method Not Allowed"}).encode())

    do_POST = do_PUT = do_PATCH = do_DELETE = refuse

    def log_message(self, fmt, *args):
        if not self.quiet:
            super().log_message(fmt, *args)


def make_server(port: int = DEFAULT_PORT, *, web_root: Path = WEB_ROOT, fixtures: Path = FIXTURES,
                latency_ms: int = 0, missing: Iterable[str] = (), quiet: bool = False) -> ThreadingHTTPServer:
    """A ready-to-serve server bound to 127.0.0.1 (``port=0`` picks a free port)."""
    handler = partial(Handler, directory=str(web_root), fixtures=fixtures, latency_ms=latency_ms,
                      missing=frozenset(missing), quiet=quiet)
    server = ThreadingHTTPServer((HOST, port), handler)
    server.daemon_threads = True
    return server


def serve_in_thread(server: ThreadingHTTPServer) -> threading.Thread:
    """Run ``server`` on a daemon thread; stop it with ``server.shutdown()``."""
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Preview the Courtside web app with fixture data. No AWS involved.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"port on 127.0.0.1 (default {DEFAULT_PORT})")
    parser.add_argument("--latency-ms", type=int, default=0, metavar="N", help="delay every /api answer by N ms")
    parser.add_argument("--missing", default="", metavar="PANEL,...",
                        help="answer 404 for these panels' routes, to preview 'Not built yet'")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES, help=argparse.SUPPRESS)
    parser.add_argument("--quiet", action="store_true", help="do not log each request")
    args = parser.parse_args(argv)

    missing = [m.strip() for m in args.missing.split(",") if m.strip()]
    try:
        server = make_server(args.port, fixtures=args.fixtures, latency_ms=args.latency_ms,
                             missing=missing, quiet=args.quiet)
    except OSError as exc:
        print(f"webdev: cannot listen on {HOST}:{args.port}: {exc.strerror}. Try --port.", file=sys.stderr)
        return 1

    routes = load_routes(args.fixtures, missing)
    print(f"Courtside preview: http://{HOST}:{server.server_address[1]}/")
    print(f"  static files  {WEB_ROOT.relative_to(REPO)}/")
    if routes:
        for r in sorted(routes, key=lambda r: (r.panel, r.pattern)):
            extra = "" if r.status == 200 else f"  (answers {r.status})"
            print(f"  GET {r.pattern:<32} {r.panel}{extra}")
    else:
        print("  no fixtures yet: every /api route answers 404, so every panel shows 'Not built yet'")
    for m in missing:
        print(f"  --missing {m}: its routes answer 404")
    if args.latency_ms:
        print(f"  latency: {args.latency_ms} ms per /api request")
    print("Ctrl-C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
