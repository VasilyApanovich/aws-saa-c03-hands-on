"""labkit: the shared toolbox every ``tools/labNN.py`` is built on.

Import it from a lab tool (the ``tools/`` directory is on ``sys.path`` when you
run ``python tools/labNN.py``, and ``pytest.ini`` adds it for tests)::

    import labkit
    from labkit import Checklist, sandbox_session, stack_outputs

What is here, in the order a lab tool usually needs it:

========================  ==============================================================
Constants                 ``REPO``, ``CONFIG_PATH``, ``SANDBOX_PROFILE``, ``MGMT_PROFILE``,
                          ``HOME_REGION``, ``SECOND_REGION``, ``REGIONS``, ``PROJECT_TAG``
Config                    ``load_config()``, ``save_config()``, ``solutions_for()``,
                          ``set_solutions_for()``
Sessions                  ``sandbox_session()``, ``management_session()``, ``whoami()``,
                          ``profile_session()``
Errors                    ``die()``, ``attempt()``, ``error_code()``, ``is_denied()``,
                          ``is_sign_in_error()``, ``DENIED_CODES``
Stacks and env            ``stack_outputs()``, ``require_outputs()``, ``print_env()``
Platform wiring           ``platform_param()``, ``platform_params()``, ``api_url()``, ``site_url()``,
                          ``PARAM_PREFIX``, ``PLATFORM_STACK_PREFIX``, ``SESSION_STACK_PREFIX``
Signed calls              ``signed_request()`` and its ``SignedResponse`` (SigV4 for IAM-authorized routes)
Reporting                 ``Checklist``, ``green()``, ``red()``, ``yellow()``, ``dim()``,
                          ``bold()``
Load                      ``run_load()`` and its ``LoadResult``
On instances              ``run_command()`` and its ``CommandResult``, ``ssm_online()``
Waiting and cleaning      ``wait_until()``, ``empty_bucket()``
Command line              ``add_common_args()``, ``session_from_args()``, ``run_cli()``
========================  ==============================================================

Rules this module enforces so a lab tool does not have to:

* Every session is checked against ``infra/lab.config.json`` before it is used.
  A lab tool can never act on the management account by accident, because
  ``sandbox_session()`` refuses any profile that is not signed in to the sandbox.
* An expired sign-in (an ``aws login`` session, or an older IAM Identity Center one)
  ends the tool with one plain line, "Run: aws login --profile …", instead of a traceback.
* Loops are bounded: ``run_load`` caps duration and rate, ``wait_until`` and
  ``run_command`` take timeouts.
"""

from __future__ import annotations

import argparse
import json
import math
import queue
import re
import shlex
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, NoReturn, Optional, Sequence

try:  # boto3 is in tools/requirements.txt, but --help must work without it.
    import boto3
    from botocore.exceptions import (
        ClientError,
        EndpointConnectionError,
        LoginError,
        NoCredentialsError,
        ProfileNotFound,
        SSOError,
        TokenRetrievalError,
        UnauthorizedSSOTokenError,
    )
except ImportError:  # pragma: no cover - exercised only on a broken install
    boto3 = None

    class ClientError(Exception):  # type: ignore[no-redef]
        response: dict = {"Error": {}}

    class EndpointConnectionError(Exception):  # type: ignore[no-redef]
        pass

    NoCredentialsError = ProfileNotFound = SSOError = TokenRetrievalError = UnauthorizedSSOTokenError = EndpointConnectionError  # type: ignore
    LoginError = EndpointConnectionError  # type: ignore

# ---------------------------------------------------------------- constants

REPO = Path(__file__).resolve().parent.parent
"""The repository root. Every path a tool prints is relative to it."""

CONFIG_PATH = REPO / "infra" / "lab.config.json"
"""Written by ``python tools/courtside.py init``; read by ``load_config()`` and by CDK."""

SANDBOX_PROFILE = "sandbox"
"""AWS CLI profile for the courtside-sandbox member account. All lab resources live there."""

MGMT_PROFILE = "default"
"""AWS CLI profile for the management account. Only Organizations, account access (Account Access Manager), SCP and billing steps use it."""

HOME_REGION = "us-west-2"
"""Where every lab runs unless it says otherwise."""

SECOND_REGION = "us-east-1"
"""The only other Region the Lab 1 guardrail allows (replicas, CloudFront's WAF and certificates)."""

REGIONS = (HOME_REGION, SECOND_REGION)
"""Both allowed Regions, home first."""

PROJECT_TAG = ("project", "courtside")
"""The tag ``LabStack`` puts on everything. Each stack also adds ``lab=labNN``."""

DENIED_CODES = frozenset({
    "AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "AuthorizationError",
    "AuthorizationErrorException", "UnauthorizedAccess", "Forbidden", "403", "KMS.AccessDeniedException",
})
"""Error codes AWS uses to say "you may not". ``attempt()`` turns these into ``(False, code)``."""

EXPIRED_CODES = frozenset({"ExpiredToken", "ExpiredTokenException", "UnauthorizedSSOToken", "InvalidClientTokenId", "RequestExpired"})
"""Error codes that mean the credentials themselves are no longer good."""

SIGN_IN_EXPIRED = (NoCredentialsError, TokenRetrievalError, SSOError, UnauthorizedSSOTokenError, LoginError)
"""botocore exceptions raised before a request is even sent when the sign-in (aws login or SSO) is gone."""

