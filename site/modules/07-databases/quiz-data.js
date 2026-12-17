/* Module 7 question bank: Databases.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m07"] = {
  title: "Databases",
  questions: [

    /* ---------- RDS ---------- */

    {
      id: "m07-q01",
      task: "2.2",
      topic: "RDS",
      qualifier: "least operational overhead",
      stem: "<p>Courtside runs its league database on a single Amazon RDS for PostgreSQL instance. Last month an Availability Zone problem took the database down for two hours. The team wants the database to recover automatically from an instance or AZ failure, without changing the connection string in the application. Read traffic is light.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Convert the instance to a Multi-AZ deployment so RDS keeps a synchronous standby and fails over the DNS endpoint.", correct: true,
          why: "Multi-AZ keeps a synchronously replicated standby in another AZ. On failure RDS promotes it and repoints the same DNS endpoint, so the application reconnects without a config change and without losing committed transactions." },
        { text: "Create a read replica in another AZ and promote it with a script when a CloudWatch alarm fires.", correct: false,
          why: "Replication is asynchronous, so committed writes can be lost, promotion gives the replica a new endpoint, and you now own the script. That is more work and a worse recovery than Multi-AZ." },
        { text: "Take automated backups every five minutes and restore to a new instance in another AZ on failure.", correct: false,
          why: "A point-in-time restore always creates a new instance with a new endpoint and takes a long time for a large database. It is a recovery from data loss, not an availability feature." },
        { text: "Put RDS Proxy in front of the instance so it routes connections to a healthy instance.", correct: false,
          why: "RDS Proxy pools connections and can shorten failover for a Multi-AZ deployment, but it does not create a standby. With a single instance there is nothing healthy to route to." }
      ],
      decider: "<b>Recover automatically</b> from an <b>AZ failure</b> with the <b>same connection string</b>. That is the job of Multi-AZ, not of read replicas.",
      takeaway: "Multi-AZ is for availability (synchronous, same endpoint). Read replicas are for read scaling (asynchronous, own endpoint).",
      refs: [{ label: "RDS User Guide: Multi-AZ deployments", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Concepts.MultiAZ.html" }]
    },

    {
      id: "m07-q02",
      task: "3.3",
      topic: "RDS",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's RDS for MySQL database already runs as a Multi-AZ instance deployment. Every night, analysts run heavy reporting queries that slow down the app's writes. The reports can tolerate data that is a few seconds old.</p>" +
        "<p>Which solution meets these requirements most cost-effectively?</p>",
      select: 1,
      options: [
        { text: "Create a read replica and point the reporting tool at the replica's endpoint.", correct: true,
          why: "A read replica takes the reporting load off the primary. Asynchronous replication means seconds of lag, which the stem says is acceptable, and the replica has its own endpoint for the reporting tool." },
        { text: "Point the reporting tool at the Multi-AZ standby, which already exists.", correct: false,
          why: "In a Multi-AZ instance deployment the standby cannot serve reads. It exists only for failover." },
        { text: "Scale the primary up to an instance class with twice the vCPUs and memory.", correct: false,
          why: "This might help but costs more all day for a nightly problem, and the reports still compete with writes on the same instance." },
        { text: "Add an ElastiCache cluster in front of the database and cache the report results.", correct: false,
          why: "Nightly reports scan fresh data with different queries each time; there is little to cache, and the cache adds application changes and cost." }
      ],
      decider: "<b>Heavy reporting queries</b> that can <b>tolerate data a few seconds old</b>. Read offload with acceptable lag is the read replica use case.",
      takeaway: "The Multi-AZ instance standby never serves reads. For read offload, add a read replica.",
      refs: [{ label: "RDS User Guide: Read replicas", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_ReadRepl.html" }]
    },

    {
      id: "m07-q03",
      task: "1.3",
      topic: "RDS",
      qualifier: "",
      stem: "<p>An audit finds that Courtside's production RDS for PostgreSQL instance was created without encryption at rest. Policy now requires the database, its snapshots and any replicas to be encrypted with a customer managed AWS KMS key. A short maintenance window is acceptable.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Snapshot the instance, copy the snapshot with encryption using the KMS key, and restore a new instance from the encrypted copy.", correct: true,
          why: "Encryption at rest can only be chosen when an instance is created. Copying a snapshot is where you can add encryption; the restored instance, its future snapshots and its replicas are then encrypted with that key." },
        { text: "Modify the instance and turn on encryption at rest, choosing the KMS key, during the maintenance window.", correct: false,
          why: "RDS does not let you enable encryption on an existing unencrypted instance. The option is not available in a modify operation." },
        { text: "Create an encrypted read replica of the instance and promote it.", correct: false,
          why: "A read replica of an unencrypted instance must also be unencrypted. You cannot add encryption through a replica." },
        { text: "Enable SSL/TLS on the instance and require encrypted connections from every client.", correct: false,
          why: "TLS protects data in transit. The requirement is encryption at rest for the storage, snapshots and replicas." }
      ],
      decider: "<b>Was created without encryption at rest</b>. You cannot switch encryption on in place; the encrypted snapshot copy and restore is the only path.",
      takeaway: "RDS encryption is set at creation. To encrypt an existing database: snapshot, copy encrypted, restore.",
      refs: [{ label: "RDS User Guide: Encrypting Amazon RDS resources", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Overview.Encryption.html" }]
    },

    {
      id: "m07-q04",
      task: "3.3",
      topic: "RDS",
      qualifier: "least operational overhead",
      stem: "<p>Courtside moved its score-entry API to AWS Lambda. On game nights thousands of concurrent invocations each open a connection to the RDS for MySQL database, and the database starts rejecting connections with \"too many connections\" while CPU stays low. The team wants the connection errors to stop.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Put Amazon RDS Proxy between the Lambda functions and the database and connect through the proxy endpoint.", correct: true,
          why: "RDS Proxy keeps a pool of database connections and multiplexes many short-lived client connections onto it. The database sees a small, stable number of connections. It is managed, so there is no pooler to run." },
        { text: "Add two read replicas and spread the Lambda connections across them.", correct: false,
          why: "The API writes scores, and writes can only go to the primary. Replicas also do not stop each invocation from opening its own connection." },
        { text: "Scale the instance up so its max_connections setting is higher.", correct: false,
          why: "CPU is low, so the instance is not the bottleneck; you would pay for a larger instance to buy connection slots that the next spike will exhaust again." },
        { text: "Run a self-managed connection pooler such as ProxySQL on an EC2 Auto Scaling group.", correct: false,
          why: "This can work but you now patch, scale and make highly available your own fleet. RDS Proxy does the same job as a managed service." }
      ],
      decider: "<b>Thousands of concurrent Lambda invocations</b> and <b>too many connections while CPU stays low</b>. The problem is connection count, which a managed pool solves.",
      takeaway: "Lambda plus a relational database with connection exhaustion: RDS Proxy.",
      refs: [{ label: "RDS User Guide: Amazon RDS Proxy", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy.html" }]
    },

    /* ---------- Aurora ---------- */

    {
      id: "m07-q05",
      task: "3.3",
      topic: "Aurora",
      qualifier: "",
      stem: "<p>Courtside's Aurora MySQL cluster has a writer and four Aurora Replicas. Two replicas are large instances meant for the analytics team; two are small and serve the mobile app's read traffic. Today all reads use the reader endpoint, and analytics queries sometimes land on the small replicas and slow the app. The team wants analytics to use only the large replicas and the app only the small ones, and routing must keep working when an instance is replaced.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create a custom endpoint containing the two large replicas for analytics and another custom endpoint containing the two small replicas for the app.", correct: true,
          why: "Custom endpoints load-balance across a chosen subset of instances. Each workload gets its own endpoint, and Aurora still manages membership if an instance fails over." },
        { text: "Keep using the reader endpoint and set a higher failover priority on the large replicas.", correct: false,
          why: "Promotion tiers decide which replica becomes the writer during failover. They do not change how the reader endpoint distributes connections." },
        { text: "Point the analytics tool at the cluster endpoint so it always uses the most powerful instance.", correct: false,
          why: "The cluster endpoint always points at the writer. Analytics would then compete with production writes, which is worse." },
        { text: "Hard-code the instance endpoints of the large replicas in the analytics tool.", correct: false,
          why: "This works until one of those instances is replaced or promoted. Instance endpoints give up the automatic routing that custom endpoints keep." }
      ],
      decider: "<b>Different replicas for different workloads</b>. The reader endpoint spans all replicas; a subset needs a custom endpoint.",
      takeaway: "Aurora endpoints: cluster = writer, reader = all replicas, custom = a subset you choose.",
      refs: [{ label: "Aurora User Guide: Amazon Aurora endpoints", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.Endpoints.html" }]
    },

    {
      id: "m07-q06",
      task: "2.2",
      topic: "Aurora",
      qualifier: "",
      stem: "<p>Courtside's ticketing database runs on Aurora PostgreSQL in us-west-2. The business requires a disaster recovery plan for a full Region outage with an RPO measured in seconds and an RTO of minutes. Fans in Europe should also get low-latency reads from a copy in eu-west-1.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Convert the cluster into an Aurora Global Database with a secondary cluster in eu-west-1.", correct: true,
          why: "Global Database replicates at the storage layer with typical lag under a second, serves local reads in the secondary Region, and lets you promote the secondary to a writer in minutes." },
        { text: "Copy automated snapshots to eu-west-1 every hour and restore them on failure.", correct: false,
          why: "Hourly snapshots give an RPO of up to an hour and a restore takes far longer than minutes. There is also no readable copy for European fans." },
        { text: "Enable Multi-AZ on the Aurora cluster by adding replicas in three Availability Zones.", correct: false,
          why: "Replicas in other AZs protect against an AZ failure, not a Region outage, and they serve no reads in Europe." },
        { text: "Migrate the tables to DynamoDB global tables for multi-Region active-active writes.", correct: false,
          why: "Global tables would change the data model and rewrite the app for a relational ticketing system. The requirement is DR plus remote reads, which Aurora already offers." }
      ],
      decider: "<b>Region outage</b> with <b>RPO in seconds</b> and <b>reads in another Region</b>, on Aurora. That is Global Database.",
      takeaway: "Aurora cross-Region DR with second-level RPO and local reads: Aurora Global Database.",
      refs: [{ label: "Aurora User Guide: Aurora Global Database", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-global-database.html" }]
    },

    {
      id: "m07-q07",
      task: "4.3",
      topic: "Aurora",
      qualifier: "most cost-effective",
      stem: "<p>A new fantasy-league feature uses a relational database. Traffic is near zero most of the week, spikes sharply for a few hours around games, and is hard to forecast for the first season. The team wants MySQL compatibility and does not want to resize instances by hand.</p>" +
        "<p>Which solution is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Aurora Serverless v2, with minimum and maximum capacity set for the expected range.", correct: true,
          why: "Serverless v2 scales capacity in fine-grained steps within seconds as load changes and bills for the capacity used. Idle hours cost little and spikes are absorbed without manual resizing." },
        { text: "A provisioned Aurora cluster sized for game-night peak, covered by a Reserved Instance.", correct: false,
          why: "Reserved Instances pay off for steady usage. Sizing for the peak means paying for that capacity all week while traffic is near zero." },
        { text: "RDS for MySQL with storage auto scaling turned on.", correct: false,
          why: "Storage auto scaling grows disk space, not compute. The instance class would still need resizing for the spikes." },
        { text: "A provisioned Aurora cluster with Aurora Auto Scaling adding replicas on CPU.", correct: false,
          why: "Replica auto scaling adds readers, which helps read-heavy load but not the writer. Replicas also take minutes to add and you still pay for a writer sized for peak." }
      ],
      decider: "<b>Near zero most of the week</b>, <b>spikes</b>, <b>hard to forecast</b>. Unpredictable, intermittent load points to Serverless v2.",
      takeaway: "Spiky or unpredictable relational load: Aurora Serverless v2. Steady, known load: provisioned plus reservations.",
      refs: [{ label: "Aurora User Guide: Aurora Serverless v2", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/aurora-serverless-v2.html" }]
    },

    {
      id: "m07-q08",
      task: "4.3",
      topic: "Aurora",
      qualifier: "most cost-effective",
      stem: "<p>Before each release, Courtside's QA team needs a full copy of the 4 TB production Aurora MySQL database to test a schema migration. Today they restore a snapshot, which takes hours and doubles the storage bill. Most test runs change only a small fraction of the data.</p>" +
        "<p>Which solution is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Create an Aurora clone of the production cluster for each test run.", correct: true,
          why: "A clone uses copy-on-write: it shares storage pages with the source and only stores pages that change. It is created quickly and costs little extra storage when tests change little." },
        { text: "Use Aurora Backtrack to rewind production after each test run.", correct: false,
          why: "Backtrack rewinds the same cluster in place. Testing a schema migration on production and rewinding it would disrupt real users." },
        { text: "Create an Aurora Replica and run the tests against it.", correct: false,
          why: "Aurora Replicas are read-only, so a schema migration cannot run on them, and they share the production cluster's volume." },
        { text: "Export a snapshot to Amazon S3 and query it with Athena.", correct: false,
          why: "Snapshot export to S3 is for analytics on Parquet files. It cannot run a MySQL schema migration." }
      ],
      decider: "<b>Full copy</b> that <b>changes only a small fraction of the data</b>. Copy-on-write cloning fits exactly.",
      takeaway: "Fast, cheap test copies of Aurora: cloning. Rewind the same cluster: Backtrack (Aurora MySQL).",
      refs: [{ label: "Aurora User Guide: Cloning a volume", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Managing.Clone.html" }]
    },

    /* ---------- DynamoDB ---------- */

    {
      id: "m07-q09",
      task: "4.3",
      topic: "DynamoDB",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's player-profile table in DynamoDB has run in on-demand mode for a year. Metrics show traffic is steady and predictable: it rises gently during the day and falls at night, with no sudden spikes.</p>" +
        "<p>Which change is the most cost-effective?</p>",
      select: 1,
      options: [
        { text: "Switch the table to provisioned capacity with auto scaling between a daytime and night-time level.", correct: true,
          why: "For steady, predictable traffic, provisioned capacity costs noticeably less per request than on-demand. Auto scaling follows the gentle daily curve, and reserved capacity can lower the price further. (AWS halved on-demand prices in November 2024, so the real-world gap is smaller than when the exam was written, but provisioned is still the exam answer.)" },
        { text: "Keep on-demand mode, because it always costs less when you do not manage capacity.", correct: false,
          why: "On-demand is the easy choice for unknown or spiky traffic, but it charges a premium per request. The predictable pattern is the constraint that flips the answer." },
        { text: "Add a DAX cluster to absorb reads and keep on-demand mode.", correct: false,
          why: "DAX is for microsecond read latency on hot keys. It adds a cluster to pay for and does not change the per-request pricing of the writes." },
        { text: "Switch to provisioned capacity fixed at the daytime peak, with no auto scaling.", correct: false,
          why: "Fixed peak capacity wastes the night-time difference every day. Auto scaling exists to track exactly this pattern." }
      ],
      decider: "<b>Steady and predictable</b>, <b>no sudden spikes</b>. That is the case where provisioned with auto scaling beats on-demand on price.",
      takeaway: "DynamoDB: unknown or spiky traffic, on-demand; predictable traffic, provisioned with auto scaling.",
      refs: [{ label: "DynamoDB Developer Guide: Read/write capacity mode", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/capacity-mode.html" }]
    },

    {
      id: "m07-q10",
      task: "3.3",
      topic: "DynamoDB",
      qualifier: "",
      stem: "<p>Courtside's DynamoDB Games table uses <code>gameId</code> as the partition key. It has been in production for months. The scoreboard now needs to list all games on a given date, sorted by start time, without scanning the table.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Add a global secondary index with <code>gameDate</code> as the partition key and <code>startTime</code> as the sort key.", correct: true,
          why: "A GSI can have a completely different partition key from the table and can be added to an existing table at any time. Querying it by date returns games sorted by start time." },
        { text: "Add a local secondary index with <code>gameDate</code> as the sort key.", correct: false,
          why: "An LSI must share the table's partition key, so it could only sort games within one gameId. It can also only be created with the table." },
        { text: "Run a Scan with a filter expression on <code>gameDate</code> and sort the results in the application.", correct: false,
          why: "A Scan reads every item and charges for all of it before filtering. The stem rules out scanning." },
        { text: "Enable DynamoDB Streams and copy each game into a second table keyed by date.", correct: false,
          why: "This works but you build and operate the pipeline yourself. A GSI is that same projection, maintained by DynamoDB." }
      ],
      decider: "<b>Query by a different attribute</b> on a table <b>already in production</b>. A new partition key on an existing table is only possible with a GSI.",
      takeaway: "GSI: different partition key, add any time. LSI: same partition key, different sort key, only at table creation.",
      refs: [{ label: "DynamoDB Developer Guide: Global secondary indexes", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GSI.html" }]
    },

    {
      id: "m07-q11",
      task: "3.3",
      topic: "DynamoDB",
      qualifier: "least operational overhead",
      stem: "<p>During playoffs, millions of fans repeatedly read the same few live-game items from a DynamoDB table. Reads are already single-digit milliseconds, but the product team wants microsecond response times. The team does not want to change data-access code beyond swapping the client, or write cache invalidation logic.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Put a DynamoDB Accelerator (DAX) cluster in front of the table and use the DAX client.", correct: true,
          why: "DAX is an in-memory, write-through cache built for DynamoDB. It speaks the DynamoDB API, so the code change is the client, and it serves hot reads in microseconds without custom invalidation." },
        { text: "Add an ElastiCache for Redis cluster and implement lazy loading in the application.", correct: false,
          why: "ElastiCache can be fast too, but you write the cache-aside logic and invalidation yourself. That is what the stem rules out." },
        { text: "Switch the table to provisioned capacity with higher read capacity units.", correct: false,
          why: "More capacity prevents throttling but does not change DynamoDB's millisecond latency into microseconds." },
        { text: "Use strongly consistent reads so every fan sees the newest score.", correct: false,
          why: "Strongly consistent reads cost twice as much and are not faster. They solve freshness, not latency." }
      ],
      decider: "<b>Microsecond</b> reads on <b>DynamoDB</b> with <b>no cache invalidation logic</b>. That is DAX.",
      takeaway: "DynamoDB and microseconds: DAX. Any other data source or custom data structures: ElastiCache.",
      refs: [{ label: "DynamoDB Developer Guide: DAX", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DAX.html" }]
    },

    /* ---------- ElastiCache ---------- */

    {
      id: "m07-q12",
      task: "3.3",
      topic: "ElastiCache",
      qualifier: "",
      stem: "<p>Courtside wants a real-time leaderboard of the top 100 fantasy players, updated thousands of times a second as points change. Any player must also be able to see their own rank. The leaderboard must survive a cache node failure without being rebuilt from scratch.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "ElastiCache for Redis OSS (or Valkey) with replication, storing scores in a sorted set.", correct: true,
          why: "Sorted sets keep members ordered by score, so top-N and \"what is my rank\" are single fast commands. A replica can be promoted if the primary node fails, so the data survives." },
        { text: "ElastiCache for Memcached with several nodes, storing each player's score as a key.", correct: false,
          why: "Memcached is a simple key-value cache with no sorted data types or replication. Ranking would need application code, and a node loss loses its keys." },
        { text: "A DynamoDB table with a GSI on score, queried for the top 100.", correct: false,
          why: "A GSI on a single score partition becomes a hot partition at thousands of updates a second, and computing one player's rank needs counting. Write sharding can ease the hot partition, but it adds application work and still does not give ranks directly." },
        { text: "An RDS for MySQL table with an index on score and ORDER BY queries.", correct: false,
          why: "Thousands of updates a second on one indexed column, plus rank queries, are expensive on a relational database. In-memory sorted sets are built for this." }
      ],
      decider: "<b>Leaderboard</b>, <b>rank</b>, and <b>survive a node failure</b>. Sorted sets plus replication point to Redis or Valkey, not Memcached.",
      takeaway: "Rich data structures, replication, persistence: Redis/Valkey. Simple multithreaded cache: Memcached.",
      refs: [{ label: "ElastiCache User Guide: What is ElastiCache", url: "https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html" }]
    },

    /* ---------- Purpose-built and migration ---------- */

    {
      id: "m07-q13",
      task: "3.3",
      topic: "Purpose-built",
      qualifier: "",
      stem: "<p>Courtside's analysts run the same complex dashboards every hour: multi-table joins and aggregations over five years of structured ticket and merchandise sales, several terabytes in total. Dozens of users run them at once and expect consistent, fast results.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Load the data into Amazon Redshift and point the dashboards at it.", correct: true,
          why: "Redshift is a columnar data warehouse designed for repeated complex joins and aggregations over large structured data with many concurrent users." },
        { text: "Keep the data in S3 and query it with Amazon Athena.", correct: false,
          why: "Athena suits ad hoc, occasional queries on data in S3 with no infrastructure. Heavy, repeated, concurrent dashboard workloads are where a warehouse wins." },
        { text: "Create read replicas of the RDS sales database for the dashboards.", correct: false,
          why: "A row-oriented OLTP engine handles analytic scans over terabytes poorly, even on a replica." },
        { text: "Store the sales records in DynamoDB and run the dashboards as Scans.", correct: false,
          why: "DynamoDB has no joins or aggregations; full scans over terabytes are slow and expensive." }
      ],
      decider: "<b>Same complex dashboards every hour</b>, <b>joins and aggregations</b>, <b>dozens of users</b>. Repeated heavy analytics is warehouse territory.",
      takeaway: "Repeated complex analytics at scale: Redshift. Ad hoc SQL on S3: Athena.",
      refs: [{ label: "Amazon Redshift Management Guide: What is Amazon Redshift", url: "https://docs.aws.amazon.com/redshift/latest/mgmt/welcome.html" }]
    },

    {
      id: "m07-q14",
      task: "3.3",
      topic: "Migration",
      qualifier: "least operational overhead",
      stem: "<p>Courtside is moving its on-premises Oracle database, which includes many stored procedures, to Amazon Aurora PostgreSQL. The application must keep running on Oracle during the move, with only a short cutover window at the end.</p>" +
        "<p>Which solution meets these requirements with the least operational overhead?</p>",
      select: 1,
      options: [
        { text: "Convert the schema and stored procedures with the AWS Schema Conversion Tool, then use AWS DMS with full load plus change data capture.", correct: true,
          why: "Oracle to PostgreSQL is a heterogeneous migration, so the schema and code must be converted first, which is SCT's job (today the same conversion is also offered inside DMS as DMS Schema Conversion; the exam names SCT). DMS then copies the data and keeps replicating changes until cutover." },
        { text: "Use AWS DMS alone with full load plus change data capture.", correct: false,
          why: "DMS moves data and creates basic tables, but it does not convert stored procedures and other code objects between engines." },
        { text: "Export the database with Oracle Data Pump and import it into Aurora PostgreSQL.", correct: false,
          why: "Data Pump is an Oracle-to-Oracle tool and would require a long outage. It does not help a heterogeneous, near-zero-downtime move." },
        { text: "Use the AWS Schema Conversion Tool alone to convert and copy the data.", correct: false,
          why: "SCT converts schema and code. It is not the service that keeps data in sync during a live migration." }
      ],
      decider: "<b>Oracle to PostgreSQL</b> with <b>stored procedures</b> and <b>keep running during the move</b>. Heterogeneous needs SCT; ongoing sync needs DMS CDC.",
      takeaway: "Heterogeneous migration: SCT converts the schema, DMS moves and syncs the data.",
      refs: [
        { label: "AWS DMS User Guide: What is AWS DMS", url: "https://docs.aws.amazon.com/dms/latest/userguide/Welcome.html" },
        { label: "AWS SCT User Guide: What is AWS SCT", url: "https://docs.aws.amazon.com/SchemaConversionTool/latest/userguide/CHAP_Welcome.html" }
      ]
    },

    /* ---------- Select TWO ---------- */

    {
      id: "m07-q15",
      task: "3.3",
      topic: "DynamoDB",
      qualifier: "least operational overhead",
      stem: "<p>Courtside stores fan login sessions in DynamoDB. Sessions must disappear automatically 24 hours after they are created, with no scheduled cleanup job and no write capacity spent on deletes. When a session disappears, an audit record must be written to S3.</p>" +
        "<p>Which actions meet these requirements with the least operational overhead?</p>",
      select: 2,
      options: [
        { text: "Store an expiry timestamp on each item and enable Time to Live on that attribute.", correct: true,
          why: "TTL deletes expired items in the background at no write cost and with no job to run. Deletion happens some time after expiry, which suits session cleanup." },
        { text: "Enable DynamoDB Streams and have a Lambda function write an audit record for each TTL deletion it receives.", correct: true,
          why: "TTL deletions appear in the stream as service deletions, so a Lambda trigger can write the audit record to S3 without polling." },
        { text: "Run an EventBridge Scheduler job every hour that queries for old sessions and deletes them.", correct: false,
          why: "This is the scheduled cleanup job the stem rules out, and each delete consumes write capacity." },
        { text: "Turn on point-in-time recovery so expired sessions can be audited later.", correct: false,
          why: "PITR restores the table to an earlier time for recovery. It does not delete items or produce audit records." },
        { text: "Put a DAX cluster in front of the table with a 24-hour item TTL.", correct: false,
          why: "A DAX cache TTL only evicts cached copies. The items would stay in the table." }
      ],
      decider: "<b>Disappear automatically</b> with <b>no write capacity spent on deletes</b>, then an audit record <b>when a session disappears</b>. TTL plus Streams.",
      takeaway: "DynamoDB TTL deletes for free; Streams with Lambda reacts to item changes, including TTL deletes.",
      refs: [
        { label: "DynamoDB Developer Guide: Time to Live", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html" },
        { label: "DynamoDB Developer Guide: Change data capture with Streams", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Streams.html" }
      ]
    },

    {
      id: "m07-q16",
      task: "3.3",
      topic: "ElastiCache",
      qualifier: "",
      stem: "<p>Courtside caches team pages in ElastiCache for Redis OSS using lazy loading. Fans complain that roster changes take a long time to appear, and the cache is filling with pages for old seasons that nobody reads. The team wants roster changes to show up quickly and unread pages to leave the cache on their own.</p>" +
        "<p>Which actions meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Add write-through: when a roster changes, update the cache entry in the same code path that writes the database.", correct: true,
          why: "Write-through keeps the cache in step with the database on every write, so roster changes show up immediately instead of waiting for a stale entry to be evicted." },
        { text: "Set a TTL on every cache entry so stale and unused entries expire.", correct: true,
          why: "A TTL bounds how stale any entry can get and lets old-season pages expire instead of occupying memory. Combined with write-through it also cleans up entries written but never read." },
        { text: "Switch from Redis to Memcached so the cache scales across more nodes.", correct: false,
          why: "More nodes do not fix stale data or useless entries. The problem is the caching strategy, not the engine." },
        { text: "Remove lazy loading so the application only reads from the database.", correct: false,
          why: "This removes the cache and its benefit; the database takes the full read load." },
        { text: "Add read replicas to the database and point cache misses at them.", correct: false,
          why: "Replicas spread database reads but do nothing about stale or unused cache entries." }
      ],
      decider: "<b>Changes take a long time to appear</b> (staleness) and <b>pages nobody reads</b> (cache waste). Write-through fixes the first, TTL the second.",
      takeaway: "Lazy loading caches only what is read but can go stale; write-through stays fresh but caches unread data. Add a TTL to both.",
      refs: [{ label: "ElastiCache User Guide: What is ElastiCache", url: "https://docs.aws.amazon.com/AmazonElastiCache/latest/dg/WhatIs.html" }]
    },

    {
      id: "m07-q17",
      task: "3.3",
      topic: "Purpose-built",
      qualifier: "least operational overhead",
      stem: "<p>Courtside is building two new features. The first recommends players by walking relationships: who played with whom, who traded for whom, several hops deep. The second moves an existing app that stores flexible JSON scouting reports through the MongoDB driver, and the team does not want to rewrite its queries.</p>" +
        "<p>Which services meet these requirements with the least operational overhead?</p>",
      select: 2,
      options: [
        { text: "Amazon Neptune for the relationship-walking recommendations.", correct: true,
          why: "Neptune is a managed graph database. Multi-hop relationship queries are what graph engines do well and relational joins do badly." },
        { text: "Amazon DocumentDB (with MongoDB compatibility) for the scouting reports.", correct: true,
          why: "DocumentDB stores JSON documents and supports the MongoDB API and drivers, so the existing queries keep working on a managed service." },
        { text: "Amazon Keyspaces for the scouting reports.", correct: false,
          why: "Keyspaces is Apache Cassandra-compatible. The app uses the MongoDB driver, so its queries would need rewriting." },
        { text: "Amazon Timestream for the relationship-walking recommendations.", correct: false,
          why: "Timestream is a time-series database for metrics and events over time, not for traversing relationships." },
        { text: "Amazon OpenSearch Service for both features.", correct: false,
          why: "OpenSearch is for full-text search and log analytics. It neither traverses graphs nor is a MongoDB-compatible store." }
      ],
      decider: "<b>Several hops deep</b> through relationships means graph; <b>MongoDB driver</b> without rewriting means DocumentDB.",
      takeaway: "Graph: Neptune. MongoDB-compatible documents: DocumentDB. Cassandra: Keyspaces. Time series: Timestream.",
      refs: [
        { label: "Neptune User Guide: What is Amazon Neptune", url: "https://docs.aws.amazon.com/neptune/latest/userguide/intro.html" },
        { label: "DocumentDB Developer Guide: What is Amazon DocumentDB", url: "https://docs.aws.amazon.com/documentdb/latest/devguide/what-is.html" }
      ]
    },

    {
      id: "m07-q18",
      task: "1.3",
      topic: "RDS",
      qualifier: "most secure",
      stem: "<p>A security review of Courtside's RDS for MySQL database finds a database password hard-coded in the API's configuration and some clients connecting without encryption. The team wants no long-lived database passwords in the application and all connections encrypted in transit.</p>" +
        "<p>Which actions meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Enable IAM database authentication and have the API connect with a short-lived authentication token from its IAM role.", correct: true,
          why: "With IAM authentication the API generates a token that is valid for minutes, signed with its role's credentials. No database password lives in the application." },
        { text: "Set the <code>require_secure_transport</code> parameter in the DB parameter group so the server rejects unencrypted connections.", correct: true,
          why: "This makes MySQL refuse any connection that is not using TLS, which enforces encryption in transit for every client, not just the well-behaved ones." },
        { text: "Enable encryption at rest with a customer managed KMS key.", correct: false,
          why: "Encryption at rest protects storage and snapshots. It does nothing for connections in transit or for the hard-coded password." },
        { text: "Move the database to a private subnet and tighten its security group.", correct: false,
          why: "Good practice, but network placement neither encrypts traffic nor removes the password from the configuration." },
        { text: "Enable Multi-AZ so a standby can take over if credentials are compromised.", correct: false,
          why: "Multi-AZ is for availability. A standby shares the same users and passwords." }
      ],
      decider: "<b>No long-lived passwords</b> points to IAM authentication tokens; <b>all connections encrypted</b> points to forcing TLS on the server.",
      takeaway: "RDS without stored passwords: IAM database authentication (or Secrets Manager rotation). Enforce TLS on the server, not just on clients.",
      refs: [
        { label: "RDS User Guide: IAM database authentication", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.IAMDBAuth.html" },
        { label: "RDS User Guide: Using SSL/TLS to encrypt a connection", url: "https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.SSL.html" }
      ]
    },

    {
      id: "m07-q19",
      task: "2.2",
      topic: "DynamoDB",
      qualifier: "",
      stem: "<p>Courtside is launching in North America, Europe and Asia. Fans in every Region submit predictions that must be written with low latency to a nearby copy of the data, and the app must keep accepting writes if one Region fails. The data is key-value and already lives in DynamoDB.</p>" +
        "<p>Which actions meet these requirements?</p>",
      select: 2,
      options: [
        { text: "Convert the table to a DynamoDB global table with replicas in the three Regions.", correct: true,
          why: "Global tables are multi-Region and active-active: every replica accepts reads and writes locally and replicates to the others, so losing a Region does not stop writes elsewhere." },
        { text: "Deploy the API in each Region and use Route 53 latency-based routing with health checks.", correct: true,
          why: "Latency routing sends each fan to the nearest healthy regional API, which writes to its local replica. Health checks steer traffic away from a failed Region." },
        { text: "Move the data to an Aurora Global Database with secondary clusters in the other Regions.", correct: false,
          why: "Aurora Global Database has a single writer Region; secondaries are read-only until promoted (optional write forwarding only relays writes to the primary Region). It does not give local writes everywhere or keep writing if the primary Region is lost." },
        { text: "Add a DAX cluster in each Region in front of the original table.", correct: false,
          why: "DAX caches reads. Writes would still travel to the one Region where the table lives." },
        { text: "Enable point-in-time recovery and copy backups to the other Regions daily.", correct: false,
          why: "Backups help recover from data loss, not serve low-latency writes or keep writing through a Region failure." }
      ],
      decider: "<b>Low-latency writes</b> in <b>every Region</b> and <b>keep accepting writes</b> on Region failure. Multi-active writes means global tables, plus routing to the nearest Region.",
      takeaway: "Multi-Region active-active writes: DynamoDB global tables. Aurora Global Database is one writer plus read-only secondaries.",
      refs: [
        { label: "DynamoDB Developer Guide: Global tables", url: "https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/GlobalTables.html" },
        { label: "Route 53 Developer Guide: Latency-based routing", url: "https://docs.aws.amazon.com/Route53/latest/DeveloperGuide/routing-policy-latency.html" }
      ]
    },

    {
      id: "m07-q20",
      task: "2.2",
      topic: "Aurora",
      qualifier: "",
      stem: "<p>Courtside's Aurora PostgreSQL cluster has only a writer instance. When it failed last week, recovery took about ten minutes while Aurora created a new instance. Afterwards, some services still could not write because they had connected to the writer by its instance endpoint.</p>" +
        "<p>Which actions will reduce downtime the next time the writer fails?</p>",
      select: 2,
      options: [
        { text: "Add an Aurora Replica in a different Availability Zone so Aurora can promote it on failure.", correct: true,
          why: "With a replica available, Aurora fails over by promoting it, usually in well under a minute, instead of creating a new writer from scratch. The shared storage volume means no data copy is needed." },
        { text: "Change every service to connect through the cluster endpoint.", correct: true,
          why: "The cluster endpoint always points at the current writer and is updated on failover. Instance endpoints stay pinned to one instance, which is why some services kept failing." },
        { text: "Add a secondary Region with Aurora Global Database and fail over to it when the writer fails.", correct: false,
          why: "Failing over to another Region is a disaster recovery step for a Region outage. It is slower and more disruptive than an in-Region failover for a single instance failure." },
        { text: "Turn on Aurora Backtrack with a 24-hour window.", correct: false,
          why: "Backtrack rewinds data to an earlier time after a bad change. It does not replace a failed instance." },
        { text: "Switch the cluster to a larger instance class.", correct: false,
          why: "A bigger instance can fail just the same, and recovery without a replica still means creating a new one." }
      ],
      decider: "<b>Only a writer instance</b> and <b>connected by its instance endpoint</b>. Give failover something to promote, and connect through the endpoint that follows the writer.",
      takeaway: "Aurora HA: at least one replica in another AZ, and applications use the cluster endpoint.",
      refs: [
        { label: "Aurora User Guide: High availability for Aurora", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Concepts.AuroraHighAvailability.html" },
        { label: "Aurora User Guide: Amazon Aurora endpoints", url: "https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/Aurora.Overview.Endpoints.html" }
      ]
    }

  ]
};
