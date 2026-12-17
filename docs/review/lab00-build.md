# Lab 00 build note: the tip-off build

## What I built
- **Courtside-Scores** (platform): DynamoDB `courtside-scores` (PK `game_id`, on-demand, PITR); Python function `courtside-scores` (`src/lab00/scores/handler.py`) with role `courtside-scores-function` built by `labRole` from `infra/policies/lab00/scores-function.permissions.json` (starter: logs only; solution adds Scan/GetItem/UpdateItem on the table); HTTP API `courtside`, own `$default` stage, auto-deploy, throttle **25 rps, burst 50** (coordinator's numbers), CORS admitting only `http://courtside-site-v0-<acct>-<region>.s3-website-<region>.amazonaws.com` (GET, HEAD, OPTIONS; header content-type). Routes: `GET /api/scores`, `GET /api/scores/{game_id}`, `PUT /api/scores/{game_id}` (AWS_IAM), plus `GET /api/{proxy+}` (see below). Publishes `api/id`, `api/url` (= apiEndpoint, no trailing slash), `scores/table`. Outputs: ApiUrl, ApiId, TableName, FunctionName, FunctionRoleName, LogGroupName, AllowedOrigin.
- **Courtside-SiteV0** (platform): bucket `courtside-site-v0-<acct>-<region>`, website hosting, BPA with ACLs blocked and policy switches off, bucket policy from `infra/policies/lab00/site-bucket-policy.json`; `BucketDeployment` (no Docker: prebuilt AwsCliLayer) of `src/web/` minus `config.js`, `dev-fixtures/`, `README.md`, plus `Source.data('config.js')` with `<api/url>/api` from an SSM parameter (deploy-time marker, confirmed in synthesized `SourceMarkers`). Publishes `site/v0-bucket`, `site/v0-url`. Outputs SiteBucket, SiteUrl.
- No cycle: Scores computes the site origin from the deterministic bucket name (`infra/lib/lab00/names.ts`); only SiteV0 reads a parameter. Deploy order Scores, then SiteV0.
- Faults: `bpa-on` (SiteV0 BLOCK_ALL; only valid as an update of an existing stack), `cors-wrong-origin` (origin `http://localhost:8770`).
- Panel `src/web/panels/scoreboard.js` (live, latest 4 finals, next 4; refresh 10 s) and fixtures `src/web/dev-fixtures/scoreboard/` (6 final, g007 live, 17 scheduled; g001; 404/500 examples).
- `tools/lab00.py`: env, seed [--games N], check api|site|bpa|cors|write|all, score, catchup (= seed). Tests: `tests/lab00/` (23 pass).

## Response shapes
- `GET /api/scores` → 200 `{"games":[{game_id,date,home,away,home_score,away_score,status,last_seq,updated_at}]}` by date then id; drops `drill-*` and items lacking date/home/away.
- `GET /api/scores/{id}` → 200 game object, or 404 `{"message":"No game <id>"}`.
- `PUT /api/scores/{id}` (SigV4) body `{home_score:int 0-300, away_score:int, status?}` → 200 updated game; 400 `{"message"}`; 404 unknown game (conditional update; never creates). Does not touch `last_seq`.
- Any other `GET /api/...` → 404 `{"message":"Not Found"}` from the function.

## Final step ids (Lab 1 points at Parts 0 and 1)
part-0 "Part 0 · Toolchain": p0-s1 Sign in and check who you are; p0-s2 Create the Python virtual environment; p0-s3 Install the CDK toolkit for this repository; p0-s4 Ask the doctor.
part-1 "Part 1 · A sandbox account": p1-s1 Look at the organization; p1-s2 Create the member account; p1-s3 Put it in an OU; p1-s4 Access through IAM Identity Center; p1-s5 Add the sandbox CLI profile; p1-s6 Bootstrap CDK in both Regions; p1-s7 `courtside.py init` (+ doctor --online); p1-s8 Quota requests.

## Time (core 120 min)
P0 15, P1 35 (bootstrap 2x ~3 min waits), P2 35 (two deploys ~2 min, the permission break), P3 15, P4 15, wrap-up 5. Stretch: P5 CORS 15, P6 signed write 15.

## Deviations
- The table-permission break is in **Part 2**, not Part 4: the starter policy has no table statement, so the first API call fails and the learner writes the statement before the site goes live. It needs no fault and makes the "one lit panel" moment in Part 3 work. Part 4 is the BPA break. Contract order (4)/(5) is therefore (2)/(4).
- `GET /api/{proxy+}` is extra (checker warns, not in the route table). Docs say HTTP API adds CORS headers to *integration* responses; API Gateway's own no-route 404 likely has none, which the browser would show as a network error instead of "Not built yet". Greedy routes rank below specific ones, so later labs' routes win. Lab 8 (CloudFront `/api/*`) is unaffected.

## Cost while idle
Nothing hourly (billing check passes). Per-request Lambda/API/DynamoDB, S3 storage < 1 MB, PITR on a KB-size table, standard SSM parameters (free). Page says "cents per month at most"; no prices quoted (none checked).

## Facts I could not confirm
- That the no-route 404 lacks CORS headers (inferred from docs wording).
- Exact log line format `[ERROR] ClientError: ... AccessDeniedException ... Scan` and the IAM message wording.
- Unsigned PUT body `{"message":"Forbidden"}` (status 403 is reliable).
- `s3control get-public-access-block` error text for "none"; new member account having no account-level BPA.
- Lambda concurrency quota code (page looks it up by name); EC2 codes L-1216C47A, L-34B43A08 confirmed in EC2 docs; default 5 vCPU. New-account values in the expected block are illustrative.

## Deploy-time risks
- Account-level BPA (or an org policy) on the sandbox would make SiteV0's public bucket policy fail at create.
- `bpa-on` on a fresh stack fails (PutBucketPolicy rejected); page only uses it after Part 3.
- IAM propagation after the Part 2 fix: page says retry once.
- `cdk.json` app runs `npx tsc` over the whole project: another lab's TS error blocks every deploy (foundation risk).
- `check all` includes the signed write, so it fails if the learner's statement lacks `dynamodb:UpdateItem` (the page says so).
- Quota requests at or below current values are refused; page tells learner to skip.

## Checker
`check_lab.py 00` passes. Warnings: cfn-lint W3005 on CDK-generated custom resources; route `GET /api/{proxy+}` not in table (intended).

## Foundation requests
None blocking. Consider adding `GET /api/{proxy+}` (or a note about it) to the contract's route table.