SIGN_IN_MESSAGE = ("Your sign-in has expired (or never happened). "
                   "Run: aws login --profile sandbox (and aws login --profile default for a management-account step)")


# ---------------------------------------------------------------- output helpers

class Ink:
    """Colour switch. Colour is on only when stdout is a terminal; ``--no-color`` turns it off."""

    on = sys.stdout.isatty()

    @classmethod
    def paint(cls, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if cls.on else text


def green(text: str) -> str:
    """Bold green: a pass."""
    return Ink.paint("32;1", text)


def red(text: str) -> str:
    """Bold red: a failure."""
    return Ink.paint("31;1", text)


def yellow(text: str) -> str:
    """Bold yellow: a warning, or something worth a second look."""
    return Ink.paint("33;1", text)


def dim(text: str) -> str:
    """Faint: hints and detail."""
    return Ink.paint("2", text)


def bold(text: str) -> str:
    """Bold: titles."""
    return Ink.paint("1", text)


def die(message: str, code: int = 2) -> NoReturn:
    """Print ``Stopped: <message>`` and exit with ``code`` (2 by default, so it differs from a failed check's 1)."""
    print(red("Stopped: ") + message, flush=True)
    sys.exit(code)


# ---------------------------------------------------------------- errors

def error_code(err: BaseException) -> str:
    """The AWS error code of a ``ClientError`` (for example ``"AccessDenied"``), or the exception's class name."""
    response = getattr(err, "response", None)
    if isinstance(response, dict):
        return str(response.get("Error", {}).get("Code", "")) or type(err).__name__
    return type(err).__name__


def is_denied(err: BaseException) -> bool:
    """True when AWS refused the request on permissions (IAM, a resource policy, an SCP, a key policy)."""
    return isinstance(err, ClientError) and error_code(err) in DENIED_CODES


def is_sign_in_error(err: BaseException) -> bool:
    """True when the error means "sign in again" rather than "you may not"."""
    return isinstance(err, SIGN_IN_EXPIRED) or (isinstance(err, ClientError) and error_code(err) in EXPIRED_CODES)


def attempt(action: Callable[[], Any]) -> tuple[bool, Any]:
    """Run something AWS may refuse, and say whether it was allowed.

    Returns ``(True, <what action returned>)`` or, when AWS answered with an
    access-denied code, ``(False, <the error code>)``. Any other error is raised,
    because "the bucket does not exist" is not the same answer as "you may not".

        ok, detail = attempt(lambda: s3.get_object(Bucket=b, Key=k))
        board.expect("Comets scout reads the Falcons playbook", ok, False, detail)
    """
    try:
        return True, action()
    except ClientError as err:
        if is_denied(err):
            return False, error_code(err)
        raise


# ---------------------------------------------------------------- config

def load_config(required: bool = True, path: Optional[Path] = None) -> dict:
    """Read ``infra/lab.config.json``.

    Keys: ``managementAccountId``, ``sandboxAccountId``, ``region``,
    ``auditorExternalId``, ``managementProfile`` and ``sandboxProfile`` (the
    profile names given to ``init``), and ``solutionsFor``: the labs (``"lab05"``)
    whose stacks always synthesize with their worked answers (always present in
    what this returns; ``[]`` when absent from the file). When the file is missing,
    stops with "Run: python tools/courtside.py init", or returns ``{}`` if
    ``required`` is False.
    """
    path = path or CONFIG_PATH
    if not path.exists():
        if not required:
            return {}
        die("infra/lab.config.json is missing, so I cannot tell which account is the sandbox. "
            "Run: python tools/courtside.py init")
    try:
        config = json.loads(path.read_text())
    except json.JSONDecodeError as err:
        die(f"infra/lab.config.json is not valid JSON ({err}). Delete it and run: python tools/courtside.py init")
    config.setdefault("solutionsFor", [])
    return config


def save_config(config: Mapping[str, Any], path: Optional[Path] = None) -> Path:
    """Write the config file (two-space JSON, trailing newline). Returns the path written.

    ``solutionsFor`` is never dropped: when ``config`` lacks it, the list already in
    the file is kept.
    """
    path = path or CONFIG_PATH
    data = dict(config)
    if "solutionsFor" not in data and path.exists():
        try:
            previous = json.loads(path.read_text())
        except json.JSONDecodeError:
            previous = {}
        if "solutionsFor" in previous:
            data["solutionsFor"] = previous["solutionsFor"]
    path.write_text(json.dumps(data, indent=2) + "\n")
    return path


def _lab_key(lab: Any) -> str:
    text = str(lab).lower()
    text = text[3:] if text.startswith("lab") else text
    if not text.isdigit():
        raise ValueError(f"{lab!r} is not a lab number")
    return f"lab{int(text):02d}"


def solutions_for(config: Optional[Mapping[str, Any]] = None) -> list:
    """The labs running on their worked answers (``["lab05", "lab08"]``), in lab order.

    Reads the config file when ``config`` is not given; ``[]`` when there is no file.
    """
    cfg = load_config(required=False) if config is None else config
    return sorted({_lab_key(x) for x in cfg.get("solutionsFor", [])})


def set_solutions_for(lab: Any, on: bool, path: Optional[Path] = None) -> list:
    """Add (``on=True``) or remove a lab from ``solutionsFor`` in the config file; returns the new list.

    ``lab`` may be ``5``, ``"05"`` or ``"lab05"``. It only records the choice: the
    lab's stacks pick it up on their next ``cdk deploy``.
    """
    path = path or CONFIG_PATH
    config = load_config(path=path)
    labs = set(solutions_for(config))
    (labs.add if on else labs.discard)(_lab_key(lab))
    config["solutionsFor"] = sorted(labs)
    save_config(config, path)
    return config["solutionsFor"]


# ---------------------------------------------------------------- sessions

def profile_session(profile: str, region: Optional[str] = None):
    """A plain ``boto3.Session`` for a CLI profile, with a readable stop when the profile does not exist.

    No account check: use ``sandbox_session()`` or ``management_session()`` in lab tools.
    """
    if boto3 is None:
        die("boto3 is not installed in this Python. Activate the venv: source .venv/bin/activate")
    try:
        return boto3.Session(profile_name=profile, region_name=region)
    except ProfileNotFound:
        die(f'There is no AWS CLI profile named "{profile}" in ~/.aws/config. '
            "Lab 0, Part 1 shows how to add it; python tools/courtside.py doctor checks it.")


def whoami(session) -> dict:
    """``sts:GetCallerIdentity`` for a session (keys ``Account``, ``Arn``, ``UserId``).

    Stops with "Run: aws login --profile …" when the sign-in has expired.
    """
    try:
        return session.client("sts").get_caller_identity()
    except Exception as err:  # noqa: BLE001 - classify, then re-raise
        if is_sign_in_error(err):
            die(SIGN_IN_MESSAGE)
        raise


def _verified(session, expected_account: str, profile: str, role: str):
    account = whoami(session)["Account"]
    if account != expected_account:
        die(f'Profile "{profile}" is signed in to account {account}, but infra/lab.config.json says the {role} '
            f"account is {expected_account}. I will not run there. Check the profile in ~/.aws/config, "
            "or run python tools/courtside.py init again if the config is wrong.")
    return session


def sandbox_session(region: Optional[str] = None, profile: Optional[str] = None, config: Optional[dict] = None):
    """A boto3 session for the sandbox account, verified before you get it.

    ``region`` defaults to the config's Region (``us-west-2``); pass ``SECOND_REGION``
    for a ``us-east-1`` stack. ``profile`` defaults to the profile ``init`` recorded
    (normally ``sandbox``). Stops with a plain message when the sign-in has expired,
    when ``init`` has not run, or when the profile is signed in to any account other
    than the recorded sandbox account, so a lab tool cannot touch the management
    account by mistake.
    """
    cfg = config if config is not None else load_config()
    profile = profile or cfg.get("sandboxProfile") or SANDBOX_PROFILE
    session = profile_session(profile, region or cfg.get("region") or HOME_REGION)
    return _verified(session, cfg["sandboxAccountId"], profile, "sandbox")


def management_session(region: Optional[str] = None, profile: Optional[str] = None, config: Optional[dict] = None):
    """A boto3 session for the management account, verified the same way as ``sandbox_session()``.

    Use it only for Organizations, account access, SCP and billing steps, and for
    the cross-account caller in Lab 1 and Lab 9.
    """
    cfg = config if config is not None else load_config()
    profile = profile or cfg.get("managementProfile") or MGMT_PROFILE
    session = profile_session(profile, region or cfg.get("region") or HOME_REGION)
    return _verified(session, cfg["managementAccountId"], profile, "management")


# ---------------------------------------------------------------- stacks and env

def stack_outputs(session, stack_name: str) -> dict:
    """The outputs of a deployed CloudFormation stack as ``{OutputKey: OutputValue}``.

    Uses the session's Region, so pass a ``us-east-1`` session for a ``us-east-1``
    stack. Stops with the ``cdk deploy`` command to run when the stack is not
    deployed, and with a pointer to the CloudFormation console when it exists but
    is not in a usable state (rolled back, mid-delete).
    """
    region = getattr(session, "region_name", None) or HOME_REGION
    deploy = f"(cd infra && npx cdk deploy {stack_name} --profile sandbox)"
    try:
        stacks = session.client("cloudformation").describe_stacks(StackName=stack_name)["Stacks"]
    except ClientError as err:
        if error_code(err) == "ValidationError":  # CloudFormation's way of saying "no such stack"
            die(f"Stack {stack_name} is not deployed in {region}. Deploy it first: {deploy}")
        raise
    stack = stacks[0]
    status = stack["StackStatus"]
    if status.endswith("_IN_PROGRESS") and not status.startswith("UPDATE"):
        die(f"Stack {stack_name} is {status}. Wait for CloudFormation to finish, then run this again.")
    if status in ("ROLLBACK_COMPLETE", "ROLLBACK_FAILED", "CREATE_FAILED", "DELETE_FAILED"):
        die(f"Stack {stack_name} is {status}: it never finished deploying. Read the stack's Events tab in the "
            f"CloudFormation console ({region}) for the first failure, then deploy again: {deploy}")
    return {o["OutputKey"]: o["OutputValue"] for o in stack.get("Outputs", [])}


def require_outputs(outputs: Mapping[str, str], *keys: str, stack_name: str = "the stack") -> list:
    """Return the values for ``keys`` in order, or stop naming the missing ones (usually: the stack is older than the code)."""
    missing = [k for k in keys if k not in outputs]
    if missing:
        die(f"{stack_name} has no output {', '.join(missing)}. Deploy the current version of the stack and try again.")
    return [outputs[k] for k in keys]


_ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def print_env(mapping: Mapping[str, Any], file=None) -> None:
    """Print ``export NAME=value`` lines, quoted so ``eval "$(python tools/labNN.py env)"`` is safe.

    Values are shell-quoted, so spaces, ``$`` and quotes arrive intact. ``None``
    values are skipped. A name that is not a valid shell variable raises ``ValueError``.
    Nothing else is printed to stdout, because everything on stdout gets evaluated.
    """
    out = file or sys.stdout
    for name, value in mapping.items():
        if not _ENV_NAME.match(name):
            raise ValueError(f"{name!r} is not a valid shell variable name")
        if value is None:
            continue
        print(f"export {name}={shlex.quote(str(value))}", file=out)


# ---------------------------------------------------------------- platform wiring

PARAM_PREFIX = "/courtside/"
"""Every cross-stack value lives in Parameter Store under this path (``/courtside/api/url`` and so on)."""

PLATFORM_STACK_PREFIX = "Courtside-"
"""Platform stacks: deployed once, left running, cost nothing or cents while idle."""

SESSION_STACK_PREFIX = "Session-"
"""Session stacks: bill by the hour; deployed for a sitting and switched off at its end."""

PARAM_PUBLISHERS = {
    "api/": "Courtside-Scores (Lab 0)", "scores/": "Courtside-Scores (Lab 0)", "site/": "Courtside-SiteV0 (Lab 0)",
    "network/": "Courtside-Network (Lab 2)", "image/": "Courtside-Image (Lab 4)",
    "plays/": "Courtside-PlayByPlay (Lab 5)", "film/": "Courtside-Film (Lab 6)", "league/": "Courtside-League (Lab 7)",
    "edge/": "Courtside-Edge (Lab 8)", "lake/": "Courtside-Lake (Lab 11)",
}
"""Which stack publishes each cross-lab parameter family (docs/lab-contract.md, section 5)."""

_MISSING = object()


def _publisher(key: str) -> str:
    for prefix, stack in PARAM_PUBLISHERS.items():
        if key.startswith(prefix):
            return stack
    m = re.match(r"^lab(\d\d)/", key)
    return f"Lab {int(m.group(1))}'s platform stacks" if m else ""


def platform_param(session, key: str, default: Any = _MISSING) -> Any:
    """Read the platform parameter ``/courtside/<key>`` (for example ``"scores/table"``).

    Returns ``default`` when the parameter does not exist and a default was given.
    Without a default, a missing parameter stops the tool with a plain message
    naming the stack that publishes it and the catch-up command, because it means
    an earlier lab's platform stack is not deployed.
    """
    key = key.strip("/")
    name = PARAM_PREFIX + key
    try:
        return session.client("ssm").get_parameter(Name=name)["Parameter"]["Value"]
    except ClientError as err:
        if error_code(err) != "ParameterNotFound":
            raise
    if default is not _MISSING:
        return default
    publisher = _publisher(key)
    who = f"It is published by {publisher}, which is not deployed." if publisher else "No deployed stack publishes it."
    die(f"Parameter {name} does not exist. {who} "
        "Check with: python tools/courtside.py ready <this lab's number>")


def platform_params(session, prefix: str = "") -> dict:
    """Every parameter under ``/courtside/<prefix>`` as ``{key: value}``, keys without the ``/courtside/`` part.

    ``platform_params(s, "network")`` gives ``{"network/vpc-id": ..., "network/public-subnet-a": ...}``.
    Empty dict when nothing is published there yet.
    """
    path = (PARAM_PREFIX + prefix.strip("/")).rstrip("/")
    out = {}
    for page in session.client("ssm").get_paginator("get_parameters_by_path").paginate(Path=path, Recursive=True):
        for p in page.get("Parameters", []):
            out[p["Name"][len(PARAM_PREFIX):]] = p["Value"]
    return out


def api_url(session) -> str:
    """The shared HTTP API's base URL (``/courtside/api/url``), no trailing slash. Routes start with ``/api/``."""
    return platform_param(session, "api/url").rstrip("/")


def site_url(session) -> str:
    """The product's address: ``https://<edge/domain>`` once Lab 8's CloudFront exists, else Lab 0's ``site/v0-url``."""
    domain = platform_param(session, "edge/domain", default=None)
    if domain:
        return f"https://{domain}"
    return platform_param(session, "site/v0-url")


@dataclass
class SignedResponse:
    """What ``signed_request`` got back. ``json()`` parses the body (None when it is empty)."""

    status: int
    headers: dict
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body) if self.body else None


