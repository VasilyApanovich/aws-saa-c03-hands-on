import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { PlaybookVaultStack } from './playbook-vault-stack';

/** Lab 1 has no `-c fault=` variants: its breaks are the heist levels. */
export const faults = [] as const;

/**
 * Courtside-Vault is a platform stack: deployed in Lab 1 and left running for good
 * (IAM, S3, DynamoDB on demand and one Lambda function cost nothing while idle).
 * LabStack tags it project=courtside, lab=lab01, billing=always-on.
 */
export function register(app: cdk.App, ctx: LabContext): void {
  new PlaybookVaultStack(app, 'Courtside-Vault', { ctx });
}
