# Open items for human review

Two lists. The first covers the study pages: what is left after three verification passes (questions, visuals, then a pass that tried to settle every open item against AWS documentation); the per-module `*-open-items.md` files also list what was resolved and how. The second, "Labs: what could not be verified without deploying", is the list to read first when a lab step behaves differently from its page on your first run. It is drawn from each lab's cold-read note, `labNN-check.md`.

## 00-kickoff

- nothing open

## 01-iam

- tools/render_diagrams.py and concepts.html `#iam-stepper` (line ~844): the stepper is a `<div class="iam-stepper">`, not a `<figure>`, so the tool still does not capture it; changing the tool is outside site/modules/01-iam/. Check the stepper by hand on future reviews or extend the tool.

## 02-vpc

- nothing open

## 03-ec2

- concepts.html widget recommend(): interruptible short/flex cases ignore the commitment answer; not wrong, but the full branch logic was not traced against every input combination. A human may want to click through all combinations.

## 04-containers-lambda

- nothing open

## 05-events

- nothing open

## 06-storage

- nothing open

## 07-databases

- nothing open

## 08-edge

- concepts.html line ~676, Route 53 widget, IP-based + down case: AWS docs confirm that the default "*" record answers queries that match no CIDR block. They do not say what Route 53 returns when that default record is the only match and its health check fails, and the IP-based pages do not cover it. The widget is worded so it makes no claim about this. A human should test it or find a source.

## 09-data-protection

- nothing open

## 10-resilience

- nothing open

## 11-analytics

- decisions.html and cheatsheet.html: a learner read every Module 11 page on 9 December 2026 and scored 20/20 on the quiz without finding a factual error, but no line-by-line check against the documentation has been done.

## 12-cost

- decisions.html and cheatsheet.html (whole pages): their text was outside the visuals review's scope and has not been fact-checked by any review pass; a human should read them through.
  - Orchestrator's note: the questions pass did read both pages and edited them (see `12-cost-questions.md`). They were read once, not checked line by line against documentation, so a skim is still worthwhile but this is lower risk than the item suggests.

## 13-exam

- nothing open

## Applies to every module

- Labs 0 to 12 are written and checked offline (11 checks each with `tools/check_lab.py`, plus an independent cold read); Lab 13 is a no-deploy worksheet. None has been deployed to a real account: see the next section.
- Quiz questions are not calibrated against the real exam.
- Verification was done by model reviewers reading rendered diagrams and page text. Interactive widgets were traced by reading their code, not clicked through in a browser, apart from the Module 1 quiz and a page-load scan for JavaScript errors.

## Labs: what could not be verified without deploying

Nothing in Labs 0 to 12 has been deployed. Every lab passes the 11 offline checks of `tools/check_lab.py`, and a reviewer who did not write it walked every step against the code. What follows is what neither could prove. Within each lab the likeliest surprise comes first; "the page" means that lab's `lab.html`. When a step fails in a way not listed here, treat it as a bug in the lab, and `python tools/courtside.py catchup NN` still gets you to the next lab.

### Lab 00 · The tip-off build

- Part 1 (p1-s4): the Identity Center user name is taken from your sign-in ARN. If your Identity Center `UserName` is an email or differs, the assignment lookup finds nothing; a repeated assignment may return `ConflictException`. If the new `sandbox` profile is refused right after the assignment, run `aws sso login` again (the page says so).
- Part 1 (p1-s8): new-account quota values, whether `get-service-quota` answers `NoSuchResourceException` for CodeBuild or Fargate, and the exact Fargate quota name (the page looks it up by name). Requests can come back `CASE_OPENED`, `DENIED` or `NOT_APPROVED`; the "If a request is refused" callout says to use the account for a while and ask again, or open a support case.
- Part 3 (p3-s1): account-level or organization-wide S3 Block Public Access in the new account would make `Courtside-SiteV0` fail at the bucket policy. Whether a new account has it on is not settled by AWS's docs; the page has a reveal for this case.
- The exact Lambda AccessDenied log line (Part 2) and the `{"message":"Internal Server Error"}` / `{"message":"Forbidden"}` bodies are assumed from AWS's standard formats.

