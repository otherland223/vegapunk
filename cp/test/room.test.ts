// The control room's queries, charts and page rendering: honest unknown costs, stage history, triage of open
// points, folded time, empty and large data, and inert ledger text. In-memory ledgers, no server, no factory CLI.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as charts from "../lib/charts.ts";
import { costText, dur, layout, usd } from "../lib/html.ts";
import { eventLine, pointTask, stageLine, Stats, sumCost, triage } from "../lib/stats.ts";
import { Pages } from "../lib/pages.ts";

const EVIL = `<img src=x onerror=alert(1)>"'`;
const NOW = Date.now() / 1000;
const STAGES = ["0-question", "1-novelty", "2-data", "3-design"];
const LABELS = ["Question", "Novelty", "Data", "Design"];

function ledger(): DatabaseSync {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, note TEXT, created_by TEXT, lease_deadline REAL);
    CREATE TABLE runs(id TEXT PRIMARY KEY, task INTEGER, role TEXT, started REAL, ended REAL, outcome TEXT, failure_class TEXT, cost_usd REAL, model TEXT, tokens TEXT,
      partial_tokens TEXT, turns INTEGER, structured TEXT, reason TEXT, tooling TEXT, tool_calls TEXT, code_sha TEXT, prompt_sha TEXT, input_sha TEXT, result_sha TEXT, context_records TEXT,
      files_changed TEXT, base_sha TEXT, commit_sha TEXT, merged INTEGER);
    CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, run TEXT, created REAL, writer TEXT);
    CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, body TEXT, created REAL);
    CREATE TABLE decisions(id INTEGER PRIMARY KEY, project TEXT, verbatim TEXT, writer TEXT, source TEXT);
    CREATE TABLE datasets(key TEXT, host TEXT, record TEXT, version TEXT, licence TEXT, release_date TEXT, fetched TEXT, unit_column TEXT, split_public TEXT, project TEXT);
    CREATE TABLE data_access(id INTEGER PRIMARY KEY, dataset TEXT, project TEXT, run TEXT, kind TEXT, part TEXT, created REAL);`);
  return db;
}
let serial = 0;
const rid = () => `r20261101000000-${(++serial).toString(16).padStart(6, "0")}`;
function addRun(db: DatabaseSync, task: number, o: any = {}): string {
  const id = o.id ?? rid(), started = o.started ?? NOW - 60;
  db.prepare("INSERT INTO runs(id, task, role, started, ended, outcome, failure_class, cost_usd, reason, structured, tool_calls, tokens) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)")
    .run(id, task, o.role ?? "critic", started, o.ended === undefined ? started + 30 : o.ended, o.outcome === undefined ? "passed" : o.outcome, o.failure_class ?? null,
         o.cost === undefined ? 1 : o.cost, o.reason ?? null, o.structured ?? null, o.tool_calls ?? null, o.tokens ?? null);
  return id;
}
const addProject = (db: DatabaseSync, id: string, o: any = {}) =>
  db.prepare("INSERT INTO projects VALUES(?,?,?,?,?,?,?,?)").run(id, o.lab ?? "labA", o.title ?? id, o.stage ?? "2-data", o.status ?? "active", "exploratory", NOW - 9e5, o.kind ?? "project");
const addTask = (db: DatabaseSync, id: number, project: string, o: any = {}) =>
  db.prepare("INSERT INTO tasks(id,project,type,stage,status,note,created_by) VALUES(?,?,?,?,?,?,?)").run(id, project, o.type ?? "critic", o.stage ?? "2-data", o.status ?? "done", o.note ?? null, null);
function pagesFor(db: DatabaseSync, points: any[] = [], running: any[] = []): Pages {
  const p = new Pages({ state: mkdtempSync(join(tmpdir(), "cp-room-")), runs: "/nonexistent" } as any, db);
  const projects = (db.prepare("SELECT * FROM projects").all() as any[]).map((x) => ({ ...x, stage_label: LABELS[Number.parseInt(x.stage)] ?? x.stage, state_class: "bad", state_text: `Gate closed ${x.title}`, gate: { ok: false, next: "x", missing: [x.title] }, last_verdict: "REVISE", details: [] }));
  p.views = { overview: { terms: { stage_labels: LABELS, banner: "" }, stages: { exploratory: STAGES, confirmatory: STAGES }, projects, running, spend_today_usd: 0 }, points: { points } };
  p.lastRead = NOW;
  return p;
}
const point = (o: any = {}) => ({ id: "p1", record: 7, project: "p", title: "T", kind: "decision", short: "Which one?", question: "Which one?", options: ["yes", "no"], default: "yes", body_sha: "a".repeat(64), sign_command: null, ...o });

test("a cost that is not known never reads as 0", () => {
  assert.equal(costText(sumCost([{ cost_usd: 2, ended: 1 }, { cost_usd: null, ended: 1 }])), "$2.00 + 1 unknown");
  assert.equal(costText(sumCost([{ cost_usd: null, ended: 1 }])), "unknown");
  assert.equal(costText(sumCost([{ cost_usd: null, ended: null }])), "not known yet");
  assert.equal(costText(sumCost([{ cost_usd: 2, ended: 1 }, { cost_usd: null, ended: null }])), "$2.00");
  assert.equal(costText(sumCost([])), "$0.00");
  assert.equal(usd(null), "unknown");
  assert.equal(dur(null), "unknown");
  const db = ledger(); addProject(db, "p"); addTask(db, 1, "p"); addRun(db, 1, { cost: null, started: NOW - 1, ended: NOW });
  const pg = pagesFor(db);
  assert.match(pg.status(), /Today <b>unknown<\/b>/);
  assert.match(pg.hero(), /<p class="big">unknown<\/p>/);
  assert.match(pg.cost(), /class="unk"/);
});

test("days, first try and roles count what the ledger holds", () => {
  const db = ledger(); addProject(db, "p"); addTask(db, 1, "p"); addTask(db, 2, "p"); addTask(db, 3, "p");
  addRun(db, 1, { started: NOW - 100, outcome: "failed", cost: 2 }); addRun(db, 1, { started: NOW - 50 });
  addRun(db, 2, { started: NOW - 90 });
  addRun(db, 3, { started: NOW - 10, ended: null, outcome: null, cost: null });   // a running first run is not counted yet
  addRun(db, 2, { started: NOW - 90 * 86400, cost: 500 });                         // outside the window
  const s = new Stats(db), days = s.days(60);
  assert.equal(days.length, 60);
  assert.equal(days.reduce((a, d) => a + d.n, 0), 4);
  assert.equal(days.reduce((a, d) => a + d.cost.known, 0), 4);
  assert.equal(days.reduce((a, d) => a + d.cost.open, 0), 1);
  assert.deepEqual({ ...s.firstTry() }, { n: 2, passed: 1 });
  assert.equal(s.byRole()[0].n, 5);
  assert.equal(s.byRole()[0].cost.unknown, 0);
});

test("the stage line needs evidence for a tick and counts the way back", () => {
  const mv = (frm: string, to: string, by = "lifecycle") => ({ frm, to, by });
  const moves = [mv("1-novelty", "2-data"), mv("2-data", "3-design"), mv("3-design", "2-data", "adjudicator run x"), mv("2-data", "3-design"), mv("3-design", "2-data", "adjudicator run y"), mv("2-data", "3-design"), mv("3-design", "2-data", "owner answer record 3")];
  const { stages, arcs } = stageLine({ stage: "2-data" }, STAGES, LABELS, [], [{ stage: "2-data", verdict: "REVISE" }, { stage: "2-data", verdict: "ACCEPT" }, { stage: "2-data", verdict: null }], moves);
  assert.deepEqual(stages.map((s) => s.state), ["nodata", "done", "now", "back"]);
  assert.deepEqual([stages[2].accept, stages[2].sentBack], [1, 1]);
  assert.deepEqual(arcs.map((a) => [a.from, a.to, a.n, a.by]), [[3, 2, 2, "review"], [3, 2, 1, "owner"]]);
  assert.ok(stageLine({ stage: "reported" }, STAGES, LABELS, [], [], moves).stages.every((s) => s.state !== "now"));
  const html = charts.stageTrack(stages, arcs, { cls: "agent", glyph: "dot" }, false);
  assert.equal((html.match(/aria-current="step"/g) || []).length, 1);
});

test("an open point stays live until its task moved on or its project ended, and none is dropped", () => {
  const q = "Task 12 (fetch) is on hold: DataError";
  assert.equal(pointTask({ question: q }), 12);
  assert.equal(pointTask({ question: "About Task 12 (fetch)" }), null);
  assert.equal(triage({}, { status: "active" }, { id: 12, status: "hold" }).live, true);
  assert.equal(triage({}, { status: "paused" }, null).live, true);
  assert.deepEqual(triage({}, { status: "active" }, { id: 12, status: "done" }), { live: false, why: "task 12 is done now" });
  assert.equal(triage({}, { status: "reported" }, null).live, false);
  const db = ledger(); addProject(db, "p"); addTask(db, 12, "p", { status: "quarantine" }); addTask(db, 13, "p");
  const pts = [point(), point({ record: 8, question: q, short: q, options: [], default: "" }), point({ record: 9, question: q.replace("12", "13"), short: "s", options: [], default: "" }),
    point({ record: null, id: "pc", kind: "checkpoint", options: [], default: "", sign_command: "factory sign p 2-data <item> approve" })];
  const h = pagesFor(db, pts).needs();
  for (const r of [7, 8, 9]) assert.ok(h.includes(`data-record="${r}"`), `point ${r} has its answer buttons`);
  assert.ok(h.includes('data-action="requeue" data-task="12"') && !h.includes('data-task="13"'));
  assert.ok(h.includes("factory sign p 2-data &lt;item&gt; approve") && h.includes("Default: yes"));
  assert.equal((h.match(/class="note"/g) || []).length, 3);
  assert.match(h, /1 open point looks overtaken/);
  assert.match(pagesFor(db, pts).hero(), /3 points need/);
});

test("charts hold for no data, one run and many runs", () => {
  assert.match(charts.tape([]), /No runs/); assert.match(charts.timeline([], [], () => ""), /No runs/);
  assert.match(charts.pairedBars([]), /No runs/); assert.match(charts.butterfly([{ label: "a", accept: 0, sentBack: 0 }]), /No review/);
  const run = (i: number, o: any = {}) => ({ id: `r20261101000000-${i.toString(16).padStart(6, "0")}`, task: i, role: "critic", started: NOW - i * 7000, ended: NOW - i * 7000 + 60, outcome: i % 5 ? "passed" : "failed", failure_class: null, cost_usd: 1, project: "p", stage: "2-data", type: "critic", ...o });
  for (const n of [1, 2000]) {
    const rs = Array.from({ length: n }, (_, i) => run(i + 1)).reverse(), h = charts.timeline(rs, [{ key: "2-data", label: "Data" }], (r) => r.stage) + charts.tape(rs);
    assert.ok(!/NaN|Infinity|undefined/.test(h));
    for (const m of h.matchAll(/left:([\d.]+)%;width:([\d.]+)%/g)) assert.ok(Number(m[1]) + Number(m[2]) <= 100.01);
  }
  assert.equal(charts.tapeHeight(0), 12); assert.equal(charts.tapeHeight(1e6), 100);
  assert.deepEqual([0, 0.3, 193, 200, 201].map(charts.niceMax).map((x) => +x.toFixed(6)), [1, 0.4, 200, 200, 400]);
});

test("folded time keeps the order and hides only idle gaps", () => {
  const h = 3600, { segs, at } = charts.foldTime([[0, h], [2 * h, 3 * h], [500 * h, 501 * h]]);
  assert.equal(segs.length, 2);
  assert.ok(at(0) === 0 && at(h) < at(2 * h) && at(3 * h) < at(500 * h) && Math.abs(at(501 * h) - 100) < 1e-6);
  const many = charts.foldTime(Array.from({ length: 400 }, (_, i) => [i * 1e5, i * 1e5 + 10] as [number, number]));
  assert.ok(many.segs.every((s) => s.w > 0) && many.segs[399].x + many.segs[399].w <= 100.0001);
});

test("ledger text is inert in every page, chart and readout", () => {
  const db = ledger(); addProject(db, "p", { title: EVIL }); addProject(db, "lab", { title: EVIL, kind: "lab", stage: "0-question" });
  addTask(db, 1, "p", { type: EVIL, note: EVIL, status: "failed" });
  const id = addRun(db, 1, { role: EVIL, outcome: "failed", failure_class: EVIL, reason: Array(9).fill(EVIL).join("\n"), tokens: '{"output_tokens":5}',
    tool_calls: JSON.stringify({ [EVIL]: 2 }), structured: JSON.stringify({ handoff: EVIL, verdict: EVIL, findings: [{ severity: EVIL, issue: EVIL, fix: EVIL }, EVIL, null], [EVIL]: EVIL }) });
  addRun(db, 1, { role: EVIL });
  for (const kind of ["task_hold", "advanced", "answer_applied", EVIL]) db.prepare("INSERT INTO events(project, kind, body, created) VALUES(?,?,?,?)").run("p", kind, JSON.stringify({ reason: EVIL, frm: EVIL, to: EVIL, effect: EVIL, task: EVIL }), NOW);
  db.prepare("INSERT INTO events(project, kind, body, created) VALUES('p','advanced','{broken',?)").run(NOW);
  db.prepare("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p','verdict',?,?,?,?)").run(EVIL, "{broken", EVIL, NOW);
  db.prepare("INSERT INTO decisions(project, verbatim, writer, source) VALUES('p',?,?,?)").run(EVIL, EVIL, EVIL);
  const pg = pagesFor(db, [point({ title: EVIL, short: EVIL, question: EVIL + "x".repeat(400), options: [EVIL], default: EVIL, kind: EVIL, sign_command: EVIL })], [{ run: id, role: EVIL, project: "p", task: 1, started: NOW }]);
  for (const h of [pg.overview(), pg.project("p")!, pg.project("lab")!, pg.run(id)!, pg.datasets()]) {
    assert.ok(!h.includes("<img"), "markup from the ledger");
    assert.ok(!/data-tip="[^"]*<|on\w+=alert\(1\)>/.test(h));
    assert.ok(!/<script(?! src="\/static\/)/.test(h), "no inline script");
  }
  pg.viewError = EVIL;
  assert.ok(!pg.overview().includes("<img"));
});

test("an empty ledger renders every page", () => {
  const pg = pagesFor(ledger()), h = pg.overview() + pg.datasets();
  assert.match(h, /Nothing needs you/);
  assert.ok(!/NaN|Infinity|undefined/.test(h));
  assert.equal(pg.project("none"), null);
  assert.equal(pg.fragment("constructor"), null);
});

test("log lines say what the event says", () => {
  const e = (kind: string, body: unknown) => eventLine({ project: "p", kind, body: JSON.stringify(body), created: NOW });
  assert.equal(e("advanced", { frm: "9-paper-review", to: "8-writing", by: "adjudicator run r" }).cls, "fail");
  assert.equal(e("advanced", { frm: "9-paper-review", to: "5-analysis", by: "owner answer record 1" }).cls, "human");
  assert.equal(e("advanced", { frm: "9-paper-review", to: "reported" }).text, "reported");
  assert.equal(e("some_new_kind", { task: 4 }).text, "some new kind, task 4");
  const db = ledger(); addProject(db, "p"); addTask(db, 1, "p");
  for (let i = 0; i < 5; i++) addRun(db, 1, { started: NOW - i });
  assert.deepEqual(new Stats(db).log(10).map((l) => l.n), [5]);
});

test("the shell: login pages load no app script, the style has both modes and reduced motion", () => {
  assert.ok(!layout("Log in", "x", "", "", true).includes("app.js") && layout("t", "x").includes("app.js"));
  const css = readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "static", "style.css"), "utf8");
  assert.ok(css.includes("prefers-color-scheme:dark") && css.includes("prefers-reduced-motion:reduce") && !/url\(|@import/.test(css));
});
