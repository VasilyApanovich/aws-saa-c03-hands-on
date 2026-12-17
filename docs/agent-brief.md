# Brief for module-writing agents

You are writing part of one module of Courtside, a local static study site for the AWS Certified Solutions Architect - Associate exam (SAA-C03). The reader is an experienced software engineer with some AWS exposure who wants to understand, not memorize.

## Do this, in this order

1. Read `docs/authoring.md` (the page contract: voice, skeleton, components). Follow it exactly.
2. Read your module's section in `docs/course-outline.md`.
3. Skim the reference for your role in Module 1 (first 120 lines is enough for structure and tone; do not read whole files):
   - concepts role: `site/modules/01-iam/multi-account.html`
   - decisions role: `site/modules/01-iam/decisions.html` and `site/modules/01-iam/cheatsheet.html`
   - quiz role: the header comment of `site/assets/quiz.js` and the first two questions of `site/modules/01-iam/quiz-data.js`
4. Write your file(s) in one pass. Run the validation for your role. Fix what fails. Report in under 120 words: files written, anything you were unsure of.

## Budget: be fast

- You have about 15 minutes. Write from what you know.
- At most 5 documentation lookups, only for facts that change (limits, defaults, renamed services, retired features). Use ToolSearch `select:mcp__plugin_aws-core_aws-mcp__aws___search_documentation` or WebFetch on docs.aws.amazon.com. If you are unsure of a number and cannot check it, leave the number out.
- Do not open a browser, do not call AWS APIs, do not install anything, do not edit any file other than the ones assigned to you. Temporary files go under the system temp folder (`$TMPDIR`).

## Current names and facts (use these)

IAM Identity Center (was AWS SSO). Amazon Data Firehose (was Kinesis Data Firehose). Amazon Managed Service for Apache Flink (was Kinesis Data Analytics). Amazon Quick (was QuickSight). Amazon SageMaker AI. AWS Application Migration Service is now also called AWS Transform MGN. Simple AD is closed to new customers. SCPs: 10,240 characters, 10 per target. Exam: SAA-C03, 65 questions (50 scored), 130 minutes, pass 720/1000; domains: 1 Secure 30%, 2 Resilient 26%, 3 High-performing 24%, 4 Cost-optimized 20%. A feature must be generally available for 3 months before it can appear. The exam was written in 2022, so mark anything newer with a "Newer feature" callout and keep it at recognition level.

## Roles

### concepts → `site/modules/<slug>/concepts.html`
`data-page="concepts"`, eyebrow "Module N · Mental model". The teaching page: a reader who finishes it can predict how the services behave and why. 45–60 minutes of study, 45–70 KB. Sections from the outline, each `<h2>` with a short id, each major section ending in a "check yourself" block. At least three inline SVG diagrams (helper classes only, no hex colours, no overlapping labels). One small interactive widget if the outline names one (plain ES5 script at the end of the body, after the app.js tag). Every rule comes with its reason. "Exam trap" and "Rule to keep" callouts where they earn their place. End with a short section `in-the-lab` that links the ideas to the module's lab idea.

### decisions → three files in `site/modules/<slug>/`
- `decisions.html` (`data-page="decisions"`, eyebrow "Module N · Decision guides"): no re-teaching. Sections `how-to-read` (what to look for in this topic's questions, with one short worked original scenario), `keyword-map` (about 15 rows: phrase in the question → what it points to → why), `decision-guides` (four to six `compare` tables, each followed by a "Rule to keep"), `pairs` (eight to ten confusable pairs with ids `pair-mNN-…`), `traps` (eight `callout trap` items). 30–45 KB.
- `cheatsheet.html` (`data-page="cheatsheet"`, eyebrow "Module N · Cheat sheet"): one dense printable page of compact cards in a page-local grid, with a "Print this page" button. Only numbers you are sure of. 10–16 KB.
- `lab.html` (`data-page="lab"`, eyebrow "Module N · Lab plan"): a PLAN, not a walkthrough. Start with `<div class="callout trap"><span class="label">Plan only</span><p>This lab is a design sketch. The code is not written and nothing here has been tested. It will be built and validated in a later session.</p></div>`. Then: what you build and why it matters for the exam, an architecture sketch (one SVG), the parts in order with the AWS features each one exercises, two or three break-and-fix ideas, cost risks and teardown notes. Infrastructure would be CDK in TypeScript; runtime code Python. 6–10 KB. No step-by-step commands.

### quiz → `site/modules/<slug>/quiz-data.js`
`window.SAA_QUIZ = window.SAA_QUIZ || {}; window.SAA_QUIZ["mNN"] = { title: "…", questions: [ … ] };` as a classic script. 20 original scenario questions unless the outline says otherwise: 14 single-answer (four options) and 6 "select TWO" (five options, `select: 2`). Ids `mNN-q01` …. Follow the "Quiz questions" standards in the authoring guide. `topic` is one of four to six labels you choose for the module. `text`, `why`, `decider`, `takeaway` are inline HTML with no `<p>`; `stem` uses `<p>`. Do not write "Select TWO" in the stem (the engine prints it). One or two `refs` per question to docs.aws.amazon.com pages you are confident exist (top-level user-guide pages are fine). Mix difficulty; in about a third, one constraint flips the obvious answer.

Validation: `node --check <file>`, then a short Node script that loads the file with `global.window = {}` and asserts the count, unique ids, 4 options/1 correct or 5 options/2 correct, and non-empty `text`, `why`, `decider`, `takeaway` everywhere.

## Validation for HTML roles

For each file: it ends with `</html>`; `grep -c '#[0-9a-fA-F]\{6\}'` prints 0; if it has an inline script, extract it to a temp file and run `node --check`.
