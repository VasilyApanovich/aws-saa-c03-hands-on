import * as cdk from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as kinesis from 'aws-cdk-lib/aws-kinesis';
import * as firehose from 'aws-cdk-lib/aws-kinesisfirehose';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack } from '../shared/lab-stack';
import { PlatformParam, readParam } from '../shared/platform';
import { LAB11 } from './names';

export interface StreamStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Stream (session, stretch X3 only): a Kinesis data stream in front of a second
 * Firehose stream, to compare the two services.
 *
 *   tools/lab11.py shoot --via kds ─PutRecords─▶ Kinesis courtside-lab11-shots-kds (1 shard, provisioned)
 *        ├─▶ Firehose courtside-lab11-from-kds ─▶ s3://<lake>/lake/stream-compare/ (plain JSON)
 *        └─▶ tools/lab11.py replay: reads the same records again from TRIM_HORIZON
 *
 * A data stream bills per shard-hour whether or not anything is written, so this is a
 * session stack: destroy it in the same sitting. It only reads the lake bucket's name.
 */
export class StreamStack extends LabStack {
  constructor(scope: Construct, id: string, props: StreamStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab11',
      kind: 'session',
      description: 'Courtside lab 11 stretch: a Kinesis data stream feeding Firehose (bills by the shard-hour).',
    });
    const lakeBucket = readParam(this, PlatformParam.LAKE_BUCKET);
    const bucketArn = `arn:aws:s3:::${lakeBucket}`;

    const kds = new kinesis.Stream(this, 'Shots', {
      streamName: LAB11.kdsStream,
      streamMode: kinesis.StreamMode.PROVISIONED,
      shardCount: 1,
      retentionPeriod: cdk.Duration.hours(24),
      encryption: kinesis.StreamEncryption.MANAGED,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const role = new iam.Role(this, 'Role', {
      description: 'Courtside Lab 11 stretch: Firehose reads the data stream and writes the lake.',
      assumedBy: new iam.ServicePrincipal('firehose.amazonaws.com'),
    });
    kds.grantRead(role);
    role.addToPolicy(new iam.PolicyStatement({
      actions: ['s3:AbortMultipartUpload', 's3:GetBucketLocation', 's3:GetObject', 's3:ListBucket',
        's3:ListBucketMultipartUploads', 's3:PutObject'],
      resources: [bucketArn, `${bucketArn}/${LAB11.kdsPrefix}*`, `${bucketArn}/${LAB11.errorPrefix}*`],
    }));
    const policy = role.node.tryFindChild('DefaultPolicy') as iam.Policy;

    const fh = new firehose.CfnDeliveryStream(this, 'FromKds', {
      deliveryStreamName: LAB11.kdsFirehose,
      deliveryStreamType: 'KinesisStreamAsSource',
      kinesisStreamSourceConfiguration: { kinesisStreamArn: kds.streamArn, roleArn: role.roleArn },
      extendedS3DestinationConfiguration: {
        bucketArn,
        roleArn: role.roleArn,
        prefix: LAB11.kdsPrefix,
        errorOutputPrefix: `${LAB11.errorPrefix}stream-compare/!{firehose:error-output-type}/`,
        bufferingHints: { sizeInMBs: 5, intervalInSeconds: LAB11.bufferSeconds },
        compressionFormat: 'UNCOMPRESSED',
      },
    });
    if (policy) {
      fh.node.addDependency(policy);
    }

    new cdk.CfnOutput(this, 'KdsStreamName', { value: kds.streamName });
    new cdk.CfnOutput(this, 'KdsFirehoseName', { value: fh.ref });
  }
}
