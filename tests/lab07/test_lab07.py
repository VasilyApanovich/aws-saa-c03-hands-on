"""Offline tests for Lab 7: the standings function, the probe, the leaderboard and tools/lab07.py.

AWS calls go through botocore Stubbers, which check every request against the service model.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import gamesim  # noqa: E402
import lab07  # noqa: E402


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


standings = load("lab07_standings", "src/lab07/standings/handler.py")
leaderboard = load("lab07_leaderboard", "src/lab07/leaderboard/handler.py")
probe = load("lab07_probe", "src/lab07/db_probe/handler.py")
dax_bench = load("lab07_dax_bench", "src/lab07/dax_bench/handler.py")


def stubbed(service):
    client = boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


class FakeSession:
    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


# ---------------------------------------------------------------- standings function (snapshot only)

TABLE = "courtside-lab07-standings"


@pytest.fixture
def snap(monkeypatch):
    client, stub = stubbed("dynamodb")
    monkeypatch.setattr(standings, "_ddb", client)
    monkeypatch.setattr(standings, "SNAPSHOT_TABLE", TABLE)
    with stub:
        yield stub


def item(body: dict, as_of: str = "2026-11-12T21:40:00Z") -> dict:
    return {"Item": {"snapshot": {"S": "x"}, "as_of": {"S": as_of}, "body": {"S": json.dumps(body)}}}


def test_standings_come_from_the_snapshot_with_as_of(snap):
    snap.add_response("get_item", item({"state": "ready", "standings": [{"rank": 1}]}),
                      {"TableName": TABLE, "Key": {"snapshot": {"S": "standings"}}})
    out = standings.handler({"routeKey": "GET /api/standings"})
    body = json.loads(out["body"])
    assert out["statusCode"] == 200 and body["state"] == "ready"
    assert body["as_of"] == "2026-11-12T21:40:00Z"


def test_no_snapshot_is_a_200_that_says_run_sync(snap):
    snap.add_response("get_item", {}, {"TableName": TABLE, "Key": {"snapshot": {"S": "standings"}}})
    out = standings.handler({"routeKey": "GET /api/standings"})
    body = json.loads(out["body"])
    assert out["statusCode"] == 200 and body["state"] == "no-snapshot"
    assert "lab07.py sync" in body["message"]


def test_team_page_and_unknown_team(snap):
    snap.add_response("get_item", item({"state": "ready", "team": "tide"}),
                      {"TableName": TABLE, "Key": {"snapshot": {"S": "team#tide"}}})
    assert standings.handler({"routeKey": "GET /api/teams/{team}", "pathParameters": {"team": "tide"}})["statusCode"] == 200
    snap.add_response("get_item", {}, {"TableName": TABLE, "Key": {"snapshot": {"S": "team#bears"}}})
    snap.add_response("get_item", item({"state": "ready"}), {"TableName": TABLE, "Key": {"snapshot": {"S": "standings"}}})
    assert standings.handler({"routeKey": "GET /api/teams/{team}", "pathParameters": {"team": "bears"}})["statusCode"] == 404


def test_bad_team_id_is_404_without_a_read(snap):
    out = standings.handler({"routeKey": "GET /api/teams/{team}", "pathParameters": {"team": "drop table"}})
    assert out["statusCode"] == 404


def test_standings_function_never_names_the_database():
    source = (REPO / "src/lab07/standings/handler.py").read_text()
    assert "rds-data" not in source and "CLUSTER_ARN" not in source


def test_rank_rows_games_behind():
    rows = lab07.rank_rows([
        {"team_id": "a", "name": "A", "wins": 4, "losses": 2, "points_for": 1, "points_against": 0},
        {"team_id": "b", "name": "B", "wins": 3, "losses": 3, "points_for": 1, "points_against": 0},
    ])
    assert rows[1]["games_behind"] == 1.0 and rows[0]["pct"] == 0.667


def test_snapshot_items_one_per_page():
    teams = [{"team_id": "tide", "name": "Tide", "short": "TID", "arena": "Harborfront Arena"},
             {"team_id": "comets", "name": "Comets", "short": "COM", "arena": "Starfield Pavilion"}]
    games = [{"game_id": "g001", "date": "2026-11-03", "home_id": "tide", "away_id": "comets",
              "home_score": 100, "away_score": 90, "status": "final"}]
    pages = lab07.team_pages(teams, [], games)
    assert pages["tide"]["wins"] == 1 and pages["comets"]["losses"] == 1
    rows = [{"team_id": "tide", "name": "Tide", "wins": 1, "losses": 0, "points_for": 100, "points_against": 90},
            {"team_id": "comets", "name": "Comets", "wins": 0, "losses": 1, "points_for": 90, "points_against": 100}]
    items = lab07.snapshot_items(rows, pages, "2026-11-12T21:40:00Z")
    assert [i["snapshot"]["S"] for i in items] == ["standings", "team#tide", "team#comets"]
    assert json.loads(items[0]["body"]["S"])["games_counted"] == 1


def test_write_snapshot_puts_each_item():
    ddb, stub = stubbed("dynamodb")
    items = [{"snapshot": {"S": "standings"}, "as_of": {"S": "t"}, "body": {"S": "{}"}}]
    stub.add_response("put_item", {}, {"TableName": TABLE, "Item": items[0]})
    with stub:
        lab07.write_snapshot(FakeSession(dynamodb=ddb), items)
    stub.assert_no_pending_responses()


# ---------------------------------------------------------------- leaderboard (redis-py)

class FakeRedis:
    """Just enough of redis-py's sorted-set API for the handler."""

    def __init__(self):
        self.z = {}

    def pipeline(self):
        outer = self

        class Pipe:
            def __init__(self):
                self.ops = []

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def delete(self, key):
                self.ops.append(lambda: int(outer.z.pop(key, None) is not None))

            def zadd(self, key, mapping):
                def run():
                    board = outer.z.setdefault(key, {})
                    added = sum(1 for m in mapping if m not in board)
                    board.update({m: float(v) for m, v in mapping.items()})
                    return added
                self.ops.append(run)

            def execute(self):
                return [op() for op in self.ops]

        return Pipe()

    def zincrby(self, key, by, member):
        board = self.z.setdefault(key, {})
        board[member] = board.get(member, 0.0) + by
        return board[member]

    def zrevrange(self, key, start, stop, withscores=False):
        ranked = sorted(self.z.get(key, {}).items(), key=lambda kv: -kv[1])
        return ranked[start:stop + 1]


