import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import { Construct } from 'constructs';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { importArena } from '../shared/platform';

/**
 * Session-Nat: a session-only way out for the arena's private subnets.
 *
 * One NAT gateway (and its Elastic IP) in public subnet a, plus a default route
 * 0.0.0.0/0 → NAT in both private route tables. Built only from `importArena`,
 * so it attaches to Courtside-Network without changing it; destroying this stack
 * removes the routes and the private subnets are isolated again.
 *
 * Later labs switch it on when their instances need the internet. A stack that
 * needs outbound access at boot should be deployed after this one (CDK cannot
 * see these routes from another stack).
 *
 * Fault `missing-route` (stretch): only private route table b gets the route.
 */
export class NatStack extends LabStack {
  constructor(scope: Construct, id: string, props: LabStackProps) {
    super(scope, id, props);
    const arena = importArena(this, 'Arena');

    const eip = new ec2.CfnEIP(this, 'NatIp', { domain: 'vpc' });
    const nat = new ec2.CfnNatGateway(this, 'Nat', {
      subnetId: arena.publicSubnetIds[0],
      allocationId: eip.attrAllocationId,
      connectivityType: 'public',
    });
    nat.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);
    eip.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    arena.privateRouteTableIds.forEach((routeTableId, i) => {
      if (i === 0 && this.ctx.hasFault('missing-route')) {
        return;
      }
      const az = i === 0 ? 'A' : 'B';
      new ec2.CfnRoute(this, `DefaultRoute${az}`, {
        routeTableId,
        destinationCidrBlock: '0.0.0.0/0',
        natGatewayId: nat.ref,
      });
    });

    new cdk.CfnOutput(this, 'NatGatewayId', { value: nat.ref });
    new cdk.CfnOutput(this, 'NatPublicIp', { value: eip.attrPublicIp, description: 'What the internet sees as the private instances\' address' });
  }
}
