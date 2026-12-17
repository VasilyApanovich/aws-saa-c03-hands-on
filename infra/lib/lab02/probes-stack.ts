import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { LabStack, LabStackProps, labLogGroup } from '../shared/lab-stack';
import { importArena } from '../shared/platform';

/** Port of the score feed the public probe serves. */
export const FEED_PORT = 8080;

/** Rule numbers of the probe network ACL; tools/lab02.py relies on them. */
export const NACL_RULES = {
  inHttpsFromVpc: 100,
  inEphemeral: 120,
  outHttps: 100,
  outFeed: 110,
  outEphemeralToVpc: 120,
} as const;

/**
 * Session-Probes: two t4g.nano instances to test the arena network with.
 *
 *   public probe   public subnet a   serves a score feed on :8080 (python3 -m http.server)
 *   private probe  private subnet a  the client: fetches the feed, S3, packages, the internet
 *
 * Both are managed by Systems Manager (no SSH, no key pair, no bastion). The
 * private probe must stay reachable when Session-Nat is off, so this stack
 * brings its own Session Manager interface endpoints (ssm, ssmmessages,
 * ec2messages) in private subnet a only: one AZ keeps the hourly charge down,
 * and it puts the endpoints in the same subnet as the private probe, so the
 * custom network ACL (which filters only traffic entering or leaving the
 * subnet) can never cut the probe off from Systems Manager.
 *
 * A custom network ACL is associated with private subnet a. Destroying the stack
 * removes the association, and the subnet goes back to the VPC's default ACL.
 *
 * A one-minute flow log on private subnet a feeds the stretch exercise.
 */
