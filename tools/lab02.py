#!/usr/bin/env python3
"""lab02: the Lab 2 tool (the arena network). It tries things and reports what happened.

    python tools/lab02.py env                       export lines: VPC, endpoints, route tables, probes
    python tools/lab02.py check hand                Part 1: the VPC you typed by hand
    python tools/lab02.py check network             Part 2: Courtside-Network and its parameters
    python tools/lab02.py check probes              Part 3: both probes are managed nodes; the way out works
    python tools/lab02.py check filters             Part 4: the score feed crosses the network ACL
    python tools/lab02.py check endpoint            Part 5: S3 through the gateway endpoint, with your policy
    python tools/lab02.py check tags                Part 0: the cost allocation tags (management account)
    python tools/lab02.py check all                 wrap-up: the platform network is clean and healthy
    python tools/lab02.py probe internet|feed|s3|packages|all
                                                    run a test ON the private probe (SSM Run Command)
    python tools/lab02.py break stateless-return    delete the probe ACL's inbound return-traffic rule
    python tools/lab02.py restore stateless-return  put it back exactly as the stack defines it
    python tools/lab02.py catchup                   the by-hand step later labs rely on (cost allocation tags)

The probes run on the private instance through ``labkit.run_command``, so they
work without the Session Manager plugin and without any inbound port.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import shlex
import sys
from typing import Any, Optional

import labkit
from labkit import Checklist, bold, dim, green, red, yellow

NETWORK_STACK = "Courtside-Network"
NAT_STACK = "Session-Nat"
PROBES_STACK = "Session-Probes"

NETWORK_KEYS = [
    "network/vpc-id", "network/vpc-cidr",
    "network/public-subnet-a", "network/public-subnet-b",
    "network/private-subnet-a", "network/private-subnet-b",
    "network/public-route-table-a", "network/public-route-table-b",
    "network/private-route-table-a", "network/private-route-table-b",
]

HAND_NAME = "courtside-hand"
COST_TAGS = ("project", "lab", "billing")
FEED_PORT = 8080

# The probe network ACL (infra/lib/lab02/probes-stack.ts, NACL_RULES): the rule the break deletes.
RETURN_RULE = {"RuleNumber": 120, "Egress": False, "Protocol": "6", "RuleAction": "allow",
               "CidrBlock": "0.0.0.0/0", "PortRange": {"From": 1024, "To": 65535}}

AL2023_REPO = "al2023-repos-{region}-de612dc2"
ECR_LAYERS = "prod-{region}-starport-layer-bucket"
CDK_ASSETS = "cdk-hnb659fds-assets-{account}-{region}"
SCOUTING_BUCKET = "courtside-lab02-scouting-{account}-{region}"


# ---------------------------------------------------------------- stacks, tolerant


def outputs_if_deployed(session, stack: str) -> Optional[dict]:
    """A stack's outputs, or None when it is not deployed (or not in a usable state)."""
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"]
    except labkit.ClientError as err:
        if labkit.error_code(err) == "ValidationError":
            return None
        raise
    status = stacks[0]["StackStatus"]
    if not status.endswith("_COMPLETE") or status.startswith(("ROLLBACK", "DELETE")):
        return None
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def probes_or_die(session) -> dict:
    out = outputs_if_deployed(session, PROBES_STACK)
    if out is None:
        labkit.die(f"{PROBES_STACK} is not deployed. Switch it on: "
                   f"(cd infra && npx cdk deploy {PROBES_STACK} --profile sandbox)")
    return out


# ---------------------------------------------------------------- env


