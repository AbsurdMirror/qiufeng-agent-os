import test from "node:test";
import assert from "node:assert/strict";
import { snapshot } from "../src/context.ts";
import { impact, search } from "../src/library.ts";
import { readFileSync, existsSync } from "node:fs";
test("dependency links follow replacements and reject untracked tasks", () => {
  const rows = [
    { id: "R7", kind: "requirement", note: "first" },
    { id: "T8", kind: "task", note: "second", links: ["R7"] },
    { id: "R9", kind: "requirement", note: "revision", replaces: "R7" },
  ];
  const list = snapshot(rows.map((r) => JSON.stringify(r)).join("\n"));
  assert.deepEqual(
    impact("R9", list)
      .map((r) => r.id)
      .sort(),
    ["R9", "T8"],
  );
  assert.throws(() => snapshot(JSON.stringify(rows[1])));
});
test("local sources and bilingual lookup", () => {
  const sources = JSON.parse(readFileSync("knowledge/sources.json", "utf8"));
  for (const { files } of Object.values(sources) as {
    files: Record<string, string>;
  }[])
    for (const path of Object.keys(files)) assert.ok(existsSync(path), path);
  for (const [query, key] of [
    ["游戏平衡", "game-design"],
    ["配色", "colors.csv"],
    ["pinia", "pinia"],
    ["多人", "multiplayer"],
  ])
    assert.ok(
      search(query).some((hit) => hit.file.includes(key)),
      query,
    );
});
test("research and verified lessons surface for Chinese topics", () => {
  assert.equal(search("社会模拟")[0].file, "knowledge/agents/research.md");
  assert.equal(search("备份")[0].file, "knowledge/agents/lessons.md");
});
