"""The scoring leaderboard in Session-Cache: a Valkey sorted set (Lab 7 stretch).

A sorted set keeps members ordered by a numeric score, so "top five scorers" is
one command (``ZREVRANGE … WITHSCORES``) however many players there are, and
adding points to one player (``ZINCRBY``) re-sorts in O(log n). That is the
leaderboard pattern the exam means when it says "ElastiCache sorted sets".

The client is redis-py (``import redis``), which works unchanged with Valkey. It
is pure Python, vendored into ``vendor/`` by a lab step
(``pip install --target src/lab07/leaderboard/vendor redis``). Underneath, it
sends Valkey's own protocol (RESP) over TLS to port 6379: no AWS API is involved
in reading or writing the data. ElastiCache Serverless requires TLS.

Event:

* ``{"op": "load", "points": {"<player>": <int>, ...}}``: replace the board.
* ``{"op": "bump", "player": "<player>", "by": <int>}``: add points to one player.
* ``{"op": "top", "n": 5}``: the ``n`` highest scorers.

Returns ``{"ok": true, ...}`` or ``{"ok": false, "error": ...}``.
"""

from __future__ import annotations

import os
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))

try:
    import redis  # noqa: E402
except ImportError:  # the vendoring step was skipped; every call says what to run
    redis = None

KEY = "courtside:leaders:2026-27"

# Created once per execution environment, outside the handler, so warm invocations reuse its
# connection pool instead of opening a new TLS connection every time.
r = None if redis is None else redis.Redis(
    host=os.environ.get("CACHE_HOST", ""),
    port=int(os.environ.get("CACHE_PORT", "6379") or 6379),
    ssl=True,                    # ElastiCache Serverless accepts TLS connections only
    decode_responses=True,       # str instead of bytes
    socket_connect_timeout=5,
    socket_timeout=5,
)


def handler(event: dict, context: Any = None) -> dict:
    if r is None:
        return {"ok": False, "error": "redis is not vendored. Run the vendoring step on the lab page "
                                      "(pip install --target src/lab07/leaderboard/vendor redis), "
                                      "then deploy Session-Cache again."}
    op = event.get("op", "top")
    try:
        if op == "load":
            points = event.get("points") or {}
            with r.pipeline() as p:                       # DEL and ZADD sent together, run as one transaction
                p.delete(KEY)
                if points:
                    p.zadd(KEY, {player: int(pts) for player, pts in points.items()})
                results = p.execute()
            return {"ok": True, "op": op, "added": results[1] if points else 0}
        if op == "bump":
            score = r.zincrby(KEY, int(event.get("by", 1)), event["player"])
            return {"ok": True, "op": op, "player": event["player"], "points": score}
        if op == "top":
            n = max(1, min(int(event.get("n", 5)), 50))
            top = r.zrevrange(KEY, 0, n - 1, withscores=True)   # [(player, points), ...], highest first
            return {"ok": True, "op": op, "top": [{"player": p, "points": s} for p, s in top]}
        return {"ok": False, "error": "op must be load, bump or top"}
    except (redis.RedisError, KeyError, ValueError) as err:
        return {"ok": False, "error": f"{type(err).__name__}: {err}"}
