import * as fs from 'fs';
import * as path from 'path';
import * as s3 from 'aws-cdk-lib/aws-s3';

/**
 * The film archive's lifecycle configuration, written by the learner as a JSON
 * file in the S3 API's own dialect: exactly the document that
 * `aws s3api put-bucket-lifecycle-configuration --lifecycle-configuration file://…`
 * takes and `get-bucket-lifecycle-configuration` prints, and the shape exam
 * questions show.
 *
 * The stack loads the file and translates it to CloudFormation's dialect of the
 * same thing (AWS::S3::Bucket LifecycleConfiguration), so the rules are part of
 * the template. That is the safety property: if the learner applied the rules
 * with the CLI instead, a later deploy that touches the bucket could replace
 * them with whatever the template says, silently. With the rules in the
 * template, every deploy re-applies them.
 *
 * The two dialects differ only in names: `ID` → `Id`, `Filter.Prefix` → `Prefix`,
 * `Filter.Tag` and `Filter.And.Tags` → `TagFilters`, `Filter.ObjectSize…` →
 * `ObjectSize…`, `Transitions[].Days` → `TransitionInDays`, `NoncurrentDays` →
 * `TransitionInDays` (for transitions), `Expiration.Days` → `ExpirationInDays`,
 * `Expiration.ExpiredObjectDeleteMarker` → `ExpiredObjectDeleteMarker`.
 *
 * Anything this translator does not know, and every rule S3 itself would refuse
 * for a reason that can be seen without calling AWS (a Filter with two
 * conditions outside `And`, IA sooner than 30 days, a transition "up" the
 * classes, a step sooner than the previous class's minimum storage duration, a delete-marker cleanup with a tag
 * filter, a string where S3 wants a number or a boolean), stops synth with a
 * message, so a typo never becomes a rule that silently does something else.
 */

const POLICY_ROOT = path.join(__dirname, '..', '..', 'policies');
/**
 * Lifecycle target classes, in the only direction S3 moves objects (the
 * "waterfall"). A rule may only go down this list, with one gap: One Zone-IA
 * cannot move to Glacier Instant Retrieval.
 */
const STORAGE_CLASSES = ['STANDARD_IA', 'INTELLIGENT_TIERING', 'ONEZONE_IA', 'GLACIER_IR', 'GLACIER', 'DEEP_ARCHIVE'];
const IA_CLASSES = ['STANDARD_IA', 'ONEZONE_IA'];
/** S3 refuses a transition to an IA class sooner than 30 days (after creation, or after becoming noncurrent). */
const IA_MINIMUM_DAYS = 30;
/**
 * Minimum storage durations. One rule may not move an object out of a class
 * before its minimum has passed (S3 refuses the rule; two rules could do it,
 * and the early exit would be billed as if the object had stayed).
 */
const MINIMUM_STAY_DAYS: Record<string, number> = {
  STANDARD_IA: 30, ONEZONE_IA: 30, INTELLIGENT_TIERING: 0, GLACIER_IR: 90, GLACIER: 90, DEEP_ARCHIVE: 180,
};

type Obj = Record<string, unknown>;

export function lifecycleFile(useSolutions: boolean, name = 'film-lifecycle.json'): string {
  const solution = path.join(POLICY_ROOT, 'lab06-solutions', name);
  if (useSolutions && fs.existsSync(solution)) {
    return solution;
  }
  return path.join(POLICY_ROOT, 'lab06', name);
}

function fail(file: string, where: string, message: string): never {
  throw new Error(`${path.relative(path.join(POLICY_ROOT, '..'), file)}: ${where}: ${message}`);
}

function only(file: string, where: string, value: unknown, allowed: string[]): Obj {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    fail(file, where, 'must be a JSON object');
  }
  const obj = value as Obj;
  for (const key of Object.keys(obj)) {
    if (!allowed.includes(key)) {
      fail(file, where, `unknown key "${key}" (this lab understands ${allowed.join(', ')}; names are case-sensitive)`);
    }
  }
  return obj;
}

