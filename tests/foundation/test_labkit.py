"""labkit: pure helpers, and the AWS-facing helpers through botocore's Stubber."""

import argparse
import io
import json
import shlex
import subprocess
import threading
from http.server import ThreadingHTTPServer

import pytest
from botocore.exceptions import ClientError, TokenRetrievalError

import labkit
from labkit import Checklist


def denied(code="AccessDenied"):
    return ClientError({"Error": {"Code": code, "Message": "no"}}, "GetObject")


# ---------------------------------------------------------------- pure parts

def test_print_env_is_safe_for_eval():
    out = io.StringIO()
    labkit.print_env({"API_URL": "https://x.example/a b", "TRICKY": "it's $HOME", "SKIP": None}, file=out)
    lines = out.getvalue().splitlines()
    assert lines[0] == "export API_URL='https://x.example/a b'"
    assert len(lines) == 2
    # What the shell would assign:
    assert shlex.split(lines[1].split("=", 1)[1]) == ["it's $HOME"]
    result = subprocess.run(["sh", "-c", out.getvalue() + 'printf %s "$TRICKY"'], capture_output=True, text=True)
    assert result.stdout == "it's $HOME"


def test_print_env_rejects_bad_names():
    with pytest.raises(ValueError):
        labkit.print_env({"BAD-NAME": "x"}, file=io.StringIO())


def test_attempt_classifies_denied_and_reraises_others():
    assert labkit.attempt(lambda: 42) == (True, 42)

    def refuse():
        raise denied("AccessDeniedException")
    assert labkit.attempt(refuse) == (False, "AccessDeniedException")

    def missing():
        raise ClientError({"Error": {"Code": "NoSuchKey", "Message": "x"}}, "GetObject")
    with pytest.raises(ClientError):
        labkit.attempt(missing)


def test_sign_in_errors_are_recognised():
    assert labkit.is_sign_in_error(TokenRetrievalError(provider="sso", error_msg="expired"))
    assert labkit.is_sign_in_error(ClientError({"Error": {"Code": "ExpiredToken"}}, "GetCallerIdentity"))
    assert not labkit.is_sign_in_error(denied())


def test_checklist_counts_and_exit_status():
    out = io.StringIO()
    board = Checklist("Part 1", out=out)
    board.passed("a")
    assert board.check("b", True)
    assert board.expect("c", False, False, "AccessDenied")
    assert board.finish() == 0
    board.expect("d", True, False, hint="look closer")
    board.fail("e", "why")
    assert board.failures == 2 and board.finish() == 1
    text = out.getvalue()
    assert "expected DENIED, got ALLOWED" in text and "hint: look closer" in text and "2 check(s) failing" in text


def test_percentiles():
    values = list(range(1, 101))
    assert labkit._percentile(values, 50) == 50
    assert labkit._percentile(values, 95) == 95
    assert labkit._percentile(values, 99) == 99
    assert labkit._percentile([], 50) is None


def test_wait_until_returns_value_or_none():
    calls = iter([0, 0, "ready"])
    assert labkit.wait_until(lambda: next(calls), timeout=5, interval=0.01, out=io.StringIO()) == "ready"
    assert labkit.wait_until(lambda: False, timeout=0.05, interval=0.01, out=io.StringIO()) is None


def test_add_common_args():
    parser = labkit.add_common_args(argparse.ArgumentParser())
    args = parser.parse_args(["--region", "us-east-1", "--profile", "other"])
    assert args.region == "us-east-1" and args.profile == "other"
    with pytest.raises(SystemExit):
        parser.parse_args(["--region", "eu-west-1"])


def test_load_config_missing_stops(tmp_path, capsys):
    assert labkit.load_config(required=False, path=tmp_path / "nope.json") == {}
    with pytest.raises(SystemExit):
        labkit.load_config(path=tmp_path / "nope.json")
    assert "courtside.py init" in capsys.readouterr().out


# ---------------------------------------------------------------- sessions

