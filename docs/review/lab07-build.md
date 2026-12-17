# Lab 07 build note: league database and standings

## What I built
- **P `Courtside-League`**: Aurora PostgreSQL 16.9, one `db.serverless` instance `courtside-league-a` (AZ a), 0-2 ACU, `SecondsUntilAutoPause` 300, Data API on, `ManageMasterUserPassword` (RDS-owned `rds!` secret), SG with no inbound rules, 1-day backups, DESTROY. Snapshot table `courtside-lab07-standings` (on-demand, PK `snapshot`: `standings`, `team#<id>`, each with `as_of` and the response `body`). Standings function on `GET /api/standings`, `GET /api/teams/{team}` reads ONLY the snapshot (`dynamodb:GetItem`; no Data API or secret permission, no cluster in its env), so no public request can wake Aurora; before the first sync both routes answer 200 `state: no-snapshot` with a "run sync" message. DynamoDB `courtside-lab07-games`, on-demand, **no index in the template in either mode** (CFN diffs templates, so the hand-added `by-date` GSI is never touched).
- **S `Session-Proxy`**: reader `courtside-league-b` (L1, tier 1, AZ b) added to the platform cluster; L1 RDS Proxy (SECRETS auth, scram, TLS required) + target group; probe function in the VPC (pg8000 vendored by `pip install --target src/lab07/db_probe/vendor`; synth works without it, the function says what to run); Secrets Manager interface endpoint; SG ingress on the platform DB SG owned by this stack.
- **S `Session-Cache`** (stretch): ElastiCache Serverless Valkey 8 + stdlib RESP/TLS function.
- Publishes `league/cluster-id|cluster-arn|secret-arn|security-group-id|database`, `lab07/cluster-endpoint|reader-endpoint`. Reads `api/*`, `network/*`, `league/*`, `lab07/*`.
- `tools/lab07.py`: env, games, sync (upsert via Data API with a visible "waking the database" retry, then standings + team pages computed in SQL and written to the snapshot with `as_of`), standings, paused, load (`--failover-after`), failback, check dynamo|league|standings|proxy|all, catchup (archive, GSI if missing, sync), cleanup, storm, leaderboard, pitr. Panel `standings.js` shows the `as_of` time and a "run sync" message for `no-snapshot`; refreshes every 5 min (harmless: snapshot only). Fixtures generated with the tool's own snapshot builder, plus `no-snapshot.json`. 18 pytest tests (incl. a guard that the public handler never names the database).
- No faults: both breaks are API actions. CfnDBProxyTargetGroup has the stack tags removed (schema has no Tags).

## Time (core)
P0 5, P1 35 (deploy 15-20 min overlaps DynamoDB work), P2 25 (pause wait overlaps vendoring and reading; the learner then calls the paused DB with `aws rds-data execute-statement`, sees `DatabaseResumingException`, retries, reads `ServerlessDatabaseCapacity`; page explains the snapshot/cache pattern, its freshness trade and when it is wrong; refresh = run `sync` again, `catchup` runs it), P3 25 (deploy 15-25), P4 20, P5 15 (destroy 10-20) = about 2 h. Tight; the pause demo has a fallback (next sitting) because Aurora may wait 20 min after admin operations.

## Idle cost
Storage (MBs; $0.10/GB-month US East) + secret $0.40/month + cents per wake ($0.12/ACU-hour US East). Only the learner's sync/CLI calls, Session-Proxy and Aurora maintenance can wake the cluster; public routes cannot. Session-Proxy: two instances 0.5-2 ACU each, proxy per ACU-hour with 8-ACU minimum, endpoint in 2 AZs.

## Verified this session (docs.aws.amazon.com unless noted)
Auto-pause page: versions (PG 16.3/15.7/14.12/13.15+), 300-86400 s, default 300; proxy, open connections, logical replication, global DB, zero-ETL prevent pause; tier 0/1 readers pause with writer; resume ~15 s (30+ after 24 h); 20 min after admin ops; `ServerlessDatabaseCapacity` 0 while paused; Data API resumes the writer. CDK 2.275 source: `serverlessV2AutoPauseDuration`, version gate, `manageMasterUserPassword`, `attrMasterUserSecretSecretArn`. botocore: `DatabaseResumingException`, `DatabaseUnavailableException`; UpdateTable has no LSI field. Data API limits (writer only, no T classes, scram for PG14+). Proxy needs 2 AZ subnets. Failover <60 s often <30 s; proxy up to 66% faster. Aurora $0.12/ACU-h, $0.10/GB-month (US East); secret $0.40/month (aws.amazon.com pricing).

## Could not confirm (stated softly or not at all on the page)
- Whether RDS Proxy itself needs a VPC route to Secrets Manager: two more doc lookups (proxy credentials page, proxy troubleshooting page) say nothing either way. The endpoint stays because the in-VPC probe function verifiably needs it (it calls GetSecretValue from a subnet with no NAT); the page says the proxy question is undocumented. RDS Proxy per-ACU rate in us-west-2 (8-ACU minimum only from third-party sources); interface endpoint hourly price.
- Exact LSI create-table error text; GSI backfill time; Aurora create time (15-20 min) and Session-Proxy deploy/destroy times.
- Whether instance creation counts as an "admin operation" (20-min pause delay). Data API with `password_encryption` default on Aurora PG 16.9.
- `max_connections` at 2 ACU (stretch X2 says "record what you see"). Valkey major version `8` on Serverless.

## Deploy-time risks
- 16.9 minor version may be deprecated by deploy time (change one line in league-stack.ts).
- Probe TLS uses CERT_NONE (encrypted, unverified) to avoid a downloaded CA bundle; said on the page.
- Deleting the writer if the learner skips `failback` (Aurora should fail over; `check all` catches the result).
- A second interface endpoint for Secrets Manager with private DNS in the arena VPC (another lab's) would clash; none exists today.
- VPC-Lambda ENIs make Session-Proxy destroy slow.
- (Resolved) public calls can no longer wake the DB: the routes read the snapshot only.

## Checker
`check_lab.py 07` passes. False positives worked around, not bent: the checker treats inline `<code>aws …</code>` in prose as a command, and flags a path the page creates (`vendor/`); I added `src/lab07/db_probe/vendor/.gitkeep`. Panel not visually checked in a browser (fixtures served 200 by webdev; `node --check` passes).

## Foundation requests
None blocking. Contract table could list `lab07/…` private params as fine (it does by prefix).
