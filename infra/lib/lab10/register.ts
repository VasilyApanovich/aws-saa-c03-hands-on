import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { GameDayStack } from './gameday-stack';
import { OpsStack } from './ops-stack';

/**
 * Lab 10's `-c fault=` variants (Session-GameDay only):
 * - `single-az`: the Auto Scaling group gets one subnet, AZ a (Part 4, the accident).
 * - `shallow-health` (stretch): `/health` stops reading the table, so it can lie.
 *
 * The AZ outage, the bad write and the lying instance are injected through the
 * API with `python tools/lab10.py outage|bad-write|break`, because they happen to
 * running resources and are undone the same way.
 */
export const faults = ['single-az', 'shallow-health'] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new OpsStack(app, 'Courtside-Ops', { ctx });
  new GameDayStack(app, 'Session-GameDay', { ctx });
}
