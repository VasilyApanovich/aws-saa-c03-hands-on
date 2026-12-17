import { LabConfig } from '../shared/lab-config';

/**
 * Lab 8's physical names and the cache settings the page talks about, in one
 * place so the stacks, tools/lab08.py and the page agree.
 */
export function lab08Names(lab: LabConfig, region: string) {
  return {
    siteBucket: `courtside-edge-site-${lab.sandboxAccountId}-${region}`,
    oacName: 'courtside-site',
    apiCachePolicy: 'courtside-api-scoreboard',
    stripFunction: 'courtside-strip-tracking',
    resolverFunction: 'courtside-lab08-resolver',
    zoneName: 'courtside.internal',
  };
}

/**
 * The /api/* cache TTL, in seconds. Minimum = default = maximum, so the value
 * holds whatever Cache-Control the API sends. The scores function answers
 * `cache-control: no-store`; with a minimum TTL of 0 CloudFront would obey that
 * and cache nothing, so the minimum must be above 0 for the edge to absorb load.
 *
 * - CORRECT: 5 s. The scoreboard panel refreshes every 10 s, so a live score is
 *   at most about 15 s old on screen, and each edge location asks the API at most
 *   once per 5 s per URL however many people watch.
 * - LONG (fault `api-long-ttl`): 10 minutes, "to save the API". Stale scores.
 */
export const API_TTL_SECONDS = { correct: 5, long: 600 } as const;

/** Record values in the private zone: documentation addresses (RFC 5737), never real hosts. */
export const DNS_VALUES = {
  weightedName: 'scores',
  blue: { ip: '192.0.2.10', weight: 75 },
  green: { ip: '192.0.2.20', weight: 25 },
  failoverName: 'live',
  primary: '192.0.2.30',
  secondary: '192.0.2.40',
} as const;
