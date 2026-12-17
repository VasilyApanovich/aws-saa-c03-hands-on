"""The function behind Courtside's GET /api/shots/zones (Lab 11).

It never runs a query. ``tools/lab11.py publish`` runs the zone query in Athena with the
learner's own credentials and stores the answer as one S3 object in the lake bucket
(``published/shot-zones.json``) with the time it was taken. This function only reads
that object. Its role allows ``s3:GetObject`` on that one key and nothing in Athena or
Glue: a public route that started queries would let any visitor run up the bill, and
an Athena query takes seconds, far longer than a page should wait.

Responses:

* 200 ``{"state": "ready", "as_of", "season", "games", "teams": [...], "query": {...}}``
  once ``publish`` has run;
* 200 ``{"state": "no-snapshot", "as_of": null, "teams": [], "message"}`` before that,
  so the panel's probe still gets 200 and can say what to do.
"""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
from botocore.exceptions import ClientError

LAKE_BUCKET = os.environ.get("LAKE_BUCKET", "")
SNAPSHOT_KEY = os.environ.get("SNAPSHOT_KEY", "published/shot-zones.json")
PUBLISH_HINT = "No shot chart yet. Run: python tools/lab11.py publish"

_s3 = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def response(status: int, body: Any) -> dict:
    return {"statusCode": status,
            "headers": {"content-type": "application/json", "cache-control": "public, max-age=60"},
            "body": json.dumps(body)}


def read_snapshot():
    """The stored result as a dict, or None when publish has not written it yet."""
    try:
        obj = s3().get_object(Bucket=LAKE_BUCKET, Key=SNAPSHOT_KEY)
    except ClientError as err:
        if err.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
            return None
        raise
    return json.loads(obj["Body"].read())


def handler(event: dict, context: Any = None) -> dict:
    if event.get("routeKey", "GET /api/shots/zones") != "GET /api/shots/zones":
        return response(404, {"message": "Not Found"})
    body = read_snapshot()
    if body is None:
        return response(200, {"state": "no-snapshot", "as_of": None, "teams": [], "message": PUBLISH_HINT})
    body["state"] = "ready"
    return response(200, body)
