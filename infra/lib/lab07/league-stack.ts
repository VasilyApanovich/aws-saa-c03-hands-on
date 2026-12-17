import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as rds from 'aws-cdk-lib/aws-rds';
import { Construct } from 'constructs';
import { LabStack, labFunction } from '../shared/lab-stack';
import { LabContext } from '../shared/lab-context';
import { PlatformParam, addApiRoute, importArena, importPlatformApi, publishParam, readParam } from '../shared/platform';
import {
  AUTO_PAUSE_SECONDS, GAMES_TABLE, LEAGUE_CLUSTER_ID, LEAGUE_DATABASE, LEAGUE_INSTANCE_A, LEAGUE_MASTER_USER, MAX_ACU,
  SNAPSHOT_TABLE, STANDINGS_FUNCTION,
} from './names';

export interface LeagueStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-League (platform): the league's relational database and the standings API.
 *
 * - Aurora PostgreSQL 16.8 (16.3 is the first 16.x that can scale to zero). 16.8 is
 *   Aurora's long-term-support (LTS) minor of 16, in standard support until
 *   28 February 2029, so this line keeps deploying for the life of the course; the
 *   ordinary minors (16.9 ends standard support on 31 December 2026) retire within
 *   about 18 months of release and AWS then refuses to create them. ONE
 *   Serverless v2 instance (`db.serverless`) in private subnet a of the arena VPC.
 *   Capacity 0 to 2 ACUs: minimum 0 means the instance pauses after
 *   `AUTO_PAUSE_SECONDS` with no user connections, and while paused it bills no
 *   capacity, only storage and the secret. A paused instance resumes on the next
 *   connection or Data API call (typically about 15 seconds).
 * - The Data API (`EnableHttpEndpoint`) is on, so code outside the VPC can run SQL
 *   over HTTPS with IAM permissions; it never needs a network path into the VPC.
 * - The master password is generated and kept by RDS in Secrets Manager
 *   (`ManageMasterUserPassword`): no password ever appears in the template. Lab 9
 *   rotates it.
 * - A security group with no inbound rules. Nothing in the VPC needs the database
 *   while the platform idles; Session-Proxy adds the rules it needs and takes them
 *   away when it is destroyed.
 * - The standings function behind `GET /api/standings` and `GET /api/teams/{team}`.
 *   It reads ONLY the snapshot table (DynamoDB GetItem) and has no permission on
 *   the cluster or the Data API, so no public request can ever wake the database.
 *   `tools/lab07.py sync` computes the standings and team pages in SQL and writes
 *   them to the snapshot table with the time they were taken.
 * - A DynamoDB games table for the index exercise. It has NO secondary index in the
 *   template, in either the starter or the solutions build: the learner adds
 *   `by-date` with the CLI and `tools/lab07.py catchup` adds it when missing.
 *   CloudFormation compares templates, not live tables, so as long as the template
 *   never mentions the index, no later deploy creates, changes or deletes it.
 *
 * Idle cost: storage (a few MB), the RDS-managed secret's monthly fee, and nothing
 * for Lambda, the routes and the two on-demand tables. Every resource is DESTROY, no
 * final snapshot, no deletion protection (a sandbox).
 */