### Lab 01 · The playbook vault

- How long IAM and SCP changes take to apply here. A check that fails right after a deploy may only be propagation: the referee prints a propagation note, and the page says to wait and re-run.
- On the first deploy, Lambda creation may race the brand-new door role (CloudFormation usually retries; otherwise deploy again).
- Whether `OrganizationAccountAccessRole` carries AdministratorAccess inline or attached: Part 1 runs both list commands, and one of them prints it.
- Exact STS and EC2 error texts, and the `AWSReservedSSO` role path.
- Whether CloudFormation can delete a role carrying the out-of-band `heist-backdoor` policy; `python tools/lab01.py cleanup` removes it first, and `teardown` runs it.

### Lab 02 · The arena network

- `dnf makecache` through the S3 gateway endpoint on a `t4g.nano` with 512 MiB of swap: memory and time (the tool now allows 300 s).
- Systems Manager registration through the interface endpoints only: `check probes` waits up to 4 minutes. A learner-written endpoint policy could also refuse Systems Manager's own S3 traffic; the worked answer allows it.
- That deleting the network ACL association returns private subnet a to the default ACL: `check all` verifies it and names the fix.
- Whether `describe-security-groups` filtered on the `aws:cloudformation:stack-name` tag returns the probe groups; Reachability Analyzer's explanation shape (stretch only).
- Prices on the cost callout are us-east-1 figures, not confirmed for us-west-2.

### Lab 03 · The stats API on an Auto Scaling group

- `dnf install python3-boto3` at boot, through the gateway endpoint under Lab 2's endpoint policy. If your own policy blocks the AL2023 repository bucket or the CDK assets bucket, boot stops: `check network` warns and `check fleet` prints the cloud-init log. First healthy target takes 2 to 4 minutes (not proven).
- A 5-vCPU On-Demand quota refuses the scale-out to 4; the page and `check scaled` handle it.
- The Systems Manager agent coming online through one-AZ endpoints for the AZ b instance (`imds` and `break zombie` need it).
- Measured CPU under the default load, whether desired goes to 3 or 4, and alarm timings: the page has you read the real numbers from `watch`.
- That the security-group revoke and re-authorize leaves `cdk destroy` clean; how long the ELB health churn in Part 5 lasts.

### Lab 04 · One stats API, three ways to run it

Run end to end on 25 November 2026 (account with Lambda concurrency 10, so Part 5 took the low-limit branch and Stretch X1 was not possible). Confirmed: CodeBuild `start-build` was accepted (ARM small quota 15); Logs Insights discovers `@initDuration` for this log group (4 cold starts in 1,263 invocations, worst init 157 ms); the image is about 63 MB; the Lambda spike peaked at concurrency 4; the target-tracking high alarm is 3 of 3 datapoints (low: 15 of 15), and a 300 s spike scaled 2 → 4 tasks in one step, about 5 minutes in, just as the load ended; the pull-permission fix with a forced deployment worked. Still open:

- The status a throttled Lambda returns through the HTTP API (500 expected); not recorded on this run.
- A new account's CodeBuild queue quota refusing `start-build`, or a refused load balancer: not hit on this account.

### Lab 05 · The play-by-play pipeline

Run end to end between 27 and 30 November 2026, paused for three days after Part 3. Confirmed: the starter notifications queue policy silences the queue exactly as described (125 failed notifications for g007 plus 2 drill plays, the delivery-failed alarm in ALARM about two minutes later); the poison play reached the dead-letter queue and the redrive brought it back as `flagged`; the DLQ alarm went to ALARM within minutes and back to OK after the redrive; the Part 5 break gave 11 of g009's 374 plays a second delivery (receive count at most 2), all absorbed, and no good play reached the DLQ; `TaskScheduled.parameters` carries the resolved token in `Entries[0].Detail` as an object. Fixed from the run: SNS has no Monitoring tab (the page now points to CloudWatch); the token is in the event history's Advanced view, not the state's input or output; the one-day approval timeout had closed g007's workflow by Part 6 (the page now says so); `check whistle` passed on a timed-out workflow (it now needs one the league office answered). Still open:

