"""Shared fixtures for the foundation tests: stubbed boto3 clients, no network, no credentials."""

import os
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
STATS_API = REPO / "src" / "stats_api"
if str(STATS_API) not in sys.path:
    sys.path.insert(0, str(STATS_API))

# Never let a test find real credentials or profiles.
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.pop("AWS_PROFILE", None)


def stubbed_client(service, region="us-west-2"):
    client = boto3.client(service, region_name=region, aws_access_key_id="testing", aws_secret_access_key="testing")
    stubber = Stubber(client)
    stubber.activate()
    return client, stubber


class FakeSession:
    """Stands in for boto3.Session: hands out pre-stubbed clients."""

    def __init__(self, region="us-west-2"):
        self.region_name = region
        self.clients = {}
        self.stubbers = {}

    def stub(self, service):
        if service not in self.clients:
            self.clients[service], self.stubbers[service] = stubbed_client(service, self.region_name)
        return self.stubbers[service]

    def client(self, service, region_name=None, **_):
        self.stub(service)
        return self.clients[service]

    def assert_done(self):
        for s in self.stubbers.values():
            s.assert_no_pending_responses()


@pytest.fixture
def fake_session():
    return FakeSession()


@pytest.fixture
def identity_of():
    def make(account, region="us-west-2"):
        session = FakeSession(region)
        session.stub("sts").add_response("get_caller_identity", {
            "Account": account, "Arn": f"arn:aws:sts::{account}:assumed-role/AWSReservedSSO_Admin/courtside-test",
            "UserId": "AROAEXAMPLE:test"})
        return session
    return make
