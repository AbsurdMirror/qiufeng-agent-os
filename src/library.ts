import { readFileSync } from "node:fs";
import { snapshot } from "./context.ts";
const aliases: Record<string, string> = {
  游戏: "game",
  设计: "design",
  美术: "art",
  像素: "pixel",
  战斗: "combat",
  平衡: "balance",
  成长: "progression",
  经济: "economy",
  多人: "multiplayer",
  同步: "synchronization",
  界面: "interface",
  卡片: "card",
  配色: "color",
  动效: "motion",
  排版: "typography",
  无障碍: "accessibility",
  测试: "testing",
  性能: "performance",
  记忆: "memory",
  社会模拟: "agents",
  回访: "revisit",
  备份: "backup",
  经验: "lessons",
  计划: "plan",
  架构: "architecture",
  复盘: "post-mortem",
  事故: "incident",
  难度: "difficulty",
  地图: "level",
  智能体: "agent",
  调试: "debugging",
};
export function search(query: string) {
  const terms = new Set(query.toLowerCase().match(/[a-z0-9]+/g));
  for (const [cn, en] of Object.entries(aliases))
    if (query.includes(cn)) terms.add(en);
  if (!terms.size) return [];
  const sources = JSON.parse(
    readFileSync(new URL("../knowledge/sources.json", import.meta.url), "utf8"),
  );
  const hits = [];
  for (const { files } of Object.values(sources) as {
    files: Record<string, string>;
  }[])
    for (const file of Object.keys(files)) {
      if (!/\.(md|csv)$/.test(file)) continue;
      const lines = readFileSync(
        new URL("../" + file, import.meta.url),
        "utf8",
      ).split("\n");
      let best = { file, line: 0, score: 0, text: "" };
      for (const [i, line] of lines.entries()) {
        if (!line.trim() || line.startsWith("---")) continue;
        const s = line.toLowerCase();
        let score =
          /[\u4e00-\u9fff]/.test(query) && s.includes(query.trim()) ? 10 : 0;
        for (const t of terms)
          score +=
            (file.replace(/^\.agents\//, "").includes(t) ? 3 : 0) +
            (s.includes(t) ? 4 : 0);
        if (score > best.score)
          best = { file, line: i + 1, score, text: line.slice(0, 320) };
      }
      if (best.score) hits.push(best);
    }
  return hits.sort((a, b) => b.score - a.score).slice(0, 6);
}
export function impact(id: string, records = snapshot()) {
  const seen = new Set([id]);
  for (const ref of seen)
    for (const r of records) if (r.links?.includes(ref)) seen.add(r.id);
  return records.filter((r) => seen.has(r.id));
}
