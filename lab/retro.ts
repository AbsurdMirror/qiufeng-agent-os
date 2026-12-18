import { readFileSync, writeFileSync, mkdirSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { snapshot } from "../src/context.ts";
const git = (...args: string[]) =>
  execFileSync("git", args, { encoding: "utf8" }).trim();
const head = git("rev-parse", "HEAD");
const log = ".local/maintenance/latest.json";
const status = existsSync(log) ? JSON.parse(readFileSync(log, "utf8")) : null;
const summary = [
  "# Frontier 复盘",
  git("log", "-1", "--format=%h %s"),
  git("status", "--porcelain")
    ? "存在未提交改动，需再验证"
    : status?.head === head
      ? "本提交最近维护结果 " + status.status
      : "本提交尚无维护证据",
  "## 未关闭的风险与任务",
  ...snapshot()
    .filter((r) => ["risk", "task"].includes(r.kind))
    .map((r) => r.id + " " + r.note),
  "## 近期交付证据",
  ...readFileSync("journal.jsonl", "utf8")
    .trim()
    .split("\n")
    .map((s) => JSON.parse(s))
    .filter((r) => r.done)
    .slice(-4)
    .map((r) => r.note),
  readFileSync("knowledge/agents/lessons.md", "utf8"),
].join("\n\n");
mkdirSync(".local", { recursive: true });
writeFileSync(".local/retro.md", summary);
console.log(summary);
