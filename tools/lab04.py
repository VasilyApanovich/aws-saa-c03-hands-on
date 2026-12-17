#!/usr/bin/env python3
"""lab04: one stats API, three ways to run it (Lambda, Fargate, and Lab 3's EC2 fleet).

    python tools/lab04.py env                       export lines for the page's shell variables
    python tools/lab04.py check stats|image|fargate|concurrency|all
    python tools/lab04.py build [--wait]            start the image build (same as the CLI step)
    python tools/lab04.py load --target lambda|fargate|url [--url BASE]
    python tools/lab04.py break pull-permission|throttle
    python tools/lab04.py restore pull-permission|throttle|all
    python tools/lab04.py catchup                   worked-answer by-hand steps (idempotent)

``load`` runs the same two phases against any target: a quiet baseline, then a
spike, both at ``GET <base>/stats/<team>?work_ms=N``, and prints one row for the
comparison table. Lambda is reached through the shared API (``<api/url>/api``),
Fargate through its ALB (``<AlbUrl>/api``). The spike rate is kept under the shared
API's own stage throttle, so a 429 from API Gateway is never mistaken for a
Lambda limit.

Faults: ``break throttle`` reserves concurrency 2 on ``courtside-stats`` when the
account can (unreserved concurrency must stay at 100 or more); with a low account
limit it changes nothing, because the account limit itself is then the ceiling the
spike hits. ``break pull-permission`` detaches the AWS managed execution policy
from the Fargate execution role and stops the running tasks, so ECS has to start
new ones and cannot pull the image. ``restore`` undoes each exactly.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import labkit  # noqa: E402
from labkit import Checklist, ClientError, bold, dim, error_code, green, red, yellow  # noqa: E402

STATS_STACK = "Courtside-Stats"
IMAGE_STACK = "Courtside-Image"
FARGATE_STACK = "Session-Fargate"
FUNCTION = "courtside-stats"
ALIAS = "live"
REPO = "courtside-stats"
PROJECT = "courtside-stats-image"
CLUSTER = "courtside-fargate"
SERVICE = "courtside-stats"
EXECUTION_ROLE = "courtside-lab04-execution"
EXECUTION_POLICY_ARN = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
BREAK_RESERVATION = 2
IAM_PROPAGATION_S = 20
UNRESERVED_MINIMUM = 100
TEAMS = ("falcons", "comets", "tide", "pioneers")


# ---------------------------------------------------------------- helpers

def http_json(url: str, timeout: float = 10.0) -> tuple:
    """GET ``url``; return ``(status, parsed JSON or None)``. Status 0 when nothing answered."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}),
                                    timeout=timeout) as r:
            body = r.read()
            status = r.status
    except urllib.error.HTTPError as err:
        body, status = err.read(), err.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None
    try:
        return status, json.loads(body.decode() or "null")
    except ValueError:
        return status, None


def optional_outputs(session, stack: str) -> Optional[dict]:
    """Outputs of ``stack``, or None when it is not deployed (no stop, unlike ``labkit.stack_outputs``)."""
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=stack)["Stacks"]
    except ClientError as err:
        if error_code(err) == "ValidationError":
            return None
        raise
    if stacks[0]["StackStatus"] not in ("CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_ROLLBACK_COMPLETE"):
        return None
    return {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}


def lambda_base(session) -> str:
    return labkit.api_url(session) + "/api"


def fargate_base(session) -> str:
    outputs = optional_outputs(session, FARGATE_STACK)
    if not outputs or "AlbUrl" not in outputs:
        labkit.die(f"{FARGATE_STACK} is not deployed. Part 3 deploys it: "
                   f"(cd infra && npx cdk deploy {FARGATE_STACK} --profile sandbox)")
    return outputs["AlbUrl"].rstrip("/") + "/api"


def account_concurrency(session) -> tuple:
    """``(account limit, unreserved)`` from lambda:GetAccountSettings."""
    limit = session.client("lambda").get_account_settings()["AccountLimit"]
    return int(limit["ConcurrentExecutions"]), int(limit["UnreservedConcurrentExecutions"])


def can_reserve(unreserved: int, amount: int = BREAK_RESERVATION) -> bool:
    """AWS keeps at least 100 unreserved concurrency in the account; a reservation may not cut into it."""
    return unreserved - amount >= UNRESERVED_MINIMUM


def reserved_concurrency(session) -> Optional[int]:
    got = session.client("lambda").get_function_concurrency(FunctionName=FUNCTION)
    return got.get("ReservedConcurrentExecutions")


