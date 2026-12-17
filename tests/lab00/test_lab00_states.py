"""tools/lab00.py `check all` in the three states the platform passes through:
after Lab 0, after Lab 4 (more routes), after Lab 8 (version 0 retired, CloudFront).
No network: parameters, HTTP and S3 are faked."""

import io

import boto3
import pytest
from botocore.stub import Stubber

import lab00
from labkit import Checklist

API = "https://abc123.execute-api.us-west-2.amazonaws.com"
V0 = "http://courtside-site-v0-222222222222-us-west-2.s3-website-us-west-2.amazonaws.com"
EDGE = "d111.cloudfront.net"
GAMES = '{"games": [' + ", ".join(
    f'{{"game_id": "g{i:03d}", "status": "{"final" if i <= 6 else "scheduled"}"}}' for i in range(1, 25)) + "]}"


class Session:
    def __init__(self, s3=None):
        self._s3 = s3

    def client(self, service, **_):
        assert service == "s3"
        return self._s3


def fake_platform(monkeypatch, params, routes_built=()):
    """Install fakes. ``params``: /courtside/ keys that exist. ``routes_built``: extra GET paths that answer 200."""
    monkeypatch.setattr(lab00.labkit, "platform_param", lambda s, key, default=None: params.get(key, default))
    monkeypatch.setattr(lab00.labkit, "api_url", lambda s: API)
    edge = params.get("edge/domain")
    v0 = params.get("site/v0-url")
    cors_origin = V0

    def http(method, url, headers=None, body=None, timeout=10):
        origin = (headers or {}).get("Origin")
        cors = {"access-control-allow-origin": origin} if origin == cors_origin else {}
        if method == "PUT":
            return 403, {}, '{"message":"Forbidden"}'
        for site, cfg in ((f"https://{edge}" if edge else None, '"/api"'), (v0, f'"{API}/api"')):
            if site and url.startswith(site):
                path = url[len(site):]
                if path == "/":
                    return 200, {}, "<title>Courtside</title>"
                if path == "/config.js":
                    return 200, {}, f"window.COURTSIDE_CONFIG = {{ api: {cfg} }};"
                if path == "/api/scores" and site.startswith("https://"):
                    return 200, {}, GAMES
                return 404, {}, "not found"
        if url.startswith(API):
            path = url[len(API):]
            if path == "/api/scores":
                return 200, cors, GAMES
            if path == "/api/scores/g001":
                return 200, cors, '{"game_id": "g001", "home_score": 120, "away_score": 104, "status": "final"}'
            if path in routes_built:
                return 200, cors, "{}"
            return 404, cors, '{"message": "Not Found"}'
        return 0, {}, "no such host"

    monkeypatch.setattr(lab00, "http", http)

    class Signed:
        status, body = 200, b"{}"

    monkeypatch.setattr(lab00.labkit, "signed_request", lambda *a, **k: Signed())


def run_all(session):
    out = io.StringIO()
    board = Checklist("check all", out=out)
    lab00.check_api(session, board)
    lab00.check_site(session, board)
    lab00.check_bpa(session, board)
    lab00.check_write(session, board)
    return board, out.getvalue()


def bpa_session():
    s3 = boto3.client("s3", region_name="us-west-2", aws_access_key_id="t", aws_secret_access_key="t")
    stub = Stubber(s3)
    stub.add_response("get_public_access_block", {"PublicAccessBlockConfiguration": {
        "BlockPublicAcls": True, "IgnorePublicAcls": True, "BlockPublicPolicy": False, "RestrictPublicBuckets": False}},
        {"Bucket": "courtside-site-v0-222222222222-us-west-2"})
    stub.activate()
    return Session(s3), stub


V0_PARAMS = {"site/v0-url": V0, "site/v0-bucket": "courtside-site-v0-222222222222-us-west-2"}


def test_after_lab_0(monkeypatch):
    fake_platform(monkeypatch, dict(V0_PARAMS))
    session, stub = bpa_session()
    board, text = run_all(session)
    assert board.failures == 0, text
    stub.assert_no_pending_responses()


def test_after_lab_4_more_routes_exist(monkeypatch):
    fake_platform(monkeypatch, dict(V0_PARAMS), routes_built=("/api/stats", "/api/whoami"))
    session, _ = bpa_session()
    board, text = run_all(session)
    assert board.failures == 0, text


def test_after_lab_8_v0_retired(monkeypatch):
    fake_platform(monkeypatch, {"edge/domain": EDGE}, routes_built=("/api/stats", "/api/plays/g001"))
    board, text = run_all(Session(s3=None))  # no S3 call may happen: the bucket is gone
    assert board.failures == 0, text
    assert "retired" in text


def test_site_state_prefers_cloudfront(monkeypatch):
    fake_platform(monkeypatch, {"edge/domain": EDGE, **V0_PARAMS})
    st = lab00.site_state(None)
    assert st["mode"] == "edge" and st["url"] == f"https://{EDGE}" and st["config_api"] == "/api"
    assert st["v0_bucket"]


def test_env_after_lab_8_skips_the_bucket(monkeypatch, capsys):
    fake_platform(monkeypatch, {"edge/domain": EDGE})
    monkeypatch.setattr(lab00.labkit, "session_from_args", lambda args: None)
    monkeypatch.setattr(lab00, "scores_outputs", lambda s: {
        "ApiUrl": API, "ApiId": "abc123", "TableName": "courtside-scores",
        "FunctionName": "courtside-scores", "LogGroupName": "/aws/lambda/courtside-scores"})
    assert lab00.cmd_env(None) == 0
    out = capsys.readouterr().out
    assert f"export SITE_URL=https://{EDGE}" in out
    assert "SITE_BUCKET" not in out


@pytest.mark.parametrize("params", [V0_PARAMS, {"edge/domain": EDGE}])
def test_catchup_touches_only_the_table(monkeypatch, params):
    fake_platform(monkeypatch, dict(params, **{"scores/table": "courtside-scores"}))
    calls = []
    monkeypatch.setattr(lab00.labkit, "session_from_args", lambda args: "session")
    monkeypatch.setattr(lab00, "seed_table", lambda s, table, finals, out=print: calls.append(table) or {"created": 0, "finished": 0})
    args = lab00.build_parser().parse_args(["catchup"])
    assert lab00.cmd_catchup(args) == 0
    assert calls == ["courtside-scores"]
