"""Offline tests for Lab 6: tools/lab06.py, the indexer and GET /api/film. AWS calls go through botocore Stubbers."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import boto3
import pytest
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import lab06  # noqa: E402

BUCKET = "courtside-contracts-111111111111-us-west-2"
FILM = "courtside-film-111111111111-us-west-2"
T1 = datetime(2026, 11, 3, 20, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 11, 4, 9, 30, tzinfo=timezone.utc)


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


indexer = load("lab06_indexer", "src/lab06/indexer/handler.py")
film_api = load("lab06_film_api", "src/lab06/film_api/handler.py")


class FakeSession:
    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


def stubbed(service):
    client = boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


# ---------------------------------------------------------------- stand-in films

def test_films_are_big_enough_for_lifecycle_and_small_enough_to_cost_nothing():
    for game in lab06.pick_games(24):
        size = lab06.film_size(game["game_id"])
        assert 128 * 1024 < size < 330 * 1024
        assert len(lab06.film_body(game)) == size
    game = lab06.pick_games(1)[0]
    assert lab06.film_body(game, 1) != lab06.film_body(game, 2)
    assert lab06.film_key("g003") == "film/g003.film"


# ---------------------------------------------------------------- lifecycle

def rules_of(path: str) -> list:
    return json.loads((REPO / path).read_text())["Rules"]


def test_worked_lifecycle_answer_meets_every_requirement():
    findings = lab06.lifecycle_findings(rules_of("infra/policies/lab06-solutions/film-lifecycle.json"))
    assert all(ok for _, ok, _ in findings), findings


def test_starter_lifecycle_only_aborts_uploads():
    findings = {what: ok for what, ok, _ in lab06.lifecycle_findings(rules_of("infra/policies/lab06/film-lifecycle.json"))}
    assert findings["Stalled multipart uploads are aborted after 7 days"]
    assert sum(findings.values()) == 1


def test_disabled_rules_do_not_count():
    rules = rules_of("infra/policies/lab06-solutions/film-lifecycle.json")
    for r in rules:
        r["Status"] = "Disabled"
    assert not any(ok for _, ok, _ in lab06.lifecycle_findings(rules))


# ---------------------------------------------------------------- lifecycle.ts, the translator

TSX = REPO / "infra" / "node_modules" / ".bin" / "tsx"
FILM_RULE = {"ID": "r", "Status": "Enabled", "Filter": {"Prefix": "film/"}}


def translate(rules: list, tmp_path) -> dict:
    """Run infra/lib/lab06/lifecycle.ts on API-dialect rules with the repo's tsx (no network)."""
    if not TSX.exists():
        pytest.skip("infra/node_modules is not installed")
    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps(rules))
    import subprocess
    run = subprocess.run([str(TSX), str(REPO / "tests/lab06/lifecycle_driver.ts"), str(cases)],
                         capture_output=True, text=True, cwd=REPO / "infra", timeout=120)
    assert run.returncode == 0, run.stderr
    return json.loads(run.stdout)


def rule(**actions) -> dict:
    return {**FILM_RULE, **actions}


ACCEPTED = [
    (rule(Transitions=[{"Days": 180, "StorageClass": "GLACIER"}, {"Days": 30, "StorageClass": "STANDARD_IA"}]),
     {"prefix": "film/", "transitions": [{"transitionInDays": 180, "storageClass": "GLACIER"},
                                         {"transitionInDays": 30, "storageClass": "STANDARD_IA"}]}),
    (rule(Filter={"Tag": {"Key": "team", "Value": "falcons"}}, Expiration={"Days": 400}),
     {"tagFilters": [{"key": "team", "value": "falcons"}], "expirationInDays": 400}),
    (rule(Filter={"And": {"Prefix": "film/", "Tags": [{"Key": "k", "Value": "v"}], "ObjectSizeGreaterThan": 131072}},
          Expiration={"Days": 5}),
     {"prefix": "film/", "tagFilters": [{"key": "k", "value": "v"}], "objectSizeGreaterThan": 131072, "expirationInDays": 5}),
    (rule(NoncurrentVersionTransitions=[{"NoncurrentDays": 30, "StorageClass": "STANDARD_IA", "NewerNoncurrentVersions": 2}]),
     {"noncurrentVersionTransitions": [{"transitionInDays": 30, "storageClass": "STANDARD_IA", "newerNoncurrentVersions": 2}]}),
    (rule(NoncurrentVersionExpiration={"NoncurrentDays": 30, "NewerNoncurrentVersions": 3}),
     {"noncurrentVersionExpiration": {"noncurrentDays": 30, "newerNoncurrentVersions": 3}}),
    (rule(AbortIncompleteMultipartUpload={"DaysAfterInitiation": 7}), {"abortIncompleteMultipartUpload": {"daysAfterInitiation": 7}}),
    (rule(NoncurrentVersionExpiration={"NoncurrentDays": 30}, Expiration={"ExpiredObjectDeleteMarker": True}),
     {"noncurrentVersionExpiration": {"noncurrentDays": 30}, "expiredObjectDeleteMarker": True}),
    ({"ID": "old-form", "Status": "Enabled", "Prefix": "film/", "Expiration": {"Days": 9}}, {"prefix": "film/", "expirationInDays": 9}),
]

