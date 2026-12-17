#!/usr/bin/env python3
"""lab07: the league database (Aurora Serverless v2 that pauses itself), standings, DynamoDB indexes, RDS Proxy.

    python tools/lab07.py env                        export lines for the page's shell variables
    python tools/lab07.py games                      load ten seasons of schedule into the DynamoDB games table
    python tools/lab07.py sync                       schema, teams, players and every game from the scoreboard, into Aurora
    python tools/lab07.py standings                  what GET /api/standings serves (the snapshot) and how old it is
    python tools/lab07.py paused [--minutes N]       per-minute capacity of each instance: 0 means paused
    python tools/lab07.py load --target proxy|cluster|reader [--failover-after S]
    python tools/lab07.py failback                   make courtside-league-a the writer again (before destroying Session-Proxy)
    python tools/lab07.py check dynamo|league|standings|proxy|all
    python tools/lab07.py catchup                    worked-answer by-hand steps (idempotent)
    python tools/lab07.py leaderboard load|top|bump                           stretch (Session-Cache)
    python tools/lab07.py dax-bench [--consistent]                            stretch (Session-Dax): GetItem direct vs DAX
    python tools/lab07.py storm --target cluster|proxy [--connections N]     stretch
    python tools/lab07.py pitr                       stretch: restore the cluster to a point in time (storage only)
    python tools/lab07.py cleanup                    delete what the stretch parts made outside CloudFormation

``sync`` talks to Aurora through the RDS Data API with your own credentials. It
loads the league, then computes the standings and every team page in SQL and
writes them to the snapshot table, which is all the public routes ever read. If the database is paused, the first call
starts it and fails with ``DatabaseResumingException``; ``sync`` says so and
retries every five seconds for up to two minutes. It is idempotent (``CREATE
TABLE IF NOT EXISTS`` and ``INSERT … ON CONFLICT DO UPDATE``), and it publishes
no parameter: the stack publishes every ``league/…`` parameter. Run it again after
games finish to refresh the standings; ``catchup`` runs it too.

``load`` invokes the probe function in Session-Proxy at a fixed rate and prints
one line per second: how many calls succeeded, how many failed, and which
instance answered. With ``--failover-after S`` it starts a failover of the
cluster itself after S seconds (``rds:FailoverDBCluster`` to the current reader),
which is the same call as ``aws rds failover-db-cluster``.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gamesim  # noqa: E402
import labkit  # noqa: E402
from labkit import Checklist, ClientError, bold, dim, error_code, green, red, yellow  # noqa: E402

LEAGUE_STACK = "Courtside-League"
PROXY_STACK = "Session-Proxy"
CACHE_STACK = "Session-Cache"
DAX_STACK = "Session-Dax"
CLUSTER = "courtside-league"
INSTANCE_A = "courtside-league-a"
INSTANCE_B = "courtside-league-b"
DATABASE = "league"
AUTO_PAUSE_SECONDS = 300
STANDINGS_FN = "courtside-lab07-standings"
PROBE_FN = "courtside-lab07-db-probe"
LEADERBOARD_FN = "courtside-lab07-leaderboard"
DAX_BENCH_FN = "courtside-lab07-dax-bench"
PROXY = "courtside-league-proxy"
GAMES_TABLE = "courtside-lab07-games"
SNAPSHOT_TABLE = "courtside-lab07-standings"
SEASON = gamesim.SEASON_NAME
INDEX = "by-date"
ARCHIVE_SEASONS = 10
PITR_CLUSTER = "courtside-league-pitr"
LSI_TRY_TABLE = "courtside-lab07-lsi-try"
WAKE_CODES = ("DatabaseResumingException", "DatabaseUnavailableException")
WAKE_WAIT_S = 120

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS teams (
         team_id text PRIMARY KEY, name text NOT NULL, short text NOT NULL, arena text NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS players (
         player_id text PRIMARY KEY, team_id text NOT NULL REFERENCES teams,
         name text NOT NULL, number int NOT NULL, position text NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS games (
         game_id text PRIMARY KEY, game_date date NOT NULL,
         home_id text NOT NULL REFERENCES teams, away_id text NOT NULL REFERENCES teams,
         home_score int NOT NULL DEFAULT 0, away_score int NOT NULL DEFAULT 0,
         status text NOT NULL, updated_at timestamptz)""",
    """CREATE TABLE IF NOT EXISTS heartbeat (
         id bigserial PRIMARY KEY, via text NOT NULL, written_at timestamptz NOT NULL DEFAULT now())""",
]
UPSERT_TEAM = """INSERT INTO teams (team_id, name, short, arena) VALUES (:id, :name, :short, :arena)
  ON CONFLICT (team_id) DO UPDATE SET name = EXCLUDED.name, short = EXCLUDED.short, arena = EXCLUDED.arena"""
UPSERT_PLAYER = """INSERT INTO players (player_id, team_id, name, number, position)
  VALUES (:id, :team, :name, :number, :position)
  ON CONFLICT (player_id) DO UPDATE SET team_id = EXCLUDED.team_id, name = EXCLUDED.name,
    number = EXCLUDED.number, position = EXCLUDED.position"""
UPSERT_GAME = """INSERT INTO games (game_id, game_date, home_id, away_id, home_score, away_score, status, updated_at)
  VALUES (:id, CAST(:gdate AS date), :home, :away, :hs, :vs, :st, CAST(:updated AS timestamptz))
  ON CONFLICT (game_id) DO UPDATE SET game_date = EXCLUDED.game_date, home_id = EXCLUDED.home_id,
    away_id = EXCLUDED.away_id, home_score = EXCLUDED.home_score, away_score = EXCLUDED.away_score,
    status = EXCLUDED.status, updated_at = EXCLUDED.updated_at"""


# ---------------------------------------------------------------- the snapshot queries

