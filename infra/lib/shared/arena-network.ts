import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';
import { labLogGroup } from './lab-stack';
import { PlatformParam, publishParam } from './platform';

export interface ArenaNetworkProps {
  /** VPC CIDR. Default `10.0.0.0/16`; each subnet gets a /24. */
  readonly cidr?: string;
  /** Two AZ names. Default `<region>a` and `<region>b`. */
  readonly availabilityZones?: [string, string];
  /**
   * `0` (default): no NAT gateway; the private subnets are isolated (no route out).
   * `1`: one NAT gateway in the first public subnet; both private subnets route
   * through it. It bills by the hour, so use it only when NAT is the lesson.
   */
  readonly natGateways?: 0 | 1;
  /** Add an S3 gateway endpoint (free) routed from every subnet. */
  readonly s3Endpoint?: boolean;
  /** Add a DynamoDB gateway endpoint (free) routed from every subnet. */
  readonly dynamoEndpoint?: boolean;
  /**
   * Add the three interface endpoints Session Manager needs (ssm, ssmmessages,
   * ec2messages) in the private subnets, so an instance with no route out can
   * still be reached. Each bills by the hour per AZ.
   */
  readonly ssmEndpoints?: boolean;
  /** Send VPC flow logs (all traffic) to a one-week CloudWatch log group. */
  readonly flowLogs?: boolean;
  /**
   * Publish the VPC as the `network/…` platform parameters (vpc-id, vpc-cidr,
   * public-subnet-a/b, private-subnet-a/b, public-route-table-a/b,
   * private-route-table-a/b), so other stacks can `importArena`. Only
   * `Courtside-Network` sets this.
   */
  readonly publish?: boolean;
}

/**
 * The Courtside VPC: two named AZs, one public and one private /24 subnet in each.
 *
 *            AZ a                    AZ b
 *   public   10.0.0.0/24             10.0.1.0/24     route 0.0.0.0/0 → internet gateway
 *   private  10.0.2.0/24             10.0.3.0/24     route 0.0.0.0/0 → NAT (only if natGateways: 1)
 *
 * Use `publicSubnets` / `privateSubnets` as subnet selections:
 *
 *   const net = new ArenaNetwork(this, 'Net', { s3Endpoint: true });
 *   new ec2.Instance(this, 'Probe', { vpc: net.vpc, vpcSubnets: net.privateSubnets, … });
 *
 * Synth needs no AWS lookups: the AZs are named, never discovered.
 *
 * Route tables: CDK's Vpc gives every subnet its own route table, so the two
 * public subnets have two (identical) public route tables, published as
 * `network/public-route-table-a` and `-b`.
 */
export class ArenaNetwork extends Construct {
  public readonly vpc: ec2.Vpc;
  /** The two public subnets. */
  public readonly publicSubnets: ec2.SubnetSelection;
  /** The two private subnets, isolated or behind NAT. Selected by group name, so it works either way. */
  public readonly privateSubnets: ec2.SubnetSelection;
  public readonly s3Endpoint?: ec2.GatewayVpcEndpoint;
  public readonly dynamoEndpoint?: ec2.GatewayVpcEndpoint;
  /** Session Manager interface endpoints, keyed `ssm`, `ssmmessages`, `ec2messages`. */
  public readonly ssmEndpoints: Record<string, ec2.InterfaceVpcEndpoint> = {};
  public readonly flowLogGroup?: logs.LogGroup;