def provisioned_configs(session) -> list:
    got = session.client("lambda").list_provisioned_concurrency_configs(FunctionName=FUNCTION)
    return got.get("ProvisionedConcurrencyConfigs", [])


def stage_throttle(session) -> Optional[float]:
    """The lowest rate limit (requests per second) the shared API's $default stage applies to the stats routes."""
    api_id = labkit.platform_param(session, "api/id")
    try:
        stage = session.client("apigatewayv2").get_stage(ApiId=api_id, StageName="$default")
    except ClientError:
        return None
    limits = []
    default = stage.get("DefaultRouteSettings", {}) or {}
    if default.get("ThrottlingRateLimit"):
        limits.append(float(default["ThrottlingRateLimit"]))
    for key, settings in (stage.get("RouteSettings") or {}).items():
        if key.startswith("GET /api/stats") and settings.get("ThrottlingRateLimit"):
            limits.append(float(settings["ThrottlingRateLimit"]))
    return min(limits) if limits else None


def safe_spike(requested: float, limit: Optional[float]) -> float:
    """Keep the spike at or under 80% of the API's rate limit (if there is one)."""
    if limit is None or limit <= 0:
        return requested
    return min(requested, max(1.0, round(limit * 0.8, 1)))


def image_tags(session) -> list:
    """Tags of the images in the repository (empty when none)."""
    ecr = session.client("ecr")
    tags = []
    try:
        for page in ecr.get_paginator("describe_images").paginate(repositoryName=REPO):
            for d in page.get("imageDetails", []):
                tags += d.get("imageTags", [])
    except ClientError as err:
        if error_code(err) == "RepositoryNotFoundException":
            return []
        raise
    return tags


def service_counts(session) -> Optional[dict]:
    services = session.client("ecs").describe_services(cluster=CLUSTER, services=[SERVICE]).get("services", [])
    if not services or services[0].get("status") != "ACTIVE":
        return None
    s = services[0]
    return {"desired": s["desiredCount"], "running": s["runningCount"], "pending": s["pendingCount"]}


def execution_policy_attached(session) -> bool:
    attached = session.client("iam").list_attached_role_policies(RoleName=EXECUTION_ROLE)["AttachedPolicies"]
    return any(p["PolicyArn"] == EXECUTION_POLICY_ARN for p in attached)


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    env = {
        "API_URL": labkit.api_url(session),
        "STATS_FN": FUNCTION,
        "REPO_NAME": labkit.platform_param(session, "image/repo-name", default=None),
        "REPO_URI": labkit.platform_param(session, "image/repo-uri", default=None),
        "BUILD_PROJECT": PROJECT,
        "CLUSTER": CLUSTER,
        "SERVICE": SERVICE,
        "EXEC_ROLE": EXECUTION_ROLE,
    }
    fargate = optional_outputs(session, FARGATE_STACK)
    if fargate:
        env["ALB_URL"] = fargate.get("AlbUrl")
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- checks

def check_stats(session, board: Checklist) -> None:
    base = lambda_base(session)
    status, body = http_json(base + "/stats")
    board.check("GET /api/stats answers with standings", status == 200 and isinstance(body, dict) and "standings" in body,
                f"HTTP {status}", hint=f"Deploy {STATS_STACK}; a 404 means the routes are not attached yet.")
    status, body = http_json(base + "/stats/tide")
    board.check("GET /api/stats/tide answers with the Tide's season", status == 200 and (body or {}).get("team") == "tide",
                f"HTTP {status}")
    status, body = http_json(base + "/stats/nobody")
    board.check("An unknown team is a 404 from the service, not from API Gateway",
                status == 404 and isinstance(body, dict) and "teams" in body, f"HTTP {status}")
    status, body = http_json(base + "/whoami")
    version = (body or {}).get("function_version")
    board.check("GET /api/whoami is answered by a published version through the alias",
                status == 200 and (body or {}).get("compute") == "lambda" and version not in (None, "$LATEST"),
                f"HTTP {status}, version {version}",
                hint="The routes must point at the live alias, which points at a numbered version.")
    alias = session.client("lambda").get_alias(FunctionName=FUNCTION, Name=ALIAS)
    board.check("Alias live points at a numbered version", alias["FunctionVersion"] != "$LATEST",
                f"live -> {alias['FunctionVersion']}")


