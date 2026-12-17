/* Module 9 question bank: Data protection and threat detection.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m09"] = {
  title: "Data protection and threat detection",
  questions: [

    /* ---------- KMS and keys ---------- */

    {
      id: "m09-q01",
      task: "1.3",
      topic: "KMS and keys",
      qualifier: "",
      stem: "<p>Courtside stores match footage in an S3 bucket that uses SSE-KMS with a customer managed key in the media account. A broadcast partner's role in another AWS account must download the footage. The bucket policy already allows the partner role <code>s3:GetObject</code>, and the partner's IAM policy allows <code>s3:GetObject</code> on the bucket, yet every download fails with <code>AccessDenied</code>.</p>" +
        "<p>The objects must stay encrypted with the same customer managed key. What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Add a statement to the key policy that allows the partner account <code>kms:Decrypt</code>, and add <code>kms:Decrypt</code> on the key to the partner role's IAM policy.", correct: true,
          why: "Reading an SSE-KMS object means S3 asks KMS to decrypt the object's data key on the caller's behalf, so the caller needs KMS permission too. Across accounts, both owners must agree: the key policy must trust the partner account, and the partner account must delegate that permission to its role. The S3 side is already in place, so the KMS side is what is missing." },
        { text: "Re-encrypt the objects with the AWS managed key <code>aws/s3</code>, which S3 can use on behalf of any principal that the bucket policy allows.", correct: false,
          why: "You cannot edit the key policy of an AWS managed key, so it cannot be shared with another account at all. This would make cross-account reads impossible, and it also breaks the requirement to keep the customer managed key." },
        { text: "Turn on automatic key rotation for the customer managed key so that the partner account receives new key material it is allowed to use.", correct: false,
          why: "Rotation changes the key material behind the same key ID; it never changes who may use the key. The key policy is what decides access, and rotation leaves it untouched." },
        { text: "Add <code>kms:Decrypt</code> to the bucket policy statement that already grants the partner role <code>s3:GetObject</code>.", correct: false,
          why: "A bucket policy controls S3 actions on that bucket. KMS permissions are decided by the key policy (plus IAM and grants), so a KMS action in a bucket policy has no effect on the key." }
      ],
      decider: "<b>Another AWS account</b> plus <b>SSE-KMS with a customer managed key</b>. Cross-account access to KMS-encrypted data needs a KMS allow on both sides, not just an S3 allow.",
      takeaway: "Cross-account SSE-KMS reads need three things: the bucket policy, the key policy trusting the other account, and an IAM policy in that account allowing <code>kms:Decrypt</code>.",
      refs: [
        { label: "KMS Developer Guide: Allowing users in other accounts to use a KMS key", url: "https://docs.aws.amazon.com/kms/latest/developerguide/key-policy-modifying-external-accounts.html" }
      ]
    },

    {
      id: "m09-q02",
      task: "1.3",
      topic: "KMS and keys",
      qualifier: "",
      stem: "<p>Courtside's ticketing system signs digital tickets. A regulator requires that the signing keys live in single-tenant hardware security modules that only Courtside controls, that AWS has no way to use the keys, and that the existing application keep calling the HSM through the standard PKCS#11 library.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Deploy an AWS CloudHSM cluster in the VPC, create the signing keys in it, and point the application's PKCS#11 library at the cluster.", correct: true,
          why: "CloudHSM gives you dedicated HSMs in your VPC. You create and manage the crypto users, so AWS manages the hardware but cannot use your keys, and the application talks to it through standard interfaces such as PKCS#11, JCE and OpenSSL." },
        { text: "Create an AWS KMS customer managed key with imported key material, so that Courtside generates the key outside AWS.", correct: false,
          why: "Imported material controls where the key was born and lets you delete it on demand, but the key still runs in the multi-tenant KMS service and is used through the KMS API, not PKCS#11." },
        { text: "Create an AWS KMS customer managed key with a key policy that denies every principal except the ticketing role.", correct: false,
          why: "A strict key policy limits who can call KMS, but the HSMs are shared, AWS operates them, and the application would have to switch to the KMS API. It fails both the single-tenant and the PKCS#11 requirement." },
        { text: "Create a multi-Region KMS key and keep its primary in a Region used only by Courtside for ticketing.", correct: false,
          why: "Multi-Region keys solve the problem of decrypting in another Region without a cross-Region call. They are still ordinary KMS keys on shared HSMs." }
      ],
      decider: "<b>Single-tenant hardware security modules that only Courtside controls</b> and <b>PKCS#11</b>. Both point to CloudHSM; KMS is a managed, shared, API-only service.",
      takeaway: "Pick KMS by default. Pick CloudHSM when the question demands dedicated HSMs, sole customer control of keys, or standard crypto APIs like PKCS#11 or JCE.",
      refs: [
        { label: "CloudHSM User Guide: What is AWS CloudHSM?", url: "https://docs.aws.amazon.com/cloudhsm/latest/userguide/introduction.html" }
      ]
    },

    {
      id: "m09-q03",
      task: "1.3",
      topic: "KMS and keys",
      qualifier: "most secure",
      stem: "<p>A Courtside service encrypts 2 GB video files on its own servers before uploading them anywhere. The team wants AWS KMS to protect the key, and wants a stolen copy of a file to be useless without access to KMS. A first attempt that sent each file to the KMS <code>Encrypt</code> API failed.</p>" +
        "<p>Which approach should the service use?</p>",
      select: 1,
      options: [
        { text: "Call <code>GenerateDataKey</code>, encrypt the file locally with the plaintext data key, store the encrypted data key next to the file, and discard the plaintext key.", correct: true,
          why: "This is envelope encryption. KMS <code>Encrypt</code> only accepts a few kilobytes, so bulk data is encrypted locally with a data key. Only the encrypted copy of that data key is kept, and turning it back into a usable key needs a KMS <code>Decrypt</code> call that the key policy and CloudTrail control." },
        { text: "Split each file into small chunks and send every chunk to the KMS <code>Encrypt</code> API with the same KMS key.", correct: false,
          why: "It would technically work but means hundreds of thousands of KMS calls per file, which is slow, expensive and quickly throttled. Envelope encryption exists precisely to avoid this." },
        { text: "Call <code>GenerateDataKey</code>, encrypt the file locally, and store the plaintext data key in the file's S3 object metadata for later decryption.", correct: false,
          why: "Storing the plaintext key with the data means anyone who can read the object can decrypt it without ever calling KMS, which defeats the requirement." },
        { text: "Export the KMS key material once at startup and use it directly with a local AES library for every file.", correct: false,
          why: "KMS key material never leaves KMS unencrypted; there is no export of a KMS key. The design is not possible." }
      ],
      decider: "<b>2 GB files</b> encrypted <b>on its own servers</b>, plus a failed <code>Encrypt</code> call. Large data plus KMS always means data keys.",
      takeaway: "KMS keys encrypt keys; data keys encrypt data. Keep only the encrypted data key next to the data.",
      refs: [
        { label: "KMS Developer Guide: AWS KMS concepts", url: "https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html" }
      ]
    },

    {
      id: "m09-q04",
      task: "1.3",
      topic: "KMS and keys",
      qualifier: "",
      stem: "<p>Courtside's analytics vendor runs in its own AWS account and needs a copy of an EBS volume that holds league statistics. The volume was created with default encryption, using the AWS managed key <code>aws/ebs</code>. When the team tries to share a snapshot with the vendor's account, the console does not allow it.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Copy the snapshot, re-encrypting it with a customer managed key; allow the vendor account in that key's policy; then share the copied snapshot.", correct: true,
          why: "A snapshot encrypted with an AWS managed key cannot be shared, because the vendor could never be allowed to use that key. Copying lets you choose a new key. With a customer managed key you can edit the key policy to trust the vendor, and then the snapshot share is useful." },
        { text: "Edit the key policy of <code>aws/ebs</code> to allow the vendor account, then share the original snapshot.", correct: false,
          why: "AWS managed key policies are owned by AWS and cannot be edited. That is exactly why this snapshot cannot be shared." },
        { text: "Share the original snapshot and create a KMS grant on <code>aws/ebs</code> for the vendor account.", correct: false,
          why: "Grants on AWS managed keys are created by the integrated service for its own use; you cannot grant another account use of an AWS managed key." },
        { text: "Make the snapshot public so the vendor can copy it, then remove public access after the copy completes.", correct: false,
          why: "Encrypted snapshots cannot be made public, and making league data public would be a serious exposure even for a moment." }
      ],
      decider: "<b>AWS managed key <code>aws/ebs</code></b> plus <b>the vendor's account</b>. The managed key's policy is fixed, so the data must move to a key you control.",
      takeaway: "Need cross-account, a custom key policy, or the ability to disable the key? That requires a customer managed key; copy and re-encrypt to switch.",
      refs: [
        { label: "Amazon EBS User Guide: Share an Amazon EBS snapshot", url: "https://docs.aws.amazon.com/ebs/latest/userguide/ebs-modifying-snapshot-permissions.html" }
      ]
    },

    {
      id: "m09-q05",
      task: "1.3",
      topic: "KMS and keys",
      qualifier: "least operational overhead",
      stem: "<p>Courtside replicates encrypted player records from <code>us-west-2</code> to <code>us-east-1</code> for disaster recovery. The application encrypts each record client-side with KMS before writing it. During a regional outage of <code>us-west-2</code>, the copy in <code>us-east-1</code> must be decryptable without any call to <code>us-west-2</code> and without re-encrypting the data.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Create the KMS key as a multi-Region primary key in <code>us-west-2</code>.", correct: true,
          why: "Multi-Region keys share key ID and key material across Regions, so ciphertext produced by one can be decrypted by a related key in another Region. The key has to be multi-Region from the start; a single-Region key cannot be converted." },
        { text: "Replicate the primary key to <code>us-east-1</code> and have the application decrypt there with the replica key.", correct: true,
          why: "The replica key is an independent KMS key in <code>us-east-1</code> with the same material. Decrypting there is a local call, so it works while <code>us-west-2</code> is down." },
        { text: "Create a separate single-Region key in <code>us-east-1</code> with the same alias as the key in <code>us-west-2</code>.", correct: false,
          why: "An alias is just a name. Two single-Region keys have different key material, so data encrypted in one Region cannot be decrypted with the other." },
        { text: "Turn on automatic rotation for the <code>us-west-2</code> key so that its material is copied to every Region.", correct: false,
          why: "Rotation creates new material behind the same key in the same Region; it does not copy anything across Regions." },
        { text: "Grant the <code>us-east-1</code> application role <code>kms:Decrypt</code> on the <code>us-west-2</code> key in its key policy.", correct: false,
          why: "This makes every decrypt a cross-Region call to <code>us-west-2</code>, which is exactly what fails during that Region's outage." }
      ],
      decider: "<b>Without any call to us-west-2</b> and <b>without re-encrypting</b>. Only related multi-Region keys can decrypt each other's ciphertext locally.",
      takeaway: "Client-side encrypted data that must be readable in another Region during an outage needs a multi-Region key with a replica there.",
      refs: [
        { label: "KMS Developer Guide: Multi-Region keys", url: "https://docs.aws.amazon.com/kms/latest/developerguide/multi-region-keys-overview.html" }
      ]
    },

    /* ---------- Secrets and certificates ---------- */

    {
      id: "m09-q06",
      task: "1.3",
      topic: "Secrets and certificates",
      qualifier: "least operational overhead",
      stem: "<p>The Courtside booking API connects to an Amazon RDS for PostgreSQL database with a password that is hard-coded in a configuration file. Security now requires that the password be rotated automatically every 30 days, and that the application always fetch the current value at runtime.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Store the credentials in AWS Secrets Manager, turn on automatic rotation for the RDS secret on a 30-day schedule with the rotation function that Secrets Manager provides for RDS, and have the API read the secret at runtime.", correct: true,
          why: "Secrets Manager has built-in rotation for RDS: it changes the password on the database and in the secret together, on a schedule, with no code for you to write. The application fetches the current value through the API." },
        { text: "Store the password as a SecureString in Systems Manager Parameter Store and update it with a scheduled Lambda function that also changes the database password.", correct: false,
          why: "It can be made to work, but Parameter Store has no built-in rotation, so you would write, test and maintain the rotation function yourself. That is more overhead than a native feature." },
        { text: "Turn on automatic rotation for the KMS key that encrypts the RDS instance, on a 30-day schedule.", correct: false,
          why: "KMS key rotation changes the encryption key material for storage. It has nothing to do with the database login password." },
        { text: "Enable IAM database authentication and keep the password in the configuration file as a fallback.", correct: false,
          why: "IAM authentication can replace passwords, but leaving the hard-coded password in place keeps the original problem, and nothing rotates it." }
      ],
      decider: "<b>Rotated automatically</b> for an <b>RDS</b> password. Built-in rotation for RDS is the feature that separates Secrets Manager from Parameter Store.",
      takeaway: "Database credentials with automatic rotation: Secrets Manager. Plain configuration and simple secrets without rotation: Parameter Store.",
      refs: [
        { label: "Secrets Manager User Guide: What is AWS Secrets Manager?", url: "https://docs.aws.amazon.com/secretsmanager/latest/userguide/intro.html" }
      ]
    },

    {
      id: "m09-q07",
      task: "1.3",
      topic: "Secrets and certificates",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's 40 Lambda functions need about 60 configuration values: feature flags, table names, and a handful of third-party API tokens that the vendor changes by hand once a year. The tokens must be encrypted at rest. Nothing needs automatic rotation, and the team wants a hierarchy such as <code>/courtside/prod/…</code>.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Store the values in Systems Manager Parameter Store as standard parameters, using SecureString for the tokens.", correct: true,
          why: "Standard parameters cost nothing to store, support path hierarchies, and SecureString encrypts values with KMS. With the default AWS managed key (<code>aws/ssm</code>) and standard throughput there is no Parameter Store charge; a customer managed key or higher throughput would add some cost, still far below 60 secrets. With no rotation needed, nothing here justifies a per-secret charge." },
        { text: "Store every value as a separate secret in AWS Secrets Manager with rotation turned off.", correct: false,
          why: "Secrets Manager charges per secret per month, so 60 secrets cost money every month for features (rotation, cross-Region replication) that this workload does not use." },
        { text: "Store the values as Lambda environment variables encrypted with the default key, copied into each of the 40 functions.", correct: false,
          why: "Environment variables are encrypted at rest, but duplicating 60 values across 40 functions has no hierarchy and makes every change a redeploy of many functions." },
        { text: "Store the values in an S3 object encrypted with SSE-KMS and have each function download and parse it at cold start.", correct: false,
          why: "This works but reinvents a parameter store, with no per-value access control or versioning per key. More effort for no benefit." }
      ],
      decider: "<b>Nothing needs automatic rotation</b> and <b>most cost-effective</b>. Without rotation, Secrets Manager's main advantage disappears and its per-secret price remains.",
      takeaway: "Parameter Store standard tier with SecureString is the cheap default for config and secrets that do not rotate.",
      refs: [
        { label: "Systems Manager User Guide: AWS Systems Manager Parameter Store", url: "https://docs.aws.amazon.com/systems-manager/latest/userguide/systems-manager-parameter-store.html" }
      ]
    },

    {
      id: "m09-q08",
      task: "1.3",
      topic: "Secrets and certificates",
      qualifier: "",
      stem: "<p>Courtside serves <code>tickets.courtside.example</code> from an Application Load Balancer in <code>eu-west-1</code> and wants to put an Amazon CloudFront distribution in front of it with the same custom domain. The team requested a public ACM certificate for the domain in <code>eu-west-1</code> and attached it to the ALB, but the certificate does not appear in the list when they edit the distribution.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Request a public ACM certificate for the domain in <code>us-east-1</code> and attach it to the distribution; keep the <code>eu-west-1</code> certificate on the ALB.", correct: true,
          why: "ACM certificates are Regional resources, and CloudFront only uses certificates from <code>us-east-1</code>. The ALB needs one in its own Region. Two ACM public certificates for the same name are free and both renew automatically." },
        { text: "Export the <code>eu-west-1</code> certificate with its private key and import it into CloudFront.", correct: false,
          why: "A public ACM certificate requested the default way cannot be exported with its private key; ACM keeps the key. (Since 2025 ACM can issue paid exportable public certificates, but export must be chosen when the certificate is requested; the 2022 exam assumes ACM public certificates are never exportable.) Even an exported copy would have to be imported into ACM in <code>us-east-1</code> and would not renew there automatically, so a second free ACM certificate is simpler." },
        { text: "Move the ALB to <code>us-east-1</code> so that one certificate can serve both the ALB and CloudFront.", correct: false,
          why: "Moving the application to another Region to fix a certificate is a large change for no reason; a second certificate solves it." },
        { text: "Issue the certificate from AWS Private CA instead, because CloudFront requires a private certificate for custom domains.", correct: false,
          why: "Browsers do not trust a private CA, so public viewers would get errors. A public site needs a public certificate." }
      ],
      decider: "<b>CloudFront</b> with a certificate from <b>eu-west-1</b>. CloudFront reads certificates only from us-east-1.",
      takeaway: "ACM is Regional: the certificate lives in the Region of the resource it attaches to, and CloudFront's Region is always us-east-1.",
      refs: [
        { label: "CloudFront Developer Guide: Requirements for using SSL/TLS certificates with CloudFront", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cnames-and-https-requirements.html" }
      ]
    },

    /* ---------- Edge and network protection ---------- */

    {
      id: "m09-q09",
      task: "1.2",
      topic: "Edge and network protection",
      qualifier: "least operational overhead",
      stem: "<p>The Courtside login page sits behind an Application Load Balancer. A few bots are trying thousands of passwords per minute; each bot sends hundreds of login requests per minute from its own IP address, and the addresses change every few hours. Normal users never send more than a few login requests in five minutes.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Associate an AWS WAF web ACL with the ALB and add a rate-based rule scoped to the <code>/login</code> path that blocks any IP above a set request rate.", correct: true,
          why: "A rate-based rule counts requests per IP (optionally only those matching a scope-down statement such as a URI path) and blocks IPs that exceed the limit, then unblocks them when they slow down. It adapts to changing addresses with no manual list." },
        { text: "Add deny rules for the bot IP addresses to the network ACL of the ALB's subnets.", correct: false,
          why: "Network ACLs have a small rule limit and are maintained by hand. The addresses change every few hours, so the list is always behind." },
        { text: "Tighten the ALB's security group so that it allows HTTPS only from known customer IP ranges.", correct: false,
          why: "Security groups only allow; they cannot count requests. Real users come from anywhere on the internet, so an allow-list would lock them out." },
        { text: "Subscribe to AWS Shield Advanced and add the ALB as a protected resource.", correct: false,
          why: "Shield Advanced targets DDoS attacks and includes WAF at no extra cost for protected resources, but the rate limiting itself is still a WAF rule. On its own it does not throttle credential stuffing." }
      ],
      decider: "<b>Hundreds of login requests per minute from its own IP address</b> with <b>addresses change every few hours</b>. Counting requests per IP and blocking above a threshold is a WAF rate-based rule.",
      takeaway: "Layer 7 abuse (floods to a path, SQL injection, bad bots) belongs to WAF on CloudFront, ALB, API Gateway or AppSync. Security groups and NACLs see only addresses and ports.",
      refs: [
        { label: "AWS WAF Developer Guide: Rate-based rule statement", url: "https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based.html" }
      ]
    },

    {
      id: "m09-q10",
      task: "1.2",
      topic: "Edge and network protection",
      qualifier: "",
      stem: "<p>Courtside's championship stream runs on CloudFront and Route 53 in front of EC2 instances behind an ALB. Last season a DDoS attack forced Auto Scaling to add dozens of instances, and the company paid for them. Leadership wants expert help from AWS during future attacks and protection against the cost of scaling caused by an attack.</p>" +
        "<p>Which combination of benefits does AWS Shield Advanced provide that Shield Standard does not?</p>",
      select: 2,
      options: [
        { text: "Access to the Shield Response Team for help during an active DDoS attack.", correct: true,
          why: "Shield Advanced customers (with Business or Enterprise support) can engage the Shield Response Team, who help write mitigations during an event. Standard has no human response." },
        { text: "Cost protection that credits charges for resources that scaled because of a DDoS attack.", correct: true,
          why: "Shield Advanced can credit usage spikes on protected resources such as EC2, ELB, CloudFront and Route 53 that were caused by an attack. Standard has no cost protection." },
        { text: "Protection against common layer 3 and layer 4 attacks such as SYN floods and UDP reflection on CloudFront and Route 53.", correct: false,
          why: "Shield Standard already provides this, automatically and at no charge, for every AWS customer. It is not an Advanced-only benefit." },
        { text: "Inspection of outbound traffic from the VPC against intrusion prevention signatures.", correct: false,
          why: "That is AWS Network Firewall. Shield is about DDoS against your public endpoints, not filtering VPC egress." },
        { text: "Automatic discovery of sensitive data in the S3 buckets that hold the stream recordings.", correct: false,
          why: "That is Amazon Macie. It has nothing to do with DDoS." }
      ],
      decider: "<b>Expert help from AWS during future attacks</b> and <b>cost of scaling caused by an attack</b>. Those two phrases name the Shield Response Team and DDoS cost protection.",
      takeaway: "Shield Standard: free, automatic L3/L4 protection. Shield Advanced: paid, adds response team, cost protection, detailed attack visibility and WAF for protected resources.",
      refs: [
        { label: "AWS WAF, Firewall Manager, and Shield Advanced Developer Guide: AWS Shield", url: "https://docs.aws.amazon.com/waf/latest/developerguide/shield-chapter.html" }
      ]
    },

    {
      id: "m09-q11",
      task: "1.2",
      topic: "Edge and network protection",
      qualifier: "least operational overhead",
      stem: "<p>Courtside runs 30 accounts in AWS Organizations. Each team creates its own ALBs and API Gateway stages. Security wants one baseline set of AWS WAF rules applied to every such resource in every account, including resources and accounts created next year, and wants a report of any resource that is not protected.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Designate a Firewall Manager administrator account and create a Firewall Manager WAF policy scoped to the organization with automatic remediation.", correct: true,
          why: "Firewall Manager applies WAF (and security group, Shield Advanced and Network Firewall) policies across an organization. It watches for new in-scope resources and accounts, attaches the web ACL automatically, and reports non-compliant resources. It needs Organizations and AWS Config, which this setup has." },
        { text: "Deploy a web ACL into every account with CloudFormation StackSets and ask each team to associate it with their resources.", correct: false,
          why: "StackSets can deploy the web ACL, but associating it with each new ALB or stage is left to every team, and nothing reports the ones they forget." },
        { text: "Write an SCP that denies <code>elasticloadbalancing:CreateLoadBalancer</code> unless a WAF web ACL exists in the account.", correct: false,
          why: "SCPs cannot check whether another resource exists or is associated; they evaluate the request's own context. They also never attach anything." },
        { text: "Create one web ACL in the management account and associate it with resources in member accounts.", correct: false,
          why: "A web ACL can only be associated with resources in its own account (and Region). Cross-account rollout is exactly what Firewall Manager exists for." }
      ],
      decider: "<b>Every account, including resources and accounts created next year</b>, plus a <b>report of any resource that is not protected</b>. Central, organization-wide WAF rollout is Firewall Manager.",
      takeaway: "WAF writes the rules; Firewall Manager enforces them across every account in the organization.",
      refs: [
        { label: "AWS Firewall Manager Developer Guide: AWS Firewall Manager", url: "https://docs.aws.amazon.com/waf/latest/developerguide/fms-chapter.html" }
      ]
    },

    {
      id: "m09-q12",
      task: "1.2",
      topic: "Edge and network protection",
      qualifier: "",
      stem: "<p>Courtside's payment workloads run in private subnets and reach the internet through NAT gateways. Compliance requires that outbound traffic be allowed only to an approved list of domain names, and that all traffic in and out of the VPC be inspected by stateful intrusion prevention rules written in Suricata format.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Deploy AWS Network Firewall in dedicated firewall subnets, route traffic through its endpoints, and add a domain allow list and Suricata-compatible stateful rules.", correct: true,
          why: "Network Firewall is a managed, stateful VPC firewall with intrusion prevention. It supports domain-name allow and deny lists and Suricata-compatible rules, and it inspects any traffic routed through its endpoints, including egress through NAT." },
        { text: "Associate an AWS WAF web ACL with the NAT gateways and add rules that match the approved domain names.", correct: false,
          why: "WAF attaches only to CloudFront, ALB, API Gateway, AppSync and a few similar HTTP front doors, and it inspects inbound web requests. It cannot attach to a NAT gateway or filter egress." },
        { text: "Use security groups on the payment instances with outbound rules that reference the approved domain names.", correct: false,
          why: "Security group rules use IP ranges, prefix lists and other security groups, not domain names, and they do no intrusion prevention." },
        { text: "Use network ACLs on the private subnets to deny outbound traffic except to the approved domains.", correct: false,
          why: "Network ACLs are stateless and match IP ranges and ports only. They cannot read domain names or run IPS signatures." }
      ],
      decider: "<b>Outbound</b>, <b>domain names</b>, and <b>Suricata intrusion prevention</b>. That combination is only Network Firewall.",
      takeaway: "WAF protects HTTP front doors from inbound requests. Network Firewall inspects any VPC traffic, including egress, with stateful and IPS rules.",
      refs: [
        { label: "Network Firewall Developer Guide: What is AWS Network Firewall?", url: "https://docs.aws.amazon.com/network-firewall/latest/developerguide/what-is-aws-network-firewall.html" }
      ]
    },

    /* ---------- Threat detection ---------- */

    {
      id: "m09-q13",
      task: "1.2",
      topic: "Threat detection",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's security lead suspects that an EC2 instance has been compromised and is talking to a known cryptocurrency-mining pool. She wants AWS to detect this kind of behavior continuously across the account from existing logs, without installing anything on the instances.</p>" +
        "<p>Which service should be enabled?</p>",
      select: 1,
      options: [
        { text: "Amazon GuardDuty", correct: true,
          why: "GuardDuty analyzes VPC Flow Logs, DNS query logs and CloudTrail events with threat intelligence and anomaly detection. Communication with mining pools or command-and-control servers is a classic GuardDuty finding, and its foundational detection needs no agent or log setup. (The optional Runtime Monitoring feature does install an agent, but it is not needed for this finding.)" },
        { text: "Amazon Inspector", correct: false,
          why: "Inspector looks for software vulnerabilities and unintended network exposure. It finds the hole that might let an attacker in, not the activity of an attacker already inside." },
        { text: "Amazon Macie", correct: false,
          why: "Macie scans S3 objects for sensitive data such as personal information. It does not watch EC2 network traffic." },
        { text: "AWS Config", correct: false,
          why: "Config records resource configuration and evaluates it against rules. A compromised instance with an unchanged configuration looks compliant to Config." }
      ],
      decider: "<b>Behavior</b>, <b>known cryptocurrency-mining pool</b>, <b>from existing logs</b>. Threat intelligence over flow, DNS and CloudTrail logs is GuardDuty.",
      takeaway: "GuardDuty finds threats in activity. Inspector finds vulnerabilities in software. Macie finds sensitive data in S3.",
      refs: [
        { label: "GuardDuty User Guide: What is Amazon GuardDuty?", url: "https://docs.aws.amazon.com/guardduty/latest/ug/what-is-guardduty.html" }
      ]
    },

    {
      id: "m09-q14",
      task: "1.2",
      topic: "Threat detection",
      qualifier: "",
      stem: "<p>Before a ticketing launch, Courtside's auditors ask for two things: continuous scanning of the EC2 instances and the container images in Amazon ECR for known software vulnerabilities (CVEs), and a report of any S3 bucket that holds credit card numbers or passport numbers.</p>" +
        "<p>Which combination of services meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Amazon Inspector", correct: true,
          why: "Inspector continuously scans EC2 instances, ECR images and Lambda functions for known CVEs and rescans when new vulnerabilities are published. That is the first requirement." },
        { text: "Amazon Macie", correct: true,
          why: "Macie uses managed data identifiers to find sensitive data such as credit card and passport numbers in S3 objects, and reports which buckets hold it. That is the second requirement." },
        { text: "Amazon GuardDuty", correct: false,
          why: "GuardDuty detects malicious activity, such as reconnaissance or credential misuse. It does not list CVEs in installed packages or classify data in S3." },
        { text: "Amazon Detective", correct: false,
          why: "Detective helps investigate findings after they occur by graphing related activity. It neither scans software nor classifies data." },
        { text: "AWS Trusted Advisor", correct: false,
          why: "Trusted Advisor checks account configuration against best practices, such as open security groups or public buckets. It does not scan software versions or read object contents." }
      ],
      decider: "<b>Known software vulnerabilities (CVEs)</b> points to Inspector; <b>credit card or passport numbers in S3</b> points to Macie.",
      takeaway: "CVEs in EC2, ECR or Lambda: Inspector. Sensitive data in S3: Macie.",
      refs: [
        { label: "Amazon Inspector User Guide: What is Amazon Inspector?", url: "https://docs.aws.amazon.com/inspector/latest/user/what-is-inspector.html" },
        { label: "Amazon Macie User Guide: What is Amazon Macie?", url: "https://docs.aws.amazon.com/macie/latest/user/what-is-macie.html" }
      ]
    },

    {
      id: "m09-q15",
      task: "1.2",
      topic: "Threat detection",
      qualifier: "",
      stem: "<p>GuardDuty raised a finding that an IAM role in Courtside's media account made API calls from an unusual location. The security analyst already receives all findings from GuardDuty, Inspector and Macie in one place. She now needs to dig into this one finding: which other resources the role touched, what IP addresses were involved, and how this compares to the role's normal behavior over the past weeks.</p>" +
        "<p>Which service should she use?</p>",
      select: 1,
      options: [
        { text: "Amazon Detective", correct: true,
          why: "Detective builds a behavior graph from CloudTrail, VPC Flow Logs and GuardDuty findings, so you can pivot from a finding to the role, its IP addresses and related resources, and compare activity with its baseline. It is the investigation tool." },
        { text: "AWS Security Hub", correct: false,
          why: "Security Hub aggregates findings and runs compliance checks. The analyst already has findings in one place; what she lacks is a way to investigate one of them in depth." },
        { text: "Amazon GuardDuty", correct: false,
          why: "GuardDuty produced the finding and shows its details, but it is a detector, not a tool for exploring weeks of related activity around an entity." },
        { text: "AWS Config", correct: false,
          why: "Config shows how resource configurations changed over time. It does not track the API activity or network connections of a role." }
      ],
      decider: "<b>Dig into this one finding</b> and <b>compares to the role's normal behavior</b>. Investigation and root cause point to Detective; aggregation would point to Security Hub.",
      takeaway: "Security Hub collects and scores findings; Detective investigates them.",
      refs: [
        { label: "Amazon Detective User Guide: What is Amazon Detective?", url: "https://docs.aws.amazon.com/detective/latest/userguide/what-is-detective.html" }
      ]
    },

    /* ---------- Audit and compliance ---------- */

    {
      id: "m09-q16",
      task: "1.2",
      topic: "Audit and compliance",
      qualifier: "",
      stem: "<p>Courtside has a CloudTrail trail that logs management events in all Regions. After a leak, the security team asks who downloaded objects from the <code>courtside-contracts</code> bucket last week. The trail's logs show the bucket policy changes but no record of any downloads.</p>" +
        "<p>What should a solutions architect do so that future downloads are recorded?</p>",
      select: 1,
      options: [
        { text: "Configure the trail to log S3 data events for the <code>courtside-contracts</code> bucket.", correct: true,
          why: "Object-level operations such as <code>GetObject</code> and <code>PutObject</code> are data events. Trails do not log data events unless you turn them on, because of their volume and cost; you can scope them to specific buckets." },
        { text: "Enable CloudTrail log file integrity validation on the trail.", correct: false,
          why: "Validation proves the delivered log files were not changed. It does not add any new kinds of events to the logs." },
        { text: "Turn on an AWS Config rule that records every read of objects in the bucket.", correct: false,
          why: "Config records changes to resource configuration, not reads of data. Downloading an object does not change the bucket's configuration." },
        { text: "Enable S3 Versioning on the bucket so that every access is kept as a version.", correct: false,
          why: "Versioning keeps old copies when objects are overwritten or deleted. Reads create no versions." }
      ],
      decider: "<b>Who downloaded objects</b> while the trail <b>logs management events</b> only. Object reads are data events, which are off by default.",
      takeaway: "CloudTrail management events (control plane) are on by default; data events (S3 object access, Lambda invokes, DynamoDB item calls) must be turned on.",
      refs: [
        { label: "CloudTrail User Guide: Logging data events", url: "https://docs.aws.amazon.com/awscloudtrail/latest/userguide/logging-data-events-with-cloudtrail.html" }
      ]
    },

    {
      id: "m09-q17",
      task: "1.2",
      topic: "Audit and compliance",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's auditors require that API activity in all 30 accounts of its organization be logged to one central S3 bucket, including accounts created later, and that the company be able to prove that no log file was modified or deleted after AWS delivered it.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Create an organization trail from the management account (or a delegated administrator) that delivers to a bucket in the log archive account.", correct: true,
          why: "An organization trail logs every member account, including accounts that join later, and member accounts cannot turn it off. One trail replaces thirty." },
        { text: "Enable log file integrity validation on the trail.", correct: true,
          why: "CloudTrail then delivers hourly digest files with SHA-256 hashes, signed by AWS. Validating them shows whether any log file was changed or removed after delivery." },
        { text: "Create a separate trail in each account with CloudFormation StackSets and give each trail a different prefix in the central bucket.", correct: false,
          why: "This can cover today's accounts, but it is thirty trails to manage, and member account administrators could stop or delete their own trail." },
        { text: "Turn on an AWS Config conformance pack that checks that CloudTrail is enabled in every account.", correct: false,
          why: "A conformance pack reports whether trails exist. It neither creates the central logging nor proves anything about log file integrity." },
        { text: "Turn on S3 Versioning on the central bucket and treat the oldest version of each file as the original.", correct: false,
          why: "Versioning keeps older copies, but someone with permissions can delete versions too, and it gives no cryptographic proof. Integrity validation is the purpose-built feature." }
      ],
      decider: "<b>All 30 accounts</b>, <b>including accounts created later</b>, points to an organization trail; <b>prove that no log file was modified</b> points to log file integrity validation.",
      takeaway: "Organization trail for coverage, integrity validation for proof, and a separate log archive account for separation of duties.",
      refs: [
        { label: "CloudTrail User Guide: Creating a trail for an organization", url: "https://docs.aws.amazon.com/awscloudtrail/latest/userguide/creating-trail-organization.html" },
        { label: "CloudTrail User Guide: Validating CloudTrail log file integrity", url: "https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-log-file-validation-intro.html" }
      ]
    },

    {
      id: "m09-q18",
      task: "1.3",
      topic: "Audit and compliance",
      qualifier: "least operational overhead",
      stem: "<p>A Courtside audit found unencrypted EBS volumes in the production account. Security wants every existing unencrypted volume that is attached to an instance flagged in a compliance report, and wants every new volume created from now on to be encrypted, even when the person creating it forgets to ask for encryption.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Turn on the AWS Config managed rule <code>encrypted-volumes</code> in the account.", correct: true,
          why: "Config evaluates every recorded EBS volume that is in an attached state against the rule and marks unencrypted ones non-compliant, which gives the report on existing volumes." },
        { text: "Enable EBS encryption by default in each Region the account uses.", correct: true,
          why: "Encryption by default makes every new volume and snapshot copy encrypted, whatever the caller asked for. It is a per-Region account setting, so it must be turned on in each Region." },
        { text: "Enable Amazon GuardDuty and filter findings for unencrypted volumes.", correct: false,
          why: "GuardDuty detects threats in activity. It does not evaluate whether volumes are encrypted." },
        { text: "Run Amazon Inspector scans on the EC2 instances that use the volumes.", correct: false,
          why: "Inspector finds software vulnerabilities and network exposure. Volume encryption is a configuration setting, which is Config's job." },
        { text: "Enable automatic rotation on the <code>aws/ebs</code> AWS managed key.", correct: false,
          why: "AWS managed keys rotate automatically already, and rotation has no effect on volumes that were never encrypted." }
      ],
      decider: "<b>Every existing unencrypted volume</b> flagged means a Config rule; <b>even when the person creating it forgets</b> means encryption by default.",
      takeaway: "Config detects and reports configuration drift. Account settings like EBS encryption by default prevent it in the first place. Use both.",
      refs: [
        { label: "AWS Config Developer Guide: What is AWS Config?", url: "https://docs.aws.amazon.com/config/latest/developerguide/WhatIsConfig.html" },
        { label: "Amazon EBS User Guide: Encryption by default", url: "https://docs.aws.amazon.com/ebs/latest/userguide/encryption-by-default.html" }
      ]
    },

    {
      id: "m09-q19",
      task: "1.3",
      topic: "Audit and compliance",
      qualifier: "",
      stem: "<p>Courtside must keep signed player contracts in Amazon S3 for seven years. Regulators require that no one, including the account's root user and administrators, be able to delete or overwrite a contract during that period.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Enable S3 Object Lock on the bucket and set a default retention of seven years in compliance mode.", correct: true,
          why: "In compliance mode, no user, including root, can delete or overwrite a protected object version or shorten its retention until the period ends. That is write-once-read-many storage that satisfies regulators." },
        { text: "Enable S3 Object Lock on the bucket and set a default retention of seven years in governance mode.", correct: false,
          why: "Governance mode lets users with the <code>s3:BypassGovernanceRetention</code> permission delete objects or change retention. Administrators could therefore still remove contracts." },
        { text: "Enable S3 Versioning with MFA Delete so that deleting a version requires a hardware MFA code.", correct: false,
          why: "MFA Delete adds a step, but the root user with the MFA device can still delete versions or turn MFA Delete off. It does not guarantee retention." },
        { text: "Add a bucket policy that denies <code>s3:DeleteObject</code> to every principal for seven years.", correct: false,
          why: "Anyone with permission to edit the bucket policy, including root, can remove the deny statement. A policy is not an immutability guarantee." }
      ],
      decider: "<b>No one, including the account's root user</b>. Only compliance mode is immune to every user; governance mode can be bypassed with a permission.",
      takeaway: "WORM for regulators: Object Lock in compliance mode (or Backup Vault Lock in compliance mode for backups). Governance mode is for protecting against mistakes, not regulators.",
      refs: [
        { label: "Amazon S3 User Guide: Locking objects with Object Lock", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html" }
      ]
    },

    {
      id: "m09-q20",
      task: "1.3",
      topic: "Audit and compliance",
      qualifier: "",
      stem: "<p>Courtside backs up its RDS databases and EBS volumes with AWS Backup, and exports a monthly financial report to Amazon S3. After a ransomware scare, the board requires that backups and reports be immutable for ten years: no administrator, even one with full access, may delete them early or change their retention.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Apply AWS Backup Vault Lock in compliance mode to the backup vault with a ten-year minimum retention.", correct: true,
          why: "Once the cooling-off period ends, a compliance-mode Vault Lock cannot be changed or removed by anyone, and recovery points cannot be deleted before their retention ends. This makes the backups immutable." },
        { text: "Enable S3 Object Lock in compliance mode on the report bucket with a ten-year default retention.", correct: true,
          why: "Compliance mode prevents every user, including root, from deleting or overwriting locked report versions until the retention ends." },
        { text: "Attach an SCP to the production account that denies <code>backup:DeleteRecoveryPoint</code> and <code>s3:DeleteObject</code>.", correct: false,
          why: "SCPs help, but administrators of the management account can detach or edit them, and they do not affect the management account itself. The requirement is that no administrator can undo the protection." },
        { text: "Enable S3 Object Lock in governance mode on the report bucket with a ten-year default retention.", correct: false,
          why: "Governance mode can be bypassed by anyone with <code>s3:BypassGovernanceRetention</code>, so an administrator could still delete reports." },
        { text: "Encrypt the vault and the bucket with a customer managed KMS key and restrict who can use the key.", correct: false,
          why: "Encryption controls who can read data. Someone who cannot decrypt a backup can still delete it, so encryption does nothing for immutability." }
      ],
      decider: "<b>Immutable</b> and <b>no administrator, even one with full access</b>. That rules out every policy-based control and every governance mode, leaving the two compliance-mode locks.",
      takeaway: "Immutability against your own administrators comes from compliance-mode locks: Backup Vault Lock for AWS Backup, Object Lock for S3.",
      refs: [
        { label: "AWS Backup Developer Guide: AWS Backup Vault Lock", url: "https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html" },
        { label: "Amazon S3 User Guide: Locking objects with Object Lock", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lock.html" }
      ]
    }
  ]
};
