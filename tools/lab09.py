#!/usr/bin/env python3
"""lab09: lock down the scouting vault (KMS, Secrets Manager, WAF, GuardDuty, Config).

    python tools/lab09.py env                          export lines for the page's shell variables
    python tools/lab09.py reports                      write the four scouting reports (SSE-KMS by default)
    python tools/lab09.py check scouting|crossaccount|secret|waf|detectors|all
    python tools/lab09.py stages [--watch 600]         the league secret's versions and stages, and the cluster status
    python tools/lab09.py burst [--rps 5] [--seconds 90]
                                                       the noisy client: steady GETs at the corrections API
    python tools/lab09.py detectors preflight|off      is there already a recorder? / stop Lab 9's before destroy
    python tools/lab09.py volume create|delete|status  the unencrypted 1 GiB test volume
    python tools/lab09.py compliance [--wait 600]      what each Config rule says about the test volume
    python tools/lab09.py guardduty status|off [--any] the GuardDuty detector; off deletes only Lab 9's
    python tools/lab09.py catchup                      worked-answer by-hand steps (idempotent)
    python tools/lab09.py predestroy                   before a destroy: stop the recorder, delete the test volume
    python tools/lab09.py cleanup                      the test volume, Lab 9's recorder (stopped) and GuardDuty detector

What the tool reads: Courtside-Scouting's outputs, Session-Waf's and
Session-Detectors' outputs when they exist, and Lab 7's ``league/…`` parameters.
It never prints a secret value: ``stages`` shows version ids and stage labels,
and ``check secret`` proves the password works by running ``SELECT 1`` through
the Data API, which reads the secret itself.

``check crossaccount`` reads a report as the management account (profile
``default``), the same call as ``aws s3 cp … --profile default``.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gamesim  # noqa: E402
import labkit  # noqa: E402
from labkit import Checklist, ClientError, bold, dim, error_code, green, red, yellow  # noqa: E402

SCOUTING_STACK = "Courtside-Scouting"
WAF_STACK = "Session-Waf"
DETECTORS_STACK = "Session-Detectors"
REPORTS_PREFIX = "reports/"
PROBE_REPORT = "reports/falcons.txt"
LEAGUE_CLUSTER = "courtside-league"
RECORDER = "courtside-lab09"
MANAGED_RULE = "courtside-encrypted-volumes"
GUARD_RULE = "courtside-volume-encrypted"
VOLUME_NAME = "courtside-lab09-unencrypted"
VOLUME_AZ_SUFFIX = "a"
LAB_TAG = ("lab", "lab09")
WAKE_CODES = ("DatabaseResumingException", "DatabaseUnavailableException")
MAX_BURST_RPS = 20
MAX_BURST_SECONDS = 300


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


def scouting(session) -> dict:
    out = optional_outputs(session, SCOUTING_STACK)
    if out is None:
        labkit.die(f"{SCOUTING_STACK} is not deployed. Part 1 deploys it: "
                   f"(cd infra && npx cdk deploy {SCOUTING_STACK} --profile sandbox)")
    return out


def report_body(team_id: str) -> bytes:
    team = gamesim.TEAMS[team_id]
    lines = [f"Scouting report: {team['name']}", f"Arena: {team['arena']}", ""]
    for p in team["roster"][:5]:
        lines.append(f"  #{p['number']:<3} {p['name']:<22} {p['position']}")
    lines.append("")
    lines.append("League office only. Encrypted with alias/courtside-scouting.")
    return ("\n".join(lines) + "\n").encode()


# ---------------------------------------------------------------- env

def test_volume(session) -> Optional[dict]:
    """The test volume this lab creates, found by its Name tag, if it still exists."""
    vols = session.client("ec2").describe_volumes(Filters=[
        {"Name": "tag:Name", "Values": [VOLUME_NAME]},
        {"Name": "status", "Values": ["creating", "available", "in-use"]},
    ]).get("Volumes", [])
    return vols[0] if vols else None


def detector_ids(session) -> list:
    return session.client("guardduty").list_detectors().get("DetectorIds", [])


def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    cfg = labkit.load_config()
    out = optional_outputs(session, SCOUTING_STACK) or {}
    env = {
        "SCOUTING_BUCKET": out.get("ScoutingBucket"),
        "KEY_ID": out.get("KeyId"),
        "KEY_ARN": out.get("KeyArn"),
        "KEY_ALIAS": out.get("KeyAlias"),
        "MGMT_ACCOUNT": cfg["managementAccountId"],
        "SANDBOX_ACCOUNT": cfg["sandboxAccountId"],
        "LEAGUE_CLUSTER": LEAGUE_CLUSTER,
        "SECRET_ARN": labkit.platform_param(session, "league/secret-arn", default=None),
        "FILM_BUCKET": labkit.platform_param(session, "film/bucket", default=None),
    }
    waf = optional_outputs(session, WAF_STACK)
    if waf:
        env["CORRECTIONS_URL"] = waf.get("CorrectionsUrl")
        env["WEB_ACL_ARN"] = waf.get("WebAclArn")
    ids = detector_ids(session)
    if ids:
        env["DETECTOR_ID"] = ids[0]
    vol = test_volume(session)
    if vol:
        env["VOLUME_ID"] = vol["VolumeId"]
    labkit.print_env(env)
    return 0


# ---------------------------------------------------------------- reports

def write_reports(session, bucket: str) -> int:
    s3 = session.client("s3")
    for team_id in gamesim.TEAM_IDS:
        key = f"{REPORTS_PREFIX}{team_id}.txt"
        resp = s3.put_object(Bucket=bucket, Key=key, Body=report_body(team_id), ContentType="text/plain")
        print(f"  {green('wrote')}  s3://{bucket}/{key}  {dim(resp.get('ServerSideEncryption', '?'))}"
              f"{dim(', bucket key' if resp.get('BucketKeyEnabled') else '')}")
    return len(gamesim.TEAM_IDS)


def cmd_reports(args) -> int:
    session = labkit.session_from_args(args)
    bucket = scouting(session)["ScoutingBucket"]
    print(bold(f"Writing scouting reports to s3://{bucket}/{REPORTS_PREFIX}") +
          dim("  (no encryption header: the bucket's default, SSE-KMS, applies)"))
    write_reports(session, bucket)
    return 0


# ---------------------------------------------------------------- checks

def try_call(action) -> tuple:
    """``(True, result)``, or ``(False, "Code: message")`` for any AWS error (the message says which service refused)."""
    try:
        return True, action()
    except ClientError as err:
        details = err.response.get("Error", {})
        return False, f"{details.get('Code')}: {details.get('Message')}"


def check_scouting(session, board: Checklist) -> None:
    out = optional_outputs(session, SCOUTING_STACK)
    if not board.check(f"{SCOUTING_STACK} is deployed", out is not None,
                       hint=f"(cd infra && npx cdk deploy {SCOUTING_STACK} --profile sandbox)"):
        return
    kms = session.client("kms")
    meta = kms.describe_key(KeyId=out["KeyId"])["KeyMetadata"]
    board.check("The scouting key is a customer managed key and enabled",
                meta.get("KeyManager") == "CUSTOMER" and meta.get("KeyState") == "Enabled",
                f"{meta.get('KeyManager')}, {meta.get('KeyState')}",
                hint="PendingDeletion: cancel it with aws kms cancel-key-deletion, then enable-key.")
    rot = kms.get_key_rotation_status(KeyId=out["KeyId"])
    board.check("Automatic rotation is on", bool(rot.get("KeyRotationEnabled")),
                f"every {rot.get('RotationPeriodInDays')} days")
    s3 = session.client("s3")
    bucket = out["ScoutingBucket"]
    try:
        head = s3.head_object(Bucket=bucket, Key=PROBE_REPORT)
    except ClientError as err:
        board.fail(f"{PROBE_REPORT} exists", error_code(err), hint="python tools/lab09.py reports")
        return
    board.check(f"{PROBE_REPORT} is SSE-KMS with the scouting key and a bucket key",
                head.get("ServerSideEncryption") == "aws:kms" and head.get("SSEKMSKeyId") == out["KeyArn"]
                and bool(head.get("BucketKeyEnabled")),
                f"{head.get('ServerSideEncryption')}, bucket key {head.get('BucketKeyEnabled')}")
    # A LIST over plain HTTP, not a read of a report: S3 itself refuses GET and PUT of
    # an SSE-KMS object made without TLS, so probing an object would pass even with
    # no DenyInsecureTransport statement. Only the bucket policy refuses a list.
    plain = session.client("s3", use_ssl=False)
    ok, detail = labkit.attempt(lambda: plain.list_objects_v2(Bucket=bucket, Prefix=REPORTS_PREFIX, MaxKeys=1))
    board.expect("A signed request over plain HTTP is refused (aws:SecureTransport deny)", ok, False, detail)


def check_crossaccount(session, board: Checklist) -> None:
    bucket = scouting(session)["ScoutingBucket"]
    mgmt = labkit.management_session()
    s3 = mgmt.client("s3")
    ok, detail = try_call(lambda: s3.list_objects_v2(Bucket=bucket, Prefix=REPORTS_PREFIX))
    board.expect("The management account lists reports/ (bucket policy)", ok, True, detail)
    ok, detail = try_call(lambda: s3.get_object(Bucket=bucket, Key=PROBE_REPORT)["Body"].read())
    board.expect(f"The management account reads {PROBE_REPORT} (bucket policy and key policy)", ok, True,
                 str(detail)[:200],
                 hint="S3 let it in; KMS refused the decrypt. The key policy needs a statement for that account.")


def select_one(session) -> str:
    refs = {
        "resourceArn": labkit.platform_param(session, "league/cluster-arn"),
        "secretArn": labkit.platform_param(session, "league/secret-arn"),
        "database": labkit.platform_param(session, "league/database"),
    }
    rds_data = session.client("rds-data")
    deadline = time.monotonic() + 150
    while True:
        try:
            rds_data.execute_statement(sql="SELECT 1", **refs)
            return "SELECT 1 answered"
        except ClientError as err:
            if error_code(err) not in WAKE_CODES or time.monotonic() > deadline:
                raise
            print(dim(f"  waking the database ({error_code(err)}) …"), flush=True)
            time.sleep(5)


def check_secret(session, board: Checklist) -> None:
    arn = labkit.platform_param(session, "league/secret-arn")
    desc = session.client("secretsmanager").describe_secret(SecretId=arn)
    board.check("The league secret is owned by RDS", desc.get("OwningService") == "rds",
                f"OwningService {desc.get('OwningService')}, last rotated {desc.get('LastRotatedDate')}")
    current = [v for v, stages in (desc.get("VersionIdsToStages") or {}).items() if "AWSCURRENT" in stages]
    board.check("Exactly one version is AWSCURRENT", len(current) == 1, current[0][:8] + "…" if current else "none")
    ok, detail = try_call(lambda: select_one(session))
    board.expect("The Data API connects with the current password (SELECT 1)", ok, True, detail,
                 hint="If a rotation is still running, wait for the cluster to be available: python tools/lab09.py stages")


def check_waf(session, board: Checklist) -> None:
    out = optional_outputs(session, WAF_STACK)
    if not board.check(f"{WAF_STACK} is deployed", out is not None,
                       hint=f"(cd infra && npx cdk deploy {WAF_STACK} --profile sandbox)"):
        return
    waf = session.client("wafv2")
    arn = out["WebAclArn"]
    name, acl_id = arn.split("/")[-2], arn.split("/")[-1]
    acl = waf.get_web_acl(Name=name, Scope="REGIONAL", Id=acl_id)["WebACL"]
    rate = [r for r in acl.get("Rules", []) if "RateBasedStatement" in (r.get("Statement") or {})]
    board.check("The web ACL has a rate-based rule", bool(rate), ", ".join(r["Name"] for r in acl.get("Rules", [])) or "no rules",
                hint="Part 4: write it in infra/policies/lab09/waf-rules.json and deploy Session-Waf.")
    for r in rate:
        st = r["Statement"]["RateBasedStatement"]
        board.check(f"Rule {r['Name']} blocks by IP", "Block" in (r.get("Action") or {}) and st.get("AggregateKeyType") == "IP",
                    f"limit {st.get('Limit')} per {st.get('EvaluationWindowSec', 300)} s, action {', '.join(r.get('Action') or {})}")
    resources = waf.list_resources_for_web_acl(WebACLArn=arn, ResourceType="API_GATEWAY").get("ResourceArns", [])
    board.check("The web ACL is attached to the corrections API's stage", bool(resources), ", ".join(resources) or "none")


def compliance(session, rule: str, volume_id: str) -> Optional[str]:
    try:
        results = session.client("config").get_compliance_details_by_config_rule(
            ConfigRuleName=rule, ComplianceTypes=["COMPLIANT", "NON_COMPLIANT", "NOT_APPLICABLE"]).get("EvaluationResults", [])
    except ClientError as err:
        if error_code(err) == "NoSuchConfigRuleException":
            return "no such rule"
        raise
    for r in results:
        if r["EvaluationResultIdentifier"]["EvaluationResultQualifier"].get("ResourceId") == volume_id:
            return r.get("ComplianceType")
    return None


def check_detectors(session, board: Checklist) -> None:
    if not board.check(f"{DETECTORS_STACK} is deployed", optional_outputs(session, DETECTORS_STACK) is not None,
                       hint="Part 5 deploys it, after python tools/lab09.py detectors preflight"):
        return
    status = {s["name"]: s for s in session.client("config").describe_configuration_recorder_status(
        ConfigurationRecorderNames=[RECORDER]).get("ConfigurationRecordersStatus", [])}.get(RECORDER, {})
    board.check("The Config recorder is recording", bool(status.get("recording")),
                f"last status {status.get('lastStatus')}")
    vol = test_volume(session)
    if vol is None:
        board.note("No test volume: python tools/lab09.py volume create")
        return
    got = compliance(session, GUARD_RULE, vol["VolumeId"])
    hint = "Config records the volume, then evaluates: give it a few minutes (python tools/lab09.py compliance --wait 600)."
    if vol.get("Encrypted"):
        # EBS encryption by default is on: the volume could not be created unencrypted.
        board.check(f"{GUARD_RULE} calls the test volume compliant (EBS encryption by default made it encrypted)",
                    got == "COMPLIANT", f"{vol['VolumeId']}: {got or 'not evaluated yet'}", hint=hint)
        return
    board.check(f"{GUARD_RULE} flags the unencrypted test volume", got == "NON_COMPLIANT",
                f"{vol['VolumeId']}: {got or 'not evaluated yet'}", hint=hint)


def check_platform_tidy(session, board: Checklist) -> None:
    """What the lab may have left behind by hand, and what later labs rely on (Lab 6's archive)."""
    vol = test_volume(session)
    board.check("The unencrypted test volume is gone", vol is None, vol["VolumeId"] if vol else "",
                hint="python tools/lab09.py volume delete")
    film = labkit.platform_param(session, "film/bucket", default=None)
    if film:
        rules = session.client("s3").get_bucket_encryption(Bucket=film)["ServerSideEncryptionConfiguration"]["Rules"]
        algo = rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] if rules else None
        board.check("The film archive is back on SSE-S3 (Lab 6's replication relies on it)", algo == "AES256",
                    f"default encryption {algo}",
                    hint="Stretch X1's restore step: aws s3api put-bucket-encryption … AES256")


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    parts = {
        "scouting": ("Part 1 · the scouting vault", [check_scouting]),
        "crossaccount": ("Part 2 · the management account reads a report", [check_crossaccount]),
        "secret": ("Part 3 · the league password after rotation", [check_secret]),
        "waf": ("Part 4 · the web ACL", [check_waf]),
        "detectors": ("Part 5 · Config flags the test volume", [check_detectors]),
        "all": ("Lab 9 · the scouting vault is healthy",
                [check_scouting, check_crossaccount, check_secret, check_platform_tidy]),
    }
    title, checks = parts[args.part]
    board = Checklist(title)
    for fn in checks:
        fn(session, board)
    return board.finish()


