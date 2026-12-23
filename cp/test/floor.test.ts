// The factory floor: model builder, renderer and the lab figures. Run: node --test cp/test/floor.test.ts
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { buildFloorModel, renderFloor, tally, laneState, type FloorModel } from "../lib/floor.ts";

const STAGES = { exploratory: ["0-ask", "1-look", "2-make", "3-check"], confirmatory: ["0-ask", "1-look", "2-make", "3-check", "4-ship"] };
const LABELS = ["Ask", "Look", "Make", "Check", "Ship"];
const EVIL = `<script>alert(1)</script>"'><img src=x onerror=alert(1)>`;

function ledger() {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, lease_deadline REAL);
           CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, body TEXT);`);
  const task = (project: string, type: string, stage: string, status: string, lease: number | null = null) =>
    Number(db.prepare("INSERT INTO tasks(project, type, stage, status, lease_deadline) VALUES(?,?,?,?,?)").run(project, type, stage, status, lease).lastInsertRowid);
  const move = (project: string, frm: string, to: string, kind = "advanced") =>
    db.prepare("INSERT INTO events(project, kind, body) VALUES(?,?,?)").run(project, kind, JSON.stringify({ frm, to }));
  return { db, task, move };
}
const proj = (id: string, o: any = {}) => ({ id, kind: "project", lab: "labA", title: `Title ${id}`, mode: "exploratory", stage: "0-ask", status: "active", state_text: "Gate closed", gate: { ok: false }, ...o });
const view = (projects: any[], running: any[] = []) => ({ contract: 1, stages: STAGES, terms: { stage_labels: LABELS }, projects, running, spend_today_usd: 0 });
const NOW = 1000;
const build = (db: DatabaseSync, projects: any[], running: any[] = [], points: any[] = [], opt: any = {}) => buildFloorModel(view(projects, running), { points }, db, { now: NOW, ...opt });
const only = (m: FloorModel) => m.lanes[0].crates[0];

test("stations come from the view contract, for the modes a lab uses", () => {
  const { db } = ledger();
  const m = build(db, [proj("a"), proj("b", { lab: "labB", mode: "confirmatory", stage: "4-ship" })]);
  assert.deepEqual(m.lanes.map((l) => l.stations.map((s) => s.label)), [LABELS.slice(0, 4), LABELS]);
  assert.equal(m.lanes[1].crates[0].at, 4);
});

test("states: each one from its own ledger fact", () => {
  const { db, task } = ledger();
  const run = (project: string, t: number) => ({ task: t, project, type: "write", run: `r-${project}`, role: "writer", started: 1 });
  const w = task("work", "write", "0-ask", "running", NOW + 60), dead = task("dead", "write", "0-ask", "running", NOW - 60);
  task("fail", "write", "0-ask", "failed"); task("healed", "write", "0-ask", "failed"); task("healed", "write", "0-ask", "done");
  task("old", "write", "0-ask", "failed"); task("wait", "write", "0-ask", "queued");
  const m = build(db, [proj("work"), proj("dead"), proj("fail"), proj("healed"), proj("old", { stage: "1-look" }), proj("wait"), proj("ask"), proj("open", { gate: { ok: true } }),
    proj("still", { status: "paused_limit" }), proj("gone", { status: "stopped" }), proj("end", { status: "reported", stage: "reported" })],
    [run("work", w), run("dead", dead)], [{ project: "ask", short: "Which one?" }, { project: "end", short: "late point" }, { project: "gone", short: "late point" }]);
  const st = Object.fromEntries(m.lanes[0].crates.map((c) => [c.id, c.state]));
  assert.deepEqual(st, { work: "work", dead: "fault", fail: "fault", healed: "idle", old: "idle", wait: "queued", ask: "owner", open: "ready", still: "paused", gone: "stopped", end: "done" });
  const t = tally(m);
  assert.deepEqual([t.agents, t.owner, t.fault, t.done], [1, 1, 2, 1]);
  assert.equal(laneState(m.lanes[0]), "work");
});

test("no motion without a live run", () => {
  const { db, task } = ledger();
  const t = task("a", "write", "0-ask", "running", NOW - 1);
  const r = [{ task: t, project: "a", type: "write", run: "r1", role: "writer", started: 1 }];
  const moving = /class="[^"]*\brun\b/;
  assert.ok(!moving.test(renderFloor(build(db, [proj("a")], r))), "an expired lease is no activity");
  db.prepare("UPDATE tasks SET lease_deadline=?").run(NOW + 9);
  const m = build(db, [proj("a"), proj("b", { lab: "labB" })], r), html = renderFloor(m);
  assert.equal((html.match(/class="lane [^"]*\brun\b/g) || []).length, 1, "only the belt with the run moves");
  assert.ok(html.includes('href="/run/r1"'));
  assert.ok(!moving.test(renderFloor({ ...m, error: "view broken" })), "a broken view stands still");
});

test("a send-back stays until the project passes that stage again", () => {
  const { db, move } = ledger();
  move("a", "0-ask", "1-look"); move("a", "1-look", "2-make"); move("a", "2-make", "3-check"); move("a", "3-check", "1-look"); move("a", "1-look", "2-make"); move("a", "2-make", "0-ask", "reopened");
  const at = (stage: string, status = "active") => only(build(db, [proj("a", { stage, status })])).back;
  assert.deepEqual(at("0-ask"), { from: 2, to: 0, times: 2 });
  assert.equal(at("2-make"), undefined);
  assert.equal(at("0-ask", "stopped"), undefined);
  assert.ok(renderFloor(build(db, [proj("a")])).includes('class="rail"'));
});

test("an experiment lab is counts, never one node for each trial", () => {
  const { db, task } = ledger();
  const e = (id: string) => proj(id, { lab: "labX", kind: "experiment", stage: "experiment" });
  const size = (n: number) => { while ((db.prepare("SELECT COUNT(*) AS n FROM tasks").get() as any).n < n) task("x", "trial", "experiment", "done"); return renderFloor(build(db, [e("x")])).length; };
  task("x", "design_review", "experiment", "done");
  const small = size(60), large = size(3000);
  assert.ok(large < small * 1.2, `${small} -> ${large}`);
  task("x", "trial", "experiment", "queued"); task("x", "trial", "experiment", "cancelled");
  const l = build(db, [e("x")]).lanes[0];
  assert.deepEqual(l.stations.map((s) => [s.label, s.counts!.done, s.counts!.open]), [["Design review", 1, 0], ["Trial", 2999, 1]]);
  assert.equal(l.crates[0].at, 1);
});

test("the lab project is the head of its belt, a project without a lab belongs to the core", () => {
  const { db } = ledger();
  const m = build(db, [proj("lab", { kind: "lab", title: "Lab One" }), proj("meta", { kind: "meta", lab: null, stage: "audit" })]);
  assert.equal(m.lanes.length, 1);
  assert.deepEqual([m.lanes[0].name, m.lanes[0].head!.id, m.lanes[0].crates.length, m.core[0].id], ["Lab One", "lab", 0, "meta"]);
  assert.match(renderFloor(m), /No project on this belt/);
});

test("all ledger text is escaped", () => {
  const { db, task } = ledger();
  const t = task(EVIL, EVIL, EVIL, "running"); task("q", EVIL, "0-ask", "failed");
  const ps = [proj(EVIL, { title: EVIL, lab: EVIL, state_text: EVIL }), proj("q", { title: EVIL, lab: EVIL }), proj("l", { kind: "lab", lab: EVIL, title: EVIL }), proj("x", { kind: "experiment", stage: EVIL, lab: EVIL, title: EVIL }), proj("m", { lab: null, stage: "audit", title: EVIL }),
    proj("d", { lab: EVIL, title: EVIL, status: "reported" })];
  const html = renderFloor(build(db, ps, [{ task: t, project: EVIL, type: EVIL, run: EVIL, role: EVIL, started: 1 }], [{ project: "l", short: EVIL }], { error: EVIL }));
  assert.ok(!/<script|<img/i.test(html));
  for (const tag of html.match(/<[a-z][^>]*>/gi)!) assert.ok(!/\sonerror=/.test(tag.replace(/"[^"]*"/g, '""')), tag);
});

test("empty, one and very many", () => {
  const { db } = ledger();
  const none = renderFloor(buildFloorModel(undefined, undefined, db));
  assert.match(none, /No lab team yet/);
  assert.match(none, /Free bay for a lab team/);
  const long = "A very long project title that goes on and on ".repeat(8);
  const many = Array.from({ length: 16 }, (_, l) => Array.from({ length: 40 }, (_, i) => proj(`p${l}-${i}`, { lab: `lab${l}`, title: long, stage: STAGES.exploratory[i % 4] }))).flat();
  for (const ps of [[proj("one")], many]) {
    const html = renderFloor(build(db, ps));
    assert.ok(!/NaN|undefined|Infinity/.test(html));
    for (const p of ps) assert.ok(html.includes(`href="/project/${p.id}"`), p.id);   // in the list, if not in the scene
  }
  const html = renderFloor(build(db, many));
  assert.ok((html.match(/class="crate /g) || []).length <= 16 * 4 * 3);
  const keys = [...html.matchAll(/data-k="([^"]*)"/g)].map((m) => m[1]);
  assert.equal(new Set(keys).size, keys.length, "keys are unique: the live update depends on it");
});

test("flags never cover each other", () => {
  const { db } = ledger();
  const ps = Array.from({ length: 6 }, (_, l) => STAGES.exploratory.map((stage, i) => proj(`p${l}-${i}`, { lab: `lab${l}`, title: "Quite a long title for one flag", stage }))).flat();
  const points = ps.map((p: any) => ({ project: p.id, title: p.title, short: "a question" }));
  const r = [...renderFloor(build(db, ps, [], points)).matchAll(/class="fb" x="([-\d.]+)" y="([-\d.]+)" width="(\d+)" height="(\d+)"/g)].map((m) => m.slice(1).map(Number));
  assert.equal(r.length, 24);
  r.forEach((a, i) => r.slice(i + 1).forEach((b) => assert.ok(a[0] >= b[0] + b[2] || b[0] >= a[0] + a[2] || a[1] >= b[1] + b[3] || b[1] >= a[1] + a[3], `${a} / ${b}`)));
});

