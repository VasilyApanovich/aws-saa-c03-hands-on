"""courtside: init (shared with the referee), doctor, the manifest-driven ready/catchup/off/teardown, and status."""

import argparse
import io
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

import courtside
import labkit
from conftest import FakeSession, stubbed_client

MGMT, SANDBOX = "111111111111", "222222222222"


def _mgmt(identity_of, master=MGMT):
    session = identity_of(MGMT)
    session.stub("organizations").add_response("describe_organization", {"Organization": {
        "Id": "o-exampleorgid", "MasterAccountId": master, "Arn": "arn:aws:organizations::1:organization/o-x"}})
    return session


# ---------------------------------------------------------------- init

def test_init_writes_config_and_keeps_external_id(tmp_path, monkeypatch, identity_of, capsys):
    path = tmp_path / "lab.config.json"
    path.write_text(json.dumps({"auditorExternalId": "courtside-audit-keepme", "solutionsFor": ["lab05"]}))
    monkeypatch.setattr(courtside, "CONFIG_PATH", path)
    monkeypatch.setattr(labkit, "CONFIG_PATH", path)
    sessions = {"default": _mgmt(identity_of), "sandbox": identity_of(SANDBOX)}
    monkeypatch.setattr(labkit, "profile_session", lambda profile, region=None: sessions[profile])
    args = argparse.Namespace(mgmt_profile="default", sandbox_profile="sandbox")
    assert courtside.cmd_init(args) == 0
    config = json.loads(path.read_text())
    assert config == {"managementAccountId": MGMT, "sandboxAccountId": SANDBOX, "region": "us-west-2",
                      "auditorExternalId": "courtside-audit-keepme", "managementProfile": "default",
                      "sandboxProfile": "sandbox", "solutionsFor": ["lab05"]}
    assert "Wrote infra/lab.config.json" in capsys.readouterr().out


def test_init_generates_an_external_id(identity_of):
    config = courtside.build_config(_mgmt(identity_of), identity_of(SANDBOX), "default", "sandbox", {})
    assert config["auditorExternalId"].startswith("courtside-audit-") and len(config["auditorExternalId"]) == 28


def test_init_refuses_a_member_account_as_management(identity_of):
    with pytest.raises(SystemExit):
        courtside.build_config(_mgmt(identity_of, master="999999999999"), identity_of(SANDBOX), "default", "sandbox", {})


def test_init_refuses_the_same_account_twice(identity_of):
    with pytest.raises(SystemExit):
        courtside.build_config(_mgmt(identity_of), identity_of(MGMT), "default", "sandbox", {})


def test_referee_init_uses_the_shared_implementation(monkeypatch):
    import referee
    seen = []
    monkeypatch.setattr(courtside, "cmd_init", lambda args: seen.append(args) or 0)
    assert referee.cmd_init("args") == 0 and seen == ["args"]


# ---------------------------------------------------------------- doctor

def test_profiles_are_read_and_checked(tmp_path):
    cfg = tmp_path / "config"
    cfg.write_text("[default]\nsso_session = personal\nregion = us-west-2\n\n"
                   "[profile sandbox]\nsso_session = personal\nsso_account_id = 222222222222\n\n"
                   "[sso-session personal]\nsso_start_url = https://example.awsapps.com/start\n")
    profiles = courtside.read_profiles(cfg)
    assert set(profiles) == {"default", "sandbox"}
    assert courtside.check_profile("default", profiles, "management").ok
    missing_region = courtside.check_profile("sandbox", profiles, "sandbox")
    assert not missing_region.ok and "aws configure set region" in missing_region.fix
    assert not courtside.check_profile("nope", profiles, "sandbox").ok


def test_doctor_reports_fixes(monkeypatch):
    def fake_run(cmd, cwd=None, timeout=60):
        return {"node": (0, "v22.11.0"), "npx": (0, "2.1000.0 (build abc)"), "aws": (0, "aws-cli/1.33.0 Python/3"),
                "session-manager-plugin": (127, "not found")}[cmd[0]]
    findings = {f.name: f for f in courtside.doctor_findings(run=fake_run, profiles={})}
    assert findings["Node.js 20 or later"].ok
    assert not findings["AWS CLI v2"].ok and "v2" in findings["AWS CLI v2"].fix
    assert findings["Session Manager plugin (optional, Lab 2)"].ok is None
    assert not findings['AWS CLI profile "sandbox" (sandbox)'].ok


# ---------------------------------------------------------------- manifest, ready, catchup, off, teardown

MANIFEST = courtside.normalise_manifest({
    "lab00": {"stacks": [{"id": "Courtside-Scores", "region": "us-west-2", "kind": "platform"},
                         {"id": "Courtside-SiteV0", "region": "us-west-2", "kind": "platform"}], "faults": ["bpa-on"]},
    "lab02": {"stacks": [{"id": "Courtside-Network", "region": "us-west-2", "kind": "platform"},
                         {"id": "Session-Nat", "region": "us-west-2", "kind": "session"}], "faults": [], "retires": []},
    "lab06": {"stacks": [{"id": "Courtside-Film", "region": "us-west-2"},
                         {"id": "Courtside-FilmReplica", "region": "us-east-1"}], "faults": [], "retires": []},
    "lab08": {"stacks": [{"id": "Courtside-Edge", "region": "us-east-1"}, {"id": "Session-Dns", "region": "us-west-2"}],
              "faults": [], "retires": ["Courtside-SiteV0"]},
})
W, E = "us-west-2", "us-east-1"


