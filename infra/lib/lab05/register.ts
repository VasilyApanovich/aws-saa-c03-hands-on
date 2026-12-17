import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { PlayByPlayStack } from './play-by-play-stack';

/**
 * Lab 5's `-c fault=` variants:
 * - `careless-plays`: the plays consumer trusts every event, so a malformed play
 *   fails every time it is received and ends in the dead-letter queue (Part 4).
 *
 * The silent topic (Part 3) is not a fault: the starter policy file
 * infra/policies/lab05/notifications-queue.policy.json simply lacks the statement.
 * The short visibility timeout (Part 5) is injected through the API with
 * `python tools/lab05.py break visibility`, because a queue attribute changes in
 * seconds and is put back just as fast.
 */
export const faults = ['careless-plays'] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new PlayByPlayStack(app, 'Courtside-PlayByPlay', { ctx });
}