def _region_from_url(url: str) -> Optional[str]:
    m = re.search(r"\.execute-api\.([a-z0-9-]+)\.amazonaws\.com", url)
    return m.group(1) if m else None


def signed_request(session, method: str, url: str, body: Any = None, headers: Optional[Mapping[str, str]] = None,
                   timeout: float = 10.0, service: str = "execute-api", region: Optional[str] = None) -> SignedResponse:
    """Send an HTTPS request signed with Signature Version 4, as the session's identity.

    This is how a lab tool calls a route that has IAM authorization (for example
    ``PUT /api/scores/{game_id}``): API Gateway checks the signature, then asks IAM
    whether this identity may ``execute-api:Invoke`` that route. ``body`` may be
    bytes, a str, or anything JSON-serialisable (sent as ``application/json``).
    The Region comes from ``region``, the URL, or the session, in that order.
    HTTP error statuses are returned, not raised; network failures raise ``OSError``.

        r = signed_request(s, "PUT", f"{api_url(s)}/api/scores/g001", {"score": 42})
        board.check("Signed write accepted", r.status == 200, f"HTTP {r.status}")
    """
    from botocore.auth import SigV4Auth  # noqa: PLC0415 - botocore only needed here
    from botocore.awsrequest import AWSRequest  # noqa: PLC0415

    hdrs = dict(headers or {})
    if body is None:
        data = b""
    elif isinstance(body, bytes):
        data = body
    elif isinstance(body, str):
        data = body.encode()
    else:
        data = json.dumps(body).encode()
        hdrs.setdefault("Content-Type", "application/json")
    credentials = session.get_credentials()
    if credentials is None:
        die(SIGN_IN_MESSAGE)
    region = region or _region_from_url(url) or getattr(session, "region_name", None) or HOME_REGION
    request = AWSRequest(method=method.upper(), url=url, data=data, headers=hdrs)
    SigV4Auth(credentials.get_frozen_credentials(), service, region).add_auth(request)
    prepared = urllib.request.Request(url, data=data or None, method=method.upper(), headers=dict(request.headers.items()))
    try:
        with urllib.request.urlopen(prepared, timeout=timeout) as response:  # noqa: S310 - URL from the platform
            return SignedResponse(response.status, dict(response.headers.items()), response.read())
    except urllib.error.HTTPError as err:
        return SignedResponse(err.code, dict(err.headers.items()), err.read())


