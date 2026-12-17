# Lab 06 cold-read check: the game-film archive

Verdict: followable end to end by a careful learner, after the fixes below. Not deployed; nothing here called AWS.

## What I verified and how
- `check_lab.py 06` passes (before and after my changes). Its warnings are false positives: five `aws s3 cp` of files the same block creates with `printf`, and cfn-lint W3005 on CDK-generated DependsOn.
- Read the synthesized templates (clean and solutions, both Regions): versioning on both buckets, V2 replication rule (Filter, Priority, DeleteMarkerReplication Disabled) to the computed replica ARN, Object Lock GOVERNANCE 1 day, notification custom resource depends on the Lambda permission, route permission scoped to `/api/film`. Billing guard: nothing idle-billed.
- Ran `lifecycle.ts` with the repo's tsx against 15 learner variations (prefix, tag, `And`, noncurrent transitions, `NewerNoncurrentVersions`, abort MPU, delete-marker cleanup, unknown keys, quoted numbers). Results below.
- Walked every step against `tools/lab06.py`, both handlers, labkit and the botocore S3 model: key names and casing in every expected block (`DeleteMarker`/`VersionId` from DeleteObject, `ReplicationStatus` enum incl. `COMPLETED` and `REPLICA`, `ObjectLockConfiguration.Rule.DefaultRetention`, `Retention.RetainUntilDate`, `LegalHold.Status`, `TransitionDefaultMinimumObjectSize` in GetBucketLifecycleConfiguration output, s3control `Complete` status). All match.
- Panel: `webdev.py --port 8772` served `/` (200), `/panels/film.js` (200) and `/api/film`; fixture shape equals `film_api.films_from` (`films`, `count`, `hidden`; nine fields per film) and the sizes/teams match `gamesim` and `film_size`. A delete marker hides the film and the footer counts it. Server stopped.

## Changes
1. `infra/lib/lab06/lifecycle.ts`: the translator silently mistranslated valid or invalid input. Fixed: `Filter.Tag` and `And.Tags` now translate to `TagFilters` (were refused); a Filter with two conditions outside `And` and a rule with both top-level `Prefix` and `Filter` now fail (the second silently lost a prefix); `"ExpiredObjectDeleteMarker": "true"` became `false` and quoted numbers became `null`, now both fail with "without quotes"; added S3's save-time rules: IA no sooner than 30 days for noncurrent transitions too, waterfall order (incl. no ONEZONE_IA to GLACIER_IR), each class's minimum storage duration between steps of one rule (IA 30, Glacier IR/Flexible 90, Deep Archive 180), no delete-marker cleanup or MPU abort with a tag filter, `Expiration.Days` at least 1.
2. `tests/lab06/`: `lifecycle_driver.ts` plus three tests (accepted variations translate to the right CloudFormation; refused ones fail with a helpful message; both lifecycle files translate) and a catch-up classification test. 18 pass.
3. `tools/lab06.py catchup`: it uploaded right after the deploy that creates or fixes the replication role, counted PENDING as fine, and never looked again, so a propagation FAILED would leave `check all` failing. It now waits for the newest versions to settle and rewrites FAILED ones after a 20 s pause, at most twice (contract 14.5/14.6).
4. `infra/lib/lab06/replica-stack.ts`: lifecycle rules are not replicated, so the replica kept every version forever. Added noncurrent expiration (30 days) and expired-marker cleanup.
5. Page: the "Rule to keep" now says what the translator refuses; Part 4 says "every film" has 2 versions (all six get `--force`) and what to do if the first rewrite still fails from IAM propagation; cost callout and wrap-up give the real scale (about 3 MB per version set, in two Regions: well under a cent a month) and the replica's own rule; X2 answer warns that S3 validates every destination on each save, so a notification change deployed while broken fails; both worked answers now tell the learner to copy them into their own file or use `courtside.py solutions 06 on` (contract 14.10).

## Looked up (docs.aws.amazon.com)
- Replication troubleshooting (`replication-troubleshoot.html`): FAILED needs Batch Replication or re-upload; status via HeadObject.
- Replication permissions (`setting-repl-config-perm-overview.html`): role trust and both halves of the policy match the starter + worked answer; the batchoperations trust is only needed when the same role runs the job.
- Batch Replication role (`s3-batch-replication-policies.html`): with a generated manifest, `s3:InitiateReplication`, `GetReplicationConfiguration`, `PutInventoryConfiguration`; trust `batchoperations.s3.amazonaws.com`. Matches.
- Lifecycle examples and transition constraints: one rule may combine `NoncurrentVersionExpiration` with `ExpiredObjectDeleteMarker` (official example); no delete-marker cleanup or MPU abort with tag filters; `And` needed to combine; waterfall; 128 KB default; minimum durations; PENDING/FAILED objects are not transitioned or expired (also `replication-status.html`).
- Object Lock (`object-lock.html`): versioned delete of a locked version is 403 AccessDenied, plain delete adds a marker; bypass needs permission plus header; console sends it; legal holds independent; compliance only ends with the account.
- S3 notification validation (re:Post knowledge center via search): S3 tests every destination when the configuration is saved ("Unable to validate the following destination configurations").

## Cannot be known without deploying
- Whether PutBucketReplication refuses a missing or unversioned destination (the error-code page did not render). The deploy order is right either way; only the page's "S3 checks the configuration" claim is unproven.
- The exact AccessDenied message text for the locked delete; whether CloudFormation stores `Prefix` as `Filter.Prefix` (the check reads both); whether S3 uses the fixed role within the 20 s sleep; that the CDK auto-delete handlers and `enforceSSL` bucket policies do not interfere with replication or teardown.
- Timing: two first deploys about 6 to 8 minutes; core path about 2 h 10 with reading.

## Contract section 14 (items 9 to 11) and outside the lab's paths
- 9: `GET /api/film` scans a dozen-item on-demand table behind the throttled shared API: a stored snapshot, no idle-billed backend.
- 11: checks use `labkit.api_url` and assert nothing about absence. Caveat: Lab 9's stretch re-encrypts the archive with KMS; until its replication rule is updated, `lab06.py check all` fails on replication. Lab 9's page should say so.
- No defects found in shared code. `tools/lab06.py cleanup` plus `labkit.empty_bucket(bypass_governance=True)` is correct for the contracts bucket.
