# Lab 03 cold-read check

## Verdict
Followable end to end after the fixes below, with no deploy run. `check_lab.py 03` passes (10/10; the 6 warnings are cfn-lint W2001 on unused private-route-table parameters from `importArena`, a foundation matter). 13 tests pass.

## What I verified and how
- Walked every step against `tools/lab03.py`, `stats-fleet.ts`, `fleet-stack.ts`, `src/stats_api/`, `labkit.py`, `courtside.py` and the synthesized `Session-Fleet` templates (clean, solutions, flapping-fleet).
- Boot path read line by line from the template's user data: `dnf install -y python3-boto3`, `aws s3 cp … --region us-west-2` (role has `s3:GetObject*` on the assets bucket), `python3 -m zipfile -e`, systemd unit with `PORT=8080`, `SCORES_TABLE`, `DynamicUser`, `enable --now`. Every command exists on AL2023 arm64; the target group checks `/health` on 8080, which needs no table access. ASG `DependsOn` all three endpoints and the endpoint SG ingress.
- SG pair: ingress 8080 from ALB SG and ALB egress 8080 are separate CFN resources; `break wrong-sg` swaps exactly that rule; restore and the learner's commands put it back identically.
- Expected blocks checked against code and API shapes: `/whoami` key order, Checklist PASS/NOTE labels, `courtside.py status` closing line, CLI `--query` field names (DefaultInstanceWarmup, CreditSpecification.CpuCredits, TargetHealth.Reason).
- Scaling arithmetic redone. `burn_cpu` is wall-time based, so overlapping requests share one core rather than queue: per instance the busy fraction is about 1 - e^(-rate x 0.05 s). 2 instances at 20 req/s each: about 32% to 50% of the instance (steady pacing pushes it towards 50%), desired 4. 4 instances: about 20%, so the group holds at 4. The page's "30 to 45%" and "4 (or 3)" stand. Unlimited credits mean t4g baseline (10% per vCPU) cannot throttle the test; surplus credits bill a few cents.
- Money and state: the only session stack is destroyed in Part 9 and `courtside.py off` catches it; the zombie, wrong-sg and health-check-type changes are restored and proven by `check all`; my drill items are deleted in the same step that writes them.
- zsh rules (contract section 8): I pulled every bash block out of the page. No variable holds more than one value: `VICTIM` comes from `Instances[0]`, and the start-session reveal inlines `Instances[0]`. Every `--query` with brackets or braces is single-quoted, `'$Latest'` is quoted, and no pasted block contains a `#` comment. Nothing needed changing.
- Time: P0 10, P1 25, P2 15, P3 30, P4 25, P5 20, P9 15 (5 of it destroy) = about 2 h 20. Slightly long but honest; nothing to move.

## Changes made
1. **Score comparison was dead.** Lab 0 items carry `home_score`/`away_score`; the stats service's `GET /scores/<id>` reads `score`, so `env` found no `GAME_ID`, `check fleet` printed a misleading NOTE, and any real game id returned 503 "KeyError". `GET /api/scores/{id}` also 404s drill items. Replaced with `probe_scores` (put `drill-lab03-check`, read through the ALB, delete) in `check fleet`/`check all`; dropped `GAME_ID`; rewrote p1-s4 so the learner writes a `drill-lab03` item with `aws dynamodb put-item`, reads it through the fleet, deletes it and sees the 404 (the fleet uses `ConsistentRead`). Reworded the "same scores the site shows" claims.
2. **SSM endpoint conflict check was blind.** It relied on the `aws:cloudformation:stack-name` tag, which may not be on VPC endpoints, and ignored hand-made ones. New `ssm_endpoint_owners` looks only at private-DNS interface endpoints in the arena VPC, names the owner by stack tag, else the Courtside `lab` tag, else "made by hand", and the hint explains the private DNS clash. Page p1-s2 now says what a FAIL there means.
3. p1-s2 now says the custom-policy NOTE is expected after Lab 2 Part 5 or catch-up and names both buckets to confirm.
4. Expected blocks: full `/whoami` shape; `status` closing line; Part 5 label (504 arrives at once, after the 10 s connect timeout); lab map Part 1 25 min.
6. Follow-up after the shared fix (`GET /scores/<id>` now returns any item as stored, `PUT` only on `drill-` ids): p1-s4 and `check fleet` again compare a real final game through the ALB with `GET /api/scores/{game_id}` (`pick_game`, `same_game`, order-insensitive), keep the drill write/read/delete as the read-your-write proof (the fleet role stays GetItem only), restore "same scores the site shows", and Part 0 now uses only `check quota` (applied value, falling back to the AWS default) instead of the bare `get-service-quota` call.
5. Tests: replaced the wrong-assumption `find_game` test; added stubbed `probe_scores` and `ssm_endpoint_owners` tests.

## Looked up (docs.aws.amazon.com)
- AL2023 repos are `al2023-repos-us-west-2-de612dc2.s3.dualstack.us-west-2.amazonaws.com` (AL2023 user guide, managing repos): an S3 bucket, so the gateway endpoint carries it.
- ALB 504 = failed to connect before the 10 s connection timeout; 503 = no registered targets (ALB troubleshooting).
- SSM endpoints: ssm, ssmmessages, ec2messages; agent 3.3.40.0+ prefers ssmmessages (SSM VPC endpoints page).
- Quota `L-1216C47A` default 5 vCPUs, Spot `L-34B43A08` default 5 (EC2 instance type quotas).
- Target tracking 3-high/15-low datapoints: not in AWS docs (only re:Post). The page rightly reads the numbers from `watch`.

## Cannot be known without deploying (watch on the first run)
- `dnf install python3-boto3` through the gateway endpoint with the Lab 2 worked-answer policy (mirror list over the `s3.dualstack` name); time to first healthy target (page says 2 to 4 minutes).
- SSM agent online through one-AZ endpoints for the AZ b instance; `imds` and `break zombie` need it.
- Measured CPU under the default load, and whether desired goes to 3 or 4; alarm timings in Part 3.
- That `revoke`/`authorize` on the CFN-managed ingress rule leaves `cdk destroy` clean; how long the ELB-health churn in Part 5 runs.

## Defects outside the lab's paths
- `src/stats_api/app.py` `route_scores` KeyError on Lab 0 games: fixed by the coordinator in shared code; Lab 3 now relies on it.
- Lab 2: the worked-answer S3 endpoint policy already allows what this fleet's boot needs (`aws:ResourceAccount` = sandbox covers `cdk-hnb659fds-assets-<acct>-us-west-2`; `s3:GetObject` on `al2023-repos-us-west-2-de612dc2/*`). Keep both. Only `s3:GetObject` is needed (the CLI `cp` does HeadObject plus GetObject). The fleet does not need the SSM buckets for Run Command.
- Interface endpoints are duplicated across session stacks (`Session-Probes` now, `FleetSsmEndpoints` in Labs 10 and 12 next). Better: one shared `Session-Ssm` stack beside `Session-Nat` (Lab 2 or foundation), switched on before any fleet; `StatsFleet` already keeps endpoints separate, so Labs 10/12 should use the shared stack, not their own. SSM is not on the boot path (the agent retries), so the cross-stack order is soft. Each lab should run an owner check like `ssm_endpoint_owners`.
- `StatsFleet` reuse is otherwise safe (no physical names unless passed, one asset per construct). Lab 10's score-writing route via `forwardMethods: ['PUT']` would make an open public write endpoint, against contract section 3: Lab 10 must restrict it.
- `importArena` W2001 parameters (author already requested).