# ---------------------------------------------------------------- the reporter

class Checklist:
    """Collects checks and prints one line per check, the way the Lab 1 referee does.

        board = Checklist("Part 3 · the fleet scales out")
        board.check("Two healthy targets", healthy == 2, f"{healthy} healthy", hint="Look at target health.")
        ok, detail = attempt(lambda: ...)
        board.expect("Comets scout reads the Falcons playbook", ok, False, detail)
        return board.finish()          # 0 when everything passed, 1 otherwise

    ``failures`` counts the failed checks; ``finish()`` prints the summary and
    returns the exit status for ``sys.exit``.
    """

    def __init__(self, title: str, out=None):
        self.out = out or sys.stdout
        self.failures = 0
        self.passes = 0
        self._print()
        self._print(bold(title))

    def _print(self, text: str = "") -> None:
        print(text, file=self.out, flush=True)

    def passed(self, what: str, detail: str = "") -> None:
        """Record a pass."""
        self.passes += 1
        self._print(f"  {green('PASS')}  {what}" + (f"  {dim('(' + detail + ')')}" if detail else ""))

    def fail(self, what: str, why: str = "", hint: str = "") -> None:
        """Record a failure, with what was seen and an optional hint (a nudge, not the answer)."""
        self.failures += 1
        self._print(f"  {red('FAIL')}  {what}")
        if why:
            self._print(f"        {why}")
        if hint:
            self._print(f"        {dim('hint: ' + hint)}")

    def check(self, what: str, ok: bool, detail: str = "", hint: str = "") -> bool:
        """Pass when ``ok`` is true, fail otherwise. ``detail`` is shown either way. Returns ``ok``."""
        if ok:
            self.passed(what, detail)
        else:
            self.fail(what, detail, hint)
        return bool(ok)

    def expect(self, what: str, allowed: bool, want_allowed: bool = True, detail: Any = "", hint: str = "") -> bool:
        """Compare an ``attempt()`` result with what should happen (ALLOWED or DENIED). Returns True on a match."""
        got = "ALLOWED" if allowed else "DENIED"
        want = "ALLOWED" if want_allowed else "DENIED"
        if bool(allowed) == bool(want_allowed):
            self.passes += 1
            self._print(f"  {green('PASS')}  {what}  {dim('(' + got.lower() + ')')}")
            return True
        suffix = f" ({detail})" if detail and not allowed else ""
        self.fail(what, f"expected {want}, got {got}{suffix}", hint)
        return False

    def note(self, text: str) -> None:
        """An indented, dimmed line under the last check: context, not a verdict."""
        self._print(f"        {dim(text)}")

    def warn(self, text: str) -> None:
        """A yellow line that is not a failure (for example: "metrics take a minute to appear")."""
        self._print(f"  {yellow('NOTE')}  {text}")

    def finish(self) -> int:
        """Print the summary and return the exit status: 0 when nothing failed, 1 otherwise."""
        self._print()
        if self.failures:
            self._print(red(f"{self.failures} check(s) failing.") + " Fix, redeploy if needed, run again.")
        else:
            self._print(green("All checks pass."))
        return 1 if self.failures else 0