- Idle cost: the queues' long polling makes about 2 million SQS requests a month against a 1-million free allowance; the price of the remainder was not confirmed ("a few tens of cents").

### Lab 06 · The game-film archive

Run end to end on 30 November 2026, core path and all four stretch parts. Confirmed: the starter replication role sends every Part 1 film to `FAILED` with no error anywhere else, the simulator shows `ReplicateObject` on the replica as `implicitDeny`, and after the fix one `upload --force` replicated every film on the first try (`COMPLETED` in the source, `REPLICA` with the same version id in us-east-1; the 20-second wait was enough for IAM). Batch Replication (X4) found the six `FAILED` versions, moved them through `PENDING` to `COMPLETED` and finished 6 of 6 in about three minutes, keeping the original version ids. CloudFormation stores the rule's prefix as `Filter.Prefix`; `get-bucket-lifecycle-configuration` returns `TransitionDefaultMinimumObjectSize: all_storage_classes_128K`. The silent-indexer break (X2) behaves as described: the event from the gap is dropped and not redelivered, and the function logs nothing; a learner who fixes the permission but skips the `upload --force` gets `check all` failing on "The panel's list matches what S3 holds (S3 7, API 6)", which is the intended lesson. `check lock` passed. Fixed from the run: the Part 4 `simulate-principal-policy` query read the top-level `EvalResourceName`/`EvalDecision`, which with several `--resource-arns` show a pattern (`arn:aws:s3:::${BucketName}/${KeyName}`) and a summary; it now reads `ResourceSpecificResults`. Still open:

- Whether S3 refuses a replication configuration whose destination is missing or unversioned (the deploy order is right either way).
- The exact AccessDenied text for deleting a locked version (not recorded during the run).
- That the auto-delete handlers and TLS-only bucket policies do not interfere with teardown; contracts under retention block `cdk destroy`: run `python tools/lab06.py cleanup` first (`teardown` does).
- If you do Lab 9's stretch (re-encrypting the archive), `lab06.py check all` fails on replication until the replication rule is updated.

### Lab 07 · League database and standings

