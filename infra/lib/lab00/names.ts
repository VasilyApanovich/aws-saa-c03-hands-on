import { LabConfig } from '../shared/lab-config';

/**
 * Lab 0's physical names, computed from the account and Region alone.
 *
 * Why this file exists: the API's CORS rule must name the version-0 site's
 * origin, and the site's config.js must name the API's address. If each stack
 * read the other's value, the two stacks would depend on each other and neither
 * could be deployed first. The site's address is deterministic (bucket name plus
 * the Region's website endpoint), so Courtside-Scores computes it here, and only
 * Courtside-SiteV0 reads anything from the other stack (/courtside/api/url).
 */
export interface Lab00Names {
  readonly table: string;
  readonly function: string;
  readonly functionRole: string;
  readonly logGroup: string;
  readonly apiName: string;
  readonly siteBucket: string;
  /** `http://<bucket>.s3-website-<region>.amazonaws.com` (no trailing slash): the browser's Origin. */
  readonly siteOrigin: string;
}

export function lab00Names(lab: LabConfig, region: string): Lab00Names {
  const siteBucket = `courtside-site-v0-${lab.sandboxAccountId}-${region}`;
  return {
    table: 'courtside-scores',
    function: 'courtside-scores',
    functionRole: 'courtside-scores-function',
    logGroup: '/aws/lambda/courtside-scores',
    apiName: 'courtside',
    siteBucket,
    // us-west-2 and us-east-1 both use the dash form "s3-website-<region>".
    siteOrigin: `http://${siteBucket}.s3-website-${region}.amazonaws.com`,
  };
}

/** HTTP API throttling on the $default stage: steady requests per second and burst. */
export const API_THROTTLE = { rateLimit: 25, burstLimit: 50 } as const;
