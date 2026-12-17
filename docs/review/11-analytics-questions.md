# Module 11 (Analytics and ingestion): question and decision-guide review

## Verified
- All 20 questions in `site/modules/11-analytics/quiz-data.js` (14 single, 6 select-2): keys, distractor reasoning, "why" text and decider phrases checked against the stems from service knowledge. No wrong keys found.
- `node --check` passes; Node load asserts 4 options/1 correct or 5 options/2 correct, unique ids, non-empty text/why/decider/takeaway, and no "Select TWO"/"Which TWO" in stems: 0 failures.
- `tools/check_refs.py 11-analytics`: 24 links, 1 redirect fixed, now 0 problems (new URL returned 200 via curl).
- `decisions.html` and `cheatsheet.html` read in full; both still parse. Kinesis limits (1 MB/s in, 2 MB/s out, EFO 2 MB/s per consumer, 24 h default / 365 d max retention) consistent with quiz.
- No AWS documentation lookups were needed.

## Changed
- quiz-data.js m11-q02, q07, q08, q09, q18, q20: "Which TWO ..." stems reworded to "Which combination of ...?".
- quiz-data.js m11-q04: stem said "rendered exactly once" but the key is an SQS standard queue (at-least-once). Stem now says "handled by any one of a fleet" and states rendering is idempotent; decider and SNS "why" updated to match.
- quiz-data.js m11-q11: Snowball Edge distractor "why" now notes Snowball Edge is closed to new customers and Snowcone retired (Nov 2024), while the 2022 exam still treats Snow as the offline answer.
- quiz-data.js m11-q13: Athena distractor claimed Athena "cannot join" Redshift tables; Athena Federated Query can via a connector. Reworded to "does not natively join ... would need a federated query connector".
- quiz-data.js m11-q15: ref redirected; replaced with https://docs.aws.amazon.com/quick/latest/userguide/what-is.html.
- decisions.html, ingest comparison table, MSK "You manage": was "Brokers and storage", contradicting q03 ("AWS operates the brokers"). Now broker count, size and storage, with AWS patching brokers.
- decisions.html, same table, SQS "Consumers": "processed once" implied exactly-once; now "one consumer handles each message, then deletes it".
- decisions.html, Lake Formation vs bucket policies card: "column masking" changed to "column filters" (Lake Formation filters columns; it does not mask them).
- cheatsheet.html, Batch and transfer recap, Snow Family: added the current-availability note next to the exam answer.

## Needs human review
- quiz-data.js m11-q15 and decisions/cheatsheet: the site uses "Amazon Quick (formerly QuickSight)". The docs URL now redirects to /quick/, but the exact current product naming (Quick vs Quick Suite / Quick Sight) was not checked against an announcement.
- quiz-data.js m11-q07 Firehose distractor: says Firehose reading a stream uses the shared read limit (not enhanced fan-out). Believed correct, not doc-confirmed.
- cheatsheet.html DataSync line lists HDFS as a source; not re-confirmed that HDFS locations are still supported.