STANDINGS_SQL = """
WITH results AS (
  SELECT home_id AS team_id, (home_score > away_score)::int AS win, home_score AS pf, away_score AS pa
    FROM games WHERE status = 'final' AND home_score <> away_score
  UNION ALL
  SELECT away_id, (away_score > home_score)::int, away_score, home_score
    FROM games WHERE status = 'final' AND home_score <> away_score
)
SELECT t.team_id, t.name,
       COALESCE(SUM(r.win), 0)::int AS wins,
       (COUNT(r.win) - COALESCE(SUM(r.win), 0))::int AS losses,
       COALESCE(SUM(r.pf), 0)::int AS points_for,
       COALESCE(SUM(r.pa), 0)::int AS points_against
  FROM teams t LEFT JOIN results r ON r.team_id = t.team_id
 GROUP BY t.team_id, t.name
 ORDER BY COALESCE(SUM(r.win), 0) * 2 - COUNT(r.win) DESC, wins DESC,
          COALESCE(SUM(r.pf), 0) - COALESCE(SUM(r.pa), 0) DESC, t.team_id"""
TEAMS_SQL = "SELECT team_id, name, short, arena FROM teams ORDER BY team_id"
ROSTERS_SQL = "SELECT player_id, team_id, name, number, position FROM players ORDER BY team_id, number"
GAMES_SQL = """SELECT game_id, game_date::text AS date, home_id, away_id, home_score, away_score, status
  FROM games ORDER BY game_date, game_id"""


# ---------------------------------------------------------------- small helpers