def test_manifest_is_normalised_and_read_through_the_injected_runner():
    assert MANIFEST["lab00"]["retires"] == []
    assert MANIFEST["lab06"]["stacks"][1] == {"id": "Courtside-FilmReplica", "region": E, "kind": "platform"}
    assert MANIFEST["lab08"]["stacks"][1]["kind"] == "session"
    seen = []

    def capture(cmd, cwd, timeout=300):
        seen.append((cmd, cwd.name))
        return 0, json.dumps({"lab02": {"stacks": [{"id": "Session-Nat", "region": W}]}}), ""
    assert courtside.load_manifest(capture)["lab02"]["stacks"][0]["kind"] == "session"
    assert seen == [(["npx", "tsx", "scripts/manifest.ts"], "infra")]
    with pytest.raises(SystemExit):
        courtside.load_manifest(lambda cmd, cwd, timeout=300: (1, "", "Error: boom"))


def test_lab_numbers():
    assert courtside.lab_number("05") == courtside.lab_number("lab05") == courtside.lab_number(5) == 5
    with pytest.raises(argparse.ArgumentTypeError):
        courtside.lab_number("five")


def test_expected_platform_skips_retired_and_session_stacks():
    ids = lambda nn: [s["id"] for _, s in courtside.expected_platform(MANIFEST, nn)]  # noqa: E731
    assert ids(0) == []
    assert ids(3) == ["Courtside-Scores", "Courtside-SiteV0", "Courtside-Network"]
    assert ids(8) == ["Courtside-Scores", "Courtside-SiteV0", "Courtside-Network", "Courtside-Film", "Courtside-FilmReplica"]
    assert "Courtside-SiteV0" not in ids(9) and "Courtside-Edge" in ids(9)


def test_readiness_flags_missing_and_failed_stacks():
    states = {(W, "Courtside-Scores"): "UPDATE_COMPLETE", (W, "Courtside-SiteV0"): "ROLLBACK_COMPLETE",
              (E, "Courtside-Network"): "CREATE_COMPLETE"}  # right name, wrong Region
    rows, problems = courtside.readiness(MANIFEST, 3, states)
    assert len(rows) == 3
    assert [(p[1], p[3]) for p in problems] == [("Courtside-SiteV0", "ROLLBACK_COMPLETE"), ("Courtside-Network", "missing")]


def _ready_env(monkeypatch, states, config=True):
    monkeypatch.setattr(courtside, "lab_tool", lambda lab: None)
    if config:
        monkeypatch.setattr(labkit, "load_config", lambda required=True, path=None: {"sandboxAccountId": SANDBOX})
    monkeypatch.setattr(courtside, "load_manifest", lambda: MANIFEST)
    monkeypatch.setattr(courtside, "sandbox_clients", lambda cfg, profile=None: None)
    monkeypatch.setattr(courtside, "stack_states", lambda client_for, regions=None: states)


def test_cmd_ready_prints_catchup_and_warns_about_sessions(monkeypatch, capsys):
    _ready_env(monkeypatch, {(W, "Courtside-Scores"): "CREATE_COMPLETE", (W, "Session-Nat"): "CREATE_COMPLETE"})
    assert courtside.cmd_ready(argparse.Namespace(lab=3, profile=None)) == 1
    out = capsys.readouterr().out
    assert "python tools/courtside.py catchup 03" in out and "Session-Nat" in out and "courtside.py off" in out
    _ready_env(monkeypatch, {(W, s): "CREATE_COMPLETE" for s in ("Courtside-Scores", "Courtside-SiteV0")})
    assert courtside.cmd_ready(argparse.Namespace(lab=2, profile=None)) == 0


def test_catchup_plan_deploys_missing_platform_stacks_then_lab_tools():
    states = {(W, "Courtside-Scores"): "CREATE_COMPLETE", (W, "Courtside-SiteV0"): "CREATE_COMPLETE"}
    tools = {"lab02": Path("lab02.py"), "lab06": Path("lab06.py")}
    steps = courtside.catchup_plan(MANIFEST, 9, states, "sandbox", tool_for=tools.get)
    shown = [courtside._shown(s) for s in steps]
    assert shown == [
        "(cd infra && npx cdk deploy Courtside-Network --profile sandbox -c solutions=true --require-approval never)",
        "python tools/lab02.py catchup",
        "(cd infra && npx cdk deploy Courtside-Film Courtside-FilmReplica --profile sandbox -c solutions=true --require-approval never)",
        "python tools/lab06.py catchup",
        "(cd infra && npx cdk deploy Courtside-Edge --profile sandbox -c solutions=true --require-approval never)",
    ]
    assert not any("Session-" in s for s in shown)
    redeploy = courtside.catchup_plan(MANIFEST, 1, states, "sandbox", redeploy=True, tool_for=lambda lab: None)
    assert [s.cmd[3:5] for s in redeploy] == [["Courtside-Scores", "Courtside-SiteV0"]]