# ---------------------------------------------------------------- secret stages

def stage_lines(session, arn: str) -> list:
    versions = session.client("secretsmanager").list_secret_version_ids(SecretId=arn).get("Versions", [])
    versions.sort(key=lambda v: v.get("CreatedDate") or 0, reverse=True)
    return [f"{v['VersionId'][:8]}…  {','.join(v.get('VersionStages') or ['(no stage)']):<24} "
            f"{dim(str(v.get('CreatedDate', ''))[:19])}" for v in versions]


def current_version(lines: list) -> Optional[str]:
    """The (shortened) version id carrying AWSCURRENT in ``stage_lines`` output."""
    return next((line.split()[0] for line in lines if "AWSCURRENT" in line), None)


def cluster_status(session) -> tuple:
    c = session.client("rds").describe_db_clusters(DBClusterIdentifier=LEAGUE_CLUSTER)["DBClusters"][0]
    return c.get("Status"), (c.get("MasterUserSecret") or {}).get("SecretStatus")


def cmd_stages(args) -> int:
    session = labkit.session_from_args(args)
    arn = labkit.platform_param(session, "league/secret-arn")
    print(bold(f"League secret {arn.split(':')[-1]}") + dim("  (version ids and stages only; never the value)"))
    deadline = time.monotonic() + min(args.watch, 900)
    last = None
    first_current = None
    while True:
        lines = stage_lines(session, arn)
        status, secret_status = cluster_status(session)
        snapshot = (tuple(lines), status, secret_status)
        if snapshot != last:
            print(f"{time.strftime('%H:%M:%S')}  cluster {status}, secret {secret_status}")
            for line in lines:
                print(f"    {line}")
            last = snapshot
        if args.watch <= 0:
            return 0
        if time.monotonic() > deadline:
            if args.until_done:
                print(yellow("Still not finished") + f" after {min(args.watch, 900)} s. Run the same command again; "
                      "check the cluster's Events in the RDS console if the status does not move.")
                return 1
            return 0
        if first_current is None:
            first_current = current_version(lines)
        if (args.until_done and status == "available" and secret_status == "active"
                and current_version(lines) not in (None, first_current)):
            print(green("Rotation finished: the cluster is available and the secret active."))
            return 0
        time.sleep(10)


