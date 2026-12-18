import { Cron } from "croner";
import { DatabaseSync, backup } from "node:sqlite";
import { join } from "node:path";
import { mkdirSync, mkdtempSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
export async function restoreDrill(root: string) {
  mkdirSync(root, { recursive: true });
  const folder = mkdtempSync(join(root, "drill-"));
  const source = new DatabaseSync(join(folder, "sample.sqlite"));
  const copy = join(folder, "backup.sqlite");
  try {
    source.exec("CREATE TABLE ticks(id INTEGER PRIMARY KEY)");
    let ticks = 0;
    const job = new Cron("* * * * * *", { protect: true }, () => {
      if (ticks >= 2) return;
      source.prepare("INSERT INTO ticks VALUES(?)").run(++ticks);
    });
    try {
      for (let i = 0; i < 100 && ticks < 2; i++) await delay(50);
      if (ticks < 2) throw Error("scheduler timed out");
    } finally {
      job.stop();
    }
    await backup(source, copy);
    source.exec("DELETE FROM ticks");
  } finally {
    source.close();
  }
  const saved = new DatabaseSync(copy, { readOnly: true });
  const restored = join(folder, "restored.sqlite");
  try {
    await backup(saved, restored);
  } finally {
    saved.close();
  }
  const db = new DatabaseSync(restored);
  try {
    const integrity = db
      .prepare("PRAGMA integrity_check")
      .get()?.integrity_check;
    const before = db.prepare("select count(*) n from ticks").get()?.n;
    db.exec("INSERT OR IGNORE INTO ticks VALUES(2),(3)");
    const after = db.prepare("select count(*) n from ticks").get()?.n;
    if (integrity !== "ok" || before !== 2 || after !== 3)
      throw Error("restore mismatch");
    return { integrity, before, after, folder };
  } finally {
    db.close();
  }
}
