"""The locker-room door.

A caller shows a badge. The door looks the badge up in the roster, learns which
team the caller belongs to, and hands back temporary credentials that work only
for that team's slice of the playbook vault.

How the scoping works: the door assumes ONE role (team-access) for everybody and
attaches a session tag, team=<team>. The role's policy refers to that tag as
${aws:PrincipalTag/team}, so the same policy yields different access for each
session. Nothing in this file enforces which objects a team can read. IAM does.

Events
    {"badge": "F-COACH-01"}                                -> team credentials
    {"badge": "F-COACH-01", "action": "presign",
     "key": "teams/falcons/playbook.md"}                    -> a presigned download URL

The badge is a stand-in for real sign-in. Module 5 replaces it with Amazon Cognito.
"""

import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROSTER_TABLE = os.environ["ROSTER_TABLE"]
TEAM_ACCESS_ROLE_ARN = os.environ["TEAM_ACCESS_ROLE_ARN"]
VAULT_BUCKET = os.environ["VAULT_BUCKET"]
REGION = os.environ["AWS_REGION"]

# Clients are created once per execution environment and reused across invocations.
# They use the function's own identity: the execution role, locker-room-door-role.
sts = boto3.client("sts")
roster = boto3.resource("dynamodb").Table(ROSTER_TABLE)
S3_CONFIG = Config(signature_version="s3v4", s3={"addressing_style": "virtual"})

CREDENTIAL_LIFETIME_SECONDS = 900  # the minimum STS allows; short on purpose
URL_LIFETIME_SECONDS = 300


class DoorError(Exception):
    """A refusal the caller is allowed to see."""


def handler(event, context):
    try:
        member = look_up_badge(event.get("badge"))
        action = event.get("action", "credentials")
        if action == "credentials":
            return hand_out_credentials(member)
        if action == "presign":
            return presign_download(member, event.get("key"))
        raise DoorError(f"Unknown action: {action!r}")
    except DoorError as refusal:
        return {"ok": False, "error": str(refusal)}
    except ClientError as err:
        # Surface the AWS error code and message: in this lab they are the lesson.
        details = err.response["Error"]
        return {"ok": False, "error": f"{details['Code']}: {details['Message']}"}


def look_up_badge(badge):
    if not badge:
        raise DoorError("No badge shown.")
    item = roster.get_item(Key={"badge": badge}).get("Item")
    if not item:
        raise DoorError("Badge not on the roster.")
    return {"badge": badge, "name": item["name"], "team": item["team"], "job": item["job"]}


def assume_team_access(member):
    """Trade the function's identity for a session scoped to the member's team."""
    response = sts.assume_role(
        RoleArn=TEAM_ACCESS_ROLE_ARN,
        # Shows up in CloudTrail, so you can tell whose session did what.
        RoleSessionName=f"{member['team']}-{member['badge']}"[:64],
        # The session tag. It becomes aws:PrincipalTag/team for every request made
        # with these credentials. Passing it needs sts:TagSession on both sides:
        # in this function's execution role and in the team-access trust policy.
        Tags=[{"Key": "team", "Value": member["team"]}],
        DurationSeconds=CREDENTIAL_LIFETIME_SECONDS,
    )
    return response["Credentials"]


def hand_out_credentials(member):
    credentials = assume_team_access(member)
    return {
        "ok": True,
        "member": member,
        "credentials": {
            "accessKeyId": credentials["AccessKeyId"],
            "secretAccessKey": credentials["SecretAccessKey"],
            "sessionToken": credentials["SessionToken"],
            "expiration": credentials["Expiration"].isoformat(),
        },
    }


def presign_download(member, key):
    """Return a URL that lets its holder download one object without AWS credentials.

    PART 6 OF THE LAB (A STRETCH PART) STARTS HERE.

    This version takes a shortcut: it signs the URL with the function's own
    credentials. A presigned URL carries the permissions of whoever signed it,
    and the execution role can read every team's playbooks. So the door will
    happily sign a link to any team's playbook for anyone with a valid badge.

    Your job:
      1. Sign with the member's team-scoped session instead (assume_team_access).
      2. Then delete the ShortcutSignAnyPlaybook statement from
         infra/policies/lab01/door.permissions.json.
    """
    if not key:
        raise DoorError("Which object? Pass a key.")

    credentials = assume_team_access(member)
    s3 = boto3.client(
        "s3",
        region_name=REGION,
        config=S3_CONFIG,
        aws_access_key_id=credentials["AccessKeyId"],
        aws_secret_access_key=credentials["SecretAccessKey"],
        aws_session_token=credentials["SessionToken"],
    )

    url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": VAULT_BUCKET, "Key": key},
        ExpiresIn=URL_LIFETIME_SECONDS,
    )
    return {"ok": True, "member": member, "key": key, "url": url, "signedBy": "locker-room-door-role"}