# ---------------------------------------------------------------- burst

def cmd_burst(args) -> int:
    session = labkit.session_from_args(args)
    out = optional_outputs(session, WAF_STACK)
    if out is None:
        labkit.die(f"{WAF_STACK} is not deployed. Part 4 deploys it.")
    rps = min(args.rps, MAX_BURST_RPS)
    seconds = min(args.seconds, MAX_BURST_SECONDS)
    print(bold(f"The noisy client: {rps:g} requests a second for {seconds} s, from this machine's IP"))
    print(dim("  a red line is a second with refused requests; 403 is WAF's block"))
    result = labkit.run_load(out["CorrectionsUrl"], rps=rps, duration=seconds, concurrency=4,
                             headers={"User-Agent": "courtside-lab09-noisy-client"})
    blocked = result.status_counts.get(403, 0)
    first = next((t["second"] for t in result.timeline if t["errors"]), None)
    if blocked:
        print(yellow(f"{blocked} request(s) answered 403") + dim(f"  (first in second {first})"))
    else:
        print(green("Every request got through.") + dim("  Nothing in the web ACL limited this client. If you have "
              "just deployed a rate-based rule, give WAF about 30 s to apply it and run the burst again."))
    return 0


# ---------------------------------------------------------------- Config

def stop_recorder(session) -> None:
    """Stop Lab 9's recorder, so that ``cdk destroy Session-Detectors`` can delete the delivery channel.

    AWS Config refuses to delete the last delivery channel while a recorder is running,
    and CloudFormation deletes the channel before the recorder it depends on.
    """
    cfg = session.client("config")
    status = {s["name"]: s for s in cfg.describe_configuration_recorder_status().get(
        "ConfigurationRecordersStatus", [])}.get(RECORDER)
    if status is None:
        print(green("Nothing to do: ") + f"there is no recorder named {RECORDER}.")
    elif not status.get("recording"):
        print(green("Already stopped: ") + RECORDER)
    else:
        cfg.stop_configuration_recorder(ConfigurationRecorderName=RECORDER)
        print(green("Stopped ") + RECORDER + dim("  (cdk destroy Session-Detectors can now delete it)"))


