import { readFileSync, appendFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
import { z } from "zod";
const file = new URL("../journal.jsonl", import.meta.url);
const entry = z
  .object({
    id: z.string().regex(/^[A-Z]+[0-9]+$/),
    kind: z.enum(["requirement", "proposal", "decision", "task", "risk"]),
    note: z.string().min(1),
    replaces: z.string().optional(),
    links: z.array(z.string()).optional(),
    done: z.boolean().optional(),
  })
  .strict();

export function snapshot(raw = readFileSync(file, "utf8")) {
  const active = new Map<string, z.infer<typeof entry>>(),
    seen = new Set<string>();
  for (const line of raw.split("\n").filter(Boolean)) {
    const item = entry.parse(JSON.parse(line));
    if (seen.has(item.id)) throw Error("duplicate ID " + item.id);
    if (item.replaces && !active.delete(item.replaces))
      throw Error("stale reference " + item.replaces);
    if (item.replaces) {
      for (const previous of active.values()) {
        if (previous.links)
          previous.links = previous.links.flatMap((id) =>
            id !== item.replaces ? [id] : item.done ? [] : [item.id],
          );
      }
    }
    for (const link of item.links ?? [])
      if (!active.has(link)) throw Error("unresolved dependency " + link);
    seen.add(item.id);
    if (!item.done) active.set(item.id, item);
  }
  return [...active.values()];
}
if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  const arg = process.argv[2];
  if (arg) {
    const line = JSON.stringify(entry.parse(JSON.parse(arg)));
    snapshot(readFileSync(file, "utf8") + "\n" + line);
    appendFileSync(file, line + "\n");
  }
  console.table(snapshot().map(({ id, kind, note }) => ({ id, kind, note })));
}
