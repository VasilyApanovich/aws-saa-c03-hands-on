"""Offline tests for Lab 5: the consumers, the plays route and tools/lab05.py. AWS calls go through Stubbers."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import ANY, Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-west-2")

import gamesim  # noqa: E402
import lab05  # noqa: E402


def load(name: str):
    path = REPO / "src" / "lab05" / name / "handler.py"
    spec = importlib.util.spec_from_file_location(f"lab05_{name}_handler", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def stubbed_table(module, name="t"):
    table = boto3.resource("dynamodb", region_name="us-west-2").Table(name)
    stub = Stubber(table.meta.client)
    stub.activate()
    module._table = table
    return stub


def record(body, mid="m1", receives=1) -> dict:
    return {"messageId": mid, "body": json.dumps(body) if not isinstance(body, str) else body,
            "attributes": {"ApproximateReceiveCount": str(receives)}}


EVENTS = gamesim.simulate_game("g007", "pioneers", "falcons")
POISONED = gamesim.simulate_game("g007", "pioneers", "falcons", poison=True)
POISON = next(e for e in POISONED if gamesim.is_malformed(e))


# ---------------------------------------------------------------- scoreboard consumer

def test_scoreboard_applies_a_newer_play():
    sb = load("scoreboard")
    stub = stubbed_table(sb, "courtside-scores")
    play = EVENTS[10]
    stub.add_response("update_item", {}, {
        "TableName": "courtside-scores", "Key": {"game_id": "g007"}, "UpdateExpression": ANY,
        "ConditionExpression": "attribute_exists(game_id) AND (attribute_not_exists(last_seq) OR last_seq < :seq)",
        "ExpressionAttributeNames": {"#s": "status"}, "ExpressionAttributeValues": ANY,
        "ReturnValuesOnConditionCheckFailure": "ALL_OLD"})
    out = sb.handler({"Records": [record(play)]})
    assert out == {"batchItemFailures": []}
    stub.assert_no_pending_responses()


def test_scoreboard_duplicate_is_stale_not_a_failure(capsys):
    sb = load("scoreboard")
    stub = stubbed_table(sb, "courtside-scores")
    stub.add_client_error("update_item", "ConditionalCheckFailedException",
                          response_meta={}, modeled_fields={"Item": {"game_id": {"S": "g007"}}})
    out = sb.handler({"Records": [record(EVENTS[10], receives=2)]})
    assert out == {"batchItemFailures": []}
    line = json.loads(capsys.readouterr().out.strip())
    assert line["result"] == "stale" and line["receive_count"] == 2


def test_scoreboard_unknown_game_is_no_game(capsys):
    sb = load("scoreboard")
    stub = stubbed_table(sb, "courtside-scores")
    stub.add_client_error("update_item", "ConditionalCheckFailedException")
    sb.handler({"Records": [record(dict(EVENTS[10], game_id="drill-lab05"))]})
    assert json.loads(capsys.readouterr().out.strip())["result"] == "no-game"


def test_scoreboard_reports_only_the_bad_record():
    sb = load("scoreboard")
    stub = stubbed_table(sb, "courtside-scores")
    stub.add_response("update_item", {})
    out = sb.handler({"Records": [record("not json", "bad"), record(EVENTS[3], "good")]})
    assert out == {"batchItemFailures": [{"itemIdentifier": "bad"}]}


def test_scoreboard_poison_still_carries_a_valid_score():
    sb = load("scoreboard")
    assert sb.parse(json.dumps(POISON))["seq"] == POISON["seq"]


def test_scoreboard_announces_the_final_whistle():
    sb = load("scoreboard")
    stub = stubbed_table(sb, "courtside-scores")
    stub.add_response("update_item", {})
    events = boto3.client("events", region_name="us-west-2")
    estub = Stubber(events)
    estub.add_response("put_events", {"FailedEntryCount": 0, "Entries": [{"EventId": "e1"}]},
                       {"Entries": [{"Source": "courtside.scoreboard", "DetailType": "Game final", "Detail": ANY}]})
    estub.activate()
    sb._events = events
    out = sb.handler({"Records": [record(EVENTS[-1])]})
    assert out == {"batchItemFailures": []}
    estub.assert_no_pending_responses()


# ---------------------------------------------------------------- plays consumer

def test_plays_careful_flags_the_poison(monkeypatch, capsys):
    pl = load("plays")
    monkeypatch.setenv("PLAYS_MODE", "careful")
    stub = stubbed_table(pl, "courtside-plays")
    stub.add_response("put_item", {})
    assert pl.handler({"Records": [record(POISON)]}) == {"batchItemFailures": []}
    assert json.loads(capsys.readouterr().out.strip())["result"] == "flagged"


def test_plays_careless_fails_on_the_poison_only(monkeypatch):
    pl = load("plays")
    monkeypatch.setenv("PLAYS_MODE", "careless")
    stub = stubbed_table(pl, "courtside-plays")
    stub.add_response("put_item", {})
    out = pl.handler({"Records": [record(POISON, "poison"), record(EVENTS[5], "fine")]})
    assert out == {"batchItemFailures": [{"itemIdentifier": "poison"}]}


def test_plays_describes_every_event_of_a_game():
    pl = load("plays")
    for e in EVENTS:
        assert pl.describe(e)
        assert not pl.is_malformed(e)
    assert pl.is_malformed(POISON) == gamesim.is_malformed(POISON) is True


def test_plays_drill_items_expire():
    pl = load("plays")
    item = pl.to_item(dict(EVENTS[5], game_id="drill-lab05"), "x", "shot")
    assert item["expires_at"] > 0


# ---------------------------------------------------------------- notifications and the route

def test_notifications_alert_text():
    nt = load("notifications")
    made = next(e for e in EVENTS if e["type"] == "shot" and e["made"] and e["points"] == 3)
    assert "scores a three" in nt.alert(made)


def test_plays_api_returns_newest_first_and_official():
    api = load("plays_api")
    stub = stubbed_table(api, "courtside-plays")
    stub.add_response("query", {"Items": [{"game_id": {"S": "g001"}, "seq": {"N": "402"}, "type": {"S": "game_end"},
                                           "text": {"S": "Final buzzer"}, "home_score": {"N": "120"},
                                           "away_score": {"N": "104"}}]})
    stub.add_response("get_item", {"Item": {"game_id": {"S": "g001"}, "seq": {"N": "0"}, "type": {"S": "official"},
                                            "text": {"S": "ok"}, "by": {"S": "league office"},
                                            "decided_at": {"S": "t"}}})
    out = api.handler({"pathParameters": {"game_id": "g001"}, "queryStringParameters": {"limit": "5"}})
    body = json.loads(out["body"])
    assert out["statusCode"] == 200 and body["count"] == 1 and body["plays"][0]["seq"] == 402
    assert body["official"]["type"] == "official"


def test_plays_api_empty_game_is_200():
    api = load("plays_api")
    stub = stubbed_table(api, "courtside-plays")
    stub.add_response("query", {"Items": []})
    stub.add_response("get_item", {})
    out = api.handler({"pathParameters": {"game_id": "g024"}})
    assert out["statusCode"] == 200 and json.loads(out["body"])["plays"] == []


def test_plays_api_rejects_odd_ids():
    assert load("plays_api").handler({"pathParameters": {"game_id": "../x"}})["statusCode"] == 400


# ---------------------------------------------------------------- the tool

def test_attributes_of_a_scoring_play():
    made = next(e for e in EVENTS if e["type"] == "shot" and e["made"])
    a = lab05.attributes(made)
    assert a["scoring"]["StringValue"] == "true"
    assert a["points"] == {"DataType": "Number", "StringValue": str(made["points"])}
    assert a["type"]["StringValue"] == "shot" and a["game_id"]["StringValue"] == "g007"


def test_attributes_of_the_poison_and_of_period_events():
    assert lab05.attributes(POISON)["scoring"]["StringValue"] == "false"
    start = EVENTS[0]
    a = lab05.attributes(start)
    assert "team" not in a and "points" not in a


def test_publish_batch_is_valid_for_sns():
    sns = boto3.client("sns", region_name="us-west-2")
    stub = Stubber(sns)
    stub.add_response("publish_batch", {"Successful": [], "Failed": []},
                      {"TopicArn": "arn:aws:sns:us-west-2:111122223333:courtside-plays",
                       "PublishBatchRequestEntries": ANY})
    stub.activate()
    lab05.publish(sns, "arn:aws:sns:us-west-2:111122223333:courtside-plays", EVENTS[:10])
    stub.assert_no_pending_responses()


def test_pace_batches():
    fast = lab05.pace_batches(EVENTS, "fast")
    assert all(len(b) <= 10 for _, b in fast) and sum(len(b) for _, b in fast) == len(EVENTS)
    live = lab05.pace_batches(EVENTS, "live")
    assert 100 <= sum(d for d, _ in live) <= 130


def test_parse_token_from_history_parameters():
    params = json.dumps({"Entries": [{"Detail": {"game_id": "g007", "task_token": "TOKEN"},
                                      "DetailType": "Approval requested", "Source": "courtside.final-whistle"}]})
    assert lab05.parse_token(params) == ("TOKEN", "g007")
    params = json.dumps({"Entries": [{"Detail": json.dumps({"game_id": "g008", "task_token": "T2"})}]})
    assert lab05.parse_token(params) == ("T2", "g008")


def test_summarise_counts_redeliveries():
    lines = [{"seq": 1, "receive_count": 1, "result": "applied"},
             {"seq": 1, "receive_count": 2, "result": "stale"},
             {"seq": 2, "receive_count": 1, "result": "applied"}]
    s = lab05.summarise(lines)
    assert s["deliveries"] == 3 and s["plays"] == 2 and s["redelivered_stale"] == 1


def test_help_needs_no_credentials():
    with pytest.raises(SystemExit) as done:
        lab05.build_parser().parse_args(["--help"])
    assert done.value.code == 0


class _ConditionalTable:
    """A one-item stand-in for the scores table that enforces apply()'s condition (no network)."""

    def __init__(self, item):
        self.item = dict(item)

    def update_item(self, Key, ExpressionAttributeValues, **_):
        from botocore.exceptions import ClientError
        v = ExpressionAttributeValues
        if self.item.get("last_seq", 0) >= v[":seq"]:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}, "Item": {"game_id": {"S": "x"}}},
                              "UpdateItem")
        self.item.update(home_score=v[":h"], away_score=v[":a"], last_seq=v[":seq"], status=v[":st"])


