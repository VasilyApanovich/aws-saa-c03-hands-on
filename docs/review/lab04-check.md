# Lab 04 cold-read check

Reviewer: independent agent, no part in writing the lab. Nothing deployed; no AWS calls.

## What I verified and how
- `check_lab.py 04 -v`: all 10 checks pass before and after my changes. Warnings: three `$(date …)` values (unchecked by design), cfn-lint W2001/W3010/W3005 (shared `importArena` params, AZs fixed by `LabStack`, redundant DependsOn): harmless.
- Walked every step as the learner and traced each command: `lab04.py` subcommands into `labkit` (`run_load`, `print_env`, `platform_param`), `courtside.py ready/open/status`, the synthesized templates (Lambda log group `/aws/lambda/courtside-stats`, alias permissions, CodeBuild `ARM_CONTAINER` + `amazonlinux-aarch64-standard:3.0` + SMALL + privileged, buildspec survives JSON serialisation), and `src/stats_api` (`dispatch` with `PATH_PREFIX=/api`, `lambda_handler` v2.0 path, `/api/health` for the ALB, `whoami` key order on Lambda and Fargate).
- CDK output keys and their sorted order in each expected block; `--query` field names against botocore (`AccountLimit.*`, `imageScanFindings.findingSeverityCounts`, `DefaultRouteSettings.ThrottlingRateLimit`, provisioned-concurrency `Status`/`AllocatedProvisionedConcurrentExecutions`, logs `status`/`results`).
- Stats panel and fixtures: generated `/api/stats` and `/api/stats/{team}` locally from `app.dispatch` and compared shapes with every fixture: identical. Before Lab 4 the panel's probe hits Lab 0's greedy `GET /api/{proxy+}` (404 with CORS headers), so it shows "Not built yet"; Lab 4's specific routes win once deployed. Lab 0's `$default` stage has `autoDeploy: true`, so routes from `Courtside-Stats` go live without a deployment resource.
- Throttle vs. Lab 0's stage limit (25 rps, burst 50): `load` reads the stage and caps the spike at 80 % (20 rps), so the default spike and both throttle-break runs stay under API Gateway's limit.
- Money and state: `Courtside-Stats` and `Courtside-Image` hold only per-request or storage-billed resources. `Session-Fargate` and `Session-NoWayOut` are destroyed on the page; reserved and provisioned concurrency are removed and proven by `check concurrency`; the execution-role break dies with the stack. `catchup` leaves no concurrency settings and an image tagged `latest`, which is what later labs can rely on.
- Time: 5 + 25 + 20 + 20 + 25 + 25 + 10 = 130 min on the lab map; with first-time CDK asset publishing and a 5-minute Fargate destroy, a careful learner should plan on 2 h 15 to 2 h 30.

## Changes made
- `tools/lab04.py` `restore_throttle`: calls `delete-function-concurrency` only when a reservation exists (the API documents `ResourceNotFoundException` and does not say the call is idempotent; `catchup` and the wrap-up run it on untouched functions).
- `tools/lab04.py` `break_pull`: waits 20 s after detaching the policy before stopping tasks; otherwise replacement tasks could start while IAM still allows the pull and the break would not take.
- `tests/lab04`: updated the restore test, added a no-reservation test, made the pull test skip the wait (13 tests pass).
- Page p5-s1: the stopped-task command used `--tasks $STOPPED`; zsh does not word-split variables, so several ARNs arrived as one invalid argument. Now an inline `$(…)`, with the reason explained. Hint now warns that the reason text may first blame the network.
- Page p4-s2: it said the scale-out "arrives after the traffic has gone". A 60 s spike cannot satisfy the high alarm's consecutive one-minute data points, so no task is ever added. Rewritten; the learner reads the alarm's condition in CloudWatch, with an optional 300 s spike to watch a real scale-out.
- Page p5-s2: says what status to expect for throttled requests (probably 500, unconfirmed) and that a 429 would mean the stage throttle.
- Page p2-s2: callout for the new-account CodeBuild error "Cannot have more than 0 builds in queue" and what to do.
- Expected blocks: Lambda and Fargate `whoami` key order matches the code; ALB name is a placeholder; `status` text matches `courtside.py`; Logs Insights results show `status` so a `Running` query is not mistaken for empty; ECR commands pin `--output json`.
- X3: destroy whatever Lab 3's page switched on (`Session-Nat`), not only the fleet; wrap-up says to run `courtside.py off` if `status` lists a session stack.

## Looked up (docs.aws.amazon.com unless noted)
- CodeBuild compute types: ARM small `BUILD_GENERAL1_SMALL` on `ARM_CONTAINER`, available in US West (Oregon).
- Lambda reserved concurrency: reserve up to unreserved minus 100; no charge; 0 throttles a function.
- `DeleteFunctionConcurrency` API: error list includes `ResourceNotFoundException`; idempotence not stated (hence the guard).
- ECS circuit breaker: threshold 50 % of desired, min 3; only watches deployments in progress; with no `COMPLETED` deployment a failed one stalls.
- ECS `ResourceInitializationError` page: messages such as "unable to pull secrets or registry auth … Check your task network configuration".
- HTTP API Lambda troubleshooting page: integration failures return `{"message":"Internal Server Error"}`; throttling not named. re:Post reports 500 for Lambda throttles (community, not docs).
- re:Post: new accounts hitting "Cannot have more than 0 builds in queue" (community).
- Application Auto Scaling target tracking pages: do not state the high-alarm data-point count; the page now has the learner read it from the alarm.

## Cannot be known without deploying (watch on the first run)
1. `start-build` refused by the new-account CodeBuild queue quota.
2. The status a throttled Lambda returns through the HTTP API (500 expected).
3. The exact stopped reason after `break pull-permission`, and whether 20 s is enough IAM propagation.
4. A brand-new account refusing to create a load balancer, or a low Fargate vCPU quota (needs 2, max 2 vCPU at 4 tasks).
5. `@initDuration` discovered by Logs Insights for this log group (custom log group via `LoggingConfig`).
6. That the forced redeploy after the pull fix completes inside `restore`'s 7-minute wait; ECS back-off can be long.
7. Image size (~50-60 MB) and build time (3-5 min) on ARM small.
8. Whether the high alarm truly needs 3 of 3 data points (affects only the optional 300 s run's timing).

## Defects outside the lab's paths
- Lab 0 (contract section 10) requests quota increases; it should also cover the CodeBuild concurrent/queued-build quota for Linux ARM small, which Lab 4 needs on a new account.
- `tools/courtside.py status` reports provisioned concurrency nowhere; a learner who abandons Stretch X1 would not see that it still bills (`lab04.py check concurrency` does catch it).
- Author's requests stand: `labFunction` `exclude` for `__pycache__`; `importArena` creating only used parameters.
