"""The scoreboard consumer (Lab 5): keeps the platform's scores table in step with the plays.

Lambda reads ``courtside-lab05-scoreboard`` through an event source mapping and calls
``handler`` with a batch of up to 10 SQS records. Each record's body is one play
(the ``gamesim`` event as JSON, delivered raw by SNS). For each play this does one
conditional write to the scores table (item format in docs/lab-contract.md):

    SET home_score, away_score, last_seq = seq, status = live|final, updated_at
    IF attribute_exists(game_id) AND last_seq < seq

so a play that arrives twice, or after a later play, changes nothing. Every play
carries the score *after* it, so applying only the newest one is always right,
whatever order a standard queue delivers them in.

A ``game_end`` play that was applied (or a redelivery of the one that was) also
puts a ``Game final`` event on the default EventBridge bus, which starts the
final-whistle workflow.

Return value: ``{"batchItemFailures": [{"itemIdentifier": <messageId>}, ...]}``.
Only the records named there go back to the queue; Lambda deletes the rest.

One JSON log line per record: ``game_id, seq, event_id, receive_count, result``
where result is ``applied``, ``stale`` (an equal or newer play is already applied),
``no-game`` (no such game in the table, e.g. a ``drill-`` probe) or ``failed``.

``WORK_MS`` (default 0) sleeps that long per batch: Part 5's break uses it to stand
in for a slow downstream call.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from typing import Any

import boto3
from botocore.exceptions import ClientError

TABLE_NAME = os.environ.get("SCORES_TABLE", "courtside-scores")
EVENT_SOURCE = "courtside.scoreboard"
DETAIL_TYPE = "Game final"

_table = None
_events = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def events_client():
    global _events
    if _events is None:
        _events = boto3.client("events")
    return _events


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(body: str) -> dict:
    """The play in a record body. Raises ValueError when it lacks what the scoreboard needs."""
    play = json.loads(body)
    if not isinstance(play, dict):
        raise ValueError("body is not a JSON object")
    for key in ("game_id", "seq", "home_score", "away_score", "type"):
        if key not in play:
            raise ValueError(f"play has no {key}")
    for key in ("seq", "home_score", "away_score"):
        if isinstance(play[key], bool) or not isinstance(play[key], int):
            raise ValueError(f"{key} is not a whole number")
    return play


def apply(play: dict) -> str:
    """One conditional write. Returns ``applied``, ``stale`` or ``no-game``."""
    status = "final" if play["type"] == "game_end" else "live"
    try:
        table().update_item(
            Key={"game_id": play["game_id"]},
            UpdateExpression="SET home_score = :h, away_score = :a, last_seq = :seq, #s = :st, updated_at = :t",
            ConditionExpression="attribute_exists(game_id) AND (attribute_not_exists(last_seq) OR last_seq < :seq)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":h": play["home_score"], ":a": play["away_score"], ":seq": play["seq"],
                                       ":st": status, ":t": now_iso()},
            ReturnValuesOnConditionCheckFailure="ALL_OLD",
        )
        return "applied"
    except ClientError as err:
        if err.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            raise
        return "stale" if err.response.get("Item") else "no-game"


def announce_final(play: dict) -> None:
    detail = {k: play.get(k) for k in ("game_id", "home", "away", "home_score", "away_score", "winner")}
    detail["seq"] = play["seq"]
    out = events_client().put_events(Entries=[{
        "Source": EVENT_SOURCE, "DetailType": DETAIL_TYPE, "Detail": json.dumps(detail),
    }])
    if out.get("FailedEntryCount"):
        raise RuntimeError(f"EventBridge refused the Game final event: {out['Entries']}")


def is_redelivered_final(play: dict) -> bool:
    """True when the stored game already ended on exactly this play (an earlier attempt applied it)."""
    item = table().get_item(Key={"game_id": play["game_id"]}, ConsistentRead=True).get("Item") or {}
    return item.get("status") == "final" and int(item.get("last_seq", -1)) == play["seq"]


def handle_record(record: dict) -> str:
    play = parse(record["body"])
    result = apply(play)
    if play["type"] == "game_end" and (result == "applied" or (result == "stale" and is_redelivered_final(play))):
        announce_final(play)
    return result


def handler(event: dict, context: Any = None) -> dict:
    work_ms = int(os.environ.get("WORK_MS", "0") or 0)
    if work_ms > 0:
        time.sleep(work_ms / 1000.0)
    failures = []
    for record in event.get("Records", []):
        attrs = record.get("attributes") or {}
        line = {"message_id": record.get("messageId"), "receive_count": int(attrs.get("ApproximateReceiveCount", "1"))}
        try:
            body = json.loads(record.get("body") or "null")
            if isinstance(body, dict):
                line.update({k: body.get(k) for k in ("game_id", "seq", "event_id")})
            line["result"] = handle_record(record)
        except Exception as err:  # noqa: BLE001 - one bad record must not fail the batch
            line.update(result="failed", error=f"{type(err).__name__}: {err}")
            failures.append({"itemIdentifier": record.get("messageId")})
        print(json.dumps(line))
    return {"batchItemFailures": failures}
