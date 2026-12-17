/* Module 12 question bank: Cost optimization and migration.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m12"] = {
  title: "Cost optimization and migration",
  questions: [

    /* ---------- Data transfer ---------- */

    {
      id: "m12-q01",
      task: "4.4",
      topic: "Data transfer",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's stats pipeline runs on EC2 instances in private subnets. Every night the instances read several terabytes of game logs from an S3 bucket in the same Region. The traffic goes out through a NAT gateway, and the NAT gateway's data processing charge is now the largest line on the bill.</p>" +
        "<p>Which solution reduces this cost the most?</p>",
      select: 1,
      options: [
        { text: "Add an S3 gateway endpoint to the VPC and add its route to the private subnets' route tables.", correct: true,
          why: "A gateway endpoint for S3 has no hourly charge and no per-GB processing charge. Once its prefix-list route is in the private route tables, S3 traffic stops going through the NAT gateway, so the processing charge for it disappears." },
        { text: "Add an S3 interface endpoint (AWS PrivateLink) to the VPC and point the pipeline at its DNS name.", correct: false,
          why: "This also takes S3 traffic off the NAT gateway, but interface endpoints bill per hour per AZ and per GB processed. For terabytes a night that is a real cost the free gateway endpoint does not have. Interface endpoints for S3 earn their place when on-premises clients need private access." },
        { text: "Replace the NAT gateway with a NAT instance running on a small EC2 instance type.", correct: false,
          why: "A NAT instance has no per-GB processing fee, but it becomes a throughput bottleneck and a single point of failure you must patch and scale. It treats the symptom; the traffic does not need to leave the VPC through NAT at all." },
        { text: "Enable S3 Transfer Acceleration on the bucket and use the accelerate endpoint in the pipeline.", correct: false,
          why: "Transfer Acceleration speeds up long-distance uploads through edge locations and adds a per-GB fee. The traffic would still go through the NAT gateway, so the cost goes up, not down." }
      ],
      decider: "<b>Private subnets, same-Region S3, NAT processing charge</b>. S3 (and DynamoDB) traffic can use a free gateway endpoint instead of NAT.",
      takeaway: "Private subnet to S3 or DynamoDB: gateway endpoint, free, and it removes NAT processing charges for that traffic.",
      refs: [
        { label: "AWS PrivateLink: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }
      ]
    },

    {
      id: "m12-q02",
      task: "4.4",
      topic: "Data transfer",
      qualifier: "",
      stem: "<p>Two Courtside services run on EC2 instances in the same Availability Zone and exchange large volumes of data. A cost review shows inter-instance data transfer charges. The services find each other through DNS names that resolve to the instances' Elastic IP addresses.</p>" +
        "<p>What should a solutions architect change to remove these charges while keeping both services in the same AZ?</p>",
      select: 1,
      options: [
        { text: "Make the services connect to each other's private IPv4 addresses, for example through private DNS names.", correct: true,
          why: "Traffic between instances in the same AZ is free only when it uses private IP addresses. Traffic addressed to a public or Elastic IP is charged as if it left and came back, even when both instances sit in the same AZ." },
        { text: "Move the two services into separate Availability Zones so the traffic is spread across AZs.", correct: false,
          why: "Cross-AZ traffic is charged in each direction. This adds resilience but makes the transfer bill worse, not better." },
        { text: "Put the two instances in a cluster placement group.", correct: false,
          why: "A cluster placement group lowers latency and raises throughput between instances. It does not change how data transfer is priced, and the public-IP addressing would still be charged." },
        { text: "Put an internal Application Load Balancer between the two services.", correct: false,
          why: "An internal ALB would use private addresses, but it adds hourly and LCU charges for traffic that needs no load balancing. The cheaper fix is to address the instances privately." }
      ],
      decider: "<b>Same AZ, resolve to Elastic IP addresses</b>. The AZ is right; the addressing is what makes the traffic billable.",
      takeaway: "Same AZ over private IP: free. Same AZ over public or Elastic IP: charged. Cross-AZ: charged both ways.",
      refs: [
        { label: "Amazon EC2 User Guide: Elastic IP addresses", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/elastic-ip-addresses-eip.html" }
      ]
    },

    /* ---------- Purchasing options ---------- */

    {
      id: "m12-q03",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Courtside runs a steady fleet of EC2 instances around the clock. Over the next year the team will move some services to AWS Fargate and others to AWS Lambda, and it may change instance families and Regions as it goes. Total compute spend is expected to stay roughly level.</p>" +
        "<p>Which purchasing option gives the largest discount while covering all of these changes?</p>",
      select: 1,
      options: [
        { text: "A Compute Savings Plan with a one-year term.", correct: true,
          why: "A Compute Savings Plan commits to a dollar amount of compute per hour and applies automatically across EC2 instance families, sizes, Regions and operating systems, and also to Fargate and Lambda. The spend commitment survives every change the team plans." },
        { text: "An EC2 Instance Savings Plan for the current instance family.", correct: false,
          why: "An EC2 Instance Savings Plan gives a deeper discount but is locked to one instance family in one Region and does not cover Fargate or Lambda. As workloads move, the commitment would go unused." },
        { text: "Standard Reserved Instances for the current instance types.", correct: false,
          why: "Standard RIs are tied to instance attributes and cover EC2 only. They cannot follow the move to Fargate or Lambda, and they cannot be exchanged for other families." },
        { text: "Convertible Reserved Instances that can be exchanged later.", correct: false,
          why: "Convertible RIs can be exchanged for other EC2 instance configurations, but they still cover only EC2. Fargate and Lambda usage would get no discount." }
      ],
      decider: "<b>Move to Fargate and Lambda, change families and Regions</b>. Only a Compute Savings Plan spans EC2, Fargate and Lambda.",
      takeaway: "Flexibility across services, families or Regions: Compute Savings Plan. One family in one Region for sure: EC2 Instance Savings Plan.",
      refs: [
        { label: "Savings Plans User Guide: What are Savings Plans?", url: "https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html" }
      ]
    },

    {
      id: "m12-q04",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Courtside runs a season simulation as a batch job on a few hundred vCPUs. The job writes checkpoints to S3 and can resume after an instance is lost. Results are needed within three days, and the job can run on many different instance types.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run the job on Spot Instances from several instance types, using a price-capacity-optimized allocation strategy.", correct: true,
          why: "The work is interruptible, checkpointed, flexible on instance type and has a loose deadline: the exact profile Spot is built for. Diversifying across instance types and letting the allocation strategy pick deep capacity pools lowers interruptions." },
        { text: "Buy one-year Standard Reserved Instances for the instance type the job uses.", correct: false,
          why: "Reserved Instances pay off for steady, always-on usage. A batch job that runs for a few days would leave the reservation idle for most of the year." },
        { text: "Run the job on On-Demand Instances with an On-Demand Capacity Reservation.", correct: false,
          why: "A Capacity Reservation guarantees capacity and is billed whether used or not, with no discount on its own. The job tolerates interruption, so paying full price for guaranteed capacity is the costly choice." },
        { text: "Run the job on Dedicated Hosts so that capacity is held for the simulation.", correct: false,
          why: "Dedicated Hosts exist for licensing and compliance needs that require a physical server. They are among the most expensive ways to run EC2 and solve no problem in this scenario." }
      ],
      decider: "<b>Checkpoints, can resume, many instance types, three-day window</b>. Interruptible and flexible means Spot.",
      takeaway: "Fault-tolerant, flexible, deadline-tolerant work goes on Spot, spread over many instance types.",
      refs: [
        { label: "Amazon EC2 User Guide: Spot Instances", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html" }
      ]
    },

    {
      id: "m12-q05",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Once a year, before the league draft, Courtside runs a ranking job that takes about six hours on a single large EC2 instance. The job keeps all state in memory and cannot be restarted midway; if it stops, the draft is delayed. Nothing else runs on this instance type during the year.</p>" +
        "<p>Which purchasing option meets these requirements?</p>",
      select: 1,
      options: [
        { text: "On-Demand Instances for the six-hour run.", correct: true,
          why: "Six hours a year is far too little usage to repay any commitment, and the job cannot survive an interruption. On-Demand has no commitment and is never reclaimed, so it is both the safe and the cheapest choice." },
        { text: "Spot Instances, since the job runs only once a year.", correct: false,
          why: "Spot is cheapest per hour, but an instance can be reclaimed with a two-minute warning. A job that cannot restart and blocks the draft cannot take that risk." },
        { text: "A one-year Standard Reserved Instance for the instance type.", correct: false,
          why: "A one-year RI bills for every hour of the year. Paying for 8,760 hours to use six is far more expensive than On-Demand." },
        { text: "A one-year Compute Savings Plan sized for the instance.", correct: false,
          why: "A Savings Plan commits to hourly spend for the whole term. Nothing else would use the commitment, so most of it would be wasted." }
      ],
      decider: "<b>Once a year, cannot be restarted</b>. Too short for a commitment, too fragile for Spot.",
      takeaway: "Short, rare, uninterruptible work: On-Demand. Commitments need steady usage; Spot needs tolerance for interruption.",
      refs: [
        { label: "Amazon EC2 User Guide: Instance purchasing options", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/instance-purchasing-options.html" }
      ]
    },

    /* ---------- Right-sizing and storage ---------- */

    {
      id: "m12-q06",
      task: "4.2",
      topic: "Right-sizing and storage",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's finance lead suspects that many EC2 instances, Auto Scaling groups and EBS volumes across the organization are larger than they need to be. The team wants specific recommendations, such as a smaller instance type for each instance, based on observed utilization history.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Opt in to AWS Compute Optimizer for the organization and review its recommendations.", correct: true,
          why: "Compute Optimizer analyses CloudWatch utilization history with machine learning and recommends specific instance types, Auto Scaling group configurations and EBS volume settings, with projected savings and risk. It can be enabled for all accounts in an organization." },
        { text: "Run the AWS Trusted Advisor cost optimization checks.", correct: false,
          why: "Trusted Advisor's classic cost checks flag broad cases such as low-utilization or idle instances and unassociated Elastic IPs. Its newer right-sizing checks only repeat findings from Compute Optimizer (through Cost Optimization Hub), which you must opt in to anyway, so Compute Optimizer is the direct source of these recommendations." },
        { text: "Use AWS Cost Explorer to group EC2 cost by instance type.", correct: false,
          why: "Cost Explorer shows where the money goes but not whether each resource is over-provisioned. It cannot tell you which smaller type would still fit the workload." },
        { text: "Build CloudWatch dashboards of CPU utilization for every instance and review them monthly.", correct: false,
          why: "This shows the raw data but leaves the analysis to people, which is the operational overhead the team wants to avoid. Compute Optimizer does this analysis for you." }
      ],
      decider: "<b>Specific recommendations from utilization history</b> for instances, Auto Scaling groups and EBS volumes: that is Compute Optimizer's job.",
      takeaway: "Right-sizing recommendations: Compute Optimizer. Broad best-practice checks: Trusted Advisor. Where the money went: Cost Explorer.",
      refs: [
        { label: "AWS Compute Optimizer User Guide: What is Compute Optimizer?", url: "https://docs.aws.amazon.com/compute-optimizer/latest/ug/what-is-compute-optimizer.html" }
      ]
    },

    {
      id: "m12-q07",
      task: "4.1",
      topic: "Right-sizing and storage",
      qualifier: "most cost-effective",
      stem: "<p>Courtside stores game highlight videos in S3 Standard. Most clips are watched heavily for a few days and then rarely, but old clips go viral again without warning when a player becomes famous. Clips are several hundred megabytes each, and viewers expect them to start playing immediately.</p>" +
        "<p>Which storage approach meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Store the clips in S3 Intelligent-Tiering.", correct: true,
          why: "Intelligent-Tiering moves each object between access tiers based on its own access pattern and moves it back to the frequent tier when it is read again, with no retrieval fees. That fits unpredictable access. The per-object monitoring fee is negligible for large objects." },
        { text: "Use a lifecycle rule to move clips to S3 Standard-IA after 30 days.", correct: false,
          why: "Standard-IA charges per GB retrieved. A clip that goes viral again would be read heavily from an infrequent-access class and pay retrieval fees on every read, and a lifecycle rule never moves it back." },
        { text: "Use a lifecycle rule to move clips to S3 Glacier Flexible Retrieval after 30 days.", correct: false,
          why: "Glacier Flexible Retrieval objects must be restored before they can be read, which takes minutes to hours. Viewers expect immediate playback." },
        { text: "Store the clips in S3 One Zone-IA from the start.", correct: false,
          why: "One Zone-IA lowers storage price but keeps data in one AZ and still charges retrieval fees. It suits re-creatable data with infrequent access, not media that is hot for its first days." }
      ],
      decider: "<b>Go viral again without warning</b>. Unknown or changing access patterns point to Intelligent-Tiering.",
      takeaway: "Predictable ageing: lifecycle rules. Unpredictable access: Intelligent-Tiering.",
      refs: [
        { label: "Amazon S3 User Guide: S3 Intelligent-Tiering", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/intelligent-tiering.html" }
      ]
    },

    {
      id: "m12-q08",
      task: "4.1",
      topic: "Right-sizing and storage",
      qualifier: "most cost-effective",
      stem: "<p>Courtside writes millions of small JSON audit records to S3 every day; most are a few kilobytes. Records are queried during the first 30 days and then never again, except for a regulator's audit, which comes with at least a week of notice. Records must be kept for seven years.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Batch each day's records into larger objects in S3 Standard and add a lifecycle rule that transitions them to S3 Glacier Deep Archive after 30 days.", correct: true,
          why: "The access pattern is known: hot for 30 days, then effectively cold for years, with days of notice before any read. Deep Archive is the cheapest storage class, and its hours-long retrieval fits a week of notice. Batching matters: lifecycle transitions are charged per object, Deep Archive adds about 40 KB of billed metadata per object, and since September 2024 lifecycle rules by default do not transition objects smaller than 128 KB at all." },
        { text: "Upload the records to S3 Intelligent-Tiering from the start so that S3 moves them to cheaper tiers automatically.", correct: false,
          why: "Intelligent-Tiering pays off when access is unpredictable. Here it is predictable, and objects smaller than 128 KB are not moved to cheaper tiers at all, so tiny records would stay at the frequent-access price for seven years." },
        { text: "Keep each record as its own object in S3 Standard and add a lifecycle rule that transitions them to S3 Standard-IA after 30 days.", correct: false,
          why: "Standard-IA bills each object as at least 128 KB, so tiny records cost more there than in Standard. It is also much more expensive than an archive class for data that is never read." },
        { text: "Keep each record as its own object in S3 Standard and add a lifecycle rule that transitions them to S3 Glacier Instant Retrieval after 30 days.", correct: false,
          why: "Glacier Instant Retrieval gives millisecond reads for rarely accessed data. Nobody needs millisecond reads here, so this pays for speed the regulator's week of notice makes unnecessary, and it also bills each object as at least 128 KB." }
      ],
      decider: "<b>Never read after 30 days, a week of notice</b>. A known pattern with no need for fast reads points to a lifecycle rule into the deepest archive.",
      takeaway: "When access is predictable and reads can wait hours, transition to Glacier Deep Archive. Watch the 128 KB rules for small objects: batch them first.",
      refs: [
        { label: "Amazon S3 User Guide: Managing the lifecycle of objects", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/object-lifecycle-mgmt.html" },
        { label: "Amazon S3 User Guide: Storage classes", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/storage-class-intro.html" }
      ]
    },

    {
      id: "m12-q09",
      task: "4.1",
      topic: "Right-sizing and storage",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's game database runs on EC2 with gp2 EBS volumes. To get enough IOPS, the team provisioned 2 TB volumes even though the data takes up only 300 GB. Throughput and latency are fine today.</p>" +
        "<p>Which change lowers storage cost while keeping the same performance?</p>",
      select: 1,
      options: [
        { text: "Move the data to smaller gp3 volumes and provision the needed IOPS and throughput separately.", correct: true,
          why: "On gp2, IOPS scale with volume size, which is why the volumes were oversized. On gp3, IOPS and throughput are set independently of size, and the per-GB price is lower. A volume sized for the data plus the IOPS it needs costs far less." },
        { text: "Change the volumes to io2 Block Express.", correct: false,
          why: "io2 also decouples IOPS from size, but it is priced for mission-critical, very high-IOPS workloads and charges per provisioned IOPS. For performance that gp3 can already deliver it costs more." },
        { text: "Change the volumes to st1 Throughput Optimized HDD.", correct: false,
          why: "st1 is cheap and good for large sequential reads, but it delivers poor random IOPS. A database that needs IOPS would slow down badly." },
        { text: "Move the database to the instance store of a storage-optimized instance.", correct: false,
          why: "Instance store is fast and included in the instance price, but data is lost when the instance stops or fails. That is not acceptable for a primary database." }
      ],
      decider: "<b>Oversized gp2 volumes just to get IOPS</b>. gp3 separates IOPS from capacity.",
      takeaway: "gp2 ties IOPS to size; gp3 sets them separately and costs less per GB. Moving gp2 to gp3 is the default EBS saving.",
      refs: [
        { label: "Amazon EBS User Guide: General Purpose SSD volumes", url: "https://docs.aws.amazon.com/ebs/latest/userguide/general-purpose.html" }
      ]
    },

    /* ---------- Databases ---------- */

    {
      id: "m12-q10",
      task: "4.3",
      topic: "Databases",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's analysts use an Amazon Aurora MySQL cluster for ad hoc reports. Usage is spiky and unpredictable: idle for most of the day, then heavy bursts when a coach asks for a report. The cluster runs on a large provisioned instance sized for the bursts.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the cluster to Aurora Serverless v2 so capacity scales with the load.", correct: true,
          why: "Aurora Serverless v2 adjusts capacity in small increments as load changes, so the cluster pays for little capacity while idle and scales up quickly for bursts. Spiky, unpredictable usage is the case it is built for. Newer fact: since late 2024 Serverless v2 can also scale to 0 ACUs and pause when idle, which makes it cheaper still; the 2022 exam predates this, but the answer is the same." },
        { text: "Buy a one-year Reserved Instance for the current instance class.", correct: false,
          why: "A reservation discounts the hourly price but locks in capacity sized for the peak. The team would still pay for a large instance through the idle hours." },
        { text: "Add Aurora Replicas so that reports spread across several readers.", correct: false,
          why: "Replicas add read capacity and cost. They help with steady read load, not with an instance that is idle most of the day." },
        { text: "Stop the cluster outside business hours with a scheduled job.", correct: false,
          why: "Stopping helps when idle time is predictable, such as nights. The bursts here come without a schedule during the day, and a stopped Aurora cluster restarts on its own after seven days." }
      ],
      decider: "<b>Spiky and unpredictable, idle most of the day</b>. Variable demand points to serverless capacity, not a commitment.",
      takeaway: "Unpredictable or intermittent database load: serverless or on-demand. Steady load: provisioned with reservations.",
      refs: [
        { label: "Amazon Aurora User Guide: Aurora Serverless v2", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2.html" }
      ]
    },

    {
      id: "m12-q11",
      task: "4.3",
      topic: "Databases",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's player-profile table in Amazon DynamoDB was created in on-demand mode during launch. A year later, traffic is steady and predictable, rising gently during the season with no sudden spikes.</p>" +
        "<p>Which change reduces the table's cost the most?</p>",
      select: 1,
      options: [
        { text: "Switch to provisioned capacity with auto scaling and buy DynamoDB reserved capacity for the baseline.", correct: true,
          why: "On-demand charges a premium per request in exchange for no capacity planning. With steady, predictable traffic, provisioned capacity with auto scaling tracks the gentle curve at a lower unit price, and reserved capacity discounts the baseline further. Newer fact: AWS cut on-demand throughput prices by 50% in November 2024, so the gap is smaller than when the 2022 exam was written, but for steady traffic provisioned plus reserved capacity is still the cheaper answer." },
        { text: "Keep on-demand mode and add a DynamoDB Accelerator (DAX) cluster.", correct: false,
          why: "DAX can reduce read requests for hot items, but it adds cluster cost and does not address the on-demand premium on every request. It is a latency tool first." },
        { text: "Switch the table to the Standard-Infrequent Access table class.", correct: false,
          why: "Standard-IA lowers storage price but raises the price of reads and writes. It suits large, rarely accessed tables, not a busy profile table." },
        { text: "Move the table to an Aurora Serverless v2 cluster.", correct: false,
          why: "Changing engines means rewriting the data model and access code, and serverless databases suit unpredictable load. The traffic here is predictable, which favours provisioned DynamoDB capacity." }
      ],
      decider: "<b>Steady and predictable, no sudden spikes</b>. The case for on-demand has passed; provisioned capacity is now cheaper.",
      takeaway: "DynamoDB: on-demand for new or spiky traffic, provisioned with auto scaling (plus reserved capacity) for steady traffic.",
      refs: [
        { label: "Amazon DynamoDB Developer Guide: Capacity modes", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/capacity-mode.html" }
      ]
    },

    /* ---------- Cost visibility ---------- */

    {
      id: "m12-q12",
      task: "4.2",
      topic: "Cost visibility",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's resources for several product teams share one AWS account in an organization. Every resource already carries a <code>team</code> tag. Finance wants to see monthly cost broken down by team in AWS Cost Explorer, but the tag does not appear as a grouping option.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Activate <code>team</code> as a user-defined cost allocation tag in the management account's Billing console.", correct: true,
          why: "Resource tags show up in billing tools only after they are activated as cost allocation tags, and in an organization that is done in the management account. Cost data is tagged from activation onward, so it is worth doing early." },
        { text: "Create a resource group for each team based on the <code>team</code> tag.", correct: false,
          why: "Resource groups help you find and operate on resources. They do not feed cost data, so Cost Explorer would still have no team dimension." },
        { text: "Create an AWS Budget for each team with a filter on the <code>team</code> tag.", correct: false,
          why: "Budgets track spend against a threshold and alert, and they also need the tag to be activated before it can filter. This adds work without solving the underlying problem." },
        { text: "Move each team's resources into its own AWS account.", correct: false,
          why: "Separate accounts do give clean cost separation and are good practice, but migrating every resource is a large project. The tags already exist; they only need to be activated." }
      ],
      decider: "<b>Tags already exist but do not appear in Cost Explorer</b>. Cost allocation tags must be activated before billing tools see them.",
      takeaway: "Tag, then activate the tag as a cost allocation tag in the management account; data is tagged from activation forward.",
      refs: [
        { label: "AWS Billing User Guide: Using cost allocation tags", url: "https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/cost-alloc-tags.html" }
      ]
    },

    {
      id: "m12-q13",
      task: "4.2",
      topic: "Cost visibility",
      qualifier: "least operational overhead",
      stem: "<p>Courtside gives each developer a sandbox account. Last month a forgotten GPU instance ran for weeks. The platform team wants spending in a sandbox to be stopped automatically when it exceeds a monthly limit, without writing or running custom code.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create an AWS Budget for each sandbox with a budget action that applies a restrictive SCP or stops EC2 instances when the limit is exceeded.", correct: true,
          why: "Budget actions run automatically when a threshold is crossed. They can attach an IAM policy, apply an SCP, or stop specific EC2 or RDS instances. That is enforcement, not just an alert, with no code to maintain." },
        { text: "Enable AWS Cost Anomaly Detection for each sandbox account.", correct: false,
          why: "Anomaly Detection finds unusual spending patterns and sends alerts. It does not take action, and a steady overspend may not even look anomalous." },
        { text: "Create a CloudWatch billing alarm that invokes a Lambda function to terminate instances.", correct: false,
          why: "This can work, but it is custom code the team must write, test and maintain, which the requirement rules out." },
        { text: "Review the AWS Trusted Advisor idle-resource checks each week.", correct: false,
          why: "This is a manual review after the fact. It does not stop spending when a limit is reached." }
      ],
      decider: "<b>Stopped automatically when it exceeds a limit, no custom code</b>. That describes a budget action.",
      takeaway: "Alert on a threshold: Budgets. Act on a threshold: budget actions. Spot unusual spend without a threshold: Cost Anomaly Detection.",
      refs: [
        { label: "AWS Cost Management User Guide: Configuring budget actions", url: "https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-controls.html" }
      ]
    },

    /* ---------- Migration ---------- */

    {
      id: "m12-q14",
      task: "4.2",
      topic: "Migration",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's ticketing partner runs 150 VMware virtual machines in its own data center: web servers, application servers and a few databases. It wants to move them to EC2 as they are, with no code changes and a cutover window of under an hour per application.</p>" +
        "<p>Which service should the partner use?</p>",
      select: 1,
      options: [
        { text: "AWS Application Migration Service (AWS Transform MGN).", correct: true,
          why: "Application Migration Service replicates whole servers at block level continuously into AWS, so the source keeps running until cutover. You launch test instances, then cut over in minutes. It is the AWS service for rehosting (lift and shift) at scale." },
        { text: "AWS Database Migration Service (AWS DMS).", correct: false,
          why: "DMS migrates database contents between database engines or endpoints. It does not move web or application servers, and it would cover only part of the estate." },
        { text: "VM Import/Export for each virtual machine.", correct: false,
          why: "VM Import turns a VM image into an AMI as a one-time copy. With no continuous replication, changes made after the export are lost or the source must be stopped, which makes short cutovers for 150 machines hard." },
        { text: "AWS Application Discovery Service.", correct: false,
          why: "Discovery Service inventories servers and their dependencies to plan a migration. It is a useful first step, but it moves nothing. (Newer fact: it is now closed to new customers; the 2022 exam still names it.)" }
      ],
      decider: "<b>Move them as they are, short cutover</b>. Rehosting whole servers with continuous replication is Application Migration Service.",
      takeaway: "Servers as-is: Application Migration Service. Database contents: DMS. Inventory and dependencies: Application Discovery Service.",
      refs: [
        { label: "Application Migration Service User Guide: What is it?", url: "https://docs.aws.amazon.com/mgn/latest/ug/what-is-mgn.html" }
      ]
    },

    /* ---------- Select TWO ---------- */

    {
      id: "m12-q15",
      task: "4.4",
      topic: "Data transfer",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's application runs in private subnets in three Availability Zones, with a NAT gateway in each AZ. Most outbound traffic goes to Amazon S3 and Amazon DynamoDB in the same Region; a small amount goes to a payment provider's public API. The application must keep reaching all three destinations, and it must keep working if one AZ fails.</p>" +
        "<p>Which actions reduce cost?</p>",
      select: 2,
      options: [
        { text: "Add an S3 gateway endpoint and associate it with the private subnets' route tables.", correct: true,
          why: "S3 traffic then bypasses the NAT gateways at no charge, removing the NAT processing fee on the largest flow." },
        { text: "Add a DynamoDB gateway endpoint and associate it with the private subnets' route tables.", correct: true,
          why: "DynamoDB is the only other service with a gateway endpoint. It is free and removes NAT processing charges for that traffic too." },
        { text: "Remove all NAT gateways, since the endpoints carry the traffic.", correct: false,
          why: "The payment provider's API is on the internet, so private subnets still need a NAT path. Removing NAT breaks that call." },
        { text: "Replace the three NAT gateways with a single NAT gateway in one AZ.", correct: false,
          why: "One NAT gateway saves hourly charges but adds cross-AZ transfer charges and creates a single point of failure. The requirement to survive an AZ failure rules it out." },
        { text: "Add interface endpoints for S3 and DynamoDB in each AZ.", correct: false,
          why: "Interface endpoints also avoid NAT, but they bill hourly per AZ and per GB processed. The gateway endpoints do the same job for free." }
      ],
      decider: "<b>S3 and DynamoDB</b> plus <b>must survive an AZ failure</b> plus <b>public API</b>. Free gateway endpoints for the first two; keep per-AZ NAT for the API.",
      takeaway: "Gateway endpoints exist only for S3 and DynamoDB, and they are free. One NAT per AZ costs more but survives an AZ outage.",
      refs: [
        { label: "AWS PrivateLink: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" },
        { label: "Amazon VPC User Guide: NAT gateways", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-nat-gateway.html" }
      ]
    },

    {
      id: "m12-q16",
      task: "4.3",
      topic: "Migration",
      qualifier: "",
      stem: "<p>Courtside's ticketing partner runs an on-premises Oracle database and wants to move it to Amazon Aurora PostgreSQL to stop paying Oracle licence fees. The database must stay in service during the migration, with only a few minutes of downtime at cutover.</p>" +
        "<p>Which combination of steps meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Convert the schema and code objects with DMS Schema Conversion or the AWS Schema Conversion Tool.", correct: true,
          why: "Oracle to PostgreSQL is a heterogeneous migration. Tables, stored procedures and data types must be converted before data can land in the target, and these tools automate most of that work and flag what needs a human." },
        { text: "Use AWS DMS with a full load followed by ongoing change data capture (CDC).", correct: true,
          why: "DMS copies existing data, then applies ongoing changes from the source until the target catches up. The source stays live throughout, so cutover is a brief switch of connections." },
        { text: "Use AWS Application Migration Service to replicate the database server.", correct: false,
          why: "Application Migration Service rehosts the server as it is, so the result would still be Oracle on EC2 with its licence fees. It does not change engines." },
        { text: "Export the database with Oracle Data Pump and copy the dump file with AWS DataSync.", correct: false,
          why: "A dump is a point-in-time copy that cannot be imported into PostgreSQL as is, and changes made after the export would be lost or require a long outage." },
        { text: "Ship the database files to AWS on an AWS Snowball Edge device.", correct: false,
          why: "Snowball moves bulk data offline, which takes days in transit while the source keeps changing. It also does nothing to convert Oracle to PostgreSQL. (Snowball Edge is now closed to new customers.)" }
      ],
      decider: "<b>Oracle to Aurora PostgreSQL</b> (engine change: convert the schema) and <b>stay in service</b> (continuous replication: DMS with CDC).",
      takeaway: "Heterogeneous database move: schema conversion first, then DMS full load plus CDC for minimal downtime.",
      refs: [
        { label: "AWS DMS User Guide: What is AWS Database Migration Service?", url: "https://docs.aws.amazon.com/dms/latest/userguide/Welcome.html" }
      ]
    },

    {
      id: "m12-q17",
      task: "4.1",
      topic: "Migration",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is closing a regional office that holds 400 TB of archived game footage on NFS storage. The office's internet link is 100 Mbps and is shared with staff. The archive must be in Amazon S3 within four weeks. Until the office closes, about 50 GB of new footage is added each day and must also reach S3.</p>" +
        "<p>Which combination of solutions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Copy the existing archive to AWS Snowball Edge devices and ship them to AWS.", correct: true,
          why: "At 100 Mbps, at most about 1 TB moves per day, so 400 TB would take more than a year online. Offline transfer on Snowball devices fits in weeks." },
        { text: "Use AWS DataSync on a schedule to copy new footage from the NFS share to S3.", correct: true,
          why: "50 GB a day fits easily on the link. DataSync copies only changed files, verifies them, and can throttle bandwidth so staff are not affected." },
        { text: "Copy the whole archive over the internet with S3 Transfer Acceleration.", correct: false,
          why: "Transfer Acceleration improves long-distance paths but cannot exceed the 100 Mbps link. The bulk copy would still take more than a year." },
        { text: "Order an AWS Direct Connect connection and copy the archive over it.", correct: false,
          why: "Direct Connect often takes weeks to provision and adds port and circuit costs for an office that is closing. It is the wrong tool for a one-off bulk move." },
        { text: "Set up an AWS Transfer Family SFTP server and upload the footage to it.", correct: false,
          why: "Transfer Family gives partners SFTP, FTPS or FTP access to S3. It still uses the same slow link and adds nothing for an NFS-to-S3 copy." }
      ],
      decider: "<b>400 TB over 100 Mbps in four weeks</b> is impossible online, so ship it. <b>50 GB a day</b> is easy online, so sync it.",
      takeaway: "Do the arithmetic: if the link cannot move the data in time, use Snowball. Ongoing or incremental online transfer: DataSync. Newer fact: Snowball Edge closed to new customers in November 2025, but the exam was written in 2022 and still treats it as the offline-transfer answer.",
      refs: [
        { label: "AWS DataSync User Guide: What is DataSync?", url: "https://docs.aws.amazon.com/datasync/latest/userguide/what-is-datasync.html" },
        { label: "AWS Snowball Edge Developer Guide", url: "https://docs.aws.amazon.com/snowball/latest/developer-guide/whatisedge.html" }
      ]
    },

    {
      id: "m12-q18",
      task: "4.2",
      topic: "Cost visibility",
      qualifier: "",
      stem: "<p>Courtside's finance team wants two things. First, the most detailed record of AWS charges available, by resource and by hour, which it can query with SQL alongside its own data. Second, an alert when any service's spend suddenly jumps, without anyone having to choose a dollar threshold for each service.</p>" +
        "<p>Which solutions meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Deliver the AWS Cost and Usage Report (through Data Exports) to S3 and query it with Amazon Athena.", correct: true,
          why: "The Cost and Usage Report is the most granular billing data AWS provides, with line items by resource and hour. Delivered to S3 in Parquet, it can be queried with Athena and joined to other data." },
        { text: "Enable AWS Cost Anomaly Detection with a monitor for AWS services.", correct: true,
          why: "Anomaly Detection uses machine learning to learn normal spend and alerts on unusual jumps, so nobody has to set a threshold per service." },
        { text: "Use AWS Cost Explorer reports filtered by service.", correct: false,
          why: "Cost Explorer is good for visual trends and summaries, but it is not line-item data you can query with SQL alongside your own tables." },
        { text: "Create AWS Budgets with a fixed threshold for each service.", correct: false,
          why: "Budgets need a chosen amount per budget, which is exactly the work finance wants to avoid, and a fixed threshold misses a jump that stays under it." },
        { text: "Create an AWS CloudTrail trail and query its logs with Athena.", correct: false,
          why: "CloudTrail records API calls, not charges. It tells you who launched a resource, not what it cost." }
      ],
      decider: "<b>Most detailed record, query with SQL</b> points to the Cost and Usage Report. <b>No threshold to choose</b> points to Anomaly Detection.",
      takeaway: "Line-item detail for SQL: Cost and Usage Report. Visual trends: Cost Explorer. Thresholds: Budgets. Unusual spend: Anomaly Detection.",
      refs: [
        { label: "AWS Cost and Usage Report User Guide", url: "https://docs.aws.amazon.com/cur/latest/userguide/what-is-cur.html" },
        { label: "AWS Cost Management User Guide: Cost Anomaly Detection", url: "https://docs.aws.amazon.com/cost-management/latest/userguide/manage-ad.html" }
      ]
    },

    {
      id: "m12-q19",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Courtside has four AWS accounts, each billed separately. The web account bought Reserved Instances that sit partly unused at night, while the analytics account runs the same instance type at full On-Demand price at night. Each account's S3 usage is also too small to reach lower volume pricing tiers.</p>" +
        "<p>Which actions reduce the total bill?</p>",
      select: 2,
      options: [
        { text: "Bring all four accounts into one AWS Organization so they share consolidated billing.", correct: true,
          why: "Consolidated billing combines usage across accounts, so S3 and other tiered prices are calculated on the total. It also lets the unused hours of a Reserved Instance in one account apply to matching usage in another." },
        { text: "In the management account's billing preferences, make sure Reserved Instance and Savings Plans discount sharing is turned on for all four accounts.", correct: true,
          why: "Sharing is on by default, but it can be turned off per account. It must be on for the web account's idle reserved hours to cover the analytics account's night-time usage." },
        { text: "Move the Reserved Instances from the web account to the analytics account.", correct: false,
          why: "Reserved Instances cannot be moved between accounts like this. Inside an organization they do not need to be, because the discount is shared." },
        { text: "Buy additional Reserved Instances in the analytics account.", correct: false,
          why: "This pays twice for capacity that already exists. Sharing the web account's idle hours costs nothing extra." },
        { text: "Exchange the Reserved Instances for Convertible Reserved Instances.", correct: false,
          why: "Convertible RIs let you change instance attributes, which is not the problem. The issue is which account the discount applies to." }
      ],
      decider: "<b>Billed separately, unused RIs in one account, same instance type in another, small volume tiers</b>. All fixed by consolidated billing with sharing on.",
      takeaway: "Consolidated billing aggregates usage for volume tiers and shares RI and Savings Plans discounts across accounts, unless sharing is turned off.",
      refs: [
        { label: "AWS Billing User Guide: Consolidated billing", url: "https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/consolidated-billing.html" }
      ]
    },

    {
      id: "m12-q20",
      task: "4.1",
      topic: "Migration",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's head office keeps its servers on premises for now. Staff need an SMB file share whose data is stored durably in Amazon S3, with recently used files cached locally for fast access. Separately, the existing backup software writes to a physical tape library that the office wants to retire without changing the software's workflow.</p>" +
        "<p>Which solutions meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Deploy Amazon S3 File Gateway to present an SMB share backed by S3, with a local cache.", correct: true,
          why: "S3 File Gateway exposes S3 buckets as NFS or SMB shares on premises, stores files as S3 objects, and caches recent data locally for low-latency access." },
        { text: "Deploy Tape Gateway so the backup software writes to virtual tapes stored in AWS.", correct: true,
          why: "Tape Gateway presents a virtual tape library over iSCSI, so existing backup software keeps working. Virtual tapes live in S3 and can be archived to Glacier storage classes." },
        { text: "Deploy Volume Gateway in cached mode for the file share.", correct: false,
          why: "Volume Gateway presents block volumes over iSCSI, not a file share. Staff would need a file server on top, and files would not be stored as S3 objects you can use directly." },
        { text: "Order an AWS Outposts rack and run the file share and backups on it.", correct: false,
          why: "Outposts brings AWS compute and storage on premises for low-latency or residency needs. It is far more expensive than a gateway and does not by itself replace a tape workflow." },
        { text: "Use AWS DataSync to copy the file share to S3 every night.", correct: false,
          why: "DataSync moves data on a schedule; it does not present a live share backed by S3 with a local cache, and it does nothing for the tape library." }
      ],
      decider: "<b>SMB share stored in S3 with local cache</b> is File Gateway; <b>replace a tape library without changing the software</b> is Tape Gateway.",
      takeaway: "Storage Gateway types: File Gateway for files to S3, Volume Gateway for iSCSI blocks, Tape Gateway for backup software that writes to tape.",
      refs: [
        { label: "AWS Storage Gateway: What is Amazon S3 File Gateway?", url: "https://docs.aws.amazon.com/filegateway/latest/files3/what-is-file-s3.html" }
      ]
    }
  ]
};
