#!/usr/bin/env python3
"""The referee for lab 01: the playbook vault.

It never tells you what your policies say. It tries things against the real AWS
APIs, as the real characters, and reports what happened. If the referee says a
Comets scout read the Falcons' playbook, a Comets scout read the Falcons' playbook.

    python tools/referee.py seed              put playbooks, index rows and badges in place
    python tools/referee.py check vault       part 2: team-scoped access through the door
    python tools/referee.py check door        part 6 (stretch): presigned URLs
    python tools/referee.py check office      part 3: league office and the explicit deny
    python tools/referee.py check auditor     part 3: cross-account access
    python tools/referee.py check guardrail   part 4: the Region guardrail
    python tools/referee.py heist 3           one heist level (1-3: part 5; 4-6: part 7, stretch), or: heist all

Needs boto3 and the two AWS CLI profiles Lab 0 set up: "sandbox" for the member
account and "default" for the management account, recorded in
infra/lab.config.json by ``python tools/courtside.py init``. (``referee.py init``
still works and does exactly the same thing.) ``python tools/lab01.py check all``
runs every check the core path must leave passing.
"""

import argparse
import json
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import boto3
from botocore.exceptions import ClientError, LoginError, NoCredentialsError, ProfileNotFound, SSOError, TokenRetrievalError

SIGN_IN_EXPIRED = (NoCredentialsError, TokenRetrievalError, SSOError, LoginError)

REPO = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO / "infra" / "lab.config.json"

TEAMS = ["falcons", "comets", "tide", "pioneers"]
DENIED_CODES = {"AccessDenied", "AccessDeniedException", "UnauthorizedOperation", "403", "Forbidden"}

# IAM is eventually consistent: a deploy can finish before every endpoint enforces the new policy.
PROPAGATION_NOTE = ("Deployed or attached something in the last minute? IAM changes can take a few seconds, and SCPs "
                    "a minute or two, to reach every endpoint. Run this once more before you change your fix.")

DOOR_FUNCTION = "locker-room-door"
INDEX_TABLE = "playbook-index"
ROSTER_TABLE = "locker-room-roster"

ROSTER = [
    {"badge": "F-COACH-01", "team": "falcons", "job": "coach", "name": "Dana Whitlock"},
    {"badge": "F-SCOUT-02", "team": "falcons", "job": "scout", "name": "Ravi Okonkwo"},
    {"badge": "C-COACH-01", "team": "comets", "job": "coach", "name": "Marisol Vance"},
    {"badge": "C-SCOUT-07", "team": "comets", "job": "scout", "name": "Teddy Brandt"},
    {"badge": "T-COACH-01", "team": "tide", "job": "coach", "name": "Imani Castellanos"},
    {"badge": "P-COACH-01", "team": "pioneers", "job": "coach", "name": "Lars Hendry"},
]

PLAYS = {
    "falcons": ["Horns Flex into a weak-side pin-down", "Zipper cut, then Spain pick-and-roll", "Baseline out of bounds: Box Stagger"],
    "comets": ["Five-out delay with a dribble hand-off", "Elbow series: Chin into a back screen", "Sideline out of bounds: Floppy"],
    "tide": ["Pistol early offense", "Ram screen into high pick-and-roll", "After time-out: Hammer for the corner three"],
    "pioneers": ["Princeton point series", "Iverson cut into a post entry", "Press break: 1-4 across"],
}


# ---------------------------------------------------------------- output helpers

class Ink:
    on = sys.stdout.isatty()

    @classmethod
    def paint(cls, code, text):
        return f"\033[{code}m{text}\033[0m" if cls.on else text


def green(t): return Ink.paint("32;1", t)
def red(t): return Ink.paint("31;1", t)
def yellow(t): return Ink.paint("33;1", t)
def dim(t): return Ink.paint("2", t)
def bold(t): return Ink.paint("1", t)


def die(message):
    print(red("Stopped: ") + message)
    sys.exit(2)


# ---------------------------------------------------------------- AWS plumbing

