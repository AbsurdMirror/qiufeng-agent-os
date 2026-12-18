import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  mkdirSync,
  readFileSync,
  writeFileSync,
  renameSync,
  rmdirSync,
} from "node:fs";
import { rebuildBundle } from "./bundle.ts";
import { snapshot } from "../src/context.ts";
const root = ".local/maintenance";
mkdirSync(root, { recursive: true });
const lock = root + "/running";
mkdirSync(lock);
const git = (...args: string[]) =>
  execFileSync("git", args, { encoding: "utf8" }).trim();
const digest = (file: string) =>
  createHash("sha256").update(readFileSync(file)).digest("hex");
function save(data: object) {
  const json = JSON.stringify({ utc: new Date(), ...data }, null, 2);
  writeFileSync(root + "/latest.tmp", json);
  renameSync(root + "/latest.tmp", root + "/latest.json");
  console.log(json);
}
try {
  const head = git("rev-parse", "HEAD");
  if (git("status", "--porcelain")) {
    save({
      head,
      status: "dirty",
      message: "Uncommitted files present. No automated changes.",
    });
    process.exitCode = 2;
  } else {
    const actions = snapshot()
      .filter((r) => r.kind === "task")
      .map((r) => r.id);
    for (const script of ["health", "test"])
      execFileSync("npm", ["run", script], {
        stdio: "inherit",
        timeout: 120000,
      });
    if (git("rev-parse", "HEAD") !== head || git("status", "--porcelain"))
      throw Error("Workspace changed during checks");
    const file = root + "/" + head + ".bundle";
    rebuildBundle(process.cwd(), file);
    if (git("rev-parse", "HEAD") !== head)
      throw Error("HEAD changed during backup");
    save({ head, status: "passed", actions, file, sha256: digest(file) });
  }
} catch (error) {
  save({ status: "failed" });
  throw error;
} finally {
  rmdirSync(lock);
}