def test_run_plan_stops_at_the_first_failure(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: ran.append(cmd) or (3 if "lab02.py" in " ".join(cmd) else 0))
    steps = courtside.catchup_plan(MANIFEST, 9, {}, "sandbox", tool_for={"lab02": Path("lab02.py")}.get)
    assert courtside.run_plan(steps, dry_run=False, resume_hint="python tools/courtside.py catchup 09") == 1
    assert len(ran) == 3  # lab00 deploy, lab02 deploy, lab02 tool (failed); nothing after
    out = capsys.readouterr().out
    assert "Stopped at step 3 (lab02" in out and "catchup 09" in out
    ran.clear()
    assert courtside.run_plan(steps, dry_run=True, resume_hint="") == 0 and ran == []


def test_off_destroys_only_session_stacks():
    states = {(W, "Session-Nat"): "CREATE_COMPLETE", (E, "Session-Waf"): "UPDATE_COMPLETE",
              (W, "Courtside-Scores"): "CREATE_COMPLETE", (W, "CDKToolkit"): "CREATE_COMPLETE"}
    [step] = courtside.off_steps(states, "sandbox")
    assert step.cmd == ["npx", "cdk", "destroy", "Session-Nat", "Session-Waf", "--profile", "sandbox", "--force"]
    assert courtside.off_steps({(W, "Courtside-Scores"): "CREATE_COMPLETE"}, "sandbox") == []


def test_teardown_plan_order_and_confirmation(monkeypatch, capsys):
    states = {(W, "Session-Nat"): "CREATE_COMPLETE", (W, "Courtside-Scores"): "CREATE_COMPLETE",
              (W, "Courtside-Network"): "CREATE_COMPLETE", (E, "Courtside-Edge"): "CREATE_COMPLETE",
              (W, "Courtside-Old"): "CREATE_COMPLETE"}
    tools = {"lab06": Path("lab06.py"), "lab00": Path("lab00.py")}
    steps = courtside.teardown_plan(MANIFEST, states, "sandbox", tool_for=tools.get, offers=lambda tool, cmd: cmd == "cleanup")
    assert [s.what for s in steps] == ["switch off Session-Nat", "cleanup", "cleanup", "destroy Courtside-Edge",
                                       "destroy Courtside-Network", "destroy Courtside-Scores"]
    assert [s.lab for s in steps[1:3]] == ["lab06", "lab00"]

    _ready_env(monkeypatch, states)
    monkeypatch.setattr(courtside, "lab_tool", lambda lab: None)  # ignore tools/labNN.py files on disk
    ran = []
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: ran.append(cmd) or 0)
    args = argparse.Namespace(dry_run=False, profile=None)
    assert courtside.cmd_teardown(args, ask=lambda prompt: "yes") == 1 and ran == []
    assert courtside.cmd_teardown(args, ask=lambda prompt: "teardown") == 0 and len(ran) == 4
    assert "Courtside-Old" in capsys.readouterr().out


# ---------------------------------------------------------------- status

EMPTY = {
    ("cloudformation", "list_stacks"): {"StackSummaries": []},
    ("resourcegroupstaggingapi", "get_resources"): {"ResourceTagMappingList": []},
    ("ec2", "describe_nat_gateways"): {"NatGateways": []},
    ("ec2", "describe_addresses"): {"Addresses": []},
    ("elbv2", "describe_load_balancers"): {"LoadBalancers": []},
    ("ec2", "describe_instances"): {"Reservations": []},
    ("ec2", "describe_volumes"): {"Volumes": []},
    ("ec2", "describe_vpc_endpoints"): {"VpcEndpoints": []},
    ("ecs", "list_clusters"): {"clusterArns": []},
    ("rds", "describe_db_clusters"): {"DBClusters": []},
    ("rds", "describe_db_instances"): {"DBInstances": []},
    ("rds", "describe_db_proxies"): {"DBProxies": []},
    ("rds", "describe_db_snapshots"): {"DBSnapshots": []},
    ("rds", "describe_db_cluster_snapshots"): {"DBClusterSnapshots": []},
    ("elasticache", "describe_serverless_caches"): {"ServerlessCaches": []},
    ("elasticache", "describe_cache_clusters"): {"CacheClusters": []},
    ("kinesis", "list_streams"): {"StreamNames": [], "HasMoreStreams": False},
    ("kms", "list_keys"): {"Keys": []},
    ("wafv2", "list_web_acls"): {"WebACLs": []},
    ("secretsmanager", "list_secrets"): {"SecretList": []},
    ("guardduty", "list_detectors"): {"DetectorIds": []},
    ("config", "describe_configuration_recorder_status"): {"ConfigurationRecordersStatus": []},
    ("dynamodb", "list_tables"): {"TableNames": []},
    # Two calls: composite alarms, then metric alarms. A list queues one response per call.
    ("cloudwatch", "describe_alarms"): [{"CompositeAlarms": []}, {"MetricAlarms": []}],
}
GLOBAL = {
    ("route53", "list_hosted_zones"): {"HostedZones": [], "Marker": "", "IsTruncated": False, "MaxItems": "100"},
    ("route53", "list_health_checks"): {"HealthChecks": [], "Marker": "", "IsTruncated": False, "MaxItems": "100"},
}