export class LeagueStack extends LabStack {
  constructor(scope: Construct, id: string, props: LeagueStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab07',
      kind: 'platform',
      description: 'Courtside lab 07: Aurora PostgreSQL Serverless v2 that pauses itself, the Data API, the standings API, a DynamoDB games table.',
    });

    const arena = importArena(this, 'Arena');

    const dbSg = new ec2.SecurityGroup(this, 'LeagueSg', {
      vpc: arena.vpc,
      description: 'Courtside league database. No inbound rules while idle; Session-Proxy adds its own.',
      allowAllOutbound: false,
    });

    const cluster = new rds.DatabaseCluster(this, 'League', {
      clusterIdentifier: LEAGUE_CLUSTER_ID,
      engine: rds.DatabaseClusterEngine.auroraPostgres({ version: rds.AuroraPostgresEngineVersion.VER_16_8 }),
      credentials: rds.Credentials.fromUsername(LEAGUE_MASTER_USER),
      manageMasterUserPassword: true,
      defaultDatabaseName: LEAGUE_DATABASE,
      writer: rds.ClusterInstance.serverlessV2('InstanceA', {
        instanceIdentifier: LEAGUE_INSTANCE_A,
        availabilityZone: arena.availabilityZones[0],
        // 16.8 is Aurora PostgreSQL 16's long-term-support (LTS) release. AWS: to stay on an LTS
        // release, turn automatic minor version upgrades off on every instance; with it on, Aurora
        // schedules an upgrade to its current target (16.13 in December 2026, within an hour of the
        // first deploy). LTS still gets a yearly patch and critical security fixes.
        autoMinorVersionUpgrade: false,
      }),
      serverlessV2MinCapacity: 0,
      serverlessV2MaxCapacity: MAX_ACU,
      serverlessV2AutoPauseDuration: cdk.Duration.seconds(AUTO_PAUSE_SECONDS),
      enableDataApi: true,
      vpc: arena.vpc,
      vpcSubnets: arena.privateSubnets,
      securityGroups: [dbSg],
      storageEncrypted: true,
      backup: { retention: cdk.Duration.days(1) },
      deletionProtection: false,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    const cfnCluster = cluster.node.defaultChild as rds.CfnDBCluster;
    const secretArn = cfnCluster.attrMasterUserSecretSecretArn;

    // ---- the standings snapshot: what sync computed in SQL, readable without waking Aurora
    const snapshots = new dynamodb.Table(this, 'Snapshots', {
      tableName: SNAPSHOT_TABLE,
      partitionKey: { name: 'snapshot', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---- the standings API: reads the snapshot only, never the database
    const fn = labFunction(this, 'Standings', {
      source: 'lab07/standings',
      handler: 'handler.handler',
      functionName: STANDINGS_FUNCTION,
      description: 'Courtside standings and team pages from the snapshot table (never touches Aurora).',
      memorySize: 256,
      timeout: cdk.Duration.seconds(5),
      environment: { SNAPSHOT_TABLE: snapshots.tableName },
    });
    fn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReadTheSnapshot',
      actions: ['dynamodb:GetItem'],
      resources: [snapshots.tableArn],
    }));

    const api = importPlatformApi(this, 'Api');
    addApiRoute(this, 'StandingsRoute', { api, routeKey: 'GET /api/standings', handler: fn });
    addApiRoute(this, 'TeamRoute', { api, routeKey: 'GET /api/teams/{team}', handler: fn });

    // ---- the DynamoDB exercise: a games table with no secondary index on purpose
    const games = new dynamodb.Table(this, 'Games', {
      tableName: GAMES_TABLE,
      partitionKey: { name: 'game_id', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---- wiring for later labs (contract table) and for Session-Proxy (lab07/…)
    publishParam(this, PlatformParam.LEAGUE_CLUSTER_ID, cluster.clusterIdentifier);
    publishParam(this, PlatformParam.LEAGUE_CLUSTER_ARN, cluster.clusterArn);
    publishParam(this, PlatformParam.LEAGUE_SECRET_ARN, secretArn);
    publishParam(this, PlatformParam.LEAGUE_SECURITY_GROUP_ID, dbSg.securityGroupId);
    publishParam(this, PlatformParam.LEAGUE_DATABASE, LEAGUE_DATABASE);
    publishParam(this, 'lab07/cluster-endpoint', cluster.clusterEndpoint.hostname);
    publishParam(this, 'lab07/reader-endpoint', cluster.clusterReadEndpoint.hostname);

    const apiUrl = readParam(this, PlatformParam.API_URL);
    new cdk.CfnOutput(this, 'ClusterId', { value: cluster.clusterIdentifier });
    new cdk.CfnOutput(this, 'ClusterArn', { value: cluster.clusterArn });
    new cdk.CfnOutput(this, 'SecretArn', { value: secretArn });
    new cdk.CfnOutput(this, 'ClusterEndpoint', { value: cluster.clusterEndpoint.hostname });
    new cdk.CfnOutput(this, 'ReaderEndpoint', { value: cluster.clusterReadEndpoint.hostname });
    new cdk.CfnOutput(this, 'GamesTable', { value: games.tableName });
    new cdk.CfnOutput(this, 'SnapshotTable', { value: snapshots.tableName });
    new cdk.CfnOutput(this, 'StandingsFunction', { value: fn.functionName });
    new cdk.CfnOutput(this, 'StandingsUrl', { value: `${apiUrl}/api/standings` });
  }
}
