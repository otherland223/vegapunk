// @relation(SF-MON-001, SF-MON-002, SF-MON-003, SF-MON-004, SF-MON-005, SF-MON-006, scope=file)
// The money page: every run counts once and the parts add up, a cost that is not known is named, and the links to Langfuse need a configuration.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { langfuse, loadConfig } from "../lib/config.ts";
import { Model } from "../lib/model.ts";
import { average, begun, book, bought, FATES, flow, since, steps, tokensOf, total, unknown, type Paid } from "../lib/money.ts";
import { Pages } from "../lib/pages.ts";

const NOW = Date.now() / 1000, DAY = 86400, EVIL = `<img src=x onerror=alert(1)>"'`, STAGES = ["0-question", "1-novelty", "2-data"];
let serial = 0;
function ledger(name = "main", pack = "research", extra: any = {}) {
  const db = new DatabaseSync(":memory:"), state = mkdtempSync(join(tmpdir(), "cp-money-")), control = join(state, "control"); mkdirSync(control);
  db.exec(`CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL); CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, note TEXT, created_by TEXT, lease_deadline REAL, input TEXT);
    CREATE TABLE runs(id TEXT PRIMARY KEY, task INTEGER, role TEXT, started REAL, ended REAL, outcome TEXT, failure_class TEXT, cost_usd REAL, model TEXT, tokens TEXT, partial_tokens TEXT, turns INTEGER, structured TEXT, reason TEXT, tooling TEXT,
      tool_calls TEXT, code_sha TEXT, prompt_sha TEXT, input_sha TEXT, result_sha TEXT, context_records TEXT, files_changed TEXT, base_sha TEXT, commit_sha TEXT, merged INTEGER);
    CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, run TEXT, created REAL, writer TEXT); CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, body TEXT, created REAL);
    CREATE TABLE owner_verdicts(id INTEGER PRIMARY KEY, project TEXT, stage TEXT, item TEXT, verdict TEXT); CREATE TABLE decisions(id INTEGER PRIMARY KEY, project TEXT, verbatim TEXT, writer TEXT, source TEXT, record INTEGER, created REAL);
    CREATE TABLE datasets(key TEXT, host TEXT, record TEXT, version TEXT, licence TEXT, release_date TEXT, fetched TEXT, unit_column TEXT, split_public TEXT, project TEXT); CREATE TABLE data_access(id INTEGER PRIMARY KEY, dataset TEXT, project TEXT, run TEXT, kind TEXT, part TEXT, created REAL);`);
  const x = { db,
    project: (id: string, status = "active", o: any = {}) => db.prepare("INSERT INTO projects VALUES(?,?,?,?,?,'exploratory',?,?)").run(id, o.lab === undefined ? "labA" : o.lab, o.title ?? id, status === "reported" ? "reported" : "0-question", status, NOW - 90 * DAY, o.kind ?? "project"),
    run: (project: string, usd: number | null, o: any = {}) => {
      const task = ++serial, id = `r20261101000000-${task.toString(16).padStart(6, "0")}`, at = o.at ?? NOW - 3600;
      db.prepare("INSERT INTO tasks(id, project, type, stage, status) VALUES(?,?,?,?,'done')").run(task, project, o.type ?? "work", o.stage ?? "0-question");
      db.prepare("INSERT INTO runs(id, task, role, started, ended, outcome, failure_class, cost_usd, reason, model, tokens, partial_tokens, files_changed, turns) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,3)").run(id, task, o.role ?? "writer", at, o.live ? null : at + 60, o.live ? null : o.outcome ?? "passed", null, usd, o.reason ?? null, o.model ?? "m", o.tokens ?? null, o.partial ?? null, o.files ?? null);
      return id;
    },
    says: (project: string, verdict: string, at: number, kind = "verdict", stage = "0-question") => db.prepare("INSERT INTO records(project, kind, stage, body, created) VALUES(?,?,?,?,?)").run(project, kind, stage, JSON.stringify({ verdict }), at),
    model: () => { const m = new Model({ name, state, control, runs: "/nonexistent", spec: "/nonexistent", langfuseBase: "", langfuseProject: "", ...extra } as any, db); m.views = { overview: { pack, terms: {}, stages: { exploratory: STAGES }, projects: (db.prepare("SELECT * FROM projects").all() as any[]).map((p) => ({ ...p, gate: { missing: [] }, details: [] })), running: [] }, points: { points: [] } } as any; m.lastRead = NOW; return m; } };
  return x;
}
const books = (...ms: Model[]) => book(ms.map((m) => ({ m, projects: m.projects([]) }))), text = (h: string) => h.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
function mixed(x: ReturnType<typeof ledger>) {
  x.project("done", "reported"); x.project("open"); x.project("held", "paused"); x.project("ended", "stopped"); x.project("gone", "dropped"); x.project("A-lab", "active", { kind: "lab" }); x.project("meta", "active", { kind: "meta", lab: null });
  for (const p of ["done", "open", "held", "ended", "gone", "A-lab", "meta"]) { x.run(p, 0.005); x.run(p, 1 / 3); x.run(p, 2 / 3, { role: "critic" }); x.run(p, 1.005, { outcome: "failed" }); x.run(p, 0.335, { outcome: "failed", role: "hip_judge" }); x.run(p, null, { outcome: "failed" }); x.run(p, null, { live: true }); }
}

