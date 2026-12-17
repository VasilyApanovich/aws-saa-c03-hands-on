# Lab 13 cold-read check · Capstone review worksheet

## Method
Read the contract (§1–3, 5, 10, 12), the build note and the whole page. Checked each of the 39 model answers, 8 scenarios (32 options), 12 AZ rows, both cost tables and the wrap-up against `docs/review/lab00..12-check.md`, then against code where a note was not enough: `infra/lib/lab03/stats-fleet.ts`, `lab11/names.ts`, `lab09/names.ts`, `lab07/league-stack.ts`, `lab12/waste-stack.ts`, `src/lab11/shot_zones`, the Lab 0/1/6 policy files, `tools/courtside.py` (off, teardown, status sweep) and the cleanup/predestroy hooks in `tools/lab01,06,07,09,10,12.py`. AWS documentation lookups: 4 of 20 (Aurora high availability, S3 replication of SSE-KMS objects, Aurora failover search, AWS Budgets pricing). Nothing called AWS. Browser pass on `localhost:8765`. `check_lab.py 13`: PASS before and after. `pytest tests/lab13`: 11 → 13 pass; `tests/checker` passes.

## Corrections to facts and model answers (old → new · source)
1. **AZ walk, Aurora, and check-yourself 3**: "Aurora tries to create a new instance … until then nothing can write" → Aurora recovers a failed host *in the same AZ* (typically under 10 min), which cannot happen during that AZ's outage; for a single-instance cluster AWS says to create a new instance in another AZ yourself · Aurora User Guide, "High availability for Amazon Aurora" (fault tolerance section).
2. **Wrap-up, `status`**: "DynamoDB tables and CloudWatch alarms are outside its sweep" → it does sweep them (`_dynamodb`, `_alarms`), plus KMS, secrets, GuardDuty; it does not see S3, Lambda, log groups, ECR · `tools/courtside.py`. Expected block gained the "Sweeping both Regions…" first line.
3. **R1 secures/costs**: implied the throttle stops a stranger running up the bill → it bounds the worst case only (25 req/s for a month is tens of millions of billed requests); budget alerts are the backstop · arithmetic.
4. **R2 how it fails**: "assuming a role needs a yes from both sides" → the trust policy must always allow; the identity policy is needed across accounts and when the trust names the account, not when it names the caller (here it names the door role) · `infra/policies/lab01*/team-access.trust.json`, Lab 1 check.
5. **R2 why**: trust "allows TagSession only with the expected keys and values" → only the door may assume, only the `team` key (values unrestricted) · solution trust policy.
6. **R5 scales**: "a low-quota account cannot reserve at all" → can reserve nothing above 0 (the break reserves 0) · Lab 4 check.
7. **Scenario 2**: "Versioning and Object Lock already protect [the film]" → Object Lock is on the contracts bucket only · `film-stack.ts`.
8. **Scenario 4, option C**: only the site bucket was replicated, but `/api/shots/zones` reads an S3 object in the lake → replicate the stored results the routes read too · `src/lab11/shot_zones/handler.py`.
9. **Scenario 7**: replication KMS permissions now "at least Decrypt on source, Encrypt on destination", key policies "directly or by delegating to IAM" (same account), and existing films need rewriting because default encryption affects only new objects · S3 replication docs and re:Post example.
10. **R9 costs and Scenario 1**: "at most one request per edge location per URL… far under 25 rps" → load follows edge locations in use (and cache keys), not the crowd; no "far under" promise · Lab 8 check (Accept-Encoding in the key).
11. **R8 costs**: a wake "a cent or two" → under a cent to a few cents (5 min at 0.5–2 ACU, more if it stays awake) · Lab 7 check.
12. **R10 why**: CloudTrail auditing is now credited against SSE-S3 explicitly (an AWS managed key is logged too); **R10 fails**: "only the key policy can grant" → key policy or a KMS grant.
13. Observed-sounding claims for undeployed labs ("drill measured", "measured an RPO", "stopped the burst") → "is built to measure", "expects", "is designed to stop".
14. **R12 why**: Redshift contrast no longer implies only Athena is free when idle (Redshift Serverless is too); the deciding reason is load-and-size versus query-in-place.
15. Wrap-up: keep-it cost now mentions a kept GuardDuty detector; teardown cleanup list names Lab 10's copy and composite alarm, and says only a Lab 9 detector in us-west-2 is deleted (`lab_detectors`); leave-behind list adds service-linked roles and probable Lambda-created log groups of CDK helper functions (marked "probably").
16. Lab 13 Session-Fleet row "cents per hour" → "about 10 cents an hour, unverified estimate", as project.html and Lab 10 price the same shape.

