# Lab 11 build note: the shot-chart data lake

## What I built
- **P: `Courtside-Lake`** (`infra/lib/lab11/lake-stack.ts`, names in `names.ts`): lake bucket `courtside-lake-<acct>-<region>` (BPA, SSE-S3, lifecycle: `athena-results/` 1 day, `lake/errors/` 14 days); Glue databases `courtside_lake` and `courtside_lake_crawled`; tables `shots` (Parquet, partition key `dt`, partition projection, fixed range 2026-10-01..2027-09-30) and `shots_raw` (OpenX JSON, unpartitioned); Firehose `courtside-shots` (Direct PUT, dynamic partitioning with inline jq `{dt: .timestamp[0:10]}`, OpenX to Parquet/Snappy using `shots`' schema, buffer 64 MiB / 60 s, source backup to `lake/shots/json/`, errors to `lake/errors/!{firehose:error-output-type}/…`, error logging to `/aws/kinesisfirehose/courtside-shots`); SNS subscription on `plays/topic-arn` (protocol firehose, raw delivery, filter `type=shot`, its own role); on-demand crawler (own database, prefix `crawled_`); Athena workgroup `courtside-lake` (enforced, results location, 100 MB scan cutoff); λ `courtside-lab11-shot-zones` behind `GET /api/shots/zones`, which may only `s3:GetObject` `published/shot-zones.json` (plus `ListBucket` on that exact prefix so a missing key is 404, not 403). Publishes `lake/bucket`, `lake/database`, `lake/workgroup`; reads `plays/topic-arn`, `api/id`, `api/url`.
- **S: `Session-Stream`** (stretch X3): 1 provisioned shard + a KinesisStreamAsSource Firehose to `lake/stream-compare/`. Reads `lake/bucket`.
- Fault `no-glue-access`: Firehose role without `infra/policies/lab11/firehose-glue.json` (solution copy in `lab11-solutions/`).
- `tools/lab11.py`: env, shoot (`--day`, `--all`, `--drift`, `--via kds`, `--no-wait`), crawl, query (named or `--sql`), publish, replay, check deploy|delivery|query|partitions|publish|all, catchup. `src/lab11/shot_zones/`, panel `src/web/panels/shots.js` (SVG half court, team buttons, table) and fixtures, `tests/lab11/` (14 tests).

## Partitioning choice
Dynamic partitioning with inline jq on the record's game date. Arrival-time prefixes would put a bulk load under one date. Lambda partition keys = more code and cost; Glue ETL rewrite = second copy + job. The page explains it and the "only at creation, never off" rule. Platform table uses **partition projection** permanently; the break (a) is shown on the crawler's catalog-partitioned table, fixed by crawler re-run (day 2026-12-03) then `MSCK REPAIR TABLE` the learner writes (day 2026-12-06). This needs `shoot` to hold back the last two game days by default.

## Data volume
Season = 5,122 shots, 1.66 MB JSON lines; default load 4,282 shots / 1.38 MB; one game day ~415-450 shots. Publish dedups on `event_id` (replays of g005 and 2026-11-03 are deliberate duplicates), so it should publish exactly 5,122 shots / 24 games.

## Time (core ~2 h)
P0 5 · P1 25 (deploy 3-5, game 2, shoot 2-3) · P2 10 · P3 15 · P4 25 (two shoots, one crawl) · P5 25 (fault deploy 1, shoot waits 6 min, fix deploy 1, replay 2) · P6 10 · P7 10. Stretch: X1 reading (Lake Formation changes account-wide catalog access, too risky on the platform account), X2 drift, X3 KDS session stack.

## Lab 5 replays
Part 1 replays g005 with `lab05.py play --game g005 --pace fast` (resets and replays to the same score) and then `lab05.py approve --game g005`, so no final-whistle execution is left waiting. Catchup plays no Lab 5 games.

## Catchup
Loads every game day with no Parquet object yet (waits for delivery), then publishes if it loaded anything or no snapshot exists. Does not crawl.

## Cost while idle: nothing
Firehose: no hourly charge for Direct PUT; $0.029/GB ingested (5 KB rounding), $0.018/GB conversion, DP $0.02/GB + $0.005/1000 objects + $0.07/JQ hour (Firehose pricing page). Glue catalog first 1M objects and requests free; crawler $0.44/DPU-hour by the second (Glue pricing page). Athena per byte, 10 MB minimum (not re-fetched; no dollar figure stated).

## Not confirmed (sources: docs pages this session; marked here)
- Crawler minimum run time: pricing page no longer states it; page says "long quoted as 10 minutes", plans up to ~$0.15/run.
- Whether SNS raw-delivery records to Firehose are newline-delimited in the S3 backup. `shoot` adds `\n`; SNS-delivered shots (g005) may be concatenated, so `shots_raw` could under-count g005 (OpenX `ignore.malformed.json` set). Part 3 says why the counts might differ; verify.
- That source backup works together with dynamic partitioning + format conversion (docs do not say it does not).
- What Firehose does with records when Glue access is denied (immediate error prefix vs retries first). Page hedges.
- Crawled table names `crawled_parquet` / `crawled_json` (derived from folder names).
- Athena reads `shots_raw`'s arrival-time subfolders recursively.
- Lake Formation stretch is description only.

## Deploy-time risks
Firehose creation racing its role policy (stream depends on DefaultPolicy); SNS subscription confirmation for firehose protocol (no confirmation expected with a role); jq string slice on jq 1.6; MSCK with a database-qualified table name; `check delivery` takes up to 6 min if broken.

## Checker
`check_lab.py 11 -v`: all 11 checks pass; 4 cfn-lint W3005 warnings from CDK-generated DependsOn. No false positives. No foundation requests.