# ---------------------------------------------------------------- load generator

MAX_LOAD_DURATION_S = 600
MAX_LOAD_RPS = 200
MAX_LOAD_CONCURRENCY = 64


@dataclass
class LoadResult:
    """What ``run_load`` saw.

    ``timeline`` has one dict per second: ``{"second", "requests", "errors", "p50_ms"}``.
    ``status_counts`` keys are HTTP status codes (int) or, for requests that got no
    HTTP answer, a short reason such as ``"timeout"`` or ``"connection refused"``.
    An error is anything that is not a 2xx or 3xx answer. ``skipped`` counts
    requests the generator could not start on time because every worker was busy
    (the target is slower than ``concurrency`` allows): raise concurrency or lower rps.
    """

    url: str
    total: int = 0
    errors: int = 0
    skipped: int = 0
    status_counts: Counter = field(default_factory=Counter)
    timeline: list = field(default_factory=list)
    latencies_ms: list = field(default_factory=list)
    duration_s: float = 0.0

    def percentile(self, pct: float) -> Optional[float]:
        """Latency percentile in milliseconds (nearest rank), or None with no successful requests."""
        return _percentile(self.latencies_ms, pct)

    @property
    def p50(self) -> Optional[float]:
        return self.percentile(50)

    @property
    def p95(self) -> Optional[float]:
        return self.percentile(95)

    @property
    def p99(self) -> Optional[float]:
        return self.percentile(99)

    @property
    def error_rate(self) -> float:
        return self.errors / self.total if self.total else 0.0

    def summary(self) -> str:
        """One line: totals, error rate and latency percentiles."""
        def ms(v):
            return "-" if v is None else f"{v:.0f} ms"
        codes = ", ".join(f"{k}: {v}" for k, v in sorted(self.status_counts.items(), key=lambda kv: str(kv[0])))
        return (f"{self.total} requests in {self.duration_s:.0f} s, {self.errors} errors ({self.error_rate:.1%}); "
                f"p50 {ms(self.p50)}, p95 {ms(self.p95)}, p99 {ms(self.p99)}; [{codes}]")


