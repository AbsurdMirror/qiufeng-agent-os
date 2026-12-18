import test from "node:test";
import assert from "node:assert/strict";
import { snapshot } from "../src/context.ts";
import { classify, scheduler } from "../src/plans.ts";
import { Client } from "@modelcontextprotocol/sdk/client/index.js";
import { StdioClientTransport } from "@modelcontextprotocol/sdk/client/stdio.js";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

test("MCP stdio roundtrip", async () => {
  const client = new Client({ name: "test", version: "1" });
  await client.connect(
    new StdioClientTransport({
      command: process.execPath,
      args: ["src/mcp.ts"],
    }),
  );
  try {
    for (const [name, args] of [
      ["current_context", {}],
      ["history", { query: "R1" }],
    ] as const) {
      const result = await client.callTool({ name, arguments: args });
      assert.match(JSON.stringify(result.content), /R1/);
    }
    const refs = await client.callTool({
      name: "function_refs",
      arguments: { symbol: "classify" },
    });
    assert.match(JSON.stringify(refs.content), /project.test.ts/);
    const recall = await client.callTool({
      name: "recall",
      arguments: { query: "公平" },
    });
    assert.match(JSON.stringify(recall.content), /R3/);
  } finally {
    await client.close();
  }
});
test("supersession", () => {
  const line = '{"id":"R1","kind":"requirement","note":"a"}';
  assert.throws(() => snapshot(line + "\n" + line));
  assert.equal(
    snapshot(
      line + '\n{"id":"R2","kind":"requirement","note":"b","replaces":"R1"}',
    )[0].id,
    "R2",
  );
});
test("provider specific errors", () => {
  for (const [code, reason] of [
    [1309, "expired"],
    [1308, "quota"],
    [1313, "restricted"],
    [1305, "busy"],
    [1302, "rate"],
    [1113, "billing"],
  ])
    assert.equal(classify("glm", 429, { error: { code } }), reason);
  assert.equal(
    classify("minimax", 200, { base_resp: { status_code: 2067 } }),
    "quota",
  );
  assert.equal(classify("minimax", 429, { code: 2062 }), "unknown");
  assert.equal(classify("mimo", 429, { code: 1309 }), "unknown");
  assert.equal(
    classify("kimi", 429, { error: { type: "concurrency_limit" } }),
    "concurrency",
  );
  assert.equal(classify("kimi", 401, "token expired"), "auth");
  assert.equal(classify("mimo", 429, "套餐已到期"), "expired");
});
test("isolation, restart and recovery", () => {
  const dir = mkdtempSync(join(tmpdir(), "frontier-")),
    path = join(dir, "state.sqlite");
  let s = scheduler(path);
  try {
    assert.ok(s.acquire("glm", 0));
    assert.ok(!s.acquire("glm", 0));
    s.finish(
      "glm",
      { status: 429, body: { code: 1308 }, retryAfter: "120" },
      0,
    );
    s.close();
    s = scheduler(path);
    assert.equal(s.state("glm", 119999), "quota");
    assert.ok(s.acquire("glm", 120000));
    s.finish(
      "glm",
      { status: 429, body: { code: 1309 }, retryAfter: "10" },
      120000,
    );
    assert.equal(s.state("glm", 900000), "expired");
    assert.ok(s.acquire("mimo"));
    s.finish("mimo", { status: 429, body: "并发超限" }, 0);
    assert.equal(s.state("mimo", 9999), "concurrency");
    assert.equal(s.state("mimo", 10000), "ready");
    s.resume("glm");
    assert.ok(s.acquire("glm"));
    s.finish("glm", { status: 429, body: { code: 1310 } });
    assert.equal(s.state("glm", Number.MAX_SAFE_INTEGER), "quota");
  } finally {
    s.close();
    rmSync(dir, { recursive: true });
  }
});
