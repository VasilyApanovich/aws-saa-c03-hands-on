import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as autoscaling from 'aws-cdk-lib/aws-autoscaling';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as fis from 'aws-cdk-lib/aws-fis';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import { Construct } from 'constructs';
import { LabStack, LabStackProps, SRC_ROOT } from '../shared/lab-stack';
import { importArena } from '../shared/platform';

/** The group's physical name: the page, the tool and the FIS target use it. */
export const SEASON_ASG_NAME = 'courtside-lab12-season';

/**
 * Instance types the group may use, in On-Demand priority order. All Graviton
 * (arm64), so one image works. The t4g sizes are the course default; the
 * c6g/m6g/c7g/m7g mediums (1 vCPU each) are added only as *Spot pools*: every
 * type in every AZ is a separate pool, and more pools mean a better chance that
 * one of them has spare capacity. The On-Demand base always uses the first type.
 */
export const SEASON_TYPES = ['t4g.micro', 't4g.small', 'c6g.medium', 'm6g.medium', 'c7g.medium', 'm7g.medium'] as const;

/**
 * Session-Spot: the season simulation on an Auto Scaling group with a mixed
 * instances policy.
 *
 * - Two instances in the arena's two private subnets: one On-Demand (the base),
 *   one Spot above it, Spot chosen with `price-capacity-optimized` across six
 *   types and two AZs (twelve pools). Capacity Rebalancing is on.
 * - Each instance runs `src/lab12/worker/season_worker.py` with `tools/gamesim.py`
 *   next to it. The worker takes the remaining games of the season from
 *   `config.json` in this stack's bucket (`tools/lab12.py season start` writes it),
 *   simulates each one many times, checkpoints into the bucket while it works and
 *   after each game, and watches the instance metadata for a Spot interruption notice.
 * - The worker writes only to this stack's bucket, which is destroyed with the
 *   stack. It has no permission on any platform table, so it cannot touch a real
 *   game (contract, "The scores table").
 * - No NAT gateway and no interface endpoints: the instances need only S3 (code,
 *   packages, the bucket), which the platform's S3 gateway endpoint carries.
 *   Nothing here uses Systems Manager, so this stack never conflicts with
 *   another stack's Systems Manager endpoints.
 * - A Fault Injection Service experiment template that sends one Spot instance
 *   of the group an interruption notice two minutes before interrupting it.
 */