def http_json(url: str, timeout: float = 15.0) -> tuple:
    """GET ``url``; return ``(status, parsed JSON or None)``. Status 0 when nothing answered."""
    try:
        req = urllib.request.Request(url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body, status = r.read(), r.status
    except urllib.error.HTTPError as err:
        body, status = err.read(), err.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None
    try:
        return status, json.loads(body.decode() or "null")
    except ValueError:
        return status, None


def optional_outputs(session, stack: str) -> Optional[dict]:
    """Outputs of ``stack``, or None when it is not deployed or not in a usable state."""
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"]
    except ClientError as err:
        if error_code(err) == "ValidationError":
            return None
        raise
    if stacks[0]["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE"):
        return None
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def describe_cluster(session, cluster: str = CLUSTER) -> Optional[dict]:
    try:
        return session.client("rds").describe_db_clusters(DBClusterIdentifier=cluster)["DBClusters"][0]
    except ClientError as err:
        if error_code(err) == "DBClusterNotFoundFault":
            return None
        raise


def writer_of(cluster: dict) -> Optional[str]:
    for m in cluster.get("DBClusterMembers", []):
        if m.get("IsClusterWriter"):
            return m["DBInstanceIdentifier"]
    return None


def members_of(cluster: dict) -> list:
    return sorted(m["DBInstanceIdentifier"] for m in cluster.get("DBClusterMembers", []))


def league_refs(session) -> dict:
    """The cluster ARN and secret ARN the Data API needs, from the platform parameters."""
    return {
        "resourceArn": labkit.platform_param(session, "league/cluster-arn"),
        "secretArn": labkit.platform_param(session, "league/secret-arn"),
        "database": labkit.platform_param(session, "league/database"),
    }


def p_str(name: str, value: Optional[str]) -> dict:
    return {"name": name, "value": {"isNull": True} if value is None else {"stringValue": str(value)}}


def p_int(name: str, value: int) -> dict:
    return {"name": name, "value": {"longValue": int(value)}}


def data_call(session, refs: dict, fn: Callable[..., dict], say: Callable[[str], None] = print, **kwargs) -> dict:
    """Call an rds-data operation, waiting (bounded) while a paused database resumes."""
    deadline = time.monotonic() + WAKE_WAIT_S
    started = time.monotonic()
    told = False
    while True:
        try:
            return fn(**refs, **kwargs)
        except ClientError as err:
            if error_code(err) not in WAKE_CODES or time.monotonic() > deadline:
                raise
            if not told:
                say(yellow("  waking the database") + dim(f"  ({error_code(err)}: the call itself starts the resume)"))
                told = True
            time.sleep(5)
            say(dim(f"    still waking … {time.monotonic() - started:.0f} s"))


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    env = {
        "API_URL": labkit.api_url(session),
        "LEAGUE_CLUSTER": CLUSTER,
        "INSTANCE_A": INSTANCE_A,
        "INSTANCE_B": INSTANCE_B,
        "CLUSTER_ARN": labkit.platform_param(session, "league/cluster-arn", default=None),
        "SECRET_ARN": labkit.platform_param(session, "league/secret-arn", default=None),
        "DB_NAME": labkit.platform_param(session, "league/database", default=None),
        "GAMES_TABLE": GAMES_TABLE,
        "SNAPSHOT_TABLE": SNAPSHOT_TABLE,
        "STANDINGS_FN": STANDINGS_FN,
    }
    proxy = optional_outputs(session, PROXY_STACK)
    if proxy:
        env["PROBE_FN"] = proxy.get("ProbeFunction")
        env["PROXY_ENDPOINT"] = proxy.get("ProxyEndpoint")
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- DynamoDB games archive

def archive_games(seasons: int = ARCHIVE_SEASONS) -> list:
    """Ten seasons of schedule (the 2026-27 season and the nine before it), one item per game.

    Ids are ``<start year>-g001`` …; ``date`` is the game date. Every season starts on 3 November.
    """
    items = []
    last = gamesim.SEASON_START.year
    for year in range(last - seasons + 1, last + 1):
        for g in gamesim.schedule(date(year, 11, 3)):
            items.append({
                "game_id": f"{year}-{g['game_id']}", "season": f"{year}-{str(year + 1)[-2:]}",
                "date": g["date"], "tipoff": g["tipoff"], "home": g["home"], "away": g["away"],
                "arena": gamesim.TEAMS[g["home"]]["arena"],
            })
    return items


def table_status(session) -> Optional[dict]:
    try:
        return session.client("dynamodb").describe_table(TableName=GAMES_TABLE)["Table"]
    except ClientError as err:
        if error_code(err) == "ResourceNotFoundException":
            return None
        raise


def index_status(table: Optional[dict]) -> Optional[str]:
    for gsi in (table or {}).get("GlobalSecondaryIndexes", []) or []:
        if gsi["IndexName"] == INDEX:
            return gsi.get("IndexStatus")
    return None


def load_games(session, seasons: int = ARCHIVE_SEASONS, say: Callable[[str], None] = print) -> int:
    """Write the archive with plain puts: the same item twice is the same item, so this is idempotent."""
    if table_status(session) is None:
        labkit.die(f"Table {GAMES_TABLE} does not exist. Deploy {LEAGUE_STACK} first.")
    ddb = session.client("dynamodb")
    items = archive_games(seasons)
    for i in range(0, len(items), 25):
        batch = [{"PutRequest": {"Item": {k: {"S": str(v)} for k, v in it.items()}}} for it in items[i:i + 25]]
        pending = {GAMES_TABLE: batch}
        for _ in range(8):
            left = ddb.batch_write_item(RequestItems=pending).get("UnprocessedItems") or {}
            if not left:
                break
            pending = left
            time.sleep(0.5)
    say(f"  wrote {len(items)} games ({seasons} seasons) to {GAMES_TABLE}")
    return len(items)


def cmd_games(args) -> int:
    session = labkit.session_from_args(args)
    print(bold(f"Loading the games archive into {GAMES_TABLE}"))
    load_games(session, args.seasons)
    return 0


def add_index(session, wait: bool = True, say: Callable[[str], None] = print) -> str:
    """The worked answer to the missing-index break: the by-date GSI, created only when it is missing."""
    table = table_status(session)
    status = index_status(table)
    if status is None:
        session.client("dynamodb").update_table(
            TableName=GAMES_TABLE,
            AttributeDefinitions=[{"AttributeName": "date", "AttributeType": "S"},
                                  {"AttributeName": "game_id", "AttributeType": "S"}],
            GlobalSecondaryIndexUpdates=[{"Create": {
                "IndexName": INDEX,
                "KeySchema": [{"AttributeName": "date", "KeyType": "HASH"},
                              {"AttributeName": "game_id", "KeyType": "RANGE"}],
                "Projection": {"ProjectionType": "ALL"},
            }}],
        )
        say(f"  creating index {INDEX} on {GAMES_TABLE}")
        status = "CREATING"
    else:
        say(f"  index {INDEX} already exists ({status})")
    if wait and status != "ACTIVE":
        got = labkit.wait_until(lambda: index_status(table_status(session)) == "ACTIVE", timeout=900, interval=10,
                                message=f"index {INDEX} to become ACTIVE")
        status = "ACTIVE" if got else index_status(table_status(session)) or "missing"
    return status


# ---------------------------------------------------------------- sync (Aurora through the Data API)

def scoreboard_games(session) -> list:
    """Every game the platform's scoreboard knows (GET /api/scores), ordered by date then id."""
    status, body = http_json(labkit.api_url(session) + "/api/scores")
    if status != 200 or not isinstance(body, dict):
        labkit.die(f"GET /api/scores answered HTTP {status}. Lab 0's Courtside-Scores must be deployed and seeded "
                   "(python tools/courtside.py ready 07).")
    return body.get("games", [])


def game_params(g: dict) -> list:
    return [p_str("id", g["game_id"]), p_str("gdate", g["date"]), p_str("home", g["home"]), p_str("away", g["away"]),
            p_int("hs", g.get("home_score") or 0), p_int("vs", g.get("away_score") or 0),
            p_str("st", g.get("status") or "scheduled"), p_str("updated", g.get("updated_at"))]


def rank_rows(rows: list) -> list:
    """Add rank, winning percentage and games behind the leader to the SQL rows.

    The SQL orders by wins minus losses, so the first row is the leader in the games-behind
    sense, and games behind (half the gap in wins minus losses) is never negative even when
    teams have played different numbers of games.
    """
    out = []
    if not rows:
        return out
    best = max(int(r["wins"]) - int(r["losses"]) for r in rows)
    for i, r in enumerate(rows, start=1):
        wins, losses = int(r["wins"]), int(r["losses"])
        played = wins + losses
        out.append({
            "rank": i, "team": r["team_id"], "name": r["name"], "wins": wins, "losses": losses,
            "pct": round(wins / played, 3) if played else 0.0,
            "games_behind": (best - (wins - losses)) / 2,
            "points_for": int(r["points_for"]), "points_against": int(r["points_against"]),
        })
    return out


def team_pages(teams: list, players: list, games: list) -> dict:
    """``{team_id: page}`` from the SQL rows: roster, every game from that team's side, the record."""
    pages = {}
    for t in teams:
        tid = t["team_id"]
        wins = losses = 0
        mine_games = []
        for g in games:
            if tid not in (g["home_id"], g["away_id"]):
                continue
            home = g["home_id"] == tid
            mine, theirs = (g["home_score"], g["away_score"]) if home else (g["away_score"], g["home_score"])
            result = None
            if g["status"] == "final" and mine != theirs:
                result = "W" if mine > theirs else "L"
                wins += result == "W"
                losses += result == "L"
            mine_games.append({"game_id": g["game_id"], "date": g["date"], "home": home,
                               "opponent": g["away_id"] if home else g["home_id"], "score_for": mine,
                               "score_against": theirs, "status": g["status"], "result": result})
        roster = [{"id": p["player_id"], "name": p["name"], "number": p["number"], "position": p["position"]}
                  for p in players if p["team_id"] == tid]
        pages[tid] = {"state": "ready", "team": tid, "name": t["name"], "short": t["short"], "arena": t["arena"],
                      "wins": wins, "losses": losses, "roster": roster, "games": mine_games}
    return pages


def snapshot_items(standings_rows: list, pages: dict, as_of: str) -> list:
    """The snapshot table's items: one for the standings, one per team page. ``body`` is the API response."""
    ranked = rank_rows(standings_rows)
    standings_body = {"state": "ready", "season": SEASON, "source": "snapshot of the league database",
                      "games_counted": sum(r["wins"] for r in ranked), "standings": ranked}
    items = [("standings", standings_body)] + [(f"team#{tid}", page) for tid, page in pages.items()]
    return [{"snapshot": {"S": key}, "as_of": {"S": as_of}, "body": {"S": json.dumps(body)}} for key, body in items]


def write_snapshot(session, items: list) -> None:
    ddb = session.client("dynamodb")
    for item in items:
        ddb.put_item(TableName=SNAPSHOT_TABLE, Item=item)


def rows(session, refs: dict, rds_data, sql: str, say: Callable[[str], None]) -> list:
    out = data_call(session, refs, rds_data.execute_statement, say=say, sql=sql, formatRecordsAs="JSON")
    return json.loads(out.get("formattedRecords") or "[]")


def sync(session, say: Callable[[str], None] = print) -> dict:
    """Load the league into Aurora, then compute the standings and team pages in SQL and store them as a snapshot."""
    refs = league_refs(session)
    rds_data = session.client("rds-data")
    for sql in SCHEMA:
        data_call(session, refs, rds_data.execute_statement, say=say, sql=sql)
    say("  schema: teams, players, games, heartbeat")
    teams = [[p_str("id", t["id"]), p_str("name", t["name"]), p_str("short", t["short"]), p_str("arena", t["arena"])]
             for t in gamesim.TEAMS.values()]
    data_call(session, refs, rds_data.batch_execute_statement, say=say, sql=UPSERT_TEAM, parameterSets=teams)
    players = [[p_str("id", p["id"]), p_str("team", t["id"]), p_str("name", p["name"]), p_int("number", p["number"]),
                p_str("position", p["position"])] for t in gamesim.TEAMS.values() for p in t["roster"]]
    data_call(session, refs, rds_data.batch_execute_statement, say=say, sql=UPSERT_PLAYER, parameterSets=players)
    say(f"  {len(teams)} teams, {len(players)} players")
    games = scoreboard_games(session)
    if games:
        data_call(session, refs, rds_data.batch_execute_statement, say=say, sql=UPSERT_GAME,
                  parameterSets=[game_params(g) for g in games])
    finals = sum(1 for g in games if g.get("status") == "final")
    say(f"  {len(games)} games from the scoreboard, {finals} of them final")

    as_of = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pages = team_pages(rows(session, refs, rds_data, TEAMS_SQL, say), rows(session, refs, rds_data, ROSTERS_SQL, say),
                       rows(session, refs, rds_data, GAMES_SQL, say))
    items = snapshot_items(rows(session, refs, rds_data, STANDINGS_SQL, say), pages, as_of)
    write_snapshot(session, items)
    say(f"  snapshot: standings and {len(pages)} team pages written to {SNAPSHOT_TABLE}, as of {as_of}")
    return {"teams": len(teams), "players": len(players), "games": len(games), "finals": finals, "as_of": as_of}


def cmd_sync(args) -> int:
    session = labkit.session_from_args(args)
    print(bold("Syncing the league database from the scoreboard (through the Data API)"))
    sync(session)
    print(green("Done.") + dim("  Run it again whenever games finish; it only ever upserts."))
    return 0


# ---------------------------------------------------------------- standings and pausing

def expected_standings(games: list) -> dict:
    """``{team: (wins, losses)}`` from final games, the same rule the SQL uses (ties count for nobody)."""
    record = {t: [0, 0] for t in gamesim.TEAM_IDS}
    for g in games:
        if g.get("status") != "final" or (g.get("home_score") or 0) == (g.get("away_score") or 0):
            continue  # a tie (only possible through a hand-written score) counts for nobody, as in the SQL
        home_won = (g.get("home_score") or 0) > (g.get("away_score") or 0)
        winner, loser = (g["home"], g["away"]) if home_won else (g["away"], g["home"])
        record.setdefault(winner, [0, 0])[0] += 1
        record.setdefault(loser, [0, 0])[1] += 1
    return {t: tuple(v) for t, v in record.items()}


def cmd_standings(args) -> int:
    """What the public route serves: the snapshot, and how old it is. It never wakes the database."""
    session = labkit.session_from_args(args)
    url = labkit.api_url(session) + "/api/standings"
    print(bold(f"GET {url}"))
    t0 = time.monotonic()
    status, body = http_json(url)
    took = (time.monotonic() - t0) * 1000
    state = (body or {}).get("state") if isinstance(body, dict) else None
    print(f"  HTTP {status}  state={state}  as_of={(body or {}).get('as_of') if isinstance(body, dict) else None}"
          f"  ({took:.0f} ms)")
    if status != 200:
        return 1
    if state == "no-snapshot":
        print(yellow("  No snapshot yet: python tools/lab07.py sync"))
        return 0
    for r in body.get("standings", []):
        print(f"     {r['rank']}  {r['name']:<9} {r['wins']:>2}-{r['losses']:<2}  GB {r['games_behind']}")
    return 0


def capacity_points(session, instance: str, minutes: int) -> list:
    """``[(time, max ACU)]`` per minute from CloudWatch ``ServerlessDatabaseCapacity``."""
    end = datetime.now(timezone.utc)
    got = session.client("cloudwatch").get_metric_statistics(
        Namespace="AWS/RDS", MetricName="ServerlessDatabaseCapacity",
        Dimensions=[{"Name": "DBInstanceIdentifier", "Value": instance}],
        StartTime=end - timedelta(minutes=minutes), EndTime=end, Period=60, Statistics=["Maximum"])
    return sorted((p["Timestamp"], p["Maximum"]) for p in got.get("Datapoints", []))


def is_paused(points: list) -> Optional[bool]:
    """Paused when the last minute's maximum capacity is zero; None when there are no points yet."""
    if not points:
        return None
    return points[-1][1] == 0


def cmd_paused(args) -> int:
    session = labkit.session_from_args(args)
    cluster = describe_cluster(session)
    if cluster is None:
        labkit.die(f"Cluster {CLUSTER} does not exist. Deploy {LEAGUE_STACK} first.")
    print(bold(f"Capacity of each instance in {CLUSTER}, last {args.minutes} minutes (ACUs, max per minute; 0 = paused)"))
    for inst in members_of(cluster):
        points = capacity_points(session, inst, args.minutes)
        line = " ".join(f"{v:g}" for _, v in points) or "(no data yet)"
        state = {True: green("paused now"), False: yellow("awake"), None: dim("unknown")}[is_paused(points)]
        print(f"  {inst:<20} {state}   {line}")
    print(dim(f"  Pauses after {AUTO_PAUSE_SECONDS // 60} idle minutes; after an administrative change Aurora waits "
              "at least 20 minutes. A proxy, an open connection or a Data API call every few minutes keeps it awake."))
    return 0


# ---------------------------------------------------------------- the failover experiment

def invoke_probe(session, target: str, op: str) -> dict:
    lam = session.client("lambda")
    resp = lam.invoke(FunctionName=PROBE_FN, Payload=json.dumps({"target": target, "op": op}).encode())
    payload = json.loads(resp["Payload"].read() or b"{}")
    if resp.get("FunctionError"):
        return {"ok": False, "error": f"function error: {payload.get('errorMessage', payload)}"[:200], "instance": None}
    return payload


def recovery_window(rows: list) -> Optional[tuple]:
    """``(first error at, first success after the last error at)`` in seconds, from ``[(t, ok)]``; None without errors."""
    errors = [t for t, ok in rows if not ok]
    if not errors:
        return None
    later = [t for t, ok in rows if ok and t > errors[-1]]
    return errors[0], (later[0] if later else None)


def slowest_ok(rows: list) -> Optional[tuple]:
    """``(scheduled at, seconds)`` of the slowest successful call, from ``[(t, ok, wall_s)]``; None without successes.

    During a failover through a proxy, calls are held rather than failed, so errors alone understate the
    trouble: the slowest successful call shows how long a client waited.
    """
    ok = [(t, s) for t, good, s in rows if good]
    return max(ok, key=lambda x: x[1]) if ok else None


def cmd_load(args) -> int:
    session = labkit.session_from_args(args)
    if not optional_outputs(session, PROXY_STACK):
        labkit.die(f"{PROXY_STACK} is not deployed. Part 3 deploys it.")
    rps = max(0.5, min(args.rps, 10.0))
    duration = max(10.0, min(args.duration, 300.0))
    print(bold(f"{args.op} through {args.target} at {rps:g}/s for {duration:g} s") +
          (dim(f"  (failover after {args.failover_after:g} s)") if args.failover_after else ""))
    rows: list = []
    lock = threading.Lock()
    started = time.monotonic()

    def one(t_sched: float) -> None:
        sent = time.monotonic()
        r = invoke_probe(session, args.target, args.op)
        wall = time.monotonic() - sent
        with lock:
            rows.append((t_sched, bool(r.get("ok")), r.get("instance"), r.get("error"), r.get("ms"), wall))

    failover_done = threading.Event()

    def failover() -> None:
        cluster = describe_cluster(session)
        writer = writer_of(cluster)
        target = next((m for m in members_of(cluster) if m != writer), None)
        if not target:
            print(red("  no reader to fail over to"))
            return
        session.client("rds").failover_db_cluster(DBClusterIdentifier=CLUSTER, TargetDBInstanceIdentifier=target)
        print(yellow(f"  >>> failover started at {time.monotonic() - started:.0f} s: {writer} -> {target}"))
        failover_done.set()

    printed = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        n = 0
        while True:
            now = time.monotonic() - started
            if now >= duration:
                break
            if args.failover_after and not failover_done.is_set() and now >= args.failover_after:
                failover_done.set()
                pool.submit(failover)
            due = n / rps
            if now >= due:
                pool.submit(one, due)
                n += 1
            second = int(now)
            if second > printed:
                with lock:
                    window = [r for r in rows if printed - 1 <= r[0] < printed]
                if window:
                    ok = sum(1 for r in window if r[1])
                    bad = len(window) - ok
                    inst = ",".join(sorted({r[2] for r in window if r[2]})) or "-"
                    err = next((r[3] for r in window if r[3]), "")
                    mark = red(f"{bad} failed") if bad else green("ok")
                    print(f"  {printed - 1:4d} s  {ok} ok  {mark:<10}  {inst}  {dim(err[:70]) if err else ''}")
                printed = second
            time.sleep(0.02)
    rows.sort()
    total = len(rows)
    failed = sum(1 for r in rows if not r[1])
    print()
    print(bold("Summary") + f"  {total} calls, {failed} failed ({(failed / total * 100) if total else 0:.0f}%)")
    window = recovery_window([(r[0], r[1]) for r in rows])
    if window:
        first, back = window
        print(f"  first error at {first:.0f} s; " +
              (f"steady again from {back:.0f} s: about {back - first:.0f} s of trouble" if back is not None
               else "no success after the last error"))
        kinds = Counter((r[3] or "").split(":")[0] for r in rows if not r[1])
        print("  errors: " + ", ".join(f"{k} x{v}" for k, v in kinds.most_common(4)))
    else:
        print(green("  no errors at all"))
    slow = slowest_ok([(r[0], r[1], r[5]) for r in rows])
    if slow:
        print(f"  slowest successful call: {slow[1]:.1f} s (sent at {slow[0]:.0f} s)")
    before = [r[2] for r in rows[:5] if r[2]]
    after = [r[2] for r in rows[-5:] if r[2]]
    print(f"  answered by: {before[0] if before else '?'} at the start, {after[-1] if after else '?'} at the end")
    return 0


def cmd_failback(args) -> int:
    session = labkit.session_from_args(args)
    cluster = describe_cluster(session)
    if cluster is None:
        labkit.die(f"Cluster {CLUSTER} does not exist.")
    writer = writer_of(cluster)
    print(bold(f"Writer now: {writer}"))
    if writer == INSTANCE_A:
        print(green(f"{INSTANCE_A} is already the writer. Nothing to do."))
        return 0
    if INSTANCE_A not in members_of(cluster):
        labkit.die(f"{INSTANCE_A} is not in the cluster. Deploy {LEAGUE_STACK} again.")
    labkit.wait_until(lambda: (describe_cluster(session) or {}).get("Status") == "available", timeout=600,
                      interval=10, message="the cluster to be available")
    session.client("rds").failover_db_cluster(DBClusterIdentifier=CLUSTER, TargetDBInstanceIdentifier=INSTANCE_A)
    got = labkit.wait_until(lambda: writer_of(describe_cluster(session) or {}) == INSTANCE_A, timeout=600,
                            interval=10, message=f"{INSTANCE_A} to become the writer")
    print((green if got else red)(f"Writer: {writer_of(describe_cluster(session) or {})}"))
    return 0 if got else 1


# ---------------------------------------------------------------- checks

def check_dynamo(session, board: Checklist) -> None:
    table = table_status(session)
    if not board.check(f"Table {GAMES_TABLE} exists", table is not None, hint=f"Deploy {LEAGUE_STACK}."):
        return
    board.check("It is on-demand", (table.get("BillingModeSummary") or {}).get("BillingMode") == "PAY_PER_REQUEST")
    board.check("It has no local secondary index (none can be added after creation)",
                not table.get("LocalSecondaryIndexes"))
    status = index_status(table)
    if not board.check(f"Index {INDEX} is ACTIVE", status == "ACTIVE", f"status {status}",
                       hint="Part 1 adds it with aws dynamodb update-table; catchup adds it too."):
        return
    got = session.client("dynamodb").query(
        TableName=GAMES_TABLE, IndexName=INDEX, KeyConditionExpression="#d = :d",
        ExpressionAttributeNames={"#d": "date"}, ExpressionAttributeValues={":d": {"S": "2026-11-06"}},
        ReturnConsumedCapacity="TOTAL")
    board.check("A Query on the index finds the games of 2026-11-06", got.get("Count") == 2,
                f"{got.get('Count')} items, {got.get('ScannedCount')} read, "
                f"{(got.get('ConsumedCapacity') or {}).get('CapacityUnits')} capacity units",
                hint="Load the archive: python tools/lab07.py games")


def check_league(session, board: Checklist) -> Optional[dict]:
    cluster = describe_cluster(session)
    if not board.check(f"Cluster {CLUSTER} exists", cluster is not None, hint=f"Deploy {LEAGUE_STACK}."):
        return None
    scaling = cluster.get("ServerlessV2ScalingConfiguration") or {}
    board.check("Minimum capacity is 0 ACUs (it may pause)", scaling.get("MinCapacity") == 0,
                f"MinCapacity {scaling.get('MinCapacity')}, SecondsUntilAutoPause {scaling.get('SecondsUntilAutoPause')}")
    board.check("The Data API is on", bool(cluster.get("HttpEndpointEnabled")))
    board.check("RDS keeps the master password in Secrets Manager", bool((cluster.get("MasterUserSecret") or {}).get("SecretArn")))
    params = labkit.platform_params(session, "league")
    wanted = ["league/cluster-id", "league/cluster-arn", "league/secret-arn", "league/security-group-id", "league/database"]
    missing = [k for k in wanted if k not in params]
    board.check("The league/… platform parameters are published", not missing,
                "missing " + ", ".join(missing) if missing else f"{len(wanted)} parameters")
    return cluster


def check_standings(session, board: Checklist) -> None:
    status, body = http_json(labkit.api_url(session) + "/api/standings")
    state = (body or {}).get("state") if isinstance(body, dict) else None
    if not board.check("GET /api/standings answers 200 from the snapshot", status == 200 and state == "ready",
                       f"HTTP {status}, state {state}, as of {(body or {}).get('as_of') if isinstance(body, dict) else None}",
                       hint="404: the route is not deployed. no-snapshot: run python tools/lab07.py sync."):
        return
    want = expected_standings(scoreboard_games(session))
    got = {r["team"]: (r["wins"], r["losses"]) for r in body.get("standings", [])}
    diff = sorted(t for t in want if want[t] != got.get(t))
    board.check("Standings agree with the scoreboard's final scores", not diff,
                "differs for " + ", ".join(diff) if diff else
                ", ".join(f"{t} {w}-{lo}" for t, (w, lo) in sorted(want.items())),
                hint="Games finished since the last sync: python tools/lab07.py sync")
    status, team = http_json(labkit.api_url(session) + "/api/teams/tide")
    board.check("GET /api/teams/tide answers with a roster", status == 200 and bool((team or {}).get("roster")),
                f"HTTP {status}")
    env = (session.client("lambda").get_function_configuration(FunctionName=STANDINGS_FN)
           .get("Environment") or {}).get("Variables") or {}
    board.check("The public function reads only the snapshot (no cluster or secret in its settings)",
                "SNAPSHOT_TABLE" in env and not any(k in env for k in ("CLUSTER_ARN", "SECRET_ARN")),
                ", ".join(sorted(env)), hint=f"Deploy the current {LEAGUE_STACK}.")


def check_proxy(session, board: Checklist) -> None:
    outputs = optional_outputs(session, PROXY_STACK)
    if not board.check(f"{PROXY_STACK} is deployed", outputs is not None, hint="Part 3 deploys it."):
        return
    cluster = describe_cluster(session) or {}
    board.check("The cluster has two instances", len(members_of(cluster)) == 2, ", ".join(members_of(cluster)))
    for target in ("proxy", "cluster"):
        r = invoke_probe(session, target, "write")
        board.check(f"The probe writes through the {target}", bool(r.get("ok")),
                    r.get("instance") or r.get("error") or "", hint="Read the probe's log group for the error.")
    r = invoke_probe(session, "reader", "read")
    board.check("The probe reads through the reader endpoint", bool(r.get("ok")), r.get("instance") or r.get("error") or "")


def check_shape(session, board: Checklist, cluster: dict) -> None:
    """The always-on shape later labs rely on: one instance, it is the writer, nothing holding it awake."""
    board.check(f"{PROXY_STACK} is gone", optional_outputs(session, PROXY_STACK) is None,
                hint=f"Destroy it: (cd infra && npx cdk destroy {PROXY_STACK} --profile sandbox)")
    proxies = [p["DBProxyName"] for p in session.client("rds").describe_db_proxies().get("DBProxies", [])]
    board.check("No RDS Proxy exists (a proxy keeps every instance awake)", PROXY not in proxies, ", ".join(proxies))
    board.check(f"Only {INSTANCE_A} is in the cluster", members_of(cluster) == [INSTANCE_A], ", ".join(members_of(cluster)))
    board.check(f"{INSTANCE_A} is the writer", writer_of(cluster) == INSTANCE_A, f"writer {writer_of(cluster)}",
                hint="python tools/lab07.py failback")


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    board = Checklist(f"Lab 7 · {args.part}")
    if args.part in ("dynamo", "all"):
        check_dynamo(session, board)
    cluster = None
    if args.part in ("league", "all"):
        cluster = check_league(session, board)
    if args.part in ("standings", "all"):
        check_standings(session, board)
    if args.part == "proxy":
        check_proxy(session, board)
    if args.part == "all" and cluster is not None:
        check_shape(session, board, describe_cluster(session) or cluster)
        board.warn("Whether it has paused shows only after 5 idle minutes (20 after an administrative change): "
                   "python tools/lab07.py paused")
    return board.finish()


# ---------------------------------------------------------------- catchup and cleanup

def cmd_catchup(args) -> int:
    """Every by-hand step later labs rely on, in its worked-answer form: the archive, the index, the sync."""
    session = labkit.session_from_args(args)
    print(bold("Lab 7 catch-up: games archive, the by-date index, the league database sync"))
    if table_status(session) is None:
        labkit.die(f"Table {GAMES_TABLE} does not exist. Deploy {LEAGUE_STACK} first.")
    load_games(session)
    status = add_index(session)
    sync(session)
    print(green("Done.") if status == "ACTIVE" else yellow(f"Index {INDEX} is {status}; run catchup again later."))
    return 0 if status == "ACTIVE" else 1


def cmd_cleanup(args) -> int:
    session = labkit.session_from_args(args)
    rds = session.client("rds")
    print(bold("Lab 7 cleanup: what the stretch parts made outside CloudFormation"))
    pitr = describe_cluster(session, PITR_CLUSTER)
    if pitr:
        for inst in members_of(pitr):
            rds.delete_db_instance(DBInstanceIdentifier=inst, SkipFinalSnapshot=True)
            print(f"  deleting instance {inst}")
        if pitr.get("Status") != "deleting":
            labkit.wait_until(lambda: not members_of(describe_cluster(session, PITR_CLUSTER) or {}), timeout=900,
                              interval=15, message="its instances to go")
            rds.delete_db_cluster(DBClusterIdentifier=PITR_CLUSTER, SkipFinalSnapshot=True)
        print(f"  deleting cluster {PITR_CLUSTER}")
    else:
        print(dim(f"  no {PITR_CLUSTER}"))
    try:
        session.client("dynamodb").delete_table(TableName=LSI_TRY_TABLE)
        print(f"  deleted table {LSI_TRY_TABLE}")
    except ClientError as err:
        if error_code(err) != "ResourceNotFoundException":
            raise
        print(dim(f"  no {LSI_TRY_TABLE}"))
    return 0


# ---------------------------------------------------------------- stretch

def cmd_storm(args) -> int:
    session = labkit.session_from_args(args)
    if not optional_outputs(session, PROXY_STACK):
        labkit.die(f"{PROXY_STACK} is not deployed.")
    lam = session.client("lambda")
    print(bold(f"Opening {args.connections} connections at once through the {args.target}"))
    resp = lam.invoke(FunctionName=PROBE_FN, Payload=json.dumps(
        {"target": args.target, "op": "storm", "connections": args.connections, "hold_s": 3}).encode())
    r = json.loads(resp["Payload"].read() or b"{}")
    if resp.get("FunctionError"):
        print(red(f"  the probe function failed: {r.get('errorMessage', r)}"[:300]))
        print(dim("  A timeout here is the function's own limit (memory and time), not the database's."))
        return 1
    print(f"  opened {r.get('opened')} of {r.get('wanted')} in {r.get('ms')} ms")
    if r.get("db_sessions") is not None:
        print(f"  while they were open, the database had {r['db_sessions']} sessions for this user "
              f"(pg_stat_activity)")
    if r.get("error"):
        print(red(f"  stopped by: {r['error']}"))
    return 0


def cmd_leaderboard(args) -> int:
    session = labkit.session_from_args(args)
    if not optional_outputs(session, CACHE_STACK):
        labkit.die(f"{CACHE_STACK} is not deployed.")
    if args.action == "load":
        points: Counter = Counter()
        for g in gamesim.schedule()[:6]:
            box = gamesim.box_score(gamesim.simulate_game(g["game_id"], g["home"], g["away"]))
            for line in box["players"].values():
                points[line["name"]] += int(line["points"])
        event = {"op": "load", "points": dict(points)}
    elif args.action == "bump":
        event = {"op": "bump", "player": args.player, "by": args.by}
    else:
        event = {"op": "top", "n": args.n}
    resp = session.client("lambda").invoke(FunctionName=LEADERBOARD_FN, Payload=json.dumps(event).encode())
    print(json.dumps(json.loads(resp["Payload"].read() or b"{}"), indent=2))
    return 0


def bench_lines(r: dict) -> list:
    """The DAX benchmark's result as a small table (p50, p90, p99 per path), one string per line."""
    rows = [("direct to DynamoDB", "direct_ms"), ("DAX, first pass", "dax_first_pass_ms"), ("DAX, repeat", "dax_repeat_ms")]
    kind = "strongly consistent" if r.get("consistent_read") else "eventually consistent"
    out = [f"GetItem on {r.get('keys')} games, {r.get('rounds')} rounds, {kind} reads",
           f"  {'':20}" + "".join(f"{q:>6}   " for q in ("p50", "p90", "p99")) + f"{'calls':>7}"]
    for label, key in rows:
        s = r.get(key) or {}
        out.append(f"  {label:20}" + "".join(f"{s.get(q, 0):>6.2f} ms" for q in ("p50", "p90", "p99"))
                   + f"{s.get('calls', 0):>7}")
    first = r.get("first_call_ms") or {}
    out.append(f"  first call: direct {first.get('direct')} ms, DAX {first.get('dax')} ms "
               "(a new DAX client discovers the nodes and opens TLS connections)")
    return out


def cmd_dax_bench(args) -> int:
    session = labkit.session_from_args(args)
    if not optional_outputs(session, DAX_STACK):
        labkit.die(f"{DAX_STACK} is not deployed.")
    event = {"keys": args.keys, "rounds": args.rounds, "consistent": args.consistent}
    resp = session.client("lambda").invoke(FunctionName=DAX_BENCH_FN, Payload=json.dumps(event).encode())
    r = json.loads(resp["Payload"].read() or b"{}")
    if resp.get("FunctionError") or not r.get("ok"):
        print(red(f"  the benchmark failed: {r.get('error') or r.get('errorMessage') or r}"[:400]))
        return 1
    for line in bench_lines(r):
        print(line)
    return 0


def restore_time(now: datetime, minutes_ago: int, earliest: datetime, latest: datetime) -> tuple:
    """``(time to restore to, note or None)``: ``now - minutes_ago``, kept inside the restorable window.

    LatestRestorableTime advances only while an instance runs and ships its log to the backup. On a
    cluster that pauses itself it stops at the moment of the pause, hours behind "now". Nothing changed
    while it was paused, so the latest restorable time holds the current data, and the tool restores to it.
    """
    when = now - timedelta(minutes=minutes_ago)
    if when > latest:
        return latest, (f"{when:%H:%M:%S} UTC is after the latest restorable time; restoring to "
                        f"{latest:%H:%M:%S} UTC instead (the window stops while the database is paused)")
    if when < earliest:
        return earliest, (f"{when:%H:%M:%S} UTC is before the earliest restorable time; restoring to "
                          f"{earliest:%H:%M:%S} UTC instead")
    return when, None


def cmd_pitr(args) -> int:
    session = labkit.session_from_args(args)
    cluster = describe_cluster(session)
    if cluster is None:
        labkit.die(f"Cluster {CLUSTER} does not exist.")
    print(bold("Point-in-time recovery window of " + CLUSTER))
    print(f"  earliest restorable: {cluster.get('EarliestRestorableTime')}")
    print(f"  latest restorable:   {cluster.get('LatestRestorableTime')}")
    if describe_cluster(session, PITR_CLUSTER):
        print(yellow(f"  {PITR_CLUSTER} already exists; python tools/lab07.py cleanup deletes it"))
        return 0
    when, note = restore_time(datetime.now(timezone.utc), args.minutes_ago,
                              cluster["EarliestRestorableTime"], cluster["LatestRestorableTime"])
    if note:
        print(yellow("  " + note))
    session.client("rds").restore_db_cluster_to_point_in_time(
        DBClusterIdentifier=PITR_CLUSTER, SourceDBClusterIdentifier=CLUSTER, RestoreToTime=when,
        DBSubnetGroupName=cluster["DBSubnetGroup"],
        VpcSecurityGroupIds=[v["VpcSecurityGroupId"] for v in cluster.get("VpcSecurityGroups", [])],
        ServerlessV2ScalingConfiguration={"MinCapacity": 0, "MaxCapacity": 2},
        Tags=[{"Key": "project", "Value": "courtside"}, {"Key": "lab", "Value": "lab07"},
              {"Key": "billing", "Value": "session"}])
    print(green(f"  restoring {PITR_CLUSTER} to {when:%H:%M:%S} UTC (a new cluster with no instance yet)"))
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab07.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("games", help="load the games archive into the DynamoDB table"))
    p.add_argument("--seasons", type=int, default=ARCHIVE_SEASONS, choices=range(1, 11), metavar="1-10")
    p.set_defaults(run=cmd_games)

    p = labkit.add_common_args(sub.add_parser("sync", help="schema, teams, players and games into Aurora (Data API)"))
    p.set_defaults(run=cmd_sync)

    p = labkit.add_common_args(sub.add_parser("standings", help="what GET /api/standings serves, and its age"))
    p.set_defaults(run=cmd_standings)

    p = labkit.add_common_args(sub.add_parser("paused", help="per-minute capacity of each instance (0 = paused)"))
    p.add_argument("--minutes", type=int, default=30)
    p.set_defaults(run=cmd_paused)

    p = labkit.add_common_args(sub.add_parser("load", help="invoke the probe at a fixed rate (failover experiment)"))
    p.add_argument("--target", required=True, choices=["proxy", "cluster", "reader"])
    p.add_argument("--op", default="write", choices=["write", "read"])
    p.add_argument("--rps", type=float, default=4, help="invocations per second (max 10)")
    p.add_argument("--duration", type=float, default=120, help="seconds (max 300)")
    p.add_argument("--failover-after", type=float, default=0, help="start a cluster failover after this many seconds")
    p.set_defaults(run=cmd_load)

    p = labkit.add_common_args(sub.add_parser("failback", help=f"make {INSTANCE_A} the writer again"))
    p.set_defaults(run=cmd_failback)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["dynamo", "league", "standings", "proxy", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("catchup", help="the worked-answer by-hand steps, idempotent"))
    p.set_defaults(run=cmd_catchup)

    p = labkit.add_common_args(sub.add_parser("cleanup", help="delete what the stretch parts made by hand"))
    p.set_defaults(run=cmd_cleanup)

    p = labkit.add_common_args(sub.add_parser("storm", help="stretch: open many connections at once"))
    p.add_argument("--target", required=True, choices=["cluster", "proxy"])
    p.add_argument("--connections", type=int, default=150)
    p.set_defaults(run=cmd_storm)

    p = labkit.add_common_args(sub.add_parser("leaderboard", help="stretch: the Valkey sorted-set leaderboard"))
    p.add_argument("action", choices=["load", "top", "bump"])
    p.add_argument("--player", default="Malik Ostrander")
    p.add_argument("--by", type=int, default=3)
    p.add_argument("-n", type=int, default=5)
    p.set_defaults(run=cmd_leaderboard)

    p = labkit.add_common_args(sub.add_parser("dax-bench", help="stretch: GetItem latency, direct vs through DAX"))
    p.add_argument("--keys", type=int, default=50)
    p.add_argument("--rounds", type=int, default=5)
    p.add_argument("--consistent", action="store_true", help="strongly consistent reads (DAX does not cache them)")
    p.set_defaults(run=cmd_dax_bench)

    p = labkit.add_common_args(sub.add_parser("pitr", help="stretch: restore the cluster to a point in time"))
    p.add_argument("--minutes-ago", type=int, default=10)
    p.set_defaults(run=cmd_pitr)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
