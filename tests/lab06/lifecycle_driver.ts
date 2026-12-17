// Test driver for infra/lib/lab06/lifecycle.ts, run by test_lab06.py with the repo's own tsx.
// Reads a JSON list of API-dialect rules from the file named on the command line and
// prints, for each, {"ok": <CloudFormation rule>} or {"error": <message>}.
import * as fs from 'fs';
import { loadLifecycleRules, toCfnRule } from '../../infra/lib/lab06/lifecycle';

const cases = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')) as unknown[];
const results = cases.map((rule, i) => {
  try {
    return { ok: toCfnRule('/repo/infra/policies/lab06/film-lifecycle.json', rule, i) };
  } catch (err) {
    return { error: (err as Error).message };
  }
});
const files: Record<string, unknown> = {};
for (const useSolutions of [false, true]) {
  try {
    files[String(useSolutions)] = { ok: loadLifecycleRules(useSolutions) };
  } catch (err) {
    files[String(useSolutions)] = { error: (err as Error).message };
  }
}
process.stdout.write(JSON.stringify({ results, files }));
