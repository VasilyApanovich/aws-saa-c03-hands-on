import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { DnsStack } from './dns-stack';
import { EdgeStack } from './edge-stack';

/**
 * Lab 8's faults (`-c fault=<name>`), both on Courtside-Edge:
 * - `api-long-ttl`: /api/* answers are cached for 10 minutes (Part 3, stale scores).
 * - `no-strip-tracking`: the CloudFront Function that drops utm_*, fbclid and gclid
 *   is not attached, so every tracking value is a new cache key (stretch X1).
 *
 * The AccessDenied break of Part 1 is not a fault: the starter bucket policy in
 * infra/policies/lab08/ is empty until the learner writes it.
 */
export const faults = ['api-long-ttl', 'no-strip-tracking'] as const;

/** Lab 8 replaces the public version-0 site with CloudFront, then retires it (Part 2). */
export const retires = ['Courtside-SiteV0'] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  new EdgeStack(app, 'Courtside-Edge', { ctx });
  new DnsStack(app, 'Session-Dns', { ctx });
}