class Clients:
    """client_for(service, region) backed by Stubbers, with per-call overrides and errors."""

    def __init__(self, regions, overrides=None, errors=None, extra=None):
        self.clients, self.stubbers = {}, {}
        overrides, errors, extra = overrides or {}, errors or {}, extra or {}
        for region in regions:
            for (service, op), response in EMPTY.items():
                key = (region, service, op)
                responses = overrides.get(key, response)
                for i, one in enumerate(responses if isinstance(responses, list) else [responses]):
                    self._queue(service, op, region, one, errors.get(key) if i == 0 else None)
                for more_op, more in extra.get(key, []):
                    self._queue(service, more_op, region, more, None)
            if region == E:
                self._queue("wafv2", "list_web_acls", region, {"WebACLs": []}, None)
        global_region = E if E in regions else regions[0]
        for (service, op), response in GLOBAL.items():
            self._queue(service, op, global_region, overrides.get(("global", service, op), response), None)

    def _queue(self, service, op, region, response, error):
        key = (service, region)
        if key not in self.clients:
            self.clients[key], self.stubbers[key] = stubbed_client(service, region)
        if error:
            self.stubbers[key].add_client_error(op, error, "nope")
        else:
            self.stubbers[key].add_response(op, response)

    def __call__(self, service, region):
        return self.clients[(service, region)]

    def assert_done(self):
        for s in self.stubbers.values():
            s.assert_no_pending_responses()


NOW = datetime(2026, 11, 16, tzinfo=timezone.utc)


def _stacks(*pairs):
    return {"StackSummaries": [{"StackName": n, "StackStatus": st, "CreationTime": NOW} for n, st in pairs]}


def test_status_platform_only_exits_zero():
    overrides = {
        (W, "cloudformation", "list_stacks"): _stacks(("Courtside-Scores", "UPDATE_COMPLETE"), ("CDKToolkit", "CREATE_COMPLETE")),
        (W, "secretsmanager", "list_secrets"): {"SecretList": [{"Name": "courtside-league-admin"}]},
        (W, "resourcegroupstaggingapi", "get_resources"): {"ResourceTagMappingList": [
            {"ResourceARN": "arn:aws:dynamodb:us-west-2:222222222222:table/scores", "Tags": [
                {"Key": "project", "Value": "courtside"}, {"Key": "lab", "Value": "lab00"},
                {"Key": "billing", "Value": "always-on"}]}]},
    }
    clients = Clients([W, E], overrides)
    result = courtside.sweep(clients)
    clients.assert_done()
    assert result.platform == [(W, "Courtside-Scores", "UPDATE_COMPLETE")] and not result.sessions
    assert result.clean and not result.skipped
    out = io.StringIO()
    assert courtside.print_sweep(result, SANDBOX, out=out) == 0
    text = out.getvalue()
    assert "always on" in text and "Has a monthly fee" in text and "always-on 1" in text


def test_status_session_stack_and_hourly_resources_fail_it():
    overrides = {
        (W, "cloudformation", "list_stacks"): _stacks(("Courtside-Network", "CREATE_COMPLETE"), ("Session-Nat", "CREATE_COMPLETE"),
                                                       ("Session-Old", "DELETE_COMPLETE")),
        (W, "ec2", "describe_nat_gateways"): {"NatGateways": [
            {"NatGatewayId": "nat-0abc", "State": "available", "Tags": [{"Key": "lab", "Value": "lab02"}]}]},
        (W, "ecs", "list_clusters"): {"clusterArns": ["arn:aws:ecs:us-west-2:222222222222:cluster/arena"]},
        (W, "rds", "describe_db_clusters"): {"DBClusters": [
            {"DBClusterIdentifier": "league", "Engine": "aurora-postgresql", "Status": "available",
             "ServerlessV2ScalingConfiguration": {"MinCapacity": 0.0, "MaxCapacity": 2.0}}]},
        (W, "rds", "describe_db_instances"): {"DBInstances": [
            {"DBInstanceIdentifier": "league-writer", "DBInstanceClass": "db.serverless", "DBInstanceStatus": "available",
             "DBClusterIdentifier": "league"},
            {"DBInstanceIdentifier": "vault-db", "DBInstanceClass": "db.t4g.micro", "DBInstanceStatus": "available"}]},
        ("global", "route53", "list_hosted_zones"): {"HostedZones": [
            {"Id": "/hostedzone/Z1", "Name": "courtside.internal.", "CallerReference": "x", "Config": {"PrivateZone": True}}],
            "Marker": "", "IsTruncated": False, "MaxItems": "100"},
    }
    extra = {(W, "ecs", "list_clusters"): [
        ("list_services", {"serviceArns": ["arn:aws:ecs:us-west-2:222222222222:service/arena/stats"]}),
        ("describe_services", {"services": [{"serviceName": "stats", "status": "ACTIVE", "desiredCount": 2, "runningCount": 2}]})]}
    errors = {(W, "guardduty", "list_detectors"): "AccessDeniedException",
              (W, "elasticache", "describe_serverless_caches"): "OptInRequired"}
    clients = Clients([W], overrides, errors, extra)
    clients.stubbers[("elasticache", W)]._queue.pop()  # describe_cache_clusters is never reached
    result = courtside.sweep(clients, regions=(W,))
    clients.assert_done()

    assert result.sessions == [(W, "Session-Nat", "CREATE_COMPLETE")]
    hourly = {i.name: i.service for i in result.hourly}
    assert hourly == {"nat-0abc": "NAT gateway", "stats": "ECS/Fargate service", "vault-db": "Database capacity",
                      "courtside.internal.": "Route 53 hosted zone"}
    paused = next(i for i in result.items if i.name == "league-writer")
    assert paused.billing == "info"
    assert {s[1] for s in result.skipped} == {"guardduty", "elasticache"}
    out = io.StringIO()
    assert courtside.print_sweep(result, SANDBOX, out=out) == 1
    text = out.getvalue()
    assert "Switch off when the sitting ends" in text and "access denied (AccessDeniedException)" in text


