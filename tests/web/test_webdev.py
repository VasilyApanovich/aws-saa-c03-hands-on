"""tools/webdev.py: static files, fixture routing, path parameters, 404s and --missing.

Each test starts the real server on an ephemeral port on 127.0.0.1, in-process.
Fixtures for a made-up `example` panel live in tests/web/fixtures/.
"""

import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import webdev

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"


@pytest.fixture
def serve():
    servers = []

    def start(**kwargs):
        kwargs.setdefault("fixtures", FIXTURES)
        server = webdev.make_server(0, quiet=True, **kwargs)
        webdev.serve_in_thread(server)
        servers.append(server)
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def fetch(url, method="GET"):
    """(status, content_type, body_bytes), without raising on 4xx/5xx."""
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as res:
            return res.status, res.headers.get("Content-Type", ""), res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.headers.get("Content-Type", ""), err.read()


def get_json(url):
    status, ctype, body = fetch(url)
    assert ctype.startswith("application/json"), ctype
    return status, json.loads(body)


def test_binds_to_localhost_only(serve):
    base = serve()
    assert base.startswith("http://127.0.0.1:")


def test_serves_the_shell(serve):
    base = serve()
    status, ctype, body = fetch(base + "/")
    assert status == 200 and ctype.startswith("text/html")
    assert b"app.js" in body
    status, ctype, body = fetch(base + "/app.js")
    assert status == 200 and "javascript" in ctype
    assert b"window.Courtside" in body
    status, _, body = fetch(base + "/panels/manifest.js")
    assert status == 200 and b"COURTSIDE_PANELS" in body


def test_literal_route(serve):
    status, data = get_json(serve() + "/api/example/teams")
    assert status == 200
    assert [t["name"] for t in data["teams"]] == ["Falcons", "Comets", "Tide", "Pioneers"]


def test_path_parameter_is_substituted_into_the_file_name(serve):
    base = serve()
    status, data = get_json(base + "/api/example/teams/comets")
    assert status == 200 and data["name"] == "Comets"
    status, data = get_json(base + "/api/example/teams/pioneers")
    assert status == 200 and data["arena"] == "Frontier Fieldhouse"


def test_query_string_is_ignored(serve):
    status, data = get_json(serve() + "/api/example/teams/tide?season=2026-27")
    assert status == 200 and data["id"] == "tide"


def test_literal_beats_parameter(serve):
    status, data = get_json(serve() + "/api/example/teams/latest")
    assert status == 200 and data["id"] == "tide"


def test_longer_literal_route(serve):
    status, data = get_json(serve() + "/api/example/teams/falcons/roster")
    assert status == 200 and len(data["roster"]) == 8


def test_parameter_without_a_file_is_404(serve):
    status, data = get_json(serve() + "/api/example/teams/lakers")
    assert status == 404 and data == {"message": "Not Found"}


@pytest.mark.parametrize("path", [
    "/api/scores",                       # no panel has fixtures for it
    "/api/example",                      # prefix of a real route
    "/api/example/teams/comets/extra",   # longer than any pattern
    "/api/example/teams/..%2Froutes",    # traversal attempt in a parameter
    "/api/example/teams/%2E%2E",         # ".." is not a valid segment value
    "/api",
])
def test_unknown_routes_are_404_json(serve, path):
    status, data = get_json(serve() + path)
    assert status == 404 and data == {"message": "Not Found"}


def test_status_override(serve):
    base = serve()
    status, data = get_json(base + "/api/example/down")
    assert status == 503 and data == {"message": "Service Unavailable"}
    status, data = get_json(base + "/api/example/locked")
    assert status == 403 and data == {"message": "Forbidden"}


def test_missing_forces_404_for_that_panel(serve):
    base = serve(missing=["example"])
    for path in ("/api/example/teams", "/api/example/teams/comets", "/api/example/down"):
        status, data = get_json(base + path)
        assert status == 404 and data == {"message": "Not Found"}, path
    # static files are untouched
    assert fetch(base + "/app.js")[0] == 200


def test_missing_leaves_other_panels_alone(serve):
    status, _ = get_json(serve(missing=["scoreboard"]) + "/api/example/teams")
    assert status == 200


def test_writes_are_refused(serve):
    status, ctype, body = fetch(serve() + "/api/example/teams/tide", method="PUT")
    assert status == 405 and ctype.startswith("application/json")


def test_no_fixtures_directory_means_everything_404(serve, tmp_path):
    status, data = get_json(serve(fixtures=tmp_path / "nothing") + "/api/example/teams")
    assert status == 404


def test_latency(serve):
    import time
    base = serve(latency_ms=150)
    started = time.monotonic()
    get_json(base + "/api/example/teams")
    assert time.monotonic() - started >= 0.14


def test_answer_function_directly():
    status, body, panel = webdev.answer("/api/example/teams/tide", FIXTURES)
    assert (status, panel) == (200, "example") and json.loads(body)["id"] == "tide"
    status, body, panel = webdev.answer("/api/example/teams/tide", FIXTURES, missing=["example"])
    assert (status, panel) == (404, None)


def test_help_runs():
    out = subprocess.run([sys.executable, str(webdev.REPO / "tools" / "webdev.py"), "--help"],
                         capture_output=True, text=True, timeout=20)
    assert out.returncode == 0 and "--missing" in out.stdout and "--latency-ms" in out.stdout
