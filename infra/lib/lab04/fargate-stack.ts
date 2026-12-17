import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as ecs from 'aws-cdk-lib/aws-ecs';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { LabStack, labLogGroup } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, importArena, readParam } from '../shared/platform';

export const FARGATE_CLUSTER_NAME = 'courtside-fargate';
export const FARGATE_SERVICE_NAME = 'courtside-stats';
export const EXECUTION_ROLE_NAME = 'courtside-lab04-execution';
export const TASK_ROLE_NAME = 'courtside-lab04-task';
/** The one policy that lets the execution role pull from ECR; `lab04.py break pull-permission` detaches it. */
export const EXECUTION_POLICY = 'service-role/AmazonECSTaskExecutionRolePolicy';

export interface FargateStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Fargate (session): the same stats service as a container on ECS with Fargate.
 *
 * - Cluster `courtside-fargate`; task definition `courtside-stats`, ARM64 (the image
 *   from Courtside-Image is built for ARM64), 0.5 vCPU and 1 GB.
 * - Two roles, on purpose separate: the *execution role* is what ECS itself uses to
 *   start the task (pull the image from ECR, create the log stream); the *task role*
 *   is what the code inside uses (here: dynamodb:GetItem on the platform's scores
 *   table, nothing else, so the public ALB cannot be used to write scores).
 *   The image is referenced by URI (`fromRegistry`), so CDK adds no ECR permission of
 *   its own: pulling depends only on the AWS managed execution policy.
 * - A service of two tasks in the arena VPC's public subnets with public IPs (no NAT
 *   needed to reach ECR), behind an internet-facing ALB. The tasks' security group
 *   admits only the ALB's security group on port 8080.
 * - Deployment circuit breaker with rollback: if tasks cannot start (no image, no
 *   pull permission), the deployment fails after a few tasks instead of retrying
 *   for hours.
 * - Target tracking on ALB requests per target: 2 to 4 tasks.
 *
 * Bills by the hour (Fargate tasks, ALB): destroy it at the end of the sitting.
 */
export class FargateStack extends LabStack {
  constructor(scope: Construct, id: string, props: FargateStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab04',
      kind: 'session',
      description: 'Courtside lab 04: the stats service on ECS Fargate behind an ALB (session: bills by the hour).',
    });

    const arena = importArena(this, 'Arena');
    const repoUri = readParam(this, PlatformParam.IMAGE_REPO_URI);
    const tableName = readParam(this, PlatformParam.SCORES_TABLE);

    const cluster = new ecs.Cluster(this, 'Cluster', { vpc: arena.vpc, clusterName: FARGATE_CLUSTER_NAME });

    const executionRole = new iam.Role(this, 'ExecutionRole', {
      roleName: EXECUTION_ROLE_NAME,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
      description: 'Used by ECS to start Courtside stats tasks: pull the image, write logs.',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName(EXECUTION_POLICY)],
    });

    const taskRole = new iam.Role(this, 'TaskRole', {
      roleName: TASK_ROLE_NAME,
      assumedBy: new iam.ServicePrincipal('ecs-tasks.amazonaws.com'),
      description: 'Used by the stats service code inside the task: read the scores table.',
    });
    taskRole.addToPolicy(new iam.PolicyStatement({
      actions: ['dynamodb:GetItem'],
      resources: [cdk.Stack.of(this).formatArn({ service: 'dynamodb', resource: 'table', resourceName: tableName })],
    }));

    const logGroup = labLogGroup(this, 'TaskLogs', '/courtside/lab04/fargate');

    const taskDef = new ecs.FargateTaskDefinition(this, 'TaskDef', {
      family: 'courtside-stats',
      cpu: 512,
      memoryLimitMiB: 1024,
      runtimePlatform: {
        cpuArchitecture: ecs.CpuArchitecture.ARM64,
        operatingSystemFamily: ecs.OperatingSystemFamily.LINUX,
      },
      executionRole,
      taskRole,
    });
    taskDef.addContainer('stats', {
      containerName: 'stats',
      image: ecs.ContainerImage.fromRegistry(`${repoUri}:latest`),
      portMappings: [{ containerPort: 8080 }],
      environment: { PATH_PREFIX: '/api', COMPUTE: 'fargate', SCORES_TABLE: tableName },
      logging: ecs.LogDrivers.awsLogs({ streamPrefix: 'stats', logGroup }),
    });

    const albSg = new ec2.SecurityGroup(this, 'AlbSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 04 ALB: HTTP from anywhere',
      allowAllOutbound: true,
    });
    albSg.addIngressRule(ec2.Peer.anyIpv4(), ec2.Port.tcp(80), 'HTTP from the internet');

    const taskSg = new ec2.SecurityGroup(this, 'TaskSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 04 tasks: port 8080 from the ALB only',
      allowAllOutbound: true,
    });
    taskSg.addIngressRule(albSg, ec2.Port.tcp(8080), 'From the ALB only');

    const alb = new elbv2.ApplicationLoadBalancer(this, 'Alb', {
      vpc: arena.vpc,
      vpcSubnets: arena.publicSubnets,
      internetFacing: true,
      securityGroup: albSg,
    });

    const service = new ecs.FargateService(this, 'Service', {
      serviceName: FARGATE_SERVICE_NAME,
      cluster,
      taskDefinition: taskDef,
      desiredCount: 2,
      assignPublicIp: true,
      vpcSubnets: arena.publicSubnets,
      securityGroups: [taskSg],
      circuitBreaker: { enable: true, rollback: true },
      minHealthyPercent: 100,
      maxHealthyPercent: 200,
      healthCheckGracePeriod: cdk.Duration.seconds(30),
    });

    const listener = alb.addListener('Http', { port: 80, open: false });
    const targetGroup = listener.addTargets('Tasks', {
      port: 8080,
      protocol: elbv2.ApplicationProtocol.HTTP,
      targets: [service],
      deregistrationDelay: cdk.Duration.seconds(10),
      healthCheck: {
        path: '/api/health',
        interval: cdk.Duration.seconds(10),
        timeout: cdk.Duration.seconds(5),
        healthyThresholdCount: 2,
        unhealthyThresholdCount: 3,
      },
    });

    const scaling = service.autoScaleTaskCount({ minCapacity: 2, maxCapacity: 4 });
    scaling.scaleOnRequestCount('RequestsPerTask', {
      requestsPerTarget: 300,
      targetGroup,
      scaleOutCooldown: cdk.Duration.seconds(60),
      scaleInCooldown: cdk.Duration.seconds(120),
    });

    new cdk.CfnOutput(this, 'AlbUrl', { value: `http://${alb.loadBalancerDnsName}` });
    new cdk.CfnOutput(this, 'ClusterName', { value: cluster.clusterName });
    new cdk.CfnOutput(this, 'ServiceName', { value: service.serviceName });
    new cdk.CfnOutput(this, 'ExecutionRoleName', { value: executionRole.roleName });
    new cdk.CfnOutput(this, 'TaskRoleName', { value: taskRole.roleName });
    new cdk.CfnOutput(this, 'TaskLogGroup', { value: logGroup.logGroupName });
  }
}