CONFIG = {"managementAccountId": "111111111111", "sandboxAccountId": "222222222222", "region": "us-west-2",
          "auditorExternalId": "courtside-audit-abc", "sandboxProfile": "sandbox", "managementProfile": "default"}


def test_sandbox_session_accepts_the_sandbox(monkeypatch, identity_of):
    session = identity_of("222222222222")
    monkeypatch.setattr(labkit, "profile_session", lambda profile, region=None: session)
    assert labkit.sandbox_session(config=CONFIG) is session


def test_sandbox_session_refuses_the_management_account(monkeypatch, identity_of, capsys):
    monkeypatch.setattr(labkit, "profile_session", lambda profile, region=None: identity_of("111111111111"))
    with pytest.raises(SystemExit) as stop:
        labkit.sandbox_session(config=CONFIG)
    assert stop.value.code == 2
    assert "I will not run there" in capsys.readouterr().out


def test_management_session_checks_its_account(monkeypatch, identity_of):
    monkeypatch.setattr(labkit, "profile_session", lambda profile, region=None: identity_of("222222222222"))
    with pytest.raises(SystemExit):
        labkit.management_session(config=CONFIG)


def test_expired_sign_in_says_aws_login(fake_session, capsys):
    fake_session.stub("sts").add_client_error("get_caller_identity", "ExpiredToken", "expired")
    with pytest.raises(SystemExit):
        labkit.whoami(fake_session)
    assert "aws login --profile" in capsys.readouterr().out


# ---------------------------------------------------------------- stacks

def _stack(status="CREATE_COMPLETE", outputs=None):
    return {"Stacks": [{"StackName": "Lab03-StatsFleet", "CreationTime": "2026-11-01T00:00:00Z", "StackStatus": status,
                        "Outputs": outputs or []}]}


def test_stack_outputs(fake_session):
    fake_session.stub("cloudformation").add_response(
        "describe_stacks",
        _stack(outputs=[{"OutputKey": "AlbUrl", "OutputValue": "http://alb"}, {"OutputKey": "Asg", "OutputValue": "asg-1"}]),
        {"StackName": "Lab03-StatsFleet"})
    outputs = labkit.stack_outputs(fake_session, "Lab03-StatsFleet")
    assert outputs == {"AlbUrl": "http://alb", "Asg": "asg-1"}
    assert labkit.require_outputs(outputs, "Asg", "AlbUrl") == ["asg-1", "http://alb"]
    with pytest.raises(SystemExit):
        labkit.require_outputs(outputs, "Missing")


def test_stack_outputs_missing_stack_names_cdk_deploy(fake_session, capsys):
    fake_session.stub("cloudformation").add_client_error(
        "describe_stacks", "ValidationError", "Stack with id Lab03-StatsFleet does not exist")
    with pytest.raises(SystemExit):
        labkit.stack_outputs(fake_session, "Lab03-StatsFleet")
    assert "npx cdk deploy Lab03-StatsFleet --profile sandbox" in capsys.readouterr().out


def test_stack_outputs_rolled_back(fake_session, capsys):
    fake_session.stub("cloudformation").add_response("describe_stacks", _stack("ROLLBACK_COMPLETE"))
    with pytest.raises(SystemExit):
        labkit.stack_outputs(fake_session, "Lab03-StatsFleet")
    assert "Events tab" in capsys.readouterr().out


# ---------------------------------------------------------------- SSM and S3

