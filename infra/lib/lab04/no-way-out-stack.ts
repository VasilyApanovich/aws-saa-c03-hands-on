import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, readParam } from '../shared/platform';

export const VPC_PROBE_FUNCTION_NAME = 'courtside-lab04-vpc-probe';

export interface NoWayOutStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-NoWayOut (session, stretch): a Lambda function attached to a VPC that has
 * no route to anywhere, trying to read the platform's scores table.
 *
 * It uses a small VPC of its own (two isolated subnets, no internet gateway, no NAT)
 * because the arena VPC already has a DynamoDB gateway endpoint, which is exactly
 * the fix. With `-c fault=no-dynamodb-endpoint` the VPC has no endpoint and the read
 * times out; the clean deploy adds the gateway endpoint (free) and the read works.
 *
 * Costs nothing while idle (a VPC, subnets and gateway endpoints are free), but it is
 * a session stack so the page can remove it at the end of the stretch.
 */
export class NoWayOutStack extends LabStack {
  constructor(scope: Construct, id: string, props: NoWayOutStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab04',
      kind: 'session',
      description: 'Courtside lab 04 stretch: a Lambda function in a VPC with no way out, and its gateway endpoint fix.',
    });

    const vpc = new ec2.Vpc(this, 'Vpc', {
      ipAddresses: ec2.IpAddresses.cidr('10.40.0.0/24'),
      availabilityZones: this.availabilityZones.slice(0, 2),
      natGateways: 0,
      restrictDefaultSecurityGroup: false,
      subnetConfiguration: [{ name: 'isolated', subnetType: ec2.SubnetType.PRIVATE_ISOLATED, cidrMask: 26 }],
    });
    if (!this.ctx.hasFault('no-dynamodb-endpoint')) {
      vpc.addGatewayEndpoint('DynamoDbEndpoint', { service: ec2.GatewayVpcEndpointAwsService.DYNAMODB });
    }

    const tableName = readParam(this, PlatformParam.SCORES_TABLE);
    const fn = labFunction(this, 'Probe', {
      source: 'lab04/vpc_probe',
      handler: 'handler.handler',
      functionName: VPC_PROBE_FUNCTION_NAME,
      description: 'Reads one item from the scores table from inside an isolated VPC.',
      timeout: cdk.Duration.seconds(20),
      vpc,
      vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_ISOLATED },
      environment: { SCORES_TABLE: tableName },
    });
    fn.addToRolePolicy(new iam.PolicyStatement({
      actions: ['dynamodb:GetItem'],
      resources: [cdk.Stack.of(this).formatArn({ service: 'dynamodb', resource: 'table', resourceName: tableName })],
    }));

    new cdk.CfnOutput(this, 'ProbeFunctionName', { value: fn.functionName });
  }
}