def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    env: dict = {}
    net = outputs_if_deployed(session, NETWORK_STACK)
    if net is None:
        print(f"# {NETWORK_STACK} is not deployed yet (Part 2 deploys it)", file=sys.stderr)
    else:
        params = labkit.platform_params(session, "network")
        env.update({
            "VPC_ID": net.get("VpcId"), "S3_ENDPOINT": net.get("S3EndpointId"),
            "DYNAMO_ENDPOINT": net.get("DynamoEndpointId"),
            "VPC_CIDR": params.get("network/vpc-cidr"),
            "PUBLIC_SUBNET_A": params.get("network/public-subnet-a"),
            "PRIVATE_SUBNET_A": params.get("network/private-subnet-a"),
            "PUBLIC_RT_A": params.get("network/public-route-table-a"),
            "PRIVATE_RT_A": params.get("network/private-route-table-a"),
            "PRIVATE_RT_B": params.get("network/private-route-table-b"),
        })
    nat = outputs_if_deployed(session, NAT_STACK)
    if nat:
        env.update({"NAT_ID": nat.get("NatGatewayId"), "NAT_IP": nat.get("NatPublicIp")})
    probes = outputs_if_deployed(session, PROBES_STACK)
    if probes:
        env.update({
            "PUBLIC_PROBE": probes.get("PublicProbeId"), "PRIVATE_PROBE": probes.get("PrivateProbeId"),
            "FEED_IP": probes.get("PublicProbePrivateIp"), "PROBE_BUCKET": probes.get("ProbeBucket"),
            "PROBE_ROLE_ARN": probes.get("ProbeRoleArn"), "PROBE_NACL": probes.get("ProbeNaclId"),
            "FLOW_LOGS": probes.get("FlowLogGroup"),
        })
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- probes on the instance


def probe_script(tests: list, feed_ip: str = "", bucket: str = "", region: str = labkit.HOME_REGION) -> list:
    """Shell lines that run each test and print one ``RESULT <test> ok|fail <detail>`` line per test."""
    lines = [
        f"export AWS_DEFAULT_REGION={region} AWS_MAX_ATTEMPTS=1",
        'say() { echo "RESULT $1 $2 $(echo "$3" | tr "\\n" " " | cut -c1-300)"; }',
    ]
    if "internet" in tests:
        lines.append('if out=$(curl -sS -m 10 https://checkip.amazonaws.com 2>&1); then say internet ok "seen from outside as $out"; '
                     'else say internet fail "$out"; fi')
    if "feed" in tests:
        url = f"http://{feed_ip}:{FEED_PORT}/score.json"
        lines.append(f'if out=$(curl -sS -m 8 {shlex.quote(url)} 2>&1); then say feed ok "$out"; '
                     'else say feed fail "$out"; fi')
    if "s3" in tests:
        key = f"s3://{bucket}/probe/hello.txt"
        lines.append(f'if out=$(echo "courtside lab02 $(date -u +%FT%TZ)" | timeout 40 aws s3 cp - {shlex.quote(key)} '
                     '--cli-connect-timeout 5 --cli-read-timeout 10 2>&1) && '
                     f'out=$(timeout 40 aws s3 cp {shlex.quote(key)} - --cli-connect-timeout 5 --cli-read-timeout 10 2>&1); '
                     'then say s3 ok "wrote and read back: $out"; else say s3 fail "$out"; fi')
    if "packages" in tests:
        lines.append('if out=$(timeout 150 dnf -q makecache --refresh 2>&1); then say packages ok "dnf refreshed the package metadata"; '
                     'else say packages fail "$(echo "$out" | tail -n 3)"; fi')
    return lines


def parse_probe_output(stdout: str) -> dict:
    """``{test: (ok, detail)}`` from the ``RESULT`` lines a probe script prints."""
    results = {}
    for line in stdout.splitlines():
        parts = line.strip().split(" ", 3)
        if len(parts) >= 3 and parts[0] == "RESULT":
            results[parts[1]] = (parts[2] == "ok", parts[3] if len(parts) > 3 else "")
    return results


def run_probes(session, tests: list) -> Optional[dict]:
    """Run tests on the private probe; ``None`` (after saying why) when it cannot be reached."""
    out = probes_or_die(session)
    iid = out["PrivateProbeId"]
    if iid not in labkit.ssm_online(session, [iid]):
        print(red("The private probe is not an online managed node.") +
              " Right after a deploy, give its SSM Agent two or three minutes to register, then try again.")
        print(dim("  It reaches Systems Manager through the interface endpoints in Session-Probes, not through NAT."))
        return None
    script = probe_script(tests, out.get("PublicProbePrivateIp", ""), out.get("ProbeBucket", ""),
                          getattr(session, "region_name", None) or labkit.HOME_REGION)
    # Worst case: internet 10 s + feed 8 s + s3 2×40 s + packages 150 s, plus the agent's own overhead.
    timeout = 300 if "packages" in tests else 150
    result = labkit.run_command(session, iid, script, timeout=timeout, comment="lab02 probe")[iid]
    found = parse_probe_output(result.stdout)
    if not found:
        print(red(f"No answer from the probe ({result.status}).") + (f" {result.stderr.strip()[:300]}" if result.stderr else ""))
        return None
    return found