def test_run_command_waits_for_each_instance(fake_session):
    ssm = fake_session.stub("ssm")
    ssm.add_response("send_command", {"Command": {"CommandId": "11111111-2222-3333-4444-555555555555"}}, {
        "InstanceIds": ["i-0a", "i-0b"], "DocumentName": "AWS-RunShellScript", "Comment": "courtside lab tool",
        "TimeoutSeconds": 60, "Parameters": {"commands": ["hostname"], "executionTimeout": ["60"]}})
    ssm.add_client_error("get_command_invocation", "InvocationDoesNotExist", "not yet")
    ssm.add_response("get_command_invocation", {"Status": "Failed", "ResponseCode": 1, "StandardOutputContent": "",
                                                "StandardErrorContent": "boom"})
    ssm.add_response("get_command_invocation", {"Status": "Success", "ResponseCode": 0,
                                                "StandardOutputContent": "ip-10-0-1-5\n", "StandardErrorContent": ""})
    results = labkit.run_command(fake_session, ["i-0a", "i-0b"], ["hostname"], timeout=60, poll=0)
    assert results["i-0a"].ok and results["i-0a"].stdout == "ip-10-0-1-5\n"
    assert not results["i-0b"].ok and results["i-0b"].stderr == "boom"
    fake_session.assert_done()


def test_ssm_online(fake_session):
    fake_session.stub("ssm").add_response("describe_instance_information", {"InstanceInformationList": [
        {"InstanceId": "i-0a", "PingStatus": "Online"}, {"InstanceId": "i-0b", "PingStatus": "ConnectionLost"}]})
    assert labkit.ssm_online(fake_session, ["i-0a", "i-0b"]) == {"i-0a"}


def test_empty_bucket_deletes_versions_and_markers(fake_session):
    s3 = fake_session.stub("s3")
    s3.add_response("list_object_versions", {
        "Versions": [{"Key": "film.mp4", "VersionId": "v1"}, {"Key": "film.mp4", "VersionId": "v2"}],
        "DeleteMarkers": [{"Key": "film.mp4", "VersionId": "m1"}], "IsTruncated": False}, {"Bucket": "b"})
    s3.add_response("delete_objects", {"Deleted": []}, {
        "Bucket": "b", "BypassGovernanceRetention": True,
        "Delete": {"Quiet": True, "Objects": [{"Key": "film.mp4", "VersionId": v} for v in ("v1", "v2", "m1")]}})
    assert labkit.empty_bucket(fake_session, "b", bypass_governance=True) == 3
    fake_session.assert_done()


def test_empty_bucket_reports_locked_versions(fake_session):
    s3 = fake_session.stub("s3")
    s3.add_response("list_object_versions", {"Versions": [{"Key": "contract.pdf", "VersionId": "v1"}]})
    s3.add_response("delete_objects", {"Errors": [{"Key": "contract.pdf", "VersionId": "v1", "Code": "AccessDenied",
                                                   "Message": "locked"}]})
    with pytest.raises(RuntimeError, match="contract.pdf"):
        labkit.empty_bucket(fake_session, "b")


def test_empty_bucket_missing_bucket_is_empty(fake_session):
    fake_session.stub("s3").add_client_error("list_object_versions", "NoSuchBucket", "gone")
    assert labkit.empty_bucket(fake_session, "b") == 0


# ---------------------------------------------------------------- load generator (against the stats API, in-process)

@pytest.fixture
def local_api(monkeypatch):
    monkeypatch.setenv("IMDS_DISABLED", "1")
    import server
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def test_run_load_counts_and_timeline(local_api):
    out = io.StringIO()
    result = labkit.run_load(f"{local_api}/health", rps=20, duration=1, concurrency=4, out=out)
    assert 15 <= result.total <= 21
    assert result.errors == 0 and result.status_counts[200] == result.total
    assert result.timeline[0]["second"] == 1 and result.timeline[0]["requests"] == result.total
    assert result.p50 is not None and result.p50 <= result.p95 <= result.p99
    assert "requests" in out.getvalue()


def test_run_load_counts_errors(local_api):
    result = labkit.run_load(f"{local_api}/nope", rps=10, duration=0.5, concurrency=2, quiet=True)
    assert result.errors == result.total > 0 and set(result.status_counts) == {404}


def test_run_load_caps_rate(local_api):
    out = io.StringIO()
    result = labkit.run_load(f"{local_api}/health", rps=5000, duration=0.2, concurrency=500, out=out)
    assert "rate capped at 200" in out.getvalue() and "concurrency capped at 64" in out.getvalue()
    assert result.total + result.skipped <= 41


