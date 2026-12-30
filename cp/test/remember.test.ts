import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { remember } from "../lib/remember.ts";

test("an answer is kept until anybody changes the ledger, and a caller cannot spoil it", () => {
  const dir = mkdtempSync(join(tmpdir(), "cp-remember-")), file = join(dir, "l.sqlite");
  try {
    const other = new DatabaseSync(file); other.exec("PRAGMA journal_mode=WAL; CREATE TABLE t(a); INSERT INTO t VALUES (1)");
    const raw = new DatabaseSync(file); let made = 0;
    const counted = new Proxy(raw, { get(d, n) { const v = (d as any)[n]; if (n !== "prepare") return typeof v === "function" ? v.bind(d) : v;
      return (sql: string) => { const s = d.prepare(sql); return { all: (...a: any[]) => { made++; return s.all(...a); }, get: (...a: any[]) => { if (/FROM t/.test(sql)) made++; return s.get(...a); } }; }; } });
    const db = remember(counted as DatabaseSync), all = () => db.prepare("SELECT a FROM t WHERE a>?").all(0) as any[];
    assert.deepEqual(all().map((r) => r.a), [1]); all()[0].a = 99;
    assert.deepEqual(all().map((r) => r.a), [1]); assert.equal(made, 1, "asked once");
    other.exec("INSERT INTO t VALUES (2)"); assert.deepEqual(all().map((r) => r.a), [1, 2], "another writer");
    raw.exec("INSERT INTO t VALUES (3)"); assert.deepEqual(all().map((r) => r.a), [1, 2, 3], "this connection");
    assert.equal(db.prepare("SELECT a FROM t WHERE a=?").get(7), undefined);
    raw.close(); other.close();
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