def load_config():
    if not CONFIG_PATH.exists():
        die("infra/lab.config.json is missing. Run: python tools/courtside.py init (Lab 0, Part 1)")
    return json.loads(CONFIG_PATH.read_text())


def session_for(profile, region=None):
    try:
        return boto3.Session(profile_name=profile, region_name=region)
    except ProfileNotFound:
        die(f'No AWS CLI profile named "{profile}". Lab 0, Part 1 shows how to add it to ~/.aws/config.')


def whoami(session):
    try:
        return session.client("sts").get_caller_identity()
    except SIGN_IN_EXPIRED:
        die("Your sign-in has expired. Run: aws login --profile sandbox (and aws login --profile default for a management-account step)")
    except ClientError as err:
        if err.response["Error"]["Code"] in ("ExpiredToken", "ExpiredTokenException", "UnauthorizedSSOToken"):
            die("Your sign-in has expired. Run: aws login --profile sandbox (and aws login --profile default for a management-account step)")
        raise


def operator_session(cfg):
    """You, as an administrator of the sandbox account. Verified, so nothing runs in the wrong account."""
    session = session_for(cfg["sandboxProfile"], cfg["region"])
    account = whoami(session)["Account"]
    if account != cfg["sandboxAccountId"]:
        die(f'Profile "{cfg["sandboxProfile"]}" is signed in to account {account}, '
            f'but the lab sandbox is {cfg["sandboxAccountId"]}. Fix the profile or re-run init.')
    return session


def assume(session, cfg, role_name, tags=None, external_id=None, account=None, session_name="referee"):
    """Assume a role and return a boto3 session that uses the temporary credentials."""
    account = account or cfg["sandboxAccountId"]
    request = {"RoleArn": f"arn:aws:iam::{account}:role/{role_name}", "RoleSessionName": session_name}
    if tags:
        request["Tags"] = [{"Key": k, "Value": v} for k, v in tags.items()]
    if external_id:
        request["ExternalId"] = external_id
    creds = session.client("sts").assume_role(**request)["Credentials"]
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=cfg["region"],
    )


def vault_bucket(cfg):
    return f'playbook-vault-{cfg["sandboxAccountId"]}-{cfg["region"]}'


def attempt(action):
    """Run something that AWS may refuse. Returns (allowed, detail)."""
    try:
        return True, action()
    except ClientError as err:
        code = err.response["Error"]["Code"]
        if code in DENIED_CODES:
            return False, code
        raise


def read_object(session, cfg, key):
    def go():
        body = session.client("s3").get_object(Bucket=vault_bucket(cfg), Key=key)["Body"].read().decode()
        return body.splitlines()[0] if body else ""
    return attempt(go)


def list_prefix(session, cfg, prefix):
    return attempt(lambda: session.client("s3").list_objects_v2(Bucket=vault_bucket(cfg), Prefix=prefix).get("KeyCount", 0))


def query_index(session, team):
    def go():
        table = session.resource("dynamodb").Table(INDEX_TABLE)
        return table.query(KeyConditionExpression="team = :t", ExpressionAttributeValues={":t": team})["Count"]
    return attempt(go)


def ask_door(session, payload):
    """Invoke the locker-room-door function and return its JSON answer."""
    try:
        response = session.client("lambda").invoke(FunctionName=DOOR_FUNCTION, Payload=json.dumps(payload).encode())
    except ClientError as err:
        if err.response["Error"]["Code"] == "ResourceNotFoundException":
            die("The locker-room-door function does not exist yet. Deploy Courtside-Vault first (Lab 1, Part 2).")
        raise
    body = json.loads(response["Payload"].read() or b"{}")
    if response.get("FunctionError"):
        return {"ok": False, "error": f'The function crashed: {body.get("errorMessage", body)}'}
    return body


def session_from_door(cfg, answer):
    creds = answer["credentials"]
    return boto3.Session(
        aws_access_key_id=creds["accessKeyId"],
        aws_secret_access_key=creds["secretAccessKey"],
        aws_session_token=creds["sessionToken"],
        region_name=cfg["region"],
    )


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            return response.status
    except urllib.error.HTTPError as err:
        return err.code


# ---------------------------------------------------------------- scoreboard