HINTS = {
    "internet": "No NAT route? Is Session-Nat deployed, and does the private route table send 0.0.0.0/0 to it?",
    "feed": "Security groups are stateful; network ACLs are not. Which direction does the reply travel?",
    "s3": "IAM allows the probe role on its bucket. What else sits between the instance and S3?",
    "packages": "The package repository is an S3 bucket too, and the Courtside account does not own it.",
}


def cmd_probe(args) -> int:
    session = labkit.session_from_args(args)
    tests = ["internet", "feed", "s3", "packages"] if args.test == "all" else [args.test]
    found = run_probes(session, tests)
    if found is None:
        return 1
    board = Checklist(f"From the private probe: {', '.join(tests)}")
    for t in tests:
        ok, detail = found.get(t, (False, "no result"))
        board.check(t, ok, detail, hint=HINTS.get(t, ""))
    return board.finish()


# ---------------------------------------------------------------- endpoint policy evaluation


def _as_list(v) -> list:
    return v if isinstance(v, list) else [v]


def _cond_ok(cond: dict, context: dict) -> bool:
    for op, pairs in (cond or {}).items():
        if op not in ("StringEquals", "StringLike"):
            return False  # an operator this small evaluator does not model: assume it does not match
        for key, want in pairs.items():
            have = context.get(key)
            if have is None:
                return False
            pats = _as_list(want)
            if op == "StringEquals" and have not in pats:
                return False
            if op == "StringLike" and not any(fnmatch.fnmatchcase(have, p) for p in pats):
                return False
    return True


def policy_allows(policy: dict, action: str, resource: str, context: dict) -> bool:
    """Does an endpoint policy allow ``action`` on ``resource``? Allow/Deny with Action, Resource,
    and StringEquals/StringLike conditions; enough for the shapes this lab uses."""
    allowed = False
    for st in _as_list(policy.get("Statement", [])):
        actions = _as_list(st.get("Action", []))
        resources = _as_list(st.get("Resource", []))
        if not any(fnmatch.fnmatchcase(action.lower(), a.lower()) for a in actions):
            continue
        if not any(fnmatch.fnmatchcase(resource, r) for r in resources):
            continue
        if not _cond_ok(st.get("Condition", {}), context):
            continue
        if st.get("Effect") == "Deny":
            return False
        if st.get("Effect") == "Allow":
            allowed = True
    return allowed


def is_full_access(policy: dict) -> bool:
    """True for the default endpoint policy (everything, everyone, no condition)."""
    return policy_allows(policy, "s3:PutObject", "arn:aws:s3:::someone-elses-bucket/x",
                         {"aws:ResourceAccount": "000000000000"})


def endpoint_policy(session, endpoint_id: str) -> dict:
    ep = session.client("ec2").describe_vpc_endpoints(VpcEndpointIds=[endpoint_id])["VpcEndpoints"][0]
    return json.loads(ep.get("PolicyDocument") or "{}")


