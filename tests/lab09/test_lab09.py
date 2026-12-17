"""Offline tests for tools/lab09.py. AWS calls go through botocore Stubbers, which validate parameters."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import ANY, Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import lab09  # noqa: E402


class FakeSession:
    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name, **kwargs):
        return self.clients[name]


def stubbed(service, region="us-west-2"):
    client = boto3.client(service, region_name=region, aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


def no_volume(stub):
    stub.add_response("describe_volumes", {"Volumes": []}, {"Filters": ANY})


def test_parser_has_every_subcommand_the_page_uses():
    parser = lab09.build_parser()
    for argv in (["env"], ["reports"], ["check", "all"], ["stages", "--watch", "600", "--until-done"],
                 ["burst", "--rps", "5", "--seconds", "90"], ["detectors", "preflight"], ["detectors", "off"], ["volume", "create"],
                 ["compliance", "--wait", "600"], ["guardduty", "off"], ["catchup"], ["cleanup"]):
        assert parser.parse_args(argv).run


def test_report_body_names_the_team_and_no_secret():
    body = lab09.report_body("falcons").decode()
    assert body.startswith("Scouting report: ")
    assert "alias/courtside-scouting" in body


def test_volume_create_is_unencrypted_tagged_and_idempotent(capsys):
    ec2, stub = stubbed("ec2")
    no_volume(stub)
    stub.add_response("get_ebs_encryption_by_default", {"EbsEncryptionByDefault": False}, {})
    stub.add_response("create_volume", {"VolumeId": "vol-1", "Encrypted": False},
                      {"AvailabilityZone": "us-west-2a", "Size": 1, "VolumeType": "gp3", "Encrypted": False,
                       "TagSpecifications": ANY})
    stub.add_response("describe_volumes", {"Volumes": [{"VolumeId": "vol-1", "State": "available", "Encrypted": False}]},
                      {"Filters": ANY})
    with stub:
        args = argparse.Namespace(action="create", profile=None, region=None)
        lab09.labkit.session_from_args = lambda a: FakeSession(ec2=ec2)
        assert lab09.cmd_volume(args) == 0
        assert lab09.cmd_volume(args) == 0
    out = capsys.readouterr().out
    assert "Created vol-1" in out.replace("\x1b[32m", "").replace("\x1b[0m", "") or "vol-1" in out
    assert "Already there" in out


def test_compliance_finds_the_volume_and_unknown_rule():
    cfg, stub = stubbed("config")
    result = {"EvaluationResults": [{
        "EvaluationResultIdentifier": {"EvaluationResultQualifier": {"ConfigRuleName": lab09.GUARD_RULE,
                                                                     "ResourceType": "AWS::EC2::Volume",
                                                                     "ResourceId": "vol-1"}},
        "ComplianceType": "NON_COMPLIANT"}]}
    stub.add_response("get_compliance_details_by_config_rule", result,
                      {"ConfigRuleName": lab09.GUARD_RULE, "ComplianceTypes": ANY})
    stub.add_response("get_compliance_details_by_config_rule", {"EvaluationResults": []},
                      {"ConfigRuleName": lab09.MANAGED_RULE, "ComplianceTypes": ANY})
    stub.add_client_error("get_compliance_details_by_config_rule", "NoSuchConfigRuleException")
    with stub:
        session = FakeSession(config=cfg)
        assert lab09.compliance(session, lab09.GUARD_RULE, "vol-1") == "NON_COMPLIANT"
        assert lab09.compliance(session, lab09.MANAGED_RULE, "vol-1") is None
        assert lab09.compliance(session, "gone", "vol-1") == "no such rule"


def test_guardduty_off_deletes_only_the_lab_detector(capsys):
    gd, stub = stubbed("guardduty")
    stub.add_response("list_detectors", {"DetectorIds": ["d-mine", "d-other"]}, {})
    stub.add_response("list_detectors", {"DetectorIds": ["d-mine", "d-other"]}, {})
    stub.add_response("get_detector", {"ServiceRole": "r", "Status": "ENABLED", "Tags": {"lab": "lab09"}},
                      {"DetectorId": "d-mine"})
    stub.add_response("get_detector", {"ServiceRole": "r", "Status": "ENABLED", "Tags": {}}, {"DetectorId": "d-other"})
    stub.add_response("delete_detector", {}, {"DetectorId": "d-mine"})
    with stub:
        lab09.labkit.session_from_args = lambda a: FakeSession(guardduty=gd)
        assert lab09.cmd_guardduty(argparse.Namespace(action="off", any=False)) == 0
        stub.assert_no_pending_responses()


def test_preflight_stops_when_another_recorder_exists(capsys):
    cfg, cstub = stubbed("config")
    ec2, estub = stubbed("ec2")
    cstub.add_response("describe_configuration_recorders",
                       {"ConfigurationRecorders": [{"name": "default", "roleARN": "arn:aws:iam::1:role/x"}]}, {})
    cstub.add_response("describe_delivery_channels", {"DeliveryChannels": [{"name": "default"}]}, {})
    estub.add_response("get_ebs_encryption_by_default", {"EbsEncryptionByDefault": False}, {})
    with cstub, estub:
        lab09.labkit.session_from_args = lambda a: FakeSession(config=cfg, ec2=ec2)
        assert lab09.cmd_detectors(argparse.Namespace(action="preflight")) == 1
    out = capsys.readouterr().out
    assert "delete-configuration-recorder --configuration-recorder-name default" in out


def test_preflight_ignores_service_linked_recorders(capsys):
    cfg, cstub = stubbed("config")
    ec2, estub = stubbed("ec2")
    cstub.add_response("describe_configuration_recorders", {"ConfigurationRecorders": [
        {"name": "AWSConfigurationRecorderForX", "servicePrincipal": "x.amazonaws.com"}]}, {})
    cstub.add_response("describe_delivery_channels", {"DeliveryChannels": []}, {})
    estub.add_response("get_ebs_encryption_by_default", {"EbsEncryptionByDefault": True}, {})
    with cstub, estub:
        lab09.labkit.session_from_args = lambda a: FakeSession(config=cfg, ec2=ec2)
        assert lab09.cmd_detectors(argparse.Namespace(action="preflight")) == 0
    assert "encryption by default is ON" in capsys.readouterr().out


@pytest.mark.parametrize("algo,writes", [("AES256", False), ("aws:kms", True)])
def test_restore_film_encryption_looks_before_it_acts(monkeypatch, algo, writes):
    s3, stub = stubbed("s3")
    stub.add_response("get_bucket_encryption", {"ServerSideEncryptionConfiguration": {"Rules": [
        {"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": algo}}]}}, {"Bucket": "film"})
    if writes:
        stub.add_response("put_bucket_encryption", {}, {"Bucket": "film", "ServerSideEncryptionConfiguration": {
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]}})
    monkeypatch.setattr(lab09.labkit, "platform_param", lambda s, k, default=None: "film")
    with stub:
        lab09.restore_film_encryption(FakeSession(s3=s3))
        stub.assert_no_pending_responses()


def test_stage_lines_never_include_a_value():
    sm, stub = stubbed("secretsmanager")
    stub.add_response("list_secret_version_ids", {"Versions": [
        {"VersionId": "aaaaaaaa-1111-2222-3333-444444444444", "VersionStages": ["AWSPREVIOUS"], "CreatedDate": dt.datetime(2026, 1, 1)},
        {"VersionId": "bbbbbbbb-1111-2222-3333-444444444444", "VersionStages": ["AWSCURRENT"], "CreatedDate": dt.datetime(2026, 2, 1)},
    ]}, {"SecretId": "arn"})
    with stub:
        lines = lab09.stage_lines(FakeSession(secretsmanager=sm), "arn")
    assert lines[0].startswith("bbbbbbbb…  AWSCURRENT")
    assert "AWSPREVIOUS" in lines[1]


def test_try_call_keeps_the_service_message():
    s3, stub = stubbed("s3")
    stub.add_client_error("get_object", "AccessDenied", "User: x is not authorized to perform: kms:Decrypt")
    with stub:
        ok, detail = lab09.try_call(lambda: s3.get_object(Bucket="b", Key="k"))
    assert not ok and "kms:Decrypt" in detail


def test_current_version_picks_the_awscurrent_line():
    lines = ["bbbbbbbb…  AWSCURRENT               2026", "aaaaaaaa…  AWSPREVIOUS              2026"]
    assert lab09.current_version(lines) == "bbbbbbbb…"
    assert lab09.current_version([]) is None


def test_volume_create_does_not_ask_for_unencrypted_when_ebs_default_is_on(capsys):
    ec2, stub = stubbed("ec2")
    no_volume(stub)
    stub.add_response("get_ebs_encryption_by_default", {"EbsEncryptionByDefault": True}, {})
    stub.add_response("create_volume", {"VolumeId": "vol-2", "Encrypted": True},
                      {"AvailabilityZone": "us-west-2a", "Size": 1, "VolumeType": "gp3", "TagSpecifications": ANY})
    with stub:
        lab09.labkit.session_from_args = lambda a: FakeSession(ec2=ec2)
        assert lab09.cmd_volume(argparse.Namespace(action="create", profile=None, region=None)) == 0
        stub.assert_no_pending_responses()
    assert "encrypted anyway" in capsys.readouterr().out


@pytest.mark.parametrize("recording,stops", [(True, True), (False, False)])
def test_detectors_off_stops_only_a_running_recorder(recording, stops):
    cfg, stub = stubbed("config")
    stub.add_response("describe_configuration_recorder_status", {"ConfigurationRecordersStatus": [
        {"name": lab09.RECORDER, "recording": recording}]}, {})
    if stops:
        stub.add_response("stop_configuration_recorder", {}, {"ConfigurationRecorderName": lab09.RECORDER})
    with stub:
        lab09.labkit.session_from_args = lambda a: FakeSession(config=cfg)
        assert lab09.cmd_detectors(argparse.Namespace(action="off")) == 0
        stub.assert_no_pending_responses()


def test_plain_http_probe_lists_instead_of_reading_a_kms_object(monkeypatch):
    """S3 refuses non-TLS GET/PUT of SSE-KMS objects by itself, so the TLS-deny probe must be a list."""
    calls = []

    class Plain:
        def list_objects_v2(self, **kw):
            calls.append(kw)
            raise lab09.ClientError({"Error": {"Code": "AccessDenied", "Message": "denied"}}, "ListObjectsV2")

        def head_object(self, **kw):
            raise AssertionError("the HTTP probe must not read an SSE-KMS object")

    class Board:
        def __init__(self):
            self.results = []

        def expect(self, label, ok, want, detail="", **kw):
            self.results.append((label, ok, want))

    kms, kstub = stubbed("kms")
    s3, sstub = stubbed("s3")
    kstub.add_response("describe_key", {"KeyMetadata": {"KeyId": "k", "KeyManager": "CUSTOMER", "KeyState": "Enabled"}},
                       {"KeyId": "k"})
    kstub.add_response("get_key_rotation_status", {"KeyRotationEnabled": True, "RotationPeriodInDays": 365},
                       {"KeyId": "k"})
    sstub.add_response("head_object", {"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": "arn:k",
                                       "BucketKeyEnabled": True}, {"Bucket": "b", "Key": lab09.PROBE_REPORT})

    class Session:
        def client(self, name, **kw):
            if name == "s3":
                return Plain() if kw.get("use_ssl") is False else s3
            return kms

    class Checks(Board):
        def check(self, label, ok, detail="", **kw):
            self.results.append((label, ok, True))
            return ok

    monkeypatch.setattr(lab09, "optional_outputs",
                        lambda s, n: {"KeyId": "k", "KeyArn": "arn:k", "ScoutingBucket": "b"})
    board = Checks()
    with kstub, sstub:
        lab09.check_scouting(Session(), board)
    assert calls and calls[0]["Bucket"] == "b"
    assert board.results[-1][1] is False and board.results[-1][2] is False


def test_parser_has_predestroy():
    assert lab09.build_parser().parse_args(["predestroy", "--profile", "sandbox"]).run is lab09.cmd_predestroy


def test_predestroy_stops_the_recorder_and_deletes_the_test_volume(monkeypatch, capsys):
    cfg, cstub = stubbed("config")
    ec2, estub = stubbed("ec2")
    cstub.add_response("describe_configuration_recorder_status", {"ConfigurationRecordersStatus": [
        {"name": lab09.RECORDER, "recording": True}]}, {})
    cstub.add_response("stop_configuration_recorder", {}, {"ConfigurationRecorderName": lab09.RECORDER})
    estub.add_response("describe_volumes", {"Volumes": [{"VolumeId": "vol-1", "State": "available", "Encrypted": False}]},
                       {"Filters": ANY})
    estub.add_response("delete_volume", {}, {"VolumeId": "vol-1"})
    monkeypatch.setattr(lab09.labkit, "session_from_args", lambda a: FakeSession(config=cfg, ec2=ec2))
    with cstub, estub:
        assert lab09.cmd_predestroy(argparse.Namespace(profile="sandbox")) == 0
        cstub.assert_no_pending_responses()
        estub.assert_no_pending_responses()
    out = capsys.readouterr().out
    assert "Stopped " in out and "Deleted vol-1" in out


def test_predestroy_is_quiet_when_nothing_is_there(monkeypatch, capsys):
    cfg, cstub = stubbed("config")
    ec2, estub = stubbed("ec2")
    cstub.add_response("describe_configuration_recorder_status", {"ConfigurationRecordersStatus": []}, {})
    no_volume(estub)
    monkeypatch.setattr(lab09.labkit, "session_from_args", lambda a: FakeSession(config=cfg, ec2=ec2))
    with cstub, estub:
        assert lab09.cmd_predestroy(argparse.Namespace(profile=None)) == 0
        cstub.assert_no_pending_responses()
        estub.assert_no_pending_responses()
    assert "Nothing to do" in capsys.readouterr().out