def test_leaderboard_without_vendored_client_says_what_to_run(monkeypatch):
    monkeypatch.setattr(leaderboard, "r", None)
    out = leaderboard.handler({"op": "top"})
    assert out["ok"] is False and "pip install --target src/lab07/leaderboard/vendor redis" in out["error"]


def test_leaderboard_load_bump_top(monkeypatch):
    monkeypatch.setattr(leaderboard, "r", FakeRedis())
    assert leaderboard.handler({"op": "load", "points": {"A": 10, "B": 7, "C": 12}}) == {"ok": True, "op": "load", "added": 3}
    assert leaderboard.handler({"op": "bump", "player": "B", "by": 6})["points"] == 13.0
    top = leaderboard.handler({"op": "top", "n": 2})["top"]
    assert [t["player"] for t in top] == ["B", "C"]
    assert leaderboard.handler({"op": "nope"})["ok"] is False


def test_probe_rejects_unknown_target():
    assert probe.handler({"target": "nowhere"})["ok"] is False


# ---------------------------------------------------------------- tools/lab07.py

def test_archive_has_ten_seasons_with_unique_ids():
    items = lab07.archive_games()
    assert len(items) == 240
    assert len({i["game_id"] for i in items}) == 240
    assert sum(1 for i in items if i["date"] == "2026-11-06") == 2


