import * as fs from 'fs';
import * as path from 'path';
import * as cdk from 'aws-cdk-lib';
import * as lambda from 'aws-cdk-lib/aws-lambda';
import * as logs from 'aws-cdk-lib/aws-logs';
import { Construct } from 'constructs';
import { LabContext } from './lab-context';

/** The repository's `src/` directory, where all runtime Python lives. */
export const SRC_ROOT = path.join(__dirname, '..', '..', '..', 'src');

export type LabStackKind = 'platform' | 'session';

/** The id prefix each kind of stack must use. */
export const STACK_PREFIX: Record<LabStackKind, string> = { platform: 'Courtside-', session: 'Session-' };

export interface LabStackProps extends Omit<cdk.StackProps, 'env' | 'description'> {
  /** The context `register(app, ctx)` received. */
  readonly ctx: LabContext;
  /** Two-digit lab id, such as `'lab03'`. Becomes the `lab` tag on every resource. */
  readonly labId: string;
  /**
   * `'platform'`: stays deployed for good; only things that cost nothing or cents
   * while idle. Id must start with `Courtside-`; tagged `billing=always-on`.
   * `'session'`: deployed for one sitting, destroyed at its end; anything that
   * bills by the hour. Id must start with `Session-`; tagged `billing=session`.
   * A platform stack never depends on a session stack.
   */
  readonly kind: LabStackKind;
  /** Shown in the CloudFormation console. Start with "Courtside lab NN: …". */
  readonly description: string;
  /**
   * `'home'` (default) deploys to the home Region (us-west-2);
   * `'second'` deploys to us-east-1. Nothing else is allowed.
   */
  readonly region?: 'home' | 'second';
}

/**
 * The base class of every lab stack.
 *
 * - Pins `env` to the sandbox account and the chosen Region, so a deploy with
 *   management-account credentials fails before it creates anything.
 * - Tags every taggable resource `project=courtside`, `lab=<labId>` and
 *   `billing=always-on|session` (the tags Cost Explorer groups by in Lab 12).
 * - Checks the id matches the kind: `Courtside-…` for platform, `Session-…` for session.
 * - Answers "which Availability Zones?" with fixed names (`<region>a`, `b`, `c`)
 *   instead of asking AWS, so synth works offline with no credentials.
 *
 *   new FleetStack(app, 'Session-StatsFleet', { ctx, labId: 'lab03', kind: 'session', description: '…' })
 */
export class LabStack extends cdk.Stack {
  /** The lab context: `this.ctx.useSolutions`, `this.ctx.hasFault('…')`, `this.ctx.lab`. */
  public readonly ctx: LabContext;
  public readonly labId: string;
  /** `'platform'` or `'session'`. */
  public readonly kind: LabStackKind;

  constructor(scope: Construct, id: string, props: LabStackProps) {
    const { ctx, labId, kind, description, region, ...stackProps } = props;
    if (!/^lab\d\d$/.test(labId)) {
      throw new Error(`LabStack ${id}: labId must look like 'lab03', got '${labId}'.`);
    }
    const prefix = STACK_PREFIX[kind];
    if (prefix === undefined) {
      throw new Error(`LabStack ${id}: kind must be 'platform' or 'session', got '${String(kind)}'.`);
    }
    if (!id.startsWith(prefix) || id.length === prefix.length) {
      throw new Error(`LabStack ${id}: a ${kind} stack's id must start with '${prefix}' (for example '${prefix}Scores').`);
    }
    super(scope, id, {
      ...stackProps,
      description,
      env: region === 'second' ? ctx.secondEnv : ctx.homeEnv,
    });
    this.ctx = ctx;
    this.labId = labId;
    this.kind = kind;

    cdk.Tags.of(this).add('project', 'courtside');
    cdk.Tags.of(this).add('lab', labId);
    cdk.Tags.of(this).add('billing', kind === 'platform' ? 'always-on' : 'session');

    if (!ctx.lab.configured) {
      cdk.Annotations.of(this).addWarning(
        'infra/lab.config.json not found: synthesizing with placeholder account IDs. Run `python tools/courtside.py init` before deploying.',
      );
    }
  }

  /**
   * Fixed AZ names. Without this override, any construct that asks the stack for
   * its AZs triggers a context lookup, which needs credentials. AZ names a to c
   * exist in both us-west-2 and us-east-1 for every account.
   */
  public override get availabilityZones(): string[] {
    return ['a', 'b', 'c'].map((letter) => `${this.region}${letter}`);
  }
}

/** The Python runtime every lab function uses. Do not pick your own. */
export const LAB_PYTHON_RUNTIME = lambda.Runtime.PYTHON_3_13;

/** Graviton: cheaper per GB-second than x86, and the Python code does not care. */
export const LAB_LAMBDA_ARCH = lambda.Architecture.ARM_64;

/**
 * A log group that keeps one week of logs and is deleted with the stack.
 *
 * @param name Physical name, e.g. `/aws/lambda/courtside-lab05-scoreboard`.
 *             Omit it to let CloudFormation generate one.
 */
export function labLogGroup(scope: Construct, id: string, name?: string): logs.LogGroup {
  return new logs.LogGroup(scope, id, {
    logGroupName: name,
    retention: logs.RetentionDays.ONE_WEEK,
    removalPolicy: cdk.RemovalPolicy.DESTROY,
  });
}

export interface LabFunctionProps
  extends Omit<lambda.FunctionProps, 'runtime' | 'architecture' | 'code' | 'handler' | 'logGroup'> {
  /** Code directory relative to the repo's `src/`, e.g. `'lab05/scoreboard'`. Zipped as is. */
  readonly source: string;
  /** `<module>.<function>` inside that directory, e.g. `'handler.handler'`. */
  readonly handler: string;
}

/**
 * A Python Lambda function with the lab defaults: `LAB_PYTHON_RUNTIME`,
 * `LAB_LAMBDA_ARCH`, code zipped from `src/<source>/` (no bundling, no Docker),
 * and its own one-week log group (named `/aws/lambda/<functionName>` when you
 * give a `functionName`). Every other `lambda.FunctionProps` field passes through
 * (role, environment, timeout, memorySize, vpc, …).
 *
 *   const fn = labFunction(this, 'Scoreboard', {
 *     source: 'lab05/scoreboard', handler: 'handler.handler',
 *     functionName: 'courtside-lab05-scoreboard',
 *     environment: { TABLE: table.tableName },
 *   });
 *   fn.logGroup // the log group, if a tool needs its name
 */
export function labFunction(scope: Construct, id: string, props: LabFunctionProps): lambda.Function {
  const { source, handler, ...rest } = props;
  const dir = path.join(SRC_ROOT, source);
  if (!fs.existsSync(dir)) {
    throw new Error(`labFunction ${id}: code directory not found: src/${source}`);
  }
  const logGroup = labLogGroup(
    scope,
    `${id}Logs`,
    props.functionName ? `/aws/lambda/${props.functionName}` : undefined,
  );
  return new lambda.Function(scope, id, {
    ...rest,
    runtime: LAB_PYTHON_RUNTIME,
    architecture: LAB_LAMBDA_ARCH,
    handler,
    code: lambda.Code.fromAsset(dir),
    logGroup,
  });
}
