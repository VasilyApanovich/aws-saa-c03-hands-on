import * as fs from 'fs';
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import { LabConfig, loadLabConfig } from './lab-config';

/** The home Region, from infra/lab.config.json (`us-west-2` until `init` has run). */
export const HOME_REGION: string = loadLabConfig().region;

/**
 * The only other Region a lab may use. The Lab 1 guardrail (an SCP) denies
 * every Region except these two, and CDK is bootstrapped in both by Lab 0.
 */
export const SECOND_REGION = 'us-east-1';

/**
 * Everything a lab's `register(app, ctx)` needs to know about this synth.
 * Read context only through this object, never with `app.node.tryGetContext`.
 */
export interface LabContext {
  /** Account IDs and Region from infra/lab.config.json (placeholders when it is missing). */
  readonly lab: LabConfig;
  /** Sandbox account in the home Region. `LabStack` uses it by default. */
  readonly homeEnv: cdk.Environment;
  /** Sandbox account in us-east-1. `LabStack` uses it with `region: 'second'`. */
  readonly secondEnv: cdk.Environment;
  /**
   * Deploy the worked answers instead of the learner's files: true with
   * `-c solutions=true`, or when lab.config.json lists this lab in `solutionsFor`.
   */
  readonly useSolutions: boolean;
  /** The fault named with `-c fault=<name>`, if any. `app.ts` has already checked it exists. */
  readonly fault?: string;
  /** True when this synth was started with `-c fault=<name>`. */
  hasFault(name: string): boolean;
}

/**
 * Builds the context from the app's `-c` flags. Called once, by infra/bin/app.ts.
 *
 *   -c solutions=true   → ctx.useSolutions
 *   -c fault=<name>     → ctx.fault, ctx.hasFault('<name>')
 */
export function labContextFromApp(app: cdk.App, lab: LabConfig = loadLabConfig()): LabContext {
  const solutions = app.node.tryGetContext('solutions');
  const rawFault = app.node.tryGetContext('fault');
  const fault = rawFault === undefined || rawFault === '' ? undefined : String(rawFault);
  return {
    lab,
    // Pinning env to the sandbox account means CDK refuses to deploy with any other
    // account's credentials: lab resources cannot land in the management account.
    homeEnv: { account: lab.sandboxAccountId, region: lab.region },
    secondEnv: { account: lab.sandboxAccountId, region: SECOND_REGION },
    useSolutions: solutions === true || solutions === 'true',
    fault,
    hasFault: (name: string) => fault === name,
  };
}

/**
 * The context one lab's `register` receives: the same as `ctx`, except that
 * `useSolutions` is also true when lab.config.json's `solutionsFor` lists the lab.
 */
export function contextForLab(ctx: LabContext, labId: string): LabContext {
  if (ctx.useSolutions || !ctx.lab.solutionsFor.includes(labId)) {
    return ctx;
  }
  return { ...ctx, useSolutions: true };
}

/** What a lab's infra/lib/labNN/register.ts exports. */
export interface LabModule {
  /** `'lab03'`: the directory name. */
  readonly id: string;
  /** Names accepted by `-c fault=<name>` for this lab. */
  readonly faults: readonly string[];
  /** Stack ids this lab retires (destroys once its replacement works), e.g. Lab 8: `['Courtside-SiteV0']`. */
  readonly retires: readonly string[];
  readonly register: (app: cdk.App, ctx: LabContext) => void;
}

const LIB_ROOT = path.join(__dirname, '..');

/**
 * Finds every infra/lib/labNN/ with a register.ts and loads it, in lab order.
 * `only` is a comma list such as `'lab03,lab04'` (the COURTSIDE_LABS variable);
 * naming a lab that has no register.ts is an error.
 */
export function loadLabs(only?: string): LabModule[] {
  const present = fs.readdirSync(LIB_ROOT)
    .filter((name) => /^lab\d\d$/.test(name))
    .filter((name) => fs.existsSync(path.join(LIB_ROOT, name, 'register.ts')))
    .sort();
  const wanted = only?.split(',').map((s) => s.trim()).filter((s) => s.length > 0);
  if (wanted && wanted.length > 0) {
    const missing = wanted.filter((id) => !present.includes(id));
    if (missing.length > 0) {
      throw new Error(`COURTSIDE_LABS names ${missing.join(', ')}, which has no infra/lib/<lab>/register.ts.`);
    }
  }
  return present
    .filter((id) => !wanted || wanted.length === 0 || wanted.includes(id))
    .map((id) => {
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      const mod = require(path.join(LIB_ROOT, id, 'register')) as Partial<LabModule>;
      if (typeof mod.register !== 'function') {
        throw new Error(`infra/lib/${id}/register.ts must export a function register(app, ctx).`);
      }
      return { id, faults: [...(mod.faults ?? [])], retires: [...(mod.retires ?? [])], register: mod.register };
    });
}