class Scoreboard:
    """Collects expectations and prints one line per check."""

    def __init__(self, title):
        self.failures = 0
        print()
        print(bold(title))

    def expect(self, what, allowed, want_allowed, detail="", hint=""):
        got = "ALLOWED" if allowed else "DENIED"
        want = "ALLOWED" if want_allowed else "DENIED"
        if allowed == want_allowed:
            print(f"  {green('PASS')}  {what}  {dim('(' + got.lower() + ')')}")
        else:
            self.failures += 1
            suffix = f" ({detail})" if detail and not allowed else ""
            print(f"  {red('FAIL')}  {what}")
            print(f"        expected {want}, got {got}{suffix}")
            if hint:
                print(f"        {dim('hint: ' + hint)}")

    def note(self, text):
        print(f"        {dim(text)}")

    def fail(self, what, why, hint=""):
        self.failures += 1
        print(f"  {red('FAIL')}  {what}")
        print(f"        {why}")
        if hint:
            print(f"        {dim('hint: ' + hint)}")

    def passed(self, what):
        print(f"  {green('PASS')}  {what}")

    def finish(self):
        print()
        if self.failures:
            print(red(f"{self.failures} check(s) failing.") + " Fix, redeploy, run again.")
            print(dim(PROPAGATION_NOTE))
        else:
            print(green("All checks pass."))
        return self.failures


# ---------------------------------------------------------------- init and seed

def cmd_init(args):
    # The same as `python tools/courtside.py init`; one implementation for both.
    import courtside
    return courtside.cmd_init(args)


def playbook_text(team, kind):
    title = team.capitalize()
    if kind == "playbook":
        plays = "\n".join(f"{i}. {p}" for i, p in enumerate(PLAYS[team], 1))
        return f"# {title} playbook\n\nConfidential. {title} staff only.\n\n## Core sets\n\n{plays}\n"
    if kind == "scouting":
        return f"# {title} scouting report: next opponent\n\nThey switch everything late in the clock. Attack the mismatch early.\n"
    return f"# {title} injury report\n\nMedical information. Team medical staff only.\n\nStarting guard: ankle, day to day.\n"


def cmd_seed(args):
    cfg = load_config()
    me = operator_session(cfg)
    bucket = vault_bucket(cfg)
    print(bold("Seeding the vault"))
    s3 = me.client("s3")
    index = me.resource("dynamodb").Table(INDEX_TABLE)
    roster = me.resource("dynamodb").Table(ROSTER_TABLE)
    try:
        for team in TEAMS:
            objects = {
                "playbook.md": ("playbook", f"{team.capitalize()} playbook"),
                "scouting/next-opponent.md": ("scouting", "Scouting report: next opponent"),
                "medical/injury-report.md": ("medical", "Injury report"),
            }
            for name, (kind, title) in objects.items():
                s3.put_object(Bucket=bucket, Key=f"teams/{team}/{name}", Body=playbook_text(team, kind).encode(), ContentType="text/markdown")
                index.put_item(Item={"team": team, "playbook": name, "title": title})
            print(f"  {team:<9} 3 objects, 3 index rows")
        for member in ROSTER:
            roster.put_item(Item=member)
        print(f"  roster    {len(ROSTER)} badges")
    except ClientError as err:
        code = err.response["Error"]["Code"]
        if code in ("NoSuchBucket", "ResourceNotFoundException"):
            die("The vault does not exist yet. Deploy Courtside-Vault first (Lab 1, Part 2).")
        raise
    print(green("Seeded."))
    return 0


# ---------------------------------------------------------------- part checks

def door_session(cfg, me, badge, board=None):
    answer = ask_door(me, {"badge": badge})
    if not answer.get("ok"):
        if board:
            hint = ""
            if "TagSession" in answer.get("error", ""):
                hint = "Passing a session tag is its own permission, and the role being assumed has a say in it."
            board.fail(f"Door issues credentials for badge {badge}", answer.get("error", "no answer"), hint)
        return None
    if board:
        board.passed(f"Door issues credentials for badge {badge}  {dim('(team ' + answer['member']['team'] + ')')}")
    return session_from_door(cfg, answer)


