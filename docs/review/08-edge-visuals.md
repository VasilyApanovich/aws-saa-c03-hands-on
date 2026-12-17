# 08-edge: diagrams, mental-model text, widget review

## Verified
- Diagrams viewed as PNG: concepts-1 (DNS resolution), concepts-2 (active-active vs active-passive), concepts-3 (Resolver endpoints), concepts-4 (CloudFront path), concepts-5 (Route 53 failover vs Global Accelerator), lab-1 (lab architecture). concepts-1, -2 and lab-1 needed no change.
- Note: `tools/render_diagrams.py` matches only `<figure class="diagram"`, so it silently skips concepts.html (all figures are `class="diagram ed-fig"`). I rendered with a temp copy using a looser regex.
- concepts.html text checked in full: resolver at VPC base+2, private-zone DNS attributes, CNAME at apex, alias targets/TTL/charges, all 8 routing policies (weights 0-255, multivalue up to 8, geolocation fallback), health-check kinds, Resolver inbound/outbound, OAC/OAI, VPC origins, origin failover codes and methods, cache/origin-request policies, default TTL 24 h, invalidation, ACM us-east-1, signed URL vs cookies, geo restriction 403, WAF global scope, CloudFront Functions vs Lambda@Edge, price classes, Global Accelerator (anycast, traffic dial, endpoints), S3 Transfer Acceleration. No wrong statements found.
- Widget traced by hand: latency + South America + healthy -> Virginia; geolocation + North America + Virginia down -> default record (Ireland); weighted + any + down -> Ireland 100%. Also read through simple, failover, geoproximity, multivalue and IP-based branches. Results agree with the policy table. `node --check` passes.
- Final checks on concepts.html: ends with `</html>`, no hex colours, no duplicate ids.

## Changed
- concepts.html, Resolver diagram (fig-ed-res): outbound arrow pointed at "Office laptops"; it now ends at "Office DNS servers" (the outbound rule forwards to on-prem DNS, not to clients). Resolver box widened (x 622, w 122) so `aws.…internal` no longer touches the edges; inbound->Resolver arrow end adjusted.
- concepts.html, failover vs GA diagram (fig-ed-ga): "until TTL ends" overlapped the client box; split into two lines inside the gap.
- concepts.html, CloudFront diagram (fig-ed-cf): edge box said "functions run here", which conflicts with the page's own table (Lambda@Edge runs at regional edge caches). Now "CF Functions run here" on the edge box and "Lambda@Edge here" on the regional edge cache box.
- concepts.html, widget, IP-based + not Europe + Virginia down: answer "Virginia unless a health check redirects it" was vague. Now it says the default record (Virginia) is the only record for those users, so do not count on a switch to Ireland, and gives an explicit fallback (point the default at a failover record).

## Needs human review
- tools/render_diagrams.py: regex misses `class="diagram ed-fig"` figures (outside my edit scope). Other modules with extra figure classes may also go unrendered.
- Widget, IP-based + down: I could not confirm from AWS docs exactly what Route 53 returns when the only matching (default) IP-based record is unhealthy. The wording now avoids a definite claim; worth confirming.
- concepts.html, alias table "No charge for queries to alias records that point at AWS resources": AWS lists specific target types for free alias queries; the blanket wording is slightly broad. Not changed.
- GA diagram: the client-to-anycast line has no arrowhead (cosmetic).
