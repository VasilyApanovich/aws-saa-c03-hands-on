import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { LakeStack } from './lake-stack';
import { StreamStack } from './stream-stack';

/**
 * Lab 11's `-c fault=` variants:
 * - `no-glue-access`: Courtside-Lake's Firehose role is deployed without the statements
 *   in infra/policies/lab11/firehose-glue.json, so format conversion cannot read the
 *   table's schema and delivery fails (Part 5).
 *
 * The missing-partitions break (Part 4) is not a fault: it is what a catalog-registered
 * table (the crawler's) does when a new day of data arrives and nobody registers it.
 */
export const faults = ['no-glue-access'] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new LakeStack(app, 'Courtside-Lake', { ctx });
  new StreamStack(app, 'Session-Stream', { ctx });
}
