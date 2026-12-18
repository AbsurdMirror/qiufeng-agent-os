import { snapshot } from "../src/context.ts";
import { recall, references } from "../src/recall.ts";
import { execFileSync } from "node:child_process";
import { existsSync, writeFileSync, mkdirSync } from "node:fs";
const [op, ...args] = process.argv.slice(2);
if (op === "refs") console.table(references(args[0]));
else if (op === "recall") console.table(recall(args.join(" ")));
else {
  const git = (...args: string[]) =>
    !existsSync(".git")
      ? "源码快照，无 Git 历史"
      : execFileSync("git", args, { encoding: "utf8" }).trim();
  const report = [
    "# Frontier 交接",
    new Date().toISOString(),
    ...snapshot().map((r) =>
      [r.id, r.kind, r.note, r.links?.join(",")].join(" "),
    ),
    "## 最近提交",
    git("log", "-4", "--oneline"),
    "## 工作区",
    git("status", "--short") || "clean",
    "## 复盘依据",
    ...recall("验证")
      .filter((r) => r.state === "done")
      .map((r) => r.note),
  ].join("\n");
  mkdirSync(".local", { recursive: true });
  writeFileSync(".local/handoff.md", report);
  console.log(report);
}