test("each run is in one group, the first that fits, and a planned pause is no failure", () => {
  const x = ledger(); mixed(x); x.run("open", 5, { outcome: "paused" }); const b = books(x.model()), of = (p: string, f: (r: Paid) => boolean = () => true) => [...new Set(b.paid.filter((r) => r.project === p && f(r)).map((r) => r.fate))], made = (r: Paid) => !r.failed && !r.checking;
  assert.deepEqual(["done", "open", "held", "ended", "gone", "A-lab", "meta"].map((p) => of(p, made).join()), ["done", "work", "work", "stop", "stop", "own", "own"]);
  assert.deepEqual([...new Set(b.paid.filter((r) => r.checking && !r.failed).map((r) => r.fate))], ["check"]); assert.deepEqual([...new Set(b.paid.filter((r) => r.failed).map((r) => r.fate))], ["fail"]); assert.equal(b.paid.find((r) => r.usd === 5)!.fate, "work");
  const role = (r: string) => { const y = ledger(); y.project("p"); y.run("p", 1, { role: r }); return books(y.model()).paid[0].checking; };
  for (const r of ["critic", "reviewer", "reviewer_primed", "ux_reviewer", "adjudicator", "hip_judge", "hip_adjudicator", "meta_auditor", "memorisation_checker"]) assert.ok(role(r), r); for (const r of ["writer", "verifier", "runner", "analyst"]) assert.ok(!role(r), r);
});
test("the parts add up to the whole in cents, over two ledgers, with small rows folded, and no run is lost", () => {
  const x = ledger(), y = ledger("software", "software"); mixed(x); mixed(y); for (let i = 0; i < 20; i++) { x.project(`p${i}`, i % 2 ? "reported" : "active", { lab: `lab${i}` }); x.run(`p${i}`, 0.013 * i + 0.0049); }
  const b = books(x.model(), y.model()), known = b.paid.filter((p) => p.usd !== null), want = Math.round(total(b.paid) * 100); assert.equal(b.paid.length, x.db.prepare("SELECT COUNT(*) AS n FROM runs").get()!.n as number + (y.db.prepare("SELECT COUNT(*) AS n FROM runs").get()!.n as number));
  for (const most of [3, 8, 99]) {
    const f = flow(b.paid, (p) => ({ key: `${p.factory}/${p.lab}`, name: p.lab }), most), add = (o: Record<string, number>) => Object.values(o).reduce((a, v) => a + v, 0);
    assert.equal(f.sum, want); assert.equal(add(f.cents), want); assert.equal(f.rows.reduce((a, r) => a + r.sum, 0), want); assert.equal(f.rows.reduce((a, r) => a + r.runs, 0), known.length); assert.ok(f.rows.length <= most);
    for (const r of f.rows) assert.equal(add(r.cents), r.sum); for (const { key } of FATES) assert.equal(f.rows.reduce((a, r) => a + r.cents[key], 0), f.cents[key]);
    for (const { key } of FATES) assert.ok(Math.abs(f.cents[key] - 100 * total(known.filter((p) => p.fate === key))) < 30, key);
  }
  const t = steps(b.paid, 0, NOW).steps; assert.ok(Math.abs(t.reduce((a, s) => a + s.made + s.check + s.lost, 0) - total(b.paid)) < 1e-9); assert.equal(t.reduce((a, s) => a + s.runs, 0), b.paid.length);
  const h = new Pages([x.model(), y.model()]).money(); assert.match(h, new RegExp(`<tfoot[^>]*>.*\\$${(want / 100).toFixed(2).replace(".", "\\.")}</td>`)); for (const f of FATES) assert.ok(h.includes(`<dt>${f.name}</dt><dd>${f.text}</dd>`), f.key);
});
test("a cost that is not known is named and never counts as zero, and a run at work is told apart", () => {
  const x = ledger(); x.project("p"); const lost = x.run("p", null, { outcome: "failed", reason: "worker gone" }); x.run("p", null, { live: true }); x.run("p", 2); const m = x.model(), b = books(m), h = new Pages([m]).money();
  assert.deepEqual(unknown(b.paid).map((p) => p.id), [lost]); const last = h.slice(h.indexOf('id="unknown"')); assert.ok(last.includes(`/run/${lost}`)); assert.match(text(last), /1 run has no known cost\..*1 run is still at work/);
  const y = ledger(); y.project("p"); y.run("p", null); const only = text(new Pages([y.model()]).money()); assert.match(only, /not known in all/); assert.ok(!only.includes("$0 in all"));
});
test("a finished project costs all its runs, and the second average has stopped projects and work outside projects in it", () => {
  const x = ledger(); x.project("a", "reported"); x.project("b", "reported"); x.project("s", "stopped"); x.project("o"); x.project("A-lab", "active", { kind: "lab" });
  x.run("a", 6); x.run("a", 2, { role: "critic" }); x.run("a", 2, { outcome: "failed" }); x.run("b", 20); x.run("s", 8); x.run("A-lab", 2); x.run("o", 100); const [t] = bought(books(x.model()));
  assert.deepEqual([t.items.map((i) => [i.p.id, i.c.known, i.check, i.fail]), t.own, t.stopped, t.outside, t.open], [[["b", 20, 0, 0], ["a", 10, 2, 2]], 30, 8, 2, 100]); assert.deepEqual(average(t), { plain: 15, all: 20 });
});
test("repeated rounds start after a check asked for changes at the same stage, and a change is said only when files are recorded", () => {
  const x = ledger(), t = NOW - 9000; x.project("p"); x.run("p", 1, { at: t, files: "[]" }); x.run("p", 1, { at: t + 10, role: "critic" }); x.says("p", "REVISE", t + 80); x.run("p", 4, { at: t + 100, files: '["a.md"]' }); x.run("p", 2, { at: t + 200, role: "critic" }); x.says("p", "REVISE", t + 270); x.run("p", 1, { at: t + 300, files: "[]" }); x.says("p", "ACCEPT", t + 400); x.run("p", 9, { at: t + 500, stage: "1-novelty" });
  const b = books(x.model()); assert.deepEqual(b.paid.filter((p) => p.again).map((p) => p.usd), [4, 2, 1]); assert.deepEqual(b.decisions.map((d) => [d.asked, d.changed]), [[true, true], [true, false], [false, null]]);
  const pg = new Pages([x.model()]); for (const h of [pg.money(), pg.lab("labA")!, pg.project("p")!]) { const s = text(h); assert.match(s, /39% of the money went into repeated rounds/); assert.match(s, /After 1 of these 2, the next work at the same stage changed files/); assert.match(s, /By role/); assert.match(s, /17% of the money went into checking/); }
  x.db.exec("UPDATE runs SET files_changed=NULL"); assert.match(text(new Pages([x.model()]).money()), /do not say whether files changed/);
  x.db.exec("ALTER TABLE runs DROP COLUMN files_changed; ALTER TABLE runs DROP COLUMN tokens"); assert.match(text(new Pages([x.model()]).money()), /No token counts are recorded/, "an older ledger");
});
test("tokens are counted by kind and never priced; a run that was cut off gives the counts it had reached", () => {
  const u = { input_tokens: 10, cache_creation_input_tokens: 90, cache_read_input_tokens: 800, output_tokens: 100 };
  assert.deepEqual(tokensOf(JSON.stringify(u), null), { fresh: 100, stored: 90, cached: 800, out: 100, think: null }); assert.equal(tokensOf(JSON.stringify({ ...u, output_tokens_details: { thinking_tokens: 40 } }), null)!.think, 40);
  assert.equal(tokensOf("{}", JSON.stringify(u))!.cached, 800); for (const bad of [null, "{}", "x", "[]", '{"input_tokens":"9"}']) assert.equal(tokensOf(bad, null), null);
  const x = ledger(); x.project("p"); x.run("p", 1, { tokens: JSON.stringify(u) }); const h = new Pages([x.model()]).money(), part = text(h.slice(h.indexOf("<h3>Tokens"), h.indexOf("dearest runs</h3>"))); assert.match(part, /80%/); assert.ok(!part.includes("$")); assert.match(part, /thinking, not told apart/);
});
test("the periods start at midnight, every step of the time is there, and an unknown period is all", () => {
  const x = ledger(); x.project("p"); x.run("p", 1, { at: NOW - 60 }); x.run("p", 10, { at: NOW - 20 * DAY }); x.run("p", 100, { at: NOW - 80 * DAY }); const pg = new Pages([x.model()]), sum = (d: string) => text(pg.money(d)).match(/\$[\d,]+ in (?:7 days|30 days|all)/)?.[0];
  assert.deepEqual(["7", "30", "all", "", EVIL].map(sum), ["$1 in 7 days", "$11 in 30 days", "$111 in all", "$111 in all", "$111 in all"]); const b = books(x.model()).paid;
  assert.deepEqual([["7", 7, "day"], ["30", 30, "day"]].map(([k]) => { const s = steps(b.filter((p) => p.started >= since(String(k), NOW)), since(String(k), NOW), NOW); return [k, s.steps.length, s.unit]; }), [["7", 7, "day"], ["30", 30, "day"]]); assert.equal(steps(b, 0, NOW).unit, "week");
  assert.match(text(new Pages([ledger().model()]).money()), /No run started yet/);
});
test("the page has no script of its own, a table beside the picture, and inert text of the ledger", () => {
  const x = ledger(); x.project("p", "active", { title: EVIL, lab: EVIL }); x.run("p", 3, { role: EVIL, model: EVIL, type: EVIL, stage: EVIL, reason: EVIL, outcome: "failed" }); const pg = new Pages([x.model()]);
  for (const h of [pg.money(), pg.project("p")!, pg.overview()]) { assert.ok(!h.includes("<img src=x")); assert.ok(!/undefined|NaN|\[object|on(?:click|load|error)="/.test(h)); }
  const h = pg.money(), main = h.slice(h.indexOf("<main"), h.indexOf("</main>")); assert.ok(!main.includes("<script")); assert.match(main, /<svg[^>]*role="group" aria-label="[^"]+table below/); assert.match(main, /<th scope="row"[^>]*>/); assert.match(pg.overview(), /href="\/money">The full breakdown/);
});
test("the page starts with three sentences, says what the ledger cannot tell, and why the table has fewer runs", () => {
  const x = ledger(); x.project("p", "active", { lab: "labA" }); x.project("q", "active", { lab: "labB" }); x.run("p", 6); x.run("q", 1); x.run("p", 3, { role: "critic" }); const s = () => text(new Pages([x.model()]).money());
  assert.match(s(), /cost the most, \$9\. +Checking took 30% of the money\. What repeated rounds took is not known/); assert.ok(!s().includes("The table has the"));
  x.says("p", "REVISE", NOW - 7200); x.run("p", null, { outcome: "failed" }); x.run("p", null, { live: true }); assert.match(s(), /Repeated rounds took 90%/); assert.match(s(), /The table has the 3 runs with a known cost, of 5 in all\. 1 ended without a known cost\. 1 is still at work\./);
  const y = ledger(); y.project("p"); y.run("p", null); assert.match(text(new Pages([y.model()]).money()), /are not known, because no run has a known cost/);
  const h = new Pages([x.model()]).money(); assert.equal((h.match(/<details class="tile part1"/g) || []).length, 3); assert.match(h, /href="#unknown"/); assert.match(h, /id="unknown"/);
});
test("a finished study has one average, on the money page and below the projects", () => {
  const x = ledger(); x.project("a", "reported"); x.project("s", "stopped"); x.project("o"); x.run("a", 20); x.run("s", 8); x.run("o", 100); const pg = new Pages([x.model()]);
  assert.match(text(pg.studies()), /A finished study has cost \$28 on average/); assert.match(text(pg.money()), /\$28 with stopped projects and work outside projects/);
});
test("the server part of the page takes under 100 ms for 3,000 runs", () => {
  const x = ledger(), tokens = JSON.stringify({ input_tokens: 5, cache_creation_input_tokens: 9000, cache_read_input_tokens: 80000, output_tokens: 700 }); x.db.exec("BEGIN");
  for (let i = 0; i < 60; i++) { x.project(`p${i}`, i % 3 ? "active" : "reported", { lab: `lab${i % 6}` }); for (let k = 0; k < 50; k++) { const at = NOW - 80 * DAY + (i * 50 + k) * 2000; x.run(`p${i}`, k % 40 ? 1.234 : null, { at, role: k % 3 ? "writer" : "critic", stage: STAGES[k % 3], outcome: k % 9 ? "passed" : "failed", reason: "x".repeat(300), tokens, files: '["a"]' }); if (k % 3 === 0) x.says(`p${i}`, k % 2 ? "REVISE" : "ACCEPT", at + 90, "verdict", STAGES[k % 3]); } }
  x.db.exec("COMMIT; CREATE INDEX t1 ON tasks(project); CREATE INDEX r1 ON runs(task)"); const pg = new Pages([x.model()]), ms = Array.from({ length: 7 }, () => { const t = performance.now(); assert.ok(pg.money().includes("3,000 runs")); return performance.now() - t; }).sort((a, b) => a - b); console.log(`3,000 runs: best ${ms[0].toFixed(0)} ms, middle ${ms[3].toFixed(0)} ms`); assert.ok(ms[0] < 100, `${ms[0]} ms`);
});
test("a link to Langfuse needs the address and the project id of the configuration, and leads to the trace that the runner sends", () => {
  const pages = (o: any) => { const x = ledger("main", "research", o); x.project("p"); const id = x.run("p", 1), pg = new Pages([x.model()]); return { id, run: pg.run(id)!, project: pg.project("p")! }; }, full = { langfuseBase: "https://lf.example", langfuseProject: "abc" };
  for (const o of [{}, { ...full, langfuseBase: "" }, { ...full, langfuseProject: "" }]) { const p = pages(o); assert.ok(!p.run.includes("Open this run in Langfuse") && !p.project.includes("in Langfuse")); }
  const p = pages(full), sent = execFileSync("python3", ["-c", "import hashlib, sys; src = open(sys.argv[1]).read(); assert 'trace_id = hashlib.sha256(run_id.encode()).hexdigest()[:32]' in src; print(hashlib.sha256(sys.argv[2].encode()).hexdigest()[:32])", join(import.meta.dirname, "../../factory/core/langfuse_sync.py"), p.id], { encoding: "utf8" }).trim();
  assert.ok(p.run.includes(`<a href="https://lf.example/project/abc/traces/${sent}" rel="noreferrer">Open this run in Langfuse</a>`)); assert.ok(p.project.includes('href="https://lf.example/project/abc/sessions/p"'));
  const dir = mkdtempSync(join(tmpdir(), "cp-lf-")), old = process.env.FACTORY_CP_CONFIG; process.env.FACTORY_CP_CONFIG = dir;
  try {
    const link = (c: any) => { writeFileSync(join(dir, "config.json"), JSON.stringify(c)); return langfuse(loadConfig(), "traces", "t"); };
    assert.equal(link({}), ""); assert.equal(link({ langfuseProject: "abc" }), "", "no address is assumed"); assert.equal(link({ langfuseBase: "http://localhost:3000/", langfuseProject: "abc" }), "http://localhost:3000/project/abc/traces/t");
    for (const bad of ["javascript:alert(1)", "https://user:pw@lf.example", "lf.example", 7]) assert.equal(link({ langfuseBase: bad, langfuseProject: "abc" }), "", String(bad)); assert.equal(link({ ...full, langfuseProject: "../x" }), "");
  } finally { if (old === undefined) delete process.env.FACTORY_CP_CONFIG; else process.env.FACTORY_CP_CONFIG = old; }
});

test("the first day comes from the first run with a known start, not from one without", () => {
  const p = (started: number) => ({ started }) as Paid; assert.equal(begun([p(0), p(1764000000), p(1763000000)]), 1763000000); assert.equal(begun([p(0)]), 0);
});
