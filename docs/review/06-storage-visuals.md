# Module 06 Storage: visuals review

## Verified
- Diagrams rendered and inspected: concepts.html 1-5 (families, lifecycle, replication, access layers, hybrid paths) and lab.html 1 (lab architecture). All re-rendered after fixes and look clean.
- tools/render_diagrams.py only matches `<figure class="diagram"` exactly, so it skips concepts.html figures (`class="diagram st-fig"`). Rendered them with a temp copy using a looser regex.
- concepts.html text checked: S3 consistency, storage-class table (first byte, minimum durations, 128 KB minimum billable size), Intelligent-Tiering tiers, lifecycle 30-day IA rule, versioning and MFA delete, replication scope and Batch Replication, encryption table, Bucket Keys, Block Public Access and Object Ownership defaults (April 2023), Object Lock modes, events, website endpoint (HTTP only), 5 GB single PUT, multipart, Transfer Acceleration, S3 Select closure, EBS/EFS/FSx, Storage Gateway types, DataSync, Transfer Family, Snow Family status, AWS Backup Vault Lock.
- Widget traced (node harness, 6 cases): frequent/ms/short -> Standard; quarterly/ms/90-180d -> Glacier Instant Retrieval; yearly/days/>180d/one-AZ -> Deep Archive plus no-single-AZ-Glacier note; monthly/hours/>180d -> Standard-IA; quarterly/hours/30-90d -> Standard-IA. `node --check` passes.
- Final checks: both files end with </html>, contain no hex colours, and have no duplicate ids.

## Changed
- concepts.html, figure 1 (families): the three EC2/On-prem arrows were drawn as one multi-subpath `<path>`, so only the last one had an arrowhead. Split into three paths. Widened the "On-prem" box, which had text touching its edges. Changed "effectively unlimited size" to "effectively unlimited capacity" (a single object has a maximum size; total bucket capacity has none).
- concepts.html, figure 2 (lifecycle): same multi-subpath bug, so three of the four transition arrows had no head. Split into four paths.
- concepts.html, figure 5 (hybrid): same bug, so four of the six arrows had no head. Split into six paths.
- lab.html, figure 1: the replication curve crossed the "Film index table" box and its label sat on the Region border. Rerouted it as an orthogonal path through the gap below the table, and moved the label under the Replica box.
- concepts.html, Replication paragraph: changed RTC's "most objects within 15 minutes" to the precise figures: designed for 99.99% of objects in 15 minutes, with a 99.9% SLA.
- concepts.html, Encryption "Newer feature" callout: added that since April 2026 SSE-C is disabled by default on new buckets (and on existing buckets with no SSE-C objects), while the exam still treats SSE-C as an ordinary option (AWS What's New, 2026/04).
- concepts.html, widget `pick()`: "About monthly" with a wait of minutes, hours or days returned Glacier Flexible Retrieval, which contradicts the page's table (monthly means Standard-IA). Monthly now goes to the IA branch. Also moved the "no single-AZ Glacier class" note outside the slow-read branch, so it also appears for Glacier Instant Retrieval when one AZ is chosen.

## Needs human review
- tools/render_diagrams.py regex misses `<figure class="diagram st-fig">`. This was not fixed because that file is outside the scope of this job. Other modules that use extra figure classes are probably not being rendered either.
- concepts.html, Snow Family callout: the date "November 7, 2025" for Snowball Edge closing to new customers was not checked against AWS docs.
- concepts.html: the page does not state S3's maximum object size (5 TB in the exam; AWS raised it later). The current limit was not checked, and nothing was added.
- Widget: these combinations were not traced: unknown with a slow read; yearly with an hours wait and 90-180 days kept; short life with one AZ.
