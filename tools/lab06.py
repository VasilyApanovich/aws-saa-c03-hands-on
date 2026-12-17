#!/usr/bin/env python3
"""lab06: the game-film archive (versioning, lifecycle, replication, Object Lock).

    python tools/lab06.py env                          export lines for the page's shell variables
    python tools/lab06.py upload [--games N] [--game ID] [--force]
    python tools/lab06.py versions --game ID           every version and delete marker of one film
    python tools/lab06.py check index|lifecycle|versions|replication|lock|all
    python tools/lab06.py break silent-indexer         remove S3's permission to invoke the indexer
    python tools/lab06.py restore silent-indexer       put it back exactly
    python tools/lab06.py catchup                      worked-answer by-hand steps (idempotent)
    python tools/lab06.py cleanup                      what cdk destroy cannot do (locked contracts)

``upload`` writes small stand-in "films" (160 to 320 KB of filler, never video)
for games from ``gamesim.schedule()`` to ``film/<game_id>.film``, with the teams
and date as user metadata. They are deliberately larger than 128 KB, because S3
Lifecycle does not, by default, transition anything smaller. Without
``--force`` a film that is already there is left alone; with it, a new version
is written.

``cleanup`` is for a full teardown only (``courtside.py teardown`` runs it): it
switches off every legal hold in the contracts bucket and deletes every version
there with the governance bypass, so ``cdk destroy Courtside-Film`` can delete
the bucket. Everything else in Lab 6 empties itself when its stack is destroyed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gamesim  # noqa: E402
import labkit  # noqa: E402
from labkit import Checklist, ClientError, bold, dim, error_code, green, red, yellow  # noqa: E402

FILM_STACK = "Courtside-Film"
REPLICA_STACK = "Courtside-FilmReplica"
FILM_PREFIX = "film/"
INDEXER = "courtside-film-indexer"
REMOVED_TAG = "courtside-lab06-removed-sid"
DEFAULT_SID = "s3-invoke-film"
DEFAULT_GAMES = 6
MIN_FILM_BYTES = 160 * 1024
FILM_SPREAD_BYTES = 160 * 1024
IAM_PROPAGATION_S = 20
REPLICATION_WAIT_S = 120
CHECK_PREFIX = "checks/"


# ---------------------------------------------------------------- names and helpers

def film_key(game_id: str) -> str:
    return f"{FILM_PREFIX}{game_id}.film"


def film_size(game_id: str) -> int:
    """A deterministic size between 160 and 320 KB, different per game."""
    digest = int(hashlib.sha256(game_id.encode()).hexdigest(), 16)
    return MIN_FILM_BYTES + digest % FILM_SPREAD_BYTES


def film_body(game: dict, take: int = 1) -> bytes:
    """Stand-in film bytes: a readable header, then filler. Never real video."""
    header = (f"COURTSIDE STAND-IN FILM\ngame={game['game_id']} date={game['date']} "
              f"home={game['home']} away={game['away']} take={take}\n").encode()
    size = film_size(game["game_id"])
    block = hashlib.sha256(f"{game['game_id']}:{take}".encode()).digest() * 128
    body = header + block * (size // len(block) + 1)
    return body[:size]


def pick_games(count: int, only: Optional[str] = None) -> list:
    games = gamesim.schedule()
    if only:
        chosen = [g for g in games if g["game_id"] == only]
        if not chosen:
            labkit.die(f"No game {only} in the season. Games run g001 to g{len(games):03d}.")
        return chosen
    return games[:max(1, min(count, len(games)))]


def outputs(session) -> dict:
    return labkit.stack_outputs(session, FILM_STACK)


def names(session) -> dict:
    out = outputs(session)
    film, contracts, replica, table = labkit.require_outputs(
        out, "FilmBucket", "ContractsBucket", "ReplicaBucket", "IndexTable", stack_name=FILM_STACK)
    return {"film": film, "contracts": contracts, "replica": replica, "table": table,
            "indexer": out.get("IndexerFunction", INDEXER), "role": out.get("ReplicationRoleName"),
            "batch_role_arn": out.get("BatchReplicationRoleArn")}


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


def key_state(s3, bucket: str, key: str) -> dict:
    """Versions (newest first) and delete markers of exactly ``key``."""
    versions, markers = [], []
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=key):
        versions += [v for v in page.get("Versions", []) if v["Key"] == key]
        markers += [m for m in page.get("DeleteMarkers", []) if m["Key"] == key]
    versions.sort(key=lambda v: v["LastModified"], reverse=True)
    return {"versions": versions, "markers": markers, "hidden": any(m.get("IsLatest") for m in markers)}


def films_in_bucket(s3, bucket: str) -> dict:
    """``{key: state}`` for every key under film/ (versions and markers included)."""
    keys: dict = {}
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket, Prefix=FILM_PREFIX):
        for v in page.get("Versions", []):
            keys.setdefault(v["Key"], {"versions": [], "markers": []})["versions"].append(v)
        for m in page.get("DeleteMarkers", []):
            keys.setdefault(m["Key"], {"versions": [], "markers": []})["markers"].append(m)
    for state in keys.values():
        state["versions"].sort(key=lambda v: v["LastModified"], reverse=True)
        state["hidden"] = any(m.get("IsLatest") for m in state["markers"])
    return keys


def replication_status(s3, bucket: str, key: str, version_id: str) -> Optional[str]:
    return s3.head_object(Bucket=bucket, Key=key, VersionId=version_id).get("ReplicationStatus")


# ---------------------------------------------------------------- env

def cmd_env(args) -> int:
    session = labkit.session_from_args(args)
    n = names(session)
    labkit.print_env({
        "API_URL": labkit.api_url(session),
        "FILM_BUCKET": n["film"],
        "CONTRACTS_BUCKET": n["contracts"],
        "REPLICA_BUCKET": n["replica"],
        "INDEX_TABLE": n["table"],
        "INDEXER_FN": n["indexer"],
        "REPLICATION_ROLE": n["role"],
        "BATCH_ROLE_ARN": n["batch_role_arn"],
        "ACCOUNT_ID": labkit.whoami(session)["Account"],
    })
    return 0


# ---------------------------------------------------------------- upload

def upload_films(s3, bucket: str, games: list, force: bool = False, out=None) -> list:
    """Upload stand-in films; returns ``[(game_id, key, version_id or None when skipped)]``."""
    out = out or sys.stdout
    done = []
    for game in games:
        key = film_key(game["game_id"])
        state = key_state(s3, bucket, key)
        if state["versions"] and not state["hidden"] and not force:
            print(f"  {dim('kept')}      {key}  {dim('already there; --force writes a new version')}", file=out)
            done.append((game["game_id"], key, None))
            continue
        take = len(state["versions"]) + 1
        resp = s3.put_object(Bucket=bucket, Key=key, Body=film_body(game, take),
                             ContentType="application/octet-stream",
                             Metadata={"game_id": game["game_id"], "home": game["home"],
                                       "away": game["away"], "date": game["date"]})
        size = film_size(game["game_id"])
        print(f"  {green('uploaded')}  {key}  {size // 1024} KB  version {resp.get('VersionId')}", file=out)
        done.append((game["game_id"], key, resp.get("VersionId")))
    return done


def cmd_upload(args) -> int:
    session = labkit.session_from_args(args)
    n = names(session)
    s3 = session.client("s3")
    games = pick_games(args.games, args.game)
    print(bold(f"Uploading {len(games)} stand-in film(s) to s3://{n['film']}/{FILM_PREFIX}"))
    upload_films(s3, n["film"], games, force=args.force)
    table = session.resource("dynamodb").Table(n["table"])
    wanted = [g["game_id"] for g in games]

    def indexed():
        return all("Item" in table.get_item(Key={"game_id": gid}) for gid in wanted)

    if labkit.wait_until(indexed, timeout=60, interval=5, message="the indexer to record them"):
        print(green("Indexed.") + " The film panel shows them on its next refresh (or reload the page).")
        return 0
    print(yellow("Not indexed within 60 s.") + " The uploads worked; the indexer did not record them. "
          "Look at its logs: aws logs tail /aws/lambda/" + n["indexer"] + " --since 10m --profile sandbox")
    return 1


# ---------------------------------------------------------------- versions

def cmd_versions(args) -> int:
    session = labkit.session_from_args(args)
    n = names(session)
    key = film_key(args.game)
    state = key_state(session.client("s3"), n["film"], key)
    print(bold(f"s3://{n['film']}/{key}"))
    rows = [("version", v["VersionId"], v["LastModified"], v.get("IsLatest"), f"{v.get('Size', 0)} B") for v in state["versions"]]
    rows += [("marker", m["VersionId"], m["LastModified"], m.get("IsLatest"), "") for m in state["markers"]]
    rows.sort(key=lambda r: r[2], reverse=True)
    if not rows:
        print("  nothing: no version and no delete marker")
    for kind, vid, when, latest, size in rows:
        mark = green("latest") if latest else "      "
        print(f"  {kind:<8} {vid:<34} {when:%Y-%m-%d %H:%M:%S}  {mark}  {size}")
    return 0


# ---------------------------------------------------------------- checks

def check_index(session, board: Checklist, n: dict) -> None:
    status, body = http_json(labkit.api_url(session) + "/api/film")
    films = (body or {}).get("films") if isinstance(body, dict) else None
    board.check("GET /api/film answers with a list of films", status == 200 and isinstance(films, list),
                f"HTTP {status}", hint=f"Deploy {FILM_STACK}; a 404 means the route is not attached yet.")
    board.check("The archive has films in the index", bool(films), f"{len(films or [])} film(s)",
                hint="python tools/lab06.py upload")
    board.check("S3 may invoke the indexer (resource-based policy)", s3_statements(session, n["indexer"]) != [],
                hint="Who is allowed to call the function? aws lambda get-policy shows it.")


def lifecycle_findings(rules: list) -> list:
    """What the worked answer requires, as ``(what, ok, detail)``. Pure: tests call it."""
    def prefix_of(rule):
        f = rule.get("Filter") or {}
        return f.get("Prefix", (f.get("And") or {}).get("Prefix", rule.get("Prefix", "")))

    enabled = [r for r in rules if r.get("Status") == "Enabled"]
    film = [r for r in enabled if (prefix_of(r) or "") in ("film/", "")]
    transitions = {(t.get("StorageClass"), t.get("Days")) for r in film for t in r.get("Transitions", [])}
    nce = [r["NoncurrentVersionExpiration"].get("NoncurrentDays") for r in film if r.get("NoncurrentVersionExpiration")]
    markers = any((r.get("Expiration") or {}).get("ExpiredObjectDeleteMarker") for r in film)
    mpu = [r["AbortIncompleteMultipartUpload"].get("DaysAfterInitiation") for r in enabled if r.get("AbortIncompleteMultipartUpload")]
    return [
        ("Film moves to STANDARD_IA after 30 days", ("STANDARD_IA", 30) in transitions, str(sorted(transitions, key=str))),
        ("Film moves to GLACIER after 180 days", ("GLACIER", 180) in transitions, str(sorted(transitions, key=str))),
        ("Old (noncurrent) versions expire 30 days after they are replaced", 30 in nce, f"NoncurrentDays {nce or 'none'}"),
        ("Delete markers left with no versions behind them are removed", markers, ""),
        ("Stalled multipart uploads are aborted after 7 days", 7 in mpu, f"DaysAfterInitiation {mpu or 'none'}"),
    ]


def check_lifecycle(session, board: Checklist, n: dict) -> None:
    try:
        rules = session.client("s3").get_bucket_lifecycle_configuration(Bucket=n["film"]).get("Rules", [])
    except ClientError as err:
        if error_code(err) != "NoSuchLifecycleConfiguration":
            raise
        rules = []
    board.note(f"{len(rules)} rule(s) on the bucket: {', '.join(r.get('ID', '?') for r in rules) or 'none'}")
    for what, ok, detail in lifecycle_findings(rules):
        board.check(what, ok, detail, hint="Edit infra/policies/lab06/film-lifecycle.json and deploy Courtside-Film.")


def check_versions(session, board: Checklist, n: dict) -> None:
    keys = films_in_bucket(session.client("s3"), n["film"])
    hidden = sorted(k for k, s in keys.items() if s["hidden"])
    board.check("No film is hidden behind a delete marker", not hidden, ", ".join(hidden) or "none",
                hint="Remove the delete marker: delete-object with the marker's --version-id.")
    status, body = http_json(labkit.api_url(session) + "/api/film")
    shown = {f.get("key") for f in (body or {}).get("films", [])} if status == 200 and isinstance(body, dict) else set()
    visible = {k for k, s in keys.items() if s["versions"] and not s["hidden"]}
    board.check("The panel's list matches what S3 holds", status == 200 and visible <= shown,
                f"S3 {len(visible)}, API {len(shown)}",
                hint="The index lags if an event was missed; upload --force that film to re-index it.")


def check_replication(session, board: Checklist, n: dict) -> None:
    s3 = session.client("s3")
    try:
        rules = s3.get_bucket_replication(Bucket=n["film"])["ReplicationConfiguration"]["Rules"]
    except ClientError as err:
        board.fail("The archive has a replication configuration", error_code(err))
        return
    board.check("A replication rule is enabled", any(r.get("Status") == "Enabled" for r in rules),
                ", ".join(f"{r.get('ID')}: {r.get('Status')}" for r in rules))
    keys = films_in_bucket(s3, n["film"])
    newest = sorted(((s["versions"][0], k) for k, s in keys.items() if s["versions"]),
                    key=lambda vk: vk[0]["LastModified"], reverse=True)
    if not newest:
        board.fail("A film to test replication with", "the archive is empty", hint="python tools/lab06.py upload")
        return
    version, key = newest[0]

    def settled():
        st = replication_status(s3, n["film"], key, version["VersionId"])
        return st if st and st != "PENDING" else None

    status = settled() or labkit.wait_until(settled, timeout=REPLICATION_WAIT_S, interval=10,
                                            message=f"replication of {key}")
    board.check(f"The newest film version replicated ({key})", status in ("COMPLETED", "COMPLETE"),
                f"ReplicationStatus {status or 'PENDING'}",
                hint="FAILED is final for that version: fix the cause, then write a new version (upload --force).")
    replica = labkit.sandbox_session(region=labkit.SECOND_REGION, profile=getattr(session, "profile_name", None))
    try:
        head = replica.client("s3").head_object(Bucket=n["replica"], Key=key, VersionId=version["VersionId"])
        board.check("The same version is in the us-east-1 replica", head.get("ReplicationStatus") == "REPLICA",
                    f"ReplicationStatus {head.get('ReplicationStatus')}")
    except ClientError as err:
        board.fail("The same version is in the us-east-1 replica", error_code(err))


def check_lock(session, board: Checklist, n: dict) -> None:
    s3 = session.client("s3")
    config = s3.get_object_lock_configuration(Bucket=n["contracts"])["ObjectLockConfiguration"]
    rule = (config.get("Rule") or {}).get("DefaultRetention") or {}
    board.check("Contracts default to GOVERNANCE retention", rule.get("Mode") == "GOVERNANCE",
                f"{rule.get('Mode')} {rule.get('Days')} day(s)")
    held = legal_holds(s3, n["contracts"])
    board.check("No legal hold is left on", not held, ", ".join(k for k, _ in held) or "none",
                hint="aws s3api put-object-legal-hold … --legal-hold Status=OFF")
    key = f"{CHECK_PREFIX}lock-probe-{int(time.time())}.txt"
    vid = s3.put_object(Bucket=n["contracts"], Key=key, Body=b"lab06 lock probe\n",
                        ChecksumAlgorithm="CRC32")["VersionId"]
    ok, detail = labkit.attempt(lambda: s3.delete_object(Bucket=n["contracts"], Key=key, VersionId=vid))
    board.expect("Deleting a locked version without the bypass is refused", ok, False, detail)
    ok, detail = labkit.attempt(lambda: s3.delete_object(Bucket=n["contracts"], Key=key, VersionId=vid,
                                                         BypassGovernanceRetention=True))
    board.expect("With s3:BypassGovernanceRetention and the header, it is allowed", ok, True, detail)


def cmd_check(args) -> int:
    session = labkit.session_from_args(args)
    n = names(session)
    parts = {
        "index": ("Part 1 · films in the archive and the panel", [check_index]),
        "lifecycle": ("Part 2 · the lifecycle rules are in place", [check_lifecycle]),
        "versions": ("Part 3 · every film is back", [check_versions]),
        "replication": ("Part 4 · replication to us-east-1 works", [check_replication]),
        "lock": ("Part 5 · locked contracts", [check_lock]),
        "all": ("Lab 6 · the film archive is healthy",
                [check_index, check_lifecycle, check_versions, check_replication, check_lock]),
    }
    title, checks = parts[args.part]
    board = Checklist(title)
    for fn in checks:
        fn(session, board, n)
    return board.finish()


# ---------------------------------------------------------------- the silent indexer

def s3_statements(session, function: str) -> list:
    """Statements in the function's resource-based policy that let S3 invoke it."""
    try:
        policy = json.loads(session.client("lambda").get_policy(FunctionName=function)["Policy"])
    except ClientError as err:
        if error_code(err) == "ResourceNotFoundException":  # no policy at all
            return []
        raise
    return [s for s in policy.get("Statement", [])
            if (s.get("Principal") or {}).get("Service") == "s3.amazonaws.com"]


