#!/usr/bin/env python3
"""courtside: the course-wide tool. Use it at the start and end of every sitting.

    python tools/courtside.py doctor             is the toolchain ready? (offline; --online checks sign-in)
    python tools/courtside.py init               record which account is which in infra/lab.config.json
    python tools/courtside.py whoami             who the sandbox and management profiles are right now
    python tools/courtside.py ready 05           is every platform stack lab 05 needs deployed and healthy?
    python tools/courtside.py catchup 05         deploy the worked answers of labs 00-04 (--dry-run first)
    python tools/courtside.py solutions [NN on|off]  which labs run on their worked answers; switch one
    python tools/courtside.py open [--api]       print the site's address (or the API's)
    python tools/courtside.py cloudfront         may this account create CloudFront distributions? (Lab 0)
    python tools/courtside.py off                destroy every session stack: the end of every sitting
                                                 (first runs each deployed lab's ``labNN.py predestroy``, if it has one)
    python tools/courtside.py status             what is deployed and what bills by the hour
    python tools/courtside.py teardown           delete the whole platform (asks first)

Platform stacks (``Courtside-*``) stay deployed for good; session stacks
(``Session-*``) bill by the hour and are switched off with ``off``. ``status``
exits 0 exactly when no session stack is deployed and nothing that bills by the
hour exists; platform stacks and monthly-fee items never fail it.

The lab list comes from ``(cd infra && npx tsx scripts/manifest.ts)``.
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import labkit
from labkit import (CONFIG_PATH, HOME_REGION, MGMT_PROFILE, REGIONS, REPO, SANDBOX_PROFILE, SECOND_REGION, bold,
                    die, dim, green, red, yellow)

# ---------------------------------------------------------------- doctor


@dataclass
class Finding:
    """One doctor line: ``ok`` True/False, or None for an optional item that is missing."""

    name: str
    ok: Optional[bool]
    detail: str = ""
    fix: str = ""


def _run(cmd: list, cwd: Optional[Path] = None, timeout: int = 60) -> tuple:
    """Run a command and return (exit code, combined output). Exit code 127 when it is not installed."""
    if shutil.which(cmd[0]) is None:
        return 127, f"{cmd[0]}: not found"
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              env=dict(os.environ, npm_config_yes="false", CDK_DISABLE_VERSION_CHECK="1"))
    except subprocess.TimeoutExpired:
        return 124, f"{' '.join(cmd)} took longer than {timeout} s"
    return done.returncode, (done.stdout + done.stderr).strip()


def _version(text: str) -> Optional[tuple]:
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(x or 0) for x in m.groups()) if m else None


def aws_config_path() -> Path:
    return Path(os.environ.get("AWS_CONFIG_FILE") or Path.home() / ".aws" / "config")


def read_profiles(path: Optional[Path] = None) -> dict:
    """Profiles in ``~/.aws/config`` as ``{name: {key: value}}`` (``[default]`` and ``[profile x]``)."""
    parser = configparser.RawConfigParser()
    try:
        parser.read(path or aws_config_path())
    except configparser.Error:
        return {}
    profiles = {}
    for section in parser.sections():
        if section == "default":
            profiles["default"] = dict(parser.items(section))
        elif section.startswith("profile "):
            profiles[section[len("profile "):].strip()] = dict(parser.items(section))
    return profiles


def check_profile(name: str, profiles: dict, role: str) -> Finding:
    if name not in profiles:
        fix = ("Lab 0, Part 1: add a [profile sandbox] section to ~/.aws/config."
               if role == "sandbox" else "Run: aws login --profile default")
        return Finding(f"AWS CLI profile \"{name}\" ({role})", False, "not in ~/.aws/config", fix)
    p = profiles[name]
    if not (p.get("login_session") or p.get("sso_session") or p.get("sso_start_url")
            or (p.get("role_arn") and p.get("source_profile")) or p.get("credential_process")):
        return Finding(f"AWS CLI profile \"{name}\" ({role})", False,
                       "has no sign-in settings (login_session, sso_session, or role_arn + source_profile)",
                       "Use a browser sign-in, not long-lived access keys: aws login --profile " + name)
    detail = ", ".join(f"{k} {p[k]}" for k in ("sso_account_id", "sso_role_name", "region") if p.get(k))
    if not p.get("region"):
        return Finding(f"AWS CLI profile \"{name}\" ({role})", False, detail or "no region",
                       f"aws configure set region {HOME_REGION} --profile {name}")
    return Finding(f"AWS CLI profile \"{name}\" ({role})", True, detail)


def doctor_findings(run: Callable = _run, profiles: Optional[dict] = None) -> list:
    """Every offline doctor check, in the order they print."""
    out = []
    v = sys.version_info
    out.append(Finding("Python 3.10 or later", v >= (3, 10), f"{v.major}.{v.minor}.{v.micro} at {sys.executable}",
                       "Install Python 3 with Homebrew (brew install python), then recreate .venv."))
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    out.append(Finding("Running inside the project venv", in_venv, sys.prefix if in_venv else "system Python",
                       "source .venv/bin/activate"))
    try:
        import boto3  # noqa: PLC0415
        out.append(Finding("boto3", True, boto3.__version__))
    except ImportError:
        out.append(Finding("boto3", False, "not installed", "pip install -r tools/requirements.txt"))

    code, text = run(["node", "--version"])
    ver = _version(text) if code == 0 else None
    out.append(Finding("Node.js 20 or later", bool(ver and ver[0] >= 20), text if code == 0 else "not found",
                       "brew install node"))

    infra = REPO / "infra"
    if not (infra / "node_modules").is_dir():
        out.append(Finding("AWS CDK CLI (infra/node_modules)", False, "infra/node_modules is missing",
                           "(cd infra && npm install)"))
    else:
        code, text = run(["npx", "--no-install", "cdk", "--version"], cwd=infra, timeout=90)
        out.append(Finding("AWS CDK CLI (npx cdk inside infra/)", code == 0, text.splitlines()[-1] if text else "",
                           "(cd infra && npm install)"))

    code, text = run(["aws", "--version"])
    is_v2 = code == 0 and text.startswith("aws-cli/2")
    out.append(Finding("AWS CLI v2", is_v2, text.split(" ")[0] if code == 0 else "not found",
                       "brew install awscli" if code != 0 else "Version 1 is installed; install v2: brew install awscli"))

    profiles = read_profiles() if profiles is None else profiles
    out.append(check_profile(SANDBOX_PROFILE, profiles, "sandbox"))
    out.append(check_profile(MGMT_PROFILE, profiles, "management"))

    code, text = run(["session-manager-plugin", "--version"])
    out.append(Finding("Session Manager plugin (optional, Lab 2)", True if code == 0 else None,
                       text if code == 0 else "not installed; lab tools fall back to SSM Run Command",
                       "brew install --cask session-manager-plugin"))

    cfg = labkit.load_config(required=False)
    out.append(Finding("infra/lab.config.json", True if cfg else None,
                       f'sandbox {cfg.get("sandboxAccountId")}, management {cfg.get("managementAccountId")}' if cfg
                       else "not written yet", "python tools/courtside.py init (Lab 0, Part 1)"))
    return out


def online_findings(profiles=(SANDBOX_PROFILE, MGMT_PROFILE)) -> list:
    cfg = labkit.load_config(required=False)
    expected = {SANDBOX_PROFILE: cfg.get("sandboxAccountId"), MGMT_PROFILE: cfg.get("managementAccountId")}
    out = []
    for name in profiles:
        title = f'Signed in as profile "{name}"'
        try:
            ident = labkit.boto3.Session(profile_name=name).client("sts").get_caller_identity()
        except Exception as err:  # noqa: BLE001
            if labkit.is_sign_in_error(err):
                out.append(Finding(title, False, "sign-in expired or missing", f"aws login --profile {name}"))
            else:
                out.append(Finding(title, False, f"{type(err).__name__}: {err}", "Check the profile in ~/.aws/config"))
            continue
        account = ident["Account"]
        want = expected.get(name)
        if want and want != account:
            out.append(Finding(title, False, f"account {account}, but the config says {want}",
                               "Fix the profile, or re-run python tools/courtside.py init"))
        else:
            out.append(Finding(title, True, f'account {account}, {ident["Arn"].split(":", 5)[-1]}'))
    return out


def cmd_doctor(args) -> int:
    print(bold("Checking your toolchain") + dim("  (offline; add --online to check sign-in)"))
    findings = doctor_findings()
    if args.online:
        findings += online_findings()
    failures = 0
    for f in findings:
        mark = green("ok  ") if f.ok else (yellow("opt ") if f.ok is None else red("FAIL"))
        print(f"  {mark}  {f.name}  {dim(f.detail)}")
        if not f.ok and f.fix:
            print(f"        {dim('fix: ' + f.fix)}")
        failures += f.ok is False
    print()
    if failures:
        print(red(f"{failures} problem(s).") + " Fix them from the top; later checks often depend on earlier ones.")
        return 1
    print(green("Ready."))
    return 0


# ---------------------------------------------------------------- init (shared with referee.py)

def build_config(mgmt_session, sandbox_session, mgmt_profile: str, sandbox_profile: str, previous: dict) -> dict:
    """Work out the config from two signed-in sessions. Stops if the profiles point at the wrong accounts."""
    mgmt_account = labkit.whoami(mgmt_session)["Account"]
    try:
        org = mgmt_session.client("organizations").describe_organization()["Organization"]
    except labkit.ClientError as err:
        die(f'Could not read the organization with profile "{mgmt_profile}": {labkit.error_code(err)}. '
            "It must be the management account's administrator.")
    if org["MasterAccountId"] != mgmt_account:
        die(f'Profile "{mgmt_profile}" is account {mgmt_account}, which is not the organization\'s management account '
            f'({org["MasterAccountId"]}). Pass --mgmt-profile.')
    sandbox_account = labkit.whoami(sandbox_session)["Account"]
    if sandbox_account == mgmt_account:
        die(f'Profile "{sandbox_profile}" points at the management account. It must point at the sandbox member account.')
    return {
        "managementAccountId": mgmt_account,
        "sandboxAccountId": sandbox_account,
        "region": sandbox_session.region_name or HOME_REGION,
        # A shared secret for the league auditor's cross-account role (Lab 1, Part 3). Generated here,
        # when Lab 0 Part 1 runs init, and kept across re-runs.
        "auditorExternalId": previous.get("auditorExternalId") or f"courtside-audit-{secrets.token_hex(6)}",
        "managementProfile": mgmt_profile,
        "sandboxProfile": sandbox_profile,
        # Labs whose stacks always synthesize with their worked answers (catchup and `solutions` maintain it).
        "solutionsFor": list(previous.get("solutionsFor", [])),
    }


def cmd_init(args) -> int:
    """Record both account IDs, the Region and an external ID in infra/lab.config.json (keeps an existing external ID)."""
    print(bold("Recording which account is which"))
    mgmt = labkit.profile_session(args.mgmt_profile)
    sandbox = labkit.profile_session(args.sandbox_profile)
    previous = labkit.load_config(required=False)
    config = build_config(mgmt, sandbox, args.mgmt_profile, args.sandbox_profile, previous)
    labkit.save_config(config, CONFIG_PATH)
    print(f'  management account  {config["managementAccountId"]}  (profile "{args.mgmt_profile}")')
    print(f'  sandbox account     {config["sandboxAccountId"]}  (profile "{args.sandbox_profile}")')
    print(f'  region              {config["region"]}')
    print(f'  auditor external ID {config["auditorExternalId"]}')
    print(green("Wrote infra/lab.config.json"))
    return 0


def add_init_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mgmt-profile", default=MGMT_PROFILE)
    parser.add_argument("--sandbox-profile", default=SANDBOX_PROFILE)


# ---------------------------------------------------------------- whoami

def cmd_whoami(args) -> int:
    cfg = labkit.load_config(required=False)
    rows = [("sandbox", cfg.get("sandboxProfile") or SANDBOX_PROFILE, cfg.get("sandboxAccountId")),
            ("management", cfg.get("managementProfile") or MGMT_PROFILE, cfg.get("managementAccountId"))]
    bad = 0
    for role, profile, expected in rows:
        try:
            ident = labkit.profile_session(profile).client("sts").get_caller_identity()
        except Exception as err:  # noqa: BLE001
            bad += 1
            reason = labkit.SIGN_IN_MESSAGE if labkit.is_sign_in_error(err) else f"{labkit.error_code(err)}"
            print(f"  {role:<10} profile {profile:<9} {red(reason)}")
            continue
        verdict = ""
        if expected and expected != ident["Account"]:
            bad += 1
            verdict = red(f"  expected {expected}")
        print(f'  {role:<10} profile {profile:<9} account {ident["Account"]}  {dim(ident["Arn"])}{verdict}')
    if not cfg:
        print(dim("  infra/lab.config.json not written yet: python tools/courtside.py init"))
    return 1 if bad else 0


# ---------------------------------------------------------------- stacks and the lab manifest

COMPLETE_STATES = frozenset({"CREATE_COMPLETE", "UPDATE_COMPLETE", "UPDATE_COMPLETE_CLEANUP_IN_PROGRESS",
                             "UPDATE_ROLLBACK_COMPLETE", "IMPORT_COMPLETE", "IMPORT_ROLLBACK_COMPLETE"})
"""Stack states in which a stack is deployed and usable."""

PLATFORM, SESSION = "platform", "session"


def _capture(cmd: list, cwd: Path, timeout: int = 300) -> tuple:
    """Run a command and return (exit code, stdout, stderr), without streaming."""
    try:
        done = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                              env=dict(os.environ, npm_config_yes="false"))
    except FileNotFoundError:
        return 127, "", f"{cmd[0]}: not found"
    except subprocess.TimeoutExpired:
        return 124, "", f"took longer than {timeout} s"
    return done.returncode, done.stdout, done.stderr


def load_manifest(capture: Callable = _capture) -> dict:
    """Every lab's stacks, faults and retirements, from ``(cd infra && npx tsx scripts/manifest.ts)``.

    Shape: ``{"lab02": {"stacks": [{"id", "region", "kind"}], "faults": [...], "retires": [...]}}``.
    A stack without ``kind`` gets it from its id prefix (``Courtside-`` platform, ``Session-`` session).
    """
    code, out, err = capture(["npx", "tsx", "scripts/manifest.ts"], REPO / "infra")
    if code != 0:
        last = (err.strip().splitlines() or ["no output"])[-1]
        die(f"Could not read the lab manifest (exit {code}: {last}). Run it yourself to see why: "
            "(cd infra && npx tsx scripts/manifest.ts)")
    try:
        return normalise_manifest(json.loads(out))
    except ValueError as exc:
        die(f"The lab manifest is not JSON ({exc}).")


def normalise_manifest(raw: dict) -> dict:
    out = {}
    for lab, entry in raw.items():
        stacks = []
        for s in entry.get("stacks", []):
            kind = s.get("kind") or (SESSION if s["id"].startswith(labkit.SESSION_STACK_PREFIX) else PLATFORM)
            stacks.append({"id": s["id"], "region": s.get("region") or HOME_REGION, "kind": kind})
        out[lab] = {"stacks": stacks, "faults": list(entry.get("faults", [])), "retires": list(entry.get("retires", []))}
    return out


def lab_number(value) -> int:
    """``"03"``, ``"3"``, ``"lab03"`` or 3 -> 3."""
    text = str(value).lower().removeprefix("lab")
    if not text.isdigit():
        raise argparse.ArgumentTypeError(f"{value!r} is not a lab number (use 00 to 13)")
    return int(text)


def labs_before(manifest: dict, nn: int) -> list:
    """Lab keys numbered below ``nn``, in lab order."""
    return sorted((k for k in manifest if lab_number(k) < nn), key=lab_number)


def expected_platform(manifest: dict, nn: int) -> list:
    """``(lab, stack)`` for every platform stack lab NN expects: those of labs before NN,
    minus the stacks a lab before NN retires."""
    before = labs_before(manifest, nn)
    retired = {sid for lab in before for sid in manifest[lab]["retires"]}
    return [(lab, s) for lab in before for s in manifest[lab]["stacks"]
            if s["kind"] == PLATFORM and s["id"] not in retired]


def stack_states(client_for: Callable, regions=REGIONS) -> dict:
    """``{(region, stack_name): status}`` for every stack in the account that is not deleted."""
    states = {}
    for region in regions:
        for s in _paginate(client_for("cloudformation", region), "list_stacks", "StackSummaries"):
            if s["StackStatus"] != "DELETE_COMPLETE":
                states[(region, s["StackName"])] = s["StackStatus"]
    return states


def session_stacks(states: dict) -> list:
    """``[(region, name, status)]`` of deployed ``Session-*`` stacks."""
    return sorted((r, n, st) for (r, n), st in states.items() if n.startswith(labkit.SESSION_STACK_PREFIX))


def sandbox_clients(cfg: dict, profile: Optional[str] = None) -> Callable:
    """``client_for(service, region)`` backed by verified sandbox sessions, created on first use."""
    sessions: dict = {}
    clients: dict = {}

    def client_for(service, region):
        if region not in sessions:
            sessions[region] = labkit.sandbox_session(region=region, profile=profile, config=cfg)
        if (service, region) not in clients:
            clients[(service, region)] = sessions[region].client(service)
        return clients[(service, region)]
    return client_for


def _profile(cfg: dict, args) -> str:
    return getattr(args, "profile", None) or cfg.get("sandboxProfile") or SANDBOX_PROFILE


def _shown(step: "Step") -> str:
    if step.cwd == REPO / "infra":
        return "(cd infra && " + " ".join(step.cmd) + ")"
    cmd = ["python"] + step.cmd[1:] if step.cmd and step.cmd[0] == sys.executable else step.cmd
    return " ".join(cmd)


@dataclass
class Step:
    """One command in a plan: what it is for, the command, where it runs."""

    lab: str
    what: str
    cmd: list
    cwd: Path
    solutions_lab: Optional[str] = None  # set on a catchup deploy: this lab switches to its worked answers
    keep_going: bool = False  # a failure is reported and the plan carries on (pre-destroy hooks)


def run_step(cmd: list, cwd: Path) -> int:
    """Run a command with its output streaming to the terminal; return its exit code. Tests replace this."""
    try:
        return subprocess.call(cmd, cwd=cwd)
    except FileNotFoundError:
        print(red(f"{cmd[0]}: not found"))
        return 127


def run_plan(steps: list, dry_run: bool, resume_hint: str, on_step: Optional[Callable] = None) -> int:
    """Print the plan, then (unless ``dry_run``) run it, stopping at the first failure.

    A failed step marked ``keep_going`` is reported with its command and the plan carries on;
    the result is then 1 even if every other step succeeds.
    ``on_step(step)`` is called just before each step runs (not on a dry run)."""
    if not steps:
        print(green("Nothing to do."))
        return 0
    print(bold("Plan"))
    for i, step in enumerate(steps, 1):
        print(f"  {i:>2}. {step.lab:<6} {step.what:<34} {dim(_shown(step))}")
    if dry_run:
        print(dim("\nDry run: nothing was changed."))
        return 0
    failed: list = []
    for i, step in enumerate(steps, 1):
        print()
        print(bold(f"[{i}/{len(steps)}] {step.lab}: {step.what}"))
        print(dim("  " + _shown(step)), flush=True)
        if on_step:
            on_step(step)
        code = run_step(step.cmd, step.cwd)
        if code != 0 and step.keep_going:
            failed.append(step)
            print(red(f"Step {i} failed ({step.lab}: {step.what}): exit code {code}.") + " Carrying on.")
            print(f"  When the rest is done, read the output above and run it by hand: {_shown(step)}")
            continue
        if code != 0:
            print()
            print(red(f"Stopped at step {i} ({step.lab}: {step.what}): exit code {code}."))
            _print_failed(failed)
            print(f"Fix what the output above says, then run again: {resume_hint}")
            return 1
    print()
    if failed:
        print(yellow(f"Done: {len(steps)} step(s), {len(failed)} of them failed."))
        _print_failed(failed)
        return 1
    print(green(f"Done: {len(steps)} step(s)."))
    return 0


def _print_failed(failed: list) -> None:
    if failed:
        print(red("These steps failed; run each by hand once you know why:"))
        for step in failed:
            print(f"  {step.lab:<6} {_shown(step)}")


def lab_tool(lab: str) -> Optional[Path]:
    """``tools/labMM.py`` for a lab key, if the file exists."""
    path = REPO / "tools" / f"{lab}.py"
    return path if path.exists() else None


def tool_offers(tool: Path, command: str) -> bool:
    """Whether a lab tool has the subcommand ``command``, read from its source (``add_parser("command"``),
    so nothing is imported or run. A tool whose file cannot be read offers nothing."""
    try:
        text = Path(tool).read_text(encoding="utf-8")
    except OSError:
        return False
    return re.search(r"""add_parser\(\s*["']""" + re.escape(command) + r"""["']""", text) is not None


# ---------------------------------------------------------------- ready

def readiness(manifest: dict, nn: int, states: dict) -> tuple:
    """``(rows, problems)``: one row ``(lab, stack_id, region, state)`` per expected platform stack;
    ``problems`` are the rows whose state is not complete (``missing`` when not deployed)."""
    rows = []
    for lab, s in expected_platform(manifest, nn):
        rows.append((lab, s["id"], s["region"], states.get((s["region"], s["id"]), "missing")))
    problems = [r for r in rows if r[3] not in COMPLETE_STATES]
    return rows, problems


def retired_still_deployed(manifest: dict, nn: int, states: dict) -> list:
    """``[(retiring_lab, stack_id, region)]``: stacks retired by a lab before NN that are still deployed."""
    region_of = {s["id"]: s["region"] for entry in manifest.values() for s in entry["stacks"]}
    out = []
    for lab in labs_before(manifest, nn):
        for sid in manifest[lab]["retires"]:
            region = region_of.get(sid, HOME_REGION)
            if (region, sid) in states:
                out.append((lab, sid, region))
    return out


def print_solutions_note(labs: list, out=None) -> None:
    """One informational line naming the labs that run on their worked answers (nothing when none)."""
    if labs:
        names = ", ".join(f"Lab {lab_number(x)}" for x in labs)
        print(dim(f"  On the worked answers (information, not a problem): {names}. "
                  "List or change with: python tools/courtside.py solutions"), file=out or sys.stdout)


def cmd_ready(args) -> int:
    cfg = labkit.load_config()
    manifest = load_manifest()
    states = stack_states(sandbox_clients(cfg, args.profile))
    rows, problems = readiness(manifest, args.lab, states)
    print(bold(f"Is the platform ready for lab {args.lab:02d}?"))
    if not rows:
        print(dim("  No earlier lab leaves a platform stack, so there is nothing to check."))
    for lab, sid, region, state in rows:
        mark = green("ok  ") if state in COMPLETE_STATES else red("FAIL")
        print(f"  {mark}  {lab:<6} {sid:<26} {region:<10} {dim(state)}")
    on = session_stacks(states)
    if on:
        print()
        print(yellow("Switched on (costing money by the hour):"))
        for region, name, status in on:
            print(f"        {name:<26} {region:<10} {dim(status)}")
        print(dim("  Switch them off unless you need them now: python tools/courtside.py off"))
    retired = retired_still_deployed(manifest, args.lab, states)
    if retired:
        print()
        print(yellow("Retired but still deployed:"))
        for lab, sid, region in retired:
            print(f"        {sid:<26} {region:<10} {dim(f'retired by Lab {lab_number(lab)}')}")
            print(dim(f"        remove with: (cd infra && npx cdk destroy {sid} --profile {_profile(cfg, args)} --force)"))
    if labkit.solutions_for(cfg):
        print()
        print_solutions_note(labkit.solutions_for(cfg))
    print()
    if problems:
        print(red(f"{len(problems)} platform stack(s) missing or not healthy."))
        print(f"Catch up with: python tools/courtside.py catchup {args.lab:02d}")
        return 1
    print(green("Ready."))
    return 0


# ---------------------------------------------------------------- catchup

def catchup_plan(manifest: dict, nn: int, states: dict, profile: str, redeploy: bool = False,
                 tool_for: Optional[Callable] = None) -> list:
    """The steps that bring the platform to where lab NN starts.

    For each lab before NN, in order: one ``cdk deploy`` (worked answers, ``-c solutions=true``)
    of its platform stacks that are missing or unhealthy (all of them with ``redeploy``),
    skipping stacks retired by a lab before NN; then ``python tools/labMM.py catchup`` if
    that tool exists. Session stacks are never deployed. Each deploy step carries
    ``solutions_lab``: ``cmd_catchup`` records that lab in ``solutionsFor`` before deploying,
    so a later plain ``cdk deploy`` keeps the worked answers.
    """
    tool_for = tool_for or lab_tool
    expected = expected_platform(manifest, nn)
    steps = []
    for lab in labs_before(manifest, nn):
        ids = [s["id"] for l, s in expected if l == lab
               if redeploy or states.get((s["region"], s["id"])) not in COMPLETE_STATES]
        if ids:
            steps.append(Step(lab, f"deploy {', '.join(ids)}",
                              ["npx", "cdk", "deploy", *ids, "--profile", profile, "-c", "solutions=true",
                               "--require-approval", "never"], REPO / "infra", solutions_lab=lab))
        tool = tool_for(lab)
        if tool:
            steps.append(Step(lab, "worked-answer steps (catchup)",
                              [sys.executable, f"tools/{tool.name}", "catchup"], REPO))
    return steps


def cmd_catchup(args) -> int:
    cfg = labkit.load_config()
    manifest = load_manifest()
    states = stack_states(sandbox_clients(cfg, args.profile))
    print(bold(f"Catching the platform up to the start of lab {args.lab:02d}") +
          dim("  (worked answers; session stacks are never deployed)"))
    steps = catchup_plan(manifest, args.lab, states, _profile(cfg, args), args.redeploy)
    switching = [s.solutions_lab for s in steps if s.solutions_lab]
    if args.dry_run and switching:
        print(dim("These labs would be recorded as running on the worked answers (solutionsFor): "
                  + ", ".join(switching)))
    switched: list = []

    def record(step):
        if step.solutions_lab:
            labkit.set_solutions_for(step.solutions_lab, True)
            switched.append(step.solutions_lab)

    code = run_plan(steps, args.dry_run, f"python tools/courtside.py catchup {args.lab:02d}", on_step=record)
    for lab in switched:
        print(solutions_message(lab))
    return code


def solutions_message(lab: str) -> str:
    n = lab_number(lab)
    return (f"Lab {n} now runs on the worked answers. To do Lab {n} yourself: "
            f"python tools/courtside.py solutions {n:02d} off, then follow its page.")


# ---------------------------------------------------------------- solutions

def solutions_deploy_command(manifest: dict, lab: str, profile: str) -> Optional[str]:
    """The ``cdk deploy`` that applies a solutions change to a lab's platform stacks, or None if it has none."""
    ids = [s["id"] for s in manifest.get(lab, {}).get("stacks", []) if s["kind"] == PLATFORM]
    if not ids:
        return None
    return f"(cd infra && npx cdk deploy {' '.join(ids)} --profile {profile})"


def cmd_solutions(args) -> int:
    if args.lab is None:
        labs = labkit.solutions_for()
        if not labs:
            print("Every lab runs on your own files. No lab is on the worked answers.")
        else:
            print(bold("Running on the worked answers") + dim("  (infra/lab.config.json, solutionsFor)"))
            for lab in labs:
                print(f"  {lab}   to do it yourself: python tools/courtside.py solutions {lab_number(lab):02d} off")
        return 0
    if args.state is None:
        die("Say on or off, for example: python tools/courtside.py solutions 05 on")
    cfg = labkit.load_config()
    lab = f"lab{args.lab:02d}"
    manifest = load_manifest()
    if lab not in manifest:
        die(f"There is no {lab} in the CDK app (labs: {', '.join(sorted(manifest, key=lab_number))}).")
    labkit.set_solutions_for(lab, args.state == "on")
    n = args.lab
    if args.state == "on":
        print(f"Lab {n} now runs on the worked answers.")
    else:
        print(f"Lab {n} now runs on your own files (infra/policies/{lab}/ and the rest of the lab's code).")
    command = solutions_deploy_command(manifest, lab, _profile(cfg, args))
    if command:
        print("Nothing is deployed yet. Apply it to the lab's platform stacks with:")
        print(f"  {command}")
        retired = {sid for entry in manifest.values() for sid in entry["retires"]}
        for sid in [s["id"] for s in manifest[lab]["stacks"] if s["id"] in retired]:
            print(dim(f"  (leave out {sid} if a later lab has already retired it)"))
    else:
        print(dim("This lab has no platform stacks, so there is nothing to deploy."))
    return 0


# ---------------------------------------------------------------- open

def cmd_open(args) -> int:
    cfg = labkit.load_config()
    session = labkit.sandbox_session(profile=args.profile, config=cfg)
    print(labkit.api_url(session) if args.api else labkit.site_url(session))
    return 0


# ---------------------------------------------------------------- cloudfront: is the account allowed?

# A new AWS account can be refused its first CloudFront distribution until AWS
# Support has verified the account, which can take days. No API reports that
# state, so the only test is to try: create a distribution that is switched off
# (no fee, serves nothing), then delete it again. Lab 0 runs this so the case is
# opened weeks before Lab 8 needs CloudFront.
PROBE_COMMENT = "courtside-cloudfront-probe: safe to delete"
CACHING_OPTIMIZED = "658327ea-f89d-4fab-a63d-7e88639e58f6"  # managed cache policy id
VERIFY_HINT = "must be verified"


def probe_config(account: str, region: str, reference: str) -> dict:
    """A disabled distribution in front of the account's own CDK assets bucket: it never serves a request."""
    origin = f"cdk-hnb659fds-assets-{account}-{region}.s3.{region}.amazonaws.com"
    return {
        "CallerReference": reference,
        "Comment": PROBE_COMMENT,
        "Enabled": False,
        "PriceClass": "PriceClass_100",
        "Origins": {"Quantity": 1, "Items": [
            {"Id": "probe", "DomainName": origin, "S3OriginConfig": {"OriginAccessIdentity": ""}}]},
        "DefaultCacheBehavior": {"TargetOriginId": "probe", "ViewerProtocolPolicy": "redirect-to-https",
                                 "CachePolicyId": CACHING_OPTIMIZED},
    }


def probe_distributions(cf) -> list:
    """Ids of probe distributions left by an earlier run (stopped before it could delete them)."""
    found = []
    for page in cf.get_paginator("list_distributions").paginate():
        for item in (page.get("DistributionList") or {}).get("Items", []) or []:
            if item.get("Comment") == PROBE_COMMENT:
                found.append(item["Id"])
    return found


def delete_probe(cf, dist_id: str, wait: Callable, out=print) -> None:
    """Wait until the disabled distribution is Deployed (CloudFront refuses to delete it before), then delete it."""
    out(dim(f"  Deleting probe distribution {dist_id}: CloudFront first finishes setting it up, "
            "usually 2 to 10 minutes. Ctrl-C is safe: run this command again to finish the clean-up."))
    wait(dist_id)
    etag = cf.get_distribution_config(Id=dist_id)["ETag"]
    cf.delete_distribution(Id=dist_id, IfMatch=etag)
    out(f"  Deleted probe distribution {dist_id}.")


def refusal_message() -> str:
    return "\n".join([
        red("CloudFront is not open to this account yet:") + " AWS must verify the account before its first "
        "distribution.",
        "Nothing was created. Open a support case now: it often takes days, sometimes weeks, and nothing else clears it.",
        "  1. Sign in to the console as the sandbox account, open Support Center, Create case.",
        "  2. Account and billing (free on every support plan). Service: Account. Category: Account Activation",
        "     (learners report the subcategory Account Verification; labels change, pick the closest).",
        "  3. Write: the sandbox account ID and your organization ID, the error line below, that it is a personal",
        "     learning account that needs one small CloudFront distribution (a static site and an API, low",
        "     traffic), and that contact and payment details are current.",
        "Keep one case open and reply to it if it is slow; a second case does not speed it up.",
        "When the case is answered, run this command again: it should then report that CloudFront is open.",
    ])


def cloudfront_probe(cf, account: str, region: str, wait: Callable, reference: str, out=print) -> int:
    """0: CloudFront is open (probe created and deleted); 1: the account must be verified; 2: another error."""
    leftover = probe_distributions(cf)
    if leftover:
        out(green("CloudFront is open to this account") + " (an earlier probe distribution exists).")
        for dist_id in leftover:
            delete_probe(cf, dist_id, wait, out)
        return 0
    try:
        created = cf.create_distribution(DistributionConfig=probe_config(account, region, reference))
    except Exception as err:  # noqa: BLE001
        if labkit.is_sign_in_error(err):
            die(labkit.SIGN_IN_MESSAGE)
        message = str(err)
        if VERIFY_HINT in message:
            out(refusal_message())
            out(dim(f"  {message}"))
            return 1
        out(red("The probe failed for another reason: ") + f"{labkit.error_code(err)}: {message}")
        return 2
    dist_id = created["Distribution"]["Id"]
    out(green("CloudFront is open to this account.") + f" A switched-off probe distribution ({dist_id}) was created; "
        "it serves nothing and costs nothing.")
    delete_probe(cf, dist_id, wait, out)
    return 0


def cmd_cloudfront(args) -> int:
    cfg = labkit.load_config()
    session = labkit.sandbox_session(profile=args.profile, config=cfg)
    cf = session.client("cloudfront")
    waiter = cf.get_waiter("distribution_deployed")
    return cloudfront_probe(
        cf, cfg["sandboxAccountId"], cfg.get("region") or HOME_REGION,
        wait=lambda dist_id: waiter.wait(Id=dist_id, WaiterConfig={"Delay": 30, "MaxAttempts": 60}),
        reference=f"courtside-probe-{secrets.token_hex(6)}")


# ---------------------------------------------------------------- off and teardown

def off_steps(states: dict, profile: str) -> list:
    """One ``cdk destroy --force`` of every deployed ``Session-*`` stack (both Regions), or no steps."""
    ids = sorted({name for _, name, _ in session_stacks(states)})
    if not ids:
        return []
    return [Step("all", f"switch off {', '.join(ids)}", ["npx", "cdk", "destroy", *ids, "--profile", profile, "--force"],
                 REPO / "infra")]


PREDESTROY = "predestroy"


def predestroy_steps(labs, profile: str, tool_for: Optional[Callable] = None,
                     offers: Optional[Callable] = None) -> list:
    """``python tools/labNN.py predestroy --profile P`` for each of ``labs`` (latest first) whose tool offers it.

    The hook makes a lab's session stacks safe to destroy and removes what the sitting made by hand.
    Its steps are ``keep_going``: a failed hook is reported and the destroy still runs."""
    tool_for, offers = tool_for or lab_tool, offers or tool_offers
    steps = []
    for lab in sorted(set(labs), key=lab_number, reverse=True):
        tool = tool_for(lab)
        if tool and offers(tool, PREDESTROY):
            steps.append(Step(lab, "before destroy (predestroy)",
                              [sys.executable, f"tools/{tool.name}", PREDESTROY, "--profile", profile], REPO,
                              keep_going=True))
    return steps


def deployed_labs(manifest: dict, states: dict, kinds=(SESSION,)) -> list:
    """Labs with at least one stack of ``kinds`` deployed (in any state ``stack_states`` returns)."""
    return [lab for lab, entry in manifest.items()
            if any(s["kind"] in kinds and (s["region"], s["id"]) in states for s in entry["stacks"])]


def off_plan(manifest: Optional[dict], states: dict, profile: str, tool_for: Optional[Callable] = None,
             offers: Optional[Callable] = None) -> list:
    """The pre-destroy hooks of the labs whose session stacks are deployed, then ``off_steps``.
    No steps when no session stack is deployed. Without a manifest (it could not be read),
    every lab tool that offers the hook runs it: hooks are idempotent and quiet when nothing is there."""
    steps = off_steps(states, profile)
    if not steps:
        return []
    if manifest is None:
        labs = [p.stem for p in sorted((REPO / "tools").glob("lab[0-9][0-9].py"))]
    else:
        labs = deployed_labs(manifest, states)
    return predestroy_steps(labs, profile, tool_for, offers) + steps


def _manifest_or_none() -> Optional[dict]:
    """The manifest, or None (with a note) when it cannot be read: ``off`` must still switch things off."""
    try:
        return load_manifest()
    except SystemExit:
        print(yellow("NOTE") + "  Could not read the lab manifest, so every lab's pre-destroy step runs.")
        return None


def cmd_off(args) -> int:
    cfg = labkit.load_config()
    states = stack_states(sandbox_clients(cfg, args.profile))
    if not off_steps(states, _profile(cfg, args)):
        print(green("Nothing is switched on.") + " No session stack is deployed.")
        return 0
    steps = off_plan(_manifest_or_none(), states, _profile(cfg, args))
    print(bold("Switching off every session stack") + dim("  (the platform stays up)"))
    return run_plan(steps, args.dry_run, "python tools/courtside.py off")


def teardown_plan(manifest: dict, states: dict, profile: str, tool_for: Optional[Callable] = None,
                  offers: Optional[Callable] = None) -> list:
    """Each deployed lab's ``predestroy`` hook, then ``off``, then each lab's ``cleanup`` (latest lab
    first), then each lab's deployed platform stacks, latest lab first, so nothing is destroyed
    before what reads from it. Hooks and cleanups run only for tools that offer them.
    ``tool_for(lab)`` finds a lab's tool (default: ``lab_tool``, looked up when called);
    ``offers(tool, command)`` says whether it has a subcommand (default: ``tool_offers``)."""
    tool_for, offers = tool_for or lab_tool, offers or tool_offers
    steps = predestroy_steps(deployed_labs(manifest, states, (SESSION, PLATFORM)), profile, tool_for, offers)
    steps += off_steps(states, profile)
    labs = sorted(manifest, key=lab_number, reverse=True)
    for lab in labs:
        tool = tool_for(lab)
        if tool and offers(tool, "cleanup"):
            steps.append(Step(lab, "cleanup", [sys.executable, f"tools/{tool.name}", "cleanup"], REPO))
    for lab in labs:
        ids = [s["id"] for s in manifest[lab]["stacks"] if s["kind"] == PLATFORM and (s["region"], s["id"]) in states]
        if ids:
            steps.append(Step(lab, f"destroy {', '.join(ids)}",
                              ["npx", "cdk", "destroy", *ids, "--profile", profile, "--force"], REPO / "infra"))
    return steps


def cmd_teardown(args, ask: Callable = input) -> int:
    cfg = labkit.load_config()
    manifest = load_manifest()
    states = stack_states(sandbox_clients(cfg, args.profile))
    print(bold("Tear down the whole Courtside platform") + dim("  (data in it is deleted too)"))
    steps = teardown_plan(manifest, states, _profile(cfg, args))
    known = {s["id"] for lab in manifest.values() for s in lab["stacks"]}
    strays = sorted(n for (_, n) in states if n.startswith(labkit.PLATFORM_STACK_PREFIX) and n not in known)
    if strays:
        print(yellow("NOTE") + f"  deployed but no longer in the code, so CDK cannot destroy them: {', '.join(strays)}. "
              "Delete them in the CloudFormation console.")
    if not steps:
        print(green("Nothing is deployed."))
        return 0
    if not args.dry_run:
        run_plan(steps, dry_run=True, resume_hint="")
        answer = ask("\nType teardown to delete all of it: ").strip()
        if answer != "teardown":
            print("Not confirmed. Nothing was changed.")
            return 1
    return run_plan(steps, args.dry_run, "python tools/courtside.py teardown")


# ---------------------------------------------------------------- status

HOURLY, MONTHLY, INFO = "hourly", "monthly", "info"


@dataclass
class Item:
    """Something found by the sweep. ``billing``: ``hourly`` (fails status), ``monthly`` (a monthly fee
    or per-use charge; reported, never fails status) or ``info`` (not billing)."""

    region: str
    service: str
    name: str
    billing: str
    detail: str = ""
    lab: str = ""


@dataclass
class Sweep:
    platform: list = field(default_factory=list)   # (region, name, status)
    sessions: list = field(default_factory=list)   # (region, name, status)
    tagged: dict = field(default_factory=dict)     # lab -> Counter of billing tag values
    items: list = field(default_factory=list)
    skipped: list = field(default_factory=list)    # (region, service, reason)

    @property
    def hourly(self) -> list:
        return [i for i in self.items if i.billing == HOURLY]

    @property
    def clean(self) -> bool:
        """The exit rule: no session stack deployed and nothing that bills by the hour."""
        return not self.sessions and not self.hourly


def _tags(tag_list) -> dict:
    return {t.get("Key"): t.get("Value") for t in (tag_list or [])}


def _paginate(client, op: str, key: str, **kwargs):
    for page in client.get_paginator(op).paginate(**kwargs):
        yield from page.get(key, [])


# Each checker takes (client_for_this_region, region) and returns a list of Items.

def _nat(c, r):
    return [Item(r, "NAT gateway", n["NatGatewayId"], HOURLY, n["State"], _tags(n.get("Tags")).get("lab", ""))
            for n in _paginate(c("ec2"), "describe_nat_gateways", "NatGateways",
                               Filter=[{"Name": "state", "Values": ["pending", "available"]}])]


def _eips(c, r):
    return [Item(r, "Elastic IP", a.get("PublicIp", a.get("AllocationId", "?")), HOURLY,
                 "attached" if a.get("AssociationId") else "not attached", _tags(a.get("Tags")).get("lab", ""))
            for a in c("ec2").describe_addresses().get("Addresses", [])]


def _load_balancers(c, r):
    return [Item(r, "Load balancer", lb["LoadBalancerName"], HOURLY, lb["Type"])
            for lb in _paginate(c("elbv2"), "describe_load_balancers", "LoadBalancers")]


def _instances(c, r):
    out = []
    for res in _paginate(c("ec2"), "describe_instances", "Reservations",
                         Filters=[{"Name": "instance-state-name", "Values": ["pending", "running", "stopping", "stopped"]}]):
        for i in res["Instances"]:
            state = i["State"]["Name"]
            tags = _tags(i.get("Tags"))
            name = f'{i["InstanceId"]} ({tags["Name"]})' if tags.get("Name") else i["InstanceId"]
            if state == "stopped":
                out.append(Item(r, "EC2 instance (stopped)", name, MONTHLY, f'{i["InstanceType"]}; its volumes still bill',
                                tags.get("lab", "")))
            else:
                out.append(Item(r, "EC2 instance", name, HOURLY, f'{i["InstanceType"]}, {state}', tags.get("lab", "")))
    return out


def _volumes(c, r):
    return [Item(r, "EBS volume (unattached)", v["VolumeId"], MONTHLY, f'{v["Size"]} GiB {v["VolumeType"]}',
                 _tags(v.get("Tags")).get("lab", ""))
            for v in _paginate(c("ec2"), "describe_volumes", "Volumes", Filters=[{"Name": "status", "Values": ["available"]}])]


def _endpoints(c, r):
    return [Item(r, "Interface VPC endpoint", e["VpcEndpointId"], HOURLY, e["ServiceName"], _tags(e.get("Tags")).get("lab", ""))
            for e in _paginate(c("ec2"), "describe_vpc_endpoints", "VpcEndpoints",
                               Filters=[{"Name": "vpc-endpoint-type", "Values": ["Interface", "GatewayLoadBalancer"]}])
            if e.get("State", "").lower() not in ("deleted", "deleting", "rejected", "failed")]


def _fargate(c, r):
    ecs = c("ecs")
    out = []
    for cluster in _paginate(ecs, "list_clusters", "clusterArns"):
        arns = list(_paginate(ecs, "list_services", "serviceArns", cluster=cluster))
        for i in range(0, len(arns), 10):
            for svc in ecs.describe_services(cluster=cluster, services=arns[i:i + 10]).get("services", []):
                if svc.get("status") == "ACTIVE" and (svc.get("desiredCount", 0) or svc.get("runningCount", 0)):
                    out.append(Item(r, "ECS/Fargate service", svc["serviceName"], HOURLY,
                                    f'{svc.get("runningCount", 0)} running of {svc.get("desiredCount", 0)}'))
    return out


def _rds(c, r):
    rds = c("rds")
    out = []
    pausing = set()
    for x in _paginate(rds, "describe_db_clusters", "DBClusters"):
        scaling = x.get("ServerlessV2ScalingConfiguration") or {}
        if scaling.get("MinCapacity") == 0:
            pausing.add(x["DBClusterIdentifier"])
        detail = f'{x["Engine"]}, {x["Status"]}' + (", pauses itself when idle" if scaling.get("MinCapacity") == 0 else "")
        out.append(Item(r, "RDS/Aurora cluster", x["DBClusterIdentifier"], INFO, detail + "; capacity is listed per instance"))
    for x in _paginate(rds, "describe_db_instances", "DBInstances"):
        status, klass = x["DBInstanceStatus"], x["DBInstanceClass"]
        if status == "stopped":
            billing, note = INFO, "stopped (storage still bills)"
        elif klass == "db.serverless" and x.get("DBClusterIdentifier") in pausing:
            billing, note = INFO, "Serverless v2 with auto-pause: bills only while awake"
        else:
            billing, note = HOURLY, status
        out.append(Item(r, "Database capacity", x["DBInstanceIdentifier"], billing, f"{klass}, {note}"))
    out += [Item(r, "RDS Proxy", x["DBProxyName"], HOURLY, x.get("Status", ""))
            for x in _paginate(rds, "describe_db_proxies", "DBProxies")]
    out += [Item(r, "RDS manual snapshot", x["DBSnapshotIdentifier"], MONTHLY, f'{x.get("AllocatedStorage", "?")} GiB')
            for x in _paginate(rds, "describe_db_snapshots", "DBSnapshots", SnapshotType="manual")]
    out += [Item(r, "Aurora manual cluster snapshot", x["DBClusterSnapshotIdentifier"], MONTHLY, x.get("Status", ""))
            for x in _paginate(rds, "describe_db_cluster_snapshots", "DBClusterSnapshots", SnapshotType="manual")]
    return out


def _elasticache(c, r):
    ec = c("elasticache")
    out = [Item(r, "ElastiCache Serverless", x["ServerlessCacheName"], HOURLY, f'{x.get("Engine", "")}, {x.get("Status", "")}')
           for x in _paginate(ec, "describe_serverless_caches", "ServerlessCaches")]
    out += [Item(r, "ElastiCache node", x["CacheClusterId"], HOURLY, f'{x.get("CacheNodeType", "")}, {x.get("CacheClusterStatus", "")}')
            for x in _paginate(ec, "describe_cache_clusters", "CacheClusters")]
    return out


def _kinesis(c, r):
    return [Item(r, "Kinesis data stream", name, HOURLY, "bills per shard or stream hour")
            for name in _paginate(c("kinesis"), "list_streams", "StreamNames")]


def _kms(c, r):
    kms = c("kms")
    out = []
    for key in _paginate(kms, "list_keys", "Keys"):
        meta = kms.describe_key(KeyId=key["KeyId"])["KeyMetadata"]
        if meta.get("KeyManager") != "CUSTOMER":
            continue
        state = meta.get("KeyState", "")
        desc = (meta.get("Description") or "")[:50]
        if state == "PendingDeletion":
            when = meta.get("DeletionDate")
            out.append(Item(r, "KMS key (pending deletion)", meta["KeyId"], INFO,
                            f'deleted on {when:%Y-%m-%d}' if hasattr(when, "strftime") else "scheduled for deletion"))
        elif state in ("Enabled", "Disabled", "PendingImport", "Unavailable"):
            out.append(Item(r, "KMS customer managed key", meta["KeyId"], MONTHLY, f"{state}. {desc}".strip()))
    return out


def _waf(c, r):
    scopes = ["REGIONAL"] + (["CLOUDFRONT"] if r == SECOND_REGION else [])
    out = []
    for scope in scopes:
        for acl in c("wafv2").list_web_acls(Scope=scope, Limit=100).get("WebACLs", []):
            out.append(Item(r, "WAF web ACL", acl["Name"], HOURLY, f"{scope.lower()}; billed per month, prorated by the hour"))
    return out


def _secrets(c, r):
    return [Item(r, "Secrets Manager secret", s["Name"], MONTHLY, "", _tags(s.get("Tags")).get("lab", ""))
            for s in _paginate(c("secretsmanager"), "list_secrets", "SecretList")]


def _guardduty(c, r):
    return [Item(r, "GuardDuty detector", d, MONTHLY, "bills by events analysed")
            for d in _paginate(c("guardduty"), "list_detectors", "DetectorIds")]


def _config(c, r):
    out = []
    for rec in c("config").describe_configuration_recorder_status().get("ConfigurationRecordersStatus", []):
        recording = rec.get("recording")
        out.append(Item(r, "AWS Config recorder", rec["name"], MONTHLY if recording else INFO,
                        "recording, bills per item recorded" if recording else "stopped"))
    return out


def _dynamodb(c, r):
    """Tables outside the platform (no project tag: a point-in-time copy, a table made by hand) have a
    monthly storage fee; a table in provisioned mode bills by the hour, tagged or not."""
    ddb = c("dynamodb")
    out = []
    for name in _paginate(ddb, "list_tables", "TableNames"):
        try:
            table = ddb.describe_table(TableName=name)["Table"]
            if table.get("TableStatus") == "DELETING":
                continue
            tags = _tags(list(_paginate(ddb, "list_tags_of_resource", "Tags", ResourceArn=table["TableArn"])))
        except labkit.ClientError as err:
            if labkit.error_code(err) == "ResourceNotFoundException":
                continue  # deleted while we looked
            raise
        ours = tags.get(labkit.PROJECT_TAG[0]) == labkit.PROJECT_TAG[1]
        mode = (table.get("BillingModeSummary") or {}).get("BillingMode") or "PROVISIONED"
        outside = "" if ours else "; not part of the platform"
        if mode == "PROVISIONED":
            tp = table.get("ProvisionedThroughput") or {}
            out.append(Item(r, "DynamoDB table (provisioned)", name, HOURLY,
                            f'PROVISIONED, {tp.get("ReadCapacityUnits", "?")} RCU / {tp.get("WriteCapacityUnits", "?")} WCU, '
                            f"billed by the hour{outside}", tags.get("lab", "")))
        elif not ours:
            out.append(Item(r, "DynamoDB table (not part of the platform)", name, MONTHLY,
                            f"{mode}; its storage bills monthly", tags.get("lab", "")))
    return out


FREE_ALARM_METRICS = 10
"""CloudWatch's free tier: 10 alarm metrics, standard resolution only (aws.amazon.com/cloudwatch/pricing, checked 2026-11)."""


def _alarm_metrics(alarm: dict) -> int:
    """How many alarm metrics a metric alarm is billed for: one per metric it lists (metric math lists several)."""
    if alarm.get("Metrics"):
        return max(1, sum(1 for m in alarm["Metrics"] if m.get("MetricStat")))
    return 1


def _high_resolution(alarm: dict) -> bool:
    periods = [alarm.get("Period")] + [(m.get("MetricStat") or {}).get("Period") for m in alarm.get("Metrics") or []]
    return any(p is not None and p < 60 for p in periods)


def _alarms(c, r):
    """Composite alarms and high-resolution alarms are billed outside the free tier; standard alarms
    only past its 10 alarm metrics. Each is a monthly item (prorated by the hour, but small)."""
    cw = c("cloudwatch")
    out = [Item(r, "CloudWatch composite alarm", a["AlarmName"], MONTHLY, "billed per alarm, outside the free tier")
           for a in _paginate(cw, "describe_alarms", "CompositeAlarms", AlarmTypes=["CompositeAlarm"])]
    standard = 0
    for a in _paginate(cw, "describe_alarms", "MetricAlarms", AlarmTypes=["MetricAlarm"]):
        if _high_resolution(a):
            out.append(Item(r, "CloudWatch high-resolution alarm", a["AlarmName"], MONTHLY,
                            "period under 60 s: billed, outside the free tier"))
        else:
            standard += _alarm_metrics(a)
    if standard > FREE_ALARM_METRICS:
        out.append(Item(r, "CloudWatch alarms", f"{standard} standard alarm metrics", MONTHLY,
                        f"the free tier covers {FREE_ALARM_METRICS} alarm metrics per account; the rest are billed"))
    return out


def _route53(c, r):
    r53 = c("route53")
    out = [Item("global", "Route 53 hosted zone", z["Name"], HOURLY,
                ("private" if z.get("Config", {}).get("PrivateZone") else "public") + "; monthly fee, session-only")
           for z in _paginate(r53, "list_hosted_zones", "HostedZones")]
    out += [Item("global", "Route 53 health check", h["Id"], HOURLY, h.get("HealthCheckConfig", {}).get("Type", ""))
            for h in _paginate(r53, "list_health_checks", "HealthChecks")]
    return out


REGIONAL_CHECKS = [
    ("ec2 NAT gateways", _nat), ("ec2 Elastic IPs", _eips), ("elbv2", _load_balancers), ("ec2 instances", _instances),
    ("ec2 volumes", _volumes), ("ec2 VPC endpoints", _endpoints), ("ecs", _fargate), ("rds", _rds),
    ("elasticache", _elasticache), ("kinesis", _kinesis), ("kms", _kms), ("wafv2", _waf),
    ("secretsmanager", _secrets), ("guardduty", _guardduty), ("config", _config),
    ("dynamodb", _dynamodb), ("cloudwatch alarms", _alarms),
]
GLOBAL_CHECKS = [("route53", _route53)]


def _skip_reason(err: Exception) -> str:
    code = labkit.error_code(err)
    if code in labkit.DENIED_CODES:
        return f"access denied ({code})"
    return code


def sweep(client_for: Callable[[str, str], object], regions=REGIONS) -> Sweep:
    """Look at what is deployed and billing. ``client_for(service, region)`` returns a boto3 client.

    One failing service (access denied, not opted in, endpoint missing) is recorded
    in ``skipped`` and the sweep carries on. An expired sign-in stops it.
    """
    result = Sweep()

    def guarded(region, label, fn):
        try:
            return fn()
        except Exception as err:  # noqa: BLE001 - report and continue, per service
            if isinstance(err, labkit.SIGN_IN_EXPIRED) or labkit.error_code(err) in ("ExpiredToken", "ExpiredTokenException"):
                raise  # the whole sweep is pointless; run_cli prints "Run: aws login --profile …"
            result.skipped.append((region, label, _skip_reason(err)))
            return []

    for region in regions:
        def c(service, _r=region):
            return client_for(service, _r)

        states = guarded(region, "cloudformation", lambda: stack_states(client_for, (region,)))
        for (r, name), status in sorted((states or {}).items()):
            if name.startswith(labkit.PLATFORM_STACK_PREFIX):
                result.platform.append((r, name, status))
            elif name.startswith(labkit.SESSION_STACK_PREFIX):
                result.sessions.append((r, name, status))

        tagged = guarded(region, "tagging", lambda: list(_paginate(
            c("resourcegroupstaggingapi"), "get_resources", "ResourceTagMappingList",
            TagFilters=[{"Key": labkit.PROJECT_TAG[0], "Values": [labkit.PROJECT_TAG[1]]}])))
        for res in tagged:
            tags = _tags(res.get("Tags"))
            counts = result.tagged.setdefault(tags.get("lab") or "(no lab tag)", Counter())
            counts[tags.get("billing") or "untagged"] += 1

        for label, fn in REGIONAL_CHECKS:
            result.items += guarded(region, label, lambda fn=fn: fn(c, region))

    global_region = SECOND_REGION if SECOND_REGION in regions else regions[0]
    for label, fn in GLOBAL_CHECKS:
        result.items += guarded("global", label, lambda fn=fn: fn(lambda s: client_for(s, global_region), "global"))
    return result


def print_sweep(result: Sweep, account: str = "", out=None, solutions: Optional[list] = None) -> int:
    """Print the sweep and return the exit status: 0 exactly when ``result.clean``.
    ``solutions`` (labs on their worked answers) is shown as information only."""
    def p(text=""):
        print(text, file=out or sys.stdout)

    def items(title, group):
        if not group:
            return
        p()
        p(title)
        for i in group:
            lab = f"  lab={i.lab}" if i.lab else ""
            p(f"  {i.region:<10} {i.service:<30} {i.name}  {dim(i.detail + lab)}")

    p(bold(f"Courtside in the sandbox account {account}".rstrip()) + dim(f"  ({', '.join(REGIONS)} and global)"))
    p()
    p(bold("Platform stacks: always on") + dim("  (expected; they cost nothing or cents while idle)"))
    if not result.platform:
        p(dim("  none deployed yet"))
    for region, name, status in result.platform:
        mark = "" if status in COMPLETE_STATES else red("  not healthy")
        p(f"  {region:<10} {name:<30} {dim(status)}{mark}")
    print_solutions_note(solutions or [], out=out)
    if result.sessions:
        p()
        p(red("Session stacks: on. Switch off when the sitting ends"))
        for region, name, status in result.sessions:
            p(f"  {region:<10} {name:<30} {dim(status)}")
        p(dim("  python tools/courtside.py off"))
    items(red("Bills by the hour"), result.hourly)
    items(yellow("Has a monthly fee") + dim("  (reported; does not fail status)"),
          [i for i in result.items if i.billing == MONTHLY])
    items(dim("Not billing, for your information"), [i for i in result.items if i.billing == INFO])
    if result.tagged:
        p()
        p(bold("Tagged project=courtside, by lab"))
        for lab in sorted(result.tagged):
            counts = ", ".join(f"{k} {v}" for k, v in sorted(result.tagged[lab].items()))
            p(f"  {lab:<14} {dim(counts)}")
    if result.skipped:
        p()
        p(bold("Could not check"))
        for region, label, reason in result.skipped:
            p(f"  {region:<10} {label:<30} {dim(reason)}")
    p()
    if result.clean:
        p(green("Nothing is billing by the hour.") + " Only the platform is up.")
        return 0
    p(red(f"Still on: {len(result.sessions)} session stack(s), {len(result.hourly)} hourly resource(s).") +
      " Run python tools/courtside.py off; anything hourly left after that was made by hand.")
    return 1


def cmd_status(args) -> int:
    cfg = labkit.load_config()
    print(dim("Sweeping both Regions; this takes about half a minute."), flush=True)
    return print_sweep(sweep(sandbox_clients(cfg, args.profile)), cfg.get("sandboxAccountId", ""),
                       solutions=labkit.solutions_for(cfg))


# ---------------------------------------------------------------- entry point

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Courtside course tool: set up, catch up, switch off, check.")
    sub = parser.add_subparsers(dest="command", required=True)

    def with_profile(p):
        p.add_argument("--profile", default=None, help="sandbox CLI profile (default: the one init recorded)")
        return p

    p = sub.add_parser("doctor", help="check the toolchain (offline unless --online)")
    p.add_argument("--online", action="store_true", help="also check who each profile is signed in as")
    p.set_defaults(run=cmd_doctor)
    p = sub.add_parser("init", help="record account IDs, Region and external ID in infra/lab.config.json")
    add_init_args(p)
    p.set_defaults(run=cmd_init)
    sub.add_parser("whoami", help="show the account behind each profile").set_defaults(run=cmd_whoami)

    p = with_profile(sub.add_parser("ready", help="is every platform stack lab NN needs deployed and healthy?"))
    p.add_argument("lab", type=lab_number, metavar="NN", help="the lab you are about to start, for example 03")
    p.set_defaults(run=cmd_ready)
    p = with_profile(sub.add_parser("catchup", help="deploy the worked answers of every lab before NN"))
    p.add_argument("lab", type=lab_number, metavar="NN", help="the lab you want to start, for example 05")
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.add_argument("--redeploy", action="store_true", help="deploy every earlier platform stack, not only missing ones")
    p.set_defaults(run=cmd_catchup)
    p = with_profile(sub.add_parser("solutions", help="list, or switch, which labs run on their worked answers"))
    p.add_argument("lab", nargs="?", type=lab_number, metavar="NN", help="a lab, for example 05")
    p.add_argument("state", nargs="?", choices=("on", "off"), help="on: use the worked answers; off: your own files")
    p.set_defaults(run=cmd_solutions)
    p = with_profile(sub.add_parser("open", help="print the site's address"))
    p.add_argument("--api", action="store_true", help="print the shared API's base URL instead")
    p.set_defaults(run=cmd_open)
    p = with_profile(sub.add_parser("cloudfront", help="may this account create CloudFront distributions? "
                                    "(creates and deletes a switched-off one)"))
    p.set_defaults(run=cmd_cloudfront)
    p = with_profile(sub.add_parser("off", help="destroy every deployed Session-* stack (both Regions), after "
                                    "each such lab's predestroy step"))
    p.add_argument("--dry-run", action="store_true", help="say what would be destroyed, change nothing")
    p.set_defaults(run=cmd_off)
    p = with_profile(sub.add_parser("teardown", help="delete everything: predestroy steps, off, lab cleanups, platform stacks (asks first)"))
    p.add_argument("--dry-run", action="store_true", help="print the plan, change nothing")
    p.set_defaults(run=cmd_teardown)
    p = with_profile(sub.add_parser("status", help="what is deployed and billing; exit 0 when nothing bills by the hour"))
    p.set_defaults(run=cmd_status)
    return parser


def main(argv=None) -> None:
    labkit.run_cli(build_parser(), argv)


if __name__ == "__main__":
    main()