def test_status_session_stack_alone_fails_and_pending_key_does_not():
    overrides = {(W, "cloudformation", "list_stacks"): _stacks(("Session-Dns", "CREATE_COMPLETE")),
                 (W, "kms", "list_keys"): {"Keys": [{"KeyId": "k-1"}]}}
    extra = {(W, "kms", "list_keys"): [("describe_key", {"KeyMetadata": {
        "KeyId": "k-1", "KeyManager": "CUSTOMER", "KeyState": "PendingDeletion", "DeletionDate": NOW}})]}
    result = courtside.sweep(Clients([W], overrides, extra=extra), regions=(W,))
    assert not result.hourly and not result.clean
    assert next(i for i in result.items if i.name == "k-1").billing == "info"


def test_status_expired_sign_in_stops_the_sweep():
    clients = Clients([W], errors={(W, "cloudformation", "list_stacks"): "ExpiredToken"})
    with pytest.raises(Exception) as err:
        courtside.sweep(clients, regions=(W,))
    assert labkit.is_sign_in_error(err.value)


def test_cli_help_works_without_credentials(capsys):
    for argv in (["--help"], ["ready", "03", "--help"], ["catchup", "--help"], ["off", "--help"], ["teardown", "--help"], ["status", "--help"]):
        with pytest.raises(SystemExit) as stop:
            courtside.main(argv)
        assert stop.value.code == 0
    assert "--dry-run" in capsys.readouterr().out


# ---------------------------------------------------------------- worked answers that stick (solutionsFor)

@pytest.fixture
def config_file(tmp_path, monkeypatch):
    """A config in tmp_path; the real infra/lab.config.json is never touched."""
    path = tmp_path / "lab.config.json"
    path.write_text(json.dumps({"sandboxAccountId": SANDBOX, "managementAccountId": MGMT, "region": W}))
    monkeypatch.setattr(labkit, "CONFIG_PATH", path)
    monkeypatch.setattr(courtside, "CONFIG_PATH", path)
    return path


def test_config_keeps_solutions_for(config_file):
    assert labkit.load_config()["solutionsFor"] == []
    assert labkit.set_solutions_for("5", True) == ["lab05"]
    assert labkit.set_solutions_for("lab08", True) == ["lab05", "lab08"]
    labkit.save_config({"sandboxAccountId": SANDBOX})  # a caller that knows nothing about the key
    assert json.loads(config_file.read_text())["solutionsFor"] == ["lab05", "lab08"]
    assert labkit.set_solutions_for(5, False) == ["lab08"]
    with pytest.raises(ValueError):
        labkit.set_solutions_for("five", True)


def test_catchup_records_solutions_before_each_deploy(config_file, monkeypatch, capsys):
    _ready_env(monkeypatch, {(W, "Courtside-Scores"): "CREATE_COMPLETE"}, config=False)
    order = []

    def run(cmd, cwd):
        order.append((cmd[3], list(labkit.solutions_for(json.loads(config_file.read_text())))))
        return 0
    monkeypatch.setattr(courtside, "run_step", run)
    args = argparse.Namespace(lab=3, profile=None, redeploy=False, dry_run=False)
    assert courtside.cmd_catchup(args) == 0
    # lab00 is recorded before its deploy runs, lab02 before its own.
    assert order == [("Courtside-SiteV0", ["lab00"]), ("Courtside-Network", ["lab00", "lab02"])]
    out = capsys.readouterr().out
    assert ("Lab 2 now runs on the worked answers. To do Lab 2 yourself: "
            "python tools/courtside.py solutions 02 off, then follow its page.") in out


def test_catchup_dry_run_changes_nothing(config_file, monkeypatch, capsys):
    _ready_env(monkeypatch, {}, config=False)
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: pytest.fail("ran a command on a dry run"))
    assert courtside.cmd_catchup(argparse.Namespace(lab=3, profile=None, redeploy=False, dry_run=True)) == 0
    assert "solutionsFor" not in json.loads(config_file.read_text())
    assert "lab00, lab02" in capsys.readouterr().out


def run_main(argv):
    try:
        courtside.main(argv)
    except SystemExit as stop:
        return stop.code
    return 0


def test_solutions_command(config_file, monkeypatch, capsys):
    monkeypatch.setattr(courtside, "load_manifest", lambda: MANIFEST)
    assert run_main(["solutions"]) == 0
    assert "No lab is on the worked answers" in capsys.readouterr().out
    assert run_main(["solutions", "06", "on"]) == 0
    out = capsys.readouterr().out
    assert "Lab 6 now runs on the worked answers" in out
    assert "(cd infra && npx cdk deploy Courtside-Film Courtside-FilmReplica --profile sandbox)" in out
    assert labkit.solutions_for() == ["lab06"]
    assert run_main(["solutions"]) == 0
    assert "solutions 06 off" in capsys.readouterr().out
    assert run_main(["solutions", "00", "on"]) == 0
    assert "leave out Courtside-SiteV0" in capsys.readouterr().out
    assert run_main(["solutions", "6", "off"]) == 0
    assert labkit.solutions_for() == ["lab00"]
    assert run_main(["solutions", "04", "on"]) == 2  # not in the CDK app


