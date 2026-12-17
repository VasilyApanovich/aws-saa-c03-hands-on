import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { CacheStack } from './cache-stack';
import { DaxStack } from './dax-stack';
import { LeagueStack } from './league-stack';
import { ProxyStack } from './proxy-stack';

/**
 * Lab 7 has no `-c fault=` variants. Both core breaks are things the learner does
 * through the API on purpose: (a) the missing index is the games table as deployed
 * (no secondary index), fixed by adding one with the CLI; (b) the failover is
 * `aws rds failover-db-cluster`, undone by `python tools/lab07.py failback`.
 */
export const faults = [] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new LeagueStack(app, 'Courtside-League', { ctx });
  new ProxyStack(app, 'Session-Proxy', { ctx });
  new CacheStack(app, 'Session-Cache', { ctx });
  new DaxStack(app, 'Session-Dax', { ctx });
}
