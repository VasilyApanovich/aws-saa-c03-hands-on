# Lab 10 cold-read check · Game day

## Verdict
Followable end to end, with no blocking defect. The fixes below are timing, honesty and wording. Nothing in the drills can damage real data beyond the three swapped games, and those are repaired from the copy. `check_lab.py 10` passes (11/11; 7 warnings: the CLI cannot type-check `$RESTORE_TO`, a false positive, and `importArena`'s W2001 parameters, a foundation issue). `pytest tests/lab10`: 13 pass.

## The eight questions
1. **In place?** Yes. Part 0 runs `ready 10`, `check quota` and `check network` (VPC, SSM-endpoint owner, PITR on the scores table). Every variable comes from `eval "$(python tools/lab10.py env)"` in the block that uses it. `RESTORE_TO` survives a new terminal because it is read from `/courtside/lab10/bad-write`.
2. **Names.** Outputs (`FleetUrl`, `AsgName`, `TargetGroupArn`, `LoadBalancerArn`, `SubnetA/B`, `InstanceSubnets`, `FaultMode`, `HealthCheck`), ASG `courtside-lab10-gameday`, the alarm and dashboard names, the faults and the subcommands all match the code and the templates. It reads `scores/table`, `api/id`, `league/cluster-id` and Lab 5's names (imported from `lab05/names.ts`).
3. **Traced.** `drill`: PUT then GET each second, RTO = longest gap without a success minus 1 s, RPO = highest acknowledged number minus the stored one. That is a real measurement. `outage a` terminates pending or running group instances in us-west-2a every 3 s, for at most 30 min. `bad-write` makes conditional swaps on the 3 latest finals and stamps `updated_at`. `repair` copies back only items whose live `updated_at` falls inside the window, under `updated_at = :seen`, and refuses a copy restored after the bad write. `check repaired` compares every final with `lab00.final_result` and requires the copy to be gone. The `check` expected blocks match the Checklist output.
4. **AWS facts checked (docs, 13 lookups).** Confirmed: PITR inherits GSIs, LSIs, capacity and encryption "from the current settings of the source table", and lists what is not copied (as the page says). LatestRestorable is "typically 5 minutes before the current time". The ≥20 min restore is from re:Post only, and the page now says so. S3 classes store data in a minimum of three AZs. DynamoDB replicates across three AZs. SNS stores copies in multiple AZs before it acknowledges. CloudFront fails over only for GET, HEAD and OPTIONS. ALB zonal shift needs `zonal_shift.config.enabled`, works with cross-zone on or off, removes the AZ's node from DNS, stops the other nodes routing to that AZ, and does not work for single-AZ target groups. The CLI command `arc-zonal-shift start-zonal-shift --away-from <az-id> --expires-in 30m` is right. Standard alarms are evaluated every 60 s. Composite alarms are billed per hour. DR wording from Well-Architected REL13-BP02.
5. **Breaks.** `single-az` synthesizes `VPCZoneIdentifier` = [subnet a] and `FaultMode=single-az`. `check gameday` then warns instead of checking the two-AZ condition, and the clean deploy restores both subnets. `shallow-health`: the clean template has `Environment="HEALTH_DEEP=1"` in the user data and the shallow one has none (verified in the synth output). The lying instance points `SCORES_TABLE` at a table the role cannot touch: a deep check returns 503 and the target is replaced; a shallow check returns 200 while its PUTs return 503.
6. **Billing.** `Courtside-Ops` = 3 alarms and 1 dashboard (6 graphed metrics). Platform-wide: Lab 5's 2 alarms plus these 3 = 5 alarms, 1 dashboard; no other platform stack creates alarms. `NOT_BREACHING` keeps an idle platform at OK. Session-GameDay's target tracking adds 2 alarms while it is up. Wrap up: `check all` fails while the copy exists or a bad write is unrepaired, and warns about the composite alarm. The stack is destroyed, and `status` confirms it.
7. **Catchup.** Nothing done by hand is needed later. `catchup` says so, and that is correct.
8. **Time.** No, it does not fit in 2 h: see the table below.

## Changes made
1. `gameday-stack.ts`: changed to `healthDeep: !shallow` now that shared `stats-api.ts` emits `'1'`. Dropped the `extraEnv` workaround and made the comment true.
2. Part 4 drill now uses `--seconds 1200`. The default of 600 s could end before the single-AZ outage is fixed (diagnosis plus a 4–5 min boot), and the row would then say "never recovered" (new test added).
3. Error codes: on the page, "502 then 503" became "timeouts or 502, then 503". With a 2 s client timeout, requests to the dead target usually show as `timeout`. The expected row no longer promises `502`.
4. p1-s4: the alarm comes back to OK within about a minute, not "one period (5 min)".
5. Cost callout: states an hourly estimate (about 10 ¢/h, labelled unchecked), the 2 extra scaling alarms, and the extra IPv4 cost. The composite step states $0.50 per alarm per month (pricing page, not re-checked). Wrap up says `status` cannot see tables or alarms.
6. Part 7: Well-Architected RTO/RPO wording for all four strategies, and a note that deploying idle serverless now is closer to warm standby.
7. Zonal shift: "no errors" softened to "should see no errors (not verified)", plus the multi-AZ requirement and a concrete `/whoami` check.
8. PITR restore time is now attributed to re:Post.
9. Time: chip "About 2½ hours"; lab map P1 20, P3 25, P4 30, P6 during Part 4's waits, P9 15. Part 4 tells the learner to do Part 6 while the fault deploys and to start Part 7 during the last rebalance.

## Timing (honest)
| Part | Min | Where it goes |
|---|---|---|
| 0 | 10 | sign in, ready, quota, network |
| 1 | 20 | deploy 6–8, boot 3–4, checks, alarm test |
| 2 | 15 | bad write, PITR lag ~5–6, write the restore |
| 3 | 25 | baseline, outage, runbook, boot ~4, restore az + rebalance ~5 |
| 4 | 30 | fault deploy 3 + rebalance 5 (Part 6 here), drill to recovery ~10, fix deploy 3 + rebalance 5 |
| 5 | 10 | compare, repair, delete copy |
| 6 | 0–10 | inside Part 4's waits |
| 7 | 15 | partly inside Part 4's last wait |
| 9 | 15 | check all, destroy ~5, status |
About 2 h 20 with the overlaps, 2 h 35 without. With a 5-vCPU quota, Part 4's destroy-and-redeploy fallback adds about 12 min. If 2 h is a hard limit, Part 7 is the candidate for stretch (no deploy, nothing depends on it).

## Cost per hour
Session-GameDay: about 10 ¢/h, an estimate not checked against pricing pages. It is the load balancer plus 2 public IPv4 addresses, 3 interface endpoints in one AZ, and 2–3 `t4g.micro`. Courtside-Ops: $0 while it stays inside the free allowance (10 alarm metrics, 3 dashboards). The restore and the copy: fractions of a cent if the copy is deleted.

## Likeliest first-deploy failure
The vCPU quota at 5. Every rebalance (restore az, fault deploy, fix deploy) needs a third instance. A refused launch leaves the group in one AZ, so `check gameday` fails "two AZs" and Part 4's fault may not move both instances to AZ a. The page offers destroy-and-redeploy. Second: an SSM-endpoint clash with a leftover `Session-Fleet`/`Session-Probes` (Part 0 catches it).

## Cannot be known without deploying
- The status mix the drill sees as a target dies (timeout, 502 or 504) and how fast the ALB stops routing to a terminated instance.
- How fast the ASG notices an instance terminated through the EC2 API. Whether removing AZ b with only 4 vCPUs free launches first or terminates first.
- That the HTTP API emits `5xx` with only the `ApiId` dimension. CDK's `metricServerError` uses that dimension, so it is likely.
- Real PITR restore duration (re:Post says ≥20 min) and zonal-shift DNS behaviour during a drill.

## Outside the lab's paths (not edited)
- `tools/courtside.py status` does not sweep DynamoDB tables or CloudWatch alarms. A leftover restored table (on-demand, so no hourly bill) or composite alarm is invisible to it. Lab 10's `check all` covers both, but a generic "untagged courtside-* table" and "composite alarm" line in `status` would be safer (restored tables carry no tags).
- Shared SSM endpoints (`Session-Ssm`) would remove the endpoint clash across Labs 2/3/10/12. This was already requested.
