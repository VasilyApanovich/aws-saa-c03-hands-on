import * as fs from 'fs';
import * as path from 'path';

/**
 * Which account is which. Written by `python tools/courtside.py init` into
 * infra/lab.config.json (not committed).
 *
 * Every lab stack pins its `env` to the sandbox account, so a deploy with
 * management-account credentials fails before it creates anything.
 */
export interface LabConfig {
  readonly managementAccountId: string;
  readonly sandboxAccountId: string;
  readonly region: string;
  /** Shared secret the auditor must present when assuming the cross-account role. */
  readonly auditorExternalId: string;
  /** False when lab.config.json is missing and placeholder values are in use. */
  readonly configured: boolean;
  /**
   * Labs that always synthesize with their worked answers, with or without
   * `-c solutions=true` (written by `courtside.py catchup`). Optional; empty means none.
   * Keeps a later plain `cdk deploy` of a platform stack from reverting to unfinished files.
   */
  readonly solutionsFor: readonly string[];
}

const CONFIG_PATH = path.join(__dirname, '..', '..', 'lab.config.json');

const PLACEHOLDER: LabConfig = {
  managementAccountId: '111111111111',
  sandboxAccountId: '222222222222',
  region: 'us-west-2',
  auditorExternalId: 'not-configured',
  configured: false,
  solutionsFor: [],
};

export function loadLabConfig(): LabConfig {
  if (!fs.existsSync(CONFIG_PATH)) {
    return PLACEHOLDER;
  }
  const raw = JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf8')) as Record<string, unknown>;
  const read = (key: string): string => {
    const value = raw[key];
    if (typeof value !== 'string' || value.length === 0) {
      throw new Error(`infra/lab.config.json is missing "${key}". Re-run: python tools/courtside.py init`);
    }
    return value;
  };
  return {
    managementAccountId: read('managementAccountId'),
    sandboxAccountId: read('sandboxAccountId'),
    region: read('region'),
    auditorExternalId: read('auditorExternalId'),
    configured: true,
    solutionsFor: readSolutionsFor(raw.solutionsFor),
  };
}

function readSolutionsFor(value: unknown): string[] {
  if (value === undefined || value === null) {
    return [];
  }
  if (!Array.isArray(value) || !value.every((v) => typeof v === 'string' && /^lab\d\d$/.test(v))) {
    throw new Error('infra/lab.config.json: "solutionsFor" must be a list of lab ids such as ["lab05"].');
  }
  return value as string[];
}