  constructor(scope: Construct, id: string, props: ArenaNetworkProps = {}) {
    super(scope, id);
    const region = cdk.Stack.of(this).region;
    if (cdk.Token.isUnresolved(region)) {
      throw new Error('ArenaNetwork needs a stack with a concrete Region (use LabStack).');
    }
    const nat = props.natGateways ?? 0;

    this.vpc = new ec2.Vpc(this, 'Vpc', {
      ipAddresses: ec2.IpAddresses.cidr(props.cidr ?? '10.0.0.0/16'),
      availabilityZones: props.availabilityZones ?? [`${region}a`, `${region}b`],
      natGateways: nat,
      subnetConfiguration: [
        { name: 'public', subnetType: ec2.SubnetType.PUBLIC, cidrMask: 24 },
        {
          name: 'private',
          subnetType: nat > 0 ? ec2.SubnetType.PRIVATE_WITH_EGRESS : ec2.SubnetType.PRIVATE_ISOLATED,
          cidrMask: 24,
        },
      ],
      // cdk.json turns on @aws-cdk/aws-ec2:restrictDefaultSecurityGroup, which strips
      // the default security group's rules with a custom resource: an extra Lambda
      // function, role and log group in every lab. The labs never use the default
      // security group, so it is left as AWS creates it.
      restrictDefaultSecurityGroup: false,
    });

    this.publicSubnets = { subnetType: ec2.SubnetType.PUBLIC };
    this.privateSubnets = { subnetGroupName: 'private' };

    if (props.s3Endpoint) {
      this.s3Endpoint = this.vpc.addGatewayEndpoint('S3Endpoint', {
        service: ec2.GatewayVpcEndpointAwsService.S3,
      });
    }
    if (props.dynamoEndpoint) {
      this.dynamoEndpoint = this.vpc.addGatewayEndpoint('DynamoEndpoint', {
        service: ec2.GatewayVpcEndpointAwsService.DYNAMODB,
      });
    }
    if (props.ssmEndpoints) {
      const services: Record<string, ec2.InterfaceVpcEndpointAwsService> = {
        ssm: ec2.InterfaceVpcEndpointAwsService.SSM,
        ssmmessages: ec2.InterfaceVpcEndpointAwsService.SSM_MESSAGES,
        ec2messages: ec2.InterfaceVpcEndpointAwsService.EC2_MESSAGES,
      };
      for (const [key, service] of Object.entries(services)) {
        // Private DNS on: the agent's normal hostnames (ssm.<region>.amazonaws.com)
        // resolve to the endpoint's private IPs. CDK opens 443 from the VPC CIDR.
        this.ssmEndpoints[key] = this.vpc.addInterfaceEndpoint(`${key}Endpoint`, {
          service,
          subnets: this.privateSubnets,
          privateDnsEnabled: true,
        });
      }
    }
    if (props.flowLogs) {
      this.flowLogGroup = labLogGroup(this, 'FlowLogs');
      this.vpc.addFlowLog('FlowLog', {
        destination: ec2.FlowLogDestination.toCloudWatchLogs(this.flowLogGroup),
        trafficType: ec2.FlowLogTrafficType.ALL,
      });
    }
    if (props.publish) {
      const pub = this.vpc.selectSubnets(this.publicSubnets).subnets;
      const priv = this.vpc.selectSubnets(this.privateSubnets).subnets;
      const values: [string, string][] = [
        [PlatformParam.VPC_ID, this.vpc.vpcId],
        [PlatformParam.VPC_CIDR, this.vpc.vpcCidrBlock],
        [PlatformParam.PUBLIC_SUBNET_A, pub[0].subnetId],
        [PlatformParam.PUBLIC_SUBNET_B, pub[1].subnetId],
        [PlatformParam.PRIVATE_SUBNET_A, priv[0].subnetId],
        [PlatformParam.PRIVATE_SUBNET_B, priv[1].subnetId],
        [PlatformParam.PUBLIC_ROUTE_TABLE_A, pub[0].routeTable.routeTableId],
        [PlatformParam.PUBLIC_ROUTE_TABLE_B, pub[1].routeTable.routeTableId],
        [PlatformParam.PRIVATE_ROUTE_TABLE_A, priv[0].routeTable.routeTableId],
        [PlatformParam.PRIVATE_ROUTE_TABLE_B, priv[1].routeTable.routeTableId],
      ];
      for (const [key, value] of values) {
        publishParam(this, key, value);
      }
    }
  }
}
