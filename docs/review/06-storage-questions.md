# Module 06 Storage: question and decision-guide review

## Verified
- All 20 questions in `site/modules/06-storage/quiz-data.js` (14 single, 6 select-2): key, each distractor's "why", and that each decider names a phrase from the stem. All keys judged the single best (or two best) answer; no key changed.
- `python3 tools/check_refs.py 06-storage`: 24 links, 0 problems. No link changes needed.
- `decisions.html` and `cheatsheet.html` read against the quiz and each other (classes, minimum durations, retrieval times, replication, Object Lock, encryption, file services, hybrid transfer).
- AWS docs lookup (1): SSE-C disabled by default on new general purpose buckets since April 2026 (S3 User Guide, "Default SSE-C setting for new buckets FAQ").
- `node --check` passes; Node load asserts 4 options/1 correct or 5 options/2 correct, unique ids, non-empty text, why, decider, takeaway: all OK. HTML parsed without error.

## Changed
- quiz-data.js m06-q06, q08, q11, q15, q16, q20: stem "Which TWO ..." reworded to "Which combination of ...?".
- quiz-data.js m06-q14: correct option's why now says a 24-hour URL needs long-lived signing credentials (IAM user key, up to 7 days); URLs signed with temporary role credentials stop at session end.
- quiz-data.js m06-q20: Snowball Edge distractor why and takeaway note it is closed to new customers (Nov 2025) while the 2022 exam still expects it.
- quiz-data.js deciders q07, q11, q12, q13, q15, q16, q17, q19, q20: bolded phrases changed to wording actually in the stem (they were paraphrases).
- decisions.html storage-class table, AZ row: Standard-IA "Three" -> "At least three" (matches cheatsheet).
- decisions.html SSE pair card and cheatsheet.html encryption table: SSE-C is off by default on new buckets since April 2026 (exam predates this).
- cheatsheet.html replication: RTC SLA stated precisely as 99.9% of objects within 15 minutes.

## Needs human review
- quiz-data.js m06-q10: governance-mode distractor is defensible in practice (lawyers with bypass permission could release early); key (legal hold) is still the intended best answer.
- quiz-data.js m06-q19: EFS distractor says EFS has "no built-in link to an S3 bucket"; true for the exam, not re-checked against 2026 EFS/S3 integrations.
- decisions.html Snow trap and cheatsheet traps: date "7 November 2025" for Snowball Edge maintenance not re-verified (closure itself is confirmed).
- cheatsheet.html S3 basics: "Single PUT up to 5 GB" is right; maximum object size was not checked for post-2022 changes.