def check_image(session, board: Checklist) -> None:
    ecr = session.client("ecr")
    repo = ecr.describe_repositories(repositoryNames=[REPO])["repositories"][0]
    board.check("Repository scans on push", repo.get("imageScanningConfiguration", {}).get("scanOnPush") is True)
    try:
        ecr.get_lifecycle_policy(repositoryName=REPO)
        board.passed("Repository has a lifecycle policy")
    except ClientError as err:
        board.fail("Repository has a lifecycle policy", error_code(err))
    tags = image_tags(session)
    board.check("An image tagged latest is in the repository", "latest" in tags,
                f"tags: {', '.join(sorted(tags)) or 'none'}",
                hint=f"Start the build: aws codebuild start-build --project-name {PROJECT} --profile sandbox")
    if "latest" in tags:
        detail = ecr.describe_images(repositoryName=REPO, imageIds=[{"imageTag": "latest"}])["imageDetails"][0]
        arch = detail.get("imageManifestMediaType", "")
        board.note(f"pushed {detail.get('imagePushedAt')}, {detail.get('imageSizeInBytes', 0) // 1_000_000} MB, {arch}")
        scan = (detail.get("imageScanStatus") or {}).get("status")
        board.note(f"scan status: {scan}")


def check_fargate(session, board: Checklist) -> None:
    counts = service_counts(session)
    if counts is None:
        board.fail(f"Service {SERVICE} exists in {CLUSTER}", "not found",
                   hint=f"(cd infra && npx cdk deploy {FARGATE_STACK} --profile sandbox)")
        return
    board.check("Every desired task is running", counts["running"] >= counts["desired"] > 0,
                f"running {counts['running']} of {counts['desired']}, pending {counts['pending']}",
                hint="Read the stopped tasks' reason and the service events (Part 5 shows how).")
    board.check("The execution role can pull from ECR", execution_policy_attached(session),
                hint=f"Which managed policy does {EXECUTION_ROLE} need?")
    status, body = http_json(fargate_base(session) + "/whoami")
    board.check("The ALB answers /api/whoami from a Fargate task",
                status == 200 and (body or {}).get("compute") == "fargate",
                f"HTTP {status}, task {(body or {}).get('task_arn', '-')}")


def check_concurrency(session, board: Checklist) -> None:
    reserved = reserved_concurrency(session)
    board.check(f"{FUNCTION} has no reserved concurrency left over", reserved is None,
                "none" if reserved is None else f"reserved {reserved}",
                hint="python tools/lab04.py restore throttle")
    configs = provisioned_configs(session)
    board.check(f"{FUNCTION} has no provisioned concurrency left over (it bills while configured)", not configs,
                "none" if not configs else ", ".join(f"{c.get('FunctionArn', '').rsplit(':', 1)[-1]}: "
                                                     f"{c.get('RequestedProvisionedConcurrentExecutions')}" for c in configs),
                hint="aws lambda delete-provisioned-concurrency-config --function-name courtside-stats --qualifier live --profile sandbox")
    base = lambda_base(session)
    statuses = [http_json(f"{base}/stats/{TEAMS[i % 4]}")[0] for i in range(8)]
    board.check("Eight requests in a row all answer 200", all(s == 200 for s in statuses),
                ", ".join(str(s) for s in statuses))


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    parts = {
        "stats": ("Part 1 · the stats service on Lambda", [check_stats]),
        "image": ("Part 2 · the image in ECR", [check_image]),
        "fargate": ("Part 3 · the Fargate service", [check_fargate]),
        "concurrency": ("Part 5 · Lambda concurrency is back to normal", [check_concurrency]),
        "all": ("Lab 4 · the platform's stats service is healthy", [check_stats, check_image, check_concurrency]),
    }
    title, checks = parts[args.part]
    board = Checklist(title)
    for fn in checks:
        fn(session, board)
    return board.finish()


# ---------------------------------------------------------------- build

def start_build(session) -> str:
    build = session.client("codebuild").start_build(projectName=PROJECT)["build"]
    return build["id"]


def wait_build(session, build_id: str, timeout: float = 900) -> str:
    codebuild = session.client("codebuild")

    def done():
        b = codebuild.batch_get_builds(ids=[build_id])["builds"][0]
        return b["buildStatus"] if b["buildStatus"] != "IN_PROGRESS" else None

    return labkit.wait_until(done, timeout=timeout, interval=15, message=f"build {build_id}") or "TIMED_OUT"


def cmd_build(args) -> int:
    session = labkit.session_from_args(args)
    build_id = start_build(session)
    print(f"Started {build_id}")
    if not args.wait:
        return 0
    status = wait_build(session, build_id)
    print((green if status == "SUCCEEDED" else red)(f"Build {status}"))
    return 0 if status == "SUCCEEDED" else 1


# ---------------------------------------------------------------- load

