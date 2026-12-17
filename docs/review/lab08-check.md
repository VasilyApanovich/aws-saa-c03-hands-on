# Lab 08 cold-read check · Courtside at the edge

## Verdict
A careful learner can follow the lab from start to finish. Nothing on the page stops them; the defects found were misleading claims and one trap that would have broken the site. `check_lab.py 08` passes (11/11, 13 warnings: CDK-generated W3005 and `importArena`'s unused W2001 parameters). `pytest tests/lab08`: 12 pass.

## What was verified, and how
- **Templates, read property by property (clean, solutions, both faults).** `Origins.0` is the S3 origin (bucket `RegionalDomainName`) in every variant. It carries `OriginAccessControlId` and `S3OriginConfig.OriginAccessIdentity: ""`; the API origin has neither. API origin: `<api/id param>.execute-api.us-west-2.<URLSuffix>`, `https-only`, TLSv1.2. Default behaviour: GET/HEAD, CachingOptimized, redirect-to-https, root object `index.html`. `/api/*`: GET/HEAD/OPTIONS allowed, GET/HEAD cached, managed AllViewerExceptHostHeader (`b689b0a8…`, so Host is not forwarded and query strings are), custom policy min = default = max = 5 s (600 s under the fault), every query string in the key. The strip function is attached in every variant except `no-strip-tracking`.
- **Bucket policy.** The starter adds nothing except CDK's auto-delete statement, so CloudFront gets S3's 403 AccessDenied. The solution adds `cloudfront.amazonaws.com`, `s3:GetObject` on `bucket/*`, `StringEquals AWS:SourceArn arn:aws:cloudfront::<acct>:distribution/<Ref Edge>`, which is the documented OAC form. No dependency cycle: policy → distribution → bucket.
- **Session-Dns.** The private zone is on the arena VPC (`ec2.Vpc` defaults to DNS support and hostnames on). Records have TTL 0. Health check: HTTP:80 against the `edge/domain` param, `/index.html`. The function runs in the private subnets with the VPC-access managed policy and needs only the VPC resolver, so no NAT is needed. CloudFormation deletes the record sets before the zone, so the destroy order cannot get stuck except on Lambda ENI release.
- **Retirement traced.** `labkit.site_url` prefers `edge/domain`. `expected_platform` drops `Courtside-SiteV0` for labs 9 and later and still expects it for `ready 08`. `catchup 09`, learner who did Lab 8: nothing redeployed; `lab08.py catchup` sees SiteV0 gone and g006 correct, so it is a no-op. Learner who skipped Lab 8: Edge is deployed with solutions, then `lab08.py catchup` deletes SiteV0 through CloudFormation (waits up to 15 min) and repairs g006. `lab00.py catchup` (the seed) runs earlier and does not need SiteV0.
- **g006 and Lab 5.** Lab 8's PUT sets only `home_score`/`away_score`/`status`/`updated_at` and never `last_seq`. Lab 5's `play` resets a game before replaying it, and its consumer's `last_seq < seq` condition is unaffected. `score reset` and Lab 5 replays both produce the same `gamesim` final (same seed). They collide only if both run on g006 at the same moment.
- **Expected blocks against the code:** `watch`/`resolve`/`check` formats, `courtside.py status` wording, `list-cache-policies` query shape, and `create-invalidation` / `wait invalidation-completed` options.

## Changes
1. `tools/lab08.py check_panels`: a 2xx answer now counts as lit. Lab 7's standings answer 202 while Aurora wakes, so direct 202 followed by edge 200 used to fail Part 2 and `check all` at random. New test added.
2. Page, p1-s4 worked answer: copy the solution into your own file instead of deploying `-c solutions=true`. Otherwise the next plain deploy (the Part 3 fault, the fix, X1) drops the statement and the site goes back to AccessDenied.
3. Page, p1-s4: the claim "CloudFront caches the 403 for 10 s" was wrong. A 403 is cached only when the origin sends max-age, which S3 does not. The retry advice now gives the real reason: the bucket policy takes a few seconds to apply.
4. Page, p3-s2: the page said "open the site, the scoreboard shows the old score". It only does if the tab loaded `/api/scores` under the 600 s policy *before* the bump. A browser and curl also get separate cache entries for the same URL, because the normalised Accept-Encoding is part of the key. The learner now opens the site first, and the page explains why. Also added `watch`'s `edge:`/`direct:` lines to the expected block, and that a cache-policy-only deploy does not wait for the edges.
5. Page, p2-s2: `cdk destroy` asks y/n, which the page now says. p1-s2 refusal callout: support can take up to two days for a new account.
6. Page: Session-Dns destroy now says 5–20 min (Lambda ENIs). "What stays" now notes a cached catch-all 404 (about 10 s) can delay a later lab's panel through CloudFront. The cost callout now mentions per-invocation billing for the function.
7. Time: lab map P1 35 min, P5 20 min; chip "About 2¼ hours". Honest total ≈ 5 + 35 + 15 + 25 + 30 + 20 = 130–140 min. The overrun comes from the distribution create, two health-check flips and the ENI-bound destroy. If that is too long, the failover half of Part 4 is the candidate for stretch.

## Looked up (docs.aws.amazon.com / aws.amazon.com)
- CloudFront Expiration: with minimum TTL > 0, objects marked `no-store`/`no-cache`/`private` are cached for the minimum TTL. The platform's 5 s design holds.
- CloudFront HTTPStatusCodes: 404 cached for the error-caching minimum TTL (10 s default); 403 only with max-age; with no custom error pages.
- Cache behavior settings: no statement of the status for a disallowed method (403 is still unverified).
- Route 53 failover in private zones: health checkers are outside the VPC; use alarm-based checks for private endpoints. This confirms the page's trap callout.
- Route 53 health determination: 2xx or 3xx within 2 s means healthy; healthy if more than 18% of checkers agree. An inverted new check is unhealthy until data arrives. A 301 from CloudFront counts as healthy.
- Route 53 pricing: a zone deleted within 12 h is not charged; health checks $0.50 (AWS) / $0.75 per month, prorated; HTTPS +$1; private-zone queries free. Page claims confirmed.
- re:Post threads (not official docs): the CloudFront "account must be verified" refusal and support timing.

## Cannot be known without deploying
- Whether the Resolver hands out weighted answers per query with TTL 0 so 200 lookups split about 75/25. `check dns` hints if only one answer comes back.
- The exact status for a PUT through CloudFront (the page and `check api` expect 403).
- Whether `get_health_check_status` observations still read `Success…` on an inverted check. If they do not, the tool's summary line prints "0 of n" and omits the verdict.
- Real timings: distribution create, cache-policy propagation, invalidations, Hyperplane ENI deletion.
- Whether entries cached under 600 s keep that TTL after the fix (the page invalidates anyway).

## Defects outside the lab's paths (not edited)
- `tools/lab00.py check all` (site, bpa) fails for ever after Lab 8. The page says so, but it should skip when `Courtside-SiteV0` is retired.
- Lab 0's API CORS still admits only the dead v0 origin. This is harmless once calls are same-origin. Anyone who opens `src/web` via `webdev.py` against the real API is unaffected (fixtures).
- `courtside.py catchup` never destroys a stack a lab retires. `lab08.py catchup` covers SiteV0; a generic step would be safer.

Left as is inside the lab: `lab08.py score reset` forces `status: final` even if g006 was not final. This is harmless, because Lab 0 seeds g006 as a final and Lab 5's replay ends at the same score.
