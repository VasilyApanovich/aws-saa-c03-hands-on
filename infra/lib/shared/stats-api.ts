import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as ec2 from 'aws-cdk-lib/aws-ec2';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as s3assets from 'aws-cdk-lib/aws-s3-assets';
import { Construct } from 'constructs';
import { SRC_ROOT } from './lab-stack';

/** Where the service lives on an instance, and its systemd unit name. */
export const STATS_API_DIR = '/opt/courtside/stats_api';
export const STATS_API_SERVICE = 'courtside-stats';

/**
 * `src/stats_api/` zipped as an S3 asset. At deploy time CDK uploads the zip to
 * the bootstrap bucket; instances download it in their user data.
 * Create one per stack and share it between launch templates.
 */
export class StatsApiCode extends s3assets.Asset {
  constructor(scope: Construct, id: string) {
    super(scope, id, {
      path: path.join(SRC_ROOT, 'stats_api'),
      exclude: ['__pycache__', '*.pyc', '.pytest_cache'],
    });
  }
}

export interface StatsApiUserDataOptions {
  /** Port the server listens on. Default 8080. Ports below 1024 work too. */
  readonly port?: number;
  /** Label returned by `/whoami`, e.g. `'ec2'`. Default `'ec2'`. */
  readonly compute?: string;
  /** DynamoDB table for `/scores/<game_id>`. Omit to keep scores in memory. */
  readonly scoresTable?: string;
  /** Simulated CPU work per request, in ms. Default: the server's own default. */
  readonly workMs?: number;
  /** Seconds the server sleeps before it starts listening (slow-boot experiments). */
  readonly startupDelayS?: number;
  /** When true, `/health` also checks the scores table. */
  readonly healthDeep?: boolean;
  /** Any further environment variables for the service. */
  readonly extraEnv?: Record<string, string>;
}

/**
 * User data for Amazon Linux 2023 that runs the stats API as the systemd service
 * `courtside-stats` from /opt/courtside/stats_api.
 *
 * What the instance needs to reach: S3 (the code zip, and AL2023's package
 * repositories, which are S3 buckets). A NAT gateway or an S3 gateway endpoint
 * both do. PyPI is never used.
 *
 * boto3: AL2023 packages it as `python3-boto3` in its own repository. AL2023
 * serves that repository from a Regional S3 bucket
 * (al2023-repos-<region>-de612dc2) through a Region-specific mirror list, so
 * `dnf install` works through an S3 gateway endpoint with no internet route
 * (AWS re:Post, "ec2-troubleshoot-yum-errors-al1-al2"). A custom endpoint
 * policy must allow s3:GetObject on that bucket. Not verified by deploying.
 * If the install fails and no `scoresTable` is set, the service still starts
 * (it needs only the standard library then); with a table, boot stops.
 *
 *   const code = new StatsApiCode(this, 'StatsApiCode');
 *   const role = statsApiInstanceRole(this, 'InstanceRole', code);
 *   new ec2.LaunchTemplate(this, 'Lt', { userData: statsApiUserData(code, { port: 8080 }), role, … });
 */
export function statsApiUserData(code: StatsApiCode, opts: StatsApiUserDataOptions = {}): ec2.UserData {
  const env: Record<string, string> = {
    PORT: String(opts.port ?? 8080),
    COMPUTE: opts.compute ?? 'ec2',
    ...(opts.scoresTable !== undefined ? { SCORES_TABLE: opts.scoresTable } : {}),
    ...(opts.workMs !== undefined ? { WORK_MS: String(opts.workMs) } : {}),
    ...(opts.startupDelayS !== undefined ? { STARTUP_DELAY_S: String(opts.startupDelayS) } : {}),
    ...(opts.healthDeep ? { HEALTH_DEEP: '1' } : {}),
    ...(opts.extraEnv ?? {}),
  };
  const zip = '/tmp/stats_api.zip';
  const boto3 = opts.scoresTable !== undefined
    ? 'dnf install -y python3-boto3'
    : 'dnf install -y python3-boto3 || echo "python3-boto3 not installed; continuing without it"';

  const ud = ec2.UserData.forLinux();
  ud.addCommands('set -euxo pipefail', boto3);
  // The AWS CLI is preinstalled on AL2023; --region keeps it on the Regional S3
  // endpoint, which an S3 gateway endpoint serves.
  ud.addS3DownloadCommand({
    bucket: code.bucket,
    bucketKey: code.s3ObjectKey,
    localFile: zip,
    region: cdk.Stack.of(code).region,
  });
  ud.addCommands(
    `rm -rf ${STATS_API_DIR} && mkdir -p ${STATS_API_DIR}`,
    // python3 is part of AL2023 (dnf needs it); its zipfile module avoids depending on unzip.
    `python3 -m zipfile -e ${zip} ${STATS_API_DIR}`,
    `cat > /etc/systemd/system/${STATS_API_SERVICE}.service <<'UNIT'`,
    '[Unit]',
    'Description=Courtside stats API',
    'After=network-online.target',
    'Wants=network-online.target',
    '',
    '[Service]',
    `WorkingDirectory=${STATS_API_DIR}`,
    'ExecStart=/usr/bin/python3 server.py',
    ...Object.entries(env).map(([k, v]) => `Environment="${k}=${v}"`),
    // A throwaway unprivileged user per run; the capability allows ports below 1024.
    'DynamicUser=yes',
    'AmbientCapabilities=CAP_NET_BIND_SERVICE',
    'Restart=always',
    'RestartSec=2',
    '',
    '[Install]',
    'WantedBy=multi-user.target',
    'UNIT',
    'systemctl daemon-reload',
    `systemctl enable --now ${STATS_API_SERVICE}`,
  );
  return ud;
}

/**
 * Instance role for a stats API instance: `AmazonSSMManagedInstanceCore`
 * (Session Manager and Run Command) plus read access to the code zip.
 * Grant table access yourself, e.g. `table.grantReadWriteData(role)`.
 */
export function statsApiInstanceRole(scope: Construct, id: string, code: StatsApiCode): iam.Role {
  const role = new iam.Role(scope, id, {
    assumedBy: new iam.ServicePrincipal('ec2.amazonaws.com'),
    description: 'Courtside stats API instance: Session Manager and the code asset.',
    managedPolicies: [iam.ManagedPolicy.fromAwsManagedPolicyName('AmazonSSMManagedInstanceCore')],
  });
  code.grantRead(role);
  return role;
}
