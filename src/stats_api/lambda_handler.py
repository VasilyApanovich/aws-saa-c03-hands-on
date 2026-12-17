"""Run the Courtside stats API on AWS Lambda: ``handler(event, context)``.

Understands three event shapes and answers in the matching format:

* API Gateway HTTP API, payload format 2.0 (``version: "2.0"``, ``rawPath``),
* API Gateway REST API (payload 1.0) and Application Load Balancer targets
  (``httpMethod``, ``path``), including an ALB with multi-value headers on.

All routing lives in ``app.handle``; this file only translates. ``STARTUP_DELAY_S``
is applied once, during the cold start (the init phase), so it shows up as Init
Duration in the function's REPORT log line.
"""

from __future__ import annotations

import base64
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app  # noqa: E402

app.startup_delay()  # COMPUTE defaults to "lambda" inside Lambda (see app.compute_label)


def _body(event: dict) -> bytes:
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        return base64.b64decode(body)
    return body.encode() if isinstance(body, str) else bytes(body)


def _strip_stage(path: str, stage: str) -> str:
    if stage and stage != "$default" and (path == f"/{stage}" or path.startswith(f"/{stage}/")):
        return path[len(stage) + 1:] or "/"
    return path


def handler(event: dict, context=None) -> dict:
    """Translate an API Gateway or ALB event into ``app.handle`` and the answer back."""
    if event.get("version") == "2.0" or "rawPath" in event:
        http = event.get("requestContext", {}).get("http", {})
        method = http.get("method", "GET")
        path = _strip_stage(event.get("rawPath") or http.get("path") or "/", event.get("requestContext", {}).get("stage", ""))
        query = event.get("rawQueryString") or event.get("queryStringParameters") or {}
        status, headers, payload = app.dispatch(method, path, query, _body(event))
        return {"statusCode": status, "headers": headers, "body": payload.decode(), "isBase64Encoded": False}

    method = event.get("httpMethod", "GET")
    path = event.get("path") or "/"
    is_alb = "elb" in event.get("requestContext", {})
    multi = event.get("multiValueQueryStringParameters")
    query = multi if multi else (event.get("queryStringParameters") or {})
    if is_alb:  # an ALB passes query values still percent-encoded
        if multi:
            query = {k: [urllib.parse.unquote_plus(x) for x in v] for k, v in multi.items()}
        else:
            query = {k: urllib.parse.unquote_plus(v) for k, v in query.items()}
    status, headers, payload = app.dispatch(method, path, query, _body(event))
    response = {"statusCode": status, "body": payload.decode(), "isBase64Encoded": False}
    if is_alb:
        response["statusDescription"] = f"{status} {_REASONS.get(status, '')}".strip()
    if "multiValueHeaders" in event and is_alb:
        response["multiValueHeaders"] = {k: [v] for k, v in headers.items()}
    else:
        response["headers"] = headers
    return response


_REASONS = {200: "OK", 400: "Bad Request", 404: "Not Found", 405: "Method Not Allowed", 500: "Internal Server Error",
            501: "Not Implemented", 503: "Service Unavailable"}
