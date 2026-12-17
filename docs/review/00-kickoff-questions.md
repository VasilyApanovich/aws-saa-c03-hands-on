# Review: 00-kickoff questions and decision guides

## Verified
- quiz-data.js: all 30 questions (22 single, 8 select-2) read in full; keys, distractors, "why" text and deciders checked against stems.
- `tools/check_refs.py 00-kickoff`: 34 links, 0 problems (before and after edits).
- AWS docs lookups (5): st1 size range 125 GiB-16 TiB and 500 IOPS max; Proton sunset (Oct 2025 notice, 12 months); Application Discovery Service closed to new customers Nov 2025; Amazon Quick renamed AWS Quick (Nov 2026); Application Migration Service renamed AWS Transform MGN (Jun 2026).
- decisions.html and cheatsheet.html read in full; no contradictions with the quiz found beyond the items below.
- `node --check` passes; Node load with `global.window = {}` asserts 4 options/1 correct or 5 options/2 correct, unique ids, non-empty text, why, decider, takeaway: 30 questions, 0 failures.

## Changed
- quiz-data.js m00-q05: "managed rotation" -> "automatic rotation" (managed rotation is the term for service-managed secrets such as RDS-managed master passwords); why now says an AWS-provided rotation function does the work.
- quiz-data.js m00-q15: weighted distractor changed from 100/0 to 90/10. With health checks, Route 53 weighted 100/0 does fail over to the zero-weight record, so a knowledgeable reader could defend it; 90/10 is unambiguously wrong.
- quiz-data.js m00-q17: CRR why notes that pre-existing objects need S3 Batch Replication (stem says "all data").
- quiz-data.js m00-q30: st1 why said its minimum size exceeds 200 GiB; wrong (minimum is 125 GiB). Replaced with "tops out at 500 IOPS per volume".
- quiz-data.js q07, q08, q09, q16, q17, q23, q24, q26: "Which TWO ..." reworded to "Which combination of ...?".
- decisions.html Analytics: "Amazon Quick" -> AWS Quick, with QuickSight (exam name) and Quick Sight explained.
- decisions.html Migration: Application Discovery Service marked closed to new customers since Nov 2025; MGN line now says renamed AWS Transform MGN in June 2026.
- decisions.html SQS vs SNS card: notes that SNS FIFO topics can now archive and replay (post-exam); standard topics keep nothing.

## Needs human review
- cheatsheet.html "Exam facts" and decisions.html trap "Newer features you know from work": the claim that a feature must be GA for three months before it can appear could not be confirmed in AWS docs.
- quiz-data.js m00-q16: a default target-group health check on "/" may already detect a hung process, so the first key is arguably redundant; it remains the best of the five options.
- quiz-data.js m00-q03: qualifier is "most secure" but the stem asks "Which solution meets these requirements?" (no MOST SECURE). Harmless, but inconsistent.
- quiz-data.js m00-q26: a three-year EC2 Instance Savings Plan or Standard RI would discount more than a Compute Savings Plan; not offered as an option, so the key stands.
- decisions.html Proton "ended support on 7 October 2026": consistent with the Oct 2025 sunset notice (12 months), exact date not seen in docs.
