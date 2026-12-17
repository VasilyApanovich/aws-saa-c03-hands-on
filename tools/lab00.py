#!/usr/bin/env python3
"""lab00: the tip-off build's tool. Seeds the season and checks the platform it built.

    python tools/lab00.py env                 export lines: API_URL, API_ID, SITE_URL, SCORES_TABLE, ...
    python tools/lab00.py seed                load the 24-game schedule and play the first 6 games to a final score
    python tools/lab00.py check api           Part 2: the API answers with the season
    python tools/lab00.py check site          Part 3: the site at its current address, its config.js, CORS while v0 exists
    python tools/lab00.py check bpa           Part 4: the v0 bucket is public through its policy alone (skipped once retired)
    python tools/lab00.py check cors          stretch: the API admits the site's origin and no other
    python tools/lab00.py check write         stretch: a signed PUT is accepted, an unsigned one refused
    python tools/lab00.py check all           everything Lab 0 leaves running is healthy
    python tools/lab00.py score g007 54 49    stretch: write a score through PUT /api/scores/{game_id}, signed
    python tools/lab00.py catchup             the by-hand step later labs rely on (the seed), idempotently

What ``seed`` does, in Python terms: it asks ``tools/gamesim.py`` for the
season (a list of 24 dicts, the same every run), writes one item per game to the
scores table with status ``scheduled``, then simulates the first games
play by play and stores each one's final score with status ``final``. Both
writes are conditional, so running it twice changes nothing, and it never
overwrites a game a later lab has moved on (a ``live`` game, for example).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gamesim  # noqa: E402
import labkit  # noqa: E402
from labkit import Checklist, dim  # noqa: E402

SCORES_STACK = "Courtside-Scores"
SITE_STACK = "Courtside-SiteV0"
FINALS = 6
UA = "courtside-lab00"
# A path no lab will ever add a route for: the catch-all must answer it with 404.
# (Not /api/stats, which Lab 4 builds; a check that passes today must pass after it.)
UNBUILT = "/api/not-built-yet"


# ---------------------------------------------------------------- the season as table items

def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scheduled_items(updated_at: str = "") -> list:
    """One table item per game of ``gamesim.schedule()``, all ``scheduled`` at 0-0."""
    return [{
        "game_id": g["game_id"], "date": g["date"], "home": g["home"], "away": g["away"],
        "home_score": 0, "away_score": 0, "status": "scheduled", "last_seq": 0, "updated_at": updated_at,
    } for g in gamesim.schedule()]


def final_result(game_id: str) -> dict:
    """The final score of a scheduled game, simulated play by play: home_score, away_score, last_seq."""
    g = gamesim.scheduled_game(game_id)
    events = gamesim.simulate_game(game_id, g["home"], g["away"], seed=gamesim.DEFAULT_SEED)
    last = events[-1]
    return {"home_score": int(last["home_score"]), "away_score": int(last["away_score"]), "last_seq": int(last["seq"])}


def seed_table(session, table_name: str, finals: int = FINALS, out=print) -> dict:
    """Write the schedule, then the first ``finals`` results. Conditional writes: safe to repeat."""
    ddb = session.client("dynamodb")
    stamp = now_iso()
    created = finished = 0
    for item in scheduled_items(stamp):
        try:
            ddb.put_item(
                TableName=table_name,
                Item=to_attrs(item),
                ConditionExpression="attribute_not_exists(game_id)",
            )
            created += 1
        except ddb.exceptions.ConditionalCheckFailedException:
            pass  # already there; leave it as it is
    for g in gamesim.schedule()[:finals]:
        r = final_result(g["game_id"])
        try:
            ddb.update_item(
                TableName=table_name,
                Key={"game_id": {"S": g["game_id"]}},
                UpdateExpression="SET home_score = :h, away_score = :a, #s = :final, last_seq = :seq, updated_at = :t",
                ConditionExpression="#s = :scheduled",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={
                    ":h": {"N": str(r["home_score"])}, ":a": {"N": str(r["away_score"])},
                    ":final": {"S": "final"}, ":scheduled": {"S": "scheduled"},
                    ":seq": {"N": str(r["last_seq"])}, ":t": {"S": stamp},
                },
            )
            finished += 1
            out(f"  {g['game_id']}  {g['date']}  {g['away']:>9} {r['away_score']:>3}  at  {g['home']:<9} {r['home_score']:>3}  final")
        except ddb.exceptions.ConditionalCheckFailedException:
            pass  # already final, or a later lab has it live
    return {"created": created, "finished": finished}


def to_attrs(item: dict) -> dict:
    """A plain dict as DynamoDB attribute values (strings and whole numbers only)."""
    return {k: ({"N": str(v)} if isinstance(v, int) else {"S": str(v)}) for k, v in item.items()}


# ---------------------------------------------------------------- HTTP without signing

def http(method: str, url: str, headers: Optional[dict] = None, body: Optional[bytes] = None, timeout: float = 10):
    """(status, headers as a lower-case dict, body text). Network failures give status 0."""
    req = urllib.request.Request(url, data=body, method=method, headers={"User-Agent": UA, **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as err:
        return 0, {}, str(err)


# ---------------------------------------------------------------- wiring
#
# Lab 0's checks must hold for the platform as it is after every later lab:
# Lab 4 adds routes, and Lab 8 puts the site behind CloudFront and retires
# Courtside-SiteV0. So the site is always checked at its *current* address
# (labkit.site_url's rule), and the version-0 bucket is optional: its own
# assertions (public website endpoint, CORS for its origin, Block Public
# Access) run only while it exists.

def scores_outputs(session) -> dict:
    return labkit.stack_outputs(session, SCORES_STACK)


def site_state(session) -> dict:
    """Where Courtside's front end lives now.

    ``url``: the product's address (``https://<edge/domain>`` once Lab 8's CloudFront
    exists, else the version-0 website), or None when no site is deployed.
    ``mode``: ``"edge"``, ``"v0"`` or None. ``config_api``: what ``config.js`` must
    say (``/api`` behind CloudFront, ``<api/url>/api`` on version 0).
    ``v0_url`` and ``v0_bucket``: the version-0 site, None once Lab 8 retired it.
    """
    edge = labkit.platform_param(session, "edge/domain", default=None)
    v0_url = labkit.platform_param(session, "site/v0-url", default=None)
    v0_bucket = labkit.platform_param(session, "site/v0-bucket", default=None)
    if edge:
        return {"mode": "edge", "url": f"https://{edge}", "config_api": "/api", "v0_url": v0_url, "v0_bucket": v0_bucket}
    if v0_url:
        api = labkit.api_url(session)
        return {"mode": "v0", "url": v0_url.rstrip("/"), "config_api": f"{api}/api", "v0_url": v0_url, "v0_bucket": v0_bucket}
    return {"mode": None, "url": None, "config_api": None, "v0_url": None, "v0_bucket": v0_bucket}


def site_origin(site_url: str) -> str:
    return site_url.rstrip("/")


# ---------------------------------------------------------------- subcommands

def cmd_env(args) -> int:
    s = labkit.session_from_args(args)
    out = scores_outputs(s)
    api, table, fn, logs = labkit.require_outputs(out, "ApiUrl", "TableName", "FunctionName", "LogGroupName",
                                                  stack_name=SCORES_STACK)
    site = site_state(s)
    labkit.print_env({
        "API_URL": api,
        "API_ID": out.get("ApiId"),
        "SCORES_TABLE": table,
        "FUNCTION_NAME": fn,
        "LOG_GROUP": logs,
        "FUNCTION_ROLE": out.get("FunctionRoleName"),
        "SITE_URL": site["url"],
        "SITE_BUCKET": site["v0_bucket"],
    })
    return 0


def cmd_seed(args) -> int:
    s = labkit.session_from_args(args)
    table = labkit.platform_param(s, "scores/table")
    print(labkit.bold(f"Seeding {table}: 24 scheduled games, the first {args.games} played to a final score"))
    result = seed_table(s, table, args.games)
    print(f"  {result['created']} game(s) added, {result['finished']} game(s) finished"
          + dim("  (zero means it was already done: seeding is idempotent)"))
    return 0


def check_api(s, board: Checklist) -> None:
    api = labkit.api_url(s)
    status, _, body = http("GET", f"{api}/api/scores")
    board.check("GET /api/scores answers 200", status == 200, f"HTTP {status}",
                hint="500 means the function failed: read its log group (Part 2). 404: is the stack deployed?")
    if status != 200:
        return
    games = json.loads(body).get("games", [])
    board.check("The season is there (24 games)", len(games) == 24, f"{len(games)} games",
                hint="Run: python tools/lab00.py seed")
    finals = [g for g in games if g.get("status") == "final"]
    board.check("Some games have a final score", len(finals) >= 1, f"{len(finals)} final")
    status, _, body = http("GET", f"{api}/api/scores/g001")
    board.check("GET /api/scores/g001 answers 200", status == 200, f"HTTP {status}")
    status, _, _ = http("GET", f"{api}{UNBUILT}")
    board.check("A route no lab has built yet answers 404", status == 404, f"HTTP {status}")


def check_site(s, board: Checklist) -> None:
    st = site_state(s)
    board.check("Courtside has a published address", bool(st["url"]), st["url"] or "no /courtside/site/v0-url or /courtside/edge/domain",
                hint="(cd infra && npx cdk deploy Courtside-SiteV0 --profile sandbox)")
    if not st["url"]:
        return
    status, _, body = http("GET", st["url"] + "/")
    board.check("The site's front page answers 200", status == 200 and "Courtside" in body, f"HTTP {status} from {st['url']}",
                hint="403 means the bucket is not public: Block Public Access, or the bucket policy (Part 4).")
    status, _, body = http("GET", st["url"] + "/config.js")
    board.check("config.js points at the API", status == 200 and f'"{st["config_api"]}"' in body,
                body.strip().splitlines()[-1] if status == 200 and body.strip() else f"HTTP {status}",
                hint=("Redeploy Courtside-SiteV0 after Courtside-Scores: it reads /courtside/api/url at deploy time."
                      if st["mode"] == "v0" else "config.js behind CloudFront must say api: \"/api\" (Lab 8)."))
    if st["mode"] == "edge":
        status, _, _ = http("GET", st["url"] + "/api/scores")
        board.check("The scores answer through the site's own address", status == 200, f"HTTP {status}",
                    hint="CloudFront's /api/* behaviour forwards to the shared API (Lab 8).")
        if st["v0_url"]:
            status, _, _ = http("GET", st["v0_url"].rstrip("/") + "/")
            board.check("The version-0 site still answers until Lab 8 retires it", status == 200, f"HTTP {status}")
    check_cors(s, board, st)


def check_cors(s, board: Checklist, st: Optional[dict] = None) -> None:
    api = labkit.api_url(s)
    st = st or site_state(s)
    if st["v0_url"]:
        origin = site_origin(st["v0_url"])
        status, headers, _ = http("GET", f"{api}/api/scores", headers={"Origin": origin})
        allowed = headers.get("access-control-allow-origin")
        board.check("The API admits the version-0 site's origin (CORS)", status == 200 and allowed == origin,
                    f"HTTP {status}, access-control-allow-origin: {allowed or '(none)'}",
                    hint="The browser drops a response without this header. Compare AllowedOrigin in the stack outputs.")
        status, headers, _ = http("GET", f"{api}{UNBUILT}", headers={"Origin": origin})
        board.check("An unbuilt route's 404 also carries the CORS header", status == 404
                    and headers.get("access-control-allow-origin") == origin,
                    f"HTTP {status}, access-control-allow-origin: {headers.get('access-control-allow-origin') or '(none)'}")
    else:
        board.note("Version 0 is retired: the site and the API share CloudFront's address, so the browser needs no CORS.")
    status, headers, _ = http("GET", f"{api}/api/scores", headers={"Origin": "https://elsewhere.example"})
    board.check("Another origin is not admitted", "access-control-allow-origin" not in headers,
                headers.get("access-control-allow-origin") or "no header")


def check_bpa(s, board: Checklist) -> None:
    st = site_state(s)
    bucket = st["v0_bucket"]
    if not bucket:
        board.note("Courtside-SiteV0 is retired (Lab 8): no public bucket left, so nothing to check here.")
        return
    try:
        cfg = s.client("s3").get_public_access_block(Bucket=bucket)["PublicAccessBlockConfiguration"]
    except labkit.ClientError as err:
        cfg = {} if labkit.error_code(err) == "NoSuchPublicAccessBlockConfiguration" else None
        if cfg is None:
            raise
    board.check("Block Public Access: ACLs still blocked", bool(cfg.get("BlockPublicAcls")) and bool(cfg.get("IgnorePublicAcls")),
                json.dumps(cfg), hint="Public access should come from the bucket policy, never from ACLs.")
    board.check("Block Public Access lets the bucket policy work", not cfg.get("BlockPublicPolicy") and not cfg.get("RestrictPublicBuckets"),
                f"BlockPublicPolicy={cfg.get('BlockPublicPolicy')}, RestrictPublicBuckets={cfg.get('RestrictPublicBuckets')}",
                hint="RestrictPublicBuckets=true makes S3 ignore a public bucket policy.")
    status, _, _ = http("GET", (st["v0_url"] or "").rstrip("/") + "/")
    board.check("Anyone can load the version-0 site", status == 200, f"HTTP {status}")


def check_write(s, board: Checklist) -> None:
    api = labkit.api_url(s)
    status, _, body = http("GET", f"{api}/api/scores/g001")
    if status != 200:
        board.check("GET /api/scores/g001 answers 200", False, f"HTTP {status}", hint="Run: python tools/lab00.py seed")
        return
    game = json.loads(body)
    same = {"home_score": game["home_score"], "away_score": game["away_score"], "status": game["status"]}
    r = labkit.signed_request(s, "PUT", f"{api}/api/scores/g001", same)
    board.check("A signed PUT /api/scores/g001 is accepted", r.status == 200, f"HTTP {r.status} {r.body[:120].decode('utf-8', 'replace')}",
                hint="500: the function's policy needs dynamodb:UpdateItem on the table. 403: the caller lacks execute-api:Invoke.")
    status, _, body = http("PUT", f"{api}/api/scores/g001", headers={"content-type": "application/json"},
                           body=json.dumps(same).encode())
    board.check("An unsigned PUT is refused with 403", status == 403, f"HTTP {status} {body[:80]}")


def cmd_check(args) -> int:
    s = labkit.session_from_args(args)
    part = args.part
    board = Checklist(f"Lab 0 · check {part}")
    if part in ("api", "all"):
        check_api(s, board)
    if part in ("site", "all"):
        check_site(s, board)
    if part in ("bpa", "all"):
        check_bpa(s, board)
    if part == "cors":
        check_cors(s, board)
    if part in ("write", "all"):
        check_write(s, board)
    return board.finish()


def cmd_score(args) -> int:
    s = labkit.session_from_args(args)
    api = labkit.api_url(s)
    body = {"home_score": args.home_score, "away_score": args.away_score}
    if args.status:
        body["status"] = args.status
    url = f"{api}/api/scores/{args.game_id}"
    print(dim(f"PUT {url}  {json.dumps(body)}  (signed with SigV4 as {labkit.whoami(s)['Arn']})"))
    r = labkit.signed_request(s, "PUT", url, body)
    print(f"HTTP {r.status}")
    print(r.body.decode('utf-8', 'replace'))
    return 0 if r.status == 200 else 1


def cmd_catchup(args) -> int:
    # Only the table: nothing here depends on the version-0 site, so it is safe
    # in every later state, including after Lab 8 has retired Courtside-SiteV0.
    print(labkit.bold("Lab 0 catch-up: the season seed (the only by-hand step later labs rely on)"))
    return cmd_seed(argparse.Namespace(**{**vars(args), "games": FINALS}))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python tools/lab00.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="export lines for the shell: eval \"$(python tools/lab00.py env)\""))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("seed", help="load the schedule and play the first games to a final score"))
    p.add_argument("--games", type=int, default=FINALS, choices=range(0, 25), metavar="N",
                   help=f"how many games to play to a final score (default {FINALS})")
    p.set_defaults(run=cmd_seed)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying real calls"))
    p.add_argument("part", choices=["api", "site", "bpa", "cors", "write", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("score", help="write a score through the IAM-authorized PUT route"))
    p.add_argument("game_id")
    p.add_argument("home_score", type=int)
    p.add_argument("away_score", type=int)
    p.add_argument("--status", choices=["scheduled", "live", "final"])
    p.set_defaults(run=cmd_score)

    p = labkit.add_common_args(sub.add_parser("catchup", help="the worked-answer by-hand steps (the seed), idempotent"))
    p.set_defaults(run=cmd_catchup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
