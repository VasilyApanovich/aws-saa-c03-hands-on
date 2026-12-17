import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elasticache from 'aws-cdk-lib/aws-elasticache';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { importArena } from '../shared/platform';
import { CACHE_NAME, LEADERBOARD_FUNCTION } from './names';

const VALKEY_PORT = 6379;

export interface CacheStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Cache (session, stretch): ElastiCache Serverless for Valkey and a function
 * that keeps the scoring leaderboard in a sorted set.
 *
 * - The cache lives in the arena VPC's private subnets; it has no public address, so
 *   the leaderboard function runs in the VPC too and is the only client.
 * - Usage limits keep the bill bounded: at most 1 GB stored and 1,000 ECPUs per second.
 * - The function uses redis-py (pure Python, works with Valkey), vendored into its
 *   code folder by a lab step like the probe's pg8000.
 *
 * Bills by the hour while it exists (ElastiCache Serverless charges a minimum for
 * stored data even when nobody calls it): destroy it at the end of the stretch.
 */
export class CacheStack extends LabStack {
  constructor(scope: Construct, id: string, props: CacheStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab07',
      kind: 'session',
      description: 'Courtside lab 07 stretch: ElastiCache Serverless for Valkey with a sorted-set leaderboard (session: bills by the hour).',
    });

    const arena = importArena(this, 'Arena');
    const fnSg = new ec2.SecurityGroup(this, 'LeaderboardSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 leaderboard function', allowAllOutbound: true,
    });
    const cacheSg = new ec2.SecurityGroup(this, 'CacheSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 Valkey cache', allowAllOutbound: false,
    });
    cacheSg.addIngressRule(fnSg, ec2.Port.tcp(VALKEY_PORT), 'leaderboard function to Valkey');

    const cache = new elasticache.CfnServerlessCache(this, 'Cache', {
      serverlessCacheName: CACHE_NAME,
      engine: 'valkey',
      majorEngineVersion: '8',
      description: 'Courtside scoring leaderboard (lab 07 stretch)',
      subnetIds: arena.privateSubnetIds,
      securityGroupIds: [cacheSg.securityGroupId],
      cacheUsageLimits: {
        dataStorage: { maximum: 1, unit: 'GB' },
        ecpuPerSecond: { maximum: 1000 },
      },
    });
    cache.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    const fn = labFunction(this, 'Leaderboard', {
      source: 'lab07/leaderboard',
      handler: 'handler.handler',
      functionName: LEADERBOARD_FUNCTION,
      description: 'Keeps the scoring leaderboard in a Valkey sorted set.',
      memorySize: 128,
      timeout: cdk.Duration.seconds(15),
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      securityGroups: [fnSg],
      environment: {
        CACHE_HOST: cache.attrEndpointAddress,
        CACHE_PORT: cache.attrEndpointPort,
      },
    });
    fn.node.addDependency(cache);

    new cdk.CfnOutput(this, 'CacheEndpoint', { value: cache.attrEndpointAddress });
    new cdk.CfnOutput(this, 'LeaderboardFunction', { value: fn.functionName });
  }
}