def test_run_load_rejects_nonsense():
    with pytest.raises(ValueError):
        labkit.run_load("http://127.0.0.1:9", rps=0, duration=1)


# ---------------------------------------------------------------- platform parameters

def test_platform_param_reads_and_defaults(fake_session):
    ssm = fake_session.stub("ssm")
    ssm.add_response("get_parameter", {"Parameter": {"Name": "/courtside/scores/table", "Value": "courtside-scores"}},
                     {"Name": "/courtside/scores/table"})
    assert labkit.platform_param(fake_session, "scores/table") == "courtside-scores"
    ssm.add_client_error("get_parameter", "ParameterNotFound", "nope")
    assert labkit.platform_param(fake_session, "edge/domain", default=None) is None


def test_missing_platform_param_names_its_publisher(fake_session, capsys):
    fake_session.stub("ssm").add_client_error("get_parameter", "ParameterNotFound", "nope")
    with pytest.raises(SystemExit):
        labkit.platform_param(fake_session, "network/vpc-id")
    assert "Courtside-Network (Lab 2)" in capsys.readouterr().out


def test_platform_params_paginates(fake_session):
    ssm = fake_session.stub("ssm")
    ssm.add_response("get_parameters_by_path", {"Parameters": [{"Name": "/courtside/network/vpc-id", "Value": "vpc-1"}],
                                                "NextToken": "t"}, {"Path": "/courtside/network", "Recursive": True})
    ssm.add_response("get_parameters_by_path", {"Parameters": [{"Name": "/courtside/network/vpc-cidr", "Value": "10.0.0.0/16"}]},
                     {"Path": "/courtside/network", "Recursive": True, "NextToken": "t"})
    assert labkit.platform_params(fake_session, "network/") == {"network/vpc-id": "vpc-1", "network/vpc-cidr": "10.0.0.0/16"}


def test_api_and_site_urls(fake_session):
    ssm = fake_session.stub("ssm")
    ssm.add_response("get_parameter", {"Parameter": {"Value": "https://abc.execute-api.us-west-2.amazonaws.com/"}})
    assert labkit.api_url(fake_session) == "https://abc.execute-api.us-west-2.amazonaws.com"
    ssm.add_client_error("get_parameter", "ParameterNotFound", "no edge yet")
    ssm.add_response("get_parameter", {"Parameter": {"Value": "http://v0.s3-website-us-west-2.amazonaws.com"}})
    assert labkit.site_url(fake_session) == "http://v0.s3-website-us-west-2.amazonaws.com"
    ssm.add_response("get_parameter", {"Parameter": {"Value": "d111.cloudfront.net"}})
    assert labkit.site_url(fake_session) == "https://d111.cloudfront.net"


# ---------------------------------------------------------------- SigV4

def test_signed_request_sends_a_sigv4_signature():
    import boto3
    from http.server import BaseHTTPRequestHandler
    seen = {}

    class Capture(BaseHTTPRequestHandler):
        def do_PUT(self):
            seen["auth"] = self.headers.get("Authorization")
            seen["token"] = self.headers.get("X-Amz-Security-Token")
            seen["body"] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(201)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"ok": true}')

        def log_message(self, *a):
            pass

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Capture)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        session = boto3.Session(aws_access_key_id="AKIDEXAMPLE", aws_secret_access_key="secret",
                                aws_session_token="tok", region_name="us-west-2")
        r = labkit.signed_request(session, "put", f"http://127.0.0.1:{httpd.server_address[1]}/api/scores/g1", {"score": 4})
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert r.status == 201 and r.json() == {"ok": True}
    assert seen["auth"].startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/")
    assert "/us-west-2/execute-api/aws4_request" in seen["auth"]
    assert seen["token"] == "tok" and json.loads(seen["body"]) == {"score": 4}


def test_region_comes_from_the_api_url():
    assert labkit._region_from_url("https://a1.execute-api.us-east-1.amazonaws.com/api") == "us-east-1"
    assert labkit._region_from_url("https://d111.cloudfront.net/api") is None
