import * as cdk from 'aws-cdk-lib';
import * as config from 'aws-cdk-lib/aws-config';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as cr from 'aws-cdk-lib/custom-resources';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack } from '../shared/lab-stack';
import { lab09Names } from './names';

export interface DetectorsStackProps {
  readonly ctx: LabContext;
}

/**
 * The Guard rule the custom policy rule runs. Config hands it the volume's
 * configuration item; `configuration.encrypted` is the EBS volume's Encrypted flag.
 */
export const VOLUME_ENCRYPTED_GUARD = [
  'rule volume_is_encrypted {',
  '  configuration.encrypted == true',
  '}',
].join('\n');

/**
 * Session-Detectors (session: Config bills per configuration item recorded and
 * per rule evaluation, so it is switched on only for the sitting).
 *
 * - An AWS Config configuration recorder that records ONE resource type,
 *   AWS::EC2::Volume, with a role of its own (the managed AWS_ConfigRole policy).
 *   An account can have only one customer managed recorder per Region, so
 *   `python tools/lab09.py detectors preflight` checks before the deploy.
 * - Its delivery channel and the bucket Config writes to. Order matters, and it
 *   is a chicken-and-egg: Config refuses a delivery channel until a recorder
 *   exists, and CloudFormation's recorder resource, left to itself, waits until it
 *   can START the recorder, which needs the channel. So the recorder is created
 *   with StartedOnCreate false, the channel after it, and a small custom resource
 *   (StartRecorder) starts it once the channel exists. On destroy that custom
 *   resource goes first and stops the recorder, so the channel can then be deleted.
 *   (A real run hung for ever with the channel waiting on a recorder that waited
 *   on the channel.)
 * - Two rules on EC2 volumes:
 *   - `courtside-encrypted-volumes`: the AWS managed rule ENCRYPTED_VOLUMES, the
 *     one the exam names. It checks ATTACHED volumes only.
 *   - `courtside-volume-encrypted`: a custom policy rule (Guard, no Lambda) that
 *     checks every volume, attached or not. The lab's test volume is never
 *     attached, so this is the rule that flags it; comparing the two is the point.
 */
export class DetectorsStack extends LabStack {
  constructor(scope: Construct, id: string, props: DetectorsStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab09',
      kind: 'session',
      description: 'Courtside lab 09 (session): an AWS Config recorder for EBS volumes and two encryption rules.',
    });
    const names = lab09Names(this.ctx.lab, this.region);

    const bucket = new s3.Bucket(this, 'ConfigBucket', {
      bucketName: names.configBucket,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });
    const configService = new iam.ServicePrincipal('config.amazonaws.com');
    const sourceAccount = { StringEquals: { 'AWS:SourceAccount': this.account } };
    bucket.addToResourcePolicy(new iam.PolicyStatement({
      sid: 'ConfigChecksTheBucket',
      principals: [configService],
      actions: ['s3:GetBucketAcl', 's3:ListBucket'],
      resources: [bucket.bucketArn],
      conditions: sourceAccount,
    }));
    bucket.addToResourcePolicy(new iam.PolicyStatement({
      sid: 'ConfigDelivers',
      principals: [configService],
      actions: ['s3:PutObject'],
      resources: [bucket.arnForObjects(`AWSLogs/${this.account}/Config/*`)],
      conditions: { StringEquals: { 's3:x-amz-acl': 'bucket-owner-full-control', 'AWS:SourceAccount': this.account } },
    }));

    const role = new iam.Role(this, 'ConfigRole', {
      roleName: names.configRole,
      description: 'Courtside lab 09: lets AWS Config read EBS volume configuration and deliver to its bucket.',
      assumedBy: configService,
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWS_ConfigRole')],
    });
    // grantPut: s3:PutObject (and friends) on the bucket's objects; plus the ACL read Config does first.
    bucket.grantPut(role);
    role.addToPolicy(new iam.PolicyStatement({ actions: ['s3:GetBucketAcl'], resources: [bucket.bucketArn] }));

    const recorder = new config.CfnConfigurationRecorder(this, 'Recorder', {
      name: names.recorder,
      roleArn: role.roleArn,
      recordingGroup: {
        allSupported: false,
        includeGlobalResourceTypes: false,
        resourceTypes: ['AWS::EC2::Volume'],
        recordingStrategy: { useOnly: 'INCLUSION_BY_RESOURCE_TYPES' },
      },
      startedOnCreate: false,
    });

    const channel = new config.CfnDeliveryChannel(this, 'Delivery', {
      name: names.recorder,
      s3BucketName: bucket.bucketName,
    });
    channel.addResourceDependency(recorder);
    channel.node.addDependency(bucket.policy!);

    const recorderCall = (action: string) => ({
      service: 'ConfigService',
      action,
      parameters: { ConfigurationRecorderName: names.recorder },
      physicalResourceId: cr.PhysicalResourceId.of(`${names.recorder}-started`),
      ignoreErrorCodesMatching: action === 'stopConfigurationRecorder' ? 'NoSuchConfigurationRecorderException' : undefined,
    });
    const start = new cr.AwsCustomResource(this, 'StartRecorder', {
      onCreate: recorderCall('startConfigurationRecorder'),
      onUpdate: recorderCall('startConfigurationRecorder'),
      onDelete: recorderCall('stopConfigurationRecorder'),
      policy: cr.AwsCustomResourcePolicy.fromStatements([new iam.PolicyStatement({
        actions: ['config:StartConfigurationRecorder', 'config:StopConfigurationRecorder'],
        resources: ['*'],
      })]),
      installLatestAwsSdk: false,
    });
    start.node.addDependency(channel);

    const managed = new config.CfnConfigRule(this, 'EncryptedVolumes', {
      configRuleName: names.managedRule,
      description: 'AWS managed rule ENCRYPTED_VOLUMES: attached EBS volumes must be encrypted.',
      source: { owner: 'AWS', sourceIdentifier: 'ENCRYPTED_VOLUMES' },
      scope: { complianceResourceTypes: ['AWS::EC2::Volume'] },
    });
    const guard = new config.CfnConfigRule(this, 'VolumeEncrypted', {
      configRuleName: names.guardRule,
      description: 'Custom policy rule (Guard): every EBS volume, attached or not, must be encrypted.',
      source: {
        owner: 'CUSTOM_POLICY',
        sourceDetails: [
          { eventSource: 'aws.config', messageType: 'ConfigurationItemChangeNotification' },
          { eventSource: 'aws.config', messageType: 'OversizedConfigurationItemChangeNotification' },
        ],
        customPolicyDetails: {
          policyRuntime: 'guard-2.x.x',
          policyText: VOLUME_ENCRYPTED_GUARD,
          enableDebugLogDelivery: false,
        },
      },
      scope: { complianceResourceTypes: ['AWS::EC2::Volume'] },
    });
    for (const rule of [managed, guard]) {
      rule.addResourceDependency(recorder);
      rule.addResourceDependency(channel);
      rule.node.addDependency(start);
    }

    new cdk.CfnOutput(this, 'RecorderName', { value: names.recorder });
    new cdk.CfnOutput(this, 'ConfigBucketName', { value: bucket.bucketName });
    new cdk.CfnOutput(this, 'ManagedRule', { value: names.managedRule });
    new cdk.CfnOutput(this, 'GuardRule', { value: names.guardRule });
  }
}
