/* Module 10 question bank: Resilience and disaster recovery.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m10"] = {
  title: "Resilience and disaster recovery",
  questions: [

    /* ---------- DR strategies ---------- */

    {
      id: "m10-q01",
      task: "2.2",
      topic: "DR strategies",
      qualifier: "most cost-effective",
      stem: "<p>Courtside keeps its league archive application in <code>us-west-2</code>. The business says that after a Regional disaster it can tolerate losing up to 24 hours of data and can wait up to two days for the application to come back. The budget for disaster recovery is as small as possible.</p>" +
        "<p>Which disaster recovery strategy meets these requirements MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Back up data and copy the backups to a second Region, and keep templates to rebuild the stack there on demand.", correct: true,
          why: "Backup and restore is the cheapest strategy: you pay only for stored backups in the second Region, and nothing runs there until disaster. An RPO of 24 hours fits daily backups, and an RTO of two days leaves ample time to deploy the infrastructure from templates and restore the data." },
        { text: "Run a pilot light in a second Region with a replicated database and stopped application servers ready to start.", correct: false,
          why: "Pilot light would work, but it keeps a live replica database running around the clock. With targets measured in days that ongoing cost buys nothing the business asked for." },
        { text: "Run a warm standby in a second Region: a scaled-down but fully working copy of the stack that can scale out.", correct: false,
          why: "Warm standby is built for RTOs of minutes. Running a whole copy of the stack all the time is far more than a two-day RTO needs." },
        { text: "Run the application active-active in two Regions, with Route 53 latency routing sending users to both.", correct: false,
          why: "Multi-site active-active gives near-zero RPO and RTO at roughly double the cost. It is the most expensive option and the targets do not require it." }
      ],
      decider: "<b>24 hours of data loss</b> and <b>two days</b> to recover, with the smallest budget. Loose targets point to the cheapest strategy, backup and restore.",
      takeaway: "Match the strategy to the targets: hours to days means backup and restore; tighter targets buy pilot light, warm standby, then active-active, each costing more.",
      refs: [
        { label: "Disaster Recovery of Workloads on AWS: DR options in the cloud", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html" }
      ]
    },

    {
      id: "m10-q02",
      task: "2.2",
      topic: "DR strategies",
      qualifier: "most cost-effective",
      stem: "<p>The Courtside scheduling service uses Amazon EC2 instances behind an Application Load Balancer and an Amazon Aurora MySQL database in <code>us-east-1</code>. After a Regional failure, the service must lose no more than a few seconds of data and must be serving traffic again within about an hour. Costs in the recovery Region should be kept low while nothing is wrong.</p>" +
        "<p>Which solution meets these requirements MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Use an Aurora global database with a secondary Region, and keep an AMI and a CloudFormation template ready to launch the application tier there when needed.", correct: true,
          why: "This is pilot light: the data, which cannot be rebuilt quickly, replicates continuously with lag typically under a second, while the application tier exists only as an AMI and a template. Launching instances and switching DNS fits comfortably inside an hour, and the only steady cost is the secondary cluster." },
        { text: "Take Aurora snapshots every hour, copy them to the second Region, and restore a cluster from the latest copy after a disaster.", correct: false,
          why: "Hourly snapshots mean up to an hour of lost data, not a few seconds. Snapshot copy is backup and restore, which cannot meet a seconds-level RPO." },
        { text: "Run a full-size copy of the application tier and an Aurora global database secondary in the second Region at all times.", correct: false,
          why: "This would meet the targets, but a full-size running application tier is a hot standby. A one-hour RTO leaves time to launch it, so paying for it every day is not cost-effective." },
        { text: "Enable Multi-AZ on the Aurora cluster and spread the EC2 instances across three Availability Zones in <code>us-east-1</code>.", correct: false,
          why: "Multi-AZ protects against the loss of an Availability Zone, not a Region. If <code>us-east-1</code> fails, every AZ copy fails with it." }
      ],
      decider: "<b>A few seconds of data</b> but <b>about an hour</b> to recover, with low cost while idle. Seconds of RPO demand continuous replication of the data; an hour of RTO lets the compute stay switched off.",
      takeaway: "Pilot light: replicate the data continuously, keep compute as templates and images. It fits tight RPO with a moderate RTO.",
      refs: [
        { label: "Disaster Recovery of Workloads on AWS: DR options in the cloud", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html" },
        { label: "Aurora User Guide: Using Amazon Aurora global databases", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database.html" }
      ]
    },

    {
      id: "m10-q03",
      task: "2.2",
      topic: "DR strategies",
      qualifier: "",
      stem: "<p>Courtside runs a pilot light in <code>eu-west-1</code> for its ticketing application. A test shows that recovery takes 50 minutes, almost all of it spent launching and warming EC2 instances. The business has just tightened the RTO to 10 minutes. The RPO stays at one minute, and the extra spend should be kept modest.</p>" +
        "<p>Which change meets the new requirement?</p>",
      select: 1,
      options: [
        { text: "Move to warm standby: keep a small Auto Scaling group running in <code>eu-west-1</code> and scale it out when failing over.", correct: true,
          why: "Warm standby keeps a fully working but scaled-down copy running, so failover only has to scale out an already healthy fleet and switch traffic. That removes the slow launch step, and a small fleet keeps the extra cost modest." },
        { text: "Move to multi-site active-active, with a full-size fleet serving production traffic in both Regions.", correct: false,
          why: "Active-active would meet the RTO, but it doubles the running fleet. A ten-minute RTO is the warm standby range, so this overspends against the modest-cost constraint." },
        { text: "Copy AMIs to <code>eu-west-1</code> every hour so that the newest image is always ready to launch.", correct: false,
          why: "The images are already there; the time goes on launching and warming instances. Fresher AMIs do not make that step shorter." },
        { text: "Lower the Route 53 record TTL to 60 seconds so that clients move to <code>eu-west-1</code> more quickly.", correct: false,
          why: "DNS is a small part of the 50 minutes. Shortening the TTL saves seconds while the instance launch still takes most of the recovery time." }
      ],
      decider: "<b>Recovery time is spent launching instances</b> and the RTO drops to <b>10 minutes</b>. The fix is to have compute already running, at small scale: warm standby.",
      takeaway: "Pilot light keeps data live and compute off; warm standby keeps compute on at small scale. Move to warm standby when instance launch is what breaks the RTO.",
      refs: [
        { label: "Disaster Recovery of Workloads on AWS: DR options in the cloud", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/disaster-recovery-options-in-the-cloud.html" }
      ]
    },

    {
      id: "m10-q04",
      task: "2.2",
      topic: "DR strategies",
      qualifier: "least operational overhead",
      stem: "<p>Courtside still runs a legacy scoring application on two on-premises Windows servers with a local SQL Server database. The company wants AWS as its disaster recovery site. It needs an RPO of seconds and an RTO of minutes, and it does not want to pay for full-size servers in AWS while nothing is wrong. Nobody can change the application.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Install the AWS Elastic Disaster Recovery agent on both servers and launch recovery instances in AWS when a disaster is declared.", correct: true,
          why: "Elastic Disaster Recovery replicates block-level changes continuously into a low-cost staging area, giving an RPO of seconds. On failover it launches converted, full-size instances in minutes. It needs no application change and you do not pay for full-size servers until you launch them." },
        { text: "Use AWS Application Migration Service to replicate the servers and run a cutover to AWS.", correct: false,
          why: "Application Migration Service uses similar replication, but it is built for a one-time move to AWS, not for keeping a standby ready for repeated failover and failback." },
        { text: "Back up the servers nightly with AWS Backup through AWS Backup gateway and restore them to EC2 after a disaster.", correct: false,
          why: "Nightly backups give an RPO of up to a day, and restoring whole servers takes far longer than minutes. Neither target is met." },
        { text: "Rebuild both servers in AWS by hand, set up SQL Server log shipping, and keep the instances running at full size.", correct: false,
          why: "This could meet the targets, but it means running full-size servers all the time and hand-maintaining replication, which breaks both the cost and the overhead constraints." }
      ],
      decider: "<b>RPO of seconds, RTO of minutes</b> for <b>servers you cannot change</b>, without paying for full-size standby servers. That is Elastic Disaster Recovery's exact job.",
      takeaway: "Elastic Disaster Recovery is for ongoing DR of servers (block-level replication, cheap staging, launch on demand); Application Migration Service is for moving them once.",
      refs: [
        { label: "AWS Elastic Disaster Recovery User Guide: What is Elastic Disaster Recovery?", url: "https://docs.aws.amazon.com/drs/latest/userguide/what-is-drs.html" }
      ]
    },

    {
      id: "m10-q05",
      task: "2.2",
      topic: "DR strategies",
      qualifier: "",
      stem: "<p>Courtside's live-score API must keep accepting writes from users in North America and Europe even if a whole AWS Region fails, with effectively no downtime and no data loss acceptable to the business beyond a second or so. Users in each continent should write to the Region closest to them. Cost is a secondary concern.</p>" +
        "<p>Which combination of components belongs in this design?</p>",
      select: 2,
      options: [
        { text: "Amazon DynamoDB global tables with a replica in a North American Region and a European Region.", correct: true,
          why: "Global tables are multi-active: every replica accepts reads and writes, and changes replicate between Regions, typically within a second. Each continent can write locally and keep writing if the other Region fails." },
        { text: "Amazon Route 53 latency-based routing with health checks on each Regional endpoint.", correct: true,
          why: "Latency routing sends each user to the nearest Region, and health checks remove a failed Region from answers so traffic moves to the healthy one. That gives active-active traffic management." },
        { text: "An Amazon RDS for MySQL cross-Region read replica that is promoted after a failure.", correct: false,
          why: "A read replica accepts no writes until it is promoted, and promotion is a manual or scripted step with downtime. That is active-passive, not writes in both Regions." },
        { text: "Route 53 failover routing with a primary record in North America and a secondary in Europe.", correct: false,
          why: "Failover routing sends all traffic to one primary and uses the other only when it fails. European users would not write to their nearest Region." },
        { text: "AWS Backup with cross-Region copies of the table every hour.", correct: false,
          why: "Hourly copies give an RPO of up to an hour and require a restore. Backups protect against corruption and deletion, not as a live second Region." }
      ],
      decider: "<b>Keep accepting writes</b> in <b>both continents</b>, nearest Region, near-zero RPO and RTO. That is multi-site active-active: a multi-active database plus routing that uses both Regions.",
      takeaway: "Active-active needs a data store that writes in every Region (DynamoDB global tables) and routing that spreads users across Regions (latency or geolocation with health checks).",
      refs: [
        { label: "DynamoDB Developer Guide: Global tables", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GlobalTables.html" },
        { label: "Route 53 Developer Guide: Choosing a routing policy", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy.html" }
      ]
    },

    /* ---------- Availability and RPO/RTO ---------- */

    {
      id: "m10-q06",
      task: "2.2",
      topic: "Availability and RPO/RTO",
      qualifier: "",
      stem: "<p>Courtside's booking database runs on a single Amazon RDS for PostgreSQL instance. Last month an Availability Zone problem took the database down for 40 minutes. The team wants the database to survive the loss of an AZ with automatic failover and no data loss. Reporting load is not a concern.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the instance to a Multi-AZ deployment.", correct: true,
          why: "Multi-AZ keeps a synchronously replicated standby in another AZ. If the primary or its AZ fails, RDS fails over automatically by repointing the endpoint, and because replication is synchronous, committed transactions are not lost." },
        { text: "Create a read replica in another Availability Zone.", correct: false,
          why: "Read replicas use asynchronous replication and do not fail over by themselves; you must promote one. Recent writes can be lost and the switch is not automatic." },
        { text: "Create a cross-Region read replica in <code>us-west-2</code>.", correct: false,
          why: "This addresses a Regional failure, which was not the problem, and still relies on asynchronous replication and a manual promotion." },
        { text: "Enable automated backups with a 35-day retention period.", correct: false,
          why: "Backups allow point-in-time restore, but restoring creates a new instance, which takes time and is not automatic failover." }
      ],
      decider: "<b>Survive the loss of an AZ</b> with <b>automatic failover</b> and <b>no data loss</b>. Synchronous standby plus automatic failover is RDS Multi-AZ.",
      takeaway: "Multi-AZ is for availability (synchronous, automatic failover); read replicas are for read scaling (asynchronous, manual promotion).",
      refs: [
        { label: "RDS User Guide: Multi-AZ DB instance deployments", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZSingleStandby.html" }
      ]
    },

    {
      id: "m10-q07",
      task: "2.2",
      topic: "Availability and RPO/RTO",
      qualifier: "",
      stem: "<p>The Courtside finance team says: \"If the payments system goes down, it must be running again within 15 minutes, and we can accept losing at most the last 5 minutes of transactions.\"</p>" +
        "<p>Which statement correctly describes these targets?</p>",
      select: 1,
      options: [
        { text: "The RTO is 15 minutes and the RPO is 5 minutes.", correct: true,
          why: "Recovery time objective is how long the service may be down before it is restored. Recovery point objective is how much data, measured back in time from the failure, may be lost. Fifteen minutes of downtime and five minutes of lost transactions map exactly." },
        { text: "The RPO is 15 minutes and the RTO is 5 minutes.", correct: false,
          why: "This swaps the two. The time to get back up is the RTO; the window of lost data is the RPO." },
        { text: "Both the RTO and the RPO are 15 minutes, since the stricter target always governs.", correct: false,
          why: "The two are independent measures of different things. Data loss and downtime are set separately and often differ." },
        { text: "The RPO is 5 minutes, and the RTO cannot be set until a DR strategy is chosen.", correct: false,
          why: "Targets come first, from the business; the strategy is chosen to meet them. The 15-minute RTO is already stated." }
      ],
      decider: "<b>Running again within 15 minutes</b> is downtime (RTO); <b>losing at most 5 minutes of transactions</b> is data loss (RPO).",
      takeaway: "RTO = how long down. RPO = how much data lost, measured in time. Replication frequency drives RPO; standby readiness drives RTO.",
      refs: [
        { label: "Disaster Recovery of Workloads on AWS: Business continuity plan (RTO and RPO)", url: "https://docs.aws.amazon.com/whitepapers/latest/disaster-recovery-workloads-on-aws/business-continuity-plan-bcp.html" }
      ]
    },

    {
      id: "m10-q08",
      task: "2.2",
      topic: "Availability and RPO/RTO",
      qualifier: "",
      stem: "<p>Courtside's web tier runs on six EC2 instances in an Auto Scaling group spread over two Availability Zones, behind an Application Load Balancer. Peak load needs six instances. The league wants the site to keep full peak capacity, with no slowdown, even while one AZ is down.</p>" +
        "<p>Which combination of changes meets this requirement?</p>",
      select: 2,
      options: [
        { text: "Spread the Auto Scaling group across three Availability Zones.", correct: true,
          why: "With three AZs, losing one removes only a third of the fleet instead of half, which reduces how much spare capacity you must carry." },
        { text: "Raise the minimum and desired capacity to nine instances, three in each AZ.", correct: true,
          why: "Fault tolerance means the remaining capacity alone must carry peak load. With nine instances over three AZs, losing one AZ still leaves six, the peak requirement, with no wait for scaling." },
        { text: "Rely on Auto Scaling to launch replacement instances in the surviving AZ.", correct: false,
          why: "That restores capacity eventually, which is high availability, but there is a gap while instances launch and warm. The requirement says no slowdown during the outage." },
        { text: "Put the instances in a cluster placement group for faster networking.", correct: false,
          why: "A cluster placement group packs instances close together in one AZ, which increases the blast radius rather than spreading it." },
        { text: "Enable cross-zone load balancing on the Application Load Balancer.", correct: false,
          why: "Cross-zone balancing evens out traffic across healthy targets (and is on by default for ALBs), but it cannot add capacity that is missing." }
      ],
      decider: "<b>Keep full peak capacity, no slowdown, while one AZ is down.</b> That is fault tolerance: provision enough in the surviving AZs before the failure, not after.",
      takeaway: "High availability recovers quickly; fault tolerance needs no recovery. For N+1 at AZ level, size so that the fleet minus one AZ still meets peak; more AZs make this cheaper.",
      refs: [
        { label: "EC2 Auto Scaling User Guide: Availability Zones and Auto Scaling", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-availability-zone-balanced.html" }
      ]
    },

    /* ---------- Replication and backup ---------- */

    {
      id: "m10-q09",
      task: "2.2",
      topic: "Replication and backup",
      qualifier: "least operational overhead",
      stem: "<p>Courtside has EBS volumes, RDS databases, DynamoDB tables, and EFS file systems in three accounts of its AWS Organization. Auditors require daily backups kept for 90 days, with copies stored in a separate backup account and in a second Region. Backups must not be deletable by administrators of the workload accounts.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Use AWS Backup with an organization-wide backup policy whose backup plan copies recovery points to a vault in the backup account and in a second Region.", correct: true,
          why: "AWS Backup covers all four services from one plan, and backup policies in AWS Organizations push that plan to every account. Copy actions can send recovery points across Regions and to a vault in another account, which workload administrators cannot reach." },
        { text: "Write a Lambda function per account that creates snapshots of each resource and copies them to the backup account on a schedule.", correct: false,
          why: "This can work, but you would write and maintain snapshot, copy, sharing, and retention logic for four services in every account. That is the overhead AWS Backup exists to remove." },
        { text: "Use Amazon Data Lifecycle Manager policies in each account to create and copy snapshots.", correct: false,
          why: "Data Lifecycle Manager handles EBS snapshots and EBS-backed AMIs only. It does not back up RDS, DynamoDB, or EFS." },
        { text: "Enable S3 Cross-Region Replication on a bucket and export every resource to it nightly.", correct: false,
          why: "S3 replication only copies S3 objects. Exporting four kinds of resource into a bucket is custom work and is not a restorable backup of each service." }
      ],
      decider: "<b>Four services, three accounts, cross-account and cross-Region copies</b> with least overhead. That is one AWS Backup plan rolled out by an organization backup policy.",
      takeaway: "AWS Backup centralises backups across services, accounts and Regions; snapshots and Data Lifecycle Manager are per-service tools.",
      refs: [
        { label: "AWS Backup Developer Guide: What is AWS Backup?", url: "https://docs.aws.amazon.com/aws-backup/latest/devguide/whatisbackup.html" }
      ]
    },

    {
      id: "m10-q10",
      task: "2.2",
      topic: "Replication and backup",
      qualifier: "",
      stem: "<p>A Courtside developer ran a script that wrongly overwrote player ratings in an Amazon DynamoDB table at 14:05. The mistake was noticed at 14:40. The table has a global table replica in a second Region, and point-in-time recovery (PITR) is enabled.</p>" +
        "<p>What should the team do to get the correct data back?</p>",
      select: 1,
      options: [
        { text: "Restore the table with PITR to a time just before 14:05, into a new table, and then copy the good data back or switch the application to it.", correct: true,
          why: "PITR can restore to any second in its retention window. Restoring to just before the bad write gives clean data. A restore always creates a new table, so the team then copies or repoints." },
        { text: "Fail over the application to the global table replica in the second Region.", correct: false,
          why: "Global tables replicate every write, including bad ones, within about a second. The replica holds the same wrong data. Replication protects against infrastructure failure, not against mistakes." },
        { text: "Restore the most recent on-demand backup into the existing table.", correct: false,
          why: "DynamoDB restores never overwrite an existing table; they create a new one. And an on-demand backup may be hours older than 14:05, losing good writes." },
        { text: "Use DynamoDB Streams to replay the changes in reverse order from 14:40 back to 14:05.", correct: false,
          why: "Streams keep changes for 24 hours and could in theory be used, but you would have to write and test custom undo logic under pressure. PITR is the built-in tool for this." }
      ],
      decider: "<b>Wrongly overwrote</b> data, with a <b>global table replica</b> available. Replicas copy the error too; only a point-in-time restore gets you back before it.",
      takeaway: "Replication protects against losing infrastructure; backups and PITR protect against losing correctness. You need both.",
      refs: [
        { label: "DynamoDB Developer Guide: Point-in-time recovery", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Point-in-time-recovery.html" }
      ]
    },

    {
      id: "m10-q11",
      task: "2.2",
      topic: "Replication and backup",
      qualifier: "",
      stem: "<p>Courtside stores match videos in an S3 bucket in <code>us-east-1</code>. For disaster recovery, the team wants new and changed objects to appear automatically in a bucket in <code>us-west-2</code>, owned by a separate DR account. Most objects should replicate within 15 minutes, and the team wants a predictable, measurable replication time.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Configure S3 Cross-Region Replication from the source bucket to the bucket in the DR account, with versioning on both buckets.", correct: true,
          why: "Cross-Region Replication copies new objects asynchronously to a bucket in another Region, and the destination can be in another account. Versioning must be enabled on both buckets." },
        { text: "Enable S3 Replication Time Control on the replication rule.", correct: true,
          why: "Replication Time Control is designed to replicate 99.99 percent of objects within 15 minutes, is backed by an SLA (99.9 percent within 15 minutes), and adds replication metrics and events, so the team can measure it." },
        { text: "Enable S3 Transfer Acceleration on the destination bucket.", correct: false,
          why: "Transfer Acceleration speeds client uploads over long distances through edge locations. It does nothing for replication between buckets." },
        { text: "Run an AWS DataSync task every 15 minutes between the two buckets.", correct: false,
          why: "DataSync can copy between buckets, but scheduled batch copies give no per-object guarantee and add a job to run and monitor. Replication rules do this natively." },
        { text: "Enable S3 Same-Region Replication to a second bucket in <code>us-east-1</code>.", correct: false,
          why: "Same-Region Replication keeps both copies in the Region that might fail, so it does not serve disaster recovery." }
      ],
      decider: "<b>Another Region, another account</b>, and a <b>predictable 15-minute</b> replication time. Cross-Region Replication plus Replication Time Control.",
      takeaway: "CRR copies objects to another Region (and account); add Replication Time Control when the question asks for a guaranteed or measurable replication time.",
      refs: [
        { label: "S3 User Guide: Replicating objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/replication.html" }
      ]
    },

    {
      id: "m10-q12",
      task: "2.2",
      topic: "Replication and backup",
      qualifier: "",
      stem: "<p>Courtside's compliance officer worries that a compromised administrator account could delete every backup at once. Backups are taken with AWS Backup. The officer wants recovery points that nobody, including the root user, can delete or shorten before their retention period ends.</p>" +
        "<p>Which solution meets this requirement?</p>",
      select: 1,
      options: [
        { text: "Apply AWS Backup Vault Lock in compliance mode to the backup vault.", correct: true,
          why: "Vault Lock enforces a write-once, read-many policy on a vault. Once the compliance-mode lock's grace period ends, the lock cannot be removed or changed by anyone, including the root user, so recovery points stay until their retention expires." },
        { text: "Attach a vault access policy that denies <code>backup:DeleteRecoveryPoint</code> to all principals.", correct: false,
          why: "An access policy helps, but an administrator with enough permissions can edit or remove the policy itself, so it does not stop a compromised admin." },
        { text: "Require MFA for all IAM users who can call AWS Backup APIs.", correct: false,
          why: "MFA makes stealing access harder, but a compromised admin session still has delete rights. The requirement is that nobody can delete." },
        { text: "Enable S3 Object Lock on the bucket that stores the backups.", correct: false,
          why: "AWS Backup stores recovery points in backup vaults, not in a customer S3 bucket you can lock. The matching control on a vault is Vault Lock." }
      ],
      decider: "<b>Nobody, including the root user</b>, can delete before retention ends. That is immutability, which for AWS Backup means Vault Lock in compliance mode.",
      takeaway: "Policies can be edited by admins; locks in compliance mode cannot. For ransomware-proof backups, use Backup Vault Lock (and cross-account copies).",
      refs: [
        { label: "AWS Backup Developer Guide: AWS Backup Vault Lock", url: "https://docs.aws.amazon.com/aws-backup/latest/devguide/vault-lock.html" }
      ]
    },

    /* ---------- Failover ---------- */

    {
      id: "m10-q13",
      task: "2.2",
      topic: "Failover",
      qualifier: "",
      stem: "<p>Courtside runs a warm standby of its web application in <code>us-west-2</code>. The primary stack in <code>us-east-1</code> sits behind an Application Load Balancer. The team wants traffic to move to <code>us-west-2</code> automatically when the primary application stops responding, and back again when it recovers.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create Route 53 failover records for both Regions, with a health check on the primary endpoint.", correct: true,
          why: "Failover routing answers with the primary record while its health check passes and with the secondary when it fails. When the primary is healthy again, answers return to it automatically." },
        { text: "Create Route 53 weighted records for both Regions with weights of 100 and 0, and change the weights during an outage.", correct: false,
          why: "Changing weights by hand is a manual failover. The requirement is automatic movement based on health." },
        { text: "Use Route 53 simple routing with both load balancers' addresses in one record.", correct: false,
          why: "Simple routing cannot use health checks, so clients would keep receiving the address of the failed Region." },
        { text: "Register the <code>us-west-2</code> instances as targets of the <code>us-east-1</code> Application Load Balancer.", correct: false,
          why: "An ALB is a Regional resource. If <code>us-east-1</code> fails, the load balancer fails with it, so it cannot move traffic away." }
      ],
      decider: "<b>Automatically</b> move to a standby Region when the primary <b>stops responding</b>. Route 53 failover routing driven by a health check.",
      takeaway: "Active-passive across Regions: Route 53 failover routing plus health checks. Load balancers are Regional and cannot fail over a Region.",
      refs: [
        { label: "Route 53 Developer Guide: Configuring DNS failover", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/dns-failover-configuring.html" }
      ]
    },

    {
      id: "m10-q14",
      task: "2.2",
      topic: "Failover",
      qualifier: "",
      stem: "<p>Courtside's referee app is used on stadium devices that resolve DNS once at startup and cache the answer for hours, ignoring TTLs. The app talks to a TCP service on Network Load Balancers in two Regions. During a Regional failure the devices must reach the healthy Region within a minute without restarting.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Put AWS Global Accelerator in front of both Network Load Balancers and have the devices use its static anycast IP addresses.", correct: true,
          why: "Global Accelerator gives fixed anycast IP addresses that never change. It health-checks its endpoints and moves traffic between Regions inside the AWS network, so failover does not depend on clients refreshing DNS." },
        { text: "Use Route 53 failover routing with a 30-second TTL and health checks on both NLBs.", correct: false,
          why: "This is right for well-behaved clients, but these devices ignore TTLs and cache for hours, so they would keep connecting to the failed Region." },
        { text: "Put Amazon CloudFront in front of both Network Load Balancers with an origin group for failover.", correct: false,
          why: "CloudFront serves HTTP and HTTPS. This is a raw TCP service, and CloudFront origin failover applies to HTTP responses." },
        { text: "Assign Elastic IP addresses to the NLBs and move them to the other Region during an outage.", correct: false,
          why: "Elastic IP addresses are Regional and cannot move between Regions." }
      ],
      decider: "Devices cache DNS, <b>ignoring TTLs</b>, and use a <b>TCP service</b>. Any DNS-based failover is blocked, so you need fixed IPs whose traffic AWS steers: Global Accelerator.",
      takeaway: "DNS failover depends on clients honouring TTLs. When they do not, or when you need static IPs and fast non-HTTP failover, use Global Accelerator.",
      refs: [
        { label: "Global Accelerator Developer Guide: What is AWS Global Accelerator?", url: "https://docs.aws.amazon.com/global-accelerator/latest/dg/what-is-global-accelerator.html" }
      ]
    },

    {
      id: "m10-q15",
      task: "2.2",
      topic: "Failover",
      qualifier: "",
      stem: "<p>Courtside's DR runbook was tested in <code>eu-west-1</code>. The CloudFormation stacks deployed, but the Auto Scaling group could launch only 20 of the 80 instances it needed, and the test failed its RTO. The same template works in the primary Region.</p>" +
        "<p>Which two actions should the team take so that this cap is removed and gaps like it are caught before a real disaster?</p>",
      select: 2,
      options: [
        { text: "Request Service Quotas increases in <code>eu-west-1</code> to match the primary Region, ahead of time.", correct: true,
          why: "Quotas are set per account and per Region. A standby Region usually starts with default limits, and a quota request during a disaster may take too long. Raising them in advance removes the cap." },
        { text: "Run regular DR tests at full production scale in the standby Region.", correct: true,
          why: "Testing does not raise the limit, but only a full-scale test reveals quota, capacity, and dependency gaps before they matter. That is how this gap was found, and it should become routine." },
        { text: "Copy the latest AMIs to <code>eu-west-1</code> before each test.", correct: false,
          why: "The instances that did launch used the AMI correctly. Missing images would cause launch errors for every instance, not a cap at 20." },
        { text: "Switch the CloudFormation template to a StackSet so that it deploys to both Regions.", correct: false,
          why: "StackSets help keep Regions in sync, but the stack already deployed. The cap is an account limit, which no template change lifts." },
        { text: "Turn on instance scale-in protection for the Auto Scaling group.", correct: false,
          why: "Scale-in protection only stops the group from terminating protected instances when it scales in; it does nothing to let the group launch more instances." }
      ],
      decider: "The template works in one Region but stops at <b>20 of 80 instances</b> in the other. That points to a per-Region quota, which you raise in advance and catch by testing.",
      takeaway: "Service quotas are per Region. Raise them in the standby Region before you need them, and test DR at full scale.",
      refs: [
        { label: "Service Quotas User Guide: What is Service Quotas?", url: "https://docs.aws.amazon.com/servicequotas/latest/userguide/intro.html" }
      ]
    },

    {
      id: "m10-q16",
      task: "2.2",
      topic: "Failover",
      qualifier: "",
      stem: "<p>Courtside's Aurora PostgreSQL cluster has a writer and two Aurora Replicas in different Availability Zones. The application uses the cluster endpoint for writes. The team wants to know what happens if the writer instance fails.</p>" +
        "<p>What will happen?</p>",
      select: 1,
      options: [
        { text: "Aurora promotes one of the Aurora Replicas to writer and repoints the cluster endpoint to it, usually within about a minute or less.", correct: true,
          why: "Aurora Replicas share the cluster's storage volume, so promotion needs no data copy. Aurora picks a replica by failover priority, promotes it, and flips the cluster endpoint, so the application reconnects to the same name." },
        { text: "Aurora restores a new writer from the latest automated backup and repoints the cluster endpoint.", correct: false,
          why: "A restore happens only when there are no replicas to promote, and even then Aurora recreates the instance on the existing storage rather than from a backup." },
        { text: "Nothing happens automatically; an administrator must promote a replica to a standalone cluster.", correct: false,
          why: "That describes RDS read replicas (and Aurora cross-Region replicas). Within one Aurora cluster, failover to a replica is automatic." },
        { text: "The application must switch its connection string to the reader endpoint to keep writing.", correct: false,
          why: "The reader endpoint is for reads. After failover the cluster endpoint already points to the new writer, so no change is needed." }
      ],
      decider: "<b>Aurora Replicas</b> in the same cluster and the <b>cluster endpoint</b>. Replicas share storage and are failover targets, and the endpoint follows the writer.",
      takeaway: "In Aurora, replicas double as failover targets and the cluster endpoint follows the writer. Always connect through endpoints, never instance addresses.",
      refs: [
        { label: "Aurora User Guide: High availability for Amazon Aurora", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html" }
      ]
    },

    /* ---------- Observability ---------- */

    {
      id: "m10-q17",
      task: "2.2",
      topic: "Observability",
      qualifier: "",
      stem: "<p>Courtside's on-call engineers receive dozens of pages when one dependency fails, because separate CloudWatch alarms on CPU, latency, 5xx errors, and queue depth all fire together. The team wants a single page only when high latency and high error rates occur at the same time, while keeping the individual alarms for dashboards.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create a CloudWatch composite alarm that combines the latency and error alarms with AND, and send notifications only from the composite alarm.", correct: true,
          why: "Composite alarms evaluate a rule over other alarms' states. Paging only on the composite cuts the noise, and the underlying alarms keep their state for dashboards without notifying anyone." },
        { text: "Raise the thresholds on every alarm so that fewer of them fire.", correct: false,
          why: "Higher thresholds hide real problems and still do not express the condition that both symptoms occur together." },
        { text: "Send all alarms to an SNS topic with a Lambda function that de-duplicates pages.", correct: false,
          why: "This can work, but it is custom code to write and run. A composite alarm expresses the AND rule natively." },
        { text: "Use AWS X-Ray to group the alarms by trace.", correct: false,
          why: "X-Ray traces requests through services to find where latency comes from. It does not combine or suppress CloudWatch alarms." }
      ],
      decider: "<b>One page only when latency and errors are high together</b>, keeping the individual alarms. That is a composite alarm with an AND rule.",
      takeaway: "Composite alarms combine alarm states with AND, OR and NOT to cut alarm noise; alert on the composite, keep the parts for visibility.",
      refs: [
        { label: "CloudWatch User Guide: Creating a composite alarm", url: "https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/Create_Composite_Alarm.html" }
      ]
    },

    {
      id: "m10-q18",
      task: "2.2",
      topic: "Observability",
      qualifier: "",
      stem: "<p>Courtside's check-in flow passes through API Gateway, three Lambda functions, an SQS queue, and DynamoDB. Users report that check-in is sometimes slow, but CloudWatch metrics for each service look normal on average. The team needs to see, for individual slow requests, which hop added the delay. Separately, the auditors want to know who changed the DynamoDB table's capacity settings last week.</p>" +
        "<p>Which combination of services should the team use?</p>",
      select: 2,
      options: [
        { text: "AWS X-Ray, with tracing enabled on API Gateway and the Lambda functions.", correct: true,
          why: "X-Ray follows each request across services and shows a timeline of segments, so the team can open a slow trace and see which hop took the time. Per-service averages cannot show this." },
        { text: "AWS CloudTrail, to look up the <code>UpdateTable</code> API call and the identity that made it.", correct: true,
          why: "CloudTrail records API calls to AWS services with who, when, and from where. A change to table capacity is an <code>UpdateTable</code> call, which CloudTrail logs." },
        { text: "CloudWatch Logs Insights queries over the Lambda logs to answer the auditors.", correct: false,
          why: "Lambda logs show what the functions printed, not who called the DynamoDB control-plane API. That record is in CloudTrail." },
        { text: "AWS Config to trace the slow requests across services.", correct: false,
          why: "Config records resource configuration over time. It does not see individual requests or their latency." },
        { text: "CloudWatch detailed monitoring on each service for one-minute metrics.", correct: false,
          why: "Finer metrics are still aggregates per service. They cannot link the hops of one request together." }
      ],
      decider: "<b>Which hop added the delay</b> for <b>individual requests</b> is tracing (X-Ray). <b>Who changed</b> a setting is API audit (CloudTrail).",
      takeaway: "CloudWatch = metrics, logs, alarms. X-Ray = per-request path and latency. CloudTrail = who called which API. Config = what a resource looked like over time.",
      refs: [
        { label: "X-Ray Developer Guide: What is AWS X-Ray?", url: "https://docs.aws.amazon.com/xray/latest/devguide/aws-xray.html" },
        { label: "CloudTrail User Guide: What is AWS CloudTrail?", url: "https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-user-guide.html" }
      ]
    },

    /* ---------- Decoupling and legacy ---------- */

    {
      id: "m10-q19",
      task: "2.2",
      topic: "Decoupling and legacy",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's legacy registration application runs on EC2 and writes directly to an Amazon RDS for MySQL Multi-AZ database. During sign-up surges, thousands of short-lived connections exhaust the database's connection limit, and after a Multi-AZ failover the application takes several minutes to reconnect. The team cannot change the application code, only its configuration.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Put Amazon RDS Proxy in front of the database and point the application's connection string at the proxy endpoint.", correct: true,
          why: "RDS Proxy pools and reuses connections, so surges do not exhaust the database. During a failover it holds client connections and routes to the new primary, which shortens the reconnection time. Only the endpoint in the configuration changes." },
        { text: "Add an Amazon SQS queue between the application and the database to buffer the writes.", correct: false,
          why: "A queue is a strong decoupling pattern, but the application would need new code to send messages and a consumer would need to be written. That breaks the no-code-change constraint." },
        { text: "Add read replicas and send the sign-up traffic to them.", correct: false,
          why: "Sign-ups are writes, which read replicas cannot accept. Replicas also do not shorten failover reconnection." },
        { text: "Move the database to a larger instance class to raise <code>max_connections</code>.", correct: false,
          why: "This postpones the connection problem at a higher cost and does nothing for slow reconnection after failover." }
      ],
      decider: "<b>Exhausted connections</b>, <b>slow reconnect after failover</b>, and <b>configuration changes only</b>. RDS Proxy fixes both with one endpoint change.",
      takeaway: "To harden a legacy database tier without code changes, put RDS Proxy in front: connection pooling plus faster failover.",
      refs: [
        { label: "RDS User Guide: Amazon RDS Proxy", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy.html" }
      ]
    },

    {
      id: "m10-q20",
      task: "2.2",
      topic: "Decoupling and legacy",
      qualifier: "",
      stem: "<p>Courtside's results service receives match results from scoring devices over HTTPS and immediately calls a partner's ranking API, which is slow and sometimes down for minutes. When the partner is down, results are lost and the devices see errors. The team is rewriting this part of the service and wants results to be accepted even while the partner is unavailable, and processed once it recovers.</p>" +
        "<p>Which combination of changes meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Have the service write each result to an Amazon SQS queue and return success to the device straight away.", correct: true,
          why: "The queue decouples accepting a result from sending it on. Devices get a quick success, and messages wait durably while the partner is down." },
        { text: "Have a separate consumer read from the queue and call the partner API, with a dead-letter queue for messages that keep failing.", correct: true,
          why: "The consumer retries at its own pace, so a partner outage only builds a backlog. A dead-letter queue catches messages that fail repeatedly so they can be inspected without blocking the rest." },
        { text: "Increase the timeout on the call to the partner API to five minutes.", correct: false,
          why: "Longer timeouts keep devices waiting and still fail when the outage runs longer. The coupling stays." },
        { text: "Put the service in an Auto Scaling group with more instances.", correct: false,
          why: "More instances do not help when the bottleneck is an external dependency that is down; every instance fails the same way." },
        { text: "Use Route 53 failover routing to send devices to a second Region when the partner is down.", correct: false,
          why: "The failing component is the partner, not your Region. A second Region would call the same partner and fail in the same way." }
      ],
      decider: "<b>Accept results while the partner is unavailable</b> and <b>process them once it recovers</b>. That is a buffer between producer and consumer: a queue with a retrying consumer.",
      takeaway: "Loose coupling with SQS turns a dependency outage into a backlog instead of an error; add a dead-letter queue for messages that never succeed.",
      refs: [
        { label: "SQS Developer Guide: What is Amazon SQS?", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html" }
      ]
    }

  ]
};
