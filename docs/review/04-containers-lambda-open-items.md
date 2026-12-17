## Resolved
- quiz-data.js m04-q07 (ECS Anywhere vs "poor connectivity"): stem now says the service runs on site "to keep low latency to local scoreboards"; ECS Anywhere explanation now notes the servers still need a connection to the Region (a fully disconnected site needs something else, such as EKS Anywhere); Local Zone distractor reworded to match. Key unchanged.
- quiz-data.js m04-q12 (API Gateway timeout wording): confirmed; explanation now says 29 s by default, with Regional and private REST APIs able to request more, still far below 15 minutes. Docs: https://repost.aws/knowledge-center/api-gateway-timeout-limit
- decisions.html guide 3 and cheatsheet.html (App Runner successor): confirmed App Runner closed to new customers on 30 April 2026 and AWS recommends Amazon ECS Express Mode; both lines now name ECS Express Mode while keeping App Runner as the exam answer. Docs: https://aws.amazon.com/apprunner/ and https://docs.aws.amazon.com/apprunner/latest/dg/apprunner-availability-change.html
- quiz-data.js m04-q18 (CloudFront Functions origin change): confirmed they can change the origin, from viewer request only; distractor explanation now says so and why it still fails (no DynamoDB lookup, runs on every request not only on misses). Key unchanged. Docs: https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/helper-functions-origin-modification.html
- tools/render_diagrams.py skipping `class="diagram cl-fig"` figures: already fixed in the tool.
- concepts.html Destinations section (S3 as destination): confirmed S3 bucket is a supported asynchronous destination, on failure only; added it with a note that the 2022 exam predates it. Docs: https://docs.aws.amazon.com/lambda/latest/dg/invocation-async-retain-records.html
- concepts.html "One environment handles one request at a time": confirmed for the default compute type; added a note that Lambda Managed Instances allow several concurrent invocations per environment and the exam assumes the default. Docs: https://docs.aws.amazon.com/lambda/latest/dg/lambda-managed-instances.html
- Widget, "full" control returns plain EC2: kept the pick, but the "What would change it" text now says ECS on EC2 capacity (or AWS Batch for jobs) also gives GPU instances and custom AMIs.
- Widget, only five of 81 combinations traced: all 81 traced with node; every combination returns one of 10 outcomes and none contradicts the page (Lambda 3, Lambda/EKS 1, ECS on Fargate 15, EKS 17, EC2 18, EKS on EC2 nodes 9, ECS on EC2 or Lambda 1, ECS on EC2 capacity 3, Lambda with SQS 2, Batch 12).

## Still open
- none
