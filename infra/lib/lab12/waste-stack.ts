import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as elbv2 from 'aws-cdk-lib/aws-elasticloadbalancingv2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { LabStack, LabStackProps } from '../shared/lab-stack';
import { importArena } from '../shared/platform';

/**
 * The waste subnet's address range. The arena VPC (`ArenaNetwork`, 10.0.0.0/16)
 * uses 10.0.0.0/24 to 10.0.3.0/24 for its four subnets, and no other lab adds a
 * subnet to it, so 10.0.12.0/24 is free. `importArena` cannot tell us this.
 */
export const WASTE_SUBNET_CIDR = '10.0.12.0/24';

/** Physical names the page and `tools/lab12.py` look for. */
export const WASTE_NAMES = {
  filmSync: 'courtside-lab12-film-sync',
  ticker: 'courtside-lab12-ticker',
  loadBalancer: 'courtside-lab12-legacy',
} as const;

/** How much the film-sync worker downloads, and how often (MiB, seconds). */
export const FILM_MIB = 20;
export const FILM_EVERY_S = 60;
/** Every loop on an instance stops after this long, even if nobody destroys the stack. */
export const WASTE_MAX_HOURS = 4;

/**
 * Session-Waste: three planted wastes in the arena VPC, each a pattern the exam
 * describes. The learner finds them from CloudWatch metrics (`tools/lab12.py audit`),
 * not from this file, so the names say what each thing is *for*, never what is wrong.
 *
 * 1. A NAT gateway of its own, and a subnet of its own (10.0.12.0/24, AZ a) whose
 *    route table sends 0.0.0.0/0 to that NAT gateway. The route table is *not*
 *    associated with the platform's S3 gateway endpoint (every arena route table
 *    is, which is why the waste needs a new subnet: the endpoint's prefix-list route
 *    is more specific than 0.0.0.0/0 and would win). The film-sync worker in that
 *    subnet downloads a 20 MiB object from its bucket every minute, so every byte
 *    is NAT data processing.
 * 2. An internal Application Load Balancer in the two private subnets with one
 *    listener that answers with a fixed response. Internal, so internet scanners
 *    cannot hit it: nothing sends it a request, ever.
 * 3. The ticker: a t4g.large (2 vCPUs, 8 GiB) that writes one small heartbeat
 *    object a minute. A t4g.nano (0.5 GiB) does the same job.
 *
 * Both instances write `heartbeat/<name>.json` to the bucket after each loop, so the
 * tool can prove that a fix kept the job running. Neither needs Systems Manager;
 * they have the instance core policy anyway (contract), and reach Systems Manager
 * through this stack's NAT gateway. 2 + 2 vCPUs: inside a fresh account's 5.
 */
