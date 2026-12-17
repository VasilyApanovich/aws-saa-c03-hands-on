/* Course map. The single place that knows which modules and pages exist.
   app.js builds the top bar, side navigation and hub from this. */
var STD = [
  { id: "index", file: "index.html", title: "Overview" },
  { id: "concepts", file: "concepts.html", title: "Mental model", track: true },
  { id: "decisions", file: "decisions.html", title: "Decision guides", track: true },
  { id: "lab", file: "lab.html", title: "Lab", track: true },
  { id: "quiz", file: "quiz.html", title: "Quiz", track: true },
  { id: "cheatsheet", file: "cheatsheet.html", title: "Cheat sheet" }
];
window.SAA_COURSE = {
  name: "Courtside",
  tagline: "SAA-C03 study plan",
  weeks: [
    { n: 1, built: "Live scoreboard API, the playbook vault, the arena network" },
    { n: 2, built: "One stats API running three ways: EC2, Fargate, Lambda" },
    { n: 3, built: "Play-by-play fan-out pipeline, game-film archive" },
    { n: 4, built: "League database and standings, the CloudFront front door, a customer managed key and a web firewall" },
    { n: 5, built: "Game-day failure drill, shot-chart data lake, cost audit" },
    { n: 6, built: "Review, then the exam" }
  ],
  modules: [
    { id: "m00", num: 0, slug: "00-kickoff", week: 1, status: "ready", title: "Kickoff and tip-off build",
      blurb: "Exam anatomy, a 30-question diagnostic, and version 0 of the platform.", domains: [1, 2, 3, 4], hours: "6",
      pages: [
        { id: "index", file: "index.html", title: "Overview" },
        { id: "project", file: "project.html", title: "Project design" },
        { id: "concepts", file: "concepts.html", title: "Mental model", track: true },
        { id: "decisions", file: "decisions.html", title: "Decision guides", track: true },
        { id: "lab", file: "lab.html", title: "Lab", track: true },
        { id: "quiz", file: "quiz.html", title: "Quiz", track: true },
        { id: "cheatsheet", file: "cheatsheet.html", title: "Cheat sheet" }
      ] },
    { id: "m01", num: 1, slug: "01-iam", week: 1, status: "ready", title: "IAM and multi-account",
      blurb: "Who can do what, and why. Build a team-scoped playbook vault, then defend it against six break-ins.",
      domains: [1], hours: "8½",
      pages: [
        { id: "index", file: "index.html", title: "Overview" },
        { id: "concepts", file: "concepts.html", title: "Mental model: IAM core", track: true },
        { id: "multi-account", file: "multi-account.html", title: "Mental model: many accounts", track: true },
        { id: "decisions", file: "decisions.html", title: "Decision guides", track: true },
        { id: "lab", file: "lab.html", title: "Lab: the playbook vault", track: true },
        { id: "quiz", file: "quiz.html", title: "Quiz", track: true },
        { id: "cheatsheet", file: "cheatsheet.html", title: "Cheat sheet" }
      ] },
    { id: "m02", num: 2, slug: "02-vpc", week: 1, status: "ready", title: "VPC networking",
      blurb: "Subnets, routing, security groups, NAT, endpoints, hybrid links. Build the arena network by hand.", domains: [1, 3, 4], hours: "6¼",
      pages: [
        { id: "index", file: "index.html", title: "Overview" },
        { id: "refresher", file: "refresher.html", title: "Networking refresher", track: true },
        { id: "concepts", file: "concepts.html", title: "Mental model", track: true },
        { id: "decisions", file: "decisions.html", title: "Decision guides", track: true },
        { id: "lab", file: "lab.html", title: "Lab", track: true },
        { id: "quiz", file: "quiz.html", title: "Quiz", track: true },
        { id: "cheatsheet", file: "cheatsheet.html", title: "Cheat sheet" }
      ] },
    { id: "m03", num: 3, slug: "03-ec2", week: 2, status: "ready", pages: STD, title: "EC2, load balancing and Auto Scaling",
      blurb: "Instance families, purchase options, load balancer types, scaling policies.", domains: [2, 3, 4], hours: "4¾" },
    { id: "m04", num: 4, slug: "04-containers-lambda", week: 2, status: "ready", pages: STD, title: "Containers and Lambda in depth",
      blurb: "ECS, Fargate, EKS and Lambda: choosing compute for a workload.", domains: [2, 3, 4], hours: "4¾" },
    { id: "m05", num: 5, slug: "05-events", week: 3, status: "ready", pages: STD, title: "Events and APIs",
      blurb: "SQS, SNS, EventBridge, Step Functions, API Gateway, Cognito.", domains: [1, 2], hours: "4½" },
    { id: "m06", num: 6, slug: "06-storage", week: 3, status: "ready", pages: STD, title: "Storage",
      blurb: "S3 in depth, EBS, EFS, FSx, hybrid and transfer services.", domains: [1, 3, 4], hours: "4¾" },
    { id: "m07", num: 7, slug: "07-databases", week: 4, status: "ready", pages: STD, title: "Databases",
      blurb: "RDS, Aurora, DynamoDB, ElastiCache and the purpose-built engines.", domains: [2, 3, 4], hours: "5" },
    { id: "m08", num: 8, slug: "08-edge", week: 4, status: "ready", pages: STD, title: "DNS and edge",
      blurb: "Route 53 routing policies, CloudFront, Global Accelerator.", domains: [2, 3, 4], hours: "4¾" },
    { id: "m09", num: 9, slug: "09-data-protection", week: 4, status: "ready", pages: STD, title: "Data protection and threat detection",
      blurb: "KMS, certificates, secrets, WAF and Shield, the detection services.", domains: [1], hours: "5" },
    { id: "m10", num: 10, slug: "10-resilience", week: 5, status: "ready", pages: STD, title: "Resilience and disaster recovery",
      blurb: "High availability, RPO and RTO, the four recovery strategies.", domains: [2], hours: "5" },
    { id: "m11", num: 11, slug: "11-analytics", week: 5, status: "ready", pages: STD, title: "Analytics and ingestion",
      blurb: "Kinesis, Firehose, Glue, Athena, Lake Formation, Redshift.", domains: [3], hours: "4¾" },
    { id: "m12", num: 12, slug: "12-cost", week: 5, status: "ready", pages: STD, title: "Cost optimization and migration",
      blurb: "Purchase options, storage and data-transfer costs, cost tools, migration services.", domains: [4], hours: "4¾" },
    { id: "m13", num: 13, slug: "13-exam", week: 6, status: "ready", pages: STD, title: "Exam readiness",
      blurb: "Timed mocks, weak-area drills, the readiness gate, and a capstone review of Courtside as built.", domains: [1, 2, 3, 4], hours: "4½" }
  ],
  domains: {
    1: "Secure architectures (30%)",
    2: "Resilient architectures (26%)",
    3: "High-performing architectures (24%)",
    4: "Cost-optimized architectures (20%)"
  }
};
