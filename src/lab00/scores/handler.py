"""The scores function behind Courtside's /api/scores routes (Lab 0).

API Gateway (HTTP API, payload format 2.0) calls ``handler`` with one event per
request. ``event["routeKey"]`` says which route matched, for example
``"GET /api/scores/{game_id}"``, and ``event["pathParameters"]`` holds the
``{game_id}`` part. Whatever dict this returns becomes the HTTP response.

Routes:

* ``GET /api/scores``            -> 200 ``{"games": [game, ...]}``, ordered by date then id.
  Items whose ``game_id`` starts with ``drill-`` (Lab 10 drills, load tests) and
  items that are not games (no ``date``/``home``/``away``) are left out.
* ``GET /api/scores/{game_id}``  -> 200 ``game``, or 404 ``{"message": ...}``.
* ``PUT /api/scores/{game_id}``  -> IAM-authorized. Body ``{"home_score": int,
  "away_score": int, "status": "scheduled"|"live"|"final"}`` (status optional).
  200 with the updated ``game``; 400 for a bad body; 404 for an unknown game.
* ``GET /api/{proxy+}``          -> 404 ``{"message": "Not Found"}``: a route no
  lab has built yet, answered here so the response carries CORS headers.

A game is ``{game_id, date, home, away, home_score, away_score, status,
last_seq, updated_at}``, the scores table's item format (docs/lab-contract.md).

AWS errors are not caught: if the function's role may not read the table, the
call raises, Lambda logs the traceback, and API Gateway answers 500. That is
exactly what Part 2 of the lab asks you to diagnose.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

import boto3

TABLE_NAME = os.environ.get("SCORES_TABLE", "courtside-scores")
STATUSES = ("scheduled", "live", "final")
MAX_SCORE = 300

_table = None


def table():
    """The DynamoDB table, created on first use so tests can swap it out."""
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def response(status: int, body: Any) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(body),
    }


def _int(value: Any, default: int = 0) -> int:
    if isinstance(value, Decimal):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    return default


def to_game(item: dict) -> dict:
    """A table item as the API's game object (DynamoDB numbers arrive as Decimal)."""
    return {
        "game_id": item.get("game_id"),
        "date": item.get("date"),
        "home": item.get("home"),
        "away": item.get("away"),
        "home_score": _int(item.get("home_score")),
        "away_score": _int(item.get("away_score")),
        "status": item.get("status", "scheduled"),
        "last_seq": _int(item.get("last_seq")),
        "updated_at": item.get("updated_at"),
    }


def is_game(item: dict) -> bool:
    gid = str(item.get("game_id", ""))
    return not gid.startswith("drill-") and all(item.get(k) for k in ("date", "home", "away"))


def list_games() -> dict:
    items, kwargs = [], {}
    while True:
        page = table().scan(**kwargs)
        items.extend(page.get("Items", []))
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    games = [to_game(i) for i in items if is_game(i)]
    games.sort(key=lambda g: (g["date"], g["game_id"]))
    return response(200, {"games": games})


def get_game(game_id: str) -> dict:
    item = table().get_item(Key={"game_id": game_id}).get("Item")
    if not item or not is_game(item):
        return response(404, {"message": f"No game {game_id}"})
    return response(200, to_game(item))


def parse_score_body(raw: Optional[str], is_base64: bool = False) -> tuple:
    """(fields, None) for a valid PUT body, or (None, "reason") for a bad one."""
    if not raw:
        return None, "Send a JSON body: {\"home_score\": 0, \"away_score\": 0, \"status\": \"live\"}"
    if is_base64:
        import base64  # noqa: PLC0415
        raw = base64.b64decode(raw).decode("utf-8", "replace")
    try:
        body = json.loads(raw)
    except ValueError:
        return None, "The body is not JSON"
    if not isinstance(body, dict):
        return None, "The body must be a JSON object"
    fields = {}
    for key in ("home_score", "away_score"):
        value = body.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_SCORE:
            return None, f"{key} must be a whole number from 0 to {MAX_SCORE}"
        fields[key] = value
    status = body.get("status")
    if status is not None:
        if status not in STATUSES:
            return None, f"status must be one of {', '.join(STATUSES)}"
        fields["status"] = status
    return fields, None


def put_score(game_id: str, event: dict) -> dict:
    fields, problem = parse_score_body(event.get("body"), bool(event.get("isBase64Encoded")))
    if problem:
        return response(400, {"message": problem})
    fields["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    names = {f"#{k}": k for k in fields}
    values = {f":{k}": v for k, v in fields.items()}
    try:
        result = table().update_item(
            Key={"game_id": game_id},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in fields),
            ConditionExpression="attribute_exists(game_id)",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
    except table().meta.client.exceptions.ConditionalCheckFailedException:
        return response(404, {"message": f"No game {game_id}"})
    return response(200, to_game(result["Attributes"]))


def handler(event: dict, context: Any = None) -> dict:
    route = event.get("routeKey", "")
    game_id = (event.get("pathParameters") or {}).get("game_id", "")
    print(json.dumps({"route": route, "game_id": game_id or None,
                      "caller": ((event.get("requestContext") or {}).get("authorizer") or {}).get("iam", {}).get("userArn")}))
    if route == "GET /api/scores":
        return list_games()
    if route == "GET /api/scores/{game_id}":
        return get_game(game_id)
    if route == "PUT /api/scores/{game_id}":
        return put_score(game_id, event)
    return response(404, {"message": "Not Found"})
