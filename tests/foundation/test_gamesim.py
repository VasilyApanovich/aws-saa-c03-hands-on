"""gamesim: deterministic, varied enough for the events and analytics labs, and in step with season.json."""

import json
from collections import Counter
from itertools import combinations

import pytest

import gamesim

STATS_JSON = gamesim.SEASON_JSON


def test_same_inputs_same_game():
    a = gamesim.simulate_game("g003", "falcons", "tide", seed=11)
    b = gamesim.simulate_game("g003", "falcons", "tide", seed=11)
    assert a == b
    assert a != gamesim.simulate_game("g003", "falcons", "tide", seed=12)


def test_schedule_shape():
    games = gamesim.schedule()
    assert len(games) == 24 and games[0]["game_id"] == "g001" and games[-1]["game_id"] == "g024"
    pairs = Counter(frozenset((g["home"], g["away"])) for g in games)
    assert set(pairs) == {frozenset(p) for p in combinations(gamesim.TEAM_IDS, 2)}
    assert set(pairs.values()) == {4}
    homes = Counter(g["home"] for g in games)
    assert set(homes.values()) == {6}
    assert len({g["date"] for g in games}) == 12


def test_event_fields_and_running_score():
    events = gamesim.simulate_game("g001", "falcons", "pioneers")
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert len({e["event_id"] for e in events}) == len(events)
    for e in events:
        for key in ("game_id", "seq", "period", "clock", "timestamp", "team", "player", "type", "home_score", "away_score"):
            assert key in e
    shots = [e for e in events if e["type"] == "shot"]
    assert {"zone", "made", "points", "x", "y", "distance_ft"} <= set(shots[0])
    assert {e["zone"] for e in shots} == set(gamesim.ZONES) | {"free_throw"}
    assert {True, False} == {e["made"] for e in shots}
    types = {e["type"] for e in events}
    assert {"shot", "rebound", "foul", "turnover", "period_start", "period_end", "game_end"} <= types
    home_points = sum(e["points"] for e in shots if e["team"] == "falcons")
    assert events[-1]["home_score"] == home_points
    assert events[-1]["type"] == "game_end"
    assert events[0]["timestamp"] == "2026-11-03T19:00:00Z"
    stamps = [e["timestamp"] for e in events]
    assert stamps == sorted(stamps)


def test_box_score_matches_the_play_by_play():
    events = gamesim.simulate_game("g002", "comets", "tide")
    box = gamesim.box_score(events)
    assert box["home"] == "comets" and box["away"] == "tide"
    assert box["final"] == {"comets": events[-1]["home_score"], "tide": events[-1]["away_score"]}
    assert box["final"][box["winner"]] > min(box["final"].values())
    team = box["teams"]["comets"]
    assert team["points"] == 2 * (team["fgm"] - team["fg3m"]) + 3 * team["fg3m"] + team["ftm"]
    assert sum(p["points"] for p in box["players"].values() if p["team"] == "comets") == team["points"]
    assert box["skipped"] == 0


def test_poison_inserts_exactly_one_malformed_event():
    clean = gamesim.simulate_game("g005", "falcons", "comets")
    dirty = gamesim.simulate_game("g005", "falcons", "comets", poison=True)
    assert len(dirty) == len(clean) + 1
    bad = [e for e in dirty if gamesim.is_malformed(e)]
    assert len(bad) == 1 and bad[0]["points"] == "three" and "made" not in bad[0]
    assert not any(gamesim.is_malformed(e) for e in clean)
    assert gamesim.box_score(dirty)["final"] == gamesim.box_score(clean)["final"]
    assert gamesim.box_score(dirty)["skipped"] == 1


def test_unscheduled_game_and_bad_teams():
    events = gamesim.simulate_game("exhibition", "tide", "comets", seed=7)
    assert gamesim.box_score(events)["home"] == "tide"
    with pytest.raises(ValueError):
        gamesim.simulate_game("x", "tide", "tide")
    with pytest.raises(ValueError):
        gamesim.simulate_game("x", "tide", "lakers")
    with pytest.raises(KeyError):
        gamesim.scheduled_game("g999")


def test_season_events_span_dates():
    dates = {e["timestamp"][:10] for e in gamesim.season_events(games=6)}
    assert len(dates) >= 3


def test_names_are_unique_and_staff_match_the_referee():
    names = [p["name"] for t in gamesim.TEAMS.values() for p in t["roster"]]
    staff = [s["name"] for t in gamesim.TEAMS.values() for s in t["staff"]]
    assert len(set(names + staff)) == len(names + staff)
    ids = [p["id"] for t in gamesim.TEAMS.values() for p in t["roster"]]
    assert len(set(ids)) == len(ids)
    assert gamesim.player_by_id("fal-03")["team"] == "falcons"
    import referee
    assert {m["name"] for m in referee.ROSTER} <= set(staff)


def test_season_json_is_current():
    on_disk = json.loads(STATS_JSON.read_text())
    assert on_disk == json.loads(json.dumps(gamesim.season_summary()))
    assert sum(s["wins"] for s in on_disk["team_stats"].values()) == 24