REFUSED = [
    (rule(Filter={"Prefix": "film/", "ObjectSizeGreaterThan": 1}, Expiration={"Days": 5}), "inside \"And\""),
    ({**rule(Expiration={"Days": 5}), "Prefix": "x/"}, "both a top-level"),
    (rule(Transitions=[{"Days": 7, "StorageClass": "STANDARD_IA"}]), "sooner than 30 days"),
    (rule(NoncurrentVersionTransitions=[{"NoncurrentDays": 7, "StorageClass": "ONEZONE_IA"}]), "sooner than 30 days"),
    (rule(Transitions=[{"Days": 30, "StorageClass": "STANDARD_IA"}, {"Days": 40, "StorageClass": "GLACIER"}]), "at least 30 days (its minimum storage duration) in STANDARD_IA"),
    (rule(Transitions=[{"Days": 4, "StorageClass": "GLACIER_IR"}, {"Days": 20, "StorageClass": "DEEP_ARCHIVE"}]), "at least 90 days"),
    (rule(Transitions=[{"Days": 90, "StorageClass": "GLACIER"}, {"Days": 120, "StorageClass": "STANDARD_IA"}]), "down the classes"),
    (rule(Transitions=[{"Days": 30, "StorageClass": "ONEZONE_IA"}, {"Days": 90, "StorageClass": "GLACIER_IR"}]), "down the classes"),
    (rule(Filter={"Tag": {"Key": "k", "Value": "v"}}, Expiration={"ExpiredObjectDeleteMarker": True}), "tag filter"),
    (rule(Expiration={"ExpiredObjectDeleteMarker": "true"}), "without quotes"),
    (rule(Expiration={"Days": 30, "ExpiredObjectDeleteMarker": True}), "same Expiration"),
    (rule(Expiration={"Days": "30"}), "without quotes"),
    (rule(NoncurrentVersionExpiration={"NoncurrentDays": 30, "NewerNoncurrentVersions": "two"}), "number of versions"),
    (rule(Transition={"Days": 30, "StorageClass": "STANDARD_IA"}), 'unknown key "Transition"'),
    (rule(Expiration={"Date": "2027-01-01T00:00:00Z"}), 'unknown key "Date"'),
    (rule(Transitions=[{"Days": 30, "StorageClass": "STANDARD"}]), "StorageClass must be one of"),
    (rule(), "at least one action"),
    ({**rule(Expiration={"Days": 5}), "Status": "enabled"}, "Status must be"),
]


def test_lifecycle_translator_accepts_valid_rules_unchanged_in_meaning(tmp_path):
    out = translate([r for r, _ in ACCEPTED], tmp_path)
    for (_, want), got in zip(ACCEPTED, out["results"]):
        assert "ok" in got, got
        cfn = {k: v for k, v in got["ok"].items() if k not in ("status", "id")}
        if "prefix" not in want and "tagFilters" not in want:
            assert cfn.pop("prefix") == "film/"
        assert cfn == want


def test_lifecycle_translator_refuses_what_s3_would_refuse_with_a_helpful_message(tmp_path):
    out = translate([r for r, _ in REFUSED], tmp_path)
    for (r, words), got in zip(REFUSED, out["results"]):
        assert "error" in got, (r, got)
        assert words in got["error"], (words, got["error"])


def test_lifecycle_files_translate(tmp_path):
    files = translate([], tmp_path)["files"]
    assert len(files["false"]["ok"]) == 1
    film = files["true"]["ok"][1]
    assert film == {"status": "Enabled", "id": "film-tiering", "prefix": "film/",
                    "transitions": [{"transitionInDays": 30, "storageClass": "STANDARD_IA"},
                                    {"transitionInDays": 180, "storageClass": "GLACIER"}],
                    "noncurrentVersionExpiration": {"noncurrentDays": 30}, "expiredObjectDeleteMarker": True}


# ---------------------------------------------------------------- cleanup