def judge_policy(board: Checklist, policy: dict, account: str, region: str, require_restricted: bool) -> None:
    own = f"arn:aws:s3:::courtside-lab02-probe-{account}-{region}/probe/hello.txt"
    assets = f"arn:aws:s3:::{CDK_ASSETS.format(account=account, region=region)}/asset.zip"
    repo = f"arn:aws:s3:::{AL2023_REPO.format(region=region)}/core/mirrors/latest/aarch64/mirror.list"
    layers = f"arn:aws:s3:::{ECR_LAYERS.format(region=region)}/layer"
    # Both spellings of "the account that owns the bucket" are valid in an S3 endpoint policy.
    ctx_own = {"aws:ResourceAccount": account, "s3:ResourceAccount": account}
    ctx_aws = {"aws:ResourceAccount": "aws-owned", "s3:ResourceAccount": "aws-owned"}
    board.check("The endpoint policy lets instances use buckets the Courtside account owns",
                policy_allows(policy, "s3:PutObject", own, ctx_own) and policy_allows(policy, "s3:GetObject", own, ctx_own),
                hint="Allow every bucket the account owns, not one by name: later labs need buckets that do not exist yet.")
    board.check("The endpoint policy lets instances read the CDK assets bucket (Lab 3 boots from it)",
                policy_allows(policy, "s3:GetObject", assets, ctx_own),
                hint="CDK uploads instance code to cdk-hnb659fds-assets-<account>-<region>, a bucket you own.")
    board.check("The endpoint policy lets instances read the Amazon Linux 2023 repository",
                policy_allows(policy, "s3:GetObject", repo, ctx_aws),
                hint=f"dnf downloads from arn:aws:s3:::{AL2023_REPO.format(region=region)}/*, a bucket AWS owns.")
    board.check("The endpoint policy lets containers pull ECR image layers (Lab 4)",
                policy_allows(policy, "s3:GetObject", layers, ctx_aws),
                hint=f"ECR stores layers in arn:aws:s3:::{ECR_LAYERS.format(region=region)}/*, a bucket AWS owns.")
    scouting = SCOUTING_BUCKET.format(account=account, region=region)
    names_scouting = scouting in json.dumps(policy) and not policy_allows(policy, "s3:GetObject", own, ctx_own)
    board.check("The endpoint is not left in the wrong-bucket break", not names_scouting,
                hint="Deploy Courtside-Network again without -c fault=endpoint-wrong-bucket.")
    if require_restricted:
        board.check("The endpoint policy is yours, not the default full-access policy", not is_full_access(policy),
                    hint="Edit infra/policies/lab02/s3-endpoint.policy.json, then deploy Courtside-Network.")
    elif is_full_access(policy):
        board.warn("The S3 endpoint still has the default full-access policy (Part 5 replaces it).")


# ---------------------------------------------------------------- checks


def check_hand(session, board: Checklist) -> None:
    ec2 = session.client("ec2")
    vpcs = ec2.describe_vpcs(Filters=[{"Name": "tag:Name", "Values": [HAND_NAME]}])["Vpcs"]
    if not board.check("A VPC tagged Name=courtside-hand exists", len(vpcs) == 1, f"{len(vpcs)} found",
                       hint="Part 1, step 1 creates it. More than one means step 1 ran twice: delete the extra "
                            "VPC (aws ec2 delete-vpc --vpc-id <id> --profile sandbox) and keep one."):
        return
    vpc = vpcs[0]
    tags = {t["Key"]: t["Value"] for t in vpc.get("Tags", [])}
    board.check("It carries project, lab and billing tags",
                tags.get("project") == "courtside" and tags.get("lab") == "lab02" and tags.get("billing") == "session",
                ", ".join(f"{k}={tags.get(k)}" for k in COST_TAGS))
    vid = vpc["VpcId"]
    subnets = ec2.describe_subnets(Filters=[{"Name": "vpc-id", "Values": [vid]}])["Subnets"]
    by_name = {next((t["Value"] for t in s.get("Tags", []) if t["Key"] == "Name"), ""): s for s in subnets}
    tables = ec2.describe_route_tables(Filters=[{"Name": "vpc-id", "Values": [vid]}])["RouteTables"]
    main = next((t for t in tables if any(a.get("Main") for a in t.get("Associations", []))), None)

    def table_for(subnet_id):
        for t in tables:
            if any(a.get("SubnetId") == subnet_id for a in t.get("Associations", [])):
                return t
        return main

    def has_default_to_igw(table):
        return any(r.get("DestinationCidrBlock") == "0.0.0.0/0" and str(r.get("GatewayId", "")).startswith("igw-")
                   for r in (table or {}).get("Routes", []))

    pub = by_name.get(f"{HAND_NAME}-public")
    priv = by_name.get(f"{HAND_NAME}-private")
    if board.check("Subnets courtside-hand-public and courtside-hand-private exist", bool(pub and priv),
                   ", ".join(sorted(n for n in by_name if n)) or "none"):
        board.check("The public subnet's route table sends 0.0.0.0/0 to the internet gateway",
                    has_default_to_igw(table_for(pub["SubnetId"])), hint="create-route, then associate-route-table.")
        board.check("The private subnet's route table has no way to the internet",
                    not has_default_to_igw(table_for(priv["SubnetId"])))
        board.check("The public subnet gives instances a public IPv4 address",
                    bool(pub.get("MapPublicIpOnLaunch")), hint="modify-subnet-attribute --map-public-ip-on-launch")
    igws = ec2.describe_internet_gateways(Filters=[{"Name": "attachment.vpc-id", "Values": [vid]}])["InternetGateways"]
    board.check("An internet gateway is attached to it", len(igws) == 1)


