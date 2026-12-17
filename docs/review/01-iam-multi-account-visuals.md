# Review: 01-iam / multi-account.html (diagrams, text, widget)

## Verified
- Diagrams (all 5 rendered and inspected): org layout (root, management, Security/Workloads/Sandbox OUs); your-org tree with SCP attachment points 1-3; SCP gate chain (root, OU, account, IAM); Identity Center flow (portal, permission set, AWSReservedSSO roles in two accounts); shared-responsibility staircase (EC2, RDS, S3/Lambda). No overlaps, clipping or misdirected arrows; content matches captions.
- Text checked against docs: Sept 2025 SCP full IAM language; July 2026 default leave/close SCP for console-created orgs; Control Tower landing zone 4.0 (Nov 2025, Security OU optional); RCP launch services and 5,120 chars / 5 per target; SCP 10,240 chars / 10 per target; OU depth 5; Identity Center session 1 h default / 12 h max; AssumeRoot 15 min; Directory Service table; Simple AD closed to new customers.
- Widget (`evaluate`, lines ~1196-1250): traced by hand and executed in node: region-ou (DENIED, explicit at OU), no-full-ou (DENIED, implicit at OU), allowlist-account with dynamodb (DENIED, implicit at account), mgmt (ALLOWED, SCPs skipped), DenyS3Delete at root + allow-list at OU for s3:DeleteObject (DENIED, explicit). Results and explanations agree with the page's two rules. `node --check` passes.
- Final checks: file ends with `</html>`, no hex colours, no duplicate ids.

## Changed
- site/modules/01-iam/multi-account.html, "Deny lists and allow lists" paragraph after the table: claim that an SCP Allow statement "must use Resource *" was current-tense and outdated; now framed as the exam-era rule, pointing to the note below.
- Same file, "Newer feature" callout under "What an SCP document can contain": added that since September 2025 SCPs support the full IAM language (individual ARNs, NotAction and Condition in Allow statements) and that the exam assumes the older rules.

## Needs human review
- tools/render_diagrams.py: its regex matches only `<figure class="diagram">` exactly, so it renders nothing for this page (figures are `class="diagram ma-fig"`). I rendered with a temp copy using `class="diagram[^"]*"`. The tool was out of scope for this job, so it is not fixed.
- multi-account.html, "Stay in the organization" tab callout: the exact cut-off date "10 July 2026" and "CLI or SDK organizations do not get it" are not confirmed. The announcement (July 2026) says only "via the AWS Organizations console".
- multi-account.html, RCP "A list of services" bullet: the current list (DynamoDB, ECR, CloudWatch Logs, Cognito, EventBridge included; Lambda, SNS excluded) is not fully confirmed. Docs confirmed only ECR and OpenSearch Serverless beyond the launch five.
- The official SCP syntax doc page still says Allow statements may use only "*" in Resource, which contradicts the Sept 2025 announcement and blog. The edit follows the announcement.
- Shared-responsibility diagram: "Network placement, firewalls: AWS" for S3/Lambda is a simplification (bucket exposure and VPC-attached Lambda are customer settings; the text below the figure covers Lambda).
