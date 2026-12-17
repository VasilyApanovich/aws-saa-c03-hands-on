"""Offline tests for Lab 1: tools/lab01.py (the course-wide wrapper) and the referee's pure logic.

No network: AWS calls go through botocore's Stubber, which also validates every
request against the service model.
"""

import io
import json
from pathlib import Path

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

import lab01
import referee

REPO = Path(__file__).resolve().parents[2]
CFG = {
    "managementAccountId": "111111111111",
    "sandboxAccountId": "222222222222",
    "region": "us-west-2",
    "auditorExternalId": "courtside-audit-abc123",
    "managementProfile": "default",
    "sandboxProfile": "sandbox",
}


def client(service):
    return boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="x")


class FakeSession:
    """Stands in for a boto3 session: hands out pre-built (stubbed) clients by service name."""

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name, **_):
        return self.clients[name]


# ---------------------------------------------------------------- lab01.py: parser

def test_parser_has_the_contract_subcommands():
    parser = lab01.build_parser()
    assert parser.parse_args(["check", "all"]).run is lab01.cmd_check
    assert parser.parse_args(["catchup"]).run is lab01.cmd_catchup
    assert parser.parse_args(["env"]).run is lab01.cmd_env
    assert parser.parse_args(["cleanup", "--profile", "sandbox"]).run is lab01.cmd_cleanup
    with pytest.raises(SystemExit):
        parser.parse_args(["check", "door"])  # stretch checks stay with the referee


def test_env_values_come_from_the_config_only():
    env = lab01.env_values(CFG)
    assert env == {
        "SANDBOX_ID": "222222222222",
        "MGMT_ID": "111111111111",
        "VAULT_BUCKET": "playbook-vault-222222222222-us-west-2",
        "AUDITOR_EXTERNAL_ID": "courtside-audit-abc123",
    }


# ---------------------------------------------------------------- lab01.py: check all

def test_check_all_runs_exactly_the_core_path_in_page_order():
    calls = []

    def fake(name, failures=0):
        def run(cfg, me):
            calls.append(name)
            return failures
        return run

    checks = {part: fake(f"check {part}") for part in ("vault", "door", "office", "auditor", "guardrail")}
    levels = {n: fake(f"heist {n}") for n in range(1, 7)}
    results = lab01.run_core(CFG, object(), checks, levels)
    assert calls == ["check vault", "check office", "check auditor", "check guardrail", "heist 1", "heist 2", "heist 3"]
    assert all(f == 0 for _, f in results)


def test_core_tables_name_real_referee_entries():
    assert set(lab01.CORE_CHECKS) <= set(referee.CHECKS)
    assert set(lab01.CORE_LEVELS) <= set(referee.LEVELS)


def test_summary_passes_only_when_everything_held():
    out = io.StringIO()
    assert lab01.summarise([("check vault", 0), ("heist 1", 0)], out) == 0
    assert "healthy" in out.getvalue()
    out = io.StringIO()
    assert lab01.summarise([("check vault", 0), ("check guardrail", 2)], out) == 1
    text = out.getvalue()
    assert "check guardrail" in text and "catch-up" in text


# ---------------------------------------------------------------- lab01.py: catchup and cleanup

def test_catchup_seeds_and_says_what_it_does_not_apply(monkeypatch, capsys):
    seeded = []
    monkeypatch.setattr(referee, "cmd_seed", lambda args: seeded.append(args) or 0)
    assert lab01.cmd_catchup(object()) == 0
    assert len(seeded) == 1
    out = capsys.readouterr().out
    assert "Region guardrail" in out and "Not applied" in out


def test_cleanup_removes_a_leftover_backdoor():
    iam = client("iam")
    with Stubber(iam) as stub:
        stub.add_response("delete_role_policy", {}, {"RoleName": "heist-l5-junior-dev", "PolicyName": "heist-backdoor"})
        assert lab01.remove_backdoor(iam) is True
        stub.assert_no_pending_responses()


