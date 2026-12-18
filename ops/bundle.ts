import { execFileSync } from "node:child_process";
import { mkdtempSync, renameSync, rmSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
function git(cwd: string, ...args: string[]) {
  return execFileSync("git", args, {
    cwd,
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  }).trim();
}
function refs(dir: string) {
  return git(
    dir,
    "for-each-ref",
    "--sort=refname",
    "--format=%(refname) %(objectname)",
    "refs/heads",
    "refs/tags",
  );
}
export function verifyBundle(repo: string, file: string) {
  const dir = mkdtempSync(join(dirname(file), "verify-"));
  try {
    git(repo, "bundle", "verify", resolve(file));
    git(repo, "clone", "--mirror", resolve(file), dir);
    git(dir, "fsck", "--full", "--strict");
    if (
      git(dir, "rev-parse", "HEAD") !== git(repo, "rev-parse", "HEAD") ||
      refs(repo) !== refs(dir)
    )
      throw Error("Restored references differ");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
}
export function rebuildBundle(repo: string, file: string) {
  const temp = mkdtempSync(join(dirname(file), "build-"));
  const candidate = resolve(temp, "verified.bundle");
  try {
    git(repo, "bundle", "create", candidate, "HEAD", "--branches", "--tags");
    verifyBundle(repo, candidate);
    renameSync(candidate, file);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
}