def test_ready_reports_retired_stacks_and_solutions_without_failing(monkeypatch, capsys):
    states = {(W, s): "CREATE_COMPLETE" for s in ("Courtside-Scores", "Courtside-SiteV0", "Courtside-Network",
                                                   "Courtside-Film")}
    states.update({(E, "Courtside-FilmReplica"): "CREATE_COMPLETE", (E, "Courtside-Edge"): "CREATE_COMPLETE"})
    assert courtside.retired_still_deployed(MANIFEST, 9, states) == [("lab08", "Courtside-SiteV0", W)]
    assert courtside.retired_still_deployed(MANIFEST, 8, states) == []
    _ready_env(monkeypatch, states)
    monkeypatch.setattr(labkit, "load_config", lambda required=True, path=None: {
        "sandboxAccountId": SANDBOX, "solutionsFor": ["lab05", "lab08"]})
    assert courtside.cmd_ready(argparse.Namespace(lab=9, profile=None)) == 0
    out = capsys.readouterr().out
    assert "Retired but still deployed" in out and "retired by Lab 8" in out
    assert "npx cdk destroy Courtside-SiteV0 --profile sandbox --force" in out
    assert "On the worked answers (information, not a problem): Lab 5, Lab 8" in out


def test_status_mentions_solutions_as_information():
    out = io.StringIO()
    assert courtside.print_sweep(courtside.Sweep(), SANDBOX, out=out, solutions=["lab05"]) == 0
    assert "On the worked answers" in out.getvalue() and "Lab 5" in out.getvalue()


def test_plans_find_lab_tools_when_called(monkeypatch):
    monkeypatch.setattr(courtside, "lab_tool", lambda lab: Path(f"{lab}.py") if lab == "lab02" else None)
    monkeypatch.setattr(courtside, "tool_offers", lambda tool, cmd: cmd == "cleanup")
    states = {(W, "Courtside-Network"): "CREATE_COMPLETE"}
    assert [s.what for s in courtside.teardown_plan(MANIFEST, states, "sandbox")] == ["cleanup", "destroy Courtside-Network"]
    assert any(s.cmd[-2:] == ["tools/lab02.py", "catchup"] for s in courtside.catchup_plan(MANIFEST, 3, states, "sandbox"))


# ---------------------------------------------------------------- pre-destroy hooks (off and teardown)

def _hooks(*labs):
    """``offers`` for the plan functions: these labs offer predestroy; every tool offers cleanup."""
    return lambda tool, cmd: cmd == "cleanup" or (cmd == "predestroy" and tool.stem in labs)


TOOLS = {lab: Path(f"{lab}.py") for lab in ("lab00", "lab02", "lab06", "lab08")}


def test_tool_offers_reads_the_subcommands_from_the_source(tmp_path):
    tool = tmp_path / "lab99.py"
    tool.write_text('p = labkit.add_common_args(sub.add_parser(\n    "predestroy", help="x"))\nsub.add_parser("cleanup")\n')
    assert courtside.tool_offers(tool, "predestroy") and courtside.tool_offers(tool, "cleanup")
    assert not courtside.tool_offers(tool, "catchup") and not courtside.tool_offers(tmp_path / "nope.py", "cleanup")
    real = courtside.REPO / "tools"
    assert courtside.tool_offers(real / "lab09.py", "predestroy") and courtside.tool_offers(real / "lab10.py", "predestroy")
    assert not courtside.tool_offers(real / "lab02.py", "cleanup")


def test_off_runs_hooks_of_labs_with_a_session_stack_first():
    states = {(W, "Session-Nat"): "CREATE_COMPLETE", (W, "Session-Dns"): "CREATE_COMPLETE",
              (W, "Courtside-Film"): "CREATE_COMPLETE"}
    steps = courtside.off_plan(MANIFEST, states, "sandbox", tool_for=TOOLS.get, offers=_hooks("lab08", "lab06"))
    assert [courtside._shown(s) for s in steps] == [
        "python tools/lab08.py predestroy --profile sandbox",  # lab06 offers one too, but has no session stack
        "(cd infra && npx cdk destroy Session-Dns Session-Nat --profile sandbox --force)"]
    assert steps[0].keep_going and not steps[1].keep_going
    no_hooks = courtside.off_plan(MANIFEST, states, "sandbox", tool_for=TOOLS.get, offers=_hooks())
    assert [s.what for s in no_hooks] == ["switch off Session-Dns, Session-Nat"]
    assert courtside.off_plan(MANIFEST, {(W, "Courtside-Film"): "CREATE_COMPLETE"}, "sandbox",
                              tool_for=TOOLS.get, offers=_hooks("lab06")) == []


