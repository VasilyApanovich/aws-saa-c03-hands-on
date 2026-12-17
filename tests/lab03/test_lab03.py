"""Offline tests for tools/lab03.py: the arithmetic the page relies on, and the API calls the breaks make."""

import json

import boto3
import pytest
from botocore.stub import Stubber

import lab03
import labkit

INST, ALB = "sg-0123456789abcdef0", "sg-0fedcba9876543210"
OUT = {"InstanceSecurityGroupId": INST, "LoadBalancerSecurityGroupId": ALB, "ServicePort": "8080"}


class FakeSession:
    def __init__(self, clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


def client(service):
    return boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="y")


def test_default_load_drives_two_instances_over_target_and_asks_for_four():
    two = lab03.predict(lab03.LOAD_RPS, lab03.LOAD_WORK_MS, 2, 20)
    assert two["cpu"] == 50.0          # 2000 ms of CPU a second over 4 vCPUs, at the one-process ceiling
    assert two["wanted"] == 5          # capped at max 4 by the group
    four = lab03.predict(lab03.LOAD_RPS, lab03.LOAD_WORK_MS, 4, 20)
    assert four["cpu"] == 25.0 and four["wanted"] == 5


def test_idle_fleet_stays_put():
    assert lab03.predict(0.5, 0, 2, 20)["wanted"] == 1


def test_cpu_is_capped_by_one_python_process():
    assert lab03.predict(200, 200, 2, 20)["cpu"] == lab03.GIL_CEILING


def test_rule_allows_matches_port_and_source_group():
    perms = [{"IpProtocol": "tcp", "FromPort": 8080, "ToPort": 8080, "UserIdGroupPairs": [{"GroupId": ALB}]}]
    assert lab03.rule_allows(perms, 8080, ALB)
    assert not lab03.rule_allows(perms, 80, ALB)
    assert not lab03.rule_allows(perms, 8080, "sg-other")
    assert lab03.rule_allows([{"IpProtocol": "-1", "UserIdGroupPairs": [{"GroupId": ALB}]}], 8080, ALB)


def test_summarize_targets():
    descs = [{"Target": {"Id": "i-1", "Port": 8080}, "TargetHealth": {"State": "healthy"}},
             {"Target": {"Id": "i-2", "Port": 8080},
              "TargetHealth": {"State": "unhealthy", "Reason": "Target.Timeout"}}]
    assert lab03.summarize_targets(descs) == {"i-1": ("healthy", ""), "i-2": ("unhealthy", "Target.Timeout")}


