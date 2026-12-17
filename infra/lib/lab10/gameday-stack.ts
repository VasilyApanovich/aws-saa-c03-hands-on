import * as cdk from 'aws-cdk-lib';
import { Construct } from 'constructs';
import { FleetSsmEndpoints, StatsFleet } from '../lab03/stats-fleet';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { importArena, PlatformParam, readParam } from '../shared/platform';
import { LAB10 } from './names';

/**
 * Session-GameDay: Lab 3's StatsFleet as the drill target, for one sitting.
 *
 * - Score writes on: the instance role may PutItem on the platform scores table,
 *   and the listener forwards PUT as well as GET and HEAD. The service itself
 *   writes only ids that start with `drill-` (src/stats_api), so this public load
 *   balancer can never change a real game.
 * - Health checks: ELB, and the service's deep health check: `healthDeep` makes the
 *   shared user data set `HEALTH_DEEP=1`, so `/health` reads the table. The
 *   `shallow-health` fault leaves it unset, so `/health` answers 200 without
 *   touching the table.
 * - Systems Manager through Lab 3's three interface endpoints, in AZ a only.
 *   Only one private-DNS set may exist in the VPC: `python tools/lab10.py check network`
 *   names any other owner before you deploy.
 * - Zonal shift integration is switched on for the load balancer (stretch).
 *
 * Faults:
 * - `single-az`: the group gets only private subnet a (Part 4, the accident).
 * - `shallow-health` (stretch): `/health` answers 200 without touching the table.
 */
export class GameDayStack extends LabStack {
  constructor(scope: Construct, id: string, props: Omit<LabStackProps, 'kind' | 'labId' | 'description'>) {
    super(scope, id, {
      ...props,
      labId: 'lab10',
      kind: 'session',
      description: 'Courtside lab 10: the game-day drill target, a stats fleet that writes drill scores (session stack).',
    });
    const singleAz = this.ctx.hasFault('single-az');
    const shallow = this.ctx.hasFault('shallow-health');
    const arena = importArena(this, 'Arena');

    const fleet = new StatsFleet(this, 'Fleet', {
      vpc: arena.vpc,
      instanceSubnets: singleAz ? { subnets: [arena.vpc.privateSubnets[0]] } : arena.privateSubnets,
      loadBalancerSubnets: arena.publicSubnets,
      scoresTable: readParam(this, PlatformParam.SCORES_TABLE),
      allowScoreWrites: true,
      forwardMethods: ['GET', 'HEAD', 'PUT'],
      healthCheckType: 'ELB',
      minCapacity: 2,
      maxCapacity: 3,
      healthDeep: !shallow,
      autoScalingGroupName: LAB10.asgName,
    });
    fleet.loadBalancer.setAttribute('zonal_shift.config.enabled', 'true');

    const endpoints = new FleetSsmEndpoints(this, 'SsmEndpoints', {
      vpc: arena.vpc,
      subnets: { subnets: [arena.vpc.privateSubnets[0]] },
      allowFrom: [fleet.instanceSecurityGroup],
    });
    fleet.bootAfter(endpoints);

    const instanceSubnets = singleAz ? [arena.privateSubnetIds[0]] : arena.privateSubnetIds;
    const out = (key: string, value: string, description: string) =>
      new cdk.CfnOutput(this, key, { value, description });
    out('FleetUrl', fleet.url, 'The load balancer, http://<dns name>');
    out('AsgName', fleet.asg.autoScalingGroupName, 'The Auto Scaling group');
    out('TargetGroupArn', fleet.targetGroup.targetGroupArn, 'The target group');
    out('LoadBalancerArn', fleet.loadBalancer.loadBalancerArn, 'The load balancer');
    out('SubnetA', arena.privateSubnetIds[0], 'Private subnet in AZ a');
    out('SubnetB', arena.privateSubnetIds[1], 'Private subnet in AZ b');
    out('InstanceSubnets', cdk.Fn.join(',', instanceSubnets), 'The subnets this deploy gave the group, comma-separated');
    out('FaultMode', [singleAz ? 'single-az' : '', shallow ? 'shallow-health' : ''].filter(Boolean).join(',') || 'none',
      'Which -c fault= variant is deployed');
    out('HealthCheck', shallow ? 'shallow' : 'deep', 'Whether /health reads the scores table');
  }
}
