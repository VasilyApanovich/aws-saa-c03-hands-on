# Review: 10-resilience questions and decision guides

## Verified
- All 20 questions in `site/modules/10-resilience/quiz-data.js` (14 single, 6 select-2): I checked each key, distractor, "why" and decider against the stem. All keys stand.
- References: `tools/check_refs.py 10-resilience` found 1 redirect. After the fix, all 23 links pass.
- `decisions.html` and `cheatsheet.html`: I checked them against the quiz and each other (DR ladder, RPO/RTO, Multi-AZ timings, PITR 35 days, S3 CRR/RTC, Vault Lock, Global Accelerator).
- AWS docs lookups (2): Application Migration Service was renamed AWS Transform MGN (June 2026), so the existing note in decisions.html is correct. DynamoDB global tables multi-Region strong consistency (MRSC) exists.
- Validation: `node --check` passes. A Node load confirms 4/1 and 5/2 option shapes, unique ids, non-empty fields, and no "Select TWO"/"Which TWO" left in any stem.

## Changed
- quiz-data.js q05, q08, q11, q15, q18, q20: changed "Which TWO ..." stems to "Which combination of ...".
- quiz-data.js q08 (cross-zone option why): changed "always on for ALBs" to "on by default". ALB cross-zone can be turned off per target group.
- quiz-data.js q14 decider: the decider now quotes stem phrases that are really there ("ignoring TTLs", "TCP service").
- quiz-data.js q10 ref: the PITR URL redirected to the guide root. It now points to `.../developerguide/Point-in-time-recovery.html` (200).
- decisions.html keyword map, "Without changing application code" row: it listed ElastiCache and SQS as no-code answers. That contradicted quiz q19 and the page's own hardening table. The row now says only RDS Proxy and Auto Scaling are configuration-only.
- cheatsheet.html "No-code-change hardening": added that ElastiCache needs cache code and SQS needs a producer change (same contradiction).
- decisions.html cross-Region table, DynamoDB: added that last-writer-wins is the exam model, and that a 2025 MRSC mode replicates synchronously.
- decisions.html rule "Every relational option has one writer": scoped it to the 2022 exam and noted Aurora DSQL (2025) as a newer exception.
- cheatsheet.html Cross-Region data, DynamoDB: added the optional MRSC mode (2025).

## Needs human review
- quiz-data.js q15, distractor "termination protection on the Auto Scaling group": an ASG has no "termination protection" by that name (it has instance scale-in protection and, more recently, possibly deletion protection). Harmless as a distractor, but the wording may confuse.
- quiz-data.js q15 key "full-scale DR tests": testing finds the cap but does not raise it. "Most directly prevent" is arguable. The key is probably still intended.
- decisions.html Aurora DSQL note: GA date (2025) is from memory, not confirmed with a docs lookup.
