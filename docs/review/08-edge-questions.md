# Module 08 (DNS and edge): question and guide review

## Verified
- All 20 questions in `site/modules/08-edge/quiz-data.js` (14 single, 6 select-two): key, each distractor's "why", and that each decider names stem phrases.
- `decisions.html` and `cheatsheet.html` read in full and cross-checked against the quiz; no contradictions found apart from the CloudFront static-IP point below.
- AWS docs search (3 lookups): CloudFront price class docs, CloudFront Anycast static IP lists (exist, allowlisting use case, monthly fee), ACM exportable public certificates (exist).
- `tools/check_refs.py 08-edge`: 21 links, 0 problems after fix. New URL confirmed 200 with curl.
- `node --check` passes; Node load asserts 20 questions, unique ids, correct option/answer counts, non-empty text/why/decider/takeaway, no "Which TWO" in stems.

## Changed
- quiz-data.js m08-q02, q07, q09, q10, q13, q16: "Which TWO ..." stems reworded to "Which combination of ...?" (page prints "Select TWO.").
- quiz-data.js m08-q07, weighted distractor "why": said weight 0 "can be made to work"; now explains it fails as written (no health check or Evaluate Target Health, so the weight-0 record is never returned). Removes a defensible distractor.
- quiz-data.js m08-q14, export distractor "why": "public ACM certificates cannot be exported" is outdated; now states exportable public certificates exist since 2025 (paid, not on the 2022 exam) and why the option still loses.
- quiz-data.js m08-q19, CloudFront distractor "why": now mentions CloudFront Anycast static IPs (late 2024) and that the custom UDP protocol still rules CloudFront out.
- quiz-data.js m08-q12 ref: PriceClass.html redirected to the pricing page; replaced with Distribution settings page, #DownloadDistValuesPriceClass anchor.
- decisions.html, worked example option B: "IP ranges large and change" qualified with the same Anycast static IP note (exam vs today).

## Needs human review
- quiz-data.js m08-q06: Global Accelerator distractor relies on "budget does not allow" a load balancer extending to GA cost; reasonable but implied, not stated.
- cheatsheet.html "Newer features": could also list CloudFront Anycast static IPs and ACM exportable certificates; not added (no wrong statement, keep edits minimal).
- decisions.html Lambda@Edge "Runs at: Regional edge caches" is the usual simplification; not checked against docs.
