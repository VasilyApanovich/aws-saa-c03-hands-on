import { LabConfig } from '../shared/lab-config';

/**
 * Lab 9's physical names, in one place so the stacks, tools/lab09.py and the
 * page agree. Change one here and the tool and the page must change with it.
 */
export function lab09Names(lab: LabConfig, region: string) {
  return {
    keyAlias: 'alias/courtside-scouting',
    scoutingBucket: `courtside-scouting-${lab.sandboxAccountId}-${region}`,
    correctionsApi: 'courtside-lab09-corrections',
    correctionsStage: 'prod',
    webAcl: 'courtside-corrections',
    configBucket: `courtside-config-${lab.sandboxAccountId}-${region}`,
    configRole: 'courtside-lab09-config',
    recorder: 'courtside-lab09',
    managedRule: 'courtside-encrypted-volumes',
    guardRule: 'courtside-volume-encrypted',
  };
}

/** Scouting reports live under this prefix; the cross-account statement covers only it. */
export const REPORTS_PREFIX = 'reports/';

/** Days a KMS key waits in PendingDeletion before KMS deletes it (7 is the shortest allowed). */
export const KEY_PENDING_WINDOW_DAYS = 7;
