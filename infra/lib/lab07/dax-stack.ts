import * as cdk from 'aws-cdk-lib';
import * as dax from 'aws-cdk-lib/aws-dax';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { importArena } from '../shared/platform';
import { DAX_BENCH_FUNCTION, DAX_CLUSTER, GAMES_TABLE } from './names';

/** DAX's TLS port (8111 is the unencrypted one). */
const DAX_TLS_PORT = 9111;

export interface DaxStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Dax (session, stretch X2): a one-node DAX cluster in front of the
 * games table, and a function that times GetItem straight to DynamoDB and through DAX.
 *
 * - DAX lives in the arena VPC's private subnets, like the Valkey cache: no public
 *   address, so the benchmark function runs in the VPC too.
 * - The function reaches DynamoDB itself through the arena's gateway endpoint (no NAT),
 *   and DAX on 9111 (TLS).
 * - DAX reads the table with its own IAM role (service role for dax.amazonaws.com).
 *
 * Bills by the hour: dax.t3.small is $0.04 per node-hour in us-west-2 (AWS Pricing API,
 * December 2026). The stretch destroys it at its end.
 */
export class DaxStack extends LabStack {
  constructor(scope: Construct, id: string, props: DaxStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab07',
      kind: 'session',
      description: 'Courtside lab 07 stretch: DAX in front of the games table, and a latency benchmark (session: bills by the hour).',
    });

    const arena = importArena(this, 'Arena');
    const tableArn = cdk.Stack.of(this).formatArn({ service: 'dynamodb', resource: 'table', resourceName: GAMES_TABLE });

    const fnSg = new ec2.SecurityGroup(this, 'BenchSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 DAX benchmark function', allowAllOutbound: true,
    });
    const daxSg = new ec2.SecurityGroup(this, 'DaxSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 DAX cluster', allowAllOutbound: false,
    });
    daxSg.addIngressRule(fnSg, ec2.Port.tcp(DAX_TLS_PORT), 'benchmark function to DAX (TLS)');

    // DAX reads DynamoDB on the caller's behalf, with this role (not the caller's).
    const daxRole = new iam.Role(this, 'DaxRole', {
      assumedBy: new iam.ServicePrincipal('dax.amazonaws.com'),
      description: 'Lets the DAX cluster read the games table.',
    });
    daxRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ReadTheGamesTable',
      actions: ['dynamodb:GetItem', 'dynamodb:BatchGetItem', 'dynamodb:Query', 'dynamodb:Scan', 'dynamodb:DescribeTable'],
      resources: [tableArn],
    }));

    const subnets = new dax.CfnSubnetGroup(this, 'Subnets', {
      subnetGroupName: DAX_CLUSTER,
      description: 'Courtside lab 07 DAX (stretch)',
      subnetIds: arena.privateSubnetIds,
    });

    const cluster = new dax.CfnCluster(this, 'Cluster', {
      clusterName: DAX_CLUSTER,
      nodeType: 'dax.t3.small',
      replicationFactor: 1,                 // one node: fine for an experiment, no failover
      iamRoleArn: daxRole.roleArn,
      subnetGroupName: subnets.ref,
      securityGroupIds: [daxSg.securityGroupId],
      sseSpecification: { sseEnabled: true },
      clusterEndpointEncryptionType: 'TLS',
      description: 'Courtside lab 07: DAX in front of the games table (stretch)',
    });
    cluster.node.addDependency(daxRole);
    cluster.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    const fn = labFunction(this, 'Bench', {
      source: 'lab07/dax_bench',
      handler: 'handler.handler',
      functionName: DAX_BENCH_FUNCTION,
      description: 'Times GetItem on the games table, straight to DynamoDB and through DAX.',
      // More memory is more CPU; the Python DAX client does real work per call, so CPU shows in its latency.
      memorySize: 1024,
      timeout: cdk.Duration.seconds(55),
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      securityGroups: [fnSg],
      environment: {
        GAMES_TABLE,
        DAX_ENDPOINT: cluster.attrClusterDiscoveryEndpointUrl,
      },
    });
    fn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReadTheTableDirectly', actions: ['dynamodb:GetItem', 'dynamodb:Scan'], resources: [tableArn],
    }));
    fn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReadThroughDax', actions: ['dax:GetItem'], resources: [cluster.attrArn],
    }));

    new cdk.CfnOutput(this, 'DaxEndpoint', { value: cluster.attrClusterDiscoveryEndpointUrl });
    new cdk.CfnOutput(this, 'BenchFunction', { value: fn.functionName });
  }
}
