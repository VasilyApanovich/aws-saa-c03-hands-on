"""Lab 4 stretch: read one item from the scores table from inside a VPC.

The function runs in isolated subnets. Without a DynamoDB gateway endpoint there is
no route to DynamoDB's public addresses, so the connection times out; with the
endpoint, the same call succeeds. Short timeouts make the failure quick and visible.
"""

from __future__ import annotations

import os
import time

import boto3
from botocore.config import Config

_CONFIG = Config(connect_timeout=3, read_timeout=3, retries={"max_attempts": 2, "mode": "standard"})
_ddb = boto3.client("dynamodb", config=_CONFIG)


def handler(event, context=None) -> dict:
    """Return ``{"ok": true, ...}`` when the table answered, ``{"ok": false, "error": ...}`` when not."""
    table = os.environ["SCORES_TABLE"]
    game_id = (event or {}).get("game_id", "g001")
    started = time.monotonic()
    try:
        item = _ddb.get_item(TableName=table, Key={"game_id": {"S": game_id}}).get("Item")
        return {"ok": True, "table": table, "game_id": game_id, "found": item is not None,
                "elapsed_ms": round((time.monotonic() - started) * 1000)}
    except Exception as err:  # noqa: BLE001 - the error type is the lesson
        return {"ok": False, "table": table, "error": type(err).__name__, "detail": str(err)[:200],
                "elapsed_ms": round((time.monotonic() - started) * 1000)}
