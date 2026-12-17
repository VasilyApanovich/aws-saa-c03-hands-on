"""Lab 7 stretch X2: GetItem latency on the games table, straight to DynamoDB vs through DAX.

Both paths make the same call (``GetItem`` by ``game_id``) from the same function in the same VPC, so the only
difference is where the answer comes from:

* direct: HTTPS to DynamoDB (through the arena's gateway endpoint). Every call reads the table.
* DAX: DAX's own protocol over TLS to the cluster on port 9111. The first read of a key is a miss (DAX reads
  DynamoDB, keeps the item for its TTL, 5 minutes by default); later reads of it are hits from DAX's memory.

Times are measured inside the function around each call (``time.perf_counter``), so Lambda's own invoke
overhead is not in them.

Event (all optional): ``{"keys": 50, "rounds": 5, "consistent": false}``. ``consistent: true`` asks for
strongly consistent reads, which DAX does not cache: it passes them through to DynamoDB.

The DAX client is ``amazon-dax-client`` (pure Python), vendored into ``vendor/``:
``python -m pip install --target src/lab07/dax_bench/vendor --no-deps amazon-dax-client six antlr4-python3-runtime==4.13.2``
(``--no-deps`` because botocore is already in the Lambda runtime).
"""

from __future__ import annotations

import os
import statistics
import sys
import time
from typing import Any, Callable

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))

import boto3  # noqa: E402

try:
    from amazondax import AmazonDaxClient  # noqa: E402
except ImportError:  # the vendoring step was skipped
    AmazonDaxClient = None

TABLE = os.environ.get("GAMES_TABLE", "courtside-lab07-games")
ENDPOINT = os.environ.get("DAX_ENDPOINT", "")

_ddb = None
_dax = None


def ddb():
    """One DynamoDB client per execution environment, created on first use."""
    global _ddb
    if _ddb is None:
        _ddb = boto3.client("dynamodb")
    return _ddb


def dax():
    """One DAX client per execution environment. Creating it discovers the cluster's nodes."""
    global _dax
    if _dax is None:
        _dax = AmazonDaxClient(endpoint_url=ENDPOINT)
    return _dax


def stats(ms: list) -> dict:
    """p50/p90/p99/mean/max of a list of milliseconds, rounded to 0.01 ms."""
    if not ms:
        return {}
    s = sorted(ms)
    pick = lambda q: s[min(len(s) - 1, int(q * len(s)))]  # noqa: E731
    return {"calls": len(s), "p50": round(pick(0.50), 2), "p90": round(pick(0.90), 2),
            "p99": round(pick(0.99), 2), "mean": round(statistics.fmean(s), 2), "max": round(s[-1], 2)}


def timed(get: Callable[..., Any], keys: list, consistent: bool) -> list:
    out = []
    for k in keys:
        t = time.perf_counter()
        get(TableName=TABLE, Key={"game_id": {"S": k}}, ConsistentRead=consistent)
        out.append((time.perf_counter() - t) * 1000)
    return out


def handler(event: dict, context: Any = None) -> dict:
    if AmazonDaxClient is None:
        return {"ok": False, "error": "amazon-dax-client is not vendored. Run the pip install --target step, "
                                      "then deploy Session-Dax again."}
    n = max(1, min(int(event.get("keys", 50)), 200))
    rounds = max(1, min(int(event.get("rounds", 5)), 20))
    consistent = bool(event.get("consistent", False))

    keys = [i["game_id"]["S"] for i in
            ddb().scan(TableName=TABLE, Limit=n, ProjectionExpression="game_id").get("Items", [])]
    if not keys:
        return {"ok": False, "error": f"{TABLE} is empty: load the archive first (python tools/lab07.py games)"}

    # The first call on each path pays for connection setup (TLS, and DAX's node discovery); report it apart.
    t = time.perf_counter()
    ddb().get_item(TableName=TABLE, Key={"game_id": {"S": keys[0]}})
    first_direct = (time.perf_counter() - t) * 1000
    t = time.perf_counter()
    try:
        client = dax()
        client.get_item(TableName=TABLE, Key={"game_id": {"S": keys[-1]}})
    except Exception as err:  # noqa: BLE001  (DaxClientError, AccessDenied, timeouts: report, don't crash)
        return {"ok": False, "error": f"DAX: {type(err).__name__}: {err}"}
    first_dax = (time.perf_counter() - t) * 1000

    direct = []
    for _ in range(rounds):
        direct += timed(ddb().get_item, keys, consistent)
    dax_first_pass = timed(client.get_item, keys, consistent)   # misses, unless these keys were read < 5 min ago
    dax_hits = []
    for _ in range(rounds):
        dax_hits += timed(client.get_item, keys, consistent)

    return {
        "ok": True, "keys": len(keys), "rounds": rounds, "consistent_read": consistent,
        "first_call_ms": {"direct": round(first_direct, 1), "dax": round(first_dax, 1)},
        "direct_ms": stats(direct),
        "dax_first_pass_ms": stats(dax_first_pass),
        "dax_repeat_ms": stats(dax_hits),
    }