def test_cleanup_releases_legal_holds_then_deletes_with_bypass():
    s3, stub = stubbed("s3")
    versions = {"Versions": [
        {"Key": "contracts/falcons/fal-03.txt", "VersionId": "v1", "IsLatest": True, "LastModified": T1},
        {"Key": "contracts/comets/com-07.txt", "VersionId": "v2", "IsLatest": True, "LastModified": T1},
    ], "DeleteMarkers": [
        {"Key": "contracts/falcons/fal-03.txt", "VersionId": "m1", "IsLatest": False, "LastModified": T2},
    ]}
    stub.add_response("head_bucket", {}, {"Bucket": BUCKET})
    stub.add_response("list_object_versions", {"Versions": versions["Versions"]}, {"Bucket": BUCKET})
    stub.add_response("get_object_legal_hold", {"LegalHold": {"Status": "OFF"}},
                      {"Bucket": BUCKET, "Key": "contracts/falcons/fal-03.txt", "VersionId": "v1"})
    stub.add_response("get_object_legal_hold", {"LegalHold": {"Status": "ON"}},
                      {"Bucket": BUCKET, "Key": "contracts/comets/com-07.txt", "VersionId": "v2"})
    stub.add_response("put_object_legal_hold", {},
                      {"Bucket": BUCKET, "Key": "contracts/comets/com-07.txt", "VersionId": "v2",
                       "LegalHold": {"Status": "OFF"}, "ChecksumAlgorithm": "CRC32"})
    stub.add_response("list_object_versions", versions, {"Bucket": BUCKET})
    stub.add_response("delete_objects", {"Deleted": []}, {
        "Bucket": BUCKET, "BypassGovernanceRetention": True,
        "Delete": {"Quiet": True, "Objects": [
            {"Key": "contracts/falcons/fal-03.txt", "VersionId": "v1"},
            {"Key": "contracts/comets/com-07.txt", "VersionId": "v2"},
            {"Key": "contracts/falcons/fal-03.txt", "VersionId": "m1"},
        ]}})
    with stub:
        assert lab06.cleanup_contracts(FakeSession(s3=s3), BUCKET) == 3
    stub.assert_no_pending_responses()


def test_cleanup_of_a_missing_bucket_does_nothing():
    s3, stub = stubbed("s3")
    stub.add_client_error("head_bucket", service_error_code="404", http_status_code=404)
    with stub:
        assert lab06.cleanup_contracts(FakeSession(s3=s3), BUCKET) == 0
    stub.assert_no_pending_responses()


def test_cleanup_reports_a_version_it_could_not_delete():
    s3, stub = stubbed("s3")
    v = [{"Key": "c.txt", "VersionId": "v1", "IsLatest": True, "LastModified": T1}]
    stub.add_response("head_bucket", {}, {"Bucket": BUCKET})
    stub.add_response("list_object_versions", {"Versions": v}, {"Bucket": BUCKET})
    stub.add_response("get_object_legal_hold", {"LegalHold": {"Status": "OFF"}},
                      {"Bucket": BUCKET, "Key": "c.txt", "VersionId": "v1"})
    stub.add_response("list_object_versions", {"Versions": v}, {"Bucket": BUCKET})
    stub.add_response("delete_objects", {"Errors": [{"Key": "c.txt", "VersionId": "v1", "Code": "AccessDenied",
                                                     "Message": "compliance mode"}]}, None)
    with stub, pytest.raises(RuntimeError, match="could not be deleted"):
        lab06.cleanup_contracts(FakeSession(s3=s3), BUCKET)


# ---------------------------------------------------------------- the silent indexer

def test_restore_silent_indexer_looks_before_it_acts(capsys):
    lam, stub = stubbed("lambda")
    policy = {"Statement": [{"Sid": "abc", "Principal": {"Service": "s3.amazonaws.com"}}]}
    stub.add_response("get_policy", {"Policy": json.dumps(policy)}, {"FunctionName": "courtside-film-indexer"})
    with stub:
        assert lab06.restore_silent_indexer(FakeSession(**{"lambda": lam}), {"indexer": "courtside-film-indexer", "film": FILM}) == 0
    stub.assert_no_pending_responses()
    assert "Nothing to restore" in capsys.readouterr().out


