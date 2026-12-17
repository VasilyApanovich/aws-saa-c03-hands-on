"""The Courtside stats API: request routing, with no server attached.

One function, ``handle(method, path, query, body)``, answers every request and
returns ``(status, headers, body_bytes)``. ``server.py`` puts it behind an HTTP
server (EC2, Fargate, your laptop); ``lambda_handler.py`` puts it behind API
Gateway or an Application Load Balancer. Same code, three kinds of compute, so a
lab can compare them fairly.

Standard library only. boto3 is imported lazily, and only when ``SCORES_TABLE``
is set, so the service runs on a bare Python (Amazon Linux 2023 ships 3.9).

Routes and environment variables: see README.md in this directory.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

HERE = Path(__file__).resolve().parent
MAX_WORK_MS = 2000
GAME_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
STARTED = time.time()

Response = Tuple[int, Dict[str, str], bytes]

_season: Optional[dict] = None
_season_lock = threading.Lock()
_identity: Optional[dict] = None
_identity_lock = threading.Lock()
_ddb = None
_ddb_lock = threading.Lock()


# ---------------------------------------------------------------- helpers

def _json(status: int, payload: Any, extra: Optional[Dict[str, str]] = None) -> Response:
    headers = {"Content-Type": "application/json", "Cache-Control": "no-store", "X-Compute": compute_label()}
    if extra:
        headers.update(extra)
    return status, headers, (json.dumps(payload, separators=(",", ":"), default=str) + "\n").encode()


def _error(status: int, message: str, **extra: Any) -> Response:
    body = {"error": message}
    body.update(extra)
    return _json(status, body)


def compute_label() -> str:
    """What kind of compute is answering: env ``COMPUTE``, else ``lambda`` inside Lambda, else ``local``."""
    if os.environ.get("COMPUTE"):
        return os.environ["COMPUTE"]
    return "lambda" if os.environ.get("AWS_LAMBDA_FUNCTION_NAME") else "local"


def season() -> dict:
    """season.json (written by ``python tools/gamesim.py export``), loaded once."""
    global _season
    with _season_lock:
        if _season is None:
            path = Path(os.environ.get("SEASON_FILE") or HERE / "season.json")
            _season = json.loads(path.read_text())
        return _season


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def startup_delay() -> float:
    """Sleep ``STARTUP_DELAY_S`` seconds (capped at 600) before serving, to make warm-up visible. Returns the delay."""
    try:
        delay = min(max(float(os.environ.get("STARTUP_DELAY_S", "0")), 0.0), 600.0)
    except ValueError:
        delay = 0.0
    if delay:
        time.sleep(delay)
    return delay


def burn_cpu(ms: int) -> int:
    """Hash in a loop for ``ms`` milliseconds of wall time, so a load test produces real CPU load."""
    if ms <= 0:
        return 0
    end = time.perf_counter() + ms / 1000.0
    digest = b"courtside"
    rounds = 0
    while time.perf_counter() < end:
        for _ in range(200):
            digest = hashlib.sha256(digest).digest()
        rounds += 1
    return ms


# ---------------------------------------------------------------- where am I

def _imds(path: str, token: str, timeout: float) -> Optional[str]:
    req = urllib.request.Request(f"http://169.254.169.254/latest/{path}", headers={"X-aws-ec2-metadata-token": token})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed link-local address
        return r.read().decode()


def _ec2_identity(timeout: float = 0.3) -> Dict[str, Optional[str]]:
    """Instance ID, AZ and Region from IMDSv2 (token first, then the reads). Empty dict when not on EC2."""
    try:
        token_req = urllib.request.Request(
            "http://169.254.169.254/latest/api/token", method="PUT",
            headers={"X-aws-ec2-metadata-token-ttl-seconds": "300"})
        with urllib.request.urlopen(token_req, timeout=timeout) as r:  # noqa: S310
            token = r.read().decode()
        return {
            "instance_id": _imds("meta-data/instance-id", token, timeout),
            "availability_zone": _imds("meta-data/placement/availability-zone", token, timeout),
            "region": _imds("meta-data/placement/region", token, timeout),
            "instance_type": _imds("meta-data/instance-type", token, timeout),
        }
    except Exception:  # noqa: BLE001 - not on EC2, IMDS off, or hop limit too low
        return {}


def _ecs_identity(timeout: float = 0.5) -> Dict[str, Optional[str]]:
    uri = os.environ.get("ECS_CONTAINER_METADATA_URI_V4")
    if not uri:
        return {}
    try:
        with urllib.request.urlopen(f"{uri}/task", timeout=timeout) as r:  # noqa: S310 - URI set by ECS
            task = json.loads(r.read().decode())
        return {"task_arn": task.get("TaskARN"), "availability_zone": task.get("AvailabilityZone")}
    except Exception:  # noqa: BLE001
        return {}


def identity() -> dict:
    """Facts about the machine answering, looked up once and cached.

    On Lambda: function name and version. On Fargate/ECS: task ARN and AZ from the
    task metadata endpoint. Elsewhere: IMDSv2 with a short timeout (instance ID,
    AZ, Region, type); off EC2 those come back null.
    """
    global _identity
    with _identity_lock:
        if _identity is None:
            info: Dict[str, Any] = {"hostname": socket.gethostname()}
            if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
                info.update(function_name=os.environ["AWS_LAMBDA_FUNCTION_NAME"],
                            function_version=os.environ.get("AWS_LAMBDA_FUNCTION_VERSION"))
            elif os.environ.get("ECS_CONTAINER_METADATA_URI_V4"):
                info.update(_ecs_identity())
            elif os.environ.get("IMDS_DISABLED") != "1":
                info.update(_ec2_identity())
            info.setdefault("instance_id", None)
            info.setdefault("availability_zone", None)
            info["region"] = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION") or info.get("region")
            _identity = info
        return _identity


# ---------------------------------------------------------------- the scores table

def scores_table() -> Optional[str]:
    """The DynamoDB table named by env ``SCORES_TABLE``, or None when scores are not configured."""
    return os.environ.get("SCORES_TABLE") or None


def _dynamodb():
    """A DynamoDB client with short timeouts. boto3 is imported here, not at the top, on purpose."""
    global _ddb
    with _ddb_lock:
        if _ddb is None:
            import boto3  # noqa: PLC0415 - lazy: only needed when SCORES_TABLE is set
            from botocore.config import Config  # noqa: PLC0415

            region = (os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")
                      or identity().get("region") or "us-west-2")
            config = Config(connect_timeout=2, read_timeout=3, retries={"max_attempts": 2, "mode": "standard"})
            _ddb = boto3.client("dynamodb", region_name=region, config=config)
        return _ddb


def _aws_error(err: Exception) -> str:
    response = getattr(err, "response", None)
    if isinstance(response, dict):
        return str(response.get("Error", {}).get("Code", type(err).__name__))
    return type(err).__name__


DRILL_PREFIX = "drill-"
"""The only game ids ``PUT /scores/<game_id>`` accepts. Real games (g001...) are read-only here."""


def _number(text: str) -> Union[int, float]:
    value = Decimal(text)
    return int(value) if value == value.to_integral_value() else float(value)


def _value(av: Dict[str, Any]) -> Any:
    (kind, raw), = av.items()
    if kind == "S":
        return raw
    if kind == "N":
        return _number(raw)
    if kind == "BOOL":
        return bool(raw)
    if kind == "NULL":
        return None
    if kind == "M":
        return {k: _value(v) for k, v in raw.items()}
    if kind == "L":
        return [_value(v) for v in raw]
    if kind == "SS":
        return sorted(raw)
    if kind == "NS":
        return sorted(_number(x) for x in raw)
    if kind in ("B", "BS"):
        return "<binary>"
    return raw


def from_dynamodb(item: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """A DynamoDB item in attribute-value form as plain JSON types: numbers as int (or float when not whole)."""
    return {k: _value(v) for k, v in item.items()}


# ---------------------------------------------------------------- routes

def route_index() -> Response:
    return _json(200, {"service": "courtside-stats-api", "compute": compute_label(), "routes": [
        "GET /health", "GET /whoami", "GET /stats", "GET /stats/<team>?work_ms=N",
        "GET /scores/<game_id>", "PUT /scores/<game_id>"]})


def route_health() -> Response:
    body: Dict[str, Any] = {"status": "ok", "compute": compute_label(), "uptime_s": round(time.time() - STARTED, 1)}
    table = scores_table()
    if os.environ.get("HEALTH_DEEP") == "1" and table:
        body["table"] = table
        try:
            _dynamodb().get_item(TableName=table, Key={"game_id": {"S": "__health__"}})
            body["table_status"] = "reachable"
        except Exception as err:  # noqa: BLE001 - any failure makes this target unhealthy
            body.update(status="unhealthy", table_status="unreachable", error=_aws_error(err))
            return _json(503, body)
    return _json(200, body)


def route_whoami() -> Response:
    body = {"compute": compute_label(), "pid": os.getpid(), "uptime_s": round(time.time() - STARTED, 1)}
    body.update(identity())
    return _json(200, body)


def route_stats(team: Optional[str], query: Dict[str, str]) -> Response:
    data = season()
    raw = query.get("work_ms", os.environ.get("WORK_MS", "0"))
    try:
        work_ms = int(raw)
    except ValueError:
        return _error(400, f"work_ms must be a whole number of milliseconds, not {raw!r}")
    work_ms = min(max(work_ms, 0), MAX_WORK_MS)
    started = time.perf_counter()
    burn_cpu(work_ms)
    if team is None:
        body: Dict[str, Any] = {"season": data["season"], "standings": data["standings"]}
    else:
        team = team.lower()
        if team not in data["teams"]:
            return _error(404, f"no team {team!r}", teams=sorted(data["teams"]))
        info = data["teams"][team]
        body = {
            "team": team, "name": info["name"], "arena": info["arena"], "season": data["season"],
            "stats": data["team_stats"][team],
            "games": [g for g in data["games"] if team in (g["home"], g["away"])],
            "roster": info["roster"],
        }
    body["work_ms"] = work_ms
    body["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
    body["served_by"] = identity().get("instance_id") or identity().get("hostname")
    return _json(200, body)


def route_scores(method: str, game_id: str, body: bytes) -> Response:
    table = scores_table()
    if not table:
        return _error(501, "Scores are not configured here: set SCORES_TABLE to the name of a DynamoDB table "
                           "whose partition key is game_id (string).")
    if not GAME_ID.match(game_id):
        return _error(400, "game_id must be 1-64 letters, digits, '-' or '_'")
    if method == "PUT" and not game_id.startswith(DRILL_PREFIX):
        return _error(403, f"This service only writes ids that start with {DRILL_PREFIX!r}. Real games are written "
                           "by the platform's own API (PUT /api/scores/<game_id>, IAM-authorized), so nothing "
                           "in front of this service can alter them.")
    ddb = _dynamodb()
    try:
        if method == "GET":
            item = ddb.get_item(TableName=table, Key={"game_id": {"S": game_id}}, ConsistentRead=True).get("Item")
            if not item:
                return _error(404, f"no score recorded for {game_id}")
            # Either a real game (written by the platform's API) or a drill item: return it as stored.
            return _json(200, from_dynamodb(item))
        try:
            payload = json.loads(body.decode() or "{}")
        except (UnicodeDecodeError, ValueError):
            return _error(400, 'body must be JSON, for example {"score": 42}')
        score = payload.get("score") if isinstance(payload, dict) else None
        if not isinstance(score, int) or isinstance(score, bool):
            return _error(400, 'body must be JSON with a whole-number "score", for example {"score": 42}')
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        writer = identity().get("instance_id") or identity().get("hostname")
        ddb.put_item(TableName=table, Item={
            "game_id": {"S": game_id}, "score": {"N": str(score)},
            "updated_at": {"S": now}, "written_by": {"S": str(writer)},
        })
        return _json(200, {"game_id": game_id, "score": score, "updated_at": now, "written_by": writer})
    except Exception as err:  # noqa: BLE001 - report the table problem as a 503, never crash the server
        return _error(503, f"the scores table did not answer: {_aws_error(err)}", table=table)


def _normalise_query(query: Union[None, str, Dict[str, Any]]) -> Dict[str, str]:
    if not query:
        return {}
    if isinstance(query, str):
        return {k: v[-1] for k, v in urllib.parse.parse_qs(query.lstrip("?"), keep_blank_values=True).items()}
    out = {}
    for k, v in query.items():
        out[str(k)] = str(v[-1] if isinstance(v, (list, tuple)) and v else v)
    return out


def handle(method: str, path: str, query: Union[None, str, Dict[str, Any]] = None,
           body: Union[None, bytes, str] = None) -> Response:
    """Answer one request. Returns ``(status, headers, body_bytes)``; never raises.

    ``query`` may be a raw query string (``"work_ms=50"``) or a dict; ``body`` bytes or str.
    """
    method = (method or "GET").upper()
    path = urllib.parse.unquote(path or "/")
    if "?" in path and not query:
        path, query = path.split("?", 1)
    path = "/" + path.strip("/")
    if isinstance(body, str):
        body = body.encode()
    body = body or b""
    q = _normalise_query(query)
    parts = [p for p in path.split("/") if p]
    try:
        if method == "HEAD":
            status, headers, _ = handle("GET", path, q, None)
            return status, headers, b""
        if parts == []:
            return route_index() if method == "GET" else _error(405, "use GET", allow="GET")
        if parts == ["health"]:
            return route_health() if method == "GET" else _error(405, "use GET", allow="GET")
        if parts == ["whoami"]:
            return route_whoami() if method == "GET" else _error(405, "use GET", allow="GET")
        if parts[0] == "stats" and len(parts) <= 2:
            if method != "GET":
                return _error(405, "use GET", allow="GET")
            return route_stats(parts[1] if len(parts) == 2 else None, q)
        if parts[0] == "scores" and len(parts) == 2:
            if method not in ("GET", "PUT"):
                return _error(405, "use GET or PUT", allow="GET, PUT")
            return route_scores(method, parts[1], body)
        return _error(404, f"no route for {method} {path}")
    except Exception as err:  # noqa: BLE001 - last resort: a 500 with the reason, logged by the caller
        return _error(500, f"internal error: {type(err).__name__}: {err}")


def path_prefix() -> str:
    """Env ``PATH_PREFIX`` (for example ``/api``), normalised to ``/x`` form, or ``""`` when unset."""
    prefix = os.environ.get("PATH_PREFIX", "").strip()
    return "/" + prefix.strip("/") if prefix.strip("/") else ""


def dispatch(method: str, path: str, query: Union[None, str, Dict[str, Any]] = None,
             body: Union[None, bytes, str] = None) -> Response:
    """What the adapters call: apply ``PATH_PREFIX``, then ``handle``.

    With ``PATH_PREFIX=/api``, ``/api/stats/tide`` is routed as ``/stats/tide`` and a
    path outside ``/api`` gets 404. Without it, paths are routed as they come.
    """
    prefix = path_prefix()
    if prefix:
        raw = path or "/"
        if raw != prefix and not raw.startswith(prefix + "/") and not raw.startswith(prefix + "?"):
            return _error(404, f"no route for {(method or 'GET').upper()} {raw} (every route starts with {prefix})")
        path = raw[len(prefix):] or "/"
    return handle(method, path, query, body)