Run end to end from 1 to 2 December 2026, core path and all three stretch parts. Confirmed:
- **Pausing.** The instance paused about 6 minutes after creation, so creating it does not start the 20-minute wait. Changing automatic minor version upgrades on a paused instance did not wake it. Data API pooled connections closed about 6 minutes after the last query, so "stop calling it" means 10 to 12 minutes before the pause. The console's instance *Logs & events* tab calls `DescribeDBLogFiles` and wakes a paused instance; the left-menu *Events* page does not. While paused, `ServerlessDatabaseCapacity` is 0 and the status stays `available`.
- **Indexes.** The GSI added by hand in the console backfilled the archive without trouble.
- **Failover (Part 4).** RDS events put each failover at about 15 seconds. Through the proxy, 2 of 480 calls failed (`InterfaceError`) and the slowest successful call waited about 2.5 s, because the proxy holds calls. Direct to the cluster endpoint, 1 of 600 failed, gaps under 1 s, and no read-only errors. The heartbeat rows matched the ok counts, so no acknowledged write was lost. The page now describes this run neutrally and adds a "slowest successful call" line.
- **Storm (X3).** At 2 ACU max `max_connections` is 411, so 300 connections opened both ways (proxy about 11 to 16 s, direct about 22 to 28 s). The cluster's `DatabaseConnections` peaked at 281 during the direct storm, against 1 for the proxy's own. The probe needed 1024 MB and a 55 s timeout (256 MB and 30 s ran out; over 60 s, the SDK's read timeout retries and starts a second invocation).
- **Leaderboard (X1).** Rewritten on redis-py (vendored like pg8000). Warm calls took 4 to 8 ms; a cold call about 390 ms plus 580 ms of init.
- **DAX (X2, added after the run from an experiment on 2 December 2026).** GetItem p50 on 50 games: direct 4.63 ms, DAX first pass (misses) 7.22 ms, DAX repeat (hits) 2.04 ms; creating the DAX client took 1.5 s. With strongly consistent reads all three were about 4.2 ms. Run through `aws lambda invoke` before `lab07.py dax-bench` existed; the command's table output itself is untested on AWS.
- **Point-in-time recovery (X4).** `LatestRestorableTime` stops at the moment of the pause (it stayed 16 hours behind), so "ten minutes ago" was refused with `InvalidParameterValue`. `pitr` now clamps to the window and the page explains it. A restore into a new cluster did not wake the paused source.
- **Fixed from the run.** Automatic minor version upgrades off on both instances: with them on, RDS scheduled 16.8 (LTS) to 16.13 (not LTS) within an hour of the first deploy. Part 2 names the `league` database for the query editor. pg8000 vendoring pins `python-dateutil<3` and the vendor folders are git-ignored.

Still open:
- A Part 2 warning that the console's instance *Logs & events* tab wakes a paused database (point to the *Events* page instead), and the 10-to-12-minute "stop calling it" figure on the page.
- The destroy order of `Session-Proxy` (the billing pieces wait behind the probe's network interfaces; about 15 minutes in all) on the page.
- The storm's own `pg_stat_activity` session counts were not recorded; the metric (281) stands in.
- Whether the weekly rotation of the RDS-managed secret wakes the instance (probable, about $0.10 a month); the proxy's per-ACU price and its minimum.
- Exact LSI error text.
- Idea for a stretch X5: stale DNS after failover (a client that caches the old writer's address).

### Lab 08 · Courtside at the edge

Run end to end from 3 to 7 December 2026, core path and stretch X1 (X2 is reading only). Confirmed:
- **CloudFront account verification.** The first `cdk deploy Courtside-Edge` was refused with "Your account must be verified before you can add new CloudFront resources" (403 on `AWS::CloudFront::Distribution`). The origin access control, cache policy, function and bucket were created before the refusal and the rollback removed them, leaving the stack in `ROLLBACK_COMPLETE`; the next `cdk deploy` deleted that stack and created it again with no manual step. The Basic-plan Account and billing case stayed unassigned for about a day and its chat never connected in 3 hours; a technical case under a Business Support+ trial was escalated to the internal team, and the account was verified on 5 December, about two days after the refusal. From this run: `courtside.py cloudfront` (a disabled probe distribution, created and deleted) and Lab 0 step `p1-s9` check this at the start of the course. Both of its paths ran live: refusal on 3 December, open on 5 December, including the clean-up of a probe left by an interrupted run.
- **Part 3 race (fixed on the page).** Fix two ran the invalidation straight after `cdk deploy`. An open site tab re-read `/api/scores` while the nearest edge still had the 600 s policy, and that copy (Brotli, so a separate key from curl's) stayed for the full 600 s: `x-cache: Hit`, `age: 417`, then `Miss` at exactly 600 s. Fix two now waits for `distribution-deployed` before invalidating, and the page explains why. "Watch both views" now names the direct and edge columns.
- **Session-Dns** was deployed and destroyed in the same sitting (created 00:01 UTC, `DELETE_COMPLETE` 00:36 UTC on 8 December); no hosted zone or health check left.
- `lab00.py check all` fails its site checks after Part 2, as the page says.

Still open (not recorded during the run):
- Seconds of AccessDenied after the bucket-policy deploy, the status of a PUT through CloudFront (403 expected), the weighted split counts, and whether the *Health checkers* tab reads `Success…` on an inverted check.
- Real timings: distribution create, invalidations, the X1 deploys.
- Stretch X1 hit ratios with and without the function.

### Lab 09 · Lock down the scouting vault

Run end to end from 7 to 8 December 2026, core path plus stretches X1, X2 and X4 (X3 is reading only). Confirmed:
- **Part 2 error wording.** The cross-account read fails with `... is not authorized to perform: kms:Decrypt on resource: <key ARN> because no resource-based policy allows the kms:Decrypt action`; the page shows it.
- **Session-Detectors hang (fixed in code).** The first deploy hung in `CREATE_IN_PROGRESS`: CloudFormation's recorder resource kept calling `StartConfigurationRecorder` (`NoAvailableDeliveryChannelException`) while the stack created the channel after the recorder. The recorder is now created with `StartedOnCreate: false`, and a custom resource starts it after the channel and stops it first on destroy. Redeploy took 57 s with the recorder recording; the destroy took 90 s with no `DELETE_FAILED` (the custom resource's stop succeeded after the learner's `detectors off`).
- **Deleted volume.** After `volume delete`, Config recorded `ResourceDeleted` and both rules dropped the volume from their results within about 35 s, with no manual re-evaluation.
- **X2 (rewritten on the page).** With the bucket key, the scouting key's trail showed `CreateKey`, `CreateAlias`, `PutKeyPolicy` and `GenerateDataKey` (under the learner's identity, `sourceIPAddress` `fas.s3.amazonaws.com`) but no `Decrypt` at all after the Part 1 and Part 2 reads. A lookup by `EventName=Decrypt` was filled with `aws/lambda` environment-variable decrypts (Lab 6 functions, Config, Resource Explorer), so the step now looks up the key's ARN.
- **X4 (split on the page).** Sampled requests expire after 3 hours, so a later sitting needs a fresh `burst`; the CLI pager hid the second command's output, so both commands now use `--no-cli-pager`. The rule's samples were all `BLOCK` from one IP.

Still open (not recorded during the run):
- The `{"message":"Forbidden"}` body from WAF.
- Whether rotating the master password resumes a paused database and how long it takes; the managed secret's rotation schedule.
- The managed rule's result for an unattached volume (possibly `NOT_APPLICABLE`).
- X1: whether `check replication` prints `PENDING` or `FAILED` for the SSE-KMS version.
- GuardDuty's cost after the 30-day trial.

### Lab 10 · Game day

Run end to end from 8 to 9 December 2026, core path plus stretches X1 and X2 (X3 to X5 not run). Confirmed:
- **Part 0.** With a 32-vCPU quota and no other Systems Manager endpoints, both checks passed; the 5-vCPU path was not exercised.
- **Part 3 (two AZs).** RTO 2 s, RPO 0, 4 of 338 writes failed: 502 three times while the instance shut down, then one timeout, over about 12 to 14 s of every-other-request failures. Read-backs failed in the same window. The group noticed an instance terminated through the EC2 API after 36 to 43 s.
- **A real capacity shortage.** `InsufficientInstanceCapacity` for `t4g.micro` in us-west-2a lasted about 19 minutes. The group launched in us-west-2b by itself (balanced best effort tries another AZ when a launch fails), retried us-west-2a about every 75 s, and `restore az` rebalanced only once capacity returned, so `check gameday` reported one AZ until then. The page does not mention this case.
- **Part 4 (one AZ).** RTO 187 s, RPO 0, 187 of 314 writes failed (502 x48, 503 x130, timeout x9). From the runbook command to the first success took 1 min 42 s, not the page's "4 to 5 minutes": the group launched 54 s after the update and the new instances served 48 s later. Deploying the fault, the group terminated the AZ b instance 8 s after launching its replacement, before that one was healthy.
- **Part 2 and 5 (PITR).** The restore was started 6 minutes after the bad write and the copy was `ACTIVE` within 10.6 minutes (re:Post's "at least 20 minutes" was not seen). `DescribeTable` stops returning `RestoreSummary` once the copy is `ACTIVE`, so repair's late-restore guard never fired; it now reads the copy's rows (fixed in code). The repair restored the three games; the table matches gamesim with no drill items left.
- **X1 zonal shift.** No drill errors, `whoami` answered only from us-west-2b, and the cancel worked.
- **X2 retries.** With `--retries 3`, 0 of 64 writes failed (some needed three tries); read-backs, which are not retried, still failed. Ctrl-C during a write left the table one write ahead of the last acknowledged one.
- **Time.** Parts 1 to 7 took about an hour from the first deploy to the destroy, about 1 h 10 with Part 0, including the 19-minute capacity wait. The page says 2 h 20 to 2 h 35.

Still open:
- The time chip and the lab map still show the original estimates; one run suggests about 1½ to 2½ hours.
- That the HTTP API emits `5xx` with only the `ApiId` dimension: the API alarm was not seen firing from real errors.
- The hourly estimate (about 10 cents) is unchecked.
- X3 (composite alarm), X4 (deep versus shallow health check, instance refresh time) and X5 (Aurora failover through the proxy) were not run.
- `labkit.wait_until` prints `waiting:` before its first try, so checks that pass at once still show a waiting line (every lab).

### Lab 11 · The shot-chart data lake

Run end to end on 9 and 10 December 2026, core path plus stretches X3 and X4 (X1 read, X2 not run). Confirmed:
- **Part 1.** The first deploy succeeded; the Glue-propagation rollback the review warned about did not happen. A game played through Lab 5 reached S3 about 50 s (JSON) and 75 s (Parquet) after the final.
- **SNS raw delivery adds no newline.** The JSON backup held all 197 shots of g005 on one line. Fixed at the producer: `lab05.py` now ends every message with a newline (`shoot` already did). After the fix, JSON and Parquet counts matched exactly (4,479 attempts).
- **Part 3.** JSON 1,447,572 B, Parquet 5,427 B, Parquet with a `dt` filter 519 B (page now says "well under a kilobyte to a few kilobytes").
- **Part 4.** The crawler names its tables `crawled_parquet` and `crawled_json`; `crawled_json` gets `partition_0` to `partition_3` from the arrival-time folders. The crawled table returned 0 rows for a new day while `shots` (projection) answered at once.
- **Part 5: Firehose caches the schema.** After the fault deploy, CloudTrail showed `GetTable`/`GetTableVersions` denied, yet three batches over 20 minutes still converted. The first failure came about 2 h 45 after the deploy (records went to `format-conversion-failed/`). One batch also failed about 4 minutes after the fix deploy, before a successful refresh. The page now says the break can take minutes to hours to show and gives no fixed wait.
- **Part 6.** Publish gave 5,122 shots from 24 games with four copies of 2026-11-03, two of g005 and a drill probe in the lake.
- **X3/X4.** A single spike of 4,000 records in 0.3 s was accepted by one shard in full, so `burst` now sends for 15 s. Sustained, one shard accepted about 1,800 records a second (documented: 1,000) with either key. After resharding to two, many keys were accepted in full and a single key left one shard idle with 22,000 of 45,000 throttled. `replay` read the closed parent and both children; it stopped at 60,000 records per shard and nearly truncated the parent, now fixed.

Still open:
- A reliable way to make Part 5's break show quickly (for example a fault that also changes a stream setting so Firehose reloads; unverified). AWS documents no schema refresh command.
- `MSCK REPAIR TABLE` output format, the exact Firehose log `errorCode`, crawler start-up time: not recorded in this run.
- X1 (Lake Formation) is reading only; X2 (schema drift) was not run. X4's `fanout` output and consumer deregistration timing were not recorded.
- Prices: the crawler's 10-minute minimum and Athena's 10 MB minimum are still lightly verified.

### Lab 12 · Cost audit and the Spot season

Run end to end on 10 and 11 December 2026, core path (Part 5 read, stretch X6 not run). Confirmed:
- **Part 0.** The sandbox had 32 On-Demand and 32 Spot vCPUs, so neither quota branch was needed.
- **Part 1: credits hide the bill.** Cost Explorer showed $0 for every month because credits (promotional, and the Business Support+ trial credit) netted out all usage. Excluding Charge type `Credit` (or including only `Usage`) showed the real figures; the default "last 6 months" preset also ended on the last day of the previous month. The page now has a callout for both. Tag grouping worked as described (`session`, `always-on`, `No tag key`); `VPC` is a real line too: interface endpoint hours, public IPv4 addresses and Reachability Analyzer runs.
- **Part 2.** The S3 endpoint on the film route table showed as a prefix-list route beside `0.0.0.0/0 → NAT`. The ticker resized from `t4g.large` to `t4g.nano` with the same CPU (about 0.8%, both have 2 vCPUs); its CPU credit balance carried over the stop and start (T4g keeps credits for 7 days) and the earn rate dropped from about 2.9 to 0.4 credits per 5 minutes. `cleanup` took the film route table off the endpoint and the destroy left nothing behind.
- **Part 3.** `CreateBudget` accepted the `FilterExpression` + `Metrics` form; the `CostFilters` fallback was not needed.
- **Part 4.** The FIS role's tag condition works: the experiment completed. The notice reached the instance about 20 s after the start; the worker logged rebalance, notice and checkpoint within 2 s. The group took the instance out of service at once and terminated it about 40 s after the notice (not 2 minutes); the replacement launched after the termination began, so three instances were not seen. A second experiment started while the first was running fails with "already marked for termination" (harmless). Games take about 2 minutes, so a checkpoint can land near the end (399/400). The page now describes the termination timing generally and no longer quotes 12 games.

Still open:
- `season report` / `check season` output and the `cleanup` and destroy output were not recorded in this run (the sweep afterwards found no leftovers).
- NAT gateway metric latency for `check nat`, and destroy behaviour after deleting the load balancer by hand: not recorded.
- Spot capacity for the six Graviton types (the run got `t4g.small` and `t4g.micro` in us-west-2a); us-west-2 NAT, ALB and `t4g` prices.

## Across all labs

- **Honest timings run over the 2-hour target.** Reviewed core paths: Lab 0 about 2 h 30, Lab 1 2 h 45 (2 h 50 to 3 h careful), Lab 2 2 h 05 to 2 h 20, Lab 3 2 h 20, Lab 4 2 h 15 to 2 h 30, Lab 5 about 1 h 52 on paper, Lab 6 about 2 h 10, Lab 7 2 h 30 to 2 h 45, Lab 8 2 h 10 to 2 h 20, Lab 9 about 2 h 25, Lab 10 2 h 20 to 2 h 35, Lab 11 about 2 h 20, Lab 12 about 2 h 30; Lab 13 about 90 minutes. If time is short, the reviewers' suggested moves to stretch are: Lab 8, the failover half of Part 4; Lab 10, Part 7 (the pilot-light plan, no deploy, nothing depends on it); Lab 12, Part 5's sheet and Part 1's backfill branch. Lab 9 already moved WAF sampled requests to stretch X4. The reviewers of Labs 0, 1, 3, 4, 7 and 11 found nothing to move.
- **Prices quoted for US East, not confirmed for us-west-2:** NAT gateway and load balancer (Labs 2, 12), Aurora capacity and storage and RDS Proxy (Lab 7), the session hourly estimates of Labs 3, 4 and 10, `t4g` instance prices. Your Lab 12 bill is the truth.
- **New-account quotas and refusals:** On-Demand vCPUs may start at 5 (Labs 3, 10, 12), Spot vCPUs (Lab 12), CodeBuild builds (Lab 4), load balancer creation (Labs 4, 12), Fargate vCPUs (Lab 4), Lambda concurrency (Lab 4's throttle break has a low-quota branch), CloudFront account verification (Lab 8). Lab 0 Part 1 requests the increases; each lab checks what it needs in Part 0.
- **IAM propagation right after a deploy** shows up as AccessDenied or a failed first attempt in Labs 1, 4, 6, 8 and 11: wait a minute and retry before debugging.
- **One set of Systems Manager interface endpoints per VPC.** `Session-Probes` (Lab 2), `Session-Fleet` (Lab 3) and `Session-GameDay` (Lab 10) each create one; run `python tools/courtside.py off` before starting a lab that deploys another.
- **Error texts and response bodies** in expected blocks are taken from AWS documentation or the service model, not seen live; a differently worded message is not a failure.
- **What `courtside.py status` cannot see:** Lambda provisioned concurrency (Lab 4 stretch X1); that lab's own `check all` covers it. Since 17 November 2026 `status` does report DynamoDB tables that are not part of the platform (Lab 10's restored copy) and alarms beyond the free allowance (Lab 10's stretch composite alarm); the alarm count is per Region.
- **Clean-up before a destroy:** `courtside.py off` and `teardown` first run `python tools/labNN.py predestroy` for labs 9, 10 and 12 (stop the Config recorder, delete the restored table copy, take Lab 12's route table off the S3 endpoint). This path has unit tests only; it has never run against an account.