def hand_vpc_gone(session, board: Checklist) -> None:
    ec2 = session.client("ec2")
    vpcs = ec2.describe_vpcs(Filters=[{"Name": "tag:Name", "Values": [HAND_NAME]}])["Vpcs"]
    board.check("The hand-built VPC from Part 1 is deleted", not vpcs, ", ".join(v["VpcId"] for v in vpcs),
                hint="Part 1, step 6 deletes it in dependency order.")
    igws = ec2.describe_internet_gateways(
        Filters=[{"Name": "tag:Name", "Values": [f"{HAND_NAME}-igw"]}])["InternetGateways"]
    board.check("The hand-built internet gateway is deleted too", not igws, ", ".join(g["InternetGatewayId"] for g in igws),
                hint="aws ec2 delete-internet-gateway --internet-gateway-id <igw-id> --profile sandbox")


def no_interface_endpoints(session, board: Checklist, vpc_id: str) -> None:
    """Later labs bring their own Systems Manager endpoints with private DNS; a leftover set would collide."""
    eps = session.client("ec2").describe_vpc_endpoints(Filters=[
        {"Name": "vpc-id", "Values": [vpc_id]},
        {"Name": "vpc-endpoint-type", "Values": ["Interface"]},
        {"Name": "vpc-endpoint-state", "Values": ["pendingAcceptance", "pending", "available"]},
    ])["VpcEndpoints"]
    board.check("No interface endpoints left in the arena VPC (they bill by the hour, and later labs bring their own)",
                not eps, ", ".join(f'{e["VpcEndpointId"]} ({e["ServiceName"]})' for e in eps),
                hint=f"Destroy every session stack: python tools/courtside.py off")


def check_network(session, board: Checklist, quiet_nat: bool = False) -> Optional[dict]:
    out = outputs_if_deployed(session, NETWORK_STACK)
    if not board.check(f"{NETWORK_STACK} is deployed", out is not None,
                       hint=f"(cd infra && npx cdk deploy {NETWORK_STACK} --profile sandbox)"):
        return None
    params = labkit.platform_params(session, "network")
    missing = [k for k in NETWORK_KEYS if k not in params]
    board.check("All ten network/… platform parameters are published", not missing,
                f"missing: {', '.join(missing)}" if missing else "under the network/ prefix")
    if missing:
        return None
    board.check("network/vpc-id is the stack's VPC", params["network/vpc-id"] == out.get("VpcId"),
                f'{params["network/vpc-id"]} vs {out.get("VpcId")}')
    ec2 = session.client("ec2")
    region = getattr(session, "region_name", None) or labkit.HOME_REGION
    ids = [params[f"network/{k}"] for k in ("public-subnet-a", "public-subnet-b", "private-subnet-a", "private-subnet-b")]
    subnets = {s["SubnetId"]: s for s in ec2.describe_subnets(SubnetIds=ids)["Subnets"]}
    azs = [subnets[i]["AvailabilityZone"] for i in ids]
    board.check("Subnets a are in AZ a, subnets b in AZ b",
                azs == [f"{region}a", f"{region}b", f"{region}a", f"{region}b"], ", ".join(azs))
    rts = {k: params[f"network/{k}"] for k in ("public-route-table-a", "public-route-table-b",
                                                 "private-route-table-a", "private-route-table-b")}
    tables = {t["RouteTableId"]: t for t in ec2.describe_route_tables(RouteTableIds=list(rts.values()))["RouteTables"]}
    for name, rid in rts.items():
        routes = tables[rid].get("Routes", [])
        default = next((r for r in routes if r.get("DestinationCidrBlock") == "0.0.0.0/0"), None)
        endpoints = [r for r in routes if r.get("DestinationPrefixListId") and str(r.get("GatewayId", "")).startswith("vpce-")]
        board.check(f"{name}: S3 and DynamoDB gateway endpoint routes", len(endpoints) >= 2, f"{len(endpoints)} prefix-list routes")
        if name.startswith("public"):
            board.check(f"{name}: 0.0.0.0/0 goes to the internet gateway",
                        bool(default and str(default.get("GatewayId", "")).startswith("igw-")))
        elif default is None:
            board.passed(f"{name}: no default route (isolated)")
        elif default.get("NatGatewayId") and default.get("State") == "active":
            if quiet_nat:
                board.fail(f"{name}: still routes 0.0.0.0/0 to a NAT gateway",
                           default.get("NatGatewayId"), hint=f"Switch Session-Nat off: (cd infra && npx cdk destroy {NAT_STACK} --profile sandbox)")
            else:
                board.passed(f"{name}: 0.0.0.0/0 → {default['NatGatewayId']} (Session-Nat is on)")
        else:
            board.fail(f"{name}: a default route that should not be there",
                       json.dumps({k: v for k, v in default.items() if k != "Origin"}),
                       hint="A blackhole route usually means a NAT gateway was deleted outside CloudFormation.")
    nats = ec2.describe_nat_gateways(Filter=[{"Name": "vpc-id", "Values": [params["network/vpc-id"]]},
                                             {"Name": "state", "Values": ["pending", "available"]}])["NatGateways"]
    if quiet_nat:
        board.check("No NAT gateway in the arena VPC (the platform costs nothing while idle)", not nats,
                    ", ".join(n["NatGatewayId"] for n in nats))
    return {"outputs": out, "params": params}


