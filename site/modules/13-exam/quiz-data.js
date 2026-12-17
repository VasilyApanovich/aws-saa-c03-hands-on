/* Module 13 question bank: mixed mock exam.
   Schema: see the header comment of site/assets/quiz.js.
   40 original scenario questions weighted by exam domain
   (12 secure, 10 resilient, 10 high-performing, 8 cost-optimized),
   28 single-answer and 12 select-TWO. `topic` is the domain name.
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m13"] = {
  title: "Mixed mock exam",
  questions: [

    /* ---------- Domain 1: Design secure architectures (12) ---------- */

    {
      id: "m13-q01",
      task: "1.1",
      topic: "Secure architectures",
      qualifier: "most secure",
      stem: "<p>Courtside runs a scheduling service on Amazon EC2 in its <code>apps</code> account. A new feature must list the EC2 instances and EBS volumes in the separate <code>analytics</code> account every hour. Security policy forbids long-lived credentials.</p>" +
        "<p>Which solution meets these requirements in the most secure way?</p>",
      select: 1,
      options: [
        { text: "Create a role in <code>analytics</code> with read-only EC2 permissions and a trust policy naming the service's role in <code>apps</code>; the service calls <code>sts:AssumeRole</code>.", correct: true,
          why: "Cross-account role assumption gives temporary credentials that expire on their own, scoped to exactly the permissions in the <code>analytics</code> role. The trust policy controls who may assume it, and nothing long-lived is stored anywhere." },
        { text: "Create an IAM user in <code>analytics</code> with read-only EC2 permissions and store its access keys in AWS Secrets Manager in <code>apps</code>.", correct: false,
          why: "Access keys are exactly the long-lived credentials the policy forbids. Storing them in Secrets Manager protects them at rest but does not change what they are." },
        { text: "Share the instances and volumes from <code>analytics</code> to <code>apps</code> with AWS Resource Access Manager (AWS RAM).", correct: false,
          why: "AWS RAM shares specific resource types such as subnets or Transit Gateways so another account can use them. It does not grant one account API permissions to describe another account's instances." },
        { text: "Attach a service control policy to the <code>analytics</code> account that allows <code>ec2:Describe*</code> for principals from <code>apps</code>.", correct: false,
          why: "SCPs never grant permissions; they only set the maximum that IAM policies inside an account can use. Something still has to grant access, and that something is a role." }
      ],
      decider: "<b>Separate account</b> plus <b>no long-lived credentials</b>. Cross-account API access without keys means a role in the target account that the caller assumes.",
      takeaway: "Cross-account access is a role in the account that owns the resources, trusted by the caller, assumed through STS.",
      refs: [{ label: "IAM User Guide: Cross-account access with roles", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/tutorial_cross-account-with-roles.html" }]
    },

    {
      id: "m13-q02",
      task: "1.1",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>Courtside has 30 member accounts in AWS Organizations. Each account has local administrators. The security team must guarantee that nobody in any member account, including those administrators, can stop or delete the AWS CloudTrail trails that the security team created.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Attach a service control policy to the root of the organization that denies <code>cloudtrail:StopLogging</code> and <code>cloudtrail:DeleteTrail</code>.", correct: true,
          why: "An SCP limits every principal in the member accounts, including their administrators and root users, and only the management account (or an account it has delegated policy management to) can change it. A Deny there cannot be undone by any IAM policy inside a member account." },
        { text: "Attach an IAM policy that denies the two CloudTrail actions to every IAM role and user in each member account.", correct: false,
          why: "The local administrators manage IAM in their own accounts, so they can detach or edit the policy and then stop the trail." },
        { text: "Deploy an AWS Config rule that detects a stopped trail and sends an alert to the security team.", correct: false,
          why: "AWS Config detects and reports; it does not prevent. The requirement says nobody <i>can</i> stop the trail, which is a preventive control." },
        { text: "Attach a permissions boundary that excludes CloudTrail actions to every administrator role in the member accounts.", correct: false,
          why: "A boundary is set inside the account, so an administrator with IAM rights can remove it from their own role or create a new role without it." }
      ],
      decider: "<b>Including those administrators</b>. Any control that lives inside the member account can be removed by its administrators; only an SCP sits above them.",
      takeaway: "To stop account administrators from doing something, use an SCP: a guardrail they cannot edit.",
      refs: [{ label: "Organizations User Guide: Service control policies", url: "https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html" }]
    },

    {
      id: "m13-q03",
      task: "1.1",
      topic: "Secure architectures",
      qualifier: "least operational overhead",
      stem: "<p>A Python application on Amazon EC2 uploads match reports to an S3 bucket. A code review found an access key and secret key hard-coded in the application's configuration file.</p>" +
        "<p>Which change removes the stored credentials with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Attach an IAM role to the instance through an instance profile, grant the role <code>s3:PutObject</code> on the bucket, and delete the keys from the file.", correct: true,
          why: "The SDK picks up the role's temporary credentials from instance metadata automatically and they rotate on their own. There is nothing to store, rotate or distribute." },
        { text: "Move the access key and secret key into AWS Secrets Manager and have the application read them at startup.", correct: false,
          why: "This hides the keys better but keeps long-lived keys in use, and adds rotation work. A role removes the keys altogether." },
        { text: "Move the keys into environment variables set in the instance's user data script.", correct: false,
          why: "The keys are still long-lived, and user data is readable by anyone who can describe the instance attributes. It moves the problem rather than removing it." },
        { text: "Encrypt the configuration file with an AWS KMS key and decrypt it when the application starts.", correct: false,
          why: "Encryption protects the file at rest but the application still uses the same static keys, and now also needs KMS permissions, which would come from a role anyway." }
      ],
      decider: "<b>Application on EC2</b> needing an AWS API. Compute that runs in AWS gets credentials from a role, never from stored keys.",
      takeaway: "Code running on EC2, Lambda or ECS uses a role. Stored access keys are always the wrong answer.",
      refs: [{ label: "IAM User Guide: Use a role for applications on EC2", url: "https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_switch-role-ec2.html" }]
    },

    {
      id: "m13-q04",
      task: "1.2",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>Batch jobs on EC2 instances in private subnets read from an S3 bucket in the same Region. The VPC has no internet gateway and must not get one. The security team also requires that the bucket can be read only through this network path.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Create a gateway VPC endpoint for Amazon S3 and associate it with the route tables of the private subnets.", correct: true,
          why: "A gateway endpoint adds a route to S3 through the AWS network, so the instances reach the bucket with no internet gateway or NAT." },
        { text: "Add a bucket policy that denies all access unless <code>aws:SourceVpce</code> equals the endpoint's ID.", correct: true,
          why: "This makes the endpoint the only path that works. Requests from anywhere else, including valid credentials used outside the VPC, are denied." },
        { text: "Add a NAT gateway in a public subnet and route the private subnets' S3 traffic through it.", correct: false,
          why: "A NAT gateway needs an internet gateway in the VPC, which is not allowed here." },
        { text: "Create a VPC peering connection between the VPC and the Amazon S3 service.", correct: false,
          why: "Peering connects two VPCs. S3 is not a VPC you can peer with; private access to it goes through endpoints." },
        { text: "Add a security group rule on the instances that allows outbound HTTPS to the S3 prefix list only.", correct: false,
          why: "Security groups filter traffic but do not create a path. Without an endpoint there is still no route to S3, and the bucket is still readable from elsewhere." }
      ],
      decider: "<b>No internet gateway</b> rules out NAT; <b>only through this network path</b> needs a resource-side lock, which is a bucket policy condition on the endpoint.",
      takeaway: "Private S3 access is a gateway endpoint plus a bucket policy that requires <code>aws:SourceVpce</code>: one creates the path, the other makes it the only path.",
      refs: [{ label: "PrivateLink Guide: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }]
    },

    {
      id: "m13-q05",
      task: "1.2",
      topic: "Secure architectures",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's ticketing site runs behind an Application Load Balancer. Logs show SQL injection attempts in query strings and bursts of thousands of requests per minute from single IP addresses.</p>" +
        "<p>Which solution blocks both with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Associate an AWS WAF web ACL with the load balancer that uses the AWS managed SQL injection rule group and a rate-based rule.", correct: true,
          why: "AWS WAF inspects HTTP requests at layer 7. Managed rule groups cover SQL injection without writing patterns, and a rate-based rule blocks IPs that exceed a request threshold." },
        { text: "Subscribe to AWS Shield Advanced and enable automatic application-layer mitigation.", correct: false,
          why: "Shield Advanced targets DDoS and costs a significant monthly fee. It does not inspect query strings for SQL injection; its layer-7 protection itself works through AWS WAF." },
        { text: "Add network ACL deny rules for the attacking IP addresses as they appear in the logs.", correct: false,
          why: "Network ACLs see IPs and ports only, not SQL in a query string, and maintaining a manual block list is heavy ongoing work." },
        { text: "Enable Amazon GuardDuty and use its findings to update the load balancer's security group.", correct: false,
          why: "GuardDuty detects threats but does not block requests, and security groups have no deny rules." }
      ],
      decider: "<b>SQL injection in query strings</b> and <b>requests per IP</b>: both are HTTP-layer patterns, which is AWS WAF's job.",
      takeaway: "Web exploits and per-IP rate limits on ALB, API Gateway or CloudFront: AWS WAF. DDoS at layers 3 and 4: Shield.",
      refs: [{ label: "AWS WAF Developer Guide", url: "https://docs.aws.amazon.com/waf/latest/developerguide/waf-chapter.html" }]
    },

    {
      id: "m13-q06",
      task: "1.2",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>A scoreboard feed runs on EC2 instances behind a Network Load Balancer that passes TCP traffic straight to the instance targets with client IP preservation turned on. The team must immediately block one malicious /24 CIDR range from reaching the instances while all other internet clients keep access.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Add an inbound deny rule for the CIDR range to the network ACL of the instances' subnets, numbered before the rule that allows the traffic.", correct: true,
          why: "Network ACLs support explicit deny rules and are evaluated in number order, so a lower-numbered deny blocks the range while the later allow still admits everyone else." },
        { text: "Add an inbound deny rule for the CIDR range to the security group of the instances.", correct: false,
          why: "Security groups only have allow rules. You cannot express \"everyone except this range\" with them." },
        { text: "Associate an AWS WAF web ACL with an IP set rule blocking the range to the Network Load Balancer.", correct: false,
          why: "AWS WAF attaches to HTTP-layer resources such as ALB, API Gateway and CloudFront. It cannot be associated with a Network Load Balancer." },
        { text: "Rely on AWS Shield Standard to drop the traffic from the range automatically.", correct: false,
          why: "Shield Standard mitigates common network-level DDoS patterns. It does not block an arbitrary range you name." }
      ],
      decider: "<b>Block one range, allow everyone else</b> needs a deny rule, and <b>Network Load Balancer</b> rules out AWS WAF.",
      takeaway: "Need an explicit deny on IPs: network ACL (or WAF if the front door is HTTP). Security groups cannot deny.",
      refs: [{ label: "VPC User Guide: Network ACLs", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html" }]
    },

    {
      id: "m13-q07",
      task: "1.3",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>Player medical records will be stored in S3. Compliance requires encryption at rest with a key whose policy the company controls, the ability to disable the key immediately, and an audit trail of every use of the key. The team does not want to manage key material or encryption in the application.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Use server-side encryption with an AWS KMS customer managed key (SSE-KMS).", correct: true,
          why: "A customer managed key has a key policy you write, can be disabled at once, and every encrypt and decrypt call is logged in CloudTrail. S3 does the encryption, so the application changes nothing." },
        { text: "Use server-side encryption with Amazon S3 managed keys (SSE-S3).", correct: false,
          why: "SSE-S3 keys are managed entirely by S3. You cannot write their policy, disable them or see per-use audit records." },
        { text: "Use server-side encryption with customer-provided keys (SSE-C).", correct: false,
          why: "With SSE-C the company must generate, store and send the key with every request, which is the key management the team wants to avoid." },
        { text: "Encrypt the records in the application with the AWS Encryption SDK before uploading them.", correct: false,
          why: "Client-side encryption puts encryption back into the application, which the team explicitly does not want." }
      ],
      decider: "<b>Key policy the company controls</b>, <b>disable immediately</b> and <b>audit every use</b> are the three properties of a KMS customer managed key.",
      takeaway: "Control plus audit of the key, with no app changes: SSE-KMS with a customer managed key.",
      refs: [{ label: "S3 User Guide: Using SSE-KMS", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/UsingKMSEncryption.html" }]
    },

    {
      id: "m13-q08",
      task: "1.3",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>An audit found that Courtside's Amazon RDS for PostgreSQL DB instance was created without encryption. The database must be encrypted at rest. A short maintenance window is acceptable.</p>" +
        "<p>Which combination of steps achieves this?</p>",
      select: 2,
      options: [
        { text: "Take a snapshot of the DB instance and copy the snapshot with encryption enabled, choosing a KMS key.", correct: true,
          why: "You cannot encrypt an existing unencrypted instance in place, but a snapshot copy can be encrypted. That gives an encrypted image of the data." },
        { text: "Restore a new DB instance from the encrypted snapshot and point the application at it.", correct: true,
          why: "An instance restored from an encrypted snapshot is encrypted. Switching the application endpoint completes the move; the maintenance window covers the cut-over." },
        { text: "Modify the existing DB instance and turn on storage encryption, applying the change immediately.", correct: false,
          why: "Encryption is chosen when an RDS instance is created. It is not a setting you can switch on for an existing unencrypted instance." },
        { text: "Create an encrypted read replica of the instance and promote it.", correct: false,
          why: "A read replica of an unencrypted instance must also be unencrypted, so this path does not work." },
        { text: "Enable SSL connections by setting <code>rds.force_ssl</code> in the parameter group.", correct: false,
          why: "That encrypts data in transit. The finding is about encryption at rest." }
      ],
      decider: "<b>Created without encryption</b>. RDS encryption cannot be added in place, so the answer must go through an encrypted snapshot copy.",
      takeaway: "Unencrypted RDS to encrypted: snapshot, copy with encryption, restore, cut over.",
      refs: [{ label: "RDS User Guide: Encrypting Amazon RDS resources", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Overview.Encryption.html" }]
    },

    {
      id: "m13-q09",
      task: "1.3",
      topic: "Secure architectures",
      qualifier: "least operational overhead",
      stem: "<p>Lambda functions connect to an Amazon Aurora MySQL cluster with a database password. A new policy requires the password to be rotated every 30 days without code changes or downtime.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Store the credentials in AWS Secrets Manager, turn on automatic rotation every 30 days, and have the functions read the secret at runtime.", correct: true,
          why: "Secrets Manager has managed rotation for Aurora: it changes the password in the database and in the secret together. The functions always read the current value." },
        { text: "Store the password as a SecureString in Systems Manager Parameter Store and update it with a scheduled script.", correct: false,
          why: "Parameter Store has no built-in rotation, so the team would write and maintain the script that changes the database password and the parameter in step." },
        { text: "Store the password in the functions' encrypted environment variables and redeploy every 30 days.", correct: false,
          why: "Every rotation becomes a manual change and deployment, which is the overhead the policy is trying to avoid." },
        { text: "Encrypt the password with an AWS KMS key and enable automatic key rotation.", correct: false,
          why: "KMS rotation changes the encryption key, not the password it protects. The database password would stay the same." }
      ],
      decider: "<b>Rotated every 30 days without code changes</b>. Built-in database credential rotation is what separates Secrets Manager from Parameter Store.",
      takeaway: "Database credentials that must rotate: Secrets Manager. Config values that just need storing: Parameter Store.",
      refs: [{ label: "Secrets Manager User Guide: Rotate secrets", url: "https://docs.aws.amazon.com/secretsmanager/latest/userguide/rotating-secrets.html" }]
    },

    {
      id: "m13-q10",
      task: "1.1",
      topic: "Secure architectures",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's 200 staff sign in to a corporate identity provider that supports SAML 2.0 and SCIM. They need console and CLI access to 15 AWS accounts in AWS Organizations, with different permissions per team and per account. Leavers must lose access as soon as they are disabled in the identity provider.</p>" +
        "<p>Which combination of actions meets these requirements with the least operational overhead?</p>",
      select: 2,
      options: [
        { text: "Enable IAM Identity Center and connect the corporate identity provider as its identity source, with SCIM provisioning.", correct: true,
          why: "Identity Center federates sign-in once for every account in the organization, and SCIM keeps users and groups in sync, so disabling someone upstream removes their access." },
        { text: "Create permission sets and assign them to identity provider groups for each account in IAM Identity Center.", correct: true,
          why: "Permission sets are defined once and Identity Center creates the matching roles in each assigned account. Team-by-account access becomes a set of assignments." },
        { text: "Create IAM users for every employee in each account and add them to IAM groups per team.", correct: false,
          why: "That is 15 copies of every user, each with its own password and keys, and leavers have to be removed by hand everywhere." },
        { text: "Configure a separate SAML identity provider and federation roles in IAM in each of the 15 accounts.", correct: false,
          why: "This works but repeats the setup in every account and every new one. Identity Center does it centrally." },
        { text: "Create an Amazon Cognito user pool federated with the identity provider and grant access through an identity pool.", correct: false,
          why: "Cognito is for customer identities in your own applications. It is not how a workforce signs in to the AWS console across accounts." }
      ],
      decider: "<b>Staff</b>, <b>15 accounts</b> and <b>corporate identity provider</b>: workforce access to many accounts is IAM Identity Center's purpose.",
      takeaway: "Workforce into many accounts: IAM Identity Center with permission sets. App end users: Cognito.",
      refs: [{ label: "IAM Identity Center User Guide", url: "https://docs.aws.amazon.com/singlesignon/latest/userguide/what-is.html" }]
    },

    {
      id: "m13-q11",
      task: "1.2",
      topic: "Secure architectures",
      qualifier: "least operational overhead",
      stem: "<p>The security team wants to be alerted when an EC2 instance in any Courtside account starts talking to known cryptocurrency-mining hosts or when IAM credentials are used from an unusual location. They do not want to deploy agents or build log pipelines.</p>" +
        "<p>Which service meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Amazon GuardDuty", correct: true,
          why: "GuardDuty analyses VPC Flow Logs, DNS logs and CloudTrail events that it reads itself, and raises findings such as crypto-mining traffic and anomalous credential use. Turning it on is the whole setup." },
        { text: "Amazon Inspector", correct: false,
          why: "Inspector scans for software vulnerabilities and unintended network exposure. It does not watch for active threats such as crypto-mining traffic." },
        { text: "Amazon Macie", correct: false,
          why: "Macie discovers sensitive data such as personal information in S3 buckets. It does not analyse instance traffic or credential use." },
        { text: "AWS Config", correct: false,
          why: "Config records resource configuration and checks it against rules. It does not detect malicious behaviour." }
      ],
      decider: "<b>Talking to mining hosts</b> and <b>credentials used from an unusual location</b> are threat detections, which is GuardDuty.",
      takeaway: "Threats: GuardDuty. Vulnerabilities: Inspector. Sensitive data in S3: Macie. Configuration drift: Config.",
      refs: [{ label: "GuardDuty User Guide", url: "https://docs.aws.amazon.com/guardduty/latest/ug/what-is-guardduty.html" }]
    },

    {
      id: "m13-q12",
      task: "1.3",
      topic: "Secure architectures",
      qualifier: "",
      stem: "<p>A new account will hold scouting reports in several S3 buckets. The security team requires that no bucket in the account can ever be made public, even by mistake, and that every request to the buckets uses an encrypted connection.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Turn on S3 Block Public Access at the account level.", correct: true,
          why: "Account-level Block Public Access overrides any bucket policy or ACL that would grant public access, for every current and future bucket in the account. Strictly, an admin could switch it off again; in an organization an SCP denying <code>s3:PutAccountPublicAccessBlock</code> (or, since 2025, an organization-level Block Public Access policy) locks it. Among these options, it is the one that prevents public access." },
        { text: "Add a bucket policy that denies any request where <code>aws:SecureTransport</code> is <code>false</code>.", correct: true,
          why: "This rejects plain HTTP requests, so only TLS connections succeed." },
        { text: "Turn on default encryption with SSE-KMS for each bucket.", correct: false,
          why: "Default encryption protects data at rest. It does not stop public access or force TLS in transit." },
        { text: "Set every object's ACL to private when it is uploaded.", correct: false,
          why: "Object ACLs can later be changed, and a bucket policy could still make objects public. It is not a guarantee." },
        { text: "Enable Amazon Macie to scan the buckets for public exposure.", correct: false,
          why: "Macie reports on exposure after the fact. The requirement is to prevent it." }
      ],
      decider: "<b>Can ever be made public</b> needs the account-wide override, and <b>encrypted connection</b> is transit, not rest.",
      takeaway: "Prevent public S3: account-level Block Public Access. Force TLS: deny when <code>aws:SecureTransport</code> is false.",
      refs: [{ label: "S3 User Guide: Blocking public access", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html" }]
    },

    /* ---------- Domain 2: Design resilient architectures (10) ---------- */

    {
      id: "m13-q13",
      task: "2.1",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>When ticket sales open, Courtside's web tier receives ten times its normal number of orders. The order-processing instances behind it fall over, and orders are lost. Orders may be processed a few minutes late, but none may be lost.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Have the web tier write orders to an Amazon SQS queue, and run the processors in an Auto Scaling group that scales on queue depth.", correct: true,
          why: "The queue absorbs the spike and keeps each order until a processor deletes it, so nothing is lost when processors are busy or failing. Scaling on queue depth adds capacity as the backlog grows." },
        { text: "Have the web tier publish orders to an Amazon SNS topic that the processors subscribe to over HTTPS.", correct: false,
          why: "SNS pushes each message to subscribers; if the processors are overwhelmed, deliveries fail after retries. It does not hold a backlog for consumers to pull at their own pace." },
        { text: "Move the processors to larger instance types so they can handle peak load.", correct: false,
          why: "Bigger instances raise the ceiling but the web and processing tiers stay tightly coupled; a larger spike still loses orders, and you pay for peak all the time." },
        { text: "Put the processors behind an Application Load Balancer with sticky sessions.", correct: false,
          why: "A load balancer spreads requests but does not store them. When every target is overloaded, requests still fail." }
      ],
      decider: "<b>A few minutes late</b> is acceptable and <b>none may be lost</b>: that is the signature of a buffer between tiers.",
      takeaway: "Spiky producer, slower consumer, nothing lost: put an SQS queue between them and scale consumers on its depth.",
      refs: [{ label: "SQS Developer Guide", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html" }]
    },

    {
      id: "m13-q14",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Courtside's Amazon RDS for MySQL database runs as a single DB instance. The business needs the database to keep working if an Availability Zone fails, with automatic failover and no committed transactions lost.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the DB instance to a Multi-AZ deployment.", correct: true,
          why: "Multi-AZ keeps a synchronously replicated standby in another AZ. If the primary's AZ fails, RDS fails over automatically and the endpoint name stays the same; synchronous replication means committed data is on the standby." },
        { text: "Create a read replica in another Availability Zone.", correct: false,
          why: "Read replicas use asynchronous replication, so recent writes can be lost, and promotion is a manual step rather than automatic failover." },
        { text: "Enable automated backups and copy the snapshots to another Region.", correct: false,
          why: "Restoring from backups takes time and loses changes since the last backup or log upload. It is recovery, not failover." },
        { text: "Move the DB instance to a larger instance class with Provisioned IOPS storage.", correct: false,
          why: "A larger instance is still one instance in one AZ. Size does not survive an AZ failure." }
      ],
      decider: "<b>Automatic failover</b> and <b>no committed transactions lost</b>: synchronous standby, which is Multi-AZ, not a replica.",
      takeaway: "Multi-AZ is for availability (synchronous, automatic failover). Read replicas are for read scaling (asynchronous).",
      refs: [{ label: "RDS User Guide: Multi-AZ deployments", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html" }]
    },

    {
      id: "m13-q15",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Courtside's stateless web application runs on one large EC2 instance with an Elastic IP address. The team wants the application to survive the loss of an instance or a whole Availability Zone without manual action.</p>" +
        "<p>Which combination of changes meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Run the instances in an Auto Scaling group that spans subnets in at least two Availability Zones.", correct: true,
          why: "The group keeps the desired number of healthy instances and launches replacements in the remaining AZs if one fails." },
        { text: "Put an Application Load Balancer, enabled in the same Availability Zones, in front of the group and use its health checks.", correct: true,
          why: "The load balancer sends traffic only to healthy targets in healthy AZs, and with ELB health checks on the group, failed instances are replaced." },
        { text: "Write a script that moves the Elastic IP address to a standby instance when a health check fails.", correct: false,
          why: "This is custom failover the team must build and maintain, and a single standby in the same AZ does not help when that AZ fails." },
        { text: "Launch the instances in a cluster placement group for faster networking.", correct: false,
          why: "A cluster placement group packs instances close together in one AZ, which reduces resilience rather than improving it." },
        { text: "Take hourly EBS snapshots of the instance so it can be rebuilt quickly.", correct: false,
          why: "Snapshots help recovery but somebody still has to rebuild and repoint traffic. That is manual action the requirement rules out." }
      ],
      decider: "<b>Instance or a whole Availability Zone</b> and <b>without manual action</b>: multi-AZ Auto Scaling behind a load balancer.",
      takeaway: "The default resilient web tier: ALB plus an Auto Scaling group across at least two AZs, with ELB health checks.",
      refs: [{ label: "EC2 Auto Scaling User Guide", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/what-is-amazon-ec2-auto-scaling.html" }]
    },

    {
      id: "m13-q16",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's internal stats archive runs in one Region. The business accepts losing up to 24 hours of data and up to a day to restore service if the Region becomes unavailable.</p>" +
        "<p>Which disaster recovery strategy is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Backup and restore: copy daily backups to a second Region with AWS Backup and rebuild from them with infrastructure as code when needed.", correct: true,
          why: "With an RPO and RTO of a day, nothing needs to run in the second Region. You pay only for stored backups until a disaster happens." },
        { text: "Pilot light: keep a replicated database running in the second Region and start application servers during a disaster.", correct: false,
          why: "Pilot light gives an RTO of tens of minutes, but keeps a database running all the time. The generous objectives do not justify that cost." },
        { text: "Warm standby: run a scaled-down full copy of the stack in the second Region.", correct: false,
          why: "Warm standby buys an RTO of minutes with always-on compute. Far more than a one-day RTO requires." },
        { text: "Multi-site active-active: serve traffic from both Regions at all times.", correct: false,
          why: "Near-zero RTO and RPO at double the running cost. Wasted on a workload that tolerates a day." }
      ],
      decider: "<b>24 hours of data</b> and <b>a day to restore</b>. Loose objectives point to the cheapest strategy that meets them.",
      takeaway: "Order of cost and speed: backup and restore, pilot light, warm standby, multi-site. Pick the cheapest one whose RTO and RPO fit.",
      refs: [{ label: "Whitepaper: Disaster recovery options in the cloud", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html" }]
    },

    {
      id: "m13-q17",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Courtside's ticketing platform uses Amazon Aurora PostgreSQL in us-west-2. A new requirement says that if the whole Region fails, the database must be writable in us-east-1 within minutes with at most a few seconds of data loss. Fans in the eastern United States should also get low-latency reads from us-east-1 now.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the cluster into an Aurora global database with a secondary cluster in us-east-1.", correct: true,
          why: "Aurora global database replicates at the storage layer with typical lag under a second, the secondary cluster serves local reads, and it can be promoted to take writes in minutes." },
        { text: "Copy automated snapshots to us-east-1 every hour and restore them during a disaster.", correct: false,
          why: "Up to an hour of data loss and a slow restore. It misses the seconds RPO and gives no reads in us-east-1 today." },
        { text: "Enable Multi-AZ on the Aurora cluster by adding replicas in other Availability Zones of us-west-2.", correct: false,
          why: "That protects against an AZ failure only. When the Region fails, every replica fails with it." },
        { text: "Use AWS Database Migration Service to replicate changes continuously to a separate Aurora cluster in us-east-1.", correct: false,
          why: "This can work but adds a replication pipeline to run and monitor, with higher lag. Aurora global database gives the same result as a managed feature." }
      ],
      decider: "<b>Whole Region fails</b>, <b>seconds of data loss</b> and <b>reads in the second Region</b>: Aurora global database.",
      takeaway: "Cross-Region Aurora with low RPO and local reads: global database. Multi-AZ never covers a Region failure.",
      refs: [{ label: "Aurora User Guide: Aurora global databases", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database.html" }]
    },

    {
      id: "m13-q18",
      task: "2.1",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>A Lambda function processes messages from an SQS standard queue. Each invocation can take up to 4 minutes. The team sees two problems: some messages are processed twice even though the function succeeds, and a few malformed messages are retried forever and block attention from real errors.</p>" +
        "<p>Which combination of changes fixes both problems?</p>",
      select: 2,
      options: [
        { text: "Set the queue's visibility timeout well above the function's timeout.", correct: true,
          why: "If the visibility timeout is shorter than processing time, the message reappears while the first invocation is still working and is picked up again. A longer timeout keeps it hidden until the function finishes and deletes it." },
        { text: "Configure a dead-letter queue with a <code>maxReceiveCount</code> on the source queue.", correct: true,
          why: "After the set number of failed receives, the malformed message moves to the dead-letter queue, where it stops retrying and can be inspected." },
        { text: "Convert the queue to a FIFO queue to get exactly-once processing.", correct: false,
          why: "AWS calls FIFO \"exactly-once processing\", but that means no duplicates are introduced into the queue (sends are deduplicated). A message whose visibility timeout expires mid-processing is still delivered again, so the timeout fix is needed anyway. It also does nothing for poison messages." },
        { text: "Increase the queue's message retention period to 14 days.", correct: false,
          why: "Longer retention makes poison messages live even longer. It addresses neither problem." },
        { text: "Replace the queue with an Amazon SNS topic that invokes the function directly.", correct: false,
          why: "That removes the buffer and the retry control the queue gives, and does not create a place for bad messages to land." }
      ],
      decider: "<b>Processed twice even though the function succeeds</b> points to visibility timeout; <b>retried forever</b> points to a missing dead-letter queue.",
      takeaway: "SQS consumer hygiene: visibility timeout longer than processing time, and a DLQ for messages that keep failing.",
      refs: [{ label: "SQS Developer Guide: Dead-letter queues", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html" }]
    },

    {
      id: "m13-q19",
      task: "2.1",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Courtside's public site runs in us-west-2. A static maintenance version is hosted in an S3 bucket configured for website hosting in us-east-1. If the primary site becomes unhealthy, visitors must be sent to the static version automatically, and back again when it recovers.</p>" +
        "<p>Which Amazon Route 53 configuration meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Failover routing with a health check on the primary record, and the S3 website as the secondary record.", correct: true,
          why: "Failover routing answers with the primary while its health check passes and switches to the secondary when it fails, then back again when the primary recovers." },
        { text: "Weighted routing with 100 percent weight on the primary and 0 percent on the S3 website.", correct: false,
          why: "Weighted routing splits traffic by proportion; it is meant for gradual shifts and testing, not active-passive failover to a standby." },
        { text: "Latency routing between the two Regions.", correct: false,
          why: "Latency routing would send some visitors to the maintenance page all the time, whenever us-east-1 is closer to them." },
        { text: "Geolocation routing with the S3 website as the default location.", correct: false,
          why: "Geolocation chooses by where the visitor is, not by whether the primary is healthy." }
      ],
      decider: "<b>Becomes unhealthy</b>, then <b>back again</b>: active-passive, which is failover routing with a health check.",
      takeaway: "Active-passive DNS: failover routing. Proportions: weighted. Closest Region: latency. Where the user is: geolocation.",
      refs: [{ label: "Route 53 Developer Guide: DNS failover", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/dns-failover.html" }]
    },

    {
      id: "m13-q20",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Courtside's fan portal runs in an Auto Scaling group behind an Application Load Balancer and stores shopping carts in each instance's memory. When the group scales in or replaces an instance, the fans on it lose their carts. Carts must survive scale-in and instance replacement.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Store session data in Amazon ElastiCache or Amazon DynamoDB so any instance can serve any fan.", correct: true,
          why: "Moving state out of the instances makes them stateless. An instance can disappear and the next request, on any instance, still finds the cart." },
        { text: "Turn on sticky sessions on the load balancer's target group.", correct: false,
          why: "Stickiness keeps a fan on the same instance, but when that instance is terminated the cart in its memory is gone anyway." },
        { text: "Turn on scale-in protection for all instances in the group.", correct: false,
          why: "This stops scale-in but not replacements after health-check failures, and it prevents the group from saving money when demand drops." },
        { text: "Store session data on an EBS volume attached to each instance.", correct: false,
          why: "The data is still tied to one instance. When the instance is replaced, the new one does not have it." }
      ],
      decider: "<b>Lose their carts</b> when instances go away. The state lives in the wrong place; it must move off the instances.",
      takeaway: "Elastic fleets need stateless instances. Put sessions in ElastiCache or DynamoDB; sticky sessions are not resilience.",
      refs: [{ label: "Amazon ElastiCache documentation", url: "https://docs.aws.amazon.com/elasticache/" }]
    },

    {
      id: "m13-q21",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "",
      stem: "<p>Game footage is stored in an S3 bucket in us-west-2. The league requires that an accidental overwrite or delete can be undone, and that a copy of every object exists in another Region in case of a regional event.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Enable S3 Versioning on the bucket.", correct: true,
          why: "With versioning, an overwrite creates a new version and a delete adds a delete marker, so earlier versions can be restored. Replication also requires it." },
        { text: "Configure S3 Cross-Region Replication to a bucket in another Region.", correct: true,
          why: "Replication copies new objects to the destination bucket automatically, giving a second copy outside the source Region. Objects that existed before the rule need a one-time S3 Batch Replication job." },
        { text: "Move the objects to S3 One Zone-Infrequent Access.", correct: false,
          why: "One Zone-IA stores data in a single AZ, which lowers resilience. It does nothing for overwrites or another Region." },
        { text: "Enable S3 Transfer Acceleration on the bucket.", correct: false,
          why: "Transfer Acceleration speeds up long-distance uploads. It does not keep versions or copies." },
        { text: "Use S3 Intelligent-Tiering for all objects.", correct: false,
          why: "Intelligent-Tiering moves objects between access tiers to save cost. It is not protection against deletes or regional events." }
      ],
      decider: "<b>Undone</b> is versioning; <b>another Region</b> is Cross-Region Replication.",
      takeaway: "Protect S3 data from people: versioning (plus Object Lock if needed). From Regions: Cross-Region Replication.",
      refs: [{ label: "S3 User Guide: Replicating objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication.html" },
             { label: "S3 User Guide: Versioning", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html" }]
    },

    {
      id: "m13-q22",
      task: "2.2",
      topic: "Resilient architectures",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's fantasy-league app stores player picks in Amazon DynamoDB. It is expanding to Europe, and users in both the United States and Europe must be able to write picks with low latency to a nearby Region. The app must keep running if one Region fails.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Convert the table to a DynamoDB global table with replicas in a US and a European Region.", correct: true,
          why: "Global tables replicate writes between Regions automatically, and every replica accepts reads and writes. Each user writes locally, and either Region can carry on alone." },
        { text: "Use DynamoDB Streams and a Lambda function to copy changes to a table in the European Region.", correct: false,
          why: "This rebuilds what global tables already do, and the team would own conflict handling and failures in the copy function." },
        { text: "Schedule on-demand backups and restore them into the European Region every hour.", correct: false,
          why: "The European copy would be read-only in practice and up to an hour stale. Users there could not write locally." },
        { text: "Add DynamoDB Accelerator (DAX) clusters in both Regions.", correct: false,
          why: "DAX caches reads in front of one table. It does not replicate data between Regions or accept writes somewhere else." }
      ],
      decider: "<b>Write in both Regions</b> with low latency and survive a Region: multi-Region active-active, which is global tables.",
      takeaway: "DynamoDB across Regions with local writes: global tables.",
      refs: [{ label: "DynamoDB Developer Guide: Global tables", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GlobalTables.html" }]
    },

    /* ---------- Domain 3: Design high-performing architectures (10) ---------- */

    {
      id: "m13-q23",
      task: "3.1",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>A video-tagging application runs on Linux EC2 instances in an Auto Scaling group across three Availability Zones. All instances must read and write the same set of files concurrently through a standard file system interface, and storage must grow automatically.</p>" +
        "<p>Which storage solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Amazon Elastic File System (Amazon EFS)", correct: true,
          why: "EFS is a managed NFS file system that many Linux instances in different AZs mount at once, and it grows and shrinks with the data stored." },
        { text: "An EBS Provisioned IOPS volume with Multi-Attach enabled", correct: false,
          why: "Multi-Attach works only within one AZ, needs a cluster-aware file system, and the volume size is fixed." },
        { text: "Amazon S3 accessed through the SDK", correct: false,
          why: "S3 is object storage with an API, not a file system interface the instances can mount and lock files on." },
        { text: "Instance store volumes on each instance", correct: false,
          why: "Instance store is local to one instance and lost when it stops. Nothing is shared." }
      ],
      decider: "<b>Same files</b>, <b>across three Availability Zones</b>, <b>file system interface</b>: shared POSIX storage, which is EFS.",
      takeaway: "Shared Linux file system across AZs: EFS. Windows or SMB: FSx for Windows File Server.",
      refs: [{ label: "EFS User Guide: What is Amazon EFS?", url: "https://docs.aws.amazon.com/efs/latest/ug/whatisefs.html" }]
    },

    {
      id: "m13-q24",
      task: "3.1",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>A video transcoding job on EC2 writes large temporary files that it reads back several times before uploading the result to S3. It needs the highest possible random I/O for those files. If the instance fails, the job simply restarts from the source file in S3.</p>" +
        "<p>Which storage option meets these requirements?</p>",
      select: 1,
      options: [
        { text: "NVMe instance store volumes on an instance type that includes them", correct: true,
          why: "Instance store is physically attached to the host, so it gives very high I/O with no network hop. Its data is lost when the instance stops, which is fine here because the job restarts from S3." },
        { text: "An EBS io2 volume with the highest provisioned IOPS", correct: false,
          why: "io2 is durable and fast, but you pay for durability the scratch files do not need, and it still travels over the network." },
        { text: "An Amazon EFS file system in Max I/O mode", correct: false,
          why: "EFS is network storage shared between instances; its per-operation latency is higher than local disk, and nothing needs sharing." },
        { text: "An EBS st1 throughput-optimized volume", correct: false,
          why: "st1 is a hard-disk volume suited to large sequential reads. It is poor at random I/O." }
      ],
      decider: "<b>Highest possible random I/O</b> and <b>simply restarts</b> if lost. Data you can lose plus raw speed: instance store.",
      takeaway: "Temporary data, maximum I/O, loss acceptable: instance store. Data that must survive: EBS.",
      refs: [{ label: "EC2 User Guide: Instance store", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/InstanceStorage.html" }]
    },

    {
      id: "m13-q25",
      task: "3.3",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>Courtside's Amazon RDS for PostgreSQL Multi-AZ DB instance runs at high CPU. Investigation shows 85 percent of queries are reads, and many of them fetch the same team and schedule pages repeatedly. Some reports may show data a few seconds old.</p>" +
        "<p>Which combination of actions reduces the load on the primary database?</p>",
      select: 2,
      options: [
        { text: "Add RDS read replicas and send reporting queries to the replica endpoints.", correct: true,
          why: "Replicas serve read-only queries from their own copy of the data, taking that work off the primary. Seconds of replication lag are acceptable here." },
        { text: "Cache the frequently read pages in Amazon ElastiCache.", correct: true,
          why: "Repeated reads of the same data are served from memory, so they never reach the database." },
        { text: "Send read queries to the Multi-AZ standby instance.", correct: false,
          why: "In a Multi-AZ DB instance deployment, the standby cannot serve traffic; it exists only for failover." },
        { text: "Add DynamoDB Accelerator (DAX) in front of the database.", correct: false,
          why: "DAX is a cache for DynamoDB only. It cannot sit in front of PostgreSQL." },
        { text: "Increase the allocated storage of the DB instance.", correct: false,
          why: "The bottleneck is CPU from reads, not storage space." }
      ],
      decider: "<b>85 percent reads</b>, <b>same pages repeatedly</b> and <b>a few seconds old is fine</b>: read replicas and a cache.",
      takeaway: "Read-heavy relational database: read replicas for queries, ElastiCache for hot repeated reads. Multi-AZ standby does not take reads.",
      refs: [{ label: "RDS User Guide: Read replicas", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html" }]
    },

    {
      id: "m13-q26",
      task: "3.3",
      topic: "High-performing architectures",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's live game tracker reads player statistics from an Amazon DynamoDB table. During games, read latency must drop from single-digit milliseconds to microseconds. The developers want no changes to their caching logic, and the app already uses the DynamoDB API.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Add a DynamoDB Accelerator (DAX) cluster and point the application's DynamoDB client at it.", correct: true,
          why: "DAX is an in-memory cache that speaks the DynamoDB API, so the app swaps its client and gets microsecond reads with no cache code to write." },
        { text: "Add an Amazon ElastiCache for Redis OSS cluster and write cache-aside logic in the application.", correct: false,
          why: "ElastiCache can be fast, but the team would have to write and maintain caching logic, which they said they do not want." },
        { text: "Switch the table to on-demand capacity mode.", correct: false,
          why: "On-demand changes how capacity is billed and scaled, not the latency of individual reads." },
        { text: "Create DynamoDB read replicas in the same Region.", correct: false,
          why: "DynamoDB has no read replicas within a Region; and replicas would not bring latency to microseconds anyway." }
      ],
      decider: "<b>Microseconds</b> on <b>DynamoDB</b> with <b>no caching logic</b>: DAX.",
      takeaway: "DynamoDB plus microsecond reads plus no code change: DAX.",
      refs: [{ label: "DynamoDB Developer Guide: DAX", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DAX.html" }]
    },

    {
      id: "m13-q27",
      task: "3.4",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>Courtside's highlights website is served from an Application Load Balancer and an S3 bucket in us-west-2. Fans in Europe and Asia complain about slow page loads for images and videos. The pages themselves are HTTP.</p>" +
        "<p>Which combination of actions improves performance for these fans?</p>",
      select: 2,
      options: [
        { text: "Set long <code>Cache-Control</code> max-age values on the images and videos, which rarely change once published.", correct: true,
          why: "Once content sits behind a CDN, long cache lifetimes keep it at the edge so fewer requests travel back to us-west-2. Highlights do not change after publication, so long TTLs are safe." },
        { text: "Put an Amazon CloudFront distribution in front of the S3 bucket and the load balancer.", correct: true,
          why: "CloudFront caches images and videos at edge locations near the fans and carries the remaining requests to the origin over the AWS network." },
        { text: "Put AWS Global Accelerator in front of the load balancer.", correct: false,
          why: "Global Accelerator improves the network path but does not cache content, so every image is still fetched from us-west-2." },
        { text: "Enable S3 Transfer Acceleration on the bucket.", correct: false,
          why: "Transfer Acceleration speeds up transfers to and from the bucket over the edge network, mainly for uploads; it does not cache content for repeated downloads by many viewers." },
        { text: "Move the load balancer and instances to larger instance types.", correct: false,
          why: "The delay is distance, not server capacity. Bigger servers in Oregon are just as far from Asia." }
      ],
      decider: "<b>Images and videos</b> over <b>HTTP</b> for distant viewers: cacheable content, which is CloudFront, and long cache lifetimes make the cache pay off.",
      takeaway: "Cacheable HTTP content for global users: CloudFront. Non-HTTP or static IPs: Global Accelerator.",
      refs: [{ label: "CloudFront Developer Guide", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Introduction.html" }]
    },

    {
      id: "m13-q28",
      task: "3.4",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>Courtside is launching a real-time multiplayer trivia game that runs on UDP behind Network Load Balancers in two Regions. Players around the world need lower latency, and partners must allow-list two fixed IP addresses that never change, even during a Regional failover.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "AWS Global Accelerator with both Network Load Balancers as endpoints", correct: true,
          why: "Global Accelerator gives two static anycast IP addresses, carries UDP over the AWS backbone from the nearest edge, and shifts traffic to the healthy Region without changing the IPs." },
        { text: "An Amazon CloudFront distribution with both load balancers as origins", correct: false,
          why: "CloudFront handles HTTP and HTTPS, not raw UDP game traffic, and does not provide fixed IPs to allow-list." },
        { text: "Route 53 latency routing between the two load balancers", correct: false,
          why: "DNS answers change during failover, so the IP addresses partners see are not fixed, and client DNS caching slows the switch." },
        { text: "Elastic IP addresses attached to the Network Load Balancers", correct: false,
          why: "Each Elastic IP belongs to one Region. A Regional failover would mean switching to different addresses." }
      ],
      decider: "<b>UDP</b> plus <b>two fixed IP addresses</b> through a <b>Regional failover</b>: Global Accelerator.",
      takeaway: "Static anycast IPs, non-HTTP traffic, fast multi-Region failover: Global Accelerator.",
      refs: [{ label: "Global Accelerator Developer Guide", url: "https://docs.aws.amazon.com/global-accelerator/latest/dg/what-is-global-accelerator.html" }]
    },

    {
      id: "m13-q29",
      task: "3.5",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>Courtside's arenas send sensor events at thousands of records per second. Three separate applications must each read the full stream independently, events for the same seat must be processed in order, and a buggy application must be able to reprocess the last 24 hours.</p>" +
        "<p>Which service should receive the events?</p>",
      select: 1,
      options: [
        { text: "Amazon Kinesis Data Streams", correct: true,
          why: "Kinesis Data Streams keeps records for a retention period, lets several consumers read the same stream independently, orders records within a shard by partition key, and lets a consumer rewind to reprocess." },
        { text: "Amazon SQS standard queue", correct: false,
          why: "A message is removed once a consumer deletes it, so three applications cannot each read every message, ordering is best-effort, and there is no replay." },
        { text: "Amazon Data Firehose", correct: false,
          why: "Firehose delivers data to destinations such as S3. It does not let several custom applications read and replay the stream." },
        { text: "Amazon SNS standard topic", correct: false,
          why: "SNS fans out pushes but keeps nothing for replay and does not guarantee ordering on a standard topic." }
      ],
      decider: "<b>Replay the last 24 hours</b> plus <b>multiple independent readers</b> and <b>ordered per key</b>: a stream, not a queue.",
      takeaway: "Many consumers, ordering per key, replay: Kinesis Data Streams. One consumer per message, no replay: SQS.",
      refs: [{ label: "Kinesis Data Streams Developer Guide", url: "https://docs.aws.amazon.com/streams/latest/dev/introduction.html" }]
    },

    {
      id: "m13-q30",
      task: "3.5",
      topic: "High-performing architectures",
      qualifier: "least operational overhead",
      stem: "<p>Click events from Courtside's mobile app arrive as JSON. Analysts query them with Amazon Athena and want them in S3 as Apache Parquet files, partitioned by date, within a few minutes of arrival.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Send the events to Amazon Data Firehose with record format conversion to Parquet and an S3 destination.", correct: true,
          why: "Firehose buffers, converts JSON to Parquet using a Glue table schema, and writes to S3 with date-based prefixes. There is nothing to run or scale." },
        { text: "Send the events to Kinesis Data Streams and run a consumer on EC2 that converts and writes Parquet files.", correct: false,
          why: "This works but means building, scaling and patching the consumer fleet yourself." },
        { text: "Write raw JSON to S3 and run an AWS Glue ETL job every hour to convert it.", correct: false,
          why: "An hourly job misses the few-minutes target, and adds a job to schedule and monitor." },
        { text: "Invoke a Lambda function per event that appends the event to a Parquet file in S3.", correct: false,
          why: "S3 objects cannot be appended to, and writing one file per event makes millions of tiny files that Athena reads slowly." }
      ],
      decider: "<b>Into S3 as Parquet</b> within <b>minutes</b> and <b>least operational overhead</b>: managed delivery with built-in conversion.",
      takeaway: "Load a stream into S3, Redshift or OpenSearch with no code: Amazon Data Firehose.",
      refs: [{ label: "Firehose Developer Guide: Record format conversion", url: "https://docs.aws.amazon.com/firehose/latest/dev/record-format-conversion.html" }]
    },

    {
      id: "m13-q31",
      task: "3.4",
      topic: "High-performing architectures",
      qualifier: "",
      stem: "<p>Scouts across the world upload 5 GB match recordings to an S3 bucket in us-west-2. Uploads from Asia and South America are slow and often fail partway, forcing a full restart.</p>" +
        "<p>Which combination of actions improves upload speed and reliability?</p>",
      select: 2,
      options: [
        { text: "Enable S3 Transfer Acceleration on the bucket and upload through its endpoint.", correct: true,
          why: "Uploads enter the nearest edge location and travel to the bucket over the AWS network, which is faster over long distances." },
        { text: "Use multipart upload so parts are sent in parallel and failed parts are retried alone.", correct: true,
          why: "Parallel parts raise throughput, and a failure only resends one part instead of the whole 5 GB file." },
        { text: "Generate CloudFront signed URLs for the uploads.", correct: false,
          why: "Signed URLs control who may access content. They do not make uploads faster or resumable." },
        { text: "Move the bucket to S3 One Zone-Infrequent Access.", correct: false,
          why: "The storage class changes cost and durability, not upload speed." },
        { text: "Set up AWS Direct Connect from each scout's location.", correct: false,
          why: "Direct Connect is a dedicated link from a fixed site such as a data centre. It is not practical for travelling scouts worldwide." }
      ],
      decider: "<b>Across the world</b> is distance (Transfer Acceleration); <b>fail partway</b> on <b>5 GB</b> files is multipart upload.",
      takeaway: "Large uploads from far away: multipart upload plus S3 Transfer Acceleration.",
      refs: [{ label: "S3 User Guide: Transfer Acceleration", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/transfer-acceleration.html" },
             { label: "S3 User Guide: Multipart upload", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/mpuoverview.html" }]
    },

    {
      id: "m13-q32",
      task: "3.2",
      topic: "High-performing architectures",
      qualifier: "least operational overhead",
      stem: "<p>Every time a game ends, a containerized job generates a statistics package from the game's data. Each job takes 30 to 50 minutes and needs 8 GB of memory. Games end at unpredictable times, and the team does not want to manage servers.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Run each job as an Amazon ECS task on AWS Fargate, started by an EventBridge rule when a game ends.", correct: true,
          why: "Fargate runs the container with the memory it needs, for as long as it takes, with no instances to manage, and you pay only while the task runs." },
        { text: "Run each job as an AWS Lambda function using a container image.", correct: false,
          why: "Lambda supports container images and 8 GB of memory, but a function cannot run longer than 15 minutes, and these jobs take up to 50." },
        { text: "Run the job on an EC2 Auto Scaling group that scales on a schedule.", correct: false,
          why: "The team would patch and manage instances, and a schedule does not match games that end at unpredictable times." },
        { text: "Run the job on a single always-on EC2 instance that polls for finished games.", correct: false,
          why: "That instance must be managed, sits idle between games and becomes a bottleneck if several games end together." }
      ],
      decider: "<b>30 to 50 minutes</b> rules out Lambda's 15-minute limit, and <b>no servers to manage</b> rules out EC2.",
      takeaway: "Event-driven and under 15 minutes: Lambda. Longer containers without servers: Fargate.",
      refs: [{ label: "ECS Developer Guide: AWS Fargate", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/AWS_Fargate.html" }]
    },

    /* ---------- Domain 4: Design cost-optimized architectures (8) ---------- */

    {
      id: "m13-q33",
      task: "4.1",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's arena access logs are read often in the first 30 days for security investigations and almost never after that. They must be kept for 7 years for compliance. When an old log is requested, waiting up to 48 hours is acceptable.</p>" +
        "<p>Which storage plan is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Store logs in S3 Standard and use a lifecycle rule to move them to S3 Glacier Deep Archive after 30 days.", correct: true,
          why: "Standard serves the busy first month. Deep Archive is the cheapest S3 storage class, and its retrieval times of up to 48 hours are within what the business accepts." },
        { text: "Store logs in S3 Intelligent-Tiering for the full 7 years.", correct: false,
          why: "Intelligent-Tiering suits unknown access patterns. This pattern is known, and a lifecycle rule to Deep Archive is cheaper than the tiers it would choose by default." },
        { text: "Store logs in S3 Standard and move them to S3 Glacier Flexible Retrieval after 30 days.", correct: false,
          why: "Flexible Retrieval works but costs more per GB than Deep Archive. The faster retrieval it offers is not needed." },
        { text: "Store logs in S3 One Zone-Infrequent Access from day one.", correct: false,
          why: "One Zone-IA is more expensive than archive classes for long-term storage, keeps data in one AZ, and charges retrieval fees during the busy first month." }
      ],
      decider: "<b>Read often in the first 30 days</b> then <b>almost never</b> (a known pattern) and <b>up to 48 hours</b> for retrieval: lifecycle to the coldest class.",
      takeaway: "Known access pattern: lifecycle rules. Retrieval can wait hours to days: Glacier Deep Archive.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" },
             { label: "S3 User Guide: Lifecycle management", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html" }]
    },

    {
      id: "m13-q34",
      task: "4.1",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's media library holds millions of photos, each several megabytes. Some become popular again without warning when a former player is in the news; most are rarely viewed. Nobody can predict which photos will be accessed, and any photo must load in milliseconds when it is.</p>" +
        "<p>Which storage class is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "S3 Intelligent-Tiering", correct: true,
          why: "Intelligent-Tiering moves each object between access tiers based on its own access, with no retrieval fees, and its frequent and infrequent tiers return objects in milliseconds. It suits unpredictable patterns exactly." },
        { text: "S3 Standard with a lifecycle rule to S3 Standard-IA after 30 days", correct: false,
          why: "A fixed age-based rule guesses wrong for photos that become popular again, and Standard-IA charges per-GB retrieval fees on every surge." },
        { text: "S3 Glacier Instant Retrieval", correct: false,
          why: "It returns objects in milliseconds, but its retrieval charges are high, which hurts when a batch of photos suddenly becomes popular." },
        { text: "S3 Standard for all objects", correct: false,
          why: "It is fast, but you pay the highest storage price for millions of photos that are rarely viewed." }
      ],
      decider: "<b>Nobody can predict</b> which objects will be accessed: unknown patterns are what Intelligent-Tiering is for.",
      takeaway: "Unknown or changing access patterns: Intelligent-Tiering. Known patterns: lifecycle rules.",
      refs: [{ label: "S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }]
    },

    {
      id: "m13-q35",
      task: "4.2",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Every night, Courtside renders thousands of highlight clips. Each clip is an independent task that takes a few minutes, and the batch must finish by morning. If an instance disappears, its clip can simply be rendered again.</p>" +
        "<p>Which purchasing option is the most cost-effective for the render fleet?</p>",
      select: 1,
      options: [
        { text: "Spot Instances across several instance types and Availability Zones", correct: true,
          why: "Spot offers the deepest discount. Short, independent, restartable tasks with a deadline of hours tolerate interruptions, and spreading across types and AZs reduces their impact." },
        { text: "A Compute Savings Plan covering the fleet's nightly usage", correct: false,
          why: "Savings Plans charge a commitment every hour of the term, including the daytime hours when the fleet does not run." },
        { text: "Standard Reserved Instances for the fleet's instance type", correct: false,
          why: "Reserved Instances bill for every hour of the term too, and lock you to one type. They suit steady 24/7 load." },
        { text: "On-Demand Instances in an Auto Scaling group", correct: false,
          why: "On-Demand works but pays full price for work that tolerates interruption." }
      ],
      decider: "<b>Can simply be rendered again</b>: interruption-tolerant work is the case for Spot.",
      takeaway: "Interruptible, flexible work: Spot. Steady always-on work: Savings Plans or Reserved Instances.",
      refs: [{ label: "EC2 User Guide: Spot Instances", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html" }]
    },

    {
      id: "m13-q36",
      task: "4.2",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's production APIs use a steady baseline of compute 24 hours a day. Over the next three years the team expects to move some services from EC2 to Fargate and change instance families. Separately, a weekly data-crunching job uses checkpoints and can be interrupted.</p>" +
        "<p>Which combination of purchasing choices is the most cost-effective?</p>",
      select: 2,
      options: [
        { text: "Buy a Compute Savings Plan sized to the steady baseline.", correct: true,
          why: "Compute Savings Plans discount steady usage and still apply when workloads move between instance families, Regions, EC2 and Fargate." },
        { text: "Run the weekly job on Spot Instances.", correct: true,
          why: "The job checkpoints and can be interrupted, so it can use Spot's deep discount." },
        { text: "Buy Standard Reserved Instances for the current instance types.", correct: false,
          why: "Standard RIs stay tied to their instance family and do not cover Fargate, so the planned changes would leave them unused." },
        { text: "Buy On-Demand Capacity Reservations for the baseline.", correct: false,
          why: "Capacity Reservations guarantee capacity but give no discount on their own; they are billed at On-Demand rates." },
        { text: "Run the baseline on Dedicated Hosts.", correct: false,
          why: "Dedicated Hosts are for licensing or compliance needs and cost more, not less." }
      ],
      decider: "<b>Move to Fargate</b> and <b>change instance families</b> require the most flexible commitment; <b>can be interrupted</b> means Spot.",
      takeaway: "Steady but changing compute: Compute Savings Plans. Interruptible jobs: Spot.",
      refs: [{ label: "Savings Plans User Guide", url: "https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html" }]
    },

    {
      id: "m13-q37",
      task: "4.4",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Instances in private subnets copy several terabytes a day to and from S3 in the same Region through a NAT gateway. The NAT gateway's data processing charges are now the largest line on the bill.</p>" +
        "<p>Which change reduces this cost the most?</p>",
      select: 1,
      options: [
        { text: "Add a gateway VPC endpoint for S3 to the private subnets' route tables.", correct: true,
          why: "S3 traffic then follows the endpoint route instead of the NAT gateway. Gateway endpoints for S3 have no hourly or data processing charge." },
        { text: "Add an interface VPC endpoint for S3 in each Availability Zone.", correct: false,
          why: "Interface endpoints remove NAT charges too, but they carry their own hourly and per-GB charges. The gateway endpoint is free." },
        { text: "Replace the NAT gateway with a NAT instance on a large EC2 instance.", correct: false,
          why: "This trades a data charge for an instance to run, patch and scale, and it becomes a single point of failure." },
        { text: "Add a second NAT gateway in another Availability Zone.", correct: false,
          why: "It improves availability but processes the same data and adds another hourly charge." }
      ],
      decider: "<b>To and from S3 in the same Region</b> through a NAT gateway. Traffic to S3 does not need NAT at all.",
      takeaway: "S3 or DynamoDB traffic through NAT is wasted money: add the free gateway endpoint.",
      refs: [{ label: "PrivateLink Guide: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }]
    },

    {
      id: "m13-q38",
      task: "4.3",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>A DynamoDB table backs Courtside's pre-season survey tool. It is idle most of the year, then receives sudden unpredictable bursts of traffic for a few days when surveys open.</p>" +
        "<p>Which capacity configuration is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "On-demand capacity mode", correct: true,
          why: "On-demand charges per request and absorbs bursts with no capacity planning (up to double the previous peak instantly). An idle table costs only its storage." },
        { text: "Provisioned capacity sized for the peak", correct: false,
          why: "You pay for peak capacity all year while the table sits idle." },
        { text: "Provisioned capacity with auto scaling", correct: false,
          why: "Auto scaling reacts over minutes, so sudden bursts can be throttled, and you still pay for the minimum capacity during idle months." },
        { text: "Provisioned capacity with reserved capacity purchased", correct: false,
          why: "Reserved capacity discounts steady usage you commit to for a year or more. This table is mostly idle." }
      ],
      decider: "<b>Idle most of the year</b> and <b>sudden unpredictable bursts</b>: pay per request.",
      takeaway: "Unpredictable or spiky DynamoDB traffic: on-demand. Steady, predictable traffic: provisioned (with reservations).",
      refs: [{ label: "DynamoDB Developer Guide", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Introduction.html" }]
    },

    {
      id: "m13-q39",
      task: "4.4",
      topic: "Cost-optimized architectures",
      qualifier: "most cost-effective",
      stem: "<p>Courtside serves the same team photos and promo videos from an S3 bucket directly to millions of fans worldwide. Data transfer out of S3 to the internet is now a large part of the monthly bill.</p>" +
        "<p>Which change reduces this cost the most?</p>",
      select: 1,
      options: [
        { text: "Serve the content through an Amazon CloudFront distribution with the bucket as its origin.", correct: true,
          why: "Data transfer from S3 to CloudFront is free, CloudFront's own transfer-out rates are lower than S3's, and cached objects are served from the edge without going back to the bucket." },
        { text: "Enable S3 Transfer Acceleration on the bucket.", correct: false,
          why: "Transfer Acceleration adds a per-GB charge on top of normal transfer. It speeds transfers but raises cost." },
        { text: "Replicate the bucket to buckets in three other Regions.", correct: false,
          why: "Replication adds storage and inter-Region transfer charges, and fans still pull from S3 at internet transfer rates." },
        { text: "Move the objects to S3 Standard-Infrequent Access.", correct: false,
          why: "Standard-IA lowers storage price but adds retrieval charges, which grows the bill for content that is downloaded constantly." }
      ],
      decider: "<b>Same content</b> to <b>millions of fans</b>: repeat downloads are what caching saves on.",
      takeaway: "Popular content from S3 to the internet: CloudFront cuts both latency and transfer cost.",
      refs: [{ label: "CloudFront Developer Guide", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Introduction.html" }]
    },

    {
      id: "m13-q40",
      task: "4.1",
      topic: "Cost-optimized architectures",
      qualifier: "",
      stem: "<p>Courtside's finance team wants a monthly breakdown of AWS spending for each of its five product teams, which share several accounts. Each team lead must get an email when the team's spending is forecast to exceed its monthly allowance.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Tag resources with a <code>team</code> tag and activate it as a cost allocation tag in the billing console.", correct: true,
          why: "Activated cost allocation tags appear in Cost Explorer and billing reports, so spending can be grouped by team even across shared accounts." },
        { text: "Create an AWS Budgets cost budget per team, filtered on the <code>team</code> tag, with a forecasted-spend alert to the team lead.", correct: true,
          why: "Budgets can filter by tag and alert on forecasted as well as actual spend, sending email or SNS notifications." },
        { text: "Create a CloudWatch billing alarm for each team on the <code>EstimatedCharges</code> metric.", correct: false,
          why: "Billing metrics can be split by service and account, not by your own tags, and they alert on actual charges rather than a forecast." },
        { text: "Review AWS Trusted Advisor cost optimization checks each month.", correct: false,
          why: "Trusted Advisor suggests savings such as idle resources. It does not break spending down by team or send budget alerts." },
        { text: "Turn on AWS Compute Optimizer for all accounts.", correct: false,
          why: "Compute Optimizer recommends right-sizing for resources. It does not report spending by team." }
      ],
      decider: "<b>Teams share accounts</b>, so the split must come from tags; <b>forecast to exceed</b> is an AWS Budgets alert type.",
      takeaway: "Who spent what: cost allocation tags. Warn before overspending: AWS Budgets with forecast alerts.",
      refs: [{ label: "Billing User Guide: Cost allocation tags", url: "https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-alloc-tags.html" },
             { label: "Cost Management User Guide: AWS Budgets", url: "https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html" }]
    }

  ]
};