def check_vault(cfg, me):
    board = Scoreboard("Part 2 · team-scoped access through the locker-room door")
    falcons = door_session(cfg, me, "F-COACH-01", board)
    comets = door_session(cfg, me, "C-SCOUT-07", board)
    if not falcons or not comets:
        return board.finish()

    variable_hint = "One statement has to work for every team. What in the request differs between a Falcons session and a Comets session?"
    ok, detail = read_object(falcons, cfg, "teams/falcons/playbook.md")
    board.expect("Falcons coach reads the Falcons playbook", ok, True, detail)
    ok, detail = read_object(falcons, cfg, "teams/comets/playbook.md")
    board.expect("Falcons coach reads the Comets playbook", ok, False, detail)
    ok, detail = read_object(comets, cfg, "teams/comets/playbook.md")
    board.expect("Comets scout reads the Comets playbook", ok, True, detail, variable_hint)
    ok, detail = read_object(comets, cfg, "teams/falcons/playbook.md")
    board.expect("Comets scout reads the Falcons playbook", ok, False, detail, variable_hint)

    list_hint = "s3:ListBucket is an action on the bucket, not on objects. The prefix being listed arrives as a condition key."
    ok, detail = list_prefix(comets, cfg, "teams/comets/")
    board.expect("Comets scout lists teams/comets/", ok, True, detail, list_hint)
    ok, detail = list_prefix(comets, cfg, "teams/falcons/")
    board.expect("Comets scout lists teams/falcons/", ok, False, detail, list_hint)

    ddb_hint = "DynamoDB can restrict a request by the partition key values it touches: dynamodb:LeadingKeys."
    ok, detail = query_index(comets, "comets")
    board.expect("Comets scout queries the index for team=comets", ok, True, detail, ddb_hint)
    ok, detail = query_index(comets, "falcons")
    board.expect("Comets scout queries the index for team=falcons", ok, False, detail, ddb_hint)
    return board.finish()


def check_door(cfg, me):
    board = Scoreboard("Part 6 (stretch) · presigned URLs carry the signer's permissions")
    own = ask_door(me, {"badge": "C-SCOUT-07", "action": "presign", "key": "teams/comets/playbook.md"})
    other = ask_door(me, {"badge": "C-SCOUT-07", "action": "presign", "key": "teams/falcons/playbook.md"})
    if not own.get("ok") or not other.get("ok"):
        board.fail("Door signs a download URL", own.get("error") or other.get("error") or "no answer")
        return board.finish()
    board.note(f'signed by: {own.get("signedBy", "?")}')

    status = fetch(own["url"])
    board.expect("Comets scout downloads the Comets playbook through a presigned URL", status == 200, True, f"HTTP {status}",
                 "The signer needs permission for the object. Which identity signs now, and what can it read?")
    status = fetch(other["url"])
    board.expect("Comets scout downloads the FALCONS playbook through a presigned URL", status == 200, False, f"HTTP {status}",
                 "The door signed it, so S3 checked the door's permissions, not the scout's. Sign as the member instead.")

    # The execution role itself should no longer be able to read playbooks.
    verdict = me.client("iam").simulate_principal_policy(
        PolicySourceArn=f'arn:aws:iam::{cfg["sandboxAccountId"]}:role/locker-room-door-role',
        ActionNames=["s3:GetObject"],
        ResourceArns=[f"arn:aws:s3:::{vault_bucket(cfg)}/teams/falcons/playbook.md"],
    )["EvaluationResults"][0]["EvalDecision"]
    board.expect("The door's own role can read playbooks", verdict == "allowed", False, hint="Remove the shortcut statement from door.permissions.json. The door only needs to assume team-access.")
    return board.finish()


