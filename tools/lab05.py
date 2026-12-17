#!/usr/bin/env python3
"""lab05: the play-by-play pipeline (SNS fan-out, SQS, Lambda consumers, the final whistle).

    python tools/lab05.py env                         export lines for the page's shell variables
    python tools/lab05.py play [--game g007] [--pace live|fast] [--poison]
    python tools/lab05.py approve [--game g007] [--reject]
    python tools/lab05.py deliveries --game g008      what the scoreboard consumer did with each delivery
    python tools/lab05.py check deploy|play|notifications|dlq|visibility|whistle|all
    python tools/lab05.py break visibility            the scoreboard queue's visibility timeout < processing time
    python tools/lab05.py restore visibility
    python tools/lab05.py catchup                     worked-answer by-hand steps (idempotent)

``play`` publishes one simulated game to the topic ``courtside-plays`` with your
own (sandbox) credentials, one SNS message per play: the ``gamesim`` event as JSON,
with message attributes ``game_id``, ``type``, ``team``, ``scoring`` and ``points``
(see ``attributes``). ``--pace live`` spreads the game over about two minutes,
``--pace fast`` sends it in batches of ten as fast as SNS accepts them. With no
``--game`` it plays the first game whose status is still ``scheduled``; naming a
game that was already played resets it first (scores to 0, status ``scheduled``,
its stored plays deleted). It then waits for the scoreboard to say ``final`` and
compares the score with the play-by-play.

``approve`` answers the final-whistle workflow: it finds each execution waiting
on the league office, reads the task token from the execution's history, and calls
``SendTaskSuccess`` with ``{"approved": true|false, "by": "league office"}``.

``catchup`` (what ``courtside.py catchup`` runs after deploying the worked answers):
puts the scoreboard queue's settings back if they were changed, moves anything in
the dead-letter queue back to its source queue, plays every game from g001 to g012
that the pipeline has not finished (scores final and a ``game_end`` stored in the
plays table) at fast pace, and approves every waiting final-whistle execution.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gamesim  # noqa: E402
import labkit  # noqa: E402
from labkit import Checklist, bold, dim, green, red, yellow  # noqa: E402

STACK = "Courtside-PlayByPlay"
TOPIC = "courtside-plays"
SCOREBOARD_QUEUE = "courtside-lab05-scoreboard"
PLAYS_QUEUE = "courtside-lab05-plays"
NOTIFICATIONS_QUEUE = "courtside-lab05-notifications"
DLQ = "courtside-lab05-dlq"
QUEUES = (SCOREBOARD_QUEUE, PLAYS_QUEUE, NOTIFICATIONS_QUEUE)
SCOREBOARD_FN = "courtside-lab05-scoreboard"
PLAYS_FN = "courtside-lab05-plays"
NOTIFICATIONS_FN = "courtside-lab05-notifications"
PLAYS_TABLE = "courtside-plays"
STATE_MACHINE = "courtside-final-whistle"
DLQ_ALARM = "courtside-lab05-dlq-not-empty"
DELIVERY_ALARM = "courtside-lab05-delivery-failed"
FUNCTION_TIMEOUT_S = 5
VISIBILITY_S = 30
BROKEN_VISIBILITY_S = 2
BROKEN_WORK_MS = 3000
LIVE_SECONDS = 120
CATCHUP_GAMES = 12
DRILL_GAME = "drill-lab05"
FAST_BATCH = 10


def log_group(function: str) -> str:
    return f"/aws/lambda/{function}"


# ---------------------------------------------------------------- the play event format

def attributes(event: dict) -> dict:
    """SNS message attributes for one play: what subscription filter policies can match on.

    ``game_id`` (String), ``type`` (String, one of gamesim.EVENT_TYPES), ``team`` (String,
    absent for period and game events), ``scoring`` (String ``"true"``/``"false"``: a made
    shot with whole-number points) and ``points`` (Number, only on scoring plays).
    """
    attrs = {
        "game_id": {"DataType": "String", "StringValue": str(event.get("game_id"))},
        "type": {"DataType": "String", "StringValue": str(event.get("type"))},
    }
    if event.get("team"):
        attrs["team"] = {"DataType": "String", "StringValue": str(event["team"])}
    points = event.get("points")
    scoring = (event.get("type") == "shot" and event.get("made") is True
               and isinstance(points, int) and not isinstance(points, bool) and points > 0)
    attrs["scoring"] = {"DataType": "String", "StringValue": "true" if scoring else "false"}
    if scoring:
        attrs["points"] = {"DataType": "Number", "StringValue": str(points)}
    return attrs


def entry(event: dict, idx: int) -> dict:
    # The trailing newline keeps Lab 11's raw copy one play per line: SNS raw delivery and
    # Firehose's source backup both pass the body through unchanged, and nothing else adds
    # a separator. JSON parsers ignore it, and the subscription filters read attributes only.
    body = json.dumps(event, separators=(",", ":")) + "\n"
    return {"Id": f"p{idx}", "Message": body, "MessageAttributes": attributes(event)}


def publish(sns, topic_arn: str, batch: list) -> None:
    """PublishBatch (at most 10). Retries the entries SNS reports as failed, once."""
    entries = [entry(e, i) for i, e in enumerate(batch)]
    out = sns.publish_batch(TopicArn=topic_arn, PublishBatchRequestEntries=entries)
    failed = {f["Id"] for f in out.get("Failed", [])}
    if failed:
        out = sns.publish_batch(TopicArn=topic_arn, PublishBatchRequestEntries=[e for e in entries if e["Id"] in failed])
        if out.get("Failed"):
            labkit.die(f"SNS refused {len(out['Failed'])} play(s): {out['Failed'][0].get('Message')}")


def pace_batches(events: list, pace: str, seconds: float = LIVE_SECONDS) -> list:
    """``[(delay_before_s, [events])]``: live spreads the game over ``seconds`` in one-second ticks."""
    if pace == "fast":
        return [(0.0, events[i:i + FAST_BATCH]) for i in range(0, len(events), FAST_BATCH)]
    per_tick = max(1, round(len(events) / seconds))
    return [(0.0 if i == 0 else 1.0, events[i:i + per_tick]) for i in range(0, len(events), per_tick)]


# ---------------------------------------------------------------- helpers

def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_json(url: str, timeout: float = 10.0) -> tuple:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}),
                                    timeout=timeout) as r:
            body, status = r.read(), r.status
    except urllib.error.HTTPError as err:
        body, status = err.read(), err.code
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None
    try:
        return status, json.loads(body.decode() or "null")
    except ValueError:
        return status, None


def outputs(session) -> dict:
    return labkit.stack_outputs(session, STACK)


def topic_arn(session) -> str:
    return labkit.platform_param(session, "plays/topic-arn")


def scores_table(session):
    return session.resource("dynamodb").Table(labkit.platform_param(session, "scores/table"))


def plays_table(session):
    return session.resource("dynamodb").Table(labkit.platform_param(session, "plays/table"))


def queue_url(session, name: str) -> str:
    return session.client("sqs").get_queue_url(QueueName=name)["QueueUrl"]


def queue_attrs(session, name: str, *names: str) -> dict:
    return session.client("sqs").get_queue_attributes(QueueUrl=queue_url(session, name),
                                                      AttributeNames=list(names))["Attributes"]


def function_env(session, name: str) -> dict:
    cfg = session.client("lambda").get_function_configuration(FunctionName=name)
    return (cfg.get("Environment") or {}).get("Variables", {})


def set_function_env(session, name: str, changes: dict) -> None:
    """Read-modify-write: UpdateFunctionConfiguration replaces the whole environment."""
    lam = session.client("lambda")
    env = dict(function_env(session, name))
    env.update(changes)
    lam.update_function_configuration(FunctionName=name, Environment={"Variables": env})
    lam.get_waiter("function_updated_v2").wait(FunctionName=name)


def game_item(session, game_id: str) -> Optional[dict]:
    return scores_table(session).get_item(Key={"game_id": game_id}, ConsistentRead=True).get("Item")


def next_scheduled(session) -> Optional[str]:
    for g in gamesim.schedule():
        item = game_item(session, g["game_id"])
        if item and item.get("status") == "scheduled":
            return g["game_id"]
    return None


def delete_plays(session, game_id: str) -> int:
    table = plays_table(session)
    keys, kwargs = [], {"KeyConditionExpression": "game_id = :g", "ExpressionAttributeValues": {":g": game_id},
                        "ProjectionExpression": "game_id, seq"}
    while True:
        page = table.query(**kwargs)
        keys += page.get("Items", [])
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    with table.batch_writer() as batch:
        for k in keys:
            batch.delete_item(Key={"game_id": k["game_id"], "seq": k["seq"]})
    return len(keys)


def reset_game(session, game_id: str) -> None:
    scores_table(session).update_item(
        Key={"game_id": game_id},
        UpdateExpression="SET home_score = :z, away_score = :z, last_seq = :z, #s = :st, updated_at = :t",
        ConditionExpression="attribute_exists(game_id)",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":z": 0, ":st": "scheduled", ":t": now_iso()},
    )
    removed = delete_plays(session, game_id)
    print(dim(f"  reset {game_id}: score 0-0, status scheduled, {removed} stored play(s) deleted"))


def wait_final(session, game_id: str, last_seq: int, timeout: float = 300) -> Optional[dict]:
    def done():
        item = game_item(session, game_id) or {}
        return item if item.get("status") == "final" and int(item.get("last_seq", 0)) == last_seq else None
    return labkit.wait_until(done, timeout=timeout, interval=3, message=f"the scoreboard to show {game_id} final")


def team(tid: str) -> str:
    return gamesim.TEAMS[tid]["name"]


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    out = outputs(session)
    labkit.print_env({
        "API_URL": labkit.api_url(session),
        "TOPIC_ARN": out.get("TopicArn"),
        "SCOREBOARD_QUEUE_URL": out.get("ScoreboardQueueUrl"),
        "PLAYS_QUEUE_URL": out.get("PlaysQueueUrl"),
        "NOTIFICATIONS_QUEUE_URL": out.get("NotificationsQueueUrl"),
        "DLQ_URL": out.get("DlqUrl"),
        "DLQ_ARN": out.get("DlqArn"),
        "PLAYS_TABLE": out.get("PlaysTableName"),
        "STATE_MACHINE_ARN": out.get("StateMachineArn"),
        "SCORES_TABLE": labkit.platform_param(session, "scores/table"),
    })
    return 0


# ---------------------------------------------------------------- play

def play_game(session, game_id: Optional[str], pace: str, poison: bool, quiet: bool = False) -> int:
    arn = topic_arn(session)
    if not game_id:
        game_id = next_scheduled(session)
        if not game_id:
            labkit.die("Every game of the season has been played. Name one to replay it: --game g007")
    try:
        g = gamesim.scheduled_game(game_id)
    except KeyError as err:
        labkit.die(str(err))
    item = game_item(session, game_id)
    if item is None:
        labkit.die(f"{game_id} is not in the scores table. Lab 0's seed puts the season there: python tools/lab00.py seed")
    if item.get("status") != "scheduled" or int(item.get("last_seq", 0)) > 0:
        # A finished game refuses every play (each seq is <= its last_seq), so the
        # scoreboard would not move. Say so, and put it back to tip-off first.
        print(yellow(f"{game_id} was already played ({item.get('status')}, last play {int(item.get('last_seq', 0))}). ") +
              "Resetting it to 0-0 so you can watch it again; it ends with the same score.")
        reset_game(session, game_id)
    events = gamesim.simulate_game(game_id, g["home"], g["away"], seed=gamesim.DEFAULT_SEED, poison=poison)
    last = events[-1]
    print(bold(f"{game_id}: {team(g['away'])} at {team(g['home'])}") +
          dim(f"  {len(events)} plays, pace {pace}{', with one poison play' if poison else ''}"))
    sns = session.client("sns")
    sent, shown = 0, 0
    started = time.monotonic()
    for delay, batch in pace_batches(events, pace):
        if delay:
            time.sleep(delay)
        for i in range(0, len(batch), FAST_BATCH):
            publish(sns, arn, batch[i:i + FAST_BATCH])
        sent += len(batch)
        e = batch[-1]
        if not quiet and (sent - shown >= len(events) / 10 or sent == len(events)):
            shown = sent
            print(f"  Q{e['period']} {e['clock']}  {g['away'][:3].upper()} {e['away_score']:>3} - "
                  f"{e['home_score']:<3} {g['home'][:3].upper()}  {dim(f'sent {sent}/{len(events)}')}")
    print(dim(f"  published {sent} plays in {time.monotonic() - started:.0f} s"))
    final = wait_final(session, game_id, last["seq"])
    if not final:
        print(red("The scoreboard has not reached the final play yet.") +
              " Run python tools/lab05.py check play to see which consumer is behind.")
        return 1
    want = (last["home_score"], last["away_score"])
    got = (int(final["home_score"]), int(final["away_score"]))
    verdict = green("matches the play-by-play") if got == want else red(f"but the plays say {want[1]}-{want[0]}")
    print(f"Final: {team(g['away'])} {got[1]}, {team(g['home'])} {got[0]} · {verdict}")
    if not quiet:
        print(dim("The final-whistle workflow is now waiting for the league office: python tools/lab05.py approve"))
    return 0 if got == want else 1


def cmd_play(args) -> int:
    return play_game(labkit.session_from_args(args), args.game, args.pace, args.poison)


# ---------------------------------------------------------------- approve

def waiting_tokens(session) -> list:
    """``[(execution_arn, game_id, task_token)]`` for executions waiting on the league office."""
    sfn = session.client("stepfunctions")
    arn = outputs(session)["StateMachineArn"]
    found = []
    for page in sfn.get_paginator("list_executions").paginate(stateMachineArn=arn, statusFilter="RUNNING"):
        for ex in page.get("executions", []):
            token, game = token_from_history(sfn, ex["executionArn"])
            if token:
                found.append((ex["executionArn"], game, token))
    return found


def token_from_history(sfn, execution_arn: str) -> tuple:
    """The task token and game id from the latest TaskScheduled event of an events:putEvents task."""
    events = sfn.get_execution_history(executionArn=execution_arn, reverseOrder=True, maxResults=50).get("events", [])
    for ev in events:
        details = ev.get("taskScheduledEventDetails")
        if ev.get("type") == "TaskScheduled" and details and details.get("resourceType") == "events":
            return parse_token(details.get("parameters", "{}"))
    return None, None


def parse_token(parameters: str) -> tuple:
    params = json.loads(parameters)
    detail = (params.get("Entries") or [{}])[0].get("Detail")
    if isinstance(detail, str):
        detail = json.loads(detail)
    detail = detail or {}
    return detail.get("task_token"), detail.get("game_id")


def approve_waiting(session, game_id: Optional[str], approved: bool) -> int:
    sfn = session.client("stepfunctions")
    waiting = [w for w in waiting_tokens(session) if not game_id or w[1] == game_id]
    if not waiting:
        print(yellow("Nothing is waiting") + (f" for {game_id}" if game_id else "") +
              ". A workflow starts a few seconds after a game goes final.")
        return 0
    for execution_arn, game, token in waiting:
        sfn.send_task_success(taskToken=token, output=json.dumps(
            {"approved": approved, "by": "league office", "game_id": game}))
        print(f"  {green('approved') if approved else yellow('sent for review')}  {game}  "
              f"{dim(execution_arn.rsplit(':', 1)[-1])}")
    return 0


def cmd_approve(args) -> int:
    return approve_waiting(labkit.session_from_args(args), args.game, not args.reject)


# ---------------------------------------------------------------- deliveries

def scoreboard_lines(session, game_id: str, minutes: int) -> list:
    logs = session.client("logs")
    start = int((time.time() - minutes * 60) * 1000)
    lines = []
    kwargs = {"logGroupName": log_group(SCOREBOARD_FN), "startTime": start,
              "filterPattern": f'{{ $.game_id = "{game_id}" }}'}
    for page in logs.get_paginator("filter_log_events").paginate(**kwargs):
        for ev in page.get("events", []):
            try:
                lines.append(json.loads(ev["message"]))
            except ValueError:
                continue
    return lines


def summarise(lines: Iterable[dict]) -> dict:
    lines = list(lines)
    out = {"deliveries": len(lines), "plays": len({l.get("seq") for l in lines}),
           "redelivered": sum(1 for l in lines if int(l.get("receive_count", 1)) > 1)}
    for result in ("applied", "stale", "no-game", "failed"):
        out[result] = sum(1 for l in lines if l.get("result") == result)
    out["redelivered_stale"] = sum(1 for l in lines if int(l.get("receive_count", 1)) > 1 and l.get("result") == "stale")
    return out


def cmd_deliveries(args) -> int:
    session = labkit.session_from_args(args)
    s = summarise(scoreboard_lines(session, args.game, args.minutes))
    print(bold(f"Scoreboard consumer, {args.game}, last {args.minutes} min"))
    print(f"  deliveries {s['deliveries']} for {s['plays']} distinct plays")
    print(f"  applied {s['applied']}   stale (skipped by the condition) {s['stale']}   failed {s['failed']}")
    print(f"  delivered more than once {s['redelivered']}, of which skipped as stale {s['redelivered_stale']}")
    return 0


# ---------------------------------------------------------------- checks

def check_deploy(session, board: Checklist) -> None:
    out = outputs(session)
    board.check("Platform parameters plays/topic-arn and plays/table exist",
                labkit.platform_param(session, "plays/topic-arn", default=None) == out.get("TopicArn")
                and labkit.platform_param(session, "plays/table", default=None) == PLAYS_TABLE)
    subs = session.client("sns").list_subscriptions_by_topic(TopicArn=out["TopicArn"]).get("Subscriptions", [])
    by_queue = {s["Endpoint"].rsplit(":", 1)[-1]: s["SubscriptionArn"] for s in subs if s.get("Protocol") == "sqs"}
    board.check("The topic has one SQS subscription per queue", set(QUEUES) <= set(by_queue),
                ", ".join(sorted(by_queue)) or "none")
    sns = session.client("sns")
    for q in QUEUES:
        if q not in by_queue or by_queue[q] in ("PendingConfirmation", "Deleted"):
            continue
        a = sns.get_subscription_attributes(SubscriptionArn=by_queue[q])["Attributes"]
        board.check(f"{q}: raw message delivery", a.get("RawMessageDelivery") == "true")
        if q == NOTIFICATIONS_QUEUE:
            board.check(f"{q}: filter policy on scoring plays", "scoring" in (a.get("FilterPolicy") or ""),
                        a.get("FilterPolicy", "none"))


def probe(session, wanted: Iterable[str], timeout: float = 45) -> dict:
    """Publish one scoring drill play and report which consumers saw it: ``{name: bool}``."""
    stamp = int(time.time() * 1000)
    event = {"game_id": DRILL_GAME, "seq": stamp, "event_id": f"{DRILL_GAME}-{stamp}", "period": 1, "clock": "11:59",
             "timestamp": now_iso(), "team": "falcons", "player": "Arlo Pennington", "player_id": "fal-03",
             "type": "shot", "zone": "restricted_area", "made": True, "points": 2, "shot_value": 2,
             "distance_ft": 2.0, "x": 0.0, "y": 2.0, "home_score": 2, "away_score": 0}
    publish(session.client("sns"), topic_arn(session), [event])
    logs = session.client("logs")
    table = plays_table(session)
    start = stamp - 5000
    seen = {name: False for name in wanted}

    def look():
        for name in seen:
            if seen[name]:
                continue
            if name == "plays":
                seen[name] = "Item" in table.get_item(Key={"game_id": DRILL_GAME, "seq": stamp})
            else:
                fn = SCOREBOARD_FN if name == "scoreboard" else NOTIFICATIONS_FN
                got = logs.filter_log_events(logGroupName=log_group(fn), startTime=start,
                                             filterPattern=f'"{event["event_id"]}"', limit=1)
                seen[name] = bool(got.get("events"))
        return all(seen.values())

    labkit.wait_until(look, timeout=timeout, interval=4, message="a drill play to reach " + ", ".join(seen))
    if seen.get("plays"):
        table.delete_item(Key={"game_id": DRILL_GAME, "seq": stamp})
    return seen


def check_probe(session, board: Checklist, names: tuple) -> None:
    seen = probe(session, names)
    hints = {
        "scoreboard": "Look at the scoreboard queue and its consumer's log group.",
        "plays": "Look at the plays queue, its consumer's logs, and the plays table.",
        "notifications": "Publishing succeeded. Did the queue ever receive it? Compare the topic's "
                         "NumberOfNotificationsFailed with the queue's NumberOfMessagesSent, then read the queue's policy.",
    }
    for name in names:
        board.check(f"A scoring play published to the topic reaches the {name} consumer", seen[name],
                    "seen" if seen[name] else "not seen within 45 s", hint=hints[name])


def check_play(session, board: Checklist) -> None:
    check_probe(session, board, ("scoreboard", "plays"))
    status, body = http_json(labkit.api_url(session) + "/api/plays/g001")
    board.check("GET /api/plays/g001 answers 200 (the panel's probe)", status == 200 and isinstance(body, dict),
                f"HTTP {status}", hint=f"Deploy {STACK}; a 404 means the route is not attached yet.")
    finished = finished_games(session)
    board.check("At least one game was played through the pipeline to a final score", bool(finished),
                ", ".join(finished) or "none yet", hint="python tools/lab05.py play")


def finished_games(session, upto: int = len(gamesim.schedule())) -> list:
    """Games whose plays table holds their final buzzer and whose scoreboard says final."""
    table = plays_table(session)
    done = []
    for g in gamesim.schedule()[:upto]:
        item = game_item(session, g["game_id"]) or {}
        if item.get("status") != "final":
            continue
        last = table.query(KeyConditionExpression="game_id = :g", ExpressionAttributeValues={":g": g["game_id"]},
                           ScanIndexForward=False, Limit=1).get("Items", [])
        if last and last[0].get("type") == "game_end":
            done.append(g["game_id"])
    return done


def check_notifications(session, board: Checklist) -> None:
    check_probe(session, board, ("notifications",))


def dlq_depth(session) -> int:
    a = queue_attrs(session, DLQ, "ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible")
    return int(a.get("ApproximateNumberOfMessages", 0)) + int(a.get("ApproximateNumberOfMessagesNotVisible", 0))


def check_dlq(session, board: Checklist) -> None:
    depth = dlq_depth(session)
    board.check("The dead-letter queue is empty", depth == 0, f"{depth} message(s)",
                hint="Fix the consumer first, then move the messages back to their source queue.")
    board.check("The plays consumer runs in careful mode", function_env(session, PLAYS_FN).get("PLAYS_MODE") == "careful",
                function_env(session, PLAYS_FN).get("PLAYS_MODE", "?"),
                hint=f"(cd infra && npx cdk deploy {STACK} --profile sandbox), without -c fault")
    alarms = session.client("cloudwatch").describe_alarms(AlarmNames=[DLQ_ALARM, DELIVERY_ALARM]).get("MetricAlarms", [])
    for a in alarms:
        board.note(f"alarm {a['AlarmName']}: {a['StateValue']} (alarms follow the metrics by a few minutes)")


def check_visibility(session, board: Checklist) -> None:
    for q in QUEUES:
        vt = int(queue_attrs(session, q, "VisibilityTimeout")["VisibilityTimeout"])
        board.check(f"{q}: visibility timeout is at least 6 x the function timeout ({6 * FUNCTION_TIMEOUT_S} s)",
                    vt >= 6 * FUNCTION_TIMEOUT_S, f"{vt} s")
    work = function_env(session, SCOREBOARD_FN).get("WORK_MS", "0")
    board.check("The scoreboard consumer has no artificial slow step", work in ("0", ""), f"WORK_MS={work}",
                hint="python tools/lab05.py restore visibility")


def check_whistle(session, board: Checklist) -> None:
    rule = session.client("events").describe_rule(Name="courtside-final-whistle")
    board.check("EventBridge rule courtside-final-whistle is enabled", rule.get("State") == "ENABLED", rule.get("State"))
    # A workflow waiting for the league office is the pipeline working, not broken: any
    # later lab that plays a game leaves one. So this is a note, never a failure.
    waiting = waiting_tokens(session)
    board.note("final-whistle workflows waiting for the league office: " +
               (", ".join(w[1] or "?" for w in waiting) + " (answer with python tools/lab05.py approve)"
                if waiting else "none"))
    sfn = session.client("stepfunctions")
    arn = outputs(session)["StateMachineArn"]
    # A workflow that timed out also ends SUCCEEDED (the timeout is caught), so look for one
    # that the league office actually answered: its output carries a "decision".
    answered = None
    for page in sfn.get_paginator("list_executions").paginate(stateMachineArn=arn, statusFilter="SUCCEEDED"):
        for ex in page.get("executions", []):
            output = json.loads(sfn.describe_execution(executionArn=ex["executionArn"]).get("output") or "{}")
            if isinstance(output.get("decision"), dict):
                answered = output["decision"].get("game_id") or ex["name"]
                break
        if answered:
            break
    board.check("At least one final whistle was answered by the league office", bool(answered),
                answered or "none yet", hint="Play a game, then python tools/lab05.py approve within a day.")


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    parts = {
        "deploy": ("Part 1 · the topic, the queues and the subscriptions", [check_deploy]),
        "play": ("Part 2 · plays reach the scoreboard and the play-by-play", [check_play]),
        "notifications": ("Part 3 · scoring plays reach the notifications consumer", [check_notifications]),
        "dlq": ("Part 4 · nothing is stuck in the dead-letter queue", [check_dlq]),
        "visibility": ("Part 5 · visibility timeouts fit the consumers", [check_visibility]),
        "whistle": ("Part 6 · the final whistle", [check_whistle]),
        "all": ("Lab 5 · the play-by-play pipeline is healthy",
                [check_deploy, check_play, check_notifications, check_dlq, check_visibility, check_whistle]),
    }
    title, checks = parts[args.part]
    board = Checklist(title)
    for fn in checks:
        fn(session, board)
    return board.finish()


# ---------------------------------------------------------------- break and restore

def break_visibility(session) -> int:
    url = queue_url(session, SCOREBOARD_QUEUE)
    set_function_env(session, SCOREBOARD_FN, {"WORK_MS": str(BROKEN_WORK_MS)})
    session.client("sqs").set_queue_attributes(QueueUrl=url, Attributes={"VisibilityTimeout": str(BROKEN_VISIBILITY_S)})
    print(red("Broken: ") + "a teammate shipped a slower scoreboard consumer and, chasing faster retries, "
          "tuned its queue. Play a game and look for what changed.")
    return 0


def restore_visibility(session) -> int:
    """Looks before it acts: changes only what differs from the stack's values."""
    vt = int(queue_attrs(session, SCOREBOARD_QUEUE, "VisibilityTimeout")["VisibilityTimeout"])
    if vt != VISIBILITY_S:
        session.client("sqs").set_queue_attributes(QueueUrl=queue_url(session, SCOREBOARD_QUEUE),
                                                   Attributes={"VisibilityTimeout": str(VISIBILITY_S)})
        print(f"  visibility timeout {vt} s -> {VISIBILITY_S} s")
    if function_env(session, SCOREBOARD_FN).get("WORK_MS", "0") != "0":
        set_function_env(session, SCOREBOARD_FN, {"WORK_MS": "0"})
        print("  scoreboard consumer slow step removed (WORK_MS=0)")
    print(green("Restored: ") + f"{SCOREBOARD_QUEUE} and its consumer are back to the stack's settings.")
    return 0


