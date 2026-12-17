import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as rds from 'aws-cdk-lib/aws-rds';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, importArena, readParam } from '../shared/platform';
import {
  LEAGUE_INSTANCE_B, PROBE_FUNCTION, PROXY_NAME,
} from './names';

const PG_PORT = 5432;

export interface ProxyStackProps {
  readonly ctx: LabContext;
}

/**
 * Session-Proxy (session): everything the failover experiment needs, and nothing the
 * platform keeps.
 *
 * - A second Serverless v2 instance, `courtside-league-b`, in AZ b of the platform
 *   cluster (promotion tier 1, so it is the failover target and scales with the
 *   writer). Now the cluster has a reader endpoint that leads somewhere else.
 * - An RDS Proxy (PostgreSQL family) whose target is the whole cluster. It
 *   authenticates to the database with the RDS-managed secret, through its own IAM
 *   role, and requires TLS from clients.
 * - A probe function in the arena VPC's private subnets that connects with pg8000
 *   (pure Python, vendored by a lab step) through the proxy, or straight to the
 *   cluster or reader endpoint, and runs one small write or read per invocation.
 * - A Secrets Manager interface endpoint in the private subnets, because the arena
 *   VPC has no NAT and the probe must read the password at start-up.
 * - Security group rules: probe -> proxy, proxy -> database, probe -> database (for
 *   the direct path), probe -> endpoint. The rules on the platform's database
 *   security group live in THIS stack, so destroying it removes them.
 *
 * While this stack exists the cluster cannot pause: the proxy holds a connection to
 * every instance. Destroy it at the end of the sitting; first fail back so that
 * `courtside-league-a` is the writer again (`tools/lab07.py failback`).
 * Bills by the hour: the reader's capacity, the proxy (per ACU-hour of the cluster,
 * with a minimum), the interface endpoint (per AZ-hour).
 */
