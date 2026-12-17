# Module 7 (Databases): question and decision-guide review

## Verified
- All 20 questions in `site/modules/07-databases/quiz-data.js` (14 select-1, 6 select-2): keyed answers, every "why", and that each decider quotes phrases present in the stem. No stem contained "Select TWO"/"Which TWO".
- Facts checked from knowledge (no doc lookups needed): Multi-AZ instance standby not readable; RDS encryption only at creation (snapshot-copy-restore); RDS Proxy; Aurora endpoints, cloning, Backtrack (MySQL, 72 h), Global Database; Serverless v2; DynamoDB GSI/LSI, TTL + Streams (TTL deletes appear as service deletions), DAX; Redis/Valkey vs Memcached; SCT + DMS CDC; IAM DB auth and `require_secure_transport`.
- `python3 tools/check_refs.py 07-databases`: 2 redirects fixed, re-run shows 0 problems of 26; new URLs confirmed 200 with curl.
- `decisions.html` and `cheatsheet.html` read in full: no wrong statements or contradictions with the quiz found; QLDB end of support (July 2025), DSQL and global-tables strong consistency already flagged as post-exam.
- `node --check` passes; Node load asserts 20 questions, correct option/answer counts, unique ids, non-empty text/why/decider/takeaway.

## Changed (all in site/modules/07-databases/quiz-data.js)
- m07-q04 stem: added the explicit goal ("wants the connection errors to stop") so "these requirements" has a referent.
- m07-q05 stem: stated the requirement (analytics only on large replicas, app only on small, routing must survive instance replacement) so the hard-coded instance-endpoint distractor is clearly wrong.
- m07-q15 decider: replaced "react to the delete" (not in stem) with the stem phrase "when a session disappears".
- m07-q16 stem: named the engine (ElastiCache for Redis OSS), since a distractor says "switch from Redis"; added the explicit requirements.
- m07-q19 Aurora Global Database why: noted optional write forwarding only relays writes to the primary Region (avoids a defensible objection).
- m07-q20 distractor: "cross-Region read replica" does not exist for Aurora PostgreSQL; reworded to an Aurora Global Database secondary Region, why adjusted.
- m07-q14 correct why: mentions DMS Schema Conversion as today's in-DMS alternative to SCT (exam names SCT).
- Refs: m07-q09 -> `amazondynamodb/latest/developerguide/capacity-mode.html`; m07-q17 -> `documentdb/latest/devguide/what-is.html`.

## Needs human review
- m07-q09: DynamoDB on-demand prices were cut about 50% in November 2024; provisioned + auto scaling is still the exam answer for steady traffic, but the real-world saving is smaller than the "why" implies. Consider adding a one-line note.
- m07-q12 DynamoDB distractor reasoning (hot partition on a single-score GSI) is design-dependent (write sharding could work); key is still clearly best.
- Aurora Global Database lag is worded "under a second" (quiz q06) vs "about 1 s / around a second" (decisions, cheatsheet); harmless but could be unified.
