import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { FleetStack } from './fleet-stack';

/**
 * Lab 3's `-c fault=` variants. The two core breaks (the zombie instance and the
 * wrong security group) are injected through the API with
 * `python tools/lab03.py break <name>`, because they happen to a running fleet.
 * `flapping-fleet` (stretch): default instance warm-up 0 and a 90 s start-up delay.
 */
export const faults = ['flapping-fleet'] as const;

/** Lab 3 adds no platform stack: the fleet is capacity for a sitting. */
export function register(app: cdk.App, ctx: LabContext): void {
  new FleetStack(app, 'Session-Fleet', { ctx });
}
