import assert from "node:assert/strict";
import { writeFileSync, mkdirSync } from "node:fs";
import { simulate, report } from "./balance.ts";
import { makeMap } from "./map.ts";
import { evaluate } from "./agent.ts";
import { restoreDrill } from "./ops.ts";
import { recall, references } from "../src/recall.ts";
import { search } from "../src/library.ts";
const dir = ".local/lab";
mkdirSync(dir, { recursive: true });
const refs = references("classify");
assert.ok(refs.some((r) => r.file.startsWith("tests/")));
assert.ok(recall("公平").some((r) => r.state === "active"));
assert.ok(search("经济").some((r) => r.file.endsWith("/economy-model.md")));
const balance = [0.4, 0.5, 0.6].map((rate) => {
  const runs = Array.from({ length: 100 }, (_, i) =>
    simulate(i + 1, 12, 30, rate),
  );
  return {
    rate,
    meanStockPerPlayer: Number(
      (runs.reduce((s, r) => s + r.average, 0) / runs.length).toFixed(2),
    ),
  };
});
assert.ok(balance[2].meanStockPerPlayer > balance[0].meanStockPerPlayer);
const map = makeMap(dir);
const cases = [
  ['{"action":"wait"}', true],
  ['{"action":"move","target":"forest"}', true],
  ['{"action":"move","target":"vault"}', false],
  ['{"action":"wait","gold":99}', false],
  ['{"action":"admin"}', false],
  ["hi", false],
] as const;
const prompt = "位置：小镇。金币：20。可移动到森林。";
const verbose = prompt + "\n" + prompt + "\n" + prompt;
for (const [reply, expected] of cases)
  assert.equal((await evaluate(reply, prompt)).accepted, expected);
const before = (await evaluate(cases[0][0], verbose)).tokens;
const after = (await evaluate(cases[0][0], prompt)).tokens;
assert.ok(after < before);
const daily = await report(simulate(77).rows);
let stock = 0;
for (const row of daily) {
  stock += Number(row.minted) - Number(row.sinks);
  assert.equal(row.stock, stock);
}
assert.equal(daily.length, 30);
writeFileSync(dir + "/daily.json", JSON.stringify(daily, null, 2));
const results = {
  functionLocations: refs.length,
  balance,
  map,
  agent: { cases: cases.length, before, after },
  dailyRows: daily.length,
  stock,
  restore: await restoreDrill(dir),
};
writeFileSync(dir + "/results.json", JSON.stringify(results, null, 2));
console.log(results);
