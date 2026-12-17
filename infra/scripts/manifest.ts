/**
 * Prints, as JSON on stdout, every lab's stacks (id and Region) and faults:
 *
 *   (cd infra && npx tsx scripts/manifest.ts)
 *   {"lab01": {"stacks": [{"id": "Courtside-Vault", "region": "us-west-2", "kind": "platform"}],
 *              "faults": [], "retires": [], "solutions": false}, …}
 *
 * `kind` is the LabStack's kind; a stack that is not a LabStack counts as `platform`.
 *
 * Honours COURTSIDE_LABS. Nothing else goes to stdout (tools parse it); anything a
 * lab logs while registering is sent to stderr. No AWS calls, no files written.
 */
import * as os from 'os';
import * as path from 'path';
import * as fs from 'fs';
import * as cdk from 'aws-cdk-lib';
import { contextForLab, labContextFromApp, loadLabs } from '../lib/shared/lab-context';
import { LabStack } from '../lib/shared/lab-stack';

// Keep stdout for the JSON alone.
console.log = (...args: unknown[]) => console.error(...args);
console.info = console.log;

const outdir = fs.mkdtempSync(path.join(os.tmpdir(), 'courtside-manifest-'));
try {
  type Entry = {
    stacks: { id: string; region: string; kind: string }[];
    faults: string[];
    retires: string[];
    /** lab.config.json lists this lab in solutionsFor (the config, not the -c flag). */
    solutions: boolean;
  };
  const manifest: Record<string, Entry> = {};
  for (const lab of loadLabs(process.env.COURTSIDE_LABS)) {
    // One app per lab, so each stack is attributed to the lab that registered it.
    const app = new cdk.App({ outdir, autoSynth: false });
    const ctx = labContextFromApp(app);
    lab.register(app, contextForLab(ctx, lab.id));
    const stacks = app.node.findAll()
      .filter((c): c is cdk.Stack => cdk.Stack.isStack(c))
      .map((s) => ({ id: s.stackName, region: s.region, kind: s instanceof LabStack ? s.kind : 'platform' }));
    manifest[lab.id] = {
      stacks, faults: [...lab.faults], retires: [...lab.retires], solutions: ctx.lab.solutionsFor.includes(lab.id),
    };
  }
  process.stdout.write(JSON.stringify(manifest, null, 2) + '\n');
} finally {
  fs.rmSync(outdir, { recursive: true, force: true });
}
