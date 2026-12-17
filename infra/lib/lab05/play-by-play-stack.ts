import * as cdk from 'aws-cdk-lib';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as events from 'aws-cdk-lib/aws-events';
import * as targets from 'aws-cdk-lib/aws-events-targets';
import * as iam from 'aws-cdk-lib/aws-iam';
import { SqsEventSource } from 'aws-cdk-lib/aws-lambda-event-sources';
import * as sns from 'aws-cdk-lib/aws-sns';
import * as sqs from 'aws-cdk-lib/aws-sqs';
import * as sfn from 'aws-cdk-lib/aws-stepfunctions';
import * as tasks from 'aws-cdk-lib/aws-stepfunctions-tasks';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack, labFunction, labLogGroup } from '../shared/lab-stack';
import { PlatformParam, addApiRoute, importPlatformApi, publishParam, readParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { LAB05 } from './names';

export interface PlayByPlayStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-PlayByPlay (platform, stays): the play-by-play pipeline.
 *
 *   tools/lab05.py play ──Publish──▶ SNS courtside-plays ──┬─▶ SQS scoreboard ──▶ λ scoreboard ──▶ scores table (Lab 0)
 *                        (raw delivery, attributes)        │                                     └─▶ EventBridge "Game final"
 *                                                          ├─▶ SQS plays ──────▶ λ plays ──────▶ plays table ◀── GET /api/plays/{game_id}
 *                                                          └─▶ SQS notifications (filter: scoring plays) ──▶ λ notifications
 *   every queue ──after 5 failed receives──▶ SQS courtside-lab05-dlq  (alarm: not empty)
 *   EventBridge rule "Game final" ──▶ Step Functions courtside-final-whistle ──task token──▶ tools/lab05.py approve
 *
 * Queue policies: CDK's SqsSubscription would write the "let the topic send" statement
 * for you. This stack does not use it: the scoreboard and plays queues get the statement
 * below in plain sight, and the notifications queue's policy comes from
 * infra/policies/lab05/notifications-queue.policy.json, which the learner completes (Part 3).
 *
 * Faults: `careless-plays` deploys the plays consumer in a mode that trusts every event
 * (Part 4, the poison play). Everything here bills per request: nothing costs money idle.
 */
export class PlayByPlayStack extends LabStack {
  constructor(scope: Construct, id: string, props: PlayByPlayStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab05',
      kind: 'platform',
      description: 'Courtside lab 05: the play-by-play pipeline (SNS, SQS, Lambda, EventBridge, Step Functions).',
    });
    const account = this.ctx.lab.sandboxAccountId;
    const scoresTableName = readParam(this, PlatformParam.SCORES_TABLE);
    const scoresTableArn = `arn:aws:dynamodb:${this.region}:${account}:table/${scoresTableName}`;

    // ---------- The topic ----------
    const topic = new sns.Topic(this, 'Plays', {
      topicName: LAB05.topic,
      displayName: 'Courtside play-by-play',
    });

    // ---------- Queues: one per consumer, one shared dead-letter queue ----------
    const dlq = new sqs.Queue(this, 'DeadLetters', {
      queueName: LAB05.dlq,
      retentionPeriod: cdk.Duration.days(14),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const queue = (cid: string, name: string) => new sqs.Queue(this, cid, {
      queueName: name,
      visibilityTimeout: cdk.Duration.seconds(LAB05.visibilityTimeoutS),
      retentionPeriod: cdk.Duration.days(1),
      deadLetterQueue: { queue: dlq, maxReceiveCount: LAB05.maxReceiveCount },
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const scoreboardQueue = queue('ScoreboardQueue', LAB05.scoreboardQueue);
    const playsQueue = queue('PlaysQueue', LAB05.playsQueue);
    const notificationsQueue = queue('NotificationsQueue', LAB05.notificationsQueue);

    // Who may send to a queue is the queue's own resource policy. SNS delivers as the
    // service principal sns.amazonaws.com; the SourceArn condition stops any other
    // topic (anyone's) from using that permission (the confused-deputy problem).
    for (const q of [scoreboardQueue, playsQueue]) {
      q.addToResourcePolicy(new iam.PolicyStatement({
        sid: 'AllowPlayByPlayTopic',
        effect: iam.Effect.ALLOW,
        principals: [new iam.ServicePrincipal('sns.amazonaws.com')],
        actions: ['sqs:SendMessage'],
        resources: [q.queueArn],
        conditions: { ArnEquals: { 'aws:SourceArn': topic.topicArn } },
      }));
    }
    const policies = new PolicyFiles('lab05', {
      ACCOUNT: account,
      QUEUE_ARN: notificationsQueue.queueArn,
      TOPIC_ARN: topic.topicArn,
    }, this.ctx.useSolutions);
    for (const statement of policies.statements('notifications-queue.policy.json')) {
      notificationsQueue.addToResourcePolicy(iam.PolicyStatement.fromJson(statement));
    }

    // ---------- Subscriptions: raw delivery, so each queue holds the play's JSON itself ----------
    const subscribe = (cid: string, q: sqs.Queue, filterPolicy?: { [name: string]: sns.SubscriptionFilter }) =>
      new sns.Subscription(this, cid, {
        topic,
        protocol: sns.SubscriptionProtocol.SQS,
        endpoint: q.queueArn,
        rawMessageDelivery: true,
        filterPolicy,
      });
    subscribe('ScoreboardSubscription', scoreboardQueue);
    subscribe('PlaysSubscription', playsQueue);
    // Only scoring plays reach the notifications queue. The filter reads the message
    // attributes the publisher sets (Play event format, docs/review/lab05-build.md).
    subscribe('NotificationsSubscription', notificationsQueue, {
      type: sns.SubscriptionFilter.stringFilter({ allowlist: ['shot'] }),
      scoring: sns.SubscriptionFilter.stringFilter({ allowlist: ['true'] }),
    });

    // ---------- The plays table ----------
    const playsTable = new dynamodb.Table(this, 'PlaysTable', {
      tableName: LAB05.playsTable,
      partitionKey: { name: 'game_id', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'seq', type: dynamodb.AttributeType.NUMBER },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: 'expires_at',
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------- Consumers ----------
    const consumer = (cid: string, name: string, source: string, environment: Record<string, string>) =>
      labFunction(this, cid, {
        source,
        handler: 'handler.handler',
        functionName: name,
        memorySize: 256,
        timeout: cdk.Duration.seconds(LAB05.functionTimeoutS),
        environment,
      });
    const eventSource = (q: sqs.IQueue) => new SqsEventSource(q, {
      batchSize: LAB05.batchSize,
      // The function answers {"batchItemFailures": [...]}: only the records it names
      // go back to the queue; the rest of the batch is deleted as done.
      reportBatchItemFailures: true,
      maxConcurrency: LAB05.maxConcurrency,
    });

    const scoreboardFn = consumer('ScoreboardFunction', LAB05.scoreboardFunction, 'lab05/scoreboard', {
      SCORES_TABLE: scoresTableName,
      WORK_MS: '0',
    });
    scoreboardFn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:UpdateItem', 'dynamodb:GetItem'],
      resources: [scoresTableArn],
    }));
    scoreboardFn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['events:PutEvents'],
      resources: [`arn:aws:events:${this.region}:${account}:event-bus/default`],
    }));
    scoreboardFn.addEventSource(eventSource(scoreboardQueue));

    const playsFn = consumer('PlaysFunction', LAB05.playsFunction, 'lab05/plays', {
      PLAYS_TABLE: playsTable.tableName,
      PLAYS_MODE: this.ctx.hasFault('careless-plays') ? 'careless' : 'careful',
    });
    playsTable.grantWriteData(playsFn);
    playsFn.addEventSource(eventSource(playsQueue));

    const notificationsFn = consumer('NotificationsFunction', LAB05.notificationsFunction, 'lab05/notifications', {});
    notificationsFn.addEventSource(eventSource(notificationsQueue));

    // ---------- GET /api/plays/{game_id} on the shared API ----------
    const playsApiFn = labFunction(this, 'PlaysApiFunction', {
      source: 'lab05/plays_api',
      handler: 'handler.handler',
      functionName: LAB05.playsApiFunction,
      description: 'Courtside: GET /api/plays/{game_id}',
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: { PLAYS_TABLE: playsTable.tableName },
    });
    playsTable.grantReadData(playsApiFn);
    const api = importPlatformApi(this, 'Api');
    addApiRoute(this, 'PlaysRoute', { api, routeKey: 'GET /api/plays/{game_id}', handler: playsApiFn });

    // ---------- The final whistle: EventBridge rule -> Standard workflow with a task token ----------
    const scoresTable = dynamodb.Table.fromTableName(this, 'ScoresTable', scoresTableName);
    const dynamoRetry: sfn.RetryProps = {
      errors: ['DynamoDB.ProvisionedThroughputExceededException', 'DynamoDB.InternalServerErrorException', 'States.Timeout'],
      interval: cdk.Duration.seconds(2),
      maxAttempts: 3,
      backoffRate: 2,
    };
    const readFinal = new tasks.DynamoGetItem(this, 'Read the final score', {
      table: scoresTable,
      key: { game_id: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt('$.detail.game_id')) },
      consistentRead: true,
      resultSelector: {
        'home_score.$': '$.Item.home_score.N',
        'away_score.$': '$.Item.away_score.N',
        'status.$': '$.Item.status.S',
      },
      resultPath: '$.final',
    });
    readFinal.addRetry(dynamoRetry);

    const askLeague = new tasks.EventBridgePutEvents(this, 'Ask the league office', {
      integrationPattern: sfn.IntegrationPattern.WAIT_FOR_TASK_TOKEN,
      entries: [{
        source: 'courtside.final-whistle',
        detailType: 'Approval requested',
        detail: sfn.TaskInput.fromObject({
          game_id: sfn.JsonPath.stringAt('$.detail.game_id'),
          home_score: sfn.JsonPath.stringAt('$.final.home_score'),
          away_score: sfn.JsonPath.stringAt('$.final.away_score'),
          task_token: sfn.JsonPath.taskToken,
        }),
      }],
      // How long the league office has to answer before the workflow gives up.
      taskTimeout: sfn.Timeout.duration(cdk.Duration.days(1)),
      resultPath: '$.decision',
    });

    const record = (cid: string, kind: string, text: string, byPath?: string) => {
      const put = new tasks.DynamoPutItem(this, cid, {
        table: playsTable,
        item: {
          game_id: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt('$.detail.game_id')),
          seq: tasks.DynamoAttributeValue.fromNumber(0),
          type: tasks.DynamoAttributeValue.fromString(kind),
          text: tasks.DynamoAttributeValue.fromString(text),
          by: tasks.DynamoAttributeValue.fromString(byPath ? sfn.JsonPath.stringAt(byPath) : 'nobody'),
          decided_at: tasks.DynamoAttributeValue.fromString(sfn.JsonPath.stringAt('$$.State.EnteredTime')),
        },
        resultPath: sfn.JsonPath.DISCARD,
      });
      put.addRetry(dynamoRetry);
      return put;
    };
    const official = record('Record it as official', 'official', 'Final confirmed by the league office', '$.decision.by');
    const review = record('Record it as under review', 'review', 'Result under review by the league office', '$.decision.by');
    const expired = record('Record that nobody answered', 'expired', 'The league office did not answer within a day');

    askLeague.addCatch(expired, { errors: ['States.Timeout'], resultPath: '$.error' });
    const decide = new sfn.Choice(this, 'Approved?')
      .when(sfn.Condition.booleanEquals('$.decision.approved', true), official)
      .otherwise(review);

    const workflow = new sfn.StateMachine(this, 'FinalWhistle', {
      stateMachineName: LAB05.stateMachine,
      stateMachineType: sfn.StateMachineType.STANDARD,
      definitionBody: sfn.DefinitionBody.fromChainable(readFinal.next(askLeague).next(decide)),
      timeout: cdk.Duration.days(2),
      logs: {
        destination: labLogGroup(this, 'FinalWhistleLogs', '/aws/vendedlogs/states/courtside-final-whistle'),
        level: sfn.LogLevel.ERROR,
      },
    });

    new events.Rule(this, 'FinalRule', {
      ruleName: LAB05.finalRule,
      description: 'A game went final on the scoreboard: start the final-whistle workflow.',
      eventPattern: { source: ['courtside.scoreboard'], detailType: ['Game final'] },
      targets: [new targets.SfnStateMachine(workflow)],
    });

    // ---------- Two alarms (the per-stack allowance) ----------
    new cloudwatch.Alarm(this, 'DlqAlarm', {
      alarmName: LAB05.dlqAlarm,
      alarmDescription: 'A play failed processing five times and is parked in courtside-lab05-dlq.',
      metric: dlq.metricApproximateNumberOfMessagesVisible({ period: cdk.Duration.minutes(1), statistic: 'Maximum' }),
      threshold: 1,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    new cloudwatch.Alarm(this, 'DeliveryAlarm', {
      alarmName: LAB05.deliveryAlarm,
      alarmDescription: 'SNS could not deliver a play to a subscribed queue (for example, a queue policy that refuses the topic).',
      metric: topic.metricNumberOfNotificationsFailed({ period: cdk.Duration.minutes(1), statistic: 'Sum' }),
      threshold: 1,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });

    // ---------- Wiring for later labs ----------
    publishParam(this, PlatformParam.PLAYS_TOPIC_ARN, topic.topicArn);
    publishParam(this, PlatformParam.PLAYS_TABLE, playsTable.tableName);

    const apiUrl = readParam(this, PlatformParam.API_URL);
    new cdk.CfnOutput(this, 'TopicArn', { value: topic.topicArn });
    new cdk.CfnOutput(this, 'ScoreboardQueueUrl', { value: scoreboardQueue.queueUrl });
    new cdk.CfnOutput(this, 'PlaysQueueUrl', { value: playsQueue.queueUrl });
    new cdk.CfnOutput(this, 'NotificationsQueueUrl', { value: notificationsQueue.queueUrl });
    new cdk.CfnOutput(this, 'DlqUrl', { value: dlq.queueUrl });
    new cdk.CfnOutput(this, 'DlqArn', { value: dlq.queueArn });
    new cdk.CfnOutput(this, 'PlaysTableName', { value: playsTable.tableName });
    new cdk.CfnOutput(this, 'StateMachineArn', { value: workflow.stateMachineArn });
    new cdk.CfnOutput(this, 'PlaysUrl', { value: `${apiUrl}/api/plays/g001` });
  }
}