function whole(file: string, where: string, value: unknown, min: number, what: string): number {
  if (typeof value !== 'number' || !Number.isInteger(value) || value < min) {
    fail(file, where, `must be ${what}, written as a JSON number without quotes; got ${JSON.stringify(value)}`);
  }
  return value;
}

function days(file: string, where: string, value: unknown, min = 0): number {
  return whole(file, where, value, min, min > 0 ? `a whole number of days, at least ${min}` : 'a whole number of days');
}

function storageClass(file: string, where: string, value: unknown): string {
  if (typeof value !== 'string' || !STORAGE_CLASSES.includes(value)) {
    fail(file, where, `StorageClass must be one of ${STORAGE_CLASSES.join(', ')}, got ${JSON.stringify(value)}`);
  }
  return value;
}

function tag(file: string, where: string, value: unknown): { key: string; value: string } {
  const t = only(file, where, value, ['Key', 'Value']);
  if (typeof t.Key !== 'string' || t.Key === '' || typeof t.Value !== 'string') {
    fail(file, where, 'a tag is { "Key": "<name>", "Value": "<value>" }, both strings');
  }
  return { key: t.Key, value: t.Value };
}

/**
 * Check a list of transitions the way S3 does when the rule is saved: sorted by
 * days, each class further down the waterfall than the one before, IA no
 * sooner than 30 days, and each class's minimum storage duration between steps.
 */
function checkTransitions(file: string, where: string, steps: { days: number; storageClass: string }[]): void {
  const seen = new Set<string>();
  for (const s of steps) {
    if (seen.has(s.storageClass)) fail(file, where, `two transitions to ${s.storageClass}`);
    seen.add(s.storageClass);
    if (IA_CLASSES.includes(s.storageClass) && s.days < IA_MINIMUM_DAYS) {
      fail(file, where, `S3 refuses a transition to ${s.storageClass} sooner than ${IA_MINIMUM_DAYS} days`);
    }
  }
  const sorted = [...steps].sort((a, b) => a.days - b.days);
  for (let i = 1; i < sorted.length; i++) {
    const before = sorted[i - 1];
    const after = sorted[i];
    if (before.days === after.days) {
      fail(file, where, `two transitions on day ${after.days}`);
    }
    const down = STORAGE_CLASSES.indexOf(after.storageClass) > STORAGE_CLASSES.indexOf(before.storageClass)
      && !(before.storageClass === 'ONEZONE_IA' && after.storageClass === 'GLACIER_IR');
    if (!down) {
      fail(file, where, `S3 cannot move objects from ${before.storageClass} (day ${before.days}) to ${after.storageClass} `
        + `(day ${after.days}): lifecycle only moves objects down the classes (${STORAGE_CLASSES.join(' → ')}; not ONEZONE_IA → GLACIER_IR)`);
    }
    const stay = MINIMUM_STAY_DAYS[before.storageClass];
    if (after.days - before.days < stay) {
      fail(file, where, `S3 requires objects to stay at least ${stay} days (its minimum storage duration) in ${before.storageClass} before the next `
        + `transition; ${after.storageClass} is on day ${after.days}, only ${after.days - before.days} days after day ${before.days}`);
    }
  }
}

