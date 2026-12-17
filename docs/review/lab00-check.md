# Lab 00 cold-read check

## Verified, and how
- `check_lab.py 00 -v`: passes before and after my changes (11 checks; warnings: cfn-lint W3005 on CDK's own custom resources, the extra `GET /api/{proxy+}` route, two Part 1 commands the parser cannot run: `aws configure sso` (interactive) and `aws configure get` (local only)).
- Walked every step from a Mac with only the CLI signed in to the management account. Traced `courtside.py doctor` (offline: one FAIL for the missing `sandbox` profile, one `opt` for `lab.config.json`; matches the page) and `init` (needs both profiles; region from the profile) in code.
- Output shapes checked in botocore: `organizations` CreateAccount/ListCreateAccountStatus/ListParents/MoveAccount errors, `sso-admin` CreateAccountAssignment and DescribeAccountAssignmentCreationStatus (`AccountAssignmentCreationStatus.RequestId|Status|FailureReason`), `service-quotas` RequestStatus enum (PENDING, CASE_OPENED, APPROVED, DENIED, CASE_CLOSED, NOT_APPROVED, INVALID_REQUEST).
- CDK 2.1148 `cdk bootstrap` with explicit environments still synthesizes the app (it is in `cdk.json`); synth works with no `lab.config.json`, so bootstrap before `init` is fine.
- Synthesized templates: stage `DefaultRouteSettings` ThrottlingRateLimit 25 / ThrottlingBurstLimit 50, `AutoDeploy` true; PUT route `AWS_IAM`; CORS one origin; the `bpa-on` variant differs from clean only in the bucket's `PublicAccessBlockConfiguration`, so the fault deploy is an in-place update that succeeds and the site then answers 403 (`RestrictPublicBuckets`), as the page says.
- Seed output, g001/g007 values and the scoreboard text checked by running `gamesim` and `lab00.final_result` locally. Fixtures match the handler's game shape and order exactly.
- Panel: `webdev.py --port 8771` served `/`, `config.js`, `panels/scoreboard.js`, `/api/scores` (24 games: 6 final, g007 live), g001 200, g099 404, g024 500, `/api/plays/g001` 404 (not built). Server stopped. All four states reachable (empty.json, `--missing scoreboard`, a status entry, live). Refresh 10 s replaces content.
- Cross-lab: three parameter families published under the contract names; `GET /api/scores` returns `{"games": [...]}` and drops `drill-` items and non-game items, so Lab 3/4 writes cannot break it; `config.js` is `<api/url>/api`; Lab 4's routes are more specific than the catch-all, so they win; Lab 4's load spike (20 rps) stays under the throttle.
- Billing: neither stack has anything hourly. `BucketDeployment` is a Lambda function plus layer behind a custom resource; it runs only during deploys.

## Changes (lab paths only)
- p0-s2: check `python3 --version`; Apple's python3 is 3.9 and doctor requires 3.10.
- p1-s2: warn to run `create-account` once (names are not unique); print the request state; poll with `list-create-account-status` and explain FAILED reasons.
- p1-s3: rewritten to be re-runnable (find the OU before creating it; move only from the real current parent). The old block failed on a second run (DuplicateOrganizationalUnit, then `move-account` with an empty OU). Queries end in `| [0]`, so no variable can hold several ids (zsh does not split variables).
- p1-s4/p1-s5: re-derive `SANDBOX_ID` in each step (new-terminal safe); show the three looked-up values before assigning; wait for the assignment with `describe-account-assignment-creation-status`; say what a re-run returns; read the SSO session name from the `default` profile instead of assuming `personal`, with the `aws configure sso` fallback.
- p1-s8: added CodeBuild "Concurrently running builds for ARM/Small environment" and "Fargate On-Demand vCPU resource count" (codes looked up by name), the requests, CASE_OPENED, duplicate-request refusal, and an honest "if refused" callout (new-account review, retry later, support case).
- p3-s1: reveal for a deploy that fails because account-level or organization Block Public Access blocks the public policy. p3-s2: re-derive variables.
- p4-s2: account-level settings, if present, also win. x5-s2: `$API_ID` instead of a `cut` pipeline (`lab00.py env` now exports `API_ID`).
- `tools/lab00.py`: the "unbuilt route answers 404" checks used `/api/stats`, which Lab 4 builds, so `check api|site|all` would fail forever after Lab 4. Now `/api/not-built-yet`.
- `site-v0-stack.ts`: publishes the computed site origin (the exact string the API's CORS admits) as `site/v0-url`/`SiteUrl`, not `WebsiteURL`, so the address the learner opens and the allowed origin cannot differ in form.
- `tools/lab00.py` now holds in every later state (contract section 14, item 11): the site is checked at its current address (CloudFront once `edge/domain` exists, else version 0), `config.js` must say `/api` or `<api>/api` accordingly, and the version-0 checks (website endpoint, CORS for its origin, Block Public Access) run only while `site/v0-*` exist; `env` skips the retired bucket; `catchup` touches only the table. `tests/lab00/test_lab00_states.py` covers after Lab 0, after Lab 4 and after Lab 8.
- `register.ts`: `site.addDependency(scores)` (ordering only, no export) so `courtside.py catchup`'s combined deploy always does Scores before the site reads `/courtside/api/url`. Page says CDK lists Scores as a no-change dependency in Part 3.

## Looked up
- HTTP API routing priority (full match, then greedy, then `$default`) and CORS (automatic preflight, headers added to integration responses, backend CORS headers ignored): docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-routes.html, http-api-cors.html.
- S3 website endpoint for us-west-2 and us-east-1 is the dash form: docs.aws.amazon.com/general/latest/gr/s3.html.
- RequestServiceQuotaIncrease errors (ResourceAlreadyExistsException etc.): Service Quotas API reference.
- Lambda new accounts get reduced concurrency, raised with usage: Lambda quotas page (search result). CodeBuild ARM/Small quota name: CodeBuild quotas page (search). Fargate quota name not confirmed in docs; the page looks it up by name and falls back to the console.
- S3 Block Public Access can now be enforced from AWS Organizations (Nov 2025); whether a new account has account-level BPA on is not settled by AWS docs, hence the p3-s1 reveal.

## Cannot be known without deploying: watch on the first run
1. p1-s4: the user name taken from the sign-in ARN matches the Identity Center `UserName` (fails if the user name is an email or differs); whether a repeated assignment returns ConflictException.
2. p1-s8: new-account quota values, whether `get-service-quota` answers NoSuchResourceException for CodeBuild/Fargate, and the exact Fargate quota name.
3. p3-s1: account-level or organization BPA in the new account (deploy would fail at the bucket policy).
4. p2-s7: the exact Lambda log line for the AccessDenied (format assumed from the standard IAM message); p2-s6/x6-s1 bodies `{"message":"Internal Server Error"}` / `{"message":"Forbidden"}`.
5. That API Gateway's own no-route 404 lacks CORS headers (the reason for the catch-all; harmless if wrong).
6. `aws sso login` token reuse for the new profile right after the assignment (page says re-login if needed).

## Time
Part 1 is the slowest: account creation 1 to 5 min, assignment under a minute, two bootstraps about 5 min, plus typing and reading. Realistically 45 to 60 min, not 35. Core path on a first run: about 2.5 hours. Nothing moved to stretch; the page's 2-hour figure is optimistic.

## Defects outside Lab 0's paths
- `infra/cdk.json` app is `npx tsc && npx tsx bin/app.ts`: every `cdk` command, including Part 1's `cdk bootstrap`, type-checks every lab, so one lab's type error anywhere blocks Lab 0. Suggest dropping `npx tsc` from the app or loading labs fault-tolerantly.
- `src/stats_api/app.py` `route_scores`: GET on a Lab 0 game item raises KeyError (`item["score"]`, games have `home_score`/`away_score`) and returns 503; PUT uses `put_item`, which would replace a whole game item (date, teams, status) if a lab writes to a `g0..` id. Should write only to `drill-` ids or use `update_item`.
- `tools/lab03.py find_game` needs an item with a numeric `score`; after Lab 0 (and catch-up) there is none, so `GAME_ID` is unset and Lab 3's "fleet serves the platform's score" check only warns, unlike Lab 3's expected block. Lab 3 should seed a `drill-` item first.
- `infra/lib/shared/lab-config.ts` error messages still say `python tools/referee.py init`; the course command is `courtside.py init`.
- Contract route table could list `GET /api/{proxy+}` (Lab 0's catch-all) so the checker stops warning.