def _percentile(values: Sequence[float], pct: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def _one_request(url, method, body, headers, timeout):
    request = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read()
            return response.status
    except urllib.error.HTTPError as err:
        err.read()
        return err.code
    except urllib.error.URLError as err:
        reason = err.reason
        if isinstance(reason, ConnectionRefusedError):
            return "connection refused"
        if isinstance(reason, TimeoutError) or "timed out" in str(reason):
            return "timeout"
        return type(reason).__name__ if isinstance(reason, BaseException) else str(reason)[:40]
    except TimeoutError:
        return "timeout"
    except (ConnectionError, OSError) as err:
        return type(err).__name__


def run_load(url: str, *, rps: float = 5, duration: float = 30, concurrency: int = 4, method: str = "GET",
             body: Optional[bytes] = None, headers: Optional[Mapping[str, str]] = None, timeout: float = 5.0,
             quiet: bool = False, out=None) -> LoadResult:
    """Send steady HTTP load at ``url`` and report what came back.

    Standard library only (threads and urllib). Requests start at a fixed rate of
    ``rps`` per second for ``duration`` seconds, spread over ``concurrency`` worker
    threads. Once a second it prints ``  12s  requests 20  errors 0  p50 34 ms``
    unless ``quiet``. Press Ctrl-C to stop early; the result covers what was sent.

    Hard caps, so a typo cannot turn into a bill or a denial of service:
    ``duration`` at most 600 s, ``rps`` at most 200, ``concurrency`` at most 64.
    Values above a cap are lowered to it, with a note.

    Returns a ``LoadResult`` with ``total``, ``errors``, ``status_counts``,
    ``timeline`` (per second), and ``p50``/``p95``/``p99`` in milliseconds.
    """
    out = out or sys.stdout

    def say(text):
        if not quiet:
            print(text, file=out, flush=True)

    if rps <= 0 or duration <= 0 or concurrency <= 0:
        raise ValueError("rps, duration and concurrency must all be positive")
    if duration > MAX_LOAD_DURATION_S:
        say(yellow("NOTE") + f"  duration capped at {MAX_LOAD_DURATION_S} s (asked for {duration:g})")
        duration = MAX_LOAD_DURATION_S
    if rps > MAX_LOAD_RPS:
        say(yellow("NOTE") + f"  rate capped at {MAX_LOAD_RPS} requests per second (asked for {rps:g})")
        rps = MAX_LOAD_RPS
    if concurrency > MAX_LOAD_CONCURRENCY:
        say(yellow("NOTE") + f"  concurrency capped at {MAX_LOAD_CONCURRENCY} (asked for {concurrency})")
        concurrency = MAX_LOAD_CONCURRENCY
    concurrency = int(concurrency)

    result = LoadResult(url=url)
    seconds = int(math.ceil(duration))
    buckets = [{"requests": 0, "errors": 0, "lat": []} for _ in range(seconds + 1)]
    lock = threading.Lock()
    work: "queue.Queue[Optional[float]]" = queue.Queue(maxsize=concurrency * 2)
    start = time.monotonic()

    def worker():
        while True:
            planned = work.get()
            if planned is None:
                return
            began = time.monotonic()
            status = _one_request(url, method, body, headers, timeout)
            elapsed_ms = (time.monotonic() - began) * 1000
            ok = isinstance(status, int) and 200 <= status < 400
            index = min(int(planned - start), seconds)
            with lock:
                result.total += 1
                result.status_counts[status] += 1
                bucket = buckets[index]
                bucket["requests"] += 1
                if ok:
                    result.latencies_ms.append(elapsed_ms)
                    bucket["lat"].append(elapsed_ms)
                else:
                    result.errors += 1
                    bucket["errors"] += 1

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(concurrency)]
    for t in threads:
        t.start()

    say(dim(f"  {method} {url}  ·  {rps:g} req/s for {duration:g} s  ·  {concurrency} workers"))
    interval = 1.0 / rps
    sent = 0
    reported = 0

    def report_through(second_done):
        nonlocal reported
        while reported < second_done:
            with lock:
                b = buckets[reported]
                p50 = _percentile(b["lat"], 50)
                line = (f"  {reported + 1:>3}s  requests {b['requests']:>4}  errors {b['errors']:>3}  "
                        f"p50 {'-' if p50 is None else f'{p50:.0f} ms'}")
            say(red(line) if b["errors"] else line)
            reported += 1

    try:
        while True:
            planned = start + sent * interval
            if planned - start >= duration:
                break
            now = time.monotonic()
            if planned > now:
                time.sleep(min(planned - now, 0.05))
                # Print each second once it is over (allow stragglers a moment).
                report_through(min(int(time.monotonic() - start - 1.0), seconds))
                continue
            try:
                work.put_nowait(planned)
            except queue.Full:
                with lock:
                    result.skipped += 1
            sent += 1
    except KeyboardInterrupt:
        say(yellow("  stopped early"))
    finally:
        for _ in threads:
            work.put(None)
        for t in threads:
            t.join(timeout + 1)
    result.duration_s = min(time.monotonic() - start, float(duration))
    used = max(1, int(math.ceil(result.duration_s)))
    report_through(min(used, seconds))
    for i in range(min(used, seconds)):
        b = buckets[i]
        result.timeline.append({"second": i + 1, "requests": b["requests"], "errors": b["errors"],
                                "p50_ms": _percentile(b["lat"], 50)})
    if result.skipped:
        say(yellow("NOTE") + f"  {result.skipped} request(s) not sent: all {concurrency} workers were busy. "
            "The target is slower than this rate allows; raise --concurrency or lower --rps.")
    say(result.summary())
    return result


