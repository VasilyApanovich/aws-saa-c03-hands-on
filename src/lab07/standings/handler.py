"""The standings function behind Courtside's /api/standings and /api/teams/{team} (Lab 7).

It never touches the league database. ``tools/lab07.py sync`` computes the
standings and every team page in SQL on Aurora and stores the answers in the
snapshot table (DynamoDB, on-demand), one item per page, with the time the
snapshot was taken. This function only reads those items with ``GetItem``.

Why: the site is public. If a public route queried Aurora, any browser tab,
crawler or script calling it every few minutes would keep the database awake
around the clock, and the pause-when-idle design would save nothing. Reading a
snapshot keeps every public request fast and free of the database; the price is
that standings are as fresh as the last sync.

Snapshot items: ``{"snapshot": "standings" | "team#<id>", "as_of": ISO 8601 UTC,
"body": "<JSON of the response>"}``.

Routes:

* ``GET /api/standings`` -> 200 ``{"state": "ready", "as_of", "season",
  "games_counted", "standings": [...]}``, or 200 ``{"state": "no-snapshot",
  "standings": [], "message"}`` before the first sync (a panel probe must get 200).
* ``GET /api/teams/{team}`` -> 200 ``{"state": "ready", "as_of", "team", "name",
  "arena", "wins", "losses", "roster", "games"}``; 200 ``{"state": "no-snapshot"}``
  before the first sync; 404 for a team the snapshot does not have.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional

import boto3

SNAPSHOT_TABLE = os.environ.get("SNAPSHOT_TABLE", "courtside-lab07-standings")
SYNC_HINT = "No standings snapshot yet. Run: python tools/lab07.py sync"

_ddb = None


def ddb():
    global _ddb
    if _ddb is None:
        _ddb = boto3.client("dynamodb")
    return _ddb


def read_snapshot(key: str) -> Optional[dict]:
    """The stored response for ``key``, with its ``as_of``, or None when sync has not written it."""
    item = ddb().get_item(TableName=SNAPSHOT_TABLE, Key={"snapshot": {"S": key}}).get("Item")
    if not item:
        return None
    body = json.loads(item["body"]["S"])
    body["as_of"] = item.get("as_of", {}).get("S")
    return body


def response(status: int, body: Any) -> dict:
    return {"statusCode": status,
            "headers": {"content-type": "application/json", "cache-control": "public, max-age=60"},
            "body": json.dumps(body)}


def no_snapshot(extra: dict) -> dict:
    return response(200, {"state": "no-snapshot", "as_of": None, "message": SYNC_HINT, **extra})


def standings() -> dict:
    body = read_snapshot("standings")
    if body is None:
        return no_snapshot({"standings": []})
    return response(200, body)


def team(team_id: str) -> dict:
    team_id = (team_id or "").lower()
    if not team_id.isalpha() or len(team_id) > 20:
        return response(404, {"message": f"No team {team_id}"})
    body = read_snapshot("team#" + team_id)
    if body is None:
        if read_snapshot("standings") is None:
            return no_snapshot({"team": team_id})
        return response(404, {"message": f"No team {team_id}"})
    return response(200, body)


def handler(event: dict, context: Any = None) -> dict:
    route = event.get("routeKey", "")
    if route == "GET /api/standings":
        return standings()
    if route == "GET /api/teams/{team}":
        return team((event.get("pathParameters") or {}).get("team", ""))
    return response(404, {"message": "Not Found"})
