#!/usr/bin/env python3
"""lab03: the tool for Lab 3, the stats API on an Auto Scaling group.

    python tools/lab03.py env                  export lines for the page's shell variables
    python tools/lab03.py check quota          the vCPU quota and what is already running
    python tools/lab03.py check network        is the arena VPC ready for a fleet with no NAT gateway?
    python tools/lab03.py check fleet          Session-Fleet is up: healthy targets in two AZs, scores served
    python tools/lab03.py check scaled         a scale-out happened (or was refused by the vCPU quota)
    python tools/lab03.py check healed         ELB health checks are on and every instance is healthy
    python tools/lab03.py check sg             the instance security group admits the load balancer again
    python tools/lab03.py check all            the fleet is healthy and nothing broken is left (wrap-up)
    python tools/lab03.py load                 CPU-heavy requests at the load balancer (bounded)
    python tools/lab03.py watch                capacity, target health and alarms every few seconds
    python tools/lab03.py imds                 IMDSv1 versus IMDSv2, from inside one instance
    python tools/lab03.py break zombie         stop the service on one instance (the instance keeps running)
    python tools/lab03.py break wrong-sg       swap the load balancer's rule on the instances for a wrong one
    python tools/lab03.py restore <name>       undo a break
    python tools/lab03.py spot [--solution]    stretch: apply the mixed instances policy you wrote
    python tools/lab03.py catchup              nothing to do: this lab leaves nothing behind

Everything here works on Session-Fleet (a session stack) and on platform
parameters. Every loop is bounded; ``load`` is capped by ``labkit.run_load``.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import labkit
from labkit import Checklist, bold, dim, green, red, yellow

STACK = "Session-Fleet"
ASG_NAME = "courtside-lab03-fleet"
SERVICE = "courtside-stats"
VCPU_QUOTA_CODE = "L-1216C47A"  # Running On-Demand Standard (A, C, D, H, I, M, R, T, Z) instances
VCPUS_PER_INSTANCE = 2  # every t4g size up to large
GIL_CEILING = 50.0  # one Python process uses at most one of the instance's two vCPUs
TEAMS = ("falcons", "comets", "tide", "pioneers")
DEPLOY = "(cd infra && npx cdk deploy Session-Fleet --profile sandbox)"

# Defaults for `load`: 40 requests a second, each burning 50 ms of CPU (see predict()).
LOAD_RPS = 40
LOAD_WORK_MS = 50
LOAD_SECONDS = 600
LOAD_CONCURRENCY = 48


# ---------------------------------------------------------------- pure helpers (unit-tested)

def predict(rps: float, work_ms: float, instances: int, target: float) -> dict:
    """What the load should do to average CPU, and what target tracking will ask for.

    CPU demand is ``rps * work_ms`` milliseconds of CPU per second, spread over
    ``instances`` instances of 2 vCPUs (2000 ms of CPU per second each). One
    Python process can use only one vCPU, so an instance tops out near 50%.
    Target tracking asks for ``ceil(instances * cpu / target)``.
    """
    demand = rps * work_ms  # CPU-ms per second
    cpu = min(demand / (instances * VCPUS_PER_INSTANCE * 1000) * 100, GIL_CEILING)
    wanted = math.ceil(instances * cpu / target - 1e-9) if target > 0 else instances
    return {"instances": instances, "cpu": round(cpu, 1), "wanted": max(wanted, 1)}


def rule_allows(permissions: list, port: int, group_id: str) -> bool:
    """True when ``IpPermissions`` (as EC2 returns them) admit ``group_id`` on TCP ``port``."""
    for p in permissions:
        proto = p.get("IpProtocol")
        if proto not in ("tcp", "-1"):
            continue
        if proto == "tcp" and not (p.get("FromPort", -1) <= port <= p.get("ToPort", -1)):
            continue
        if any(pair.get("GroupId") == group_id for pair in p.get("UserIdGroupPairs", [])):
            return True
    return False


def summarize_targets(descriptions: list) -> dict:
    """``{instance_id: (state, reason)}`` from ``TargetHealthDescriptions``."""
    out = {}
    for d in descriptions:
        health = d.get("TargetHealth", {})
        out[d["Target"]["Id"]] = (health.get("State", "?"), health.get("Reason", ""))
    return out


def full_access_policy(policy_text: Optional[str]) -> bool:
    """True when a VPC endpoint policy is the default "allow everything" one."""
    if not policy_text:
        return True
    try:
        doc = json.loads(policy_text)
    except ValueError:
        return False
    for st in doc.get("Statement", []):
        actions = st.get("Action")
        resources = st.get("Resource")
        principal = st.get("Principal")
        if (st.get("Effect") == "Allow" and actions in ("*", ["*"]) and resources in ("*", ["*"])
                and principal in ("*", {"AWS": "*"}) and "Condition" not in st):
            return True
    return False


# ---------------------------------------------------------------- AWS helpers

def outputs(session) -> dict:
    out = labkit.stack_outputs(session, STACK)
    labkit.require_outputs(out, "FleetUrl", "AsgName", "TargetGroupArn", "InstanceSecurityGroupId",
                           "LoadBalancerSecurityGroupId", "ServicePort", "CpuTarget", stack_name=STACK)
    return out


def group(session, name: str = ASG_NAME) -> dict:
    groups = session.client("autoscaling").describe_auto_scaling_groups(AutoScalingGroupNames=[name])["AutoScalingGroups"]
    if not groups:
        labkit.die(f"There is no Auto Scaling group {name}. Deploy it: {DEPLOY}")
    return groups[0]


def in_service(g: dict) -> list:
    return sorted(i["InstanceId"] for i in g["Instances"] if i["LifecycleState"] == "InService")


def target_health(session, tg_arn: str) -> dict:
    return summarize_targets(session.client("elbv2").describe_target_health(TargetGroupArn=tg_arn)["TargetHealthDescriptions"])


def http_get(url: str, timeout: float = 8.0) -> tuple:
    """``(status, parsed JSON or text)``; status 0 when nothing answered."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - our own load balancer
            body = r.read().decode()
            status = r.status
    except urllib.error.HTTPError as err:
        body, status = err.read().decode(errors="replace"), err.code
    except (urllib.error.URLError, OSError) as err:
        return 0, str(getattr(err, "reason", err))
    try:
        return status, json.loads(body)
    except ValueError:
        return status, body[:200]


