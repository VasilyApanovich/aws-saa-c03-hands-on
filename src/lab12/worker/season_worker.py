"""season_worker: simulates the rest of the Courtside season on a Spot-friendly fleet (Lab 12).

Runs on every instance of the ``courtside-lab12-season`` Auto Scaling group as the
systemd service ``courtside-season``. Python 3.9 (Amazon Linux 2023), standard
library plus boto3, with ``gamesim.py`` copied next to it.

What it does, in a bounded loop (at most ``MAX_HOURS``):

1. Read ``config.json`` from the bucket (``tools/lab12.py season start`` writes it):
   a run id, the games still to play, how many simulations per game and how many
   seconds a game should take. No config: wait and look again.
2. Pick the first game that has no result and no fresh claim by another instance,
   and claim it (``runs/<run>/claims/<game>.json``).
3. Simulate that game ``sims`` times with different seeds, paced so a game takes
   about ``seconds_per_game``. Every tenth of the way it writes a checkpoint
   (``runs/<run>/partial/<game>.json``: simulations done and the running totals)
   and refreshes its claim. If a checkpoint exists when it starts, it resumes from it.
4. Write the result (``runs/<run>/results/<game>.json``), delete the checkpoint and
   the claim, and go back to 2.

Meanwhile a thread polls the instance metadata service (IMDSv2) every few seconds
for a rebalance recommendation and for a Spot interruption notice. On a notice
the worker writes a checkpoint at once, gives up its claim and stops taking work,
so the next instance resumes from exactly where this one stopped. Without a
notice (an instance terminated outright) the next instance resumes from the last
tenth-of-a-game checkpoint after the claim goes stale (``CLAIM_TTL_S``).

Results are deterministic (seed per simulation), so a game done twice by accident
gives the same answer: the claim saves work, it is not needed for correctness.

Everything it writes goes to its own bucket, ``SEASON_BUCKET``. It never touches
the platform's tables.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import gamesim  # noqa: E402  (copied next to this file by the user data)

MAX_HOURS = 3
CLAIM_TTL_S = 90
IDLE_POLL_S = 20
NOTICE_POLL_S = 5
CHECKPOINTS_PER_GAME = 10
SEED_BASE = gamesim.DEFAULT_SEED * 1000
IMDS = "http://169.254.169.254/latest"


# ---------------------------------------------------------------- pure helpers (unit-tested)

def run_prefix(run_id: str) -> str:
    return f"runs/{run_id}/"


def key(run_id: str, kind: str, game_id: str) -> str:
    """``runs/<run>/<kind>/<game>.json`` for kind ``results``, ``claims`` or ``partial``."""
    return f"{run_prefix(run_id)}{kind}/{game_id}.json"


def claim_is_fresh(claim: Optional[dict], me: str, now: float, ttl: float = CLAIM_TTL_S) -> bool:
    """True when another instance holds a claim it refreshed within ``ttl`` seconds."""
    if not claim or claim.get("owner") == me:
        return False
    return now - float(claim.get("at", 0)) < ttl


def blank_tally() -> dict:
    return {"sims_done": 0, "home_wins": 0, "home_points": 0, "away_points": 0}


def add_game(tally: dict, events: list) -> dict:
    """Fold one simulated game (gamesim events) into the running totals."""
    last = events[-1]
    home, away = int(last["home_score"]), int(last["away_score"])
    tally["sims_done"] += 1
    tally["home_points"] += home
    tally["away_points"] += away
    tally["home_wins"] += 1 if home > away else 0
    return tally


def result_from(game: dict, tally: dict, resumed_from: int, instance: str, lifecycle: str) -> dict:
    n = max(tally["sims_done"], 1)
    return {
        "game_id": game["game_id"], "home": game["home"], "away": game["away"],
        "sims": tally["sims_done"],
        "home_win_pct": round(100.0 * tally["home_wins"] / n, 1),
        "avg_home": round(tally["home_points"] / n, 1),
        "avg_away": round(tally["away_points"] / n, 1),
        "resumed_from": resumed_from,
        "finished_by": instance, "lifecycle": lifecycle,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def checkpoint_every(sims: int) -> int:
    return max(1, sims // CHECKPOINTS_PER_GAME)


def simulate_one(game: dict, i: int) -> list:
    """Simulation ``i`` of ``game``: same game, a different seed per ``i``."""
    return gamesim.simulate_game(game["game_id"], game["home"], game["away"], seed=SEED_BASE + i)


# ---------------------------------------------------------------- instance metadata (IMDSv2)

def _imds(path: str, timeout: float = 2.0) -> Optional[str]:
    """GET a metadata path with an IMDSv2 token; None on 404 or when there is no metadata service."""
    try:
        req = urllib.request.Request(f"{IMDS}/api/token", method="PUT",
                                     headers={"X-aws-ec2-metadata-token-ttl-seconds": "300"})
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - link-local metadata service
            token = r.read().decode()
        req = urllib.request.Request(f"{IMDS}/{path}", headers={"X-aws-ec2-metadata-token": token})
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return r.read().decode()
    except (urllib.error.URLError, OSError):
        return None


class Watcher(threading.Thread):
    """Polls for a rebalance recommendation and a Spot interruption notice."""

    def __init__(self, on_event: Callable[[str, str], None], fetch: Callable[[str], Optional[str]] = _imds):
        super().__init__(daemon=True)
        self.notice = threading.Event()
        self.rebalance = False
        self._fetch = fetch
        self._on_event = on_event

    def poll_once(self) -> None:
        if not self.rebalance:
            body = self._fetch("meta-data/events/recommendations/rebalance")
            if body:
                self.rebalance = True
                self._on_event("rebalance", body)
        if not self.notice.is_set():
            body = self._fetch("meta-data/spot/instance-action")
            if body:
                self.notice.set()
                self._on_event("notice", body)

    def run(self) -> None:
        while not self.notice.is_set():
            self.poll_once()
            time.sleep(NOTICE_POLL_S)


# ---------------------------------------------------------------- the bucket

class Store:
    """JSON objects in the season bucket."""

    def __init__(self, s3: Any, bucket: str):
        self.s3 = s3
        self.bucket = bucket

    def get(self, k: str) -> Optional[dict]:
        try:
            return json.loads(self.s3.get_object(Bucket=self.bucket, Key=k)["Body"].read())
        except self.s3.exceptions.NoSuchKey:
            return None

    def put(self, k: str, doc: dict) -> None:
        self.s3.put_object(Bucket=self.bucket, Key=k, Body=json.dumps(doc).encode(), ContentType="application/json")

    def delete(self, k: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=k)


class Worker:
    def __init__(self, store: Store, instance: str, lifecycle: str, clock: Callable[[], float] = time.time,
                 sleep: Callable[[float], None] = time.sleep):
        self.store = store
        self.me = instance
        self.lifecycle = lifecycle
        self.clock = clock
        self.sleep = sleep
        self.watcher: Optional[Watcher] = None

    @property
    def interrupted(self) -> bool:
        return bool(self.watcher and self.watcher.notice.is_set())

    def event(self, run_id: str, kind: str, game_id: str = "", detail: str = "") -> None:
        now = self.clock()
        doc = {"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), "instance": self.me,
               "lifecycle": self.lifecycle, "kind": kind, "game_id": game_id, "detail": detail[:300]}
        self.store.put(f"{run_prefix(run_id)}events/{int(now * 1000)}-{self.me}.json", doc)
        print(json.dumps(doc), flush=True)

    def next_game(self, config: dict) -> Optional[dict]:
        run = config["run_id"]
        for game in config["games"]:
            gid = game["game_id"]
            if self.store.get(key(run, "results", gid)) is not None:
                continue
            if claim_is_fresh(self.store.get(key(run, "claims", gid)), self.me, self.clock()):
                continue
            return game
        return None

    def claim(self, run: str, gid: str) -> None:
        self.store.put(key(run, "claims", gid), {"owner": self.me, "lifecycle": self.lifecycle, "at": self.clock()})

    def play(self, config: dict, game: dict) -> bool:
        """Simulate one game from its checkpoint. True when finished, False when interrupted."""
        run, gid = config["run_id"], game["game_id"]
        sims = int(config["sims"])
        pace = float(config["seconds_per_game"]) / max(sims, 1)
        self.claim(run, gid)
        saved = self.store.get(key(run, "partial", gid))
        tally = {k: int(saved[k]) for k in blank_tally()} if saved else blank_tally()
        start = tally["sims_done"]
        self.event(run, "resume" if start else "start", gid, f"from simulation {start} of {sims}")
        every = checkpoint_every(sims)
        for i in range(start, sims):
            began = self.clock()
            add_game(tally, simulate_one(game, i))
            if self.interrupted:
                self.store.put(key(run, "partial", gid), dict(tally, owner=self.me))
                self.store.delete(key(run, "claims", gid))
                self.event(run, "checkpoint-on-notice", gid, f"saved {tally['sims_done']} of {sims}")
                return False
            if tally["sims_done"] % every == 0 and tally["sims_done"] < sims:
                self.store.put(key(run, "partial", gid), dict(tally, owner=self.me))
                self.claim(run, gid)
            self.sleep(max(0.0, pace - (self.clock() - began)))
        self.store.put(key(run, "results", gid), result_from(game, tally, start, self.me, self.lifecycle))
        self.store.delete(key(run, "partial", gid))
        self.store.delete(key(run, "claims", gid))
        self.event(run, "game", gid, f"{sims} simulations")
        return True

    def run_forever(self, max_hours: float = MAX_HOURS) -> None:
        deadline = self.clock() + max_hours * 3600
        seen_runs = set()
        while self.clock() < deadline:
            if self.interrupted:
                self.sleep(IDLE_POLL_S)  # wait to be stopped; take no more work
                continue
            config = self.store.get("config.json")
            if not config:
                self.sleep(IDLE_POLL_S)
                continue
            if config["run_id"] not in seen_runs:
                seen_runs.add(config["run_id"])
                self.event(config["run_id"], "online", detail="joined the run")
            game = self.next_game(config)
            if game is None:
                self.sleep(IDLE_POLL_S)
                continue
            self.play(config, game)


def main() -> None:
    import boto3  # imported here so the unit tests need no AWS configuration

    bucket = os.environ["SEASON_BUCKET"]
    instance = _imds("meta-data/instance-id") or "unknown-instance"
    lifecycle = _imds("meta-data/instance-life-cycle") or "unknown"
    store = Store(boto3.client("s3"), bucket)
    worker = Worker(store, instance, lifecycle)

    def on_event(kind: str, body: str) -> None:
        config = store.get("config.json")
        if config:
            worker.event(config["run_id"], kind, detail=body)

    worker.watcher = Watcher(on_event)
    worker.watcher.start()
    worker.run_forever()


if __name__ == "__main__":
    main()
