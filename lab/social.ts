import { createHash } from "node:crypto";
import { pathToFileURL } from "node:url";
import { RNG } from "rot-js";
import { mean, sampleStandardDeviation } from "simple-statistics";

export const design = Object.freeze({
  version: 1,
  firstSeed: 1,
  seedPairs: 200,
  players: 8,
  rounds: 60,
  sites: 12,
  richSites: 6,
  richRate: 0.85,
  poorRate: 0.15,
});

type Setting = "stable" | "reshuffled";
type Turn = {
  available: boolean[];
  explore: number[];
  priority: number[];
};

// All draws precede decisions. Reusing a successful site consumes no extra
// random numbers and cannot shift either player's future opportunities.
export function scenario(seed: number, setting: Setting) {
  if (!Number.isSafeInteger(seed)) throw new Error("Expected an integer seed");
  const hash = createHash("sha256")
    .update("frontier-social-v1:" + seed)
    .digest();
  const random = RNG.clone().setSeed(hash.readUInt32LE() || 1);
  const rates = Array.from({ length: design.sites }, (_, i) =>
    i < design.richSites ? design.richRate : design.poorRate,
  );
  const seats = Array.from({ length: design.players }, (_, i) => i);
  const fixed = random.shuffle(rates);
  return Array.from({ length: design.rounds }, (): Turn => {
    const shuffled = random.shuffle(rates);
    const available = (setting === "stable" ? fixed : shuffled).map(
      (rate) => random.getUniform() < rate,
    );
    const explore = seats.map(() => random.getUniformInt(0, design.sites - 1));
    const priority = random.shuffle(seats);
    return { available, explore, priority };
  });
}

export function play(turns: readonly Turn[], memory: boolean) {
  const lastWin = Array<number>(design.players).fill(-1);
  const history = turns.map(({ available, explore, priority }) => {
    const choices = explore.map((site, p) =>
      memory && lastWin[p] >= 0 ? lastWin[p] : site,
    );
    const stock = available.slice();
    const wins = Array<boolean>(design.players).fill(false);
    for (const p of priority) {
      const site = choices[p];
      wins[p] = stock[site];
      stock[site] = false;
      lastWin[p] = memory && wins[p] ? site : -1;
    }
    return { choices, wins };
  });
  const collected = history.reduce(
    (sum, row) => sum + row.wins.filter(Boolean).length,
    0,
  );
  return {
    history,
    collisionsPer100:
      (100 *
        history.reduce(
          (sum, row) => sum + row.choices.length - new Set(row.choices).size,
          0,
        )) /
      (design.players * turns.length),
    per100Actions: (100 * collected) / (design.players * turns.length),
  };
}

export function compare(setting: Setting) {
  const pairs = Array.from({ length: design.seedPairs }, (_, i) => {
    const turns = scenario(design.firstSeed + i, setting);
    const control = play(turns, false),
      policy = play(turns, true);
    const baseline = control.per100Actions;
    const memory = policy.per100Actions;
    return {
      baseline,
      memory,
      collisions: control.collisionsPer100,
      revisits: policy.collisionsPer100,
      delta: memory - baseline,
    };
  });
  const deltas = pairs.map((p) => p.delta);
  const gain = mean(deltas);
  const halfWidth =
    (1.96 * sampleStandardDeviation(deltas)) / Math.sqrt(deltas.length);
  return {
    baseline: mean(pairs.map((p) => p.baseline)),
    memory: mean(pairs.map((p) => p.memory)),
    duplicateChoicesPer100: {
      baseline: mean(pairs.map((p) => p.collisions)),
      memory: mean(pairs.map((p) => p.revisits)),
    },
    pairedGain: gain,
    approximate95CI: [gain - halfWidth, gain + halfWidth],
  };
}

if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  console.log(
    JSON.stringify(
      {
        design,
        metric:
          "每 100 次行动的全体采集量。每人每轮选一处，每处每轮最多一份，冲突按预先随机排列的顺序处理。",
        treatment:
          "对照组随机选点。记忆组仅在上轮自己采集成功时返回原地点，其余情况使用与对照组相同的随机选择。",
        stable: compare("stable"),
        reshuffled: compare("reshuffled"),
        uncertainty:
          "两组共享每轮资源、探索选择和争夺顺序。按种子计算记忆组减对照组的差值，用均值 ± 1.96 倍配对标准误估计区间。",
        limits:
          "仅比较脚本策略。每轮重排富矿是敏感性分析，重复选点也会影响竞争。整组同时更换策略，无法分离个体记忆收益与群体拥挤效应，不能推断真实模型表现。",
      },
      null,
      2,
    ),
  );
}
