/**
 * Lab 5's physical names. The page, tools/lab05.py and the tests use the same strings.
 *
 * Timing rule behind the numbers (exam material): a queue's visibility timeout must
 * be at least the consumer function's timeout (Lambda refuses to create the event
 * source mapping otherwise), and AWS recommends six times it, so a batch that was
 * throttled still has time to be retried before the message reappears.
 */
export const LAB05 = {
  topic: 'courtside-plays',
  scoreboardQueue: 'courtside-lab05-scoreboard',
  playsQueue: 'courtside-lab05-plays',
  notificationsQueue: 'courtside-lab05-notifications',
  dlq: 'courtside-lab05-dlq',
  scoreboardFunction: 'courtside-lab05-scoreboard',
  playsFunction: 'courtside-lab05-plays',
  notificationsFunction: 'courtside-lab05-notifications',
  playsApiFunction: 'courtside-lab05-plays-api',
  playsTable: 'courtside-plays',
  stateMachine: 'courtside-final-whistle',
  finalRule: 'courtside-final-whistle',
  dlqAlarm: 'courtside-lab05-dlq-not-empty',
  deliveryAlarm: 'courtside-lab05-delivery-failed',
  /** Consumer function timeout, seconds. */
  functionTimeoutS: 5,
  /** Queue visibility timeout, seconds: 6 x the function timeout. */
  visibilityTimeoutS: 30,
  /** Receives before SQS moves a message to the dead-letter queue (AWS recommends at least 5 with Lambda). */
  maxReceiveCount: 5,
  /** Records per Lambda invocation. */
  batchSize: 10,
  /** Ceiling on concurrent invocations per event source mapping (2 is the minimum AWS accepts). */
  maxConcurrency: 2,
} as const;