def test_off_without_a_manifest_runs_every_offered_hook():
    steps = courtside.off_plan(None, {(W, "Session-Detectors"): "CREATE_COMPLETE"}, "sandbox")
    assert [s.cmd[1:3] for s in steps[:-1]] == [["tools/lab12.py", "predestroy"], ["tools/lab10.py", "predestroy"],
                                                ["tools/lab09.py", "predestroy"]]
    assert steps[-1].what == "switch off Session-Detectors"


def test_teardown_runs_hooks_for_platform_only_labs_too():
    states = {(W, "Courtside-Film"): "CREATE_COMPLETE", (W, "Session-Nat"): "CREATE_COMPLETE"}
    steps = courtside.teardown_plan(MANIFEST, states, "sandbox", tool_for=TOOLS.get, offers=_hooks("lab06", "lab02", "lab08"))
    assert [(s.lab, s.what) for s in steps[:3]] == [("lab06", "before destroy (predestroy)"),
                                                   ("lab02", "before destroy (predestroy)"),
                                                   ("all", "switch off Session-Nat")]
    assert not any(s.lab == "lab08" and "predestroy" in s.what for s in steps)  # nothing of lab08 deployed
    only_cleanup = courtside.teardown_plan(MANIFEST, states, "sandbox", tool_for=TOOLS.get,
                                           offers=lambda tool, cmd: cmd == "cleanup" and tool.stem == "lab06")
    assert [s.lab for s in only_cleanup if s.what == "cleanup"] == ["lab06"]  # no cleanup step for tools without one


def _off_env(monkeypatch, states):
    _ready_env(monkeypatch, states)
    monkeypatch.setattr(courtside, "lab_tool", TOOLS.get)
    monkeypatch.setattr(courtside, "tool_offers", _hooks("lab08"))


def test_cmd_off_dry_run_prints_the_hook_and_runs_nothing(monkeypatch, capsys):
    _off_env(monkeypatch, {(W, "Session-Dns"): "CREATE_COMPLETE"})
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: pytest.fail("ran a command on a dry run"))
    assert courtside.cmd_off(argparse.Namespace(dry_run=True, profile=None)) == 0
    out = capsys.readouterr().out
    assert "python tools/lab08.py predestroy --profile sandbox" in out and "Dry run" in out


def test_cmd_off_destroys_even_when_a_hook_fails_and_exits_one(monkeypatch, capsys):
    _off_env(monkeypatch, {(W, "Session-Dns"): "CREATE_COMPLETE"})
    ran = []
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: ran.append(cmd[:3]) or (1 if "predestroy" in cmd else 0))
    assert courtside.cmd_off(argparse.Namespace(dry_run=False, profile=None)) == 1
    assert ran[1] == ["npx", "cdk", "destroy"]  # the destroy still ran
    out = capsys.readouterr().out
    assert "Carrying on" in out and "run it by hand: python tools/lab08.py predestroy --profile sandbox" in out
    assert "1 of them failed" in out
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: 0)
    assert courtside.cmd_off(argparse.Namespace(dry_run=False, profile=None)) == 0


def test_cmd_off_without_a_manifest_still_switches_off(monkeypatch, capsys):
    _off_env(monkeypatch, {(W, "Session-Dns"): "CREATE_COMPLETE"})
    monkeypatch.setattr(courtside, "load_manifest", lambda: courtside.die("no node"))
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: 0)
    assert courtside.cmd_off(argparse.Namespace(dry_run=False, profile=None)) == 0
    assert "Could not read the lab manifest" in capsys.readouterr().out


def test_a_hard_failure_after_a_failed_hook_lists_both(monkeypatch, capsys):
    steps = [courtside.Step("lab09", "before destroy (predestroy)", ["python", "tools/lab09.py", "predestroy"],
                            courtside.REPO, keep_going=True),
             courtside.Step("all", "switch off", ["npx", "cdk", "destroy"], courtside.REPO / "infra")]
    monkeypatch.setattr(courtside, "run_step", lambda cmd, cwd: 1)
    assert courtside.run_plan(steps, dry_run=False, resume_hint="python tools/courtside.py off") == 1
    out = capsys.readouterr().out
    assert "Stopped at step 2" in out and "These steps failed" in out and "tools/lab09.py predestroy" in out


# ---------------------------------------------------------------- status: DynamoDB and CloudWatch alarms

def _table(name, mode=None, rcu=0, wcu=0):
    t = {"TableName": name, "TableArn": f"arn:aws:dynamodb:us-west-2:222222222222:table/{name}", "TableStatus": "ACTIVE",
         "ProvisionedThroughput": {"ReadCapacityUnits": rcu, "WriteCapacityUnits": wcu}}
    if mode:
        t["BillingModeSummary"] = {"BillingMode": mode}
    return {"Table": t}


def _metric_alarm(name, period=60, metrics=None):
    a = {"AlarmName": name, "Period": period, "MetricName": "Errors", "Namespace": "AWS/Lambda"}
    if metrics:
        a = {"AlarmName": name, "Metrics": metrics}
    return a


