"""Lab 8's DNS probe: resolve one name many times from inside the arena VPC.

A private hosted zone answers only inside the VPCs it is attached to, so this
function runs in the arena VPC's private subnets and asks the VPC's own
resolver (the Route 53 Resolver, through the operating system's normal lookup).
``tools/lab08.py resolve`` invokes it and draws the distribution of answers.

Event:  ``{"name": "scores.courtside.internal", "count": 100}``  (count 1..500)
Result: ``{"name": ..., "count": N, "answers": {"192.0.2.10": 74, ...},
"errors": {"gaierror": n}, "elapsed_ms": n}``

Nothing here needs the internet or AWS credentials: DNS to the VPC resolver is
always allowed from inside the VPC.
"""

from __future__ import annotations

import socket
import time
from collections import Counter

MAX_COUNT = 500


def resolve_once(name: str) -> str:
    """One fresh lookup. The records' TTL is 0 and nothing in the Lambda runtime caches DNS."""
    infos = socket.getaddrinfo(name, None, socket.AF_INET, socket.SOCK_STREAM)
    return sorted({info[4][0] for info in infos})[0]


def handler(event, _context=None) -> dict:
    name = str((event or {}).get("name") or "scores.courtside.internal")
    count = max(1, min(int((event or {}).get("count") or 100), MAX_COUNT))
    answers: Counter = Counter()
    errors: Counter = Counter()
    started = time.monotonic()
    for _ in range(count):
        try:
            answers[resolve_once(name)] += 1
        except OSError as err:
            errors[type(err).__name__] += 1
    return {
        "name": name,
        "count": count,
        "answers": dict(answers),
        "errors": dict(errors),
        "elapsed_ms": round((time.monotonic() - started) * 1000),
    }
