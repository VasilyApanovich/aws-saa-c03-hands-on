"""The film indexer (Lab 6): S3 event notification -> this function -> the film index table.

S3 calls ``handler`` asynchronously for every ``s3:ObjectCreated:*`` and
``s3:ObjectRemoved:*`` event under ``film/`` in the archive bucket. Events can
arrive late, twice, or out of order, so the indexer never trusts the event to
say what the archive looks like. For each key it asks S3 for the truth
(``ListObjectVersions`` on that key) and writes one item per game:

``{game_id, key, home, away, date, size_bytes, uploaded_at, version_id,
versions, storage_class, deleted, indexed_at}``

* ``versions`` counts real versions (delete markers are not versions of the film).
* ``deleted`` is true when the newest entry is a delete marker: the film is
  hidden, but its versions still exist and can be brought back.
* When no version and no marker is left, the item is removed.

The game id is the file name without its extension (``film/g003.film`` ->
``g003``); teams and date come from the object's user metadata
(``x-amz-meta-home`` and so on), which ``tools/lab06.py upload`` sets.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Optional
from urllib.parse import unquote_plus

import boto3

TABLE_NAME = os.environ.get("FILM_TABLE", "courtside-film-index")
PREFIX = os.environ.get("FILM_PREFIX", "film/")

_s3 = None
_table = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3")
    return _s3


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(TABLE_NAME)
    return _table


def game_id_for(key: str) -> Optional[str]:
    """``film/g003.film`` -> ``g003``; None for keys outside the prefix or without a name."""
    if not key.startswith(PREFIX):
        return None
    name = key[len(PREFIX):]
    if not name or "/" in name:
        return None
    return name.rsplit(".", 1)[0] or None


def _iso(value: Any) -> Optional[str]:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return value


def archive_state(bucket: str, key: str) -> dict:
    """What S3 holds for exactly ``key``: its versions (newest first) and whether a delete marker is on top."""
    versions, markers = [], []
    paginator = s3().get_paginator("list_object_versions")
    for page in paginator.paginate(Bucket=bucket, Prefix=key):
        versions += [v for v in page.get("Versions", []) if v["Key"] == key]
        markers += [m for m in page.get("DeleteMarkers", []) if m["Key"] == key]
    versions.sort(key=lambda v: v["LastModified"], reverse=True)
    hidden = any(m.get("IsLatest") for m in markers)
    return {"versions": versions, "markers": markers, "deleted": hidden}


def build_item(bucket: str, key: str, state: dict) -> Optional[dict]:
    """The index item for ``key``, or None when nothing at all is left."""
    game_id = game_id_for(key)
    versions = state["versions"]
    if game_id is None or (not versions and not state["markers"]):
        return None
    item = {
        "game_id": game_id,
        "key": key,
        "versions": len(versions),
        "deleted": bool(state["deleted"] or not versions),
        "indexed_at": _iso(datetime.now(timezone.utc)),
    }
    if versions:
        newest = versions[0]
        item.update({
            "version_id": newest["VersionId"],
            "size_bytes": int(newest.get("Size", 0)),
            "uploaded_at": _iso(newest["LastModified"]),
            "storage_class": newest.get("StorageClass", "STANDARD"),
        })
        head = s3().head_object(Bucket=bucket, Key=key, VersionId=newest["VersionId"])
        meta = head.get("Metadata", {})
        for field in ("home", "away", "date"):
            if meta.get(field):
                item[field] = meta[field]
    return item


def index_key(bucket: str, key: str) -> str:
    """Bring the index item for one key in line with S3. Returns what it did."""
    game_id = game_id_for(key)
    if game_id is None:
        return "skipped"
    item = build_item(bucket, key, archive_state(bucket, key))
    if item is None:
        table().delete_item(Key={"game_id": game_id})
        return "removed"
    table().put_item(Item=item)
    return "hidden" if item["deleted"] else "indexed"


def handler(event, context):  # noqa: ARG001 - Lambda signature
    results = []
    for record in event.get("Records", []):
        bucket = record["s3"]["bucket"]["name"]
        key = unquote_plus(record["s3"]["object"]["key"])  # S3 URL-encodes keys in events
        outcome = index_key(bucket, key)
        print(f"{record.get('eventName')} {key}: {outcome}")
        results.append({"key": key, "outcome": outcome})
    return {"results": results}