def cmd_detectors(args) -> int:
    session = labkit.session_from_args(args)
    if args.action == "off":
        stop_recorder(session)
        return 0
    cfg = session.client("config")
    print(bold("Can Session-Detectors create a Config recorder in this Region?"))
    recorders = [r for r in cfg.describe_configuration_recorders().get("ConfigurationRecorders", [])
                 if not r.get("servicePrincipal")]
    channels = cfg.describe_delivery_channels().get("DeliveryChannels", [])
    others = [r["name"] for r in recorders if r["name"] != RECORDER]
    other_channels = [c["name"] for c in channels if c["name"] != RECORDER]
    ebs = session.client("ec2").get_ebs_encryption_by_default().get("EbsEncryptionByDefault")
    if ebs:
        print(yellow("NOTE") + "  EBS encryption by default is ON in this Region: every new volume is encrypted, "
              "so the test volume will be too and both rules will call it compliant. "
              "Read Part 5's results as a description, or see the page for the choice.")
    if others or other_channels:
        print(red("STOP") + f"  This account already has a Config recorder ({', '.join(others) or '-'}) "
              f"or delivery channel ({', '.join(other_channels) or '-'}) here. An account has one per Region.")
        print("  Do not deploy Session-Detectors. If you made it yourself and do not need it, remove it first:")
        for name in other_channels:
            print(f"    aws configservice delete-delivery-channel --delivery-channel-name {name} --profile sandbox")
        for name in others:
            print(f"    aws configservice stop-configuration-recorder --configuration-recorder-name {name} --profile sandbox")
            print(f"    aws configservice delete-configuration-recorder --configuration-recorder-name {name} --profile sandbox")
        print("  If someone else relies on it, leave it and read Part 5 without deploying.")
        return 1
    print(green("Clear.") + " No other recorder or delivery channel: deploy Session-Detectors.")
    return 0


