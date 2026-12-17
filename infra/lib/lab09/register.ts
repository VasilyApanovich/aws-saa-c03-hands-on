import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { DetectorsStack } from './detectors-stack';
import { ScoutingStack } from './scouting-stack';
import { WafStack } from './waf-stack';

/**
 * Lab 9 has no `-c fault=` variants. Its two core breaks are the starter files:
 * - infra/policies/lab09/scouting-key-policy.json is an empty list, so the key
 *   policy does not let the management account decrypt, while the bucket policy
 *   already lets it read (Part 2);
 * - infra/policies/lab09/waf-rules.json is an empty list, so the web ACL lets the
 *   noisy client through until the learner writes a rate-based rule (Part 4).
 */
export const faults = [] as const;

export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new ScoutingStack(app, 'Courtside-Scouting', { ctx });
  new WafStack(app, 'Session-Waf', { ctx });
  new DetectorsStack(app, 'Session-Detectors', { ctx });
}
