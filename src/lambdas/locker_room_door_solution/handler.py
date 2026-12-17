"""The locker-room door: worked solution for Part 6 (stretch) of lab 01.

Identical to ../locker_room_door/handler.py except for presign_download, which
signs with the member's team-scoped session instead of the function's own role.
Deployed when you run: (cd infra && npx cdk deploy Courtside-Vault --profile sandbox -c solutions=true)
"""

import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

ROSTER_TABLE = os.environ["ROSTER_TABLE"]
TEAM_ACCESS_ROLE_ARN = os.environ["TEAM_ACCESS_ROLE_ARN"]
VAULT_BUCKET = os.environ["VAULT_BUCKET"]
REGION = os.environ["AWS_REGION"]

sts = boto3.client("sts")
roster = boto3.resource("dynamodb").Table(ROSTER_TABLE)
S3_CONFIG = Config(signature_version="s3v4", s3={"addressing_style": "virtual"})

CREDENTIAL_LIFETIME_SECONDS = 900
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
    response = sts.assume_role(
        RoleArn=TEAM_ACCESS_ROLE_ARN,
        RoleSessionName=f"{member['team']}-{member['badge']}"[:64],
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
    """Return a presigned download URL, signed by the member's own team-scoped session.

    Signing is pure local arithmetic: no call to AWS, no permission check. So this
    function still returns a URL for another team's key. The check happens when
    someone uses the URL, and S3 evaluates the request as the signer. The signer
    is now a team-access session tagged with the member's team, so a URL for
    another team's object comes back 403.

    The URL also stops working when the signing credentials expire, even if
    ExpiresIn is longer. Here both are short.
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
    return {"ok": True, "member": member, "key": key, "url": url, "signedBy": f"team-access session tagged team={member['team']}"}
