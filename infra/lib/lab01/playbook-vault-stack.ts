import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as dynamodb from 'aws-cdk-lib/aws-dynamodb';
import * as iam from 'aws-cdk-lib/aws-iam';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import * as s3 from 'aws-cdk-lib/aws-s3';
import { Construct } from 'constructs';
import { LabContext } from '../shared/lab-context';
import { labRole, trustThisAccount } from '../shared/lab-role';
import { LabStack } from '../shared/lab-stack';
import { PolicyFiles } from '../shared/policy-files';
import { Heist } from './heist';

export interface PlaybookVaultStackProps {
  /** The lab context. `ctx.useSolutions` (`-c solutions=true`) deploys the worked answers
   *  from infra/policies/lab01-solutions/ instead of your own files. */
  readonly ctx: LabContext;
}

/**
 * Lab 01: the playbook vault.
 *
 *   caller ──invoke──▶ locker-room-door (Lambda, Python)
 *                          │ looks the badge up in the roster table
 *                          │ sts:AssumeRole on team-access, session tag team=<team>
 *                          ▼
 *                      temporary credentials ──▶ S3  teams/<team>/…
 *                                              ──▶ DynamoDB playbook-index, partition <team>
 *
 * Everything that decides access is a JSON file in infra/policies/lab01/.
 * This stack only wires those files to resources.
 *
 * A platform stack (Courtside-Vault): it stays deployed for good. It holds only
 * IAM roles and a managed policy, one S3 bucket, two on-demand DynamoDB tables,
 * one Lambda function and its log group, none of which bills while idle.
 */