BREAKS = {"visibility": break_visibility}
RESTORES = {"visibility": restore_visibility}


def cmd_break(args) -> int:
    return BREAKS[args.name](labkit.session_from_args(args))


def cmd_restore(args) -> int:
    return RESTORES[args.name](labkit.session_from_args(args))


# ---------------------------------------------------------------- catchup

def redrive_if_needed(session) -> None:
    if dlq_depth(session) == 0:
        print(green("Dead-letter queue is empty."))
        return
    sqs = session.client("sqs")
    dlq_arn = outputs(session)["DlqArn"]
    tasks = sqs.list_message_move_tasks(SourceArn=dlq_arn, MaxResults=1).get("Results", [])
    if tasks and tasks[0].get("Status") == "RUNNING":
        print("A move task is already running.")
        return
    if function_env(session, PLAYS_FN).get("PLAYS_MODE") != "careful":
        labkit.die(f"The plays consumer is still careless; deploy {STACK} without -c fault before redriving.")
    sqs.start_message_move_task(SourceArn=dlq_arn)
    print("Moving the dead-letter queue's messages back to their source queues.")


def cmd_catchup(args) -> int:
    session = labkit.session_from_args(args)
    print(bold("Lab 5 catch-up"))
    restore_visibility(session)
    redrive_if_needed(session)
    done = set(finished_games(session, CATCHUP_GAMES))
    todo = [g["game_id"] for g in gamesim.schedule()[:CATCHUP_GAMES] if g["game_id"] not in done]
    print(f"Games g001-g{CATCHUP_GAMES:03d} finished through the pipeline: {len(done)}; to play: {', '.join(todo) or 'none'}")
    status = 0
    for game_id in todo:
        status |= play_game(session, game_id, "fast", poison=False, quiet=True)
    if todo:
        # Each game_end starts a workflow a few seconds later; wait until every running
        # execution has reached the step that holds a task token, then answer them all.
        time.sleep(10)
        labkit.wait_until(lambda: all_running_waiting(session), timeout=90, interval=5,
                          message="every final-whistle workflow to reach the league office")
    approve_waiting(session, None, True)
    return status


