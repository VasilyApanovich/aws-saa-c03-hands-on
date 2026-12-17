import * as cdk from 'aws-cdk-lib';
import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { Json } from './policy-files';

export interface LabRoleProps {
  /** Fixed role name, so lab scripts can build the ARN without looking it up. */
  readonly name: string;
  readonly description: string;
  /** The trust policy: who may assume this role. */
  readonly trust: Json;
  /** Inline permissions policies, keyed by policy name: what a session of this role may do. */
  readonly permissions?: Record<string, Json>;
  readonly managedPolicyArns?: string[];
  /** ARN of a managed policy to use as the permissions boundary. */
  readonly boundaryArn?: string;
  /** Tags on the role. They become principal tags on every session of it. */
  readonly tags?: Record<string, string>;
}

/**
 * Creates a role with the low-level CfnRole construct on purpose.
 *
 * The high-level iam.Role would build the trust policy from an `assumedBy`
 * principal and attach permissions through grant helpers. CfnRole maps one to
 * one onto the AWS::IAM::Role resource, so the two policies you write are the
 * two policies IAM stores: nothing added, nothing hidden.
 */
export function labRole(scope: Construct, id: string, props: LabRoleProps): iam.CfnRole {
  const role = new iam.CfnRole(scope, id, {
    roleName: props.name,
    description: props.description,
    assumeRolePolicyDocument: props.trust,
    policies: Object.entries(props.permissions ?? {}).map(([policyName, policyDocument]) => ({
      policyName,
      policyDocument,
    })),
    managedPolicyArns: props.managedPolicyArns,
    permissionsBoundary: props.boundaryArn,
  });
  for (const [key, value] of Object.entries(props.tags ?? {})) {
    cdk.Tags.of(role).add(key, value);
  }
  return role;
}

/**
 * Trust policy that names the account itself. It does not let everyone in the
 * account assume the role: it delegates the decision to the account's IAM
 * policies, so a principal also needs sts:AssumeRole on this role in its own
 * identity policy. Your administrator session has that, which is how the
 * referee script steps into the lab's roles.
 */
export function trustThisAccount(accountId: string): Json {
  return {
    Version: '2012-10-17',
    Statement: [
      {
        Sid: 'PrincipalsInThisAccountWithAssumeRolePermission',
        Effect: 'Allow',
        Principal: { AWS: `arn:aws:iam::${accountId}:root` },
        Action: 'sts:AssumeRole',
      },
    ],
  };
}
