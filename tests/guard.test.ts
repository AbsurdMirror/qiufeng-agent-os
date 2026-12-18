import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
test("ordinary Git pushes cannot change unrelated refs or rewrite Frontier", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "frontier-policy-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const remote = join(cwd, "test.git");
  const git = (...args: string[]) =>
    execFileSync("git", args, { cwd, encoding: "utf8", stdio: "pipe" }).trim();
  git("init", "-q", "-b", "frontier");
  git("config", "user.name", "Test");
  git("config", "user.email", "test@example.org");
  git("init", "--bare", "-q", remote);
  git("remote", "add", "origin", remote);
  let number = 0;
  const commit = () =>
    git("commit", "--allow-empty", "-qm", "fixture-" + ++number);
  commit();
  const base = git("rev-parse", "HEAD");
  git("push", "origin", "frontier", "frontier:main", "frontier:DEV");
  const hook = readFileSync("ops/guard-push", "utf8")
    .replace("https://github.com/AbsurdMirror/qiufeng-agent-os.git", remote)
    .replace("d4dfe9256a2c8f917df0649b0af3f2c909c3a057", base);
  writeFileSync(join(cwd, ".git/hooks/pre-push"), hook, { mode: 0o755 });
  const refs = () => git("--git-dir", remote, "show-ref");
  function refuse(...args: string[]) {
    const before = refs();
    const r = spawnSync("git", ["push", ...args], { cwd, encoding: "utf8" });
    assert.notEqual(r.status, 0, args.join(" "));
    assert.match(r.stderr, /Frontier: push refused/);
    assert.equal(refs(), before);
  }
  commit();
  git("tag", "test-tag");
  refuse("origin", "frontier:main");
  refuse("origin", "frontier:DEV");
  refuse("origin", "frontier:other");
  refuse("origin", "frontier", "frontier:main");
  refuse("origin", ":frontier");
  refuse("origin", ":main");
  refuse("origin", "--tags");
  refuse(remote, "frontier");
  git("push", "origin", "frontier");
  assert.equal(
    git("--git-dir", remote, "rev-parse", "frontier"),
    git("rev-parse", "HEAD"),
  );
  git("switch", "-qc", "side", base);
  commit();
  refuse("origin", "side:frontier");
  git("branch", "-f", "frontier", "side");
  git("switch", "-q", "frontier");
  refuse("--force", "origin", "frontier");
  assert.equal(git("--git-dir", remote, "rev-parse", "main"), base);
});
test("a blocked clone refuses even explicit push and preserves existing hooks", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "frontier-block-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const install = () =>
    execFileSync(
      process.execPath,
      [resolve("ops/install-guard.ts"), "block", cwd],
      { stdio: "pipe" },
    );
  execFileSync("git", ["init", "-q", cwd]);
  install();
  const hook = join(cwd, ".git/hooks/pre-push");
  assert.equal(spawnSync(hook, ["origin", "local"], { cwd }).status, 1);
  writeFileSync(hook, "existing");
  assert.throws(install);
  assert.equal(readFileSync(hook, "utf8"), "existing");
});
