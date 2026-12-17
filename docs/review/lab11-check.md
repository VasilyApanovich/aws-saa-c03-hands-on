# Lab 11 cold-read check · The shot-chart data lake

## Verdict
A learner can follow the lab end to end. The design is sound: the public route reads a snapshot, partition projection matches the dynamic-partitioning prefix, and the faults behave as described. What I found were deploy-time risks in IAM trust conditions, a 403-instead-of-404 bug in the public function, a data-pollution path from Lab 5's drill plays, and claims that went beyond the evidence. `check_lab.py 11` passes (11/11, 4 W3005 warnings from CDK-generated DependsOn). `pytest tests/lab11 tests/web`: 36 pass.

## The eight questions
1. **In place?** Yes. Part 0 needs `api/*` (Lab 0) and `plays/topic-arn` (Lab 5). Every part's variables come from `eval "$(python tools/lab11.py env)"` in that part, or from a line in the same block. Part 4 needs the two days that `shoot` holds back, and Part 6 needs all 12 days, which Parts 1 and 4 load.
2. **Names exist?** Yes. Output keys, the stream, the tables, the crawler, the workgroup, the function, the log group and the check labels match `lake-stack.ts`, `names.ts` and `lab11.py`. The parameters it reads (`plays/topic-arn`, `api/id`, `api/url`) are what Labs 0 and 5 publish.
3. **Code matches prose?** Mostly. g005 replays carry `tipoff` (Lab 5's `simulate_game` defaults it), so they land in `dt=2026-11-09`. Event ids are identical, so `DISTINCT event_id` yields exactly 5,122 shots and 24 games. The jq slice of `timestamp` gives `yyyy-MM-dd`, which matches `projection.dt.format` and `storage.location.template`. Every gamesim shot field is a table column. Missing fields become null and extra fields (X2 drift) are dropped. Fixed: the publish SQL, the simulate command and the error-code text (see Changes).
4. **AWS behaviour checked:** see "Looked up".
5. **Breaks.** (a) The crawler's table is catalog-partitioned with Hive-style `dt=` folders. A new day is invisible until a re-crawl or `MSCK REPAIR TABLE`, which works on `key=value` folders. Projection on `shots` sees the day at once. (b) The `no-glue-access` fault changes only the role's DefaultPolicy, so CloudFormation never calls UpdateDeliveryStream. The deploy succeeds and conversion fails at runtime. The fix is a plain redeploy, `check delivery` proves it with a probe record, and the platform is healthy afterwards.
6. **Billing.** Courtside-Lake holds nothing with an hourly charge. Session-Stream (a Kinesis shard) is destroyed in X3, and `courtside.py status` lists Kinesis streams and `Session-*` stacks. Teardown can empty and delete the lake: the bucket has autoDeleteObjects, Glue DeleteDatabase drops the crawler's tables, and the workgroup has recursiveDeleteOption.
7. **catchup** loads every game day with no Parquet yet, waits for delivery, and publishes when needed. That covers what later labs rely on: the lake parameters, a lake with data and a published result. It does not crawl, which is correct.
8. **Two hours?** No. About 2 h 20 (table below). Chip changed to "About 2¼ hours".

## Changes (all inside Lab 11's paths)
1. `lake-stack.ts`: the Firehose role's trust used `aws:SourceAccount`. It now uses `sts:ExternalId` = account, the form Firehose's documentation shows. The SNS subscription role's trust had an `aws:SourceAccount` condition that the SNS documentation does not show. It is now the bare `sns.amazonaws.com` principal, exactly as documented. If either service did not send that key, the stream create or every SNS delivery would fail with AccessDenied.
2. `lake-stack.ts`: the zones function's `s3:ListBucket` had an `s3:prefix` condition. That key exists only on list requests, so before publish a missing snapshot most likely came back as 403, which made the handler throw (500 on the public route) instead of answering `no-snapshot`. The condition is removed.
3. `names.ts`: `seq` is now `bigint`. Lab 5's `check` publishes a drill shot whose `seq` is a millisecond timestamp (about 1.7e12), which overflows `int`. Under `int` it would fail conversion (error prefix, and a possible false fail in `check delivery`) or arrive as null.
4. `lab11.py` publish SQL now has `AND game_id NOT LIKE 'drill-%'`. Every Lab 5 check that runs after Lab 11 puts a falcons drill shot in the lake, which would make the published total 5,123 shots. The page and a test are updated to match.
5. Page p1-s2: a callout for the likeliest first-deploy failure: CreateDeliveryStream checks the role's Glue access, and the policy may not have propagated yet. The fix is to wait and redeploy.
6. Page p1-s3: `approve` can run before the final-whistle execution starts. The page now says to run it again after ten seconds.
7. Page p5-s2: the simulate command now passes the table ARN with `--resource-arns`. Without it, the simulator checks `*`, which matches no statement scoped to the table, so it showed `implicitDeny` even after the fix. `s3:PutObject` is dropped from it, an expected block is added, and the account id is set once in `$ACCOUNT`. The error code `DataFormatConversion.AccessDenied`, which the author did not confirm, is softened here and in "Say it back".
8. Page Part 3: the newline callout now says what the documentation shows (SNS messages to Firehose land one per line in the documented example, which is for non-raw delivery) and that the raw-delivery case is unconfirmed. The exam-trap dollar figure is now consistent. Cost callout: $5 per TB for Athena.
9. Time: lab map P1 30, P4 30, P5 30. Chip "About 2¼ hours".

## Looked up (docs.aws.amazon.com / aws.amazon.com / re:Post)
- Firehose pricing: $0.029/GB ingested in 5 KB increments, conversion $0.018/GB, dynamic partitioning $0.020/GB + $0.005 per 1,000 objects + $0.07 per jq hour. Confirmed.
- Glue pricing: crawler $0.44 per DPU-hour, billed by the second, no minimum stated. Catalog: the first 1M objects and 1M requests are free. Confirmed. The page already marks the "10-minute minimum" as unconfirmed.
- Athena pricing: $5/TB. The 10 MB minimum is stated on the page section about federated queries. It is widely applied to S3 queries too, but treat it as lightly verified.
- SNS Firehose prerequisites: the documented trust policy has no condition. The S3 archive-format page shows newline-separated messages (with raw delivery off).
- Firehose backup settings: source record backup is supported with format conversion. Nothing says it is excluded with dynamic partitioning.
- Format-conversion errors: unparseable records go to the error prefix as a JSON document. re:Post: CreateDeliveryStream fails with "Access was denied when calling Glue" if the role lacks access.
- Dynamic partitioning: can only be enabled at creation, never disabled, and needs an error prefix. Confirmed.

## Still unverifiable without deploying
- Whether raw-delivered SNS messages end with a newline in the backup. If they do not, `shots_raw` under-counts g005 (the page says so) and the crawler may classify the affected JSON file oddly.
- Whether an access-denied schema read writes records to the error prefix at once or retries first. The page and the tool hedge.
- Dynamic partitioning, format conversion and source backup together in one stream (allowed as far as the documentation says).
- `MSCK REPAIR TABLE db.table` with a qualified name. The crawled table names `crawled_parquet` / `crawled_json`. The exact log `errorCode`.
- Real timings: the crawler start-up, and Firehose's per-partition flush (about 1.5× the 60 s interval).

## Likeliest first-deploy failure
CreateDeliveryStream rejects the stream because the Firehose role's new Glue statement has not propagated yet ("Access was denied when calling Glue"). The stack rolls back. Recovery: wait about a minute and redeploy. The page now says so.

## Timing (core)
| Part | Min | What takes the time |
|---|---|---|
| 0 | 5 | sign in, ready |
| 1 | 30 | read the stack 10, deploy 3–5, g005 replay 3, shoot plus delivery wait 3–6, inspect |
| 2 | 10 | crawler 2–4 |
| 3 | 15 | three queries, writing one |
| 4 | 30 | two shoots (2–3 each), a re-crawl, MSCK, projection |
| 5 | 30 | fault deploy 1–2, a 6-minute failing wait, diagnose, write, redeploy and wait 1, replay plus probe 3–5 |
| 6 | 10 | publish, open the site |
| 7 | 10 | `check all` 3–5, status |
| **Total** | **≈140** | |

## Cost
Idle: about $0 a month. A few MB in S3 is fractions of a cent, and the Glue catalog is inside the free tier. A sitting costs well under $0.10, most of it the crawler runs (at most about $0.15 each if a 10-minute minimum applies). Session-Stream (stretch): one provisioned shard billed per shard-hour (price not checked). Destroy it in X3.

## Shared code: no defect found
`lab05.py approve` could wait a few seconds for a fresh execution instead of answering "Nothing is waiting". That would be a convenience, not a bug.
