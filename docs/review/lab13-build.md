# Lab 13 build note: capstone review

## What the page is
`site/modules/13-exam/lab.html` replaces the plan sketch. No stack, no tool, no deploy. Seven parts:
1. **Orientation** (5 min): one inline SVG of Courtside as built (platform stacks green and solid, session stacks blue and dashed, stretch-only stacks as muted text, a one-way arrow), a "how to use this page" callout, and one optional step (`courtside.py ready 13`, `open`).
2. **Component rounds** (45 min): 13 rounds (Labs 0–12), 3 prompts each (why this and not that / how it fails / costs, scales or secures), each with a `details.reveal` model answer and three rating buttons (Got it / Shaky / Missed) saved with `SAA.store` as `rate:m13:lab:rNN-k`, the same `<kind>:<module>:<page>:<id>` shape as `step:` keys. `done:` keys (hub progress) are untouched.
3. **Change one constraint** (12 min): 8 scenarios (traffic ×10, data residency, public writes, readers in a second Region, fresher analytics, no servers to patch, customer managed keys everywhere, Region recovery in an hour), 4 options each, exactly one right, an explanation on every option, reusing the quiz's `.q-opt` styles; resettable, not saved.
4. **Lose an AZ** (8 min): 12 pieces, predict keeps / degrades / stops, then the reason. Includes the honest gaps: Aurora's single instance, the single NAT gateway, one-AZ SSM endpoints, the one-AZ waste subnet.
5. **Halve the budget** (10 min): always-on and session cost tables with a "how sure" column, two saved notes (`note:m13:lab:…`), a reasoned answer tied to the exam's cost levers.
6. **Scorecard** (5 min): table of the 39 ratings, the weakest components (missed first, then shaky) with links to that module's `concepts.html`, `decisions.html`, `quiz.html`, and a reset behind `window.confirm`.
7. **Wrap up** (5 min): `status`; then keep it (about $2/month), `off` (with `--dry-run`), or `teardown` (with `--dry-run`), and what teardown leaves behind. Three "check yourself" questions.
Total 90 min (chip "About 90 minutes"; the test checks the sum). Honest estimate: 90–105 min; the rounds are the risk (39 prompts at about a minute each, more if the learner writes answers).

## Where the facts came from
- Platform shape, routes, parameters: `docs/lab-contract.md` §1, §3, §5, §10; `site/modules/00-kickoff/project.html`.
- Each round: that lab's `labNN-build.md` and `labNN-check.md` (what was built and changed in review), plus that lab's page for wording (Lab 7 failover and DNS, Lab 9 SSE-KMS replication and WAF targets, Lab 10 Part 6 AZ table and Part 7 DR strategies, Lab 5 pollers). Lifecycle numbers from `infra/policies/lab06-solutions/film-lifecycle.json`.
- Scenario explanations: the same notes plus module pages already reviewed (HTTP vs REST API: 05/13 decisions; DynamoDB capacity modes: 07 decisions; Intelligent-Tiering fee: 06; S3 website endpoint HTTP only: 08; zonal NAT gateway: 02 concepts; Fargate and patching: 04; AWS managed key policy: 09; Spot two-minute notice: 12 concepts).
- Wrap-up commands and flags: `.venv/bin/python tools/courtside.py <cmd> --help` (offline); teardown order, pre-destroy hooks, cleanups (lab06 legal holds, lab09 GuardDuty off, lab12 route table and budget message) and the `status` output text read from `tools/courtside.py` and the lab tools.
- No AWS documentation lookups were needed (0 of 12 used); nothing called AWS.

## What I could not verify (marked on the page)
- Every price the notes mark as unverified: Session-Fleet, Fargate, GameDay hourly costs, RDS Proxy rate, us-west-2 equal to US East examples, SQS over-allowance price, the Aurora rotation wake (~$0.10/month, "probable").
- PITR restore of at least 20 minutes (re:Post only, said so).
- The labs have not been deployed: failure stories describe the designed break and the reviewed fix, not an observed run. The opening callout says so.
- Scenario 5's "within a couple of seconds" for SQS to Lambda: reasoned, not measured.

## Checker
`tools/check_lab.py 13` required the verification callout word for word, but its claims (stacks synthesize, CLI parsed every command, a reviewer walked the steps against the code) are false for a lab with no stack. Smallest fix: `check_page` skips that requirement for `NO_STACK_LABS` (one branch); tests in `tests/checker/test_checker_pages.py` (no-stack lab passes without it; a lab with stacks still fails). The page uses its own honest "How this page was checked" callout. The references check rightly refused a `cdk destroy Courtside-Scouting` command in Part 5; the cut is now described in prose.
`check_lab.py 13 -v`: PASS (page, references, cli, zsh; the rest skipped, no stack). `pytest tests/lab13`: 11 pass; `tests/checker`: 46 pass.

## Browser check (built-in browser, `localhost:8765`)
Rated two prompts, opened a reveal, answered a scenario and an AZ row, reloaded: ratings, chip and scorecard survived; weakest list and links rendered; reset with confirm cleared every `rate:m13:lab:` key. No console messages. Light and dark themes checked on the diagram; 375 px width has no horizontal scroll (the diagram scrolls inside its figure). Not checked: keyboard-only walk-through and a screen reader.

## Found elsewhere (not edited)
- `site/modules/13-exam/index.html` still calls the lab "Lab plan … A design sketch … Plan only", and its verification callout says "The lab is a plan only".
- `project.html` cost section: omits the SQS polling (tens of cents/month, Lab 5 check) and the rotation wakes; says the key rises "to $2" (Lab 9 check: up to $3 after the second rotation); its Fargate row prices 0.25 vCPU x86 while Lab 4 runs 0.5 vCPU / 1 GB ARM64; it lists NAT for Lab 3, which uses interface endpoints instead. Its lab table still says 2 h core for Labs 7–12, whose reviewed chips now say 2¼–2½ h (total above the stated 28 h).
- Contract §8 item 2 (the callout) and §10 Lab 13 ("what it is" as a prompt kind) predate this brief; §8 could say the callout is for labs with stacks.
- `courtside.py status` still does not sweep DynamoDB tables or alarms (Lab 10 check); the wrap-up says so.
