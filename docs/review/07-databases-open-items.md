## Resolved
- m07-q09 on-demand price cut: confirmed (50% cut effective 1 Nov 2024); added a note to the correct option's "why" in quiz-data.js saying the real-world gap is smaller but provisioned is still the exam answer. Doc: https://aws.amazon.com/about-aws/whats-new/2024/11/amazon-dynamo-db-reduces-prices-on-demand-throughput-global-tables/
- m07-q12 DynamoDB GSI distractor: tightened its "why" in quiz-data.js to acknowledge write sharding and say it still adds app work and gives no direct rank; key unchanged.
- Aurora Global Database lag wording: unified to "typically under a second" in cheatsheet.html (Global Database bullet) and decisions.html (DR row); RPO "about 1 s" lines left as is.
- tools/render_diagrams.py skipping figures with extra classes: already fixed; all 4 concepts.html figures render.
- concepts.html figure 4 "3 app fills" arrow: redrawn as an arrow from App to Cache labelled "3 app fills cache"; rendered and checked.
- Widget scene "az": point-in-time recovery card changed from "no"/"Wrong tool" to "part"/"Last resort" to match its text.
- Widget scenes "region", "reports", "far", "writes": traced; all correct except "far" Multi-AZ card, reworded from "Same Region, not readable" (Multi-AZ DB cluster standbys are readable) to "Every copy stays in the same Region, so the far users are no closer."
- Timestream for LiveAnalytics closure: confirmed, closed to new customers 20 June 2025, InfluxDB recommended; page correct. Doc: https://docs.aws.amazon.com/timestream/latest/developerguide/AmazonTimestreamForLiveAnalytics-availability-change.html
- RDS Proxy and Secrets Manager: no longer strictly required (end-to-end IAM authentication now exists); added one sentence to the RDS Proxy paragraph in concepts.html giving the exam pairing (Secrets Manager + client IAM) and current option. Doc: https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy.howitworks.html

## Still open
- none