def nacl_entry_matches(entry: dict, want: dict) -> bool:
    return all(str(entry.get(k)) == str(v) for k, v in want.items() if k != "PortRange") and \
        entry.get("PortRange") == want["PortRange"]


def return_rule(session, nacl_id: str) -> Optional[dict]:
    nacl = session.client("ec2").describe_network_acls(NetworkAclIds=[nacl_id])["NetworkAcls"][0]
    return next((e for e in nacl.get("Entries", [])
                 if e["RuleNumber"] == RETURN_RULE["RuleNumber"] and e["Egress"] is False), None)


def private_subnets_on_default_acl(session, board: Checklist, params: dict) -> None:
    ec2 = session.client("ec2")
    for k in ("private-subnet-a", "private-subnet-b", "public-subnet-a", "public-subnet-b"):
        sid = params[f"network/{k}"]
        acls = ec2.describe_network_acls(Filters=[{"Name": "association.subnet-id", "Values": [sid]}])["NetworkAcls"]
        default = bool(acls) and acls[0].get("IsDefault", False)
        board.check(f"{k} uses the VPC's default network ACL", default,
                    acls[0]["NetworkAclId"] if acls else "no association found",
                    hint=f"A custom ACL is left over. Destroy {PROBES_STACK}, or run: python tools/lab02.py restore stateless-return")


def check_probes(session, board: Checklist) -> None:
    out = outputs_if_deployed(session, PROBES_STACK)
    if not board.check(f"{PROBES_STACK} is deployed", out is not None):
        return
    ids = [out["PublicProbeId"], out["PrivateProbeId"]]
    online = labkit.wait_until(lambda: labkit.ssm_online(session, ids) == set(ids), timeout=240, interval=10,
                               message="both probes registering with Systems Manager")
    have = labkit.ssm_online(session, ids)
    board.check("Public probe is an online managed node", ids[0] in have)
    board.check("Private probe is an online managed node", ids[1] in have,
                hint="It talks to Systems Manager through the ssm, ssmmessages and ec2messages interface endpoints.")
    if not online:
        return
    nat = outputs_if_deployed(session, NAT_STACK)
    found = run_probes(session, ["internet"])
    if found is None:
        board.fail("The private probe answered")
        return
    ok, detail = found["internet"]
    if nat:
        board.check("The private probe reaches the internet through the NAT gateway",
                    ok and nat.get("NatPublicIp", "?") in detail, detail, hint=HINTS["internet"])
    else:
        board.check("Without Session-Nat the private probe has no way to the internet", not ok, detail)


