/* Module 0 question bank: diagnostic across all four exam domains.
   Schema: see the header comment of site/assets/quiz.js.
   30 original scenario questions (22 single-answer, 8 select-TWO):
   9 Secure, 8 Resilient, 7 High-performing, 6 Cost-optimized. Breadth over depth.
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m00"] = {
  title: "Kickoff diagnostic",
  questions: [

    /* ---------- Domain 1: Secure ---------- */

    {
      id: "m00-q01",
      task: "1.1",
      topic: "Secure",
      qualifier: "most secure",
      stem: "<p>Courtside runs a stats importer on Amazon EC2. It reads box-score files from an S3 bucket in the same account. A developer has put an IAM user's access key and secret key in the instance's environment variables to make it work.</p>" +
        "<p>Which solution gives the importer access to the bucket in the MOST secure way?</p>",
      select: 1,
      options: [
        { text: "Create an IAM role with read access to the bucket and attach it to the instance through an instance profile.", correct: true,
          why: "The instance profile delivers temporary credentials through the instance metadata service, and they rotate automatically. Nothing long-lived is stored on the instance, and the role can be scoped to exactly this bucket." },
        { text: "Keep the IAM user, but store its access keys in AWS Secrets Manager and rotate them every 30 days.", correct: false,
          why: "Better than environment variables, but still long-lived keys that the code must fetch and handle. A role removes the keys altogether, which is what \"most secure\" asks for." },
        { text: "Add a bucket policy that allows <code>s3:GetObject</code> from the instance's private IP address.", correct: false,
          why: "S3 requests are signed by an identity; the importer still needs credentials to sign with. An IP condition can narrow access but cannot replace an identity." },
        { text: "Make the bucket readable by anyone in the account through an ACL and remove the keys from the instance.", correct: false,
          why: "ACLs are disabled by default on new buckets and widening access to every principal breaks least privilege. The instance would still have no credentials of its own." }
      ],
      decider: "<b>Access keys in environment variables</b> on an AWS compute service. The fix the exam always wants is a role, because it replaces long-lived keys with temporary credentials.",
      takeaway: "Code running on AWS compute gets permissions from a role, never from stored access keys.",
      refs: [{ label: "IAM User Guide: IAM roles for EC2", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html" }]
    },

    {
      id: "m00-q02",
      task: "1.1",
      topic: "Secure",
      qualifier: "least operational overhead",
      stem: "<p>Courtside uses AWS Organizations with separate accounts per team. The security lead requires that nobody in any member account, including account administrators, can stop or delete the organization's CloudTrail trail. New accounts are added every month.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Attach a service control policy to the organization root that denies <code>cloudtrail:StopLogging</code> and <code>cloudtrail:DeleteTrail</code>.", correct: true,
          why: "An SCP sets the maximum permissions for every principal in member accounts, administrators included, and applies to new accounts automatically because it is attached at the root." },
        { text: "Add a Deny for the CloudTrail actions to an IAM policy and attach it to every administrator role in each account.", correct: false,
          why: "It works only until an administrator detaches it from their own role, and every new account needs it added again. Guardrails that the account can edit are not guardrails." },
        { text: "Create an AWS Config rule that detects a stopped trail and sends a notification to the security team.", correct: false,
          why: "Config detects and reports after the fact. The requirement is that the action cannot happen at all." },
        { text: "Set a permissions boundary on every IAM role in each member account that excludes the CloudTrail actions.", correct: false,
          why: "Boundaries are set per role, so each new role and each new account needs work, and an administrator can create a role without one." }
      ],
      decider: "<b>Including account administrators</b> plus <b>new accounts every month</b>. Only a control that lives outside the account and is inherited by new accounts satisfies both.",
      takeaway: "To restrict everyone in an account, admins included, put the guardrail outside the account: an SCP.",
      refs: [{ label: "Organizations User Guide: Service control policies", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html" }]
    },

    {
      id: "m00-q03",
      task: "1.2",
      topic: "Secure",
      qualifier: "",
      stem: "<p>A broadcast partner wants its applications to call one internal Courtside API that sits behind a Network Load Balancer in a Courtside VPC. The partner's VPC uses the same CIDR range as Courtside's. Courtside must not expose any other resource in its VPC, and traffic must not cross the internet.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create a VPC endpoint service (AWS PrivateLink) for the NLB and let the partner create an interface endpoint to it.", correct: true,
          why: "PrivateLink exposes one service, not a network, and works even when the CIDR ranges overlap because the partner reaches it through an ENI in its own VPC." },
        { text: "Create a VPC peering connection between the two VPCs and restrict traffic with security groups.", correct: false,
          why: "Peering cannot be created between VPCs with overlapping CIDRs, and it connects whole networks rather than one service." },
        { text: "Attach both VPCs to a transit gateway and use route tables to send the partner only to the NLB subnet.", correct: false,
          why: "Transit Gateway routes between networks; overlapping CIDRs break routing, and it still opens network-level reachability." },
        { text: "Put an internet-facing Application Load Balancer in front of the API and protect it with AWS WAF.", correct: false,
          why: "This sends traffic over the internet, which the requirement forbids, and makes the API publicly reachable." }
      ],
      decider: "<b>Same CIDR range</b> and <b>one internal API</b>. Overlap rules out peering and Transit Gateway; exposing one service points to PrivateLink.",
      takeaway: "Share one service privately, even with overlapping CIDRs: PrivateLink. Join whole networks: peering or Transit Gateway.",
      refs: [{ label: "AWS PrivateLink: What is AWS PrivateLink?", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/what-is-privatelink.html" }]
    },

    {
      id: "m00-q04",
      task: "1.3",
      topic: "Secure",
      qualifier: "",
      stem: "<p>Courtside stores player medical clearances in S3. Compliance requires encryption at rest, a log of every use of the encryption key, and the ability for the security team to control who may use the key, separately from who may read the bucket.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Use server-side encryption with a customer managed AWS KMS key (SSE-KMS) and manage access in the key policy.", correct: true,
          why: "Every use of a KMS key is logged in CloudTrail, and the key policy is a second, independent gate: a reader needs both S3 and KMS permissions." },
        { text: "Use server-side encryption with Amazon S3 managed keys (SSE-S3), which is enabled by default.", correct: false,
          why: "SSE-S3 encrypts at rest, but there is no key you can write a policy for and no per-use audit trail of the key." },
        { text: "Use server-side encryption with customer-provided keys (SSE-C) and keep the keys in an on-premises vault.", correct: false,
          why: "S3 never stores the key, so the application must send it with every request. It gives no AWS-side audit of key use and adds key handling work." },
        { text: "Turn on S3 Object Lock in compliance mode so the clearances cannot be altered or deleted.", correct: false,
          why: "Object Lock is about immutability and retention, not encryption or control of who can decrypt." }
      ],
      decider: "<b>A log of every use of the key</b> and <b>control who may use the key separately</b>. Both are properties of a customer managed KMS key.",
      takeaway: "Need to audit key use or control it apart from data access? SSE-KMS with a customer managed key.",
      refs: [{ label: "S3 User Guide: Using SSE-KMS", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingKMSEncryption.html" }]
    },

    {
      id: "m00-q05",
      task: "1.3",
      topic: "Secure",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's Lambda functions connect to an Amazon RDS for PostgreSQL database. The password is currently hard-coded in the function code. The security team requires the password to be rotated every 30 days automatically.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Store the credentials in AWS Secrets Manager, turn on automatic rotation for the RDS secret, and read it at runtime.", correct: true,
          why: "Secrets Manager has built-in rotation for RDS credentials: an AWS-provided rotation function changes the password in the database and in the secret on a schedule, with no rotation code of your own to write." },
        { text: "Store the password as a SecureString in Systems Manager Parameter Store and read it at runtime.", correct: false,
          why: "Parameter Store keeps the secret encrypted but has no built-in rotation. You would write and schedule the rotation logic yourself." },
        { text: "Move the password into an encrypted Lambda environment variable and update it with a monthly script.", correct: false,
          why: "Environment variables can be encrypted, but rotation becomes a script you own and must run against both the database and every function." },
        { text: "Encrypt the password with an AWS KMS key, store the ciphertext in the code, and turn on automatic key rotation.", correct: false,
          why: "Rotating a KMS key changes the key material, not the database password. The password itself would never change." }
      ],
      decider: "<b>Rotated automatically</b>. Built-in rotation for database credentials is the feature that separates Secrets Manager from Parameter Store.",
      takeaway: "Secrets that must rotate automatically, especially database credentials: Secrets Manager.",
      refs: [{ label: "Secrets Manager User Guide: Rotate secrets", url: "https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html" }]
    },

    {
      id: "m00-q06",
      task: "1.2",
      topic: "Secure",
      qualifier: "",
      stem: "<p>Courtside's public stats website runs behind an Application Load Balancer. Logs show repeated requests with SQL injection strings in the query parameters, and a few clients sending thousands of requests a minute.</p>" +
        "<p>Which solution protects the application from these requests?</p>",
      select: 1,
      options: [
        { text: "Associate an AWS WAF web ACL with the load balancer, using managed SQL injection rules and a rate-based rule.", correct: true,
          why: "WAF inspects HTTP requests at layer 7, so it can match SQL injection patterns and block clients that exceed a request rate." },
        { text: "Subscribe to AWS Shield Advanced and attach it to the load balancer.", correct: false,
          why: "Shield Advanced is for large DDoS attacks at the network and transport layers, with cost protection and a response team. It does not inspect query strings for SQL injection." },
        { text: "Tighten the load balancer's security group to allow only ports 80 and 443 from the internet.", correct: false,
          why: "Security groups filter by port, protocol and address. The attack arrives on port 443 like any other request, so it would pass." },
        { text: "Add network ACL rules that deny the address ranges seen in the logs.", correct: false,
          why: "Blocking addresses one by one is reactive and fragile, and NACLs have a small rule limit. They cannot see the request content at all." }
      ],
      decider: "<b>SQL injection strings in the query parameters</b>. Matching request content is layer 7, which only WAF does among these.",
      takeaway: "Web exploits and rate limiting: WAF. Large-scale DDoS: Shield. Ports and addresses: security groups and NACLs.",
      refs: [{ label: "AWS WAF Developer Guide: What is AWS WAF?", url: "https://docs.aws.amazon.com/waf/latest/developerguide/waf-chapter.html" }]
    },

    {
      id: "m00-q07",
      task: "1.2",
      topic: "Secure",
      qualifier: "",
      stem: "<p>Courtside is launching a mobile app. Fans must sign up with an email address or sign in with a social identity provider, and signed-in fans upload profile photos directly to an S3 bucket. The app must not contain any long-lived AWS credentials.</p>" +
        "<p>Which combination of components should the solutions architect use?</p>",
      select: 2,
      options: [
        { text: "An Amazon Cognito user pool for sign-up and sign-in, including social identity providers.", correct: true,
          why: "A user pool is the user directory: it handles sign-up, sign-in and federation with social providers, and issues tokens." },
        { text: "An Amazon Cognito identity pool that exchanges the user's token for temporary AWS credentials scoped to their S3 prefix.", correct: true,
          why: "An identity pool turns an authenticated identity into temporary credentials for an IAM role, which is how the app reaches S3 directly without stored keys." },
        { text: "One IAM user per fan, with access keys delivered to the app after the fan signs in.", correct: false,
          why: "IAM users are for people and workloads inside your organization, there are account limits on them, and handing out access keys is exactly the long-lived credential to avoid." },
        { text: "IAM Identity Center with the social providers configured as external identity sources.", correct: false,
          why: "IAM Identity Center is for workforce access to AWS accounts and business applications, not for customer sign-up in a consumer app." },
        { text: "An access key for a shared IAM user embedded in the app, limited to <code>s3:PutObject</code>.", correct: false,
          why: "Anything embedded in a mobile app can be extracted, and the requirement rules out long-lived credentials." }
      ],
      decider: "<b>Fans sign up</b> (customer identities) and <b>upload directly to S3 without long-lived credentials</b>. The first is a user pool's job, the second an identity pool's.",
      takeaway: "Customer sign-in: Cognito user pool. Temporary AWS credentials for those users: Cognito identity pool.",
      refs: [{ label: "Cognito Developer Guide: What is Amazon Cognito?", url: "https://docs.aws.amazon.com/cognito/latest/developerguide/what-is-amazon-cognito.html" }]
    },

    {
      id: "m00-q08",
      task: "1.1",
      topic: "Secure",
      qualifier: "",
      stem: "<p>Courtside's security team has two new goals. First, find any S3 buckets that hold players' personal data such as passport numbers. Second, be alerted when API calls in the account look like they come from stolen credentials, for example from an unusual location.</p>" +
        "<p>Which combination of services should the team enable?</p>",
      select: 2,
      options: [
        { text: "Amazon Macie", correct: true,
          why: "Macie discovers and classifies sensitive data such as personal information in S3." },
        { text: "Amazon GuardDuty", correct: true,
          why: "GuardDuty analyses CloudTrail events, VPC Flow Logs and DNS logs for threats, including credentials used from unusual locations." },
        { text: "Amazon Inspector", correct: false,
          why: "Inspector scans EC2 instances, container images and Lambda functions for software vulnerabilities and network exposure, not data or API behaviour." },
        { text: "Amazon Detective", correct: false,
          why: "Detective helps investigate a finding after the fact by graphing related activity. It does not generate the initial threat alerts." },
        { text: "AWS Shield Advanced", correct: false,
          why: "Shield Advanced protects against DDoS attacks. It does nothing for data discovery or credential misuse." }
      ],
      decider: "<b>Personal data in S3</b> points to Macie; <b>API calls that look like stolen credentials</b> points to GuardDuty.",
      takeaway: "Macie finds sensitive data, GuardDuty detects threats, Inspector finds vulnerabilities, Detective investigates.",
      refs: [
        { label: "Macie User Guide: What is Amazon Macie?", url: "https://docs.aws.amazon.com/macie/latest/user/what-is-macie.html" },
        { label: "GuardDuty User Guide: What is GuardDuty?", url: "https://docs.aws.amazon.com/guardduty/latest/ug/what-is-guardduty.html" }
      ]
    },

    {
      id: "m00-q09",
      task: "1.2",
      topic: "Secure",
      qualifier: "",
      stem: "<p>Courtside has a three-tier application: a load balancer, an application tier in an Auto Scaling group, and a MySQL database on Amazon RDS. The database must accept connections only from the application tier, and application instances are replaced frequently, so their IP addresses change.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Place the database in private subnets whose route tables have no route to an internet gateway.", correct: true,
          why: "With no route to the internet gateway, the database cannot be reached from the internet whatever its other settings." },
        { text: "Allow inbound port 3306 on the database security group only from the application tier's security group.", correct: true,
          why: "Referencing a security group instead of addresses follows the instances as they are replaced, so the rule never goes stale." },
        { text: "Allow inbound port 3306 on the database security group from the current private IP addresses of the application instances.", correct: false,
          why: "The addresses change whenever Auto Scaling replaces an instance, so the rule would break or need constant updates." },
        { text: "Add a network ACL rule to the database subnets that denies all outbound traffic.", correct: false,
          why: "NACLs are stateless, so denying all outbound traffic also blocks the database's replies to the application tier." },
        { text: "Set the RDS instance to publicly accessible and restrict access with an IP allow list.", correct: false,
          why: "This gives the database a public address, the opposite of the goal, and still depends on changing IP addresses." }
      ],
      decider: "<b>IP addresses change</b> rules out address-based rules; <b>only from the application tier</b> asks for a security group reference plus private placement.",
      takeaway: "Tier-to-tier access: reference the source security group, and keep databases in private subnets.",
      refs: [{ label: "VPC User Guide: Security groups", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html" }]
    },

    /* ---------- Domain 2: Resilient ---------- */

    {
      id: "m00-q10",
      task: "2.2",
      topic: "Resilient",
      qualifier: "highly available",
      stem: "<p>Courtside's scores database runs on a single Amazon RDS for MySQL instance. Last month an Availability Zone problem took it offline for an hour during a playoff game. The team wants the database to fail over automatically, with no data loss, if its Availability Zone fails.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the instance to a Multi-AZ deployment.", correct: true,
          why: "Multi-AZ keeps a synchronously replicated standby in another AZ and fails over automatically, updating the DNS endpoint, with no committed data lost." },
        { text: "Create a read replica in another Availability Zone and point the application to it if the primary fails.", correct: false,
          why: "Read replicas use asynchronous replication, so recent writes can be lost, and promotion is a manual step rather than automatic failover." },
        { text: "Enable automated backups with a short retention period and restore to another Availability Zone when needed.", correct: false,
          why: "Restoring from backup takes time and loses anything written since the last backup point. It is a recovery method, not high availability." },
        { text: "Move the instance to a larger instance class with Provisioned IOPS storage.", correct: false,
          why: "A bigger instance is still a single instance in a single AZ. Size does not help when the AZ fails." }
      ],
      decider: "<b>Fail over automatically, with no data loss</b>. Synchronous replication plus automatic failover is Multi-AZ; read replicas are asynchronous and for reads.",
      takeaway: "RDS Multi-AZ is for availability; read replicas are for read scaling.",
      refs: [{ label: "RDS User Guide: Multi-AZ deployments", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html" }]
    },

    {
      id: "m00-q11",
      task: "2.1",
      topic: "Resilient",
      qualifier: "",
      stem: "<p>During games, arena scorers submit play-by-play events to a web tier that calls a processing service directly. When the processing service slows down or restarts, events are lost. Traffic spikes sharply at tip-off.</p>" +
        "<p>Which solution makes the system resilient to slowdowns in the processing service?</p>",
      select: 1,
      options: [
        { text: "Have the web tier send each event to an Amazon SQS queue and have the processing service poll the queue.", correct: true,
          why: "The queue stores messages durably until a consumer deletes them, so events wait out a restart and spikes are absorbed rather than dropped." },
        { text: "Have the web tier publish each event to an Amazon SNS topic that the processing service subscribes to over HTTPS.", correct: false,
          why: "SNS pushes to subscribers and retries for a while, but it is not a buffer to pull from at your own pace. A long outage or slowdown still risks losing events." },
        { text: "Add more instances to the web tier so that it can accept more requests during spikes.", correct: false,
          why: "The bottleneck is the processing service. A bigger web tier just sends more requests into the same failure." },
        { text: "Increase the timeout on the web tier's calls to the processing service so that slow calls can finish.", correct: false,
          why: "The tiers stay tightly coupled. Longer timeouts tie up web tier capacity and do nothing when the service restarts." }
      ],
      decider: "<b>Events are lost when the processing service slows down or restarts</b>. A durable buffer between producer and consumer is the decoupling fix.",
      takeaway: "Decouple a producer from a slow or failing consumer with a queue.",
      refs: [{ label: "SQS Developer Guide: What is Amazon SQS?", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html" }]
    },

    {
      id: "m00-q12",
      task: "2.2",
      topic: "Resilient",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's live-scores API needs at least six EC2 instances running at all times to serve its load, even if an entire Availability Zone fails. The Region has three Availability Zones.</p>" +
        "<p>Which deployment meets these requirements MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Three instances in each of three Availability Zones, nine in total.", correct: true,
          why: "Losing any one AZ leaves six instances, which meets the requirement, and nine is the smallest total that does." },
        { text: "Six instances in each of two Availability Zones, twelve in total.", correct: false,
          why: "This also leaves six after an AZ failure, but it runs twelve instances. It meets the requirement at higher cost." },
        { text: "Three instances in each of two Availability Zones, six in total.", correct: false,
          why: "Losing one AZ leaves three instances, half the required capacity." },
        { text: "Two instances in each of three Availability Zones, six in total.", correct: false,
          why: "Losing one AZ leaves four instances, below the six required." }
      ],
      decider: "<b>At least six at all times, even if an AZ fails</b>. That is fault tolerance, so count what is left after removing the largest AZ, then pick the cheapest layout that still leaves six.",
      takeaway: "Fault tolerant means no loss of capacity: spread across more AZs so the spare capacity you buy is smaller.",
      refs: [{ label: "EC2 User Guide: Regions and Availability Zones", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-regions-availability-zones.html" }]
    },

    {
      id: "m00-q13",
      task: "2.2",
      topic: "Resilient",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's historical archive application must be recoverable in another AWS Region if its primary Region becomes unavailable. The business accepts up to 24 hours of data loss and up to 12 hours to restore service. The budget for disaster recovery is small.</p>" +
        "<p>Which disaster recovery strategy is MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "Backup and restore: copy backups to the second Region and rebuild the stack from infrastructure as code when needed.", correct: true,
          why: "With an RPO of 24 hours and an RTO of 12 hours, daily cross-Region backups and a scripted rebuild are enough, and nothing runs in the second Region until it is needed." },
        { text: "Pilot light: keep a replicated database running in the second Region and start the application servers on failover.", correct: false,
          why: "Pilot light would meet the targets, but it pays for a running database all the time to recover faster than the business needs." },
        { text: "Warm standby: run a scaled-down copy of the full stack in the second Region and scale it up on failover.", correct: false,
          why: "Warm standby gives an RTO of minutes, far better than required, at the cost of a full stack running continuously." },
        { text: "Multi-site active-active: serve traffic from both Regions at full capacity at all times.", correct: false,
          why: "Near-zero RTO and RPO at roughly double the cost. Nothing in the requirements justifies it." }
      ],
      decider: "<b>24 hours of data loss, 12 hours to restore, small budget</b>. Loose RPO and RTO plus cost point to the cheapest strategy that still meets them.",
      takeaway: "Match the DR strategy to RPO and RTO: the looser the targets, the less you keep running in the second Region.",
      refs: [{ label: "Disaster Recovery of Workloads on AWS: DR options in the cloud", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html" }]
    },

    {
      id: "m00-q14",
      task: "2.1",
      topic: "Resilient",
      qualifier: "",
      stem: "<p>Courtside's fantasy-league web app runs on EC2 instances in an Auto Scaling group behind an Application Load Balancer. Users complain that they are logged out whenever the group scales in or an instance is replaced. Sessions are kept in memory on each instance.</p>" +
        "<p>Which solution fixes this problem?</p>",
      select: 1,
      options: [
        { text: "Store session data in Amazon ElastiCache so that any instance can read any user's session.", correct: true,
          why: "Moving state out of the instances makes the web tier stateless: any instance can serve any request, and replacing an instance loses nothing." },
        { text: "Turn on sticky sessions on the load balancer so that each user always reaches the same instance.", correct: false,
          why: "Stickiness keeps a user on one instance, but when that instance is terminated its in-memory sessions still disappear." },
        { text: "Store session data on an Amazon EBS volume attached to each instance.", correct: false,
          why: "Each volume belongs to one instance in one AZ, so the session is still tied to that instance and lost or stranded when it is replaced." },
        { text: "Set the Auto Scaling group's minimum and maximum size to the same value so that it never scales in.", correct: false,
          why: "This removes elasticity and still loses sessions whenever an unhealthy instance is replaced." }
      ],
      decider: "<b>Logged out whenever an instance is replaced</b> with <b>sessions in memory</b>. The state lives in the wrong place; move it to a shared store.",
      takeaway: "Make web tiers stateless by keeping sessions in a shared store such as ElastiCache or DynamoDB.",
      refs: [{ label: "ElastiCache User Guide: What is Amazon ElastiCache?", url: "https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html" }]
    },

    {
      id: "m00-q15",
      task: "2.2",
      topic: "Resilient",
      qualifier: "",
      stem: "<p>Courtside's ticketing site runs in one AWS Region. If the site becomes unhealthy, visitors should automatically be sent to a static \"we'll be right back\" page hosted in an S3 bucket in another Region. Under normal conditions, nobody should see the static page.</p>" +
        "<p>Which Amazon Route 53 configuration meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Failover routing with a health check on the primary record and the S3 website as the secondary record.", correct: true,
          why: "Failover routing answers with the primary while its health check passes and switches to the secondary only when it fails." },
        { text: "Weighted routing with a weight of 90 on the site and 10 on the S3 website.", correct: false,
          why: "Weighted routing splits traffic by proportion, so one visitor in ten would see the static page even while the site is healthy." },
        { text: "Latency-based routing between the site and the S3 website.", correct: false,
          why: "Latency routing would send some visitors to the static page under normal conditions whenever it is closer to them." },
        { text: "Geolocation routing that sends each continent to the nearest of the two.", correct: false,
          why: "Geolocation routes by where the visitor is, so some visitors would always see the static page." }
      ],
      decider: "<b>Only when unhealthy</b> and <b>nobody should see it normally</b>. That is active-passive, which is failover routing with a health check.",
      takeaway: "Active-passive across Regions: Route 53 failover routing plus health checks.",
      refs: [{ label: "Route 53 Developer Guide: Configuring DNS failover", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/dns-failover.html" }]
    },

    {
      id: "m00-q16",
      task: "2.1",
      topic: "Resilient",
      qualifier: "",
      stem: "<p>Courtside's API runs on EC2 instances in an Auto Scaling group behind an Application Load Balancer. Sometimes the application process hangs: the instance keeps passing its EC2 status checks, but the API returns errors. The target group's health check requests a static page that the web server still serves while the application is hung. Auto Scaling never replaces these instances.</p>" +
        "<p>Which combination of changes will cause hung instances to be replaced automatically?</p>",
      select: 2,
      options: [
        { text: "Configure the target group health check to call an application endpoint such as <code>/health</code>.", correct: true,
          why: "A health check against the application itself is what notices the hung process; an instance-level check cannot." },
        { text: "Change the Auto Scaling group's health check type to include Elastic Load Balancing health checks.", correct: true,
          why: "By default Auto Scaling uses only EC2 status checks. Turning on ELB health checks makes it terminate and replace instances that the load balancer marks unhealthy." },
        { text: "Increase the Auto Scaling group's minimum capacity by two instances.", correct: false,
          why: "More instances hide the problem for a while, but the hung ones still stay in service and still receive no replacement." },
        { text: "Turn on detailed monitoring for the instances to get one-minute metrics.", correct: false,
          why: "Detailed monitoring changes metric resolution. It has no effect on how health is judged." },
        { text: "Add a scheduled scaling action that replaces all instances every night.", correct: false,
          why: "Hung instances would keep failing requests until the next night. This is a workaround, not health-based replacement." }
      ],
      decider: "<b>Passes its EC2 status checks</b> but <b>returns errors</b>. The health signal has to come from the application, and Auto Scaling has to be told to act on it.",
      takeaway: "For an ASG behind a load balancer, use ELB health checks so that application failures trigger replacement.",
      refs: [{ label: "EC2 Auto Scaling User Guide: Health checks", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-health-checks.html" }]
    },

    {
      id: "m00-q17",
      task: "2.2",
      topic: "Resilient",
      qualifier: "",
      stem: "<p>Courtside keeps game footage metadata and highlight clips in an S3 bucket. The team needs to recover objects that are accidentally overwritten or deleted, and to keep a copy of all data available if the bucket's Region becomes unavailable.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Enable S3 Versioning on the bucket.", correct: true,
          why: "Versioning keeps prior versions on overwrite and turns a delete into a delete marker, so earlier versions can be restored. Replication also requires it." },
        { text: "Configure S3 Cross-Region Replication to a bucket in another Region.", correct: true,
          why: "Replication copies new objects to a bucket in a second Region, so a copy survives the loss of the first Region. Objects that existed before the rule are copied with S3 Batch Replication." },
        { text: "Move the objects to the S3 One Zone-Infrequent Access storage class.", correct: false,
          why: "One Zone-IA stores data in a single AZ, which lowers resilience instead of raising it." },
        { text: "Enable S3 Transfer Acceleration on the bucket.", correct: false,
          why: "Transfer Acceleration speeds up uploads over long distances through edge locations. It makes no copies." },
        { text: "Use S3 Intelligent-Tiering for all objects in the bucket.", correct: false,
          why: "Intelligent-Tiering moves objects between access tiers to save money. It neither keeps old versions nor copies data across Regions." }
      ],
      decider: "<b>Accidentally overwritten or deleted</b> points to versioning; <b>Region becomes unavailable</b> points to cross-Region replication.",
      takeaway: "Protect S3 data from mistakes with versioning, and from Region loss with cross-Region replication.",
      refs: [
        { label: "S3 User Guide: Using versioning", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html" },
        { label: "S3 User Guide: Replicating objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication.html" }
      ]
    },

    /* ---------- Domain 3: High-performing ---------- */

    {
      id: "m00-q18",
      task: "3.3",
      topic: "High-performing",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's live leaderboard reads player stats from an Amazon DynamoDB table. During games the same items are read thousands of times a second, and the product team wants read latency in microseconds rather than milliseconds. Developers want to change as little code as possible.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Put a DynamoDB Accelerator (DAX) cluster in front of the table and point the SDK client at it.", correct: true,
          why: "DAX is an in-memory cache built for DynamoDB that speaks the DynamoDB API, so reads drop to microseconds with only a client change." },
        { text: "Add an Amazon ElastiCache for Redis cluster and write cache-aside logic in the application.", correct: false,
          why: "This can reach similar latency, but the developers must write and maintain caching and invalidation code, which the requirement wants to avoid." },
        { text: "Increase the table's provisioned read capacity units.", correct: false,
          why: "More capacity prevents throttling, but each read is still served by DynamoDB at single-digit milliseconds." },
        { text: "Convert the table to a global table with replicas in two more Regions.", correct: false,
          why: "Global tables bring data closer to users in other Regions. They do not make reads in the same Region faster." }
      ],
      decider: "<b>Microseconds</b> plus <b>change as little code as possible</b> on a DynamoDB table. DAX is the API-compatible cache.",
      takeaway: "DynamoDB plus microsecond reads with minimal code change: DAX.",
      refs: [{ label: "DynamoDB Developer Guide: In-memory acceleration with DAX", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DAX.html" }]
    },

    {
      id: "m00-q19",
      task: "3.4",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Courtside streams live score updates to a companion app over a custom UDP protocol from servers in one AWS Region. Fans on other continents see lag and jitter. Some stadium networks only allow outbound traffic to a fixed list of IP addresses.</p>" +
        "<p>Which solution improves performance for these users?</p>",
      select: 1,
      options: [
        { text: "Put AWS Global Accelerator in front of the servers.", correct: true,
          why: "Global Accelerator takes UDP and TCP traffic onto the AWS backbone at the nearest edge location and provides two static anycast IP addresses that can be allow-listed." },
        { text: "Put an Amazon CloudFront distribution in front of the servers.", correct: false,
          why: "CloudFront is an HTTP and HTTPS content delivery network. It does not carry a custom UDP protocol." },
        { text: "Use Amazon Route 53 latency-based routing to the servers.", correct: false,
          why: "With servers in one Region, latency routing has nothing to choose between, and traffic still crosses the public internet the whole way." },
        { text: "Enable S3 Transfer Acceleration for the score updates.", correct: false,
          why: "Transfer Acceleration speeds up transfers to and from S3 buckets. The updates come from servers, not S3." }
      ],
      decider: "<b>Custom UDP protocol</b> and <b>a fixed list of IP addresses</b>. Non-HTTP traffic and static IPs both point away from CloudFront to Global Accelerator.",
      takeaway: "HTTP content and caching: CloudFront. TCP or UDP, static IPs, fast regional failover: Global Accelerator.",
      refs: [{ label: "Global Accelerator Developer Guide: What is AWS Global Accelerator?", url: "https://docs.aws.amazon.com/global-accelerator/latest/dg/what-is-global-accelerator.html" }]
    },

    {
      id: "m00-q20",
      task: "3.1",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Courtside's video-tagging application runs on Linux EC2 instances in an Auto Scaling group across three Availability Zones. All instances must read and write the same set of files at the same time through a standard POSIX file system, and the amount of data grows unpredictably.</p>" +
        "<p>Which storage solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Amazon Elastic File System (EFS) mounted on every instance.", correct: true,
          why: "EFS is a managed NFS file system that many Linux instances across AZs can mount at once, and it grows and shrinks automatically." },
        { text: "An Amazon EBS Provisioned IOPS volume with Multi-Attach enabled.", correct: false,
          why: "Multi-Attach works only within one AZ, needs a cluster-aware file system, and has a fixed size. It cannot serve instances in three AZs." },
        { text: "An Amazon S3 bucket that the application reads and writes through the S3 API.", correct: false,
          why: "S3 is object storage, not a POSIX file system. The application would need rewriting to use it." },
        { text: "Instance store volumes on each instance, synchronised with a scheduled script.", correct: false,
          why: "Instance store is lost when an instance stops or is replaced, and syncing copies does not give simultaneous shared access." }
      ],
      decider: "<b>Same files at the same time</b> across <b>three Availability Zones</b> through <b>POSIX</b>. Shared, multi-AZ, Linux file system is EFS.",
      takeaway: "Shared Linux file system across AZs: EFS. Block storage for one instance: EBS. Objects: S3.",
      refs: [{ label: "EFS User Guide: What is Amazon EFS?", url: "https://docs.aws.amazon.com/efs/latest/ug/whatisefs.html" }]
    },

    {
      id: "m00-q21",
      task: "3.5",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Courtside collects a stream of player-tracking events from arena cameras. Three independent applications must each read the full stream in real time: a live dashboard, a fraud detector and an archiver. The team also wants to be able to re-read the last day of events after deploying a bug fix.</p>" +
        "<p>Which service should ingest the events?</p>",
      select: 1,
      options: [
        { text: "Amazon Kinesis Data Streams", correct: true,
          why: "A data stream keeps records for a retention period, lets several consumers read the same records independently, and lets a consumer re-read from an earlier position." },
        { text: "Amazon Data Firehose", correct: false,
          why: "Firehose delivers a stream to a destination such as S3 or Redshift. It has no consumers that read independently and no replay." },
        { text: "Amazon SQS standard queue", correct: false,
          why: "Each message is processed by one consumer and deleted, so three applications cannot each read every event, and there is no replay." },
        { text: "Amazon SNS standard topic", correct: false,
          why: "SNS can fan out to several subscribers, but it does not retain messages, so there is nothing to re-read after a fix." }
      ],
      decider: "<b>Three applications each read the full stream</b> and <b>re-read the last day</b>. Multiple consumers plus replay is Kinesis Data Streams.",
      takeaway: "Real-time stream with several consumers and replay: Kinesis Data Streams. Load into a destination: Firehose.",
      refs: [{ label: "Kinesis Data Streams Developer Guide: What is Kinesis Data Streams?", url: "https://docs.aws.amazon.com/streams/latest/dev/introduction.html" }]
    },

    {
      id: "m00-q22",
      task: "3.2",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Courtside's game-day API runs on AWS Lambda behind Amazon API Gateway. Traffic jumps from almost nothing to thousands of requests a second in the minutes before each tip-off, and the first requests in each burst are slow because of function initialisation. Game times are published weeks in advance.</p>" +
        "<p>Which solution removes the initialisation delay at tip-off?</p>",
      select: 1,
      options: [
        { text: "Configure provisioned concurrency, scheduled with Application Auto Scaling to rise before each game.", correct: true,
          why: "Provisioned concurrency keeps a set number of execution environments initialised and ready, and a schedule can raise it ahead of known peaks." },
        { text: "Set reserved concurrency on the function to the expected peak.", correct: false,
          why: "Reserved concurrency guarantees and caps how many environments the function may use, but it does not pre-initialise any of them." },
        { text: "Increase the function's timeout to the maximum.", correct: false,
          why: "A longer timeout lets slow requests finish instead of failing; it does not make initialisation any faster." },
        { text: "Turn on API Gateway caching for every method of the API.", correct: false,
          why: "Caching helps repeated identical GET requests, but live game data changes constantly and new requests still hit cold functions." }
      ],
      decider: "<b>Slow because of function initialisation</b> at <b>known times</b>. Pre-initialised environments on a schedule is provisioned concurrency.",
      takeaway: "Lambda cold starts at predictable peaks: provisioned concurrency. Reserved concurrency only sets limits.",
      refs: [{ label: "Lambda Developer Guide: Provisioned concurrency", url: "https://docs.aws.amazon.com/lambda/latest/dg/provisioned-concurrency.html" }]
    },

    {
      id: "m00-q23",
      task: "3.3",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Courtside's Amazon RDS for MySQL database slows to a crawl during games. Monitoring shows the load is almost entirely reads: the same team and player pages are requested again and again, and analysts run long reporting queries at the same time. Writes are light.</p>" +
        "<p>Which combination of actions will improve read performance?</p>",
      select: 2,
      options: [
        { text: "Create read replicas and send the analysts' reporting queries to them.", correct: true,
          why: "Read replicas serve read traffic from separate instances, taking the heavy reporting load off the primary." },
        { text: "Cache the frequently requested pages' query results in Amazon ElastiCache.", correct: true,
          why: "Repeated identical reads are what a cache is for: they are answered from memory and never reach the database." },
        { text: "Convert the instance to a Multi-AZ deployment with one standby instance.", correct: false,
          why: "In a Multi-AZ instance deployment the standby cannot serve reads; it exists only for failover." },
        { text: "Turn on storage autoscaling for the database.", correct: false,
          why: "Storage autoscaling adds disk space when the volume fills. Space is not the problem here." },
        { text: "Enable automated backups with a longer retention period.", correct: false,
          why: "Backups protect data; they do nothing for query performance." }
      ],
      decider: "<b>Almost entirely reads</b>, <b>the same pages again and again</b>, and <b>long reporting queries</b>. Repeated reads point to a cache; heavy separate read workloads point to replicas.",
      takeaway: "Scale reads with read replicas and caching; Multi-AZ standbys are for failover, not reads.",
      refs: [{ label: "RDS User Guide: Working with read replicas", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html" }]
    },

    {
      id: "m00-q24",
      task: "3.4",
      topic: "High-performing",
      qualifier: "",
      stem: "<p>Scouts around the world upload game recordings of 5 to 20 GB each to a single S3 bucket in us-west-2. Uploads from Europe and Asia are slow and often fail partway, forcing the scout to start again.</p>" +
        "<p>Which combination of actions will make the uploads faster and more reliable?</p>",
      select: 2,
      options: [
        { text: "Enable S3 Transfer Acceleration on the bucket and upload through the accelerate endpoint.", correct: true,
          why: "Transfer Acceleration routes uploads to the nearest edge location and then across the AWS backbone, which helps most over long distances." },
        { text: "Use multipart upload so that parts upload in parallel and a failed part can be retried alone.", correct: true,
          why: "Multipart upload sends parts in parallel for throughput and lets a failure retry one part instead of the whole file." },
        { text: "Create a gateway VPC endpoint for S3 in the bucket's VPC.", correct: false,
          why: "Gateway endpoints serve traffic from inside a VPC. The scouts are on the internet and would never use it." },
        { text: "Serve the bucket through Amazon CloudFront with signed URLs.", correct: false,
          why: "Signed URLs control who may access content, and CloudFront is chiefly for delivering content. It is not the S3 feature for faster large uploads." },
        { text: "Move the bucket to the S3 Express One Zone storage class.", correct: false,
          why: "Express One Zone gives very low latency to compute in the same AZ. It does nothing for long-distance uploads." }
      ],
      decider: "<b>Around the world</b> points to Transfer Acceleration; <b>5 to 20 GB</b> that <b>fail partway</b> points to multipart upload.",
      takeaway: "Large, distant S3 uploads: multipart upload plus Transfer Acceleration.",
      refs: [
        { label: "S3 User Guide: Transfer Acceleration", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/transfer-acceleration.html" },
        { label: "S3 User Guide: Multipart upload", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html" }
      ]
    },

    /* ---------- Domain 4: Cost-optimized ---------- */

    {
      id: "m00-q25",
      task: "4.1",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>Courtside writes application logs to S3. Engineers read the logs often during the first 30 days. After that, the logs are read only during an annual audit, when a 12-hour wait for retrieval is acceptable. The logs must be kept for seven years.</p>" +
        "<p>Which solution is MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "Store logs in S3 Standard and add a lifecycle rule that moves them to S3 Glacier Deep Archive after 30 days.", correct: true,
          why: "The access pattern is known, so a lifecycle rule can move logs straight to the cheapest class. Deep Archive's standard retrieval completes within 12 hours, which the audit allows." },
        { text: "Store logs in S3 Intelligent-Tiering from the start.", correct: false,
          why: "Intelligent-Tiering suits unknown or changing access patterns and adds a per-object monitoring fee. Here the pattern is known, so a lifecycle rule is cheaper." },
        { text: "Store logs in S3 Standard and move them to S3 Standard-IA after 30 days.", correct: false,
          why: "Standard-IA is for data needed in milliseconds but read rarely. Paying for instant access to logs read once a year costs far more than Deep Archive." },
        { text: "Store logs in S3 Standard and move them to S3 Glacier Flexible Retrieval after 30 days.", correct: false,
          why: "Flexible Retrieval would work, but its storage costs more than Deep Archive, and the faster retrieval it offers is not needed." }
      ],
      decider: "<b>A 12-hour wait is acceptable</b> for data read <b>once a year</b>. The slowest, cheapest archive class still meets the retrieval time.",
      takeaway: "Known access pattern: lifecycle rules to the cheapest class that meets retrieval time. Unknown pattern: Intelligent-Tiering.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m00-q26",
      task: "4.2",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>Courtside runs two EC2 workloads. The first is a web tier that needs ten instances running 24 hours a day, and the company will keep it for at least three years. The second is a nightly stats-crunching batch job that checkpoints its progress and can be stopped and resumed at any time.</p>" +
        "<p>Which combination of purchasing choices is MOST cost-effective?</p>",
      select: 2,
      options: [
        { text: "Cover the web tier with a three-year Compute Savings Plan.", correct: true,
          why: "A steady, long-lived baseline is exactly what a commitment discount is for, and a three-year term gives the deepest discount. (An EC2 Instance Savings Plan or Standard Reserved Instances would discount slightly more if the instance family is fixed; neither is offered here.)" },
        { text: "Run the batch job on Spot Instances.", correct: true,
          why: "The job can be interrupted and resumed, so it can use spare capacity at a large discount and tolerate reclaims." },
        { text: "Run the batch job on On-Demand Instances.", correct: false,
          why: "On-Demand works, but it charges full price for a workload that tolerates interruption." },
        { text: "Run the web tier on Spot Instances.", correct: false,
          why: "A web tier that must always run cannot tolerate instances being reclaimed with two minutes' notice." },
        { text: "Run both workloads on Dedicated Hosts.", correct: false,
          why: "Dedicated Hosts are for licensing or compliance needs tied to physical servers. Nothing here requires them, and they cost more." }
      ],
      decider: "<b>24 hours a day for at least three years</b> points to a commitment; <b>can be stopped and resumed at any time</b> points to Spot.",
      takeaway: "Steady baseline: Savings Plans or Reserved Instances. Interruptible work: Spot. Short or unpredictable: On-Demand.",
      refs: [
        { label: "EC2 User Guide: Spot Instances", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html" },
        { label: "Savings Plans User Guide: What are Savings Plans?", url: "https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html" }
      ]
    },

    {
      id: "m00-q27",
      task: "4.2",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is building a small API that lets coaches submit lineup changes. It will receive a few thousand requests a day, mostly during evening games, and almost none overnight. Each request takes under a second to process.</p>" +
        "<p>Which compute option is MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "AWS Lambda functions behind Amazon API Gateway.", correct: true,
          why: "Lambda charges per request and per millisecond of run time, so idle hours cost nothing. A few thousand short requests a day cost very little." },
        { text: "A single small EC2 instance running all day behind an Application Load Balancer.", correct: false,
          why: "The instance and the load balancer are billed every hour, including the long idle overnight periods." },
        { text: "An Amazon ECS service on Fargate with two tasks running at all times.", correct: false,
          why: "Fargate tasks are billed while they run, so two always-on tasks pay for idle time just like instances." },
        { text: "An AWS Elastic Beanstalk environment with a load-balanced Auto Scaling group.", correct: false,
          why: "Beanstalk simplifies deployment but still runs EC2 instances and a load balancer around the clock." }
      ],
      decider: "<b>A few thousand requests a day</b> and <b>almost none overnight</b>. Low, bursty traffic with idle periods favours pay-per-request compute.",
      takeaway: "Low or spiky traffic with idle time: serverless, because you pay nothing while idle.",
      refs: [{ label: "Lambda Developer Guide: What is AWS Lambda?", url: "https://docs.aws.amazon.com/lambda/latest/dg/welcome.html" }]
    },

    {
      id: "m00-q28",
      task: "4.3",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is launching a new prediction game that stores picks in Amazon DynamoDB. Nobody knows how popular it will be. Traffic is expected to be zero for days at a time and then spike sharply when a big game is announced.</p>" +
        "<p>Which capacity choice is MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "Use on-demand capacity mode for the table.", correct: true,
          why: "On-demand bills per request and adapts to spikes with no capacity planning, so idle days cost only storage." },
        { text: "Use provisioned capacity sized for the largest expected spike.", correct: false,
          why: "Provisioned capacity is billed every hour whether used or not, so sizing for the peak pays for it through every idle day." },
        { text: "Use provisioned capacity with auto scaling between a low minimum and a high maximum.", correct: false,
          why: "Auto scaling suits gradual, predictable changes. It reacts over minutes, so sudden spikes can be throttled, and it still bills the minimum continuously." },
        { text: "Buy reserved capacity for one year at the expected average level.", correct: false,
          why: "Reserved capacity rewards steady, predictable use. With unknown demand, the commitment is a gamble." }
      ],
      decider: "<b>Nobody knows how popular it will be</b>, <b>zero for days</b> and <b>spikes sharply</b>. Unpredictable traffic points to on-demand.",
      takeaway: "DynamoDB: unknown or spiky traffic, on-demand; steady and predictable, provisioned (with auto scaling or reservations).",
      refs: [{ label: "DynamoDB Developer Guide: What is Amazon DynamoDB?", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html" }]
    },

    {
      id: "m00-q29",
      task: "4.4",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>EC2 instances in Courtside's private subnets download several terabytes a month of raw tracking data from S3 buckets in the same Region. The monthly bill shows large NAT gateway data processing charges for this traffic.</p>" +
        "<p>Which change will reduce these costs MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create a gateway VPC endpoint for S3 and add it to the private subnets' route tables.", correct: true,
          why: "A gateway endpoint routes S3 traffic privately with no hourly or per-GB charge, so the traffic stops passing through the NAT gateway." },
        { text: "Create an interface VPC endpoint for S3 in each private subnet.", correct: false,
          why: "Interface endpoints also bypass the NAT gateway, but they bill per hour per AZ and per GB processed. The gateway endpoint is free." },
        { text: "Replace the NAT gateway with a NAT instance on a small EC2 instance.", correct: false,
          why: "This trades processing charges for an instance you must manage, patch and scale, and it becomes a bottleneck and single point of failure." },
        { text: "Move the instances to public subnets with public IP addresses and use the internet gateway.", correct: false,
          why: "It removes the NAT charge by exposing the instances to the internet, which weakens security and is not how to fix a cost problem." }
      ],
      decider: "<b>NAT gateway data processing charges</b> for traffic <b>to S3 in the same Region</b>. S3 and DynamoDB have free gateway endpoints.",
      takeaway: "Private subnets talking to S3 or DynamoDB: a gateway endpoint removes NAT charges at no cost.",
      refs: [{ label: "AWS PrivateLink: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }]
    },

    {
      id: "m00-q30",
      task: "4.1",
      topic: "Cost-optimized",
      qualifier: "most cost-effective",
      stem: "<p>A Courtside reporting database on EC2 needs a 200 GiB block volume that sustains 6,000 IOPS of random reads and writes. The team is choosing an Amazon EBS volume type.</p>" +
        "<p>Which option meets the requirement MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "A 200 GiB gp3 volume with IOPS provisioned to 6,000.", correct: true,
          why: "gp3 lets you set IOPS independently of size, above its 3,000 IOPS baseline, so you pay for 200 GiB and the extra IOPS only." },
        { text: "A gp2 volume enlarged until its baseline reaches 6,000 IOPS.", correct: false,
          why: "gp2 performance scales with size at 3 IOPS per GiB, so you would pay for about 2,000 GiB to get 6,000 IOPS." },
        { text: "A 200 GiB io2 volume with 6,000 provisioned IOPS.", correct: false,
          why: "io2 meets the requirement, but its per-IOPS pricing makes it more expensive. It is for higher IOPS or durability needs than this." },
        { text: "A 200 GiB st1 Throughput Optimized HDD volume.", correct: false,
          why: "st1 is built for large sequential reads and writes. It performs poorly for small random I/O, and tops out at 500 IOPS per volume." }
      ],
      decider: "<b>200 GiB</b> but <b>6,000 IOPS</b>. Performance that is high relative to size calls for a type where IOPS are set independently of size.",
      takeaway: "Default to gp3; reach for io2 only when IOPS or durability needs exceed what gp3 offers.",
      refs: [{ label: "EBS User Guide: Volume types", url: "https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volume-types.html" }]
    }

  ]
};
