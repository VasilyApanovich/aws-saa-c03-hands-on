# Module 12 (cost and migration): visuals review

## Verified
- Diagrams rendered and inspected: concepts-1 (data-transfer map), concepts-2 (shared vs per-AZ NAT), concepts-3 (migration service map), lab-1 (tagging, budget, Spot ASG). Captions match the pictures; paths 1-7 match the table colours (free green, charged red).
- tools/render_diagrams.py only matches `<figure class="diagram">` exactly, so it skips the three concepts.html figures (`class="diagram ct-fig"`). They were rendered with a temp copy using a relaxed regex.
- concepts.html text checked: meters, data-transfer rules, NAT and endpoint costs, purchase options and discounts, Compute Optimizer and Trusted Advisor, S3 class minimums, gp3, EFS lifecycle, database levers, cost tools, seven Rs, migration services, the 100 TB / 1 Gbps arithmetic (about 9.3 days), and Storage Gateway / Outposts.
- Checked against AWS docs: Database Savings Plans (Dec 2025, 1-year term), the AWS Transform MGN name (formerly Application Migration Service), and FSx File Gateway closed to new customers (Oct 28, 2024).
- Widget (data-transfer quiz): traced "Internet upload into EC2" + Free (FREE, correct), "Private EC2 to S3 via a NAT gateway" + Free (CHARGED, Not quite, NAT processing), and "VPC peering same AZ" + Charged (FREE, Not quite). Score counts only the first answer per path, and "Random path" always picks a different path. All 15 verdicts agree with the page table. `node --check` passes.
- Final checks on concepts.html: ends with </html>, no hex colours, no duplicate ids.

## Changed
- concepts.html, data-transfer SVG: moved the numbered markers 1 (cy 58->46), 4 (366,232 -> 382,224), 5 (cy 112->102) and 6 (cx 190->178). They had sat on their arrows.
- concepts.html, "Cost visibility" table, CUR row: "Amazon Quick" -> "Amazon QuickSight (now part of Amazon Quick Suite)". The exam name is now given alongside the current one.
- concepts.html, "Hybrid options" table: FSx File Gateway marked as closed to new customers since October 2024.
- concepts.html, "In the lab": the tags were `project`/`team` but are now `team`/`module`, to match lab.html and its diagram.

## Needs human review
- tools/render_diagrams.py: widen the figure regex so `diagram ct-fig` figures render (outside this job's files).
- concepts-1: marker 4 now touches the AZ a dashed border (cosmetic).
- concepts.html, Cost Explorer row: "up to about a year of forecast" was not checked; the horizon may now be longer.
- concepts.html, the Quick Suite rename is from memory and was not checked against docs.
- decisions.html and cheatsheet.html have no diagrams, and their text was not in scope.
