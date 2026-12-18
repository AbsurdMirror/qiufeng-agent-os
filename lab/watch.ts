import { Cron } from "croner";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { mkdirSync, writeFileSync } from "node:fs";
const run = promisify(execFile);
mkdirSync(".local", { recursive: true });
async function check() {
  try {
    await run(process.execPath, ["lab/handoff.ts"], { timeout: 30000 });
    await run(process.execPath, ["src/doctor.ts"], { timeout: 30000 });
    writeFileSync(
      ".local/health.json",
      JSON.stringify({ at: new Date(), status: "ok" }),
    );
  } catch {
    writeFileSync(
      ".local/health.json",
      JSON.stringify({ at: new Date(), status: "failed" }),
    );
    if (!process.argv.includes("--watch")) process.exitCode = 1;
  }
}
await check();
if (process.argv.includes("--watch"))
  new Cron("*/15 * * * *", { protect: true }, check);
