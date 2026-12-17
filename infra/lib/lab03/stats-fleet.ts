import * as cdk from 'aws-cdk-lib';
import * as autoscaling from 'aws-cdk-lib/aws-autoscaling';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct, IDependable } from 'constructs';
import { StatsApiCode, statsApiInstanceRole, statsApiUserData } from '../shared/stats-api';

/**
 * The Courtside stats fleet: the shared stats service (`src/stats_api`) on an
 * Auto Scaling group of Graviton instances behind an internet-facing
 * Application Load Balancer, scaled by a target tracking policy on average CPU.
 *
 * Lab 3 builds it (`Session-Fleet`); Labs 10 and 12 import it. Read it, import
 * it, do not edit it: pass props instead.
 *
 *   const arena = importArena(this, 'Arena');
 *   const fleet = new StatsFleet(this, 'Fleet', {
 *     vpc: arena.vpc,
 *     instanceSubnets: arena.privateSubnets,          // or one subnet for a single-AZ variant
 *     loadBalancerSubnets: arena.publicSubnets,
 *     scoresTable: readParam(this, PlatformParam.SCORES_TABLE),
 *   });
 *   fleet.bootAfter(natRouteA, natRouteB);           // or interface endpoints: see FleetSsmEndpoints
 *
 * What an instance needs to boot: S3 (the code zip and the Amazon Linux package
 * repositories) and, with `scoresTable`, DynamoDB. The arena VPC's gateway
 * endpoints give it both. Systems Manager (Run Command, Session Manager) needs
 * its own path: a NAT gateway or the interface endpoints in `FleetSsmEndpoints`.
 * An imported VPC cannot express a dependency on routes or endpoints in another
 * stack, so whatever provides the path must be in place before the fleet is
 * deployed; inside one stack, call `bootAfter(...)`.
 *
 * What it creates: a launch template (Amazon Linux 2023 arm64, IMDSv2 required,
 * detailed monitoring, unlimited CPU credits), an instance role
 * (`AmazonSSMManagedInstanceCore`, the code asset, and GetItem, plus PutItem
 * when `allowScoreWrites`, on the scores table), an instance security group that
 * admits only the load balancer on `port`, the load balancer and its security
 * group (port 80 open to the internet), one HTTP listener whose rule forwards
 * only `forwardMethods` (everything else gets a 405 from the load balancer
 * itself), one target group with a fast health check on `/health`, the group,
 * and the scaling policy.
 */
export interface StatsFleetProps {
  /** The VPC, usually `importArena(this, 'Arena').vpc`. */
  readonly vpc: ec2.IVpc;
  /**
   * Subnets for the instances. Usually the two private subnets
   * (`arena.privateSubnets`). Pass `{ subnets: [arena.vpc.privateSubnets[0]] }`
   * for a deliberately single-AZ fleet (Lab 10).
   */
  readonly instanceSubnets: ec2.SubnetSelection;
  /** Subnets for the load balancer: public ones, in at least two AZs (an ALB requires two). */
  readonly loadBalancerSubnets: ec2.SubnetSelection;
  /** Instance type. Default `t4g.micro` (2 vCPUs, 1 GiB, Graviton). Every `t4g` up to `large` has 2 vCPUs. */
  readonly instanceType?: ec2.InstanceType;
  /** Minimum group size. Default 2 (one per AZ). */
  readonly minCapacity?: number;
  /** Maximum group size. Default 4 (8 vCPUs with `t4g`: mind the account's vCPU quota). */
  readonly maxCapacity?: number;
  /**
   * Desired capacity at deploy time. Default: unset, so CloudFormation starts at
   * `minCapacity` and later deploys leave whatever the scaling policy chose.
   * Setting it resets the group to this size on every deploy.
   */
  readonly desiredCapacity?: number;
  /**
   * `'ELB'` (default): the group also replaces instances that fail the load
   * balancer's health check. `'EC2'`: only instances whose EC2 status checks
   * fail, or that stop running, are replaced; an instance whose application is
   * dead stays in the group (Lab 3's zombie).
   */
  readonly healthCheckType?: 'EC2' | 'ELB';
  /** How long a new instance is left alone before failed health checks count. Default 180 s (boot plus `dnf install`). */
  readonly healthCheckGracePeriod?: cdk.Duration;
  /** Target average CPU for the target tracking policy, in percent of the instance. Default 20 (see `cpuNote`). */
  readonly cpuTargetPercent?: number;
  /**
   * The group's default instance warm-up: a new instance's metrics are left out
   * of the group average for this long. Default 120 s. Zero makes booting
   * instances count at once (Lab 3's flapping-fleet stretch).
   */
  readonly instanceWarmup?: cdk.Duration;
  /** Seconds the service sleeps before it listens (env `STARTUP_DELAY_S`). Default: none. */
  readonly startupDelayS?: number;
  /** Default CPU burn per `/stats/<team>` request (env `WORK_MS`). Default: none (0); load tools pass `?work_ms=`. */
  readonly workMs?: number;
  /** Scores table name (a token from `readParam` is fine). Omit to keep scores in memory. */
  readonly scoresTable?: string;
  /** Let the instance role write (`dynamodb:PutItem`) to `scoresTable`. Default false: read only. */
  readonly allowScoreWrites?: boolean;
  /** `/health` also reads the scores table (env `HEALTH_DEEP`). Default false. */
  readonly healthDeep?: boolean;
  /** Further environment variables for the service. */
  readonly extraEnv?: Record<string, string>;
  /**
   * HTTP methods the listener forwards to the fleet. Default `['GET', 'HEAD']`,
   * so the public load balancer is read-only. Add `'PUT'` only together with
   * `allowScoreWrites` and only when the page says who may call it.
   */
  readonly forwardMethods?: string[];
  /** Port the service listens on. Default 8080. */
  readonly port?: number;
  /** Physical name of the Auto Scaling group (pages and tools find it by name). Default: generated. */
  readonly autoScalingGroupName?: string;
}

