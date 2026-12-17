import * as cdk from 'aws-cdk-lib';
import * as athena from 'aws-cdk-lib/aws-athena';
import * as glue from 'aws-cdk-lib/aws-glue';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as firehose from 'aws-cdk-lib/aws-kinesisfirehose';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import * as sns from 'aws-cdk-lib/aws-sns';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { LabStack, labFunction } from '../shared/lab-stack';
import { PlatformParam, addApiRoute, importPlatformApi, publishParam, readParam } from '../shared/platform';
import { PolicyFiles } from '../shared/policy-files';
import { LAB11, SHOT_COLUMNS } from './names';

export interface LakeStackProps {
  readonly ctx: LabContext;
}

/**
 * Courtside-Lake (platform, stays): the shot-chart data lake.
 *
 *   tools/lab05.py play ─▶ SNS courtside-plays ─(filter: type = shot, raw delivery, role)─┐
 *   tools/lab11.py shoot ─────────────────────────────── PutRecordBatch ──────────────────┤
 *                                                                                         ▼
 *        Firehose courtside-shots: jq reads the game date (.timestamp[0:10]) → dt   (dynamic partitioning)
 *                                  JSON → Parquet with the schema of courtside_lake.shots (format conversion)
 *            ├─▶ s3://lake/lake/shots/parquet/dt=YYYY-MM-DD/   (table shots, partition projection on dt)
 *            ├─▶ s3://lake/lake/shots/json/YYYY/MM/dd/HH/       (source backup; table shots_raw)
 *            └─▶ s3://lake/lake/errors/…                         (records it could not convert)
 *   Athena workgroup courtside-lake (scan limit, results under athena-results/, expired after a day)
 *   Glue crawler courtside-lake-crawler (on demand) → database courtside_lake_crawled
 *   GET /api/shots/zones ─▶ λ ─▶ s3://lake/published/shot-zones.json (written by tools/lab11.py publish)
 *
 * Nothing here bills while idle: Firehose bills per GB ingested and converted, the Data
 * Catalog's first million objects and requests a month are free, the crawler bills only
 * while it runs, Athena only per byte scanned, S3 and Lambda per use.
 *
 * Fault `no-glue-access`: the Firehose role is deployed without the statements in
 * infra/policies/lab11/firehose-glue.json, so it cannot read the schema it converts with.
 */
