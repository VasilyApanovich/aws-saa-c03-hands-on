# Time estimates for every module page

Done on 24 November 2026. Every page under `site/modules/*/` now has a time chip in its page head, worked out with the one method below. The module index cards, the module-total chip on each index page, the `hours` field in `site/assets/course.js` (shown on the course hub) and the Module 1 sittings table all quote the same numbers.

## Method

**Study pages (mental model, refresher, many accounts, decision guides, cheat sheet, project design).**

minutes = W / 200 + 1 × reveals + 1 × diagrams + widget minutes + 1 × confusable pairs + 0.5 × traps, rounded to the nearest 5 (never below 5).

- **W:** every word inside `<main>`, including tables, code blocks and the hidden answers of the "check yourself" blocks. Text inside `<svg>`, `<script>` and `<style>` is not counted. 200 words a minute is study reading of dense technical text.
- **Reveals:** each `<details class="reveal">` gets 1 min for trying to recall the answer before opening it, which is what the pages ask.
- **Diagrams:** each `<figure>` gets 1 min to read its labels, since SVG text is not in W.
- **Widgets:** each widget (`*-play`, `iam-sim`, `ko-spot`) gets 5 min. The exception is IAM core: 10 min for the decision simulator (5 presets, about 8 controls) plus 3 min for the request stepper. That makes 13.
- **Confusable pairs:** each `article.pair` gets 1 min. `app.js` collapses each one into a "Tap to check" card. The reader says the difference out loud, opens the card, compares and then rates themselves.
- **Traps:** each `callout trap` gets 0.5 min, counted on decision-guide pages only. The text is not hidden, but the page asks the reader to say why the option fails first.
- **Cheat sheets:** read as a review, using the same formula. All of them come out at 5 min.

**Quizzes.** minutes = words of every stem, option, option explanation ("why"), "What decides it" and "Rule to keep" / 200 + 1 min per question to choose an answer. This assumes study mode, where the index pages tell you to read the reason under every option. It works out at about 2.1–2.5 min a question, or 3.3 for Module 1's longer questions.

**Labs.** These are the reviewers' honest core-path times from `docs/review/OPEN-ITEMS.md` ("Honest timings") and each `labNN-check.md`, as already quoted in `project.html`. They were not re-derived. Six lab pages had drifted from those numbers and were corrected to match them: 02, 06, 08, 09, 10 and 11. Every lab chip now uses the "About X h YY, plus stretch" form.

**Module total (index page chip, `course.js` `hours`).** The total is the sum of the module's page estimates plus the lab core at the upper end of its range, rounded to the nearest quarter hour. Stretch is not included.

**Verification.**
- Word counts were redone with an independent `html.parser` counter. All pages agree within 2%, except two cheat sheets that differ by about 7–10% on symbol tokens; that does not change their rounded value.
- A second reviewer re-checked the six largest pages and the method itself. That review raised three corrections, all adopted:
  - Pairs count 1 min each, not 0.5.
  - Traps were not counted at all.
  - Quiz choice time is 1 min a question, not 0.5.
- The reviewer judged 5 min per widget fair for the refresher (3 widgets, about 15 min of play), the exam trainer and the SCP playground. The IAM simulator needed more.
- About 1,150 words of prose that JavaScript adds to IAM core, and about 910 on the refresher, are not in W. The widget minutes absorb them.

**Outliers, and why they are outliers.**
- Module 1's two mental-model pages (about 10,000 words each) are twice the size of a typical one, which runs 4,400–6,600 words and 45–70 min.
- Module 1's decision guide is about double the others: 6,500 words, 12 pairs and 10 traps.
- Module 13's decision guide has 20 pairs. Module 13's quiz has 40 questions, Module 0's diagnostic 30 and Module 1's quiz 24, against the usual 20.

## Totals

- Core time for all modules: **about 73 hours**. That is 4,395 min: about 33 h of lab core and about 40 h of reading, decision guides, quizzes and cheat sheets. Stretch is extra.
- Before this change the page chips summed to about 26 h of study pages, and quizzes and cheat sheets had no times at all.
- A typical module from 3 to 12 is 4½–5 h core. Module 0 is 6 h, Module 1 is 8½ h (plus 1 h 15 of stretch), Module 2 is 6¼ h and Module 13 is 4½ h.

## Where each time is quoted