export class StatsFleet extends Construct {
  public readonly asg: autoscaling.AutoScalingGroup;
  public readonly launchTemplate: ec2.LaunchTemplate;
  public readonly role: iam.Role;
  public readonly instanceSecurityGroup: ec2.SecurityGroup;
  public readonly loadBalancerSecurityGroup: ec2.SecurityGroup;
  public readonly loadBalancer: elbv2.ApplicationLoadBalancer;
  public readonly listener: elbv2.ApplicationListener;
  public readonly targetGroup: elbv2.ApplicationTargetGroup;
  public readonly scalingPolicy: autoscaling.TargetTrackingScalingPolicy;
  /** `http://<load balancer DNS name>`, no trailing slash. */
  public readonly url: string;
  public readonly port: number;
  public readonly cpuTargetPercent: number;

  constructor(scope: Construct, id: string, props: StatsFleetProps) {
    super(scope, id);
    const port = props.port ?? 8080;
    const minCapacity = props.minCapacity ?? 2;
    const maxCapacity = props.maxCapacity ?? 4;
    const cpuTarget = props.cpuTargetPercent ?? 20;
    if (minCapacity > maxCapacity) {
      throw new Error(`StatsFleet ${id}: minCapacity ${minCapacity} is above maxCapacity ${maxCapacity}.`);
    }
    if (props.allowScoreWrites && props.scoresTable === undefined) {
      throw new Error(`StatsFleet ${id}: allowScoreWrites needs scoresTable.`);
    }
    this.port = port;
    this.cpuTargetPercent = cpuTarget;

    // ---- the instances
    const code = new StatsApiCode(this, 'Code');
    this.role = statsApiInstanceRole(this, 'InstanceRole', code);
    if (props.scoresTable !== undefined) {
      const tableArn = cdk.Stack.of(this).formatArn({
        service: 'dynamodb',
        resource: 'table',
        resourceName: props.scoresTable,
      });
      this.role.addToPolicy(new iam.PolicyStatement({
        actions: props.allowScoreWrites ? ['dynamodb:GetItem', 'dynamodb:PutItem'] : ['dynamodb:GetItem'],
        resources: [tableArn],
      }));
    }

    this.instanceSecurityGroup = new ec2.SecurityGroup(this, 'InstanceSg', {
      vpc: props.vpc,
      description: 'Courtside stats fleet instances: the service port, from the load balancer only',
      allowAllOutbound: true,
    });

    this.launchTemplate = new ec2.LaunchTemplate(this, 'LaunchTemplate', {
      machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
      instanceType: props.instanceType ?? ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.MICRO),
      userData: statsApiUserData(code, {
        port,
        compute: 'ec2',
        scoresTable: props.scoresTable,
        workMs: props.workMs,
        startupDelayS: props.startupDelayS,
        healthDeep: props.healthDeep,
        extraEnv: props.extraEnv,
      }),
      role: this.role,
      securityGroup: this.instanceSecurityGroup,
      requireImdsv2: true,
      // One-minute CPU metrics, so target tracking reacts in minutes, not in five-minute steps.
      detailedMonitoring: true,
      // A t4g in standard mode is throttled to its baseline once its credits run out,
      // which would cap CPU and hide the scale-out. Unlimited bills the surplus instead.
      cpuCredits: ec2.CpuCredits.UNLIMITED,
    });

    // ---- the group
    const grace = props.healthCheckGracePeriod ?? cdk.Duration.seconds(180);
    this.asg = new autoscaling.AutoScalingGroup(this, 'Asg', {
      vpc: props.vpc,
      vpcSubnets: props.instanceSubnets,
      launchTemplate: this.launchTemplate,
      minCapacity,
      maxCapacity,
      desiredCapacity: props.desiredCapacity,
      autoScalingGroupName: props.autoScalingGroupName,
      healthChecks: (props.healthCheckType ?? 'ELB') === 'ELB'
        ? autoscaling.HealthChecks.withAdditionalChecks({
          additionalTypes: [autoscaling.AdditionalHealthCheckType.ELB],
          gracePeriod: grace,
        })
        : autoscaling.HealthChecks.ec2({ gracePeriod: grace }),
      defaultInstanceWarmup: props.instanceWarmup ?? cdk.Duration.seconds(120),
    });

