# Module 05 (Events and APIs): diagrams, text and widget review

## Verified
- `tools/render_diagrams.py 05-events` only matched lab.html: its regex needs `class="diagram"` exactly, and the six concepts.html figures use `class="diagram ev-fig"`. I rendered them with a patched temp copy (/private/tmp/claude-501/ev/render2.py) that also pulls in the page `<style>`.
- I looked at all 7 diagrams: concepts-1 (decoupling), -2 (SQS lifecycle), -3 (SNS fan-out), -4 (EventBridge), -5 (API Gateway pipeline), -6 (Cognito pools), and lab-1 (pipeline). concepts-1 needed no change.
- concepts.html text checked: SQS settings (visibility 30 s/12 h, long poll 20 s, delay 15 min, retention 1 min to 14 days, 256 KB exam vs 1 MiB now, FIFO 300/3,000, 5-min dedup), SNS, EventBridge, the choosing table, Step Functions standard vs express, MQ/AppFlow, API Gateway types/caching/authorizers, Cognito, idempotency.
- Widget: traced ok, crash (max 1 and 3), poison (max 3) and slow (max 1, 2, 3), then ran build() in node for 4 cases. `node --check` passes.
- Edited files still end with `</html>`, contain no hex colours and have no duplicate ids.

## Changed
- concepts.html, SQS lifecycle SVG: the "receive count +1" label moved from the timeout-return arrow to the ReceiveMessage arrow, because the count goes up on receive, not on timeout. I also widened the DLQ box, since its title filled the whole box.
- concepts.html, SNS fan-out SVG: moved the "filter: type = score" label next to the notify subscription arrow. It used to float under the boxes.
- concepts.html, EventBridge SVG: split the three multi-segment paths. `marker-end` only drew a head on the last segment, so the Step Functions arrow and 4 other arrows had no arrowhead.
- concepts.html, API Gateway SVG: changed the viewBox from 720 to 780 and widened the boxes. "IAM, Cognito, Lambda", "429 when exceeded" and "Lambda, HTTP, AWS" were spilling out of their boxes.
- concepts.html, Cognito SVG: "3 exchange JWT" overlapped the arrow and the Identity pool box. I moved it left and shifted the right-hand boxes so "4 AWS creds" no longer touches the box.
- concepts.html, Amazon MQ paragraph: "active/standby across two AZs" is only true for ActiveMQ. Added that RabbitMQ uses a three-node cluster.
- concepts.html, widget `build()` "slow" case: with maxReceiveCount 1 it showed consumer B receiving the message (count 2). SQS would move the message to the DLQ instead. Added a max < 2 branch whose result is DLQ 1.
- lab.html SVG: added queue-to-Lambda arrows. The final-whistle curve started at the stats queue box and crossed other labels. It now starts at the stats Lambda, goes around the right side, and is labelled "via EventBridge", which matches step 5 of the lab text. I also updated the `<title>`, and changed the viewBox height from 330 to 340.

## Needs human review
- tools/render_diagrams.py: the figure regex misses `class="diagram ev-fig"`, so the six concepts.html diagrams are never rendered. That file was outside my job.
- concepts.html API Gateway SVG: shows the order as authorizer, then throttling, then cache. I did not confirm the real order of the checks.
- concepts.html FIFO topics: "its subscribers are SQS queues". Not confirmed whether SNS FIFO topics can now deliver to standard queues too.
- Widget: did not trace the "burst" case for each maxReceiveCount value. It does not use the value.
