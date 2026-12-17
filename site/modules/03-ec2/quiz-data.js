/* Module 3 question bank: EC2, load balancing and Auto Scaling.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m03"] = {
  title: "EC2, load balancing and Auto Scaling",
  questions: [

    /* ---------- Purchasing options ---------- */

    {
      id: "m03-q01",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Courtside runs its stats API on EC2 instances that stay busy around the clock, and a steady, predictable amount of compute will be needed for at least the next three years. The team plans to move part of the API to AWS Fargate next year and is testing Graviton instance types, so the instance family and even the compute service may change.</p>" +
        "<p>Which purchasing option is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Buy a Compute Savings Plan with a three-year term for the steady hourly spend.", correct: true,
          why: "A Compute Savings Plan discounts a committed dollar-per-hour of compute and applies across instance families, sizes, Regions, and also to Fargate and Lambda. The workload is steady for three years (so a commitment pays off) but its shape will change, which is exactly what this plan tolerates." },
        { text: "Buy Standard Reserved Instances with a three-year term for the current instance type.", correct: false,
          why: "Standard RIs give a deep discount but are tied to an instance family (and Region or AZ). A move to Graviton or Fargate would leave the reservation unused while you pay for it." },
        { text: "Buy an EC2 Instance Savings Plan with a three-year term for the current family.", correct: false,
          why: "An EC2 Instance Savings Plan is locked to one instance family in one Region and does not cover Fargate. It would be right if the family were fixed; here it is not." },
        { text: "Keep the instances On-Demand so that the team stays free to change services later.", correct: false,
          why: "On-Demand keeps full flexibility but pays the highest rate for a load that is known to be steady for years. A Compute Savings Plan already gives the needed flexibility at a discount." }
      ],
      decider: "<b>Steady for three years</b> argues for a commitment; <b>moving to Fargate and testing Graviton</b> rules out anything tied to one instance family.",
      takeaway: "Steady but changing compute: Compute Savings Plan. Steady and fixed family: EC2 Instance Savings Plan or Standard RI.",
      refs: [
        { label: "Savings Plans User Guide: What are Savings Plans?", url: "https://docs.aws.amazon.com/savingsplans/latest/userguide/what-is-savings-plans.html" }
      ]
    },

    {
      id: "m03-q02",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>Every night Courtside recomputes season statistics for all leagues. The job splits into thousands of independent chunks, writes a checkpoint to Amazon S3 after each chunk, and can start again from the last checkpoint. Results are needed by 07:00, and the job usually finishes by 02:00.</p>" +
        "<p>Which purchasing option is the most cost-effective for the compute?</p>",
      select: 1,
      options: [
        { text: "Run the job on Spot Instances across several instance types and Availability Zones.", correct: true,
          why: "Spot gives the largest discount in exchange for the risk of interruption with a two-minute notice. The job is chunked, checkpointed and has five hours of slack, so an interruption costs a few minutes, not the result. Several types and AZs widen the capacity pools Spot can draw from." },
        { text: "Run the job on On-Demand Instances started by a scheduled Auto Scaling action.", correct: false,
          why: "On-Demand never interrupts, but that guarantee is wasted on a job built to survive interruptions. You pay full price for nothing the job needs." },
        { text: "Buy Reserved Instances for the instance count the nightly job needs.", correct: false,
          why: "RIs bill for every hour of the term. A job that runs a few hours a night would leave the reservation idle most of the day." },
        { text: "Create an On-Demand Capacity Reservation for the nightly window.", correct: false,
          why: "A Capacity Reservation guarantees capacity at the On-Demand price; it is not a discount. The job does not need guaranteed capacity because it has hours of slack." }
      ],
      decider: "<b>Independent chunks, checkpoints, can start again</b> with a deadline far after the usual finish: the workload is interruptible.",
      takeaway: "Interruptible, flexible work goes on Spot, spread across several instance types and AZs.",
      refs: [
        { label: "EC2 User Guide: Spot Instances", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/using-spot-instances.html" }
      ]
    },

    {
      id: "m03-q03",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "",
      stem: "<p>Courtside is moving a legacy scheduling server to EC2. Its vendor licenses the software per physical CPU socket and core, and the license terms require the customer to see and control the physical server the software runs on. The company wants to bring its existing licenses.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run the server on an EC2 Dedicated Host.", correct: true,
          why: "A Dedicated Host is a whole physical server allocated to you. You see its sockets and cores and control instance placement on it, which is what per-socket and per-core bring-your-own-license terms need." },
        { text: "Run the server on an EC2 Dedicated Instance.", correct: false,
          why: "Dedicated Instances run on hardware not shared with other accounts, but you get no visibility into sockets and cores and no control over which host is used. That fails the license terms." },
        { text: "Run the server on a Default-tenancy instance with a Standard Reserved Instance.", correct: false,
          why: "An RI is a billing discount; it changes nothing about the hardware. Shared tenancy gives no host visibility at all." },
        { text: "Run the server in a cluster placement group with a Capacity Reservation.", correct: false,
          why: "Placement groups shape how instances sit relative to each other, and a Capacity Reservation guarantees capacity. Neither gives you a physical server you can see." }
      ],
      decider: "<b>Licensed per socket and core</b> and <b>see and control the physical server</b>: only a Dedicated Host exposes the hardware.",
      takeaway: "BYOL tied to sockets or cores: Dedicated Host. Only isolation from other accounts: Dedicated Instance.",
      refs: [
        { label: "EC2 User Guide: Dedicated Hosts", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/dedicated-hosts-overview.html" }
      ]
    },

    {
      id: "m03-q04",
      task: "2.2",
      topic: "Purchasing options",
      qualifier: "",
      stem: "<p>Courtside streams the national finals once a year. For the three days of the event the platform needs 40 instances of one type in a specific Availability Zone, and launches must not fail with an insufficient capacity error. The company will not commit to a one-year or three-year term for this.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create an On-Demand Capacity Reservation in that Availability Zone for the event dates.", correct: true,
          why: "A Capacity Reservation holds capacity for a given instance type in a given AZ for as long as you keep it, with no term commitment. You pay the On-Demand rate whether you use it or not, so you create it shortly before and cancel it after." },
        { text: "Buy zonal Reserved Instances for 40 instances in that Availability Zone.", correct: false,
          why: "Zonal RIs do reserve capacity, but only with a one-year or three-year term, which the company refuses." },
        { text: "Buy a Compute Savings Plan sized for 40 instances.", correct: false,
          why: "A Savings Plan is a pricing commitment only; it never reserves capacity, and it also needs a term." },
        { text: "Request 40 Spot Instances with a capacity-optimized allocation strategy.", correct: false,
          why: "Capacity-optimized lowers the chance of interruption but guarantees nothing; Spot can be reclaimed during the finals." }
      ],
      decider: "<b>Launches must not fail</b> plus <b>will not commit to a term</b>: capacity guarantee without a contract.",
      takeaway: "Guaranteed capacity, short window, no commitment: On-Demand Capacity Reservation.",
      refs: [
        { label: "EC2 User Guide: On-Demand Capacity Reservations", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-capacity-reservations.html" }
      ]
    },

    /* ---------- Instances and placement ---------- */

    {
      id: "m03-q05",
      task: "3.2",
      topic: "Instances and placement",
      qualifier: "",
      stem: "<p>A sports-science partner runs a tightly coupled simulation of player movement on 16 EC2 instances. The nodes exchange messages constantly, and the run time is dominated by network latency between them. Availability matters less: a failed run is simply restarted.</p>" +
        "<p>How should the instances be placed?</p>",
      select: 1,
      options: [
        { text: "In a cluster placement group in a single Availability Zone.", correct: true,
          why: "A cluster placement group packs instances close together inside one AZ, giving the lowest latency and highest per-flow throughput between them. The price is a shared failure domain, which this workload accepts." },
        { text: "In a spread placement group across three Availability Zones.", correct: false,
          why: "Spread puts each instance on distinct hardware to limit correlated failure. It optimizes for the opposite goal, and crossing AZs adds latency." },
        { text: "In a partition placement group with one partition per node.", correct: false,
          why: "Partition groups isolate groups of instances on separate racks for large distributed stores. They do not pack nodes for low latency." },
        { text: "In an Auto Scaling group spread evenly across all Availability Zones.", correct: false,
          why: "Spreading across AZs improves availability but adds inter-AZ latency, which is the bottleneck here." }
      ],
      decider: "<b>Tightly coupled, dominated by network latency</b>, and <b>availability matters less</b>.",
      takeaway: "Low latency between nodes: cluster. Fewest correlated failures for a few instances: spread. Large rack-aware systems: partition.",
      refs: [
        { label: "EC2 User Guide: Placement groups", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/placement-groups.html" }
      ]
    },

    {
      id: "m03-q06",
      task: "2.2",
      topic: "Instances and placement",
      qualifier: "",
      stem: "<p>Courtside is self-managing an Apache Cassandra cluster of 30 nodes in one Availability Zone for match event history. Cassandra is rack-aware, and the team wants a hardware failure to take down at most one group of nodes, while knowing which group each node belongs to so replicas land in different groups.</p>" +
        "<p>Which placement strategy meets these requirements?</p>",
      select: 1,
      options: [
        { text: "A partition placement group, with partition numbers mapped to Cassandra racks.", correct: true,
          why: "Partitions sit on separate sets of racks, so a hardware fault stays inside one partition. EC2 exposes each instance's partition number, which the app maps to Cassandra racks for replica placement, and a partition can hold many instances." },
        { text: "A spread placement group so that every node is on distinct hardware.", correct: false,
          why: "Spread sounds stronger, but a spread group holds only a small number of instances per AZ, far fewer than 30. It also gives no group identity to map to racks." },
        { text: "A cluster placement group to keep replication traffic fast.", correct: false,
          why: "Cluster packs nodes together, so one hardware problem can hit many replicas at once, the opposite of the goal." },
        { text: "Dedicated Instances so that no other account shares the hardware.", correct: false,
          why: "Tenancy controls who else is on the host, not how your own nodes are spread across failure domains." }
      ],
      decider: "<b>30 nodes</b> in one AZ, <b>rack-aware</b> and <b>knowing which group each node belongs to</b>: too many for spread, and the group identity is the partition number.",
      takeaway: "Big distributed, rack-aware systems (Cassandra, HDFS, Kafka): partition placement group.",
      refs: [
        { label: "EC2 User Guide: Placement groups", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/placement-groups.html" }
      ]
    },

    {
      id: "m03-q07",
      task: "1.2",
      topic: "Instances and placement",
      qualifier: "most secure",
      stem: "<p>The stats API on EC2 reads objects from an S3 bucket. A penetration test found a server-side request forgery flaw: an attacker can make the app send simple GET requests to any URL, including the instance metadata endpoint. The team wants the app to keep its AWS access while closing this path to credentials.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Keep the instance profile role and require IMDSv2 (session tokens) on the instances.", correct: true,
          why: "IMDSv2 requires a PUT request to get a session token before any metadata read. A simple GET-only SSRF cannot do that, so the role credentials stay out of reach, while the SDK keeps working because it speaks IMDSv2." },
        { text: "Replace the role with an IAM user's access keys passed in through user data.", correct: false,
          why: "User data is itself served by the metadata endpoint, so the keys would leak through the same flaw, and they never rotate." },
        { text: "Block outbound traffic to the metadata address in the security group.", correct: false,
          why: "Metadata traffic does not pass through security groups, and blocking it would also stop the app from getting its role credentials." },
        { text: "Turn off the instance metadata service and bake the credentials into the AMI.", correct: false,
          why: "Baked credentials are long-lived secrets copied into every image and snapshot, which is worse than the flaw being fixed." }
      ],
      decider: "<b>Simple GET requests</b> to the metadata endpoint: IMDSv2's token step needs a PUT, which defeats this attack.",
      takeaway: "Require IMDSv2 on every instance; give apps credentials through an instance profile, never keys.",
      refs: [
        { label: "EC2 User Guide: Configure the instance metadata service", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html" }
      ]
    },

    /* ---------- EBS and instance store ---------- */

    {
      id: "m03-q08",
      task: "4.2",
      topic: "EBS and instance store",
      qualifier: "most cost-effective",
      stem: "<p>A PostgreSQL database on EC2 stores 200 GiB of data on a gp2 volume. At peak it needs a steady 8,000 IOPS, but at this size gp2 cannot deliver that without being made much larger. Latency in the low milliseconds is fine.</p>" +
        "<p>Which storage change is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Change the volume to gp3 and provision 8,000 IOPS on it.", correct: true,
          why: "gp3 sets IOPS and throughput independently of size, so you pay for 200 GiB plus the extra IOPS. gp2 ties IOPS to size, which is why it would force you to buy storage you do not need. Volume type can be changed in place with Elastic Volumes." },
        { text: "Increase the gp2 volume until its baseline reaches 8,000 IOPS.", correct: false,
          why: "This works but pays for many times the storage you use, only to unlock IOPS." },
        { text: "Change the volume to io2 Block Express with 8,000 provisioned IOPS.", correct: false,
          why: "io2 is for the highest IOPS, sub-millisecond latency and highest durability. Its IOPS cost more than gp3's, and the workload needs none of what it adds." },
        { text: "Change the volume to st1 to take advantage of its high throughput.", correct: false,
          why: "st1 is HDD built for large sequential reads; small random database I/O performs badly on it, and it cannot be a boot volume." }
      ],
      decider: "<b>Steady 8,000 IOPS on a small volume</b> with <b>low milliseconds is fine</b>: performance without size, without io2's premium.",
      takeaway: "gp3 is the default: IOPS and throughput are bought separately from size. io2 only for the top of the range or sub-millisecond needs.",
      refs: [
        { label: "Amazon EBS User Guide: EBS volume types", url: "https://docs.aws.amazon.com/ebs/latest/userguide/ebs-volume-types.html" }
      ]
    },

    {
      id: "m03-q09",
      task: "3.2",
      topic: "EBS and instance store",
      qualifier: "",
      stem: "<p>The video team runs a transcoding fleet. Each instance pulls a source file from S3, writes many gigabytes of scratch frames, and uploads the result to S3. The scratch data needs the highest possible local I/O, and if an instance stops or fails the job simply starts again elsewhere.</p>" +
        "<p>Which storage should hold the scratch frames?</p>",
      select: 1,
      options: [
        { text: "The instance store volumes of an instance type that includes local NVMe SSDs.", correct: true,
          why: "Instance store disks are physically attached to the host, so they give very high I/O at no extra charge. Their data disappears when the instance stops or fails, which this job accepts because it can rebuild the scratch data." },
        { text: "An io2 Block Express volume with the highest provisioned IOPS.", correct: false,
          why: "io2 is durable network storage priced for data you must keep. Paying for that durability on throwaway frames is waste." },
        { text: "An EBS Multi-Attach volume shared by the whole fleet.", correct: false,
          why: "Multi-Attach lets several instances in one AZ attach one io1 or io2 volume, but the app must coordinate writes. It solves sharing, not scratch speed." },
        { text: "An Amazon EFS file system mounted on every instance.", correct: false,
          why: "EFS is shared, durable network storage. It adds network latency and cost for data nobody needs to share or keep." }
      ],
      decider: "<b>Highest possible local I/O</b> for <b>scratch data</b> that can be <b>started again</b>: ephemeral is fine.",
      takeaway: "Temporary, rebuildable data that needs speed: instance store. Anything you must keep: EBS or S3.",
      refs: [
        { label: "EC2 User Guide: Instance store", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/InstanceStorage.html" }
      ]
    },

    /* ---------- Load balancing ---------- */

    {
      id: "m03-q10",
      task: "2.1",
      topic: "Load balancing",
      qualifier: "least operational overhead",
      stem: "<p>Courtside serves <code>api.courtside.example</code> from an Auto Scaling group. A new feature adds <code>/reports/*</code>, handled by an AWS Lambda function, and a partner portal at <code>partners.courtside.example</code> that runs on separate instances. All three must sit behind one HTTPS endpoint.</p>" +
        "<p>Which solution has the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "One Application Load Balancer with host-based and path-based listener rules to three target groups.", correct: true,
          why: "An ALB reads the HTTP request, so its rules can route on host name and path. Target groups can be instances, IP addresses or a Lambda function, so all three backends fit behind one listener." },
        { text: "One Network Load Balancer with a target group for each backend.", correct: false,
          why: "An NLB works at layer 4 and never looks at host names or paths, so it cannot tell the three apart. It also cannot target Lambda directly." },
        { text: "Three Application Load Balancers, with Route 53 records pointing at each one.", correct: false,
          why: "Three load balancers give three endpoints, not the one HTTPS endpoint the stem requires, and triple what there is to run and pay for. One ALB already routes on both host and path." },
        { text: "A Gateway Load Balancer in front of the three backends.", correct: false,
          why: "GWLB sends traffic through third-party appliances such as firewalls; it is not a request router for web apps." }
      ],
      decider: "<b>Host</b> and <b>path</b> routing plus a <b>Lambda</b> backend: all layer 7 features of an ALB.",
      takeaway: "Routing on anything inside the HTTP request, or a Lambda target: ALB.",
      refs: [
        { label: "ELB User Guide: What is an Application Load Balancer?", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/application/introduction.html" }
      ]
    },

    {
      id: "m03-q11",
      task: "3.2",
      topic: "Load balancing",
      qualifier: "",
      stem: "<p>Courtside sends live scores to betting partners over a custom TCP protocol with TLS. Partners allowlist destination IP addresses in their firewalls and will not accept addresses that change. The service must handle sudden spikes to millions of connections, and the backend must terminate TLS itself so that it can check client certificates in its own code.</p>" +
        "<p>Which load balancer should be used?</p>",
      select: 1,
      options: [
        { text: "A Network Load Balancer with an Elastic IP per Availability Zone and a TCP listener.", correct: true,
          why: "An NLB gives one static IP per AZ (optionally your Elastic IPs), works at layer 4 for any TCP protocol, scales to millions of requests per second, and with a TCP listener passes TLS through untouched to the backend." },
        { text: "An Application Load Balancer with an HTTPS listener.", correct: false,
          why: "An ALB's IP addresses change over time, it speaks HTTP rather than custom TCP, and an HTTPS listener ends TLS at the load balancer, not at the backend." },
        { text: "A Gateway Load Balancer in front of the scoring instances.", correct: false,
          why: "GWLB is for inserting inspection appliances using GENEVE; it is not a front door for client connections." },
        { text: "A Network Load Balancer with a TLS listener and an ACM certificate.", correct: false,
          why: "This is the right load balancer but the wrong listener: a TLS listener ends the TLS session at the NLB, so the backend never sees the client certificate." }
      ],
      decider: "<b>Allowlisted static IPs</b> and <b>custom TCP</b> point to NLB; <b>backend must terminate TLS</b> picks the TCP listener (passthrough).",
      takeaway: "Static IPs, non-HTTP protocols, extreme scale, TLS passthrough: NLB.",
      refs: [
        { label: "ELB User Guide: What is a Network Load Balancer?", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/network/introduction.html" }
      ]
    },

    {
      id: "m03-q12",
      task: "2.1",
      topic: "Load balancing",
      qualifier: "",
      stem: "<p>The security team must send all traffic entering the Courtside VPC through a fleet of third-party firewall appliances running on EC2. The fleet must scale out, and traffic must keep flowing if one appliance fails, without changing the applications.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Deploy the appliances behind a Gateway Load Balancer and route traffic through Gateway Load Balancer endpoints.", correct: true,
          why: "GWLB is built for this: it keeps flows sticky to one appliance, health-checks the fleet, and is inserted with route table entries pointing at its endpoints, so applications do not change." },
        { text: "Deploy the appliances behind a Network Load Balancer and point clients at it.", correct: false,
          why: "An NLB can spread traffic over appliances, but clients would have to target it, and it is not a transparent next hop in a route table." },
        { text: "Deploy the appliances behind an Application Load Balancer with path rules.", correct: false,
          why: "An ALB only handles HTTP and HTTPS and ends the connection itself; firewalls need to see all traffic as it passes." },
        { text: "Replace the appliances with security group rules on every instance.", correct: false,
          why: "Security groups filter by port and address, but the requirement is to use the third-party appliances." }
      ],
      decider: "<b>Third-party firewall appliances</b> placed <b>in the traffic path</b> without changing applications.",
      takeaway: "Inspection appliances in the path: GWLB. Client-facing TCP/UDP: NLB. HTTP: ALB.",
      refs: [
        { label: "ELB User Guide: What is a Gateway Load Balancer?", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/gateway/introduction.html" }
      ]
    },

    /* ---------- Auto Scaling ---------- */

    {
      id: "m03-q13",
      task: "2.2",
      topic: "Auto Scaling",
      qualifier: "",
      stem: "<p>The stats API runs in an Auto Scaling group behind an ALB. Sometimes the app process hangs: the instance passes its EC2 status checks, the ALB marks it unhealthy and sends it no traffic, but the instance keeps running for hours and capacity drops.</p>" +
        "<p>What should a solutions architect do so that hung instances are replaced?</p>",
      select: 1,
      options: [
        { text: "Turn on Elastic Load Balancing health checks for the Auto Scaling group.", correct: true,
          why: "By default an Auto Scaling group uses only EC2 status checks, which look at the host and OS, not the app. With ELB health checks on, a target the ALB marks unhealthy also counts as unhealthy to the group, which then terminates and replaces it." },
        { text: "Shorten the health check interval on the ALB target group.", correct: false,
          why: "The ALB already detects the hang. The problem is that the Auto Scaling group is not listening to it." },
        { text: "Add a CloudWatch alarm on CPU to scale out when capacity drops.", correct: false,
          why: "This adds instances but leaves the hung ones running and billing. It treats the symptom." },
        { text: "Turn on EC2 automatic recovery for the instances.", correct: false,
          why: "Auto recovery moves an instance to new hardware when a system status check fails. Here the status checks pass." }
      ],
      decider: "<b>Passes its EC2 status checks</b> but <b>ALB marks it unhealthy</b>: the group only checks EC2 status.",
      takeaway: "Behind a load balancer, set the ASG health check type to ELB so app failures cause replacement.",
      refs: [
        { label: "EC2 Auto Scaling User Guide: Health checks", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-health-checks.html" }
      ]
    },

    {
      id: "m03-q14",
      task: "3.2",
      topic: "Auto Scaling",
      qualifier: "least operational overhead",
      stem: "<p>Load on the stats API follows no fixed schedule: it rises with whichever games go to overtime. The team wants average CPU across the Auto Scaling group to stay near 50%, adding and removing instances as needed.</p>" +
        "<p>Which scaling approach has the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "A target tracking policy on average CPU utilization with a target of 50%.", correct: true,
          why: "Target tracking works like a thermostat: you name the metric and the value, and Auto Scaling creates and manages the alarms and computes how much to add or remove." },
        { text: "Step scaling policies with CloudWatch alarms at several CPU thresholds.", correct: false,
          why: "Step scaling can do this, but you create and tune the alarms and step sizes yourself. It earns its place only when you need custom step sizes." },
        { text: "Scheduled actions that raise capacity in the evenings.", correct: false,
          why: "Scheduled scaling fits known times. Overtime cannot be scheduled." },
        { text: "Predictive scaling based on the last two weeks of load.", correct: false,
          why: "Predictive scaling forecasts recurring daily or weekly patterns. Load driven by overtime has no such pattern." }
      ],
      decider: "<b>Stay near 50%</b> is a target value, and <b>no fixed schedule</b> rules out scheduled and predictive scaling.",
      takeaway: "Keep a metric at a value: target tracking. Known times: scheduled. Recurring patterns: predictive.",
      refs: [
        { label: "EC2 Auto Scaling User Guide: Target tracking scaling policies", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-scaling-target-tracking.html" }
      ]
    },

    /* ---------- Select TWO ---------- */

    {
      id: "m03-q15",
      task: "4.2",
      topic: "Purchasing options",
      qualifier: "most cost-effective",
      stem: "<p>The stats API Auto Scaling group never runs fewer than 6 instances, all day, every day. On match nights it grows to as many as 30 for a few hours. The app is stateless, and losing a few of the extra instances during a peak only slows responses briefly. The baseline is expected to remain for years.</p>" +
        "<p>Which combination of steps is the most cost-effective?</p>",
      select: 2,
      options: [
        { text: "Use a mixed instances policy with an On-Demand base capacity of 6 and Spot Instances above the base, across several instance types.", correct: true,
          why: "The base keeps the 6 steady instances on non-interruptible capacity, and everything above it comes from Spot, which suits stateless, short-lived peak capacity. Several types widen the Spot pools." },
        { text: "Buy a Savings Plan sized to the 6-instance baseline.", correct: true,
          why: "The baseline is steady for years, so a commitment discounts it. Sizing to the baseline only means the commitment is always used." },
        { text: "Buy Reserved Instances for 30 instances so that peaks are covered.", correct: false,
          why: "24 of those reservations would sit idle except for a few hours on match nights, while you pay for every hour." },
        { text: "Run all 30 instances as Spot Instances, including the baseline.", correct: false,
          why: "Spot for the baseline risks dropping below minimum capacity during an interruption, and the steady part is better discounted with a commitment." },
        { text: "Move the whole group to Dedicated Hosts to lower the per-instance price.", correct: false,
          why: "Dedicated Hosts are for licensing and compliance needs and cost more, not less." }
      ],
      decider: "<b>Never fewer than 6 for years</b> (commit) and <b>peaks where losing a few instances only slows responses</b> (Spot).",
      takeaway: "Cover the steady baseline with a commitment and the interruptible peak with Spot in one mixed instances group.",
      refs: [
        { label: "EC2 Auto Scaling User Guide: Auto Scaling groups with multiple instance types and purchase options", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-mixed-instances-groups.html" }
      ]
    },

    {
      id: "m03-q16",
      task: "2.2",
      topic: "Purchasing options",
      qualifier: "",
      stem: "<p>Courtside's highlight-rendering workers run on Spot Instances in an Auto Scaling group that uses a single instance type. Interruptions have become frequent, and when one hits, the frame being rendered is lost and the job has to restart from the beginning.</p>" +
        "<p>Which combination of steps will reduce interruptions and lost work?</p>",
      select: 2,
      options: [
        { text: "Allow several instance types and use the price-capacity-optimized allocation strategy.", correct: true,
          why: "More instance types mean more Spot pools to choose from, and the strategy picks pools that are least likely to be interrupted while still keeping cost low." },
        { text: "Watch for the Spot interruption notice and checkpoint the current work to S3 when it arrives.", correct: true,
          why: "Spot warns about two minutes before reclaiming an instance, through instance metadata and an EventBridge event. Saving progress then turns an interruption into a short resume, not a restart." },
        { text: "Use the lowest-price allocation strategy with the same single instance type.", correct: false,
          why: "Chasing the cheapest pool, with only one type to choose from, tends to land in the pools that are interrupted most." },
        { text: "Turn on Spot hibernation so that the instance memory is kept forever.", correct: false,
          why: "Hibernate-on-interruption is a Spot request setting; an Auto Scaling group instead replaces interrupted Spot Instances. Even where it applies, the instance resumes only if capacity comes back, so it neither reduces interruptions nor guarantees a resume." },
        { text: "Raise the group's cooldown period so that instances run longer.", correct: false,
          why: "Cooldown only spaces out scaling activities. Spot interruptions come from EC2 reclaiming capacity and ignore it." }
      ],
      decider: "<b>Single instance type</b> (too few pools) and <b>restart from the beginning</b> (no checkpointing).",
      takeaway: "Make Spot reliable by diversifying types and AZs and by checkpointing on the two-minute notice.",
      refs: [
        { label: "EC2 User Guide: Spot Instance interruptions", url: "https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-interruptions.html" }
      ]
    },

    {
      id: "m03-q17",
      task: "2.1",
      topic: "Auto Scaling",
      qualifier: "",
      stem: "<p>When the stats API Auto Scaling group scales in, some fans are logged out, and requests that were in progress on the terminated instance fail. Session data is held in each instance's memory today. The team wants scale-in to be invisible to users.</p>" +
        "<p>Which combination of steps will meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Move session data to an external store such as Amazon ElastiCache or Amazon DynamoDB.", correct: true,
          why: "Once the instances keep no session state, any instance can serve any user, and terminating one loses nothing. This is the stateless design that horizontal scaling depends on." },
        { text: "Keep a deregistration delay (connection draining) on the target group long enough for requests to finish.", correct: true,
          why: "During deregistration the ALB stops sending new requests to the instance but lets in-flight ones complete before it is removed." },
        { text: "Turn on sticky sessions on the ALB target group.", correct: false,
          why: "Stickiness keeps a user on the same instance, which is exactly the instance that disappears on scale-in. It hides the problem until then." },
        { text: "Turn on scale-in protection for every instance in the group.", correct: false,
          why: "If no instance can be removed, the group can never scale in, which defeats Auto Scaling." },
        { text: "Switch to a larger instance type and stop scaling horizontally.", correct: false,
          why: "Vertical scaling removes scale-in but brings a single point of failure and a ceiling, and the next instance failure still logs users out." }
      ],
      decider: "<b>Session data in instance memory</b> (make it stateless) and <b>in-progress requests fail</b> (drain before removal).",
      takeaway: "Scale-in is safe when instances hold no state and the load balancer drains connections first.",
      refs: [
        { label: "ELB User Guide: Target groups for Application Load Balancers", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/application/load-balancer-target-groups.html" }
      ]
    },

    {
      id: "m03-q18",
      task: "3.2",
      topic: "Auto Scaling",
      qualifier: "",
      stem: "<p>A new Courtside service loads a large model of team ratings at startup, so a new instance takes about ten minutes before it can take traffic. Load spikes arrive without warning. Also, when the group scales in, the app's local log files are lost before they reach S3.</p>" +
        "<p>Which combination of steps addresses both problems?</p>",
      select: 2,
      options: [
        { text: "Add a warm pool of pre-initialized, stopped instances to the Auto Scaling group.", correct: true,
          why: "A warm pool keeps instances that already ran their slow startup and are stopped. Scaling out starts them in far less time than a fresh launch, which matters when spikes give no warning." },
        { text: "Add a lifecycle hook on instance termination that runs a script to upload the logs before the instance ends.", correct: true,
          why: "A termination lifecycle hook pauses the instance in a wait state, giving a script time to copy logs to S3 before termination continues." },
        { text: "Use predictive scaling so that capacity is launched ahead of each spike.", correct: false,
          why: "Predictive scaling forecasts recurring patterns. Spikes that arrive without warning do not fit it." },
        { text: "Use simple scaling with a longer cooldown period.", correct: false,
          why: "A longer cooldown only waits longer between actions; it does not make instances ready any faster and does nothing for the logs." },
        { text: "Write the logs to instance store so that they survive termination.", correct: false,
          why: "Instance store is lost when the instance ends, the same as the current problem." }
      ],
      decider: "<b>Ten minutes before it can take traffic</b> with <b>spikes without warning</b> (warm pool), and <b>logs lost on scale-in</b> (termination hook).",
      takeaway: "Slow boot: warm pool. Work to do before launch or termination finishes: lifecycle hook.",
      refs: [
        { label: "EC2 Auto Scaling User Guide: Warm pools", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/ec2-auto-scaling-warm-pools.html" },
        { label: "EC2 Auto Scaling User Guide: Lifecycle hooks", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/lifecycle-hooks.html" }
      ]
    },

    {
      id: "m03-q19",
      task: "1.2",
      topic: "EBS and instance store",
      qualifier: "",
      stem: "<p>An audit found that the data volume of an older Courtside database instance is an unencrypted EBS volume. The volume must become encrypted with a customer managed AWS KMS key, and the team wants every EBS volume created in the account from now on to be encrypted without anyone remembering to ask.</p>" +
        "<p>Which combination of steps will meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Snapshot the volume, copy the snapshot with encryption using the KMS key, create a volume from the copy, and swap it in.", correct: true,
          why: "An existing volume cannot be encrypted in place. Encryption is applied when a snapshot is copied or a volume is created from one, so the path is snapshot, encrypted copy, new volume." },
        { text: "Turn on EBS encryption by default in each Region the account uses, with the KMS key as the default key.", correct: true,
          why: "Encryption by default is a per-Region account setting that forces every new volume and snapshot copy to be encrypted, using the key you choose." },
        { text: "Modify the existing volume and set its encryption flag to enabled.", correct: false,
          why: "Elastic Volumes can change size, type and performance, but not encryption." },
        { text: "Turn on encryption for the existing snapshot of the volume.", correct: false,
          why: "Snapshots of an unencrypted volume stay unencrypted. Only a copy can be encrypted." },
        { text: "Use an SCP that denies <code>ec2:CreateVolume</code> for every principal.", correct: false,
          why: "This stops all new volumes, not only unencrypted ones. An SCP with a condition on encryption can enforce it, but blocking everything breaks the workloads." }
      ],
      decider: "<b>Existing unencrypted volume</b> (only through a snapshot copy) and <b>every volume from now on</b> (encryption by default).",
      takeaway: "Encrypt existing EBS data through a snapshot copy; prevent new gaps with encryption by default in each Region.",
      refs: [
        { label: "Amazon EBS User Guide: Amazon EBS encryption", url: "https://docs.aws.amazon.com/ebs/latest/userguide/ebs-encryption.html" }
      ]
    },

    {
      id: "m03-q20",
      task: "2.2",
      topic: "Load balancing",
      qualifier: "",
      stem: "<p>The stats API runs behind an ALB with an Auto Scaling group in two Availability Zones. The team wants the service to survive the loss of a whole Availability Zone with no drop in capacity, and wants to stop sending traffic to instances whose app has failed even though the instance is still running.</p>" +
        "<p>Which combination of steps will meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Spread the group across three Availability Zones with enough capacity that any two can carry the full load.", correct: true,
          why: "High availability means planning for the loss of one AZ: for no drop in capacity, the remaining AZs must already hold the full capacity, not scale up to it after the loss. Three AZs make the spare capacity needed smaller than two." },
        { text: "Configure the target group health check to call an app endpoint such as <code>/health</code> that checks the app's dependencies.", correct: true,
          why: "An app-level health check makes the ALB stop routing to instances whose process is up but not working, which a plain TCP check would miss." },
        { text: "Place all instances in a cluster placement group in one Availability Zone.", correct: false,
          why: "A cluster group puts everything in one AZ, the opposite of surviving an AZ loss." },
        { text: "Turn on sticky sessions so that users stay on healthy instances.", correct: false,
          why: "Stickiness keeps users on one instance whatever its health; routing away from failures comes from health checks." },
        { text: "Move the instances to larger types so that fewer are needed.", correct: false,
          why: "Fewer, larger instances make each failure a bigger share of capacity and do nothing about an AZ loss." }
      ],
      decider: "<b>Loss of a whole Availability Zone with no drop in capacity</b> (more AZs, spare capacity) and <b>app has failed while the instance runs</b> (app-level health check).",
      takeaway: "Size for N minus one AZs, and health-check the app, not just the port.",
      refs: [
        { label: "ELB User Guide: Health checks for target groups", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/application/target-group-health-checks.html" }
      ]
    }
  ]
};