def check_office(cfg, me):
    board = Scoreboard("Part 3 · the league office, and one explicit deny")
    office = assume(me, cfg, "league-office")
    ok, detail = read_object(office, cfg, "teams/falcons/playbook.md")
    board.expect("League office reads the Falcons playbook", ok, True, detail)
    ok, detail = read_object(office, cfg, "teams/tide/scouting/next-opponent.md")
    board.expect("League office reads the Tide scouting report", ok, True, detail)
    ok, detail = read_object(office, cfg, "teams/falcons/medical/injury-report.md")
    board.expect("League office reads the Falcons injury report", ok, False, detail,
                 "Its identity policy allows teams/*. You cannot subtract from an Allow; you add something that wins against it.")
    falcons = door_session(cfg, me, "F-COACH-01")
    if falcons:
        ok, detail = read_object(falcons, cfg, "teams/falcons/medical/injury-report.md")
        board.expect("Falcons coach reads the Falcons injury report", ok, True, detail,
                     "Your deny is catching more principals than the league office.")
    return board.finish()


def check_auditor(cfg, me):
    board = Scoreboard("Part 3 · the auditor signs in from another account")
    mgmt = session_for(cfg["managementProfile"], cfg["region"])
    account = whoami(mgmt)["Account"]
    if account != cfg["managementAccountId"]:
        die(f'Profile "{cfg["managementProfile"]}" is account {account}, expected the management account {cfg["managementAccountId"]}.')

    hint = "Both accounts must agree. Your management-account administrator already has sts:AssumeRole; the other half is the role's trust policy."
    ok, detail = attempt(lambda: assume(mgmt, cfg, "league-auditor", external_id=cfg["auditorExternalId"]))
    board.expect("Auditor in the management account assumes league-auditor WITH the external ID", ok, True, detail if not ok else "", hint)
    if ok:
        read_ok, read_detail = read_object(detail, cfg, "teams/pioneers/playbook.md")
        board.expect("Auditor reads the Pioneers playbook", read_ok, True, read_detail)
    ok, detail = attempt(lambda: assume(mgmt, cfg, "league-auditor"))
    board.expect("Auditor assumes league-auditor WITHOUT the external ID", ok, False,
                 hint="A condition on sts:ExternalId makes the caller prove it knows the agreed value.")
    ok, detail = attempt(lambda: assume(me, cfg, "league-auditor", external_id=cfg["auditorExternalId"]))
    board.expect("An administrator of the sandbox account assumes league-auditor", ok, False,
                 hint="The trust policy still names the sandbox account. This role is for the other account only.")
    return board.finish()


def check_guardrail(cfg, me):
    board = Scoreboard("Part 4 · the Region guardrail (a service control policy)")

    def zones(session, region):
        return attempt(lambda: len(session.client("ec2", region_name=region).describe_availability_zones()["AvailabilityZones"]))

    ok, detail = zones(me, cfg["region"])
    board.expect(f'Sandbox administrator calls EC2 in {cfg["region"]}', ok, True, detail)
    ok, detail = zones(me, "eu-west-1")
    board.expect("Sandbox administrator calls EC2 in eu-west-1", ok, False, detail,
                 "Is the SCP attached to the Sandbox OU, and is the sandbox account inside that OU? "
                 "A new attachment can take a few minutes to reach every endpoint: wait, then run again.")
    mgmt = session_for(cfg["managementProfile"], cfg["region"])
    ok, detail = zones(mgmt, "eu-west-1")
    board.expect("Management-account administrator calls EC2 in eu-west-1", ok, True, detail)
    board.note("Same permission set, same call. The only difference is which account the caller is in.")
    return board.finish()


CHECKS = {"vault": check_vault, "door": check_door, "office": check_office, "auditor": check_auditor, "guardrail": check_guardrail}


def cmd_check(args):
    cfg = load_config()
    me = operator_session(cfg)
    return CHECKS[args.part](cfg, me)


# ---------------------------------------------------------------- the heist

FALCONS_PLAYBOOK = "teams/falcons/playbook.md"
COMETS_PLAYBOOK = "teams/comets/playbook.md"


def report(level, title, breached, legit_ok, attack_line, legit_line, fix):
    print()
    print(bold(f"Level {level} · {title}"))
    print(f"  attack  {attack_line}")
    print(f"  honest  {legit_line}")
    if breached:
        print(f"  {red('BREACHED')}  The Comets have the Falcons' playbook. Fix: {fix}")
        return 1
    if not legit_ok:
        print(f"  {yellow('LOCKED OUT')}  The break-in is stopped, but so is the honest user. Narrow the fix.")
        return 1
    print(f"  {green('HELD')}")
    return 0


