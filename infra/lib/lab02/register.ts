import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { NetworkStack } from './network-stack';
import { NatStack } from './nat-stack';
import { ProbesStack } from './probes-stack';

/**
 * Lab 2's `-c fault=` variants:
 *
 * - `endpoint-wrong-bucket` (Courtside-Network): the S3 gateway endpoint policy
 *   names a different bucket, so the probe's own bucket and the package
 *   repositories are denied although IAM allows them. Fixed by deploying
 *   Courtside-Network again without the fault.
 * - `missing-route` (Session-Nat, stretch): the NAT default route is added to
 *   private route table b only, so the probe in AZ a has no way out.
 *
 * The stateless-return break is not a deploy: `python tools/lab02.py break
 * stateless-return` deletes one network ACL entry through the API, and the
 * learner writes it back with the CLI.
 */
export const faults = ['endpoint-wrong-bucket', 'missing-route'] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new NetworkStack(app, 'Courtside-Network', {
    ctx,
    labId: 'lab02',
    kind: 'platform',
    description: 'Courtside lab 02: the arena VPC (two AZs, public and private subnets, S3 and DynamoDB gateway endpoints, no NAT).',
  });
  new NatStack(app, 'Session-Nat', {
    ctx,
    labId: 'lab02',
    kind: 'session',
    description: 'Courtside lab 02: a NAT gateway and the private default routes for the arena VPC. Bills by the hour.',
  });
  new ProbesStack(app, 'Session-Probes', {
    ctx,
    labId: 'lab02',
    kind: 'session',
    description: 'Courtside lab 02: two t4g.nano probes, Session Manager interface endpoints, a custom network ACL. Bills by the hour.',
  });
}