export class ProbesStack extends LabStack {
  constructor(scope: Construct, id: string, props: LabStackProps) {
    super(scope, id, props);
    const arena = importArena(this, 'Arena');
    const publicSubnetA = arena.vpc.publicSubnets[0];
    const privateSubnetA = arena.vpc.privateSubnets[0];
    const vpcCidr = arena.vpcCidr;

    // ---------------------------------------------------------------- bucket
    const bucket = new s3.Bucket(this, 'Bucket', {
      bucketName: `courtside-lab02-probe-${this.account}-${this.region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // ---------------------------------------------------------------- security groups
    const privateSg = new ec2.SecurityGroup(this, 'PrivateProbeSg', {
      vpc: arena.vpc,
      description: 'Lab 2 private probe: no inbound at all',
      allowAllOutbound: true,
    });
    const publicSg = new ec2.SecurityGroup(this, 'PublicProbeSg', {
      vpc: arena.vpc,
      description: 'Lab 2 public probe: the score feed, only for the private probe',
      allowAllOutbound: true,
    });
    // A security group reference: "whatever carries privateSg", not an address.
    publicSg.addIngressRule(privateSg, ec2.Port.tcp(FEED_PORT), 'Score feed from the private probe only');

    const endpointSg = new ec2.SecurityGroup(this, 'EndpointSg', {
      vpc: arena.vpc,
      description: 'Lab 2 Session Manager endpoints: HTTPS from the VPC',
      allowAllOutbound: false,
    });
    endpointSg.addIngressRule(ec2.Peer.ipv4(vpcCidr), ec2.Port.tcp(443), 'HTTPS from anything in the arena VPC');

    // ---------------------------------------------------------------- Session Manager endpoints
    const services: [string, ec2.InterfaceVpcEndpointAwsService][] = [
      ['Ssm', ec2.InterfaceVpcEndpointAwsService.SSM],
      ['SsmMessages', ec2.InterfaceVpcEndpointAwsService.SSM_MESSAGES],
      ['Ec2Messages', ec2.InterfaceVpcEndpointAwsService.EC2_MESSAGES],
    ];
    const endpoints = services.map(([name, service]) => new ec2.InterfaceVpcEndpoint(this, `${name}Endpoint`, {
      vpc: arena.vpc,
      service,
      subnets: { subnets: [privateSubnetA] },
      securityGroups: [endpointSg],
      privateDnsEnabled: true,
      open: false,
    }));

    // ---------------------------------------------------------------- network ACL on private subnet a
    const nacl = new ec2.NetworkAcl(this, 'ProbeNacl', {
      vpc: arena.vpc,
      subnetSelection: { subnets: [privateSubnetA] },
    });
    const entry = (idPart: string, ruleNumber: number, direction: ec2.TrafficDirection, cidr: ec2.AclCidr,
      traffic: ec2.AclTraffic) =>
      nacl.addEntry(idPart, { ruleNumber, direction, cidr, traffic, ruleAction: ec2.Action.ALLOW });
    // Inbound. Rule 100 is for the *public* probe: with private DNS on, it reaches
    // Systems Manager through the endpoints in this subnet, so its HTTPS crosses
    // this ACL (in on 443, replies out on rule 120 egress). The break leaves both alone.
    entry('InHttpsFromVpc', NACL_RULES.inHttpsFromVpc, ec2.TrafficDirection.INGRESS,
      ec2.AclCidr.ipv4(vpcCidr), ec2.AclTraffic.tcpPort(443));
    entry('InEphemeral', NACL_RULES.inEphemeral, ec2.TrafficDirection.INGRESS,
      ec2.AclCidr.anyIpv4(), ec2.AclTraffic.tcpPortRange(1024, 65535));
    // Outbound
    entry('OutHttps', NACL_RULES.outHttps, ec2.TrafficDirection.EGRESS,
      ec2.AclCidr.anyIpv4(), ec2.AclTraffic.tcpPort(443));
    entry('OutFeed', NACL_RULES.outFeed, ec2.TrafficDirection.EGRESS,
      ec2.AclCidr.ipv4(vpcCidr), ec2.AclTraffic.tcpPort(FEED_PORT));
    entry('OutEphemeralToVpc', NACL_RULES.outEphemeralToVpc, ec2.TrafficDirection.EGRESS,
      ec2.AclCidr.ipv4(vpcCidr), ec2.AclTraffic.tcpPortRange(1024, 65535));

    // ---------------------------------------------------------------- flow log (stretch)
    const flowLogs = labLogGroup(this, 'FlowLogs', '/courtside/lab02/flow-logs');
    new ec2.FlowLog(this, 'PrivateSubnetFlowLog', {
      resourceType: ec2.FlowLogResourceType.fromSubnet(privateSubnetA),
      destination: ec2.FlowLogDestination.toCloudWatchLogs(flowLogs),
      trafficType: ec2.FlowLogTrafficType.ALL,
      maxAggregationInterval: ec2.FlowLogMaxAggregationInterval.ONE_MINUTE,
    });

    // ---------------------------------------------------------------- instances
    const role = new iam.Role(this, 'ProbeRole', {
      assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
      description: 'Lab 2 probes: Systems Manager, plus read and write on the probe bucket',
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
    });
    bucket.grantReadWrite(role);

    const machineImage = ec2.MachineImage.latestAmazonLinux2023({ cpuType: ec2.AmazonLinuxCpuType.ARM_64 });
    const instanceType = ec2.InstanceType.of(ec2.InstanceClass.T4G, ec2.InstanceSize.NANO);

    const publicData = ec2.UserData.forLinux();
    publicData.addCommands(
      'mkdir -p /srv/feed',
      `echo '{"game_id": "g001", "home": "falcons", "away": "comets", "score": "88-84"}' > /srv/feed/score.json`,
      "cat > /etc/systemd/system/courtside-feed.service <<'EOF'",
      '[Unit]',
      'Description=Courtside score feed (Lab 2 probe)',
      'After=network-online.target',
      '[Service]',
      `ExecStart=/usr/bin/python3 -m http.server ${FEED_PORT} --directory /srv/feed`,
      'Restart=always',
      '[Install]',
      'WantedBy=multi-user.target',
      'EOF',
      'systemctl daemon-reload',
      'systemctl enable --now courtside-feed',
    );

    const privateData = ec2.UserData.forLinux();
    privateData.addCommands(
      // Nothing is installed at boot: AL2023 already has curl, python3 and the AWS CLI.
      // The only memory-hungry thing the probe ever runs is the `packages` test
      // (`dnf makecache`), and 0.5 GiB is tight for dnf's metadata, so add a
      // 512 MiB swap file. dd rather than fallocate: swapon can refuse a file
      // with unwritten extents, and dd is the method AWS's own guides use.
      'dd if=/dev/zero of=/swapfile bs=1M count=512 status=none && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile',
      "echo '/swapfile none swap defaults 0 0' >> /etc/fstab",
    );

    const publicProbe = new ec2.Instance(this, 'PublicProbe', {
      vpc: arena.vpc,
      vpcSubnets: { subnets: [publicSubnetA] },
      instanceType,
      machineImage,
      role,
      securityGroup: publicSg,
      requireImdsv2: true,
      associatePublicIpAddress: true,
      userData: publicData,
      instanceName: 'courtside-lab02-public-probe',
    });
    const privateProbe = new ec2.Instance(this, 'PrivateProbe', {
      vpc: arena.vpc,
      vpcSubnets: { subnets: [privateSubnetA] },
      instanceType,
      machineImage,
      role,
      securityGroup: privateSg,
      requireImdsv2: true,
      userData: privateData,
      instanceName: 'courtside-lab02-private-probe',
    });
    // The agent should find its endpoints on the first try rather than retrying for minutes.
    endpoints.forEach((e) => {
      privateProbe.node.addDependency(e);
      publicProbe.node.addDependency(e);
    });

    new cdk.CfnOutput(this, 'PublicProbeId', { value: publicProbe.instanceId });
    new cdk.CfnOutput(this, 'PrivateProbeId', { value: privateProbe.instanceId });
    new cdk.CfnOutput(this, 'PublicProbePrivateIp', { value: publicProbe.instancePrivateIp });
    new cdk.CfnOutput(this, 'ProbeBucket', { value: bucket.bucketName });
    new cdk.CfnOutput(this, 'ProbeRoleArn', { value: role.roleArn });
    new cdk.CfnOutput(this, 'ProbeNaclId', { value: nacl.networkAclId });
    new cdk.CfnOutput(this, 'FlowLogGroup', { value: flowLogs.logGroupName });
  }
}
