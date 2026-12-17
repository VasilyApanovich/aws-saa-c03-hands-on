# Lab 09 cold-read check · Lock down the scouting vault

## Verdict
Followable after the fixes below. Before them, the Part 1 TLS check could pass with no TLS-deny statement, the wrap-up could leave `Session-Detectors` in `DELETE_FAILED`, and `check detectors` failed for ever on an account with EBS encryption by default. `check_lab.py 09`: 11/11 pass, 6 warnings (CDK's own W3005 ×3, the KMS key's fee, two `$((…))` CLI placeholders; I confirmed offline with a Stubber that epoch-second strings are valid `TimeWindow` values). `pytest tests/lab09`: 16 pass (4 new).

## The eight questions
1. **In place?** Yes. Part 0 checks Labs 0–8. Part 2 needs the management sign-in; one `aws sso login` covers both profiles. Every variable now comes from an `eval` in the same part (I added it to p4-s4 and X4).
2. **Names?** Stacks, outputs, subcommands and files exist. The tool reads `league/secret-arn`, `league/cluster-arn` and `league/database` (Lab 7 publishes all three) and `film/bucket` (Lab 6). The cluster id `courtside-league` is hard-coded and matches Lab 7's `LEAGUE_CLUSTER_ID`.
3. **Commands match the code?** Yes after the fixes. Policy evaluation for the cross-account read:
   - Caller: the AdministratorAccess identity policy allows everything. No SCP applies, because the management account is exempt and SCPs never govern another account's principals.
   - Bucket policy: allows the management root `s3:ListBucket` (prefix `reports/*`) and `s3:GetObject`.
   - Key policy, before the fix: only the sandbox root, so the read is denied.
   - After the worked answer: the management root gets `kms:Decrypt` with `kms:ViaService = s3.us-west-2.amazonaws.com`, which is correct for S3 in us-west-2.
   - The Lab 1 region guard allows us-west-2 and IAM, so GuardDuty, Config and KMS are unaffected.
   - The WAF association ARN `arn:aws:apigateway:us-west-2::/restapis/<id>/stages/prod` references the Stage, so the dependency is implicit.
   - The Config recorder (EBS volumes only, `AWS_ConfigRole`), channel and rules are well formed. The Guard text `configuration.encrypted == true` matches the CI's camelCase shape (AWS's own Guard example uses `configuration.volumeType`).
4. **AWS facts checked:**
   - WAF rate-based rules: limit 10–2 billion; windows 60/120/300/600 s; re-evaluated about every 10 s; a change takes about 30 s to apply.
   - The `rotate-master-user-password` command requires `--apply-immediately`.
   - `ENCRYPTED_VOLUMES` checks attached volumes only.
   - Config cannot delete the last delivery channel while a recorder is running.
   - With EBS encryption by default on, no unencrypted volume can be created.
   - GuardDuty: 30-day trial, and the default protection plans share it.
   - `WAF_FILTERED` defaults to 403.
   - Prices: KMS, WAF and Config (below).
5. **Breaks:** an empty key-policy file gives a KMS-flavoured AccessDenied, and the worked answer cures it. An empty rule file lets 300/300 requests through; 100 per 60 s by IP blocks a 5 rps burst within about 20–50 s and lets go within about 1 min. Both proofs (`check crossaccount`, `burst` plus `check waf`) are real calls.
6. **Billing:** the only platform resource that bills is the KMS key ($1/month). Wrap up deletes the volume and the detector (or the learner chooses to keep it, and `status` lists it under monthly fees, which does not fail), stops the recorder, and destroys both session stacks.
7. **catchup:** rewrites the reports and puts the film archive back on SSE-S3 only if it is not already (it looks first). The key statement comes from the solutions deploy. No later lab relies on anything else here.
8. **Two hours?** No. About 2½ h honestly (table below). I moved WAF sampled requests to stretch X4 and set the chip to "About 2½ hours". Everything left in core is named by the contract's scope.

