# Lab 01 build note: conversion to the platform shape

`python tools/check_lab.py 01`: PASS, 11 of 11 (2 cfn-lint W3005 warnings on CDK's own auto-delete provider). Nothing deployed, no AWS calls.

## What changed
- **Stack**: `Lab01-PlaybookVault` (plain `cdk.Stack`) became `Courtside-Vault`, a `LabStack` with `kind: 'platform'`, `labId: 'lab01'`. Manifest reports `{"id": "Courtside-Vault", "kind": "platform"}`. Its own "lab.config.json missing" warning was dropped (LabStack emits the same one, pointing at `courtside.py init`).
- **Page, renumbered** so stretch sits after core (contract section 2): 0 Start of every sitting, 1 Look at what you built in Lab 0 (read-only tour), 2 Team-scoped access, 3 Office and auditor (was 4), 4 Guardrail (was 5), 5 Heist 1–3, 6 Presigned shortcut (stretch, was 3, ids `x6-`), 7 Heist 4–6 (stretch, ids `x7-`), 8 Wrap up. Referee titles, `lab01.py` and the door handlers' docstrings follow the new numbers.
- Part 0 links to Lab 0 `#part-0` / `#part-1`; no step wording depended on. Part 1 uses only `describe`/`list`/`get` (Organizations, `list-permission-sets-provisioned-to-account`, the `OrganizationAccountAccessRole` and `AWSReservedSSO_*` trust policies).
- Every `aws` command names `--profile`; every CDK command names `Courtside-Vault` and `--profile sandbox`. Variables come from `eval "$(python tools/lab01.py env)"` or are re-derived per block; no multi-value variables, no `#` in code blocks, every `--query` quoted.
- Verification callout replaced word for word; two-line cost callout; figure redrawn (Lab 0 platform plain, management account + SCP added, vault accent).
- **Wrap up**: removes only the level-6 vault guard SCP (exercise; invisible from inside the sandbox; catch-up never creates it, so keeping it would make platforms diverge). Keeps the vault and the Region guardrail. `cdk destroy` step removed.
- **`tools/lab01.py`**: `env` (config only), `check all` (referee `check vault/office/auditor/guardrail` + `heist 1/2/3`), `catchup` (referee seed; says the Region guardrail is not applied and why that is safe), `cleanup` (removes a stray `heist-backdoor` inline policy; `courtside.py teardown` calls every lab tool's `cleanup`, so it had to exist).
- **`tests/lab01/test_lab01.py`**: 22 tests (parser, env, check-all ordering, summary, catchup, cleanup with Stubber, referee `assume`/`attempt`/`ask_door` with Stubber, scoreboard and report logic, policy worked answers, names shared between referee and stack).

## Template diff (clean and solutions variants, before vs after)
Same 24 logical ids, same properties, same description, outputs, parameters and rules. Only two kinds of difference:
1. `Metadata.aws:cdk:path` prefix `Lab01-PlaybookVault/` → `Courtside-Vault/` (every resource): the construct path follows the stack id.
2. `Tags` gain `billing=always-on` and `lab=lab01` on every taggable resource (bucket, 2 tables, 13 roles, log group, function). Bucket policy, managed policy (boundary), custom resource and its provider role were untagged before and still are. Role tags become principal tags; neither new key collides with `team`, and `aws:TagKeys` only sees request tags, so no condition changes meaning.

## Core time (165 min)
Part 0 5 · Part 1 15 · Part 2 55 (deploy 2–4 min + 4 fix/redeploy loops) · Part 3 35 · Part 4 20 · Part 5 25 · Wrap up 10. Stretch: Part 6 30, Part 7 45.

## Fixed beyond the conversion (from the walk-through and 7 doc lookups)
- SCPs may already be enabled (Organizations docs: console-created orgs enable SCPs and attach a default deny policy). `enable-policy-type` would then fail with `PolicyTypeAlreadyEnabledException`; Part 4 now checks `list-roots` first and polls until `ENABLED` (the call is asynchronous).
- `create-policy` reruns fail with `DuplicatePolicyException`; create and id lookup are now separate, so a new terminal or rerun is never a dead end.
- Auditor by-hand assume-role: needed `$SANDBOX_ID` that no longer existed on the page; now from `lab01.py env`, uses `--profile default`, and prints only ARN and expiry, not secrets.
- SCP propagation is eventually consistent (docs give no figure): page and referee hint say wait a minute and rerun.
- Part 2 steps 4–6 said "deploy and check" without commands; added.
- Confirmed in docs: `sts:TagSession` must be allowed by the role's trust policy; policy variables are valid in the resource part of an ARN; `aws:PrincipalArn` holds the role ARN for sessions; session tags are not passed along a role chain unless transitive (level 3 relies on role tags, which do apply).

## Cannot be known without deploying
Exact error texts (TagSession, EC2 SCP deny), `AWSReservedSSO` role path and trust actions, `ready`/`status` states (CREATE vs UPDATE_COMPLETE), SCP propagation time, whether CloudFormation can delete a role carrying an out-of-band inline policy (hence `cleanup`).

## Not changed, for the coordinator
- `site/modules/01-iam/index.html` still says "5 hours", "Lab parts 0–2: sandbox account" and "Part 0 installs everything": outside my paths (no stack name in it). Needs the new numbering and 2 h 45.
- `tools/courtside.py:223` comment says "Lab 1, Part 4" for the auditor; it is now Part 3.
- Vault bucket is `playbook-vault-…`, not `courtside-` prefixed (contract 5); renaming would replace the bucket, so left as is.
- Lambda code stays in `src/lambdas/locker_room_door*` (not `src/lab01/`), built with `lambda.Function` rather than `labFunction`, to keep the template identical.
- No checker false positives.