def cmd_load(args) -> int:
    session = labkit.session_from_args(args)
    if args.target == "lambda":
        base = lambda_base(session)
    elif args.target == "fargate":
        base = fargate_base(session)
    else:
        if not args.url:
            labkit.die("--target url needs --url BASE, the part of the address before /stats (for example http://<alb-dns>).")
        base = args.url.rstrip("/")
    url = f"{base}/stats/{args.team}?work_ms={args.work_ms}"
    spike = args.spike_rps
    if args.target == "lambda":
        limit = stage_throttle(session)
        spike = safe_spike(args.spike_rps, limit)
        if spike < args.spike_rps:
            print(yellow("NOTE") + f"  the shared API's stage throttle is {limit:g} req/s; spike lowered to {spike:g} req/s "
                  "so API Gateway does not answer 429 before Lambda is even called.")
    print(bold(f"Load test: {args.target}") + dim(f"  {url}"))
    started = time.time()
    baseline = None
    if not args.skip_baseline:
        print(bold(f"\nPhase 1 · quiet baseline: {args.baseline_rps:g} req/s for {args.baseline_s:g} s"))
        baseline = labkit.run_load(url, rps=args.baseline_rps, duration=args.baseline_s, concurrency=4, timeout=args.timeout)
    print(bold(f"\nPhase 2 · spike: {spike:g} req/s for {args.spike_s:g} s"))
    burst = labkit.run_load(url, rps=spike, duration=args.spike_s, concurrency=args.concurrency, timeout=args.timeout)

    def ms(v):
        return "-" if v is None else f"{v:.0f} ms"

    print()
    print(bold("For your comparison table"))
    if baseline is not None:
        print(f"  baseline  p50 {ms(baseline.p50):>8}   p99 {ms(baseline.p99):>8}   errors {baseline.errors}")
    print(f"  spike     p50 {ms(burst.p50):>8}   p99 {ms(burst.p99):>8}   errors {burst.errors} of {burst.total}")
    codes = ", ".join(f"{k}: {v}" for k, v in sorted(burst.status_counts.items(), key=lambda kv: str(kv[0])))
    print(dim(f"  spike answers: {codes}"))
    window = f"{time.strftime('%H:%M', time.localtime(started))}-{time.strftime('%H:%M', time.localtime())}"
    if args.target == "lambda":
        print(dim(f"  what scaled: Lambda execution environments. Read ConcurrentExecutions, Throttles and the "
                  f"Init Duration lines for {window}."))
    elif args.target == "fargate":
        counts = service_counts(session)
        if counts:
            print(dim(f"  tasks now: running {counts['running']}, desired {counts['desired']}. Run "
                      "`python tools/lab04.py check fargate` again in 3-5 minutes and compare."))
    return 0


# ---------------------------------------------------------------- break and restore

def break_throttle(session) -> int:
    limit, unreserved = account_concurrency(session)
    print(f"Account concurrency limit {limit}, unreserved {unreserved}.")
    if can_reserve(unreserved):
        session.client("lambda").put_function_concurrency(FunctionName=FUNCTION,
                                                          ReservedConcurrentExecutions=BREAK_RESERVATION)
        print(red("Broken: ") + f"someone capped {FUNCTION}. The live site still works at low traffic.")
        return 0
    print(yellow("Low-limit account: ") + f"AWS keeps {UNRESERVED_MINIMUM} concurrency unreserved, so with a limit of "
          f"{limit} it refuses any reservation. Nothing was changed. The account limit itself is the ceiling here, "
          "and the spike will run into it.")
    return 0


def restore_throttle(session) -> int:
    """Remove any reserved and provisioned concurrency. Calls delete only when something is set,
    so it is safe to run on a function that was never changed (catchup, wrap-up)."""
    lam = session.client("lambda")
    if reserved_concurrency(session) is not None:
        lam.delete_function_concurrency(FunctionName=FUNCTION)
    for c in provisioned_configs(session):
        qualifier = c.get("FunctionArn", "").rsplit(":", 1)[-1]
        lam.delete_provisioned_concurrency_config(FunctionName=FUNCTION, Qualifier=qualifier)
        print(f"Removed provisioned concurrency on {qualifier}.")
    print(green("Restored: ") + f"{FUNCTION} has no reserved concurrency.")
    return 0


