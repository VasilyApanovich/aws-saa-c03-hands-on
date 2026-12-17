import * as iam from 'aws-cdk-lib/aws-iam';
import { Construct } from 'constructs';
import { labRole, trustThisAccount } from '../shared/lab-role';
import { Json, PolicyFiles } from '../shared/policy-files';

export interface HeistProps {
  readonly accountId: string;
  readonly policies: PolicyFiles;
  readonly useSolutions: boolean;
}

/**
 * The heist: six deliberately flawed setups, one per IAM mechanism.
 * A rival scout from the Comets uses each one to read the Falcons' playbook.
 * You fix them one at a time in infra/policies/lab01/heist/ (and, for level 5,
 * in this file), redeploy, and let `python tools/referee.py heist <n>` try again.
 *
 * Every role here can be assumed by an administrator of the sandbox account.
 * That is how the referee script plays each character.
 */
export class Heist extends Construct {
  /** Extra statements the vault's bucket policy must include (level 2). */
  public readonly bucketPolicyStatements: Json[];
  /** Roles named as principals in those statements; the bucket policy must be created after them. */
  public readonly bucketPolicyPrincipals: iam.CfnRole[];

  constructor(scope: Construct, id: string, props: HeistProps) {
    super(scope, id);
    const { accountId, policies, useSolutions } = props;
    const operatorTrust = trustThisAccount(accountId);

    // ----- Level 1: a Resource wildcard that is too wide (fix: the identity-based policy) -----
    labRole(this, 'L1Scout', {
      name: 'heist-l1-scout',
      description: 'Heist level 1: Comets scout whose identity-based policy reaches too far.',
      trust: operatorTrust,
      permissions: { 'read-playbooks': policies.document('heist/l1-scout.permissions.json') },
      tags: { team: 'comets' },
    });

    // ----- Level 2: the bucket policy lets someone in (fix: the resource-based policy) -----
    // This scout has no permissions policy at all. Whatever it can do, the bucket policy gave it.
    const l2Scout = labRole(this, 'L2Scout', {
      name: 'heist-l2-scout',
      description: 'Heist level 2: Comets scout with no S3 permissions of its own.',
      trust: operatorTrust,
      tags: { team: 'comets' },
    });
    this.bucketPolicyStatements = policies.statements('heist/l2-bucket-policy-statements.json');
    this.bucketPolicyPrincipals = [l2Scout];

    // ----- Level 3: anyone may put on the coach's jersey (fix: the trust policy) -----
    const broadAssumeRole = policies.document('heist/l3-assume-any-role.permissions.json');
    labRole(this, 'L3Scout', {
      name: 'heist-l3-scout',
      description: 'Heist level 3: Comets scout allowed to call sts:AssumeRole on anything.',
      trust: operatorTrust,
      permissions: { 'assume-roles': broadAssumeRole },
      tags: { team: 'comets' },
    });
    labRole(this, 'L3FalconsStaff', {
      name: 'heist-l3-falcons-staff',
      description: 'Heist level 3: a genuine Falcons staff member, who must still be able to become the coach.',
      trust: operatorTrust,
      permissions: { 'assume-roles': broadAssumeRole },
      tags: { team: 'falcons' },
    });
    labRole(this, 'L3FalconsCoach', {
      name: 'heist-l3-falcons-coach',
      description: 'Heist level 3: the Falcons coach role. Its trust policy decides who may wear the jersey.',
      trust: policies.document('heist/l3-falcons-coach.trust.json'),
      permissions: { 'read-falcons-playbooks': policies.document('heist/l3-falcons-coach.permissions.json') },
      tags: { team: 'falcons' },
    });

    // ----- Level 4: a forged session tag (fix: conditions on sts:TagSession in the trust policy) -----
    const l4Scout = labRole(this, 'L4Scout', {
      name: 'heist-l4-scout',
      description: 'Heist level 4: Comets scout who may assume the scouting-access role and tag the session.',
      trust: operatorTrust,
      permissions: { 'assume-scouting-access': policies.document('heist/l4-scout.permissions.json') },
      tags: { team: 'comets' },
    });
    const l4Access = labRole(this, 'L4ScoutingAccess', {
      name: 'heist-l4-scouting-access',
      description: 'Heist level 4: tag-scoped access role. The session tag "team" decides which prefix it can read.',
      trust: policies.document('heist/l4-scouting-access.trust.json'),
      permissions: { 'read-own-team': policies.document('heist/l4-scouting-access.permissions.json') },
    });
    // IAM rejects a trust policy that names a role which does not exist yet.
    l4Access.addResourceDependency(l4Scout);

    // ----- Level 5: a role that can rewrite its own policy (fix: a permissions boundary) -----
    const boundary = new iam.CfnManagedPolicy(this, 'L5Boundary', {
      managedPolicyName: 'heist-l5-dev-boundary',
      description: 'Heist level 5: the ceiling for junior developers. Grants nothing by itself.',
      policyDocument: policies.document('heist/l5-boundary.json'),
    });

    // LEVEL 5: change `false` to `true` to attach the boundary to the junior developer's role.
    const attachBoundaryToJuniorDev = false;

    labRole(this, 'L5JuniorDev', {
      name: 'heist-l5-junior-dev',
      description: 'Heist level 5: Comets junior developer who may edit the inline policies of this very role.',
      trust: operatorTrust,
      permissions: { 'junior-dev': policies.document('heist/l5-junior-dev.permissions.json') },
      boundaryArn: attachBoundaryToJuniorDev || useSolutions ? boundary.ref : undefined,
      tags: { team: 'comets' },
    });

    // ----- Level 6: a compromised administrator (fix: an SCP, applied from the management account) -----
    // Nothing inside this account can stop AdministratorAccess. The fix lives in org/lab01/.
    labRole(this, 'L6Insider', {
      name: 'vault-insider-admin',
      description: 'Heist level 6: an administrator of this account whose credentials were stolen.',
      trust: operatorTrust,
      managedPolicyArns: ['arn:aws:iam::aws:policy/AdministratorAccess'],
    });
  }
}
