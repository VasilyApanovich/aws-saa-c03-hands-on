# Lab 08 build note · Courtside at the edge

## What was built
- **`Courtside-Edge`** (platform, `infra/lib/lab08/edge-stack.ts`): private site bucket (BLOCK_ALL, `src/web/` + generated `config.js` with `api: "/api"`, BucketDeployment invalidates `/*` after each publish); OAC (SigV4 always) attached by one property override to a `withBucketDefaults` S3 origin, so CDK writes no bucket policy; `/api/*` → `HttpOrigin(<api/id>.execute-api.<region>.<urlSuffix>)`, HTTPS only, TLS 1.2, GET/HEAD/OPTIONS, managed `AllViewerExceptHostHeader`, custom cache policy `courtside-api-scoreboard` (min = default = max = 5 s, all query strings, no headers/cookies); CloudFront Function `courtside-strip-tracking` (viewer request, drops `utm_*`, `fbclid`, `gclid`); PriceClass_100, HTTP/2+3, root object `index.html`. Publishes `edge/domain`, `edge/distribution-id`, `edge/site-bucket`. Reads `api/id`.
- **`Session-Dns`** (session, `dns-stack.ts`): private zone `courtside.internal` on the arena VPC (`importArena`); weighted `scores` (75/25), failover `live` (PRIMARY with HTTP:80 health check on `edge/domain` `/index.html`, SECONDARY); TTL 0; resolver Lambda `courtside-lab08-resolver` in the private subnets (`src/lab08/resolver/handler.py`). Reads `edge/domain` and `network/…`.
- `register.ts`: faults `api-long-ttl` (TTL 600 s), `no-strip-tracking`; `retires = ['Courtside-SiteV0']`.
- Policy: `infra/policies/lab08/site-bucket-policy.json` (empty list; learner writes it), answer in `lab08-solutions/`.
- `tools/lab08.py`: env, check edge|bypass|api|panels|retired|score|dns|all, score bump|reset, watch, resolve, hits, catchup. Tests: `tests/lab08/` (11).
- No routes, no panel. `strip-tracking.js` lives in `infra/lib/lab08/` because CloudFront Functions are JavaScript only (the course's one non-Python runtime file).

## Cache settings and why
`/api/*` 5 s with min TTL > 0: the scores function sends `cache-control: no-store`; with min TTL 0 CloudFront caches nothing (verified in the Expiration doc). 5 s + the scoreboard's 10 s refresh keeps Lab 5's live game within ~15 s, and caps origin load at one request per edge per URL per 5 s against an API throttled at 25 rps. Site: managed CachingOptimized.

## Retiring version 0
Learner destroys `Courtside-SiteV0` in Part 2 after `check panels` proves every lit panel is lit through CloudFront. Nothing breaks: same-origin calls make the API's CORS rule (still naming the dead v0 origin) irrelevant; `courtside.py open` switches to `edge/domain` via `labkit.site_url`. `lab00.py check all` (site, bpa) fails afterwards; stated on the page. **catchup**: `courtside.py catchup NN>8` never deploys SiteV0 (`expected_platform` drops retired stacks) but does not delete one that exists, so `lab08.py catchup` deletes `Courtside-SiteV0` through CloudFormation if it is present (waits), then resets g006 to its seeded final if it differs. Edge itself is deployed by `courtside.py` with `-c solutions=true`.

## Time (core 115 min)
P0 5 · P1 30 (deploy 5–10 min with a prediction, AccessDenied, write policy, ~1 min redeploy, bypass) · P2 15 (destroy ~2 min) · P3 25 (two cache-policy deploys of 1–2 min, two invalidations, watch loops) · P4 30 (deploy 3–5 min, two health-check flips of 1–2 min each) · P5 10 (+ destroy 5–10 min, ENI release). Stretch: X1 cache-key explosion (two distribution deploys ~5 min each), X2 real domain (reading only).

## Idle cost
Edge: no fee on pay-as-you-go; per request/GB; origin fetch from AWS origins waived (pricing page); invalidations 1,000 paths/month free, wildcard = 1 (verified). Session: zone $0.50/month, free if deleted within 12 h (verified, pricing page); health check $0.50–0.75/month prorated (verified); HTTPS is a paid option, hence HTTP:80.

## Not confirmed (stated on the page)
- Distribution create 5–10 min; cache-policy-only update 1–2 min; invalidation "usually under a minute".
- Whether entries cached under the 600 s policy keep it after the fix (page invalidates once after the fix to sidestep this).
- Route 53 Resolver honours TTL 0 for private-zone weighted records so lookups split ~75/25 (if it caches, every answer is identical; `check dns` hint says so).
- Health checker status strings start with `Success` (tool's summary line); new-account CloudFront "account must be verified" refusal text.
- S3 website endpoint answering 404 NoSuchBucket after the bucket is gone; CloudFront 403 for a disallowed PUT.
- Lambda@Edge/CloudFront Functions comparison and alias-query pricing from memory.

## Deploy-time risks
- OAC override targets `Origins.0`: verified in synth (S3 origin first), but CDK origin ordering is the assumption.
- `AllViewerExceptHostHeader` forwards the viewer's `Origin` header if a browser sends one; same-origin GETs normally don't, and API Gateway would only omit CORS headers.
- CloudFront Function tested locally with node against the documented event shape only.
- Score writes on g006 assume Lab 5 never replays a seeded final (contract only; Lab 5 not written).
- `Session-Dns` destroy can be slow (Lambda VPC ENIs).

## Checker
`check_lab.py 08` passes. Warnings: W3005 in CDK-generated helpers; W2001 unused SSM parameters from `importArena` (shared code). No false positives.

## Foundation requests
- Lab 0: `lab00.py check all` could skip site/bpa when `Courtside-SiteV0` is retired; Lab 0's CORS origin could drop the v0 address after Lab 8.
- `courtside.py catchup`: optionally destroy retired stacks that still exist (lab08 catchup does it for SiteV0 today).