def cmd_volume(args) -> int:
    session = labkit.session_from_args(args)
    ec2 = session.client("ec2")
    vol = test_volume(session)
    if args.action == "status":
        print(f"{vol['VolumeId']}  {vol['State']}  {vol['Size']} GiB  encrypted {vol['Encrypted']}" if vol else "No test volume.")
        return 0
    if args.action == "delete":
        if vol is None:
            print(green("Nothing to do: ") + "there is no test volume.")
            return 0
        ec2.delete_volume(VolumeId=vol["VolumeId"])
        print(green("Deleted ") + vol["VolumeId"])
        return 0
    if vol is not None:
        print(green("Already there: ") + f"{vol['VolumeId']} ({vol['State']}, encrypted {vol['Encrypted']})")
        return 0
    region = getattr(session, "region_name", None) or labkit.HOME_REGION
    by_default = bool(ec2.get_ebs_encryption_by_default().get("EbsEncryptionByDefault"))
    tags = [{"Key": "Name", "Value": VOLUME_NAME}, {"Key": labkit.PROJECT_TAG[0], "Value": labkit.PROJECT_TAG[1]},
            {"Key": LAB_TAG[0], "Value": LAB_TAG[1]}, {"Key": "billing", "Value": "session"}]
    # With EBS encryption by default on, an unencrypted volume cannot be made, so do not ask for one.
    request = dict(AvailabilityZone=region + VOLUME_AZ_SUFFIX, Size=1, VolumeType="gp3",
                   TagSpecifications=[{"ResourceType": "volume", "Tags": tags}])
    if not by_default:
        request["Encrypted"] = False
    made = ec2.create_volume(**request)
    print(green("Created ") + f"{made['VolumeId']}  1 GiB gp3 in {region}{VOLUME_AZ_SUFFIX}, never attached, "
          f"encrypted {made.get('Encrypted')}")
    if made.get("Encrypted"):
        print(yellow("NOTE") + "  It came out encrypted anyway: EBS encryption by default is on in this Region.")
    return 0


