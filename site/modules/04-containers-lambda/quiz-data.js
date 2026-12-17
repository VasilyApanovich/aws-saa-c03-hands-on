/* Module 4 question bank: Containers and Lambda in depth.
   Schema: see the header comment of site/assets/quiz.js.
   20 original scenario questions (14 single-answer, 6 select-TWO).
   Options are shuffled at run time, so no text here refers to an option by letter or position. */
window.SAA_QUIZ = window.SAA_QUIZ || {};
window.SAA_QUIZ["m04"] = {
  title: "Containers and Lambda in depth",
  questions: [

    /* ---------- ECS and Fargate ---------- */

    {
      id: "m04-q01",
      task: "1.2",
      topic: "ECS and Fargate",
      qualifier: "most secure",
      stem: "<p>Courtside runs its scoreboard API as an Amazon ECS service on AWS Fargate. The image lives in a private Amazon ECR repository, and the container writes logs to Amazon CloudWatch Logs with the <code>awslogs</code> driver. The application code itself must read items from the DynamoDB table <code>game-scores</code>.</p>" +
        "<p>A new task fails to start with an error that the image cannot be pulled. The security team wants each permission held by the narrowest principal possible.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Grant ECR pull and CloudWatch Logs permissions to the task execution role, and grant DynamoDB read on <code>game-scores</code> to the task role.",
          correct: true,
          why: "Two different parties act here. The ECS agent (on Fargate, the platform) pulls the image and ships logs before and around your code, and it uses the <b>task execution role</b>. Your application's SDK calls use the <b>task role</b>. Splitting them means the app cannot pull arbitrary images and the agent cannot read game data."
        },
        {
          text: "Grant ECR pull, CloudWatch Logs and DynamoDB read permissions to the task role, and leave the task execution role unset.",
          correct: false,
          why: "The image pull happens before any container runs, so it cannot use the task role, which is handed to the running containers. Without an execution role the pull keeps failing, and the app role ends up holding permissions it never uses."
        },
        {
          text: "Grant all three sets of permissions to the task execution role so that one role covers both the platform and the application.",
          correct: false,
          why: "The containers do not receive the execution role's credentials, so the DynamoDB call would fail. Even if it worked, merging the two roles is the opposite of least privilege."
        },
        {
          text: "Add an ECR repository policy that allows the Fargate service principal to pull, and grant DynamoDB read to the task role.",
          correct: false,
          why: "Image pulls for a task are made with the task execution role's credentials, not as a bare service principal, so the repository policy alone does not fix the start failure, and log delivery is still unauthorised."
        }
      ],
      decider: "<b>The image cannot be pulled</b> while the app also needs DynamoDB. Pulling and logging are done by the platform with the execution role; application calls use the task role.",
      takeaway: "Task execution role = what ECS needs to start and run the task (pull image, write logs, fetch secrets). Task role = what your code needs to call AWS.",
      refs: [
        { label: "Amazon ECS: Task execution IAM role", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task_execution_IAM_role.html" },
        { label: "Amazon ECS: Task IAM role", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-iam-roles.html" }
      ]
    },

    {
      id: "m04-q02",
      task: "1.2",
      topic: "ECS and Fargate",
      qualifier: "",
      stem: "<p>Courtside runs two ECS services on the same Fargate cluster: <code>tickets</code>, which must reach an Amazon RDS database, and <code>highlights</code>, which must not. Both services sit in the same private subnets. The database team wants the RDS security group to admit only <code>tickets</code> traffic.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Give each service its own security group in its <code>awsvpc</code> network configuration, and allow the <code>tickets</code> security group as the source in the RDS security group.",
          correct: true,
          why: "Fargate tasks use <code>awsvpc</code> mode: each task gets its own elastic network interface, and security groups attach to that ENI. That makes the security group a per-service identity, so the database can reference it directly."
        },
        {
          text: "Move <code>highlights</code> to its own private subnet and add a network ACL rule that denies that subnet's CIDR range on the database port.",
          correct: false,
          why: "This would work but it is the heavier tool: it forces a subnet split and stateless rules in both directions. With awsvpc, security groups already separate the services inside the same subnets."
        },
        {
          text: "Allow the CIDR ranges of the private subnets in the RDS security group, and rely on the task role of <code>highlights</code> to deny database access.",
          correct: false,
          why: "IAM roles do not govern network connections to a database port. Allowing the subnet CIDRs lets both services connect."
        },
        {
          text: "Switch both services to <code>bridge</code> network mode on Fargate so that the containers share the host's security group and port mappings.",
          correct: false,
          why: "Fargate supports only <code>awsvpc</code>. Bridge mode exists on the EC2 launch type, and there it makes things worse: all tasks on an instance share the instance's security group."
        }
      ],
      decider: "<b>Same subnets, different access</b>. With awsvpc each task has its own ENI and security group, so security-group referencing separates services without touching subnets.",
      takeaway: "awsvpc gives each task its own ENI and security groups; Fargate always uses it. Reference task security groups, not subnet CIDRs.",
      refs: [
        { label: "Amazon ECS: Task networking for Fargate", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-task-networking.html" }
      ]
    },

    {
      id: "m04-q03",
      task: "3.2",
      topic: "ECS and Fargate",
      qualifier: "",
      stem: "<p>Courtside wants to add a player-tracking model to its ECS workload. The model needs NVIDIA GPUs for inference and must run as a long-lived ECS service behind an Application Load Balancer. The rest of the platform already runs on Fargate.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Run the inference service on the EC2 launch type, using a capacity provider backed by an Auto Scaling group of GPU instances.",
          correct: true,
          why: "Fargate does not offer GPUs, so any GPU requirement pushes the task onto EC2 capacity that you choose. A capacity provider tied to an Auto Scaling group of GPU instance types lets ECS place the tasks and scale the instances with them."
        },
        {
          text: "Keep the service on Fargate and raise the task size to the largest vCPU and memory combination Fargate supports.",
          correct: false,
          why: "Fargate sizes buy CPU and memory, not accelerators. A larger task is still a CPU-only task."
        },
        {
          text: "Run the model as an AWS Lambda function with the maximum memory setting, invoked by the load balancer.",
          correct: false,
          why: "Lambda offers no GPUs either, and the requirement is a long-lived service. Lambda fits short, event-driven work."
        },
        {
          text: "Run the service on Fargate Spot so that ECS can place the tasks on spare GPU capacity at a discount.",
          correct: false,
          why: "Fargate Spot is the same Fargate capacity at a discount with the risk of interruption. It adds no hardware options."
        }
      ],
      decider: "<b>NVIDIA GPUs</b>. Fargate gives no choice of hardware beyond vCPU and memory, so among these options the EC2 launch type is the only ECS answer. (Since 2025, Amazon ECS Managed Instances can also run GPU tasks on AWS-managed EC2 instances; the 2022 exam predates it.)",
      takeaway: "Choose Fargate by default; choose the EC2 launch type when you need specific hardware (GPUs), host-level control, or the price of instances you manage.",
      refs: [
        { label: "Amazon ECS: Task definitions for GPU workloads", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-gpu.html" },
        { label: "Amazon ECS: Use GPUs with ECS Managed Instances", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/managed-instances-gpu.html" }
      ]
    },

    {
      id: "m04-q04",
      task: "4.2",
      topic: "ECS and Fargate",
      qualifier: "most cost-effective",
      stem: "<p>Every night Courtside re-renders thousands of highlight clips. The renderer is a container that processes one clip per task, and a task that is stopped half-way can simply be started again. The team runs everything on Fargate and does not want to manage instances.</p>" +
        "<p>Which solution meets these requirements MOST cost-effectively?</p>",
      select: 1,
      options: [
        {
          text: "Run the rendering tasks with the <code>FARGATE_SPOT</code> capacity provider.",
          correct: true,
          why: "Fargate Spot runs tasks on spare capacity at a large discount, and AWS can stop them with a two-minute warning. The work is restartable and there are no instances to manage, so the interruption risk costs almost nothing."
        },
        {
          text: "Buy a Compute Savings Plan sized to the nightly peak and run the tasks on the <code>FARGATE</code> capacity provider.",
          correct: false,
          why: "Savings Plans reward steady usage around the clock. A commitment sized to a nightly burst is paid for all day, and Spot is cheaper for interruptible work."
        },
        {
          text: "Move the renderer to the EC2 launch type with On-Demand instances in an Auto Scaling group.",
          correct: false,
          why: "This adds the instance management the team wants to avoid and pays On-Demand rates for work that tolerates interruption."
        },
        {
          text: "Run each clip as an AWS Lambda function with the maximum memory setting.",
          correct: false,
          why: "Rendering a clip may exceed 15 minutes, and the work is already packaged as a container on Fargate. Lambda is not the cheap path for heavy, steady CPU work."
        }
      ],
      decider: "<b>Can simply be started again</b> plus <b>does not want to manage instances</b>. Interruptible work without servers points to Fargate Spot.",
      takeaway: "Interruptible, restartable container work: Fargate Spot (or Spot instances behind a capacity provider). Steady 24x7 work: Savings Plans.",
      refs: [
        { label: "Amazon ECS: Fargate capacity providers", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/fargate-capacity-providers.html" }
      ]
    },

    {
      id: "m04-q05",
      task: "2.1",
      topic: "ECS and Fargate",
      qualifier: "least operational overhead",
      stem: "<p>The Courtside ticketing service runs as an ECS service on Fargate behind an Application Load Balancer. Traffic jumps sharply for about an hour after tickets for a big game go on sale, and CPU on the tasks reaches 95%.</p>" +
        "<p>The team wants the number of tasks to follow demand with the least operational overhead.</p>" +
        "<p>Which combination of actions should the team take?</p>",
      select: 2,
      options: [
        {
          text: "Configure ECS Service Auto Scaling with a target tracking policy on average CPU utilisation of the service.",
          correct: true,
          why: "Target tracking adds and removes tasks to hold a metric near a target value, like a thermostat. It is the simplest policy to run because you choose one number, not step thresholds."
        },
        {
          text: "Set a minimum and maximum task count on the service's scalable target so that scaling has a floor for availability and a ceiling for cost.",
          correct: true,
          why: "Service Auto Scaling acts within the minimum and maximum of the scalable target. The minimum keeps enough tasks across Availability Zones; the maximum caps spend."
        },
        {
          text: "Create an Auto Scaling group for the cluster with a CPU-based scaling policy.",
          correct: false,
          why: "On Fargate there are no cluster instances. Scaling an instance group is the EC2 launch type's second layer, and even there it is better handled by a capacity provider with managed scaling."
        },
        {
          text: "Write a Lambda function, triggered every minute by EventBridge, that reads CPU and calls <code>UpdateService</code> with a new desired count.",
          correct: false,
          why: "It would work, but it rebuilds what Service Auto Scaling already does, and someone has to maintain it."
        },
        {
          text: "Raise the task definition's CPU and memory so that a fixed number of tasks can absorb the peak.",
          correct: false,
          why: "Bigger tasks are paid for all day for an hour of peak, and a fixed count does not follow demand at all."
        }
      ],
      decider: "<b>Follow demand</b> on <b>Fargate</b>. The only layer to scale is the task count, and Service Auto Scaling with target tracking does it with no code.",
      takeaway: "ECS on Fargate scales one layer, tasks, with Service Auto Scaling. On EC2 a second layer, instances, scales through a capacity provider.",
      refs: [
        { label: "Amazon ECS: Service auto scaling", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/service-auto-scaling.html" }
      ]
    },

    /* ---------- EKS and other container options ---------- */

    {
      id: "m04-q06",
      task: "3.2",
      topic: "Choosing a container platform",
      qualifier: "least operational overhead",
      stem: "<p>A partner league is moving to AWS. Its platform team already runs dozens of services on self-managed Kubernetes in its own data centre, with Helm charts, Kubernetes operators and <code>kubectl</code>-based runbooks. It wants to stop running the control plane itself and keep its existing tooling.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Run the services on Amazon EKS with managed node groups.",
          correct: true,
          why: "EKS runs a managed, conformant Kubernetes control plane across Availability Zones, so Helm, operators and kubectl keep working. Managed node groups take care of provisioning and updating the worker instances."
        },
        {
          text: "Rewrite the deployments as Amazon ECS task definitions and run them on Fargate.",
          correct: false,
          why: "ECS is simpler to operate when you start fresh, but its API is not Kubernetes. Rewriting charts, operators and runbooks is a large migration, not low overhead."
        },
        {
          text: "Install Kubernetes on EC2 instances in an Auto Scaling group across three Availability Zones.",
          correct: false,
          why: "This keeps the tooling but also keeps the control plane the team wants to stop running."
        },
        {
          text: "Deploy each service to AWS App Runner from its container image.",
          correct: false,
          why: "App Runner suits simple web services with no cluster to think about. It does not run Kubernetes objects, operators or Helm charts."
        }
      ],
      decider: "<b>Keep its existing tooling</b> on <b>Kubernetes</b>. When the question says Kubernetes, the managed answer is EKS.",
      takeaway: "Kubernetes in the question (Helm, kubectl, operators, portability) points to EKS. AWS-native with the least to learn points to ECS.",
      refs: [
        { label: "Amazon EKS User Guide: What is Amazon EKS", url: "https://docs.aws.amazon.com/eks/latest/userguide/what-is-eks.html" }
      ]
    },

    {
      id: "m04-q07",
      task: "3.2",
      topic: "Choosing a container platform",
      qualifier: "",
      stem: "<p>Courtside runs containerised services on Amazon ECS in AWS. Several arenas must keep a stats service running on servers inside the building so that it keeps low latency to local scoreboards, and the operations team wants to manage those containers with the same ECS console, APIs and task definitions it uses in the cloud.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Register the arena servers with an ECS cluster by using Amazon ECS Anywhere.",
          correct: true,
          why: "ECS Anywhere installs the ECS and Systems Manager agents on your own servers and registers them as external instances. The control plane stays in the Region, so the same task definitions and APIs apply; the servers still need a network connection to the Region (a site that must run fully disconnected needs something else, such as EKS Anywhere)."
        },
        {
          text: "Install Amazon EKS Distro on the arena servers and deploy the services as Kubernetes pods.",
          correct: false,
          why: "EKS Distro is the Kubernetes distribution behind EKS that you run and manage yourself. It is not ECS, so the team would have new tooling to learn."
        },
        {
          text: "Run the services on AWS Fargate in a Local Zone close to each arena.",
          correct: false,
          why: "A Local Zone is still AWS infrastructure reached over the network; it does not put compute inside the arena."
        },
        {
          text: "Deploy the services with AWS Elastic Beanstalk, using a Docker platform environment on each arena server.",
          correct: false,
          why: "Elastic Beanstalk provisions EC2 instances in AWS. It does not manage servers you own."
        }
      ],
      decider: "<b>Servers inside the building</b> with <b>the same ECS console, APIs and task definitions</b>. That is exactly ECS Anywhere.",
      takeaway: "Your own hardware, ECS control plane: ECS Anywhere. Your own hardware, Kubernetes: EKS Anywhere (or EKS Distro if you want only the bits).",
      refs: [
        { label: "Amazon ECS: External instances (ECS Anywhere)", url: "https://docs.aws.amazon.com/AmazonECS/latest/developerguide/ecs-anywhere.html" }
      ]
    },

    {
      id: "m04-q08",
      task: "3.2",
      topic: "Choosing a container platform",
      qualifier: "least operational overhead",
      stem: "<p>Each night Courtside must recompute advanced player metrics. The work is split into about 5,000 independent jobs, and each job runs a container for between 20 and 90 minutes. Jobs should wait in a queue until capacity is free, and the team wants to use Spot capacity where it can.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Submit the jobs to an AWS Batch job queue backed by a managed compute environment that uses Spot capacity.",
          correct: true,
          why: "Batch is built for this: it holds jobs in queues, provisions and scales the compute environment (EC2, Spot or Fargate) to fit the queue, retries failed jobs, and scales back to zero when the queue is empty."
        },
        {
          text: "Send one message per job to an Amazon SQS queue and process each message with an AWS Lambda function.",
          correct: false,
          why: "Lambda stops every invocation at 15 minutes, and these jobs run up to 90."
        },
        {
          text: "Run an ECS service on Fargate whose tasks poll an SQS queue, and scale the service on queue depth.",
          correct: false,
          why: "It can be made to work, but the team builds the queue worker, scaling and retry logic that Batch provides as a feature."
        },
        {
          text: "Launch a fleet of Spot Instances with a cron script on each instance that picks jobs from a shared file on Amazon EFS.",
          correct: false,
          why: "The team would own the scheduling, the locking on the shared file, interruptions and the instance lifecycle. That is the most overhead, not the least."
        }
      ],
      decider: "<b>Jobs wait in a queue</b> and <b>20 to 90 minutes</b>. The duration rules out Lambda; the job-queue wording points to Batch.",
      takeaway: "Many independent jobs, minutes to hours each, queued: AWS Batch. Short event-driven work under 15 minutes: Lambda.",
      refs: [
        { label: "AWS Batch User Guide: What is AWS Batch", url: "https://docs.aws.amazon.com/batch/latest/userguide/what-is-batch.html" }
      ]
    },

    {
      id: "m04-q09",
      task: "3.2",
      topic: "Choosing a container platform",
      qualifier: "least operational overhead",
      stem: "<p>A two-person team at Courtside has a small Python web application for fan polls. It is packaged as a container image in Amazon ECR, serves HTTPS requests, and traffic is light but steady. The team does not want to configure clusters, load balancers or scaling policies.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Deploy the image to AWS App Runner.",
          correct: true,
          why: "App Runner takes a container image or source repository and gives you an HTTPS endpoint with load balancing, TLS and scaling already set up. There is no cluster, load balancer or scaling policy to configure. Current reality: App Runner closed to new customers on 30 April 2026 (existing customers keep it), so a new account cannot use it today, but the 2022 exam still treats it as the answer for this shape."
        },
        {
          text: "Create an ECS service on Fargate behind an Application Load Balancer, with Service Auto Scaling.",
          correct: false,
          why: "A good design for more control, but the team would configure the cluster, the service, the load balancer and the scaling policy, which is exactly what they want to avoid."
        },
        {
          text: "Create an Amazon EKS cluster with a Fargate profile and expose the app with a Kubernetes Ingress.",
          correct: false,
          why: "EKS adds a Kubernetes control plane and its tooling to look after. It is the most overhead of the options for one small app."
        },
        {
          text: "Run the container on a single EC2 instance with Docker installed and an Elastic IP address.",
          correct: false,
          why: "The team would patch the instance and handle failures and TLS. One instance is also a single point of failure."
        }
      ],
      decider: "<b>Does not want to configure clusters, load balancers or scaling policies</b> for one container web app. App Runner hides all three.",
      takeaway: "Simple container web app, least effort: App Runner on the exam (closed to new customers since 30 April 2026). Code on a managed platform with environment knobs: Elastic Beanstalk. Full control of containers: ECS or EKS.",
      refs: [
        { label: "AWS App Runner Developer Guide: What is App Runner", url: "https://docs.aws.amazon.com/apprunner/latest/dg/what-is-apprunner.html" }
      ]
    },

    /* ---------- Lambda invocation ---------- */

    {
      id: "m04-q10",
      task: "2.1",
      topic: "Lambda invocation",
      qualifier: "",
      stem: "<p>When a game ends, Amazon S3 receives a box-score file, and an S3 event notification invokes a Lambda function that parses it. Occasionally the parser fails because a file is malformed. The data team wants every event that still fails after Lambda's retries to be kept, together with the error details, so it can inspect and replay them later.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Configure an on-failure destination on the function's asynchronous invocation settings that points to an Amazon SQS queue.",
          correct: true,
          why: "S3 invokes Lambda asynchronously: Lambda queues the event, retries on error, then gives up. An on-failure destination receives the original event plus a record of the error and the invocation, which is what the data team wants to inspect."
        },
        {
          text: "Configure a dead-letter queue on the S3 bucket's event notification.",
          correct: false,
          why: "S3 event notifications have no dead-letter queue setting. Once S3 hands the event to Lambda, retries and failure handling belong to Lambda."
        },
        {
          text: "Wrap the parser in a <code>try</code> block that writes the file key to CloudWatch Logs whenever an exception is raised.",
          correct: false,
          why: "Logs record the failure but do not keep a replayable event, and a timeout or out-of-memory crash would skip the handler's own logging."
        },
        {
          text: "Configure an event source mapping between the bucket and the function with an on-failure destination.",
          correct: false,
          why: "Event source mappings are for sources Lambda polls, such as SQS, Kinesis and DynamoDB Streams. S3 pushes events, so there is no mapping to configure."
        }
      ],
      decider: "<b>S3 event notification</b> means asynchronous invocation, and <b>error details</b> tips the choice to a destination rather than a plain DLQ.",
      takeaway: "Asynchronous invocation: Lambda retries, then sends failures to an on-failure destination (event plus context) or a DLQ (event only). Prefer destinations.",
      refs: [
        { label: "AWS Lambda: Asynchronous invocation", url: "https://docs.aws.amazon.com/lambda/latest/dg/invocation-async.html" }
      ]
    },

    {
      id: "m04-q11",
      task: "2.1",
      topic: "Lambda invocation",
      qualifier: "",
      stem: "<p>Courtside puts ticket orders on an Amazon SQS standard queue, and a Lambda function consumes them through an event source mapping. Some orders contain bad data and fail every time. Those messages keep returning to the queue and are processed again and again, delaying good orders.</p>" +
        "<p>Which solution meets these requirements to set failing messages aside after a few attempts?</p>",
      select: 1,
      options: [
        {
          text: "Configure a redrive policy on the source SQS queue with a dead-letter queue and a <code>maxReceiveCount</code> of a few receives.",
          correct: true,
          why: "With an SQS event source mapping, Lambda polls the queue and a failed batch simply becomes visible again. The queue counts receives, so the queue's own redrive policy is what moves a message aside after <code>maxReceiveCount</code> attempts."
        },
        {
          text: "Configure a dead-letter queue in the function's asynchronous invocation settings.",
          correct: false,
          why: "Those settings apply only to asynchronous invocations. Messages read through an event source mapping never pass through them."
        },
        {
          text: "Set the function's reserved concurrency to zero until the bad messages expire.",
          correct: false,
          why: "Zero reserved concurrency stops all processing, good orders included. It is a kill switch, not error handling."
        },
        {
          text: "Shorten the queue's message retention period to one minute so that failing messages are deleted quickly.",
          correct: false,
          why: "Retention applies to every message. Good orders waiting behind a burst would be deleted too, and bad ones are lost instead of kept for inspection."
        }
      ],
      decider: "<b>SQS</b> through an <b>event source mapping</b>. The queue owns retries, so the queue's redrive policy is the place for the DLQ.",
      takeaway: "Who owns the retry owns the failure path: async invocations use Lambda destinations or DLQ; SQS sources use the queue's redrive policy.",
      refs: [
        { label: "AWS Lambda: Using Lambda with Amazon SQS", url: "https://docs.aws.amazon.com/lambda/latest/dg/with-sqs.html" }
      ]
    },

    {
      id: "m04-q12",
      task: "2.1",
      topic: "Lambda invocation",
      qualifier: "",
      stem: "<p>A Lambda function behind Amazon API Gateway records fan votes. The architect is reviewing what happens when the function throws an error, and wants to know which component is responsible for retrying.</p>" +
        "<p>Which combination of statements is correct?</p>",
      select: 2,
      options: [
        {
          text: "API Gateway invokes the function synchronously, so the error goes back to API Gateway and Lambda does not retry it.",
          correct: true,
          why: "In a synchronous invocation the caller waits for the result and receives the error. Retrying is the caller's choice; Lambda's built-in retries apply to asynchronous invocations."
        },
        {
          text: "If the same function were invoked by an Amazon SNS topic, Lambda would retry a failed invocation on its own before giving up.",
          correct: true,
          why: "SNS invokes Lambda asynchronously. Lambda holds the event in its internal queue and retries failed attempts (twice by default) before sending it to a destination or DLQ, if configured."
        },
        {
          text: "An on-failure destination on the function will capture the failed API Gateway requests.",
          correct: false,
          why: "Destinations for invocation records apply to asynchronous invocations (and to some stream event source mappings), not to synchronous calls from API Gateway."
        },
        {
          text: "Lambda retries synchronous invocations three times, then returns the last error to API Gateway.",
          correct: false,
          why: "Lambda does not retry synchronous invocations. A client SDK might retry throttles, but that is the caller's behaviour."
        },
        {
          text: "Because API Gateway waits for the response, the function can run for up to 15 minutes for each vote.",
          correct: false,
          why: "The function can run up to 15 minutes, but API Gateway's integration timeout is far shorter (29 seconds by default; Regional and private REST APIs can now request more, but still nowhere near 15 minutes), so the client would get a timeout long before that."
        }
      ],
      decider: "<b>Behind API Gateway</b> means a synchronous call. The caller receives the error and owns any retry.",
      takeaway: "Synchronous: caller waits and retries. Asynchronous: Lambda queues and retries. Event source mapping: the source's semantics decide.",
      refs: [
        { label: "AWS Lambda: Invoking Lambda functions", url: "https://docs.aws.amazon.com/lambda/latest/dg/lambda-invocation.html" }
      ]
    },

    /* ---------- Lambda concurrency and limits ---------- */

    {
      id: "m04-q13",
      task: "3.2",
      topic: "Lambda concurrency and limits",
      qualifier: "",
      stem: "<p>The Courtside check-in API runs on Lambda behind API Gateway. At gate opening, thousands of fans scan tickets within seconds, and the first requests show latency of over a second because new execution environments are being initialised. The rest of the day the API is quiet.</p>" +
        "<p>The team needs consistently low latency at gate opening.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Configure provisioned concurrency on an alias of the function, and schedule it with Application Auto Scaling to rise before gates open.",
          correct: true,
          why: "Provisioned concurrency keeps a set number of environments initialised and ready, so requests do not pay the cold-start cost. Scheduling it around the known peak keeps the bill to the hours that matter."
        },
        {
          text: "Configure reserved concurrency on the function equal to the expected peak number of concurrent requests.",
          correct: false,
          why: "Reserved concurrency guarantees and caps how many environments the function may use. It does not pre-initialise any of them, so cold starts remain."
        },
        {
          text: "Increase the function's memory to the maximum so that each environment initialises faster.",
          correct: false,
          why: "More memory also brings more CPU and can shorten initialisation a little, but every new environment still starts cold. It does not give consistent latency at a burst."
        },
        {
          text: "Move the check-in logic to CloudFront Functions so that it runs at edge locations closer to the fans.",
          correct: false,
          why: "CloudFront Functions handle lightweight header and URL logic in viewer events; they cannot call the ticket database or run the check-in business logic."
        }
      ],
      decider: "<b>New execution environments are being initialised</b> at a <b>known peak</b>. Only provisioned concurrency removes the initialisation from the request path.",
      takeaway: "Reserved concurrency = a guaranteed slice and a ceiling, no extra cost. Provisioned concurrency = pre-warmed environments, paid for, to kill cold starts.",
      refs: [
        { label: "AWS Lambda: Configuring provisioned concurrency", url: "https://docs.aws.amazon.com/lambda/latest/dg/provisioned-concurrency.html" }
      ]
    },

    {
      id: "m04-q14",
      task: "2.1",
      topic: "Lambda concurrency and limits",
      qualifier: "",
      stem: "<p>Courtside has many Lambda functions in one account. A nightly import function occasionally fans out to thousands of concurrent invocations, and during those runs the customer-facing payment function is throttled. The import also overloads the downstream database, which can take at most 50 connections.</p>" +
        "<p>Which combination of actions should the architect take?</p>",
      select: 2,
      options: [
        {
          text: "Set reserved concurrency of 50 on the import function.",
          correct: true,
          why: "Reserved concurrency is also a maximum. Capping the import at 50 protects the database and leaves the rest of the account's pool for other functions."
        },
        {
          text: "Set reserved concurrency on the payment function sized to its peak.",
          correct: true,
          why: "Reserving concurrency for the payment function sets that slice aside so no other function can consume it. Payments are no longer throttled by the import."
        },
        {
          text: "Set provisioned concurrency of 50 on the import function.",
          correct: false,
          why: "Provisioned concurrency pre-warms environments; it does not cap the function. The import could still scale far past 50 on demand."
        },
        {
          text: "Increase the timeout of the payment function to 15 minutes so that throttled requests can wait.",
          correct: false,
          why: "Throttling happens before the function runs. The timeout has no effect on whether an invocation gets an environment."
        },
        {
          text: "Move the import function to a separate VPC subnet so that it uses a separate concurrency pool.",
          correct: false,
          why: "Concurrency is pooled per account per Region, not per subnet or VPC."
        }
      ],
      decider: "<b>Throttled</b> by a noisy neighbour and a database that takes <b>at most 50 connections</b>. Reserved concurrency both guarantees a slice and caps a function.",
      takeaway: "Reserved concurrency works in both directions: it protects a critical function's share and limits a noisy function so it cannot overwhelm what it calls.",
      refs: [
        { label: "AWS Lambda: Configuring reserved concurrency", url: "https://docs.aws.amazon.com/lambda/latest/dg/configuration-concurrency.html" }
      ]
    },

    {
      id: "m04-q15",
      task: "3.2",
      topic: "Lambda concurrency and limits",
      qualifier: "least operational overhead",
      stem: "<p>Courtside wants to move a video transcoding step from an EC2 instance into a serverless design. Each transcode takes between 25 and 40 minutes and needs 16 GB of memory. Requests arrive a few times an hour.</p>" +
        "<p>Which solution meets these requirements with the LEAST operational overhead?</p>",
      select: 1,
      options: [
        {
          text: "Package the transcoder as a container and run each request as an Amazon ECS task on AWS Fargate.",
          correct: true,
          why: "Fargate tasks have no time limit and can be sized well beyond 16 GB, and there are still no servers to manage. A task per request suits a few runs an hour."
        },
        {
          text: "Run the transcoder as a Lambda function with 10,240 MB of memory and a 15-minute timeout.",
          correct: false,
          why: "Lambda stops at 15 minutes and tops out at about 10 GB of memory. The job breaks both limits."
        },
        {
          text: "Split each transcode into Lambda invocations chained by an AWS Step Functions state machine.",
          correct: false,
          why: "Possible in principle, but rewriting a transcoder to checkpoint and resume across invocations is a large engineering job, and the 16 GB need still does not fit."
        },
        {
          text: "Keep the EC2 instance and stop it with an EventBridge schedule when no requests are expected.",
          correct: false,
          why: "Requests arrive throughout the day, and the team keeps patching and running an instance. This is not the serverless design it asked for."
        }
      ],
      decider: "<b>25 to 40 minutes</b> and <b>16 GB</b>. Either number alone rules out Lambda; serverless containers are the next step.",
      takeaway: "Lambda limits: 15 minutes and about 10 GB memory. Past either, use Fargate (or Batch for queued jobs).",
      refs: [
        { label: "AWS Lambda: Lambda quotas", url: "https://docs.aws.amazon.com/lambda/latest/dg/gettingstarted-limits.html" }
      ]
    },

    /* ---------- Lambda packaging, versions and networking ---------- */

    {
      id: "m04-q16",
      task: "2.1",
      topic: "Lambda deployment and networking",
      qualifier: "",
      stem: "<p>The Courtside standings function is invoked by API Gateway through an alias named <code>live</code>. The team has published version 7 and wants to send 10% of traffic to it while 90% still goes to version 6, then shift the rest once errors stay low. Clients must not change the ARN they call.</p>" +
        "<p>Which solution meets these requirements?</p>",
      select: 1,
      options: [
        {
          text: "Configure weighted routing on the <code>live</code> alias, with version 6 as the primary and 10% to version 7.",
          correct: true,
          why: "An alias is a stable pointer to a version, and it can split traffic between two versions by weight. Callers keep using the alias ARN while you move the weights."
        },
        {
          text: "Point API Gateway at <code>$LATEST</code> and update the function code once version 7 is approved.",
          correct: false,
          why: "<code>$LATEST</code> is mutable and has no traffic split. Every caller gets the new code at once."
        },
        {
          text: "Create a second function for version 7 and use a Route 53 weighted record to split traffic.",
          correct: false,
          why: "Route 53 weights DNS answers, not Lambda invocations behind API Gateway, and clients would call a different resource."
        },
        {
          text: "Publish version 7 and update the API Gateway integration to invoke version 7 directly.",
          correct: false,
          why: "That moves all traffic at once and changes the ARN API Gateway invokes, which the requirement rules out."
        }
      ],
      decider: "<b>10% to version 7</b> while <b>clients must not change the ARN</b>. A weighted alias is the built-in canary.",
      takeaway: "Versions are immutable snapshots; aliases are movable pointers that can split traffic between two versions.",
      refs: [
        { label: "AWS Lambda: Lambda function aliases", url: "https://docs.aws.amazon.com/lambda/latest/dg/configuration-aliases.html" }
      ]
    },

    {
      id: "m04-q17",
      task: "1.2",
      topic: "Lambda deployment and networking",
      qualifier: "",
      stem: "<p>A Courtside Lambda function was attached to two private subnets so that it can query an Amazon RDS database. Since then, its calls to a public third-party weather API time out. The database queries work.</p>" +
        "<p>Which solution restores access to the weather API while keeping database access?</p>",
      select: 1,
      options: [
        {
          text: "Add a NAT gateway in a public subnet and route the private subnets' internet traffic through it.",
          correct: true,
          why: "A function attached to a VPC sends traffic through ENIs in your subnets, and those ENIs never have public IP addresses. Outbound internet access needs the same path as any private resource: a NAT gateway in a public subnet."
        },
        {
          text: "Move the function into public subnets that have a route to an internet gateway.",
          correct: false,
          why: "The function's ENIs do not get public IP addresses, so even in a public subnet traffic cannot leave through the internet gateway."
        },
        {
          text: "Assign an Elastic IP address to the Lambda function.",
          correct: false,
          why: "You cannot attach an Elastic IP to a Lambda function or its ENIs. A fixed public address for outbound traffic comes from a NAT gateway's Elastic IP."
        },
        {
          text: "Add a gateway VPC endpoint for the weather API.",
          correct: false,
          why: "Gateway endpoints exist only for Amazon S3 and DynamoDB. A third-party public API needs internet egress."
        }
      ],
      decider: "<b>Attached to two private subnets</b> and a <b>public</b> API now times out. A VPC-attached function behaves like any private resource and needs a NAT gateway for internet egress.",
      takeaway: "Lambda in a VPC gets ENIs without public IPs: reach the internet through a NAT gateway, reach AWS services through VPC endpoints.",
      refs: [
        { label: "AWS Lambda: Giving Lambda functions access to resources in a VPC", url: "https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc.html" }
      ]
    },

    {
      id: "m04-q18",
      task: "3.2",
      topic: "Lambda deployment and networking",
      qualifier: "",
      stem: "<p>Courtside's CloudFront distribution serves the league website. Two small changes are needed: add security headers to every response sent to viewers, and, on cache misses, choose an origin by looking up the viewer's subscription tier in DynamoDB. Both should run as close to viewers as possible and at the lowest cost.</p>" +
        "<p>Which combination of choices meets these requirements?</p>",
      select: 2,
      options: [
        {
          text: "Add the security headers with a CloudFront Function on the viewer response event.",
          correct: true,
          why: "CloudFront Functions run in viewer request and viewer response events at every edge location, with very short run times and no network access. Adding headers is the textbook case, and it is the cheapest option."
        },
        {
          text: "Choose the origin with a Lambda@Edge function on the origin request event.",
          correct: true,
          why: "Picking an origin with a database lookup needs network access and longer run time, and it should run only on cache misses. Lambda@Edge supports origin request events and can call DynamoDB; CloudFront Functions cannot."
        },
        {
          text: "Choose the origin with a CloudFront Function on the origin request event.",
          correct: false,
          why: "CloudFront Functions support only viewer request and viewer response, and they cannot make network calls such as a DynamoDB lookup. (Since the 2022 exam they can change the origin from a viewer request function, but still without a database lookup, and that runs on every request rather than only on cache misses.)"
        },
        {
          text: "Add the security headers with a Lambda@Edge function on the viewer response event.",
          correct: false,
          why: "This works, but it costs more and runs slower than a CloudFront Function for a simple header change."
        },
        {
          text: "Run both changes in a regional Lambda function invoked by an Application Load Balancer in front of the origin.",
          correct: false,
          why: "That runs in one Region rather than near viewers, and it sits behind the cache, adding latency on every miss."
        }
      ],
      decider: "<b>Headers on every response</b> is light, viewer-side work; <b>look up DynamoDB on cache misses</b> needs network access and an origin event.",
      takeaway: "CloudFront Functions: viewer events, tiny and cheap, no network. Lambda@Edge: also origin events, network calls, longer run time.",
      refs: [
        { label: "Amazon CloudFront: Choosing between CloudFront Functions and Lambda@Edge", url: "https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/edge-functions-choosing.html" }
      ]
    },

    {
      id: "m04-q19",
      task: "3.2",
      topic: "Lambda deployment and networking",
      qualifier: "least operational overhead",
      stem: "<p>Courtside has twelve Python Lambda functions that all use the same in-house statistics library and the same pinned version of a large numerical package. Today each function bundles its own copy, and updating the library means rebuilding twelve packages.</p>" +
        "<p>Which combination of actions reduces the effort with the LEAST operational overhead?</p>",
      select: 2,
      options: [
        {
          text: "Publish the shared library and the numerical package as a Lambda layer.",
          correct: true,
          why: "A layer is a versioned archive Lambda extracts into each environment alongside the function code. One layer replaces twelve copies, and each function's own package shrinks."
        },
        {
          text: "Reference the layer version from each function's configuration, and move to the new layer version when the library changes.",
          correct: true,
          why: "Functions pin a specific layer version, which keeps updates deliberate: publish a new version, then point functions at it, alias by alias if you want to stage the rollout."
        },
        {
          text: "Store the library on Amazon EFS and mount the file system in all twelve functions.",
          correct: false,
          why: "EFS can share large files, but it requires attaching every function to a VPC and managing the file system and its access points. A layer is simpler for code dependencies."
        },
        {
          text: "Download the library from Amazon S3 into <code>/tmp</code> on every invocation.",
          correct: false,
          why: "This adds latency and S3 requests to every invocation and moves dependency management into application code."
        },
        {
          text: "Merge the twelve functions into a single function that routes on an input field.",
          correct: false,
          why: "It removes the duplication but couples twelve unrelated jobs into one deployment, one set of permissions and one concurrency pool."
        }
      ],
      decider: "<b>The same library in twelve functions</b>. Shared, versioned dependencies are what layers are for.",
      takeaway: "Lambda layers share code and dependencies across functions; functions pin a layer version. Large models or data files may still belong in a container image or EFS.",
      refs: [
        { label: "AWS Lambda: Managing Lambda dependencies with layers", url: "https://docs.aws.amazon.com/lambda/latest/dg/chapter-layers.html" }
      ]
    },

    /* ---------- Choosing compute ---------- */

    {
      id: "m04-q20",
      task: "4.2",
      topic: "Choosing compute",
      qualifier: "most cost-effective",
      stem: "<p>Courtside is choosing compute for two new workloads. The first is a thumbnail generator triggered by uploads; it runs for about 2 seconds per image, and uploads arrive in unpredictable bursts with long idle gaps. The second is a matchmaking service that holds steady load 24 hours a day at high CPU, written as a long-running container process that keeps state in memory between requests.</p>" +
        "<p>Which combination of choices is the MOST cost-effective?</p>",
      select: 2,
      options: [
        {
          text: "Run the thumbnail generator as a Lambda function triggered by S3 event notifications.",
          correct: true,
          why: "Lambda bills per request and per millisecond of run time and costs nothing while idle. Short, bursty, event-driven work with long idle gaps is where it is cheapest."
        },
        {
          text: "Run the matchmaking service as an ECS service on EC2 instances covered by a Savings Plan.",
          correct: true,
          why: "Steady, round-the-clock, CPU-heavy load is where per-request pricing loses. Long-running containers on committed capacity are the cheapest way to keep that busy, and a long-lived process can keep its in-memory state."
        },
        {
          text: "Run the thumbnail generator as an always-on ECS service on Fargate sized for the largest burst.",
          correct: false,
          why: "This pays for peak capacity during the long idle gaps. Event-driven Lambda costs nothing while idle."
        },
        {
          text: "Run the matchmaking service as a Lambda function with provisioned concurrency for the full day.",
          correct: false,
          why: "Lambda's per-millisecond pricing at constant high load costs more than committed compute, and the service needs in-memory state that a long-running process holds better than short invocations."
        },
        {
          text: "Run both workloads on On-Demand EC2 instances in one Auto Scaling group.",
          correct: false,
          why: "The thumbnail work would leave instances idle between bursts, and the steady service would pay On-Demand rates for usage a Savings Plan would discount."
        }
      ],
      decider: "<b>Unpredictable bursts with long idle gaps</b> versus <b>steady load 24 hours a day</b>. Traffic shape decides the pricing model.",
      takeaway: "Spiky, short and idle-heavy: Lambda. Steady and long-running: containers or instances on committed pricing.",
      refs: [
        { label: "AWS Lambda: What is AWS Lambda", url: "https://docs.aws.amazon.com/lambda/latest/dg/welcome.html" }
      ]
    }

  ]
};
