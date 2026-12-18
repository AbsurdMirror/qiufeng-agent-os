import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  mkdtempSync,
  rmSync,
  truncateSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { rebuildBundle, verifyBundle } from "../ops/bundle.ts";
test("isolated restore detects stale tags and truncated Git objects", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "bundle-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const git = (...args: string[]) => execFileSync("git", args, { cwd });
  git("init", "-q", "-b", "main");
  git(
    "-c",
    "user.name=Test",
    "-c",
    "user.email=test@example.org",
    "commit",
    "--allow-empty",
    "-qm",
    "test",
  );
  const file = join(cwd, "test.bundle");
  rebuildBundle(cwd, file);
  git("tag", "same-head");
  assert.throws(() => verifyBundle(cwd, file));
  rebuildBundle(cwd, file);
  truncateSync(file, statSync(file).size - 64);
  assert.throws(() => verifyBundle(cwd, file));
  rebuildBundle(cwd, file);
  verifyBundle(cwd, file);
});
test("checkpoint rejects empty files and includes WAL transactions", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "checkpoint-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const run = () =>
    execFileSync(process.execPath, [resolve("ops/checkpoint.ts"), "game.db"], {
      cwd,
      encoding: "utf8",
      stdio: "pipe",
    }).trim();
  const path = join(cwd, "game.db");
  writeFileSync(path, "");
  assert.throws(run, /no application tables/);
  const db = new DatabaseSync(path);
  t.after(() => db.close());
  db.exec(
    "PRAGMA journal_mode=WAL; CREATE TABLE world(turn INTEGER); INSERT INTO world VALUES(37)",
  );
  const copy = new DatabaseSync(join(cwd, run(), "state.sqlite"), {
    readOnly: true,
  });
  try {
    assert.equal(copy.prepare("SELECT turn FROM world").get()?.turn, 37);
  } finally {
    copy.close();
  }
});