# ---------------------------------------------------------------- SSM Run Command

@dataclass
class CommandResult:
    """The outcome of ``run_command`` on one instance.

    ``status`` is the SSM invocation status (``Success``, ``Failed``, ``TimedOut``,
    ``Cancelled``, or ``Undeliverable`` when the instance is not a managed node).
    ``stdout``/``stderr`` are truncated by SSM at 24,000 characters.
    """

    instance_id: str
    status: str
    exit_code: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.status == "Success" and self.exit_code == 0


_TERMINAL = {"Success", "Failed", "Cancelled", "TimedOut", "Undeliverable", "Terminated", "InvalidPlatform", "AccessDenied",
             "DeliveryTimedOut", "ExecutionTimedOut"}


def ssm_online(session, instance_ids: Iterable[str]) -> set:
    """The subset of ``instance_ids`` that Systems Manager currently lists as online managed nodes."""
    wanted = list(instance_ids)
    online = set()
    paginator = session.client("ssm").get_paginator("describe_instance_information")
    for page in paginator.paginate(Filters=[{"Key": "InstanceIds", "Values": wanted}]):
        for info in page.get("InstanceInformationList", []):
            if info.get("PingStatus") == "Online":
                online.add(info["InstanceId"])
    return online


def run_command(session, instance_ids: Sequence[str] | str, commands: Sequence[str] | str, timeout: int = 120,
                comment: str = "courtside lab tool", poll: float = 2.0) -> dict:
    """Run shell commands on instances with SSM Run Command and wait for the answers.

    This is how lab tools run things on an instance without SSH and without the
    Session Manager plugin: the SSM Agent on the instance polls Systems Manager,
    runs ``AWS-RunShellScript`` as root, and uploads the output. The instance needs
    the ``AmazonSSMManagedInstanceCore`` policy and a path to the SSM endpoints.

    ``commands`` is a list of shell lines (or one string). Waits up to ``timeout``
    seconds in total. Returns ``{instance_id: CommandResult}``; an instance that
    never answered has status ``TimedOut`` and exit code -1.

        results = run_command(session, ids, ["curl -s localhost:8080/whoami"])
        for iid, r in results.items(): print(iid, r.stdout)
    """
    ids = [instance_ids] if isinstance(instance_ids, str) else list(instance_ids)
    lines = [commands] if isinstance(commands, str) else list(commands)
    ssm = session.client("ssm")
    command = ssm.send_command(
        InstanceIds=ids,
        DocumentName="AWS-RunShellScript",
        Comment=comment[:100],
        TimeoutSeconds=max(30, int(timeout)),
        Parameters={"commands": lines, "executionTimeout": [str(max(1, int(timeout)))]},
    )["Command"]
    command_id = command["CommandId"]
    deadline = time.monotonic() + timeout
    results: dict = {}
    while True:
        for iid in ids:
            if iid in results:
                continue
            try:
                inv = ssm.get_command_invocation(CommandId=command_id, InstanceId=iid)
            except ClientError as err:
                if error_code(err) == "InvocationDoesNotExist":  # not registered yet, ask again
                    continue
                raise
            if inv["Status"] in _TERMINAL:
                results[iid] = CommandResult(iid, inv["Status"], int(inv.get("ResponseCode", -1)),
                                             inv.get("StandardOutputContent", ""), inv.get("StandardErrorContent", ""))
        if len(results) == len(ids) or time.monotonic() >= deadline:
            break
        time.sleep(poll)
    for iid in ids:
        results.setdefault(iid, CommandResult(iid, "TimedOut", -1, "", f"no answer within {timeout} s"))
    return results


