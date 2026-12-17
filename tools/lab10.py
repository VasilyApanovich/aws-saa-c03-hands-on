#!/usr/bin/env python3
"""lab10: game day. Break Courtside on purpose, and time the recovery.

    python tools/lab10.py env                       export lines for the page's shell variables
    python tools/lab10.py check quota|network|gameday|ops|repaired|all
    python tools/lab10.py drill [--label lose-az] [--seconds 600] [--retries 0]
                                                    one numbered score a second through the load balancer
    python tools/lab10.py outage a [--minutes 15]   AZ a is "down": every group instance there is terminated
    python tools/lab10.py restore az                give the group back the subnets its stack deployed
    python tools/lab10.py bad-write                 the buggy script: swaps the scores of the 3 latest final games
    python tools/lab10.py pitr [--wait]             the restorable window, and whether the bad write is inside it yet
    python tools/lab10.py compare                   the live table against the restored copy, game by game
    python tools/lab10.py repair                    copy back only the items the bad write damaged
    python tools/lab10.py break lying-instance      stretch: one instance reads a table that does not exist
    python tools/lab10.py restore lying-instance
    python tools/lab10.py predestroy                delete the restored copy (unless a repair needs it) and the composite alarm
    python tools/lab10.py cleanup                   delete what this lab made outside CloudFormation
    python tools/lab10.py catchup                   nothing later labs rely on (says so)

``drill`` is the instrument. Once a second it sends ``PUT /scores/drill-lab10-<label>``
with ``{"score": n}`` (n = 1, 2, 3, ...) to Session-GameDay's load balancer, then
reads the item back with ``GET``. Every error is printed with its time. When you
stop it (Ctrl-C) or the time is up, it reads the item straight from the table and
prints the longest gap between successful writes (the measured RTO) and how many
acknowledged numbers the table no longer holds (the measured RPO), as a row you
can copy into the results table on the page. Bounded: at most 30 minutes, one
write a second.

``bad-write`` uses your own credentials, like a script run from a laptop. It
records when it ran in the parameter ``/courtside/lab10/bad-write`` so that
``pitr``, ``repair`` and ``check`` work from a new terminal; ``repair`` deletes it.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labkit  # noqa: E402
from labkit import Checklist, bold, dim, green, red, yellow  # noqa: E402

STACK = "Session-GameDay"
OPS_STACK = "Courtside-Ops"
ASG_NAME = "courtside-lab10-gameday"
SERVICE = "courtside-stats"
COPY_TABLE = "courtside-scores-restored"
BAD_WRITE_PARAM = "/courtside/lab10/bad-write"
ALARMS = ("courtside-ops-api-5xx", "courtside-ops-function-errors", "courtside-ops-scoreboard-backlog")
LAB05_ALARMS = ("courtside-lab05-dlq-not-empty", "courtside-lab05-delivery-failed")
COMPOSITE = "courtside-ops-site-down"
DASHBOARD = "courtside-ops"
DRILL_PREFIX = "drill-lab10-"
DEPLOY = "(cd infra && npx cdk deploy Session-GameDay --profile sandbox)"
GAME_ID = re.compile(r"^g\d{3}$")
COMPARED = ("date", "home", "away", "home_score", "away_score", "status", "last_seq")
VICTIMS = 3
MAX_DRILL_S = 1800
MAX_OUTAGE_MIN = 30
DROP_IN = f"/etc/systemd/system/{SERVICE}.service.d/lab10-lying.conf"


# ---------------------------------------------------------------- pure helpers (unit-tested)

def iso(dt: datetime) -> str:
    """``2026-11-16T18:04:05Z``: UTC, whole seconds."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def summarize_drill(events: list, ended_at: float, stored: Optional[int]) -> dict:
    """What a drill measured.

    ``events``: one dict per second, ``{"n", "t" (epoch seconds), "ok", "status", "read"}``.
    ``ended_at``: epoch seconds when the drill stopped. ``stored``: the score the
    table holds at the end (None if it could not be read).

    The outage is the longest stretch without a successful write: from the last
    success before it (or the start) to the first success after it (or the end,
    in which case ``recovered`` is False). The measured RTO is that stretch minus
    the one-second write interval. The measured RPO is the number of acknowledged
    writes the table no longer reflects: ``highest acknowledged - stored``.
    """
    if not events:
        return {"writes": 0, "errors": 0, "rto_s": 0.0, "recovered": True, "lost": 0, "highest_ack": 0,
                "stored": stored, "statuses": {}, "outage_from": None, "outage_to": None, "stale_reads": 0}
    start = events[0]["t"] - 1.0
    oks = [e["t"] for e in events if e["ok"]]
    statuses: dict = {}
    for e in events:
        if not e["ok"]:
            statuses[str(e["status"])] = statuses.get(str(e["status"]), 0) + 1
    marks = [start] + oks
    best = (0.0, None, None, True)
    for a, b in zip(marks, marks[1:]):
        if b - a > best[0]:
            best = (b - a, a, b, True)
    if not events[-1]["ok"] and ended_at - marks[-1] > best[0]:
        best = (ended_at - marks[-1], marks[-1], None, False)
    errors = sum(1 for e in events if not e["ok"])
    rto = max(0.0, best[0] - 1.0) if errors else 0.0
    acked = [e["n"] for e in events if e["ok"]]
    highest = max(acked) if acked else 0
    lost = max(0, highest - stored) if stored is not None else None
    stale = sum(1 for e in events if e["ok"] and e.get("read") is not None and e["read"] < e["n"])
    return {"writes": len(events), "errors": errors, "rto_s": round(rto, 1), "recovered": best[3],
            "lost": lost, "highest_ack": highest, "stored": stored, "statuses": statuses,
            "outage_from": best[1] if errors else None, "outage_to": best[2] if errors else None,
            "stale_reads": stale}


