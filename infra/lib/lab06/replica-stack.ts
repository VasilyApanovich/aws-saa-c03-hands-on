import * as cdk from 'aws-cdk-lib';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack } from '../shared/lab-stack';
import { lab06Names } from './names';

export interface FilmReplicaStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-FilmReplica (platform, us-east-1): the destination of the film
 * archive's Cross-Region Replication.
 *
 * Its name is fixed (`courtside-film-replica-<account>-us-east-1`, see names.ts),
 * which is how the source stack in us-west-2 names it without a cross-Region
 * reference. Versioning is on because S3 replicates only between versioned
 * buckets. Same default encryption as the source (SSE-S3).
 *
 * Deploy this one first: S3 checks, when the source bucket's replication
 * configuration is written, that the destination exists and is versioned.
 * `register.ts` makes Courtside-Film depend on it, so `cdk deploy Courtside-Film`
 * deploys this first by itself.
 *
 * Idle cost: storage of the replicas only (megabytes: cents a month).
 */
export class FilmReplicaStack extends LabStack {
  constructor(scope: Construct, id: string, props: FilmReplicaStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab06',
      kind: 'platform',
      region: 'second',
      description: 'Courtside lab 06: the us-east-1 replica of the game-film archive.',
    });
    const names = lab06Names(this.ctx.lab);

    const replica = new s3.Bucket(this, 'Replica', {
      bucketName: names.replicaBucket,
      versioned: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
      // Lifecycle rules are not replicated: without its own rule the replica would
      // keep every old version forever, even after the source expires them.
      lifecycleRules: [
        { id: 'abort-stalled-uploads', abortIncompleteMultipartUploadAfter: cdk.Duration.days(7) },
        { id: 'expire-old-replica-versions', noncurrentVersionExpiration: cdk.Duration.days(30), expiredObjectDeleteMarker: true },
      ],
    });

    new cdk.CfnOutput(this, 'ReplicaBucket', { value: replica.bucketName });
  }
}