export class ProxyStack extends LabStack {
  constructor(scope: Construct, id: string, props: ProxyStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab07',
      kind: 'session',
      description: 'Courtside lab 07: a reader instance, RDS Proxy and an in-VPC probe for the failover experiment (session: bills by the hour).',
    });

    const arena = importArena(this, 'Arena');
    const clusterId = readParam(this, PlatformParam.LEAGUE_CLUSTER_ID);
    const secretArn = readParam(this, PlatformParam.LEAGUE_SECRET_ARN);
    const dbSgId = readParam(this, PlatformParam.LEAGUE_SECURITY_GROUP_ID);
    const dbName = readParam(this, PlatformParam.LEAGUE_DATABASE);
    const clusterHost = readParam(this, 'lab07/cluster-endpoint');
    const readerHost = readParam(this, 'lab07/reader-endpoint');

    // ---- the reader instance (added to a cluster this stack does not own)
    const reader = new rds.CfnDBInstance(this, 'InstanceB', {
      dbInstanceIdentifier: LEAGUE_INSTANCE_B,
      dbClusterIdentifier: clusterId,
      dbInstanceClass: 'db.serverless',
      engine: 'aurora-postgresql',
      availabilityZone: arena.availabilityZones[1],
      promotionTier: 1,
      // Off, like instance a: the cluster stays on the LTS release (see league-stack.ts).
      autoMinorVersionUpgrade: false,
    });
    reader.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    // ---- security groups
    const probeSg = new ec2.SecurityGroup(this, 'ProbeSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 probe function', allowAllOutbound: true,
    });
    const proxySg = new ec2.SecurityGroup(this, 'ProxySg', {
      vpc: arena.vpc, description: 'Courtside lab 07 RDS Proxy', allowAllOutbound: true,
    });
    const endpointSg = new ec2.SecurityGroup(this, 'EndpointSg', {
      vpc: arena.vpc, description: 'Courtside lab 07 Secrets Manager endpoint', allowAllOutbound: false,
    });
    proxySg.addIngressRule(probeSg, ec2.Port.tcp(PG_PORT), 'probe to proxy');
    endpointSg.addIngressRule(probeSg, ec2.Port.tcp(443), 'probe reads the secret');
    endpointSg.addIngressRule(proxySg, ec2.Port.tcp(443), 'proxy reads the secret');
    new ec2.CfnSecurityGroupIngress(this, 'DbFromProxy', {
      groupId: dbSgId, ipProtocol: 'tcp', fromPort: PG_PORT, toPort: PG_PORT,
      sourceSecurityGroupId: proxySg.securityGroupId, description: 'Session-Proxy: proxy to database',
    });
    new ec2.CfnSecurityGroupIngress(this, 'DbFromProbe', {
      groupId: dbSgId, ipProtocol: 'tcp', fromPort: PG_PORT, toPort: PG_PORT,
      sourceSecurityGroupId: probeSg.securityGroupId, description: 'Session-Proxy: probe straight to database',
    });

    // ---- a way to Secrets Manager without NAT
    const endpoint = new ec2.InterfaceVpcEndpoint(this, 'SecretsEndpoint', {
      vpc: arena.vpc,
      service: ec2.InterfaceVpcEndpointAwsService.SECRETS_MANAGER,
      subnets: arena.privateSubnets,
      securityGroups: [endpointSg],
      privateDnsEnabled: true,
      open: false,
    });

    // ---- the proxy
    const proxyRole = new iam.Role(this, 'ProxyRole', {
      assumedBy: new iam.ServicePrincipal('rds.amazonaws.com'),
      description: 'Lets RDS Proxy read the league database credentials.',
    });
    proxyRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ReadTheSecret', actions: ['secretsmanager:GetSecretValue'], resources: [secretArn],
    }));
    proxyRole.addToPolicy(new iam.PolicyStatement({
      sid: 'DecryptTheSecretThroughSecretsManager',
      actions: ['kms:Decrypt'],
      resources: ['*'],
      conditions: { StringEquals: { 'kms:ViaService': `secretsmanager.${this.region}.amazonaws.com` } },
    }));

    const proxy = new rds.CfnDBProxy(this, 'Proxy', {
      dbProxyName: PROXY_NAME,
      engineFamily: 'POSTGRESQL',
      roleArn: proxyRole.roleArn,
      auth: [{
        authScheme: 'SECRETS',
        secretArn,
        iamAuth: 'DISABLED',
        clientPasswordAuthType: 'POSTGRES_SCRAM_SHA_256',
      }],
      vpcSubnetIds: arena.privateSubnetIds,
      vpcSecurityGroupIds: [proxySg.securityGroupId],
      requireTls: true,
      idleClientTimeout: 1800,
      debugLogging: false,
    });
    proxy.applyRemovalPolicy(cdk.RemovalPolicy.DESTROY);

    const targets = new rds.CfnDBProxyTargetGroup(this, 'ProxyTargets', {
      dbProxyName: proxy.ref,
      targetGroupName: 'default',
      dbClusterIdentifiers: [clusterId],
      connectionPoolConfigurationInfo: {
        maxConnectionsPercent: 50,
        maxIdleConnectionsPercent: 10,
        connectionBorrowTimeout: 120,
      },
    });
    targets.node.addDependency(reader);
    // CloudFormation's schema gives a proxy target group no Tags property, but CDK's
    // tagging aspect would add the stack's tags to it; keep them off this one resource.
    for (const key of ['project', 'lab', 'billing']) {
      cdk.Tags.of(targets).remove(key);
    }

    // ---- the probe: one small query per invocation, through the proxy or direct
    const probe = labFunction(this, 'Probe', {
      source: 'lab07/db_probe',
      handler: 'handler.handler',
      functionName: PROBE_FUNCTION,
      description: 'Connects to the league database through RDS Proxy or directly and runs one small query.',
      // Sized for the stretch's 300-connection storm: at 256 MB / 30 s it ran out of both on the first real
      // run; at 1024 MB it took 16 s (proxy) and 28 s (direct). More memory also means more CPU.
      // Keep the timeout under 60 s: lab07.py invokes with the SDK's default 60 s read timeout, and a
      // longer run would make the SDK retry, starting a second storm.
      memorySize: 1024,
      timeout: cdk.Duration.seconds(55),
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      securityGroups: [probeSg],
      environment: {
        PROXY_HOST: proxy.attrEndpoint,
        CLUSTER_HOST: clusterHost,
        READER_HOST: readerHost,
        SECRET_ARN: secretArn,
        DB_NAME: dbName,
      },
    });
    probe.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReadTheSecret', actions: ['secretsmanager:GetSecretValue'], resources: [secretArn],
    }));
    probe.node.addDependency(endpoint);
    probe.node.addDependency(targets);

    new cdk.CfnOutput(this, 'ProxyEndpoint', { value: proxy.attrEndpoint });
    new cdk.CfnOutput(this, 'ProbeFunction', { value: probe.functionName });
    new cdk.CfnOutput(this, 'ReaderInstance', { value: LEAGUE_INSTANCE_B });
  }
}
