import * as fs from 'fs';
import * as path from 'path';

/**
 * The labs keep IAM policies as plain JSON files under infra/policies/, because
 * policy JSON is what the exam shows you and what you will debug in real life.
 * CDK helpers such as `bucket.grantRead(role)` would write these for you and
 * hide exactly the part you are here to learn.
 *
 * A policy file may contain placeholders such as __VAULT_BUCKET__. They are
 * replaced at synth time. IAM's own policy variables, such as
 * ${aws:PrincipalTag/team}, use a different syntax and pass through untouched.
 */
export type PolicyVars = Record<string, string>;
export type Json = Record<string, unknown>;

const POLICY_ROOT = path.join(__dirname, '..', '..', 'policies');

export class PolicyFiles {
  constructor(
    private readonly lab: string,
    private readonly vars: PolicyVars,
    private readonly useSolutions: boolean,
  ) {}

  /** A whole policy document: { "Version": …, "Statement": [ … ] }. */
  document(name: string): Json {
    const parsed = this.read(name);
    if (Array.isArray(parsed) || !('Statement' in parsed)) {
      throw new Error(`${this.describe(name)} must be a policy document with a "Statement" element.`);
    }
    return parsed;
  }

  /** A bare array of statements, for files that add to a policy owned elsewhere. */
  statements(name: string): Json[] {
    const parsed = this.read(name);
    if (!Array.isArray(parsed)) {
      throw new Error(`${this.describe(name)} must be a JSON array of statements.`);
    }
    return parsed as Json[];
  }

  private resolve(name: string): string {
    const solution = path.join(POLICY_ROOT, `${this.lab}-solutions`, name);
    if (this.useSolutions && fs.existsSync(solution)) {
      return solution;
    }
    return path.join(POLICY_ROOT, this.lab, name);
  }

  private describe(name: string): string {
    return path.relative(path.join(POLICY_ROOT, '..'), this.resolve(name));
  }

  private read(name: string): Json | Json[] {
    const file = this.resolve(name);
    if (!fs.existsSync(file)) {
      throw new Error(`Policy file not found: ${this.describe(name)}`);
    }
    const text = fs.readFileSync(file, 'utf8').replace(/__([A-Z_]+)__/g, (whole, key: string) => {
      const value = this.vars[key];
      if (value === undefined) {
        throw new Error(`${this.describe(name)} uses unknown placeholder ${whole}. Known: ${Object.keys(this.vars).join(', ')}`);
      }
      return value;
    });
    try {
      return JSON.parse(text) as Json | Json[];
    } catch (err) {
      throw new Error(`${this.describe(name)} is not valid JSON: ${(err as Error).message}`);
    }
  }
}
