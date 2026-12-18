import { execFileSync } from "node:child_process";
import {
  existsSync,
  readFileSync,
  writeFileSync,
  renameSync,
  chmodSync,
} from "node:fs";
import { resolve } from "node:path";
const git = (...args: string[]) =>
  execFileSync("git", args, { encoding: "utf8" }).trim();
const mode = process.argv[2];
if (mode !== "block" && mode !== "publish")
  throw Error("Specify block or publish");
if (process.argv[3]) process.chdir(process.argv[3]);
if (git("rev-parse", "--show-toplevel") !== process.cwd())
  throw Error("Run at repository root");
const dir = git("rev-parse", "--path-format=absolute", "--git-common-dir");
const hook = resolve(dir, "hooks/pre-push");
if (
  git("rev-parse", "--path-format=absolute", "--git-path", "hooks/pre-push") !==
  hook
)
  throw Error("Custom hooks path; review before installing");
const block =
  '#!/bin/sh\necho "Frontier: this clone cannot push" >&2\nexit 1\n';
const script =
  mode === "block"
    ? block
    : readFileSync(new URL("./guard-push", import.meta.url), "utf8");
if (existsSync(hook) && readFileSync(hook, "utf8") !== script)
  throw Error("Existing hook differs; refusing to overwrite");
if (mode === "publish") {
  if (
    git("remote", "get-url", "--all", "--push", "origin") !==
      "https://github.com/AbsurdMirror/qiufeng-agent-os.git" ||
    git("branch", "--show-current") !== "frontier"
  )
    throw Error("Wrong destination or checkout");
  git(
    "merge-base",
    "--is-ancestor",
    "d4dfe9256a2c8f917df0649b0af3f2c909c3a057",
    "HEAD",
  );
}
const temp = hook + ".tmp-" + process.pid;
writeFileSync(temp, script, { flag: "wx" });
chmodSync(temp, 0o755);
renameSync(temp, hook);
git("config", "--local", "push.default", "nothing");
git("config", "--local", "push.followTags", "false");
if (mode === "publish") {
  git(
    "config",
    "--local",
    "--replace-all",
    "remote.origin.fetch",
    "+refs/heads/frontier:refs/remotes/origin/frontier",
  );
  git("config", "--local", "remote.origin.tagOpt", "--no-tags");
}
console.log(mode, hook);
