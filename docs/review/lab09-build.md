# Lab 09 build note: Lock down the scouting vault

## What was built
- **P `Courtside-Scouting`**: customer managed KMS key (rotation on, alias `alias/courtside-scouting`, 7-day pending window, DESTROY) whose policy is CDK's default plus `infra/policies/lab09/scouting-key-policy.json` (starter `[]`); bucket `courtside-scouting-<acct>-<region>`, SSE-KMS, bucket key, BPA, policy from `scouting-bucket-policy.json` (TLS-only deny; management account `ListBucket` on `reports/` and `GetObject` on `reports/*`). Publishes `lab09/key-arn`, `lab09/scouting-bucket`. Reads no cross-lab parameter.
- **S `Session-Waf`**: REST API `courtside-lab09-corrections` (`GET /corrections`, mock integration, stage `prod` throttled 50/100), REGIONAL web ACL `courtside-corrections`, default Allow, rules copied verbatim from `waf-rules.json` (starter `[]`) via `addPropertyOverride('Rules', …)`.
- **S `Session-Detectors`**: Config recorder `courtside-lab09` (EC2 volumes only), own role (`AWS_ConfigRole`), delivery bucket, managed `ENCRYPTED_VOLUMES` rule and a Guard custom policy rule that checks every volume.
- Worked answers: `infra/policies/lab09-solutions/` (key statement with `kms:ViaService`; rate rule 100 per 60 s by IP, Block).
- `tools/lab09.py` (env, reports, check, stages, burst, detectors preflight, volume, compliance, guardduty, catchup, cleanup); `tests/lab09/` 12 stubbed tests. No routes, no panel.
- No `-c fault=` variants: both core breaks are the empty starter files.

## Core path timing (page says about 2¼ h)
P0 5 · P1 vault 20 (deploy 2–3) · P2 cross-account 25 (two deploys ~1 min each) · P3 rotation 20 (rotation wait unknown, a few min) · P4 WAF 30 (two deploys, 60 s + 120 s bursts, 1–2 min to unblock) · P5 GuardDuty + Config 25 (deploy 2–3, Config evaluation a few min) · P6 wrap-up 15. ≈ 2 h 20. Over the target by ~20 min; nothing obvious to cut that the brief does not require.

## Stretch
X1 film archive under the key (ends by restoring SSE-S3 and proving `lab06.py check all`); X2 CloudTrail Decrypt/GetSecretValue; X3 Security Hub, reading only (its enable/disable and current naming were not looked up).

## Idle cost
Key $1/month, +$1 at first and second rotation (KMS pricing page, checked); pending deletion not billed (checked). WAF $5/ACL + $1/rule per month, hourly prorated, $0.60/M requests (checked). GuardDuty: 30-day trial, $4/M management events, $1/GB flow/DNS first tier (checked); protection-plan prices not checked; page says so and points to the Usage page.

## Not confirmed (stated with hedges or placeholders)
- Exact S3/KMS AccessDenied wording for the cross-account read; page shows only the `kms:Decrypt` part.
- That `modify-db-cluster --rotate-master-user-password` wakes a paused Serverless v2 instance (inferred from "operations that change properties of the cluster resume it") and how long rotation takes; cluster status text during rotation shown as a placeholder. Used RDS's documented path instead of `secretsmanager rotate-secret`; did not confirm whether `rotate-secret` accepts an RDS-managed secret.
- `RotationEnabled`/schedule of an RDS-managed secret (placeholders).
- API Gateway's WAF-blocked body `{"message":"Forbidden"}` (WAF_FILTERED gateway response; from memory).
- The managed `ENCRYPTED_VOLUMES` rule giving no result for an unattached volume (docs: "attached volumes"; NOT_APPLICABLE vs no row not confirmed; the tool treats both as "no result").
- GuardDuty sample finding severities/titles (placeholders); whether a cross-account KMS call is logged in the key owner's trail (X2 asks the learner to find out).
- What replication status an SSE-KMS version gets without `SseKmsEncryptedObjects` (X1 says "read the status").

## Deploy-time risks
- Guard policy text and `CUSTOM_POLICY` source details (schema-valid per cfn-lint; Guard semantics untested). Config delivery with a custom role plus a bucket policy for the service principal.
- `addPropertyOverride('Rules')` passes learner JSON straight to CloudFormation; typos fail the deploy (page says so).
- Account with an existing Config recorder or EBS encryption by default: handled by `detectors preflight` and page branches.
- `check all` needs the management sign-in (`--profile default`) and wakes Aurora once.
- Indexer of Lab 6 has no `kms:Decrypt`; during X1 the SSE-KMS film version may not be indexed (restore writes an SSE-S3 version).

## Checker
`check_lab.py 09`: all pass. Warnings: cfn-lint W3005 from CDK's auto-delete provider (not mine); two "could not check" CLI warnings for `--time-window` built from `$(( … ))` (false positives of the placeholder substitution). An earlier failure was the checker parsing `aws secretsmanager rotate-secret` inside prose `<code>`; reworded rather than a real command.

## Foundation requests
None needed. `labkit.attempt` drops the error message; lab09 has its own `try_call`.

## Lookups
13 (Config managed rule, WAF rate rules, Aurora auto-pause ×2, RDS secret rotation, GuardDuty pricing, cross-account KMS, Guard rule schema, Config recorder CFN, KMS pricing, WAF pricing, botocore shapes).