def test_status_reports_untagged_and_provisioned_tables():
    ours = [{"Key": "project", "Value": "courtside"}, {"Key": "lab", "Value": "lab07"}]
    overrides = {(W, "dynamodb", "list_tables"): {"TableNames": ["courtside-scores", "courtside-scores-restored", "games"]}}
    extra = {(W, "dynamodb", "list_tables"): [
        ("describe_table", _table("courtside-scores", "PAY_PER_REQUEST")), ("list_tags_of_resource", {"Tags": ours}),
        ("describe_table", _table("courtside-scores-restored", "PAY_PER_REQUEST")), ("list_tags_of_resource", {"Tags": []}),
        ("describe_table", _table("games", None, 5, 5)), ("list_tags_of_resource", {"Tags": ours})]}
    clients = Clients([W], overrides, extra=extra)
    result = courtside.sweep(clients, regions=(W,))
    clients.assert_done()
    by_name = {i.name: i for i in result.items if i.service.startswith("DynamoDB")}
    assert set(by_name) == {"courtside-scores-restored", "games"}  # the platform's on-demand table is not listed
    restored, games = by_name["courtside-scores-restored"], by_name["games"]
    assert (restored.service, restored.billing) == ("DynamoDB table (not part of the platform)", "monthly")
    assert "PAY_PER_REQUEST" in restored.detail
    assert (games.billing, games.lab) == ("hourly", "lab07") and "5 RCU" in games.detail
    assert not result.clean


def test_status_reports_composite_alarms_and_alarms_past_the_free_tier():
    standard = [_metric_alarm(f"a{i}") for i in range(9)]
    standard.append(_metric_alarm("math", metrics=[
        {"Id": "e", "Expression": "m1+m2"},
        {"Id": "m1", "MetricStat": {"Metric": {"MetricName": "x"}, "Period": 60, "Stat": "Sum"}},
        {"Id": "m2", "MetricStat": {"Metric": {"MetricName": "y"}, "Period": 60, "Stat": "Sum"}}]))
    standard.append(_metric_alarm("fast", period=10))
    overrides = {(W, "cloudwatch", "describe_alarms"): [
        {"CompositeAlarms": [{"AlarmName": "courtside-ops-site-down"}]}, {"MetricAlarms": standard}]}
    clients = Clients([W], overrides)
    result = courtside.sweep(clients, regions=(W,))
    clients.assert_done()
    alarms = {i.name: i for i in result.items if i.service.startswith("CloudWatch")}
    assert set(alarms) == {"courtside-ops-site-down", "fast", "11 standard alarm metrics"}
    assert all(i.billing == "monthly" for i in alarms.values()) and result.clean
    out = io.StringIO()
    courtside.print_sweep(result, SANDBOX, out=out)
    assert "CloudWatch composite alarm" in out.getvalue() and "free tier covers 10" in out.getvalue()


def test_ten_standard_alarms_are_not_reported():
    overrides = {(W, "cloudwatch", "describe_alarms"): [
        {"CompositeAlarms": []}, {"MetricAlarms": [_metric_alarm(f"a{i}") for i in range(10)]}]}
    result = courtside.sweep(Clients([W], overrides), regions=(W,))
    assert not [i for i in result.items if i.service.startswith("CloudWatch")]


# Documented botocore parameter aliases: (service, keyword we pass) -> the model's member name.
PARAM_ALIASES = {("ec2", "Filters"): "Filter"}
# What the recording fake returns, so nested calls (services of a cluster, tags of a table) are reached too.
PAGES = {"list_clusters": ["arn:aws:ecs:us-west-2:1:cluster/c"], "list_tables": ["t"]}
DIRECT = {"describe_table": {"Table": {"TableArn": "arn:aws:dynamodb:us-west-2:1:table/t", "TableStatus": "ACTIVE",
                                        "BillingModeSummary": {"BillingMode": "PAY_PER_REQUEST"}}}}


class _Recording:
    """A client with the real service model whose direct calls return canned answers (no network)."""

    def __init__(self, service, region):
        import boto3
        self.real = boto3.client(service, region_name=region, aws_access_key_id="x", aws_secret_access_key="y")
        self.meta = self.real.meta

    def __getattr__(self, op):
        return lambda **kw: DIRECT.get(op, {})


def test_every_paginated_sweep_call_matches_the_service_model(monkeypatch):
    calls = []

    def recording_paginate(client, op, key, **kwargs):
        calls.append((client, op, key, kwargs))
        yield from PAGES.get(op, [])
    monkeypatch.setattr(courtside, "_paginate", recording_paginate)
    made = {}
    courtside.sweep(lambda service, region: made.setdefault((service, region), _Recording(service, region)))
    seen = {(c.meta.service_model.service_name, op) for c, op, _, _ in calls}
    assert {("dynamodb", "list_tags_of_resource"), ("ecs", "list_services"), ("cloudwatch", "describe_alarms"),
            ("route53", "list_hosted_zones"), ("cloudformation", "list_stacks")} <= seen
    problems = []
    for client, op, key, kwargs in calls:
        service = client.meta.service_model.service_name
        if not client.real.can_paginate(op):
            problems.append(f"{service}.{op} cannot paginate")
            continue
        model = client.meta.service_model.operation_model(client.meta.method_to_api_mapping[op])
        members = model.input_shape.members if model.input_shape else {}
        for kw in kwargs:
            if kw not in members and PARAM_ALIASES.get((service, kw)) not in members:
                problems.append(f"{service}.{op}: no parameter {kw}")
        if key not in model.output_shape.members:
            problems.append(f"{service}.{op}: no result key {key}")
    assert problems == []
