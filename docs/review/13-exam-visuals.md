# 13-exam visuals review

## Verified
- Diagrams viewed: lab.html #1 (Courtside architecture); concepts.html #1 (miss buckets), #2 (two-pass timeline), #3 (elimination funnel), #4 (cross-domain patterns). decisions.html and cheatsheet.html have no SVG.
- tools/render_diagrams.py matches only `<figure class="diagram">` exactly, so it skips all four concepts.html figures (`class="diagram ex-fig"`). I rendered them with a temporary copy of the script that has a looser regex (/private/tmp/claude-501/r13/render.py).
- Text in concepts.html: exam format (65/50/15, 130 min, 720/1000), domain weights 30/26/24/20, results within 5 business days, compensatory scoring, the three worked scenarios (gateway endpoint plus role; SQS buffer; lifecycle to Deep Archive with 12 h retrieval), Intelligent-Tiering archive tiers being opt-in, the tie-breakers and the patterns table.
- Widget (triage trainer) traced by hand for three cases: a correct pick (item 1 -> queue: score +1, "Right."), a wrong pick (item 2 -> queue: cache marked right, queue marked wrong, "Not quite."), and a timeout (pick null: "Time is up.", "no answer" in the summary). All 10 item answers and explanations match the patterns table. node --check passes.
- Final checks: concepts.html ends with </html>, has no hex colours and no duplicate ids.

## Changed
- concepts.html, patterns diagram (#4): row 1 label "tightly coupled" shortened to "coupled", and the left connector lines now start at x=274 instead of 262. Before this, the row 1 label overlapped its connector line and the row 2 label touched its line. Re-rendered: the overlap is gone.
- concepts.html, check-yourself on Aurora vs RDS for MySQL: the answer said Aurora "supports more read replicas". RDS for MySQL now allows 15 read replicas (per AWS docs), so the count no longer decides it. The answer now gives both: exam-era material says 5 vs 15, but the real deciding difference is shared storage and lower replica lag.
- concepts.html, exam interface "No penalty" bullet: "at least a one-in-four chance" was wrong for select-TWO questions. It now says one in four on single-answer questions and lower on select-TWO.

## Needs human review
- tools/render_diagrams.py (outside this job): its regex should also accept `class="diagram ..."`. Until then, concepts.html diagrams are never rendered by the standard run.
- lab.html diagram #1: the Cognito box has no arrows. This is probably intentional (sign-in sits beside the flow), but it is ambiguous. No edit was made.
- The widget's localStorage best-score path (SAA.store) was not traced. It depends on assets/app.js.
