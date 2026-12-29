// The page of one lab and the page Teams, on an invented team with a form of its own: what happens at each stage, where each project stands,
// where work goes back to, when the owner is asked. A team without a form, a broken form and a team without gates are told apart.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { explain } from "../lib/decide.ts";
import { chosen, plan, planOf, returns, soft, you } from "../lib/lab.ts";
import { turns } from "../lib/belts.ts";
import { forms, mechanics } from "../lib/mechanics.ts";
import { Model } from "../lib/model.ts";
import { Pages } from "../lib/pages.ts";

const NOW = Date.now() / 1000, EVIL = `<img src=x onerror=alert(1)>"'`;
const TEAM = (o: any = {}) => ({ name: "translation", purpose: `Translate one text. ${EVIL}`, modes: ["exploratory"], startable: true,
  limits: { rounds: { meaning: "reviews of one step. Then the owner is asked", value: 4 }, repairs: { meaning: "repairs", value: 2 } },
  roles: { translate: { as: "translator", prompt: "p.md", writes: ["out/*.md"], records: ["draft"], about: `You translate. ${EVIL}` }, count: { as: "runner", program: "count_task", records: ["count"] }, judge: { as: "critic", reviews: true, prompt: "r.md", records: ["verdict"] } },
  steps: [{ id: "0-draft", label: "Draft", work: ["translate", "count"], makes: ["draft"], checks: ["count"] }, { id: "1-review", label: "Review", work: ["judge"], takes: ["draft"], verdict: "ACCEPT", owner: "signs the text, and its title" }],
  back: [{ from: ["1-review"], to: "0-draft", by: ["judge"], when: "a sentence is missing", work: ["translate"], limit: "rounds" }, { from: ["0-draft"], by: ["count"], when: "the count differs", work: ["translate"], limit: "repairs" }],
  questions: [{ id: "a", when: "the owner has to choose a word", from: ["0-draft"], judges: true }, { id: "b", when: "a rule is unclear" }, { id: "c", when: "never here", modes: ["confirmatory"] }], ...o });
const wire = (...teams: any[]) => forms({ contract: 1, teams, core_questions: ["the disk is full", "its gate is closed"] });

function setup(pack = "translation", stages = ["0-draft", "1-review"]) {
  const db = new DatabaseSync(":memory:"), state = mkdtempSync(join(tmpdir(), "cp-lab-")), control = join(state, "control"); mkdirSync(control);
  db.exec(`CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL); CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, note TEXT, created_by TEXT, lease_deadline REAL, input TEXT);
    CREATE TABLE runs(id TEXT PRIMARY KEY, task INTEGER, role TEXT, started REAL, ended REAL, outcome TEXT, failure_class TEXT, cost_usd REAL, structured TEXT, reason TEXT);
    CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, run TEXT, created REAL, writer TEXT); CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, body TEXT, created REAL);
    CREATE TABLE decisions(id INTEGER PRIMARY KEY, project TEXT, verbatim TEXT, writer TEXT, source TEXT, record INTEGER, created REAL);`);
  const points: any[] = [], x = { db, points,
    project: (id: string, stage: string, o: any = {}) => db.prepare("INSERT INTO projects VALUES(?,?,?,?,?,'exploratory',?,?)").run(id, o.lab ?? "words", o.title ?? id, stage, o.status ?? "active", NOW - 9e5, o.kind ?? "project"),
    rec: (project: string, kind: string, stage: string, body: any) => Number(db.prepare("INSERT INTO records(project, kind, stage, body, created, writer) VALUES(?,?,?,?,?,'runner')").run(project, kind, stage, JSON.stringify(body), NOW - 50).lastInsertRowid),
    ask: (project: string, stage: string, body: any) => { const record = x.rec(project, "interaction_point", stage, { blocking: true, type: "decision", ...body }); points.push({ id: `p${record}`, record, project, title: project, kind: "decision", short: body.short, question: body.question, options: body.options, default: "", body_sha: "a".repeat(64), sign_command: null }); },
    model: (fs: any[]) => { const m = new Model({ name: "main", state, control, runs: "/nonexistent", spec: "/nonexistent" } as any, db); m.views = { overview: { pack, terms: {}, stages: { exploratory: stages }, projects: (db.prepare("SELECT * FROM projects").all() as any[]).map((p) => ({ ...p, gate: { missing: [] }, details: [] })), running: [] }, points: { points } } as any; m.lastRead = NOW; m.forms = fs; return m; } };
  return x;
}
const text = (h: string) => h.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

