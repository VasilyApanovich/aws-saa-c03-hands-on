"""The notifications consumer (Lab 5): one line per scoring play, the way a fan alert would read.

The subscription that feeds ``courtside-lab05-notifications`` has a filter policy
(``type`` = ``shot`` and ``scoring`` = ``true``), so this function only ever sees
made shots. A real league would send these through Amazon SNS mobile push or
Amazon SES; here the alert is the log line, which keeps the lab free of phone
numbers and email addresses.

Log line per record: ``{"notify": "...", "game_id", "seq", "event_id", "receive_count", "result"}``.
Returns ``{"batchItemFailures": [...]}`` for records it could not read.
"""

from __future__ import annotations

import json
from typing import Any

TEAM_NAMES = {"falcons": "Falcons", "comets": "Comets", "tide": "Tide", "pioneers": "Pioneers"}


def alert(play: dict) -> str:
    team = TEAM_NAMES.get(play.get("team"), play.get("team") or "?")
    points = int(play["points"])
    what = {1: "a free throw", 2: "two", 3: "a three"}.get(points, f"{points} points")
    return f"{team}: {play['player']} scores {what}. {play['away_score']}-{play['home_score']} (away-home)."


def handler(event: dict, context: Any = None) -> dict:
    failures = []
    for record in event.get("Records", []):
        attrs = record.get("attributes") or {}
        line = {"message_id": record.get("messageId"), "receive_count": int(attrs.get("ApproximateReceiveCount", "1"))}
        try:
            play = json.loads(record["body"])
            line.update({k: play.get(k) for k in ("game_id", "seq", "event_id")})
            line["notify"] = alert(play)
            line["result"] = "sent"
        except Exception as err:  # noqa: BLE001
            line.update(result="failed", error=f"{type(err).__name__}: {err}")
            failures.append({"itemIdentifier": record.get("messageId")})
        print(json.dumps(line))
    return {"batchItemFailures": failures}
