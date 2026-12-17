# Lab 06 build note: the game-film archive

## What was built
- **Platform, us-west-2: `Courtside-Film`** (`infra/lib/lab06/film-stack.ts`): archive bucket `courtside-film-<acct>-us-west-2` (versioned, SSE-S3, BPA, enforce SSL, autoDeleteObjects), lifecycle loaded from `infra/policies/lab06/film-lifecycle.json` (S3 API dialect, translated by `lifecycle.ts`, so rules live in the template and no later deploy can drop them); L1 replication config (`film/` → computed replica ARN, delete-marker replication off) with role `courtside-film-replication` from `replication-role.{trust,permissions}.json`; Batch Replication role (stretch); contracts bucket with Object Lock, GOVERNANCE 1 day, no autoDelete; table `courtside-film-index`; `courtside-film-indexer` (S3 created/removed events on `film/`, recomputes state from ListObjectVersions); `courtside-film-api` behind `GET /api/film`. Publishes `film/bucket`, `film/index-table`; reads `api/id`, `api/url`.
- **Platform, us-east-1: `Courtside-FilmReplica`**: replica bucket with a fixed name. `Courtside-Film` has `addStackDependency` on it (deploy order only; no cross-Region values).
- No session stacks, no `-c fault=` variants (`faults = []`). Breaks: starter replication policy (core), Object Lock from the CLI (core), `lab06.py break silent-indexer` (stretch; S3 refuses to save a notification it cannot deliver).
- `tools/lab06.py`: env, upload, versions, check (index|lifecycle|versions|replication|lock|all), break/restore silent-indexer, catchup, cleanup. Tests: `tests/lab06/test_lab06.py` (14, Stubber for cleanup, restore, indexer).
- Panel `src/web/panels/film.js`, fixtures `src/web/dev-fixtures/film/` (generated from the tool's own sizes and keys).

## Time (core, on paper)
Part 0 5 · Part 1 25 (two deploys ~5 min) · Part 2 20 · Part 3 15 · Part 4 25 · Part 5 20 · Wrap up 10 = **2 h**. Stretch: storage classes, silent indexer, presigned URLs, Batch Replication.

## Decisions
- Lifecycle as a file the stack loads, written in the CLI/exam JSON. Applied with the CLI it could be overwritten by any later deploy; in the template it is re-applied by every deploy and `catchup` gets it from `-c solutions=true`.
- Replication break = destination statement missing from the starter role. Replication is on from Part 1, so Part 1's uploads go FAILED; Part 4 fixes the role and writes new versions (`upload --force`), since FAILED is final. The old FAILED versions motivate Stretch X4.
- Stand-in films are 160-320 KB because Lifecycle skips objects under 128 KB by default.
- `catchup`: restore indexer permission, unhide/upload the six default films, re-upload films whose newest version is not replicated, release legal holds. Later labs rely only on Lab 9's stretch (re-encrypt archive, replication working).
- `cleanup` (run by `courtside.py teardown`): releases legal holds, empties the contracts bucket with `BypassGovernanceRetention`. CDK's auto-delete handler does not send the bypass (checked in the installed handler source), so the contracts bucket has no autoDelete.

## Idle cost
Megabytes of S3 in two Regions, a dozen DynamoDB items: cents a month. No prices quoted on the page (not checked this session). Lambda, route, roles: nothing idle. Billing check passes.

## Confirmed in docs this session
Replication status values (PENDING/COMPLETED/FAILED/REPLICA), FAILED not retried, causes of FAILED, Lifecycle blocks PENDING/FAILED objects; replication role actions; Batch Replication role; Object Lock: version delete 403, simple delete adds marker, bypass permission + header, console sends header by default, legal hold independent; Lifecycle: 128 KB default minimum (Sept 2024), min-duration rule within one rule, Glacier 90/180-day minimums, asynchronous transitions.

## Not confirmed (page states these)
- That PutBucketReplication rejects a missing/unversioned destination at configuration time (page says "S3 checks the configuration… does not test the role"). Believed true.
- Exact AccessDenied message text for Object Lock deletes (page says "mentions Object Lock").
- That S3 refuses to save a notification to a function it may not invoke (basis for "no deploy can produce" the silent indexer).
- `aws s3 cp` output line, CDK output ordering in expected blocks, and whether S3 returns the CFN `Prefix` as `Filter.Prefix` (the check handles both).
- Standard-IA 30-day-after-creation rule (well known; the doc page fetched only covered the min-duration rule). Presigned URL dying with the SSO session credentials.

## Deploy-time risks
- Brand-new replication role used immediately by S3; first objects could fail for propagation as well as for the missing statement (harmless here: Part 4 rewrites them).
- CloudFormation accepting `ExpiredObjectDeleteMarker` together with `NoncurrentVersionExpiration` in one rule (S3 allows it; CFN mapping unverified).
- `check replication` waits up to 120 s; cross-Region replication of 250 KB objects is usually much faster but not guaranteed.
- `break silent-indexer` removes the CDK-managed Lambda permission; restore re-adds it with the same Sid (stored in a function tag). If the learner adds their own Sid instead, the stack's delete of the original statement must tolerate "not found".
- Contracts left under retention block `cdk destroy` unless `lab06.py cleanup` runs first (teardown does).

## Checker
`python tools/check_lab.py 06` passes. Warnings: five `aws s3 cp` lines whose local file is created by `printf` in the same block (the CLI stops on the missing path in the sandbox; false positive), and cfn-lint W3005 on CDK-generated DependsOn. I switched `s3api put-object --body` to `s3 cp` because the checker fails (not warns) on a missing `--body` file.

## Foundation requests
None required. Nice to have: `PolicyFiles` support for non-policy JSON (lifecycle), so `lifecycle.ts` would not need its own starter/solution resolver.
