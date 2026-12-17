"""stats_api: routing in-process, the Lambda adapter, the server, and Python 3.9 compatibility."""

import ast
import base64
import json
import threading
import urllib.request
from pathlib import Path

import pytest
from botocore.stub import ANY as _ANY

import app
import lambda_handler
from conftest import STATS_API, stubbed_client


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("SCORES_TABLE", "HEALTH_DEEP", "WORK_MS", "COMPUTE", "AWS_LAMBDA_FUNCTION_NAME",
                 "ECS_CONTAINER_METADATA_URI_V4", "STARTUP_DELAY_S", "PATH_PREFIX"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("IMDS_DISABLED", "1")
    monkeypatch.setattr(app, "_identity", None)
    monkeypatch.setattr(app, "_ddb", None)


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setenv("SCORES_TABLE", "courtside-lab10-scores")
    client, stubber = stubbed_client("dynamodb")
    monkeypatch.setattr(app, "_ddb", client)
    return stubber


def call(method, path, query=None, body=None):
    status, headers, payload = app.handle(method, path, query, body)
    return status, headers, json.loads(payload) if payload else None


def test_health_and_index():
    status, headers, body = call("GET", "/health")
    assert status == 200 and body["status"] == "ok" and body["compute"] == "local"
    assert headers["Content-Type"] == "application/json" and headers["X-Compute"] == "local"
    status, _, body = call("GET", "/")
    assert status == 200 and "GET /health" in body["routes"]


def test_whoami_uses_compute_label(monkeypatch):
    monkeypatch.setenv("COMPUTE", "ec2")
    status, _, body = call("GET", "/whoami")
    assert status == 200 and body["compute"] == "ec2" and body["hostname"] and body["instance_id"] is None


def test_whoami_on_ec2_reads_imds_once(monkeypatch):
    monkeypatch.delenv("IMDS_DISABLED")
    calls = []

    def fake_identity(timeout=0.3):
        calls.append(1)
        return {"instance_id": "i-0abc", "availability_zone": "us-west-2a", "region": "us-west-2"}
    monkeypatch.setattr(app, "_ec2_identity", fake_identity)
    assert call("GET", "/whoami")[2]["availability_zone"] == "us-west-2a"
    assert call("GET", "/whoami")[2]["instance_id"] == "i-0abc"
    assert len(calls) == 1


def test_stats_team_and_work(monkeypatch):
    status, _, body = call("GET", "/stats/Falcons", "work_ms=20")
    assert status == 200 and body["team"] == "falcons" and body["work_ms"] == 20 and body["elapsed_ms"] >= 19
    assert len(body["games"]) == 12 and body["stats"]["wins"] + body["stats"]["losses"] == 12
    monkeypatch.setenv("WORK_MS", "5")
    assert call("GET", "/stats/tide")[2]["work_ms"] == 5


def test_stats_cap_errors_and_list():
    status, _, body = call("GET", "/stats/tide?work_ms=0")
    assert status == 200 and body["work_ms"] == 0
    assert call("GET", "/stats/tide", "work_ms=abc")[0] == 400
    status, _, body = call("GET", "/stats/lakers")
    assert status == 404 and "falcons" in body["teams"]
    status, _, body = call("GET", "/stats")
    assert status == 200 and len(body["standings"]) == 4


def test_work_ms_is_capped(monkeypatch):
    monkeypatch.setattr(app, "burn_cpu", lambda ms: ms)
    assert call("GET", "/stats/tide", "work_ms=999999")[2]["work_ms"] == app.MAX_WORK_MS


def test_scores_without_a_table_is_501():
    status, _, body = call("GET", "/scores/g001")
    assert status == 501 and "SCORES_TABLE" in body["error"]
    assert call("PUT", "/scores/g001", body=b'{"score": 1}')[0] == 501


def test_scores_round_trip(table):
    table.add_response("put_item", {}, {
        "TableName": "courtside-lab10-scores",
        "Item": {"game_id": {"S": "drill-1"}, "score": {"N": "42"}, "updated_at": {"S": _ANY}, "written_by": {"S": _ANY}}})
    status, _, body = call("PUT", "/scores/drill-1", body='{"score": 42}')
    assert status == 200 and body["score"] == 42
    table.add_response("get_item", {"Item": {"game_id": {"S": "drill-1"}, "score": {"N": "42"},
                                             "updated_at": {"S": "2026-11-16T00:00:00Z"}, "written_by": {"S": "i-0abc"}}},
                       {"TableName": "courtside-lab10-scores", "Key": {"game_id": {"S": "drill-1"}}, "ConsistentRead": True})
    status, _, body = call("GET", "/scores/drill-1")
    assert status == 200 and body == {"game_id": "drill-1", "score": 42, "updated_at": "2026-11-16T00:00:00Z",
                                      "written_by": "i-0abc"}
    table.add_response("get_item", {})
    assert call("GET", "/scores/none")[0] == 404
    table.assert_no_pending_responses()


def test_scores_validation_and_table_errors(table):
    assert call("PUT", "/scores/drill-1", body=b"not json")[0] == 400
    assert call("PUT", "/scores/drill-1", body=b'{"score": "7"}')[0] == 400
    assert call("PUT", "/scores/drill-1", body=b'{"score": true}')[0] == 400
    assert call("GET", "/scores/bad%20id")[0] == 400
    table.add_client_error("get_item", "ResourceNotFoundException", "no table")
    status, _, body = call("GET", "/scores/g001")
    assert status == 503 and "ResourceNotFoundException" in body["error"]


def test_get_returns_a_real_game_as_stored(table):
    table.add_response("get_item", {"Item": {
        "game_id": {"S": "g003"}, "date": {"S": "2026-11-06"}, "home": {"S": "falcons"}, "away": {"S": "tide"},
        "home_score": {"N": "126"}, "away_score": {"N": "111"}, "status": {"S": "final"}, "last_seq": {"N": "386"},
        "updated_at": {"S": "2026-11-07T00:12:09Z"}}})
    status, _, body = call("GET", "/scores/g003")
    assert status == 200 and body == {
        "game_id": "g003", "date": "2026-11-06", "home": "falcons", "away": "tide", "home_score": 126,
        "away_score": 111, "status": "final", "last_seq": 386, "updated_at": "2026-11-07T00:12:09Z"}
    assert isinstance(body["home_score"], int)


def test_dynamodb_numbers_become_json_numbers():
    item = {"a": {"N": "42"}, "b": {"N": "2.5"}, "c": {"N": "1E+2"}, "d": {"BOOL": True}, "e": {"NULL": True},
            "f": {"M": {"x": {"N": "-3"}}}, "g": {"L": [{"S": "q"}, {"N": "0.0"}]}, "h": {"NS": ["3", "1"]}}
    assert app.from_dynamodb(item) == {"a": 42, "b": 2.5, "c": 100, "d": True, "e": None, "f": {"x": -3},
                                       "g": ["q", 0], "h": [1, 3]}
    assert json.loads(json.dumps(app.from_dynamodb(item)))["b"] == 2.5


def test_put_refuses_real_games(table):
    status, _, body = call("PUT", "/scores/g003", body=b'{"score": 1}')
    assert status == 403 and "drill-" in body["error"] and "platform's own API" in body["error"]
    table.assert_no_pending_responses()  # nothing was sent to DynamoDB


def test_deep_health(table, monkeypatch):
    monkeypatch.setenv("HEALTH_DEEP", "1")
    table.add_response("get_item", {})
    assert call("GET", "/health")[2]["table_status"] == "reachable"
    table.add_client_error("get_item", "AccessDeniedException", "no")
    status, _, body = call("GET", "/health")
    assert status == 503 and body["status"] == "unhealthy" and body["error"] == "AccessDeniedException"


def test_methods_and_unknown_routes():
    assert call("POST", "/health")[0] == 405
    assert call("DELETE", "/scores/g1")[0] == 405
    assert call("GET", "/nothing/here")[0] == 404
    status, _, payload = app.handle("HEAD", "/health")
    assert status == 200 and payload == b""


# ---------------------------------------------------------------- Lambda adapter

def test_lambda_http_api_v2(monkeypatch):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "courtside-stats")
    event = {"version": "2.0", "rawPath": "/stats/comets", "rawQueryString": "work_ms=0",
             "requestContext": {"http": {"method": "GET", "path": "/stats/comets"}, "stage": "$default"},
             "isBase64Encoded": False}
    response = lambda_handler.handler(event, None)
    assert response["statusCode"] == 200 and response["headers"]["X-Compute"] == "lambda"
    assert json.loads(response["body"])["team"] == "comets"