- **The page itself:** the first time chip in `.page-head`.
- **The module `index.html`:** a card chip for every page except `project.html`, which is not on the Module 0 index.
- **The module total:** the first chip of the index page head. Module 1 also has its sittings table.
- **`site/assets/course.js`:** the `hours` field of every module, rendered as "N h" on the course hub by `app.js`.
- **`00-kickoff/project.html`:** per-lab core times in the scope table and the lab cards, plus the schedule figure. These already matched the reviewed lab times and were not changed.
- **`docs/authoring.md` and `docs/agent-brief.md`:** these hold authoring targets ("45–60 minutes of study"), not quotes of a page. They were left as they are.

Module 1 sittings, recomputed:
1. IAM core (100) plus lab Parts 0–2 (75): about 3 h.
2. Many accounts (90) plus Parts 3–5 (80) plus the pairs half of the decision guide (about 30): about 3¼ h.
3. The traps half (about 35) plus stretch Parts 6–7 (75) plus Part 8 (10) plus the quiz (80) plus the cheat sheet (5): about 3½ h.

## Table

"Old index card" is the module index's chip for that page before the change. "New" gives the page chip and the index card chip, which now always agree. The basis line ends with the unrounded minutes.

| Page | Old chip | Old index card | New (page / index card) | Basis |
|---|---|---|---|---|
| 00-kickoff/index | — | — | About 6 hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 355 min |
| 00-kickoff/concepts | About 50 min | 45–60 min | About 60 min / About 60 min | 5771 w, 21 reveals, 4 diagrams, widgets 5 min → 58.9 |
| 00-kickoff/project | About 25 min to read | not on index | About 40 min to read / — | 6237 w, 3 reveals, 6 diagrams → 40.2 |
| 00-kickoff/decisions | About 40 min, then use as a reference | 30–40 min | About 35 min, then use as a reference / About 35 min | 3988 w, 10 pairs, 8 traps → 33.9 |
| 00-kickoff/lab | About 2½ hours, plus stretch | About 2½ hours | About 2 h 30, plus stretch / About 2 h 30 | reviewed lab time (OPEN-ITEMS, lab00-check.md) |
| 00-kickoff/quiz | — | — | About 65 min / About 65 min | 30 q, 6859 words → 64.3 |
| 00-kickoff/cheatsheet | — | — | About 5 min / About 5 min | 619 w → 3.1 |
| 01-iam/index | 8–9 hours | — | About 8½ hours, plus 1 h 15 of stretch / — | module total: sum of the rows below, lab at upper end = 505 min |
| 01-iam/concepts | About 70 min | 60–75 min | About 100 min / About 100 min | 10540 w, 26 reveals, 7 diagrams, widgets 13 min → 98.7 |
| 01-iam/multi-account | About 55 min | 45–60 min | About 90 min / About 90 min | 10041 w, 29 reveals, 5 diagrams, 3 pairs, widgets 5 min → 92.2 |
| 01-iam/decisions | About 40 min | 40 min | About 65 min / About 65 min | 6535 w, 13 reveals, 1 diagrams, 12 pairs, 10 traps → 63.7 |
| 01-iam/lab | About 2 h 45, plus 1 h 15 of stretch | About 2 h 45, plus 1 h 15 of stretch | About 2 h 45, plus 1 h 15 of stretch / About 2 h 45, plus 1 h 15 of stretch | reviewed lab time (OPEN-ITEMS, lab01-check.md) |
| 01-iam/quiz | About 45 min | 45 min | About 80 min / About 80 min | 24 q, 11096 words → 79.5 |
| 01-iam/cheatsheet | — | — | About 5 min / About 5 min | 1305 w → 6.5 |
| 02-vpc/index | — | — | About 6¼ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 380 min |
| 02-vpc/refresher | About 50 min | About 50 min | About 90 min / About 90 min | 7117 w, 31 reveals, 6 diagrams, widgets 15 min → 87.6 |
| 02-vpc/concepts | About 70 min | 60–70 min | About 65 min / About 65 min | 6561 w, 22 reveals, 7 diagrams, widgets 5 min → 66.8 |
| 02-vpc/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 3026 w, 7 reveals, 10 pairs, 8 traps → 36.1 |
| 02-vpc/lab | About 2 hours, plus stretch | About 2 h 05 to 2 h 20 | About 2 h 05 to 2 h 20, plus stretch / About 2 h 05 to 2 h 20 | reviewed lab time (OPEN-ITEMS, lab02-check.md) |
| 02-vpc/quiz | — | — | About 45 min / About 45 min | 20 q, 5419 words → 47.1 |
| 02-vpc/cheatsheet | — | — | About 5 min / About 5 min | 772 w → 3.9 |
| 03-ec2/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 290 min |
| 03-ec2/concepts | About 60 min | 45–60 min | About 60 min / About 60 min | 5829 w, 21 reveals, 4 diagrams, widgets 5 min → 59.1 |
| 03-ec2/decisions | About 40 min | 30–40 min | About 40 min / About 40 min | 3679 w, 6 reveals, 10 pairs, 8 traps → 38.4 |
| 03-ec2/lab | About 2 h 20, plus stretch | About 2 h 20 | About 2 h 20, plus stretch / About 2 h 20 | reviewed lab time (OPEN-ITEMS, lab03-check.md) |
| 03-ec2/quiz | — | — | About 45 min / About 45 min | 20 q, 4914 words → 44.6 |
| 03-ec2/cheatsheet | — | — | About 5 min / About 5 min | 804 w → 4.0 |
| 04-containers-lambda/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 290 min |
| 04-containers-lambda/concepts | About 60 min | 45–60 min | About 50 min / About 50 min | 4914 w, 15 reveals, 4 diagrams, widgets 5 min → 48.6 |
| 04-containers-lambda/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 3205 w, 6 reveals, 10 pairs, 8 traps → 36.0 |
| 04-containers-lambda/lab | About 2¼ to 2½ hours, plus stretch | About 2¼ to 2½ hours | About 2 h 15 to 2 h 30, plus stretch / About 2 h 15 to 2 h 30 | reviewed lab time (OPEN-ITEMS, lab04-check.md) |
| 04-containers-lambda/quiz | — | — | About 50 min / About 50 min | 20 q, 5687 words → 48.4 |
| 04-containers-lambda/cheatsheet | — | — | About 5 min / About 5 min | 694 w → 3.5 |
| 05-events/index | — | — | About 4½ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 265 min |
| 05-events/concepts | About 60 min | 45–60 min | About 60 min / About 60 min | 4924 w, 22 reveals, 6 diagrams, widgets 5 min → 57.6 |
| 05-events/decisions | About 40 min | 30–40 min | About 30 min / About 30 min | 2882 w, 4 reveals, 10 pairs, 8 traps → 32.4 |
| 05-events/lab | About 2 hours, plus stretch | About 2 hours | About 2 h, plus stretch / About 2 h | reviewed lab time (OPEN-ITEMS, lab05-check.md) |
| 05-events/quiz | — | — | About 50 min / About 50 min | 20 q, 5690 words → 48.5 |
| 05-events/cheatsheet | — | — | About 5 min / About 5 min | 772 w → 3.9 |
| 06-storage/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 285 min |
| 06-storage/concepts | About 60 min | 45–60 min | About 70 min / About 70 min | 6505 w, 27 reveals, 5 diagrams, widgets 5 min → 69.5 |
| 06-storage/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 2987 w, 4 reveals, 11 pairs, 8 traps → 33.9 |
| 06-storage/lab | About 2 hours, plus stretch | About 2 h 10 | About 2 h 10, plus stretch / About 2 h 10 | reviewed lab time (OPEN-ITEMS, lab06-check.md) |
| 06-storage/quiz | — | — | About 45 min / About 45 min | 20 q, 5210 words → 46.0 |
| 06-storage/cheatsheet | — | — | About 5 min / About 5 min | 877 w → 4.4 |
| 07-databases/index | — | — | About 5 hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 300 min |
| 07-databases/concepts | About 60 min | 45–60 min | About 50 min / About 50 min | 4861 w, 17 reveals, 4 diagrams, widgets 5 min → 50.3 |
| 07-databases/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 2965 w, 4 reveals, 10 pairs, 8 traps → 32.8 |
| 07-databases/lab | About 2½ to 2¾ hours, plus stretch | About 2½ to 2¾ hours | About 2 h 30 to 2 h 45, plus stretch / About 2 h 30 to 2 h 45 | reviewed lab time (OPEN-ITEMS, lab07-check.md) |
| 07-databases/quiz | — | — | About 45 min / About 45 min | 20 q, 4888 words → 44.4 |
| 07-databases/cheatsheet | — | — | About 5 min / About 5 min | 676 w → 3.4 |
| 08-edge/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 285 min |
| 08-edge/concepts | About 60 min | 45–60 min | About 60 min / About 60 min | 5267 w, 23 reveals, 5 diagrams, widgets 5 min → 59.3 |
| 08-edge/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 2991 w, 6 reveals, 10 pairs, 8 traps → 35.0 |
| 08-edge/lab | About 2¼ hours, plus stretch | About 2¼ hours | About 2 h 10 to 2 h 20, plus stretch / About 2 h 10 to 2 h 20 | reviewed lab time (OPEN-ITEMS, lab08-check.md) |
| 08-edge/quiz | — | — | About 45 min / About 45 min | 20 q, 5428 words → 47.1 |
| 08-edge/cheatsheet | — | — | About 5 min / About 5 min | 667 w → 3.3 |
| 09-data-protection/index | — | — | About 5 hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 295 min |
| 09-data-protection/concepts | About 60 min | 45–60 min | About 60 min / About 60 min | 5882 w, 22 reveals, 4 diagrams, widgets 5 min → 60.4 |
| 09-data-protection/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 3102 w, 4 reveals, 10 pairs, 8 traps → 33.5 |
| 09-data-protection/lab | About 2½ hours, plus stretch | About 2½ hours | About 2 h 25, plus stretch / About 2 h 25 | reviewed lab time (OPEN-ITEMS, lab09-check.md) |
| 09-data-protection/quiz | — | — | About 50 min / About 50 min | 20 q, 5663 words → 48.3 |
| 09-data-protection/cheatsheet | — | — | About 5 min / About 5 min | 804 w → 4.0 |
| 10-resilience/index | — | — | About 5 hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 300 min |
| 10-resilience/concepts | About 60 min | 45–60 min | About 55 min / About 55 min | 5208 w, 19 reveals, 4 diagrams, widgets 5 min → 54.0 |
| 10-resilience/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 3070 w, 4 reveals, 10 pairs, 8 traps → 33.4 |
| 10-resilience/lab | About 2½ hours, plus stretch | About 2 h 20 to 2 h 35 | About 2 h 20 to 2 h 35, plus stretch / About 2 h 20 to 2 h 35 | reviewed lab time (OPEN-ITEMS, lab10-check.md) |
| 10-resilience/quiz | — | — | About 50 min / About 50 min | 20 q, 5570 words → 47.9 |
| 10-resilience/cheatsheet | — | — | About 5 min / About 5 min | 682 w → 3.4 |
| 11-analytics/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 280 min |
| 11-analytics/concepts | About 55 min | 45–60 min | About 50 min / About 50 min | 5005 w, 14 reveals, 4 diagrams, widgets 5 min → 48.0 |
| 11-analytics/decisions | About 40 min | 30–40 min | About 35 min / About 35 min | 2831 w, 4 reveals, 12 pairs, 8 traps → 34.2 |
| 11-analytics/lab | About 2¼ hours, plus stretch | About 2¼ hours | About 2 h 20, plus stretch / About 2 h 20 | reviewed lab time (OPEN-ITEMS, lab11-check.md) |
| 11-analytics/quiz | — | — | About 50 min / About 50 min | 20 q, 6250 words → 51.2 |
| 11-analytics/cheatsheet | — | — | About 5 min / About 5 min | 654 w → 3.3 |
| 12-cost/index | — | — | About 4¾ hours, plus stretch / — | module total: sum of the rows below, lab at upper end = 290 min |
| 12-cost/concepts | About 60 min | 45–60 min | About 55 min / About 55 min | 5271 w, 20 reveals, 3 diagrams, widgets 5 min → 54.4 |
| 12-cost/decisions | About 40 min | 30–40 min | About 30 min / About 30 min | 2898 w, 4 reveals, 10 pairs, 8 traps → 32.5 |
| 12-cost/lab | About 2½ hours, plus stretch | About 2½ hours | About 2 h 30, plus stretch / About 2 h 30 | reviewed lab time (OPEN-ITEMS, lab12-check.md) |
| 12-cost/quiz | — | — | About 50 min / About 50 min | 20 q, 5565 words → 47.8 |
| 12-cost/cheatsheet | — | — | About 5 min / About 5 min | 693 w → 3.5 |
| 13-exam/index | — | — | About 4½ hours / — | module total: sum of the rows below, lab at upper end = 275 min |
| 13-exam/concepts | About 50 min | 45–60 min | About 45 min / About 45 min | 4380 w, 16 reveals, 4 diagrams, widgets 5 min → 46.9 |
| 13-exam/decisions | About 45 min | 30–40 min | About 45 min / About 45 min | 3190 w, 4 reveals, 20 pairs, 12 traps → 46.0 |
| 13-exam/lab | About 95 minutes | About 95 minutes | About 1 h 35 / About 1 h 35 | reviewed lab time (OPEN-ITEMS, lab13-check.md) |
| 13-exam/quiz | — | — | About 85 min / About 85 min | 40 q, 9007 words → 85.0 |
| 13-exam/cheatsheet | — | — | About 5 min / About 5 min | 1219 w → 6.1 |