def test_expected_standings_counts_only_finals():
    games = [dict(g, status="scheduled", home_score=0, away_score=0) for g in gamesim.schedule()]
    games[0].update(status="final", home_score=100, away_score=90)
    rec = lab07.expected_standings(games)
    assert rec[games[0]["home"]] == (1, 0) and rec[games[0]["away"]] == (0, 1)
    assert sum(w for w, _ in rec.values()) == 1


def test_recovery_window():
    assert lab07.recovery_window([(0, True), (1, True)]) is None
    assert lab07.recovery_window([(0, True), (5, False), (9, False), (12, True)]) == (5, 12)
    assert lab07.recovery_window([(0, True), (5, False)]) == (5, None)


def test_slowest_ok():
    assert lab07.slowest_ok([]) is None
    assert lab07.slowest_ok([(0, False, 9.0)]) is None
    assert lab07.slowest_ok([(0, True, 0.1), (31, True, 2.6), (32, False, 5.0), (33, True, 0.2)]) == (31, 2.6)


def test_add_index_creates_only_when_missing():
    ddb, stub = stubbed("dynamodb")
    table = {"TableName": lab07.GAMES_TABLE, "TableStatus": "ACTIVE"}
    stub.add_response("describe_table", {"Table": table}, {"TableName": lab07.GAMES_TABLE})
    stub.add_response("update_table", {"TableDescription": table})
    with stub:
        assert lab07.add_index(FakeSession(dynamodb=ddb), wait=False, say=lambda s: None) == "CREATING"
    ddb, stub = stubbed("dynamodb")
    active = dict(table, GlobalSecondaryIndexes=[{"IndexName": "by-date", "IndexStatus": "ACTIVE"}])
    stub.add_response("describe_table", {"Table": active}, {"TableName": lab07.GAMES_TABLE})
    with stub:
        assert lab07.add_index(FakeSession(dynamodb=ddb), wait=False, say=lambda s: None) == "ACTIVE"


def test_data_call_waits_while_resuming(monkeypatch):
    client, stub = stubbed("rds-data")
    monkeypatch.setattr(lab07.time, "sleep", lambda s: None)
    refs = {"resourceArn": "arn:aws:rds:us-west-2:111122223333:cluster:courtside-league",
            "secretArn": "arn:aws:secretsmanager:us-west-2:111122223333:secret:x", "database": "league"}
    stub.add_client_error("execute_statement", service_error_code="DatabaseResumingException", http_status_code=400)
    stub.add_response("execute_statement", {"numberOfRecordsUpdated": 0})
    said = []
    with stub:
        out = lab07.data_call(None, refs, client.execute_statement, say=said.append, sql="SELECT 1")
    assert out["numberOfRecordsUpdated"] == 0
    assert any("waking" in s for s in said)


def test_writer_and_members():
    cluster = {"DBClusterMembers": [{"DBInstanceIdentifier": "courtside-league-b", "IsClusterWriter": True},
                                    {"DBInstanceIdentifier": "courtside-league-a", "IsClusterWriter": False}]}
    assert lab07.writer_of(cluster) == "courtside-league-b"
    assert lab07.members_of(cluster) == ["courtside-league-a", "courtside-league-b"]


def test_is_paused():
    assert lab07.is_paused([]) is None
    assert lab07.is_paused([(1, 0.5), (2, 0.0)]) is True
    assert lab07.is_paused([(1, 0.0), (2, 0.5)]) is False


def test_help_works_without_credentials(capsys):
    with pytest.raises(SystemExit) as exc:
        lab07.build_parser().parse_args(["--help"])
    assert exc.value.code == 0


def test_games_behind_never_negative_with_unequal_games_played():
    rows = lab07.rank_rows([
        {"team_id": "a", "name": "A", "wins": 5, "losses": 1, "points_for": 1, "points_against": 0},
        {"team_id": "b", "name": "B", "wins": 1, "losses": 0, "points_for": 1, "points_against": 0},
        {"team_id": "c", "name": "C", "wins": 1, "losses": 3, "points_for": 1, "points_against": 0},
    ])
    assert [r["games_behind"] for r in rows] == [0.0, 1.5, 3.0]


