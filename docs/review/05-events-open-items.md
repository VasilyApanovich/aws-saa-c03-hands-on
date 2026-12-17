## Resolved
- quiz-data.js m05-q04 (minimum capacity of zero needs a first-instance trigger): option text now says "with a minimum capacity of zero and a queue-depth step policy that launches the first instance", matching the explanation.
- quiz-data.js m05-q05 (visibility-timeout key does not by itself stop a timeout duplicate): stem now states the visibility timeout equals the function timeout and duplicates appear when an invocation runs long or times out, so both keys are needed; decider updated to quote the stem.
- quiz-data.js header comment "select-TWO": confirmed accurate (14 select: 1, 6 select: 2); comment only, no change.
- decisions.html transport table, SNS "Holds data": cell now reads "No (retries only; since 2023 FIFO topics can optionally archive and replay, newer than the exam)". Doc: https://docs.aws.amazon.com/sns/latest/dg/fifo-message-archiving-replay.html
- quiz-data.js deciders q06, q11, q14, q20 paraphrasing the stem: bold phrases rewritten to quote the stem exactly; meaning unchanged.
- tools/render_diagrams.py skipped `class="diagram ev-fig"` figures: already fixed.
- concepts.html API Gateway SVG order (authorizer, throttling, cache): confirmed correct. The authorizer runs before the usage-plan/throttle check, and cached responses are returned only if under throttling limits. Docs: https://repost.aws/knowledge-center/api-gateway-logs and https://aws.amazon.com/api-gateway/faqs/
- concepts.html FIFO topics "its subscribers are SQS queues": SNS FIFO topics now also deliver to SQS standard queues (best-effort order, possible duplicates). Text now says FIFO queues keep order (what the 2022 exam expects), standard queues can subscribe today, and email/SMS/HTTP(S)/push cannot. Doc: https://docs.aws.amazon.com/sns/latest/dg/fifo-message-delivery.html
- concepts.html widget "burst" case vs maxReceiveCount: traced. The burst branch has no failed receives, so maxReceiveCount correctly has no effect; no change.

## Still open
- none
