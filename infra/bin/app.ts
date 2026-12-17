#!/usr/bin/env node
import * as cdk from 'aws-cdk-lib';
import { contextForLab, labContextFromApp, loadLabs } from '../lib/shared/lab-context';

/**
 * Courtside labs: one CDK app, one stack (or a few) per lab.
 *
 *   npx cdk deploy Lab03-StatsFleet --profile sandbox
 *   npx cdk deploy Lab03-StatsFleet --profile sandbox -c solutions=true   # worked answers
 *   npx cdk deploy Lab03-StatsFleet --profile sandbox -c fault=<name>     # a break-and-fix
 *   npx cdk destroy Lab03-StatsFleet --profile sandbox
 *
 * Each lab lives in infra/lib/labNN/ and has a register.ts that adds its stacks.
 * COURTSIDE_LABS=lab03,lab04 loads only those labs (faster synth).
 */
const app = new cdk.App();
const ctx = labContextFromApp(app);
const labs = loadLabs(process.env.COURTSIDE_LABS);

// A misspelled fault must not silently deploy the clean stack.
const knownFaults = labs.flatMap((l) => l.faults);
if (ctx.fault !== undefined && !knownFaults.includes(ctx.fault)) {
  throw new Error(
    `Unknown fault '${ctx.fault}'. Faults of the loaded labs: ${knownFaults.join(', ') || '(none)'}`,
  );
}

// A lab listed in lab.config.json's "solutionsFor" always gets its worked answers.
for (const l of labs) {
  l.register(app, contextForLab(ctx, l.id));
}

cdk.Tags.of(app).add('project', 'courtside');