def test_a_tie_counts_for_nobody_in_the_check_and_the_team_pages():
    games = [dict(g, status="scheduled", home_score=0, away_score=0) for g in gamesim.schedule()]
    games[0].update(status="final", home_score=100, away_score=100)
    assert sum(w + lo for w, lo in lab07.expected_standings(games).values()) == 0
    rows = [{"game_id": g["game_id"], "date": g["date"], "home_id": g["home"], "away_id": g["away"],
             "home_score": g["home_score"], "away_score": g["away_score"], "status": g["status"]} for g in games]
    teams = [{"team_id": t, "name": t, "short": t[:3], "arena": "x"} for t in gamesim.TEAM_IDS]
    pages = lab07.team_pages(teams, [], rows)
    assert all(p["wins"] == 0 and p["losses"] == 0 for p in pages.values())


def test_restore_time_stays_inside_the_window():
    from datetime import datetime, timedelta, timezone
    now = datetime(2026, 12, 2, 19, 45, tzinfo=timezone.utc)
    earliest = datetime(2026, 12, 2, 0, 30, tzinfo=timezone.utc)
    paused = datetime(2026, 12, 2, 3, 55, tzinfo=timezone.utc)        # window frozen at the pause
    assert lab07.restore_time(now, 10, earliest, now) == (now - timedelta(minutes=10), None)
    when, note = lab07.restore_time(now, 10, earliest, paused)
    assert when == paused and "paused" in note
    when, note = lab07.restore_time(now, 2000, earliest, paused)
    assert when == earliest and "earliest" in note


class FakeDynamo:
    """GetItem/Scan with the shape the DAX benchmark uses; DAX's client has the same methods."""

    def __init__(self):
        self.reads = []

    def scan(self, **kw):
        return {"Items": [{"game_id": {"S": f"g{i}"}} for i in range(kw["Limit"])]}

    def get_item(self, **kw):
        self.reads.append((kw["Key"]["game_id"]["S"], kw.get("ConsistentRead")))
        return {"Item": kw["Key"]}


def test_dax_bench_times_both_paths(monkeypatch):
    direct, dax = FakeDynamo(), FakeDynamo()
    monkeypatch.setattr(dax_bench, "AmazonDaxClient", object)
    monkeypatch.setattr(dax_bench, "_ddb", direct)
    monkeypatch.setattr(dax_bench, "_dax", dax)
    r = dax_bench.handler({"keys": 4, "rounds": 3, "consistent": True})
    assert r["ok"] and r["keys"] == 4 and r["consistent_read"] is True
    assert r["direct_ms"]["calls"] == 12 and r["dax_first_pass_ms"]["calls"] == 4 and r["dax_repeat_ms"]["calls"] == 12
    assert all(c is True for _, c in direct.reads[1:]) and all(c is True for _, c in dax.reads[1:])


def test_dax_bench_without_vendored_client_says_what_to_run(monkeypatch):
    monkeypatch.setattr(dax_bench, "AmazonDaxClient", None)
    r = dax_bench.handler({})
    assert r["ok"] is False and "pip install --target" in r["error"]


def test_bench_lines_table():
    stats = {"calls": 250, "p50": 2.04, "p90": 2.4, "p99": 4.46}
    lines = lab07.bench_lines({"keys": 50, "rounds": 5, "consistent_read": False, "direct_ms": stats,
                               "dax_first_pass_ms": stats, "dax_repeat_ms": stats,
                               "first_call_ms": {"direct": 6.2, "dax": 1541.3}})
    assert lines[0] == "GetItem on 50 games, 5 rounds, eventually consistent reads"
    assert "2.04 ms" in lines[4] and lines[4].strip().startswith("DAX, repeat")
    assert "1541.3" in lines[5]