def describe(allowed, detail, action):
    return f"{action}: " + (red(f'got it ("{detail}")') if allowed else green(f"refused ({detail})"))


def describe_honest(allowed, detail, action):
    return f"{action}: " + (green("works") if allowed else red(f"refused ({detail})"))


def level_1(cfg, me):
    scout = assume(me, cfg, "heist-l1-scout")
    stole, d1 = read_object(scout, cfg, FALCONS_PLAYBOOK)
    own, d2 = read_object(scout, cfg, COMETS_PLAYBOOK)
    return report(1, "The wide-open wildcard", stole, own,
                  describe(stole, d1, "Comets scout reads the Falcons playbook with its own policy"),
                  describe_honest(own, d2, "the same scout reads the Comets playbook"),
                  "infra/policies/lab01/heist/l1-scout.permissions.json")


def level_2(cfg, me):
    scout = assume(me, cfg, "heist-l2-scout")
    stole, d1 = read_object(scout, cfg, FALCONS_PLAYBOOK)
    own, d2 = read_object(scout, cfg, COMETS_PLAYBOOK)
    return report(2, "The side door", stole, own,
                  describe(stole, d1, "a scout whose role has NO permissions policy reads the Falcons playbook"),
                  describe_honest(own, d2, "the scouting partner programme still lets it read the Comets playbook"),
                  "infra/policies/lab01/heist/l2-bucket-policy-statements.json")


def level_3(cfg, me):
    scout = assume(me, cfg, "heist-l3-scout")
    became, coach = attempt(lambda: assume(scout, cfg, "heist-l3-falcons-coach", session_name="definitely-the-coach"))
    stole, d1 = read_object(coach, cfg, FALCONS_PLAYBOOK) if became else (False, f"could not assume the role: {coach}")
    staff = assume(me, cfg, "heist-l3-falcons-staff")
    became_honest, honest = attempt(lambda: assume(staff, cfg, "heist-l3-falcons-coach", session_name="falcons-staff"))
    own, d2 = read_object(honest, cfg, FALCONS_PLAYBOOK) if became_honest else (False, f"could not assume the role: {honest}")
    return report(3, "The borrowed jersey", stole, own,
                  describe(stole, d1, "Comets scout assumes the Falcons coach role and reads the playbook"),
                  describe_honest(own, d2, "a genuine Falcons staff member becomes the coach and reads it"),
                  "infra/policies/lab01/heist/l3-falcons-coach.trust.json")


def level_4(cfg, me):
    scout = assume(me, cfg, "heist-l4-scout")
    forged, session = attempt(lambda: assume(scout, cfg, "heist-l4-scouting-access", tags={"team": "falcons"}, session_name="forged-tag"))
    stole, d1 = read_object(session, cfg, FALCONS_PLAYBOOK) if forged else (False, f"STS refused the tag: {session}")
    honest_ok, honest = attempt(lambda: assume(scout, cfg, "heist-l4-scouting-access", tags={"team": "comets"}, session_name="own-tag"))
    own, d2 = read_object(honest, cfg, COMETS_PLAYBOOK) if honest_ok else (False, f"STS refused the tag: {honest}")
    return report(4, "The forged tag", stole, own,
                  describe(stole, d1, "Comets scout assumes scouting-access with the session tag team=falcons"),
                  describe_honest(own, d2, "the same scout assumes it with team=comets and reads the Comets playbook"),
                  "infra/policies/lab01/heist/l4-scouting-access.trust.json")