    // ---- the load balancer
    this.loadBalancerSecurityGroup = new ec2.SecurityGroup(this, 'LoadBalancerSg', {
      vpc: props.vpc,
      description: 'Courtside stats fleet load balancer: HTTP from anywhere, out to the fleet only',
      allowAllOutbound: false,
    });
    this.loadBalancer = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      vpc: props.vpc,
      vpcSubnets: props.loadBalancerSubnets,
      internetFacing: true,
      securityGroup: this.loadBalancerSecurityGroup,
    });
    this.targetGroup = new elbv2.ApplicationTargetGroup(this, 'Targets', {
      vpc: props.vpc,
      port,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targetType: elbv2.TargetType.INSTANCE,
      targets: [this.asg],
      // Faster than the defaults (30 s interval, 5 successes) so a lab sees changes within a minute.
      healthCheck: {
        path: '/health',
        interval: cdk.Duration.seconds(10),
        timeout: cdk.Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 2,
        healthyHttpCodes: '200',
      },
      deregistrationDelay: cdk.Duration.seconds(30),
    });
    this.listener = this.loadBalancer.addListener('Http', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: true,
      defaultAction: elbv2.ListenerAction.fixedResponse(405, {
        contentType: 'application/json',
        messageBody: '{"error":"this load balancer forwards only read requests"}',
      }),
    });
    this.listener.addAction('ReadOnly', {
      priority: 10,
      conditions: [elbv2.ListenerCondition.httpRequestMethods(props.forwardMethods ?? ['GET', 'HEAD'])],
      action: elbv2.ListenerAction.forward([this.targetGroup]),
    });
    // The listener -> target group link above makes CDK add the security group pair:
    // load balancer egress to the instances on `port`, instance ingress from the load balancer on `port`.

    this.scalingPolicy = this.asg.scaleOnCpuUtilization('CpuTarget', {
      targetUtilizationPercent: cpuTarget,
      // No per-policy warm-up: the group's default instance warm-up applies.
    });

    this.url = `http://${this.loadBalancer.loadBalancerDnsName}`;
  }

  /**
   * Make the instances wait for whatever gives them their way out (NAT routes,
   * interface endpoints) when it is created in the same stack.
   */
  public bootAfter(...deps: IDependable[]): void {
    for (const d of deps) {
      this.asg.node.addDependency(d);
    }
  }
}

export interface FleetSsmEndpointsProps {
  readonly vpc: ec2.IVpc;
  /** Where the endpoint network interfaces go. One subnet halves the hourly cost; every AZ can still use it. */
  readonly subnets: ec2.SubnetSelection;
  /** Who may connect (port 443): usually `[fleet.instanceSecurityGroup]`. */
  readonly allowFrom: ec2.IConnectable[];
}

/**
 * The three interface endpoints the SSM Agent needs (`ssm`, `ssmmessages`,
 * `ec2messages`), with private DNS, so instances with no route to the internet
 * are still managed nodes (Run Command, Session Manager). Each endpoint bills by
 * the hour for every subnet it is in: a session-stack construct.
 */
/** Pass the construct itself to `fleet.bootAfter(...)`: depending on it means depending on every endpoint. */
export class FleetSsmEndpoints extends Construct {
  public readonly securityGroup: ec2.SecurityGroup;
  public readonly endpoints: ec2.InterfaceVpcEndpoint[] = [];

  constructor(scope: Construct, id: string, props: FleetSsmEndpointsProps) {
    super(scope, id);
    this.securityGroup = new ec2.SecurityGroup(this, 'Sg', {
      vpc: props.vpc,
      description: 'Courtside SSM interface endpoints: HTTPS from the fleet',
      allowAllOutbound: false,
    });
    for (const peer of props.allowFrom) {
      this.securityGroup.connections.allowFrom(peer, ec2.Port.tcp(443), 'HTTPS to Systems Manager');
    }
    const services: [string, ec2.InterfaceVpcEndpointAwsService][] = [
      ['Ssm', ec2.InterfaceVpcEndpointAwsService.SSM],
      ['SsmMessages', ec2.InterfaceVpcEndpointAwsService.SSM_MESSAGES],
      ['Ec2Messages', ec2.InterfaceVpcEndpointAwsService.EC2_MESSAGES],
    ];
    for (const [name, service] of services) {
      const ep = new ec2.InterfaceVpcEndpoint(this, name, {
        vpc: props.vpc,
        service,
        subnets: props.subnets,
        privateDnsEnabled: true,
        open: false,
        securityGroups: [this.securityGroup],
      });
      this.endpoints.push(ep);
    }
  }
}