def check_filters(session, board: Checklist) -> None:
    out = probes_or_die(session)
    rule = return_rule(session, out["ProbeNaclId"])
    board.check("The probe ACL lets return traffic in (inbound rule 120, TCP 1024-65535)",
                bool(rule) and nacl_entry_matches(rule, RETURN_RULE), json.dumps(rule) if rule else "rule 120 is missing",
                hint=HINTS["feed"])
    found = run_probes(session, ["feed"])
    if found is None:
        board.fail("The private probe answered")
        return
    ok, detail = found["feed"]
    board.check("The private probe fetches the score feed from the public probe", ok, detail, hint=HINTS["feed"])


def check_endpoint(session, board: Checklist, live: bool = True) -> None:
    net = outputs_if_deployed(session, NETWORK_STACK)
    if not board.check(f"{NETWORK_STACK} is deployed", net is not None):
        return
    account = labkit.whoami(session)["Account"]
    region = getattr(session, "region_name", None) or labkit.HOME_REGION
    judge_policy(board, endpoint_policy(session, net["S3EndpointId"]), account, region, require_restricted=live)
    if not live:
        return
    found = run_probes(session, ["s3", "packages"])
    if found is None:
        board.fail("The private probe answered")
        return
    for t, what in (("s3", "The private probe writes and reads its own bucket"),
                    ("packages", "The private probe refreshes its package metadata (dnf)")):
        ok, detail = found[t]
        board.check(what, ok, detail, hint=HINTS[t])
    if outputs_if_deployed(session, NAT_STACK):
        board.warn("Session-Nat is on. With it off, these results prove the gateway endpoint carries the traffic.")


def cost_tag_status(mgmt) -> dict:
    """``{tag_key: 'Active'|'Inactive'}`` for the cost tags that billing already knows about."""
    ce = mgmt.client("ce", region_name="us-east-1")
    resp = ce.list_cost_allocation_tags(TagKeys=list(COST_TAGS), Type="UserDefined")
    return {t["TagKey"]: t["Status"] for t in resp.get("CostAllocationTags", [])}


def check_tags(board: Checklist) -> None:
    mgmt = labkit.management_session()
    status = cost_tag_status(mgmt)
    for key in COST_TAGS:
        st = status.get(key)
        if st is None:
            board.warn(f"Tag key {key!r} is not listed by Billing yet. Keys appear up to 24 hours after a tagged "
                       "resource exists; run this again next sitting.")
        else:
            board.check(f"Cost allocation tag {key!r} is active", st == "Active", st,
                        hint="aws ce update-cost-allocation-tags-status (Part 0, step 2)")


def cmd_check(args) -> int:
    part = args.part
    if part == "tags":
        board = Checklist("Part 0 · cost allocation tags (management account)")
        check_tags(board)
        return board.finish()
    session = labkit.session_from_args(args)
    titles = {"hand": "Part 1 · the VPC you built by hand", "network": "Part 2 · Courtside-Network",
              "probes": "Part 3 · the probes and the way out", "filters": "Part 4 · security groups and the network ACL",
              "endpoint": "Part 5 · S3 through the gateway endpoint", "all": "Wrap-up · the arena network is clean"}
    board = Checklist(titles[part])
    if part == "hand":
        check_hand(session, board)
    elif part == "network":
        check_network(session, board)
    elif part == "probes":
        check_probes(session, board)
    elif part == "filters":
        check_filters(session, board)
    elif part == "endpoint":
        check_endpoint(session, board)
    else:
        found = check_network(session, board, quiet_nat=outputs_if_deployed(session, NAT_STACK) is None)
        if found:
            check_endpoint(session, board, live=False)
            if outputs_if_deployed(session, PROBES_STACK) is None:
                private_subnets_on_default_acl(session, board, found["params"])
                no_interface_endpoints(session, board, found["params"]["network/vpc-id"])
            else:
                board.warn(f"{PROBES_STACK} is still deployed; its custom ACL goes when you destroy it.")
        hand_vpc_gone(session, board)
    return board.finish()


# ---------------------------------------------------------------- break and restore


