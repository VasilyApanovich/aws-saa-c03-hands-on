# Lab 10 build note: game day

## What I built
- **P `Courtside-Ops`** (`infra/lib/lab10/ops-stack.ts`): metric alarms `courtside-ops-api-5xx` (AWS/ApiGateway `5xx`, ApiId from `api/id`), `courtside-ops-function-errors` (account-wide AWS/Lambda `Errors`), `courtside-ops-scoreboard-backlog` (SQS age of oldest message on Lab 5's scoreboard queue); dashboard `courtside-ops` with an alarm-status row that also shows Lab 5's two alarms by ARN. No alarm actions. Reads `api/id` and Lab 5's names (`infra/lib/lab05/names.ts`, imported).
- **S `Session-GameDay`** (`gameday-stack.ts`): Lab 3's `StatsFleet` imported unchanged (`allowScoreWrites`, `forwardMethods` GET/HEAD/PUT, ELB health, min 2 / max 3, ASG `courtside-lab10-gameday`, `HEALTH_DEEP=1` via `extraEnv`), `FleetSsmEndpoints` in AZ a, ALB attribute `zonal_shift.config.enabled`. Faults: `single-az` (core break), `shallow-health` (stretch).
- `tools/lab10.py`: `env`, `check quota|network|gameday|ops|repaired|all`, `drill`, `outage a|b`, `restore az|lying-instance`, `break lying-instance`, `bad-write`, `pitr [--wait]`, `compare`, `repair`, `cleanup`, `catchup`. State of the bad write lives in `/courtside/lab10/bad-write` (made by the tool, deleted by `repair`/`cleanup`). `check repaired`/`check all` compare every final game with `lab00.final_result` (gamesim) and require the copy table gone. No route, no panel, no parameters published.
- `tests/lab10/test_lab10.py` (12 tests), page, this note.

## Design decisions
- AZ loss, core: an "AZ killer" loop (terminate every group instance that appears in AZ a, bounded 30 min) plus the learner's own `update-auto-scaling-group --vpc-zone-identifier "$SUBNET_B"`. Shows that balanced-best-effort keeps launching into an AZ where launches succeed but instances die. Zonal shift is stretch.
- Bad write: swaps the scores of the 3 latest final games (read from the table, so it works whatever Lab 5 played). Repair copies back only items that differ AND whose live `updated_at` is inside the bad write's window, with a condition on `updated_at`; legitimate later writes are left alone.
- Composite alarm is stretch: it is billed hourly and is outside the free allowance (CloudWatch pricing/billing docs). Platform alarm count: Lab 5 two + Lab 10 three = 5 of 10.

## Time
P0 10, P1 15 (deploy 6-8 overlapped with reading), P2 15 (+ 5 min PITR lag and >=20 min restore, overlapped with P3/P4), P3 20, P4 20 (includes a ~3 min fault deploy and ~5 min rebalance; tight), P5 10, P6 10, P7 15, P9 10 = about 2 h 05. Risk of running over in P4.

## Looked up (docs, this session)
PITR window and ~5 min lag of LatestRestorableDateTime; restored-table inherited/not-inherited settings; restore >= 20 min regardless of size (re:Post knowledge center); restore billed by GB restored; ASG AZ rebalancing and balanced-best-effort; ALB zonal shift attribute and behaviour with cross-zone; CloudWatch free tier (10 alarm metrics, 3 dashboards) and composite billed separately; Aurora with no replica "attempts to create a new DB instance"; API Gateway, Lambda, SQS resilience pages.

## Not confirmed (stated from general knowledge)
S3 Standard "at least three AZs"; DynamoDB "across several AZs"; SNS Regional redundancy; CloudFront origin groups fail over for GET/HEAD/OPTIONS; the exact ALB status codes the drill sees while a target dies (502 vs 504); how fast the ASG notices an instance terminated through the EC2 API; arc-zonal-shift CLI `--expires-in 30m` format (CLI parser accepted it).

## Deploy-time risks
- vCPU quota 5: every rebalance (restore az, single-az deploy, clean redeploy) needs a 3rd instance; refused launches leave the group in one AZ for a while. Page explains, Part 4 offers destroy-and-redeploy.
- The outage loop terminates instances the ASG is still launching; repeated launch/terminate churn in AZ a costs a few instance-minutes.
- `Session-GameDay` conflicts with any other stack holding SSM endpoints (Session-Fleet, Session-Probes); `check network` names them.
- HTTP API `5xx` metric with only the ApiId dimension: believed emitted by default, not proven.

## Checker
`check_lab.py 10`: 11/11 pass. Warnings: CLI cannot validate `$RESTORE_TO` as a timestamp (false positive); cfn-lint W2001 unused route-table parameters from `importArena` (foundation, known).

## Foundation requests
- **Bug:** `statsApiUserData` sets `HEALTH_DEEP: 'true'` but `src/stats_api/app.py` checks `== "1"`, so `StatsFleet({healthDeep: true})` never deep-checks. Lab 10 works around it with `extraEnv: {HEALTH_DEEP: '1'}`. Fix one side.
- A shared `Session-Ssm` stack would remove the one-set-of-endpoints conflict between Labs 2, 3, 10 and 12.