@pytest.mark.parametrize("game_id", ["g007", "g008", "g009"])
def test_shuffled_duplicated_delivery_ends_on_the_box_score(game_id):
    import random
    sb = load("scoreboard")
    g = gamesim.scheduled_game(game_id)
    events = gamesim.simulate_game(game_id, g["home"], g["away"], seed=gamesim.DEFAULT_SEED)
    fake = _ConditionalTable({"game_id": game_id, "status": "scheduled", "last_seq": 0})
    sb._table = fake
    deliveries = events + random.Random(5).sample(events, len(events) // 3)
    random.Random(7).shuffle(deliveries)
    statuses = set()
    for e in deliveries:
        sb.apply(e)
        statuses.add(fake.item["status"])
    final = gamesim.box_score(events)["final"]
    assert fake.item["status"] == "final" and fake.item["last_seq"] == events[-1]["seq"]
    assert (fake.item["home_score"], fake.item["away_score"]) == (final[g["home"]], final[g["away"]])


def test_a_seeded_final_game_refuses_every_play():
    """Why play resets a finished game first: Lab 0's seed stores last_seq = the game_end seq."""
    sb = load("scoreboard")
    events = gamesim.simulate_game("g001", gamesim.scheduled_game("g001")["home"], gamesim.scheduled_game("g001")["away"])
    sb._table = _ConditionalTable({"game_id": "g001", "status": "final", "last_seq": events[-1]["seq"]})
    assert {sb.apply(e) for e in events} == {"stale"}


def test_published_body_is_one_json_line():
    event = next(e for e in gamesim.simulate_game("g005", "falcons", "comets", gamesim.DEFAULT_SEED) if e["type"] == "shot")
    body = lab05.entry(event, 0)["Message"]
    assert body.endswith("\n") and body.count("\n") == 1
    assert json.loads(body) == event
