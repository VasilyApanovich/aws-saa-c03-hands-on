"""courtside cloudfront: tell a learner early whether AWS must verify the account before CloudFront works."""

from datetime import datetime, timezone

from botocore.stub import ANY

import courtside
from conftest import stubbed_client

ACCOUNT = "222222222222"
NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)
REFUSAL = ("Your account must be verified before you can add new CloudFront resources. To verify your account, "
           "please contact AWS Support (https://console.aws.amazon.com/support/home#/) and include this error message.")


def _list(*items):
    entries = [{
        "Id": dist_id, "ARN": f"arn:aws:cloudfront::{ACCOUNT}:distribution/{dist_id}", "Status": "Deployed",
        "LastModifiedTime": NOW, "DomainName": f"{dist_id.lower()}.cloudfront.net", "Aliases": {"Quantity": 0},
        "Origins": {"Quantity": 1, "Items": [{"Id": "o", "DomainName": "example.com",
                                               "S3OriginConfig": {"OriginAccessIdentity": ""}}]},
        "DefaultCacheBehavior": {"TargetOriginId": "o", "ViewerProtocolPolicy": "allow-all"},
        "CacheBehaviors": {"Quantity": 0}, "CustomErrorResponses": {"Quantity": 0}, "Comment": comment,
        "PriceClass": "PriceClass_100", "Enabled": False,
        "ViewerCertificate": {}, "Restrictions": {"GeoRestriction": {"RestrictionType": "none", "Quantity": 0}},
        "WebACLId": "", "HttpVersion": "http2", "IsIPV6Enabled": True, "Staging": False,
    } for dist_id, comment in items]
    return {"DistributionList": {"Marker": "", "MaxItems": 100, "IsTruncated": False, "Quantity": len(entries),
                                 "Items": entries}}


def _delete(stubber, dist_id):
    stubber.add_response("get_distribution_config", {"ETag": "E1", "DistributionConfig": courtside.probe_config(
        ACCOUNT, "us-west-2", "r")}, {"Id": dist_id})
    stubber.add_response("delete_distribution", {}, {"Id": dist_id, "IfMatch": "E1"})


def _run(cf):
    waited, lines = [], []
    code = courtside.cloudfront_probe(cf, ACCOUNT, "us-west-2", wait=waited.append, reference="r", out=lines.append)
    return code, waited, "\n".join(lines)


def test_probe_config_is_switched_off_and_points_at_the_accounts_own_bucket():
    cfg = courtside.probe_config(ACCOUNT, "us-west-2", "ref")
    assert cfg["Enabled"] is False
    assert cfg["Comment"] == courtside.PROBE_COMMENT
    assert cfg["Origins"]["Items"][0]["DomainName"] == f"cdk-hnb659fds-assets-{ACCOUNT}-us-west-2.s3.us-west-2.amazonaws.com"


def test_open_account_creates_then_deletes_the_probe():
    cf, stub = stubbed_client("cloudfront", "us-east-1")
    stub.add_response("list_distributions", _list(("EOTHER", "Courtside: something else")))
    stub.add_response("create_distribution", {"Distribution": {
        "Id": "EPROBE", "ARN": "arn", "Status": "InProgress", "LastModifiedTime": NOW, "InProgressInvalidationBatches": 0,
        "DomainName": "x.cloudfront.net", "DistributionConfig": courtside.probe_config(ACCOUNT, "us-west-2", "r")},
        "Location": "l", "ETag": "E0"}, {"DistributionConfig": ANY})
    _delete(stub, "EPROBE")
    code, waited, text = _run(cf)
    assert code == 0 and waited == ["EPROBE"]
    assert "CloudFront is open" in text and "Deleted probe distribution EPROBE" in text
    stub.assert_no_pending_responses()


def test_refusal_explains_the_support_case_and_creates_nothing():
    cf, stub = stubbed_client("cloudfront", "us-east-1")
    stub.add_response("list_distributions", _list())
    stub.add_client_error("create_distribution", "AccessDenied", REFUSAL, http_status_code=403)
    code, waited, text = _run(cf)
    assert code == 1 and waited == []
    assert "Account and billing" in text and "must be verified" in text
    stub.assert_no_pending_responses()


def test_other_errors_are_reported_as_such():
    cf, stub = stubbed_client("cloudfront", "us-east-1")
    stub.add_response("list_distributions", _list())
    stub.add_client_error("create_distribution", "InvalidOrigin", "The specified origin server does not exist")
    code, _, text = _run(cf)
    assert code == 2 and "InvalidOrigin" in text and "Account and billing" not in text


def test_a_leftover_probe_proves_access_and_is_cleaned_up():
    cf, stub = stubbed_client("cloudfront", "us-east-1")
    stub.add_response("list_distributions", _list(("EOLD", courtside.PROBE_COMMENT)))
    _delete(stub, "EOLD")
    code, waited, text = _run(cf)
    assert code == 0 and waited == ["EOLD"]
    stub.assert_no_pending_responses()


def test_the_command_is_registered():
    args = courtside.build_parser().parse_args(["cloudfront", "--profile", "sandbox"])
    assert args.run is courtside.cmd_cloudfront
