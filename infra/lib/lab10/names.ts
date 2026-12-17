/**
 * Lab 10's physical names. The page, tools/lab10.py and the tests use the same strings.
 */
export const LAB10 = {
  /** Session-GameDay's Auto Scaling group. */
  asgName: 'courtside-lab10-gameday',
  /** Courtside-Ops' three metric alarms (inside the free allowance of ten, with Lab 5's two). */
  apiAlarm: 'courtside-ops-api-5xx',
  functionsAlarm: 'courtside-ops-function-errors',
  backlogAlarm: 'courtside-ops-scoreboard-backlog',
  /** The stretch composite alarm, created by hand with the CLI (it is not in the free allowance). */
  compositeAlarm: 'courtside-ops-site-down',
  dashboard: 'courtside-ops',
  /** The table the learner restores the scores table into (Part 2). Never in a stack. */
  restoredTable: 'courtside-scores-restored',
} as const;
