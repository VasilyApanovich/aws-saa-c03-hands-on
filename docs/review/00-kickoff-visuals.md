# 00-kickoff visuals review

## Verified
- Diagrams viewed as PNG: lab.html #1 (tip-off architecture), concepts.html #1 (question anatomy), #2 (four-move method), #3 (global infrastructure), #4 (shared responsibility). decisions.html and cheatsheet.html have no diagrams.
- tools/render_diagrams.py only matches `<figure class="diagram"` exactly, so it skips all four concepts.html figures (`class="diagram ko-fig"`). I rendered them with a temp copy that has a looser regex (/private/tmp/claude-501/rk/render.py).
- concepts.html read in full. Checked: exam format table (65/50, 130 min, 720, compensatory, no penalty), domain weights 30/26/24/20, qualifier table, HA vs fault-tolerant arithmetic (2x3 vs 3x3), global infrastructure terms, the shared responsibility matrix, and the lab tie-in.
- Widget: traced (a) the correct phrase in scenario 1: green, "Solved 1 of 5", saved to store; (b) a wrong phrase in scenario 3: red, feedback, score unchanged; (c) Next then Reset: idx advances, prev/next disabled at the ends, solved cleared. Each of the 5 scenarios has exactly one `ok:true`, and that phrase matches the page's method. `node --check` passes.
- Final checks on concepts.html and lab.html: both end with `</html>`, contain no hex colours and have no duplicate ids.

## Changed
- concepts.html, global-infrastructure SVG: removed the connector from the Region to "Edge locations", because edge locations do not belong to a parent Region.
- concepts.html, the same figure's figcaption: it said all four outer boxes are "managed from a parent Region". It now says only Local Zones, Wavelength and Outposts are; edge locations are a separate global network.
- concepts.html, widget scenario 1 ("48 hours" feedback): "within minutes" no longer implies only Glacier Instant Retrieval. It now also names Flexible Retrieval expedited (1 to 5 minutes).
- concepts.html, widget scenario 4 ("require no code changes" feedback): rewrote the Secrets Manager reasoning. The old text said the other phrase rules it out "more directly", which does not follow, because that option does not store the key on disk.
- lab.html, tip-off SVG: moved the "2 API" label off the arrow (x150,y194). Widened the CloudWatch Logs box to 136 (text centre x672), because the label touched the box edges.

## Needs human review
- concepts.html line 80: the claim that a feature appears on the exam only after it has been GA for "about three months" is unconfirmed. The doc search found nothing; the AWS Certification FAQ may say six months.
- concepts.html figure 1 caption: it counts the EMR cluster as "servers you manage". That holds for EMR on EC2 but is debatable. Redshift is eliminated by the qualifier, which is consistent.
- tools/render_diagrams.py: its regex misses `class="diagram ko-fig"` figures (not my file to edit).
- Widget: a wrong click after the right one leaves both phrases highlighted. This is cosmetic only and I did not change it.
