"""The scores function (src/lab00/scores/handler.py), with DynamoDB stubbed: no network."""

import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import boto3
import pytest
from botocore.stub import ANY, Stubber

HANDLER = Path(__file__).resolve().parents[2] / "src" / "lab00" / "scores" / "handler.py"


@pytest.fixture()
def mod():
    spec = importlib.util.spec_from_file_location("lab00_scores_handler", HANDLER)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    table = boto3.resource("dynamodb", region_name="us-west-2", aws_access_key_id="testing",
                           aws_secret_access_key="testing").Table("courtside-scores")
    m._table = table
    stub = Stubber(table.meta.client)
    stub.activate()
    m.stub = stub
    yield m
    stub.deactivate()


def item(gid, date, home="falcons", away="comets", hs=0, as_=0, status="scheduled"):
    return {"game_id": {"S": gid}, "date": {"S": date}, "home": {"S": home}, "away": {"S": away},
            "home_score": {"N": str(hs)}, "away_score": {"N": str(as_)}, "status": {"S": status},
            "last_seq": {"N": "0"}, "updated_at": {"S": "2026-11-03T21:00:00Z"}}


def body(res):
    return json.loads(res["body"])


def test_list_orders_by_date_then_id_and_hides_drills(mod):
    mod.stub.add_response("scan", {"Items": [
        item("g002", "2026-11-03"), item("g003", "2026-11-06"), item("g001", "2026-11-03", hs=120, as_=104, status="final"),
        {"game_id": {"S": "drill-0001"}, "score": {"N": "4"}},
        {"game_id": {"S": "g099"}, "score": {"N": "4"}, "written_by": {"S": "stats"}},
    ], "LastEvaluatedKey": {"game_id": {"S": "g003"}}}, {"TableName": "courtside-scores"})
    mod.stub.add_response("scan", {"Items": [item("g004", "2026-11-06")]},
                          {"TableName": "courtside-scores", "ExclusiveStartKey": {"game_id": "g003"}})
    res = mod.handler({"routeKey": "GET /api/scores"})
    assert res["statusCode"] == 200
    games = body(res)["games"]
    assert [g["game_id"] for g in games] == ["g001", "g002", "g003", "g004"]
    assert games[0] == {"game_id": "g001", "date": "2026-11-03", "home": "falcons", "away": "comets",
                        "home_score": 120, "away_score": 104, "status": "final", "last_seq": 0,
                        "updated_at": "2026-11-03T21:00:00Z"}


def test_get_one_and_404(mod):
    mod.stub.add_response("get_item", {"Item": item("g001", "2026-11-03")},
                          {"TableName": "courtside-scores", "Key": {"game_id": "g001"}})
    mod.stub.add_response("get_item", {}, {"TableName": "courtside-scores", "Key": {"game_id": "g099"}})
    ok = mod.handler({"routeKey": "GET /api/scores/{game_id}", "pathParameters": {"game_id": "g001"}})
    assert ok["statusCode"] == 200 and body(ok)["game_id"] == "g001"
    missing = mod.handler({"routeKey": "GET /api/scores/{game_id}", "pathParameters": {"game_id": "g099"}})
    assert missing["statusCode"] == 404


def test_put_updates_with_a_condition(mod):
    attrs = item("g007", "2026-11-12", "pioneers", "falcons", 54, 49, "live")
    mod.stub.add_response("update_item", {"Attributes": attrs}, {
        "TableName": "courtside-scores", "Key": {"game_id": "g007"},
        "UpdateExpression": ANY, "ConditionExpression": "attribute_exists(game_id)",
        "ExpressionAttributeNames": ANY, "ExpressionAttributeValues": ANY, "ReturnValues": "ALL_NEW"})
    res = mod.handler({"routeKey": "PUT /api/scores/{game_id}", "pathParameters": {"game_id": "g007"},
                       "body": json.dumps({"home_score": 54, "away_score": 49, "status": "live"})})
    assert res["statusCode"] == 200
    assert body(res)["status"] == "live" and body(res)["home_score"] == 54


def test_put_unknown_game_is_404(mod):
    mod.stub.add_client_error("update_item", "ConditionalCheckFailedException", http_status_code=400)
    res = mod.handler({"routeKey": "PUT /api/scores/{game_id}", "pathParameters": {"game_id": "g099"},
                       "body": json.dumps({"home_score": 1, "away_score": 2})})
    assert res["statusCode"] == 404


@pytest.mark.parametrize("raw", [None, "nope", "[]", '{"home_score": -1, "away_score": 2}',
                                 '{"home_score": 1}', '{"home_score": 1, "away_score": 2, "status": "paused"}',
                                 '{"home_score": true, "away_score": 2}'])
def test_put_rejects_bad_bodies(mod, raw):
    res = mod.handler({"routeKey": "PUT /api/scores/{game_id}", "pathParameters": {"game_id": "g001"}, "body": raw})
    assert res["statusCode"] == 400


def test_unbuilt_route_is_404_json(mod):
    res = mod.handler({"routeKey": "GET /api/{proxy+}", "pathParameters": {"proxy": "stats"}})
    assert res["statusCode"] == 404 and body(res) == {"message": "Not Found"}


def test_access_denied_is_not_swallowed(mod):
    mod.stub.add_client_error("scan", "AccessDeniedException", http_status_code=400)
    with pytest.raises(Exception) as exc:
        mod.handler({"routeKey": "GET /api/scores"})
    assert "AccessDenied" in str(exc.value)


def test_decimal_numbers_become_ints(mod):
    g = mod.to_game({"game_id": "g001", "date": "d", "home": "a", "away": "b", "home_score": Decimal("7")})
    assert g["home_score"] == 7 and isinstance(g["home_score"], int)