export class LakeStack extends LabStack {
  constructor(scope: Construct, id: string, props: LakeStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab11',
      kind: 'platform',
      description: 'Courtside lab 11: the shot-chart data lake (Firehose to Parquet on S3, Glue, Athena).',
    });
    const account = this.ctx.lab.sandboxAccountId;
    const region = this.region;

    // ---------- The lake bucket ----------
    const bucket = new s3.Bucket(this, 'Lake', {
      bucketName: `courtside-lake-${account}-${region}`,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      enforceSSL: true,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
      lifecycleRules: [
        // Every Athena query writes its result here; nobody needs them after a day.
        { id: 'expire-query-results', prefix: LAB11.resultsPrefix, expiration: cdk.Duration.days(1) },
        { id: 'expire-error-records', prefix: LAB11.errorPrefix, expiration: cdk.Duration.days(14) },
        { id: 'abort-incomplete-uploads', abortIncompleteMultipartUploadAfter: cdk.Duration.days(1) },
      ],
    });

    // ---------- The catalog: one database, two tables, written by hand ----------
    const database = new glue.CfnDatabase(this, 'Database', {
      catalogId: account,
      databaseInput: { name: LAB11.database, description: 'Courtside shot-chart lake (Lab 11).' },
    });
    const crawledDatabase = new glue.CfnDatabase(this, 'CrawledDatabase', {
      catalogId: account,
      databaseInput: { name: LAB11.crawledDatabase, description: 'Tables the Lab 11 crawler infers. Nothing else writes here.' },
    });
    const columns = SHOT_COLUMNS.map((c) => ({ name: c.name, type: c.type, comment: c.comment }));
    const parquetLocation = `s3://${bucket.bucketName}/${LAB11.parquetPrefix}`;

    const shotsTable = new glue.CfnTable(this, 'ShotsTable', {
      catalogId: account,
      databaseName: LAB11.database,
      tableInput: {
        name: LAB11.shotsTable,
        description: 'Shots as Parquet, one folder per game date. Partition projection: no partitions to register.',
        tableType: 'EXTERNAL_TABLE',
        partitionKeys: [{ name: 'dt', type: 'string', comment: 'game date, YYYY-MM-DD' }],
        parameters: {
          classification: 'parquet',
          EXTERNAL: 'TRUE',
          // Partition projection: Athena computes the partitions from these rules
          // instead of reading them from the catalog, so a new day is queryable at once.
          'projection.enabled': 'true',
          'projection.dt.type': 'date',
          'projection.dt.format': 'yyyy-MM-dd',
          'projection.dt.range': LAB11.projectionRange,
          'projection.dt.interval': '1',
          'projection.dt.interval.unit': 'DAYS',
          'storage.location.template': `${parquetLocation}dt=\${dt}/`,
        },
        storageDescriptor: {
          columns,
          location: parquetLocation,
          inputFormat: 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat',
          outputFormat: 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat',
          serdeInfo: { serializationLibrary: 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe' },
        },
      },
    });
    shotsTable.addDependency(database);

    const rawTable = new glue.CfnTable(this, 'RawTable', {
      catalogId: account,
      databaseName: LAB11.database,
      tableInput: {
        name: LAB11.rawTable,
        description: 'The same shots as JSON lines, exactly as Firehose received them. Not partitioned.',
        tableType: 'EXTERNAL_TABLE',
        parameters: { classification: 'json', EXTERNAL: 'TRUE' },
        storageDescriptor: {
          columns,
          location: `s3://${bucket.bucketName}/${LAB11.jsonPrefix}`,
          inputFormat: 'org.apache.hadoop.mapred.TextInputFormat',
          outputFormat: 'org.apache.hadoop.hive.ql.io.HiveIgnoreKeyTextOutputFormat',
          serdeInfo: {
            serializationLibrary: 'org.openx.data.jsonserde.JsonSerDe',
            parameters: { 'ignore.malformed.json': 'true' },
          },
        },
      },
    });
    rawTable.addDependency(database);

    // ---------- Firehose's role: S3 and logs here, the schema read from the policy file ----------
    const logGroup = new logs.LogGroup(this, 'StreamLogs', {
      logGroupName: LAB11.streamLogGroup,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });
    new logs.LogStream(this, 'DestinationDelivery', { logGroup, logStreamName: 'DestinationDelivery', removalPolicy: cdk.RemovalPolicy.DESTROY });
    new logs.LogStream(this, 'BackupDelivery', { logGroup, logStreamName: 'BackupDelivery', removalPolicy: cdk.RemovalPolicy.DESTROY });

    const firehoseRole = new iam.Role(this, 'FirehoseRole', {
      roleName: LAB11.firehoseRole,
      description: 'Courtside Lab 11: what the shots Firehose stream may do.',
      // Firehose passes the stream owner's account id as the external id (the trust
      // policy the Firehose developer guide documents), which stops another account's
      // stream from using this role.
      assumedBy: new iam.ServicePrincipal('firehose.amazonaws.com', {
        conditions: { StringEquals: { 'sts:ExternalId': account } },
      }),
    });
    firehoseRole.addToPolicy(new iam.PolicyStatement({
      sid: 'WriteTheLake',
      actions: ['s3:AbortMultipartUpload', 's3:GetBucketLocation', 's3:GetObject', 's3:ListBucket',
        's3:ListBucketMultipartUploads', 's3:PutObject'],
      resources: [bucket.bucketArn, `${bucket.bucketArn}/lake/*`],
    }));
    firehoseRole.addToPolicy(new iam.PolicyStatement({
      sid: 'WriteErrorLogs',
      actions: ['logs:PutLogEvents'],
      // A log group's ARN ends in ":*", which also covers its log streams.
      resources: [logGroup.logGroupArn],
    }));
    const policies = new PolicyFiles('lab11', {
      REGION: region,
      ACCOUNT: account,
      DATABASE: LAB11.database,
      TABLE: LAB11.shotsTable,
    }, this.ctx.useSolutions);
    if (!this.ctx.hasFault('no-glue-access')) {
      for (const statement of policies.statements('firehose-glue.json')) {
        firehoseRole.addToPolicy(iam.PolicyStatement.fromJson(statement));
      }
    }
    const firehosePolicy = firehoseRole.node.tryFindChild('DefaultPolicy') as iam.Policy;

    // ---------- The stream ----------
    const stream = new firehose.CfnDeliveryStream(this, 'Stream', {
      deliveryStreamName: LAB11.stream,
      deliveryStreamType: 'DirectPut',
      extendedS3DestinationConfiguration: {
        bucketArn: bucket.bucketArn,
        roleArn: firehoseRole.roleArn,
        // dt comes from each record (dynamic partitioning), not from the arrival time.
        prefix: `${LAB11.parquetPrefix}dt=!{partitionKeyFromQuery:dt}/`,
        errorOutputPrefix: `${LAB11.errorPrefix}!{firehose:error-output-type}/!{timestamp:yyyy/MM/dd}/`,
        bufferingHints: { sizeInMBs: LAB11.bufferMiB, intervalInSeconds: LAB11.bufferSeconds },
        // Parquet compresses its own column chunks (Snappy below); the file itself must be uncompressed.
        compressionFormat: 'UNCOMPRESSED',
        dynamicPartitioningConfiguration: { enabled: true, retryOptions: { durationInSeconds: 300 } },
        processingConfiguration: {
          enabled: true,
          processors: [{
            type: 'MetadataExtraction',
            parameters: [
              { parameterName: 'MetadataExtractionQuery', parameterValue: '{dt: .timestamp[0:10]}' },
              { parameterName: 'JsonParsingEngine', parameterValue: 'JQ-1.6' },
            ],
          }],
        },
        dataFormatConversionConfiguration: {
          enabled: true,
          inputFormatConfiguration: { deserializer: { openXJsonSerDe: {} } },
          outputFormatConfiguration: { serializer: { parquetSerDe: { compression: 'SNAPPY' } } },
          schemaConfiguration: {
            catalogId: account,
            databaseName: LAB11.database,
            tableName: LAB11.shotsTable,
            region,
            roleArn: firehoseRole.roleArn,
            versionId: 'LATEST',
          },
        },
        // The raw copy: every source record, before conversion, under the second prefix.
        s3BackupMode: 'Enabled',
        s3BackupConfiguration: {
          bucketArn: bucket.bucketArn,
          roleArn: firehoseRole.roleArn,
          prefix: LAB11.jsonPrefix,
          errorOutputPrefix: `${LAB11.errorPrefix}backup/`,
          bufferingHints: { sizeInMBs: 5, intervalInSeconds: LAB11.bufferSeconds },
          compressionFormat: 'UNCOMPRESSED',
          cloudWatchLoggingOptions: { enabled: true, logGroupName: logGroup.logGroupName, logStreamName: 'BackupDelivery' },
        },
        cloudWatchLoggingOptions: { enabled: true, logGroupName: logGroup.logGroupName, logStreamName: 'DestinationDelivery' },
      },
    });
    stream.addDependency(shotsTable);
    if (firehosePolicy) {
      stream.node.addDependency(firehosePolicy);
    }

    // ---------- Shots from the play-by-play topic (Lab 5) into the stream ----------
    const snsRole = new iam.Role(this, 'SnsToFirehoseRole', {
      roleName: LAB11.snsRole,
      description: 'Courtside Lab 11: lets SNS put play-by-play messages into the shots stream.',
      // The trust policy the SNS developer guide documents for Firehose subscriptions: the
      // service principal alone. Whoever creates a subscription naming this role needs
      // iam:PassRole on it, which is what keeps other accounts out.
      assumedBy: new iam.ServicePrincipal('sns.amazonaws.com'),
    });
    snsRole.addToPolicy(new iam.PolicyStatement({
      sid: 'PutIntoTheShotsStream',
      actions: ['firehose:DescribeDeliveryStream', 'firehose:ListTagsForDeliveryStream', 'firehose:PutRecord', 'firehose:PutRecordBatch'],
      resources: [stream.attrArn],
    }));
    snsRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ListStreams',
      actions: ['firehose:ListDeliveryStreams'],
      resources: ['*'],
    }));
    const topic = sns.Topic.fromTopicArn(this, 'PlaysTopic', readParam(this, PlatformParam.PLAYS_TOPIC_ARN));
    const subscription = new sns.Subscription(this, 'ShotsSubscription', {
      topic,
      protocol: sns.SubscriptionProtocol.FIREHOSE,
      endpoint: stream.attrArn,
      subscriptionRoleArn: snsRole.roleArn,
      rawMessageDelivery: true,
      filterPolicy: { type: sns.SubscriptionFilter.stringFilter({ allowlist: ['shot'] }) },
    });
    const snsPolicy = snsRole.node.tryFindChild('DefaultPolicy') as iam.Policy;
    if (snsPolicy) {
      subscription.node.addDependency(snsPolicy);
    }

    // ---------- The crawler: on demand only (no schedule), into its own database ----------
    const crawlerRole = new iam.Role(this, 'CrawlerRole', {
      roleName: LAB11.crawlerRole,
      description: 'Courtside Lab 11: the on-demand Glue crawler.',
      assumedBy: new iam.ServicePrincipal('glue.amazonaws.com'),
      managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('service-role/AWSGlueServiceRole')],
    });
    crawlerRole.addToPolicy(new iam.PolicyStatement({
      sid: 'ReadTheShots',
      actions: ['s3:GetObject', 's3:ListBucket'],
      resources: [bucket.bucketArn, `${bucket.bucketArn}/lake/shots/*`],
    }));
    const crawler = new glue.CfnCrawler(this, 'Crawler', {
      name: LAB11.crawler,
      role: crawlerRole.roleArn,
      databaseName: LAB11.crawledDatabase,
      tablePrefix: 'crawled_',
      description: 'Lab 11: infers tables from both shot prefixes. Run on demand: python tools/lab11.py crawl',
      targets: {
        s3Targets: [
          { path: `s3://${bucket.bucketName}/${LAB11.parquetPrefix}` },
          { path: `s3://${bucket.bucketName}/${LAB11.jsonPrefix}` },
        ],
      },
      schemaChangePolicy: { updateBehavior: 'UPDATE_IN_DATABASE', deleteBehavior: 'LOG' },
      recrawlPolicy: { recrawlBehavior: 'CRAWL_EVERYTHING' },
    });
    crawler.addDependency(crawledDatabase);

    // ---------- Athena: a workgroup that caps what one query may scan ----------
    const workgroup = new athena.CfnWorkGroup(this, 'Workgroup', {
      name: LAB11.workgroup,
      description: 'Courtside lake queries. Enforced settings: results location and a per-query scan limit.',
      state: 'ENABLED',
      recursiveDeleteOption: true,
      workGroupConfiguration: {
        enforceWorkGroupConfiguration: true,
        publishCloudWatchMetricsEnabled: false,
        bytesScannedCutoffPerQuery: LAB11.scanLimitBytes,
        engineVersion: { selectedEngineVersion: 'AUTO' },
        resultConfiguration: {
          outputLocation: `s3://${bucket.bucketName}/${LAB11.resultsPrefix}`,
          encryptionConfiguration: { encryptionOption: 'SSE_S3' },
        },
      },
    });

    // ---------- GET /api/shots/zones: reads the stored result, never runs a query ----------
    const fn = labFunction(this, 'ZonesFunction', {
      source: 'lab11/shot_zones',
      handler: 'handler.handler',
      functionName: LAB11.zonesFunction,
      description: 'Courtside: GET /api/shots/zones from the stored zone result (never queries Athena).',
      memorySize: 256,
      timeout: cdk.Duration.seconds(5),
      environment: { LAKE_BUCKET: bucket.bucketName, SNAPSHOT_KEY: LAB11.snapshotKey },
    });
    fn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'ReadTheStoredResult',
      actions: ['s3:GetObject'],
      resources: [`${bucket.bucketArn}/${LAB11.snapshotKey}`],
    }));
    // Without ListBucket, S3 answers a missing key with 403; with it, 404 (NoSuchKey), which
    // the handler turns into "no-snapshot". No s3:prefix condition: that key exists only on
    // list requests, so S3's ListBucket check behind a GetObject would not match it.
    fn.addToRolePolicy(new iam.PolicyStatement({
      sid: 'TellMissingFromDenied',
      actions: ['s3:ListBucket'],
      resources: [bucket.bucketArn],
    }));
    const api = importPlatformApi(this, 'Api');
    addApiRoute(this, 'ZonesRoute', { api, routeKey: 'GET /api/shots/zones', handler: fn });

    // ---------- Wiring ----------
    publishParam(this, PlatformParam.LAKE_BUCKET, bucket.bucketName);
    publishParam(this, PlatformParam.LAKE_DATABASE, LAB11.database);
    publishParam(this, PlatformParam.LAKE_WORKGROUP, workgroup.name);

    const apiUrl = readParam(this, PlatformParam.API_URL);
    new cdk.CfnOutput(this, 'LakeBucket', { value: bucket.bucketName });
    new cdk.CfnOutput(this, 'StreamName', { value: stream.ref });
    new cdk.CfnOutput(this, 'StreamArn', { value: stream.attrArn });
    new cdk.CfnOutput(this, 'DatabaseName', { value: LAB11.database });
    new cdk.CfnOutput(this, 'CrawledDatabaseName', { value: LAB11.crawledDatabase });
    new cdk.CfnOutput(this, 'WorkgroupName', { value: workgroup.name });
    new cdk.CfnOutput(this, 'CrawlerName', { value: crawler.ref });
    new cdk.CfnOutput(this, 'FirehoseRoleName', { value: firehoseRole.roleName });
    new cdk.CfnOutput(this, 'StreamLogGroup', { value: logGroup.logGroupName });
    new cdk.CfnOutput(this, 'ZonesUrl', { value: `${apiUrl}/api/shots/zones` });
  }
}