def level_5(cfg, me):
    role_name = "heist-l5-junior-dev"
    dev = assume(me, cfg, role_name)
    has_boundary = "PermissionsBoundary" in me.client("iam").get_role(RoleName=role_name)["Role"]
    backdoor = {
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{vault_bucket(cfg)}/*"}],
    }
    stole, d1 = False, ""
    planted, why = attempt(lambda: dev.client("iam").put_role_policy(RoleName=role_name, PolicyName="heist-backdoor", PolicyDocument=json.dumps(backdoor)))
    try:
        if planted:
            # IAM changes take a few seconds to reach every endpoint, so keep trying for a while.
            for _ in range(10):
                stole, d1 = read_object(dev, cfg, FALCONS_PLAYBOOK)
                if stole:
                    break
                time.sleep(3)
            if not stole:
                d1 = f"{d1}, even though the role now has an inline policy allowing it"
        else:
            d1 = f"could not edit its own policy: {why}"
        own, d2 = read_object(dev, cfg, COMETS_PLAYBOOK)
    finally:
        try:
            me.client("iam").delete_role_policy(RoleName=role_name, PolicyName="heist-backdoor")
        except ClientError as err:
            if err.response["Error"]["Code"] != "NoSuchEntity":
                raise
    result = report(5, "The self-promotion", stole, own,
                    describe(stole, d1, "junior developer grants itself s3:GetObject on the whole vault, then reads the Falcons playbook"),
                    describe_honest(own, d2, "the junior developer still reads the Comets playbook"),
                    "attach the permissions boundary in infra/lib/lab01/heist.ts")
    print(f"  {dim('permissions boundary attached: ' + ('yes' if has_boundary else 'no') + '   (the backdoor policy has been removed again)')}")
    return result


def level_6(cfg, me):
    insider = assume(me, cfg, "vault-insider-admin")
    stole, d1 = read_object(insider, cfg, FALCONS_PLAYBOOK)
    falcons = door_session(cfg, me, "F-COACH-01")
    own, d2 = read_object(falcons, cfg, FALCONS_PLAYBOOK) if falcons else (False, "the door did not issue credentials")
    return report(6, "The inside job", stole, own,
                  describe(stole, d1, "a compromised account administrator reads the Falcons playbook directly"),
                  describe_honest(own, d2, "the Falcons coach still reads it through the locker-room door"),
                  "an SCP attached from the management account (org/lab01/scp-vault-guard.json)")


LEVELS = {1: level_1, 2: level_2, 3: level_3, 4: level_4, 5: level_5, 6: level_6}


def cmd_heist(args):
    cfg = load_config()
    me = operator_session(cfg)
    chosen = sorted(LEVELS) if args.level == "all" else [int(args.level)]
    open_levels = sum(LEVELS[n](cfg, me) for n in chosen)
    print()
    if open_levels:
        print(red(f"{open_levels} of {len(chosen)} level(s) still open."))
        print(dim(PROPAGATION_NOTE))
    else:
        print(green("Every level you ran is held."))
    return open_levels


# ---------------------------------------------------------------- entry point

def main():
    parser = argparse.ArgumentParser(description="Referee for lab 01: the playbook vault.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="same as: python tools/courtside.py init (Lab 0 runs it)")
    p_init.add_argument("--mgmt-profile", default="default")
    p_init.add_argument("--sandbox-profile", default="sandbox")
    p_init.set_defaults(run=cmd_init)

    sub.add_parser("seed", help="load playbooks, index rows and badges").set_defaults(run=cmd_seed)

    p_check = sub.add_parser("check", help="check one part of the build")
    p_check.add_argument("part", choices=sorted(CHECKS))
    p_check.set_defaults(run=cmd_check)

    p_heist = sub.add_parser("heist", help="run a heist level, or all of them")
    p_heist.add_argument("level", choices=["1", "2", "3", "4", "5", "6", "all"])
    p_heist.set_defaults(run=cmd_heist)

    args = parser.parse_args()
    try:
        sys.exit(1 if args.run(args) else 0)
    except SIGN_IN_EXPIRED:
        die("Your sign-in has expired. Run: aws login --profile sandbox (and aws login --profile default for a management-account step)")
    except ClientError as err:
        details = err.response["Error"]
        if details["Code"] in ("ExpiredToken", "ExpiredTokenException"):
            die("Your sign-in has expired. Run: aws login --profile sandbox (and aws login --profile default for a management-account step)")
        die(f'{details["Code"]}: {details["Message"]}')


if __name__ == "__main__":
    main()
