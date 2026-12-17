# Module 04 (Containers and Lambda): diagrams, text, widget review

## Verified
- Diagrams viewed as PNG: concepts-1 (ECS anatomy), concepts-2 (task vs execution role), concepts-3 (three Lambda invocation models), concepts-4 (concurrency pool), lab-1 (three front doors to DynamoDB). decisions.html and cheatsheet.html have no SVG.
- concepts-2, -3, -4 and lab-1: no overlaps or clipping; arrows and labels are technically correct (async retries twice by default, ESM poller reads the source, reserved = floor and ceiling at no charge, provisioned inside reserved).
- concepts.html read in full: ECR, ECS nouns, launch types, Fargate Spot 2-minute warning, the two roles, awsvpc, two-level scaling, EKS options and Fargate limits, invocation table, SQS visibility timeout (6x), destinations vs DLQ, concurrency (1,000 default, 429 throttle), provisioned concurrency on version or alias, Lambda limits (15 min, 128-10,240 MB, /tmp 512 MB-10 GB, 50/250 MB zip, 10 GB image, 6 MB sync payload), layers (5, /opt), VPC Hyperplane ENIs, CloudFront Functions vs Lambda@Edge.
- Widget traced (decide() also run under node): short/spiky/none/low -> Lambda; long/steady/container/low -> Batch; always/batch/none/low -> ECS on Fargate; short/steady/none/some -> ECS on EC2 (or Lambda); short/spiky/full/k8s -> EKS on EC2 nodes. Explanations match the page text. `node --check` passes.
- Final checks on concepts.html: ends with </html>, no hex colours, no duplicate ids.

## Changed
- concepts.html, ECS anatomy SVG (concepts-1): the label "registered by the service" sat on top of the target-group arrow. Moved it below the line and reworded to "routes to task IPs (registered by the service)".
- concepts.html, "Three neighbours" App Runner bullet: added that App Runner is closed to new customers, while the 2022 exam still uses it as this answer.
- concepts.html, widget decide(): `run === "long" || traffic === "batch" && run !== "short"` sent "always-on + batch" to Batch, with text saying the jobs run longer than 15 minutes. Changed the condition to `run === "long"`, so an always-on queue worker now goes to ECS on Fargate. Reworded the Batch explanation so it no longer assumes a queue for steady or spiky traffic.
- concepts.html, widget decide(): "Kubernetes team + host control/GPUs" returned plain EC2, against the page's EKS guidance. Added an "Amazon EKS on EC2 nodes" result for that case.

## Needs human review
- tools/render_diagrams.py only matches `<figure class="diagram">` exactly, so it skips the four concepts.html figures (`class="diagram cl-fig"`). They were rendered with a temp copy using a relaxed regex. The tool itself needs fixing (outside this job's files).
- concepts.html, Destinations section: Lambda now also accepts an S3 bucket as an on-failure destination (late 2024). The page lists only SQS, SNS, Lambda and EventBridge. Not verified against docs; not edited.
- concepts.html, "One environment handles one request at a time": true for standard Lambda. Newer Lambda Managed Instances may allow several requests per environment. Not verified.
- Widget: "full" + steady still says plain EC2. ECS on EC2 capacity would also meet a GPU-only need. Left as is.
- Widget: of the 81 input combinations, only five were traced.