test("the form of a team says who works, what is checked, how often, where work goes back to and when the owner is asked", () => {
  const [f] = wire(TEAM()), { stations: [a, b], lab } = mechanics(f, "exploratory"); assert.equal(lab, null);
  assert.deepEqual([a.work.map((w) => w.name), a.checks.map((w) => w.kind), a.reviews.length, a.repairs, a.rounds, a.gate], [["Translator"], ["program"], 0, 2, null, true]);
  assert.deepEqual([b.reviews.map((w) => w.name), b.rounds, b.sign, b.backs[0].toName], [["Critic"], 4, "signs the text, and its title", "Draft"]);
  assert.deepEqual([a.asks.map((q) => [q.when, q.judges]), b.asks.length], [[["the owner has to choose a word", true], ["a rule is unclear", false]], 1], "a question of another mode or step is not here");
  assert.equal(you("the owner signs it, and the owner's note goes with it"), "you sign it, and your note goes with it");
});
test("what comes over the wire is checked: a broken form is a team with a name only", () => {
  assert.deepEqual(forms(null), []); assert.deepEqual(forms({ teams: [3, {}, { name: 4 }] }), []);
  for (const bad of [{ steps: [] }, { steps: [{ id: 1 }] }, { roles: null }, { roles: { a: {} } }]) assert.equal(wire(TEAM(bad))[0].steps, undefined);
  const [f] = wire({ name: "x", problem: "no steps" }); assert.deepEqual([f.name, f.problem], ["x", "no steps"]);
});
test("the page of a lab of an unknown team: each project at its stage, the rules of each stage, and nothing of it is run as HTML", () => {
  const x = setup(); x.project("words-lab", "0-draft", { kind: "lab", title: `Words: ${EVIL}` }); x.project("w1", "0-draft"); x.project("w2", "1-review", { title: EVIL }); x.project("w3", "reported", { status: "reported" });
  const m = x.model(wire(TEAM())), pg = new Pages([m]), h = pg.lab("words")!, room = (id: string) => h.split(`data-col="0.${id}"`)[1].split(/<li class="room/)[0];
  assert.ok(!h.includes("<img") && !/undefined|NaN|\[object/.test(h));
  assert.ok(room("0").includes("/project/w1") && !room("0").includes("/project/w2") && room("1").includes("/project/w2") && h.split('class="room end1"')[1].split("</ol>")[0].includes("/project/w3"), "each project in the room of its stage");
  assert.match(h, /<header class="lab-plate"[^]*<h1>[^]*<\/header>[^]*class="plan /, "the name plate stands above the rooms");
  const t = text(h); for (const w of ["Translation team", "Translator", "Must pass", "Up to 4 reviews", "Up to 2 repairs", "You sign the text", "Back to Draft", "AI judges may answer this first", "You have to choose a word.", "The core can ask here too. The disk is full.", "The work itself runs from"]) assert.ok(t.includes(w), w);
  assert.equal(pg.lab("nowhere"), null); assert.equal(pg.labFragment("words", "", "nothing"), null); assert.ok(pg.labFragment("words", "", "plana")!.includes("/project/w1"));
  assert.match(pg.lab("words", "", "0.1")!, /class="sheet on" id="s0-1"/); assert.match(pg.lab("words", "", "0.1")!, /data-sheets="0">/);
  for (const w of ["", "0.99"]) assert.ok(!pg.lab("words", "", w)!.includes("sheet on") && pg.lab("words", "", w)!.includes('data-sheets="0" hidden'), "closed until a stage is asked for");
  assert.ok(h.indexOf('class="mut src1"') > h.lastIndexOf('class="sheet"'), "the source stands at the bottom");
  assert.ok(pg.projectFragment("w1", "top")!.includes('href="/lab/words"'), "the crumb of a project leads to its lab");
});
test("without a form the page shows the names of the stages it knows and says what is missing", () => {
  for (const fs of [[], wire(TEAM({ steps: [] }))]) { const x = setup(); x.project("w1", "1-review"); const h = new Pages([x.model(fs)]).lab("words")!; assert.match(text(h), /Only the names of the stages are known/); assert.ok(h.includes("/project/w1") && !/undefined|NaN/.test(h)); }
});
test("the labs stand one team after the other, and the order holds when projects come", () => {
  const xs = [["r", "City"], ["r", "AI"], ["e", "AI"], ["r", "Transport"], ["s", "Web"], ["s", "Tools"]] as [any, string][], order = (l: typeof xs) => turns(l, (x) => x[0], (x) => x[1]).map((x) => x.join(" "));
  const want = ["r City", "s Web", "e AI", "r AI", "s Tools", "r Transport"]; assert.deepEqual(order(xs), want);
  assert.deepEqual(order([...xs, ["r", "City"]]), ["r City", "r City", ...want.slice(1)], "a second group of a lab stays beside it"); assert.deepEqual(order([...xs, ["r", "New"]]), [...want, "r New"]); assert.deepEqual(order([]), []);
});
test("a value that neighbours share stands once across them, with the text of each stage kept for a screen reader", () => {
  const ids = ["0-a", "1-b", "2-c", "3-d"], steps = ids.map((id, i) => ({ ...TEAM().steps[0], id, label: id, stage: id, owner: i === 3 ? "signs the text" : undefined })), m = setup().model(wire(TEAM({ steps })));
  const h = plan(planOf(m, "r", { stages: [...ids, "Reported"].map((name) => ({ name })), keys: ids, mode: "exploratory", ps: [] } as any, m.forms), [], 0);
  assert.match(h, /class="ln [a-z]+ usual span1" style="--r:3"/); assert.match(h, /class="ln [a-z]+ usual same"/); assert.match(h, /if nothing else stands there/); assert.equal(h.match(/You sign/g)?.length, 1, "the exception stands at its stage");
});
test("a long name may break between syllables, a short one never", () => {
  assert.deepEqual(["Memorisation checker", "Convergence", "Interpreter", "Adjudicator", "Reviewer with context"].map((w) => soft(w).replaceAll("\u00ad", "-")), ["Memo-ri-sa-tion checker", "Con-ver-gence", "Interpre-ter", "Adju-di-ca-tor", "Reviewer with context"]);
});
test("a lab without a project has a page that says so", () => { const x = setup(); x.project("words-lab", "0-draft", { kind: "lab" }); const h = new Pages([x.model(wire(TEAM()))]).lab("words"); assert.ok(h && /No project yet|has no project yet/.test(h)); });
test("a team without gates is not shown with gates", () => {
  const steps = TEAM().steps.map((s: any) => ({ ...s, stage: "all" })), x = setup(); x.project("w1", "0-draft"); const pg = new Pages([x.model(wire(TEAM({ steps, startable: false })))]), t = text(pg.lab("words")!);
  assert.match(t, /No gate of the core moves these projects/); assert.ok(!t.includes("To go on, all of this") && !t.includes("the stage is done again") && !t.includes("Its gate is closed"));
  assert.match(text(pg.teams()), /No gates of the core/);
});
test("arrows start at every stage that sends work back, and no stage is open until one is asked for", () => {
  const x = setup(); x.project("w1", "1-review"); const m = x.model(wire(TEAM())), ps = [{ id: "w1", state: "you", at: 1, stage: "1-review", last: 1 }] as any[];
  const p = planOf(m, "r", { stages: [{ name: "Draft" }, { name: "Review" }, { name: "Reported" }], keys: ["0-draft", "1-review"], mode: "exploratory", ps } as any, m.forms);
  assert.deepEqual(returns(p.stops), [{ to: 0, name: "Draft", from: [1] }]); const h = plan(p, [], 0); assert.deepEqual(["up", "along", "down", "joint"].map((k) => h.split(`<i class="${k}"`).length - 1), [1, 1, 1, 0], "one line: out of a room, along, into a room"); assert.match(h, /<b>Can go back to<\/b><div>Draft<\/div>/); assert.deepEqual([chosen(p), chosen(p, "0"), chosen(p, "9")], [null, 0, null]);
});
test("the page Teams: every installed team with its labs, a team with a problem, and an empty place", () => {
  const x = setup(); x.project("w1", "0-draft"); const h = new Pages([x.model(wire(TEAM(), { name: "broken", problem: EVIL }))]).teams(), t = text(h);
  assert.ok(!h.includes("<img") && h.includes('href="/lab/words"') && h.includes("docs/TEAMS.md")); for (const w of ["Translation team", "2 stages", "Broken team", "Its folder has a problem", "Your team", "runs it"]) assert.ok(t.includes(w), w);
  const none = text(new Pages([setup().model([])]).teams()); assert.match(none, /did not say which teams are installed/); assert.match(none, /Software team/); assert.match(none, /Four risk levels .*Risk level 4 of 4/);
});

// ---------- software: its questions and its results ----------
const SOFT = ["0-requirements", "1-design", "2-tests", "3-build", "4-verify", "5-release"];
test("a software question names each failure and what came instead, and every choice says what it does", () => {
  const x = setup("software", SOFT); x.project("s1", "3-build", { status: "waiting" });
  x.ask("s1", "3-build", { action: "stuck", failures: ["A: it saves", "B"], short: "s1: 2 failure(s) survived 2 fix rounds at 3-build", question: "Which stage owns them?", evidence: [{ locator: "records", note: `A: it saves: expected 1, found 2\nB: ${EVIL}` }, 7], options: ["one more fix round with this evidence", "reopen the tests stage", "stop the project"], recommendation: "one more fix round with this evidence" });
  const m = x.model([]), e = explain(m, m.projects()[0], m.cards()[0]); assert.deepEqual(e.facts, [{ what: "A: it saves", got: "expected 1, found 2" }, { what: "B", got: EVIL }]);
  assert.match(e.title, /the same 2 failures are still there/); assert.match(e.lead.join(" "), /after 2 repairs/); assert.ok(Object.keys(e.effect).length === 3 && !/ledger does not say/.test(new Pages([m]).projectFragment("s1", "top")!));
  assert.ok(!new Pages([m]).projectFragment("s1", "top")!.includes("<img"));
});
test("released software is called released, with the tests of its last full check, and has no evidence grade", () => {
  const x = setup("software", SOFT); x.project("s1", "reported", { status: "reported" }); x.rec("s1", "green_check", "3-build", { cases: 9, failed: 2 }); x.rec("s1", "release_check", "5-release", { cases: 10, failed: 0 }); x.rec("s1", "focus_check", "3-build", { cases: 3, failed: 3 });
  const pg = new Pages([x.model([])]), t = text(pg.projectFragment("s1", "top")!); assert.match(t, /Released/); assert.match(t, /10 of 10 passed/); assert.ok(!/Evidence|Main number|Answer/.test(t));
  const r = text(pg.results("list")); assert.match(r, /Released/); assert.ok(!/Answered|Not graded/.test(r));
});
