# Lab 05 build note · The play-by-play pipeline

## What was built
- **Platform stack `Courtside-PlayByPlay`** (`infra/lib/lab05/`: `register.ts`, `play-by-play-stack.ts`, `names.ts`): SNS topic `courtside-plays`; SQS queues `courtside-lab05-scoreboard|plays|notifications` (VT 30 s, maxReceiveCount 5) and one shared DLQ `courtside-lab05-dlq`; raw-delivery subscriptions (notifications filtered on `type=shot`, `scoring=true`); four Python functions (`src/lab05/scoreboard|plays|notifications|plays_api`), consumers on SqsEventSource with batch 10, `reportBatchItemFailures`, `maxConcurrency` 2, timeout 5 s; plays table `courtside-plays` (`game_id` S + `seq` N, TTL `expires_at` for drill items); route `GET /api/plays/{game_id}`; EventBridge rule `courtside-final-whistle` (source `courtside.scoreboard`, detail-type `Game final`) → Standard state machine `courtside-final-whistle` (DynamoDB GetItem → `events:putEvents.waitForTaskToken` with 1-day timeout → Choice → DynamoDB PutItem at `seq` 0); two alarms (DLQ depth, SNS `NumberOfNotificationsFailed`). No session stacks.
- Publishes `plays/topic-arn`, `plays/table`; reads `scores/table`, `api/id`, `api/url`.
- Policies: `infra/policies/lab05/notifications-queue.policy.json` (starter lacks the SNS statement), worked answer in `lab05-solutions/`; `game-final.event.json` (sample event for `test-event-pattern`).
- Fault: `careless-plays`. API break/restore: `visibility` (scoreboard queue VT 2 s + `WORK_MS=3000` on the scoreboard function).
- Tool `tools/lab05.py`: env, play, approve, deliveries, check (deploy|play|notifications|dlq|visibility|whistle|all), break/restore, catchup. Panel `src/web/panels/plays.js` + fixtures `src/web/dev-fixtures/plays/`. Tests `tests/lab05/` (21).
- Scoreboard consumer writes exactly the contract item: `SET home_score, away_score, last_seq, status, updated_at` with `attribute_exists(game_id) AND (attribute_not_exists(last_seq) OR last_seq < :seq)`; traced against `tools/lab00.py seed` (all games seeded with `last_seq` 0).

## Play event format (interface for Lab 11)
- **Body**: the `gamesim.simulate_game` event, unchanged, as compact JSON (`game_id, seq, event_id, period, clock, timestamp, team, player, player_id, type, home_score, away_score` + type-specific fields; shots add `zone, made, points, shot_value, distance_ft, x, y`). One SNS message per play, published with `PublishBatch` (≤10).
- **Message attributes** (set by `lab05.attributes()`):
  | Name | Type | Example | Present |
  |---|---|---|---|
  | `game_id` | String | `g007` | always |
  | `type` | String | `shot` | always (one of `gamesim.EVENT_TYPES`) |
  | `team` | String | `falcons` | when the play has a team |
  | `scoring` | String | `true` / `false` | always; true = made shot with whole-number points |
  | `points` | Number | `3` | only when `scoring` is true |
- A second subscriber needs only its own subscription and filter, e.g. Lab 11's Firehose: `{"type": ["shot"]}` (attribute scope, the default). Subscribe with raw delivery to receive the body as is. The poison play has `type=shot`, `scoring=false`, so a shots filter will receive it; Lab 11 should drop events where `gamesim.is_malformed` is true.

## Time (core, on paper)
P0 5 · P1 15 (deploy 3-4 min) · P2 15 (2-min game) · P3 15 (1-min deploy) · P4 25 (two 1-min deploys, ~2.5 min to DLQ; alarm may lag up to ~15 min, page says carry on) · P5 15 · P6 15 · P7 5 = **1 h 50**. Stretch: FIFO by CLI (X1); Cognito/JWT authorizer is a design exercise only (X2), not built, to stay in budget.

## Idle cost
Nothing billed hourly: SNS/SQS/Lambda/DynamoDB on-demand/EventBridge/Step Functions Standard are per request or transition. Two alarms count against the shared free allowance. Billing guard passed.

## Facts not confirmed (or only partly)
- That SNS's `NumberOfNotificationsFailed` increments promptly for an SQS policy refusal (docs: client errors not retried; metric increments "when SNS stops attempting" for SQS). Likely, not proven.
- Whether SQS's `NumberOfMessagesSent` counts SNS deliveries (page avoids relying on it).
- Task token extraction: `approve` reads it from `TaskScheduled.parameters` (`Entries[0].Detail.task_token`) in execution history; shape inferred, handled both object and string Detail.
- `ApproximateReceiveCount` and deletion with a stale receipt handle on a standard queue during the visibility break: assumed deletes still succeed, so each play is received about twice, not looping. maxReceiveCount 5 gives margin; page says some plays may reach the DLQ and how to redrive.
- Alarm timing for an inactive DLQ ("up to ~15 min") from SQS docs on inactive queues; exact lag unknown.
- FIFO numbers in X1 (300 TPS per action, 3,000 with batching) from memory.
- `check deploy` filter policy echo and `describe-rule` pattern key order: expected blocks describe them rather than quote them.

## Deploy-time risks
- Lambda creating three SQS mappings needs VT ≥ function timeout (30 ≥ 5: fine).
- PolicyFiles inserts CFN tokens into the notifications queue policy JSON; synth is clean, but the starter policy (owner-only) must be accepted by SQS as a non-empty policy.
- Step Functions `DynamoGetItem` resultSelector assumes the item exists with N/S attributes; a missing game would fail the execution (only real games produce `Game final`).
- Live pace relies on ~120 PublishBatch calls; one transient SNS failure is retried once, then the tool stops.
- With the `visibility` break active and low account concurrency, the fast game may take ~2 min; `wait_final` allows 300 s.

## Checker
`python tools/check_lab.py 05` passes. Warnings: cfn-lint W3005 on CDK-generated DependsOn (not ours); the CLI checker cannot validate `--start-time "$(date …)"` values (expected false positive).

## Foundation requests
None required. Nice to have: a `labkit.optional_outputs` (Lab 4 wrote its own).
