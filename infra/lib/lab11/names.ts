/**
 * Lab 11's physical names. The page, tools/lab11.py and the tests use the same strings.
 *
 * Layout of the lake bucket (courtside-lake-<account>-<region>):
 *
 *   lake/shots/parquet/dt=YYYY-MM-DD/…   Parquet, partitioned by the GAME date read from each record
 *   lake/shots/json/YYYY/MM/dd/HH/…      the same records as Firehose received them (arrival time)
 *   lake/errors/<error-output-type>/…    records Firehose could not convert or partition
 *   lake/stream-compare/…                stretch X3 only (Session-Stream)
 *   athena-results/…                     Athena query output, expired after a day
 *   published/shot-zones.json            the zone result `tools/lab11.py publish` stores for the public route
 */
export const LAB11 = {
  database: 'courtside_lake',
  /** The crawler writes its tables here, so it can never touch the platform's own tables. */
  crawledDatabase: 'courtside_lake_crawled',
  /** Parquet, partition projection on `dt`. Firehose reads its schema to convert. */
  shotsTable: 'shots',
  /** The raw JSON copy, unpartitioned. */
  rawTable: 'shots_raw',
  stream: 'courtside-shots',
  streamLogGroup: '/aws/kinesisfirehose/courtside-shots',
  firehoseRole: 'courtside-lab11-firehose',
  snsRole: 'courtside-lab11-sns-to-firehose',
  crawler: 'courtside-lake-crawler',
  crawlerRole: 'courtside-lab11-crawler',
  workgroup: 'courtside-lake',
  zonesFunction: 'courtside-lab11-shot-zones',
  parquetPrefix: 'lake/shots/parquet/',
  jsonPrefix: 'lake/shots/json/',
  errorPrefix: 'lake/errors/',
  resultsPrefix: 'athena-results/',
  snapshotKey: 'published/shot-zones.json',
  /** Partition projection's range. Fixed, not NOW: the season's game dates may lie ahead of the calendar. */
  projectionRange: '2026-10-01,2027-09-30',
  /** Firehose's smallest buffer with dynamic partitioning or format conversion is 64 MiB; 60 s is the shortest interval allowed with them. */
  bufferMiB: 64,
  bufferSeconds: 60,
  /** Athena cancels a query in this workgroup once it has scanned this many bytes (the API's minimum is 10,000,000). */
  scanLimitBytes: 100_000_000,
  // stretch X3
  kdsStream: 'courtside-lab11-shots-kds',
  kdsFirehose: 'courtside-lab11-from-kds',
  kdsPrefix: 'lake/stream-compare/',
} as const;

/** Columns of both tables: the gamesim shot event (docs/lab-contract.md, "The play event"). */
export const SHOT_COLUMNS: { name: string; type: string; comment?: string }[] = [
  { name: 'game_id', type: 'string' },
  { name: 'event_id', type: 'string', comment: 'unique per play: use it to drop duplicates' },
  { name: 'seq', type: 'bigint', comment: 'bigint: Lab 5 drill plays use a millisecond timestamp as seq' },
  { name: 'period', type: 'int' },
  { name: 'clock', type: 'string' },
  { name: 'timestamp', type: 'string', comment: 'game time, ISO 8601 UTC' },
  { name: 'team', type: 'string' },
  { name: 'player', type: 'string' },
  { name: 'player_id', type: 'string' },
  { name: 'type', type: 'string' },
  { name: 'zone', type: 'string' },
  { name: 'made', type: 'boolean' },
  { name: 'points', type: 'int' },
  { name: 'shot_value', type: 'int' },
  { name: 'distance_ft', type: 'double' },
  { name: 'x', type: 'double' },
  { name: 'y', type: 'double' },
  { name: 'home_score', type: 'int' },
  { name: 'away_score', type: 'int' },
];
