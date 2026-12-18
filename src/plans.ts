import { DatabaseSync } from "node:sqlite";

export const keys = {
  minimax: "MINIMAX_PLAN_KEY",
  mimo: "MIMO_PLAN_KEY",
  glm: "GLM_PLAN_KEY",
  kimi: "KIMI_PLAN_KEY",
};
type Provider = keyof typeof keys;
type Reason =
  | "expired"
  | "quota"
  | "concurrency"
  | "rate"
  | "busy"
  | "auth"
  | "billing"
  | "restricted"
  | "unknown";
const codes: Partial<Record<Provider, Record<string, Reason>>> = {
  glm: {
    1113: "billing",
    1302: "rate",
    1305: "busy",
    1308: "quota",
    1309: "expired",
    1310: "quota",
    1311: "restricted",
    1313: "restricted",
    1314: "expired",
    1315: "restricted",
    1316: "quota",
    1317: "quota",
    1318: "quota",
    1319: "quota",
  },
  minimax: {
    1002: "rate",
    1004: "auth",
    1008: "billing",
    2045: "rate",
    2061: "restricted",
    2067: "quota",
    2068: "restricted",
  },
};
function object(x: unknown): Record<string, unknown> {
  return x && typeof x === "object" ? (x as Record<string, unknown>) : {};
}
// Only pass failed responses here. Never persist response text, prompts or credentials.
export function classify(
  provider: Provider,
  status: number,
  body: unknown,
): Reason {
  const root = object(body),
    error = object(root.error),
    base = object(root.base_resp);
  const code = String(error.code ?? root.code ?? base.status_code ?? "");
  const known = codes[provider]?.[code];
  const msg = [
    error.type,
    code,
    error.message,
    root.message,
    base.status_msg,
    typeof body === "string" ? body : "",
    typeof root.error === "string" ? root.error : "",
  ]
    .join(" ")
    .toLowerCase()
    .replace(/[_-]/g, " ");
  if (known && known !== "rate") return known;
  if (
    /(?:plan|subscription|套餐|订阅).{0,14}(?:expired|到期|失效|过期)/.test(msg)
  )
    return "expired";
  if (status === 401 || /invalid api key|密钥无效/.test(msg)) return "auth";
  if (status === 402 || /余额不足|insufficient balance/.test(msg))
    return "billing";
  if (status === 403 || /fair use|公平使用|无权限/.test(msg))
    return "restricted";
  if (
    /quota exceeded|insufficient quota|usage limit reached|额度.{0,6}(耗尽|用完|上限)|使用上限/.test(
      msg,
    )
  )
    return "quota";
  if (/concurren|并发/.test(msg)) return "concurrency";
  if (known) return known;
  if (provider === "minimax" && code === "2062") return "unknown";
  if (/rate limit|频率超限/.test(msg)) return "rate";
  if ([502, 503, 504].includes(status)) return "busy";
  return "unknown";
}
function retryTime(value: string | undefined, now: number) {
  if (!value) return null;
  const time = /^\d+$/.test(value)
    ? now + Number(value) * 1000
    : value.endsWith("GMT")
      ? Date.parse(value)
      : NaN;
  return Number.isSafeInteger(time) && time > now ? time : null;
}
// Single scheduler, one lane per subscription. A restart preserves suspensions.
export function scheduler(path = ":memory:") {
  const db = new DatabaseSync(path);
  db.exec(
    "CREATE TABLE IF NOT EXISTS holds(provider TEXT PRIMARY KEY, reason TEXT, until_ms INTEGER)",
  );
  const running = new Set<Provider>();
  function state(provider: Provider, now = Date.now()) {
    const row = db
      .prepare("SELECT * FROM holds WHERE provider=?")
      .get(provider);
    if (row && (row.until_ms === null || Number(row.until_ms) > now))
      return row.reason;
    return running.has(provider) ? "inflight" : "ready";
  }
  return {
    state,
    acquire(provider: Provider, now = Date.now()) {
      if (state(provider, now) !== "ready") return false;
      running.add(provider);
      return true;
    },
    finish(
      provider: Provider,
      failure?: { status: number; body: unknown; retryAfter?: string },
      now = Date.now(),
    ) {
      if (!running.has(provider)) throw Error("No active request");
      if (failure) {
        const reason = classify(provider, failure.status, failure.body);
        const retry = retryTime(failure.retryAfter, now);
        const delay = { rate: 60000, busy: 30000, concurrency: 10000 };
        const until =
          reason === "quota"
            ? retry
            : reason === "rate" || reason === "busy" || reason === "concurrency"
              ? Math.max(now + delay[reason], retry ?? 0)
              : null;
        db.prepare("INSERT OR REPLACE INTO holds VALUES(?,?,?)").run(
          provider,
          reason,
          until,
        );
      }
      running.delete(provider);
    },
    resume(provider: Provider) {
      db.prepare("DELETE FROM holds WHERE provider=?").run(provider);
    },
    close() {
      db.close();
    },
  };
}