def test_cleanup_is_quiet_when_there_is_nothing_to_remove():
    iam = client("iam")
    with Stubber(iam) as stub:
        stub.add_client_error("delete_role_policy", service_error_code="NoSuchEntity", http_status_code=404)
        assert lab01.remove_backdoor(iam) is False


def test_cleanup_does_not_hide_other_errors():
    iam = client("iam")
    with Stubber(iam) as stub:
        stub.add_client_error("delete_role_policy", service_error_code="AccessDenied", http_status_code=403)
        with pytest.raises(Exception):
            lab01.remove_backdoor(iam)


# ---------------------------------------------------------------- referee: pure logic

def test_vault_bucket_name_matches_the_stack():
    assert referee.vault_bucket(CFG) == "playbook-vault-222222222222-us-west-2"
    stack = (REPO / "infra" / "lib" / "lab01" / "playbook-vault-stack.ts").read_text()
    assert "playbook-vault-${account}-${lab.region}" in stack


def test_names_the_referee_uses_match_the_stack():
    stack = (REPO / "infra" / "lib" / "lab01" / "playbook-vault-stack.ts").read_text()
    for name in (referee.DOOR_FUNCTION, referee.INDEX_TABLE, referee.ROSTER_TABLE):
        assert f"'{name}'" in stack
    heist = (REPO / "infra" / "lib" / "lab01" / "heist.ts").read_text()
    for role in ("heist-l1-scout", "heist-l2-scout", "heist-l3-scout", "heist-l3-falcons-staff",
                 "heist-l3-falcons-coach", "heist-l4-scout", "heist-l4-scouting-access",
                 "heist-l5-junior-dev", "vault-insider-admin"):
        assert f"'{role}'" in heist


def test_seed_text_marks_medical_files():
    assert "Medical" in referee.playbook_text("falcons", "medical")
    assert referee.playbook_text("comets", "playbook").startswith("# Comets playbook")
    assert set(referee.PLAYS) == set(referee.TEAMS)
    assert {m["team"] for m in referee.ROSTER} == set(referee.TEAMS)


def test_scoreboard_counts_only_mismatches(capsys):
    board = referee.Scoreboard("t")
    board.expect("allowed and wanted", True, True)
    board.expect("denied and wanted denied", False, False)
    board.expect("allowed but should be denied", True, False)
    assert board.finish() == 1
    assert "expected DENIED, got ALLOWED" in capsys.readouterr().out


def test_heist_report_held_breached_and_locked_out(capsys):
    assert referee.report(1, "x", breached=False, legit_ok=True, attack_line="a", legit_line="b", fix="f") == 0
    assert referee.report(1, "x", breached=True, legit_ok=True, attack_line="a", legit_line="b", fix="f") == 1
    assert referee.report(1, "x", breached=False, legit_ok=False, attack_line="a", legit_line="b", fix="f") == 1
    out = capsys.readouterr().out
    assert "HELD" in out and "BREACHED" in out and "LOCKED OUT" in out


def test_attempt_turns_access_denied_into_false_and_raises_the_rest():
    s3 = client("s3")
    with Stubber(s3) as stub:
        stub.add_client_error("get_object", service_error_code="AccessDenied", http_status_code=403)
        ok, detail = referee.attempt(lambda: s3.get_object(Bucket="b", Key="k"))
        assert (ok, detail) == (False, "AccessDenied")
        stub.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)
        with pytest.raises(Exception):
            referee.attempt(lambda: s3.get_object(Bucket="b", Key="k"))


def test_assume_sends_tags_and_external_id(monkeypatch):
    sts = client("sts")
    creds = {"AccessKeyId": "AKIAEXAMPLE00000", "SecretAccessKey": "s", "SessionToken": "t",
             "Expiration": "2026-01-01T00:00:00Z"}
    with Stubber(sts) as stub:
        stub.add_response("assume_role", {"Credentials": creds}, {
            "RoleArn": "arn:aws:iam::222222222222:role/heist-l4-scouting-access",
            "RoleSessionName": "forged-tag",
            "Tags": [{"Key": "team", "Value": "falcons"}],
        })
        stub.add_response("assume_role", {"Credentials": creds}, {
            "RoleArn": "arn:aws:iam::222222222222:role/league-auditor",
            "RoleSessionName": "referee",
            "ExternalId": "courtside-audit-abc123",
        })
        me = FakeSession(sts=sts)
        s1 = referee.assume(me, CFG, "heist-l4-scouting-access", tags={"team": "falcons"}, session_name="forged-tag")
        s2 = referee.assume(me, CFG, "league-auditor", external_id=CFG["auditorExternalId"])
        assert s1.get_credentials().access_key == "AKIAEXAMPLE00000"
        assert s2.region_name == "us-west-2"
        stub.assert_no_pending_responses()


