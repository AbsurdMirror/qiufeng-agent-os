import { RNG } from "rot-js";
import { mean, quantile } from "simple-statistics";
import { DuckDBInstance } from "@duckdb/node-api";
export function simulate(
  seed: number,
  players = 12,
  days = 30,
  dropRate = 0.5,
) {
  const random = RNG.clone().setSeed(seed);
  const balances = Array(players).fill(0) as number[];
  const rows = [];
  for (let day = 1; day <= days; day++) {
    for (let i = 0; i < players; i++) {
      const earned = random.getUniform() < dropRate ? 10 : 0;
      const spent = Math.min(balances[i] + earned, 4);
      balances[i] += earned - spent;
      rows.push({ day, player: i, earned, spent, balance: balances[i] });
    }
  }
  return { rows, average: mean(balances), p90: quantile(balances, 0.9) };
}
export async function report(rows: ReturnType<typeof simulate>["rows"]) {
  const db = await DuckDBInstance.create(":memory:");
  try {
    const c = await db.connect();
    try {
      const result = await c.runAndReadAll(
        `select day, count(*)::int actions, sum(earned)::int minted, sum(spent)::int sinks, sum(balance)::int stock from (select unnest(from_json(?,'[{"day":"INTEGER","earned":"INTEGER","spent":"INTEGER","balance":"INTEGER"}]'),recursive:=true)) group by day order by day`,
        [JSON.stringify(rows)],
      );
      return result.getRowObjects();
    } finally {
      c.closeSync();
    }
  } finally {
    db.closeSync();
  }
}
