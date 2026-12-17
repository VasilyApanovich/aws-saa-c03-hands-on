# Lab 04 build note: one stats API, three ways to run it

## What was built
- Platform `Courtside-Stats` (`infra/lib/lab04/stats-stack.ts`): `courtside-stats` from `src/stats_api` via `labFunction` (Python 3.13, ARM64, 512 MB, 10 s, `PATH_PREFIX=/api`), `currentVersion` + alias `live`; routes `GET /api/stats`, `GET /api/stats/{team}`, `GET /api/whoami` on the shared API via `importPlatformApi` + `addApiRoute`, all on the alias. Reads `api/id`, `api/url`.
- Platform `Courtside-Image` (`image-stack.ts`): ECR `courtside-stats` (scan on push, mutable tags, lifecycle: untagged 1 day, keep 5), CodeBuild `courtside-stats-image` (S3 source = `StatsApiCode` asset, ARM AL2023 standard 3.0, SMALL, privileged; pushes `latest` and `build-<n>`), one-week log group. Publishes `image/repo-name`, `image/repo-uri`.
- Session `Session-Fargate` (`fargate-stack.ts`): cluster, ARM64 task def (0.5 vCPU / 1 GB), named execution role (only the AWS managed execution policy grants ECR pull; image by URI so CDK adds none) and task role (GetItem on `scores/table` only), service of 2 in the arena public subnets with public IPs, task SG admits only the ALB SG, circuit breaker with rollback, request-count target tracking 2-4. Reads `network/*` (importArena), `image/repo-uri`, `scores/table`.
- Session `Session-NoWayOut` (stretch, `no-way-out-stack.ts`): own isolated VPC + in-VPC probe (`src/lab04/vpc_probe`); fault `no-dynamodb-endpoint` omits the gateway endpoint.
- `tools/lab04.py`: env, check stats|image|fargate|concurrency|all, build, load (baseline + spike via `run_load`; spike capped at 80% of the `$default` stage rate limit), break/restore pull-permission|throttle, catchup. `tests/lab04` (12 Stubber tests). Panel `src/web/panels/stats.js` + fixtures generated from the real app.

## Time (core path, about 2 h 10)
Part 0 5 · Part 1 25 (deploy 2) · Part 2 20 (deploy 2, build 3-5) · Part 3 20 (deploy 6-8) · Part 4 25 · Part 5 25 · Part 6 10. Stretch: provisioned concurrency, no-way-out VPC, three-way with `Session-Fleet`.

## Idle cost
Courtside-Stats: nothing (per-request billing). Courtside-Image: nothing for the project, cents/month image storage (~50-60 MB images, max 5 kept). No prices quoted on the page; cost model given as formulas.

## Facts stated but not confirmed by deploying
- HTTP API status code for a throttled Lambda: not found in docs; the page avoids naming it and uses the `Throttles` metric as proof.
- The exact stopped-task reason text for a missing execution policy (page says it begins with `ResourceInitializationError` or `CannotPullContainerError` and mentions ECR / access denied).
- That CloudFormation fails promptly when the circuit breaker marks the first deployment FAILED (docs say a first deployment with no COMPLETED one "stalls"); the page gates the deploy on the image existing, so this should not be reached.
- `delete-function-concurrency` succeeding when nothing is reserved (catchup and `restore` rely on it).
- Image size (~50-60 MB) and Init Duration range are estimates (page shows placeholders for the latter).
Confirmed in docs this session: reserve up to unreserved minus 100; reserved 0 throttles; circuit breaker threshold = 50% of desired, min 3; ARM_CONTAINER supports BUILD_GENERAL1_SMALL.

## Deploy-time risks
- Lab 0's stage throttle is unknown. `load` caps the spike under it; if the rate limit is very low (under ~6 req/s) the low-quota throttle break may not exceed 10 concurrent.
- Low-quota accounts: `break throttle` changes nothing by design; whether AWS would also refuse reserved concurrency 0 there was not tested.
- Pull-permission break relies on IAM propagation and on ECS retry back-off; restore force-deploys and waits up to 7 min.
- Fargate ARM64 + new-account Fargate vCPU quota (needs at most 2 vCPU).
- `labFunction` zips all of `src/stats_api` (Dockerfile, README, `__pycache__`): harmless, but a local `__pycache__` change publishes a new version on the next deploy.
- Logs Insights field `@initDuration` assumed discovered for Lambda REPORT lines.

## Checker
`check_lab.py 04`: all 10 checks pass. Warnings: three CLI commands use `$(date …)` values (cannot be checked); cfn-lint W2001 unused private-subnet/route-table parameters come from the shared `importArena`, W3010 AZs are fixed by `LabStack`.

## Foundation requests
- `labFunction` could accept `exclude` (to drop `__pycache__` from the stats_api zip).
- `importArena` could create only the parameters a stack uses (removes the W2001 warnings).
- Lab 0 should publish (or document) its stage throttle so Lab 4's spike can be sized against it.
