// Type-check the app. The vendored SDS code (src/sds, unmodified upstream) has known type
// errors in Button.tsx / AnchorOrButton.tsx (an anchor-or-button props union) that do not
// affect the build; they are reported but only errors in our own files fail the check.
import { spawnSync } from "node:child_process";

const run = spawnSync("npx", ["tsc", "--noEmit", "--pretty", "false"], {
  encoding: "utf8",
  shell: true,
});
const lines = (run.stdout + run.stderr).split(/\r?\n/).filter((l) => /error TS\d+/.test(l));
const vendored = lines.filter((l) => l.startsWith("src/sds/"));
const ours = lines.filter((l) => !l.startsWith("src/sds/"));
if (vendored.length) console.log(`note: ${vendored.length} known type errors in vendored SDS code (ignored)`);
for (const l of ours) console.error(l);
console.log(ours.length ? `FAIL: ${ours.length} type errors` : "typecheck OK");
process.exit(ours.length ? 1 : 0);
