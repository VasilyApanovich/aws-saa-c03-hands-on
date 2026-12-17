"""Offline tests for tools/lab04.py and the stretch probe. AWS calls go through botocore Stubbers."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import lab04  # noqa: E402


class FakeSession:
    """Hands out pre-stubbed clients by service name."""

    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


def stubbed(service):
    client = boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


def test_can_reserve_keeps_100_unreserved():
    assert lab04.can_reserve(1000)
    assert lab04.can_reserve(102)
    assert not lab04.can_reserve(101)
    assert not lab04.can_reserve(10)


def test_safe_spike_stays_under_stage_limit():
    assert lab04.safe_spike(20, None) == 20
    assert lab04.safe_spike(20, 100) == 20
    assert lab04.safe_spike(20, 10) == 8
    assert lab04.safe_spike(20, 0.5) == 1.0


def test_break_throttle_reserves_in_a_normal_account(capsys):
    lam, stub = stubbed("lambda")
    stub.add_response("get_account_settings", {"AccountLimit": {"ConcurrentExecutions": 1000, "UnreservedConcurrentExecutions": 1000}})
    stub.add_response("put_function_concurrency", {"ReservedConcurrentExecutions": 2},
                      {"FunctionName": "courtside-stats", "ReservedConcurrentExecutions": 2})
    with stub:
        assert lab04.break_throttle(FakeSession(**{"lambda": lam})) == 0
    stub.assert_no_pending_responses()
    assert "capped" in capsys.readouterr().out


def test_break_throttle_changes_nothing_in_a_low_limit_account(capsys):
    lam, stub = stubbed("lambda")
    stub.add_response("get_account_settings", {"AccountLimit": {"ConcurrentExecutions": 10, "UnreservedConcurrentExecutions": 10}})
    with stub:
        assert lab04.break_throttle(FakeSession(**{"lambda": lam})) == 0
    stub.assert_no_pending_responses()
    assert "Nothing was changed" in capsys.readouterr().out


def test_restore_throttle_removes_reserved_and_provisioned():
    lam, stub = stubbed("lambda")
    stub.add_response("get_function_concurrency", {"ReservedConcurrentExecutions": 2}, {"FunctionName": "courtside-stats"})
    stub.add_response("delete_function_concurrency", {}, {"FunctionName": "courtside-stats"})
    stub.add_response("list_provisioned_concurrency_configs", {"ProvisionedConcurrencyConfigs": [
        {"FunctionArn": "arn:aws:lambda:us-west-2:111111111111:function:courtside-stats:live",
         "RequestedProvisionedConcurrentExecutions": 2}]}, {"FunctionName": "courtside-stats"})
    stub.add_response("delete_provisioned_concurrency_config", {},
                      {"FunctionName": "courtside-stats", "Qualifier": "live"})
    with stub:
        assert lab04.restore_throttle(FakeSession(**{"lambda": lam})) == 0
    stub.assert_no_pending_responses()


def test_restore_throttle_skips_delete_when_nothing_is_reserved():
    """catchup and the wrap-up run restore on an untouched function: no delete call is made."""
    lam, stub = stubbed("lambda")
    stub.add_response("get_function_concurrency", {}, {"FunctionName": "courtside-stats"})
    stub.add_response("list_provisioned_concurrency_configs", {"ProvisionedConcurrencyConfigs": []},
                      {"FunctionName": "courtside-stats"})
    with stub:
        assert lab04.restore_throttle(FakeSession(**{"lambda": lam})) == 0
    stub.assert_no_pending_responses()


def test_stage_throttle_reads_lowest_limit(monkeypatch):
    monkeypatch.setattr(lab04.labkit, "platform_param", lambda session, key, default=None: "abc123")
    api, stub = stubbed("apigatewayv2")
    stub.add_response("get_stage", {
        "StageName": "$default",
        "DefaultRouteSettings": {"ThrottlingRateLimit": 50.0, "ThrottlingBurstLimit": 100},
        "RouteSettings": {"GET /api/stats/{team}": {"ThrottlingRateLimit": 25.0}},
    }, {"ApiId": "abc123", "StageName": "$default"})
    with stub:
        assert lab04.stage_throttle(FakeSession(apigatewayv2=api)) == 25.0


def test_image_tags_handles_missing_repository():
    ecr, stub = stubbed("ecr")
    stub.add_client_error("describe_images", "RepositoryNotFoundException", expected_params={"repositoryName": "courtside-stats"})
    with stub:
        assert lab04.image_tags(FakeSession(ecr=ecr)) == []


def test_break_pull_detaches_policy_and_stops_tasks(monkeypatch):
    monkeypatch.setattr(lab04, "IAM_PROPAGATION_S", 0)
    ecs, ecs_stub = stubbed("ecs")
    iam, iam_stub = stubbed("iam")
    ecs_stub.add_response("describe_services", {"services": [
        {"status": "ACTIVE", "desiredCount": 2, "runningCount": 2, "pendingCount": 0}]},
        {"cluster": "courtside-fargate", "services": ["courtside-stats"]})
    iam_stub.add_response("detach_role_policy", {}, {"RoleName": "courtside-lab04-execution",
                                                     "PolicyArn": lab04.EXECUTION_POLICY_ARN})
    ecs_stub.add_response("list_tasks", {"taskArns": ["arn:t1", "arn:t2"]},
                          {"cluster": "courtside-fargate", "serviceName": "courtside-stats", "desiredStatus": "RUNNING"})
    for arn in ("arn:t1", "arn:t2"):
        ecs_stub.add_response("stop_task", {}, {"cluster": "courtside-fargate", "task": arn,
                                                "reason": "lab04 break: tasks replaced"})
    with ecs_stub, iam_stub:
        assert lab04.break_pull(FakeSession(ecs=ecs, iam=iam)) == 0
    ecs_stub.assert_no_pending_responses()
    iam_stub.assert_no_pending_responses()


def test_parser_knows_every_subcommand():
    parser = lab04.build_parser()
    for argv in (["env"], ["check", "all"], ["build", "--wait"], ["load", "--target", "lambda"],
                 ["break", "throttle"], ["restore", "all"], ["catchup"]):
        assert parser.parse_args(argv).run


def test_vpc_probe_reports_timeout(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")
    monkeypatch.setenv("SCORES_TABLE", "courtside-scores")
    spec = importlib.util.spec_from_file_location("vpc_probe", REPO / "src" / "lab04" / "vpc_probe" / "handler.py")
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)
    stub = Stubber(probe._ddb)
    stub.add_client_error("get_item", "RequestTimeout")
    stub.add_response("get_item", {"Item": {"game_id": {"S": "g001"}}},
                      {"TableName": "courtside-scores", "Key": {"game_id": {"S": "g001"}}})
    with stub:
        failed = probe.handler({})
        ok = probe.handler({})
    assert failed["ok"] is False and failed["error"] == "ClientError"
    assert ok == {**ok, "ok": True, "found": True}


@pytest.mark.parametrize("panel_file", ["src/web/panels/stats.js", "src/web/dev-fixtures/stats/routes.json"])
def test_panel_files_exist(panel_file):
    assert (REPO / panel_file).is_file()