/** Translate one API-dialect rule into a CloudFormation rule. Exported for tests. */
export function toCfnRule(file: string, raw: unknown, index: number): s3.CfnBucket.RuleProperty {
  const where = `Rules[${index}]`;
  const rule = only(file, where, raw, [
    'ID', 'Status', 'Filter', 'Prefix', 'Transitions', 'NoncurrentVersionTransitions',
    'NoncurrentVersionExpiration', 'Expiration', 'AbortIncompleteMultipartUpload',
  ]);
  if (rule.Status !== 'Enabled' && rule.Status !== 'Disabled') {
    fail(file, where, 'Status must be "Enabled" or "Disabled"');
  }
  const out: Record<string, unknown> = { status: rule.Status };
  if (rule.ID !== undefined) out.id = String(rule.ID);

  if (rule.Prefix !== undefined && rule.Filter !== undefined) {
    fail(file, where, 'has both a top-level "Prefix" (the old form) and a "Filter"; S3 refuses that. Put the prefix inside Filter');
  }
  if (rule.Prefix !== undefined && typeof rule.Prefix !== 'string') fail(file, `${where}.Prefix`, 'must be a string');
  let prefix = rule.Prefix as string | undefined;
  const tagFilters: { key: string; value: string }[] = [];
  if (rule.Filter !== undefined) {
    const filter = only(file, `${where}.Filter`, rule.Filter, ['Prefix', 'Tag', 'ObjectSizeGreaterThan', 'ObjectSizeLessThan', 'And']);
    const keys = Object.keys(filter);
    if (keys.length > 1) {
      fail(file, `${where}.Filter`, `holds ${keys.join(' and ')}; a Filter holds exactly one condition. `
        + 'To combine conditions, put them inside "And": { "And": { "Prefix": "film/", "ObjectSizeGreaterThan": 131072 } }');
    }
    let parts: Obj = filter;
    if (filter.And !== undefined) {
      parts = only(file, `${where}.Filter.And`, filter.And, ['Prefix', 'Tags', 'ObjectSizeGreaterThan', 'ObjectSizeLessThan']);
      if (parts.Tags !== undefined) {
        if (!Array.isArray(parts.Tags)) fail(file, `${where}.Filter.And.Tags`, 'must be a list of { "Key", "Value" } objects');
        (parts.Tags as unknown[]).forEach((t, i) => tagFilters.push(tag(file, `${where}.Filter.And.Tags[${i}]`, t)));
      }
    }
    if (parts.Tag !== undefined) tagFilters.push(tag(file, `${where}.Filter.Tag`, parts.Tag));
    if (parts.Prefix !== undefined) {
      if (typeof parts.Prefix !== 'string') fail(file, `${where}.Filter`, 'Prefix must be a string');
      prefix = parts.Prefix;
    }
    if (parts.ObjectSizeGreaterThan !== undefined) {
      out.objectSizeGreaterThan = whole(file, `${where}.Filter ObjectSizeGreaterThan`, parts.ObjectSizeGreaterThan, 0, 'a size in bytes');
    }
    if (parts.ObjectSizeLessThan !== undefined) {
      out.objectSizeLessThan = whole(file, `${where}.Filter ObjectSizeLessThan`, parts.ObjectSizeLessThan, 1, 'a size in bytes');
    }
  }
  if (prefix !== undefined && prefix !== '') out.prefix = prefix;
  if (tagFilters.length) out.tagFilters = tagFilters;

  if (rule.Transitions !== undefined) {
    if (!Array.isArray(rule.Transitions)) fail(file, `${where}.Transitions`, 'must be a list');
    const steps = (rule.Transitions as unknown[]).map((t, i) => {
      const w = `${where}.Transitions[${i}]`;
      const tr = only(file, w, t, ['Days', 'StorageClass']);
      return { days: days(file, `${w}.Days`, tr.Days), storageClass: storageClass(file, w, tr.StorageClass) };
    });
    checkTransitions(file, `${where}.Transitions`, steps);
    out.transitions = steps.map((s) => ({ transitionInDays: s.days, storageClass: s.storageClass }));
  }
  if (rule.NoncurrentVersionTransitions !== undefined) {
    if (!Array.isArray(rule.NoncurrentVersionTransitions)) fail(file, `${where}.NoncurrentVersionTransitions`, 'must be a list');
    const steps = (rule.NoncurrentVersionTransitions as unknown[]).map((t, i) => {
      const w = `${where}.NoncurrentVersionTransitions[${i}]`;
      const tr = only(file, w, t, ['NoncurrentDays', 'StorageClass', 'NewerNoncurrentVersions']);
      const step: { days: number; storageClass: string; newer?: number } = {
        days: days(file, `${w}.NoncurrentDays`, tr.NoncurrentDays),
        storageClass: storageClass(file, w, tr.StorageClass),
      };
      if (tr.NewerNoncurrentVersions !== undefined) {
        step.newer = whole(file, `${w}.NewerNoncurrentVersions`, tr.NewerNoncurrentVersions, 1, 'a whole number of versions, 1 to 100');
      }
      return step;
    });
    checkTransitions(file, `${where}.NoncurrentVersionTransitions`, steps);
    out.noncurrentVersionTransitions = steps.map((s) => ({
      transitionInDays: s.days,
      storageClass: s.storageClass,
      ...(s.newer !== undefined ? { newerNoncurrentVersions: s.newer } : {}),
    }));
  }
  if (rule.NoncurrentVersionExpiration !== undefined) {
    const w = `${where}.NoncurrentVersionExpiration`;
    const e = only(file, w, rule.NoncurrentVersionExpiration, ['NoncurrentDays', 'NewerNoncurrentVersions']);
    const result: Record<string, unknown> = { noncurrentDays: days(file, `${w}.NoncurrentDays`, e.NoncurrentDays, 1) };
    if (e.NewerNoncurrentVersions !== undefined) {
      result.newerNoncurrentVersions = whole(file, `${w}.NewerNoncurrentVersions`, e.NewerNoncurrentVersions, 1, 'a whole number of versions, 1 to 100');
    }
    out.noncurrentVersionExpiration = result;
  }
  if (rule.Expiration !== undefined) {
    const w = `${where}.Expiration`;
    const e = only(file, w, rule.Expiration, ['Days', 'ExpiredObjectDeleteMarker']);
    if (e.Days !== undefined && e.ExpiredObjectDeleteMarker !== undefined) {
      fail(file, w, 'S3 does not accept Days and ExpiredObjectDeleteMarker in the same Expiration');
    }
    if (e.Days !== undefined) out.expirationInDays = days(file, `${w}.Days`, e.Days, 1);
    if (e.ExpiredObjectDeleteMarker !== undefined) {
      if (typeof e.ExpiredObjectDeleteMarker !== 'boolean') {
        fail(file, `${w}.ExpiredObjectDeleteMarker`, `must be true or false without quotes; got ${JSON.stringify(e.ExpiredObjectDeleteMarker)}`);
      }
      if (tagFilters.length) {
        fail(file, w, 'S3 does not accept ExpiredObjectDeleteMarker in a rule with a tag filter (delete markers have no tags)');
      }
      out.expiredObjectDeleteMarker = e.ExpiredObjectDeleteMarker;
    }
  }
  if (rule.AbortIncompleteMultipartUpload !== undefined) {
    const w = `${where}.AbortIncompleteMultipartUpload`;
    if (tagFilters.length) fail(file, w, 'S3 does not accept AbortIncompleteMultipartUpload in a rule with a tag filter');
    const a = only(file, w, rule.AbortIncompleteMultipartUpload, ['DaysAfterInitiation']);
    out.abortIncompleteMultipartUpload = { daysAfterInitiation: days(file, `${w}.DaysAfterInitiation`, a.DaysAfterInitiation, 1) };
  }
  const actions = ['transitions', 'noncurrentVersionTransitions', 'noncurrentVersionExpiration',
    'expirationInDays', 'expiredObjectDeleteMarker', 'abortIncompleteMultipartUpload'];
  if (!actions.some((k) => out[k] !== undefined)) {
    fail(file, where, 'a rule needs at least one action (a transition, an expiration, or AbortIncompleteMultipartUpload)');
  }
  return out as unknown as s3.CfnBucket.RuleProperty;
}

/** Load the learner's (or the worked) lifecycle file as CloudFormation rules. */
export function loadLifecycleRules(useSolutions: boolean): s3.CfnBucket.RuleProperty[] {
  const file = lifecycleFile(useSolutions);
  if (!fs.existsSync(file)) fail(file, 'file', 'not found');
  let doc: unknown;
  try {
    doc = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (err) {
    fail(file, 'file', `is not valid JSON (${(err as Error).message})`);
  }
  const top = only(file, 'top level', doc, ['Rules']);
  if (!Array.isArray(top.Rules) || top.Rules.length === 0) {
    fail(file, 'Rules', 'must be a non-empty list of rules');
  }
  const rules = (top.Rules as unknown[]).map((r, i) => toCfnRule(file, r, i));
  const ids = rules.map((r) => r.id).filter((id) => id !== undefined);
  if (new Set(ids).size !== ids.length) fail(file, 'Rules', 'two rules have the same ID');
  return rules;
}
