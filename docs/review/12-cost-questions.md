# Review: Module 12 (Cost optimization and migration) questions and decision guides

## Verified
- Read all 20 questions in `site/modules/12-cost/quiz-data.js` (14 single, 6 select-2): keys, distractor "why" text, decider phrases against stems. No stem contained "Select TWO"/"Which TWO".
- AWS docs search (4 lookups): S3 lifecycle no longer transitions objects < 128 KB by default (since Sept 2024); Deep Archive adds 40 KB billed metadata per object; MGN renamed AWS Transform MGN (June 2026, so cheatsheet and q14 naming are right); Trusted Advisor now has right-sizing checks fed by Compute Optimizer / Cost Optimization Hub, and the "Business Support+" plan name exists.
- `python3 tools/check_refs.py 12-cost`: 1 redirect fixed, re-run shows 0 problems.
- `node --check` passes; Node load check: 20 questions, unique ids, correct option/answer counts, non-empty text/why/decider/takeaway.
- Read `decisions.html` and `cheatsheet.html`; no contradictions with the quiz found beyond the items below.

## Changed
- quiz-data.js m12-q06: Trusted Advisor distractor "why" said TA gives no per-resource right-sizing; now says its newer checks only relay Compute Optimizer findings (which need opt-in anyway).
- quiz-data.js m12-q08: key now says "Batch each day's records into larger objects" before the Deep Archive lifecycle rule; "why" explains per-object transition fees, 40 KB metadata overhead, and the 128 KB lifecycle default. Without batching, few-KB objects would not transition by default and would cost more in Deep Archive than in Standard. Glacier IR distractor also notes the 128 KB minimum billable size; takeaway says "batch them first".
- quiz-data.js m12-q14: ref URL changed to https://docs.aws.amazon.com/mgn/latest/ug/what-is-mgn.html (old one redirected); Application Discovery Service distractor notes it is closed to new customers.
- quiz-data.js m12-q16: Snowball distractor notes Snowball Edge is closed to new customers.
- cheatsheet.html "Migration tools": Application Discovery Service, Migration Hub and Snowball Edge marked closed to new customers (still on the exam).
- decisions.html keyword map, Snowball Edge row: same current-vs-exam note.

## Needs human review
- quiz-data.js m12-q08: the key option is now visibly longer and more specific than the distractors, which may hint at the answer. Consider whether the stem should instead say records are already batched.
- quiz-data.js m12-q11: DynamoDB on-demand prices were cut about 50% in Nov 2024. The exam answer (provisioned + reserved for steady traffic) still stands, but the margin is smaller. Not noted on the page.
- quiz-data.js m12-q10: Aurora Serverless v2 can now scale to 0 ACU (auto-pause). This strengthens the key but is not mentioned.
- quiz-data.js m12-q17 and cheatsheet: the "November 2025" date for Snowball Edge closing to new customers was not re-checked in docs (the closure itself was confirmed beforehand).
- quiz-data.js m12-q19: the second key ("Keep ... discount sharing turned on") describes keeping a default rather than an action, so a strict reader could argue about it.
