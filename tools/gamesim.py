#!/usr/bin/env python3
"""gamesim: the Courtside league, simulated. The single source of team, player and game names.

Everything here is invented: the league, its four teams, every player and every
staff member. Nothing is random between runs: the same arguments always give the
same games, so a lab page can say "game g003 ends 104 to 98" and be right.

    python tools/gamesim.py teams                     rosters
    python tools/gamesim.py schedule                  the season schedule with final scores
    python tools/gamesim.py game g003                 play-by-play of one scheduled game
    python tools/gamesim.py game --home tide --away comets --seed 7 --format jsonl --poison
    python tools/gamesim.py export                    write src/stats_api/season.json

Library use (``tools/`` is on ``sys.path`` for lab tools and tests)::

    import gamesim
    events = gamesim.simulate_game("g003", "falcons", "comets", seed=gamesim.DEFAULT_SEED)
    shots = [e for e in events if e["type"] == "shot"]
    print(gamesim.box_score(events)["final"])

Public names: ``TEAMS``, ``TEAM_IDS``, ``ZONES``, ``EVENT_TYPES``, ``SCORING_TYPES``,
``DEFAULT_SEED``, ``SEASON_START``, ``player_by_id()``, ``schedule()``, ``scheduled_game()``,
``simulate_game()``, ``season_events()``, ``is_malformed()``, ``box_score()``,
``season_summary()``.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

REPO = Path(__file__).resolve().parent.parent
SEASON_JSON = REPO / "src" / "stats_api" / "season.json"

DEFAULT_SEED = 2026
"""The seed behind every number a lab page quotes. Change it and the season changes."""

SEASON_NAME = "2026-27"
SEASON_START = date(2026, 11, 3)
"""First game day. Game days are three days apart, two games a day, 12 game days."""

PERIODS = 4
PERIOD_SECONDS = 12 * 60
OVERTIME_SECONDS = 5 * 60

# ---------------------------------------------------------------- the league

def _roster(prefix: str, players: list) -> list:
    return [{"id": f"{prefix}-{num:02d}", "name": name, "number": num, "position": pos, "usage": usage, "skill": skill}
            for (num, name, pos, usage, skill) in players]


TEAMS = {
    "falcons": {
        "id": "falcons", "name": "Falcons", "short": "FAL", "arena": "Ridgeline Dome",
        "staff": [
            {"badge": "F-COACH-01", "job": "coach", "name": "Dana Whitlock"},
            {"badge": "F-SCOUT-02", "job": "scout", "name": "Ravi Okonkwo"},
        ],
        "roster": _roster("fal", [
            (3, "Arlo Pennington", "G", 1.30, 0.03),
            (8, "Desmond Achterberg", "G", 1.05, 0.00),
            (11, "Kofi Marlowe", "F", 1.20, 0.02),
            (21, "Silas Brennerman", "F", 0.85, -0.01),
            (34, "Tobias Wrenfield", "C", 1.00, 0.01),
            (5, "Emeka Thorsby", "G", 0.70, -0.02),
            (17, "Joaquin Delacroix-Hale", "F", 0.60, 0.00),
            (44, "Wyatt Osei-Lindqvist", "C", 0.50, -0.03),
        ]),
    },
    "comets": {
        "id": "comets", "name": "Comets", "short": "COM", "arena": "Starfield Pavilion",
        "staff": [
            {"badge": "C-COACH-01", "job": "coach", "name": "Marisol Vance"},
            {"badge": "C-SCOUT-07", "job": "scout", "name": "Teddy Brandt"},
        ],
        "roster": _roster("com", [
            (1, "Rafferty Nkemelu", "G", 1.35, 0.02),
            (7, "Bastian Quarles", "G", 1.00, 0.01),
            (13, "Odell Fenwright", "F", 1.10, 0.00),
            (22, "Leopold Sarkisian-Park", "F", 0.90, 0.01),
            (40, "Casimir Ndiaye-Holm", "C", 0.95, 0.03),
            (9, "Ezra Valcourt", "G", 0.65, -0.01),
            (24, "Niko Halvorsen-Ruiz", "F", 0.55, -0.02),
            (52, "Thaddeus Okafor-Lane", "C", 0.45, 0.00),
        ]),
    },
    "tide": {
        "id": "tide", "name": "Tide", "short": "TID", "arena": "Harborfront Arena",
        "staff": [
            {"badge": "T-COACH-01", "job": "coach", "name": "Imani Castellanos"},
        ],
        "roster": _roster("tid", [
            (2, "Malik Ostrander", "G", 1.25, 0.01),
            (6, "Felix Abernethy-Oyelaran", "G", 1.10, 0.02),
            (15, "Ignatius Moreau-Kibe", "F", 1.05, 0.00),
            (23, "Corwin Takahashi-Dunn", "F", 0.90, -0.01),
            (33, "Lucian Mbatha", "C", 1.00, 0.02),
            (10, "Rowan Elsworth-Ibarra", "G", 0.70, 0.00),
            (19, "Dashiell Kowalczyk", "F", 0.55, -0.02),
            (50, "Ambrose Nwachukwu-Tate", "C", 0.45, -0.01),
        ]),
    },
    "pioneers": {
        "id": "pioneers", "name": "Pioneers", "short": "PIO", "arena": "Frontier Fieldhouse",
        "staff": [
            {"badge": "P-COACH-01", "job": "coach", "name": "Lars Hendry"},
        ],
        "roster": _roster("pio", [
            (4, "Gideon Thistlewood", "G", 1.20, 0.00),
            (12, "Anselm Oduya", "G", 1.15, 0.01),
            (14, "Cyrus Pemberton-Achebe", "F", 1.10, 0.02),
            (25, "Jasper Vukovic-Reyes", "F", 0.95, 0.00),
            (31, "Ondrej Lafleur", "C", 0.95, 0.00),
            (0, "Barnaby Asante-Wolfe", "G", 0.70, -0.01),
            (20, "Quentin Haverkamp", "F", 0.55, -0.01),
            (41, "Isidore Mensah-Larkin", "C", 0.45, -0.02),
        ]),
    },
}
"""Team id -> ``{id, name, short, arena, staff: [...], roster: [{id, name, number, position, usage, skill}]}``.
Staff badges match the Lab 1 referee. ``usage`` and ``skill`` only steer the simulation."""

TEAM_IDS = tuple(TEAMS)
"""``("falcons", "comets", "tide", "pioneers")``"""

ZONES = {
    # zone: (share of field-goal attempts, base make rate, points, distance range in feet)
    "restricted_area": (0.28, 0.63, 2, (0.5, 4.0)),
    "paint": (0.14, 0.42, 2, (4.0, 14.0)),
    "midrange": (0.13, 0.41, 2, (14.0, 22.0)),
    "corner_three": (0.11, 0.39, 3, (22.0, 23.0)),
    "above_break_three": (0.34, 0.35, 3, (23.75, 28.0)),
}
"""Field-goal zones: ``{zone: (share, make_rate, points, (min_ft, max_ft))}``. Free throws use zone ``free_throw``."""

FREE_THROW_RATE = 0.77
EVENT_TYPES = ("period_start", "shot", "rebound", "foul", "turnover", "timeout", "period_end", "game_end")
"""Every ``type`` an event can have. Shots include free throws (zone ``free_throw``)."""

SCORING_TYPES = ("shot",)
"""Only a made shot changes the score. Every other event type is non-scoring."""

TURNOVER_REASONS = ("bad pass", "lost ball", "travel", "offensive foul", "shot clock", "out of bounds")


def player_by_id(player_id: str) -> Optional[dict]:
    """The roster entry for a player id such as ``"fal-03"``, or None."""
    for team in TEAMS.values():
        for p in team["roster"]:
            if p["id"] == player_id:
                return dict(p, team=team["id"])
    return None


# ---------------------------------------------------------------- schedule

def schedule(start: date = SEASON_START) -> list:
    """The season: 24 games, every team plays every other team four times (twice at home).

    Returns dicts ``{game_id, date, tipoff, home, away}`` in play order. ``game_id`` is
    ``g001`` … ``g024``; ``date`` is ``YYYY-MM-DD``; ``tipoff`` is ISO 8601 UTC.
    Two games a day, every third day, so events span twelve dates.
    """
    t = list(TEAM_IDS)
    rounds = []
    for _ in range(len(t) - 1):  # circle method: first team fixed, others rotate
        rounds.append([(t[0], t[3]), (t[1], t[2])])
        t = [t[0], t[3], t[1], t[2]]
    swapped = [[(b, a) for a, b in r] for r in rounds]
    all_rounds = rounds + swapped + swapped + rounds
    games = []
    for day, pairs in enumerate(all_rounds):
        when = start + timedelta(days=3 * day)
        for slot, (home, away) in enumerate(pairs):
            hour, minute = (19, 0) if slot == 0 else (21, 30)
            tipoff = datetime(when.year, when.month, when.day, hour, minute, tzinfo=timezone.utc)
            games.append({"game_id": f"g{len(games) + 1:03d}", "date": when.isoformat(),
                          "tipoff": tipoff.strftime("%Y-%m-%dT%H:%M:%SZ"), "home": home, "away": away})
    return games


def scheduled_game(game_id: str) -> dict:
    """The schedule entry for ``game_id``; raises ``KeyError`` for an unknown id."""
    for g in schedule():
        if g["game_id"] == game_id:
            return g
    raise KeyError(f"no scheduled game {game_id!r}; ids run g001 to g024")


# ---------------------------------------------------------------- one game

def _clock(remaining: int) -> str:
    remaining = max(0, remaining)
    return f"{remaining // 60:02d}:{remaining % 60:02d}"


def _pick_player(rng: random.Random, team: str) -> dict:
    roster = TEAMS[team]["roster"]
    return rng.choices(roster, weights=[p["usage"] for p in roster])[0]


def _shot_location(rng: random.Random, zone: str) -> tuple:
    """(x, y, distance) in feet, hoop at (0, 0), y towards half court."""
    lo, hi = ZONES[zone][3]
    distance = rng.uniform(lo, hi)
    if zone == "corner_three":
        x = rng.choice((-1, 1)) * 22.0
        y = rng.uniform(0.0, math.sqrt(max(0.0, distance ** 2 - 22.0 ** 2)) or 3.0)
        distance = math.hypot(x, y)
    else:
        angle = rng.uniform(0.15, math.pi - 0.15) if zone in ("midrange", "above_break_three") else rng.uniform(0.0, math.pi)
        x, y = distance * math.cos(angle), distance * math.sin(angle)
    return round(x, 1), round(y, 1), round(distance, 1)


def simulate_game(game_id: str, home: str, away: str, seed: int = DEFAULT_SEED, *, tipoff: Optional[str] = None,
                  poison: bool = False) -> list:
    """Simulate one game and return its play-by-play as a list of event dicts, in order.

    Deterministic: the same ``game_id``, teams and ``seed`` always give the same
    events. ``tipoff`` (ISO 8601 UTC) sets the wall-clock ``timestamp`` of the
    first event; it defaults to the scheduled tip-off for a scheduled ``game_id``,
    otherwise to ``SEASON_START`` at 19:00 UTC.

    Every event has: ``game_id``, ``event_id`` (``<game_id>-<seq:04d>``, unique,
    use it for idempotency), ``seq`` (1, 2, 3 …), ``period`` (5+ is overtime),
    ``clock`` (``MM:SS`` left in the period), ``timestamp``, ``team`` and
    ``player`` (name) and ``player_id`` (None for period and game events),
    ``type`` (see ``EVENT_TYPES``), and ``home_score``/``away_score`` after the event.

    By type: ``shot`` adds ``zone``, ``made``, ``points`` (0 when missed),
    ``shot_value`` (1, 2 or 3), ``distance_ft``, ``x``, ``y`` (feet, hoop at 0,0;
    free throws are at 0, 15); ``rebound`` adds ``offensive``; ``foul`` adds
    ``foul_type`` (``shooting`` or ``personal``) and ``on`` (the fouled player);
    ``turnover`` adds ``reason``; ``period_start`` and ``game_end`` add ``home`` and
    ``away``, and ``game_end`` adds ``winner``.

    ``poison=True`` inserts one malformed event part-way through (``points`` is the
    string ``"three"``, ``made`` is missing, ``player`` is None), the kind of message
    that crashes a careless consumer. It does not change the score.
    ``is_malformed()`` recognises it.
    """
    for t in (home, away):
        if t not in TEAMS:
            raise ValueError(f"unknown team {t!r}; teams are {', '.join(TEAM_IDS)}")
    if home == away:
        raise ValueError("a team cannot play itself")
    if tipoff is None:
        try:
            tipoff = scheduled_game(game_id)["tipoff"]
        except KeyError:
            tipoff = f"{SEASON_START.isoformat()}T19:00:00Z"
    wall = datetime.strptime(tipoff, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)

    rng = random.Random(f"courtside:{game_id}:{home}:{away}:{seed}")
    score = {home: 0, away: 0}
    events: list = []
    state = {"period": 1, "remaining": PERIOD_SECONDS, "wall": wall}

    def emit(type_, team=None, player=None, **extra):
        event = {
            "game_id": game_id, "seq": 0, "event_id": "", "period": state["period"], "clock": _clock(state["remaining"]),
            "timestamp": state["wall"].strftime("%Y-%m-%dT%H:%M:%SZ"), "team": team,
            "player": player["name"] if player else None, "player_id": player["id"] if player else None, "type": type_,
        }
        event.update(extra)
        event["home_score"], event["away_score"] = score[home], score[away]
        events.append(event)
        return event

    def tick(seconds):
        seconds = min(seconds, state["remaining"])
        state["remaining"] -= seconds
        # Real time runs about 2.3x game time (stoppages, free throws, reviews).
        state["wall"] += timedelta(seconds=int(seconds * 2.3) + rng.randint(0, 6))

    def shoot(team, shooter, zone=None):
        if zone is None:
            zone = rng.choices(list(ZONES), weights=[z[0] for z in ZONES.values()])[0]
        _, rate, value, _ = ZONES[zone]
        made = rng.random() < rate + shooter["skill"]
        x, y, dist = _shot_location(rng, zone)
        if made:
            score[team] += value
        emit("shot", team, shooter, zone=zone, made=made, points=value if made else 0, shot_value=value,
             distance_ft=dist, x=x, y=y)
        return made

    def free_throws(team, shooter, count):
        made_last = False
        for _ in range(count):
            made_last = rng.random() < FREE_THROW_RATE + shooter["skill"]
            if made_last:
                score[team] += 1
            emit("shot", team, shooter, zone="free_throw", made=made_last, points=1 if made_last else 0, shot_value=1,
                 distance_ft=15.0, x=0.0, y=15.0)
        return made_last

    def rebound(offense, defense):
        offensive = rng.random() < 0.26
        team = offense if offensive else defense
        emit("rebound", team, _pick_player(rng, team), offensive=offensive)
        return offensive

    def play_period(length):
        state["remaining"] = length
        emit("period_start", home=home, away=away)
        offense = home if (state["period"] % 2 == 1) else away
        while state["remaining"] > 0:
            defense = away if offense == home else home
            tick(rng.randint(6, 22))
            roll = rng.random()
            if roll < 0.025:
                emit("timeout", offense)
                continue
            if roll < 0.155:
                emit("turnover", offense, _pick_player(rng, offense), reason=rng.choice(TURNOVER_REASONS))
            elif roll < 0.255:
                shooter = _pick_player(rng, offense)
                emit("foul", defense, _pick_player(rng, defense), foul_type="shooting", on=shooter["name"])
                three = rng.random() < 0.1
                if not free_throws(offense, shooter, 3 if three else 2):
                    if rebound(offense, defense):
                        continue
            else:
                if rng.random() < 0.08:
                    emit("foul", defense, _pick_player(rng, defense), foul_type="personal", on=_pick_player(rng, offense)["name"])
                    tick(rng.randint(2, 8))
                attempts = 0
                while True:
                    attempts += 1
                    if shoot(offense, _pick_player(rng, offense)) or attempts > 3:
                        break
                    if not rebound(offense, defense):
                        break
                    tick(rng.randint(2, 6))
            offense = defense
        emit("period_end")
        # Break between periods: 2 minutes, 15 at half-time.
        state["wall"] += timedelta(minutes=15 if state["period"] == 2 else 2)

    for _ in range(PERIODS):
        play_period(PERIOD_SECONDS)
        state["period"] += 1
    while score[home] == score[away]:
        play_period(OVERTIME_SECONDS)
        state["period"] += 1
    state["period"] -= 1
    state["remaining"] = 0
    emit("game_end", home=home, away=away, winner=home if score[home] > score[away] else away)

    if poison:
        at = len(events) // 2
        bad = dict(events[at - 1])
        bad.update({"type": "shot", "team": away, "player": None, "player_id": None, "zone": "above_break_three",
                    "points": "three", "shot_value": 3, "distance_ft": 25.0, "x": 0.0, "y": 25.0})
        for key in ("made", "offensive", "foul_type", "on", "reason"):
            bad.pop(key, None)
        events.insert(at, bad)

    for i, event in enumerate(events, 1):
        event["seq"] = i
        event["event_id"] = f"{game_id}-{i:04d}"
    return events


def season_events(seed: int = DEFAULT_SEED, games: Optional[int] = None) -> Iterator[dict]:
    """Every event of the season (or of the first ``games`` games), game by game, in order.

    Shots for an analytics lab: ``(e for e in season_events() if e["type"] == "shot")``.
    Timestamps span the twelve game days of the schedule.
    """
    for g in schedule()[:games]:
        yield from simulate_game(g["game_id"], g["home"], g["away"], seed, tipoff=g["tipoff"])


def is_malformed(event: dict) -> bool:
    """True for an event a well-behaved consumer should refuse (the ``poison=True`` event, or anything similar)."""
    if not isinstance(event, dict) or event.get("type") not in EVENT_TYPES:
        return True
    for key in ("game_id", "seq", "period", "type"):
        if key not in event:
            return True
    if event["type"] == "shot":
        return (not isinstance(event.get("points"), int) or isinstance(event.get("points"), bool)
                or not isinstance(event.get("made"), bool) or not event.get("player"))
    return False


# ---------------------------------------------------------------- box score

def _blank_line() -> dict:
    return {"points": 0, "fgm": 0, "fga": 0, "fg3m": 0, "fg3a": 0, "ftm": 0, "fta": 0, "rebounds": 0,
            "offensive_rebounds": 0, "turnovers": 0, "fouls": 0}


def box_score(events: list) -> dict:
    """Totals for one game's events.

    Returns ``{game_id, home, away, final: {team: points}, winner, periods,
    teams: {team: line}, players: {player_id: line + name + team}, skipped}``
    where a line has ``points, fgm, fga, fg3m, fg3a, ftm, fta, rebounds,
    offensive_rebounds, turnovers, fouls``. Malformed events are not counted;
    ``skipped`` says how many there were.
    """
    teams: dict = {}
    players: dict = {}
    skipped = 0
    game_id = events[0]["game_id"] if events else None
    periods = 0
    for e in events:
        if is_malformed(e):
            skipped += 1
            continue
        periods = max(periods, e["period"])
        team = e.get("team")
        if not team or not e.get("player_id"):
            continue
        t = teams.setdefault(team, _blank_line())
        p = players.setdefault(e["player_id"], dict(_blank_line(), name=e["player"], team=team))
        kind = e["type"]
        for line in (t, p):
            if kind == "shot":
                made = e["made"]
                line["points"] += e["points"]
                if e["zone"] == "free_throw":
                    line["fta"] += 1
                    line["ftm"] += made
                else:
                    line["fga"] += 1
                    line["fgm"] += made
                    if e["shot_value"] == 3:
                        line["fg3a"] += 1
                        line["fg3m"] += made
            elif kind == "rebound":
                line["rebounds"] += 1
                line["offensive_rebounds"] += bool(e.get("offensive"))
            elif kind == "turnover":
                line["turnovers"] += 1
            elif kind == "foul":
                line["fouls"] += 1
    end = next((e for e in reversed(events) if e.get("type") == "game_end"), None)
    marker = next((e for e in events if e.get("type") in ("period_start", "game_end") and "home" in e), {})
    home, away = marker.get("home"), marker.get("away")
    final = {k: v["points"] for k, v in teams.items()}
    return {"game_id": game_id, "home": home, "away": away, "final": final,
            "winner": end.get("winner") if end else None, "periods": periods, "teams": teams, "players": players,
            "skipped": skipped}


# ---------------------------------------------------------------- the season

def season_summary(seed: int = DEFAULT_SEED) -> dict:
    """Everything ``src/stats_api/season.json`` holds: teams, games with final scores, standings and team stats.

    ``team_stats[team]`` has ``games, wins, losses, points_for, points_against,
    ppg, opp_ppg, fg_pct, fg3_pct, ft_pct, rpg, tpg, zones`` (attempts and makes by
    zone) and ``top_scorers`` (three players with points per game).
    """
    games = []
    agg = {t: {"games": 0, "wins": 0, "losses": 0, "points_for": 0, "points_against": 0, "line": _blank_line(),
               "zones": {z: {"attempts": 0, "made": 0} for z in list(ZONES) + ["free_throw"]}, "players": {}}
           for t in TEAM_IDS}
    for g in schedule():
        events = simulate_game(g["game_id"], g["home"], g["away"], seed, tipoff=g["tipoff"])
        box = box_score(events)
        home_pts, away_pts = box["final"].get(g["home"], 0), box["final"].get(g["away"], 0)
        games.append(dict(g, home_score=home_pts, away_score=away_pts, winner=box["winner"], periods=box["periods"],
                          events=len(events)))
        for team, mine, theirs in ((g["home"], home_pts, away_pts), (g["away"], away_pts, home_pts)):
            a = agg[team]
            a["games"] += 1
            a["wins" if mine > theirs else "losses"] += 1
            a["points_for"] += mine
            a["points_against"] += theirs
            for k, v in box["teams"].get(team, {}).items():
                a["line"][k] += v
        for e in events:
            if e["type"] == "shot":
                z = agg[e["team"]]["zones"][e["zone"]]
                z["attempts"] += 1
                z["made"] += e["made"]
        for pid, line in box["players"].items():
            agg[line["team"]]["players"].setdefault(pid, {"name": line["name"], "points": 0, "games": 0})
            agg[line["team"]]["players"][pid]["points"] += line["points"]
            agg[line["team"]]["players"][pid]["games"] += 1

    def pct(made, att):
        return round(made / att, 3) if att else 0.0

    team_stats = {}
    for team, a in agg.items():
        n, line = a["games"] or 1, a["line"]
        scorers = sorted(a["players"].items(), key=lambda kv: (-kv[1]["points"], kv[0]))[:3]
        team_stats[team] = {
            "games": a["games"], "wins": a["wins"], "losses": a["losses"],
            "points_for": a["points_for"], "points_against": a["points_against"],
            "ppg": round(a["points_for"] / n, 1), "opp_ppg": round(a["points_against"] / n, 1),
            "fg_pct": pct(line["fgm"], line["fga"]), "fg3_pct": pct(line["fg3m"], line["fg3a"]),
            "ft_pct": pct(line["ftm"], line["fta"]), "rpg": round(line["rebounds"] / n, 1),
            "tpg": round(line["turnovers"] / n, 1), "zones": a["zones"],
            "top_scorers": [{"id": pid, "name": p["name"], "ppg": round(p["points"] / max(p["games"], 1), 1)}
                            for pid, p in scorers],
        }
    standings = sorted(TEAM_IDS, key=lambda t: (-team_stats[t]["wins"], -(team_stats[t]["points_for"] - team_stats[t]["points_against"]), t))
    public_teams = {t: {k: v for k, v in info.items() if k != "roster"} | {
        "roster": [{k: p[k] for k in ("id", "name", "number", "position")} for p in info["roster"]]}
        for t, info in TEAMS.items()}
    return {"season": SEASON_NAME, "seed": seed, "generated_by": "python tools/gamesim.py export",
            "teams": public_teams, "games": games,
            "standings": [{"rank": i + 1, "team": t, "wins": team_stats[t]["wins"], "losses": team_stats[t]["losses"]}
                          for i, t in enumerate(standings)],
            "team_stats": team_stats}


# ---------------------------------------------------------------- command line

def _print_text(events: list) -> None:
    for e in events:
        who = f'{e["team"] or "":<8} {e["player"] or "":<24}' if e.get("team") else " " * 33
        what = e["type"]
        if is_malformed(e):
            what = f"MALFORMED {json.dumps({k: e.get(k) for k in ('type', 'points', 'player')})}"
        elif e["type"] == "shot":
            what = f'{"made" if e["made"] else "miss"} {e["zone"]} ({e["shot_value"]})'
        elif e["type"] == "rebound":
            what = "offensive rebound" if e["offensive"] else "defensive rebound"
        elif e["type"] == "foul":
            what = f'{e["foul_type"]} foul on {e["on"]}'
        elif e["type"] == "turnover":
            what = f'turnover: {e["reason"]}'
        elif e["type"] == "game_end":
            what = f'final, {e["winner"]} win'
        print(f'{e["seq"]:>4}  Q{e["period"]} {e["clock"]}  {who}  {what:<40} {e["home_score"]:>3}-{e["away_score"]:<3}')


def cmd_teams(args) -> int:
    for t in TEAMS.values():
        coach = next((s["name"] for s in t["staff"] if s["job"] == "coach"), "")
        print(f'{t["name"]} ({t["id"]}), {t["arena"]}, coach {coach}')
        for p in t["roster"]:
            print(f'  #{p["number"]:<3} {p["name"]:<26} {p["position"]}  {p["id"]}')
    return 0


def cmd_schedule(args) -> int:
    summary = season_summary(args.seed)
    for g in summary["games"]:
        print(f'{g["game_id"]}  {g["date"]}  {g["home"]:<9} {g["home_score"]:>3}  {g["away"]:<9} {g["away_score"]:>3}'
              f'{"  (OT)" if g["periods"] > PERIODS else ""}')
    return 0


def cmd_game(args) -> int:
    if args.game_id:
        g = scheduled_game(args.game_id)
        home, away, tipoff = args.home or g["home"], args.away or g["away"], g["tipoff"]
        game_id = args.game_id
    else:
        if not (args.home and args.away):
            print("Name a scheduled game (g001 to g024), or give both --home and --away.", file=sys.stderr)
            return 2
        home, away, tipoff, game_id = args.home, args.away, None, args.id
    events = simulate_game(game_id, home, away, args.seed, tipoff=tipoff, poison=args.poison)
    if args.format == "jsonl":
        for e in events:
            print(json.dumps(e, separators=(",", ":")))
    elif args.format == "box":
        print(json.dumps(box_score(events), indent=2))
    else:
        _print_text(events)
    return 0


def cmd_export(args) -> int:
    out = Path(args.out)
    summary = season_summary(args.seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1, sort_keys=False) + "\n")
    shown = out.relative_to(REPO) if out.resolve().is_relative_to(REPO) else out
    print(f"Wrote {shown}: {len(summary['games'])} games, seed {args.seed}.")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Simulate the Courtside league: teams, schedule, play-by-play.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED, help=f"simulation seed (default {DEFAULT_SEED})")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("teams", help="list teams, staff and rosters").set_defaults(run=cmd_teams)
    sub.add_parser("schedule", help="the season with final scores").set_defaults(run=cmd_schedule)
    p = sub.add_parser("game", help="play-by-play of one game")
    p.add_argument("game_id", nargs="?", help="a scheduled game, g001 to g024")
    p.add_argument("--home", choices=TEAM_IDS)
    p.add_argument("--away", choices=TEAM_IDS)
    p.add_argument("--id", default="exhibition", help="game id for an unscheduled game (default: exhibition)")
    p.add_argument("--poison", action="store_true", help="insert one malformed event")
    p.add_argument("--format", choices=("text", "jsonl", "box"), default="text")
    p.set_defaults(run=cmd_game)
    e = sub.add_parser("export", help="write src/stats_api/season.json")
    e.add_argument("--out", default=str(SEASON_JSON))
    e.set_defaults(run=cmd_export)
    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