def _payload(obj):
    raw = json.dumps(obj).encode()
    return StreamingBody(io.BytesIO(raw), len(raw))


def test_ask_door_reports_a_crash_as_a_failed_answer():
    lam = client("lambda")
    with Stubber(lam) as stub:
        stub.add_response("invoke", {"StatusCode": 200, "FunctionError": "Unhandled",
                                     "Payload": _payload({"errorMessage": "boom"})},
                          {"FunctionName": "locker-room-door", "Payload": json.dumps({"badge": "X"}).encode()})
        answer = referee.ask_door(FakeSession(**{"lambda": lam}), {"badge": "X"})
    assert answer["ok"] is False and "boom" in answer["error"]


def test_ask_door_passes_a_good_answer_through():
    lam = client("lambda")
    good = {"ok": True, "member": {"team": "comets"}, "credentials": {}}
    with Stubber(lam) as stub:
        stub.add_response("invoke", {"StatusCode": 200, "Payload": _payload(good)},
                          {"FunctionName": "locker-room-door", "Payload": json.dumps({"badge": "C-SCOUT-07"}).encode()})
        assert referee.ask_door(FakeSession(**{"lambda": lam}), {"badge": "C-SCOUT-07"}) == good


# ---------------------------------------------------------------- policies: the worked answers say what the page says

def _json(path):
    return json.loads((REPO / path).read_text())


def test_team_access_trust_answer_allows_tagging_with_team_only():
    stmt = _json("infra/policies/lab01-solutions/team-access.trust.json")["Statement"][0]
    assert set(stmt["Action"]) == {"sts:AssumeRole", "sts:TagSession"}
    assert stmt["Condition"]["ForAllValues:StringEquals"]["aws:TagKeys"] == ["team"]
    starter = _json("infra/policies/lab01/team-access.trust.json")["Statement"][0]
    assert starter["Action"] == "sts:AssumeRole"  # the first failure in Part 2 depends on this


def test_auditor_answer_trusts_the_management_account_with_the_external_id():
    stmt = _json("infra/policies/lab01-solutions/league-auditor.trust.json")["Statement"][0]
    assert stmt["Principal"]["AWS"] == "arn:aws:iam::__MGMT_ACCOUNT__:root"
    assert stmt["Condition"]["StringEquals"]["sts:ExternalId"] == "__EXTERNAL_ID__"


def test_region_guard_allows_exactly_the_two_course_regions():
    stmt = _json("org/lab01/scp-region-guard.json")["Statement"][0]
    assert stmt["Effect"] == "Deny"
    assert sorted(stmt["Condition"]["StringNotEquals"]["aws:RequestedRegion"]) == ["us-east-1", "us-west-2"]
    assert "sts:*" in stmt["NotAction"] and "iam:*" in stmt["NotAction"]


def test_vault_guard_answer_spares_every_role_the_referee_plays():
    stmt = _json("org/lab01/solutions/scp-vault-guard.json")["Statement"][0]
    spared = stmt["Condition"]["ArnNotLike"]["aws:PrincipalArn"]
    for role in ("team-access", "league-office", "league-auditor", "heist-l3-falcons-coach"):
        assert any(_arn_like(pattern, f"arn:aws:iam::222222222222:role/{role}") for pattern in spared)
    assert not any(_arn_like(p, "arn:aws:iam::222222222222:role/vault-insider-admin") for p in spared)


def _arn_like(pattern, value):
    import fnmatch
    return fnmatch.fnmatchcase(value, pattern)
