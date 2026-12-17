/* Module 2 question bank: VPC networking.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m02"] = {
  title: "VPC networking",
  questions: [

    /* ---------- Subnets and routing ---------- */

    {
      id: "m02-q01",
      task: "1.2",
      topic: "Subnets and routing",
      qualifier: "",
      stem: "<p>Courtside launches a scoreboard web server in subnet <code>arena-web-a</code> of its VPC. The instance has a public IPv4 address, its security group allows inbound TCP 443 from <code>0.0.0.0/0</code>, and the subnet uses the default network ACL. The VPC has an internet gateway attached. Browsers time out when they connect.</p>" +
        "<p>The route table associated with the subnet contains only the <code>local</code> route.</p>" +
        "<p>What should a solutions architect do to make the server reachable from the internet?</p>",
      select: 1,
      options: [
        { text: "Add a route for <code>0.0.0.0/0</code> that targets the internet gateway to the route table associated with <code>arena-web-a</code>.", correct: true,
          why: "A subnet is public only because its route table sends internet-bound traffic to an internet gateway. Everything else here is already in place: a public IP, an open security group, the default NACL (which allows all traffic). Without the route, replies have no path out, so connections time out." },
        { text: "Create a NAT gateway in <code>arena-web-a</code> and add a <code>0.0.0.0/0</code> route that targets the NAT gateway.", correct: false,
          why: "A NAT gateway lets private instances start outbound connections; it never accepts connections that start on the internet. It also needs to sit in a subnet that already routes to an internet gateway, which this one does not." },
        { text: "Allocate an Elastic IP address and associate it with the instance in place of its current public IPv4 address.", correct: false,
          why: "An Elastic IP is only a public address that stays put. The instance already has a public address; the missing piece is the route, and swapping the address does not create one." },
        { text: "Add an outbound rule to the security group that allows TCP 1024-65535 to <code>0.0.0.0/0</code> for the return traffic.", correct: false,
          why: "Security groups are stateful: return traffic for an allowed inbound connection is allowed automatically, whatever the outbound rules say. Ephemeral-port rules matter for network ACLs, not security groups." }
      ],
      decider: "<b>Only the local route</b>. Public IP, security group and default NACL are all fine, so the one thing that makes a subnet public, a route to an internet gateway, is what is missing.",
      takeaway: "Public versus private is decided by the route table: a 0.0.0.0/0 route to an internet gateway makes a subnet public, nothing else does.",
      refs: [
        { label: "Amazon VPC User Guide: Internet gateways", url: "https://docs.aws.amazon.com/vpc/latest/userguide/VPC_Internet_Gateway.html" }
      ]
    },

    {
      id: "m02-q02",
      task: "3.4",
      topic: "Subnets and routing",
      qualifier: "",
      stem: "<p>Courtside is planning the private subnets for a ticketing tier in two Availability Zones. In each AZ the tier needs 12 network interfaces at peak: instances, a few Lambda ENIs, and interface endpoints. The network team wants the smallest IPv4 subnets that fit, to save address space in the <code>10.20.0.0/16</code> VPC.</p>" +
        "<p>Which subnet plan meets these requirements?</p>",
      select: 1,
      options: [
        { text: "One <code>/27</code> subnet in each Availability Zone.", correct: true,
          why: "AWS reserves five addresses in every subnet (network address, VPC router, DNS, one reserved for future use, broadcast). A /27 has 32 addresses, so 27 are usable, which covers 12. The next size down does not fit." },
        { text: "One <code>/28</code> subnet in each Availability Zone.", correct: false,
          why: "A /28 has 16 addresses, which looks like enough for 12, but five are reserved, leaving 11. The thirteenth interface would fail to get an address." },
        { text: "One <code>/27</code> subnet that spans both Availability Zones.", correct: false,
          why: "A subnet lives in exactly one Availability Zone. There is no such thing as a subnet that spans AZs; you create one per AZ." },
        { text: "Two <code>/29</code> subnets in each Availability Zone.", correct: false,
          why: "A /29 has 8 addresses and 3 usable after the five reserved ones, so two of them give 6 per AZ. Splitting into small subnets wastes more addresses on reservations, not fewer." }
      ],
      decider: "<b>12 interfaces</b> against a /28's 16 addresses. Subtract the five reserved addresses and /28 falls one short.",
      takeaway: "Usable addresses in a subnet = block size minus 5, and every subnet sits in exactly one AZ.",
      refs: [
        { label: "Amazon VPC User Guide: Subnet CIDR blocks", url: "https://docs.aws.amazon.com/vpc/latest/userguide/subnet-sizing.html" }
      ]
    },

    /* ---------- Traffic filtering ---------- */

    {
      id: "m02-q03",
      task: "1.2",
      topic: "Traffic filtering",
      qualifier: "",
      stem: "<p>The Courtside public ticket site runs behind an Application Load Balancer in two public subnets. The security team sees abusive requests from one address range, <code>203.0.113.0/24</code>, and must block it at the subnet level right away. All other internet clients must still reach the site.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Add an inbound network ACL rule for the public subnets that denies <code>203.0.113.0/24</code>, numbered lower than the rule that allows HTTPS.", correct: true,
          why: "Network ACLs support explicit deny rules and are evaluated in number order, first match wins. A deny numbered below the general allow blocks the range at the subnet edge while everyone else still matches the allow." },
        { text: "Add an inbound rule to the load balancer's security group that denies <code>203.0.113.0/24</code>.", correct: false,
          why: "Security groups have allow rules only. There is no way to write a deny, so you cannot carve one range out of an allow for <code>0.0.0.0/0</code>." },
        { text: "Remove <code>0.0.0.0/0</code> from the security group and add allow rules for every range except <code>203.0.113.0/24</code>.", correct: false,
          why: "Possible in theory, impractical in fact: the rules needed to cover the internet minus one /24 would exceed security group quotas and be impossible to maintain." },
        { text: "Add a network ACL deny rule for <code>203.0.113.0/24</code> numbered higher than the rule that allows HTTPS.", correct: false,
          why: "NACL rules are evaluated lowest number first and stop at the first match. The HTTPS allow would match the abusive traffic before the deny is ever read." }
      ],
      decider: "<b>Block one range</b> while allowing the rest. Blocking needs a deny, and only network ACLs have deny rules; the rule number decides whether it fires.",
      takeaway: "Security groups: allow only, stateful. Network ACLs: allow and deny, numbered, first match wins.",
      refs: [
        { label: "Amazon VPC User Guide: Network ACLs", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html" }
      ]
    },

    {
      id: "m02-q04",
      task: "1.2",
      topic: "Traffic filtering",
      qualifier: "",
      stem: "<p>Courtside replaced the default network ACL on its API subnet with a custom one. Inbound rules: allow TCP 443 from <code>0.0.0.0/0</code>, then deny all. Outbound rules: allow TCP 443 to <code>0.0.0.0/0</code>, then deny all. The instances' security group allows inbound 443. Since the change, client requests reach the instances (flow logs show inbound packets accepted on port 443), but clients never receive a response and their connections time out.</p>" +
        "<p>What should a solutions architect change?</p>",
      select: 1,
      options: [
        { text: "Add an outbound network ACL rule that allows TCP 1024-65535 to <code>0.0.0.0/0</code>.", correct: true,
          why: "Network ACLs are stateless: they do not remember that a response belongs to an allowed request. A response to a client goes to the client's ephemeral port (a high-numbered port), not 443, so the outbound rule for 443 never matches it and the deny drops it." },
        { text: "Add an outbound rule to the security group that allows TCP 1024-65535 to <code>0.0.0.0/0</code>.", correct: false,
          why: "Security groups are stateful and already let responses out. The packets are being dropped by the stateless NACL, so the security group is not the problem." },
        { text: "Add an inbound network ACL rule that allows TCP 1024-65535 from <code>0.0.0.0/0</code>.", correct: false,
          why: "Inbound ephemeral rules matter when instances in the subnet start outbound connections and wait for replies. Here the failing traffic is the server's reply going out." },
        { text: "Move the deny-all rules to the lowest rule numbers so that they are evaluated first.", correct: false,
          why: "That would block everything, including the requests that work now. The fix is to add a missing allow, not reorder the deny." }
      ],
      decider: "<b>Custom NACL, outbound only 443</b>. Replies leave toward the client's ephemeral port, and a stateless filter needs an explicit rule for them.",
      takeaway: "With a custom NACL, always allow the ephemeral port range in the direction of the replies.",
      refs: [
        { label: "Amazon VPC User Guide: Network ACLs", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-network-acls.html" }
      ]
    },

    {
      id: "m02-q05",
      task: "1.2",
      topic: "Traffic filtering",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's app tier runs in an Auto Scaling group in private subnets behind an internal Application Load Balancer. Instances are replaced often and their private IP addresses change. The app tier must accept traffic on TCP 8080 only from the load balancer.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "In the app tier's security group, allow TCP 8080 from the load balancer's security group ID.", correct: true,
          why: "A security group rule can name another security group as its source. Any network interface that carries that group matches, whatever its IP address, so the rule keeps working as the load balancer scales and nodes change, with no updates." },
        { text: "In the app tier's security group, allow TCP 8080 from the private IP addresses of the load balancer nodes.", correct: false,
          why: "Load balancer node addresses change as it scales, so the rule would go stale and need constant updates." },
        { text: "In the app subnets' network ACL, allow TCP 8080 from the CIDR blocks of the load balancer's subnets and deny everything else.", correct: false,
          why: "It works at the subnet level but admits anything in those subnets, not just the load balancer, and a stateless NACL also needs return-traffic rules. More work, weaker control." },
        { text: "Run a Lambda function on Auto Scaling events that rewrites the security group rules with the current addresses.", correct: false,
          why: "This rebuilds by hand what a security group reference does natively, and adds code that can fail." }
      ],
      decider: "<b>IP addresses change</b>. Referencing a security group instead of addresses follows the members automatically.",
      takeaway: "Chain tiers by security group reference (source = another SG), not by IP address.",
      refs: [
        { label: "Amazon VPC User Guide: Security groups", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-security-groups.html" }
      ]
    },

    /* ---------- NAT and endpoints ---------- */

    {
      id: "m02-q06",
      task: "1.2",
      topic: "NAT and endpoints",
      qualifier: "",
      stem: "<p>Courtside is moving its replay-processing fleet to IPv6-only private subnets. The instances must download codec updates from the internet over IPv6. Nothing on the internet may start a connection to them.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Attach an egress-only internet gateway and route <code>::/0</code> from the private subnets to it.", correct: true,
          why: "IPv6 addresses are globally unique, so there is no address translation to hide behind. An egress-only internet gateway is stateful for IPv6: it lets outbound connections and their replies through and blocks connections that start outside." },
        { text: "Create a NAT gateway in a public subnet and route <code>::/0</code> from the private subnets to it.", correct: false,
          why: "A NAT gateway translates IPv4 addresses (and offers NAT64 for IPv6 clients reaching IPv4 targets). It is not the tool for plain outbound-only IPv6 to IPv6 destinations." },
        { text: "Route <code>::/0</code> to the internet gateway and rely on the instances having no public IPv4 address.", correct: false,
          why: "IPv6 addresses are already public. A route to a normal internet gateway would let the internet start connections to them, which the requirement forbids." },
        { text: "Create an interface VPC endpoint for the vendor's download site in each private subnet.", correct: false,
          why: "Interface endpoints reach AWS services and PrivateLink endpoint services, not arbitrary internet sites." }
      ],
      decider: "<b>IPv6, outbound only</b>. That pairing is exactly what the egress-only internet gateway exists for.",
      takeaway: "Outbound-only internet access: NAT gateway for IPv4, egress-only internet gateway for IPv6.",
      refs: [
        { label: "Amazon VPC User Guide: Egress-only internet gateways", url: "https://docs.aws.amazon.com/vpc/latest/userguide/egress-only-internet-gateway.html" }
      ]
    },

    {
      id: "m02-q07",
      task: "4.4",
      topic: "NAT and endpoints",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's highlight-encoding instances run in private subnets and read several terabytes a day from S3 buckets in the same Region. All of it currently flows through a NAT gateway, and the NAT data-processing charge is now the largest line on the networking bill.</p>" +
        "<p>Which solution reduces this cost MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create an S3 gateway endpoint and associate it with the private subnets' route tables.", correct: true,
          why: "A gateway endpoint adds a route for the S3 prefix list to the route tables. That route is more specific than <code>0.0.0.0/0</code>, so S3 traffic bypasses the NAT gateway. Gateway endpoints have no hourly or per-GB charge." },
        { text: "Create an S3 interface endpoint in each private subnet and use its DNS name from the instances.", correct: false,
          why: "It also keeps traffic off the NAT gateway, but interface endpoints are billed per hour per AZ and per GB processed. For traffic that starts inside the VPC, the free gateway endpoint is cheaper." },
        { text: "Replace the NAT gateway with a NAT instance on a small instance type.", correct: false,
          why: "Cheaper per hour perhaps, but you take on patching and failover, and a small instance cannot carry terabytes a day. The traffic still takes the long way round." },
        { text: "Move the instances into public subnets so that they reach S3 through the internet gateway.", correct: false,
          why: "This exposes the fleet to the internet to save money, which weakens security, and still costs more effort than a free endpoint that solves it outright." }
      ],
      decider: "<b>S3 in the same Region, traffic from inside the VPC, cost</b>. That is the gateway endpoint's home ground: free and route-based.",
      takeaway: "S3 or DynamoDB traffic from inside a VPC: gateway endpoint, free, no NAT charges.",
      refs: [
        { label: "AWS PrivateLink Guide: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }
      ]
    },

    {
      id: "m02-q08",
      task: "3.4",
      topic: "NAT and endpoints",
      qualifier: "",
      stem: "<p>Courtside's on-premises video studio is connected to the arena VPC by a Direct Connect private virtual interface. The VPC already has an S3 gateway endpoint that its instances use. The studio now must upload footage to S3 using private IP addresses only, through the existing connection, with no traffic over the public internet.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create an S3 interface endpoint in the VPC and have the studio use the endpoint's DNS name.", correct: true,
          why: "An interface endpoint is a set of ENIs with private IP addresses in your subnets, so anything that can route to the VPC, including on-premises networks over Direct Connect or VPN, can reach it." },
        { text: "Add the studio's CIDR block to the S3 gateway endpoint's route table associations.", correct: false,
          why: "A gateway endpoint is only a route-table target for traffic that starts inside the VPC. Traffic arriving from on premises cannot be forwarded through it." },
        { text: "Route the studio's traffic to a NAT gateway in the VPC, which forwards it to S3.", correct: false,
          why: "Traffic from on premises cannot use a NAT gateway to reach the internet or S3 this way, and NAT would send it to public S3 endpoints anyway." },
        { text: "Create a Direct Connect public virtual interface and send uploads to the S3 public endpoints.", correct: false,
          why: "A public VIF avoids the internet but uses public IP addresses for S3. The requirement says private IP addresses through the existing connection." }
      ],
      decider: "<b>From on premises, private IPs</b>. The gateway endpoint is the obvious answer for S3, but it serves only traffic that starts inside the VPC.",
      takeaway: "Gateway endpoints serve the VPC itself; reaching S3 privately from on premises or peered networks needs an interface endpoint.",
      refs: [
        { label: "Amazon S3 User Guide: AWS PrivateLink for Amazon S3", url: "https://docs.aws.amazon.com/AmazonS3/latest/userguide/privatelink-interface-endpoints.html" }
      ]
    },

    {
      id: "m02-q09",
      task: "1.2",
      topic: "NAT and endpoints",
      qualifier: "",
      stem: "<p>Courtside's payroll instances run in private subnets with no NAT gateway and reach S3 through a gateway endpoint. The security team must make sure that the instances can use only the <code>courtside-payroll</code> bucket through the endpoint, and that the bucket can be reached only through that endpoint.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Attach an endpoint policy to the gateway endpoint that allows S3 actions only on <code>courtside-payroll</code> and its objects.", correct: true,
          why: "An endpoint policy is a resource policy on the endpoint that limits what can be done through it. Requests through the endpoint to any other bucket are denied, so data cannot leave to a bucket the attacker controls." },
        { text: "Add a statement to the bucket policy that denies all access unless <code>aws:SourceVpce</code> equals the endpoint ID.", correct: true,
          why: "This is the other half: the bucket itself rejects requests that did not arrive through the endpoint. The endpoint policy guards the path out of the VPC; the bucket policy guards the bucket." },
        { text: "Attach a security group to the gateway endpoint that allows HTTPS only to the bucket.", correct: false,
          why: "Gateway endpoints are route-table targets, not network interfaces, so they cannot have security groups. Interface endpoints do." },
        { text: "Add network ACL rules that allow outbound HTTPS only to the IP addresses of <code>courtside-payroll</code>.", correct: false,
          why: "S3 does not give each bucket its own fixed IP addresses; all buckets share the service's address ranges. A NACL cannot tell one bucket from another." },
        { text: "Add a statement to the bucket policy that denies access unless <code>aws:SourceIp</code> is in the VPC CIDR block.", correct: false,
          why: "When requests come through a VPC endpoint, <code>aws:SourceIp</code> is not the way to identify them; use <code>aws:SourceVpce</code> or <code>aws:SourceVpc</code> instead." }
      ],
      decider: "<b>Only this bucket</b> and <b>only through this endpoint</b>: two directions, two policies.",
      takeaway: "Endpoint policy limits what leaves through the endpoint; a bucket policy with aws:SourceVpce limits who gets in.",
      refs: [
        { label: "AWS PrivateLink Guide: Gateway endpoints for Amazon S3", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/vpc-endpoints-s3.html" }
      ]
    },

    {
      id: "m02-q10",
      task: "4.4",
      topic: "NAT and endpoints",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's stats service runs in private subnets in three Availability Zones. The VPC and the external API use IPv4 only, and the instances must not have public IP addresses. They call DynamoDB heavily and also call an external sports-data API on the internet. All traffic leaves through one NAT gateway in the first AZ. Finance wants lower data charges, and operations wants an AZ failure not to cut off the other AZs.</p>" +
        "<p>Which combination of actions meets these requirements MOST cost-effectively?</p>",
      select: 2,
      options: [
        { text: "Create a DynamoDB gateway endpoint and associate it with the private route tables.", correct: true,
          why: "DynamoDB traffic stops passing through the NAT gateway, removing its per-GB processing charge, and gateway endpoints are free." },
        { text: "Create a NAT gateway in each AZ and give each AZ's private subnets a route table that targets its own NAT gateway.", correct: true,
          why: "A NAT gateway is a zonal resource. With one per AZ, traffic no longer crosses AZs to reach NAT (cross-AZ data is billed), and losing one AZ no longer cuts off the internet for the others." },
        { text: "Create a DynamoDB interface endpoint in each AZ.", correct: false,
          why: "It also bypasses NAT, but interface endpoints add an hourly and per-GB charge. The gateway endpoint does the same job for traffic from inside the VPC at no charge." },
        { text: "Replace the NAT gateway with an egress-only internet gateway.", correct: false,
          why: "An egress-only internet gateway handles IPv6 only. The instances and the external API use IPv4 here." },
        { text: "Replace the NAT gateway with one NAT instance in the first AZ.", correct: false,
          why: "It keeps the single point of failure and the cross-AZ traffic, and adds patching and scaling work." }
      ],
      decider: "<b>Lower data charges</b> plus <b>survive an AZ failure</b>. Endpoints cut NAT processing; per-AZ NAT cuts cross-AZ transfer and the single point of failure.",
      takeaway: "One NAT gateway per AZ with per-AZ route tables; send S3 and DynamoDB through gateway endpoints.",
      refs: [
        { label: "Amazon VPC User Guide: NAT gateways", url: "https://docs.aws.amazon.com/vpc/latest/userguide/vpc-nat-gateway.html" },
        { label: "AWS PrivateLink Guide: Gateway endpoints", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/gateway-endpoints.html" }
      ]
    },

    /* ---------- Connecting VPCs ---------- */

    {
      id: "m02-q11",
      task: "1.2",
      topic: "Connecting VPCs",
      qualifier: "",
      stem: "<p>Courtside sells a live-odds API to sportsbooks. Each sportsbook runs in its own AWS account, and many of their VPCs use the same <code>10.0.0.0/16</code> CIDR block as Courtside's VPC. Customers must reach only the odds API, over private connectivity, and must not gain any route into the rest of Courtside's network.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Put the API behind a Network Load Balancer, create a VPC endpoint service, and have each customer create an interface endpoint to it.", correct: true,
          why: "PrivateLink exposes one service, not a network. The customer gets ENIs with addresses from its own subnets, so overlapping CIDR blocks do not matter, and traffic can only start on the customer side toward that one service." },
        { text: "Create a VPC peering connection with each customer VPC and restrict access with security groups.", correct: false,
          why: "Peering cannot connect VPCs with overlapping CIDR blocks, and it joins whole networks, so security groups would be the only thing keeping customers out of the rest." },
        { text: "Attach every customer VPC to a shared transit gateway with a dedicated route table per customer.", correct: false,
          why: "Overlapping CIDR blocks break plain routing through a transit gateway, and this connects networks, not one service. (Since October 2026 transit gateway attachments can apply managed 1:1 NAT for overlapping ranges, but that still joins networks rather than exposing one API, and the 2022 exam predates it.)" },
        { text: "Expose the API through a public Application Load Balancer that allows only the customers' NAT IP addresses.", correct: false,
          why: "That sends traffic over the public internet, which breaks the private-connectivity requirement." }
      ],
      decider: "<b>Overlapping CIDRs</b> and <b>only the API</b>. Both rule out network-level joins and point to PrivateLink.",
      takeaway: "Expose one service to many VPCs, overlap or not: NLB + endpoint service (PrivateLink).",
      refs: [
        { label: "AWS PrivateLink Guide: Share your services", url: "https://docs.aws.amazon.com/vpc/latest/privatelink/privatelink-share-your-services.html" }
      ]
    },

    {
      id: "m02-q12",
      task: "4.4",
      topic: "Connecting VPCs",
      qualifier: "most cost-effective",
      stem: "<p>Courtside has three VPCs in one Region: <code>arena</code>, <code>stats</code> and <code>media</code>, with non-overlapping CIDR blocks. <code>arena</code> is peered with <code>stats</code>, and <code>stats</code> is peered with <code>media</code>. Instances in <code>arena</code> cannot reach <code>media</code>. No more VPCs are planned and there is no on-premises network.</p>" +
        "<p>Which solution gives <code>arena</code> access to <code>media</code> MOST cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create a VPC peering connection between <code>arena</code> and <code>media</code> and add routes on both sides.", correct: true,
          why: "Peering is non-transitive, so the path through <code>stats</code> can never work. For three VPCs a full mesh is three peerings, and peering has no hourly charge; in the same AZ there is no data charge either." },
        { text: "Add routes in <code>arena</code> and <code>media</code> that send each other's CIDR through the existing peerings to <code>stats</code>.", correct: false,
          why: "VPC peering does not forward traffic from one peering connection to another. These routes would drop the traffic." },
        { text: "Replace the peerings with a transit gateway and attach all three VPCs.", correct: false,
          why: "A transit gateway works and scales better, but each attachment costs per hour plus per GB processed. For three fixed VPCs, peering is cheaper." },
        { text: "Create a PrivateLink endpoint service in <code>media</code> and an interface endpoint in <code>arena</code>.", correct: false,
          why: "PrivateLink exposes a single service behind a load balancer and costs per hour and per GB. The need is general VPC-to-VPC access." }
      ],
      decider: "<b>Three VPCs, no growth, cost</b>. The default \"use a transit gateway\" answer flips to peering when the mesh is tiny and fixed.",
      takeaway: "Peering is non-transitive and cheap; transit gateway earns its cost when VPC count grows or on-premises joins.",
      refs: [
        { label: "Amazon VPC Peering Guide: What is VPC peering?", url: "https://docs.aws.amazon.com/vpc/latest/peering/what-is-vpc-peering.html" }
      ]
    },

    {
      id: "m02-q13",
      task: "3.4",
      topic: "Connecting VPCs",
      qualifier: "least operational overhead",
      stem: "<p>Courtside now has 40 VPCs in many accounts of its AWS Organization, joined by a growing web of peering connections, plus two Site-to-Site VPN connections to the league office. The network team must connect every VPC and the office through one central point, keep routing manageable, and let accounts attach their own VPCs.</p>" +
        "<p>Which combination of actions meets these requirements with the LEAST operational overhead?</p>",
      select: 2,
      options: [
        { text: "Create a transit gateway in a network account and attach the VPN connections to it.", correct: true,
          why: "A transit gateway is a regional hub: VPCs, VPNs and Direct Connect gateways attach to it, and its route tables decide who reaches whom. One attachment per network replaces dozens of peerings." },
        { text: "Share the transit gateway with the organization through AWS Resource Access Manager so that each account can attach its VPCs.", correct: true,
          why: "RAM shares the transit gateway across accounts. Member accounts create their own attachments without the network team building each connection." },
        { text: "Add peering connections so that every VPC is peered with every other VPC.", correct: false,
          why: "A full mesh of 40 VPCs is 780 peerings, and peering still does not carry VPN traffic between VPCs. The operational load grows with the square of the count." },
        { text: "Use VPC sharing to put all workloads in subnets of one shared VPC.", correct: false,
          why: "VPC sharing is a real pattern, but moving every workload into one VPC is a large migration and does not by itself connect the office VPNs to existing VPCs." },
        { text: "Create a Direct Connect gateway and associate every VPC's virtual private gateway with it.", correct: false,
          why: "A Direct Connect gateway connects Direct Connect to VPCs; it does not route VPC-to-VPC traffic, and the office uses VPN here." }
      ],
      decider: "<b>40 VPCs, many accounts, VPN</b>. Hub-and-spoke routing points to a transit gateway; many accounts point to RAM.",
      takeaway: "Many VPCs plus on premises: transit gateway, shared with RAM.",
      refs: [
        { label: "Amazon VPC Transit Gateways: What is a transit gateway?", url: "https://docs.aws.amazon.com/vpc/latest/tgw/what-is-transit-gateway.html" }
      ]
    },

    {
      id: "m02-q14",
      task: "3.4",
      topic: "Connecting VPCs",
      qualifier: "",
      stem: "<p>Courtside must send all traffic entering its production VPC from the internet through a fleet of third-party firewall appliances that the security team already licenses. The fleet must scale out, and traffic must reach the appliances unchanged so that they see original source and destination addresses.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Deploy the appliances behind a Gateway Load Balancer and route ingress traffic through Gateway Load Balancer endpoints.", correct: true,
          why: "A Gateway Load Balancer is built for transparent inspection: it hands packets to appliances unchanged (wrapped in GENEVE) and spreads them across the fleet, and its endpoints act as route-table targets that steer traffic through it." },
        { text: "Deploy AWS Network Firewall in a dedicated firewall subnet and route ingress traffic through it.", correct: false,
          why: "Network Firewall is the managed choice when you do not need a specific vendor. The requirement is to use the team's existing third-party appliances." },
        { text: "Deploy the appliances behind a Network Load Balancer and point the internet gateway route at it.", correct: false,
          why: "An NLB is a target for connections to a service, not a transparent bump in the wire, and it cannot be a target in an ingress route table." },
        { text: "Attach AWS WAF to the internet gateway with rules that forward traffic to the appliances.", correct: false,
          why: "AWS WAF attaches to CloudFront, ALB, API Gateway and similar, not to an internet gateway, and it does not forward traffic to appliances." }
      ],
      decider: "<b>Third-party appliances, unchanged traffic, scale out</b>. That combination is the Gateway Load Balancer's job.",
      takeaway: "Third-party inline appliances: Gateway Load Balancer. Managed firewall with no vendor requirement: AWS Network Firewall.",
      refs: [
        { label: "Elastic Load Balancing: What is a Gateway Load Balancer?", url: "https://docs.aws.amazon.com/elasticloadbalancing/latest/gateway/introduction.html" }
      ]
    },

    /* ---------- Hybrid connectivity ---------- */

    {
      id: "m02-q15",
      task: "1.2",
      topic: "Hybrid connectivity",
      qualifier: "",
      stem: "<p>Courtside's league office connects to AWS over a 1 Gbps dedicated Direct Connect connection. A new league rule requires that all data between the office and the VPC be encrypted in transit at the network layer. The office wants to keep Direct Connect's consistent performance.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run an AWS Site-to-Site VPN connection over the Direct Connect connection.", correct: true,
          why: "Direct Connect is a private link but is not encrypted by default. An IPsec VPN that runs over it adds encryption while traffic still rides the dedicated connection rather than the internet. In practice the VPN needs a different virtual interface underneath: a public VIF to reach the public VPN endpoints, or (since 2022) a private IP VPN over a transit VIF to a transit gateway. The exam expects the pattern \"VPN over Direct Connect\", not the VIF detail." },
        { text: "Turn on encryption for the virtual interface in the Direct Connect console.", correct: false,
          why: "There is no encryption switch on a virtual interface. Encryption comes from IPsec VPN over the link, or MACsec on supported 10 Gbps and faster dedicated connections (not this 1 Gbps one)." },
        { text: "Replace the dedicated connection with a hosted connection from an AWS Direct Connect Partner.", correct: false,
          why: "Hosted versus dedicated changes who owns the port and which speeds are offered, not whether traffic is encrypted." },
        { text: "Replace Direct Connect with a Site-to-Site VPN over the internet.", correct: false,
          why: "That encrypts the traffic but gives up the consistent performance the office wants to keep." }
      ],
      decider: "<b>Encrypted</b> and <b>keep Direct Connect</b>. Direct Connect alone is not encrypted, and VPN alone gives up consistency; VPN over Direct Connect does both.",
      takeaway: "Direct Connect is private, not encrypted. Need both: IPsec VPN over Direct Connect.",
      refs: [
        { label: "AWS Direct Connect User Guide: What is Direct Connect?", url: "https://docs.aws.amazon.com/directconnect/latest/UserGuide/Welcome.html" }
      ]
    },

    {
      id: "m02-q16",
      task: "3.4",
      topic: "Hybrid connectivity",
      qualifier: "",
      stem: "<p>Courtside is moving its referee-scheduling system to AWS. The office must be connected to the VPC within a week for testing. For production, starting in three months, the connection must give consistent throughput and latency, and must stay up if the primary link fails.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Set up an AWS Site-to-Site VPN connection to the VPC now.", correct: true,
          why: "A Site-to-Site VPN runs over the existing internet connection and can be up in hours, which meets the one-week deadline." },
        { text: "Order a Direct Connect connection for production and keep the Site-to-Site VPN as a backup path.", correct: true,
          why: "Direct Connect gives consistent performance but can take weeks to provision, which fits the three-month window. Keeping the VPN as backup covers a Direct Connect failure at low cost." },
        { text: "Order a Direct Connect connection and use it for testing as well.", correct: false,
          why: "A new Direct Connect connection usually takes longer than a week to deliver, so it cannot meet the testing deadline." },
        { text: "Use AWS Client VPN for the office connection.", correct: false,
          why: "Client VPN connects individual users' devices, not a whole office network, and it runs over the internet, so it does not give consistent throughput." },
        { text: "Use two Site-to-Site VPN connections over the internet for production.", correct: false,
          why: "Redundant, but still over the internet, so throughput and latency are not consistent." }
      ],
      decider: "<b>Within a week</b> rules out Direct Connect for now; <b>consistent throughput</b> rules out VPN alone for production.",
      takeaway: "VPN is fast to set up; Direct Connect is consistent but slow to provision. Common pattern: VPN now, then Direct Connect primary with VPN backup.",
      refs: [
        { label: "AWS Site-to-Site VPN User Guide: What is Site-to-Site VPN?", url: "https://docs.aws.amazon.com/vpn/latest/s2svpn/VPC_VPN.html" },
        { label: "AWS Direct Connect User Guide: What is Direct Connect?", url: "https://docs.aws.amazon.com/directconnect/latest/UserGuide/Welcome.html" }
      ]
    },

    {
      id: "m02-q17",
      task: "1.2",
      topic: "Hybrid connectivity",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's 60 scouts travel constantly and work from hotel networks. They need secure access from their laptops to an internal scouting app in a private subnet. Access must use the company's existing identity provider, and the IT team does not want to run VPN servers.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Set up AWS Client VPN with federated authentication through the identity provider.", correct: true,
          why: "Client VPN is a managed, scalable remote-access VPN for individual devices. It supports SAML-based federated authentication, and AWS runs the endpoints." },
        { text: "Set up an AWS Site-to-Site VPN connection for each scout's laptop.", correct: false,
          why: "Site-to-Site VPN connects networks through a customer gateway device, not individual roaming laptops." },
        { text: "Run an open-source VPN server on EC2 instances in a public subnet.", correct: false,
          why: "It works, but the team would patch, scale and keep it available, which is exactly what they want to avoid." },
        { text: "Order a hosted Direct Connect connection for the scouting department.", correct: false,
          why: "Direct Connect links a fixed location to AWS. Scouts move between hotel networks." }
      ],
      decider: "<b>Laptops from anywhere</b> and <b>no VPN servers</b>. Per-user remote access, managed: Client VPN.",
      takeaway: "Client VPN connects people's devices; Site-to-Site VPN connects networks.",
      refs: [
        { label: "AWS Client VPN Administrator Guide: What is AWS Client VPN?", url: "https://docs.aws.amazon.com/vpn/latest/clientvpn-admin/what-is.html" }
      ]
    },

    {
      id: "m02-q18",
      task: "3.4",
      topic: "Hybrid connectivity",
      qualifier: "",
      stem: "<p>Courtside's office connects to the arena VPC over Site-to-Site VPN. Office servers must resolve names in the Route 53 private hosted zone <code>arena.internal</code>. Instances in the VPC must resolve names in the office domain <code>office.courtside.local</code>, which only the office DNS servers know.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Create a Route 53 Resolver inbound endpoint and have the office DNS servers forward <code>arena.internal</code> queries to its IP addresses.", correct: true,
          why: "An inbound endpoint puts ENIs with private IP addresses in the VPC that accept DNS queries from outside. Office servers forward to them and get answers from the private hosted zone." },
        { text: "Create a Route 53 Resolver outbound endpoint and a forwarding rule that sends <code>office.courtside.local</code> queries to the office DNS servers.", correct: true,
          why: "An outbound endpoint lets the VPC resolver send queries out of the VPC. The forwarding rule names the domain and the target servers, so VPC instances can resolve office names." },
        { text: "Associate the private hosted zone with the office network.", correct: false,
          why: "Private hosted zones can be associated only with VPCs, not with on-premises networks." },
        { text: "Point the office DNS servers at the VPC's <code>.2</code> resolver address over the VPN.", correct: false,
          why: "The VPC's built-in resolver answers only queries that come from inside the VPC. Queries from on premises need an inbound endpoint." },
        { text: "Create a public hosted zone for <code>office.courtside.local</code> and copy the office records into it.", correct: false,
          why: "That publishes internal names to the internet and leaves two copies to keep in sync." }
      ],
      decider: "<b>Both directions</b>: into the VPC needs an inbound endpoint, out of the VPC needs an outbound endpoint plus a rule.",
      takeaway: "Resolver inbound endpoint: on premises resolves AWS names. Outbound endpoint plus forwarding rule: VPC resolves on-premises names.",
      refs: [
        { label: "Route 53 Developer Guide: What is Route 53 Resolver?", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver.html" }
      ]
    },

    /* ---------- Operations and access ---------- */

    {
      id: "m02-q19",
      task: "1.2",
      topic: "Operations and access",
      qualifier: "",
      stem: "<p>Courtside's operators reach private EC2 instances through a bastion host on port 22. Auditors want no inbound ports open at all, no SSH keys to manage, and a record of who opened each session. The instances run in private subnets with no NAT gateway and no internet access, on an AMI that already includes the SSM Agent.</p>" +
        "<p>Which combination of actions meets these requirements?</p>",
      select: 2,
      options: [
        { text: "Attach an instance profile whose role includes the <code>AmazonSSMManagedInstanceCore</code> managed policy.", correct: true,
          why: "Session Manager works through the SSM Agent, which needs IAM permissions to register the instance and open session channels. The agent connects outward, so no inbound port is needed." },
        { text: "Create interface VPC endpoints for the Systems Manager services (<code>ssm</code>, <code>ssmmessages</code>) in the private subnets.", correct: true,
          why: "With no NAT gateway, the agent cannot reach the Systems Manager public endpoints. Interface endpoints give it a private path to those services. SSM Agent 3.3.40.0 and later uses <code>ssmmessages</code> in place of <code>ec2messages</code>; older agents (and 2022-era exam material) also need an <code>ec2messages</code> endpoint. Who opened each session is recorded in CloudTrail and Session Manager history without extra endpoints; streaming session output to CloudWatch Logs or S3 would also need <code>logs</code> or <code>s3</code> (and <code>kms</code> if encrypted) endpoints." },
        { text: "Create a gateway VPC endpoint for Systems Manager in the private route tables.", correct: false,
          why: "Gateway endpoints exist only for S3 and DynamoDB. Systems Manager is reached through interface endpoints." },
        { text: "Allow inbound TCP 22 from the bastion's security group and move the bastion to a private subnet.", correct: false,
          why: "That keeps an inbound port and SSH keys, the two things auditors want gone." },
        { text: "Associate an Elastic IP address with each instance so the agent can reach Systems Manager.", correct: false,
          why: "A public address on a subnet with no internet gateway route does nothing, and it would expose the instances if one were added." }
      ],
      decider: "<b>No inbound ports, no keys, no internet</b>. Session Manager removes the ports and keys; the no-internet constraint adds the interface endpoints.",
      takeaway: "Session Manager needs the agent, an instance profile, and a path to SSM (NAT or interface endpoints); no bastion, no port 22.",
      refs: [
        { label: "Systems Manager User Guide: Session Manager", url: "https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html" }
      ]
    },

    {
      id: "m02-q20",
      task: "3.4",
      topic: "Operations and access",
      qualifier: "",
      stem: "<p>Courtside is about to launch a new booking service. Before any traffic runs, the team wants to confirm that the current security groups, network ACLs and route tables allow an instance in the app subnet to reach the database instance on TCP 5432, and if not, which component blocks it. The application is not deployed yet.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run a path analysis in VPC Reachability Analyzer from the app instance to the database instance on TCP 5432.", correct: true,
          why: "Reachability Analyzer checks the configuration (routes, security groups, NACLs, gateways) without sending packets, and names the component that blocks a path." },
        { text: "Turn on VPC Flow Logs for the subnets and look for <code>REJECT</code> records on port 5432.", correct: false,
          why: "Flow logs record traffic that actually happens. With no application running there is nothing to log, and a reject record does not name which rule caused it." },
        { text: "Search AWS CloudTrail for denied API calls between the two instances.", correct: false,
          why: "CloudTrail records API calls to AWS, not packets between instances." },
        { text: "Set up VPC Traffic Mirroring from the app instance to a packet-capture appliance.", correct: false,
          why: "Traffic Mirroring copies real packets for deep inspection. There is no traffic yet, and it does not analyse configuration." }
      ],
      decider: "<b>Before any traffic runs</b>. Flow logs are the usual answer for connectivity problems, but they need real traffic; configuration analysis without packets is Reachability Analyzer.",
      takeaway: "Reachability Analyzer: analyse the configured path, no traffic needed. Flow Logs: record what traffic actually did.",
      refs: [
        { label: "Reachability Analyzer: What is Reachability Analyzer?", url: "https://docs.aws.amazon.com/vpc/latest/reachability/what-is-reachability-analyzer.html" },
        { label: "Amazon VPC User Guide: VPC Flow Logs", url: "https://docs.aws.amazon.com/vpc/latest/userguide/flow-logs.html" }
      ]
    }

  ]
};
