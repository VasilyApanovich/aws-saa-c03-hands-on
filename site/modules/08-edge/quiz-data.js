/* Module 8 question bank: DNS and edge.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m08"] = {
  title: "DNS and edge",
  questions: [

    /* ---------- Records and zones ---------- */

    {
      id: "m08-q01",
      task: "3.4",
      topic: "Zones and hybrid DNS",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is moving its public site to an Application Load Balancer in <code>us-west-2</code>. Fans type the bare domain <code>courtside.example</code>, with no <code>www</code>, and the zone is hosted in Amazon Route 53. The load balancer's IP addresses change over time.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create an alias A record at the zone apex that targets the load balancer.", correct: true,
          why: "An alias record is a Route 53 extension that is allowed at the zone apex, follows the load balancer's changing IPs automatically, and Route 53 does not charge for alias queries to AWS resources such as an ALB." },
        { text: "Create a CNAME record at the zone apex that points to the load balancer's DNS name.", correct: false,
          why: "DNS forbids a CNAME at the zone apex, because the apex must also hold the SOA and NS records and a CNAME cannot coexist with other records for the same name." },
        { text: "Create an A record at the zone apex that lists the load balancer's current IP addresses.", correct: false,
          why: "The ALB's addresses change as it scales and is maintained, so a hard-coded A record would eventually send fans to addresses that no longer belong to it." },
        { text: "Attach Elastic IP addresses to the load balancer and create an A record for them.", correct: false,
          why: "An Application Load Balancer cannot take Elastic IP addresses (a Network Load Balancer can). Even if it could, alias already solves the problem with no extra resource." }
      ],
      decider: "<b>Bare domain</b> plus a target whose <b>IPs change</b>. The apex rules out CNAME and changing IPs rule out a static A record, leaving alias.",
      takeaway: "Alias works at the apex, tracks AWS targets automatically and is free for queries to AWS resources; CNAME works only for subdomains.",
      refs: [{ label: "Route 53 Developer Guide: Choosing between alias and non-alias records", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resource-record-sets-choosing-alias-non-alias.html" }]
    },

    {
      id: "m08-q02",
      task: "1.2",
      topic: "Zones and hybrid DNS",
      qualifier: "",
      stem: "<p>Courtside created a Route 53 private hosted zone <code>stats.internal</code> and associated it with the VPC that runs its scoring services. Instances in the VPC still cannot resolve <code>db.stats.internal</code>; queries return no answer. The records exist and are correct.</p>" +
        "<p>Which combination of VPC settings must be enabled for the private hosted zone to work?</p>",
      select: 2,
      options: [
        { text: "DNS resolution (<code>enableDnsSupport</code>) on the VPC.", correct: true,
          why: "This turns on the Route 53 Resolver at the VPC base address plus two. Without it, instances have no Amazon-provided resolver to ask, so private zones cannot be answered." },
        { text: "DNS hostnames (<code>enableDnsHostnames</code>) on the VPC.", correct: true,
          why: "Route 53 requires both VPC DNS attributes to be true for a private hosted zone to be used from that VPC." },
        { text: "An internet gateway attached to the VPC and a route to it.", correct: false,
          why: "Private hosted zones are answered by the in-VPC Resolver and never need internet access. An internet gateway would not change name resolution." },
        { text: "A Route 53 Resolver inbound endpoint in two subnets of the VPC.", correct: false,
          why: "Inbound endpoints let networks outside the VPC, such as an on-premises data centre, send queries in. Instances inside the VPC already reach the Resolver directly." },
        { text: "A DHCP options set that points instances at a self-managed DNS server.", correct: false,
          why: "This would move instances away from the Amazon-provided resolver, which is the only thing that can answer the private hosted zone, making the problem worse." }
      ],
      decider: "<b>Private hosted zone associated but no answers</b>. When the zone and records are right, the gap is the two VPC DNS attributes.",
      takeaway: "A private hosted zone needs the VPC association plus enableDnsSupport and enableDnsHostnames set to true.",
      refs: [{ label: "Route 53 Developer Guide: Working with private hosted zones", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/hosted-zones-private.html" }]
    },

    /* ---------- Routing policies ---------- */

    {
      id: "m08-q03",
      task: "3.4",
      topic: "Routing and failover",
      qualifier: "",
      stem: "<p>Courtside's live scoreboard API runs in identical stacks in <code>us-east-1</code>, <code>eu-west-1</code> and <code>ap-southeast-2</code>. Fans should reach whichever stack gives them the fastest response. Network conditions on the internet change during the day.</p>" +
        "<p>Which Route 53 routing policy meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Latency-based routing with one record per Region.", correct: true,
          why: "Latency routing answers with the Region that AWS measures as lowest latency from the resolver's network, and those measurements are updated over time, so it follows real network performance rather than a map." },
        { text: "Geolocation routing with one record per continent.", correct: false,
          why: "Geolocation picks by where the user is, not by how fast the path is. A fan near a border, or on a congested route, could be sent to a slower Region." },
        { text: "Weighted routing with equal weights for the three Regions.", correct: false,
          why: "Weighted routing splits traffic by proportion with no regard for where the user is, so two thirds of fans would go to a distant Region." },
        { text: "Multivalue answer routing with one record per Region.", correct: false,
          why: "Multivalue returns several healthy records and lets the client pick, which spreads load but does nothing to choose the fastest Region." }
      ],
      decider: "<b>Fastest response</b> and <b>network conditions change</b>. The goal is performance, not geography, so latency routing.",
      takeaway: "Latency routing optimises for speed; geolocation routing is for who is allowed or required to see what.",
      refs: [{ label: "Route 53 Developer Guide: Choosing a routing policy", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy.html" }]
    },

    {
      id: "m08-q04",
      task: "2.2",
      topic: "Routing and failover",
      qualifier: "",
      stem: "<p>Broadcast rights mean Courtside must serve a German-language site, hosted in <code>eu-central-1</code>, to every viewer in Germany and Austria, even when another Region would answer faster. Viewers everywhere else use the main site in <code>us-east-1</code>. A recent test from a country with no record returned no answer at all.</p>" +
        "<p>Which configuration meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Geolocation records for Germany and Austria pointing to <code>eu-central-1</code>, plus a Default geolocation record pointing to <code>us-east-1</code>.", correct: true,
          why: "Geolocation maps a user's location to a record deterministically, which is what a rights rule needs. The Default record catches every location without a specific match; without it, Route 53 returns no answer for those users, which is the failure the test showed." },
        { text: "Latency records for <code>eu-central-1</code> and <code>us-east-1</code>, with health checks on both.", correct: false,
          why: "Latency routing could send a German viewer to <code>us-east-1</code> if that path measured faster, which breaks the rights rule. The stem says the rule holds even when another Region is faster." },
        { text: "Geoproximity records for both Regions, with a positive bias on <code>eu-central-1</code>.", correct: false,
          why: "Geoproximity draws boundaries by distance and bias, not by country borders, so it cannot guarantee that every viewer in Germany and Austria, and nobody outside them, gets the German site." },
        { text: "Geolocation records for Germany and Austria and a separate geolocation record for every other country.", correct: false,
          why: "This could work only until a location is missed, and it is far more work to maintain. The Default record exists precisely to cover unmatched locations." }
      ],
      decider: "<b>Must serve, even when another Region would answer faster</b> rules out latency; <b>returned no answer</b> points at the missing Default record.",
      takeaway: "Geolocation is for compliance and localisation by country or continent; always add a Default record or unmatched users get no answer.",
      refs: [{ label: "Route 53 Developer Guide: Geolocation routing", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-geo.html" }]
    },

    {
      id: "m08-q05",
      task: "3.4",
      topic: "Routing and failover",
      qualifier: "least operational overhead",
      stem: "<p>Courtside has built a new version of its box-score service behind a second load balancer. The team wants to send about 5 percent of public traffic to the new version for a week, then raise the share gradually, without changing any client code.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Create two weighted alias records for the same name, with weights of 95 and 5, and adjust the weights over time.", correct: true,
          why: "Weighted routing returns each record in proportion to its weight, so changing two numbers shifts the split. Clients keep using the same name, and alias tracks each load balancer automatically." },
        { text: "Create two multivalue answer records for the same name, one per load balancer.", correct: false,
          why: "Multivalue answer returns up to eight healthy records and lets the client choose, giving roughly even spread with no control over the percentage." },
        { text: "Create two failover records, with the new version as secondary.", correct: false,
          why: "Failover sends all traffic to the primary while it is healthy and none to the secondary, so the new version would get 0 percent, not 5." },
        { text: "Create two latency records, one per load balancer, in the same Region.", correct: false,
          why: "Latency routing chooses between Regions; two records in the same Region give no way to set a percentage." }
      ],
      decider: "<b>About 5 percent</b>, then <b>raise the share gradually</b>. A controlled proportion is exactly what weights express.",
      takeaway: "Weighted routing is the DNS tool for canary and blue/green shifts; multivalue is a crude, uncontrolled spread.",
      refs: [{ label: "Route 53 Developer Guide: Weighted routing", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-weighted.html" }]
    },

    {
      id: "m08-q06",
      task: "2.2",
      topic: "Routing and failover",
      qualifier: "most cost-effective",
      stem: "<p>Courtside runs six small EC2 instances, each with an Elastic IP address, that serve a lightweight stats feed. There is no load balancer, and the budget does not allow one or any other service with an hourly charge. Clients should receive several addresses and should never be given an address of an instance that is down.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create one multivalue answer record per instance, each with its own Route 53 health check.", correct: true,
          why: "Multivalue answer returns up to eight healthy records chosen at random, and leaves out any record whose health check fails. It is a cheap way to get some availability and spread without a load balancer." },
        { text: "Create one simple record that lists all six IP addresses as values.", correct: false,
          why: "A simple record returns every value and cannot be health checked, so clients would keep receiving the addresses of failed instances." },
        { text: "Create six weighted records with equal weights and no health checks.", correct: false,
          why: "Without health checks Route 53 has no way to know an instance is down, and weighted routing returns one record per query rather than several." },
        { text: "Create an accelerator in AWS Global Accelerator with the six instances as endpoints.", correct: false,
          why: "Global Accelerator would add health-checked failover and static IPs, but it has an hourly fee plus a data transfer premium, which the stem rules out, and the need is met in DNS." }
      ],
      decider: "<b>Several addresses</b>, <b>never a down instance</b>, and <b>no load balancer</b>. Health-checked multiple answers is multivalue.",
      takeaway: "Multivalue answer = up to eight healthy records per response; useful availability without a load balancer, but not a replacement for one.",
      refs: [{ label: "Route 53 Developer Guide: Multivalue answer routing", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-multivalue.html" }]
    },

    /* ---------- Health checks and failover ---------- */

    {
      id: "m08-q07",
      task: "2.2",
      topic: "Routing and failover",
      qualifier: "",
      stem: "<p>Courtside's ticketing site runs on an Application Load Balancer in <code>us-east-1</code>. If the site becomes unhealthy, visitors must be sent to a static \"we will be right back\" page hosted in an S3 bucket configured for website hosting. The DNS name is <code>tickets.courtside.example</code> in a public hosted zone.</p>" +
        "<p>Which combination of steps is part of the solution?</p>",
      select: 2,
      options: [
        { text: "Create a primary failover alias record that targets the load balancer, with Evaluate Target Health set to Yes.", correct: true,
          why: "The primary record must be able to report unhealthy. Evaluate Target Health on an alias to an ALB makes Route 53 consider the load balancer's own target health, so no separate health check is needed for that record." },
        { text: "Create a secondary failover alias record that targets the S3 website endpoint.", correct: true,
          why: "Route 53 returns the secondary only when the primary is unhealthy, which is active-passive failover to the static page." },
        { text: "Create two weighted records with weights of 100 for the load balancer and 0 for the bucket.", correct: false,
          why: "As written, neither record has a health check or Evaluate Target Health, so Route 53 treats the load balancer record as always healthy and never returns the weight-0 record. Weight 0 plus health checks can imitate failover, but failover records express a primary and a backup directly." },
        { text: "Create a CloudFront distribution with the bucket as its only origin and point the name at it.", correct: false,
          why: "That would send every visitor to the maintenance page all the time. Nothing in this option switches between the two targets." },
        { text: "Lower the TTL on the record to 0 so that clients never cache an unhealthy answer.", correct: false,
          why: "Alias records take the TTL of the target and you do not set it, and TTL alone does not make Route 53 return a different answer; health-checked failover records do." }
      ],
      decider: "<b>If unhealthy, send visitors to a static page</b>. One target in normal times and a backup only on failure is active-passive failover.",
      takeaway: "Active-passive: failover routing with a health-checked primary and a secondary. Active-active: any other policy with health checks on every record.",
      refs: [{ label: "Route 53 Developer Guide: Configuring DNS failover", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/dns-failover.html" }]
    },

    {
      id: "m08-q08",
      task: "2.2",
      topic: "Routing and failover",
      qualifier: "",
      stem: "<p>Courtside's internal roster service runs on instances in private subnets and is reached through a private hosted zone with failover records. The team created a Route 53 HTTP health check against the primary instance's private IP address, and it reports unhealthy all the time even though the service works.</p>" +
        "<p>What should a solutions architect do so that failover reflects the real health of the service?</p>",
      select: 1,
      options: [
        { text: "Publish a CloudWatch metric for the service, create an alarm on it, and base the Route 53 health check on that alarm.", correct: true,
          why: "Route 53 health checkers run on the internet and cannot reach private IP addresses. A health check that watches a CloudWatch alarm's state lets the private service report its health without being reachable from outside." },
        { text: "Open the instance's security group to the Route 53 health checker IP ranges.", correct: false,
          why: "The instance has only a private address in a private subnet, so there is no internet path from the health checkers no matter what the security group allows." },
        { text: "Create a calculated health check that combines the failing health check with itself.", correct: false,
          why: "A calculated health check combines the status of other checks. If its only child can never succeed, the parent cannot either." },
        { text: "Switch the records to multivalue answer routing, which does not need health checks.", correct: false,
          why: "Without health checks multivalue would keep returning a failed instance, and the problem is the health check itself, not the routing policy." }
      ],
      decider: "<b>Private IP address</b> plus a health check that is <b>always unhealthy</b>. Route 53 checkers live outside the VPC.",
      takeaway: "Route 53 health checkers cannot reach private endpoints; monitor them through a CloudWatch alarm-based health check.",
      refs: [{ label: "Route 53 Developer Guide: Types of health checks", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/health-checks-types.html" }]
    },

    /* ---------- Hybrid DNS ---------- */

    {
      id: "m08-q09",
      task: "3.4",
      topic: "Zones and hybrid DNS",
      qualifier: "",
      stem: "<p>Courtside's arena office is connected to a VPC by AWS Site-to-Site VPN. Servers in the office must resolve names in the private hosted zone <code>stats.internal</code>. Applications in the VPC must resolve names in the office's own domain <code>arena.corp</code>, which is served by DNS servers in the office.</p>" +
        "<p>Which combination of components is needed?</p>",
      select: 2,
      options: [
        { text: "A Route 53 Resolver inbound endpoint, with the office DNS servers forwarding <code>stats.internal</code> to its IP addresses.", correct: true,
          why: "An inbound endpoint gives the Resolver IP addresses inside the VPC that outside networks can reach over the VPN, so office servers can ask it about the private hosted zone." },
        { text: "A Route 53 Resolver outbound endpoint with a forwarding rule for <code>arena.corp</code> to the office DNS servers.", correct: true,
          why: "The outbound endpoint is how the Resolver sends queries out of the VPC, and the forwarding rule says which domain goes where. The rule must be associated with the VPC." },
        { text: "A public hosted zone for <code>stats.internal</code> so that the office can resolve it over the internet.", correct: false,
          why: "That would publish internal names to the whole internet, and the name is not a registered public domain. The VPN path plus an inbound endpoint keeps them private." },
        { text: "Associate the private hosted zone with the VPN connection.", correct: false,
          why: "Private hosted zones can be associated only with VPCs. A VPN connection is not something a zone can be attached to." },
        { text: "A DHCP options set that points VPC instances at the office DNS servers for every query.", correct: false,
          why: "This would send all VPC lookups over the VPN, lose the private hosted zone and AWS internal names, and break if the VPN went down. Conditional forwarding is the precise tool." }
      ],
      decider: "Two directions: <b>office resolves AWS names</b> (inbound) and <b>VPC resolves office names</b> (outbound plus rule).",
      takeaway: "Inbound endpoint = queries come in to AWS; outbound endpoint plus forwarding rule = queries go out of AWS.",
      refs: [{ label: "Route 53 Developer Guide: What is Route 53 Resolver?", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/resolver.html" }]
    },

    /* ---------- CloudFront caching ---------- */

    {
      id: "m08-q10",
      task: "3.4",
      topic: "CloudFront caching",
      qualifier: "",
      stem: "<p>Courtside serves its site through CloudFront with an S3 origin. Images and scripts never change once published. The JSON file <code>/api/scores/live.json</code> is rewritten every 20 seconds during games, but fans often see scores from minutes ago. One cache behaviour with a 24-hour default TTL covers everything.</p>" +
        "<p>Which combination of changes fixes stale scores while keeping a high cache hit ratio for the static files?</p>",
      select: 2,
      options: [
        { text: "Add a cache behaviour for the path pattern <code>/api/scores/*</code> with a cache policy whose TTLs are a few seconds.", correct: true,
          why: "Cache behaviours are matched by path pattern, each with its own cache policy. A short TTL for the scores path keeps them fresh while every other path keeps its long TTL." },
        { text: "Publish static files under versioned names, such as <code>app.3f2a.js</code>, and keep a long TTL for them.", correct: true,
          why: "A changed file gets a new name and so a new cache key, so it never needs an invalidation, and the long TTL keeps the hit ratio high." },
        { text: "Create an invalidation for <code>/*</code> every time the scores file changes.", correct: false,
          why: "Invalidating everything every 20 seconds would empty the cache of static files too, destroying the hit ratio, and invalidations beyond the monthly free allowance are charged." },
        { text: "Lower the default TTL of the single behaviour to 5 seconds.", correct: false,
          why: "That would fix the scores but also force frequent revalidation of images and scripts that never change, lowering the hit ratio that the stem wants to keep." },
        { text: "Add the <code>Date</code> request header to the cache key of the single behaviour.", correct: false,
          why: "Adding a value that differs on nearly every request to the cache key makes almost every request a miss, for static files as well as scores." }
      ],
      decider: "<b>Rewritten every 20 seconds</b> next to files that <b>never change</b>. Different freshness needs mean different cache behaviours.",
      takeaway: "Split content by path into cache behaviours with their own TTLs; use versioned file names instead of invalidations for static assets.",
      refs: [
        { label: "CloudFront Developer Guide: Controlling the cache key with a policy", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/controlling-the-cache-key.html" },
        { label: "CloudFront Developer Guide: Invalidating files", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/Invalidation.html" }
      ]
    },

    {
      id: "m08-q11",
      task: "3.4",
      topic: "CloudFront caching",
      qualifier: "",
      stem: "<p>Courtside's player-profile pages behind CloudFront have a very low cache hit ratio. Analysis shows that marketing links add tracking query strings such as <code>utm_source</code> and <code>utm_campaign</code>, and that the cache key includes all query strings. The origin uses only the <code>player</code> query string. The origin also needs the <code>Accept-Language</code> header for logging, but its responses do not vary by language.</p>" +
        "<p>Which solution raises the cache hit ratio without breaking the origin?</p>",
      select: 1,
      options: [
        { text: "Use a cache policy that includes only the <code>player</code> query string, and an origin request policy that forwards <code>Accept-Language</code> to the origin.", correct: true,
          why: "Only values in the cache key create separate cache entries. The cache policy keeps the key to what changes the response, and the origin request policy sends extra values to the origin without adding them to the key." },
        { text: "Use a cache policy that includes all query strings and the <code>Accept-Language</code> header.", correct: false,
          why: "This is the current problem made worse: every combination of tracking values and every language would become its own cache entry." },
        { text: "Use a cache policy that includes no query strings at all.", correct: false,
          why: "Then every player's profile would share one cache entry and fans would see the wrong player, because the response does vary by <code>player</code>." },
        { text: "Turn on Origin Shield in the Region closest to the origin.", correct: false,
          why: "Origin Shield adds a central caching layer that reduces load on the origin, but it does nothing about a cache key that splits identical responses into many entries." }
      ],
      decider: "<b>Tracking query strings in the cache key</b> and a header the origin needs <b>but responses do not vary by</b>.",
      takeaway: "Cache policy = what goes in the cache key (only what changes the response). Origin request policy = what the origin gets, without touching the key.",
      refs: [{ label: "CloudFront Developer Guide: Controlling the cache key with a policy", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/controlling-the-cache-key.html" }]
    },

    {
      id: "m08-q12",
      task: "4.4",
      topic: "CloudFront caching",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's video highlights are served through CloudFront. Analytics show that almost all viewers are in North America and Europe. The finance team wants to reduce the CloudFront bill and accepts slightly higher latency for the few viewers elsewhere.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Change the distribution to Price Class 100.", correct: true,
          why: "Price Class 100 serves from edge locations in the least expensive areas, which include North America and Europe. Viewers elsewhere are still served, from those locations, with more latency, which the stem accepts." },
        { text: "Turn on geo restriction to block every country outside North America and Europe.", correct: false,
          why: "That would cut off the remaining viewers entirely, which the stem does not ask for; it only accepts higher latency for them." },
        { text: "Replace CloudFront with S3 Transfer Acceleration on the origin bucket.", correct: false,
          why: "Transfer Acceleration speeds up uploads to and downloads from one bucket over the AWS backbone, but it does not cache, so every view would be a paid trip to the bucket." },
        { text: "Move the origin bucket to a Region in Europe.", correct: false,
          why: "The origin's Region barely affects the edge delivery charge, which is what dominates for video; the price class controls which edges, and so which price bands, are used." }
      ],
      decider: "<b>Almost all viewers in North America and Europe</b> and <b>accepts higher latency</b> elsewhere: trade edge coverage for price.",
      takeaway: "Price classes cut CloudFront cost by limiting which edge locations serve requests; they never block viewers.",
      refs: [{ label: "CloudFront Developer Guide: Distribution settings (Price class)", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/DownloadDistValuesGeneral.html#DownloadDistValuesPriceClass" }]
    },

    /* ---------- CloudFront security ---------- */

    {
      id: "m08-q13",
      task: "1.2",
      topic: "CloudFront security",
      qualifier: "most secure",
      stem: "<p>Courtside's box-score site is a set of static files in an S3 bucket. It will be served to the public through a CloudFront distribution. Security requires that the bucket keep S3 Block Public Access turned on and that nobody can fetch the files directly from S3.</p>" +
        "<p>Which combination of steps meets these requirements in the most secure way?</p>",
      select: 2,
      options: [
        { text: "Use the bucket's REST endpoint as the origin and attach an origin access control to it.", correct: true,
          why: "Origin access control makes CloudFront sign its requests to S3 with SigV4, so the bucket can stay private and still recognise requests from this distribution." },
        { text: "Allow the CloudFront service principal in the bucket policy, with a condition on the distribution's ARN.", correct: true,
          why: "The bucket policy is what actually grants read access. Allowing <code>cloudfront.amazonaws.com</code> only when <code>aws:SourceArn</code> is this distribution means no other distribution and no direct request can read the objects." },
        { text: "Use the bucket's static website endpoint as a custom origin and make the objects public.", correct: false,
          why: "Website endpoints need public objects, which breaks the Block Public Access requirement and lets anyone bypass CloudFront." },
        { text: "Allow requests from CloudFront's published IP ranges in the bucket policy.", correct: false,
          why: "Any CloudFront distribution, including someone else's, uses those addresses, so this would not tie access to your distribution. OAC with a source ARN condition does." },
        { text: "Serve every file through an S3 presigned URL generated by the site.", correct: false,
          why: "Presigned S3 URLs grant direct access to S3, which is the opposite of the goal, and they are meant for individual temporary grants, not a public site." }
      ],
      decider: "<b>Block Public Access stays on</b> and <b>nobody fetches directly from S3</b>. Only CloudFront, and only this distribution, may read.",
      takeaway: "S3 behind CloudFront: REST endpoint plus origin access control and a bucket policy scoped to the distribution ARN. OAC replaces the older origin access identity.",
      refs: [{ label: "CloudFront Developer Guide: Restricting access to an Amazon S3 origin", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html" }]
    },

    {
      id: "m08-q14",
      task: "1.2",
      topic: "CloudFront security",
      qualifier: "",
      stem: "<p>Courtside is putting CloudFront in front of an Application Load Balancer in <code>eu-west-1</code>. Fans must use HTTPS with the custom name <code>www.courtside.example</code> all the way to the origin. The team requested a public certificate in AWS Certificate Manager in <code>eu-west-1</code> and attached it to the load balancer, but it does not appear when they edit the distribution.</p>" +
        "<p>What should a solutions architect do?</p>",
      select: 1,
      options: [
        { text: "Request a second ACM certificate for the name in <code>us-east-1</code> and attach it to the distribution; keep the <code>eu-west-1</code> certificate on the load balancer.", correct: true,
          why: "CloudFront is a global service that reads ACM certificates only from <code>us-east-1</code>. The load balancer is regional and needs a certificate in its own Region. Public ACM certificates are free, so two copies cost nothing." },
        { text: "Export the <code>eu-west-1</code> certificate from ACM and import it into CloudFront.", correct: false,
          why: "This certificate was not requested as exportable, so ACM will not release its private key. (Since 2025 ACM can issue exportable public certificates for a fee, which the 2022 exam does not know about.) Even an exported copy would have to be imported into ACM in <code>us-east-1</code>, more work than a free second certificate." },
        { text: "Move the load balancer to <code>us-east-1</code> so that one certificate serves both.", correct: false,
          why: "That would move the application away from its users for a certificate placement rule that a second free certificate solves." },
        { text: "Use the default <code>*.cloudfront.net</code> certificate on the distribution and point the custom name at it with a CNAME.", correct: false,
          why: "The default certificate does not cover <code>www.courtside.example</code>, so browsers would show a name mismatch error." }
      ],
      decider: "The certificate is in <b><code>eu-west-1</code></b> and <b>does not appear</b> in CloudFront. CloudFront looks only in <code>us-east-1</code>.",
      takeaway: "ACM certificates for CloudFront must be in us-east-1; certificates for ALBs and API Gateway regional endpoints must be in their own Region.",
      refs: [{ label: "CloudFront Developer Guide: Requirements for using SSL/TLS certificates", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cnames-and-https-requirements.html" }]
    },

    {
      id: "m08-q15",
      task: "1.3",
      topic: "CloudFront security",
      qualifier: "least operational overhead",
      stem: "<p>Courtside sells a premium pass that unlocks a members area served through CloudFront. The area holds hundreds of full-game video files and their segment files, and the site's URLs must stay unchanged so existing player code keeps working. Only paying members may watch.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "After sign-in, issue CloudFront signed cookies that grant access to the members path.", correct: true,
          why: "Signed cookies grant access to many files under a path in one step and leave the URLs unchanged, which suits video split into many segment files." },
        { text: "After sign-in, generate a CloudFront signed URL for each file the member requests.", correct: false,
          why: "Signed URLs suit one file, or clients that cannot use cookies. Here they would change every URL and require signing hundreds of segment URLs, breaking the existing player." },
        { text: "Turn on CloudFront geo restriction so that only the countries where the pass is sold can watch.", correct: false,
          why: "Geo restriction filters by country, not by who has paid, so non-members in those countries could still watch." },
        { text: "Generate S3 presigned URLs for each file and give them to signed-in members.", correct: false,
          why: "Presigned S3 URLs bypass CloudFront, lose caching, change every URL and still need one URL per file." }
      ],
      decider: "<b>Hundreds of files</b> and <b>URLs must stay unchanged</b>. Both point to signed cookies.",
      takeaway: "Signed URL = one file or no cookie support. Signed cookies = many files or URLs that must not change.",
      refs: [{ label: "CloudFront Developer Guide: Deciding to use signed URLs or signed cookies", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-choosing-signed-urls-cookies.html" }]
    },

    {
      id: "m08-q16",
      task: "1.2",
      topic: "CloudFront security",
      qualifier: "",
      stem: "<p>Courtside's ticket-sale site sits behind CloudFront with an ALB origin. During the last presale, bots sent bursts of thousands of requests per minute from a few IP addresses, and the security team also saw SQL injection attempts in the query string.</p>" +
        "<p>Which combination of actions should a solutions architect take?</p>",
      select: 2,
      options: [
        { text: "Associate an AWS WAF web ACL with the distribution and add a rate-based rule that blocks IP addresses above a request threshold.", correct: true,
          why: "A rate-based rule counts requests per source IP over a short window and blocks those over the limit, which matches bursts from a few addresses. Attaching the web ACL to CloudFront stops them at the edge." },
        { text: "Add the AWS managed rule group for SQL database attacks to the same web ACL.", correct: true,
          why: "AWS Managed Rules include a SQL injection rule group that inspects query strings, bodies and other parts of the request, so the team does not have to write the patterns." },
        { text: "Turn on CloudFront geo restriction for the countries the bots came from.", correct: false,
          why: "Bots can come from anywhere, and blocking whole countries would also block real fans there. It also does nothing about SQL injection." },
        { text: "Add a network ACL rule to the ALB subnets that denies the bots' IP addresses.", correct: false,
          why: "Behind CloudFront the ALB sees CloudFront's addresses, not the bots', so the rule would never match. It would also need manual updates and cannot inspect for SQL injection." },
        { text: "Subscribe to AWS Shield Advanced and rely on it to block the SQL injection attempts.", correct: false,
          why: "Shield Advanced focuses on DDoS protection and response support; it is not the tool that inspects request content for SQL injection, which is WAF's job." }
      ],
      decider: "<b>Bursts from a few IP addresses</b> (rate-based rule) and <b>SQL injection in the query string</b> (managed rule group).",
      takeaway: "AWS WAF on CloudFront handles layer 7: rate-based rules for floods from few sources and managed rule groups for common exploits.",
      refs: [{ label: "AWS WAF Developer Guide: What is AWS WAF?", url: "https://docs.aws.amazon.com/waf/latest/developerguide/waf-chapter.html" }]
    },

    /* ---------- Edge compute and failover ---------- */

    {
      id: "m08-q17",
      task: "3.4",
      topic: "Edge functions and failover",
      qualifier: "most cost-effective",
      stem: "<p>Courtside wants to rewrite incoming URLs at the edge, for example from <code>/team/lakers</code> to <code>/team/lakers/index.html</code>, and add a security header to every response. The logic is a few lines of code, needs no network calls, and must run on every one of millions of requests per hour.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "CloudFront Functions on the viewer request and viewer response events.", correct: true,
          why: "CloudFront Functions are built for short, lightweight JavaScript on viewer events at very high volume, run at every edge location, and cost much less per invocation than Lambda@Edge. No network access is needed here." },
        { text: "Lambda@Edge functions on the origin request and origin response events.", correct: false,
          why: "Origin events run only on cache misses, so cached responses would miss the header, and Lambda@Edge costs more per request; it is the right tool when you need network calls, larger code or the request body." },
        { text: "An AWS Lambda function behind the ALB origin that rewrites paths.", correct: false,
          why: "That runs the logic at the origin for every request, adding latency and origin load and ignoring the cache, when the work could be done at the edge." },
        { text: "A response headers policy for the header and an origin request policy for the rewrite.", correct: false,
          why: "A response headers policy can add the security header, but an origin request policy only chooses what to forward; it cannot rewrite a path." }
      ],
      decider: "<b>A few lines</b>, <b>no network calls</b>, <b>millions of requests</b>. That is the sweet spot of CloudFront Functions.",
      takeaway: "CloudFront Functions: tiny, viewer-event only, no network, cheapest. Lambda@Edge: all four events, network access, longer runtime, higher cost.",
      refs: [{ label: "CloudFront Developer Guide: Customizing at the edge with functions", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/edge-functions.html" }]
    },

    {
      id: "m08-q18",
      task: "2.2",
      topic: "Edge functions and failover",
      qualifier: "",
      stem: "<p>Courtside serves highlight clips through CloudFront from an S3 bucket in <code>us-east-1</code>. The bucket is replicated to a second bucket in <code>us-west-2</code>. If the primary bucket returns server errors or cannot be reached, viewers should automatically get the clips from the replica without a DNS change.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create a CloudFront origin group with the <code>us-east-1</code> bucket as primary and the <code>us-west-2</code> bucket as secondary, failing over on 5xx status codes.", correct: true,
          why: "An origin group retries a request against the secondary origin when the primary returns one of the chosen status codes or times out, inside CloudFront, with no DNS change." },
        { text: "Create Route 53 failover records for the two buckets' website endpoints.", correct: false,
          why: "That fails over in DNS, which the stem rules out, and would bypass CloudFront unless more pieces were added." },
        { text: "Add a second cache behaviour that points to the <code>us-west-2</code> bucket.", correct: false,
          why: "Cache behaviours route by path pattern, not by health. A second behaviour would split clips by path, not fail over." },
        { text: "Put both buckets behind AWS Global Accelerator.", correct: false,
          why: "S3 buckets are not Global Accelerator endpoints; it supports load balancers, EC2 instances and Elastic IP addresses." }
      ],
      decider: "<b>Automatically get the clips from the replica</b> and <b>without a DNS change</b>. Failover must happen inside CloudFront.",
      takeaway: "CloudFront origin groups give origin failover on chosen error codes; cache behaviours route by path, not by health.",
      refs: [{ label: "CloudFront Developer Guide: Optimizing high availability with origin failover", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/high_availability_origin_failover.html" }]
    },

    /* ---------- Global Accelerator ---------- */

    {
      id: "m08-q19",
      task: "3.4",
      topic: "Global Accelerator",
      qualifier: "",
      stem: "<p>Courtside is launching a real-time fantasy draft app that streams picks to mobile clients over a custom UDP protocol. Servers sit behind Network Load Balancers in <code>us-east-1</code> and <code>eu-west-1</code>. Some league partners' firewalls allow only a fixed list of IP addresses, and if a Region fails clients must move to the other one quickly, without waiting for DNS caches to expire.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create an AWS Global Accelerator accelerator with a UDP listener and an endpoint group in each Region containing the Network Load Balancer.", correct: true,
          why: "Global Accelerator gives two static anycast IP addresses that never change, supports TCP and UDP, and shifts traffic between endpoint groups based on health without relying on DNS, so client caches do not delay failover." },
        { text: "Create a CloudFront distribution with both Network Load Balancers as origins in an origin group.", correct: false,
          why: "CloudFront serves HTTP and HTTPS (and WebSocket), not a custom UDP protocol, which alone rules it out. On the 2022 exam its edge IPs are also not a fixed list; CloudFront Anycast static IPs (added late 2024) now exist but still do not carry custom UDP." },
        { text: "Create Route 53 latency records for both Network Load Balancers with health checks.", correct: false,
          why: "DNS failover depends on clients and resolvers honouring the TTL, which the stem rules out, and the NLBs' addresses would not be the fixed list partners need." },
        { text: "Assign Elastic IP addresses to both Network Load Balancers and give partners all of them.", correct: false,
          why: "That fixes the IP list, but switching Regions would still depend on DNS or on clients choosing another address, so failover would not be fast or automatic." }
      ],
      decider: "<b>UDP</b>, a <b>fixed list of IP addresses</b>, and <b>without waiting for DNS caches</b>. All three point to Global Accelerator.",
      takeaway: "Global Accelerator: static anycast IPs, TCP and UDP, health-based failover that does not depend on DNS TTLs.",
      refs: [{ label: "Global Accelerator Developer Guide: What is AWS Global Accelerator?", url: "https://docs.aws.amazon.com/global-accelerator/latest/dg/what-is-global-accelerator.html" }]
    },

    {
      id: "m08-q20",
      task: "3.4",
      topic: "Global Accelerator",
      qualifier: "",
      stem: "<p>A global media partner reports slow page loads from Courtside's news site. The site is mostly images, articles and video that many fans view, served from an ALB in <code>us-east-1</code> over HTTPS. A teammate proposes AWS Global Accelerator because it uses the AWS global network.</p>" +
        "<p>Which solution best improves performance for these users?</p>",
      select: 1,
      options: [
        { text: "Put a CloudFront distribution in front of the ALB with suitable cache behaviours.", correct: true,
          why: "The content is HTTP and shared by many viewers, so caching it at edge locations removes most round trips to <code>us-east-1</code> entirely. Global Accelerator does not cache; every request would still reach the ALB." },
        { text: "Put an AWS Global Accelerator accelerator in front of the ALB.", correct: false,
          why: "It would speed up the path to the ALB over the AWS network, but every request would still travel to <code>us-east-1</code>. It shines for non-HTTP traffic, static IPs or fast regional failover, none of which the stem needs." },
        { text: "Turn on S3 Transfer Acceleration for the bucket behind the site.", correct: false,
          why: "Transfer Acceleration speeds transfers to and from one bucket, typically uploads from far away; it does not cache and does not apply to content served through an ALB." },
        { text: "Use Route 53 latency routing with the single ALB as the only record.", correct: false,
          why: "Latency routing chooses between several Regions; with one endpoint there is nothing to choose, so it changes nothing." }
      ],
      decider: "<b>Mostly images, articles and video that many fans view</b> over HTTPS. Cacheable HTTP content is CloudFront's job; the obvious-sounding Global Accelerator does not cache.",
      takeaway: "Cacheable HTTP content: CloudFront. Non-HTTP, static IPs or fast regional failover: Global Accelerator. Several Regions chosen in DNS: Route 53 latency routing.",
      refs: [{ label: "Global Accelerator Developer Guide: What is AWS Global Accelerator?", url: "https://docs.aws.amazon.com/global-accelerator/latest/dg/what-is-global-accelerator.html" }]
    }
  ]
};
