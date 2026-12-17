"""The probe in Session-Proxy: one small SQL statement per invocation, through RDS Proxy or direct (Lab 7).

``tools/lab07.py load`` invokes this function several times a second during the
failover experiment. Each invocation reuses the connection its execution
environment opened earlier (that is how real Lambda code talks to a database),
runs one statement, and reports which instance answered and how long it took.
A connection that fails is dropped, and the next invocation opens a new one, so
the run shows both the errors and how long it takes to recover.

Event: ``{"target": "proxy" | "cluster" | "reader", "op": "write" | "read" | "storm",
"connections": int, "hold_s": float}``.

* ``write``: insert a heartbeat row and report the instance (needs the writer).
* ``read``: count the games and report the instance (any instance will do).
* ``storm`` (stretch): open up to ``connections`` connections at once, hold them
  ``hold_s`` seconds, and report how many the target accepted.

Returns ``{"ok", "target", "op", "instance", "in_recovery", "ms", "error", "new_connection"}``.

The PostgreSQL driver is pg8000, pure Python, vendored into ``vendor/`` by a lab
step (``pip install --target src/lab07/db_probe/vendor pg8000 "python-dateutil<3"``). Without that step
the function still deploys, and every invocation says what to run.

TLS: the proxy requires TLS, and the database accepts it. This probe encrypts but
does not verify the server certificate (``CERT_NONE``) to stay free of downloaded
certificate bundles; production code would trust the RDS certificate bundle.
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import time
from typing import Any, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))

import boto3  # noqa: E402

HOSTS = {
    "proxy": os.environ.get("PROXY_HOST", ""),
    "cluster": os.environ.get("CLUSTER_HOST", ""),
    "reader": os.environ.get("READER_HOST", ""),
}
SECRET_ARN = os.environ.get("SECRET_ARN", "")
DB_NAME = os.environ.get("DB_NAME", "league")
PORT = 5432
CONNECT_TIMEOUT_S = 5
MAX_STORM = 300

WRITE_SQL = ("INSERT INTO heartbeat (via) VALUES (%s) "
             "RETURNING aurora_db_instance_identifier(), pg_is_in_recovery()")
READ_SQL = "SELECT aurora_db_instance_identifier(), pg_is_in_recovery(), (SELECT count(*) FROM games)"

_secret: Optional[dict] = None
_connections: dict = {}
_tls: Optional[ssl.SSLContext] = None

# Sessions the database itself has for this user right now, counted from inside one of the connections.
SESSIONS_SQL = ("SELECT count(*) FROM pg_stat_activity "
                "WHERE usename = current_user AND backend_type = 'client backend'")


def secret() -> dict:
    """Username and password from the RDS-managed secret, read once per execution environment."""
    global _secret
    if _secret is None:
        raw = boto3.client("secretsmanager").get_secret_value(SecretId=SECRET_ARN)["SecretString"]
        _secret = json.loads(raw)
    return _secret


def tls() -> ssl.SSLContext:
    """One TLS context per execution environment. Building one loads the system certificate store, and a
    storm of 300 connections with a context each needed about 1.8 MB and 50 to 90 ms per connection."""
    global _tls
    if _tls is None:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        _tls = ctx
    return _tls


def connect(target: str):
    try:
        import pg8000.dbapi  # noqa: PLC0415
    except ImportError as err:
        raise RuntimeError("pg8000 is not vendored. Run the vendoring step on the lab page "
                           "(pip install --target src/lab07/db_probe/vendor pg8000 \"python-dateutil<3\"), then deploy Session-Proxy again.") from err
    creds = secret()
    conn = pg8000.dbapi.connect(user=creds["username"], password=creds["password"], host=HOSTS[target], port=PORT,
                                database=DB_NAME, ssl_context=tls(), timeout=CONNECT_TIMEOUT_S)
    conn.autocommit = True
    return conn


def drop(target: str) -> None:
    conn = _connections.pop(target, None)
    if conn is not None:
        try:
            conn.close()
        except Exception:  # noqa: BLE001 - it is already broken
            pass


def one_statement(target: str, op: str) -> dict:
    new = target not in _connections
    started = time.monotonic()
    try:
        if new:
            _connections[target] = connect(target)
        cur = _connections[target].cursor()
        if op == "write":
            cur.execute(WRITE_SQL, (target,))
        else:
            cur.execute(READ_SQL)
        row = cur.fetchone()
        cur.close()
        return {"ok": True, "instance": row[0], "in_recovery": bool(row[1]), "error": None,
                "ms": round((time.monotonic() - started) * 1000, 1), "new_connection": new}
    except Exception as err:  # noqa: BLE001 - every failure is a data point
        drop(target)
        return {"ok": False, "instance": None, "in_recovery": None, "error": f"{type(err).__name__}: {err}"[:300],
                "ms": round((time.monotonic() - started) * 1000, 1), "new_connection": new}


def storm(target: str, wanted: int, hold_s: float) -> dict:
    wanted = max(1, min(int(wanted), MAX_STORM))
    opened, first_error = [], None
    started = time.monotonic()
    for _ in range(wanted):
        try:
            opened.append(connect(target))
        except Exception as err:  # noqa: BLE001
            first_error = f"{type(err).__name__}: {err}"[:300]
            break
    db_sessions = None
    if opened:
        try:
            cur = opened[0].cursor()
            cur.execute(SESSIONS_SQL)
            db_sessions = int(cur.fetchone()[0])
            cur.close()
        except Exception as err:  # noqa: BLE001 - the count is extra information
            first_error = first_error or f"counting sessions: {type(err).__name__}: {err}"[:300]
    time.sleep(max(0.0, min(float(hold_s), 10.0)))
    for conn in opened:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass
    return {"ok": first_error is None, "wanted": wanted, "opened": len(opened), "db_sessions": db_sessions,
            "error": first_error,
            "ms": round((time.monotonic() - started) * 1000, 1)}


def handler(event: dict, context: Any = None) -> dict:
    target = event.get("target", "proxy")
    op = event.get("op", "write")
    if target not in HOSTS:
        return {"ok": False, "error": f"target must be one of {', '.join(HOSTS)}"}
    if op == "storm":
        result = storm(target, event.get("connections", 50), event.get("hold_s", 3))
    elif op in ("write", "read"):
        result = one_statement(target, op)
    else:
        return {"ok": False, "error": "op must be write, read or storm"}
    return {"target": target, "op": op, **result}
