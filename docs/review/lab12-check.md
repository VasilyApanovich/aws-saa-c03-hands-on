# Lab 12 cold-read check · Cost audit and the Spot season simulation

## Verdict
A careful learner can follow the lab from start to finish. No step was blocked. The defects were wrong shell date arithmetic, an ambiguous two-terminal choreography in Part 4, a quota race between the Waste destroy and the Spot deploy, an incorrect Trusted Advisor claim, prices presented with more confidence than the evidence supports, and a budget call whose request shape nobody has run against the service. `check_lab.py 12` passes (11/11, 12 warnings: W2001 unused `importArena` parameters, W3005 from CDK, W3010 the waste subnet's deliberate AZ). `pytest tests/lab12`: 15 pass (one new).

## The eight questions
1. **In place?** Yes. The lab needs the arena VPC with its S3 endpoint (Lab 2), the scores table (Lab 0), and the cost allocation tags (Lab 2 Part 0, or `lab02.py catchup`, which never fails). Lab 2's worked-answer endpoint policy allows `al2023-repos-us-west-2-…/*`, so `dnf install python3-boto3` on the private Spot workers can reach the repository without NAT. The CDK asset bucket is in the account, so the same policy covers it.
2. **Names.** Every output (`FilmRouteTableId`, `NatGatewayId`, `TickerInstanceId`, `LegacyAlbArn`, `AsgName`, `InterruptTemplateId`, `SeasonBucket` …), env variable (`FILM_RT`, `S3_ENDPOINT`, `TICKER_ID`, `LEGACY_ALB_ARN`, `SEASON_ASG`, `INTERRUPT_TEMPLATE`), check label and subcommand matches the code. Parameters read: `network/*` and `scores/table`, both in the contract table. The waste CIDR 10.0.12.0/24 does not collide with `ArenaNetwork` (10.0.0–3.0/24), and no other lab adds a subnet.
3. **Code vs expected blocks.** Traced `audit`, `check nat|alb|size|budget|season|all`, `season watch|report`, `cleanup`, `budget`. Fixed one drift: the `online` event line also prints "joined the run". Synth confirms the planted waste. The film route table has only `0.0.0.0/0 → Nat` and is never in the endpoint's `RouteTableIds`. After `modify-vpc-endpoint --add-route-table-ids`, the prefix-list route wins. `check nat` cannot pass falsely: deleting the NAT route quiets the bytes, but the film-sync heartbeat then goes stale. The FIS template targets `aws:ec2:spot-instance` by the `aws:autoscaling:groupName` tag, filtered on `State.Name=running`, `COUNT(1)`, `PT2M`. The role has exactly the two permissions AWS documents. The worker polls both IMDS paths every 5 s, checkpoints on a notice, releases its claim, and stops. The next worker resumes from `partial/<game>.json`. `gamesim.simulate_game` takes about 3 ms locally, so pacing at 0.3 s per simulation holds even on a t4g.micro.
4. **AWS facts checked (7 lookups).** FIS action: the rebalance recommendation arrives at once; `durationBeforeInterruption` is 2 to 15 min; it needs `SendSpotInstanceInterruptions` and `DescribeInstances` (confirmed). Capacity Rebalancing: the group launches the replacement and terminates the old instance only after the new one is healthy (confirmed), so the page now says three instances can be visible. Trusted Advisor: Basic and Developer support get no cost checks; full checks need Business Support+, Enterprise or Unified Operations. The page was wrong and is fixed. Budgets model: `FilterExpression`, `Metrics` and `LINKED_ACCOUNT` are model-valid; service acceptance is unproven. NAT $0.045/h and $0.045/GB and ALB $0.0225/h appear only as US East examples, and the page now says the us-west-2 rates are unconfirmed. I found no authoritative statement on how CloudFormation deletes an ALB that was deleted by hand.
5. **Breaks and fixes.** All three fixes cure the waste, and the checks tell fixed from unfixed. The ALB deleted out of band is the one fix that can disturb the destroy, so the page now gives a retry and then a `FORCE_DELETE_STACK` fallback. The platform is healthy afterwards: `cleanup` takes the film route table off the endpoint, and `check all` proves both private route tables are still on it.
6. **Idle billing and wrap-up.** There is no platform stack. The wrap-up destroys both session stacks by name. `courtside.py status` sweeps NAT gateways, EIPs, load balancers and instances, which covers everything this lab could leave behind. The budget is free. FIS templates do not bill while idle.
7. **catchup.** It correctly does nothing, because no later lab relies on Lab 12.
8. **Two hours?** No. The honest total is about 2½ hours (table below), and the chip and lab map are corrected. If it must shrink, Part 5's sheet and Part 1's backfill branch are the parts that can move to stretch most easily.

## What I changed
1. Page p1-s4 and p1-s5: `date -v-3m -v1d` / `-v-1m -v1d` → `-v1d -v-3m` / `-v1d -v-1m`. BSD `date` applies the adjustments in order, so the old order picked the wrong month on the 29th–31st. I removed the false claim that the query fails on the 1st, and the page explains the order.
2. Page p4-s2/p4-s3: the old block ran `season start` and the blocking `season watch` together in one terminal, while p4-s3 assumed watch was in the second. They are now split explicitly, and p4-s3 re-derives the variables with `eval "$(python tools/lab12.py env)"`.
3. Page p3-s1: start the Spot deploy only after the Waste destroy has finished. Otherwise 4 + 3–4 vCPUs can overlap against a 5-vCPU fresh-account quota.
4. Page p2-s5: Trusted Advisor support-plan rule corrected.
5. Page p2-s6 and wrap-up: CDK's y/n prompt; the destroy-retry and `FORCE_DELETE_STACK` fallback after deleting the ALB by hand.
6. Page p4-s3: interruption symptom reworded for Capacity Rebalancing (the replacement can come before the old instance goes).
7. Cost callout: added the NAT gateway's public IPv4 address and a per-item breakdown. NAT and ALB rates are marked as US East examples, not confirmed for us-west-2.
8. `tools/lab12.py budget`: if `CreateBudget` refuses `FilterExpression`/`Metrics`, it retries with the long-standing `CostFilters: {LinkedAccount: [...]}` form, which `check budget` already accepts. New helper `legacy_budget` plus a Stubber test.
9. Time chip "About 2½ hours"; lab map P2 40 min, P4 35 min.

## Cannot be known without deploying
- Whether `CreateBudget` accepts `FilterExpression` + `Metrics` (the fallback covers a refusal).
- Whether the NAT gateway publishes 1-minute points during quiet minutes. `check nat` relies on the SSM agents' background traffic keeping points flowing. If points stop, the last three points stay the old film minutes and the check fails until the 10-minute window empties.
- CloudWatch NAT metric latency: a learner who runs `check nat` exactly 3 min after the fix may need one retry (the hint says so).
- Destroy behaviour after the ALB has been deleted by hand, and the release time for the ALB's network interfaces.
- Spot capacity for the six Graviton types in us-west-2a/b, and whether a fresh account's Spot vCPU quota allows one instance.
- Whether the condition key `aws:ResourceTag/aws:autoscaling:groupName` in the FIS role matches as intended. If it does not, the experiment fails at once with an authorization error on the action.
- us-west-2 NAT, ALB and t4g prices; FIS action-minutes billed for a PT2M action.

## Likeliest first-deploy failure
Part 4's FIS experiment fails, either because the role's tag condition on `aws:autoscaling:groupName` does not authorize `SendSpotInstanceInterruptions`, or because there is no running Spot instance (low Spot quota). The second case has a branch on the page; the first would show as a failed experiment. The terminate path still proves the checkpoint.

## Timing (core path, honest)
| Part | Minutes | Note |
|---|---|---|
| 0 Start | 10 | Waste deploy starts in a second terminal (about 5 min) |
| 1 Real bill | 25 | Runs while Waste gathers metrics |
| 2 Hunt the waste | 40 | 3 min NAT settle, 4 min resize, 3–5 min destroy |
| 3 Budget | 15 | Spot deploy (about 4 min) runs meanwhile |
| 4 Spot season | 35 | 2–3 min boot, about 12 min run, interruption and replacement |
| 5 Monthly figure | 15 | |
| 7 Wrap up | 10 | Spot destroy about 3 min |
| **Total** | **150** | 2½ h; the old chip said 2¼ |

## Cost per hour
- `Session-Waste`, about **$0.20/h** (us-west-2 rates assumed equal to the US East examples): NAT $0.045 + processing about $0.057 (1.26 GB/h) + IPv4 about $0.005 + ALB $0.0225 + t4g.large about $0.067 + t4g.nano about $0.004. It is up for about an hour.
- `Session-Spot`, about **$0.01–0.02/h**: a t4g.micro On-Demand plus one small Spot instance. The FIS experiment costs about $0.20–0.30 once.
- With both up (only briefly, in Part 3), about $0.22/h. After the wrap-up, nothing bills by the hour; the budget is free.

## Shared code
Nothing found that needs changing. The `Filters=` NAT item in the build note is not a bug, as the brief says.
