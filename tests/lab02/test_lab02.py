"""Offline tests for tools/lab02.py: the policy evaluator, the probe script and parser, break and restore."""

import json
from pathlib import Path

import boto3
import pytest
from botocore.stub import Stubber

import lab02

ACCOUNT = "222222222222"
REGION = "us-west-2"
REPO = Path(__file__).resolve().parents[2]


def load_policy(folder: str) -> dict:
    text = (REPO / "infra" / "policies" / folder / "s3-endpoint.policy.json").read_text()
    return json.loads(text.replace("__ACCOUNT__", ACCOUNT).replace("__REGION__", REGION))


OWN = f"arn:aws:s3:::courtside-lab02-probe-{ACCOUNT}-{REGION}/probe/hello.txt"
REPO_OBJ = f"arn:aws:s3:::al2023-repos-{REGION}-de612dc2/core/mirrors/latest/aarch64/mirror.list"
FOREIGN = "arn:aws:s3:::someone-elses-bucket/loot.csv"


def test_starter_policy_is_the_full_access_default():
    assert lab02.is_full_access(load_policy("lab02"))


def test_worked_answer_allows_own_buckets_and_the_repository_but_not_foreign_writes():
    policy = load_policy("lab02-solutions")
    own = {"aws:ResourceAccount": ACCOUNT}
    other = {"aws:ResourceAccount": "999999999999"}
    assert lab02.policy_allows(policy, "s3:PutObject", OWN, own)
    assert lab02.policy_allows(policy, "s3:GetObject", REPO_OBJ, other)
    assert not lab02.policy_allows(policy, "s3:PutObject", FOREIGN, other)
    assert not lab02.policy_allows(policy, "s3:GetObject", FOREIGN, other)
    assert not lab02.is_full_access(policy)


def test_own_account_only_policy_locks_out_the_package_repository():
    policy = {"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "s3:*", "Resource": "*",
                             "Condition": {"StringEquals": {"aws:ResourceAccount": ACCOUNT}}}]}
    assert lab02.policy_allows(policy, "s3:GetObject", OWN, {"aws:ResourceAccount": ACCOUNT})
    assert not lab02.policy_allows(policy, "s3:GetObject", REPO_OBJ, {"aws:ResourceAccount": "aws-owned"})


def test_judge_policy_flags_the_wrong_bucket_fault(capsys):
    bucket = lab02.SCOUTING_BUCKET.format(account=ACCOUNT, region=REGION)
    policy = {"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "s3:*",
                             "Resource": [f"arn:aws:s3:::{bucket}", f"arn:aws:s3:::{bucket}/*"]}]}
    board = lab02.Checklist("t")
    lab02.judge_policy(board, policy, ACCOUNT, REGION, require_restricted=False)
    # own bucket, CDK assets, AL2023 repository, ECR layers, and "left in the break"
    assert board.failures == 5


def test_judge_policy_passes_the_worked_answer():
    board = lab02.Checklist("t")
    lab02.judge_policy(board, load_policy("lab02-solutions"), ACCOUNT, REGION, require_restricted=True)
    assert board.failures == 0


def test_judge_policy_accepts_the_s3_spelling_of_the_owner_key():
    policy = load_policy("lab02-solutions")
    policy["Statement"][0]["Condition"] = {"StringEquals": {"s3:ResourceAccount": ACCOUNT}}
    board = lab02.Checklist("t")
    lab02.judge_policy(board, policy, ACCOUNT, REGION, require_restricted=True)
    assert board.failures == 0


def test_no_interface_endpoints_fails_on_a_leftover_endpoint(ec2):
    client, stub = ec2
    flt = [{"Name": "vpc-id", "Values": ["vpc-1"]},
           {"Name": "vpc-endpoint-type", "Values": ["Interface"]},
           {"Name": "vpc-endpoint-state", "Values": ["pendingAcceptance", "pending", "available"]}]
    stub.add_response("describe_vpc_endpoints", {"VpcEndpoints": [
        {"VpcEndpointId": "vpce-1", "ServiceName": "com.amazonaws.us-west-2.ssm"}]}, {"Filters": flt})
    stub.add_response("describe_vpc_endpoints", {"VpcEndpoints": []}, {"Filters": flt})
    board = lab02.Checklist("t")
    lab02.no_interface_endpoints(FakeSession(client), board, "vpc-1")
    assert board.failures == 1
    board = lab02.Checklist("t")
    lab02.no_interface_endpoints(FakeSession(client), board, "vpc-1")
    assert board.failures == 0


def test_probe_script_and_parser_round_trip():
    lines = lab02.probe_script(["feed", "s3"], feed_ip="10.0.0.12", bucket="b")
    text = "\n".join(lines)
    assert "http://10.0.0.12:8080/score.json" in text
    assert "s3://b/probe/hello.txt" in text
    found = lab02.parse_probe_output("noise\nRESULT feed ok {\"score\": \"88-84\"}\nRESULT s3 fail Access Denied\n")
    assert found == {"feed": (True, '{"score": "88-84"}'), "s3": (False, "Access Denied")}


@pytest.fixture
def ec2():
    client = boto3.client("ec2", region_name=REGION, aws_access_key_id="x", aws_secret_access_key="x")
    with Stubber(client) as stub:
        yield client, stub


class FakeSession:
    def __init__(self, client):
        self._client = client
        self.region_name = REGION

    def client(self, name, **_):
        return self._client


def acl(entries):
    return {"NetworkAcls": [{"NetworkAclId": "acl-1", "Entries": entries}]}


def test_break_deletes_only_the_inbound_return_rule(ec2, monkeypatch):
    client, stub = ec2
    monkeypatch.setattr(lab02, "probes_or_die", lambda s: {"ProbeNaclId": "acl-1"})
    entry = {"RuleNumber": 120, "Egress": False, "Protocol": "6", "RuleAction": "allow",
             "CidrBlock": "0.0.0.0/0", "PortRange": {"From": 1024, "To": 65535}}
    stub.add_response("describe_network_acls", acl([entry]), {"NetworkAclIds": ["acl-1"]})
    stub.add_response("delete_network_acl_entry", {}, {"NetworkAclId": "acl-1", "RuleNumber": 120, "Egress": False})
    monkeypatch.setattr(lab02.labkit, "session_from_args", lambda args: FakeSession(client))
    assert lab02.cmd_break(None) == 0
    stub.assert_no_pending_responses()


def test_restore_recreates_a_missing_rule(ec2, monkeypatch):
    client, stub = ec2
    monkeypatch.setattr(lab02, "probes_or_die", lambda s: {"ProbeNaclId": "acl-1"})
    stub.add_response("describe_network_acls", acl([]), {"NetworkAclIds": ["acl-1"]})
    stub.add_response("create_network_acl_entry", {}, {
        "NetworkAclId": "acl-1", "RuleNumber": 120, "Egress": False, "Protocol": "6", "RuleAction": "allow",
        "CidrBlock": "0.0.0.0/0", "PortRange": {"From": 1024, "To": 65535}})
    monkeypatch.setattr(lab02.labkit, "session_from_args", lambda args: FakeSession(client))
    assert lab02.cmd_restore(None) == 0
    stub.assert_no_pending_responses()


def test_help_works_offline():
    with pytest.raises(SystemExit) as exc:
        lab02.main(["--help"])
    assert exc.value.code == 0