def function_arn(session, function: str) -> str:
    return session.client("lambda").get_function_configuration(FunctionName=function)["FunctionArn"]


def break_silent_indexer(session, n: dict) -> int:
    statements = s3_statements(session, n["indexer"])
    if not statements:
        print(yellow("Already broken:") + " S3 has no permission to invoke the indexer. Nothing changed.")
        return 0
    lam = session.client("lambda")
    for s in statements:
        lam.remove_permission(FunctionName=n["indexer"], StatementId=s["Sid"])
    lam.tag_resource(Resource=function_arn(session, n["indexer"]), Tags={REMOVED_TAG: statements[0]["Sid"]})
    print(red("Broken:") + f" removed {len(statements)} statement(s) that let S3 invoke {n['indexer']}.")
    print("Uploads still succeed. Upload a film and watch the panel.")
    return 0


def restore_silent_indexer(session, n: dict) -> int:
    if s3_statements(session, n["indexer"]):
        print(green("Nothing to restore:") + " S3 may already invoke the indexer.")
        return 0
    lam = session.client("lambda")
    arn = function_arn(session, n["indexer"])
    sid = lam.list_tags(Resource=arn).get("Tags", {}).get(REMOVED_TAG, DEFAULT_SID)
    account = labkit.whoami(session)["Account"]
    lam.add_permission(FunctionName=n["indexer"], StatementId=sid, Action="lambda:InvokeFunction",
                       Principal="s3.amazonaws.com", SourceArn=f"arn:aws:s3:::{n['film']}", SourceAccount=account)
    lam.untag_resource(Resource=arn, TagKeys=[REMOVED_TAG])
    print(green("Restored:") + f" S3 may invoke {n['indexer']} again (statement {sid}). "
          "Events from the gap are gone: upload --force the films you wrote meanwhile.")
    return 0


