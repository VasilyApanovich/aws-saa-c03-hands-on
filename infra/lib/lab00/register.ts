import * as cdk from 'aws-cdk-lib';
import { LabContext } from '../shared/lab-context';
import { ScoresStack } from './scores-stack';
import { SiteV0Stack } from './site-v0-stack';

/**
 * Lab 0's faults (`-c fault=<name>`):
 * - `bpa-on`: Courtside-SiteV0 with every Block Public Access setting on (Part 4).
 * - `cors-wrong-origin`: Courtside-Scores admits http://localhost:8770 instead of the site (stretch).
 *
 * The missing table permission (Part 2) is not a fault: the starter policy file
 * in infra/policies/lab00/ simply does not have it yet.
 */
export const faults = ['bpa-on', 'cors-wrong-origin'] as const;

/** Lab 0 retires nothing; Lab 8 retires Courtside-SiteV0. */
export const retires = [] as const;

export function register(app: cdk.App, ctx: LabContext): void {
  // Deploy order: Courtside-Scores first (it publishes /courtside/api/url), then
  // Courtside-SiteV0 (it reads that parameter at deploy time). Neither references
  // the other's constructs, so CDK would not know the order by itself; the
  // explicit dependency (an ordering only: no export, no import) makes a combined
  // deploy, such as `courtside.py catchup`, always do Scores first.
  const scores = new ScoresStack(app, 'Courtside-Scores', { ctx });
  const site = new SiteV0Stack(app, 'Courtside-SiteV0', { ctx });
  site.addDependency(scores, 'Courtside-SiteV0 reads /courtside/api/url, which Courtside-Scores publishes');
}