def all_running_waiting(session) -> bool:
    """True when every RUNNING final-whistle execution is waiting on its task token."""
    sfn = session.client("stepfunctions")
    arn = outputs(session)["StateMachineArn"]
    for page in sfn.get_paginator("list_executions").paginate(stateMachineArn=arn, statusFilter="RUNNING"):
        for ex in page.get("executions", []):
            if not token_from_history(sfn, ex["executionArn"])[0]:
                return False
    return True


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab05.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("play", help="publish one simulated game to the topic"))
    p.add_argument("--game", help="g001-g024 (default: the first game still scheduled); a played game is reset first")
    p.add_argument("--pace", choices=["live", "fast"], default="live",
                   help="live: about two minutes; fast: as fast as SNS accepts (default live)")
    p.add_argument("--poison", action="store_true", help="insert one malformed play half-way through")
    p.set_defaults(run=cmd_play)

    p = labkit.add_common_args(sub.add_parser("approve", help="answer the final-whistle workflow (task token)"))
    p.add_argument("--game", help="only this game (default: every waiting one)")
    p.add_argument("--reject", action="store_true", help="send the result for review instead of approving it")
    p.set_defaults(run=cmd_approve)

    p = labkit.add_common_args(sub.add_parser("deliveries", help="count what the scoreboard consumer did per delivery"))
    p.add_argument("--game", required=True)
    p.add_argument("--minutes", type=int, default=20, help="how far back to read the logs (default 20)")
    p.set_defaults(run=cmd_deliveries)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["deploy", "play", "notifications", "dlq", "visibility", "whistle", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("break", help="inject a fault through the API"))
    p.add_argument("name", choices=sorted(BREAKS))
    p.set_defaults(run=cmd_break)

    p = labkit.add_common_args(sub.add_parser("restore", help="undo a fault exactly"))
    p.add_argument("name", choices=sorted(RESTORES))
    p.set_defaults(run=cmd_restore)

    p = labkit.add_common_args(sub.add_parser("catchup", help="worked-answer by-hand steps (idempotent)"))
    p.set_defaults(run=cmd_catchup)
    return parser


if __name__ == "__main__":
    labkit.run_cli(build_parser())
