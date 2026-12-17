"""``GET /api/film`` (Lab 6): the game-film archive, as the indexer recorded it.

Reads the whole index table (a season is at most 24 films, so a Scan is the
right tool here, not a smell) and answers::

    {"films": [film, ...], "count": <films shown>, "hidden": <films behind a delete marker>}

A film is ``{game_id, date, home, away, key, size_bytes, uploaded_at,
versions, storage_class}``, ordered by date then game id. Films whose newest
entry is a delete marker are left out of ``films`` and counted in ``hidden``:
that is how the panel loses a film when you delete it and gets it back when
you remove the marker. An empty archive answers 200 with an empty list, so
the panel shows "live, nothing yet" rather than "not built".
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from typing import Any

import boto3

TABLE_NAME = os.environ.get("FILM_TABLE", "courtside-film-index")
FIELDS = ("game_id", "date", "home", "away", "key", "size_bytes", "uploaded_at", "versions", "storage_class")

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    return value


def to_film(item: dict) -> dict:
    return {f: _plain(item.get(f)) for f in FIELDS}


def films_from(items: list) -> dict:
    shown = [to_film(i) for i in items if not i.get("deleted")]
    shown.sort(key=lambda f: (f.get("date") or "", f.get("game_id") or ""))
    return {"films": shown, "count": len(shown), "hidden": sum(1 for i in items if i.get("deleted"))}


def scan_all() -> list:
    items, kwargs = [], {}
    while True:
        page = table().scan(**kwargs)
        items += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            return items
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def handler(event, context):  # noqa: ARG001 - Lambda signature
    return {
        "statusCode": 200,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(films_from(scan_all())),
    }