def result_row(label: str, s: dict) -> str:
    """The copyable line for the page's results table."""
    rto = f"{s['rto_s']:.0f} s" + ("" if s["recovered"] else " and counting (never recovered)")
    rpo = "unknown (table not read)" if s["lost"] is None else f"{s['lost']} acknowledged write(s) lost"
    codes = ", ".join(f"{k} x{v}" for k, v in sorted(s["statuses"].items())) or "none"
    return f"| {label} | measured RTO {rto} | measured RPO {rpo} | errors {s['errors']} of {s['writes']} ({codes}) |"


def backoff_delays(retries: int, base: float = 0.1, cap: float = 1.0, rng: Optional[random.Random] = None) -> list:
    """Exponential backoff with full jitter: attempt k waits a random time up to min(cap, base * 2**k)."""
    rng = rng or random.Random()
    return [rng.uniform(0, min(cap, base * 2 ** k)) for k in range(retries)]


def plain(item: dict) -> dict:
    """A DynamoDB item (attribute values) as a plain dict; numbers as int."""
    out = {}
    for k, v in item.items():
        if "N" in v:
            out[k] = int(float(v["N"]))
        elif "S" in v:
            out[k] = v["S"]
        else:
            out[k] = v
    return out


def latest_finals(items: list, count: int = VICTIMS) -> list:
    """The ``count`` most recent final games (by date, then id) among plain items."""
    finals = [i for i in items if GAME_ID.match(str(i.get("game_id", ""))) and i.get("status") == "final"]
    return sorted(finals, key=lambda i: (i.get("date", ""), i["game_id"]), reverse=True)[:count]


def diff_tables(live: list, copy: list) -> list:
    """``[(game_id, live item or None, copy item or None)]`` for every game that differs in ``COMPARED``."""
    a = {i["game_id"]: i for i in live if GAME_ID.match(str(i.get("game_id", "")))}
    b = {i["game_id"]: i for i in copy if GAME_ID.match(str(i.get("game_id", "")))}
    out = []
    for gid in sorted(set(a) | set(b)):
        x, y = a.get(gid), b.get(gid)
        if x is None or y is None or any(x.get(k) != y.get(k) for k in COMPARED):
            out.append((gid, x, y))
    return out


def split_damage(diffs: list, at: str, until: str) -> tuple:
    """``(damaged, other)``: differences whose live ``updated_at`` falls inside the bad write's window, and the rest.

    A difference outside the window is a legitimate change made after the restore
    point (a game Lab 5 played, say). Copying it back would undo good work.
    """
    lo, hi = parse_iso(at), parse_iso(until) + timedelta(seconds=1)
    damaged, other = [], []
    for gid, live, copy in diffs:
        stamp = (live or {}).get("updated_at", "")
        try:
            when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except ValueError:
            when = None
        if live is not None and copy is not None and when is not None and lo <= when <= hi:
            damaged.append((gid, live, copy))
        else:
            other.append((gid, live, copy))
    return damaged, other


