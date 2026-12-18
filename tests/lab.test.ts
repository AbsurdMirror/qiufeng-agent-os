import test from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import { simulate, report } from "../lab/balance.ts";
import { recall } from "../src/recall.ts";
import { makeMap } from "../lab/map.ts";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { evaluate } from "../lab/agent.ts";
test("revisions remain searchable", () => {
  assert.ok(
    recall("T1").some((r) => r.id === "T1" && r.state === "superseded"),
  );
});
test("500 random economies conserve currency", () => {
  fc.assert(
    fc.property(
      fc.integer({ min: 1, max: 999999 }),
      fc.integer({ min: 1, max: 20 }),
      fc.integer({ min: 1, max: 60 }),
      fc.integer({ min: 0, max: 100 }),
      (seed, n, d, p) => {
        const balances = Array(n).fill(0);
        for (const row of simulate(seed, n, d, p / 100).rows) {
          balances[row.player] += row.earned - row.spent;
          assert.ok(row.balance >= 0);
          assert.equal(row.balance, balances[row.player]);
        }
      },
    ),
    { numRuns: 500, seed: 421 },
  );
});
test("SQL checks fixed payout", async () => {
  const rows = await report(simulate(3, 2, 2, 1).rows);
  assert.equal(rows[1].stock, 24);
});
test("map is reproducible, with a valid route", () => {
  const dir = mkdtempSync(join(tmpdir(), "frontier-map-"));
  try {
    for (let i = 1; i <= 20; i++) assert.ok(makeMap(dir, i).steps >= 34);
    const a = readFileSync(join(dir, "map.tmj"));
    makeMap(dir, 20);
    assert.deepEqual(readFileSync(join(dir, "map.tmj")), a);
  } finally {
    rmSync(dir, { recursive: true });
  }
});
test("agent rejects unrecognized fields", async () => {
  assert.equal(
    (await evaluate('{"action":"wait","xp":99}', "town")).accepted,
    false,
  );
});
