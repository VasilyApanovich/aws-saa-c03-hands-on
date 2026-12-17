#!/usr/bin/env python3
"""lab12: the tool for Lab 12, the cost audit of Courtside and the Spot season simulation.

    python tools/lab12.py env                  export lines for the page's shell variables
    python tools/lab12.py check ready          quotas, cost allocation tags, what else is switched on
    python tools/lab12.py bill                 the bill by billing tag, lab tag and service (3 Cost Explorer
                                               API requests from the management account: $0.03)
    python tools/lab12.py audit                what CloudWatch says about NAT gateways, load balancers and
                                               instances in the arena VPC (it reports; it does not judge)
    python tools/lab12.py check nat|alb|size   one fix of Session-Waste, proven with real calls
    python tools/lab12.py budget --email ADDR  create the sandbox budget from infra/policies/lab12/ (management account)
    python tools/lab12.py check budget         the sandbox budget exists and alerts
    python tools/lab12.py season start         write the run's config: the games still to play
    python tools/lab12.py season watch         the group's instances and the run's progress, every 15 s
    python tools/lab12.py season report        the projected final standings from the results
    python tools/lab12.py season on-demand     no Spot quota: make the group all On-Demand
    python tools/lab12.py check season         every game done, at least one resumed from a checkpoint
    python tools/lab12.py check all            what this lab must leave behind (wrap-up)
    python tools/lab12.py cleanup              take the waste route table off the S3 endpoint (before destroy)
    python tools/lab12.py catchup              nothing to do: this lab leaves nothing a later lab needs

Every loop is bounded. Billing calls use the management profile (``default``);
everything else uses the sandbox.
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

import labkit
from labkit import Checklist, bold, dim, green, red, yellow

WASTE = "Session-Waste"
SPOT = "Session-Spot"
ASG_NAME = "courtside-lab12-season"
BUDGET_NAME = "courtside-sandbox"
LAB_TAG = "lab12"
COST_TAGS = ("project", "lab", "billing")
OD_QUOTA = "L-1216C47A"     # Running On-Demand Standard (A, C, D, H, I, M, R, T, Z) instances, vCPUs
SPOT_QUOTA = "L-34B43A08"   # All Standard (A, C, D, H, I, M, R, T, Z) Spot Instance Requests, vCPUs
SMALL_ENOUGH = ("t4g.nano", "t4g.micro")
NAT_QUIET_BYTES = 2 * 1024 * 1024   # per minute: heartbeats and the agent, not a film
FRESH_S = 180
CE_REGION = "us-east-1"
SEASON_SIMS = 400
SEASON_SECONDS_PER_GAME = 120


# ---------------------------------------------------------------- pure helpers (unit-tested)

def metric_sum(datapoints: list, stat: str = "Sum") -> float:
    return float(sum(d.get(stat, 0.0) for d in datapoints))


def per_minute(datapoints: list) -> list:
    """Datapoints sorted by time, as ``[(timestamp, Sum)]``."""
    return [(d["Timestamp"], d.get("Sum", 0.0)) for d in sorted(datapoints, key=lambda d: d["Timestamp"])]


def quiet_tail(datapoints: list, minutes: int = 3, limit: float = NAT_QUIET_BYTES) -> Optional[bool]:
    """True when the last ``minutes`` one-minute points are all below ``limit``; None when there are too few."""
    points = per_minute(datapoints)
    if len(points) < minutes:
        return None
    return all(v < limit for _, v in points[-minutes:])


def gb_per_month(byte_count: float, minutes: float) -> float:
    """Extrapolate bytes seen over ``minutes`` to GB in a 30-day month."""
    if minutes <= 0:
        return 0.0
    return byte_count / minutes * 60 * 24 * 30 / 1e9


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} GB"


def fresh(doc: Optional[dict], now: datetime, within_s: float = FRESH_S) -> bool:
    """True when a heartbeat's ``at`` (ISO 8601 UTC) is within ``within_s`` seconds of ``now``."""
    if not doc or "at" not in doc:
        return False
    try:
        at = datetime.strptime(doc["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return (now - at).total_seconds() <= within_s


def fill_budget(doc: dict, sandbox: str, amount: str = "10") -> dict:
    """The budget file with its placeholders filled; raises ``ValueError`` when one is left."""
    text = json.dumps(doc).replace("__SANDBOX_ACCOUNT__", sandbox).replace("__AMOUNT__", amount)
    filled = json.loads(text)
    if "__" in text:
        raise ValueError("the budget file still has a __PLACEHOLDER__ in it")
    return filled


def budget_targets_sandbox(budget: dict, sandbox: str) -> bool:
    """True when a budget (as DescribeBudget returns it, with ShowFilterExpression) is scoped to the sandbox."""
    expr = budget.get("FilterExpression") or {}
    dims = expr.get("Dimensions") or {}
    if dims.get("Key") == "LINKED_ACCOUNT" and sandbox in dims.get("Values", []):
        return True
    return sandbox in (budget.get("CostFilters") or {}).get("LinkedAccount", [])


def legacy_budget(budget: dict) -> Optional[dict]:
    """The same budget with its LINKED_ACCOUNT ``FilterExpression`` rewritten as the older ``CostFilters``.

    ``FilterExpression`` and ``Metrics`` are recent additions to the Budgets API; nobody has run this
    lab's ``CreateBudget`` against the real service yet. If the service refuses them, the tool retries
    with the long-established form. Returns None when the filter is not a plain linked-account filter.
    """
    dims = (budget.get("FilterExpression") or {}).get("Dimensions") or {}
    if dims.get("Key") != "LINKED_ACCOUNT" or not dims.get("Values") or len(budget["FilterExpression"]) != 1:
        return None
    legacy = {k: v for k, v in budget.items() if k not in ("FilterExpression", "Metrics")}
    legacy["CostFilters"] = {"LinkedAccount": list(dims["Values"])}
    return legacy


def tag_group(key_value: str) -> str:
    """Cost Explorer tag group keys look like ``billing$session``; ``billing$`` means no tag."""
    _, _, value = key_value.partition("$")
    return value or "(no tag key)"


def remaining_games(schedule: list, statuses: dict, minimum: int = 6) -> tuple:
    """``(games, note)``: scheduled games whose item is not ``final``.

    Fewer than ``minimum`` left (a season nearly over): replay the second half,
    g013 to g024, and say so.
    """
    left = [g for g in schedule if statuses.get(g["game_id"]) != "final"]
    if len(left) >= minimum:
        return left, f"{len(left)} games not final in the scores table"
    return schedule[12:], f"only {len(left)} games left, so the second half (g013 to g024) is replayed"


def projection(finals: list, results: list) -> list:
    """Projected standings: real wins from ``finals`` plus expected wins from simulated ``results``.

    ``finals``: ``[{home, away, home_score, away_score}]``. ``results``: worker results
    (``home``, ``away``, ``home_win_pct``). Returns rows ``(team, wins, losses, expected_wins,
    expected_losses)`` ordered by projected wins.
    """
    table: dict = {}

    def row(team):
        return table.setdefault(team, [0, 0, 0.0, 0.0])

    for g in finals:
        home_won = int(g["home_score"]) > int(g["away_score"])
        row(g["home"])[0 if home_won else 1] += 1
        row(g["away"])[1 if home_won else 0] += 1
    for r in results:
        p = float(r["home_win_pct"]) / 100.0
        row(r["home"])[2] += p
        row(r["home"])[3] += 1 - p
        row(r["away"])[2] += 1 - p
        row(r["away"])[3] += p
    rows = [(t, w, l, round(w + ew, 1), round(l + el, 1)) for t, (w, l, ew, el) in table.items()]
    return sorted(rows, key=lambda r: (-r[3], r[0]))


def ssm_endpoint_owners(endpoints: list, vpc_id: str) -> list:
    """Who holds private-DNS Systems Manager interface endpoints in ``vpc_id`` (Lab 3's check, reused).

    Owner is the CloudFormation stack-name tag, else the ``lab`` tag, else "made by hand".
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
        owners.add(stack or (f"a {tags['lab']} stack" if "lab" in tags else f"made by hand ({e.get('VpcEndpointId')})"))
    return sorted(owners)


# ---------------------------------------------------------------- AWS helpers

def outputs_if_deployed(s, stack: str) -> Optional[dict]:
    try:
        stacks = s.client("cloudformation").describe_stacks(StackName=stack)["Stacks"]
    except labkit.ClientError as err:
        if labkit.error_code(err) == "ValidationError":
            return None
        raise
    if stacks[0]["StackStatus"] in ("DELETE_COMPLETE", "DELETE_IN_PROGRESS"):
        return None
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def waste_outputs(s) -> dict:
    out = labkit.stack_outputs(s, WASTE)
    labkit.require_outputs(out, "WasteBucket", "FilmRouteTableId", "NatGatewayId", "FilmSyncInstanceId",
                           "TickerInstanceId", "LegacyAlbArn", stack_name=WASTE)
    return out


def spot_outputs(s) -> dict:
    out = labkit.stack_outputs(s, SPOT)
    labkit.require_outputs(out, "SeasonBucket", "AsgName", "InterruptTemplateId", stack_name=SPOT)
    return out


def s3_endpoint(s, vpc_id: str) -> Optional[dict]:
    eps = s.client("ec2").describe_vpc_endpoints(Filters=[
        {"Name": "vpc-id", "Values": [vpc_id]},
        {"Name": "service-name", "Values": [f"com.amazonaws.{labkit.HOME_REGION}.s3"]},
        {"Name": "vpc-endpoint-type", "Values": ["Gateway"]},
    ])["VpcEndpoints"]
    live = [e for e in eps if e.get("State", "").lower() == "available"]
    return live[0] if live else None


def metric(s, namespace: str, name: str, dims: dict, minutes: int, period: int = 60,
           stats: tuple = ("Sum",)) -> list:
    end = datetime.now(timezone.utc)
    return s.client("cloudwatch").get_metric_statistics(
        Namespace=namespace, MetricName=name,
        Dimensions=[{"Name": k, "Value": v} for k, v in dims.items()],
        StartTime=end - timedelta(minutes=minutes), EndTime=end, Period=period, Statistics=list(stats),
    )["Datapoints"]


def nat_points(s, nat_id: str, minutes: int) -> list:
    """One-minute points of everything the NAT gateway processed (to and from destinations), summed."""
    merged: dict = {}
    for name in ("BytesInFromDestination", "BytesOutToDestination"):
        for d in metric(s, "AWS/NATGateway", name, {"NatGatewayId": nat_id}, minutes):
            merged.setdefault(d["Timestamp"], 0.0)
            merged[d["Timestamp"]] += d.get("Sum", 0.0)
    return [{"Timestamp": t, "Sum": v} for t, v in merged.items()]


def get_json(s, bucket: str, key: str) -> Optional[dict]:
    s3 = s.client("s3")
    try:
        return json.loads(s3.get_object(Bucket=bucket, Key=key)["Body"].read())
    except labkit.ClientError as err:
        if labkit.error_code(err) in ("NoSuchKey", "404"):
            return None
        raise


def list_json(s, bucket: str, prefix: str) -> list:
    s3 = s.client("s3")
    keys = [o["Key"] for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
            for o in page.get("Contents", [])]
    return [get_json(s, bucket, k) for k in sorted(keys)]


def score_items(s) -> list:
    table = labkit.platform_param(s, "scores/table")
    items = []
    for page in s.client("dynamodb").get_paginator("scan").paginate(TableName=table):
        for it in page.get("Items", []):
            items.append({k: list(v.values())[0] for k, v in it.items()})
    return [i for i in items if str(i.get("game_id", "")).startswith("g")]


def quota(s, code: str) -> float:
    sq = s.client("service-quotas")
    try:
        return sq.get_service_quota(ServiceCode="ec2", QuotaCode=code)["Quota"]["Value"]
    except labkit.ClientError as err:
        if labkit.is_sign_in_error(err):
            raise
        return sq.get_aws_default_service_quota(ServiceCode="ec2", QuotaCode=code)["Quota"]["Value"]


def running_vcpus(s) -> tuple:
    """``(on_demand_vcpus, spot_vcpus)`` of pending or running standard-family instances."""
    ec2 = s.client("ec2")
    running = [i for page in ec2.get_paginator("describe_instances").paginate(
        Filters=[{"Name": "instance-state-name", "Values": ["pending", "running"]}])
        for r in page["Reservations"] for i in r["Instances"]]
    types = sorted({i["InstanceType"] for i in running})
    vcpu = {}
    if types:
        for t in ec2.describe_instance_types(InstanceTypes=types)["InstanceTypes"]:
            vcpu[t["InstanceType"]] = t["VCpuInfo"]["DefaultVCpus"]
    od = sp = 0
    for i in running:
        if i["InstanceType"][0] not in "acdhimrtz":
            continue
        n = vcpu.get(i["InstanceType"], 2)
        if i.get("InstanceLifecycle") == "spot":
            sp += n
        else:
            od += n
    return od, sp


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    s = labkit.session_from_args(args)
    cfg = labkit.load_config()
    vpc = labkit.platform_param(s, "network/vpc-id")
    ep = s3_endpoint(s, vpc)
    env: dict = {"SANDBOX_ACCOUNT": cfg["sandboxAccountId"], "MGMT_ACCOUNT": cfg["managementAccountId"],
                 "VPC_ID": vpc, "S3_ENDPOINT": ep["VpcEndpointId"] if ep else None}
    waste = outputs_if_deployed(s, WASTE)
    if waste:
        env.update({"WASTE_BUCKET": waste.get("WasteBucket"), "FILM_RT": waste.get("FilmRouteTableId"),
                    "NAT_ID": waste.get("NatGatewayId"), "FILM_SYNC_ID": waste.get("FilmSyncInstanceId"),
                    "TICKER_ID": waste.get("TickerInstanceId"), "LEGACY_ALB_ARN": waste.get("LegacyAlbArn"),
                    "LEGACY_ALB": waste.get("LegacyAlbFullName")})
    spot = outputs_if_deployed(s, SPOT)
    if spot:
        env.update({"SEASON_BUCKET": spot.get("SeasonBucket"), "SEASON_ASG": spot.get("AsgName"),
                    "INTERRUPT_TEMPLATE": spot.get("InterruptTemplateId")})
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- check ready (Part 0)

def check_ready(s, board: Checklist) -> None:
    od_quota, spot_quota = quota(s, OD_QUOTA), quota(s, SPOT_QUOTA)
    od, sp = running_vcpus(s)
    board.check("Room for Session-Waste (4 On-Demand vCPUs)", od_quota - od >= 4,
                f"On-Demand quota {od_quota:g} vCPUs, {od} in use",
                hint="Switch other session stacks off first: python tools/courtside.py off")
    if spot_quota - sp >= 2:
        board.passed("Room for one Spot instance (2 vCPUs)", f"Spot quota {spot_quota:g} vCPUs, {sp} in use")
    else:
        board.warn(f"Spot quota {spot_quota:g} vCPUs with {sp} in use: no room for a Spot instance. Part 4 has an "
                   "all On-Demand branch (python tools/lab12.py season on-demand).")
    vpc = labkit.platform_param(s, "network/vpc-id")
    eps = s.client("ec2").describe_vpc_endpoints(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["VpcEndpoints"]
    ep = s3_endpoint(s, vpc)
    board.check("The arena VPC has its S3 gateway endpoint (Lab 2)", ep is not None,
                ep["VpcEndpointId"] if ep else "none", hint="python tools/courtside.py ready 12")
    owners = ssm_endpoint_owners(eps, vpc)
    if owners:
        board.warn(f"Systems Manager endpoints are held by {', '.join(owners)}. This lab needs none and makes "
                   "none, so they do not block it; they bill by the hour, so switch their stack off if you are done with it.")
    try:
        mgmt = labkit.management_session()
        status = {t["TagKey"]: t["Status"] for t in mgmt.client("ce", region_name=CE_REGION).list_cost_allocation_tags(
            TagKeys=list(COST_TAGS), Type="UserDefined").get("CostAllocationTags", [])}
        for k in COST_TAGS:
            if status.get(k) == "Active":
                board.passed(f"Cost allocation tag {k!r} is active")
            else:
                board.warn(f"Cost allocation tag {k!r} is {status.get(k, 'not listed')}. Part 1 says what that means "
                           "for your bill and how to catch up.")
    except SystemExit:
        board.warn("The management profile (default) is not signed in: Part 1 needs it. Run: aws login --profile default")


# ---------------------------------------------------------------- bill

def cmd_bill(args) -> int:
    cfg = labkit.load_config()
    sandbox = cfg["sandboxAccountId"]
    mgmt = labkit.management_session()
    ce = mgmt.client("ce", region_name=CE_REGION)
    today = date.today()
    first = today.replace(day=1)
    start = (first - timedelta(days=1)).replace(day=1) if args.months > 1 else first
    for _ in range(max(0, args.months - 2)):
        start = (start - timedelta(days=1)).replace(day=1)
    end = today if today > start else today + timedelta(days=1)
    only_sandbox = {"Dimensions": {"Key": "LINKED_ACCOUNT", "Values": [sandbox]}}
    print(dim(f"Three Cost Explorer API requests from the management account, $0.01 each. "
              f"{start} to {end} (end excluded), sandbox {sandbox} only."))

    def query(group_by: list, flt: dict) -> list:
        return ce.get_cost_and_usage(TimePeriod={"Start": start.isoformat(), "End": end.isoformat()},
                                     Granularity="MONTHLY", Metrics=["UnblendedCost"],
                                     GroupBy=group_by, Filter=flt)["ResultsByTime"]

    def show(title: str, results: list, label) -> None:
        print()
        print(bold(title))
        for period in results:
            print(f"  {period['TimePeriod']['Start']}" + (dim("  (estimated, month not closed)") if period.get("Estimated") else ""))
            rows = sorted(((label(g["Keys"]), float(g["Metrics"]["UnblendedCost"]["Amount"])) for g in period["Groups"]),
                          key=lambda r: -r[1])
            if not rows:
                print(dim("    nothing yet"))
            for name, amount in rows:
                print(f"    {name:<44} ${amount:8.2f}")

    show("By billing tag", query([{"Type": "TAG", "Key": "billing"}], only_sandbox), lambda k: tag_group(k[0]))
    show("By lab tag", query([{"Type": "TAG", "Key": "lab"}], only_sandbox), lambda k: tag_group(k[0]))
    always_on = {"And": [only_sandbox, {"Tags": {"Key": "billing", "Values": ["always-on"]}}]}
    show("Always-on spending, by service", query([{"Type": "DIMENSION", "Key": "SERVICE"}], always_on), lambda k: k[0])
    print()
    print(dim("(no tag key) is cost that carried no such tag when it was incurred, or that billing had not yet "
              "attached the activated tag to. Part 1 explains both."))
    return 0


# ---------------------------------------------------------------- audit

def cmd_audit(args) -> int:
    s = labkit.session_from_args(args)
    vpc = labkit.platform_param(s, "network/vpc-id")
    ec2 = s.client("ec2")
    window = args.minutes
    print(bold(f"What CloudWatch shows in the arena VPC ({vpc}), last {window} minutes"))

    print()
    print(bold("NAT gateways") + dim("  (AWS/NATGateway, bytes to and from destinations, 1-minute sums)"))
    nats = ec2.describe_nat_gateways(Filter=[{"Name": "vpc-id", "Values": [vpc]},
                                              {"Name": "state", "Values": ["available"]}])["NatGateways"]
    tables = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vpc]}])["RouteTables"]
    if not nats:
        print(dim("  none"))
    for n in nats:
        pts = nat_points(s, n["NatGatewayId"], window)
        total = metric_sum(pts)
        users = [t["RouteTableId"] for t in tables
                 if any(r.get("NatGatewayId") == n["NatGatewayId"] for r in t.get("Routes", []))]
        print(f"  {n['NatGatewayId']}  subnet {n['SubnetId']}")
        if not pts:
            print(dim("    no data points yet: NAT metrics appear a few minutes after traffic starts"))
        else:
            print(f"    processed {human_bytes(total)} in {len(pts)} minute(s) with data; at this rate "
                  f"about {gb_per_month(total, len(pts)):.0f} GB a month")
            print(dim("    last minutes: " + ", ".join(human_bytes(v) for _, v in per_minute(pts)[-5:])))
        print(f"    route tables that send traffic to it: {', '.join(users) or 'none'}")

    print()
    print(bold("Load balancers") + dim("  (AWS/ApplicationELB RequestCount, 5-minute sums)"))
    lbs = [lb for page in s.client("elbv2").get_paginator("describe_load_balancers").paginate()
           for lb in page["LoadBalancers"] if lb.get("VpcId") == vpc]
    if not lbs:
        print(dim("  none"))
    for lb in lbs:
        full = lb["LoadBalancerArn"].split(":loadbalancer/", 1)[-1]
        pts = metric(s, "AWS/ApplicationELB", "RequestCount", {"LoadBalancer": full}, window, period=300)
        age_h = (datetime.now(timezone.utc) - lb["CreatedTime"]).total_seconds() / 3600
        print(f"  {lb['LoadBalancerName']}  {lb['Scheme']}, {lb['Type']}, up {age_h:.1f} h")
        if pts:
            print(f"    {metric_sum(pts):.0f} requests in {len(pts)} five-minute period(s)")
        else:
            print(dim("    no RequestCount data points at all (a load balancer reports metrics only while requests flow)"))

    print()
    print(bold("Instances") + dim("  (AWS/EC2 CPUUtilization; memory is invisible without the CloudWatch agent)"))
    insts = [i for page in ec2.get_paginator("describe_instances").paginate(
        Filters=[{"Name": "vpc-id", "Values": [vpc]}, {"Name": "instance-state-name", "Values": ["running"]}])
        for r in page["Reservations"] for i in r["Instances"]]
    if not insts:
        print(dim("  none running"))
    info = {}
    if insts:
        for t in ec2.describe_instance_types(InstanceTypes=sorted({i["InstanceType"] for i in insts}))["InstanceTypes"]:
            info[t["InstanceType"]] = (t["VCpuInfo"]["DefaultVCpus"], t["MemoryInfo"]["SizeInMiB"] / 1024)
    for i in insts:
        name = {t["Key"]: t["Value"] for t in i.get("Tags", [])}.get("Name", "")
        vcpus, mem = info.get(i["InstanceType"], (0, 0))
        pts = metric(s, "AWS/EC2", "CPUUtilization", {"InstanceId": i["InstanceId"]}, window,
                     period=60, stats=("Average", "Maximum"))
        life = i.get("InstanceLifecycle", "on-demand")
        print(f"  {i['InstanceId']}  {name or '(no name)'}  {i['InstanceType']} ({vcpus} vCPUs, {mem:g} GiB), {life}")
        if pts:
            avg = metric_sum(pts, "Average") / len(pts)
            peak = max(d.get("Maximum", 0.0) for d in pts)
            print(f"    CPU average {avg:.1f}%, peak {peak:.1f}% over {len(pts)} point(s)")
        else:
            print(dim("    no CPU data points yet"))
    print()
    print(dim("Facts only. Which of these is waste, and what fixes it without breaking its job, is your call."))
    return 0


# ---------------------------------------------------------------- the three fixes

def check_nat(s, board: Checklist) -> None:
    out = waste_outputs(s)
    vpc = labkit.platform_param(s, "network/vpc-id")
    ep = s3_endpoint(s, vpc)
    routed = ep is not None and out["FilmRouteTableId"] in ep.get("RouteTableIds", [])
    board.check("The film subnet's route table is associated with the S3 gateway endpoint", routed,
                f"{out['FilmRouteTableId']} on {ep['VpcEndpointId'] if ep else 'no endpoint'}",
                hint="Which route wins for an S3 address: 0.0.0.0/0, or a prefix list? Who adds the prefix list route?")
    pts = nat_points(s, out["NatGatewayId"], 10)
    quiet = quiet_tail(pts)
    if quiet is None:
        board.fail("NAT gateway traffic has dropped", "fewer than three minutes of data yet",
                   hint="Wait two minutes and run the check again.")
    else:
        last = ", ".join(human_bytes(v) for _, v in per_minute(pts)[-3:])
        board.check("NAT gateway traffic has dropped to background (last three minutes)", quiet, last,
                    hint="Still a film a minute: the change takes effect for new connections; wait two minutes."
                    if routed else "The traffic still has no other way to S3.")
    beat = get_json(s, out["WasteBucket"], "heartbeat/film-sync.json")
    board.check("The film sync still works (heartbeat within 3 minutes)", fresh(beat, datetime.now(timezone.utc)),
                json.dumps(beat) if beat else "no heartbeat",
                hint="If the endpoint carries the traffic but the copy fails, read the endpoint's policy (Lab 2, Part 5).")


def check_alb(s, board: Checklist) -> None:
    out = waste_outputs(s)
    try:
        s.client("elbv2").describe_load_balancers(LoadBalancerArns=[out["LegacyAlbArn"]])
        board.fail("The legacy load balancer is gone", "it still exists and bills by the hour",
                   hint="RequestCount said nobody uses it. What is the cheapest version of an unused thing?")
    except labkit.ClientError as err:
        if labkit.error_code(err) != "LoadBalancerNotFound":
            raise
        board.passed("The legacy load balancer is gone")


def check_size(s, board: Checklist) -> None:
    out = waste_outputs(s)
    inst = s.client("ec2").describe_instances(InstanceIds=[out["TickerInstanceId"]])["Reservations"][0]["Instances"][0]
    kind, state = inst["InstanceType"], inst["State"]["Name"]
    board.check("The ticker runs on a size that fits its job", kind in SMALL_ENOUGH, kind,
                hint="Stopped instance, a new instance type, started again.")
    board.check("The ticker is running", state == "running", state, hint="aws ec2 start-instances")
    beat = get_json(s, out["WasteBucket"], "heartbeat/ticker.json")
    board.check("The ticker still writes its heartbeat (within 3 minutes)", fresh(beat, datetime.now(timezone.utc)),
                json.dumps(beat) if beat else "no heartbeat",
                hint="After a start it takes about a minute to boot and write again.")


# ---------------------------------------------------------------- budget

def budget_file(solution: bool):
    folder = "lab12-solutions" if solution else "lab12"
    return labkit.REPO / "infra" / "policies" / folder / "sandbox-budget.json"


def cmd_budget(args) -> int:
    cfg = labkit.load_config()
    path = budget_file(args.solution)
    doc = fill_budget(json.loads(path.read_text()), cfg["sandboxAccountId"])
    if not doc["Budget"].get("FilterExpression") or not doc.get("Notifications"):
        labkit.die(f"{path.relative_to(labkit.REPO)} has no filter or no notifications yet. Write them first "
                   "(Part 3), or use --solution.")
    if not args.email:
        labkit.die("Say where alerts go: --email <your address>")
    mgmt = labkit.management_session()
    budgets = mgmt.client("budgets", region_name=CE_REGION)
    try:
        budgets.delete_budget(AccountId=cfg["managementAccountId"], BudgetName=doc["Budget"]["BudgetName"])
        print(dim("Replaced the existing budget of the same name."))
    except labkit.ClientError as err:
        if labkit.error_code(err) != "NotFoundException":
            raise
    subscribers = [{"Notification": n, "Subscribers": [{"SubscriptionType": "EMAIL", "Address": args.email}]}
                   for n in doc["Notifications"]]
    try:
        budgets.create_budget(AccountId=cfg["managementAccountId"], Budget=doc["Budget"],
                              NotificationsWithSubscribers=subscribers)
    except labkit.ClientError as err:
        legacy = legacy_budget(doc["Budget"])
        if labkit.error_code(err) not in ("InvalidParameterException", "ValidationException") or legacy is None:
            raise
        print(yellow("Budgets refused the FilterExpression form: ") + str(err))
        print(dim("Retrying with the older CostFilters form of the same filter (LinkedAccount). Same meaning."))
        budgets.create_budget(AccountId=cfg["managementAccountId"], Budget=legacy,
                              NotificationsWithSubscribers=subscribers)
    print(green("Created ") + f"budget {doc['Budget']['BudgetName']} in the management account from "
          f"{path.relative_to(labkit.REPO)}, {len(doc['Notifications'])} alert(s).")
    return 0


def check_budget(board: Checklist) -> None:
    cfg = labkit.load_config()
    mgmt = labkit.management_session()
    budgets = mgmt.client("budgets", region_name=CE_REGION)
    try:
        b = budgets.describe_budget(AccountId=cfg["managementAccountId"], BudgetName=BUDGET_NAME,
                                    ShowFilterExpression=True)["Budget"]
    except labkit.ClientError as err:
        if labkit.error_code(err) != "NotFoundException":
            raise
        board.fail(f"Budget {BUDGET_NAME} exists in the management account", "not found",
                   hint="python tools/lab12.py budget --email <address>")
        return
    board.passed(f"Budget {BUDGET_NAME} exists", f"{b['BudgetLimit']['Amount']} {b['BudgetLimit']['Unit']} a month")
    board.check("It counts only the sandbox account", budget_targets_sandbox(b, cfg["sandboxAccountId"]),
                hint="A filter on the LINKED_ACCOUNT dimension.")
    notes = budgets.describe_notifications_for_budget(AccountId=cfg["managementAccountId"],
                                                      BudgetName=BUDGET_NAME)["Notifications"]
    board.check("It has at least one alert", bool(notes),
                ", ".join(f"{n['NotificationType'].lower()} > {n['Threshold']:g}%" for n in notes) or "none")


# ---------------------------------------------------------------- season

def season_start(s, args) -> int:
    out = spot_outputs(s)
    import gamesim
    args.sims = max(10, min(args.sims, 2000))
    args.seconds_per_game = max(30, min(args.seconds_per_game, 300))
    statuses = {i["game_id"]: i.get("status") for i in score_items(s)}
    games, note = remaining_games(gamesim.schedule(), statuses)
    run_id = datetime.now(timezone.utc).strftime("run-%Y%m%d-%H%M%S")
    config = {"run_id": run_id, "sims": args.sims, "seconds_per_game": args.seconds_per_game,
              "games": [{"game_id": g["game_id"], "home": g["home"], "away": g["away"]} for g in games]}
    s.client("s3").put_object(Bucket=out["SeasonBucket"], Key="config.json", Body=json.dumps(config).encode(),
                              ContentType="application/json")
    print(green("Started ") + f"{run_id}: {len(games)} games ({note}), {args.sims} simulations each, "
          f"about {args.seconds_per_game} s a game per worker.")
    print(dim("Workers pick it up within 20 seconds. Watch: python tools/lab12.py season watch"))
    return 0


def season_state(s, bucket: str) -> Optional[dict]:
    config = get_json(s, bucket, "config.json")
    if not config:
        return None
    run = config["run_id"]
    return {"config": config, "results": [r for r in list_json(s, bucket, f"runs/{run}/results/") if r],
            "partial": [p for p in list_json(s, bucket, f"runs/{run}/partial/") if p],
            "claims": list_json(s, bucket, f"runs/{run}/claims/"),
            "events": [e for e in list_json(s, bucket, f"runs/{run}/events/") if e]}


def season_watch(s, args) -> int:
    out = spot_outputs(s)
    deadline = time.monotonic() + min(args.minutes, 45) * 60
    seen = 0
    while True:
        g = s.client("autoscaling").describe_auto_scaling_groups(AutoScalingGroupNames=[out["AsgName"]])["AutoScalingGroups"][0]
        ids = [i["InstanceId"] for i in g["Instances"]]
        life = {}
        if ids:
            for r in s.client("ec2").describe_instances(InstanceIds=ids)["Reservations"]:
                for i in r["Instances"]:
                    life[i["InstanceId"]] = i.get("InstanceLifecycle", "on-demand")
        print(bold(datetime.now().strftime("%H:%M:%S")) + f"  group {g['DesiredCapacity']} wanted")
        for i in g["Instances"]:
            print(f"  {i['InstanceId']}  {life.get(i['InstanceId'], '?'):<10} {i['InstanceType']:<11} "
                  f"{i['AvailabilityZone']}  {i['LifecycleState']}")
        st = season_state(s, out["SeasonBucket"])
        if not st:
            print(dim("  no run yet: python tools/lab12.py season start"))
        else:
            total = len(st["config"]["games"])
            print(f"  games done {len(st['results'])} of {total}" +
                  "".join(f"; {p.get('owner', '?')} checkpoint {p['sims_done']}/{st['config']['sims']}" for p in st["partial"]))
            for e in st["events"][seen:]:
                print(dim(f"    {e['at']}  {e['instance']} ({e['lifecycle']})  {e['kind']}  {e.get('game_id', '')}  {e.get('detail', '')}"))
            seen = len(st["events"])
            if len(st["results"]) >= total:
                print(green("  The season is simulated.") + " python tools/lab12.py season report")
                return 0
        if time.monotonic() + args.every > deadline:
            print(dim("Stopped watching (time limit). Run it again to carry on."))
            return 0
        time.sleep(args.every)


def season_report(s, args) -> int:
    out = spot_outputs(s)
    st = season_state(s, out["SeasonBucket"])
    if not st:
        labkit.die("No run yet: python tools/lab12.py season start")
    finals = [i for i in score_items(s) if i.get("status") == "final"]
    simulated = {r["game_id"] for r in st["results"]}
    finals = [f for f in finals if f["game_id"] not in simulated]
    print(bold(f"Projected final standings ({st['config']['run_id']})") +
          dim(f"  {len(finals)} real results + {len(st['results'])} simulated games"))
    print(f"  {'team':<10} {'won':>4} {'lost':>5} {'projected':>10}")
    for team, w, l, ew, el in projection(finals, st["results"]):
        print(f"  {team:<10} {w:>4} {l:>5} {ew:>6.1f}-{el:<4.1f}")
    for r in st["results"]:
        mark = yellow(f"  resumed at {r['resumed_from']}") if r.get("resumed_from") else ""
        print(dim(f"  {r['game_id']} {r['home']} v {r['away']}: home wins {r['home_win_pct']}%, "
                  f"by {r['finished_by']} ({r['lifecycle']})") + mark)
    return 0


def season_on_demand(s, args) -> int:
    out = spot_outputs(s)
    s.client("autoscaling").update_auto_scaling_group(
        AutoScalingGroupName=out["AsgName"],
        MixedInstancesPolicy={"InstancesDistribution": {"OnDemandPercentageAboveBaseCapacity": 100}})
    print(f"{out['AsgName']} now launches On-Demand above its base too (2 x t4g.micro = 4 vCPUs). "
          "A Spot instance it already has stays until it goes.")
    return 0


def check_season(s, board: Checklist) -> None:
    out = spot_outputs(s)
    st = season_state(s, out["SeasonBucket"])
    if not board.check("A run exists", st is not None, hint="python tools/lab12.py season start"):
        return
    total = len(st["config"]["games"])
    board.check("Every game is simulated", len(st["results"]) >= total, f"{len(st['results'])} of {total}",
                hint="Workers still busy? python tools/lab12.py season watch")
    resumed = [r for r in st["results"] if r.get("resumed_from")]
    kinds = {e["kind"] for e in st["events"]}
    board.check("At least one game was resumed from a checkpoint", bool(resumed),
                ", ".join(f"{r['game_id']} at {r['resumed_from']}" for r in resumed) or "none",
                hint="Interrupt the Spot instance while it is mid-game (Part 4).")
    workers = {r["finished_by"] for r in st["results"]} | {e["instance"] for e in st["events"]}
    board.check("More than one instance worked on the run", len(workers) >= 2, f"{len(workers)} instance(s)")
    if "notice" in kinds:
        board.passed("A worker saw a Spot interruption notice and checkpointed")
    else:
        board.warn("No interruption notice was seen (an instance terminated outright, or the all On-Demand path).")


# ---------------------------------------------------------------- all, cleanup

def lab12_tables(s, table_ids: list) -> list:
    """Route table ids from ``table_ids`` that are lab 12's, or that no longer exist."""
    ec2 = s.client("ec2")
    out = []
    for rt in table_ids:
        try:
            t = ec2.describe_route_tables(RouteTableIds=[rt])["RouteTables"][0]
        except labkit.ClientError as err:
            if labkit.error_code(err) == "InvalidRouteTableID.NotFound":
                out.append(rt)
                continue
            raise
        if {x["Key"]: x["Value"] for x in t.get("Tags", [])}.get("lab") == LAB_TAG:
            out.append(rt)
    return out


def check_all(s, board: Checklist) -> None:
    net = labkit.platform_params(s, "network")
    vpc = net.get("network/vpc-id")
    ep = s3_endpoint(s, vpc) if vpc else None
    if not board.check("The arena's S3 gateway endpoint exists", ep is not None, hint="python tools/courtside.py ready 12"):
        return
    private = {net.get("network/private-route-table-a"), net.get("network/private-route-table-b")}
    board.check("It still serves both private route tables (Labs 2 and 3 rely on it)",
                private <= set(ep.get("RouteTableIds", [])), ", ".join(sorted(x for x in private if x)))
    extra = lab12_tables(s, ep.get("RouteTableIds", []))
    board.check("It carries no route table of this lab", not extra, ", ".join(extra) or "none",
                hint="python tools/lab12.py cleanup")
    try:
        check_budget(board)
    except SystemExit:
        board.warn("Could not reach the management account to check the budget. Run: aws login --profile default")


def cmd_cleanup(args) -> int:
    s = labkit.session_from_args(args)
    vpc = labkit.platform_param(s, "network/vpc-id", default=None)
    ep = s3_endpoint(s, vpc) if vpc else None
    extra = lab12_tables(s, ep.get("RouteTableIds", [])) if ep else []
    if not extra:
        print(green("Nothing to clean up.") + " The S3 endpoint carries no route table of this lab.")
    else:
        s.client("ec2").modify_vpc_endpoint(VpcEndpointId=ep["VpcEndpointId"], RemoveRouteTableIds=extra)
        print(green("Removed ") + f"{', '.join(extra)} from {ep['VpcEndpointId']}. Courtside-Network's endpoint is as Lab 2 left it.")
    print(dim(f"The budget {BUDGET_NAME} stays (it is free). To remove it: aws budgets delete-budget "
              f"--account-id <management-id> --budget-name {BUDGET_NAME} --profile default"))
    return 0


def cmd_catchup(args) -> int:
    print(green("Nothing to catch up for Lab 12.") + " Both of its stacks are session stacks, and no later lab "
          "relies on the budget or on anything this lab changes by hand.")
    return 0


# ---------------------------------------------------------------- command line

CHECKS = {"ready": ("Part 0 · ready for the cost audit", check_ready),
          "nat": ("Part 2 · S3 traffic off the NAT gateway", check_nat),
          "alb": ("Part 2 · the idle load balancer", check_alb),
          "size": ("Part 2 · the oversized ticker", check_size),
          "season": ("Part 4 · the season survived an interruption", check_season),
          "all": ("Wrap-up · what Lab 12 leaves behind", check_all)}


def cmd_check(args) -> int:
    if args.part == "budget":
        board = Checklist("Part 3 · the sandbox budget (management account)")
        check_budget(board)
        return board.finish()
    s = labkit.session_from_args(args)
    title, fn = CHECKS[args.part]
    board = Checklist(title)
    fn(s, board)
    return board.finish()


def cmd_season(args) -> int:
    s = labkit.session_from_args(args)
    return {"start": season_start, "watch": season_watch, "report": season_report,
            "on-demand": season_on_demand}[args.action](s, args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python tools/lab12.py", description=__doc__.split("\n\n")[0],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines (eval \"$(python tools/lab12.py env)\")"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part with real calls"))
    p.add_argument("part", choices=[*CHECKS, "budget"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("bill", help="the sandbox's bill by tag and service ($0.03 of API requests)"))
    p.add_argument("--months", type=int, default=2, choices=(1, 2, 3), help="months back, this one included (default 2)")
    p.set_defaults(run=cmd_bill)

    p = labkit.add_common_args(sub.add_parser("audit", help="CloudWatch facts about the arena VPC's billable pieces"))
    p.add_argument("--minutes", type=int, default=30, help="look-back window (default 30, cap 180)")
    p.set_defaults(run=lambda a: cmd_audit(argparse.Namespace(**{**vars(a), "minutes": max(10, min(a.minutes, 180))})))

    p = labkit.add_common_args(sub.add_parser("budget", help="create the sandbox budget in the management account"))
    p.add_argument("--email", help="where the alerts go")
    p.add_argument("--solution", action="store_true", help="use the worked answer in infra/policies/lab12-solutions/")
    p.set_defaults(run=cmd_budget)

    p = labkit.add_common_args(sub.add_parser("season", help="the Spot season simulation"))
    p.add_argument("action", choices=["start", "watch", "report", "on-demand"])
    p.add_argument("--sims", type=int, default=SEASON_SIMS, help=f"simulations per game (start; default {SEASON_SIMS}, cap 2000)")
    p.add_argument("--seconds-per-game", type=int, default=SEASON_SECONDS_PER_GAME,
                   help=f"pace per game per worker (start; default {SEASON_SECONDS_PER_GAME}, 30 to 300)")
    p.add_argument("--every", type=int, default=15, help="seconds between snapshots (watch; default 15)")
    p.add_argument("--minutes", type=int, default=30, help="stop watching after this long (default 30, cap 45)")
    p.set_defaults(run=cmd_season)

    p = labkit.add_common_args(sub.add_parser("cleanup", help="take this lab's route table off the S3 endpoint"))
    p.set_defaults(run=cmd_cleanup)

    # `courtside.py off` and `teardown` call this before they destroy Session-Waste, so the platform's
    # S3 endpoint never keeps a route table that no longer exists.
    p = labkit.add_common_args(sub.add_parser("predestroy", help="same as cleanup; run by courtside.py off and teardown"))
    p.set_defaults(run=cmd_cleanup)

    p = labkit.add_common_args(sub.add_parser("catchup", help="what later labs need from this one (nothing)"))
    p.set_defaults(run=cmd_catchup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