def cmd_compliance(args) -> int:
    session = labkit.session_from_args(args)
    vol = test_volume(session)
    if vol is None:
        labkit.die("No test volume. Create it: python tools/lab09.py volume create")
    vid = vol["VolumeId"]
    deadline = time.monotonic() + min(args.wait, 900)
    print(bold(f"What each rule says about {vid}") + dim(f"  (checking every 20 s for up to {min(args.wait, 900)} s)"))
    while True:
        managed, guard = compliance(session, MANAGED_RULE, vid), compliance(session, GUARD_RULE, vid)
        print(f"  {time.strftime('%H:%M:%S')}  {MANAGED_RULE}: {managed or 'no result'}   "
              f"{GUARD_RULE}: {guard or 'no result'}", flush=True)
        if guard or time.monotonic() > deadline:
            return 0
        time.sleep(20)


# ---------------------------------------------------------------- GuardDuty

def lab_detectors(session) -> list:
    gd = session.client("guardduty")
    return [d for d in detector_ids(session) if (gd.get_detector(DetectorId=d).get("Tags") or {}).get(LAB_TAG[0]) == LAB_TAG[1]]


def cmd_guardduty(args) -> int:
    session = labkit.session_from_args(args)
    gd = session.client("guardduty")
    ids = detector_ids(session)
    mine = lab_detectors(session)
    if args.action == "status":
        if not ids:
            print("GuardDuty is off in this Region (no detector).")
        for d in ids:
            det = gd.get_detector(DetectorId=d)
            who = "created by Lab 9" if d in mine else "not created by Lab 9"
            print(f"{d}  {det.get('Status')}  {dim(who)}")
        return 0
    targets = ids if args.any else mine
    if not targets:
        print(green("Nothing to do: ") + ("no detector." if not ids else
              "the detector here was not created by Lab 9; add --any to delete it anyway."))
        return 0
    for d in targets:
        gd.delete_detector(DetectorId=d)
        print(green("Deleted detector ") + d + dim("  (GuardDuty is off in this Region; its findings are gone)"))
    return 0


