import { LabConfig } from '../shared/lab-config';
import { HOME_REGION, SECOND_REGION } from '../shared/lab-context';

/**
 * Lab 6's physical names, computed from the account alone.
 *
 * Why this file exists: the archive bucket (us-west-2) must name its replication
 * destination (us-east-1) in its replication configuration. CDK cannot pass a
 * value from a stack in one Region to a stack in another without a custom
 * resource, and the contract forbids exports anyway. A bucket's ARN is
 * `arn:aws:s3:::<name>` (no Region, no account), so a deterministic replica
 * name gives the source stack a computable ARN, and the only thing that links
 * the two stacks is deploy order (Courtside-Film depends on Courtside-FilmReplica).
 */
export interface Lab06Names {
  readonly filmBucket: string;
  readonly contractsBucket: string;
  readonly replicaBucket: string;
  readonly replicaBucketArn: string;
  readonly indexTable: string;
  readonly indexerFunction: string;
  readonly apiFunction: string;
  readonly replicationRole: string;
  readonly batchReplicationRole: string;
}

export function lab06Names(lab: LabConfig): Lab06Names {
  const account = lab.sandboxAccountId;
  const replicaBucket = `courtside-film-replica-${account}-${SECOND_REGION}`;
  return {
    filmBucket: `courtside-film-${account}-${HOME_REGION}`,
    contractsBucket: `courtside-contracts-${account}-${HOME_REGION}`,
    replicaBucket,
    replicaBucketArn: `arn:aws:s3:::${replicaBucket}`,
    indexTable: 'courtside-film-index',
    indexerFunction: 'courtside-film-indexer',
    apiFunction: 'courtside-film-api',
    replicationRole: 'courtside-film-replication',
    batchReplicationRole: 'courtside-film-batch-replication',
  };
}

/** Only keys under this prefix are indexed and replicated. */
export const FILM_PREFIX = 'film/';

/** Object Lock default retention on the contracts bucket, governance mode. */
export const CONTRACT_RETENTION_DAYS = 1;