def http_status(url: str, method: str, timeout: float = 8.0) -> int:
    req = urllib.request.Request(url, method=method, data=b"{}" if method in ("PUT", "POST") else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
            return r.status
    except urllib.error.HTTPError as err:
        return err.code
    except (urllib.error.URLError, OSError):
        return 0


DRILL_ID = "drill-lab03-check"
SAME_FIELDS = ("game_id", "home", "away", "home_score", "away_score", "status")


def pick_game(games: list) -> Optional[dict]:
    """The first final game in ``GET /api/scores``'s list, else the first game, else None."""
    finals = [g for g in games if g.get("status") == "final"]
    return (finals or games or [None])[0]


def same_game(fleet: Any, api: Any) -> list:
    """Fields in ``SAME_FIELDS`` where the fleet's item and the API's game differ (empty when they agree)."""
    if not isinstance(fleet, dict) or not isinstance(api, dict):
        return list(SAME_FIELDS)
    return [k for k in SAME_FIELDS if fleet.get(k) != api.get(k)]


def platform_game(session) -> Optional[dict]:
    """One real game from the platform API (``GET /api/scores``), preferring a final one."""
    status, body = http_get(f"{labkit.api_url(session)}/api/scores")
    return pick_game(body.get("games", [])) if status == 200 and isinstance(body, dict) else None


def probe_scores(session, table: str, fleet_url: str, score: int = 42) -> tuple:
    """Write a stats-service item to the scores table, read it through the fleet, delete it.

    Lab 0's game items carry ``home_score``/``away_score``; the stats service's
    ``GET /scores/<id>`` reads only its own ``score`` items (docs/lab-contract.md,
    "The scores table"). So the proof uses a ``drill-`` item, which
    ``GET /api/scores`` leaves out, and removes it again. Returns
    ``(status, body)`` of the fleet's answer.
    """
    ddb = session.client("dynamodb")
    ddb.put_item(TableName=table, Item={
        "game_id": {"S": DRILL_ID}, "score": {"N": str(score)},
        "updated_at": {"S": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
        "written_by": {"S": "lab03 check fleet"},
    })
    try:
        return http_get(f"{fleet_url}/scores/{DRILL_ID}")
    finally:
        ddb.delete_item(TableName=table, Key={"game_id": {"S": DRILL_ID}})


def ssm_endpoint_owners(endpoints: list, vpc_id: str) -> list:
    """Who holds private-DNS Systems Manager interface endpoints in ``vpc_id``, other than Session-Fleet.

    Owner is the CloudFormation stack-name tag when present, else the ``lab`` tag
    every Courtside stack applies, else "made by hand". Only private-DNS endpoints
    conflict: a second one for the same service in the same VPC fails to create.
    """
    owners = set()
    for e in endpoints:
        if (e.get("VpcId") != vpc_id or e.get("VpcEndpointType") != "Interface"
                or not e.get("ServiceName", "").endswith((".ssm", ".ssmmessages", ".ec2messages"))
                or str(e.get("State", "")).lower() in ("deleted", "deleting", "rejected", "failed")
                or not e.get("PrivateDnsEnabled")):
            continue
        tags = {t["Key"]: t["Value"] for t in e.get("Tags", [])}
        stack = tags.get("aws:cloudformation:stack-name")
        if stack == STACK or (stack is None and tags.get("lab") == "lab03"):
            continue
        owners.add(stack or (f"a {tags['lab']} stack" if "lab" in tags else f"made by hand ({e.get('VpcEndpointId')})"))
    return sorted(owners)


def tracking_alarms(session, asg: str) -> list:
    alarms = session.client("cloudwatch").describe_alarms(AlarmNamePrefix=f"TargetTracking-{asg}-")["MetricAlarms"]
    return sorted(alarms, key=lambda a: a["AlarmName"])


def group_cpu(session, asg: str, minutes: int = 6) -> list:
    """The group's average CPU per minute, oldest first: ``[(time, percent)]``."""
    now = datetime.now(timezone.utc)
    points = session.client("cloudwatch").get_metric_statistics(
        Namespace="AWS/EC2", MetricName="CPUUtilization",
        Dimensions=[{"Name": "AutoScalingGroupName", "Value": asg}],
        StartTime=now - timedelta(minutes=minutes), EndTime=now, Period=60, Statistics=["Average"],
    )["Datapoints"]
    return [(p["Timestamp"], p["Average"]) for p in sorted(points, key=lambda p: p["Timestamp"])]


def activities(session, asg: str, limit: int = 10) -> list:
    return session.client("autoscaling").describe_scaling_activities(AutoScalingGroupName=asg, MaxRecords=limit)["Activities"]


def diagnose_boot(session, instance_ids: list, board: Checklist) -> None:
    """Ask the instances (through Run Command) why the service is not answering."""
    online = labkit.ssm_online(session, instance_ids)
    if not online:
        board.note("No instance is an online managed node, so Run Command cannot ask them. "
                   "Look at the instance's system log: EC2 console, the instance, Actions, Monitor and troubleshoot, Get system log.")
        return
    results = labkit.run_command(session, sorted(online)[:1], [
        f"systemctl is-active {SERVICE} || true",
        "tail -n 12 /var/log/cloud-init-output.log",
    ], timeout=60)
    for iid, r in results.items():
        board.note(f"{iid} says:")
        for line in (r.stdout or r.stderr or r.status).splitlines()[-14:]:
            board.note("  " + line)


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    s = labkit.session_from_args(args)
    env: dict[str, Any] = {"API_URL": labkit.api_url(s), "SCORES_TABLE": labkit.platform_param(s, "scores/table")}
    game = platform_game(s)
    env["GAME_ID"] = game["game_id"] if game else None
    if not game:
        print("# GET /api/scores listed no game: GAME_ID is not set (python tools/courtside.py catchup 03 reseeds).",
              file=sys.stderr)
    try:
        stacks = s.client("cloudformation").describe_stacks(StackName=STACK)["Stacks"]
        out = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}
    except Exception as err:  # noqa: BLE001 - not deployed yet is fine here
        if labkit.is_sign_in_error(err):
            raise
        out = {}
        print(f"# {STACK} is not deployed yet: only the platform values are set.", file=sys.stderr)
    env.update({
        "FLEET_URL": out.get("FleetUrl"), "ASG_NAME": out.get("AsgName"), "TG_ARN": out.get("TargetGroupArn"),
        "ALB_ARN": out.get("LoadBalancerArn"), "INSTANCE_SG": out.get("InstanceSecurityGroupId"),
        "ALB_SG": out.get("LoadBalancerSecurityGroupId"), "LT_ID": out.get("LaunchTemplateId"),
    })
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- checks

def check_quota(s, board: Checklist) -> None:
    quota = None
    try:
        quota = s.client("service-quotas").get_service_quota(ServiceCode="ec2", QuotaCode=VCPU_QUOTA_CODE)["Quota"]["Value"]
    except Exception as err:  # noqa: BLE001
        if labkit.is_sign_in_error(err):
            raise
        board.warn(f"Could not read the applied quota ({labkit.error_code(err)}); trying the default value.")
        quota = s.client("service-quotas").get_aws_default_service_quota(
            ServiceCode="ec2", QuotaCode=VCPU_QUOTA_CODE)["Quota"]["Value"]
    ec2 = s.client("ec2")
    running = []
    for page in ec2.get_paginator("describe_instances").paginate(
            Filters=[{"Name": "instance-state-name", "Values": ["pending", "running"]}]):
        for r in page["Reservations"]:
            running.extend(r["Instances"])
    types = sorted({i["InstanceType"] for i in running})
    vcpus = {}
    if types:
        for t in ec2.describe_instance_types(InstanceTypes=types)["InstanceTypes"]:
            vcpus[t["InstanceType"]] = t["VCpuInfo"]["DefaultVCpus"]
    standard = [i for i in running if i["InstanceType"][0] in "acdhimrtz"]
    used = sum(vcpus.get(i["InstanceType"], 2) for i in standard)
    free = quota - used
    board.check(f"Room for the fleet's first two instances (4 vCPUs)", free >= 4,
                f"quota {quota:g} vCPUs, {used} in use by {len(standard)} instance(s)",
                hint="Stop or destroy what is running (python tools/courtside.py off) before deploying the fleet.")
    if free >= 8:
        board.passed("Room to scale out to four instances (8 vCPUs)")
    else:
        board.warn(f"Only {free:g} vCPUs free: the fleet starts, but a scale-out past {int(free // 2)} instance(s) "
                   "will be refused by the quota. The page says what to watch instead.")


def check_network(s, board: Checklist) -> None:
    net = labkit.platform_params(s, "network")
    need = ["network/vpc-id", "network/private-subnet-a", "network/private-subnet-b",
            "network/private-route-table-a", "network/private-route-table-b",
            "network/public-subnet-a", "network/public-subnet-b"]
    missing = [k for k in need if k not in net]
    if not board.check("The arena VPC is published (Lab 2, Courtside-Network)", not missing,
                       f"missing {', '.join(missing)}" if missing else net.get("network/vpc-id", ""),
                       hint="python tools/courtside.py ready 03"):
        return
    vpc = net["network/vpc-id"]
    ec2 = s.client("ec2")
    endpoints = ec2.describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["VpcEndpoints"]
    private_rts = {net["network/private-route-table-a"], net["network/private-route-table-b"]}
    for svc in ("s3", "dynamodb"):
        name = f"com.amazonaws.{labkit.HOME_REGION}.{svc}"
        gw = [e for e in endpoints if e["ServiceName"] == name and e["VpcEndpointType"] == "Gateway"
              and e["State"].lower() == "available"]
        routed = set().union(*[set(e.get("RouteTableIds", [])) for e in gw]) if gw else set()
        board.check(f"{svc} gateway endpoint routed from both private subnets", private_rts <= routed,
                    f"{len(private_rts & routed)} of 2 private route tables",
                    hint="Courtside-Network creates these. Redeploy it with the worked answer: python tools/courtside.py catchup 03")
        if svc == "s3" and gw and not full_access_policy(gw[0].get("PolicyDocument")):
            board.warn("The S3 endpoint has a custom policy (Lab 2, Part 5). Booting needs s3:GetObject on the CDK assets "
                       f"bucket (cdk-hnb659fds-assets-<account>-{labkit.HOME_REGION}) and on the Amazon Linux repository "
                       f"bucket (al2023-repos-{labkit.HOME_REGION}-de612dc2). If instances never turn healthy, look there first.")
    foreign = ssm_endpoint_owners(endpoints, vpc)
    board.check("No other stack holds Systems Manager endpoints in this VPC", not foreign,
                ", ".join(foreign) if foreign else "none",
                hint="Session-Fleet brings its own ssm, ssmmessages and ec2messages endpoints with private DNS, and a "
                     "second private-DNS endpoint for the same service in one VPC fails to create. Switch the other "
                     "stack off first (python tools/courtside.py off), or delete a hand-made endpoint.")
    table = labkit.platform_param(s, "scores/table")
    status = s.client("dynamodb").describe_table(TableName=table)["Table"]["TableStatus"]
    board.check("The platform scores table exists (Lab 0)", status == "ACTIVE", f"{table}: {status}")


def check_fleet(s, board: Checklist, wait: bool = True) -> None:
    out = outputs(s)
    url, tg = out["FleetUrl"], out["TargetGroupArn"]
    g = group(s, out["AsgName"])
    ids = in_service(g)
    board.check("At least two instances InService", len(ids) >= 2, f"{len(ids)} InService, desired {g['DesiredCapacity']}")
    azs = {i["AvailabilityZone"] for i in g["Instances"] if i["LifecycleState"] == "InService"}
    board.check("Instances in two Availability Zones", len(azs) >= 2, ", ".join(sorted(azs)))

    def healthy():
        h = target_health(s, tg)
        good = [i for i, (state, _) in h.items() if state == "healthy"]
        return good if len(good) >= 2 else None
    good = labkit.wait_until(healthy, timeout=420 if wait else 5, interval=10,
                             message="two healthy targets (a fresh instance needs about 2 to 4 minutes)" if wait else "")
    health = target_health(s, tg)
    shown = ", ".join(f"{i} {st}{' (' + r + ')' if r else ''}" for i, (st, r) in sorted(health.items()))
    if not board.check("Two or more targets healthy", bool(good), shown,
                       hint="Targets stuck in 'initial' or 'unhealthy' with Target.Timeout or FailedHealthChecks: "
                            "the service did not start. Asking an instance why..."):
        diagnose_boot(s, ids, board)
        return
    status, body = http_get(f"{url}/health")
    board.check("The load balancer answers /health", status == 200, f"HTTP {status} from {url}")
    seen = set()
    for _ in range(8):
        status, body = http_get(f"{url}/whoami")
        if status == 200 and isinstance(body, dict):
            seen.add((body.get("instance_id"), body.get("availability_zone")))
    board.check("Requests are spread over several instances", len({i for i, _ in seen}) >= 2,
                "; ".join(f"{i} in {az}" for i, az in sorted(seen, key=str)))
    game = platform_game(s)
    if game is None:
        board.fail("The fleet serves the same game as the platform API", "GET /api/scores listed no game",
                   hint="Lab 0 seeds the season: python tools/courtside.py catchup 03")
    else:
        gid = game["game_id"]
        status, body = http_get(f"{url}/scores/{gid}")
        diff = same_game(body, game) if status == 200 else list(SAME_FIELDS)
        board.check(f"The fleet serves the same game as the platform API ({gid})", not diff,
                    f"{game.get('away')} {game.get('away_score')} at {game.get('home')} {game.get('home_score')}, "
                    f"{game.get('status')}" if not diff else f"fleet HTTP {status}, differs in {', '.join(diff)}: {body}",
                    hint="HTTP 503 with AccessDeniedException: the instance role. With a timeout: the DynamoDB endpoint route.")
    table = labkit.platform_param(s, "scores/table")
    status, body = probe_scores(s, table, url)
    got = body.get("score") if isinstance(body, dict) else None
    board.check("The fleet sees a fresh write to the table at once", status == 200 and got == 42,
                f"wrote 42 to {DRILL_ID}, fleet says HTTP {status} {got if got is not None else body}; item deleted again",
                hint="HTTP 503 with AccessDeniedException: the instance role. With a timeout: the DynamoDB endpoint route.")
    board.check("Writes stop at the load balancer (PUT gets 405)", http_status(f"{url}/scores/g001", "PUT") == 405,
                hint="The listener rule forwards only GET and HEAD.")


def check_scaled(s, board: Checklist) -> None:
    out = outputs(s)
    acts = activities(s, out["AsgName"], 30)
    launches = [a for a in acts if a["Description"].startswith("Launching") and "policy" in a.get("Cause", "").lower()]
    refused = [a for a in acts if a["StatusCode"] == "Failed" and "vCPU" in (a.get("StatusMessage") or "")]
    ok = [a for a in launches if a["StatusCode"] == "Successful"]
    if ok:
        board.passed("The scaling policy launched instances", f"{len(ok)} launch(es), latest {ok[0]['StartTime']:%H:%M:%S}")
    elif refused:
        board.passed("The scaling policy asked for instances, and the vCPU quota refused them",
                     refused[0]["StatusMessage"][:140])
        board.note("That is the expected result while the quota increase from Lab 0 is pending.")
    else:
        board.fail("No launch caused by the scaling policy yet", f"desired {group(s, out['AsgName'])['DesiredCapacity']}",
                   hint="Keep the load running; the high alarm needs a few one-minute datapoints above the target first.")


def check_healed(s, board: Checklist) -> None:
    out = outputs(s)
    g = group(s, out["AsgName"])
    board.check("The group uses ELB health checks", g["HealthCheckType"] == "ELB", f"HealthCheckType {g['HealthCheckType']}",
                hint="aws autoscaling update-auto-scaling-group --health-check-type ...")
    board.check("A grace period long enough for a boot", g["HealthCheckGracePeriod"] >= 60,
                f"{g['HealthCheckGracePeriod']} s")
    ids = in_service(g)
    bad = [i["InstanceId"] for i in g["Instances"] if i["HealthStatus"] != "Healthy"]
    board.check("Every instance Healthy in the group's view", not bad and len(ids) >= 2,
                f"{len(ids)} InService" + (f"; unhealthy: {', '.join(bad)}" if bad else ""))
    health = target_health(s, out["TargetGroupArn"])
    sick = {i: v for i, v in health.items() if v[0] != "healthy"}
    board.check("Every target healthy in the load balancer's view", not sick and len(health) >= 2,
                ", ".join(f"{i} {st} {r}" for i, (st, r) in sick.items()) or f"{len(health)} healthy",
                hint="A new instance needs a few minutes. If one stays unhealthy for longer, run: python tools/lab03.py restore zombie")


def check_sg(s, board: Checklist, wait: bool = True) -> None:
    out = outputs(s)
    inst, alb, port = out["InstanceSecurityGroupId"], out["LoadBalancerSecurityGroupId"], int(out["ServicePort"])
    perms = s.client("ec2").describe_security_groups(GroupIds=[inst])["SecurityGroups"][0]["IpPermissions"]
    board.check(f"The instances admit the load balancer on {port}", rule_allows(perms, port, alb),
                hint="Compare the target group's port with the rule's port.")
    stray = [p for p in perms if rule_allows([p], 80, alb) and not rule_allows([p], port, alb)]
    board.check("No leftover rule for port 80 from the load balancer", not stray,
                hint="It does nothing useful, and it would stop CloudFormation deleting the load balancer's group later.")

    def healthy():
        h = target_health(s, out["TargetGroupArn"])
        return h if h and all(st == "healthy" for st, _ in h.values()) and len(h) >= 2 else None
    h = labkit.wait_until(healthy, timeout=300 if wait else 5, interval=10,
                          message="every target healthy again" if wait else "")
    health = target_health(s, out["TargetGroupArn"])
    board.check("Every target healthy", bool(h), ", ".join(f"{i} {st} {r}".strip() for i, (st, r) in sorted(health.items())))


def check_api(s, board: Checklist) -> None:
    status, _ = http_get(f"{labkit.api_url(s)}/api/scores")
    board.check("The platform API still answers /api/scores", status == 200, f"HTTP {status}")


CHECKS = {
    "quota": ("Part 0 · room for the fleet", check_quota),
    "network": ("Part 1 · the arena VPC is ready for a fleet", check_network),
    "fleet": ("Part 1 · Session-Fleet serves the stats API", check_fleet),
    "scaled": ("Part 3 · the fleet scaled out", check_scaled),
    "healed": ("Part 4 · the group replaces what the load balancer rejects", check_healed),
    "sg": ("Part 5 · the load balancer reaches the instances again", check_sg),
}


def cmd_check(args) -> int:
    s = labkit.session_from_args(args)
    if args.part == "all":
        board = Checklist("Lab 3 · the fleet is healthy and nothing broken is left")
        check_fleet(s, board, wait=False)
        check_healed(s, board)
        check_sg(s, board, wait=False)
        check_api(s, board)
        return board.finish()
    title, fn = CHECKS[args.part]
    board = Checklist(title)
    fn(s, board)
    return board.finish()


# ---------------------------------------------------------------- load

def cmd_load(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    target = float(out["CpuTarget"])
    rps = min(args.rps, labkit.MAX_LOAD_RPS)
    print(bold("What this load should do") + dim(f"  ({rps:g} req/s x {args.work_ms} ms of CPU, target {target:g}%)"))
    for n in (2, 3, 4):
        p = predict(rps, args.work_ms, n, target)
        print(f"  {n} instances: average CPU about {p['cpu']:>4}%   target tracking would want {p['wanted']}")
    print(dim("  Upper bounds: requests that overlap on one instance share its CPU, so real numbers come out lower."))
    print()
    url = f"{out['FleetUrl']}/stats/{args.team}?work_ms={args.work_ms}"
    result = labkit.run_load(url, rps=rps, duration=args.duration, concurrency=args.concurrency, timeout=10.0)
    return 0 if result.total and result.error_rate < 0.05 else 1


# ---------------------------------------------------------------- watch

def snapshot(s, out: dict) -> list:
    """The lines one `watch` tick prints."""
    asg = out["AsgName"]
    g = group(s, asg)
    lines = [f"{bold(time.strftime('%H:%M:%S'))}  desired {g['DesiredCapacity']}  (min {g['MinSize']}, max {g['MaxSize']})  "
             f"health checks {g['HealthCheckType']}"]
    health = target_health(s, out["TargetGroupArn"])
    for i in sorted(g["Instances"], key=lambda x: (x["AvailabilityZone"], x["InstanceId"])):
        state, reason = health.get(i["InstanceId"], ("-", ""))
        paint = green if state == "healthy" else (yellow if state in ("initial", "draining", "-") else red)
        lines.append(f"  {i['InstanceId']}  {i['AvailabilityZone']}  {i['LifecycleState']:<22} group:{i['HealthStatus']:<9} "
                     f"target:{paint(state)} {dim(reason)}")
    cpu = group_cpu(s, asg)
    if cpu:
        lines.append("  avg CPU/min  " + "  ".join(f"{t:%H:%M} {v:4.1f}%" for t, v in cpu[-4:]))
    for a in tracking_alarms(s, asg):
        kind = "High" if "AlarmHigh" in a["AlarmName"] else "Low "
        paint = red if a["StateValue"] == "ALARM" else dim
        lines.append(f"  alarm {kind} {paint(a['StateValue']):<18} CPU {a['ComparisonOperator'].replace('Threshold', '')} "
                     f"{a['Threshold']:.1f} for {a.get('DatapointsToAlarm') or a['EvaluationPeriods']} of "
                     f"{a['EvaluationPeriods']} x {a['Period']} s")
    acts = activities(s, asg, 1)
    if acts:
        a = acts[0]
        lines.append(f"  last activity {a['StartTime']:%H:%M:%S} {a['StatusCode']}: {a['Description'][:80]}")
    return lines


def cmd_watch(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    deadline = time.monotonic() + min(args.minutes, 60) * 60
    print(dim(f"Every {args.every} s for up to {min(args.minutes, 60)} minutes. Ctrl-C stops it."))
    while True:
        print()
        for line in snapshot(s, out):
            print(line, flush=True)
        if time.monotonic() + args.every > deadline:
            return 0
        time.sleep(args.every)


# ---------------------------------------------------------------- imds

IMDS_SCRIPT = [
    "echo '-- IMDSv1, no token:'",
    "curl -s -o /dev/null -w 'HTTP %{http_code}\\n' http://169.254.169.254/latest/meta-data/instance-id",
    "TOKEN=$(curl -s -X PUT http://169.254.169.254/latest/api/token -H 'X-aws-ec2-metadata-token-ttl-seconds: 60')",
    "echo '-- IMDSv2, token first:'",
    "curl -s -H \"X-aws-ec2-metadata-token: $TOKEN\" http://169.254.169.254/latest/meta-data/instance-id; echo",
    "echo '-- the role this instance holds (credentials not shown):'",
    "curl -s -H \"X-aws-ec2-metadata-token: $TOKEN\" http://169.254.169.254/latest/meta-data/iam/security-credentials/; echo",
    "echo '-- the service, asked locally:'",
    "curl -s localhost:8080/whoami; echo",
]


def cmd_imds(args) -> int:
    s = labkit.session_from_args(args)
    ids = in_service(group(s, outputs(s)["AsgName"]))
    online = sorted(labkit.ssm_online(s, ids))
    if not online:
        labkit.die("No fleet instance is an online managed node yet. Wait a minute after `check fleet` passes and retry.")
    print(dim(f"Running on {online[0]} through Run Command..."))
    r = labkit.run_command(s, online[0], IMDS_SCRIPT, timeout=60)[online[0]]
    print(r.stdout or r.stderr)
    return 0 if r.ok else 1


# ---------------------------------------------------------------- break and restore

def break_zombie(s, out: dict) -> int:
    ids = in_service(group(s, out["AsgName"]))
    online = sorted(labkit.ssm_online(s, ids))
    if not online:
        labkit.die("No fleet instance is an online managed node, so Run Command cannot reach one.")
    victim = online[0]
    r = labkit.run_command(s, victim, [f"systemctl stop {SERVICE}", f"systemctl is-active {SERVICE} || true"], timeout=60)[victim]
    print(f"Stopped the service on {bold(victim)}: it says {r.stdout.strip() or r.status}.")
    print("The instance itself keeps running. Watch it with: python tools/lab03.py watch")
    return 0 if r.ok else 1


def restore_zombie(s, out: dict) -> int:
    ids = in_service(group(s, out["AsgName"]))
    online = sorted(labkit.ssm_online(s, ids))
    if not online:
        print(yellow("No online instance to restore.") + " If the group replaced the zombie, there is nothing to undo.")
        return 0
    results = labkit.run_command(s, online, [f"systemctl start {SERVICE}", f"systemctl is-active {SERVICE}"], timeout=90)
    for iid, r in sorted(results.items()):
        print(f"  {iid}: {r.stdout.strip() or r.status}")
    return 0 if all(r.ok for r in results.values()) else 1


def _ingress(port: int, alb: str, description: str = "") -> list:
    pair = {"GroupId": alb}
    if description:
        pair["Description"] = description
    return [{"IpProtocol": "tcp", "FromPort": port, "ToPort": port, "UserIdGroupPairs": [pair]}]


def _quietly(fn, *ignore: str) -> bool:
    try:
        fn()
        return True
    except labkit.ClientError as err:
        if labkit.error_code(err) in ignore:
            return False
        raise


def break_sg(s, out: dict) -> int:
    ec2 = s.client("ec2")
    inst, alb, port = out["InstanceSecurityGroupId"], out["LoadBalancerSecurityGroupId"], int(out["ServicePort"])
    _quietly(lambda: ec2.revoke_security_group_ingress(GroupId=inst, IpPermissions=_ingress(port, alb)),
             "InvalidPermission.NotFound")
    _quietly(lambda: ec2.authorize_security_group_ingress(
        GroupId=inst, IpPermissions=_ingress(80, alb, "HTTP from the load balancer")), "InvalidPermission.Duplicate")
    print(f"Changed one rule in {inst}. Nothing else was touched. Watch: python tools/lab03.py watch")
    return 0


def restore_sg(s, out: dict) -> int:
    ec2 = s.client("ec2")
    inst, alb, port = out["InstanceSecurityGroupId"], out["LoadBalancerSecurityGroupId"], int(out["ServicePort"])
    _quietly(lambda: ec2.authorize_security_group_ingress(
        GroupId=inst, IpPermissions=_ingress(port, alb, "Load balancer to target")), "InvalidPermission.Duplicate")
    _quietly(lambda: ec2.revoke_security_group_ingress(GroupId=inst, IpPermissions=_ingress(80, alb)),
             "InvalidPermission.NotFound")
    print(f"{inst} admits the load balancer on {port} again, and the port 80 rule is gone. Prove it: python tools/lab03.py check sg")
    return 0


BREAKS = {"zombie": (break_zombie, restore_zombie), "wrong-sg": (break_sg, restore_sg)}


def cmd_break(args) -> int:
    s = labkit.session_from_args(args)
    return BREAKS[args.name][0](s, outputs(s))


def cmd_restore(args) -> int:
    s = labkit.session_from_args(args)
    return BREAKS[args.name][1](s, outputs(s))


# ---------------------------------------------------------------- spot (stretch)

def mixed_policy(path, launch_template_id: str) -> dict:
    """The mixed instances policy in ``path`` with ``__LAUNCH_TEMPLATE_ID__`` filled in."""
    text = path.read_text().replace("__LAUNCH_TEMPLATE_ID__", launch_template_id)
    doc = json.loads(text)
    if "__" in json.dumps(doc):
        raise ValueError(f"{path} still has a __PLACEHOLDER__ in it")
    return doc


def cmd_spot(args) -> int:
    s = labkit.session_from_args(args)
    out = outputs(s)
    folder = "lab03-solutions" if args.solution else "lab03"
    path = labkit.REPO / "infra" / "policies" / folder / "mixed-instances.json"
    policy = mixed_policy(path, out["LaunchTemplateId"])
    s.client("autoscaling").update_auto_scaling_group(AutoScalingGroupName=out["AsgName"], MixedInstancesPolicy=policy)
    print(f"Applied {path.relative_to(labkit.REPO)} to {out['AsgName']}. Existing instances stay as they are; "
          "new launches follow the policy. See them: python tools/lab03.py watch")
    return 0


# ---------------------------------------------------------------- catchup

def cmd_catchup(args) -> int:
    print(green("Nothing to catch up for Lab 3.") + " It adds no platform stack and changes nothing by hand that a later "
          "lab relies on: Session-Fleet is capacity for one sitting, destroyed at its end.")
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python tools/lab03.py", description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines (eval \"$(python tools/lab03.py env)\")"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part with real calls"))
    p.add_argument("part", choices=[*CHECKS, "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("load", help="CPU-heavy GET requests at the load balancer"))
    p.add_argument("--rps", type=float, default=LOAD_RPS, help=f"requests per second (default {LOAD_RPS}, cap 200)")
    p.add_argument("--work-ms", type=int, default=LOAD_WORK_MS, help=f"CPU each request burns (default {LOAD_WORK_MS})")
    p.add_argument("--duration", type=float, default=LOAD_SECONDS, help=f"seconds (default {LOAD_SECONDS}, cap 600)")
    p.add_argument("--concurrency", type=int, default=LOAD_CONCURRENCY, help=f"workers (default {LOAD_CONCURRENCY}, cap 64)")
    p.add_argument("--team", choices=TEAMS, default="falcons")
    p.set_defaults(run=cmd_load)

    p = labkit.add_common_args(sub.add_parser("watch", help="capacity, target health and alarms, every few seconds"))
    p.add_argument("--every", type=int, default=10, help="seconds between snapshots (default 10)")
    p.add_argument("--minutes", type=int, default=20, help="stop after this long (default 20, cap 60)")
    p.set_defaults(run=cmd_watch)

    p = labkit.add_common_args(sub.add_parser("imds", help="IMDSv1 versus IMDSv2 inside one instance"))
    p.set_defaults(run=cmd_imds)

    for verb, fn in (("break", cmd_break), ("restore", cmd_restore)):
        p = labkit.add_common_args(sub.add_parser(verb, help=f"{verb} a fault through the API"))
        p.add_argument("name", choices=list(BREAKS))
        p.set_defaults(run=fn)

    p = labkit.add_common_args(sub.add_parser("spot", help="stretch: apply infra/policies/lab03/mixed-instances.json"))
    p.add_argument("--solution", action="store_true", help="apply the worked answer instead")
    p.set_defaults(run=cmd_spot)

    p = labkit.add_common_args(sub.add_parser("catchup", help="what later labs need from this one (nothing)"))
    p.set_defaults(run=cmd_catchup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
