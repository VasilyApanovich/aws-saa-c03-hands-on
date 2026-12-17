import * as cdk from 'aws-cdk-lib';
import * as apigwv2 from 'aws-cdk-lib/aws-apigatewayv2';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { labRole } from '../shared/lab-role';
import { LabStack, LabStackProps, labFunction } from '../shared/lab-stack';
import { PlatformParam, addApiRoute, publishParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { API_THROTTLE, lab00Names } from './names';

/**
 * Courtside-Scores (platform, stays): the scores table, the scores function and
 * the platform's one shared HTTP API.
 *
 *   browser ──GET /api/scores──────────▶ HTTP API ($default stage, throttled, CORS)
 *   lab tool ─PUT /api/scores/{id} (SigV4)─┘   │ Lambda proxy, payload 2.0
 *                                              ▼
 *                                   courtside-scores (Python) ──▶ DynamoDB courtside-scores
 *
 * Later labs attach their own routes to this API from their own stacks with
 * `addApiRoute(importPlatformApi(...))`. Nothing here assumes it owns every
 * route: the only catch-all is `GET /api/{proxy+}`, which API Gateway matches
 * after every more specific route (it exists so that an unbuilt panel's probe
 * gets a 404 that carries CORS headers, see below).
 *
 * The function's permissions come from infra/policies/lab00/scores-function.permissions.json,
 * which the learner completes in Part 2.
 *
 * Faults: `cors-wrong-origin` (stretch) admits the wrong origin.
 */
export class ScoresStack extends LabStack {
  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab00',
      kind: 'platform',
      description: 'Courtside lab 00: the scores table, the scores function and the shared HTTP API.',
    });
    const names = lab00Names(this.ctx.lab, this.region);
    const account = this.ctx.lab.sandboxAccountId;

    // ---------- Data ----------
    const table = new dynamodb.Table(this, 'Scores', {
      tableName: names.table,
      partitionKey: { name: 'game_id', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      pointInTimeRecoverySpecification: { pointInTimeRecoveryEnabled: true },
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------- The function and its role ----------
    const policies = new PolicyFiles('lab00', {
      ACCOUNT: account,
      REGION: this.region,
      SCORES_TABLE: names.table,
      LOG_GROUP: names.logGroup,
    }, this.ctx.useSolutions);

    const role = labRole(this, 'FunctionRole', {
      name: names.functionRole,
      description: 'Courtside scores function: what the code behind /api/scores may do.',
      trust: {
        Version: '2012-10-17',
        Statement: [{
          Effect: 'Allow',
          Principal: { Service: 'lambda.amazonaws.com' },
          Action: 'sts:AssumeRole',
        }],
      },
      permissions: { 'scores-function': policies.document('scores-function.permissions.json') },
    });

    const fn = labFunction(this, 'ScoresFunction', {
      source: 'lab00/scores',
      handler: 'handler.handler',
      functionName: names.function,
      description: 'Courtside: GET /api/scores, GET and PUT /api/scores/{game_id}',
      role: iam.Role.fromRoleArn(this, 'FunctionRoleRef', role.attrArn, { mutable: false }),
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: { SCORES_TABLE: table.tableName },
    });

    // ---------- The shared HTTP API ----------
    const allowedOrigin = this.ctx.hasFault('cors-wrong-origin')
      ? 'http://localhost:8770' // the local preview server, not the deployed site
      : names.siteOrigin;
    const api = new apigwv2.HttpApi(this, 'Api', {
      apiName: names.apiName,
      description: 'Courtside: the one shared HTTP API. Every route starts with /api/.',
      // CORS: API Gateway answers preflight OPTIONS itself and adds these headers
      // to every integration response. The browser enforces them, not AWS.
      corsPreflight: {
        allowOrigins: [allowedOrigin],
        allowMethods: [apigwv2.CorsHttpMethod.GET, apigwv2.CorsHttpMethod.HEAD, apigwv2.CorsHttpMethod.OPTIONS],
        allowHeaders: ['content-type'],
        maxAge: cdk.Duration.minutes(10),
      },
      createDefaultStage: false,
    });
    // Our own $default stage, so it carries throttling: a public API that stays
    // up for months needs a ceiling on how fast anyone can call it.
    new apigwv2.HttpStage(this, 'DefaultStage', {
      httpApi: api,
      stageName: '$default',
      autoDeploy: true,
      throttle: { rateLimit: API_THROTTLE.rateLimit, burstLimit: API_THROTTLE.burstLimit },
    });

    addApiRoute(this, 'ListScores', { api, routeKey: 'GET /api/scores', handler: fn });
    addApiRoute(this, 'GetScore', { api, routeKey: 'GET /api/scores/{game_id}', handler: fn });
    addApiRoute(this, 'PutScore', { api, routeKey: 'PUT /api/scores/{game_id}', handler: fn, iamAuth: true });
    // API Gateway's own "no such route" 404 comes from no integration, so it carries
    // no CORS headers and a browser reports it as a network failure. This greedy
    // route answers the same 404 from the function instead, with CORS headers, so
    // the site shows "Not built yet". Any more specific route a later lab adds wins.
    addApiRoute(this, 'NotBuiltYet', { api, routeKey: 'GET /api/{proxy+}', handler: fn });

    // ---------- Wiring for later labs ----------
    publishParam(this, PlatformParam.API_ID, api.apiId);
    publishParam(this, PlatformParam.API_URL, api.apiEndpoint);
    publishParam(this, PlatformParam.SCORES_TABLE, table.tableName);

    new cdk.CfnOutput(this, 'ApiUrl', { value: api.apiEndpoint, description: 'Base URL of the shared API (routes start with /api/)' });
    new cdk.CfnOutput(this, 'ApiId', { value: api.apiId });
    new cdk.CfnOutput(this, 'TableName', { value: table.tableName });
    new cdk.CfnOutput(this, 'FunctionName', { value: fn.functionName });
    new cdk.CfnOutput(this, 'FunctionRoleName', { value: names.functionRole });
    new cdk.CfnOutput(this, 'LogGroupName', { value: names.logGroup });
    new cdk.CfnOutput(this, 'AllowedOrigin', { value: allowedOrigin, description: 'The one browser origin CORS admits' });
  }
}