BREAKS = {"silent-indexer": break_silent_indexer}
RESTORES = {"silent-indexer": restore_silent_indexer}


def cmd_break(args) -> int:
    session = labkit.session_from_args(args)
    return BREAKS[args.name](session, names(session))


def cmd_restore(args) -> int:
    session = labkit.session_from_args(args)
    return RESTORES[args.name](session, names(session))


# ---------------------------------------------------------------- catchup

def newest_statuses(s3, bucket: str) -> dict:
    """``{game_id: ReplicationStatus or None}`` of each visible film's newest version."""
    out = {}
    for key, state in films_in_bucket(s3, bucket).items():
        if state["versions"] and not state["hidden"]:
            gid = key[len(FILM_PREFIX):].rsplit(".", 1)[0]
            out[gid] = replication_status(s3, bucket, key, state["versions"][0]["VersionId"])
    return out


def pending_films(s3, bucket: str) -> list:
    return sorted(g for g, st in newest_statuses(s3, bucket).items() if st == "PENDING")


def failed_films(s3, bucket: str) -> list:
    """Game ids whose newest film version failed to replicate (or never was tried)."""
    return sorted(g for g, st in newest_statuses(s3, bucket).items()
                  if st not in ("COMPLETED", "COMPLETE", "PENDING"))


