/* Module 5 question bank: Events and APIs.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m05"] = {
  title: "Events and APIs",
  questions: [

    /* ---------- Queues (SQS) ---------- */

    {
      id: "m05-q01",
      task: "2.1",
      topic: "Queues",
      qualifier: "",
      stem: "<p>Courtside's scoreboard updater reads play-by-play events from an Amazon SQS standard queue. Each message takes the worker about 90 seconds to process because it rebuilds several box-score views. The team notices that many plays are applied twice, and the scoreboard occasionally shows doubled points. The queue still uses its default settings.</p>" +
        "<p>What should a solutions architect change first?</p>",
      select: 1,
      options: [
        { text: "Raise the queue's visibility timeout above the worst-case processing time, and have the worker delete each message only after it finishes.", correct: true,
          why: "The default visibility timeout is 30 seconds. A message that is still being worked on becomes visible again after that, and a second worker picks it up. Setting the timeout above the real processing time (with headroom) stops the redelivery; deleting only after success keeps the at-least-once guarantee for real crashes." },
        { text: "Convert the queue to an SQS FIFO queue so that each message is delivered exactly once to the scoreboard updater.", correct: false,
          why: "FIFO deduplicates messages that are <em>sent</em> twice within the deduplication window, but it still makes a message visible again when its visibility timeout expires before deletion. The slow worker would cause the same duplicates, and you would also give up standard-queue throughput." },
        { text: "Enable long polling by setting the receive message wait time to 20 seconds on the queue and on the workers.", correct: false,
          why: "Long polling cuts empty receives and cost. It has nothing to do with how long a received message stays hidden, so the duplicates continue." },
        { text: "Set a delivery delay on the queue so that new messages stay hidden for 90 seconds before any worker can receive them.", correct: false,
          why: "A delay queue hides a message <em>before</em> its first receive. The problem happens <em>after</em> the receive, while processing runs past 30 seconds, so the delay only makes the scoreboard slower." }
      ],
      decider: "<b>About 90 seconds</b> of processing with <b>default settings</b>: the default visibility timeout is shorter than the work, so the message reappears mid-processing.",
      takeaway: "Visibility timeout must exceed processing time. Delay hides a message before the first receive; visibility timeout hides it after each receive.",
      refs: [{ label: "SQS Developer Guide: Visibility timeout", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html" }]
    },

    {
      id: "m05-q02",
      task: "2.1",
      topic: "Queues",
      qualifier: "least operational overhead",
      stem: "<p>One malformed play-by-play message makes the stats aggregator throw an exception every time it is read. Because the worker never deletes it, the message keeps coming back, consumes worker time, and hides real problems in the logs. The team wants bad messages set aside automatically for later inspection while the rest of the queue keeps flowing.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Configure a dead-letter queue with a redrive policy that moves a message after a small maximum receive count, and alarm on the dead-letter queue's depth.", correct: true,
          why: "A redrive policy counts receives. After the configured number of failed attempts SQS moves the message to the dead-letter queue by itself. An alarm on that queue's visible messages tells the team something needs inspection, and redrive can later move fixed messages back." },
        { text: "Change the worker to catch the exception, write the message body to an S3 bucket, and then delete it from the queue.", correct: false,
          why: "It works, but it is custom code you must write, test and maintain for every consumer. SQS already provides this behaviour as configuration." },
        { text: "Reduce the queue's message retention period so that a message that keeps failing expires quickly and stops being received.", correct: false,
          why: "Retention applies to every message, so a short value would also drop good messages during a backlog. The bad message would be lost rather than kept for inspection." },
        { text: "Raise the visibility timeout to the maximum so that a failing message is retried only a few times per day.", correct: false,
          why: "This slows the loop but never ends it, and it also delays recovery for good messages whose worker really did crash." }
      ],
      decider: "<b>Set aside automatically for later inspection</b> and <b>least operational overhead</b>: that is exactly what a dead-letter queue with a max receive count does without code.",
      takeaway: "Poison message: dead-letter queue plus a max receive count, plus an alarm on the DLQ depth.",
      refs: [{ label: "SQS Developer Guide: Dead-letter queues", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html" }]
    },

    {
      id: "m05-q03",
      task: "2.1",
      topic: "Queues",
      qualifier: "",
      stem: "<p>Courtside records fouls and substitutions for each game. For any one game, events must be applied in the order they happened, and a retried send from the scorer's tablet must not create a second foul. Many games run at the same time, and throughput across games matters more than ordering across games.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Use an SQS FIFO queue with the game ID as the message group ID and a deduplication ID (or content-based deduplication) on each send.", correct: true,
          why: "FIFO keeps strict order within a message group and lets different groups be consumed in parallel, so each game is ordered while games scale out. Deduplication drops a resend within the deduplication window, which removes the double foul." },
        { text: "Use an SQS standard queue and include a timestamp in each message so that the consumer can sort events before applying them.", correct: false,
          why: "Standard queues give best-effort ordering and at-least-once delivery. A consumer cannot reliably sort what it has not received yet, and nothing removes the duplicate send." },
        { text: "Use an SQS FIFO queue with the same message group ID on every message so that all events are applied in one global order.", correct: false,
          why: "One group means one ordered stream processed by one consumer at a time. It gives ordering the scenario did not ask for and throws away the parallelism across games that it did ask for." },
        { text: "Use an SNS standard topic with an SQS standard queue subscribed, and enable raw message delivery to preserve order.", correct: false,
          why: "Raw message delivery only removes the SNS JSON envelope. Neither standard SNS nor standard SQS guarantees order or exactly-once processing." }
      ],
      decider: "<b>In order for any one game</b> plus <b>throughput across games</b>: FIFO with the game as the message group ID.",
      takeaway: "FIFO orders within a message group, not across the whole queue. Pick the group key that matches the ordering you need.",
      refs: [{ label: "SQS Developer Guide: FIFO queues", url: "https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-fifo-queues.html" }]
    },

    {
      id: "m05-q04",
      task: "3.2",
      topic: "Queues",
      qualifier: "most cost-effective",
      stem: "<p>Courtside's highlight renderer runs on an EC2 Auto Scaling group that reads jobs from an SQS queue. During tournaments, thousands of jobs arrive in a few minutes; overnight the queue is empty for hours. The current policy scales on average CPU, which lags behind the backlog and keeps two idle instances all night.</p>" +
        "<p>Which solution is the MOST cost-effective way to keep the backlog short?</p>",
      select: 1,
      options: [
        { text: "Use target tracking on a custom metric of queue messages visible divided by running instances (backlog per instance), with a minimum capacity of zero and a queue-depth step policy that launches the first instance.", correct: true,
          why: "Backlog per instance measures the actual work waiting for each worker, so the group grows as soon as jobs pile up and shrinks to nothing when the queue is empty. CPU only rises after instances are already busy. With a minimum of zero, also add a simple step policy on queue depth (<code>ApproximateNumberOfMessagesVisible</code> &gt; 0) to launch the first instance, because backlog per instance has no value while no instance is running." },
        { text: "Keep CPU-based scaling and add scheduled actions that raise capacity before each tournament and lower it afterwards.", correct: false,
          why: "Scheduled actions help when load is predictable, but bursts here depend on game timing. It still pays for idle instances and still reacts to CPU rather than to the queue." },
        { text: "Replace the queue with an SNS topic that invokes an HTTPS endpoint on each instance so that work is pushed directly to workers.", correct: false,
          why: "Push delivery removes the buffer. A burst would overwhelm the running instances, and SNS retries do not replace a durable queue that holds work until capacity appears." },
        { text: "Set the desired capacity to the peak tournament size permanently so that the backlog never builds.", correct: false,
          why: "This keeps the backlog short but pays for peak capacity all night, which fails the cost-effective requirement." }
      ],
      decider: "<b>Most cost-effective</b>, <b>thousands of jobs arrive in a few minutes</b> and <b>the queue is empty for hours</b>: scale on backlog per instance and allow zero.",
      takeaway: "Scale queue consumers on queue depth (backlog per instance), not on CPU.",
      refs: [{ label: "EC2 Auto Scaling: Scaling based on Amazon SQS", url: "https://docs.aws.amazon.com/autoscaling/ec2/userguide/as-using-sqs-queue.html" }]
    },

    {
      id: "m05-q05",
      task: "2.1",
      topic: "Queues",
      qualifier: "",
      stem: "<p>A Lambda function is subscribed to an SQS standard queue and writes each play to a DynamoDB table of player stats. The queue's visibility timeout is set equal to the function timeout. Occasionally a play is counted twice when an invocation runs long or times out, although no one sent it twice. The team cannot accept double-counted stats.</p>" +
        "<p>Which combination of actions should a solutions architect take?</p>",
      select: 2,
      options: [
        { text: "Make the handler idempotent: record each play ID with a conditional write and skip plays whose ID has already been recorded.", correct: true,
          why: "Standard SQS is at-least-once, and a message whose processing timed out will be delivered again. A conditional write on the play ID turns the second delivery into a no-op, which is the only real defence against redelivery." },
        { text: "Set the queue's visibility timeout to several times the function timeout so that a slow invocation does not release the message to another one.", correct: true,
          why: "Lambda requires the visibility timeout to be at least the function timeout, and AWS recommends at least six times the function timeout so that batching, throttling and retries do not release a message to another invocation while the first one is still writing. The timed-out message itself will still be retried, which is why the idempotent handler is also needed." },
        { text: "Enable long polling on the queue so that Lambda receives fewer duplicate messages.", correct: false,
          why: "Long polling reduces empty responses and can reduce false empty reads, but it does not stop redelivery of a message that timed out." },
        { text: "Reduce the batch size to one message so that a failure cannot cause duplicates.", correct: false,
          why: "Smaller batches reduce how many messages are retried together, but a single message can still be redelivered after a timeout. It also lowers throughput." },
        { text: "Increase the message retention period to 14 days so that no play is lost before it is processed.", correct: false,
          why: "Retention protects against loss, not duplication. The problem here is a play counted twice." }
      ],
      decider: "<b>Visibility timeout is set equal to the function timeout</b> and <b>counted twice when an invocation runs long or times out, although no one sent it twice</b>: this is redelivery, so you need idempotency plus a visibility timeout several times the function timeout.",
      takeaway: "At-least-once delivery means consumers must be idempotent; the visibility timeout must cover the consumer's maximum run time.",
      refs: [{ label: "Lambda Developer Guide: Using Lambda with Amazon SQS", url: "https://docs.aws.amazon.com/lambda/latest/dg/with-sqs.html" }]
    },

    /* ---------- Fan-out (SNS) ---------- */

    {
      id: "m05-q06",
      task: "2.1",
      topic: "Fan-out and routing",
      qualifier: "",
      stem: "<p>The game simulator publishes each play once. The scoreboard updater, the stats aggregator and the notification service each need every play, and each must be able to fall behind or be redeployed for an hour without losing anything or slowing the others.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Publish to an SNS topic and subscribe a separate SQS queue for each service; each service reads only its own queue.", correct: true,
          why: "SNS copies each message to every subscription, and each SQS queue buffers its own copy durably. A slow or redeploying consumer only grows its own backlog; the others are unaffected." },
        { text: "Publish to one SQS queue that all three services read from with long polling.", correct: false,
          why: "A queue delivers each message to one consumer, which then deletes it. The three services would split the plays between them instead of each receiving all of them." },
        { text: "Publish to an SNS topic and subscribe each service's HTTPS endpoint directly to the topic.", correct: false,
          why: "Every service gets every play, but an endpoint that is down for an hour depends on SNS delivery retries rather than a durable buffer, and messages can be lost when retries run out." },
        { text: "Have the simulator call each service's API in turn and retry any failed call.", correct: false,
          why: "This couples the producer to every consumer: one slow service slows the simulator and the others, which is the opposite of decoupling." }
      ],
      decider: "<b>Each need every play</b> and each must be able to <b>fall behind or be redeployed for an hour</b>: fan-out (SNS) plus a durable buffer per consumer (SQS).",
      takeaway: "SNS to SQS fan-out: every consumer gets a copy, and each copy waits in its own queue.",
      refs: [{ label: "SNS Developer Guide: Fanout to Amazon SQS queues", url: "https://docs.aws.amazon.com/sns/latest/dg/sns-sqs-as-subscriber.html" }]
    },

    {
      id: "m05-q07",
      task: "2.1",
      topic: "Fan-out and routing",
      qualifier: "least operational overhead",
      stem: "<p>The notification service subscribes an SQS queue to the play-by-play SNS topic, but it only cares about plays whose <code>type</code> attribute is <code>score</code> or <code>foul</code>. Today it receives every play and discards most of them, which wastes Lambda invocations.</p>" +
        "<p>Which solution meets this requirement with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Add a subscription filter policy on the notification queue's subscription that matches <code>type</code> values <code>score</code> and <code>foul</code>.", correct: true,
          why: "SNS evaluates the filter policy before delivery, so only matching messages reach the queue. No code changes, and the other subscriptions keep receiving everything." },
        { text: "Create a second SNS topic for scores and fouls and change the simulator to publish those plays to both topics.", correct: false,
          why: "It works but pushes routing logic into the producer, which now has to know about consumers. Filter policies exist to avoid exactly that." },
        { text: "Add a Lambda function between the topic and the queue that forwards only scores and fouls.", correct: false,
          why: "A custom forwarder is extra code and cost to do what SNS filtering does natively." },
        { text: "Configure an SQS delay on the notification queue and have the consumer skip other play types.", correct: false,
          why: "Delay only postpones delivery. The unwanted plays still arrive and still invoke the consumer." }
      ],
      decider: "<b>Only plays whose type attribute is score or foul</b> on one subscription: a subscription filter policy.",
      takeaway: "Filter at the subscription with an SNS filter policy, not in the producer or in consumer code.",
      refs: [{ label: "SNS Developer Guide: Message filtering", url: "https://docs.aws.amazon.com/sns/latest/dg/sns-message-filtering.html" }]
    },

    {
      id: "m05-q08",
      task: "2.1",
      topic: "Fan-out and routing",
      qualifier: "",
      stem: "<p>Courtside must react to events from three sources: its own ticketing service, a third-party SaaS partner that offers an EventBridge integration, and AWS service events such as EC2 instance state changes. Different teams want to add new consumers with rules on fields deep in the event body, and the security team wants to replay last week's ticketing events into a test environment after a bug fix.</p>" +
        "<p>Which service best meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Amazon EventBridge, with rules on an event bus and an archive for the ticketing events.", correct: true,
          why: "EventBridge receives AWS service events, partner (SaaS) events and custom events; rules match on any field in the event body; and archive and replay let you resend past events. That covers all three needs in one managed service." },
        { text: "Amazon SNS standard topics with subscription filter policies on message body.", correct: false,
          why: "SNS can filter on message attributes or body, but it has no native SaaS partner sources, no AWS service event bus, and no archive and replay." },
        { text: "Amazon Kinesis Data Streams with a retention period of seven days.", correct: false,
          why: "A stream can be re-read within its retention, but Kinesis has no content-based routing rules, no partner sources, and consumers must manage shards and checkpoints." },
        { text: "Amazon SQS with one queue per consumer team and a 14-day retention period.", correct: false,
          why: "Queues buffer for one consumer; they do not route by content, receive SaaS or AWS service events, or replay messages that were already deleted." }
      ],
      decider: "<b>SaaS partner</b>, <b>AWS service events</b>, <b>rules on fields</b> and <b>replay</b>: four EventBridge features at once.",
      takeaway: "Many sources, content-based routing, SaaS integrations or replay: EventBridge. Simple high-throughput fan-out: SNS.",
      refs: [{ label: "EventBridge User Guide: What is Amazon EventBridge?", url: "https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-what-is.html" }]
    },

    {
      id: "m05-q09",
      task: "2.1",
      topic: "Fan-out and routing",
      qualifier: "",
      stem: "<p>Courtside's ball-tracking cameras send position readings 25 times a second from every court. Two applications need the full stream: a real-time heat-map builder and a model that is retrained by replaying the last 24 hours of readings. Readings from one court must be processed in order.</p>" +
        "<p>Which service should carry the readings?</p>",
      select: 1,
      options: [
        { text: "Amazon Kinesis Data Streams, partitioned by court ID.", correct: true,
          why: "A stream keeps records for its retention period, lets several consumers read the same data independently, and orders records within a shard by partition key. Replaying the last day is simply reading from an older position." },
        { text: "An SQS FIFO queue with the court ID as the message group ID.", correct: false,
          why: "Ordering per court works, but a message is gone once one consumer deletes it. Two independent consumers and a 24-hour replay do not fit a queue." },
        { text: "An SNS FIFO topic with one SQS FIFO queue per application.", correct: false,
          why: "Fan-out works and order is kept, but once each queue's copy is consumed it cannot be replayed, and FIFO throughput limits are a poor fit for high-rate sensor data." },
        { text: "Amazon EventBridge with an archive, and one rule per application.", correct: false,
          why: "Archive and replay exist, but EventBridge is built for discrete business events, not ordered high-frequency telemetry, and it does not guarantee ordering." }
      ],
      decider: "<b>Two applications need the full stream</b>, one <b>replaying the last 24 hours</b>, and <b>25 times a second</b> per court <b>in order</b>: a stream, not a queue.",
      takeaway: "Need to re-read data or have many independent readers of an ordered high-rate feed: Kinesis Data Streams. Need work items consumed once: SQS.",
      refs: [{ label: "Kinesis Data Streams Developer Guide: What is Kinesis Data Streams?", url: "https://docs.aws.amazon.com/streams/latest/dev/introduction.html" }]
    },

    {
      id: "m05-q10",
      task: "2.1",
      topic: "Fan-out and routing",
      qualifier: "",
      stem: "<p>Courtside is splitting into several AWS accounts in one AWS Organization. Order events produced in the <code>ticketing</code> account must trigger a Lambda function in the <code>loyalty</code> account and a Step Functions workflow in the <code>finance</code> account. Each consumer team wants to own its own rules without asking the ticketing team for changes.</p>" +
        "<p>Which combination of steps is part of a solution that meets these requirements?</p>",
      select: 2,
      options: [
        { text: "In the ticketing account, add a rule that sends order events to the event buses of the loyalty and finance accounts.", correct: true,
          why: "EventBridge can target an event bus in another account. One forwarding rule per destination bus is all the ticketing team owns. (Since 2025 a rule can also target a Lambda function or queue in another account directly, but then the rules would live in the ticketing account, which the consumer teams do not want.)" },
        { text: "On the loyalty and finance event buses, add a resource-based policy that allows the ticketing account (or the organization) to put events, and let each team write its own rules on its bus.", correct: true,
          why: "The receiving bus must permit the sender through its resource policy. Once events arrive on a team's own bus, that team writes and changes its own rules and targets." },
        { text: "Create IAM users in the ticketing account for the loyalty and finance teams so they can edit rules on the ticketing bus.", correct: false,
          why: "This puts consumer rules back in the producer's account and uses long-lived IAM users, the opposite of what the teams asked for." },
        { text: "Replace EventBridge with an SQS queue in the ticketing account that both consumer accounts poll.", correct: false,
          why: "A queue gives each message to one consumer, so loyalty and finance would split the events rather than each receiving all of them." },
        { text: "Enable EventBridge archive and replay on the ticketing bus so that consumer accounts can read the archive.", correct: false,
          why: "Archives replay events to the same bus; they are not a cross-account delivery path." }
      ],
      decider: "<b>Each consumer team wants to own its own rules</b>: forward to each team's bus, and let the bus policy allow it.",
      takeaway: "Cross-account EventBridge: sender rule targets the other account's bus; receiver bus policy allows the sender.",
      refs: [{ label: "EventBridge User Guide: Event buses", url: "https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-event-bus.html" }]
    },

    /* ---------- Orchestration ---------- */

    {
      id: "m05-q11",
      task: "2.1",
      topic: "Orchestration",
      qualifier: "least operational overhead",
      stem: "<p>After each game, Courtside runs post-game processing: finalize stats, generate highlight clips (which can take 40 minutes), wait for a referee to approve the official box score (sometimes the next day), then publish. Each step is a Lambda function or a container task. Today a cron script chains them and loses track of games when it crashes.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "An AWS Step Functions Standard workflow with retries on each task and a callback task token for the referee approval.", correct: true,
          why: "Standard workflows run for up to a year, keep durable state for every execution, and support waiting for a human with a task token. Retries and catch handle failed steps without custom code." },
        { text: "An AWS Step Functions Express workflow started for each game.", correct: false,
          why: "Express workflows are built for short, high-volume runs of a few minutes at most. A workflow that waits for an approval until the next day does not fit." },
        { text: "A chain of SQS queues between the steps, with each function sending a message to the next queue.", correct: false,
          why: "Queues decouple steps but nothing tracks the whole run: no central view of where a game is, and the human wait and error branches all become custom code." },
        { text: "An EventBridge Scheduler schedule that runs each step at a fixed time after the game ends.", correct: false,
          why: "Fixed times ignore how long each step really takes and cannot wait for an approval or branch on failure." }
      ],
      decider: "<b>Wait for a referee to approve the official box score (sometimes the next day)</b>: a long-running, stateful workflow with a human step means Step Functions Standard.",
      takeaway: "Long-running, auditable, human-in-the-loop: Standard. Short, high-volume event processing: Express.",
      refs: [{ label: "Step Functions Developer Guide: What is Step Functions?", url: "https://docs.aws.amazon.com/step-functions/latest/dg/welcome.html" }]
    },

    {
      id: "m05-q12",
      task: "3.2",
      topic: "Orchestration",
      qualifier: "most cost-effective",
      stem: "<p>Every play-by-play event goes through a short workflow: validate, enrich with player data, and write to two tables. The workflow takes under a second and runs about 3,000 times a second during busy evenings. The team wants a visual workflow with retries, and if an event is processed twice the writes are idempotent.</p>" +
        "<p>Which solution is the MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "AWS Step Functions Express workflows.", correct: true,
          why: "Express workflows are priced by number of requests and duration and support very high start rates, which fits sub-second, high-volume runs. Their at-least-once semantics (for asynchronous starts) are acceptable because the writes are idempotent." },
        { text: "AWS Step Functions Standard workflows.", correct: false,
          why: "Standard is priced per state transition and has lower start-rate limits. At thousands of runs a second it costs far more and would be throttled, while its exactly-once and long-duration features are not needed." },
        { text: "An Amazon MQ broker with one queue per workflow step.", correct: false,
          why: "A broker gives you an always-on instance to pay for and manage, and no visual workflow or built-in retry logic." },
        { text: "An EC2 instance running an open-source workflow engine.", correct: false,
          why: "Possible, but you pay for idle capacity and operate the engine yourself; it is neither the cheapest nor the simplest here." }
      ],
      decider: "<b>Under a second</b>, <b>3,000 times a second</b>, and <b>idempotent writes</b>: Express, whose at-least-once semantics are acceptable here.",
      takeaway: "Express: high volume, short duration, priced by requests and duration. Standard: exactly-once, long-running, priced per transition.",
      refs: [{ label: "Step Functions Developer Guide: Choosing workflow type", url: "https://docs.aws.amazon.com/step-functions/latest/dg/choosing-workflow-type.html" }]
    },

    {
      id: "m05-q13",
      task: "2.1",
      topic: "Orchestration",
      qualifier: "least operational overhead",
      stem: "<p>The league's ticket-scanning system is an on-premises Java application that publishes and consumes messages through JMS against an Apache ActiveMQ broker. The league wants to move the broker to AWS quickly, with no change to the application code, and wants AWS to handle patching and failover of the broker.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        { text: "Amazon MQ for ActiveMQ in an active/standby deployment across two Availability Zones.", correct: true,
          why: "Amazon MQ runs managed ActiveMQ (and RabbitMQ) brokers that speak the same protocols and APIs, such as JMS, AMQP, MQTT and STOMP, so the application only needs a new endpoint. Active/standby gives managed failover." },
        { text: "Amazon SQS with the Amazon SQS Java Messaging Library.", correct: false,
          why: "SQS is the better choice for new cloud applications, but moving to it means changing client libraries and dropping broker features the app may rely on. It fails the no-code-change requirement." },
        { text: "Amazon SNS topics with SQS queues subscribed to replace the JMS topics and queues.", correct: false,
          why: "Again a redesign: SNS and SQS do not speak JMS over the wire, so the application would have to be rewritten." },
        { text: "ActiveMQ installed on EC2 instances in an Auto Scaling group.", correct: false,
          why: "The code stays the same, but the team patches and manages failover itself, which the league explicitly does not want." }
      ],
      decider: "<b>JMS</b>, <b>ActiveMQ</b>, <b>no change to the application code</b>: Amazon MQ.",
      takeaway: "Existing JMS, AMQP, MQTT or STOMP clients: Amazon MQ. New cloud-native messaging: SQS and SNS.",
      refs: [{ label: "Amazon MQ Developer Guide: What is Amazon MQ?", url: "https://docs.aws.amazon.com/amazon-mq/latest/developer-guide/welcome.html" }]
    },

    {
      id: "m05-q14",
      task: "2.1",
      topic: "Orchestration",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's sales team keeps sponsor contracts in Salesforce. The analytics team needs those records copied into an S3 data lake every night, with a few fields masked and filtered, so that they can join them with attendance data.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        { text: "Create an Amazon AppFlow flow from Salesforce to Amazon S3 on a nightly schedule, with filter and mask tasks in the flow.", correct: true,
          why: "AppFlow is a managed integration service with built-in SaaS connectors, scheduling, and simple transformations such as masking and filtering. Nothing to code or host." },
        { text: "Write a Lambda function that calls the Salesforce API, transforms the records, and writes them to S3, invoked by an EventBridge schedule.", correct: false,
          why: "It works, but you own the API client, pagination, credential refresh and error handling. AppFlow already does this." },
        { text: "Use Amazon Data Firehose with Salesforce as a direct source and S3 as the destination.", correct: false,
          why: "Firehose delivers streaming records that producers push to it; it does not pull data out of SaaS applications on a schedule." },
        { text: "Set up EventBridge partner events from Salesforce and archive them to S3.", correct: false,
          why: "Partner events carry change notifications as they happen; they are not a nightly bulk copy of records, and archives are not readable S3 objects." }
      ],
      decider: "<b>Salesforce</b> records <b>copied into an S3 data lake every night, with a few fields masked</b> and <b>least operational overhead</b>: a managed SaaS connector, AppFlow.",
      takeaway: "Moving data between SaaS applications and AWS without code: Amazon AppFlow.",
      refs: [{ label: "Amazon AppFlow User Guide: What is Amazon AppFlow?", url: "https://docs.aws.amazon.com/appflow/latest/userguide/what-is-appflow.html" }]
    },

    /* ---------- API Gateway ---------- */

    {
      id: "m05-q15",
      task: "3.2",
      topic: "API Gateway",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is building a public JSON API that proxies requests to Lambda functions. Callers sign in with an OpenID Connect provider and send a JWT. The team needs no request validation, caching, usage plans or API keys, and wants the lowest cost and latency.</p>" +
        "<p>Which solution is the MOST cost-effective?</p>",
      select: 1,
      options: [
        { text: "An API Gateway HTTP API with a JWT authorizer and Lambda integrations.", correct: true,
          why: "HTTP APIs are cheaper and lighter than REST APIs and have a built-in JWT authorizer for OIDC and OAuth 2.0 tokens. The features they lack (caching, usage plans, API keys, request validation) are exactly the ones the team does not need." },
        { text: "An API Gateway REST API with a Lambda authorizer that validates the JWT.", correct: false,
          why: "This works but costs more per request and adds a Lambda invocation for authorization. REST APIs are the right choice when you need their extra features." },
        { text: "An API Gateway WebSocket API with a Lambda authorizer on the <code>$connect</code> route.", correct: false,
          why: "WebSocket APIs are for long-lived two-way connections such as live scoreboards. A request-response JSON API does not need them." },
        { text: "An Application Load Balancer with Lambda targets and an OIDC authenticate action.", correct: false,
          why: "Possible, but an ALB is billed per hour even when idle, and its OIDC action is designed for browser login flows rather than API callers sending a bearer token." }
      ],
      decider: "<b>JWT</b> plus <b>no caching, usage plans or API keys</b> plus <b>lowest cost</b>: HTTP API.",
      takeaway: "HTTP API by default for simple proxies with JWT auth; REST API when you need caching, usage plans, API keys, WAF or request validation.",
      refs: [{ label: "API Gateway Developer Guide: Choose between REST APIs and HTTP APIs", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-vs-rest.html" }]
    },

    {
      id: "m05-q16",
      task: "3.2",
      topic: "API Gateway",
      qualifier: "",
      stem: "<p>Courtside sells its live-stats API to media partners. Each partner pays for a tier with a different request rate and a monthly request quota, and partners must not be able to starve each other. A popular read endpoint returns standings that change only every few minutes and is putting load on the backend.</p>" +
        "<p>Which combination of features should a solutions architect use?</p>",
      select: 2,
      options: [
        { text: "API Gateway REST API usage plans, with an API key per partner associated with the plan for its tier.", correct: true,
          why: "Usage plans set throttling (rate and burst) and quotas per API key, so each partner gets its tier's limits and one cannot use up another's share." },
        { text: "API Gateway stage caching on the standings method with a TTL of a few minutes.", correct: true,
          why: "The response changes only every few minutes, so caching it at the stage removes most backend calls while still serving fresh enough data." },
        { text: "An HTTP API with route-level throttling for each partner.", correct: false,
          why: "HTTP APIs support route throttling for the whole API, but they have no usage plans or API keys, so there is no per-partner quota." },
        { text: "A Lambda authorizer that counts each partner's requests in DynamoDB and rejects calls over the quota.", correct: false,
          why: "This rebuilds usage plans in custom code, adding latency and cost to every call." },
        { text: "Reserved concurrency on the backend Lambda function, set per partner.", correct: false,
          why: "Reserved concurrency applies to a function, not to a caller. It protects the backend but cannot tell partners apart." }
      ],
      decider: "<b>Each partner pays for a tier</b> (usage plans and API keys) and <b>changes only every few minutes</b> (caching).",
      takeaway: "Per-customer rate limits and quotas: usage plans with API keys. Repeated identical reads: stage caching. Both are REST API features.",
      refs: [
        { label: "API Gateway Developer Guide: Usage plans", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-api-usage-plans.html" },
        { label: "API Gateway Developer Guide: Caching", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-caching.html" }
      ]
    },

    {
      id: "m05-q17",
      task: "1.2",
      topic: "API Gateway",
      qualifier: "most secure",
      stem: "<p>An internal payroll API for league staff runs behind API Gateway. It must be reachable only from Courtside's VPCs (and from the office through an existing Direct Connect link into one of them). It must never be reachable from the internet, even with valid credentials.</p>" +
        "<p>Which combination of actions meets these requirements MOST securely?</p>",
      select: 2,
      options: [
        { text: "Create the API as a private REST API and create an interface VPC endpoint for <code>execute-api</code> in the VPC.", correct: true,
          why: "A private API has no public endpoint at all; clients reach it only through an interface VPC endpoint. The office reaches that endpoint through the existing Direct Connect connection to the VPC." },
        { text: "Attach a resource policy to the API that allows invocation only through the specific VPC endpoint (<code>aws:SourceVpce</code>).", correct: true,
          why: "Private APIs require a resource policy, and limiting it to the known endpoint (or VPC) means even other VPC endpoints cannot call it." },
        { text: "Create an edge-optimized API and restrict it with an AWS WAF IP set containing the office address range.", correct: false,
          why: "The API would still have a public endpoint; WAF filters requests but the API is reachable from the internet, which the requirement forbids." },
        { text: "Create a regional API and require IAM authorization on every method.", correct: false,
          why: "IAM authorization checks who is calling, not where from. A regional API is still internet-facing, so anyone with valid credentials could call it." },
        { text: "Use an HTTP API with a VPC link to the payroll service.", correct: false,
          why: "A VPC link lets the API reach a <em>private backend</em>. The API endpoint itself stays public." }
      ],
      decider: "<b>Never reachable from the internet, even with valid credentials</b>: only a private API removes the public endpoint.",
      takeaway: "Private API = interface endpoint for clients in. VPC link = API reaching a private backend out. Different directions.",
      refs: [{ label: "API Gateway Developer Guide: Private REST APIs", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-private-apis.html" }]
    },

    {
      id: "m05-q18",
      task: "3.2",
      topic: "API Gateway",
      qualifier: "",
      stem: "<p>Courtside wants fans' browsers to show live scores the instant they change. Today the browser polls a REST endpoint every two seconds, which creates heavy load and still feels slow. The backend already publishes each score change to an SNS topic, and a Lambda function can be subscribed to it.</p>" +
        "<p>Which solution meets this requirement?</p>",
      select: 1,
      options: [
        { text: "An API Gateway WebSocket API; store connection IDs on <code>$connect</code> and have the Lambda subscriber push each change to connected clients.", correct: true,
          why: "WebSocket APIs keep a two-way connection open, so the server can push updates instead of waiting to be asked. The subscriber posts to each stored connection through the API's connection management endpoint." },
        { text: "Enable caching on the REST endpoint so that each poll returns faster.", correct: false,
          why: "Caching lowers backend load but makes scores staler and keeps the polling traffic. It does not give instant updates." },
        { text: "Subscribe each fan's browser directly to the SNS topic over HTTPS.", correct: false,
          why: "Browsers cannot receive inbound HTTPS requests, and SNS subscriptions are not meant for millions of anonymous end users." },
        { text: "Replace the REST API with an HTTP API to lower polling latency.", correct: false,
          why: "HTTP APIs are cheaper and a bit faster, but polling is still polling; there is no server push." }
      ],
      decider: "<b>The instant they change</b> to <b>browsers</b>: server push over a persistent connection, which is a WebSocket API.",
      takeaway: "Real-time server-to-client push through API Gateway: WebSocket API.",
      refs: [{ label: "API Gateway Developer Guide: WebSocket APIs", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-websocket-api.html" }]
    },

    /* ---------- Cognito ---------- */

    {
      id: "m05-q19",
      task: "1.2",
      topic: "Cognito",
      qualifier: "least operational overhead",
      stem: "<p>Courtside's mobile app lets fans sign up with an email address or sign in with Google. After sign-in, the app must upload each fan's profile photo directly to an S3 bucket, and each fan may write only under a prefix named after their own identity. No backend server should handle the upload.</p>" +
        "<p>Which combination of components is needed?</p>",
      select: 2,
      options: [
        { text: "A Cognito user pool for sign-up and sign-in, with Google configured as a social identity provider.", correct: true,
          why: "User pools are the user directory: sign-up, sign-in, email verification and social federation. They issue JWTs that prove who the user is." },
        { text: "A Cognito identity pool that exchanges the user pool token for temporary AWS credentials, with an IAM role whose policy uses the identity ID variable in the S3 resource path.", correct: true,
          why: "Identity pools turn a sign-in token into temporary AWS credentials, so the app can call S3 directly. A policy variable for the Cognito identity ID limits each fan to their own prefix." },
        { text: "IAM users created for each fan, with access keys stored in the app.", correct: false,
          why: "Long-lived keys in a mobile app are a security risk, and IAM users are not designed for millions of end users." },
        { text: "An API Gateway REST API with a Cognito user pool authorizer that receives the photo and writes it to S3.", correct: false,
          why: "It authenticates users, but the photo then passes through a backend, which the scenario rules out. A user pool token alone cannot sign S3 requests." },
        { text: "IAM Identity Center with Google as the external identity provider.", correct: false,
          why: "Identity Center is for workforce access to AWS accounts and business applications, not customer sign-up in a consumer app." }
      ],
      decider: "<b>Sign up / sign in</b> (user pool) plus <b>upload directly to S3</b> with per-user scope (identity pool for AWS credentials).",
      takeaway: "User pool = who you are (JWTs). Identity pool = what AWS resources you may call (temporary credentials).",
      refs: [{ label: "Cognito Developer Guide: What is Amazon Cognito?", url: "https://docs.aws.amazon.com/cognito/latest/developerguide/what-is-amazon-cognito.html" }]
    },

    {
      id: "m05-q20",
      task: "1.2",
      topic: "Cognito",
      qualifier: "",
      stem: "<p>Courtside's REST API authenticates fans with a Cognito user pool authorizer. A new requirement says a request to <code>/tickets/{id}</code> may succeed only if the ticket belongs to the caller, and ownership is stored in a DynamoDB table. Coaches who call the same API sign in through the league's SAML identity provider, which is not federated with the user pool.</p>" +
        "<p>Which combination of approaches meets these requirements? (Each correct option is a complete approach.)</p>",
      select: 2,
      options: [
        { text: "Use a Lambda authorizer that validates the caller's token from either issuer, looks up ownership in DynamoDB, and returns an IAM policy for the request.", correct: true,
          why: "A Lambda authorizer can run any logic, including a data lookup and validation of tokens from more than one issuer, Use a request-type authorizer with the ticket path in its identity sources (or disable authorizer caching), so a cached decision for one ticket is not reused for another." },
        { text: "Federate the league's SAML provider into the user pool, keep the Cognito authorizer for authentication, and check ownership in the backend before returning the ticket.", correct: true,
          why: "With SAML federated into the user pool, every caller has a user pool token, so the Cognito authorizer covers both groups. Object-level checks like ticket ownership then belong in the backend, which already has the data." },
        { text: "Add an OAuth scope named <code>tickets.own</code> to the user pool app client and require it on the method.", correct: false,
          why: "Scopes say what kind of action a client may take, not which specific ticket belongs to which user. They cannot express ownership." },
        { text: "Switch the method to IAM authorization and give every fan an IAM role per ticket.", correct: false,
          why: "Per-ticket roles do not scale, and the coaches' SAML login still has no path to them." },
        { text: "Enable API caching keyed on the ticket ID so that only the owner's response is cached.", correct: false,
          why: "Caching speeds responses; it performs no authorization and could even serve one user's ticket to another." }
      ],
      decider: "<b>Ownership is stored in a DynamoDB table</b> and <b>the league's SAML identity provider, which is not federated with the user pool</b>: custom logic (a Lambda authorizer) or federate first and check ownership in code.",
      takeaway: "Cognito authorizer = token from one user pool. Lambda authorizer = any custom check. IAM auth = AWS principals.",
      refs: [{ label: "API Gateway Developer Guide: Lambda authorizers", url: "https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-use-lambda-authorizer.html" }]
    }
  ]
};
