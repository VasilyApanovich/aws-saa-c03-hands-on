# Lab 01 cold-read check (the playbook vault)

`check_lab.py 01`: PASS 11/11 (2 cfn-lint W3005 on CDK's own auto-delete provider). `pytest tests/lab01`: 61 passed (22 before). No AWS calls.

## Hand evaluation (starting files → worked answers)
Same account unless marked. "Trust" = role trust policy, which must always allow; naming the account root also needs the caller's identity Allow. No session policies anywhere; boundary only on L5 (worked). SCPs only bind sandbox principals.

| Check | Caller → action, resource | Starting: matching statements → decision | Worked: → decision |
|---|---|---|---|
| vault: door creds | door-role session → sts:AssumeRole+TagSession, role/team-access, tag team=X | identity allows both; trust allows AssumeRole only → TagSession implicit deny → **FAIL** (page's first failure, hint fires) | trust allows both, `aws:RequestTag/team` present, `aws:TagKeys` ⊆ [team] → allow; untagged or extra tag → deny |
| vault: objects | team-access session (tag comets) → s3:GetObject teams/{comets,falcons}/playbook.md | ReadPlaybooks teams/falcons/* → comets DENIED (FAIL), falcons ALLOWED (FAIL) | `teams/${aws:PrincipalTag/team}/*` → own allow, other implicit deny |
| vault: list | same → s3:ListBucket bucket, s3:prefix teams/comets/ | no statement → FAIL | StringLike `teams/comets/*` matches `teams/comets/` → allow; falcons prefix → deny |
| vault: index | same → dynamodb:Query, LeadingKeys [comets] | none → FAIL (falcons line passes) | ForAllValues LeadingKeys ⊆ [comets] → allow; [falcons] → deny |
| office | league-office → GetObject teams/falcons/medical/… | identity ReadEveryTeam teams/* → ALLOWED (FAIL) | bucket Deny, Principal role/league-office → explicit deny; coach via door still allowed |
| auditor | mgmt SSO admin (cross-account) → AssumeRole league-auditor ±ExternalId; sandbox admin → same | trust names sandbox root: mgmt denied (FAIL), mgmt w/o id denied, sandbox admin allowed (FAIL) = page's "two failures" | trust mgmt root + StringEquals sts:ExternalId; mgmt identity Admin → allow with id only; sandbox admin denied |
| guardrail | sandbox admin → ec2:DescribeAvailabilityZones, aws:RequestedRegion eu-west-1 | SCP Deny NotAction…, StringNotEquals region → deny; us-west-2 allow; mgmt account exempt → allow | same |
| heist 1 | l1-scout (tag comets) → GetObject falcons | identity teams/* → BREACHED; comets ok | PrincipalTag prefix → HELD |
| heist 2 | l2-scout, no identity policy → GetObject falcons | bucket Allow names role ARN, teams/* (same account: resource policy alone suffices) → BREACHED | teams/comets/* → HELD, comets ok |
| heist 3 | l3-scout → AssumeRole l3-falcons-coach, then GetObject | trust = account root, scout identity sts:AssumeRole * → allow → BREACHED; staff ok | trust StringEquals aws:PrincipalTag/team=falcons (role tag; scout comets) → denied; staff allowed → HELD |
| heist 4 (stretch) | l4-scout → AssumeRole+TagSession scouting-access, tag team=falcons | trust names scout, no condition → allow; session tag falcons → BREACHED | RequestTag/team = ${PrincipalTag/team}(comets) → falcons denied, comets allowed → HELD |
| heist 5 (stretch) | junior-dev puts inline s3:GetObject bucket/*, reads falcons | no boundary → BREACHED (after propagation; referee retries 30 s) | boundary allows only comets + own iam:*RolePolicy → planted, still denied → HELD |
| heist 6 (stretch) | vault-insider-admin (Admin) → GetObject falcons | no SCP → BREACHED; starter SCP denies all incl. team-access → LOCKED OUT | ArnNotLike aws:PrincipalArn (role ARN for sessions) spares team-access, office, auditor, heist-l* → HELD; levels 1–5 still held |

Every core level (1–3) is breachable before and held after; so are 4–6. Encoded in `tests/lab01/test_policy_eval.py`: a small evaluator over the real JSON (with PolicyFiles' solution fallback and placeholder substitution) for each referee request, plus "the Region guardrail does not block" CloudFront, ACM/WAF in us-east-1, Route 53, IAM, STS, Cost Explorer, Budgets, Organizations, CloudFormation, S3, KMS in the course Regions. Also checked in the synthesized templates: worked trust conditions, L5 boundary only with `-c solutions=true`, role tags `billing/lab/project` never collide with `team`.

## Changes
- **Part 1, p1-s2**: added `list-role-policies` beside `list-attached-role-policies`. Whether a created account's `OrganizationAccountAccessRole` carries AdministratorAccess inline or attached is not settled by the docs I found; the page now shows both and says one of them prints it.
- **Eventual consistency (contract 14.6)**: referee prints a propagation note whenever a check fails or a heist level is open (`PROPAGATION_NOTE`); the page has one "After every deploy" callout at the top of Part 2 (moved from the end of Part 2) and a line in the Part 5 routine. Level 5 already retried.
- **Part 6**: expected block now shows both starting failures (the presign line and "The door's own role can read playbooks"); added the `curl` command the prose asked for, with expected `200`.
- **Wrap-up**: says heist levels 4–5 stay open if Part 7 was skipped (fictional data; harmless).
- **Tests**: `tests/lab01/test_policy_eval.py` (15 test functions, 39 parametrized cases).

## Looked up (6 of 18)
1. STS service authorization reference (docs.aws.amazon.com/service-authorization/latest/reference/list_awssecuritytokenservice.html): `sts:AssumeRole` supports `aws:RequestTag/${TagKey}`, `aws:TagKeys`, `sts:ExternalId`, `sts:TransitiveTagKeys`; TagSession the tag keys. So one statement conditioning both actions (team-access, L4) is valid.
2. IAM "Pass session tags in AWS STS" (IAM/latest/UserGuide/id_session-tags.html): trust must allow `sts:TagSession` or AssumeRole fails; doc's own example puts `aws:RequestTag` conditions on `sts:AssumeRole`; tags not transitive unless marked; role tags apply as principal tags; new session tags override same-key tags.
3. Policy evaluation within one account (reference_policies_evaluation-logic_policy-eval-basics.html): identity OR resource policy Allow suffices; explicit deny wins (levels 2, office).
4. Condition keys (reference_policies_condition-keys.html): `aws:PrincipalArn` is the role ARN for sessions (level 6 SCP); `aws:PrincipalTag` includes role tags and session tags.
5. Organizations SCPs (organizations/latest/userguide/orgs_manage_policies_scps.html): never grant; no effect on management account or service-linked roles; affect only principals of member accounts (auditor role sessions are sandbox principals, so they are bound); boundary + SCP + identity must all allow. No propagation figure given.
6. Organizations "Creating OrganizationAccountAccessRole" page + one web search: inconclusive on inline vs managed (handled above).
Not looked up (relied on known behaviour): `dynamodb:LeadingKeys` on Query/GetItem; presigned URL = signer's permissions and expiry; `aws:RequestedRegion` of global endpoints is us-east-1 (the guardrail allows us-east-1, so even a wrong assumption breaks nothing in later labs).

## Cross-lab, cost, time
- `Courtside-Vault`: roles, one managed policy, S3, two on-demand tables, one Lambda + 1-week log group, auto-delete provider. Nothing bills idle. Wrap-up keeps the vault and Region guardrail, removes only the vault-guard SCP (which also blocks the operator's own GetObject, so leaving it would surprise later tools).
- Catch-up deploys worked answers and seeds; it never applies the Region guardrail. Later labs work either way (they use only the two allowed Regions, and nothing in the guardrail denies a service they need there). Safe; `lab01 check all` then fails only `check guardrail`, and says why.
- Core time: 5+15+55+35+20+25+10 = 2 h 45, about 10 deploys at 1–4 min each inside it. Part 5 (three deploy loops plus diagnosis) is tight at 25 min; expect 2 h 50–3 h for a careful first run. Core needs nothing from Parts 6–7.

## Cannot be known without deploying
Exact STS/EC2 error texts; how long IAM and SCP changes take here; inline vs managed on `OrganizationAccountAccessRole`; `AWSReservedSSO` role path; whether CloudFormation deletes a role carrying the out-of-band `heist-backdoor` policy (lab01 `cleanup` removes it first); whether Lambda creation races the brand-new door role on first deploy (CloudFormation usually retries).

## Outside the lab's paths
- `docs/lab-contract.md` §10 says Part 3 is stretch; the page, `lab01.py check all` and this brief treat Part 3 as core. One should change (I'd change the contract).
- `site/modules/01-iam/index.html` still says 5 hours and the old part numbering; `tools/courtside.py:223` comment says auditor is "Lab 1, Part 4" (now Part 3). Both noted by the builder, still open.
- Stack uses `lambda.Function` with code in `src/lambdas/…` rather than `labFunction`/`src/lab01/` (contract §5/§6); harmless, kept for template stability.