def copy_holds_damage(copy_items: list, games: list, at: str) -> list:
    """Bad-write games whose row in the copy was written at or after the bad write began.

    Such a copy was restored too late and carries the damage. This reads the data
    itself: DynamoDB stops reporting ``RestoreSummary`` once the copy is ACTIVE.
    """
    lo = parse_iso(at)
    out = []
    for i in copy_items:
        if i.get("game_id") not in games:
            continue
        try:
            when = datetime.fromisoformat(str(i.get("updated_at", "")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if when >= lo:
            out.append(i["game_id"])
    return sorted(out)


def season_problems(items: list, final_result) -> list:
    """Games that disagree with ``gamesim``: a final game with the wrong score, or a scheduled game not at 0-0.

    ``final_result(game_id)`` gives ``{"home_score", "away_score", ...}`` (``lab00.final_result``).
    Live games are skipped: they are mid-play.
    """
    out = []
    for i in sorted(items, key=lambda x: x.get("game_id", "")):
        if not GAME_ID.match(str(i.get("game_id", ""))):
            continue
        if i.get("status") == "final":
            want = final_result(i["game_id"])
            if (i.get("home_score"), i.get("away_score")) != (want["home_score"], want["away_score"]):
                out.append(f"{i['game_id']} is {i.get('home_score')}-{i.get('away_score')}, "
                           f"gamesim says {want['home_score']}-{want['away_score']}")
        elif i.get("status") == "scheduled" and (i.get("home_score"), i.get("away_score")) != (0, 0):
            out.append(f"{i['game_id']} is scheduled but shows {i.get('home_score')}-{i.get('away_score')}")
    return out


def ssm_endpoint_owners(endpoints: list, vpc_id: str) -> list:
    """Who holds private-DNS Systems Manager interface endpoints in ``vpc_id``, other than Session-GameDay."""
    owners = set()
    for e in endpoints:
        if (e.get("VpcId") != vpc_id or e.get("VpcEndpointType") != "Interface"
                or not e.get("ServiceName", "").endswith((".ssm", ".ssmmessages", ".ec2messages"))
                or str(e.get("State", "")).lower() in ("deleted", "deleting", "rejected", "failed")
                or not e.get("PrivateDnsEnabled")):
            continue
        tags = {t["Key"]: t["Value"] for t in e.get("Tags", [])}
        stack = tags.get("aws:cloudformation:stack-name")
        if stack == STACK or (stack is None and tags.get("lab") == "lab10"):
            continue
        owners.add(stack or (f"a {tags['lab']} stack" if "lab" in tags else f"made by hand ({e.get('VpcEndpointId')})"))
    return sorted(owners)


# ---------------------------------------------------------------- AWS helpers

def outputs(session) -> dict:
    out = labkit.stack_outputs(session, STACK)
    labkit.require_outputs(out, "FleetUrl", "AsgName", "TargetGroupArn", "LoadBalancerArn", "SubnetA", "SubnetB",
                           "InstanceSubnets", "FaultMode", stack_name=STACK)
    return out


def group(session, name: str = ASG_NAME) -> dict:
    groups = session.client("autoscaling").describe_auto_scaling_groups(AutoScalingGroupNames=[name])["AutoScalingGroups"]
    if not groups:
        labkit.die(f"There is no Auto Scaling group {name}. Deploy it: {DEPLOY}")
    return groups[0]


def scan_all(session, table: str) -> list:
    items = []
    for page in session.client("dynamodb").get_paginator("scan").paginate(TableName=table, ConsistentRead=True):
        items.extend(plain(i) for i in page.get("Items", []))
    return items


def table_status(session, table: str) -> Optional[dict]:
    try:
        return session.client("dynamodb").describe_table(TableName=table)["Table"]
    except labkit.ClientError as err:
        if labkit.error_code(err) == "ResourceNotFoundException":
            return None
        raise


def read_bad_write(session) -> Optional[dict]:
    try:
        value = session.client("ssm").get_parameter(Name=BAD_WRITE_PARAM)["Parameter"]["Value"]
    except labkit.ClientError as err:
        if labkit.error_code(err) == "ParameterNotFound":
            return None
        raise
    return json.loads(value)


def http(method: str, url: str, body: Optional[dict] = None, timeout: float = 2.0) -> tuple:
    """``(status or reason, parsed JSON or None)``. No exceptions: a dead endpoint is data here."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json", "user-agent": "courtside-lab10"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - our own load balancer
            raw = r.read().decode()
            status = r.status
    except urllib.error.HTTPError as err:
        raw, status = err.read().decode(errors="replace"), err.code
    except urllib.error.URLError as err:
        reason = err.reason
        text = "timeout" if "timed out" in str(reason) else (type(reason).__name__ if isinstance(reason, BaseException) else str(reason))
        return text[:24], None
    except (TimeoutError, OSError) as err:
        return ("timeout" if isinstance(err, TimeoutError) else type(err).__name__), None
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, None


def az_name(letter: str) -> str:
    return f"{labkit.HOME_REGION}{letter}"


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    s = labkit.session_from_args(args)
    env: dict[str, Any] = {"API_URL": labkit.api_url(s), "SCORES_TABLE": labkit.platform_param(s, "scores/table"),
                           "COPY_TABLE": COPY_TABLE, "AZ_A": az_name("a"), "AZ_B": az_name("b")}
    bad = read_bad_write(s)
    env["RESTORE_TO"] = bad["restore_to"] if bad else None
    try:
        stacks = s.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"]
        out = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}
    except Exception as err:  # noqa: BLE001 - not deployed is fine here
        if labkit.is_sign_in_error(err):
            raise
        out = {}
        print(f"# {STACK} is not deployed: only the platform values are set.", file=sys.stderr)
    env.update({"FLEET_URL": out.get("FleetUrl"), "ASG_NAME": out.get("AsgName"), "TG_ARN": out.get("TargetGroupArn"),
                "ALB_ARN": out.get("LoadBalancerArn"), "SUBNET_A": out.get("SubnetA"), "SUBNET_B": out.get("SubnetB")})
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- checks

def check_quota(s, board: Checklist) -> None:
    import lab03  # noqa: PLC0415 - Lab 3's quota check is the same question
    lab03.check_quota(s, board)
    board.note("A third instance (6 vCPUs) is needed only for a few minutes, when the group rebalances after the drills.")


def check_network(s, board: Checklist) -> None:
    net = labkit.platform_params(s, "network")
    need = ["network/vpc-id", "network/private-subnet-a", "network/private-subnet-b",
            "network/public-subnet-a", "network/public-subnet-b"]
    missing = [k for k in need if k not in net]
    if not board.check("The arena VPC is published (Lab 2)", not missing,
                       f"missing {', '.join(missing)}" if missing else net.get("network/vpc-id", ""),
                       hint="python tools/courtside.py ready 10"):
        return
    vpc = net["network/vpc-id"]
    endpoints = s.client("ec2").describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["VpcEndpoints"]
    foreign = ssm_endpoint_owners(endpoints, vpc)
    board.check("No other stack holds Systems Manager endpoints in this VPC", not foreign,
                ", ".join(foreign) if foreign else "none",
                hint="Session-GameDay brings its own ssm, ssmmessages and ec2messages endpoints with private DNS, "
                     "and a second set in one VPC fails to create. Switch the other stack off first "
                     "(python tools/courtside.py off), or delete a hand-made endpoint.")
    table = labkit.platform_param(s, "scores/table")
    pitr = s.client("dynamodb").describe_continuous_backups(TableName=table)["ContinuousBackupsDescription"]
    state = pitr.get("PointInTimeRecoveryDescription", {}).get("PointInTimeRecoveryStatus")
    board.check("Point-in-time recovery is on for the scores table", state == "ENABLED", f"{table}: {state}",
                hint="Lab 0's stack turns it on. Redeploy Courtside-Scores.")


def check_gameday(s, board: Checklist, wait: bool = True) -> None:
    import lab03  # noqa: PLC0415 - same comparison as Lab 3
    out = outputs(s)
    url = out["FleetUrl"]
    g = group(s, out["AsgName"])
    ids = [i for i in g["Instances"] if i["LifecycleState"] == "InService"]
    azs = sorted({i["AvailabilityZone"] for i in ids})
    board.check("At least two instances InService", len(ids) >= 2, f"{len(ids)} InService in {', '.join(azs) or 'no AZ'}")
    if out["FaultMode"] in ("none", "shallow-health"):
        board.check("Instances in two Availability Zones", len(azs) >= 2, ", ".join(azs),
                    hint="python tools/lab10.py restore az (after a drill), or wait for the group to rebalance.")
    else:
        board.warn(f"Deployed with -c fault={out['FaultMode']}: one AZ on purpose.")

    def healthy():
        h = s.client("elbv2").describe_target_health(TargetGroupArn=out["TargetGroupArn"])["TargetHealthDescriptions"]
        good = [d for d in h if d["TargetHealth"]["State"] == "healthy"]
        return good if len(good) >= 2 else None
    good = labkit.wait_until(healthy, timeout=420 if wait else 5, interval=10,
                             message="two healthy targets (a fresh instance needs about 3 to 4 minutes)" if wait else "")
    board.check("Two or more targets healthy", bool(good), f"{len(good or [])} healthy",
                hint="A new instance boots, installs boto3 and starts the service: give it 4 minutes, then read "
                     "the EC2 console's system log for the instance.")
    status, body = http("GET", f"{url}/health", timeout=5)
    board.check("/health answers 200", status == 200,
                f"HTTP {status}, table_status {body.get('table_status', '(not checked: shallow)') if isinstance(body, dict) else body}")
    probe = f"{DRILL_PREFIX}check"
    status, body = http("PUT", f"{url}/scores/{probe}", {"score": 7}, timeout=5)
    board.check("A drill write goes through the load balancer", status == 200, f"PUT {probe}: HTTP {status}",
                hint="403 from the service: the id must start with drill-. 405 from the load balancer: the listener "
                     "rule does not forward PUT. 503: the instance role or the DynamoDB endpoint.")
    status, _ = http("PUT", f"{url}/scores/g001", {"score": 1}, timeout=5)
    board.check("A real game cannot be written through it (403)", status == 403, f"PUT g001: HTTP {status}")
    s.client("dynamodb").delete_item(TableName=labkit.platform_param(s, "scores/table"), Key={"game_id": {"S": probe}})
    game = lab03.platform_game(s)
    if game:
        status, body = http("GET", f"{url}/scores/{game['game_id']}", timeout=5)
        diff = lab03.same_game(body, game) if status == 200 else list(lab03.SAME_FIELDS)
        board.check(f"The fleet serves the same game as the platform API ({game['game_id']})", not diff,
                    "same" if not diff else f"HTTP {status}, differs in {', '.join(diff)}")


def check_ops(s, board: Checklist) -> None:
    cw = s.client("cloudwatch")
    found = {a["AlarmName"]: a for a in cw.describe_alarms(AlarmNames=list(ALARMS) + list(LAB05_ALARMS))["MetricAlarms"]}
    for name in ALARMS:
        a = found.get(name)
        board.check(f"Alarm {name} exists", a is not None, a["StateValue"] if a else "missing",
                    hint="(cd infra && npx cdk deploy Courtside-Ops --profile sandbox)")
    firing = [n for n, a in found.items() if a["StateValue"] == "ALARM"]
    if firing:
        board.warn(f"In ALARM now: {', '.join(firing)}. Read the alarm's history in the CloudWatch console before going on.")
    try:
        cw.get_dashboard(DashboardName=DASHBOARD)
        board.passed(f"Dashboard {DASHBOARD} exists")
    except labkit.ClientError as err:
        if labkit.error_code(err) not in ("ResourceNotFound", "ResourceNotFoundException"):
            raise
        board.fail(f"Dashboard {DASHBOARD} exists", "missing", hint="Deploy Courtside-Ops.")
    composite = cw.describe_alarms(AlarmNames=[COMPOSITE], AlarmTypes=["CompositeAlarm"])["CompositeAlarms"]
    if composite:
        board.warn(f"The stretch composite alarm {COMPOSITE} still exists: it is billed every hour. "
                   f"Keep it on purpose, or delete it: python tools/lab10.py cleanup")


def check_repaired(s, board: Checklist) -> None:
    import lab00  # noqa: PLC0415 - gamesim's final scores, the way Lab 0 seeds them
    table = labkit.platform_param(s, "scores/table")
    bad = read_bad_write(s)
    board.check("No bad write is waiting for repair", bad is None,
                f"bad write at {bad['at']} on {', '.join(bad['games'])}" if bad else "none",
                hint="Finish Part 5: python tools/lab10.py compare, then python tools/lab10.py repair")
    items = scan_all(s, table)
    problems = season_problems(items, lab00.final_result)
    finals = sum(1 for i in items if GAME_ID.match(str(i.get("game_id", ""))) and i.get("status") == "final")
    board.check("Every final score agrees with gamesim", not problems,
                f"{finals} final game(s) checked" if not problems else "; ".join(problems[:4]),
                hint="A swapped score is the bad write. Repair from the restored copy (Part 5).")
    board.check(f"The restored copy {COPY_TABLE} is gone", table_status(s, COPY_TABLE) is None,
                hint=f"aws dynamodb delete-table --table-name {COPY_TABLE} --profile sandbox")
    drills = [i["game_id"] for i in items if str(i.get("game_id", "")).startswith(DRILL_PREFIX)]
    if drills:
        board.warn(f"{len(drills)} drill item(s) left in the table ({', '.join(drills[:3])}): harmless, the site hides "
                   "drill- ids. python tools/lab10.py cleanup removes them.")
    if labkit.platform_param(s, "league/cluster-id", default=None):
        board.note("Lab 7's standings are a snapshot. If you ran python tools/lab07.py sync between the bad write and "
                   "the repair, run it once more so the standings match the scoreboard again.")


def check_api(s, board: Checklist) -> None:
    status, body = http("GET", f"{labkit.api_url(s)}/api/scores", timeout=10)
    games = body.get("games", []) if isinstance(body, dict) else []
    board.check("The platform API answers /api/scores with the season", status == 200 and len(games) == 24,
                f"HTTP {status}, {len(games)} games")


CHECKS = {
    "quota": ("Part 0 · room for the fleet", check_quota),
    "network": ("Part 0 · the arena VPC and the scores table are ready for game day", check_network),
    "gameday": ("Part 1 · Session-GameDay takes drill writes", check_gameday),
    "ops": ("Part 1 · Courtside-Ops alarms and dashboard", check_ops),
    "repaired": ("Part 5 · the scores table is exactly as it was", check_repaired),
}


def cmd_check(args) -> int:
    s = labkit.session_from_args(args)
    if args.part == "all":
        board = Checklist("Lab 10 · the platform is healthy and nothing broken is left")
        check_api(s, board)
        check_ops(s, board)
        check_repaired(s, board)
        return board.finish()
    title, fn = CHECKS[args.part]
    board = Checklist(title)
    fn(s, board)
    return board.finish()


# ---------------------------------------------------------------- drill

def put_score(url: str, n: int, retries: int, timeout: float) -> tuple:
    """``(ok, last status, attempts)`` for one numbered write, retried with backoff and jitter."""
    delays = backoff_delays(retries)
    status: Any = None
    for attempt in range(retries + 1):
        status, body = http("PUT", url, {"score": n}, timeout=timeout)
        if status == 200 and isinstance(body, dict) and body.get("score") == n:
            return True, status, attempt + 1
        if attempt < retries:
            time.sleep(delays[attempt])
    return False, status, retries + 1


def cmd_drill(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    table = labkit.platform_param(s, "scores/table")
    label = re.sub(r"[^a-z0-9-]", "-", args.label.lower())[:40] or "drill"
    item = f"{DRILL_PREFIX}{label}"
    url = f"{out['FleetUrl']}/scores/{item}"
    seconds = min(args.seconds, MAX_DRILL_S)
    print(bold(f"Drill '{label}': one numbered write a second to {item}") +
          dim(f"  (up to {seconds:g} s, retries {args.retries}, timeout {args.timeout:g} s; Ctrl-C ends it)"))
    events: list = []
    start = time.monotonic()
    n = 0
    try:
        while time.monotonic() - start < seconds:
            n += 1
            wall = time.time()
            ok, status, attempts = put_score(url, n, args.retries, args.timeout)
            read = None
            if ok:
                rs, body = http("GET", url, timeout=args.timeout)
                read = body.get("score") if rs == 200 and isinstance(body, dict) else None
            events.append({"n": n, "t": wall, "ok": ok, "status": status, "read": read})
            stamp = datetime.fromtimestamp(wall, timezone.utc).strftime("%H:%M:%S")
            extra = f"  ({attempts} tries)" if attempts > 1 else ""
            if ok:
                if n % 10 == 0 or attempts > 1 or (len(events) > 1 and not events[-2]["ok"]):
                    print(f"  {stamp}  #{n:<5} PUT 200  read {read}{extra}", flush=True)
            else:
                print(red(f"  {stamp}  #{n:<5} PUT failed: {status}{extra}"), flush=True)
            next_tick = start + n
            pause = next_tick - time.monotonic()
            if pause > 0:
                time.sleep(pause)
    except KeyboardInterrupt:
        print(yellow("  stopped"))
    ended = time.time()
    stored = None
    try:
        got = s.client("dynamodb").get_item(TableName=table, Key={"game_id": {"S": item}}, ConsistentRead=True).get("Item")
        stored = int(got["score"]["N"]) if got else 0
    except labkit.ClientError as err:
        print(yellow(f"  could not read the table directly: {labkit.error_code(err)}"))
    summary = summarize_drill(events, ended, stored)
    print()
    print(bold("What the drill measured"))
    print(f"  writes sent {summary['writes']}, failed {summary['errors']}; highest acknowledged #{summary['highest_ack']}, "
          f"the table holds #{summary['stored']}")
    if summary["errors"]:
        frm = datetime.fromtimestamp(summary["outage_from"], timezone.utc).strftime("%H:%M:%S")
        to = (datetime.fromtimestamp(summary["outage_to"], timezone.utc).strftime("%H:%M:%S")
              if summary["outage_to"] else "not yet")
        print(f"  longest gap in successful writes: last success {frm} UTC, next success {to}")
    if summary["stale_reads"]:
        print(yellow(f"  {summary['stale_reads']} read(s) returned an older number than was just acknowledged"))
    print()
    print(bold("Copy this row into the results table on the page:"))
    print("  " + result_row(label, summary))
    s.client("dynamodb").delete_item(TableName=table, Key={"game_id": {"S": item}})
    print(dim(f"  ({item} deleted from the table again)"))
    return 0


# ---------------------------------------------------------------- the AZ outage

def cmd_outage(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    zone = az_name(args.az)
    minutes = min(args.minutes, MAX_OUTAGE_MIN)
    ec2 = s.client("ec2")
    print(bold(f"{zone} is down for up to {minutes} minutes.") +
          dim("  Every instance of the group that appears there is terminated at once. Ctrl-C ends the outage."))
    deadline = time.monotonic() + minutes * 60
    killed: set = set()
    last_note = 0.0
    try:
        while time.monotonic() < deadline:
            reservations = ec2.describe_instances(Filters=[
                {"Name": "tag:aws:autoscaling:groupName", "Values": [out["AsgName"]]},
                {"Name": "availability-zone", "Values": [zone]},
                {"Name": "instance-state-name", "Values": ["pending", "running"]},
            ])["Reservations"]
            victims = sorted(i["InstanceId"] for r in reservations for i in r["Instances"])
            if victims:
                ec2.terminate_instances(InstanceIds=victims)
                for v in victims:
                    if v not in killed:
                        print(red(f"  {time.strftime('%H:%M:%S')}  {v} in {zone}: terminated"), flush=True)
                killed.update(victims)
            if time.monotonic() - last_note > 30:
                g = group(s, out["AsgName"])
                where = ", ".join(f"{i['InstanceId']} {i['AvailabilityZone']} {i['LifecycleState']}" for i in g["Instances"])
                subnets = g["VPCZoneIdentifier"]
                print(dim(f"  {time.strftime('%H:%M:%S')}  desired {g['DesiredCapacity']}; subnets {subnets}; {where or 'no instances'}"),
                      flush=True)
                last_note = time.monotonic()
            time.sleep(3)
    except KeyboardInterrupt:
        pass
    print(green(f"{zone} is back.") + f" {len(killed)} instance(s) were lost there. "
          "Give the group its subnets back with: python tools/lab10.py restore az")
    return 0


def restore_az(s, out: dict) -> int:
    want = out["InstanceSubnets"]
    g = group(s, out["AsgName"])
    have = g["VPCZoneIdentifier"]
    if sorted(have.split(",")) == sorted(want.split(",")):
        print(f"The group already has the subnets its stack deployed ({want}). Nothing to change.")
        return 0
    s.client("autoscaling").update_auto_scaling_group(AutoScalingGroupName=out["AsgName"], VPCZoneIdentifier=want)
    print(f"Subnets {have} -> {want}. The group now rebalances: it launches in the emptier AZ first, then "
          "terminates an instance in the fuller one. Prove it: python tools/lab10.py check gameday")
    return 0


# ---------------------------------------------------------------- the bad write and its repair

def cmd_bad_write(args) -> int:
    s = labkit.session_from_args(args)
    table = labkit.platform_param(s, "scores/table")
    if read_bad_write(s):
        labkit.die("An earlier bad write has not been repaired yet. Finish it (python tools/lab10.py compare, then "
                   "repair) or clear it with python tools/lab10.py cleanup.")
    victims = latest_finals(scan_all(s, table))
    if not victims:
        labkit.die("No game in the table is final, so there is nothing to damage. Seed the season: python tools/lab00.py seed")
    ddb = s.client("dynamodb")
    started = datetime.now(timezone.utc).replace(microsecond=0)
    restore_to = started - timedelta(seconds=1)
    print(bold(f"The buggy script runs against {table} with your credentials:"))
    damaged = []
    for v in victims:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            ddb.update_item(
                TableName=table, Key={"game_id": {"S": v["game_id"]}},
                UpdateExpression="SET home_score = :a, away_score = :h, updated_at = :t",
                ConditionExpression="home_score = :h AND away_score = :a AND #s = :final",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":h": {"N": str(v["home_score"])}, ":a": {"N": str(v["away_score"])},
                                           ":t": {"S": stamp}, ":final": {"S": "final"}},
            )
        except ddb.exceptions.ConditionalCheckFailedException:
            continue
        damaged.append(v["game_id"])
        print(f"  {v['game_id']}  {v['date']}  {v['away']} at {v['home']}: "
              f"{v['home_score']}-{v['away_score']} -> {red(str(v['away_score']) + '-' + str(v['home_score']))}")
    until = datetime.now(timezone.utc).replace(microsecond=0)
    record = {"at": iso(started), "until": iso(until), "restore_to": iso(restore_to), "games": damaged}
    s.client("ssm").put_parameter(Name=BAD_WRITE_PARAM, Value=json.dumps(record), Type="String",
                                  Description="Lab 10: when the bad write ran (deleted by repair)")
    print()
    print(f"Bad write from {bold(record['at'])} to {record['until']} (UTC). The last good moment: {bold(record['restore_to'])}")
    print(dim("Recorded in /courtside/lab10/bad-write. eval \"$(python tools/lab10.py env)\" sets RESTORE_TO."))
    return 0


def cmd_pitr(args) -> int:
    s = labkit.session_from_args(args)
    table = labkit.platform_param(s, "scores/table")
    bad = read_bad_write(s)

    def window():
        d = s.client("dynamodb").describe_continuous_backups(TableName=table)["ContinuousBackupsDescription"]
        return d.get("PointInTimeRecoveryDescription", {})

    w = window()
    if w.get("PointInTimeRecoveryStatus") != "ENABLED":
        labkit.die(f"Point-in-time recovery is {w.get('PointInTimeRecoveryStatus')} on {table}.")
    if bad and args.wait:
        want = parse_iso(bad["restore_to"])
        labkit.wait_until(lambda: window()["LatestRestorableDateTime"] >= want, timeout=600, interval=20,
                          message=f"the latest restorable time to pass {bad['restore_to']}")
        w = window()
    now = datetime.now(timezone.utc)
    latest = w["LatestRestorableDateTime"]
    print(bold(f"Point-in-time recovery window of {table}"))
    print(f"  earliest restorable  {iso(w['EarliestRestorableDateTime'])}")
    print(f"  latest restorable    {iso(latest)}   ({(now - latest).total_seconds() / 60:.1f} minutes behind now)")
    if bad:
        want = parse_iso(bad["restore_to"])
        if latest >= want:
            print(green(f"  {bad['restore_to']} is restorable now.") + " Start the restore (Part 2).")
        else:
            print(yellow(f"  {bad['restore_to']} is not restorable yet:") +
                  f" about {(want - latest).total_seconds() / 60 + 0.5:.0f} more minute(s).")
    return 0


def load_diff(s) -> tuple:
    table = labkit.platform_param(s, "scores/table")
    copy = table_status(s, COPY_TABLE)
    if copy is None:
        labkit.die(f"There is no table {COPY_TABLE}. Start the restore first (Part 2).")
    summary = copy.get("RestoreSummary", {})
    if copy["TableStatus"] != "ACTIVE":
        began = summary.get("RestoreDateTime")
        labkit.die(f"{COPY_TABLE} is {copy['TableStatus']} (restore in progress: {summary.get('RestoreInProgress')}). "
                   "A point-in-time restore takes at least 20 minutes whatever the size. Come back later"
                   + (f"; it restores to {iso(began)}." if began else "."))
    copy_items = scan_all(s, COPY_TABLE)
    return table, copy, diff_tables(scan_all(s, table), copy_items), copy_items


def show(item: Optional[dict]) -> str:
    if item is None:
        return "(absent)"
    return f"{item.get('home_score')}-{item.get('away_score')} {item.get('status')}  updated {item.get('updated_at')}"


def cmd_compare(args) -> int:
    s = labkit.session_from_args(args)
    table, copy, diffs, copy_items = load_diff(s)
    point = copy.get("RestoreSummary", {}).get("RestoreDateTime")
    print(bold(f"{table} (live) against {COPY_TABLE}") +
          (f" (as of {iso(point)})" if point else dim(" (DynamoDB no longer reports the restore point)")))
    bad = read_bad_write(s)
    late = copy_holds_damage(copy_items, bad["games"], bad["at"]) if bad else []
    if late:
        print(red(f"  The copy holds the bad write too ({', '.join(late)}): it was restored to a moment after "
                  f"{bad['at']}. Delete it and restore again to RESTORE_TO."))
        return 1
    if not diffs:
        print(green("  No game differs.") + " Either nothing was damaged, or the copy was restored to a moment after the bad write.")
        return 0
    damaged, other = split_damage(diffs, bad["at"], bad["until"]) if bad else ([], diffs)
    for gid, live, cp in damaged:
        print(f"  {red('damaged')}  {gid}  live {show(live)}")
        print(f"                 copy {show(cp)}")
    for gid, live, cp in other:
        print(f"  {yellow('changed')}  {gid}  live {show(live)}")
        print(f"                 copy {show(cp)}")
    print()
    print(f"{len(damaged)} damaged by the bad write, {len(other)} changed by something else since the restore point.")
    if other:
        print(dim("  'changed' rows were written outside the bad write's window: repair leaves them alone."))
    return 0


def cmd_repair(args) -> int:
    s = labkit.session_from_args(args)
    bad = read_bad_write(s)
    if bad is None:
        labkit.die("No bad write is recorded (/courtside/lab10/bad-write), so there is nothing to repair.")
    table, copy, diffs, copy_items = load_diff(s)
    point = copy.get("RestoreSummary", {}).get("RestoreDateTime")
    late = copy_holds_damage(copy_items, bad["games"], bad["at"])
    if (point and point > parse_iso(bad["at"])) or late:
        when = f"to {iso(point)}" if point else f"after the bad write ({', '.join(late)} carry its changes)"
        labkit.die(f"{COPY_TABLE} was restored {when}; the bad write began at {bad['at']}, so the copy holds the "
                   "damage too. Delete it and restore again to RESTORE_TO.")
    damaged, other = split_damage(diffs, bad["at"], bad["until"])
    ddb = s.client("dynamodb")
    fixed = 0
    for gid, live, cp in damaged:
        raw = ddb.get_item(TableName=COPY_TABLE, Key={"game_id": {"S": gid}}, ConsistentRead=True)["Item"]
        try:
            ddb.put_item(TableName=table, Item=raw, ConditionExpression="updated_at = :seen",
                         ExpressionAttributeValues={":seen": {"S": str(live["updated_at"])}})
            fixed += 1
            print(f"  {green('repaired')}  {gid}  {show(live)}  ->  {show(cp)}")
        except ddb.exceptions.ConditionalCheckFailedException:
            print(yellow(f"  skipped   {gid}: it changed again since compare read it; run compare and repair again"))
    for gid, _, _ in other:
        print(dim(f"  left alone {gid}: changed after the restore point by something other than the bad write"))
    if fixed == len(damaged):
        s.client("ssm").delete_parameter(Name=BAD_WRITE_PARAM)
    print()
    print(f"{fixed} item(s) copied back from {COPY_TABLE}. Prove it: python tools/lab10.py check repaired")
    return 0 if fixed == len(damaged) else 1


# ---------------------------------------------------------------- the lying instance (stretch)

def break_lying(s, out: dict) -> int:
    g = group(s, out["AsgName"])
    ids = sorted(i["InstanceId"] for i in g["Instances"] if i["LifecycleState"] == "InService")
    online = sorted(labkit.ssm_online(s, ids))
    if not online:
        labkit.die("No group instance is an online managed node, so Run Command cannot reach one.")
    victim = online[0]
    r = labkit.run_command(s, victim, [
        f"mkdir -p {Path(DROP_IN).parent}",
        f"printf '[Service]\\nEnvironment=\"SCORES_TABLE=courtside-scores-missing\"\\n' > {DROP_IN}",
        "systemctl daemon-reload", f"systemctl restart {SERVICE}", f"systemctl is-active {SERVICE}",
    ], timeout=60)[victim]
    print(f"{bold(victim)} now reads a table that does not exist. Its process is up: {r.stdout.strip() or r.status}.")
    print(f"This fleet's health check is {out.get('HealthCheck', '?')}. Watch the drill and the target group.")
    return 0 if r.ok else 1


def restore_lying(s, out: dict) -> int:
    g = group(s, out["AsgName"])
    ids = sorted(i["InstanceId"] for i in g["Instances"] if i["LifecycleState"] == "InService")
    online = sorted(labkit.ssm_online(s, ids))
    if not online:
        print("No online instance to restore. If the group replaced the liar, there is nothing to undo.")
        return 0
    results = labkit.run_command(s, online, [
        f"if [ -f {DROP_IN} ]; then rm -f {DROP_IN}; systemctl daemon-reload; systemctl restart {SERVICE}; echo restored; "
        "else echo untouched; fi"], timeout=90)
    for iid, r in sorted(results.items()):
        print(f"  {iid}: {r.stdout.strip() or r.status}")
    return 0 if all(r.ok for r in results.values()) else 1


def cmd_break(args) -> int:
    s = labkit.session_from_args(args)
    return break_lying(s, outputs(s))


def cmd_restore(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    return restore_az(s, out) if args.name == "az" else restore_lying(s, out)


# ---------------------------------------------------------------- cleanup and catchup

def cmd_cleanup(args) -> int:
    s = labkit.session_from_args(args)
    ddb = s.client("dynamodb")
    table = labkit.platform_param(s, "scores/table")
    if table_status(s, COPY_TABLE):
        ddb.delete_table(TableName=COPY_TABLE)
        print(f"Deleting {COPY_TABLE}.")
    else:
        print(f"{COPY_TABLE}: already gone.")
    if read_bad_write(s):
        s.client("ssm").delete_parameter(Name=BAD_WRITE_PARAM)
        print(yellow(f"Deleted {BAD_WRITE_PARAM}.") + " If the scores were never repaired, check repaired will say which.")
    drills = [i["game_id"] for i in scan_all(s, table) if str(i.get("game_id", "")).startswith(DRILL_PREFIX)]
    for gid in drills:
        ddb.delete_item(TableName=table, Key={"game_id": {"S": gid}})
    print(f"Drill items deleted: {len(drills)}.")
    cw = s.client("cloudwatch")
    if cw.describe_alarms(AlarmNames=[COMPOSITE], AlarmTypes=["CompositeAlarm"])["CompositeAlarms"]:
        cw.delete_alarms(AlarmNames=[COMPOSITE])
        print(f"Deleted the composite alarm {COMPOSITE}.")
    return 0


def delete_restored_copy(s) -> int:
    """Delete the point-in-time copy ``COPY_TABLE`` if it exists: 0 when gone or kept on purpose, 1 when it cannot be yet.

    Only that one name is ever deleted, never the platform's scores table. While a bad write is recorded
    and not yet repaired, the copy is the repair's source, so it is kept and the reason printed.
    """
    if COPY_TABLE == labkit.platform_param(s, "scores/table", default=None):
        labkit.die(f"{COPY_TABLE} is the platform's scores table; refusing to delete it.")
    copy = table_status(s, COPY_TABLE)
    if copy is None:
        print(dim(f"  {COPY_TABLE}: not there"))
        return 0
    if read_bad_write(s):
        print(yellow(f"  Kept {COPY_TABLE}:") + " a bad write is recorded and not repaired yet, and the copy is what "
              "repairs it. Run python tools/lab10.py repair, then python tools/lab10.py predestroy. "
              "Until then it bills for storage (cents a month).")
        return 0
    if copy.get("TableStatus") != "ACTIVE":
        print(red(f"  {COPY_TABLE} is {copy.get('TableStatus')}") + " (a restore still running?), so it cannot be deleted yet. "
              "Run python tools/lab10.py predestroy again once it is ACTIVE.")
        return 1
    s.client("dynamodb").delete_table(TableName=COPY_TABLE)
    print(green(f"  Deleting {COPY_TABLE}") + dim("  (the point-in-time copy; it belongs to no stack)"))
    return 0


def delete_composite(s) -> None:
    cw = s.client("cloudwatch")
    if cw.describe_alarms(AlarmNames=[COMPOSITE], AlarmTypes=["CompositeAlarm"])["CompositeAlarms"]:
        cw.delete_alarms(AlarmNames=[COMPOSITE])
        print(green(f"  Deleted the composite alarm {COMPOSITE}") + dim("  (made by hand; billed per alarm)"))
    else:
        print(dim(f"  {COMPOSITE}: not there"))


def cmd_predestroy(args) -> int:
    """What this lab's sitting made by hand and bills while it exists: the restored copy and the composite alarm.

    Idempotent and quiet when nothing is there. Leaves the scores table, its drill items, the bad-write
    record and Courtside-Ops alone. ``courtside.py off`` and ``teardown`` run it before they destroy.
    """
    s = labkit.session_from_args(args)
    print(bold("Lab 10 before destroy: the restored copy and the composite alarm"))
    code = delete_restored_copy(s)
    delete_composite(s)
    return code


def cmd_catchup(args) -> int:
    print(green("Nothing to catch up for Lab 10.") + " Later labs rely only on Courtside-Ops, which "
          "courtside.py catchup deploys; the drills change nothing that stays. Session-GameDay is for one sitting.")
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python tools/lab10.py", description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines (eval \"$(python tools/lab10.py env)\")"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part with real calls"))
    p.add_argument("part", choices=[*CHECKS, "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("drill", help="one numbered write a second; prints the measured RTO and RPO"))
    p.add_argument("--label", default="drill", help="a name for this drill, used in the item id and the result row")
    p.add_argument("--seconds", type=float, default=600, help=f"stop after this long (default 600, cap {MAX_DRILL_S})")
    p.add_argument("--retries", type=int, default=0, choices=range(0, 6), metavar="N",
                   help="retries per write, with exponential backoff and jitter (default 0)")
    p.add_argument("--timeout", type=float, default=2.0, help="seconds to wait for each request (default 2)")
    p.set_defaults(run=cmd_drill)

    p = labkit.add_common_args(sub.add_parser("outage", help="an AZ is down: terminate every group instance that appears there"))
    p.add_argument("az", choices=["a", "b"])
    p.add_argument("--minutes", type=float, default=15, help=f"how long the outage lasts (default 15, cap {MAX_OUTAGE_MIN})")
    p.set_defaults(run=cmd_outage)

    p = labkit.add_common_args(sub.add_parser("bad-write", help="the buggy script: swap the scores of the latest final games"))
    p.set_defaults(run=cmd_bad_write)

    p = labkit.add_common_args(sub.add_parser("pitr", help="the restorable window of the scores table"))
    p.add_argument("--wait", action="store_true", help="wait (up to 10 minutes) until the moment before the bad write is restorable")
    p.set_defaults(run=cmd_pitr)

    p = labkit.add_common_args(sub.add_parser("compare", help=f"the live scores table against {COPY_TABLE}"))
    p.set_defaults(run=cmd_compare)

    p = labkit.add_common_args(sub.add_parser("repair", help=f"copy back only the damaged items from {COPY_TABLE}"))
    p.set_defaults(run=cmd_repair)

    p = labkit.add_common_args(sub.add_parser("break", help="stretch: inject a fault through the API"))
    p.add_argument("name", choices=["lying-instance"])
    p.set_defaults(run=cmd_break)

    p = labkit.add_common_args(sub.add_parser("restore", help="undo an outage (az) or a break"))
    p.add_argument("name", choices=["az", "lying-instance"])
    p.set_defaults(run=cmd_restore)

    p = labkit.add_common_args(sub.add_parser("cleanup", help="delete the restored copy, drill items, the record and the composite alarm"))
    p.set_defaults(run=cmd_cleanup)

    p = labkit.add_common_args(sub.add_parser("predestroy", help=f"delete {COPY_TABLE} and the composite alarm, "
                                              "if there (idempotent; off and teardown run it)"))
    p.set_defaults(run=cmd_predestroy)

    p = labkit.add_common_args(sub.add_parser("catchup", help="what later labs need from this one (nothing by hand)"))
    p.set_defaults(run=cmd_catchup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
