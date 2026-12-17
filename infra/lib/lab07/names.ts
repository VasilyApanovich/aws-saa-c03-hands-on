/**
 * Physical names Lab 7's stacks, tools/lab07.py and the page share. Change one here and
 * the page and the tool must change with it.
 */
export const LEAGUE_CLUSTER_ID = 'courtside-league';
/** The platform's one instance. Named by AZ, not by role: after a failover it may be the reader. */
export const LEAGUE_INSTANCE_A = 'courtside-league-a';
/** Session-Proxy's reader instance, in AZ b. */
export const LEAGUE_INSTANCE_B = 'courtside-league-b';
export const LEAGUE_DATABASE = 'league';
export const LEAGUE_MASTER_USER = 'courtside_admin';
/** Minutes of no connections before Aurora pauses an instance (CloudFormation `SecondsUntilAutoPause`). */
export const AUTO_PAUSE_SECONDS = 300;
/** Upper bound of capacity, in ACUs. Low on purpose: it caps what an awake hour can cost. */
export const MAX_ACU = 2;

export const STANDINGS_FUNCTION = 'courtside-lab07-standings';
/** Standings and team pages as sync computed them; the public routes read only this. */
export const SNAPSHOT_TABLE = 'courtside-lab07-standings';
export const GAMES_TABLE = 'courtside-lab07-games';
/** The index the learner adds by hand with the CLI. Never declared in the template (see league-stack.ts). */
export const GAMES_BY_DATE_INDEX = 'by-date';

export const PROXY_NAME = 'courtside-league-proxy';
export const PROBE_FUNCTION = 'courtside-lab07-db-probe';

export const CACHE_NAME = 'courtside-leaders';
export const LEADERBOARD_FUNCTION = 'courtside-lab07-leaderboard';

/** Stretch X2: a one-node DAX cluster in front of the games table, and the function that benchmarks it. */
export const DAX_CLUSTER = 'courtside-dax';
export const DAX_BENCH_FUNCTION = 'courtside-lab07-dax-bench';
