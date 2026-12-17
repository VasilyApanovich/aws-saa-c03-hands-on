# Review: 04-containers-lambda questions and decision guides

## Verified
- All 20 questions in `quiz-data.js` (14 single, 6 select-2): key, distractors, every "why", and that each decider phrase appears in the stem. No wrong keys found.
- AWS docs lookups (2 of 6): App Runner availability (closed to new customers 30 April 2026, What's New 2026/03); ECS Managed Instances GPU support (managed-instances-gpu.html).
- `python3 tools/check_refs.py 04-containers-lambda`: 1 redirect before, 0 problems after (22 links); new URLs confirmed 200 with curl.
- `decisions.html` and `cheatsheet.html` read in full; Lambda limits, invocation/failure tables, concurrency, edge-code and role facts are consistent with the quiz.
- `node --check` passes; Node load asserts 4 options/1 correct or 5/2, unique ids, non-empty text, why, decider, takeaway: 0 problems.

## Changed
- quiz-data.js m04-q05, q12, q14, q18, q19, q20: "Which TWO ..." stems reworded to "Which combination of ...?".
- quiz-data.js m04-q03: decider now says EC2 launch type is the only answer among the options and notes ECS Managed Instances (2025) also runs GPU tasks; replaced redirecting launch_types.html ref with ecs-gpu.html and added managed-instances-gpu.html.
- quiz-data.js m04-q09: correct option's "why" and takeaway note App Runner closed to new customers on 30 April 2026 while the 2022 exam still keys it.
- decisions.html keyword map: App Runner row gets the same availability note; GPU row notes ECS Managed Instances.
- cheatsheet.html "Recognize the names": App Runner line gets the availability note.

## Needs human review
- quiz-data.js m04-q07: ECS Anywhere needs connectivity to the Region control plane; the stem's "poor connectivity" could suggest disconnected operation (Outposts / EKS Anywhere). Key is the intended lesson; consider softening to "unreliable latency" wording.
- quiz-data.js m04-q12: "API Gateway's integration timeout is far shorter" is true by default (29 s), but REST regional/private APIs can now request a higher limit; wording still holds versus 15 minutes.
- decisions.html guide 3 and cheatsheet: App Runner is still presented as a live option elsewhere (pair tables, takeaways); AWS's suggested successor (ECS Express Mode) was not verified or added.
- quiz-data.js m04-q18: CloudFront Functions can now change the origin from a viewer-request function (no network calls, so the DynamoDB lookup still rules them out); key unaffected.
