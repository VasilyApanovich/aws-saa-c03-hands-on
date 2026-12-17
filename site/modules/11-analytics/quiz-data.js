/* Module 11 question bank: Analytics and ingestion.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m11"] = {
  title: "Analytics and ingestion",
  questions: [

    /* ---------- Streaming ingestion ---------- */

    {
      id: "m11-q01",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "",
      stem: "<p>Courtside's arena sensors send player-tracking events several times a second. Three teams build separate applications on the same events: a live win-probability model, a fraud check on betting feeds, and a coaching replay tool. Events from one player must be processed in the order they were produced. When a consumer has a bug, its team wants to fix it and reprocess the last three days of events.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Write the events to an Amazon Kinesis Data Streams stream, partitioned by player ID, with retention extended to cover three days.", correct: true,
          why: "Kinesis Data Streams keeps records for a retention period whether or not they have been read, so each of the three applications reads at its own position and can rewind. Records with the same partition key go to the same shard, and order is kept within a shard, so partitioning by player ID gives per-player ordering. Extending retention beyond the default 24 hours covers the three-day replay." },
        { text: "Write the events to an Amazon Data Firehose stream that delivers them to Amazon S3, and have each application read the delivered objects.", correct: false,
          why: "Firehose is a delivery service: it buffers records and writes them to a destination. It has no consumers of its own and no replay. Reading files from S3 after a buffering delay is not a live feed for a win-probability model." },
        { text: "Send the events to an Amazon SQS FIFO queue with a message group per player, and let each application poll the queue.", correct: false,
          why: "A queue hands each message to one consumer, which deletes it after processing. Three applications polling one queue would split the events between them rather than each seeing all of them, and a deleted message cannot be replayed." },
        { text: "Publish the events to an Amazon SNS topic with one subscription per application, each subscription delivering to its own Lambda function.", correct: false,
          why: "SNS fans out to every subscriber, which covers the three applications, but it stores nothing. Once a message is delivered it is gone, so there is no way to reprocess three days of events after a bug fix." }
      ],
      decider: "<b>Reprocess the last three days</b> plus <b>three applications on the same events</b>. Only a retained, replayable log meets both, and ordering per player comes from the partition key.",
      takeaway: "Many independent consumers, ordering per key and replay point to Kinesis Data Streams. A queue deletes on read; Firehose only delivers.",
      refs: [
        { label: "Kinesis Data Streams Developer Guide: What is Kinesis Data Streams?", url: "https://docs.aws.amazon.com/streams/latest/dev/introduction.html" }
      ]
    },

    {
      id: "m11-q02",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's web app emits JSON clickstream events. The analytics team wants them in Amazon S3 as Apache Parquet files so that Amazon Athena queries are cheap. Before storage, each event must have its raw IP address replaced with a country code. A delay of a few minutes between the click and the data being queryable is acceptable. The team does not want to run servers or write consumer applications.</p><p>Which combination of actions should a solutions architect take?</p>",
      select: 2,
      options: [
        { text: "Send the events to an Amazon Data Firehose stream and turn on record format conversion to Parquet, using a schema from an AWS Glue Data Catalog table.", correct: true,
          why: "Firehose can convert incoming JSON to Parquet or ORC before it writes to S3. It reads the column layout from a Glue Data Catalog table. It is fully managed and buffers records, which is exactly the few-minutes latency the team accepts." },
        { text: "Configure a Firehose data transformation that invokes an AWS Lambda function to replace each IP address with a country code.", correct: true,
          why: "Firehose can hand each buffered batch to a Lambda function, which returns the transformed records before delivery. This handles the per-record enrichment with no servers and no consumer code to operate." },
        { text: "Send the events to Amazon Kinesis Data Streams and write a Kinesis Client Library application on Amazon EC2 that converts and writes the files.", correct: false,
          why: "This works, but the team said it does not want to run servers or write consumer applications. A custom KCL application on EC2 is both." },
        { text: "Land the raw JSON in S3 and schedule an Amazon EMR cluster every hour to rewrite it as Parquet with the IP addresses replaced.", correct: false,
          why: "EMR can do the rewrite, but it means managing a cluster and a schedule for a transformation Firehose performs inline. It is more moving parts than the requirement needs." },
        { text: "Turn on S3 Object Lambda for the destination bucket so that the IP address is replaced each time a query reads the object.", correct: false,
          why: "S3 Object Lambda changes data as it is returned to a caller; the raw IP addresses would still be stored. The requirement is to replace them before storage, and Object Lambda does not produce Parquet files." }
      ],
      decider: "<b>A delay of a few minutes is acceptable</b> and <b>no servers or consumer applications</b>. That is Firehose's niche: buffered, managed delivery with inline Lambda transformation and Parquet conversion.",
      takeaway: "Need data landed in S3 (or Redshift, OpenSearch, Splunk) with light transformation and near-real-time latency? Firehose, not a custom Kinesis consumer.",
      refs: [
        { label: "Amazon Data Firehose Developer Guide: Convert input data format", url: "https://docs.aws.amazon.com/firehose/latest/dev/record-format-conversion.html" },
        { label: "Amazon Data Firehose Developer Guide: Transform source data", url: "https://docs.aws.amazon.com/firehose/latest/dev/data-transformation.html" }
      ]
    },

    {
      id: "m11-q03",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "least operational overhead",
      stem: "<p>The league's ticketing partner runs a self-managed Apache Kafka cluster in its data center. Dozens of producer and consumer services use the Kafka client libraries and Kafka Connect. The partner is moving to AWS and wants to stop patching brokers and managing ZooKeeper, without rewriting any of the services.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Migrate the cluster to Amazon Managed Streaming for Apache Kafka (Amazon MSK) and point the services at the new bootstrap brokers.", correct: true,
          why: "MSK runs open-source Apache Kafka, so existing clients and Kafka Connect work against it unchanged. AWS operates the brokers and the cluster metadata layer. Only connection settings change." },
        { text: "Replace the cluster with Amazon Kinesis Data Streams, mapping each Kafka topic to a stream and each partition to a shard.", correct: false,
          why: "The concepts map well, but Kinesis has its own API. Every producer and consumer would need to be rewritten against the Kinesis SDK or KCL, which the partner ruled out." },
        { text: "Run the existing Kafka brokers on Amazon EC2 instances in an Auto Scaling group spread across three Availability Zones.", correct: false,
          why: "This keeps the code unchanged but keeps every operational task too: patching, broker replacement and metadata management. The partner wanted to stop doing exactly that." },
        { text: "Replace the topics with Amazon SQS standard queues and use Amazon SNS topics where more than one service consumes the same data.", correct: false,
          why: "SQS and SNS are different messaging models with different APIs. They would require a rewrite and they lose Kafka's retained, replayable log." }
      ],
      decider: "<b>Uses the Kafka client libraries and Kafka Connect</b> plus <b>without rewriting</b>. Keeping the Kafka API while handing off operations is what MSK is for.",
      takeaway: "Existing Kafka workload, no rewrite: MSK. New AWS-native stream with no Kafka dependency: Kinesis Data Streams.",
      refs: [
        { label: "Amazon MSK Developer Guide: What is Amazon MSK?", url: "https://docs.aws.amazon.com/msk/latest/developerguide/what-is-msk.html" }
      ]
    },

    {
      id: "m11-q04",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "most cost-effective",
      stem: "<p>After each game, Courtside generates about 2,000 highlight-clip rendering jobs. Each job is independent, takes one to four minutes, and must be handled by any one of a fleet of worker instances that scales with the backlog. Rendering is idempotent, so a rare duplicate render is harmless. Jobs may finish in any order. Nobody needs to read a job again after it has been rendered.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Put each job on an Amazon SQS standard queue, scale the workers on queue depth, and have each worker delete a message after rendering.", correct: true,
          why: "This is a work queue: one job, one worker, then gone. SQS hides a received message for the visibility timeout so other workers do not take it, and the worker deletes it on success. Queue depth is a direct scaling signal, and there are no shards to provision. Standard queues deliver at least once, so the rendering step should be safe to repeat, which is easy for an idempotent render." },
        { text: "Write each job to an Amazon Kinesis Data Streams stream and have the worker fleet read it with the Kinesis Client Library.", correct: false,
          why: "Kinesis assigns shards to workers rather than individual records, so parallelism is capped by the shard count, and records stay in the stream after they are processed. You pay for shard capacity to get ordering and replay that this workload does not need." },
        { text: "Send each job to an Amazon Data Firehose stream that delivers to an S3 bucket, and have workers process objects as they arrive.", correct: false,
          why: "Firehose batches records into files for delivery. It has no concept of handing one job to one worker, and coordinating workers over S3 objects would have to be built by hand." },
        { text: "Publish each job to an Amazon SNS topic with every worker instance subscribed through an HTTPS endpoint.", correct: false,
          why: "SNS delivers every message to every subscriber, so each job would be rendered by every worker. That is the opposite of one-worker-per-job processing." }
      ],
      decider: "<b>Handled by any one of a fleet</b> and <b>nobody needs to read a job again</b>. Independent tasks that are consumed and deleted describe a queue, not a stream.",
      takeaway: "Stream (Kinesis): many readers, retained, ordered per key. Queue (SQS): one reader per message, deleted on success, scales without shards.",
      refs: [
        { label: "Amazon SQS Developer Guide: What is Amazon SQS?", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/welcome.html" }
      ]
    },

    {
      id: "m11-q05",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "least operational overhead",
      stem: "<p>Betting odds updates arrive on an Amazon Kinesis Data Streams stream. The integrity team must flag any market where the odds move more than 20 percent within a sliding one-minute window, and raise the alert within seconds. The computation must keep state across events and recover from failures without losing that state.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run an Apache Flink application on Amazon Managed Service for Apache Flink that reads the stream and computes the windowed change per market.", correct: true,
          why: "Flink is built for stateful stream processing: windows, keyed state and event time. The managed service runs it, scales it, and checkpoints state so that a failure resumes without losing the window contents. Results arrive in seconds." },
        { text: "Deliver the stream to Amazon S3 with Amazon Data Firehose and run an Amazon Athena query every minute over the newly delivered objects.", correct: false,
          why: "Firehose buffers before delivery and Athena runs on a schedule, so alerts would trail the market by minutes, not seconds. Overlapping sliding windows would also have to be rebuilt in every query." },
        { text: "Attach an AWS Lambda function to the stream that compares each record with the previous price stored in a global variable.", correct: false,
          why: "Lambda execution environments are recycled and run in parallel, so in-memory state is neither shared nor durable. Keeping a reliable one-minute window would mean building state management in another service." },
        { text: "Load the stream into Amazon Redshift with streaming ingestion and refresh a materialized view that computes the change per market.", correct: false,
          why: "Redshift streaming ingestion is a real feature, but a warehouse refresh cycle is the wrong tool for second-level alerting on sliding windows, and it adds a cluster to run." }
      ],
      decider: "<b>Sliding one-minute window</b>, <b>within seconds</b> and <b>keep state across events</b>. Stateful, low-latency windowed computation on a stream is Flink.",
      takeaway: "Kinesis Data Streams or MSK carries the data; Managed Service for Apache Flink analyses it in flight with windows and durable state.",
      refs: [
        { label: "Managed Service for Apache Flink Developer Guide: What is it?", url: "https://docs.aws.amazon.com/managed-flink/latest/java/what-is.html" }
      ]
    },

    {
      id: "m11-q06",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "",
      stem: "<p>A Kinesis Data Streams stream in provisioned mode has 20 shards. Producers send shot events using the partition key <code>league-shots</code> for every record. CloudWatch shows <code>WriteProvisionedThroughputExceeded</code> errors on one shard while the stream's total incoming bytes are well below the capacity of 20 shards.</p><p>What should a solutions architect do to resolve the errors?</p>",
      select: 1,
      options: [
        { text: "Change the producers to use a high-cardinality partition key, such as the game ID combined with the shot ID.", correct: true,
          why: "Kinesis hashes the partition key to choose a shard. A single constant key sends every record to the same shard, which has its own write limit, so 19 shards sit idle. Spreading keys across many values spreads the writes across all shards." },
        { text: "Split the hot shard into two shards so that it has twice the write capacity.", correct: false,
          why: "Splitting divides the shard's hash key range, but every record still hashes to one value. All of it lands in one of the two child shards, and the error continues." },
        { text: "Switch the stream to on-demand capacity mode so that it scales with the incoming traffic.", correct: false,
          why: "On-demand mode adds shards as total traffic grows, but a single partition key still maps to one shard and one shard's limit. The skew, not the total, is the problem." },
        { text: "Register an enhanced fan-out consumer so that the shard receives dedicated throughput.", correct: false,
          why: "Enhanced fan-out gives consumers dedicated read throughput. These errors are on writes, which enhanced fan-out does not change." }
      ],
      decider: "<b>One partition key for every record</b> with errors on <b>one shard</b> while the total is low. That pattern is a hot shard from key skew, not a lack of capacity.",
      takeaway: "Throughput errors on one shard with spare total capacity means the partition key is not spreading the load. Fix the key before adding shards.",
      refs: [
        { label: "Kinesis Data Streams Developer Guide: Key concepts", url: "https://docs.aws.amazon.com/streams/latest/dev/key-concepts.html" }
      ]
    },

    {
      id: "m11-q07",
      task: "3.5",
      topic: "Streaming ingestion",
      qualifier: "",
      stem: "<p>Five applications read the same Kinesis Data Streams stream with the shared-throughput polling model. As teams added applications, read latency rose and consumers began receiving <code>ReadProvisionedThroughputExceeded</code> errors. Separately, the data science team now needs to replay up to five days of records, but the stream uses its default retention.</p><p>Which combination of actions should a solutions architect take?</p>",
      select: 2,
      options: [
        { text: "Register the applications as enhanced fan-out consumers so that each one gets its own read throughput per shard, pushed to it.", correct: true,
          why: "With shared polling, all consumers split one shard's read limit, so every new application slows the rest. Enhanced fan-out gives each registered consumer its own dedicated throughput per shard and pushes records over HTTP/2, which also lowers latency." },
        { text: "Increase the stream's data retention period so that it covers at least five days.", correct: true,
          why: "The default retention is 24 hours. Retention can be extended (at extra cost), and records stay readable for the whole period, so a consumer can start from an older position and replay." },
        { text: "Add an Amazon Data Firehose delivery stream for each application so that each one reads from its own copy.", correct: false,
          why: "Firehose reading from the stream is one more consumer on the shared limit, and it delivers to a destination rather than to an application. It neither fixes the read contention nor gives replay from the stream." },
        { text: "Turn on server-side encryption for the stream with an AWS KMS key.", correct: false,
          why: "Encryption protects the data at rest. It does not change read throughput or how long records are kept." },
        { text: "Merge adjacent shards so that each consumer reads from fewer shards and makes fewer calls.", correct: false,
          why: "Merging reduces total capacity. The contention is per shard between consumers, so fewer shards would make each one busier, not less." }
      ],
      decider: "<b>Read errors rising as applications are added</b> points to shared per-shard read throughput; <b>replay up to five days</b> with <b>default retention</b> points to the retention setting.",
      takeaway: "More consumers fighting for reads: enhanced fan-out. Need to replay further back: extend retention. Neither needs more shards.",
      refs: [
        { label: "Kinesis Data Streams Developer Guide: Enhanced fan-out consumers", url: "https://docs.aws.amazon.com/streams/latest/dev/enhanced-consumers.html" }
      ]
    },

    /* ---------- Data lake and batch ingestion ---------- */

    {
      id: "m11-q08",
      task: "3.5",
      topic: "Data lake",
      qualifier: "most cost-effective",
      stem: "<p>Courtside stores three seasons of shot data in Amazon S3 as uncompressed CSV files in a single prefix. Analysts query it with Amazon Athena, almost always filtering on a single game date and selecting four of the table's 60 columns. The monthly Athena bill is growing with every season.</p><p>Which combination of changes will reduce the query cost the most?</p>",
      select: 2,
      options: [
        { text: "Convert the data to a compressed columnar format such as Apache Parquet.", correct: true,
          why: "Athena charges per byte scanned. A columnar format lets it read only the four columns a query selects instead of every row in full, and compression shrinks those bytes further. With 4 of 60 columns, the saving is large." },
        { text: "Partition the data in S3 by game date and register the partitions in the table.", correct: true,
          why: "With partitions, a filter on game date lets Athena skip every prefix that cannot match, so a one-day query reads one day of files rather than three seasons." },
        { text: "Move the CSV files to the S3 Intelligent-Tiering storage class.", correct: false,
          why: "Storage class changes what you pay to store the files, not what Athena pays to scan them. Every query would still read every byte." },
        { text: "Run the queries in a provisioned Amazon Redshift cluster after loading the CSV files into it.", correct: false,
          why: "This trades a per-scan bill for an always-on cluster and a load pipeline. For filtered queries on a data lake it is rarely cheaper than fixing the file layout Athena reads." },
        { text: "Turn on S3 Transfer Acceleration for the bucket so that Athena reads the files faster.", correct: false,
          why: "Transfer Acceleration speeds uploads and downloads over long distances through edge locations. It does nothing for Athena, which reads from S3 inside the Region, and it does not reduce bytes scanned." }
      ],
      decider: "<b>Filtering on a single game date</b> and <b>four of 60 columns</b>. Athena's bill is bytes scanned, so the fixes are reading fewer files (partitions) and fewer columns (Parquet).",
      takeaway: "Athena cost follows bytes scanned: columnar format, compression and partitions on the columns you filter by.",
      refs: [
        { label: "Amazon Athena User Guide: Optimize Athena performance", url: "https://docs.aws.amazon.com/athena/latest/ug/performance-tuning.html" }
      ]
    },

    {
      id: "m11-q09",
      task: "3.5",
      topic: "Data lake",
      qualifier: "least operational overhead",
      stem: "<p>Partner arenas drop JSON files into an S3 bucket under prefixes such as <code>arena=denver/date=2026-03-01/</code>. New arenas and new dates appear every week, and the schema occasionally gains fields. Analysts want to query the files with standard SQL without managing any servers, and new data should become queryable without someone editing table definitions by hand.</p><p>Which combination of actions should a solutions architect take?</p>",
      select: 2,
      options: [
        { text: "Schedule an AWS Glue crawler on the bucket to create and update tables and partitions in the AWS Glue Data Catalog.", correct: true,
          why: "A crawler infers the schema, recognises the <code>key=value</code> prefixes as partitions, and on later runs adds new partitions and schema changes to the Data Catalog. Nobody edits table definitions by hand." },
        { text: "Query the tables with Amazon Athena, which uses the Glue Data Catalog as its metastore.", correct: true,
          why: "Athena is serverless SQL over S3 and reads table definitions from the Data Catalog. Once the crawler has catalogued the data, analysts can query it with nothing to provision." },
        { text: "Launch an Amazon EMR cluster with Apache Hive and keep the table definitions in the cluster's local Hive metastore.", correct: false,
          why: "EMR can query this data, but it is a cluster to run, and a local metastore must be maintained by hand and is lost with the cluster. Both conflict with the requirement." },
        { text: "Load each new file into an Amazon RDS for PostgreSQL database with a nightly script and let analysts query the database.", correct: false,
          why: "This adds a database to size and patch and a loading script to keep in step with schema changes. It is the opposite of querying the data where it lies." },
        { text: "Turn on S3 Inventory for the bucket so that analysts can query a daily list of the files with Athena.", correct: false,
          why: "S3 Inventory lists objects and their metadata, not their contents. It tells analysts which files exist, not what is in them." }
      ],
      decider: "<b>Without managing any servers</b> and <b>without someone editing table definitions by hand</b>. A crawler maintains the catalog; Athena queries it serverlessly.",
      takeaway: "Data in S3 + Glue crawler + Glue Data Catalog + Athena is the serverless data lake. The catalog is shared by Athena, Redshift Spectrum, EMR and Glue jobs.",
      refs: [
        { label: "AWS Glue Developer Guide: What is AWS Glue?", url: "https://docs.aws.amazon.com/glue/latest/dg/what-is-glue.html" },
        { label: "Amazon Athena User Guide: What is Amazon Athena?", url: "https://docs.aws.amazon.com/athena/latest/ug/what-is.html" }
      ]
    },

    {
      id: "m11-q10",
      task: "3.5",
      topic: "Data lake",
      qualifier: "least operational overhead",
      stem: "<p>The Courtside data lake holds 40 tables in the AWS Glue Data Catalog over one S3 bucket. Scouts may query the <code>players</code> table but must not see its <code>salary</code> and <code>medical_notes</code> columns. Finance may see every column. Both groups query with Amazon Athena. Today access is managed with S3 bucket policies, and the team wants to grant and audit access per table and per column in one place.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Register the S3 location with AWS Lake Formation and grant each group table and column permissions on the catalog tables.", correct: true,
          why: "Lake Formation adds database, table, column and row-level permissions on top of the Glue Data Catalog. Athena enforces them when it reads, so scouts get the table without the two columns. Grants are managed and audited centrally rather than as S3 object paths." },
        { text: "Write a bucket policy statement for each group that allows or denies access to the S3 objects behind each column.", correct: false,
          why: "S3 policies work on objects and prefixes. A Parquet or CSV file holds every column of its rows, so a bucket policy cannot hide one column while allowing the others." },
        { text: "Create a second copy of the <code>players</code> table without the sensitive columns using a nightly AWS Glue job, and give scouts access to the copy only.", correct: false,
          why: "This can hide the columns, but it duplicates data, adds a job to maintain, and does not scale to fine-grained grants across 40 tables. It is not managing access in one place." },
        { text: "Encrypt the sensitive columns' files with a separate AWS KMS key and withhold <code>kms:Decrypt</code> from the scouts' role.", correct: false,
          why: "Encryption keys apply to whole objects, not to columns inside them. The scouts would lose the entire table or keep all of it." }
      ],
      decider: "<b>Must not see two columns</b> of a table they <b>may query</b>. Column-level control inside files is beyond what S3 policies can express; it needs catalog-level permissions.",
      takeaway: "Bucket policies decide who can read objects. Lake Formation decides who can see which databases, tables, columns and rows, for every engine that uses the catalog.",
      refs: [
        { label: "AWS Lake Formation Developer Guide: What is AWS Lake Formation?", url: "https://docs.aws.amazon.com/lake-formation/latest/dg/what-is-lake-formation.html" }
      ]
    },

    {
      id: "m11-q11",
      task: "3.5",
      topic: "Data lake",
      qualifier: "least operational overhead",
      stem: "<p>The league's video archive writes new game-film metadata files to an on-premises NFS share every night. Those files must be copied to an S3 bucket in the data lake each night, with integrity checks, encryption in transit, and a report of what was transferred. The data center has a 1 Gbps internet connection with spare capacity at night.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Deploy an AWS DataSync agent on premises and schedule a DataSync task from the NFS share to the S3 bucket.", correct: true,
          why: "DataSync is built for scheduled, incremental online transfers from NFS or SMB to AWS storage. It encrypts in transit, verifies data integrity, copies only what changed, and logs and reports each task run, with no scripts to maintain." },
        { text: "Set up an AWS Transfer Family SFTP server and have an on-premises cron job upload the files to it every night.", correct: false,
          why: "Transfer Family suits external partners who already speak SFTP, FTPS or FTP. Here it would add a server endpoint and a hand-written upload job, with integrity checks and reporting still left to build." },
        { text: "Order an AWS Snowball Edge device each month and ship the accumulated files to AWS.", correct: false,
          why: "Snow devices are for large volumes that the network cannot move in time. A nightly delta over a 1 Gbps link with spare capacity is a network job, and monthly shipping misses the nightly requirement. (Current reality: Snowball Edge is closed to new customers and Snowcone was retired in November 2024; the 2022 exam still treats Snow devices as the offline-transfer answer.)" },
        { text: "Use AWS Database Migration Service with an S3 target endpoint to replicate the NFS share to the bucket.", correct: false,
          why: "DMS migrates and replicates databases. It does not read files from an NFS share." }
      ],
      decider: "<b>Every night</b> from an <b>NFS share</b> with <b>integrity checks</b> and <b>a report</b>, over a link with spare capacity. Scheduled online file transfer is DataSync.",
      takeaway: "Files over the network on a schedule: DataSync. Partners using SFTP: Transfer Family. Too much data for the link: Snow. Databases: DMS.",
      refs: [
        { label: "AWS DataSync User Guide: What is AWS DataSync?", url: "https://docs.aws.amazon.com/datasync/latest/userguide/what-is-datasync.html" }
      ]
    },

    /* ---------- Query and warehouse ---------- */

    {
      id: "m11-q12",
      task: "3.5",
      topic: "Query and warehouse",
      qualifier: "",
      stem: "<p>Courtside's finance team runs 300 dashboards that refresh every few minutes during the business day. The queries join a dozen large fact and dimension tables and must return in a few seconds with consistent performance, even when 50 analysts are working at once. The data is loaded from operational systems every hour.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Load the data into Amazon Redshift and point the dashboards at the warehouse.", correct: true,
          why: "Redshift is a columnar, massively parallel data warehouse built for repeated, complex joins over large structured tables at high concurrency. Data is stored and organised in the warehouse itself, which is what gives steady second-level response for a constant dashboard workload." },
        { text: "Keep the data in S3 and run the dashboard queries with Amazon Athena.", correct: false,
          why: "Athena is ideal for ad hoc and occasional queries over a data lake, but it re-reads the files for each query and bills per scan. Hundreds of dashboards refreshing every few minutes would be both slower and more expensive than a warehouse." },
        { text: "Load the data into Amazon OpenSearch Service and build the dashboards in OpenSearch Dashboards.", correct: false,
          why: "OpenSearch is built for search and log analytics over documents. It is not designed for relational joins across a dozen fact and dimension tables." },
        { text: "Load the data into an Amazon DynamoDB table with global secondary indexes for each dashboard filter.", correct: false,
          why: "DynamoDB serves key-based lookups at scale. It has no joins or aggregations, so each dashboard query would have to be computed in application code." }
      ],
      decider: "<b>Refresh every few minutes</b>, <b>join a dozen large tables</b> and <b>50 analysts at once</b>. A steady, heavy, join-centred BI workload is a warehouse workload.",
      takeaway: "Frequent, complex, concurrent BI queries: Redshift. Ad hoc or occasional SQL over files in S3: Athena.",
      refs: [
        { label: "Amazon Redshift Management Guide: What is Amazon Redshift?", url: "https://docs.aws.amazon.com/redshift/latest/mgmt/welcome.html" }
      ]
    },

    {
      id: "m11-q13",
      task: "3.5",
      topic: "Query and warehouse",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's Amazon Redshift cluster holds the current season. Ten earlier seasons sit in S3 as partitioned Parquet files catalogued in the AWS Glue Data Catalog. A few times a quarter, analysts need to join the historical seasons with current-season tables in the warehouse. Loading the history would triple the cluster's storage.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Create an external schema in Redshift that points at the Glue Data Catalog and query the historical tables with Redshift Spectrum.", correct: true,
          why: "Redshift Spectrum lets a Redshift query read external tables in S3 through the Data Catalog and join them with local tables in the same SQL statement. The history stays in S3, and you pay for the data Spectrum scans only when these occasional queries run." },
        { text: "Load the ten historical seasons into the Redshift cluster and add nodes to hold them.", correct: false,
          why: "This works but pays for warehouse storage and compute all year for data that is queried a few times a quarter." },
        { text: "Query the historical seasons in Amazon Athena and export the results to S3 for analysts to copy into the warehouse.", correct: false,
          why: "Athena can read the history, but it does not natively join with tables stored inside the Redshift cluster (that would need a federated query connector to deploy), and this option instead relies on a manual export-and-load step that is extra work every time." },
        { text: "Move the historical files to S3 Glacier Deep Archive and restore them before each quarterly analysis.", correct: false,
          why: "This lowers storage cost, but restores take hours and the restored data still has to be loaded or queried by something. It does not provide the join." }
      ],
      decider: "<b>Join the historical seasons with current-season tables in the warehouse</b> without loading them. A single SQL statement across warehouse and S3 is Spectrum.",
      takeaway: "Athena queries S3 on its own; Redshift Spectrum queries S3 from inside Redshift so it can join with warehouse tables.",
      refs: [
        { label: "Amazon Redshift Database Developer Guide: Amazon Redshift Spectrum", url: "https://docs.aws.amazon.com/redshift/latest/dg/c-using-spectrum.html" }
      ]
    },

    {
      id: "m11-q14",
      task: "3.5",
      topic: "Query and warehouse",
      qualifier: "",
      stem: "<p>Courtside's game servers write application logs to Amazon CloudWatch Logs. The operations team wants to search the last 30 days of logs by free text, such as a player name or an error message fragment, get results in under a second, and build interactive dashboards of error rates by service.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Stream the logs into Amazon OpenSearch Service and use OpenSearch Dashboards for the visualisations.", correct: true,
          why: "OpenSearch indexes documents for full-text search, so free-text matches return in well under a second. It is the standard AWS answer for log analytics, and OpenSearch Dashboards covers the interactive error-rate views." },
        { text: "Export the logs to S3 every day and query them with Amazon Athena using <code>LIKE</code> filters.", correct: false,
          why: "Athena can find the lines, but it scans the files on every query, so free-text searches take seconds to minutes. It also misses data until the daily export runs." },
        { text: "Load the logs into Amazon Redshift and query them with SQL from a dashboard tool.", correct: false,
          why: "A warehouse is built for structured aggregation, not text search. Free-text matching over log lines would be slow and expensive compared with an inverted index." },
        { text: "Store the logs in Amazon DynamoDB with the player name as the partition key.", correct: false,
          why: "DynamoDB finds items by key, not by arbitrary words in a message. Searching for an error fragment would mean scanning the table." }
      ],
      decider: "<b>Search by free text</b> with <b>results in under a second</b> plus <b>interactive dashboards</b> of logs. That combination is search and log analytics.",
      takeaway: "Full-text search or log analytics with dashboards: OpenSearch Service. SQL over files: Athena. Structured BI: Redshift.",
      refs: [
        { label: "Amazon OpenSearch Service Developer Guide: What is Amazon OpenSearch Service?", url: "https://docs.aws.amazon.com/opensearch-service/latest/developerguide/what-is.html" }
      ]
    },

    {
      id: "m11-q15",
      task: "3.5",
      topic: "Query and warehouse",
      qualifier: "least operational overhead",
      stem: "<p>The league office wants interactive dashboards of attendance and merchandise sales for 200 business users across all 30 teams. Each team's staff must see only their own team's rows. The data already lives in Amazon Redshift and Amazon Athena tables. The office does not want to run or patch any BI servers.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Build the dashboards in Amazon QuickSight (now Quick Sight in AWS Quick), connect it to Redshift and Athena, and apply row-level security by team.", correct: true,
          why: "QuickSight (today Quick Sight, the BI part of AWS Quick) is the managed AWS BI service. It connects to Redshift and Athena directly, shares dashboards with many readers, and supports row-level security so each user sees only the rows for their team. There are no servers to run." },
        { text: "Install an open-source BI tool on Amazon EC2 instances behind an Application Load Balancer and configure per-team filters.", correct: false,
          why: "This can deliver the dashboards, but it means running and patching BI servers, which the office ruled out." },
        { text: "Use Amazon OpenSearch Dashboards on an OpenSearch Service domain loaded with the sales data.", correct: false,
          why: "OpenSearch Dashboards visualises data indexed in OpenSearch. The data would first have to be copied out of Redshift and Athena, and it is not the natural tool for relational business reporting." },
        { text: "Schedule Amazon Athena queries that write a CSV file per team to S3 and email each team a link.", correct: false,
          why: "This is static report delivery, not interactive dashboards, and the scheduling and per-team permission plumbing would all be custom." }
      ],
      decider: "<b>Interactive dashboards for business users</b> with <b>each team sees only its own rows</b> and <b>no BI servers</b>. Managed BI with row-level security is QuickSight (now Quick Sight in AWS Quick).",
      takeaway: "Business dashboards on AWS data with no servers: QuickSight (now Quick Sight in AWS Quick); per-user data restriction is its row-level security.",
      refs: [
        { label: "AWS Quick documentation", url: "https://docs.aws.amazon.com/quick/latest/userguide/what-is.html" }
      ]
    },

    /* ---------- Processing ---------- */

    {
      id: "m11-q16",
      task: "3.5",
      topic: "Processing",
      qualifier: "least operational overhead",
      stem: "<p>Every night Courtside must transform about 400 GB of raw JSON game events in S3 into cleaned, partitioned Parquet tables. The current prototype is a single AWS Lambda function, and it times out on large games. The team writes Python, does not want to manage clusters, and would like the output tables registered in the AWS Glue Data Catalog automatically.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Rewrite the transformation as an AWS Glue ETL job in PySpark and run it on a nightly Glue trigger.", correct: true,
          why: "Glue runs Apache Spark serverlessly: you choose a worker count and pay for the run, with no cluster to manage. Spark spreads a 400 GB job across workers, has no 15-minute ceiling, and Glue jobs can write Parquet and update the Data Catalog as they go." },
        { text: "Split the work across many Lambda invocations orchestrated by AWS Step Functions, each handling one file.", correct: false,
          why: "Fan-out can avoid the timeout, but you would hand-build partitioning, shuffles and catalog updates that a Spark job does natively. That is more code to own, not less." },
        { text: "Run the transformation on a long-running Amazon EMR cluster with Spark and a scheduled step each night.", correct: false,
          why: "EMR runs the same Spark code, but the team would manage a cluster: sizing, patching and paying while it sits idle between nightly runs. They asked not to." },
        { text: "Increase the Lambda function's memory and timeout to the maximum and keep the single-function design.", correct: false,
          why: "Lambda's maximum timeout is 15 minutes. A single function processing 400 GB will still run out of time, and more memory does not lift that ceiling." }
      ],
      decider: "<b>400 GB nightly</b> with a Lambda that <b>times out</b>, plus <b>does not want to manage clusters</b>. Serverless Spark is Glue.",
      takeaway: "Short, event-driven, small transforms: Lambda. Large batch ETL without clusters: Glue. Full framework control or the wider Hadoop ecosystem: EMR.",
      refs: [
        { label: "AWS Glue Developer Guide: What is AWS Glue?", url: "https://docs.aws.amazon.com/glue/latest/dg/what-is-glue.html" }
      ]
    },

    {
      id: "m11-q17",
      task: "3.5",
      topic: "Processing",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's analytics group runs a set of Apache Spark and Apache HBase applications that rely on custom Spark configuration, specific open-source library versions and bootstrap scripts that install native code on every node. The jobs run for several hours each night on large amounts of data and can tolerate a node being interrupted and retried.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Run the jobs on Amazon EMR clusters with bootstrap actions, using Spot Instances for the task nodes.", correct: true,
          why: "EMR gives full control over the Hadoop ecosystem: framework versions, configuration, HBase and bootstrap actions that install native code. Task nodes hold no data, so running them on Spot cuts cost for interruption-tolerant work while core nodes stay On-Demand." },
        { text: "Run the jobs as AWS Glue ETL jobs with the latest Glue version and the maximum number of workers.", correct: false,
          why: "Glue runs Spark serverlessly but on an AWS-managed runtime. It does not run HBase or let you install native code on every node with bootstrap scripts, so the applications would need rework." },
        { text: "Rewrite the applications as Amazon Athena queries over the data in S3.", correct: false,
          why: "Athena runs SQL. It cannot run Spark applications with custom libraries or an HBase workload." },
        { text: "Run the jobs on an EMR cluster that uses only On-Demand Instances for every node type.", correct: false,
          why: "This meets the functional needs, but the jobs tolerate interruption, so paying On-Demand for the stateless task nodes leaves the easy saving on the table." }
      ],
      decider: "<b>HBase</b>, <b>specific library versions</b> and <b>bootstrap scripts that install native code</b> require control over the cluster; <b>tolerate a node being interrupted</b> unlocks Spot.",
      takeaway: "Need the framework itself (Spark, Hadoop, HBase, Presto) with your own configuration: EMR. Spot fits task nodes because they hold no HDFS data.",
      refs: [
        { label: "Amazon EMR Management Guide: What is Amazon EMR?", url: "https://docs.aws.amazon.com/emr/latest/ManagementGuide/emr-what-is-emr.html" }
      ]
    },

    /* ---------- Machine learning services ---------- */

    {
      id: "m11-q18",
      task: "3.5",
      topic: "ML services",
      qualifier: "least operational overhead",
      stem: "<p>Courtside receives thousands of scanned vendor invoices as PDF files, and thousands of fan emails a day. It needs to pull line items and totals out of the invoice tables into its accounting system, and to tag each fan email as positive, negative or neutral. The team has no machine learning expertise and does not want to train models.</p><p>Which combination of services should a solutions architect use?</p>",
      select: 2,
      options: [
        { text: "Amazon Textract, to extract text, tables and key-value pairs from the scanned invoices.", correct: true,
          why: "Textract goes beyond OCR: it understands document structure, so it returns table cells and form fields such as totals, not just a block of characters. It is a pretrained API." },
        { text: "Amazon Comprehend, to detect the sentiment of each fan email.", correct: true,
          why: "Comprehend is the natural language processing service. Sentiment detection is a built-in, pretrained API call that returns positive, negative, neutral or mixed." },
        { text: "Amazon Rekognition, to read the text in the invoice images.", correct: false,
          why: "Rekognition analyses images and video for objects, faces, scenes and moderation. It can spot text in a picture, but it does not understand invoice tables or form fields." },
        { text: "Amazon Lex, to classify the fan emails by their intent.", correct: false,
          why: "Lex builds conversational bots that recognise intents in a chat or voice dialogue. It is not a batch sentiment classifier for emails." },
        { text: "Amazon SageMaker AI, to train custom extraction and sentiment models.", correct: false,
          why: "SageMaker AI is for building and training your own models. The team has no ML expertise and pretrained services already cover both tasks." }
      ],
      decider: "<b>Tables in scanned invoices</b> is document structure (Textract); <b>positive, negative or neutral</b> is sentiment in text (Comprehend); <b>does not want to train models</b> rules out SageMaker AI.",
      takeaway: "Documents and forms: Textract. Meaning in text (sentiment, entities, key phrases): Comprehend. Images and video: Rekognition. Chatbots: Lex.",
      refs: [
        { label: "Amazon Textract Developer Guide: What is Amazon Textract?", url: "https://docs.aws.amazon.com/textract/latest/dg/what-is.html" },
        { label: "Amazon Comprehend Developer Guide: What is Amazon Comprehend?", url: "https://docs.aws.amazon.com/comprehend/latest/dg/what-is.html" }
      ]
    },

    {
      id: "m11-q19",
      task: "3.5",
      topic: "ML services",
      qualifier: "least operational overhead",
      stem: "<p>Fans upload photos from games to Courtside's community gallery. Before a photo is published, the site must automatically reject images that contain explicit or violent content and tag the rest with labels such as <i>basketball</i>, <i>crowd</i> or <i>arena</i> for search. The team wants a managed API and no model training.</p><p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Call Amazon Rekognition content moderation and label detection on each uploaded image.", correct: true,
          why: "Rekognition is the pretrained image and video analysis service. Its moderation API flags explicit and violent content, and label detection returns objects and scenes for tagging. Both are single API calls." },
        { text: "Send each image to Amazon Textract and reject images whose extracted text contains blocked words.", correct: false,
          why: "Textract reads text and document structure. Most inappropriate images contain no text at all, and it does not label objects or scenes." },
        { text: "Run each image's caption through Amazon Comprehend to detect toxic language before publishing.", correct: false,
          why: "Comprehend analyses text. It would never look at the picture itself, so explicit images with innocent captions would be published." },
        { text: "Train an image classification model in Amazon SageMaker AI on a labelled set of approved and rejected photos.", correct: false,
          why: "This could work eventually, but it needs labelled data, training and an endpoint to run. A pretrained managed API already does both tasks, and the team ruled out training." }
      ],
      decider: "<b>Reject explicit or violent images</b> and <b>tag with labels</b> with <b>no model training</b>. Pretrained image analysis is Rekognition.",
      takeaway: "Pictures and video (labels, faces, moderation): Rekognition. Reach for SageMaker AI only when no pretrained service fits.",
      refs: [
        { label: "Amazon Rekognition Developer Guide: What is Amazon Rekognition?", url: "https://docs.aws.amazon.com/rekognition/latest/dg/what-is.html" }
      ]
    },

    {
      id: "m11-q20",
      task: "3.5",
      topic: "ML services",
      qualifier: "least operational overhead",
      stem: "<p>Courtside records Spanish-language radio commentary for every game. The league wants an English text version of each broadcast, searchable on its website the day after the game. The team does not want to train or host any models.</p><p>Which combination of services should be used to produce the English text?</p>",
      select: 2,
      options: [
        { text: "Amazon Transcribe, to convert the Spanish audio into Spanish text.", correct: true,
          why: "Transcribe is automatic speech recognition: audio in, text out, with support for Spanish and many other languages. It is the first step: getting words out of the recording." },
        { text: "Amazon Translate, to translate the Spanish transcript into English.", correct: true,
          why: "Translate is managed neural machine translation from text to text. Fed the transcript, it produces the English version." },
        { text: "Amazon Polly, to turn the commentary into English text.", correct: false,
          why: "Polly works in the opposite direction: it turns text into lifelike speech. It does not produce text from audio." },
        { text: "Amazon Lex, to understand the commentary and output it as English.", correct: false,
          why: "Lex builds conversational interfaces that recognise a user's intent in a dialogue. It is not a transcription or translation pipeline for long recordings." },
        { text: "Amazon Comprehend, to convert the audio into language-independent text.", correct: false,
          why: "Comprehend analyses text that already exists, for sentiment, entities and key phrases. It does not take audio as input or translate." }
      ],
      decider: "<b>Spanish-language</b> <b>audio</b> to <b>English text</b> is two steps: speech to text (Transcribe), then language to language (Translate).",
      takeaway: "Transcribe: speech to text. Polly: text to speech. Translate: text to text across languages. Chain them for audio in one language to text in another.",
      refs: [
        { label: "Amazon Transcribe Developer Guide: What is Amazon Transcribe?", url: "https://docs.aws.amazon.com/transcribe/latest/dg/what-is.html" },
        { label: "Amazon Translate Developer Guide: What is Amazon Translate?", url: "https://docs.aws.amazon.com/translate/latest/dg/what-is.html" }
      ]
    }

  ]
};
