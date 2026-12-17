# Lab 03 build note: the stats API on an Auto Scaling group

## What was built
- Session stack only: `Session-Fleet` (`infra/lib/lab03/fleet-stack.ts`, registered in `register.ts`). No platform stack, so nothing added to the idle monthly cost.
- Reusable construct `StatsFleet` in `infra/lib/lab03/stats-fleet.ts` (for Labs 10 and 12). Props: `vpc`, `instanceSubnets` (pass one subnet for a single-AZ variant), `loadBalancerSubnets`, `instanceType` (t4g.micro), `minCapacity`/`maxCapacity`/`desiredCapacity` (2/4/unset), `healthCheckType` (`ELB` default) and `healthCheckGracePeriod` (180 s), `cpuTargetPercent` (20), `instanceWarmup` (120 s, the group's default instance warm-up), `startupDelayS`, `workMs`, `scoresTable`, `allowScoreWrites` (false), `healthDeep`, `extraEnv`, `forwardMethods` (GET, HEAD), `port` (8080), `autoScalingGroupName`. `bootAfter(...deps)` makes the ASG wait for an outbound path in the same stack. Also exported: `FleetSsmEndpoints` (ssm, ssmmessages, ec2messages interface endpoints, SG admitting only given peers).
- Session-Fleet: EC2 health checks (ELB with `-c solutions=true`), SSM endpoints in private subnet a only, ASG depends on them. Outputs `FleetUrl`, `AsgName`, `TargetGroupArn`, `LoadBalancerArn`, `InstanceSecurityGroupId`, `LoadBalancerSecurityGroupId`, `LaunchTemplateId`, `ServicePort`, `CpuTarget`.
- Parameters read: `network/*` via `importArena`, `scores/table`. Published: none. No routes, no panel.
- Fault: `flapping-fleet` (stretch: warm-up 0, STARTUP_DELAY_S 90). Core breaks are API breaks: `tools/lab03.py break zombie|wrong-sg` with `restore`.
- `tools/lab03.py`: env, check quota|network|fleet|scaled|healed|sg|all, load, watch, imds, break/restore, spot (stretch), catchup (nothing to do, needs no credentials).
- `infra/policies/lab03/mixed-instances.json` (starter, all On-Demand) and `lab03-solutions/` (base 1, 0% above, price-capacity-optimized, three t4g types).
- `tests/lab03/test_lab03.py`: 12 tests (load arithmetic, SG rule matching, target summary, endpoint-policy detection, mixed policy validated by Stubber, break/restore SG calls, game lookup).

## Decisions
- Outbound: own SSM interface endpoints in one AZ instead of Lab 2's `Session-Nat`. Self-contained, cannot be deployed too early (ASG DependsOn the endpoints), and no dependency on another agent's NAT stack. Page explains NAT as the alternative.
- Load numbers: service is one Python process (GIL), so one instance tops out near 50% CPU; target 20%. Default load 40 rps x 50 ms = 2000 CPU-ms/s = 50% on 2 instances, so target tracking wants 4 even if overlap makes measured CPU ~30%. `burn_cpu` is wall-time based, so overlapping requests share CPU and latency never runs away.
- Zombie: stack starts on EC2 health checks; learner writes `update-auto-scaling-group --health-check-type ELB`. Wrong SG: tool swaps 8080-from-ALB for 80-from-ALB; learner writes authorize/revoke. With ELB checks on (after Part 4) the SG break causes replacement churn; the page uses that as a lesson.
- Scale-in: the learner sets desired back to 2 by hand; the page explains why the policy is slow.

## Time (core)
P0 10, P1 20 (deploy 5-8 min with reading), P2 15, P3 30 (10-minute load), P4 25, P5 20, P9 wrap-up 10 = about 2 h 10. Stretch: flapping fleet, Spot mix, instance refresh.

## Could not confirm
- Hourly prices of ALB, endpoints, NAT, t4g.micro: not checked; the page describes cost structure only ("cents per hour").
- The exact datapoints of target tracking alarms (believed 3 x 60 s high, 15 x 60 s low, low threshold below target): not found in docs; the page tells the learner to read them from `watch` output.
- 504 after 10 s with all targets unhealthy behind a dropping SG (fail-open is documented; the 10 s connection timeout figure is from memory).
- That deleting the CFN `SecurityGroupIngress` resource succeeds if the learner had revoked and re-added the rule (should, same rule).
- T4g default credit mode irrelevant: the template sets unlimited explicitly.
- Confirmed in docs: vCPU quota L-1216C47A default 5, Spot L-34B43A08 default 5; grace period behaviour; ALB health-check defaults, reason codes and fail-open; target tracking alarm names, detailed-monitoring advice, warm-up semantics, gradual scale-in.

## Deploy-time risks
- Lab 2's learner-written S3 endpoint policy may block the CDK assets bucket or `al2023-repos-us-west-2-de612dc2`; then `dnf install python3-boto3` fails and boot stops (`check network` warns, `check fleet` prints the cloud-init log via Run Command).
- Score item shape: the service reads `score` as a Number. If Lab 0 stores scores differently, `/scores/<id>` returns 503 (KeyError). `env`/`check fleet` pick a game that has a numeric `score` and warn if none exists.
- Another stack with SSM endpoints (private DNS) in the arena VPC makes the deploy fail; Part 0 and `check network` catch it.
- The listener is public on port 80 (read-only) for the sitting; no IP restriction.
- With quota 5 vCPUs, scale-out is refused; page and `check scaled` handle that.
- Out-of-band changes (ELB health type, Spot policy) are drift; stretch redeploys pass `-c solutions=true`.

## Checker
`python tools/check_lab.py 03`: all checks pass. Earlier run showed "CLI helper failed (exit 0)" warnings on some `--query` commands that disappeared on rerun (cached); possibly flaky. cfn-lint W2001 on unused private-route-table parameters comes from `importArena` (foundation).

## Foundation requests
- `importArena` creates template parameters for private route tables even when unused (W2001); dynamic references would avoid it.
- `labkit` has no helper to list a stack's outputs without dying when it is absent (lab03 `env` does it inline).
