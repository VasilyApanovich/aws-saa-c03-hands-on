import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { Construct } from 'constructs';
import { ArenaNetwork } from '../shared/arena-network';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { PolicyFiles } from '../shared/policy-files';

/** The bucket the `endpoint-wrong-bucket` fault allows instead of the right ones. */
export function scoutingBucketName(account: string, region: string): string {
  return `courtside-lab02-scouting-${account}-${region}`;
}

/**
 * Courtside-Network: the platform VPC every later lab lives in.
 *
 * - `ArenaNetwork` with two AZs, a public and a private /24 in each, and no NAT
 *   gateway, so it costs nothing while idle. Session-Nat adds a way out when a
 *   sitting needs one.
 * - S3 and DynamoDB gateway endpoints (free), routed from every subnet.
 * - The S3 endpoint policy comes from infra/policies/lab02/s3-endpoint.policy.json,
 *   which the learner writes in Part 5 (worked answer in lab02-solutions).
 * - Publishes the `network/…` platform parameters (through `publish: true`).
 */
export class NetworkStack extends LabStack {
  constructor(scope: Construct, id: string, props: LabStackProps) {
    super(scope, id, props);

    const net = new ArenaNetwork(this, 'Arena', {
      natGateways: 0,
      s3Endpoint: true,
      dynamoEndpoint: true,
      publish: true,
    });

    const policies = new PolicyFiles('lab02', { ACCOUNT: this.account, REGION: this.region }, this.ctx.useSolutions);
    const s3Endpoint = net.s3Endpoint!;
    const cfn = s3Endpoint.node.defaultChild as ec2.CfnVPCEndpoint;
    if (this.ctx.hasFault('endpoint-wrong-bucket')) {
      // A "tightened" policy that names the wrong bucket: everything else through
      // this endpoint is now implicitly denied, whatever IAM says.
      const bucket = scoutingBucketName(this.account, this.region);
      cfn.policyDocument = {
        Version: '2012-10-17',
        Statement: [{
          Sid: 'OnlyTheScoutingBucket',
          Effect: 'Allow',
          Principal: '*',
          Action: 's3:*',
          Resource: [`arn:aws:s3:::${bucket}`, `arn:aws:s3:::${bucket}/*`],
        }],
      };
    } else {
      cfn.policyDocument = policies.document('s3-endpoint.policy.json');
    }

    new cdk.CfnOutput(this, 'VpcId', { value: net.vpc.vpcId, description: 'The arena VPC' });
    new cdk.CfnOutput(this, 'S3EndpointId', { value: s3Endpoint.vpcEndpointId, description: 'S3 gateway endpoint' });
    new cdk.CfnOutput(this, 'DynamoEndpointId', {
      value: net.dynamoEndpoint!.vpcEndpointId,
      description: 'DynamoDB gateway endpoint',
    });
  }
}
