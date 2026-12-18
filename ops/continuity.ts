import { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { uptime } from "node:os";
import { execFileSync } from "node:child_process";
const path = ".local/wake/";
const db = new DatabaseSync(path + "challenge.sqlite", { readOnly: true });
const id = db.prepare("SELECT id FROM probe").get()?.id;
db.close();
if (typeof id !== "string") throw Error("Missing probe");
const sample = {
  utc: new Date().toISOString(),
  fingerprint: createHash("sha256").update(id).digest("hex"),
  uptime: uptime(),
  head: execFileSync("git", ["rev-parse", "HEAD"], { encoding: "utf8" }).trim(),
};
if (process.argv.includes("--baseline")) {
  writeFileSync(path + "baseline.json", JSON.stringify(sample), { flag: "wx" });
  console.log(sample);
} else {
  const baseline = JSON.parse(readFileSync(path + "baseline.json", "utf8"));
  if (sample.fingerprint !== baseline.fingerprint)
    throw Error("Probe data changed");
  const elapsed = (Date.parse(sample.utc) - Date.parse(baseline.utc)) / 1000;
  const report = {
    ...sample,
    elapsed,
    uptimeDelta: sample.uptime - baseline.uptime,
    headChanged: sample.head !== baseline.head,
  };
  writeFileSync(
    path + "continuity-" + Date.now() + ".json",
    JSON.stringify(report),
  );
  console.log(report);
}