export class WasteStack extends LabStack {
  constructor(scope: Construct, id: string, props: LabStackProps) {
    super(scope, id, props);
    const arena = importArena(this, 'Arena');
    const azA = arena.availabilityZones[0];

    // ---------------------------------------------------------------- bucket
    const bucket = new s3.Bucket(this, 'Bucket', {
      bucketName: `courtside-lab12-waste-${this.account}-${this.region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ---------------------------------------------------------------- subnet, NAT gateway, route
    const subnet = new ec2.Subnet(this, 'FilmSubnet', {
      vpcId: arena.vpcId,
      availabilityZone: azA,
      cidrBlock: WASTE_SUBNET_CIDR,
      mapPublicIpOnLaunch: false,
    });
    cdk.Tags.of(subnet).add('Name', 'courtside-lab12-film');

    const eip = new ec2.CfnEIP(this, 'NatIp', { domain: 'vpc' });
    const nat = new ec2.CfnNatGateway(this, 'Nat', {
      subnetId: arena.publicSubnetIds[0],
      allocationId: eip.attrAllocationId,
      connectivityType: 'public',
    });
    cdk.Tags.of(nat).add('Name', 'courtside-lab12-nat');
    subnet.addRoute('DefaultRoute', {
      routerType: ec2.RouterType.NAT_GATEWAY,
      routerId: nat.ref,
      destinationCidrBlock: '0.0.0.0/0',
      enablesInternetConnectivity: true,
    });

    // ---------------------------------------------------------------- instances
    const role = new iam.Role(this, 'InstanceRole', {
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Courtside lab 12 waste instances: Systems Manager, and their own bucket',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    bucket.grantReadWrite(role);

    const sg = new ec2.SecurityGroup(this, 'InstanceSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 12 waste instances: no inbound, any outbound',
      allowAllOutbound: true,
    });
    const machineImage = ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 });
    const region = this.region;
    const loopEnd = `END=$(( $(date +%s) + ${WASTE_MAX_HOURS * 3600} ))`;
    const heartbeat = (name: string) =>
      `printf '{"name": "%s", "count": %d, "at": "%s"}' ${name} "$N" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" | `
      + `aws s3 cp - "s3://$B/heartbeat/${name}.json" --region ${region} --content-type application/json`;

    // The film-sync worker: one upload of a 20 MiB "film", then one download a minute.
    const filmData = ec2.UserData.forLinux();
    filmData.addCommands(
      `cat > /usr/local/bin/film-sync.sh <<'SCRIPT'`,
      '#!/bin/bash',
      'set -u',
      `B=${bucket.bucketName}`,
      `dd if=/dev/urandom of=/tmp/film.bin bs=1M count=${FILM_MIB} status=none`,
      `until aws s3 cp /tmp/film.bin "s3://$B/films/film.bin" --region ${region} --only-show-errors; do sleep 10; done`,
      'N=0',
      loopEnd,
      'while [ "$(date +%s)" -lt "$END" ]; do',
      `  if aws s3 cp "s3://$B/films/film.bin" /tmp/copy.bin --region ${region} --only-show-errors; then`,
      '    N=$((N + 1))',
      `    ${heartbeat('film-sync')}`,
      '  fi',
      `  sleep ${FILM_EVERY_S}`,
      'done',
      'SCRIPT',
      'chmod +x /usr/local/bin/film-sync.sh',
      ...systemdUnit('film-sync', 'Courtside film sync (lab 12)'),
    );
    const filmSync = new ec2.Instance(this, 'FilmSync', {
      vpc: arena.vpc,
      vpcSubnets: { subnets: [subnet] },
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.NANO),
      machineImage,
      role,
      securityGroup: sg,
      requireImdsv2: true,
      detailedMonitoring: true,
      userData: filmData,
      instanceName: WASTE_NAMES.filmSync,
    });
    filmSync.node.addDependency(subnet.internetConnectivityEstablished);

    // The ticker: a heartbeat a minute, on a size far beyond what that needs.
    const tickerData = ec2.UserData.forLinux();
    tickerData.addCommands(
      `cat > /usr/local/bin/ticker.sh <<'SCRIPT'`,
      '#!/bin/bash',
      'set -u',
      `B=${bucket.bucketName}`,
      'N=0',
      loopEnd,
      'while [ "$(date +%s)" -lt "$END" ]; do',
      '  N=$((N + 1))',
      `  ${heartbeat('ticker')} || true`,
      '  sleep 60',
      'done',
      'SCRIPT',
      'chmod +x /usr/local/bin/ticker.sh',
      ...systemdUnit('ticker', 'Courtside score ticker (lab 12)'),
    );
    const ticker = new ec2.Instance(this, 'Ticker', {
      vpc: arena.vpc,
      vpcSubnets: { subnets: [subnet] },
      instanceType: ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.LARGE),
      machineImage,
      role,
      securityGroup: sg,
      requireImdsv2: true,
      detailedMonitoring: true,
      userData: tickerData,
      instanceName: WASTE_NAMES.ticker,
    });
    ticker.node.addDependency(subnet.internetConnectivityEstablished);

    // ---------------------------------------------------------------- the legacy load balancer
    const albSg = new ec2.SecurityGroup(this, 'LegacyAlbSg', {
      vpc: arena.vpc,
      description: 'Courtside lab 12 legacy scoreboard load balancer: HTTP from the VPC',
      allowAllOutbound: false,
    });
    albSg.addIngressRule(ec2.Peer.ipv4(arena.vpcCidr), ec2.Port.tcp(80), 'HTTP from inside the arena VPC');
    const alb = new elbv2.ApplicationLoadBalancer(this, 'LegacyAlb', {
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      internetFacing: false,
      securityGroup: albSg,
      loadBalancerName: WASTE_NAMES.loadBalancer,
    });
    alb.addListener('Http', {
      port: 80,
      protocol: elbv2.ApplicationProtocol.HTTP,
      open: false,
      defaultAction: elbv2.ListenerAction.fixedResponse(200, {
        contentType: 'application/json',
        messageBody: '{"service": "legacy scoreboard", "note": "moved to the shared API in 2025"}',
      }),
    });

    const out = (key: string, value: string, description: string) =>
      new cdk.CfnOutput(this, key, { value, description });
    out('WasteBucket', bucket.bucketName, 'Bucket the two instances use');
    out('FilmSubnetId', subnet.subnetId, 'The subnet both instances live in (10.0.12.0/24, AZ a)');
    out('FilmRouteTableId', subnet.routeTable.routeTableId, 'Route table of that subnet');
    out('NatGatewayId', nat.ref, 'This stack\'s NAT gateway');
    out('FilmSyncInstanceId', filmSync.instanceId, 'The film-sync worker');
    out('TickerInstanceId', ticker.instanceId, 'The score ticker');
    out('LegacyAlbArn', alb.loadBalancerArn, 'The legacy scoreboard load balancer');
    out('LegacyAlbFullName', alb.loadBalancerFullName, 'Its CloudWatch dimension value (app/<name>/<id>)');
  }
}

/** A systemd unit that runs /usr/local/bin/<name>.sh once and restarts it if it fails. */
function systemdUnit(name: string, description: string): string[] {
  return [
    `cat > /etc/systemd/system/${name}.service <<'UNIT'`,
    '[Unit]',
    `Description=${description}`,
    'After=network-online.target',
    'Wants=network-online.target',
    '[Service]',
    `ExecStart=/usr/local/bin/${name}.sh`,
    'Restart=on-failure',
    'RestartSec=30',
    '[Install]',
    'WantedBy=multi-user.target',
    'UNIT',
    'systemctl daemon-reload',
    `systemctl enable --now ${name}`,
  ];
}
