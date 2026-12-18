import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { snapshot } from "./context.ts";
import { readFileSync } from "node:fs";
const server = new McpServer({ name: "frontier", version: "0.0.1" });
const result = (value: unknown) => ({
  content: [{ type: "text" as const, text: JSON.stringify(value) }],
});
server.registerTool(
  "current_context",
  { description: "读取有效需求、候选方案、风险和任务" },
  async () => result(snapshot()),
);
server.registerTool(
  "history",
  { description: "检索项目变更历史", inputSchema: { query: z.string() } },
  async ({ query }) =>
    result(
      readFileSync(new URL("../journal.jsonl", import.meta.url), "utf8")
        .split("\n")
        .filter((s) => s.includes(query)),
    ),
);
import { search, impact } from "./library.ts";
server.registerTool(
  "knowledge_search",
  {
    description: "搜索本地游戏、UI、Vue、开发资料，返回路径和行号",
    inputSchema: { query: z.string().max(128) },
  },
  async ({ query }) => result(search(query)),
);
server.registerTool(
  "change_impact",
  { description: "查询需求变更的关联任务", inputSchema: { id: z.string() } },
  async ({ id }) => result(impact(id)),
);
import { recall, references } from "./recall.ts";
server.registerTool(
  "recall",
  {
    description: "搜索含旧版本的项目记忆，按状态区分",
    inputSchema: { query: z.string().max(120) },
  },
  async ({ query }) => result(recall(query)),
);
server.registerTool(
  "function_refs",
  {
    description: "查 TypeScript 函数声明与引用",
    inputSchema: { symbol: z.string().max(100) },
  },
  async ({ symbol }) => result(references(symbol)),
);
await server.connect(new StdioServerTransport());