def cmd_break(args) -> int:
    session = labkit.session_from_args(args)
    out = probes_or_die(session)
    nacl = out["ProbeNaclId"]
    if return_rule(session, nacl) is None:
        print(yellow("Already broken:") + f" {nacl} has no inbound rule {RETURN_RULE['RuleNumber']}.")
        return 0
    session.client("ec2").delete_network_acl_entry(NetworkAclId=nacl, RuleNumber=RETURN_RULE["RuleNumber"], Egress=False)
    print(red("Broken.") + " A change went into the private subnet's network ACL. Nothing else changed.")
    print("Try the score feed again: python tools/lab02.py probe feed")
    return 0


def cmd_restore(args) -> int:
    session = labkit.session_from_args(args)
    out = probes_or_die(session)
    nacl = out["ProbeNaclId"]
    ec2 = session.client("ec2")
    rule = return_rule(session, nacl)
    want = dict(NetworkAclId=nacl, RuleNumber=RETURN_RULE["RuleNumber"], Egress=False, Protocol="6",
                RuleAction="allow", CidrBlock=RETURN_RULE["CidrBlock"], PortRange=RETURN_RULE["PortRange"])
    if rule is None:
        ec2.create_network_acl_entry(**want)
    elif not nacl_entry_matches(rule, RETURN_RULE):
        ec2.replace_network_acl_entry(**want)
    else:
        print(green("Nothing to restore:") + " the inbound return rule is already as the stack defines it.")
        return 0
    print(green("Restored") + f" inbound rule {RETURN_RULE['RuleNumber']} on {nacl} (TCP 1024-65535 from 0.0.0.0/0).")
    return 0


# ---------------------------------------------------------------- catchup


def cmd_catchup(args) -> int:
    """Lab 2's only by-hand step a later lab relies on: the cost allocation tags (Lab 12 reads them).

    Everything else Lab 2 leaves behind is Courtside-Network, which ``courtside.py catchup``
    deploys with the worked-answer endpoint policy. Never fails the catch-up: tag keys may not be
    visible to Billing yet, and the management profile may be signed out.
    """
    print(bold("Lab 2 catch-up: activate the project, lab and billing cost allocation tags"))
    try:
        mgmt = labkit.management_session()
        status = cost_tag_status(mgmt)
        todo = [k for k in COST_TAGS if status.get(k) == "Inactive"]
        if todo:
            ce = mgmt.client("ce", region_name="us-east-1")
            ce.update_cost_allocation_tags_status(
                CostAllocationTagsStatus=[{"TagKey": k, "Status": "Active"} for k in todo])
            print(green("Activated: ") + ", ".join(todo))
        for k in COST_TAGS:
            if k not in status:
                print(yellow("Not listed yet: ") + f"{k} (Billing lists a key up to 24 hours after a tagged resource exists; "
                      "run python tools/lab02.py catchup again later)")
            elif k not in todo:
                print(dim(f"  {k}: already {status[k]}"))
    except SystemExit:
        print(yellow("Skipped:") + " the management profile is not usable right now. Run python tools/lab02.py catchup later.")
    except Exception as err:  # noqa: BLE001 - the catch-up must not stop on a billing hiccup
        print(yellow("Skipped:") + f" {labkit.error_code(err)}. Run python tools/lab02.py catchup later.")
    print(dim("Nothing else to do: Courtside-Network carries everything else Lab 2 leaves behind."))
    return 0


# ---------------------------------------------------------------- command line


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab02.py", description="Lab 2 · the arena network.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for this lab's ids"))
    p.set_defaults(run=cmd_env)
    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["hand", "network", "probes", "filters", "endpoint", "tags", "all"])
    p.set_defaults(run=cmd_check)
    p = labkit.add_common_args(sub.add_parser("probe", help="run a test on the private probe through SSM Run Command"))
    p.add_argument("test", choices=["internet", "feed", "s3", "packages", "all"])
    p.set_defaults(run=cmd_probe)
    p = labkit.add_common_args(sub.add_parser("break", help="inject a fault through the API"))
    p.add_argument("name", choices=["stateless-return"])
    p.set_defaults(run=cmd_break)
    p = labkit.add_common_args(sub.add_parser("restore", help="undo a fault injected with break"))
    p.add_argument("name", choices=["stateless-return"])
    p.set_defaults(run=cmd_restore)
    p = labkit.add_common_args(sub.add_parser("catchup", help="activate the cost allocation tags (best effort)"))
    p.set_defaults(run=cmd_catchup)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
