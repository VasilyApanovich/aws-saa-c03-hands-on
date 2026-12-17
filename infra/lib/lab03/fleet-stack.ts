import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { importArena, PlatformParam, readParam } from '../shared/platform';
import { FleetSsmEndpoints, StatsFleet } from './stats-fleet';

/** The group's physical name: the page, the tool and the alarms (`TargetTracking-<name>-AlarmHigh-…`) use it. */
export const FLEET_ASG_NAME = 'courtside-lab03-fleet';

/**
 * Session-Fleet: the stats service on an Auto Scaling group in the arena VPC,
 * for one sitting. Everything here bills by the hour; `cdk destroy` removes it all.
 *
 * - Reads: the arena VPC (`network/…`, Lab 2) and `scores/table` (Lab 0).
 * - Outbound: the platform's S3 and DynamoDB gateway endpoints for booting and
 *   for scores; three Systems Manager interface endpoints of its own, in AZ a
 *   only, for Run Command and Session Manager. No NAT gateway. Because the
 *   endpoints are in this stack, the group is created after them.
 * - Health checks: EC2 only, as the lab starts (the zombie in Part 4 is the
 *   reason to change it). With `-c solutions=true`: ELB.
 * - `-c fault=flapping-fleet` (stretch): warm-up zero and a 90-second start-up delay.
 */
export class FleetStack extends LabStack {
  public readonly fleet: StatsFleet;

  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab03',
      kind: 'session',
      description: 'Courtside lab 03: the stats API on an Auto Scaling group behind an ALB (session stack).',
    });
    const flapping = this.ctx.hasFault('flapping-fleet');
    const arena = importArena(this, 'Arena');

    this.fleet = new StatsFleet(this, 'Fleet', {
      vpc: arena.vpc,
      instanceSubnets: arena.privateSubnets,
      loadBalancerSubnets: arena.publicSubnets,
      scoresTable: readParam(this, PlatformParam.SCORES_TABLE),
      allowScoreWrites: false,
      healthCheckType: this.ctx.useSolutions ? 'ELB' : 'EC2',
      instanceWarmup: flapping ? cdk.Duration.seconds(0) : cdk.Duration.seconds(120),
      startupDelayS: flapping ? 90 : undefined,
      autoScalingGroupName: FLEET_ASG_NAME,
    });

    const endpoints = new FleetSsmEndpoints(this, 'SsmEndpoints', {
      vpc: arena.vpc,
      subnets: { subnets: [arena.vpc.privateSubnets[0]] },
      allowFrom: [this.fleet.instanceSecurityGroup],
    });
    this.fleet.bootAfter(endpoints);

    const out = (key: string, value: string, description: string) =>
      new cdk.CfnOutput(this, key, { value, description });
    out('FleetUrl', this.fleet.url, 'The load balancer, http://<dns name>');
    out('AsgName', this.fleet.asg.autoScalingGroupName, 'The Auto Scaling group');
    out('TargetGroupArn', this.fleet.targetGroup.targetGroupArn, 'The target group');
    out('LoadBalancerArn', this.fleet.loadBalancer.loadBalancerArn, 'The load balancer');
    out('InstanceSecurityGroupId', this.fleet.instanceSecurityGroup.securityGroupId, 'Security group of the instances');
    out('LoadBalancerSecurityGroupId', this.fleet.loadBalancerSecurityGroup.securityGroupId, 'Security group of the load balancer');
    out('LaunchTemplateId', this.fleet.launchTemplate.launchTemplateId ?? '', 'The launch template');
    out('ServicePort', String(this.fleet.port), 'Port the service listens on');
    out('CpuTarget', String(this.fleet.cpuTargetPercent), 'Target average CPU of the scaling policy, percent');
  }
}
