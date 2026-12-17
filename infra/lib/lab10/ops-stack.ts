import * as cdk from 'aws-cdk-lib';
import * as cloudwatch from 'aws-cdk-lib/aws-cloudwatch';
import { Construct } from 'constructs';
import { LAB05 } from '../lab05/names';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { PlatformParam, readParam } from '../shared/platform';
import { LAB10 } from './names';

/**
 * Courtside-Ops (platform, stays): three alarms on signals the platform emits
 * all the time, and one dashboard.
 *
 *   courtside-ops-api-5xx            the shared HTTP API answered 5xx (users saw an error)
 *   courtside-ops-function-errors    any Lambda function in the account failed (account-wide metric)
 *   courtside-ops-scoreboard-backlog the play-by-play scoreboard queue is not being drained
 *
 * The free allowance (10 standard-resolution alarm metrics and 3 dashboards of up
 * to 50 metrics) is shared by every lab: Lab 5 already has two alarms
 * (dead-letter queue, delivery failures), so the platform holds five. A composite
 * alarm is billed separately and is not in the allowance, so it is the page's
 * stretch, made by hand with the CLI.
 *
 * No alarm actions: the page explains where an SNS topic would go. Missing data
 * is "not breaching", because an idle platform emits no datapoints at all.
 * Reads `api/id` (Lab 0) and Lab 5's physical names (infra/lib/lab05/names.ts).
 */
export class OpsStack extends LabStack {
  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab10',
      kind: 'platform',
      description: 'Courtside lab 10: alarms on the platform\'s own signals, and the ops dashboard.',
    });
    const apiId = readParam(this, PlatformParam.API_ID);
    const fiveMin = cdk.Duration.minutes(5);

    const api5xx = new cloudwatch.Metric({
      namespace: 'AWS/ApiGateway', metricName: '5xx', dimensionsMap: { ApiId: apiId },
      statistic: 'Sum', period: fiveMin, label: 'API 5xx',
    });
    const apiCount = new cloudwatch.Metric({
      namespace: 'AWS/ApiGateway', metricName: 'Count', dimensionsMap: { ApiId: apiId },
      statistic: 'Sum', period: fiveMin, label: 'API requests',
    });
    const fnErrors = new cloudwatch.Metric({
      namespace: 'AWS/Lambda', metricName: 'Errors', statistic: 'Sum', period: fiveMin, label: 'Function errors (all functions)',
    });
    const fnInvocations = new cloudwatch.Metric({
      namespace: 'AWS/Lambda', metricName: 'Invocations', statistic: 'Sum', period: fiveMin, label: 'Invocations (all functions)',
    });
    const backlogAge = new cloudwatch.Metric({
      namespace: 'AWS/SQS', metricName: 'ApproximateAgeOfOldestMessage',
      dimensionsMap: { QueueName: LAB05.scoreboardQueue }, statistic: 'Maximum', period: cdk.Duration.minutes(1),
      label: 'Oldest scoreboard message, s',
    });
    const dlqDepth = new cloudwatch.Metric({
      namespace: 'AWS/SQS', metricName: 'ApproximateNumberOfMessagesVisible',
      dimensionsMap: { QueueName: LAB05.dlq }, statistic: 'Maximum', period: cdk.Duration.minutes(1),
      label: 'Dead-letter queue depth',
    });

    const apiAlarm = new cloudwatch.Alarm(this, 'Api5xx', {
      alarmName: LAB10.apiAlarm,
      alarmDescription: 'The shared API answered 5 or more 5xx responses in 5 minutes: visitors are seeing errors.',
      metric: api5xx,
      threshold: 5,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    const fnAlarm = new cloudwatch.Alarm(this, 'FunctionErrors', {
      alarmName: LAB10.functionsAlarm,
      alarmDescription: 'Lambda functions in this account failed 5 or more times in 5 minutes (all functions together).',
      metric: fnErrors,
      threshold: 5,
      evaluationPeriods: 1,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_OR_EQUAL_TO_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });
    const backlogAlarm = new cloudwatch.Alarm(this, 'ScoreboardBacklog', {
      alarmName: LAB10.backlogAlarm,
      alarmDescription: 'A play has waited over 2 minutes in the scoreboard queue for 3 minutes running: the consumer is not keeping up.',
      metric: backlogAge,
      threshold: 120,
      evaluationPeriods: 3,
      datapointsToAlarm: 3,
      comparisonOperator: cloudwatch.ComparisonOperator.GREATER_THAN_THRESHOLD,
      treatMissingData: cloudwatch.TreatMissingData.NOT_BREACHING,
    });

    // Lab 5's alarms, by ARN: shown on the dashboard, owned by Courtside-PlayByPlay.
    const lab05Alarm = (key: string, name: string) => cloudwatch.Alarm.fromAlarmArn(this, key,
      cdk.Stack.of(this).formatArn({ service: 'cloudwatch', resource: 'alarm', resourceName: name,
        arnFormat: cdk.ArnFormat.COLON_RESOURCE_NAME }));

    const dashboard = new cloudwatch.Dashboard(this, 'Dashboard', {
      dashboardName: LAB10.dashboard,
      defaultInterval: cdk.Duration.hours(3),
    });
    dashboard.addWidgets(
      new cloudwatch.AlarmStatusWidget({
        title: 'Courtside alarms',
        width: 24,
        alarms: [apiAlarm, fnAlarm, backlogAlarm,
          lab05Alarm('DlqAlarmRef', LAB05.dlqAlarm), lab05Alarm('DeliveryAlarmRef', LAB05.deliveryAlarm)],
      }),
    );
    dashboard.addWidgets(
      new cloudwatch.GraphWidget({ title: 'Shared API: requests and 5xx', left: [apiCount], right: [api5xx], width: 8 }),
      new cloudwatch.GraphWidget({ title: 'Lambda: invocations and errors', left: [fnInvocations], right: [fnErrors], width: 8 }),
      new cloudwatch.GraphWidget({ title: 'Play-by-play: backlog and dead letters', left: [backlogAge], right: [dlqDepth], width: 8 }),
    );

    new cdk.CfnOutput(this, 'DashboardName', { value: LAB10.dashboard });
    new cdk.CfnOutput(this, 'AlarmNames', { value: [LAB10.apiAlarm, LAB10.functionsAlarm, LAB10.backlogAlarm].join(',') });
  }
}
