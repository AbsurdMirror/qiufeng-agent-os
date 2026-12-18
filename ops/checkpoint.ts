import { DatabaseSync, backup } from "node:sqlite";
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  writeFileSync,
} from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
const source = process.argv[2];
if (!source || !existsSync(source))
  throw Error("Provide an existing SQLite database path");
const root = ".local/checkpoints";
mkdirSync(root, { recursive: true });
const dir = mkdtempSync(join(root, "save-"));
const file = join(dir, "state.sqlite");
const db = new DatabaseSync(source, { readOnly: true });
try {
  if (
    !db
      .prepare(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' LIMIT 1",
      )
      .get()
  )
    throw Error("Database contains no application tables");
  await backup(db, file);
} finally {
  db.close();
}
const copy = new DatabaseSync(file, { readOnly: true });
try {
  if (copy.prepare("PRAGMA integrity_check").get()?.integrity_check !== "ok")
    throw Error("Invalid checkpoint");
  const hash = createHash("sha256").update(readFileSync(file)).digest("hex");
  writeFileSync(join(dir, "SHA256SUMS"), hash + "  state.sqlite\n");
  console.log(dir);
} finally {
  copy.close();
}