def cmd_catchup(args) -> int:
    """The worked answers of the by-hand steps, idempotent.

    Later labs rely on this lab for one thing: a film archive with films in it,
    replicating (Lab 9's stretch re-encrypts it). So: S3 may invoke the indexer;
    the default films exist and are not hidden; any whose newest version failed
    to replicate (written while the starter role was deployed) get a new version;
    no legal hold is left on. Lifecycle rules and the replication role's fix come
    from the stack itself (catch-up deploys it with -c solutions=true).
    """
    session = labkit.session_from_args(args)
    n = names(session)
    s3 = session.client("s3")
    print(bold("Lab 6 catch-up"))
    restore_silent_indexer(session, n)
    for gid, key in [(g["game_id"], film_key(g["game_id"])) for g in pick_games(DEFAULT_GAMES)]:
        state = key_state(s3, n["film"], key)
        for marker in [m for m in state["markers"] if m.get("IsLatest")]:
            s3.delete_object(Bucket=n["film"], Key=key, VersionId=marker["VersionId"])
            print(f"  {green('unhidden')}  {key}")
    upload_films(s3, n["film"], pick_games(DEFAULT_GAMES))
    # A version written moments after the replication role was created or fixed can
    # still fail while IAM propagates, and FAILED is final for that version. So wait
    # until nothing is PENDING, then rewrite what failed; twice at most.
    for attempt in range(2):
        labkit.wait_until(lambda: not pending_films(s3, n["film"]), timeout=REPLICATION_WAIT_S, interval=10,
                          message="replication of the newest film versions to settle")
        failed = failed_films(s3, n["film"])
        if not failed:
            break
        print(f"Re-uploading {len(failed)} film(s) whose last version failed to replicate.")
        time.sleep(IAM_PROPAGATION_S)
        upload_films(s3, n["film"], [gamesim.scheduled_game(g) for g in failed], force=True)
    released = release_legal_holds(s3, n["contracts"])
    if released:
        print(f"  {green('released')}  {released} legal hold(s) in the contracts bucket")
    print(green("Done."))
    return 0


