import * as cdk from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, addApiRoute, importPlatformApi, readParam } from '../shared/platform';

/** Physical names the page and tools/lab04.py use. */
export const STATS_FUNCTION_NAME = 'courtside-stats';
export const STATS_ALIAS_NAME = 'live';

export interface StatsStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-Stats (platform): the shared stats service (src/stats_api) on Lambda.
 *
 * - One function, `courtside-stats`, Python on ARM64, `PATH_PREFIX=/api` so the
 *   service answers `/api/stats…` exactly as the shared API passes it on.
 * - Every deploy that changes code or configuration publishes a new version
 *   (`currentVersion`), and the `live` alias moves to it. The API routes point at
 *   the alias, never at `$LATEST`, so what the site serves is always a published,
 *   immutable version.
 * - Three routes on the shared HTTP API: `GET /api/stats`, `GET /api/stats/{team}`,
 *   `GET /api/whoami`. All read-only; the stats panel lights up when they exist.
 *
 * No reserved or provisioned concurrency here (fresh-account quota rule): the lab
 * sets and removes those through the API, after checking the account's limit.
 * Idle cost: nothing (Lambda and HTTP API bill per request).
 */
export class StatsStack extends LabStack {
  constructor(scope: Construct, id: string, props: StatsStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab04',
      kind: 'platform',
      description: 'Courtside lab 04: the shared stats service on Lambda, version + live alias, routes on the shared API.',
    });

    const fn = labFunction(this, 'StatsFunction', {
      source: 'stats_api',
      handler: 'lambda_handler.handler',
      functionName: STATS_FUNCTION_NAME,
      description: 'Courtside stats API (src/stats_api) behind the shared HTTP API.',
      memorySize: 512,
      timeout: cdk.Duration.seconds(10),
      environment: { PATH_PREFIX: '/api', COMPUTE: 'lambda' },
      currentVersionOptions: { removalPolicy: cdk.RemovalPolicy.DESTROY },
    });

    const live = new lambda.Alias(this, 'LiveAlias', {
      aliasName: STATS_ALIAS_NAME,
      version: fn.currentVersion,
      description: 'What the shared API calls. Moves to each newly published version.',
    });

    const api = importPlatformApi(this, 'Api');
    addApiRoute(this, 'StatsRoute', { api, routeKey: 'GET /api/stats', handler: live });
    addApiRoute(this, 'TeamStatsRoute', { api, routeKey: 'GET /api/stats/{team}', handler: live });
    addApiRoute(this, 'WhoamiRoute', { api, routeKey: 'GET /api/whoami', handler: live });

    const apiUrl = readParam(this, PlatformParam.API_URL);
    new cdk.CfnOutput(this, 'FunctionName', { value: fn.functionName });
    new cdk.CfnOutput(this, 'AliasArn', { value: live.functionArn });
    new cdk.CfnOutput(this, 'LiveVersion', { value: fn.currentVersion.version });
    new cdk.CfnOutput(this, 'StatsUrl', { value: `${apiUrl}/api/stats` });
  }
}
