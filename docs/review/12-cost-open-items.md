## Resolved
- quiz-data.js m12-q08 (key option longer than distractors, hinting the answer): kept batching as the lesson; lengthened the three distractors to the same specificity (two now say "keep each record as its own object in S3 Standard"), so length no longer gives the key away.
- quiz-data.js m12-q11 (DynamoDB on-demand price cut not noted): confirmed the 50% on-demand throughput cut effective 1 November 2024; added a "Newer fact" sentence to the key explanation saying the gap is smaller but the exam answer still holds. Source: https://aws.amazon.com/about-aws/whats-new/2024/11/amazon-dynamo-db-reduces-prices-on-demand-throughput-global-tables/
- quiz-data.js m12-q10 (Aurora Serverless v2 scale to 0 ACU not mentioned): confirmed auto-pause at 0 ACUs; added a "Newer fact" sentence to the key explanation (post-exam, same answer). Source: https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2-auto-pause.html
- quiz-data.js m12-q17 and cheatsheet.html (Snowball Edge "November 2025" date): confirmed correct (closed to new customers effective 7 November 2025); no change. Source: https://docs.aws.amazon.com/snowball/latest/developer-guide/doc-history.html
- quiz-data.js m12-q19 (second key described keeping a default, not an action): reworded to an action: "In the management account's billing preferences, make sure Reserved Instance and Savings Plans discount sharing is turned on for all four accounts." Explanation unchanged.
- tools/render_diagrams.py skipping `diagram ct-fig` figures: already fixed; all three concepts figures render.
- concepts.html figure 1 (marker 4 touching the AZ a dashed border): moved marker 4 to cx=396, cy=240, clear of the AZ border and the arrow; re-rendered and checked.
- concepts.html Cost Explorer row ("up to about a year of forecast"): was wrong; changed to "forecasts up to 18 months ahead (monthly) or 3 months (daily)". Source: https://aws.amazon.com/aws-cost-management/aws-cost-explorer/faqs/
- concepts.html CUR row (Quick Suite rename from memory): docs say QuickSight is now "Quick Sight", a feature of AWS Quick; changed the text to "Amazon QuickSight (the exam's name; now Quick Sight, a feature of AWS Quick)". Source: https://docs.aws.amazon.com/quick/latest/userguide/what-is.html

## Still open
- decisions.html and cheatsheet.html (whole pages): their text was outside the visuals review's scope and has not been fact-checked by any review pass; a human should read them through.
