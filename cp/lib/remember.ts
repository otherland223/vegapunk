// The page asks the ledger the same small questions many times for one view. An answer is kept until the ledger changes.
import type { DatabaseSync, StatementSync } from "node:sqlite";

const MOST = 20_000;   // answers kept at once

export function remember(db: DatabaseSync): DatabaseSync {
  const version = db.prepare("PRAGMA data_version"), own = db.prepare("SELECT total_changes() AS n");   // the first sees other writers, the second this connection
  const made = new Map<string, StatementSync>(), kept = new Map<string, unknown>();
  let seen = "";
  const ask = (sql: string, how: "all" | "get", args: unknown[]) => {
    const now = `${(version.get() as any).data_version}|${(own.get() as any).n}`;
    if (now !== seen || kept.size >= MOST) { kept.clear(); seen = now; }
    const key = `${how}|${sql}|${JSON.stringify(args)}`;
    if (!kept.has(key)) {
      if (!made.has(sql)) made.set(sql, db.prepare(sql));
      kept.set(key, (made.get(sql) as any)[how](...args));
    }
    const a = kept.get(key) as any;
    return Array.isArray(a) ? a.map((r) => ({ ...r })) : a && { ...a };   // a caller may change its row, never the kept one
  };
  return new Proxy(db, { get(d, name) {
    if (name === "prepare") return (sql: string) => /^\s*select\b/i.test(sql) ? { all: (...a: unknown[]) => ask(sql, "all", a), get: (...a: unknown[]) => ask(sql, "get", a) } : d.prepare(sql);
    const v = (d as any)[name]; return typeof v === "function" ? v.bind(d) : v;
  } });
}
