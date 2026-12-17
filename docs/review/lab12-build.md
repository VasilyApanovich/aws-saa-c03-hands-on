# Lab 12 build note

## What I built
- **No platform stack.** `infra/lib/lab12/register.ts`, `faults = []` (the wastes are fixed through the API, not injected by `-c fault=`).
- **`Session-Waste`** (`waste-stack.ts`): own subnet `10.0.12.0/24` in AZ a (arena uses 10.0.0-3.0/24; no lab adds subnets), its own route table `0.0.0.0/0 -> NAT`, never associated with the platform S3 endpoint; own NAT + EIP in public subnet a; `courtside-lab12-film-sync` (t4g.nano, copies a 20 MiB object every 60 s via the AWS CLI); `courtside-lab12-ticker` (t4g.large, one heartbeat a minute); internal ALB `courtside-lab12-legacy` (fixed-response listener, private subnets, internal so scanners cannot hit it); bucket `courtside-lab12-waste-<acct>-<region>`. Both instances write `heartbeat/<name>.json` so checks prove a fix kept the job running. Loops stop after 4 h. 4 On-Demand vCPUs.
- **`Session-Spot`** (`spot-stack.ts`): ASG `courtside-lab12-season`, min=max=2, On-Demand base 1, 0% above, `price-capacity-optimized`, capacity rebalance on, six Graviton types (t4g.micro/small + c6g/m6g/c7g/m7g.medium) in both private subnets; worker `src/lab12/worker/season_worker.py` + `tools/gamesim.py` as S3 assets; bucket `courtside-lab12-season-…`; FIS template (`aws:ec2:send-spot-instance-interruptions`, PT2M, COUNT(1), tag `aws:autoscaling:groupName`). No NAT, no interface endpoints, no SSM use.
- **Worker decision:** writes only to its own bucket (config, claims, partial checkpoints, results, events); its role has no platform permission. `season start` (learner creds) reads the scores table to list non-final games. Deterministic seeds make a repeated or resumed game identical.
- **Tool** `tools/lab12.py`: `env`, `check ready|nat|alb|size|budget|season|all`, `bill` (3 CE requests), `audit`, `budget [--solution] --email`, `season start|watch|report|on-demand`, `cleanup`, `catchup` (nothing). Budget files: `infra/policies/lab12/sandbox-budget.json` (learner fills amount, filter, notifications) and `lab12-solutions/`.
- Tests: `tests/lab12/` (14: arithmetic, budget shape via Stubber, cleanup calls, worker checkpoint/resume/notice/claims).
- Parameters read: `network/vpc-id`, subnets/route tables via `importArena`, `scores/table` (tool only). Published: none. No route, no panel.

## Time (core ≈ 2 h 20)
P0 10 (Waste deploy starts in a second terminal), P1 25 (console, runs while Waste gathers data), P2 35, P3 15 (Spot deploy runs meanwhile), P4 30 (≈12 min run + interruption), P5 15, P7 10. Stretch X6: budget action, Savings Plans/RI, anomaly monitor, Compute Optimizer (reading + one action each).

## Idle cost
Nothing added to the platform. The budget is free (no action). Session: Waste ≈ $0.20/h, Spot a few cents/h, one FIS experiment ≈ $0.20–0.40.

## Verified this session (14 lookups budget, 12 used)
CE access: management sees all; member sees only own costs, all-or-nothing "linked account access", denied regardless of IAM when off. CE API $0.01/request, console free. Tag keys up to 24 h to appear + 24 h to activate; no retroactive tagging; backfill up to 12 months, once per 24 h, only periods when tagged (AWS blog). Budgets: without actions free; 2 action-enabled free then $0.10/day. NAT $0.045/h and /GB (US East Ohio example on VPC pricing page). ALB metrics reported only while requests flow. price-capacity-optimized is the recommended Spot strategy. FIS action semantics and $0.10/action-minute. Compute Optimizer: opt-in, ≥30 h metrics, 14-day lookback, up to 24 h analysis. GuardDuty 30-day trial and usage page.

## Not confirmed (stated with hedges or as estimates)
- ALB $0.0225/h (from an AWS blog example, US East); t4g prices; KMS ~$1/month; Trusted Advisor "full cost checks need Business support" (from memory, consistent with the TA blog).
- us-west-2 NAT price equals the US East example (page says check).
- That a member account can create budgets of its own (stated lightly).
- Cost Explorer refresh "about once a day"; CloudWatch keeps 1-hour data 455 days (from memory).
- That Capacity Rebalancing launches the replacement early in this setup (page says "may").

## Deploy-time risks
- Destroying `Session-Waste` after deleting its ALB out of band: CloudFormation should treat the missing listener/LB as deleted; the page says to run destroy again if it fails.
- Deleting the film route table while associated with the endpoint: avoided by `cleanup` before destroy; `check all` and `cleanup` also remove stale ids.
- AL2023 `dnf install python3-boto3` through the S3 gateway endpoint with the Lab 2 worked-answer policy (same reliance as Lab 3). A stricter learner-written endpoint policy could block the worker or the film copy after fix 1 (page and check hint mention it).
- Spot capacity/quota for the six types; FIS target found only when a Spot instance is running (all On-Demand branch uses terminate).
- Instance pacing: ~2–6 ms per simulation assumed; 400 sims paced to 120 s/game.
- A fresh account refusing load balancers (Lab 3 met this first).
- Budget `FilterExpression` + `Metrics: ["UnblendedCost"]` accepted by CreateBudget (model-valid; behaviour unproven).

## Deviations
- Spot overrides include c6g/m6g/c7g/m7g mediums (Graviton, 1 vCPU) beyond the contract's t4g rule, to give real pool diversity; the On-Demand base is t4g.micro.
- The NAT fix modifies `Courtside-Network`'s endpoint by hand for one part; `cleanup` undoes it before the destroy.
- Part 2 destroys `Session-Waste` early (vCPUs for Part 4); the wrap-up destroys both by name.

## Checker
`check_lab.py 12` passes. Warnings: W2001 unused `importArena` parameters (known foundation item), W3005, W3010 (the waste subnet's AZ is named on purpose).

## Foundation requests
- **Bug:** `tools/courtside.py` `_nat` calls `describe_nat_gateways` with `Filters=`; the API parameter is `Filter`, so `status` never lists NAT gateways (it lands under "Could not check"). Lab 12's Part 2 and every NAT-using lab rely on status catching a forgotten NAT.
- `status` does not sweep FIS experiments or budgets (fine: neither bills idle).
