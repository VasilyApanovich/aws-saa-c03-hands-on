"""GET /api/plays/{game_id} (Lab 5): the latest plays of one game, newest first.

Behind the shared HTTP API (payload format 2.0). Query string ``limit`` (1-100,
default 20). Always 200 for a well-formed id, with an empty list when the game has
no plays yet, so the web panel's probe (``/api/plays/g001``) works before any game
has been played.

Response::

    {"game_id": "g007", "count": 20,
     "plays": [{"seq", "period", "clock", "type", "team", "player", "text",
                "home_score", "away_score", "points"?}, ...],
     "official": {"type": "official"|"review"|"expired", "text", "by", "decided_at"} | null}

``official`` is the item the final-whistle workflow writes at ``seq`` 0.
"""

from __future__ import annotations

import json
import os
import re
from decimal import Decimal
from typing import Any

import boto3
from boto3.dynamodb.conditions import Key

TABLE_NAME = os.environ.get("PLAYS_TABLE", "courtside-plays")
GAME_ID = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
FIELDS = ("seq", "period", "clock", "type", "team", "player", "text", "home_score", "away_score", "points")

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def response(status: int, body: Any) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json", "cache-control": "no-store"},
            "body": json.dumps(body)}


def parse_limit(params: dict) -> int:
    try:
        return max(1, min(100, int((params or {}).get("limit", 20))))
    except (TypeError, ValueError):
        return 20


def handler(event: dict, context: Any = None) -> dict:
    game_id = (event.get("pathParameters") or {}).get("game_id", "")
    if not GAME_ID.match(game_id):
        return response(400, {"message": "game_id must be letters, digits, - or _"})
    limit = parse_limit(event.get("queryStringParameters"))
    found = table().query(KeyConditionExpression=Key("game_id").eq(game_id) & Key("seq").gt(0),
                          ScanIndexForward=False, Limit=limit)
    plays = [{k: plain(item[k]) for k in FIELDS if k in item} for item in found.get("Items", [])]
    official = table().get_item(Key={"game_id": game_id, "seq": 0}).get("Item")
    if official:
        official = {k: plain(official.get(k)) for k in ("type", "text", "by", "decided_at")}
    return response(200, {"game_id": game_id, "count": len(plays), "plays": plays, "official": official or None})
