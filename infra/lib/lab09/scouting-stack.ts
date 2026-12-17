import * as cdk from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kms from 'aws-cdk-lib/aws-kms';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack } from '../shared/lab-stack';
import { publishParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { KEY_PENDING_WINDOW_DAYS, REPORTS_PREFIX, lab09Names } from './names';

export interface ScoutingStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-Scouting (platform, stays): the league office's scouting vault.
 *
 *   management account (profile default) ──GetObject──▶ scouting bucket ──Decrypt (via S3)──▶ courtside-scouting key
 *                                          bucket policy decides       key policy decides
 *
 * - A customer managed KMS key (symmetric), automatic rotation on (yearly, the
 *   default period), alias alias/courtside-scouting. Its key policy is CDK's
 *   default (the sandbox account's root, which lets the account's IAM policies
 *   grant use of the key) plus whatever statements are in
 *   infra/policies/lab09/scouting-key-policy.json, which the learner writes in Part 2.
 * - The scouting-reports bucket: SSE-KMS with that key as the default, an S3 Bucket
 *   Key (S3 asks KMS for a bucket-level key and derives object keys from it, so
 *   far fewer KMS requests), Block Public Access on. Its policy is
 *   infra/policies/lab09/scouting-bucket-policy.json: deny any request not made
 *   over TLS, and let the management account list the bucket and read reports/.
 *
 * Idle cost: the key's monthly fee (the one always-on cost this lab adds) plus
 * cents of S3 storage. The key is DESTROY with the shortest waiting period, so a
 * full teardown schedules its deletion.
 */
export class ScoutingStack extends LabStack {
  constructor(scope: Construct, id: string, props: ScoutingStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab09',
      kind: 'platform',
      description: 'Courtside lab 09: the scouting vault, a customer managed KMS key and an SSE-KMS bucket.',
    });
    const names = lab09Names(this.ctx.lab, this.region);
    const policies = new PolicyFiles('lab09', {
      ACCOUNT: this.ctx.lab.sandboxAccountId,
      MANAGEMENT_ACCOUNT: this.ctx.lab.managementAccountId,
      REGION: this.region,
      SCOUTING_BUCKET: names.scoutingBucket,
      REPORTS_PREFIX,
    }, this.ctx.useSolutions);

    // ---------- The key ----------
    const key = new kms.Key(this, 'ScoutingKey', {
      alias: names.keyAlias,
      description: 'Courtside: encrypts the scouting reports (lab 09).',
      enableKeyRotation: true,
      pendingWindow: cdk.Duration.days(KEY_PENDING_WINDOW_DAYS),
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    // The learner's statements are ADDED to CDK's default statement (the sandbox
    // account's root may do kms:*), which therefore always stays. A Deny could still
    // override it and lock the account out of its own key, so the file may hold
    // Allow statements only; synth stops with a plain message otherwise.
    for (const statement of policies.statements('scouting-key-policy.json')) {
      if (typeof statement !== 'object' || statement === null || statement.Effect !== 'Allow') {
        throw new Error('infra/policies/lab09/scouting-key-policy.json: every statement must be an object with '
          + '"Effect": "Allow". A Deny in a key policy can lock the account out of its own key, so this lab does not '
          + `accept one. Got: ${JSON.stringify(statement)}`);
      }
      key.addToResourcePolicy(iam.PolicyStatement.fromJson(statement));
    }

    // ---------- The bucket ----------
    const bucket = new s3.Bucket(this, 'Scouting', {
      bucketName: names.scoutingBucket,
      encryption: s3.BucketEncryption.KMS,
      encryptionKey: key,
      bucketKeyEnabled: true,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });
    for (const statement of policies.statements('scouting-bucket-policy.json')) {
      bucket.addToResourcePolicy(iam.PolicyStatement.fromJson(statement));
    }

    // ---------- Wiring (this lab only) ----------
    publishParam(this, 'lab09/key-arn', key.keyArn);
    publishParam(this, 'lab09/scouting-bucket', bucket.bucketName);

    new cdk.CfnOutput(this, 'KeyId', { value: key.keyId });
    new cdk.CfnOutput(this, 'KeyArn', { value: key.keyArn });
    new cdk.CfnOutput(this, 'KeyAlias', { value: names.keyAlias });
    new cdk.CfnOutput(this, 'ScoutingBucket', { value: bucket.bucketName });
    new cdk.CfnOutput(this, 'ManagementAccount', { value: this.ctx.lab.managementAccountId });
  }
}
