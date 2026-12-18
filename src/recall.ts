import { readFileSync } from "node:fs";
import { snapshot } from "./context.ts";
import MiniSearch from "minisearch";
import { Project } from "ts-morph";
import { relative } from "node:path";

export function recall(query: string) {
  const active = new Set(snapshot().map((r) => r.id));
  const segmenter = new Intl.Segmenter("zh", { granularity: "word" });
  const index = new MiniSearch({
    fields: ["id", "note"],
    storeFields: ["note", "state"],
    tokenize: (s) =>
      [...segmenter.segment(s)]
        .filter((t) => t.isWordLike)
        .map((t) => t.segment),
  });
  const history = readFileSync(
    new URL("../journal.jsonl", import.meta.url),
    "utf8",
  )
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  index.addAll(
    history.map((r) => ({
      ...r,
      state: active.has(r.id) ? "active" : r.done ? "done" : "superseded",
    })),
  );
  return index
    .search(query)
    .slice(0, 8)
    .map(({ id, note, state }) => ({ id, note, state }));
}
export function references(symbol: string) {
  const project = new Project({
    tsConfigFilePath: "tsconfig.json",
    skipAddingFilesFromTsConfig: true,
  });
  project.addSourceFilesAtPaths([
    "src/**/*.ts",
    "lab/**/*.ts",
    "tests/**/*.ts",
  ]);
  return project.getSourceFiles().flatMap((f) =>
    f
      .getFunctions()
      .filter((fn) => fn.getName() === symbol)
      .flatMap((fn) =>
        [fn, ...fn.findReferencesAsNodes()].map((node) => ({
          file: relative(process.cwd(), node.getSourceFile().getFilePath()),
          line: node.getStartLineNumber(),
        })),
      ),
  );
}
