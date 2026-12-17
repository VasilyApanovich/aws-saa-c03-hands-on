import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { FilmStack } from './film-stack';
import { FilmReplicaStack } from './replica-stack';

/**
 * Lab 6 has no `-c fault=` variants. Its breaks come from elsewhere:
 * - replication that copies nothing: the starter
 *   infra/policies/lab06/replication-role.permissions.json, which the learner completes;
 * - the administrator who cannot delete: Object Lock itself, from the CLI;
 * - the silent indexer (stretch): `python tools/lab06.py break silent-indexer`,
 *   because S3 refuses to save a notification whose function it may not invoke,
 *   so a deploy cannot produce that state.
 */
export const faults = [] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  const replica = new FilmReplicaStack(app, 'Courtside-FilmReplica', { ctx });
  const film = new FilmStack(app, 'Courtside-Film', { ctx });
  // Deploy order only (no values cross the Region boundary): the replica bucket
  // must exist, versioned, before S3 accepts the source's replication configuration.
  film.addStackDependency(replica, 'S3 checks the replication destination exists when the rule is written');
}
