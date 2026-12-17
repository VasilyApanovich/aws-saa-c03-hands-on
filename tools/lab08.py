#!/usr/bin/env python3
"""lab08: Courtside at the edge. CloudFront in front of the site and the API, then Route 53 policies.

    python tools/lab08.py env                       export lines for the page's shell variables
    python tools/lab08.py check edge|bypass|api|panels|retired|score|dns|all
    python tools/lab08.py score bump|reset          write g006's score straight to the API (signed PUT)
    python tools/lab08.py watch [--seconds 60]      read g006 through CloudFront and straight from the API, side by side
    python tools/lab08.py resolve --name scores|live [--count 100]
    python tools/lab08.py hits [--tracking]         stretch: cache hit ratio for a burst of /api/stats requests
    python tools/lab08.py catchup                   retire version 0 and put g006 back (idempotent)

What the tool reads: the ``edge/…`` parameters Courtside-Edge publishes, the
shared API's ``api/url``, and Session-Dns's outputs. It never reports what a
template says; it sends the request and reports what came back.

``score`` writes through the API's own address, never through CloudFront: the
PUT route needs a SigV4 signature, the signature covers the host name, and the
distribution only allows GET, HEAD and OPTIONS on /api/*. ``score reset`` puts
g006 back to the final score Lab 0's seed gave it (the same simulation).
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labkit  # noqa: E402
from labkit import Checklist, ClientError, bold, dim, error_code, green, red, yellow  # noqa: E402

EDGE_STACK = "Courtside-Edge"
DNS_STACK = "Session-Dns"
OLD_STACK = "Courtside-SiteV0"
GAME = "g006"
RESOLVER_FUNCTION = "courtside-lab08-resolver"
API_CACHE_POLICY = "courtside-api-scoreboard"
# The managed origin request policy for API Gateway and function URL origins:
# every viewer header, cookie and query string except Host.
ALL_VIEWER_EXCEPT_HOST = "b689b0a8-53d0-40ab-baf2-68738e2966ac"
CORRECT_TTL = 5
MAX_HEALTHY_TTL = 10
# The probe route of every panel (src/web/README.md), so "lit before, lit after" can be tested.
PANEL_PROBES = ("/api/scores", "/api/stats", "/api/plays/g001", "/api/film", "/api/standings", "/api/shots/zones")
DNS_LABELS = {"192.0.2.10": "blue (weight 75)", "192.0.2.20": "green (weight 25)",
              "192.0.2.30": "primary", "192.0.2.40": "secondary"}
DNS_NAMES = {"scores": "scores.courtside.internal", "live": "live.courtside.internal"}
UA = "courtside-lab08"


# ---------------------------------------------------------------- HTTP

def http(method: str, url: str, timeout: float = 10.0, body: Optional[bytes] = None) -> tuple:
    """``(status, headers as a lower-case dict, body text)``. Redirects are not followed; status 0 when nothing answered."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):  # noqa: D401
            return None

    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(url, method=method, data=body, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with opener.open(req, timeout=timeout) as res:
            return res.status, {k.lower(): v for k, v in res.headers.items()}, res.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        return err.code, {k.lower(): v for k, v in err.headers.items()}, err.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as err:
        return 0, {}, str(err)


def parse_json(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


# ---------------------------------------------------------------- wiring

def optional_outputs(session, stack: str) -> Optional[dict]:
    """Outputs of ``stack``, or None when it is not deployed or not usable."""
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"]
    except ClientError as err:
        if error_code(err) == "ValidationError":
            return None
        raise
    if stacks[0]["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE"):
        return None
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def stack_status(session, stack: str) -> Optional[str]:
    """The stack's status, or None when CloudFormation has no such stack."""
    try:
        return session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"][0]["StackStatus"]
    except ClientError as err:
        if error_code(err) == "ValidationError":
            return None
        raise


def edge_domain(session) -> str:
    return labkit.platform_param(session, "edge/domain")


def edge_base(session) -> str:
    return f"https://{edge_domain(session)}"


def old_site_url(session) -> str:
    """Version 0's address: its parameter while it exists, else the same name Lab 0 computes."""
    url = labkit.platform_param(session, "site/v0-url", default=None)
    if url:
        return url.rstrip("/")
    region = getattr(session, "region_name", None) or labkit.HOME_REGION
    account = labkit.whoami(session)["Account"]
    return f"http://courtside-site-v0-{account}-{region}.s3-website-{region}.amazonaws.com"


def direct_s3_url(bucket: str, region: str, key: str = "index.html") -> str:
    return f"https://{bucket}.s3.{region}.amazonaws.com/{key}"


def seeded_final(game_id: str) -> dict:
    """The final score Lab 0's seed wrote for ``game_id`` (same simulation, same seed)."""
    import lab00  # noqa: PLC0415 - only needed here
    return lab00.final_result(game_id)


def api_behaviour(session, dist_id: str) -> Optional[dict]:
    config = session.client("cloudfront").get_distribution_config(Id=dist_id)["DistributionConfig"]
    for b in (config.get("CacheBehaviors") or {}).get("Items", []) or []:
        if b.get("PathPattern") == "/api/*":
            return b
    return None


def cache_ttls(session, policy_id: str) -> dict:
    cfg = session.client("cloudfront").get_cache_policy(Id=policy_id)["CachePolicy"]["CachePolicyConfig"]
    params = cfg.get("ParametersInCacheKeyAndForwardedToOrigin", {})
    return {"min": cfg.get("MinTTL"), "default": cfg.get("DefaultTTL"), "max": cfg.get("MaxTTL"),
            "query": (params.get("QueryStringsConfig") or {}).get("QueryStringBehavior")}


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    domain = labkit.platform_param(session, "edge/domain", default=None)
    env = {
        "API_URL": labkit.api_url(session),
        "EDGE_DOMAIN": domain,
        "EDGE_URL": f"https://{domain}" if domain else None,
        "DIST_ID": labkit.platform_param(session, "edge/distribution-id", default=None),
        "SITE_BUCKET": labkit.platform_param(session, "edge/site-bucket", default=None),
        "OLD_SITE_URL": old_site_url(session),
        "GAME": GAME,
    }
    dns = optional_outputs(session, DNS_STACK)
    if dns:
        env["HEALTH_CHECK_ID"] = dns.get("HealthCheckId")
        env["ZONE_ID"] = dns.get("ZoneId")
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- checks

def check_edge(session, board: Checklist) -> None:
    domain = labkit.platform_param(session, "edge/domain", default=None)
    board.check("Courtside-Edge published /courtside/edge/domain", bool(domain), domain or "missing",
                hint=f"(cd infra && npx cdk deploy {EDGE_STACK} --profile sandbox)")
    if not domain:
        return
    base = f"https://{domain}"
    status, headers, body = http("GET", base + "/")
    board.check("https://<edge>/ serves Courtside (the default root object)", status == 200 and "Courtside" in body,
                f"HTTP {status}, x-cache: {headers.get('x-cache', '-')}",
                hint="403 AccessDenied: the bucket policy does not let this distribution read (Part 1).")
    status, _, body = http("GET", base + "/config.js")
    board.check('config.js points the panels at "/api"', status == 200 and '"/api"' in body,
                body.strip().splitlines()[-1][:80] if status == 200 and body.strip() else f"HTTP {status}")
    status, headers, _ = http("GET", f"http://{domain}/")
    board.check("Plain HTTP is redirected to HTTPS", status in (301, 302, 307, 308)
                and headers.get("location", "").startswith("https://"), f"HTTP {status}")


def check_bypass(session, board: Checklist) -> None:
    bucket = labkit.platform_param(session, "edge/site-bucket")
    region = getattr(session, "region_name", None) or labkit.HOME_REGION
    status, _, body = http("GET", direct_s3_url(bucket, region))
    board.check("Straight to S3, around CloudFront, is refused", status == 403, f"HTTP {status}",
                hint="Anything but 403 means the bucket is readable without CloudFront. Block Public Access must stay on.")
    status, _, body = http("GET", edge_base(session) + "/no-such-page.html")
    board.check("A missing key through CloudFront is 403, not 404 (no s3:ListBucket for CloudFront)",
                status == 403, f"HTTP {status}")


def check_api(session, board: Checklist) -> None:
    base = edge_base(session)
    status, headers, body = http("GET", base + "/api/scores")
    data = parse_json(body)
    board.check("GET <edge>/api/scores answers with the season", status == 200 and isinstance(data, dict)
                and isinstance(data.get("games"), list), f"HTTP {status}, x-cache: {headers.get('x-cache', '-')}",
                hint="A 403 or 502 here is the API origin: its domain, HTTPS, or the Host header.")
    status, _, _ = http("PUT", base + f"/api/scores/{GAME}", body=b"{}")
    board.check("A PUT through CloudFront is refused (only GET, HEAD, OPTIONS reach the API)", status == 403,
                f"HTTP {status}")
    dist_id = labkit.platform_param(session, "edge/distribution-id")
    behaviour = api_behaviour(session, dist_id)
    if behaviour is None:
        board.fail("The distribution has an /api/* behaviour", "not found")
        return
    methods = sorted((behaviour.get("AllowedMethods") or {}).get("Items", []))
    board.check("/api/* allows only GET, HEAD and OPTIONS", methods == ["GET", "HEAD", "OPTIONS"], ", ".join(methods))
    board.check("/api/* forwards everything except Host (AllViewerExceptHostHeader)",
                behaviour.get("OriginRequestPolicyId") == ALL_VIEWER_EXCEPT_HOST, behaviour.get("OriginRequestPolicyId", "none"))
    ttls = cache_ttls(session, behaviour["CachePolicyId"])
    board.check(f"/api/* keeps an answer for at most {MAX_HEALTHY_TTL} s", (ttls["max"] or 0) <= MAX_HEALTHY_TTL,
                f"min {ttls['min']} / default {ttls['default']} / max {ttls['max']} s",
                hint=f"Redeploy without the fault: (cd infra && npx cdk deploy {EDGE_STACK} --profile sandbox)")
    board.check("/api/* caches at all (minimum TTL above 0 overrides the API's no-store)", (ttls["min"] or 0) > 0,
                f"min {ttls['min']} s")


def check_panels(session, board: Checklist) -> None:
    """Every panel route that answers straight from the API answers the same through CloudFront.

    Any 2xx counts as lit: the standings route answers 202 while Lab 7's Aurora
    cluster wakes from a pause, and the two reads may straddle the moment it wakes.
    """
    api = labkit.api_url(session)
    base = edge_base(session)
    for path in PANEL_PROBES:
        direct, _, _ = http("GET", api + path)
        edge, _, _ = http("GET", base + path)
        lit = 200 <= direct < 300
        label = "lit" if lit else "not built yet"
        same = (200 <= edge < 300) if lit else (edge == direct or edge in (403, 404))
        board.check(f"{path:<18} {label:<14} straight {direct}, through CloudFront {edge}", same,
                    hint="A panel that is lit on the API must be lit through CloudFront too.")


def check_retired(session, board: Checklist) -> None:
    status = stack_status(session, OLD_STACK)
    board.check(f"{OLD_STACK} is gone", status in (None, "DELETE_COMPLETE"), status or "no such stack",
                hint=f"(cd infra && npx cdk destroy {OLD_STACK} --profile sandbox)")
    old = old_site_url(session)
    code, _, _ = http("GET", old + "/")
    board.check("The version-0 address no longer serves Courtside", code != 200, f"{old}: HTTP {code}")
    board.check("courtside.py open now prints the CloudFront address",
                labkit.site_url(session).startswith("https://"), labkit.site_url(session))


def check_score(session, board: Checklist) -> None:
    status, _, body = http("GET", f"{labkit.api_url(session)}/api/scores/{GAME}")
    game = parse_json(body) or {}
    want = seeded_final(GAME)
    if status != 200 or game.get("status") != "final":
        board.note(f"{GAME} is {game.get('status', 'missing')} (HTTP {status}); not a seeded final, so not compared.")
        return
    same = game.get("home_score") == want["home_score"] and game.get("away_score") == want["away_score"]
    board.check(f"{GAME} carries its real final score again", same,
                f"{game.get('home_score')}-{game.get('away_score')} (seeded {want['home_score']}-{want['away_score']})",
                hint="python tools/lab08.py score reset")


def check_dns(session, board: Checklist) -> None:
    if optional_outputs(session, DNS_STACK) is None:
        board.fail(f"{DNS_STACK} is deployed", "not found", hint=f"(cd infra && npx cdk deploy {DNS_STACK} --profile sandbox)")
        return
    result = invoke_resolver(session, DNS_NAMES["scores"], 60)
    seen = set(result.get("answers", {}))
    board.check("The weighted name returns both answers", {"192.0.2.10", "192.0.2.20"} <= seen,
                ", ".join(f"{ip}: {n}" for ip, n in sorted(result.get("answers", {}).items())) or "no answers",
                hint="Only one answer every time means something cached it; read the TTL in the zone.")
    result = invoke_resolver(session, DNS_NAMES["live"], 10)
    board.check("The failover name answers", bool(result.get("answers")),
                ", ".join(f"{DNS_LABELS.get(ip, ip)}: {n}" for ip, n in result.get("answers", {}).items()) or "no answers")


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    parts = {
        "edge": ("Part 1 · Courtside through CloudFront", [check_edge]),
        "bypass": ("Part 1 · only CloudFront can read the bucket", [check_bypass]),
        "api": ("Part 3 · /api/* behind CloudFront", [check_api]),
        "panels": ("Part 2 · every lit panel is still lit", [check_panels]),
        "retired": ("Part 2 · version 0 is retired", [check_retired]),
        "score": ("Part 3 · the test score is undone", [check_score]),
        "dns": ("Part 4 · the private zone answers", [check_dns]),
        "all": ("Lab 8 · Courtside's front door is healthy",
                [check_edge, check_bypass, check_api, check_panels, check_retired, check_score]),
    }
    title, checks = parts[args.part]
    board = Checklist(title)
    for fn in checks:
        fn(session, board)
    return board.finish()


# ---------------------------------------------------------------- score and watch

def read_direct(session, game_id: str) -> dict:
    status, _, body = http("GET", f"{labkit.api_url(session)}/api/scores/{game_id}")
    game = parse_json(body)
    if status != 200 or not isinstance(game, dict):
        labkit.die(f"GET /api/scores/{game_id} straight from the API answered HTTP {status}.")
    return game


def write_score(session, game_id: str, home: int, away: int, status: str) -> int:
    url = f"{labkit.api_url(session)}/api/scores/{game_id}"
    print(dim(f"PUT {url}  (signed with SigV4, straight to the API)"))
    r = labkit.signed_request(session, "PUT", url, {"home_score": home, "away_score": away, "status": status})
    if r.status != 200:
        print(red(f"HTTP {r.status}: ") + r.body.decode("utf-8", "replace")[:200])
        return 1
    print(green("Written: ") + f"{game_id} is now {home}-{away} ({status}) in the scores table.")
    return 0


def cmd_score(args) -> int:
    session = labkit.session_from_args(args)
    game = read_direct(session, args.game)
    print(f"{args.game} straight from the API: {game['home_score']}-{game['away_score']} ({game['status']})")
    if args.action == "bump":
        return write_score(session, args.game, int(game["home_score"]) + 1, int(game["away_score"]), game["status"])
    want = seeded_final(args.game)
    if game["home_score"] == want["home_score"] and game["away_score"] == want["away_score"]:
        print(green("Nothing to do: ") + f"{args.game} already has its seeded final score.")
        return 0
    return write_score(session, args.game, want["home_score"], want["away_score"], "final")


def score_line(text: str) -> str:
    game = parse_json(text)
    if not isinstance(game, dict):
        return "?"
    return f"{game.get('home_score')}-{game.get('away_score')}"


def cmd_watch(args) -> int:
    session = labkit.session_from_args(args)
    edge = f"{edge_base(session)}/api/scores/{args.game}"
    direct = f"{labkit.api_url(session)}/api/scores/{args.game}"
    print(bold(f"Watching {args.game} for {args.seconds} s, every {args.every} s"))
    print(dim(f"  edge:   {edge}\n  direct: {direct}"))
    print(f"  {'time':<9} {'direct':>7} {'edge':>7}  {'x-cache':<22} {'age':>5}")
    deadline = time.monotonic() + min(args.seconds, 600)
    while True:
        _, _, dbody = http("GET", direct)
        status, headers, ebody = http("GET", edge)
        d, e = score_line(dbody), score_line(ebody) if status == 200 else f"HTTP{status}"
        mark = "" if d == e else yellow("  stale")
        print(f"  {time.strftime('%H:%M:%S'):<9} {d:>7} {e:>7}  {headers.get('x-cache', '-'):<22} "
              f"{headers.get('age', '-'):>5}{mark}", flush=True)
        if time.monotonic() + args.every > deadline:
            return 0
        time.sleep(args.every)


# ---------------------------------------------------------------- resolve

def invoke_resolver(session, name: str, count: int) -> dict:
    payload = json.dumps({"name": name, "count": count}).encode()
    got = session.client("lambda").invoke(FunctionName=RESOLVER_FUNCTION, Payload=payload)
    body = json.loads(got["Payload"].read() or b"{}")
    if got.get("FunctionError"):
        labkit.die(f"The resolver function failed: {body.get('errorMessage', body)}")
    return body


def health_summary(session, check_id: str) -> str:
    """What the checkers saw, and whether the check is inverted (which turns their verdict upside down)."""
    r53 = session.client("route53")
    inverted = bool(r53.get_health_check(HealthCheckId=check_id)["HealthCheck"]["HealthCheckConfig"].get("Inverted"))
    observations = r53.get_health_check_status(HealthCheckId=check_id)["HealthCheckObservations"]
    ok = sum(1 for o in observations if (o.get("StatusReport") or {}).get("Status", "").startswith("Success"))
    verdict = "so Route 53 treats the primary as UNHEALTHY" if inverted and ok else (
        "so Route 53 treats the primary as healthy" if ok else "")
    return f"{ok} of {len(observations)} checkers reach CloudFront; inverted: {'yes' if inverted else 'no'}, {verdict}".rstrip(", ")


def cmd_resolve(args) -> int:
    session = labkit.session_from_args(args)
    outputs = optional_outputs(session, DNS_STACK)
    if outputs is None:
        labkit.die(f"{DNS_STACK} is not deployed. Part 4 deploys it: (cd infra && npx cdk deploy {DNS_STACK} --profile sandbox)")
    name = DNS_NAMES[args.name]
    result = invoke_resolver(session, name, args.count)
    total = result.get("count", args.count)
    print(bold(f"{name}: {total} lookups inside the arena VPC") + dim(f"  ({result.get('elapsed_ms')} ms)"))
    for ip, n in sorted(result.get("answers", {}).items(), key=lambda kv: -kv[1]):
        bar = "#" * round(40 * n / max(total, 1))
        print(f"  {ip:<12} {DNS_LABELS.get(ip, ''):<18} {n:>4}  {round(100 * n / max(total, 1)):>3}%  {bar}")
    for kind, n in result.get("errors", {}).items():
        print(red(f"  {kind}: {n}") + dim("  (no answer: is the zone attached to the arena VPC?)"))
    if args.name == "live" and outputs.get("HealthCheckId"):
        print(dim(f"  health check {outputs['HealthCheckId']}: {health_summary(session, outputs['HealthCheckId'])}"))
    return 0


# ---------------------------------------------------------------- hits (stretch)

def cmd_hits(args) -> int:
    session = labkit.session_from_args(args)
    base = f"{edge_base(session)}/api/stats"
    counts = {"hit": 0, "miss": 0, "other": 0}
    n = max(1, min(args.requests, 100))
    print(bold(f"{n} requests to /api/stats through CloudFront, 4 per second")
          + dim("  with a random utm_id each" if args.tracking else ""))
    for i in range(n):
        url = base + (f"?utm_id={secrets.token_hex(4)}" if args.tracking else "")
        status, headers, _ = http("GET", url)
        verdict = headers.get("x-cache", "").split(" ")[0].lower()
        counts["hit" if verdict in ("hit", "refreshhit") else "miss" if verdict == "miss" else "other"] += 1
        time.sleep(0.25)
    ratio = round(100 * counts["hit"] / n)
    print(f"  hits {counts['hit']}   misses {counts['miss']}   other {counts['other']}   hit ratio {ratio}%")
    return 0


# ---------------------------------------------------------------- catchup

def cmd_catchup(args) -> int:
    """The by-hand results later labs rely on: version 0 retired, and g006 back to its real score."""
    session = labkit.session_from_args(args)
    print(bold("Lab 8 catch-up"))
    status = stack_status(session, OLD_STACK)
    if status in (None, "DELETE_COMPLETE"):
        print(green(f"{OLD_STACK} is already retired."))
    else:
        print(f"{OLD_STACK} is {status}: deleting it (Part 2's cdk destroy, done through CloudFormation).")
        cfn = session.client("cloudformation")
        cfn.delete_stack(StackName=OLD_STACK)
        cfn.get_waiter("stack_delete_complete").wait(StackName=OLD_STACK, WaiterConfig={"Delay": 15, "MaxAttempts": 60})
        print(green(f"{OLD_STACK} deleted."))
    game = read_direct(session, GAME)
    want = seeded_final(GAME)
    if game.get("status") == "final" and (game["home_score"], game["away_score"]) != (want["home_score"], want["away_score"]):
        return write_score(session, GAME, want["home_score"], want["away_score"], "final")
    print(green(f"{GAME} needs no repair."))
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab08.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["edge", "bypass", "api", "panels", "retired", "score", "dns", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("score", help="write a game's score straight to the API (signed)"))
    p.add_argument("action", choices=["bump", "reset"], help="bump: home score + 1; reset: the seeded final score")
    p.add_argument("--game", default=GAME, help=f"game id (default {GAME}, a seeded final)")
    p.set_defaults(run=cmd_score)

    p = labkit.add_common_args(sub.add_parser("watch", help="the score through CloudFront and straight from the API"))
    p.add_argument("--game", default=GAME)
    p.add_argument("--seconds", type=int, default=60, help="how long to watch (max 600)")
    p.add_argument("--every", type=float, default=3, help="seconds between reads")
    p.set_defaults(run=cmd_watch)

    p = labkit.add_common_args(sub.add_parser("resolve", help="resolve a private name many times inside the VPC"))
    p.add_argument("--name", choices=sorted(DNS_NAMES), default="scores")
    p.add_argument("--count", type=int, default=100, help="lookups (1-500)")
    p.set_defaults(run=cmd_resolve)

    p = labkit.add_common_args(sub.add_parser("hits", help="stretch: cache hit ratio for a burst of requests"))
    p.add_argument("--requests", type=int, default=40, help="how many (max 100)")
    p.add_argument("--tracking", action="store_true", help="add a random utm_id to every request")
    p.set_defaults(run=cmd_hits)

    p = labkit.add_common_args(sub.add_parser("catchup", help="retire version 0 and repair g006 (idempotent)"))
    p.set_defaults(run=cmd_catchup)
    return parser


if __name__ == "__main__":
    labkit.run_cli(build_parser())
