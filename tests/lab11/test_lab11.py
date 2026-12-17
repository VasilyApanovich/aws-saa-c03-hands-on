"""Offline tests for Lab 11: the shot-zones function and tools/lab11.py.

AWS calls go through botocore Stubbers, which check every request against the service model.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools"))
import gamesim  # noqa: E402
import lab11  # noqa: E402


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


zones_fn = load("lab11_shot_zones", "src/lab11/shot_zones/handler.py")


def stubbed(service):
    client = boto3.client(service, region_name="us-west-2", aws_access_key_id="x", aws_secret_access_key="x")
    return client, Stubber(client)


class FakeSession:
    region_name = "us-west-2"

    def __init__(self, **clients):
        self.clients = clients

    def client(self, name):
        return self.clients[name]


# ---------------------------------------------------------------- the public function

@pytest.fixture
def s3fn(monkeypatch):
    client, stub = stubbed("s3")
    monkeypatch.setattr(zones_fn, "_s3", client)
    monkeypatch.setattr(zones_fn, "LAKE_BUCKET", "courtside-lake-111122223333-us-west-2")
    with stub:
        yield stub


def test_route_before_publish_answers_200_no_snapshot(s3fn):
    s3fn.add_client_error("get_object", service_error_code="NoSuchKey", http_status_code=404)
    out = zones_fn.handler({"routeKey": "GET /api/shots/zones"})
    body = json.loads(out["body"])
    assert out["statusCode"] == 200
    assert body["state"] == "no-snapshot" and body["teams"] == []
    assert "lab11.py publish" in body["message"]


def test_route_serves_the_stored_result(s3fn):
    stored = json.dumps({"as_of": "2026-12-07T09:30:00Z", "teams": [{"team": "falcons"}]}).encode()
    s3fn.add_response("get_object", {"Body": StreamingBody(io.BytesIO(stored), len(stored))},
                      {"Bucket": "courtside-lake-111122223333-us-west-2", "Key": "published/shot-zones.json"})
    out = zones_fn.handler({"routeKey": "GET /api/shots/zones"})
    body = json.loads(out["body"])
    assert body["state"] == "ready" and body["as_of"] == "2026-12-07T09:30:00Z"


def test_route_rejects_other_routes():
    assert zones_fn.handler({"routeKey": "GET /api/other"})["statusCode"] == 404


def test_function_source_never_mentions_athena():
    src = (REPO / "src/lab11/shot_zones/handler.py").read_text()
    assert 'client("athena")' not in src and "start_query_execution" not in src


# ---------------------------------------------------------------- the season's shots

def test_days_and_volumes():
    days = lab11.game_days()
    assert len(days) == 12 and days[0] == "2026-11-03" and days[-1] == "2026-12-06"
    assert lab11.default_days() == days[:-2]
    shots = lab11.shots_for(lab11.default_days())
    assert {e["type"] for e in shots} == {"shot"}
    assert 4000 < len(shots) < 4600
    assert {e["timestamp"][:10] for e in shots} == set(days[:-2])


def test_records_are_json_lines():
    e = lab11.shots_for(["2026-11-03"])[0]
    data = lab11.record(e)["Data"]
    assert data.endswith(b"\n") and data.count(b"\n") == 1
    assert json.loads(data)["event_id"] == e["event_id"]


def test_batches_respect_the_put_record_batch_limit():
    assert [len(b) for b in lab11.batches(list(range(1201)))] == [500, 500, 201]


def test_put_batch_retries_only_failed_records():
    client, stub = stubbed("firehose")
    events = lab11.shots_for(["2026-11-03"])[:3]
    stub.add_response("put_record_batch", {"FailedPutCount": 1, "RequestResponses": [
        {"RecordId": "a"}, {"ErrorCode": "ServiceUnavailableException", "ErrorMessage": "slow down"}, {"RecordId": "c"}]})
    stub.add_response("put_record_batch", {"FailedPutCount": 0, "RequestResponses": [{"RecordId": "b"}]},
                      {"DeliveryStreamName": "courtside-shots", "Records": [lab11.record(events[1])]})
    with stub:
        lab11.put_batch(client, "courtside-shots", events)
    stub.assert_no_pending_responses()


def test_drift_adds_a_field():
    e = lab11.drifted(lab11.shots_for(["2026-11-03"])[0])
    assert "assisted" in e


# ---------------------------------------------------------------- queries

def test_named_queries():
    assert "courtside_lake.shots_raw" in lab11.named_sql("json")
    assert "dt = " not in lab11.named_sql("parquet")
    assert "dt = '2026-12-03'" in lab11.named_sql("parquet-day", "2026-12-03")
    assert "courtside_lake_crawled.crawled_parquet" in lab11.named_sql("crawled-day")
    assert lab11.named_sql("partitions").startswith("SHOW PARTITIONS")
    assert "DISTINCT event_id" in lab11.named_sql("zones")
    # Lab 5's check publishes drill shots to the topic; the published chart must leave them out.
    assert "game_id NOT LIKE 'drill-%'" in lab11.named_sql("zones")
    assert lab11.PROBE_GAME.startswith("drill-")
    for name in lab11.QUERY_NAMES:
        lab11.named_sql(name)


def test_run_query_reports_scanned_bytes_and_drops_header():
    client, stub = stubbed("athena")
    stub.add_response("start_query_execution", {"QueryExecutionId": "q1"},
                      {"QueryString": "SELECT 1", "WorkGroup": "courtside-lake",
                       "QueryExecutionContext": {"Database": "courtside_lake"}})
    stub.add_response("get_query_execution", {"QueryExecution": {
        "QueryExecutionId": "q1", "Status": {"State": "SUCCEEDED"},
        "Statistics": {"DataScannedInBytes": 41873, "EngineExecutionTimeInMillis": 900, "TotalExecutionTimeInMillis": 1200}}},
        {"QueryExecutionId": "q1"})
    stub.add_response("get_query_results", {"ResultSet": {
        "ResultSetMetadata": {"ColumnInfo": [{"Name": "zone", "Type": "varchar"}, {"Name": "attempts", "Type": "bigint"}]},
        "Rows": [{"Data": [{"VarCharValue": "zone"}, {"VarCharValue": "attempts"}]},
                 {"Data": [{"VarCharValue": "paint"}, {"VarCharValue": "120"}]}]}}, {"QueryExecutionId": "q1"})
    with stub:
        res = lab11.run_query(FakeSession(athena=client), "SELECT 1")
    assert res["state"] == "SUCCEEDED" and res["scanned"] == 41873
    assert res["columns"] == ["zone", "attempts"] and res["rows"] == [["paint", "120"]]


def test_snapshot_body_matches_the_panel_fixture_shape():
    rows = [["falcons", "paint", "10", "4", "8", "2"], ["comets", "paint", "6", "3", "6", "2"],
            ["falcons", "free_throw", "4", "3", "3", "2"], ["drill", "paint", "1", "1", "2", "1"]]
    body = lab11.snapshot_body(rows, "2026-12-07T09:30:00Z", {"id": "q", "scanned": 5, "engine_ms": 7})
    assert [t["team"] for t in body["teams"]] == ["falcons", "comets"]
    assert body["teams"][0]["zones"][0]["zone"] == "paint" and body["teams"][0]["attempts"] == 14
    assert body["games"] == 2 and body["shots"] == 20
    fixture = json.loads((REPO / "src/web/dev-fixtures/shots/zones.json").read_text())
    assert set(fixture) - {"state"} == set(body)


def test_fixture_agrees_with_gamesim():
    fixture = json.loads((REPO / "src/web/dev-fixtures/shots/zones.json").read_text())
    total = sum(1 for e in gamesim.season_events() if e["type"] == "shot")
    assert fixture["shots"] == total and fixture["games"] == 24


def test_help_needs_no_credentials():
    parser = lab11.build_parser()
    with pytest.raises(SystemExit) as exit_:
        parser.parse_args(["--help"])
    assert exit_.value.code == 0


# ---------------------------------------------------------------- stretch X4: shards and consumers

TWO_SHARDS = [
    {"ShardId": "shardId-000000000001", "HashKeyRange": {"StartingHashKey": "0",
                                                         "EndingHashKey": str(2 ** 127 - 1)},
     "SequenceNumberRange": {"StartingSequenceNumber": "1"}},
    {"ShardId": "shardId-000000000002", "HashKeyRange": {"StartingHashKey": str(2 ** 127),
                                                         "EndingHashKey": str(2 ** 128 - 1)},
     "SequenceNumberRange": {"StartingSequenceNumber": "1"}},
]


def test_one_key_always_maps_to_one_shard():
    shard = lab11.shard_for_key(lab11.HOT_KEY, TWO_SHARDS)
    assert shard in {s["ShardId"] for s in TWO_SHARDS}
    entries = lab11.burst_records("one", 50)
    assert {lab11.shard_for_key(e["PartitionKey"], TWO_SHARDS) for e in entries} == {shard}


def test_many_keys_spread_over_both_shards():
    entries = lab11.burst_records("many", 400)
    assert len({e["PartitionKey"] for e in entries}) == 400
    spread = [lab11.shard_for_key(e["PartitionKey"], TWO_SHARDS) for e in entries]
    assert all(spread.count(s["ShardId"]) > 120 for s in TWO_SHARDS)


def test_tally_puts_refused_records_on_their_keys_shard():
    entries = lab11.burst_records("one", 3)
    hot = lab11.shard_for_key(lab11.HOT_KEY, TWO_SHARDS)
    results = [{"ShardId": hot, "SequenceNumber": "1"},
               {"ErrorCode": "ProvisionedThroughputExceededException", "ErrorMessage": "Rate exceeded"},
               {"ErrorCode": "ProvisionedThroughputExceededException", "ErrorMessage": "Rate exceeded"}]
    board = lab11.tally(entries, results, TWO_SHARDS)
    assert board[hot] == [1, 2]
    assert sum(sum(v) for k, v in board.items() if k != hot) == 0


def test_burst_records_fit_one_put_records_call_each():
    entries = lab11.burst_records("many")
    chunks = lab11.batches(entries)
    assert len(entries) == lab11.BURST_RECORDS and all(len(c) <= 500 for c in chunks)
    later = lab11.burst_records("many", 10, start=lab11.BURST_RECORDS)
    assert not {e["PartitionKey"] for e in later} & {e["PartitionKey"] for e in entries}
    assert lab11.BURST_RECORDS / lab11.BURST_ROUND_S > 2000
    assert all(sum(len(e["Data"]) + len(e["PartitionKey"]) for e in c) < 5 * 1024 * 1024 for c in chunks)


def test_replay_reads_closed_parent_and_children(capsys):
    client, stub = stubbed("kinesis")
    parent = {"ShardId": "shardId-000000000000", "HashKeyRange": {"StartingHashKey": "0",
                                                                  "EndingHashKey": str(2 ** 128 - 1)},
              "SequenceNumberRange": {"StartingSequenceNumber": "1", "EndingSequenceNumber": "9"}}
    children = [dict(s, ParentShardId=parent["ShardId"]) for s in TWO_SHARDS]
    data = lab11.record(lab11.shots_for(["2026-11-03"])[0])["Data"]
    rec = {"SequenceNumber": "1", "Data": data, "PartitionKey": "k"}
    stub.add_response("list_shards", {"Shards": [parent] + children}, {"StreamName": lab11.KDS_STREAM})
    for shard, n in ((parent, 3), (children[0], 1), (children[1], 0)):
        stub.add_response("get_shard_iterator", {"ShardIterator": "x" * 10},
                          {"StreamName": lab11.KDS_STREAM, "ShardId": shard["ShardId"],
                           "ShardIteratorType": "TRIM_HORIZON"})
        if shard is parent:
            stub.add_response("get_records", {"Records": [rec] * n, "MillisBehindLatest": 0})
        else:
            stub.add_response("get_records", {"Records": [rec] * n, "NextShardIterator": "y" * 10,
                                              "MillisBehindLatest": 0})
            if n:
                stub.add_response("get_records", {"Records": [], "NextShardIterator": "y" * 10,
                                                  "MillisBehindLatest": 0})

    class Args:
        profile = region = None

    import labkit
    orig = labkit.session_from_args
    labkit.session_from_args = lambda args, region=None: FakeSession(kinesis=client)
    try:
        with stub:
            lab11.cmd_replay(Args())
    finally:
        labkit.session_from_args = orig
    out = capsys.readouterr().out
    assert "Read 4 records" in out and "closed" in out and out.count("open ") == 2
