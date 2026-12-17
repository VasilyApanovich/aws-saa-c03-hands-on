import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { SpotStack } from './spot-stack';
import { WasteStack } from './waste-stack';

/**
 * Lab 12 adds no platform stack. Both stacks are for one sitting:
 *
 * - `Session-Waste`: three planted wastes in the arena VPC (a NAT path for S3
 *   traffic, an idle load balancer, an oversized instance). The learner fixes them
 *   through the API; nothing is injected with `-c fault=`.
 * - `Session-Spot`: the season simulation on Spot with an On-Demand base.
 */
export const faults = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new WasteStack(app, 'Session-Waste', {
    ctx,
    labId: 'lab12',
    kind: 'session',
    description: 'Courtside lab 12: planted waste for the cost audit (NAT gateway, load balancer, instances). Bills by the hour.',
  });
  new SpotStack(app, 'Session-Spot', {
    ctx,
    labId: 'lab12',
    kind: 'session',
    description: 'Courtside lab 12: the season simulation on Spot with an On-Demand base. Bills by the hour.',
  });
}