def break_pull(session) -> int:
    if service_counts(session) is None:
        labkit.die(f"{FARGATE_STACK} is not deployed; there is nothing to break.")
    session.client("iam").detach_role_policy(RoleName=EXECUTION_ROLE, PolicyArn=EXECUTION_POLICY_ARN)
    # IAM is eventually consistent: if the replacement tasks started at once, the first of
    # them could still pull with the old permissions and the break would not take.
    print(f"Policy detached. Waiting {IAM_PROPAGATION_S} s for IAM to propagate before replacing the tasks.")
    time.sleep(IAM_PROPAGATION_S)
    ecs = session.client("ecs")
    tasks = ecs.list_tasks(cluster=CLUSTER, serviceName=SERVICE, desiredStatus="RUNNING").get("taskArns", [])
    for arn in tasks:
        ecs.stop_task(cluster=CLUSTER, task=arn, reason="lab04 break: tasks replaced")
    print(red("Broken: ") + f"a change went out and {len(tasks)} task(s) were replaced. Watch what ECS does next.")
    return 0


def restore_pull(session) -> int:
    session.client("iam").attach_role_policy(RoleName=EXECUTION_ROLE, PolicyArn=EXECUTION_POLICY_ARN)
    if service_counts(session) is None:
        print(green("Restored: ") + "policy attached (the service is not deployed).")
        return 0
    print("Policy attached. Waiting 15 s for IAM to propagate, then starting a fresh deployment.")
    time.sleep(15)
    session.client("ecs").update_service(cluster=CLUSTER, service=SERVICE, forceNewDeployment=True)

    def steady():
        c = service_counts(session)
        return c and c["running"] >= c["desired"] > 0 and c["pending"] == 0

    if labkit.wait_until(steady, timeout=420, interval=10, message="tasks running again"):
        print(green("Restored: ") + "every desired task is running.")
        return 0
    print(red("Not yet: ") + "tasks are still starting. Run python tools/lab04.py check fargate in a minute.")
    return 1


BREAKS = {"throttle": break_throttle, "pull-permission": break_pull}
RESTORES = {"throttle": restore_throttle, "pull-permission": restore_pull}


def cmd_break(args) -> int:
    return BREAKS[args.name](labkit.session_from_args(args))


def cmd_restore(args) -> int:
    session = labkit.session_from_args(args)
    if args.name == "all":
        status = restore_throttle(session)
        if optional_outputs(session, FARGATE_STACK):
            status |= restore_pull(session)
        return status
    return RESTORES[args.name](session)


# ---------------------------------------------------------------- catchup

def cmd_catchup(args) -> int:
    """Worked-answer by-hand steps: no concurrency settings left behind, and an image in ECR."""
    session = labkit.session_from_args(args)
    print(bold("Lab 4 catch-up"))
    restore_throttle(session)
    if "latest" in image_tags(session):
        print(green("Image courtside-stats:latest is already in ECR."))
        return 0
    print("No image yet: building one (about 3-5 minutes).")
    status = wait_build(session, start_build(session))
    print((green if status == "SUCCEEDED" else red)(f"Build {status}"))
    return 0 if status == "SUCCEEDED" else 1


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab04.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["stats", "image", "fargate", "concurrency", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("build", help="start the CodeBuild image build"))
    p.add_argument("--wait", action="store_true", help="wait for it to finish (up to 15 minutes)")
    p.set_defaults(run=cmd_build)

    p = labkit.add_common_args(sub.add_parser("load", help="baseline then spike against one target"))
    p.add_argument("--target", required=True, choices=["lambda", "fargate", "url"])
    p.add_argument("--url", help="with --target url: the address before /stats, e.g. http://<alb-dns>")
    p.add_argument("--team", default="tide", choices=TEAMS)
    p.add_argument("--work-ms", type=int, default=50, help="CPU work per request in ms (default 50)")
    p.add_argument("--baseline-rps", type=float, default=2)
    p.add_argument("--baseline-s", type=float, default=20)
    p.add_argument("--spike-rps", type=float, default=20)
    p.add_argument("--spike-s", type=float, default=60)
    p.add_argument("--concurrency", type=int, default=48, help="worker threads during the spike (max 64)")
    p.add_argument("--timeout", type=float, default=10, help="per-request timeout in seconds")
    p.add_argument("--skip-baseline", action="store_true", help="spike only")
    p.set_defaults(run=cmd_load)

    p = labkit.add_common_args(sub.add_parser("break", help="inject a fault through the API"))
    p.add_argument("name", choices=sorted(BREAKS))
    p.set_defaults(run=cmd_break)

    p = labkit.add_common_args(sub.add_parser("restore", help="undo a fault exactly"))
    p.add_argument("name", choices=sorted(RESTORES) + ["all"])
    p.set_defaults(run=cmd_restore)

    p = labkit.add_common_args(sub.add_parser("catchup", help="worked-answer by-hand steps (idempotent)"))
    p.set_defaults(run=cmd_catchup)
    return parser


if __name__ == "__main__":
    labkit.run_cli(build_parser())
