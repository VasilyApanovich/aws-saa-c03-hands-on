# Review: module 13 (Exam readiness) questions and guides

## Verified
- Read all 40 questions in `site/modules/13-exam/quiz-data.js` (28 single, 12 select-2): checked each key against the stem's constraints, every "why", and that each decider names a stem phrase. Keys judged correct for all 40.
- `python3 tools/check_refs.py 13-exam`: 44 links, 0 problems (before and after edits).
- Read `decisions.html` and `cheatsheet.html` text against the quiz and the facts already confirmed for the project (exam format, Snow Family status, KMS FIPS level).
- `node --check` passes; Node load with `global.window = {}` asserts 40 questions, unique ids, 4 options/1 correct or 5 options/2 correct, non-empty text, why, decider, takeaway.
- No documentation lookups used; the facts changed were already confirmed or well established (Organizations delegated policy management, NLB client IP preservation, S3 Batch Replication, DynamoDB on-demand burst limit).

## Changed
- quiz-data.js q04, q08, q10, q12, q15, q18, q21, q25, q27, q31, q36, q40: "Which TWO ..." stems reworded to "Which combination of ...?" (page prints "Select TWO." itself).
- q02 why (correct option): SCPs can also be changed by an account with delegated policy management, not only the management account.
- q06 stem: added "instance targets with client IP preservation turned on"; without it a subnet NACL sees the NLB's IP, not the attacker's, and the key would be indefensible.
- q20 stem: added the requirement ("Carts must survive scale-in and instance replacement"); the stem asked "meets these requirements" without stating one.
- q21 why (CRR): existing objects are not replicated by a new rule; need S3 Batch Replication (stem says "every object").
- q38 why (on-demand): "scales instantly" softened; on-demand absorbs up to double the previous peak instantly, larger jumps can throttle.
- q19, q33 decider: bolded phrases replaced with phrases that actually appear in the stem.
- decisions.html keyword map, CloudHSM row: says both: 2022 exam used "FIPS 140-2 Level 3" to mean CloudHSM; KMS HSMs are now FIPS 140-3 Level 3, so single-tenant control is today's decider.
- cheatsheet.html Cost and migration card: Snow Family line now notes Snowball Edge is closed to new customers and Snowcone retired.

## Needs human review
- decisions.html "One question, worked through": keyed answer is CloudFront in front of the ALB for a box-score API; ElastiCache (option B) is the more common exam answer for "same reads hit RDS repeatedly". Defensible only because the stem stresses least overhead and HTTP responses; consider tightening the stem (e.g. responses are identical for all users and may be seconds stale).
- quiz q12: account-level Block Public Access can be turned off by an account admin, so "can ever be made public" is strictly only guaranteed with an SCP denying `s3:PutAccountPublicAccessBlock`. Key kept (intended lesson).
- decisions.html keyword map: "RTO under a minute" for Aurora Global Database vs quiz q17 "promoted ... in minutes". Not contradictory enough to change; may confuse.
- quiz q18 FIFO distractor says FIFO does not give exactly-once if visibility expires, while cheatsheet/decisions say "FIFO: exactly-once processing" (AWS's own term). Consistent in substance, wording differs.
- quiz q34: Intelligent-Tiering has a per-object monitoring fee; for millions of very small photos (<128 KB, not auto-tiered) the cost case weakens. Stem does not give object sizes.