# ---------------------------------------------------------------- waiting and cleaning

def wait_until(predicate: Callable[[], Any], timeout: float = 300, interval: float = 5, message: str = "",
               out=None) -> Any:
    """Call ``predicate`` every ``interval`` seconds until it returns something truthy.

    Prints ``  waiting: <message>`` once, then a dot per try, so the learner sees
    it is alive. Returns the first truthy value, or ``None`` if ``timeout``
    seconds pass first (report that as a failure; do not loop forever).
    Exceptions from ``predicate`` propagate.
    """
    out = out or sys.stdout
    deadline = time.monotonic() + timeout
    if message:
        print(f"  {dim('waiting:')} {message} {dim(f'(up to {timeout:g} s)')}", end="", file=out, flush=True)
    try:
        while True:
            value = predicate()
            if value:
                return value
            if time.monotonic() + interval > deadline:
                return None
            if message:
                print(".", end="", file=out, flush=True)
            time.sleep(interval)
    finally:
        if message:
            print(file=out, flush=True)


def empty_bucket(session, bucket: str, bypass_governance: bool = False) -> int:
    """Delete every object version and delete marker in ``bucket``, so the bucket itself can be deleted.

    A versioned bucket keeps old versions and delete markers after an ordinary
    delete; this removes them all, 1000 per request. ``bypass_governance=True``
    also removes versions under Object Lock governance mode (the caller needs
    ``s3:BypassGovernanceRetention``); compliance-mode versions and legal holds
    still refuse and are reported. Returns the number of versions deleted; a
    bucket that does not exist counts as already empty (returns 0).
    """
    s3 = session.client("s3")
    deleted = 0
    refused: list = []
    try:
        for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
            batch = [{"Key": v["Key"], "VersionId": v["VersionId"]}
                     for v in page.get("Versions", []) + page.get("DeleteMarkers", [])]
            for i in range(0, len(batch), 1000):
                request = {"Bucket": bucket, "Delete": {"Objects": batch[i:i + 1000], "Quiet": True}}
                if bypass_governance:
                    request["BypassGovernanceRetention"] = True
                response = s3.delete_objects(**request)
                errors = response.get("Errors", [])
                refused.extend(errors)
                deleted += len(batch[i:i + 1000]) - len(errors)
    except ClientError as err:
        if error_code(err) == "NoSuchBucket":
            return deleted
        raise
    if refused:
        first = refused[0]
        raise RuntimeError(f"{len(refused)} version(s) in {bucket} could not be deleted, for example "
                           f"{first.get('Key')} ({first.get('Code')}: {first.get('Message')})")
    return deleted


# ---------------------------------------------------------------- command line

class _NoColor(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        Ink.on = False
        setattr(namespace, self.dest, True)


def add_common_args(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    """Add ``--profile``, ``--region`` and ``--no-color`` to a parser (or subparser).

    ``--profile`` overrides the sandbox profile recorded by ``init``; ``--region``
    defaults to the config's Region. Turn the parsed args into a verified session
    with ``session_from_args(args)``.
    """
    parser.add_argument("--profile", default=None, help=f'sandbox CLI profile (default: the one init recorded, normally "{SANDBOX_PROFILE}")')
    parser.add_argument("--region", default=None, choices=REGIONS, help=f"Region (default: {HOME_REGION})")
    parser.add_argument("--no-color", nargs=0, action=_NoColor, default=False, help="plain output")
    return parser


def session_from_args(args: argparse.Namespace, region: Optional[str] = None):
    """``sandbox_session()`` using ``--profile``/``--region`` from ``add_common_args``; ``region`` overrides both."""
    return sandbox_session(region=region or getattr(args, "region", None), profile=getattr(args, "profile", None))


def run_cli(parser: argparse.ArgumentParser, argv: Optional[Sequence[str]] = None) -> None:
    """Parse arguments, call ``args.run(args)`` and exit with its return value.

    Set each subcommand's handler with ``sub.add_parser(...).set_defaults(run=fn)``.
    A handler returns an exit status (0 or 1; ``Checklist.finish()`` gives you one).
    Expired sign-ins and unexpected AWS errors become one ``Stopped:`` line, not a
    traceback.
    """
    args = parser.parse_args(argv)
    try:
        status = args.run(args)
    except KeyboardInterrupt:
        print()
        die("Interrupted.", 130)
    except Exception as err:  # noqa: BLE001
        if is_sign_in_error(err):
            die(SIGN_IN_MESSAGE)
        if isinstance(err, ClientError):
            details = err.response.get("Error", {})
            die(f'{details.get("Code")}: {details.get("Message")}')
        if isinstance(err, EndpointConnectionError):
            die(f"Could not reach AWS ({err}). Check your network connection.")
        raise
    sys.exit(int(status or 0))