# ---------------------------------------------------------------- cleanup

def legal_holds(s3, bucket: str) -> list:
    """``[(key, version_id)]`` of every version with a legal hold ON."""
    held = []
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        for v in page.get("Versions", []):
            try:
                hold = s3.get_object_legal_hold(Bucket=bucket, Key=v["Key"], VersionId=v["VersionId"])
            except ClientError as err:
                if error_code(err) in ("NoSuchObjectLockConfiguration", "InvalidRequest"):
                    continue
                raise
            if (hold.get("LegalHold") or {}).get("Status") == "ON":
                held.append((v["Key"], v["VersionId"]))
    return held


def release_legal_holds(s3, bucket: str) -> int:
    held = legal_holds(s3, bucket)
    for key, vid in held:
        s3.put_object_legal_hold(Bucket=bucket, Key=key, VersionId=vid, LegalHold={"Status": "OFF"},
                                 ChecksumAlgorithm="CRC32")
    return len(held)


def cleanup_contracts(session, bucket: str) -> int:
    """Release legal holds, then delete every version with the governance bypass. Returns versions deleted."""
    s3 = session.client("s3")
    try:
        s3.head_bucket(Bucket=bucket)
    except ClientError as err:
        if error_code(err) in ("404", "NoSuchBucket", "NotFound"):
            print(dim(f"  {bucket} does not exist; nothing to clean."))
            return 0
        raise
    released = release_legal_holds(s3, bucket)
    if released:
        print(f"  released {released} legal hold(s)")
    deleted = labkit.empty_bucket(session, bucket, bypass_governance=True)
    print(f"  deleted {deleted} version(s) and delete marker(s) from {bucket}, bypassing governance retention")
    return deleted