# ---------------------------------------------------------------- catchup and cleanup

def restore_film_encryption(session) -> None:
    film = labkit.platform_param(session, "film/bucket", default=None)
    if not film:
        return
    s3 = session.client("s3")
    rules = s3.get_bucket_encryption(Bucket=film)["ServerSideEncryptionConfiguration"]["Rules"]
    algo = rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] if rules else None
    if algo == "AES256":
        print(green("The film archive is on SSE-S3."))
        return
    s3.put_bucket_encryption(Bucket=film, ServerSideEncryptionConfiguration={
        "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]})
    print(green("Put the film archive back on SSE-S3") + dim(f"  (was {algo}); run python tools/lab06.py catchup next"))


def cmd_catchup(args) -> int:
    """Later labs rely on the scouting vault holding its reports, and on Lab 6's archive being back on SSE-S3."""
    session = labkit.session_from_args(args)
    print(bold("Lab 9 catch-up: the scouting reports, and the film archive on SSE-S3"))
    write_reports(session, scouting(session)["ScoutingBucket"])
    restore_film_encryption(session)
    print(dim("  Nothing else is by hand and kept: the key policy statement comes from the stack "
              "(catch-up deploys it with the worked answers), and the rotation, WAF, GuardDuty and Config parts leave nothing behind."))
    print(green("Done."))
    return 0


def cmd_predestroy(args) -> int:
    """Make Session-Detectors safe to destroy (stop its recorder) and delete the hand-made test volume.

    Idempotent and quiet when nothing is there. ``courtside.py off`` and ``teardown`` run it before
    they destroy Lab 9's stacks. It leaves the KMS key, the reports and the GuardDuty detector alone.
    """
    session = labkit.session_from_args(args)
    print(bold("Lab 9 before destroy: stop the Config recorder, delete the test volume"))
    stop_recorder(session)
    args.action = "delete"
    cmd_volume(args)
    return 0


def cmd_cleanup(args) -> int:
    session = labkit.session_from_args(args)
    print(bold("Lab 9 cleanup: what was made outside CloudFormation"))
    args.action = "delete"
    cmd_volume(args)
    stop_recorder(session)
    args.action, args.any = "off", False
    cmd_guardduty(args)
    print(dim("  The KMS key is deleted by cdk destroy Courtside-Scouting after a 7-day waiting period."))
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab09.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("reports", help="write the four scouting reports"))
    p.set_defaults(run=cmd_reports)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["scouting", "crossaccount", "secret", "waf", "detectors", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("stages", help="the league secret's versions and stages"))
    p.add_argument("--watch", type=int, default=0, help="keep watching for this many seconds (max 900)")
    p.add_argument("--until-done", action="store_true", help="stop once a new version is AWSCURRENT and the cluster is available")
    p.set_defaults(run=cmd_stages)

    p = labkit.add_common_args(sub.add_parser("burst", help="the noisy client"))
    p.add_argument("--rps", type=float, default=5, help=f"requests per second (max {MAX_BURST_RPS})")
    p.add_argument("--seconds", type=int, default=90, help=f"how long (max {MAX_BURST_SECONDS})")
    p.set_defaults(run=cmd_burst)

    p = labkit.add_common_args(sub.add_parser("detectors", help="preflight: can Session-Detectors be deployed here? "
                                              "off: stop its recorder before cdk destroy"))
    p.add_argument("action", choices=["preflight", "off"])
    p.set_defaults(run=cmd_detectors)

    p = labkit.add_common_args(sub.add_parser("volume", help="the unencrypted test volume"))
    p.add_argument("action", choices=["create", "delete", "status"])
    p.set_defaults(run=cmd_volume)

    p = labkit.add_common_args(sub.add_parser("compliance", help="what each Config rule says about the test volume"))
    p.add_argument("--wait", type=int, default=600, help="keep checking for up to this many seconds (max 900)")
    p.set_defaults(run=cmd_compliance)

    p = labkit.add_common_args(sub.add_parser("guardduty", help="the GuardDuty detector"))
    p.add_argument("action", choices=["status", "off"])
    p.add_argument("--any", action="store_true", help="off: delete the detector even if Lab 9 did not create it")
    p.set_defaults(run=cmd_guardduty)

    p = labkit.add_common_args(sub.add_parser("catchup", help="worked-answer by-hand steps (idempotent)"))
    p.set_defaults(run=cmd_catchup)

    p = labkit.add_common_args(sub.add_parser("predestroy", help="before destroying Session-Detectors: stop its "
                                              "recorder and delete the test volume (idempotent)"))
    p.set_defaults(run=cmd_predestroy)

    p = labkit.add_common_args(sub.add_parser("cleanup", help="the test volume and Lab 9's GuardDuty detector"))
    p.set_defaults(run=cmd_cleanup)
    return parser


if __name__ == "__main__":
    labkit.run_cli(build_parser())
