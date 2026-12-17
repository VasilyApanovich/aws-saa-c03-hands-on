import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as s3n from 'aws-cdk-lib/aws-s3-notifications';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { labRole } from '../shared/lab-role';
import { LabStack, labFunction } from '../shared/lab-stack';
import { PlatformParam, addApiRoute, importPlatformApi, publishParam, readParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { loadLifecycleRules } from './lifecycle';
import { CONTRACT_RETENTION_DAYS, FILM_PREFIX, lab06Names } from './names';

export interface FilmStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-Film (platform, us-west-2): the game-film archive.
 *
 *   lab06.py upload ──PUT film/<game>.film──▶ archive bucket (versioned, SSE-S3, lifecycle)
 *                                              │  event notification (film/ only)
 *                                              ▼
 *                         courtside-film-indexer ──▶ DynamoDB courtside-film-index
 *                                                         ▲
 *   browser ──GET /api/film── shared API ── courtside-film-api ┘
 *
 *   archive bucket ──Cross-Region Replication (film/, role courtside-film-replication)──▶
 *        courtside-film-replica-<account>-us-east-1 (Courtside-FilmReplica)
 *
 *   contracts bucket: Object Lock, default retention GOVERNANCE 1 day.
 *
 * What the learner writes:
 * - infra/policies/lab06/film-lifecycle.json: the lifecycle rules, in the S3 API's
 *   JSON (lifecycle.ts translates it; the rules live in the template so no deploy
 *   can silently drop them).
 * - infra/policies/lab06/replication-role.permissions.json: the replication
 *   role's permissions. The starter lacks the statement on the destination, so
 *   replication is accepted at configuration time and every object then fails.
 *
 * Teardown: the archive bucket empties itself on delete (autoDeleteObjects). The
 * contracts bucket cannot: its versions are locked, and CDK's auto-delete does
 * not send the governance bypass. `python tools/lab06.py cleanup` removes legal
 * holds and deletes every version with the bypass first; `courtside.py teardown`
 * runs it before `cdk destroy`.
 *
 * Idle cost: S3 storage of a few megabytes and an on-demand table of a few
 * items (cents a month). Lambda, the route and the roles cost nothing idle.
 */
export class FilmStack extends LabStack {
  constructor(scope: Construct, id: string, props: FilmStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab06',
      kind: 'platform',
      description: 'Courtside lab 06: the game-film archive, its indexer, GET /api/film, and the locked contracts bucket.',
    });
    const names = lab06Names(this.ctx.lab);
    const account = this.ctx.lab.sandboxAccountId;
    const policies = new PolicyFiles('lab06', {
      ACCOUNT: account,
      FILM_BUCKET: names.filmBucket,
      REPLICA_BUCKET: names.replicaBucket,
    }, this.ctx.useSolutions);

    // ---------- The archive ----------
    const film = new s3.Bucket(this, 'Film', {
      bucketName: names.filmBucket,
      versioned: true,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });
    const cfnFilm = film.node.defaultChild as s3.CfnBucket;
    // The learner's rules, from JSON in the S3 API dialect (see lifecycle.ts).
    cfnFilm.lifecycleConfiguration = { rules: loadLifecycleRules(this.ctx.useSolutions) };

    // ---------- Cross-Region Replication ----------
    const replicationRole = labRole(this, 'ReplicationRole', {
      name: names.replicationRole,
      description: 'Courtside film archive: what S3 may do when it replicates film to us-east-1.',
      trust: policies.document('replication-role.trust.json'),
      permissions: { replication: policies.document('replication-role.permissions.json') },
    });
    // Written at the L1 level on purpose: this is the replication configuration as
    // S3 stores it and the exam shows it. The destination is an ARN computed from
    // a fixed name, not a reference to the other stack (which lives in another Region).
    cfnFilm.replicationConfiguration = {
      role: replicationRole.attrArn,
      rules: [{
        id: 'film-to-us-east-1',
        status: 'Enabled',
        priority: 1,
        filter: { prefix: FILM_PREFIX },
        deleteMarkerReplication: { status: 'Disabled' },
        destination: { bucket: names.replicaBucketArn },
      }],
    };

    // A role for the Batch Replication stretch part: re-run replication for
    // objects whose status is FAILED (or that existed before replication was on).
    const batchRole = labRole(this, 'BatchReplicationRole', {
      name: names.batchReplicationRole,
      description: 'Courtside film archive: S3 Batch Operations role for Batch Replication (stretch).',
      trust: policies.document('batch-replication.trust.json'),
      permissions: { 'batch-replication': policies.document('batch-replication.permissions.json') },
    });

    // ---------- Contracts: Object Lock, governance mode ----------
    // Object Lock can only be switched on together with versioning, which CDK
    // turns on for us. No autoDeleteObjects: locked versions refuse its deletes.
    const contracts = new s3.Bucket(this, 'Contracts', {
      bucketName: names.contractsBucket,
      versioned: true,
      objectLockEnabled: true,
      objectLockDefaultRetention: s3.ObjectLockRetention.governance(cdk.Duration.days(CONTRACT_RETENTION_DAYS)),
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_ENFORCED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------- The index ----------
    const table = new dynamodb.Table(this, 'Index', {
      tableName: names.indexTable,
      partitionKey: { name: 'game_id', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const indexer = labFunction(this, 'Indexer', {
      source: 'lab06/indexer',
      handler: 'handler.handler',
      functionName: names.indexerFunction,
      description: 'Courtside: indexes film/ uploads and deletes into courtside-film-index.',
      memorySize: 256,
      timeout: cdk.Duration.seconds(30),
      environment: { FILM_TABLE: table.tableName, FILM_PREFIX },
    });
    // grantRead: s3:GetObject*, s3:GetBucket*, s3:List* on the bucket and its objects
    // (the indexer lists versions and reads metadata). grantReadWriteData: item reads and writes.
    film.grantRead(indexer);
    table.grantReadWriteData(indexer);
    // CDK writes the bucket's notification configuration (with a small custom
    // resource) and adds the resource-based policy that lets s3.amazonaws.com
    // invoke the function for this bucket only.
    const target = new s3n.LambdaDestination(indexer);
    film.addEventNotification(s3.EventType.OBJECT_CREATED, target, { prefix: FILM_PREFIX });
    film.addEventNotification(s3.EventType.OBJECT_REMOVED, target, { prefix: FILM_PREFIX });

    const apiFn = labFunction(this, 'FilmApi', {
      source: 'lab06/film_api',
      handler: 'handler.handler',
      functionName: names.apiFunction,
      description: 'Courtside: GET /api/film, the archive as the index table knows it.',
      memorySize: 256,
      timeout: cdk.Duration.seconds(10),
      environment: { FILM_TABLE: table.tableName },
    });
    table.grantReadData(apiFn);

    const api = importPlatformApi(this, 'Api');
    addApiRoute(this, 'FilmRoute', { api, routeKey: 'GET /api/film', handler: apiFn });

    // ---------- Wiring ----------
    publishParam(this, PlatformParam.FILM_BUCKET, film.bucketName);
    publishParam(this, PlatformParam.FILM_INDEX_TABLE, table.tableName);

    const apiUrl = readParam(this, PlatformParam.API_URL);
    new cdk.CfnOutput(this, 'FilmBucket', { value: film.bucketName });
    new cdk.CfnOutput(this, 'ContractsBucket', { value: contracts.bucketName });
    new cdk.CfnOutput(this, 'ReplicaBucket', { value: names.replicaBucket, description: 'In us-east-1 (Courtside-FilmReplica)' });
    new cdk.CfnOutput(this, 'IndexTable', { value: table.tableName });
    new cdk.CfnOutput(this, 'IndexerFunction', { value: indexer.functionName });
    new cdk.CfnOutput(this, 'ReplicationRoleName', { value: names.replicationRole });
    new cdk.CfnOutput(this, 'BatchReplicationRoleArn', { value: batchRole.attrArn });
    new cdk.CfnOutput(this, 'FilmUrl', { value: `${apiUrl}/api/film` });
  }
}