def test_lambda_v2_named_stage_and_base64_body():
    event = {"version": "2.0", "rawPath": "/prod/scores/g1", "rawQueryString": "",
             "requestContext": {"http": {"method": "PUT"}, "stage": "prod"},
             "body": base64.b64encode(b'{"score": 3}').decode(), "isBase64Encoded": True}
    response = lambda_handler.handler(event, None)
    assert response["statusCode"] == 501  # routed to /scores/g1, no table configured


def test_lambda_alb_event():
    event = {"requestContext": {"elb": {"targetGroupArn": "arn:aws:elasticloadbalancing:us-west-2:1:targetgroup/x/y"}},
             "httpMethod": "GET", "path": "/stats/tide", "queryStringParameters": {"work_ms": "0"},
             "headers": {}, "body": "", "isBase64Encoded": False}
    response = lambda_handler.handler(event, None)
    assert response["statusCode"] == 200 and response["statusDescription"] == "200 OK"
    assert response["headers"]["Content-Type"] == "application/json"
    multi = dict(event, multiValueHeaders={}, multiValueQueryStringParameters={"work_ms": ["0"]})
    del multi["queryStringParameters"]
    response = lambda_handler.handler(multi, None)
    assert response["multiValueHeaders"]["Content-Type"] == ["application/json"]