## Fixed
1. **The Part 1 TLS check could pass falsely.** It probed `head_object` over HTTP, but S3 itself refuses non-TLS GET/PUT of SSE-KMS objects. It now lists `reports/` over HTTP, which only the bucket policy refuses. The page explains why. Test added.
2. **The `Session-Detectors` destroy could stick in `DELETE_FAILED`.** CloudFormation deletes the channel before the recorder, which is still running. Added `lab09.py detectors off` (stops the recorder), run in Part 6 before the destroy and by `cleanup`. Test added.
3. **EBS encryption by default.** `volume create` no longer asks for `Encrypted=False` when the setting is on. `check detectors` then expects COMPLIANT instead of failing for ever. The page says so. Test added.
4. **Key-policy lockout guard.** Synth refuses any statement in `scouting-key-policy.json` whose Effect is not Allow. CDK's root `kms:*` statement is always kept, because learner statements are added to it.
5. **WAF rule file validated at synth.** The stack now catches unknown or camelCase keys, missing required keys, a limit under 10 and an invalid window, with a message naming the rule, instead of a CloudFormation rollback a few minutes in.
6. **`stages --until-done`** now says so and exits 1 on timeout. Before, it returned silently.
7. **`burst`'s "no 403" message** now tells the learner to wait about 30 s for a new rule.
8. **Page wording:**
   - The p2-s1 expected block gives both plausible KMS wordings.
   - The claim that rotation wakes the cluster is marked inferred.
   - `sync` is called strong evidence, not proof, because old connections survive a password change.
   - The managed rule may show `NOT_APPLICABLE`.
   - The X1 replication status is hedged.
   - `HTTP/<1.1 or 2> 403`, and the body is marked unconfirmed.
   - `--max-items 50` on `list-findings`.
   - Config prices added.
   - `check all` needs both sign-ins.
   - A `WAFUnavailableEntityException` retry note.

## Unverifiable without deploying
- The exact S3/KMS AccessDenied text.
- Whether `--rotate-master-user-password` resumes a paused instance, and how long rotation takes.
- The `RotationEnabled`/schedule of the RDS-managed secret (I believe 7 days by default; not looked up).
- The `{"message":"Forbidden"}` body.
- How the Guard rule treats a `ResourceDeleted` CI.
- The managed rule's result for an unattached volume (no row or `NOT_APPLICABLE`).
- The replication status of an out-of-scope SSE-KMS version.
- GuardDuty post-trial cost and the sample findings' severities.
- Whether CloudFormation's channel handler would have stopped the recorder anyway (`detectors off` is harmless if so).

## Likeliest first-deploy failure
`Session-Waf`: `AclOnStage` fails with `WAFUnavailableEntityException` when the association races stage creation. The page now says to rerun the deploy. Next likeliest: Config delivery-channel validation of the bucket and role (`InsufficientDeliveryPolicyException`).


## Timing (core)
| Part | Min | Main waits |
|---|---|---|
| 0 | 5 | |
| 1 vault | 20 | Scouting create 2–3 |
| 2 cross-account | 25 | key-policy deploy ~1–2 |
| 3 rotation | 25 | wake plus rotation, a few min (unknown) |
| 4 WAF | 25 | 2 deploys ~2 each, bursts 1 + 2, unblock ~1 |
| 5 GuardDuty + Config | 30 | deploy 3, Config evaluation 3–10 |
| 6 wrap-up | 15 | 2 destroys, `check all` wakes Aurora |
| **Total** | **≈145** | chip "About 2½ hours"; X4 (sampled requests) moved to stretch |

## Cost (checked this session)
- **Idle:** KMS key $1/month, prorated hourly. Each of the first two rotations adds $1, so up to $3/month. A key pending deletion is not billed. Plus cents of S3. The Lab 7 secret's fee is Lab 7's.
- **Session, per hour:**
  - WAF: $5/ACL plus $1/rule per month, prorated hourly, so about $0.01/h, plus $0.60 per million requests.
  - Config: $0.003 per continuous CI and $0.001 per rule evaluation, a few cents per sitting.
  - The 1 GiB gp3 volume costs fractions of a cent.
  - GuardDuty is free during the 30-day trial.
  - In total, about 1–2 cents an hour.

## Shared code (not edited)
- `courtside.py off`/`teardown` destroy `Session-Detectors` without stopping its recorder first, so the same `DELETE_FAILED` can happen there. Run `lab09.py detectors off` (or `cleanup`) before, or teach `off` a per-lab pre-destroy hook.
- `labkit.attempt` drops the error message (the author's own `try_call` works around it).