def test_restore_silent_indexer_puts_back_the_removed_statement():
    lam, lstub = stubbed("lambda")
    sts, sstub = stubbed("sts")
    arn = "arn:aws:lambda:us-west-2:111111111111:function:courtside-film-indexer"
    lstub.add_client_error("get_policy", service_error_code="ResourceNotFoundException", http_status_code=404)
    lstub.add_response("get_function_configuration", {"FunctionArn": arn}, {"FunctionName": "courtside-film-indexer"})
    lstub.add_response("list_tags", {"Tags": {lab06.REMOVED_TAG: "OrigSid"}}, {"Resource": arn})
    lstub.add_response("add_permission", {"Statement": "{}"}, {
        "FunctionName": "courtside-film-indexer", "StatementId": "OrigSid", "Action": "lambda:InvokeFunction",
        "Principal": "s3.amazonaws.com", "SourceArn": f"arn:aws:s3:::{FILM}", "SourceAccount": "111111111111"})
    lstub.add_response("untag_resource", {}, {"Resource": arn, "TagKeys": [lab06.REMOVED_TAG]})
    sstub.add_response("get_caller_identity", {"Account": "111111111111", "Arn": "arn:aws:iam::111111111111:user/x", "UserId": "x"})
    with lstub, sstub:
        assert lab06.restore_silent_indexer(FakeSession(**{"lambda": lam, "sts": sts}),
                                            {"indexer": "courtside-film-indexer", "film": FILM}) == 0
    lstub.assert_no_pending_responses()


# ---------------------------------------------------------------- the indexer

def test_game_id_from_key():
    assert indexer.game_id_for("film/g003.film") == "g003"
    assert indexer.game_id_for("classes/x.txt") is None
    assert indexer.game_id_for("film/") is None
    assert indexer.game_id_for("film/sub/g003.film") is None


def test_indexer_counts_versions_and_sees_a_delete_marker(monkeypatch):
    s3, stub = stubbed("s3")
    key = "film/g003.film"
    stub.add_response("list_object_versions", {
        "Versions": [
            {"Key": key, "VersionId": "v1", "IsLatest": False, "LastModified": T1, "Size": 200000, "StorageClass": "STANDARD"},
            {"Key": key, "VersionId": "v2", "IsLatest": False, "LastModified": T2, "Size": 210000, "StorageClass": "STANDARD"},
            {"Key": "film/g003.film.bak", "VersionId": "x", "IsLatest": True, "LastModified": T2, "Size": 1},
        ],
        "DeleteMarkers": [{"Key": key, "VersionId": "m1", "IsLatest": True, "LastModified": T2}],
    }, {"Bucket": FILM, "Prefix": key})
    stub.add_response("head_object", {"Metadata": {"home": "tide", "away": "comets", "date": "2026-11-05"}},
                      {"Bucket": FILM, "Key": key, "VersionId": "v2"})
    monkeypatch.setattr(indexer, "_s3", s3)
    with stub:
        item = indexer.build_item(FILM, key, indexer.archive_state(FILM, key))
    assert item["game_id"] == "g003" and item["versions"] == 2 and item["deleted"] is True
    assert item["version_id"] == "v2" and item["size_bytes"] == 210000 and item["home"] == "tide"
    assert item["uploaded_at"] == "2026-11-04T09:30:00Z"


def test_indexer_removes_an_item_when_nothing_is_left():
    assert indexer.build_item(FILM, "film/g003.film", {"versions": [], "markers": [], "deleted": False}) is None


# ---------------------------------------------------------------- GET /api/film

def test_api_hides_deleted_films_and_orders_by_date():
    items = [
        {"game_id": "g002", "date": "2026-11-04", "home": "tide", "away": "comets", "versions": Decimal(2),
         "size_bytes": Decimal(200000), "deleted": False},
        {"game_id": "g001", "date": "2026-11-03", "versions": Decimal(1), "deleted": False},
        {"game_id": "g003", "date": "2026-11-05", "versions": Decimal(1), "deleted": True},
    ]
    body = film_api.films_from(items)
    assert [f["game_id"] for f in body["films"]] == ["g001", "g002"]
    assert body["count"] == 2 and body["hidden"] == 1
    assert body["films"][1]["versions"] == 2 and isinstance(body["films"][1]["size_bytes"], int)
    json.dumps(body)


def test_help_works_without_credentials():
    with pytest.raises(SystemExit) as exc:
        lab06.build_parser().parse_args(["--help"])
    assert exc.value.code == 0


def test_catchup_classifies_newest_versions_by_replication_status(monkeypatch):
    statuses = {"g001": "COMPLETED", "g002": "PENDING", "g003": "FAILED", "g004": None}
    monkeypatch.setattr(lab06, "newest_statuses", lambda s3, bucket: statuses)
    assert lab06.pending_films(None, FILM) == ["g002"]
    assert lab06.failed_films(None, FILM) == ["g003", "g004"]