## Ambiguities removed
- Scenario 3: added "every rating must be traceable to a signed-in fan"; without it an anonymous, rate-limited write (on a REST API with WAF) was defensible. B's explanation now cites it.
- Scenario 8: warm standby loses because it keeps a running database instance in us-east-1 that a one-hour RTO does not need; the old "pays for running capacity" was weak, given that the serverless tiers cost nothing idle (R11's own answer).
- Scenario 4 C: as worded it would have left the shots panel dark, so its "right" status depended on a gap.
- Other distractors argued and kept: S1 D (provisioned capacity), S2 C (SCP deletes nothing), S5 B (still batch), S6 A/D (patching automated is still patching).
- All 39 model answers are now 2–4 sentences (the test enforces ≤4; it allowed 6).

## Domain tally (prompts / scenarios)
Secure 13 / 3 (S2, S3, S7) · Resilient 10 / 2 (S4, S8) + the 12-row AZ walk · High-performing 8 / 3 (S1, S5, S6) · Cost 8 / 0 + Part 5 and the cost halves of many answers. Against 30/26/24/20 % this is reasonable; no prompts were swapped.

## Behaviour
- Keys `saa:rate:m13:lab:rNN-k` and `saa:note:m13:lab:*` cannot collide with `done:`, `step:`, `pair:` or `theme` (`app.js`). Reset (with confirm) removed only the 39 rating keys; planted `done:`/`step:` keys survived. Notes are kept by design.
- **Fixed**: with browser storage blocked, rating buttons did nothing visible (the write failed silently, the repaint read back nothing). The page now keeps an in-memory layer over `SAA.store`; verified with `Storage.prototype` made to throw.
- **Fixed**: verdict live regions were filled before being unhidden, so screen readers might not announce them; now unhidden first.
- Keyboard pass: summary opens with Enter, Tab reaches the rating buttons, Space rates, `aria-pressed` updates, focus outline visible; reload kept the rating; scorecard and weakest list handled none and partly rated. No console messages. 375 px dark: no horizontal scroll. Screen reader not tried.

## Timing
With the trimmed answers: 5 + 50 + 12 + 8 + 10 + 5 + 5 = 95 min answering aloud; writing answers adds 15–20. Chip "About 95 minutes", Part 2 50 min, a line in Part 2 says so.

## Design doc (`project.html`) changed
FIS experiment "20 to 40 cents" → "20 to 30" (Lab 12 check); Lab 13 1 h 30 → 1 h 35 (scope table, card chip, card text). Totals (32–33 h) and the schedule's "1½ h" still hold. Everything else in the cost tables and lab table agrees with the checks.

## Outside my files (not edited)
- `site/modules/10-resilience/lab.html:414` has the same wrong Aurora claim ("Aurora tries to create a new instance").
- `project.html` "Realistic plan" callout says "the 90-minute review".
- `site/modules/13-exam/index.html` still calls the lab a plan (build note).

## Still unverified
Every price the notes mark unverified (us-west-2 equal to US East, Session-Fleet/Fargate/GameDay, proxy rate, SQS over-allowance, rotation wake). Whether Lambda-created log groups remain after teardown. CloudFront regional-cache behaviour for `/api/*` (why the Scenario 1 wording stays qualitative). All failure stories describe designed breaks, not observed runs.
