import { mkdirSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { snapshot } from "./context.ts";
const records = snapshot();
const graph = records.map((r) =>
  JSON.stringify({
    type: "entity",
    name: r.id,
    entityType: r.kind,
    observations: [r.note],
  }),
);
for (const r of records)
  for (const target of r.links ?? []) {
    if (records.some((t) => t.id === target))
      graph.push(
        JSON.stringify({
          type: "relation",
          from: r.id,
          to: target,
          relationType: "depends_on",
        }),
      );
  }
mkdirSync(".local", { recursive: true });
process.env.MEMORY_FILE_PATH = resolve(".local/graph.jsonl");
writeFileSync(process.env.MEMORY_FILE_PATH, graph.join("\n") + "\n");
const modulePath = "@modelcontextprotocol/server-memory/dist/index.js";
await (await import(modulePath)).run();
