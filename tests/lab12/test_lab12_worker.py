"""Offline tests for src/lab12/worker/season_worker.py: checkpoint, resume, and the interruption notice."""

import json

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[2] / "src" / "lab12" / "worker" / "season_worker.py"
_SPEC = importlib.util.spec_from_file_location("season_worker", _PATH)
sw = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sw)


class FakeStore:
    def __init__(self):
        self.objects = {}

    def get(self, k):
        return json.loads(self.objects[k]) if k in self.objects else None

    def put(self, k, doc):
        self.objects[k] = json.dumps(doc)

    def delete(self, k):
        self.objects.pop(k, None)


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += max(s, 0.001)


GAME = {"game_id": "g013", "home": "falcons", "away": "comets"}
CONFIG = {"run_id": "run-1", "sims": 20, "seconds_per_game": 10, "games": [GAME]}


def worker(store, me="i-od", clock=None):
    clock = clock or Clock()
    return sw.Worker(store, me, "on-demand", clock=clock, sleep=clock.sleep)


def test_a_finished_game_writes_its_result_and_clears_the_checkpoint():
    store = FakeStore()
    assert worker(store).play(CONFIG, GAME) is True
    result = store.get(sw.key("run-1", "results", "g013"))
    assert result["sims"] == 20 and result["resumed_from"] == 0
    assert store.get(sw.key("run-1", "partial", "g013")) is None
    assert store.get(sw.key("run-1", "claims", "g013")) is None


class NoticeAfter:
    """A watcher whose notice arrives after ``n`` checks."""

    def __init__(self, n):
        self.n = n

    @property
    def notice(self):
        outer = self

        class Flag:
            def is_set(self):
                outer.n -= 1
                return outer.n < 0
        return Flag()


def test_a_notice_saves_a_checkpoint_and_the_next_instance_resumes_with_the_same_answer():
    store = FakeStore()
    spot = worker(store, "i-spot")
    spot.watcher = NoticeAfter(7)
    assert spot.play(CONFIG, GAME) is False
    saved = store.get(sw.key("run-1", "partial", "g013"))
    assert saved["sims_done"] == 8
    assert store.get(sw.key("run-1", "claims", "g013")) is None  # claim released, so nobody waits for it
    assert worker(store, "i-new").play(CONFIG, GAME) is True
    resumed = store.get(sw.key("run-1", "results", "g013"))
    assert resumed["resumed_from"] == 8 and resumed["sims"] == 20

    clean = FakeStore()
    worker(clean).play(CONFIG, GAME)
    straight = clean.get(sw.key("run-1", "results", "g013"))
    for k in ("home_win_pct", "avg_home", "avg_away"):
        assert resumed[k] == straight[k]  # deterministic: resuming changes nothing


def test_a_fresh_claim_by_another_instance_is_skipped_and_a_stale_one_is_taken():
    store = FakeStore()
    clock = Clock()
    w = worker(store, "i-me", clock)
    store.put(sw.key("run-1", "claims", "g013"), {"owner": "i-other", "at": clock()})
    assert w.next_game(CONFIG) is None
    clock.t += sw.CLAIM_TTL_S + 1
    assert w.next_game(CONFIG) == GAME


def test_watcher_reports_rebalance_then_notice():
    seen = []
    answers = {"meta-data/events/recommendations/rebalance": '{"noticeTime": "x"}',
               "meta-data/spot/instance-action": '{"action": "terminate", "time": "y"}'}
    w = sw.Watcher(lambda kind, body: seen.append(kind), fetch=answers.get)
    w.poll_once()
    assert seen == ["rebalance", "notice"] and w.notice.is_set()
