"""Offline tests for tools/lab08.py and the resolver function. AWS calls go through botocore Stubbers."""

from __future__ import annotations

import importlib.util
import io
import json
import socket
import sys
from pathlib import Path

import boto3
from botocore.response import StreamingBody
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import lab08  # noqa: E402


def load_resolver():
    spec = importlib.util.spec_from_file_location("lab08_resolver", REPO / "src" / "lab08" / "resolver" / "handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeSession:
    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


def stubbed(service, region="us-west-2"):
    client = boto3.client(service, region_name=region, aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


# ---------------------------------------------------------------- resolver function

def test_resolver_counts_answers(monkeypatch):
    mod = load_resolver()
    answers = iter(["192.0.2.10", "192.0.2.20", "192.0.2.10"])
    monkeypatch.setattr(mod, "resolve_once", lambda name: next(answers))
    out = mod.handler({"name": "scores.courtside.internal", "count": 3})
    assert out["answers"] == {"192.0.2.10": 2, "192.0.2.20": 1}
    assert out["count"] == 3 and out["errors"] == {}


def test_resolver_bounds_the_count_and_counts_errors(monkeypatch):
    mod = load_resolver()

    def fail(name):
        raise socket.gaierror("no such name")

    monkeypatch.setattr(mod, "resolve_once", fail)
    out = mod.handler({"name": "nope.courtside.internal", "count": 10_000})
    assert out["count"] == mod.MAX_COUNT
    assert out["errors"] == {"gaierror": mod.MAX_COUNT}


# ---------------------------------------------------------------- tool helpers

def test_direct_s3_url_is_the_rest_endpoint():
    assert lab08.direct_s3_url("b", "us-west-2") == "https://b.s3.us-west-2.amazonaws.com/index.html"


def test_score_line():
    assert lab08.score_line(json.dumps({"home_score": 101, "away_score": 99})) == "101-99"
    assert lab08.score_line("<html>") == "?"


def test_seeded_final_matches_lab00():
    import lab00
    assert lab08.seeded_final("g006") == lab00.final_result("g006")


def test_stack_status_none_when_missing():
    cfn, stub = stubbed("cloudformation")
    stub.add_client_error("describe_stacks", "ValidationError", "Stack with id Courtside-SiteV0 does not exist",
                          expected_params={"StackName": "Courtside-SiteV0"})
    with stub:
        assert lab08.stack_status(FakeSession(cloudformation=cfn), "Courtside-SiteV0") is None


def test_api_behaviour_finds_the_api_path():
    cf, stub = stubbed("cloudfront", "us-east-1")
    config = {
        "CallerReference": "x", "Comment": "", "Enabled": True,
        "Origins": {"Quantity": 1, "Items": [{"Id": "o", "DomainName": "d.example.com",
                                              "S3OriginConfig": {"OriginAccessIdentity": ""}}]},
        "DefaultCacheBehavior": {"TargetOriginId": "o", "ViewerProtocolPolicy": "redirect-to-https"},
        "CacheBehaviors": {"Quantity": 1, "Items": [{
            "PathPattern": "/api/*", "TargetOriginId": "o", "ViewerProtocolPolicy": "redirect-to-https",
            "CachePolicyId": "cp", "OriginRequestPolicyId": lab08.ALL_VIEWER_EXCEPT_HOST,
            "AllowedMethods": {"Quantity": 3, "Items": ["GET", "HEAD", "OPTIONS"]}}]},
    }
    stub.add_response("get_distribution_config", {"DistributionConfig": config, "ETag": "E"}, {"Id": "D1"})
    with stub:
        b = lab08.api_behaviour(FakeSession(cloudfront=cf), "D1")
    assert b["CachePolicyId"] == "cp"


def test_cache_ttls():
    cf, stub = stubbed("cloudfront", "us-east-1")
    stub.add_response("get_cache_policy", {"CachePolicy": {
        "Id": "cp", "LastModifiedTime": "2026-01-01T00:00:00Z",
        "CachePolicyConfig": {
            "Name": "courtside-api-scoreboard", "MinTTL": 5, "DefaultTTL": 5, "MaxTTL": 5,
            "ParametersInCacheKeyAndForwardedToOrigin": {
                "EnableAcceptEncodingGzip": True,
                "HeadersConfig": {"HeaderBehavior": "none"},
                "CookiesConfig": {"CookieBehavior": "none"},
                "QueryStringsConfig": {"QueryStringBehavior": "all"}}}}}, {"Id": "cp"})
    with stub:
        ttls = lab08.cache_ttls(FakeSession(cloudfront=cf), "cp")
    assert ttls == {"min": 5, "default": 5, "max": 5, "query": "all"}


def test_invoke_resolver_parses_payload():
    lam, stub = stubbed("lambda")
    body = json.dumps({"name": "x", "count": 2, "answers": {"192.0.2.10": 2}, "errors": {}}).encode()
    stub.add_response("invoke", {"StatusCode": 200, "Payload": StreamingBody(io.BytesIO(body), len(body))},
                      {"FunctionName": lab08.RESOLVER_FUNCTION, "Payload": json.dumps({"name": "x", "count": 2}).encode()})
    with stub:
        out = lab08.invoke_resolver(FakeSession(**{"lambda": lam}), "x", 2)
    assert out["answers"] == {"192.0.2.10": 2}


def test_health_summary_says_inverted():
    r53, stub = stubbed("route53", "us-east-1")
    stub.add_response("get_health_check", {"HealthCheck": {
        "Id": "hc", "CallerReference": "r", "HealthCheckVersion": 2,
        "HealthCheckConfig": {"Type": "HTTP", "Inverted": True}}}, {"HealthCheckId": "hc"})
    stub.add_response("get_health_check_status", {"HealthCheckObservations": [
        {"Region": "us-east-1", "IPAddress": "1.2.3.4", "StatusReport": {"Status": "Success: HTTP Status Code 301"}},
        {"Region": "eu-west-1", "IPAddress": "1.2.3.5", "StatusReport": {"Status": "Success: HTTP Status Code 301"}},
    ]}, {"HealthCheckId": "hc"})
    with stub:
        text = lab08.health_summary(FakeSession(route53=r53), "hc")
    assert "2 of 2" in text and "inverted: yes" in text and "UNHEALTHY" in text


def test_parser_has_every_subcommand():
    parser = lab08.build_parser()
    for argv in (["env"], ["check", "all"], ["score", "bump"], ["watch"], ["resolve", "--name", "live"],
                 ["hits", "--tracking"], ["catchup"]):
        assert parser.parse_args(argv).run


def test_check_panels_counts_any_2xx_as_lit(monkeypatch):
    """A waking Aurora answers 202 straight and 200 a moment later through CloudFront: still lit both ways."""
    answers = {
        ("api", "/api/standings"): 202, ("edge", "/api/standings"): 200,
        ("api", "/api/scores"): 200, ("edge", "/api/scores"): 403,
    }

    def fake_http(method, url, **_):
        where = "api" if url.startswith("https://api") else "edge"
        path = url.split(".com", 1)[1] if where == "api" else url.split(".net", 1)[1]
        return answers.get((where, path), 404), {}, ""

    monkeypatch.setattr(lab08, "http", fake_http)
    monkeypatch.setattr(lab08.labkit, "api_url", lambda s: "https://api.example.com")
    monkeypatch.setattr(lab08, "edge_base", lambda s: "https://d1.cloudfront.net")
    results = []

    class Board:
        def check(self, label, ok, detail="", hint=""):
            results.append((label.split()[0], ok))

    lab08.check_panels(object(), Board())
    got = dict(results)
    assert got["/api/standings"] is True
    assert got["/api/scores"] is False
    assert got["/api/film"] is True
