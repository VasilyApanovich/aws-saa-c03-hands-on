"""tools/lab00.py: the season seed and the parser, with DynamoDB stubbed: no network."""

import boto3
import pytest
from botocore.stub import ANY, Stubber

import gamesim
import lab00


class OneClientSession:
    def __init__(self, client):
        self._client = client

    def client(self, service, **_):
        assert service == "dynamodb"
        return self._client


def test_scheduled_items_cover_the_season():
    items = lab00.scheduled_items()
    assert len(items) == 24
    assert items[0]["game_id"] == "g001" and items[-1]["game_id"] == "g024"
    assert {i["status"] for i in items} == {"scheduled"}
    assert set(items[0]) == {"game_id", "date", "home", "away", "home_score", "away_score", "status", "last_seq", "updated_at"}


def test_final_result_matches_the_schedule_command():
    r = lab00.final_result("g001")
    g = gamesim.scheduled_game("g001")
    events = gamesim.simulate_game("g001", g["home"], g["away"])
    final = gamesim.box_score(events)["final"]
    assert (r["home_score"], r["away_score"]) == (final[g["home"]], final[g["away"]])
    assert r["last_seq"] == events[-1]["seq"]


def test_seed_is_conditional_and_idempotent():
    client = boto3.client("dynamodb", region_name="us-west-2", aws_access_key_id="t", aws_secret_access_key="t")
    stub = Stubber(client)
    # Run 2: every game already exists and every final is already final.
    for _ in range(24):
        stub.add_client_error("put_item", "ConditionalCheckFailedException", http_status_code=400,
                              expected_params={"TableName": "courtside-scores", "Item": ANY,
                                               "ConditionExpression": "attribute_not_exists(game_id)"})
    for _ in range(3):
        stub.add_client_error("update_item", "ConditionalCheckFailedException", http_status_code=400)
    with stub:
        result = lab00.seed_table(OneClientSession(client), "courtside-scores", finals=3, out=lambda *_: None)
    assert result == {"created": 0, "finished": 0}
    stub.assert_no_pending_responses()


def test_seed_first_run_writes_everything():
    client = boto3.client("dynamodb", region_name="us-west-2", aws_access_key_id="t", aws_secret_access_key="t")
    stub = Stubber(client)
    for _ in range(24):
        stub.add_response("put_item", {})
    for _ in range(2):
        stub.add_response("update_item", {})
    with stub:
        result = lab00.seed_table(OneClientSession(client), "courtside-scores", finals=2, out=lambda *_: None)
    assert result == {"created": 24, "finished": 2}


@pytest.mark.parametrize("argv", [["env"], ["seed"], ["check", "all"], ["score", "g007", "1", "2"], ["catchup"]])
def test_parser_accepts(argv):
    args = lab00.build_parser().parse_args(argv)
    assert callable(args.run)