def test_lambda_rest_api_v1_event():
    event = {"resource": "/{proxy+}", "httpMethod": "GET", "path": "/health", "queryStringParameters": None,
             "requestContext": {"stage": "prod"}, "body": None, "isBase64Encoded": False}
    assert lambda_handler.handler(event, None)["statusCode"] == 200


# ---------------------------------------------------------------- server and compatibility

def test_server_answers_over_http():
    import server
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        with urllib.request.urlopen(f"{base}/stats/pioneers?work_ms=1", timeout=5) as r:
            assert r.status == 200 and json.loads(r.read())["team"] == "pioneers"
        req = urllib.request.Request(f"{base}/scores/g1", data=b'{"score": 1}', method="PUT")
        try:
            urllib.request.urlopen(req, timeout=5)
        except urllib.error.HTTPError as err:
            assert err.code == 501
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.parametrize("name", ["app.py", "server.py", "lambda_handler.py"])
def test_runs_on_python_39(name):
    """Amazon Linux 2023's system Python is 3.9, so no newer syntax in the service."""
    ast.parse((STATS_API / name).read_text(), feature_version=(3, 9))


def test_boto3_is_not_imported_at_module_level():
    source = (STATS_API / "app.py").read_text()
    top_level = [n for n in ast.parse(source).body if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not any("boto" in ast.dump(n) for n in top_level)


# ---------------------------------------------------------------- PATH_PREFIX

def test_path_prefix_is_required_and_stripped(monkeypatch):
    monkeypatch.setenv("PATH_PREFIX", "/api/")
    status, _, payload = app.dispatch("GET", "/api/stats/tide", "work_ms=0")
    assert status == 200 and json.loads(payload)["team"] == "tide"
    assert app.dispatch("GET", "/api")[0] == 200  # the index
    assert app.dispatch("GET", "/stats/tide")[0] == 404
    assert app.dispatch("GET", "/apiary/health")[0] == 404
    monkeypatch.delenv("PATH_PREFIX")
    assert app.dispatch("GET", "/stats/tide", "work_ms=0")[0] == 200


def test_path_prefix_in_the_lambda_adapter(monkeypatch):
    monkeypatch.setenv("PATH_PREFIX", "/api")
    event = {"version": "2.0", "rawPath": "/api/health", "rawQueryString": "",
             "requestContext": {"http": {"method": "GET"}, "stage": "$default"}}
    assert lambda_handler.handler(event, None)["statusCode"] == 200
    event["rawPath"] = "/health"
    assert lambda_handler.handler(event, None)["statusCode"] == 404


def test_path_prefix_in_the_server(monkeypatch):
    monkeypatch.setenv("PATH_PREFIX", "/api")
    import server
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/api/health", timeout=5) as r:
            assert r.status == 200
    finally:
        httpd.shutdown()
        httpd.server_close()