export class SpotStack extends LabStack {
  constructor(scope: Construct, id: string, props: LabStackProps) {
    super(scope, id, props);
    const arena = importArena(this, 'Arena');

    const bucket = new s3.Bucket(this, 'Bucket', {
      bucketName: `courtside-lab12-season-${this.account}-${this.region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    const worker = new s3assets.Asset(this, 'WorkerCode', {
      path: path.join(SRC_ROOT, 'lab12', 'worker'),
      exclude: ['__pycache__', '*.pyc'],
    });
    const gamesim = new s3assets.Asset(this, 'GamesimCode', {
      path: path.join(SRC_ROOT, '..', 'tools', 'gamesim.py'),
    });

    const role = new iam.Role(this, 'InstanceRole', {
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Courtside lab 12 season workers: their own bucket and their code, nothing else',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    bucket.grantReadWrite(role);
    bucket.grantDelete(role);
    worker.grantRead(role);
    gamesim.grantRead(role);

    const sg = new ec2.SecurityGroup(this, 'WorkerSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 12 season workers: no inbound, any outbound',
      allowAllOutbound: true,
    });

    const dir = '/opt/courtside/season';
    const ud = ec2.UserData.forLinux();
    ud.addCommands('set -euxo pipefail', 'dnf install -y python3-boto3', `mkdir -p ${dir}`);
    ud.addS3DownloadCommand({ bucket: worker.bucket, bucketKey: worker.s3ObjectKey, localFile: '/tmp/worker.zip', region: this.region });
    ud.addS3DownloadCommand({ bucket: gamesim.bucket, bucketKey: gamesim.s3ObjectKey, localFile: `${dir}/gamesim.py`, region: this.region });
    ud.addCommands(
      `python3 -m zipfile -e /tmp/worker.zip ${dir}`,
      "cat > /etc/systemd/system/courtside-season.service <<'UNIT'",
      '[Unit]',
      'Description=Courtside season simulation worker (lab 12)',
      'After=network-online.target',
      'Wants=network-online.target',
      '[Service]',
      `WorkingDirectory=${dir}`,
      `ExecStart=/usr/bin/python3 ${dir}/season_worker.py`,
      `Environment="SEASON_BUCKET=${bucket.bucketName}"`,
      `Environment="AWS_DEFAULT_REGION=${this.region}"`,
      'Restart=on-failure',
      'RestartSec=10',
      '[Install]',
      'WantedBy=multi-user.target',
      'UNIT',
      'systemctl daemon-reload',
      'systemctl enable --now courtside-season',
    );

    const template = new ec2.LaunchTemplate(this, 'LaunchTemplate', {
      machineImage: ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 }),
      instanceType: new ec2.InstanceType(SEASON_TYPES[0]),
      userData: ud,
      role,
      securityGroup: sg,
      requireImdsv2: true,
    });

    const asg = new autoscaling.AutoScalingGroup(this, 'Asg', {
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      autoScalingGroupName: SEASON_ASG_NAME,
      minCapacity: 2,
      maxCapacity: 2,
      capacityRebalance: true,
      healthChecks: autoscaling.HealthChecks.ec2({ gracePeriod: cdk.Duration.seconds(120) }),
      mixedInstancesPolicy: {
        launchTemplate: template,
        launchTemplateOverrides: SEASON_TYPES.map((t) => ({ instanceType: new ec2.InstanceType(t) })),
        instancesDistribution: {
          onDemandAllocationStrategy: autoscaling.OnDemandAllocationStrategy.PRIORITIZED,
          onDemandBaseCapacity: 1,
          onDemandPercentageAboveBaseCapacity: 0,
          spotAllocationStrategy: autoscaling.SpotAllocationStrategy.PRICE_CAPACITY_OPTIMIZED,
        },
      },
    });

    // ---------------------------------------------------------------- the interruption experiment
    const fisRole = new iam.Role(this, 'FisRole', {
      assumedBy: new iam.ServicePrincipal('fis.amazonaws.com'),
      description: 'Courtside lab 12: lets FIS send a Spot interruption to the season group',
    });
    fisRole.addToPolicy(new iam.PolicyStatement({
      actions: ['ec2:SendSpotInstanceInterruptions'],
      resources: [`arn:aws:ec2:${this.region}:${this.account}:instance/*`],
      conditions: { StringEquals: { 'aws:ResourceTag/aws:autoscaling:groupName': SEASON_ASG_NAME } },
    }));
    fisRole.addToPolicy(new iam.PolicyStatement({ actions: ['ec2:DescribeInstances'], resources: ['*'] }));

    const experiment = new fis.CfnExperimentTemplate(this, 'Interrupt', {
      description: 'Courtside lab 12: interrupt one Spot instance of the season group, two minutes notice',
      roleArn: fisRole.roleArn,
      stopConditions: [{ source: 'none' }],
      targets: {
        SeasonSpot: {
          resourceType: 'aws:ec2:spot-instance',
          resourceTags: { 'aws:autoscaling:groupName': SEASON_ASG_NAME },
          filters: [{ path: 'State.Name', values: ['running'] }],
          selectionMode: 'COUNT(1)',
        },
      },
      actions: {
        Interrupt: {
          actionId: 'aws:ec2:send-spot-instance-interruptions',
          parameters: { durationBeforeInterruption: 'PT2M' },
          targets: { SpotInstances: 'SeasonSpot' },
        },
      },
      tags: { Name: 'courtside-lab12-interrupt' },
    });
    experiment.node.addDependency(asg);

    const out = (key: string, value: string, description: string) =>
      new cdk.CfnOutput(this, key, { value, description });
    out('SeasonBucket', bucket.bucketName, 'Config, checkpoints and results of the simulation');
    out('AsgName', asg.autoScalingGroupName, 'The season group');
    out('InterruptTemplateId', experiment.ref, 'FIS experiment template that interrupts one Spot instance');
  }
}
