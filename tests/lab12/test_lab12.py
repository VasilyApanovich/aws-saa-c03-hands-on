"""Offline tests for tools/lab12.py: the arithmetic and parsing the page relies on, and the calls cleanup makes."""

import json
from datetime import datetime, timedelta, timezone

import boto3
from botocore.stub import Stubber

import gamesim
import lab12
import labkit

SANDBOX = "222233334444"


class FakeSession:
    def __init__(self, clients):
        self.clients = clients

    def client(self, name, **_):
        return self.clients[name]


def client(service):
    return boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="y")


def test_quiet_tail_needs_three_minutes_and_reads_the_last_three():
    t0 = datetime(2026, 11, 17, tzinfo=timezone.utc)
    film = 21_000_000
    pts = [{"Timestamp": t0 + timedelta(minutes=i), "Sum": v} for i, v in enumerate([film, film, 4000, 3000, 5000])]
    assert lab12.quiet_tail(pts) is True
    assert lab12.quiet_tail(pts[:4]) is False
    assert lab12.quiet_tail(pts[:2]) is None


def test_a_film_a_minute_is_about_900_gb_a_month():
    assert round(lab12.gb_per_month(21_000_000 * 10, 10)) == 907


def test_heartbeat_freshness():
    now = datetime(2026, 11, 17, 12, 0, tzinfo=timezone.utc)
    assert lab12.fresh({"at": "2026-11-17T11:58:30Z"}, now)
    assert not lab12.fresh({"at": "2026-11-17T11:50:00Z"}, now)
    assert not lab12.fresh(None, now)


def test_both_budget_files_are_valid_and_the_answer_targets_the_sandbox():
    starter = json.loads(lab12.budget_file(False).read_text())
    assert starter["Budget"]["FilterExpression"] == {} and starter["Notifications"] == []
    answer = lab12.fill_budget(json.loads(lab12.budget_file(True).read_text()), SANDBOX)
    assert lab12.budget_targets_sandbox(answer["Budget"], SANDBOX)
    stub_budgets = client("budgets")
    with Stubber(stub_budgets) as st:  # the request shape the tool sends is valid for the service model
        st.add_response("create_budget", {}, {
            "AccountId": "111122223333", "Budget": answer["Budget"],
            "NotificationsWithSubscribers": [{"Notification": n, "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "a@example.com"}]}
                                             for n in answer["Notifications"]]})
        stub_budgets.create_budget(AccountId="111122223333", Budget=answer["Budget"], NotificationsWithSubscribers=[
            {"Notification": n, "Subscribers": [{"SubscriptionType": "EMAIL", "Address": "a@example.com"}]}
            for n in answer["Notifications"]])


def test_legacy_budget_form_is_valid_and_still_targets_the_sandbox():
    answer = lab12.fill_budget(json.loads(lab12.budget_file(True).read_text()), SANDBOX)
    legacy = lab12.legacy_budget(answer["Budget"])
    assert "FilterExpression" not in legacy and "Metrics" not in legacy
    assert lab12.budget_targets_sandbox(legacy, SANDBOX)
    assert lab12.legacy_budget({"FilterExpression": {"Tags": {"Key": "billing"}}}) is None
    stub_budgets = client("budgets")
    with Stubber(stub_budgets) as st:
        st.add_response("create_budget", {}, {"AccountId": "111122223333", "Budget": legacy})
        stub_budgets.create_budget(AccountId="111122223333", Budget=legacy)


def test_tag_group_names_no_tag_key():
    assert lab12.tag_group("billing$session") == "session"
    assert lab12.tag_group("billing$") == "(no tag key)"


def test_remaining_games_after_lab5_catchup_are_the_second_half():
    sched = gamesim.schedule()
    statuses = {g["game_id"]: "final" for g in sched[:12]}
    games, _ = lab12.remaining_games(sched, statuses)
    assert [g["game_id"] for g in games] == [f"g{i:03d}" for i in range(13, 25)]
    games, note = lab12.remaining_games(sched, {g["game_id"]: "final" for g in sched[:22]})
    assert len(games) == 12 and "second half" in note


def test_projection_adds_real_and_expected_wins():
    finals = [{"home": "falcons", "away": "comets", "home_score": "100", "away_score": "90"}]
    results = [{"home": "comets", "away": "falcons", "home_win_pct": 25.0}]
    rows = {r[0]: r for r in lab12.projection(finals, results)}
    assert rows["falcons"] == ("falcons", 1, 0, 1.8, 0.2)
    assert rows["comets"] == ("comets", 0, 1, 0.2, 1.8)


def test_ssm_owner_check_names_the_stack():
    eps = [{"VpcId": "vpc-1", "VpcEndpointType": "Interface", "ServiceName": "com.amazonaws.us-west-2.ssm",
            "State": "available", "PrivateDnsEnabled": True,
            "Tags": [{"Key": "aws:cloudformation:stack-name", "Value": "Session-Fleet"}]},
           {"VpcId": "vpc-1", "VpcEndpointType": "Gateway", "ServiceName": "com.amazonaws.us-west-2.s3", "State": "available"}]
    assert lab12.ssm_endpoint_owners(eps, "vpc-1") == ["Session-Fleet"]


def test_cleanup_removes_only_lab12_and_missing_route_tables():
    ec2, ssm = client("ec2"), client("ssm")
    s = FakeSession({"ec2": ec2, "ssm": ssm})
    with Stubber(ec2) as e, Stubber(ssm) as p:
        p.add_response("get_parameter", {"Parameter": {"Name": "/courtside/network/vpc-id", "Value": "vpc-1"}})
        e.add_response("describe_vpc_endpoints", {"VpcEndpoints": [{"VpcEndpointId": "vpce-1", "State": "available",
                                                                     "RouteTableIds": ["rtb-a", "rtb-w", "rtb-gone"]}]})
        e.add_response("describe_route_tables", {"RouteTables": [{"RouteTableId": "rtb-a", "Tags": [{"Key": "lab", "Value": "lab02"}]}]})
        e.add_response("describe_route_tables", {"RouteTables": [{"RouteTableId": "rtb-w", "Tags": [{"Key": "lab", "Value": "lab12"}]}]})
        e.add_client_error("describe_route_tables", "InvalidRouteTableID.NotFound")
        e.add_response("modify_vpc_endpoint", {"Return": True},
                       {"VpcEndpointId": "vpce-1", "RemoveRouteTableIds": ["rtb-w", "rtb-gone"]})
        labkit_session = labkit.session_from_args
        try:
            labkit.session_from_args = lambda args, region=None: s
            assert lab12.cmd_cleanup(None) == 0
        finally:
            labkit.session_from_args = labkit_session
        e.assert_no_pending_responses()


def test_help_needs_no_credentials():
    parser = lab12.build_parser()
    assert parser.parse_args(["check", "nat"]).part == "nat"
    assert parser.parse_args(["season", "start"]).sims == lab12.SEASON_SIMS
