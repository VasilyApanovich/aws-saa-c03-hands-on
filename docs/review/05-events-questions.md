# Module 05 (Events and APIs): question and decision-guide review

## Verified
- All 20 questions in site/modules/05-events/quiz-data.js read in full: keys, distractor "why" text, deciders against stem wording.
- AWS docs lookups (2): EventBridge cross-account targets (2025 launch: Lambda, SQS, SNS, Kinesis, API Gateway in another account); Auto Scaling SQS backlog-per-instance metric math (ApproximateNumberOfMessagesVisible / GroupInServiceInstances).
- Other facts checked from knowledge: visibility timeout default 30 s / max 12 h, retention 4 d (1 min-14 d), delay max 15 min, long poll 20 s, FIFO dedup 5 min, Lambda SQS 6x visibility guidance, Step Functions Standard 1 year / Express 5 min and semantics, API Gateway REST vs HTTP feature split, cache TTL 300 s, private API needs resource policy, Cognito user vs identity pool. SQS 1 MiB vs exam 256 KB is stated on the cheat sheet.
- decisions.html and cheatsheet.html read in full; no contradictions with the quiz found beyond the item below.
- tools/check_refs.py 05-events: 1 redirect fixed, re-run shows 0 problems; new URL returns 200.
- node --check passes; Node load asserts 20 questions, option/correct counts, unique ids, non-empty text/why/decider/takeaway: OK.

## Changed
- quiz-data.js m05-q03: ref URL FIFO-queues.html (redirected) -> sqs-fifo-queues.html.
- quiz-data.js m05-q04: key "why" now says a minimum of zero needs a queue-depth step policy to launch the first instance (backlog per instance is undefined at 0 instances); decider now quotes stem phrases.
- quiz-data.js m05-q05: visibility-timeout "why" corrected (Lambda already requires visibility >= function timeout; 6x covers batching/throttling/retries; the timed-out message is still retried, hence idempotency). Stem reworded to "Which combination of actions".
- quiz-data.js m05-q09: decider rewritten to quote phrases actually in the stem.
- quiz-data.js m05-q10: key "why" mentions 2025 direct cross-account targets and why bus-to-bus is still right (consumer-owned rules). Stem reworded.
- quiz-data.js m05-q16, q17, q19: "Which TWO" stems reworded to "Which combination of ...?" (q17 keeps MOST securely from its qualifier).
- quiz-data.js m05-q20: stem reworded; Lambda authorizer "why" no longer says caching per token (a token-keyed cache would reuse one ticket's decision for another); advises request authorizer with path in identity sources or caching off.
- cheatsheet.html EventBridge card: cross-account line now gives the exam answer (bus to bus) and the 2025 direct-target option.

## Needs human review
- quiz-data.js m05-q04: "minimum capacity of zero" in the key is workable only with the extra step policy; consider whether the option text itself should mention it.
- quiz-data.js m05-q05: the visibility-timeout key does not by itself stop a duplicate caused by a function timeout; it is the AWS-recommended setting and no distractor is better, but a sharp reader may object.
- quiz-data.js header comment says "select-TWO" (comment only, not shown).
- decisions.html transport table: SNS "Holds data: No (retries only)" ignores SNS FIFO message archiving (2023); acceptable for the exam, not changed.
- Several deciders (q06, q11, q14, q20) paraphrase the stem rather than quote it exactly; meaning is intact, left as is.