def cmd_cleanup(args) -> int:
    session = labkit.session_from_args(args)
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=FILM_STACK)["Stacks"]
    except ClientError as err:
        if error_code(err) == "ValidationError":
            print(green(f"{FILM_STACK} is not deployed; nothing to clean."))
            return 0
        raise
    out = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}
    bucket = out.get("ContractsBucket")
    if not bucket:
        print(yellow(f"{FILM_STACK} has no ContractsBucket output; nothing to clean."))
        return 0
    print(bold(f"Lab 6 cleanup: emptying the locked contracts bucket so {FILM_STACK} can be destroyed"))
    cleanup_contracts(session, bucket)
    print(green("Done.") + " The archive and the replica empty themselves when their stacks are destroyed.")
    return 0


# ---------------------------------------------------------------- command line

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="lab06.py", description=__doc__.split("\n\n")[0],
                                     epilog="--profile, --region and --no-color go after the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = labkit.add_common_args(sub.add_parser("env", help="print export lines for the page's shell variables"))
    p.set_defaults(run=cmd_env)

    p = labkit.add_common_args(sub.add_parser("upload", help="upload stand-in films for games from gamesim"))
    p.add_argument("--games", type=int, default=DEFAULT_GAMES, help=f"how many games, from g001 (default {DEFAULT_GAMES})")
    p.add_argument("--game", help="just this game id, e.g. g007")
    p.add_argument("--force", action="store_true", help="write a new version even if the film is there")
    p.set_defaults(run=cmd_upload)

    p = labkit.add_common_args(sub.add_parser("versions", help="list every version and delete marker of one film"))
    p.add_argument("--game", required=True, help="game id, e.g. g003")
    p.set_defaults(run=cmd_versions)

    p = labkit.add_common_args(sub.add_parser("check", help="verify a part by trying it"))
    p.add_argument("part", choices=["index", "lifecycle", "versions", "replication", "lock", "all"])
    p.set_defaults(run=cmd_check)

    p = labkit.add_common_args(sub.add_parser("break", help="inject a fault through the API"))
    p.add_argument("name", choices=sorted(BREAKS))
    p.set_defaults(run=cmd_break)

    p = labkit.add_common_args(sub.add_parser("restore", help="undo a fault exactly"))
    p.add_argument("name", choices=sorted(RESTORES))
    p.set_defaults(run=cmd_restore)

    p = labkit.add_common_args(sub.add_parser("catchup", help="worked-answer by-hand steps (idempotent)"))
    p.set_defaults(run=cmd_catchup)

    p = labkit.add_common_args(sub.add_parser("cleanup", help="empty the locked contracts bucket before a teardown"))
    p.set_defaults(run=cmd_cleanup)
    return parser


if __name__ == "__main__":
    labkit.run_cli(build_parser())
