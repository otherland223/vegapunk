// The page of one lab and the page Teams, on an invented team with a form of its own: what happens at each stage, where each project stands,
// where work goes back to, when the owner is asked. A team without a form, a broken form and a team without gates are told apart.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdirSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { explain } from "../lib/decide.ts";
import { chosen, perRow, plan, planOf, returns, whole, you } from "../lib/lab.ts";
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
  assert.ok(room("0").includes("/project/w1") && !room("0").includes("/project/w2") && room("1").includes("/project/w2") && h.split('class="room end1"')[1].split('class="sheets"')[0].includes("/project/w3") && !h.split("<ol start")[1].split("</ol>")[0].includes("/project/w3"), "each project in the room of its stage");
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
const longWay = (n: number, o: (i: number) => any = () => ({})) => { const ids = Array.from({ length: n }, (_, i) => `${i}-s${i}`), steps = ids.map((id, i) => ({ ...TEAM().steps[0], id, label: `Name ${i}`, stage: id, ...o(i) })), m = setup().model(wire(TEAM({ steps, back: [] }))); return planOf(m, "r", { stages: [...ids.map((_, i) => `Name ${i}`), "Reported"].map((name) => ({ name })), keys: ids, mode: "exploratory", ps: [] } as any, m.forms); };
test("a rule that most stages share is one sentence that names the exceptions, and the rules of each stage still say it", () => {
  const h = plan(longWay(4, (i) => (i === 3 ? { owner: "signs the text" } : {})), [], 0), dl = text(h.split('<dl class="all1">')[1]);
  assert.match(dl, /You are asked When it is stuck, at every stage except Name 3 \( ?you sign the text ?, also when it is stuck\)\./); assert.match(dl, /Other agents review No review at any stage\./);
  assert.ok(!h.split("<dl")[0].includes("You are asked"), "a rule in a sentence has no row"); assert.match(h.split("<dl")[0], /Works here/);
});
test("only stages stand in the row, a project stands in its stage, and what finished or ended early stands below", () => {
  const p = longWay(3), pj = (id: string, state: string, at: number) => ({ id, code: id.toUpperCase(), title: id, words: {}, state, at, stage: p.stops[Math.min(at, 2)].id, last: 1 }) as any, h = plan(p, [pj("a", "run", 1), pj("b", "done", 3), pj("c", "stop", 2)], 0), row = h.split("<ol start")[1].split("</ol>")[0], under = h.split("</ol>")[1];
  assert.equal(row.split('<li class="room').length - 1, 3); assert.ok(row.split('data-col="0.1"')[1].split("<li")[0].includes("/project/a")); assert.ok(!/project\/[bc]/.test(row) && under.includes("/project/b") && under.includes("/project/c")); assert.match(text(under), /Ended early C c At Name 2/);
  assert.match(row, /<i class="past"><\/i><i class="now"><\/i><i><\/i>/, "the small bar says how far it is");
});
test("a long way stands in two rows with every stage in order, and its ways back are words there", () => {
  assert.deepEqual([1, 6, 10, 11, 14, 17].map(perRow), [1, 6, 10, 6, 7, 6]); const h = plan(longWay(14), [], 0); assert.equal(h.split('<div class="belt many"').length - 1, 2); assert.deepEqual([...h.matchAll(/data-col="0\.(\d+)"/g)].map((x) => Number(x[1])), Array.from({ length: 14 }, (_, i) => i)); assert.match(h, /Stages 8 to 14/); assert.match(h, /<ol start="8">/);
});
test("no word breaks in a room, only one that no column could hold may", () => { assert.equal(whole("Memorisation checker of Interpretations"), "Memorisation checker of Interpretations"); assert.equal(whole("Autocorrelationofmeasurements <b>"), '<span class="long">Autocorrelationofmeasurements</span> &lt;b&gt;'); });
test("a lab without a project has a page that says so", () => { const x = setup(); x.project("words-lab", "0-draft", { kind: "lab" }); const h = new Pages([x.model(wire(TEAM()))]).lab("words"); assert.ok(h && /No project yet|has no project yet/.test(h)); });
test("a team without gates is not shown with gates", () => {
  const steps = TEAM().steps.map((s: any) => ({ ...s, stage: "all" })), x = setup(); x.project("w1", "0-draft"); const pg = new Pages([x.model(wire(TEAM({ steps, startable: false })))]), t = text(pg.lab("words")!);
  assert.match(t, /No gate of the core moves these projects/); assert.ok(!t.includes("To go on, all of this") && !t.includes("the stage is done again") && !t.includes("Its gate is closed"));
  assert.match(text(pg.teams()), /No gates of the core/);
});
test("arrows start at every stage that sends work back, and no stage is open until one is asked for", () => {
  const x = setup(); x.project("w1", "1-review"); const m = x.model(wire(TEAM())), ps = [{ id: "w1", state: "you", at: 1, stage: "1-review", last: 1 }] as any[];
  const p = planOf(m, "r", { stages: [{ name: "Draft" }, { name: "Review" }, { name: "Reported" }], keys: ["0-draft", "1-review"], mode: "exploratory", ps } as any, m.forms);
  assert.deepEqual(returns(p.stops), [{ to: 0, name: "Draft", from: [1] }]); const h = plan(p, [], 0); assert.deepEqual(["up", "along", "down", "joint"].map((k) => h.split(`<i class="${k}`).length - 1), [1, 2, 1, 0], "one line: out of a room, along both columns, into a room"); assert.match(h, /<b>Can go back to<\/b><div>Draft<\/div>/); assert.deepEqual([chosen(p), chosen(p, "0"), chosen(p, "9")], [null, 0, null]);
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

// ---------- the profile of a team ----------
test("the rights of a team: a grid of stages, the exact words behind it, and nothing from the wire is taken as HTML", () => {
  const say = { reads: "all files of the project", writes: EVIL, web: "searches and opens pages", runs: "nothing", time: "50 minutes", money: "8 USD" }, base = { kind: "agent", core: false, reviews: false, tools: ["Read", "WebSearch"], web: ["WebSearch"], reads: "project", writes: ["a.md"], writes_set_by_code: false, sandbox: "", agent_code: "", online: "", after_yes: "", outside: "", model: "opus", say };
  const profile = { fresh: "Each task starts a new agent.", steps: [{ id: "0-draft", label: "Draft", modes: [], level: 4, back: [] }, { id: "1-review", label: "Review", modes: [], level: 1, back: [{ to: "0-draft", when: "the critic says REVISE", limit: "rounds" }] }], limits: { rounds: { meaning: "x", numbers: { value: 3 } } },
    workers: [{ ...base, name: "scout", steps: ["0-draft"], level: 4, why: "It reads and searches.", held_by: "Only its instructions" }, { ...base, name: "critic", web: [], reads: "some", writes: [], reviews: true, steps: ["1-review"], level: 1, why: "", held_by: "" }, { ...base, name: "gpu", kind: "program", steps: [], level: 4, after_yes: "gpu_rent", outside: "by hand", why: "", held_by: "" }],
    people: [{ id: "a", at: ["1-review"], when: EVIL, say: { level: "3", who: "only you", silent: "What it holds stands still" } }, { id: "b", at: [], when: "the disk is full", say: { level: "3", who: "only you", silent: "Other work goes on" } }], judges: false, boxes: [{ name: "x", used_by: ["gpu"], online_for: [], places: { "/usr": { how: ["read"], what: "programs" }, "/bin2": { how: ["read"], what: "programs" } } }],
    in: { starts_with: ["charter"], packages: [] }, out: { files: ["a.md"], package: "" }, rules: [{ held: true, text: "No shell." }, { held: false, text: "Not in a sandbox." }], rule: { 4: "four" }, risk: { level: 4, workers: ["scout"], why: ["It reads and searches."], held_by: ["Only its instructions"], after_yes: [{ name: "gpu", level: 4, why: "" }] } };
  const x = setup(); x.project("w1", "0-draft"); const h = new Pages([x.model(wire({ ...TEAM(), profile }))]).teams(), t = text(h);
  assert.ok(!h.includes("<img")); for (const w of ["Each task starts a new agent.", "Highest risk level: cannot be undone", "By scout", "Only after your yes: gpu, level 4", "Web: yes", "Reads: in part", "To Draft: the critic says REVISE. Limit: rounds, 3", "Questions from any stage: 1", "What no program holds Not in a sandbox."]) assert.ok(t.includes(w), w);
  assert.equal(h.split('class="pf-row"').length - 1, 3); assert.match(h, /<code>\/usr<\/code> <code>\/bin2<\/code>/);
  for (const bad of [null, 3, {}, { steps: [], workers: 1 }]) assert.ok(!new Pages([setup().model(wire({ ...TEAM(), profile: bad }))]).teams().includes('id="rights"'), "an older factory sends no profile");
});