def test_full_access_policy():
    default = json.dumps({"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "*", "Resource": "*"}]})
    custom = json.dumps({"Statement": [{"Effect": "Allow", "Principal": "*", "Action": "s3:GetObject",
                                        "Resource": "arn:aws:s3:::courtside-*/*"}]})
    assert lab03.full_access_policy(None)
    assert lab03.full_access_policy(default)
    assert not lab03.full_access_policy(custom)


@pytest.mark.parametrize("folder", ["lab03", "lab03-solutions"])
def test_mixed_instances_files_fill_in_and_validate(folder):
    path = labkit.REPO / "infra" / "policies" / folder / "mixed-instances.json"
    policy = lab03.mixed_policy(path, "lt-0123456789abcdef0")
    asg = client("autoscaling")
    with Stubber(asg) as stub:  # the stubber validates the policy against the API model
        stub.add_response("update_auto_scaling_group", {},
                          {"AutoScalingGroupName": lab03.ASG_NAME, "MixedInstancesPolicy": policy})
        asg.update_auto_scaling_group(AutoScalingGroupName=lab03.ASG_NAME, MixedInstancesPolicy=policy)


def test_break_and_restore_wrong_sg_swap_one_rule():
    ec2 = client("ec2")
    right = lab03._ingress(8080, ALB)
    wrong = lab03._ingress(80, ALB, "HTTP from the load balancer")
    with Stubber(ec2) as stub:
        stub.add_response("revoke_security_group_ingress", {"Return": True}, {"GroupId": INST, "IpPermissions": right})
        stub.add_response("authorize_security_group_ingress", {"Return": True}, {"GroupId": INST, "IpPermissions": wrong})
        assert lab03.break_sg(FakeSession({"ec2": ec2}), OUT) == 0
        stub.assert_no_pending_responses()
    with Stubber(ec2) as stub:
        stub.add_response("authorize_security_group_ingress", {"Return": True},
                          {"GroupId": INST, "IpPermissions": lab03._ingress(8080, ALB, "Load balancer to target")})
        stub.add_client_error("revoke_security_group_ingress", "InvalidPermission.NotFound",
                              expected_params={"GroupId": INST, "IpPermissions": lab03._ingress(80, ALB)})
        assert lab03.restore_sg(FakeSession({"ec2": ec2}), OUT) == 0
        stub.assert_no_pending_responses()


def test_probe_scores_writes_reads_and_deletes_a_drill_item(monkeypatch):
    ddb = client("dynamodb")
    seen = []
    monkeypatch.setattr(lab03, "http_get", lambda url: seen.append(url) or (200, {"score": 42}))
    with Stubber(ddb) as stub:
        stub.add_response("put_item", {}, {"TableName": "t", "Item": {
            "game_id": {"S": lab03.DRILL_ID}, "score": {"N": "42"},
            "updated_at": {"S": stub_any()}, "written_by": {"S": "lab03 check fleet"}}})
        stub.add_response("delete_item", {}, {"TableName": "t", "Key": {"game_id": {"S": lab03.DRILL_ID}}})
        assert lab03.probe_scores(FakeSession({"dynamodb": ddb}), "t", "http://alb") == (200, {"score": 42})
        stub.assert_no_pending_responses()
    assert lab03.DRILL_ID.startswith("drill-")  # GET /api/scores leaves drill- items out
    assert seen == [f"http://alb/scores/{lab03.DRILL_ID}"]


def test_pick_game_prefers_a_final_game_and_same_game_compares_scores():
    sched = {"game_id": "g010", "status": "scheduled"}
    final = {"game_id": "g003", "home": "falcons", "away": "tide", "home_score": 126, "away_score": 111,
             "status": "final", "date": "2026-11-06", "last_seq": 386, "updated_at": "t"}
    assert lab03.pick_game([sched, final]) == final
    assert lab03.pick_game([sched]) == sched and lab03.pick_game([]) is None
    stored = {k: final[k] for k in reversed(list(final))}  # the fleet returns the item as stored, any key order
    assert lab03.same_game(stored, final) == []
    assert lab03.same_game({**stored, "home_score": 125}, final) == ["home_score"]
    assert lab03.same_game("not json", final) == list(lab03.SAME_FIELDS)


def stub_any():
    from botocore.stub import ANY
    return ANY


def test_ssm_endpoint_owners_flags_other_stacks_and_hand_made_ones():
    def ep(service, tags, dns=True, vpc="vpc-1", state="available"):
        return {"VpcId": vpc, "VpcEndpointType": "Interface", "ServiceName": f"com.amazonaws.us-west-2.{service}",
                "State": state, "PrivateDnsEnabled": dns, "VpcEndpointId": "vpce-1",
                "Tags": [{"Key": k, "Value": v} for k, v in tags.items()]}
    mine = ep("ssm", {"aws:cloudformation:stack-name": "Session-Fleet", "lab": "lab03"})
    mine_untagged_by_cfn = ep("ssmmessages", {"lab": "lab03"})
    probes = ep("ssm", {"aws:cloudformation:stack-name": "Session-Probes", "lab": "lab02"})
    lab10 = ep("ec2messages", {"lab": "lab10"})
    by_hand = ep("ssm", {})
    no_dns = ep("ssm", {}, dns=False)
    other_vpc = ep("ssm", {}, vpc="vpc-2")
    gone = ep("ssm", {}, state="deleted")
    s3 = {**ep("ssm", {}), "ServiceName": "com.amazonaws.us-west-2.s3"}
    assert lab03.ssm_endpoint_owners([mine, mine_untagged_by_cfn, no_dns, other_vpc, gone, s3], "vpc-1") == []
    assert lab03.ssm_endpoint_owners([mine, probes, lab10, by_hand], "vpc-1") == [
        "Session-Probes", "a lab10 stack", "made by hand (vpce-1)"]


def test_catchup_needs_no_credentials(capsys):
    assert lab03.cmd_catchup(None) == 0
    assert "Nothing to catch up" in capsys.readouterr().out


def test_help_lists_every_subcommand():
    text = lab03.build_parser().format_help()
    for word in ("env", "check", "load", "watch", "imds", "break", "restore", "spot", "catchup"):
        assert word in text