export class PlaybookVaultStack extends LabStack {
  constructor(scope: Construct, id: string, props: PlaybookVaultStackProps) {
    super(scope, id, {
      ctx: props.ctx,
      labId: 'lab01',
      kind: 'platform',
      description: 'Courtside lab 01: the playbook vault (IAM, STS, tag-based access) and the heist.',
    });
    const lab = this.ctx.lab;
    const useSolutions = this.ctx.useSolutions;
    const account = lab.sandboxAccountId;

    const names = {
      vaultBucket: `playbook-vault-${account}-${lab.region}`,
      indexTable: 'playbook-index',
      rosterTable: 'locker-room-roster',
      doorFunction: 'locker-room-door',
      doorRole: 'locker-room-door-role',
      teamAccessRole: 'team-access',
      leagueOfficeRole: 'league-office',
      leagueAuditorRole: 'league-auditor',
    };

    const policies = new PolicyFiles('lab01', {
      ACCOUNT: account,
      REGION: lab.region,
      MGMT_ACCOUNT: lab.managementAccountId,
      EXTERNAL_ID: lab.auditorExternalId,
      VAULT_BUCKET: names.vaultBucket,
      INDEX_TABLE: names.indexTable,
      ROSTER_TABLE: names.rosterTable,
    }, useSolutions);

    // ---------- Data ----------
    const vault = new s3.Bucket(this, 'Vault', {
      bucketName: names.vaultBucket,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      encryption: s3.BucketEncryption.S3_MANAGED,
      // Lab settings: `cdk destroy` empties and removes the bucket. Never do this for real data.
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    new dynamodb.Table(this, 'PlaybookIndex', {
      tableName: names.indexTable,
      partitionKey: { name: 'team', type: dynamodb.AttributeType.STRING },
      sortKey: { name: 'playbook', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    new dynamodb.Table(this, 'Roster', {
      tableName: names.rosterTable,
      partitionKey: { name: 'badge', type: dynamodb.AttributeType.STRING },
      billingMode: dynamodb.BillingMode.PAY_PER_REQUEST,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    // ---------- Roles ----------
    // The Lambda function's execution role. Its trust policy names the Lambda
    // service, because it is Lambda that assumes this role on the function's behalf.
    const doorRole = labRole(this, 'DoorRole', {
      name: names.doorRole,
      description: 'Execution role of the locker-room-door function.',
      trust: {
        Version: '2012-10-17',
        Statement: [{
          Sid: 'LambdaServiceMayAssume',
          Effect: 'Allow',
          Principal: { Service: 'lambda.amazonaws.com' },
          Action: 'sts:AssumeRole',
        }],
      },
      permissions: { door: policies.document('door.permissions.json') },
    });

    // The role every team member ends up using. One role, one policy, any number of teams:
    // the session tag "team" decides which slice of the vault a session can reach.
    const teamAccess = labRole(this, 'TeamAccessRole', {
      name: names.teamAccessRole,
      description: 'Tag-scoped access to the playbook vault. Assumed only by the locker-room door.',
      trust: policies.document('team-access.trust.json'),
      permissions: { 'team-scoped-access': policies.document('team-access.permissions.json') },
    });
    // IAM rejects a trust policy that names a role which does not exist yet.
    teamAccess.addResourceDependency(doorRole);

    const leagueOffice = labRole(this, 'LeagueOfficeRole', {
      name: names.leagueOfficeRole,
      description: 'League office: reads every team\'s playbooks.',
      trust: trustThisAccount(account),
      permissions: { 'read-all-teams': policies.document('league-office.permissions.json') },
    });

    labRole(this, 'LeagueAuditorRole', {
      name: names.leagueAuditorRole,
      description: 'Read-only role for an auditor who signs in to a different AWS account.',
      trust: policies.document('league-auditor.trust.json'),
      permissions: { 'audit-read': policies.document('league-auditor.permissions.json') },
    });

    // ---------- The locker-room door ----------
    const doorLogs = new logs.LogGroup(this, 'DoorLogs', {
      logGroupName: `/aws/lambda/${names.doorFunction}`,
      retention: logs.RetentionDays.ONE_WEEK,
      removalPolicy: cdk.RemovalPolicy.DESTROY,
    });

    const lambdaSource = useSolutions ? 'locker_room_door_solution' : 'locker_room_door';
    const door = new lambda.Function(this, 'LockerRoomDoor', {
      functionName: names.doorFunction,
      description: 'Checks a badge against the roster and hands out team-scoped temporary credentials.',
      runtime: lambda.Runtime.PYTHON_3_13,
      architecture: lambda.Architecture.ARM_64,
      handler: 'handler.handler',
      code: lambda.Code.fromAsset(path.join(__dirname, '..', '..', '..', 'src', 'lambdas', lambdaSource)),
      // Imported as immutable so CDK cannot quietly add statements to it.
      role: iam.Role.fromRoleArn(this, 'DoorRoleRef', `arn:aws:iam::${account}:role/${names.doorRole}`, { mutable: false }),
      logGroup: doorLogs,
      timeout: cdk.Duration.seconds(10),
      memorySize: 256,
      environment: {
        ROSTER_TABLE: names.rosterTable,
        TEAM_ACCESS_ROLE_ARN: `arn:aws:iam::${account}:role/${names.teamAccessRole}`,
        VAULT_BUCKET: names.vaultBucket,
      },
    });
    door.node.addDependency(doorRole);

    // ---------- The heist (six flawed setups to find and fix) ----------
    const heist = new Heist(this, 'Heist', { accountId: account, policies, useSolutions });

    // ---------- Bucket policy ----------
    // One bucket has one bucket policy. It is assembled from your file plus the heist's statements.
    const bucketStatements = [
      ...policies.statements('vault-bucket-policy.json'),
      ...heist.bucketPolicyStatements,
    ];
    for (const statement of bucketStatements) {
      vault.addToResourcePolicy(iam.PolicyStatement.fromJson(statement));
    }
    // Principals named in a bucket policy must exist before the policy is saved.
    vault.policy?.node.addDependency(leagueOffice, ...heist.bucketPolicyPrincipals);

    // ---------- Outputs ----------
    new cdk.CfnOutput(this, 'VaultBucketName', { value: vault.bucketName });
    new cdk.CfnOutput(this, 'DoorFunctionName', { value: door.functionName });
    new cdk.CfnOutput(this, 'PolicySource', { value: useSolutions ? 'worked solutions' : 'your files' });
  }
}
