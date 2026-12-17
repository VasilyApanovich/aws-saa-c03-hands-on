"""The plays consumer (Lab 5): stores every play in the plays table for GET /api/plays/{game_id}.

Lambda reads ``courtside-lab05-plays`` in batches of up to 10. Each record body is
one play (the ``gamesim`` event as JSON). Each play becomes one item, keyed
``game_id`` + ``seq``, so storing the same play twice simply writes the same item
again: this consumer is idempotent by its key.

``PLAYS_MODE`` decides what happens to a play that does not make sense (a shot with
``points`` as a string and no ``made``, for example):

* ``careful`` (normal): the play is stored as ``flagged`` with its raw JSON, so the
  feed says "unreadable play held for review", and the record counts as done.
* ``careless`` (the ``-c fault=careless-plays`` deploy, Part 4): the code trusts
  the play, raises on it, and reports it as a batch item failure every time it is
  received, until SQS moves it to the dead-letter queue.

Either way, failures are per record: the function returns
``{"batchItemFailures": [{"itemIdentifier": <messageId>}]}`` and the good plays of
the batch are deleted from the queue.

One JSON log line per record: ``game_id, seq, receive_count, result``
(``stored``, ``flagged`` or ``failed``) and the error when it failed.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any

import boto3

TABLE_NAME = os.environ.get("PLAYS_TABLE", "courtside-plays")
EVENT_TYPES = ("period_start", "shot", "rebound", "foul", "turnover", "timeout", "period_end", "game_end")
DRILL_TTL_S = 3600
ZONE_WORDS = {
    "restricted_area": "at the rim", "paint": "in the paint", "midrange": "from midrange",
    "corner_three": "from the corner", "above_break_three": "from deep", "free_throw": "from the line",
}

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def is_malformed(play: Any) -> bool:
    """Same rule as tools/gamesim.py ``is_malformed``: what a careful consumer refuses to describe."""
    if not isinstance(play, dict) or play.get("type") not in EVENT_TYPES:
        return True
    for key in ("game_id", "seq", "period", "type"):
        if key not in play:
            return True
    if play["type"] == "shot":
        points = play.get("points")
        return (not isinstance(points, int) or isinstance(points, bool)
                or not isinstance(play.get("made"), bool) or not play.get("player"))
    return False


def describe(play: dict) -> str:
    """One line of play-by-play text. Trusts the play completely (that is the careless part)."""
    kind = play["type"]
    who = play.get("player") or ""
    if kind == "shot":
        if play["zone"] == "free_throw":
            return f"{who} {'makes' if play['made'] else 'misses'} a free throw"
        value = {1: "free throw", 2: "two", 3: "three"}[play["shot_value"]]
        verb = "hits" if play["made"] else "misses"
        return f"{who} {verb} a {value} {ZONE_WORDS.get(play['zone'], '')}".strip() + (
            f" (+{int(play['points'])})" if play["made"] else "")
    if kind == "rebound":
        return f"{who} {'offensive' if play['offensive'] else 'defensive'} rebound"
    if kind == "foul":
        return f"{play['foul_type'].capitalize()} foul by {who} on {play['on']}"
    if kind == "turnover":
        return f"Turnover by {who}: {play['reason']}"
    if kind == "timeout":
        return "Timeout"
    if kind == "period_start":
        return "Start of overtime" if play["period"] > 4 else f"Start of quarter {play['period']}"
    if kind == "period_end":
        return "End of overtime" if play["period"] > 4 else f"End of quarter {play['period']}"
    if kind == "game_end":
        return "Final buzzer"
    return kind


def to_item(play: dict, text: str, kind: str) -> dict:
    item = {
        "game_id": str(play["game_id"]), "seq": int(play["seq"]), "event_id": play.get("event_id"),
        "period": int(play.get("period") or 0), "clock": play.get("clock"), "type": kind,
        "team": play.get("team"), "player": play.get("player"), "text": text,
        "home_score": int(play.get("home_score") or 0), "away_score": int(play.get("away_score") or 0),
        "timestamp": play.get("timestamp"),
    }
    if kind == "shot" and play.get("made") is True:
        item["points"] = int(play["points"])
    if item["game_id"].startswith("drill-"):
        item["expires_at"] = int(time.time()) + DRILL_TTL_S
    return {k: v for k, v in item.items() if v is not None}


def handle_record(record: dict, mode: str) -> str:
    play = json.loads(record["body"])
    if mode == "careful" and is_malformed(play):
        if not isinstance(play, dict) or "game_id" not in play or not isinstance(play.get("seq"), int):
            raise ValueError("play has no usable game_id and seq; nothing to store it under")
        item = to_item(play, "Unreadable play held for review", "flagged")
        item["raw"] = json.dumps(play)[:2000]
        table().put_item(Item=item)
        return "flagged"
    table().put_item(Item=to_item(play, describe(play), play["type"]))
    return "stored"


def handler(event: dict, context: Any = None) -> dict:
    mode = os.environ.get("PLAYS_MODE", "careful")
    failures = []
    for record in event.get("Records", []):
        attrs = record.get("attributes") or {}
        line = {"message_id": record.get("messageId"), "receive_count": int(attrs.get("ApproximateReceiveCount", "1")),
                "mode": mode}
        try:
            body = json.loads(record.get("body") or "null")
            if isinstance(body, dict):
                line.update({k: body.get(k) for k in ("game_id", "seq")})
            line["result"] = handle_record(record, mode)
        except Exception as err:  # noqa: BLE001 - report this record, keep the rest of the batch
            line.update(result="failed", error=f"{type(err).__name__}: {err}")
            failures.append({"itemIdentifier": record.get("messageId")})
        print(json.dumps(line))
    return {"batchItemFailures": failures}
