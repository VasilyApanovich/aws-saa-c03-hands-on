"""Offline tests for tools/lab10.py: the drill's arithmetic, the bad write's choice of victims, and the repair rule."""

import argparse
import json
import random

import boto3
from botocore.stub import Stubber

import lab00
import lab10


def ev(n, t, ok, status=200, read=None):
    return {"n": n, "t": float(t), "ok": ok, "status": status, "read": n if ok and read is None else read}


def client(service):
    return boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="y")


class FakeSession:
    def __init__(self, clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


def test_clean_drill_measures_nothing():
    events = [ev(n, 100 + n, True) for n in range(1, 31)]
    s = lab10.summarize_drill(events, 131.0, 30)
    assert s["errors"] == 0 and s["rto_s"] == 0 and s["lost"] == 0 and s["recovered"]


def test_gap_is_longest_stretch_without_a_success_minus_the_interval():
    events = [ev(n, 100 + n, True) for n in range(1, 11)]
    events += [ev(n, 100 + n, False, 502) for n in range(11, 25)]
    events += [ev(n, 100 + n, True) for n in range(25, 41)]
    s = lab10.summarize_drill(events, 141.0, 40)
    assert s["errors"] == 14
    assert s["rto_s"] == 14.0            # last success at 110, next at 125: 15 s minus the 1 s interval
    assert s["outage_from"] == 110.0 and s["outage_to"] == 125.0
    assert s["statuses"] == {"502": 14}
    assert s["lost"] == 0


def test_an_outage_still_running_at_the_end_is_not_recovered():
    events = [ev(1, 101, True), ev(2, 102, False, "timeout"), ev(3, 103, False, 503)]
    s = lab10.summarize_drill(events, 110.0, 1)
    assert not s["recovered"] and s["rto_s"] == 8.0


def test_lost_acknowledged_writes_are_the_rpo():
    events = [ev(n, 100 + n, True) for n in range(1, 6)]
    s = lab10.summarize_drill(events, 106.0, 3)
    assert s["lost"] == 2
    row = lab10.result_row("lose-az", s)
    assert row.startswith("| lose-az | measured RTO 0 s | measured RPO 2 acknowledged write(s) lost")


def test_backoff_grows_and_is_capped():
    delays = lab10.backoff_delays(5, base=0.1, cap=1.0, rng=random.Random(1))
    assert len(delays) == 5
    assert all(0 <= d <= min(1.0, 0.1 * 2 ** k) for k, d in enumerate(delays))


def test_bad_write_picks_the_latest_final_games_only():
    items = [
        {"game_id": "g001", "date": "2026-01-01", "status": "final"},
        {"game_id": "g002", "date": "2026-01-03", "status": "final"},
        {"game_id": "g003", "date": "2026-01-03", "status": "final"},
        {"game_id": "g004", "date": "2026-01-05", "status": "scheduled"},
        {"game_id": "drill-lab10-x", "status": "final"},
        {"game_id": "g005", "date": "2026-01-02", "status": "final"},
    ]
    assert [i["game_id"] for i in lab10.latest_finals(items)] == ["g003", "g002", "g005"]


def test_repair_touches_only_what_changed_inside_the_bad_write_window():
    copy = [{"game_id": "g001", "home_score": 90, "away_score": 80, "status": "final", "updated_at": "2026-11-16T10:00:00Z"},
            {"game_id": "g007", "home_score": 0, "away_score": 0, "status": "scheduled", "updated_at": "2026-11-16T10:00:00Z"},
            {"game_id": "g002", "home_score": 70, "away_score": 75, "status": "final", "updated_at": "2026-11-16T10:00:00Z"}]
    live = [{"game_id": "g001", "home_score": 80, "away_score": 90, "status": "final", "updated_at": "2026-11-16T18:00:01Z"},
            {"game_id": "g007", "home_score": 99, "away_score": 97, "status": "final", "updated_at": "2026-11-16T18:20:00.123456Z"},
            {"game_id": "g002", "home_score": 70, "away_score": 75, "status": "final", "updated_at": "2026-11-16T10:00:00Z"}]
    diffs = lab10.diff_tables(live, copy)
    assert [d[0] for d in diffs] == ["g001", "g007"]
    damaged, other = lab10.split_damage(diffs, "2026-11-16T18:00:00Z", "2026-11-16T18:00:02Z")
    assert [d[0] for d in damaged] == ["g001"]
    assert [d[0] for d in other] == ["g007"]


def test_a_copy_restored_after_the_bad_write_is_refused():
    good = [{"game_id": "g007", "updated_at": "2026-11-16T10:00:00Z"},
            {"game_id": "g008", "updated_at": "2026-11-16T10:00:00Z"}]
    late = [{"game_id": "g007", "updated_at": "2026-11-16T18:00:01Z"},
            {"game_id": "g008", "updated_at": "2026-11-16T10:00:00Z"},
            {"game_id": "g001", "updated_at": "2026-11-16T19:00:00Z"}]
    games, at = ["g007", "g008"], "2026-11-16T18:00:00Z"
    assert lab10.copy_holds_damage(good, games, at) == []
    assert lab10.copy_holds_damage(late, games, at) == ["g007"]


def test_season_check_uses_gamesim_scores():
    want = lab00.final_result("g001")
    good = {"game_id": "g001", "status": "final", "home_score": want["home_score"], "away_score": want["away_score"]}
    swapped = dict(good, home_score=want["away_score"], away_score=want["home_score"])
    assert lab10.season_problems([good, {"game_id": "g020", "status": "scheduled", "home_score": 0, "away_score": 0}],
                                 lab00.final_result) == []
    assert len(lab10.season_problems([swapped], lab00.final_result)) == 1


def test_plain_turns_attribute_values_into_python():
    assert lab10.plain({"game_id": {"S": "g001"}, "home_score": {"N": "97"}}) == {"game_id": "g001", "home_score": 97}


def test_ssm_owner_check_ignores_our_own_endpoints():
    eps = [
        {"VpcId": "vpc-1", "VpcEndpointType": "Interface", "ServiceName": "com.amazonaws.us-west-2.ssm", "State": "available",
         "PrivateDnsEnabled": True, "Tags": [{"Key": "aws:cloudformation:stack-name", "Value": "Session-GameDay"}]},
        {"VpcId": "vpc-1", "VpcEndpointType": "Interface", "ServiceName": "com.amazonaws.us-west-2.ssmmessages",
         "State": "available", "PrivateDnsEnabled": True, "Tags": [{"Key": "aws:cloudformation:stack-name", "Value": "Session-Fleet"}]},
        {"VpcId": "vpc-1", "VpcEndpointType": "Gateway", "ServiceName": "com.amazonaws.us-west-2.s3", "State": "available"},
    ]
    assert lab10.ssm_endpoint_owners(eps, "vpc-1") == ["Session-Fleet"]


def test_read_bad_write_returns_none_when_absent_and_parses_when_present():
    ssm = client("ssm")
    with Stubber(ssm) as st:
        st.add_client_error("get_parameter", "ParameterNotFound", expected_params={"Name": lab10.BAD_WRITE_PARAM})
        assert lab10.read_bad_write(FakeSession({"ssm": ssm})) is None
    record = {"at": "2026-11-16T18:00:00Z", "until": "2026-11-16T18:00:01Z", "restore_to": "2026-11-16T17:59:59Z", "games": ["g012"]}
    with Stubber(ssm) as st:
        st.add_response("get_parameter", {"Parameter": {"Name": lab10.BAD_WRITE_PARAM, "Value": json.dumps(record)}},
                        {"Name": lab10.BAD_WRITE_PARAM})
        assert lab10.read_bad_write(FakeSession({"ssm": ssm}))["games"] == ["g012"]


def test_restore_az_looks_before_it_acts():
    asg = client("autoscaling")
    out = {"AsgName": lab10.ASG_NAME, "InstanceSubnets": "subnet-a,subnet-b"}
    grp = {"AutoScalingGroupName": lab10.ASG_NAME, "MinSize": 2, "MaxSize": 3, "DesiredCapacity": 2, "DefaultCooldown": 300,
           "AvailabilityZones": ["us-west-2b"], "HealthCheckType": "ELB", "CreatedTime": "2026-11-16T00:00:00Z",
           "VPCZoneIdentifier": "subnet-b"}
    with Stubber(asg) as st:
        st.add_response("describe_auto_scaling_groups", {"AutoScalingGroups": [grp]}, {"AutoScalingGroupNames": [lab10.ASG_NAME]})
        st.add_response("update_auto_scaling_group", {},
                        {"AutoScalingGroupName": lab10.ASG_NAME, "VPCZoneIdentifier": "subnet-a,subnet-b"})
        assert lab10.restore_az(FakeSession({"autoscaling": asg}), out) == 0
    with Stubber(asg) as st:
        st.add_response("describe_auto_scaling_groups",
                        {"AutoScalingGroups": [dict(grp, VPCZoneIdentifier="subnet-b,subnet-a")]},
                        {"AutoScalingGroupNames": [lab10.ASG_NAME]})
        assert lab10.restore_az(FakeSession({"autoscaling": asg}), out) == 0   # no update call stubbed: none made


def test_part4_drill_length_is_accepted_and_under_the_cap():
    args = lab10.build_parser().parse_args(["drill", "--label", "single-az", "--seconds", "1200"])
    assert args.seconds == 1200 and args.seconds <= lab10.MAX_DRILL_S


SCORES_PARAM = {"Name": "/courtside/scores/table"}


def _predestroy_session(table=None, bad_write=None, composite=True):
    """Stubbed ssm, dynamodb and cloudwatch for cmd_predestroy, queued in call order."""
    ssm, ddb, cw = client("ssm"), client("dynamodb"), client("cloudwatch")
    s_ssm, s_ddb, s_cw = Stubber(ssm), Stubber(ddb), Stubber(cw)
    s_ssm.add_response("get_parameter", {"Parameter": {"Name": SCORES_PARAM["Name"], "Value": "courtside-scores"}}, SCORES_PARAM)
    if table is None:
        s_ddb.add_client_error("describe_table", "ResourceNotFoundException", expected_params={"TableName": lab10.COPY_TABLE})
    else:
        s_ddb.add_response("describe_table", {"Table": {"TableName": lab10.COPY_TABLE, "TableStatus": table}},
                           {"TableName": lab10.COPY_TABLE})
        if bad_write:
            s_ssm.add_response("get_parameter", {"Parameter": {"Name": lab10.BAD_WRITE_PARAM, "Value": json.dumps(bad_write)}},
                               {"Name": lab10.BAD_WRITE_PARAM})
        else:
            s_ssm.add_client_error("get_parameter", "ParameterNotFound", expected_params={"Name": lab10.BAD_WRITE_PARAM})
        if table == "ACTIVE" and not bad_write:
            s_ddb.add_response("delete_table", {}, {"TableName": lab10.COPY_TABLE})
    s_cw.add_response("describe_alarms", {"CompositeAlarms": [{"AlarmName": lab10.COMPOSITE}] if composite else []},
                      {"AlarmNames": [lab10.COMPOSITE], "AlarmTypes": ["CompositeAlarm"]})
    if composite:
        s_cw.add_response("delete_alarms", {}, {"AlarmNames": [lab10.COMPOSITE]})
    return FakeSession({"ssm": ssm, "dynamodb": ddb, "cloudwatch": cw}), (s_ssm, s_ddb, s_cw)


def _run_predestroy(monkeypatch, session, stubs):
    monkeypatch.setattr(lab10.labkit, "session_from_args", lambda a: session)
    for st in stubs:
        st.activate()
    code = lab10.cmd_predestroy(argparse.Namespace(profile="sandbox"))
    for st in stubs:
        st.assert_no_pending_responses()
    return code


def test_parser_has_predestroy():
    assert lab10.build_parser().parse_args(["predestroy", "--profile", "sandbox"]).run is lab10.cmd_predestroy


def test_predestroy_deletes_only_the_restored_copy_and_the_composite(monkeypatch, capsys):
    assert _run_predestroy(monkeypatch, *_predestroy_session(table="ACTIVE")) == 0
    out = capsys.readouterr().out
    assert f"Deleting {lab10.COPY_TABLE}" in out and f"Deleted the composite alarm {lab10.COMPOSITE}" in out


def test_predestroy_is_quiet_when_nothing_is_there(monkeypatch, capsys):
    assert _run_predestroy(monkeypatch, *_predestroy_session(table=None, composite=False)) == 0
    assert "not there" in capsys.readouterr().out


def test_predestroy_keeps_the_copy_while_a_repair_needs_it(monkeypatch, capsys):
    record = {"at": "2026-11-16T18:00:00Z", "until": "2026-11-16T18:00:01Z", "restore_to": "2026-11-16T17:59:59Z", "games": []}
    assert _run_predestroy(monkeypatch, *_predestroy_session(table="ACTIVE", bad_write=record, composite=False)) == 0
    assert f"Kept {lab10.COPY_TABLE}" in capsys.readouterr().out


def test_predestroy_fails_while_the_restore_is_still_running(monkeypatch):
    assert _run_predestroy(monkeypatch, *_predestroy_session(table="CREATING", composite=False)) == 1


def test_predestroy_never_deletes_the_scores_table(monkeypatch):
    ssm = client("ssm")
    with Stubber(ssm) as st:
        st.add_response("get_parameter", {"Parameter": {"Name": SCORES_PARAM["Name"], "Value": lab10.COPY_TABLE}}, SCORES_PARAM)
        monkeypatch.setattr(lab10.labkit, "session_from_args", lambda a: FakeSession({"ssm": ssm}))
        try:
            lab10.cmd_predestroy(argparse.Namespace(profile=None))
        except SystemExit as stop:
            assert stop.code != 0
        else:
            raise AssertionError("predestroy went on with the platform's own table")
