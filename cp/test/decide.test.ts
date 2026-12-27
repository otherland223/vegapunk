// The decision cards, the home page, the belts and the study pages: what each says about a case, from in-memory ledgers.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdirSync, mkdtempSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { lanes } from "../lib/belts.ts";
import { broke } from "../lib/broke.ts";
import { check, clean, explain, group, rounds } from "../lib/decide.ts";
import { Model, short } from "../lib/model.ts";
import { failures, lastEvent, sinceYesterday, verdictOf } from "../lib/now.ts";
import { pace } from "../lib/pace.ts";
import { Pages } from "../lib/pages.ts";
import { about, context, doc, docs, gist, progress, related, visits } from "../lib/story.ts";
import { opened, plainWords } from "../lib/study.ts";

const NOW = Date.now() / 1000, STAGES = ["0-question", "1-novelty", "2-data", "3-design", "4-access", "5-analysis", "6-claims"], EVIL = `<img src=x onerror=alert(1)>`;
const RUN = (n: number) => `r20261101000000-${n.toString(16).padStart(6, "0")}`;
function setup() {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, note TEXT, created_by TEXT, lease_deadline REAL, input TEXT);
    CREATE TABLE runs(id TEXT PRIMARY KEY, task INTEGER, role TEXT, started REAL, ended REAL, outcome TEXT, failure_class TEXT, cost_usd REAL, structured TEXT, reason TEXT);
    CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, run TEXT, created REAL, writer TEXT);
    CREATE TABLE events(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, body TEXT, created REAL);
    CREATE TABLE decisions(id INTEGER PRIMARY KEY, project TEXT, verbatim TEXT, writer TEXT, source TEXT, record INTEGER, created REAL);`);
  const state = mkdtempSync(join(tmpdir(), "cp-decide-")), control = join(state, "control"); mkdirSync(control);
  const x = {
    db, points: [] as any[], running: [] as any[], words: null as any,
    project: (id: string, o: any = {}) => db.prepare("INSERT INTO projects VALUES(?,?,?,?,?,'exploratory',?,?)").run(id, o.lab ?? "labA", o.title ?? id, o.stage ?? "5-analysis", o.status ?? "waiting", NOW - 9e5, o.kind ?? "project"),
    run: (n: number, project: string, o: any = {}) => { db.prepare("INSERT INTO tasks(id, project, type, stage, status, input, lease_deadline) VALUES(?,?,?,?,?,?,?)").run(n, project, o.type ?? "critic", o.stage ?? "5-analysis", o.status ?? "done", JSON.stringify(o.input ?? {}), o.lease ?? null);
      db.prepare("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?)").run(RUN(n), n, o.role ?? "critic", o.at ?? NOW - 100 + n, o.outcome === null ? null : (o.at ?? NOW - 100 + n) + 0.5, o.outcome === undefined ? "passed" : o.outcome, o.cls ?? null, o.cost === undefined ? 2 : o.cost, o.structured ? JSON.stringify(o.structured) : null, o.reason ?? null); return RUN(n); },
    rec: (project: string, kind: string, body: any, o: any = {}) => Number(db.prepare("INSERT INTO records(project, kind, stage, body, run, created, writer) VALUES(?,?,?,?,?,?,'runner')").run(project, kind, o.stage ?? "5-analysis", JSON.stringify(body), o.run ?? null, o.at ?? NOW - 50).lastInsertRowid),
    ask: (project: string, body: any, o: any = {}) => { const record = x.rec(project, "interaction_point", { blocking: true, type: "decision", ...body }, o); x.points.push({ id: `p${record}`, record, project, title: project, kind: body.type ?? "decision", short: body.short ?? body.question, question: body.question, options: body.options ?? [], default: body.default ?? "", body_sha: "a".repeat(64), sign_command: null }); return record; },
    model: () => { if (x.words) writeFileSync(join(control, "words.json"), JSON.stringify(x.words)); const m = new Model({ name: "main", state, control, runs: "/nonexistent", spec: "/nonexistent" } as any, db);
      const projects = (db.prepare("SELECT * FROM projects").all() as any[]).map((p) => ({ ...p, gate: { missing: [] }, details: [] }));
      m.views = { overview: { pack: "research", terms: {}, stages: { exploratory: STAGES }, projects, running: x.running }, points: { points: x.points } } as any; m.lastRead = NOW; return m; },
  };
  return x;
}
const revise = (x: ReturnType<typeof setup>, n: number, issue: string, card = "rederivation (record 1)") => { const run = x.run(n, "labA-a1", { structured: { verdict: "REVISE", handoff: "sum", findings: [{ severity: "major", card, issue, fix: "Fit it with <b>200</b> draws." }] } }); x.rec("labA-a1", "verdict", { verdict: "REVISE", role: "critic" }, { run, at: NOW - 100 + n }); return run; };

test("a round limit: the last objection, the rounds, the proposed fix and the past price stand on the card", () => {
  const x = setup(); x.project("labA-a1");
  x.db.prepare("INSERT INTO events(project, kind, body, created) VALUES('labA-a1','advanced',?,?)").run(JSON.stringify({ to: "5-analysis" }), NOW - 99.5);
  x.rec("labA-a1", "verdict", { verdict: "REVISE", role: "critic" }, { at: NOW - 5000 });   // before it came to this stage
  revise(x, 1, "It is slow."); revise(x, 2, "It is wrong."); const last = revise(x, 3, `The second calculation went backwards. h1_D_a is null ${EVIL}`);
  x.ask("labA-a1", { action: "revise_limit:5-analysis", question: "3 REVISE verdicts at 5-analysis", options: ["allow 6 more rounds", "stop the project"], default: "stop the project" }, { run: last });
  const m = x.model(), p = m.projects()[0], e = explain(m, p, m.cards()[0]);
  assert.equal(rounds(m, p).length, 3);
  assert.match(e.lead.join(" "), /asked for changes 3 times.*same part each time: the second calculation.*“The second calculation went backwards\.”/);
  assert.match(e.effect["allow 6 more rounds"], /last 2 rounds cost \$2 each\. Nobody has estimated/);
  assert.match(e.effect["stop the project"], /fixed default for every question of this kind, not a judgement/);
  const h = new Pages([m]).overview();
  assert.ok(h.includes("Proposed fix") && !h.includes("<b>200</b>") && !h.includes(EVIL) && !/Recommended/.test(h) && !/class="go" data-action="answer"/.test(h));
});

test("a number that was never checked is not one that differs", () => {
  const x = setup(); x.project("labA-a1");
  const plan = x.rec("labA-a1", "plan", { primary: "k" }), run = x.run(1, "labA-a1"); assert.ok(plan);
  x.rec("labA-a1", "result", { numbers: { k: { value: 0.5 } } }, { run });
  const look = (row: any) => { x.rec("labA-a1", "rederivation", { result_run: run, comparison: [{ name: "k", ...row }] }); return check(x.model(), "labA-a1")!.state; };
  assert.equal(check(x.model(), "labA-a1")!.state, "unchecked");
  assert.equal(look({ derived: null, match: false, rule: "not estimable" }), "unchecked");
  x.ask("labA-a1", { action: `carried_primary:${run}`, question: "k differs. Continue?", options: ["carry it", "stop the project"], default: "stop the project" });
  assert.match(new Pages([x.model()]).overview(), /was never checked[^]*gave no value for it, so nothing was compared/);
  assert.equal(look({ derived: 0.5, match: true }), "matched"); assert.equal(look({ derived: 0.7, match: false }), "differed");
  assert.equal(look({ derived: 0.5, match: true }), "mixed", "a check that failed once never reads as simply matched");
  const again = x.run(2, "labA-a1"); x.rec("labA-a1", "result", { numbers: { k: { value: 0.6 } } }, { run: again });
  const m = x.model(), pg = new Pages([m]);
  assert.equal(m.cards().length, 0); assert.match(pg.notes(), /a newer analysis run has replaced/);
});

test("one card for one study, faults first, then the oldest", () => {
  const x = setup(); for (const id of ["labA-a1", "labA-a2", "labA-a3"]) x.project(id);
  x.ask("labA-a1", { question: "First?", options: ["yes"] }, { at: NOW - 9000 }); x.ask("labA-a1", { question: "Second?", options: ["yes"] }, { at: NOW - 100 });
  x.ask("labA-a2", { question: "Old?", options: ["yes"] }, { at: NOW - 90000 });
  x.ask("labA-a3", { type: "conflict", action: "infra_stop:d:c", design_id: "d", cell: "c", infra_failures: 1, question: "1 failed", options: ["resume", "stop"] }, { at: NOW - 10 });
  x.run(5, "labA-a3", { type: "trial", outcome: "failed", cls: "infra", reason: `TrialInfra: claude ended with 'success' ${EVIL}`, input: { design_id: "d", cell_id: "c" } });
  const m = x.model(), gs = group(m, m.cards()), h = new Pages([m]).overview();
  assert.deepEqual(gs.map((g) => [g.main.project, g.kind, g.also.length]), [["labA-a3", "fault", 0], ["labA-a2", "decision", 0], ["labA-a1", "decision", 1]]);
  assert.match(h, /3 decisions need you/); assert.match(h, /Also open: First\?/);
  assert.ok(h.includes(`href="/run/${RUN(5)}"`) && h.includes("does not say whether the cause is fixed") && !h.includes(EVIL));
});

test("a retired test entry is hidden, a study that was merely stopped is not, and the cost of both counts", () => {
  const x = setup(); x.project("p-1", { status: "stopped" }); x.project("labA-a1", { status: "stopped" }); x.project("labA-a2", { status: "active" });
  const say = (id: string, t: string) => x.db.prepare("INSERT INTO decisions(project, verbatim) VALUES(?,?)").run(id, t);
  say("p-1", "project p-1 waiting -> stopped: not a study: written by a test run"); say("labA-a1", "project labA-a1 active -> stopped: too costly"); say("labA-a2", "project labA-a2 active -> stopped: not a study: x");
  say("labA-a1", "see project p-1 waiting -> stopped: not a study: x");
  x.run(1, "p-1", { at: Date.now() / 1000 - 0.6, cost: 7 });
  const m = x.model(), pg = new Pages([m]);
  assert.deepEqual([...m.retired()], ["p-1"]); assert.deepEqual(m.projects().map((p) => p.id), ["labA-a1", "labA-a2"]);
  assert.match(pg.overview(), /1 entry of a test accident is not shown/); assert.match(pg.overview(), /A test accident, not a study/);
});

test("what runs or waits for the owner never folds", () => {
  const p = (state: string, i: number) => ({ state, id: String(i) }) as any, many = [..."yyyrrppp"].map((c, i) => p({ y: "you", r: "run", p: "pause" }[c]!, i));
  const r = lanes(many, 2);
  assert.equal(r.n, 3); assert.equal(r.show.filter((q) => q.state !== "pause").length, 5); assert.equal(r.fold.length, 3); assert.ok(r.show.length + 1 <= r.n * 2);
  assert.deepEqual([lanes(many.slice(5, 7), 2).n, lanes(many.slice(5, 7), 2).fold.length], [1, 0]);
});

test("titles are cut between words, and the full question stands on the study page", () => {
  assert.equal(short("one two three", 9), "one two…"); assert.equal(short("a rate (20 seconds long) of", 16), "a rate…"); assert.equal(short("short", 9), "short");
  const x = setup(), full = "Does the early sign of a wandering mind show itself in the rhythm of the heart before a person notices it?";
  x.project("labA-a1", { title: `A1: ${full.slice(0, 80)}` }); x.rec("labA-a1", "card", { question: full });
  const m = x.model(); assert.match(m.projects()[0].title, /^Does the early.*\w…$/);
  assert.ok(new Pages([m]).project("labA-a1")!.includes(`<h1>${full}</h1>`));
});

test("a running study says who works, since when and when it was last heard; a silent one turns amber", () => {
  const x = setup(), at = (lease: number) => { const m = x.model(); x.db.prepare("UPDATE tasks SET lease_deadline=?").run(lease); return new Pages([m]).project("labA-a1")!; };
  x.project("labA-a1", { status: "active" }); const run = x.run(1, "labA-a1", { type: "analysis_script", role: "analyst", outcome: null, status: "running", cost: null });
  x.running.push({ run, project: "labA-a1", role: "analyst", type: "analysis_script", started: NOW - 100 });
  assert.match(at(Date.now() / 1000 + 290), /Analyst: writing the analysis script[^]*class="age">Last sign of life/); assert.match(at(Date.now() / 1000 - 900), /class="age old">Last sign of life/);
});

test("a review that asked for changes is not called passed, and failures are grouped with their cost", () => {
  assert.equal(verdictOf({ structured: '{"verdict":"REVISE"}' }), "asked for changes"); assert.equal(verdictOf({ structured: "x" }), "");
  const x = setup(); x.project("labA-a1"); x.run(1, "labA-a1", { structured: { verdict: "REVISE" } });
  for (const n of [2, 3]) x.run(n, "labA-a1", { outcome: "failed", cls: "check", reason: "DataError: script analysis/main.py failed (exit 1). usage limit" });
  const m = x.model(), f = failures(m, "labA-a1"); assert.equal(f.n, 2); assert.match(f.html, /Its script ended with an error\.<\/span><span class="mut">2×<\/span><span class="mut">\$4</);
  assert.match(new Pages([m]).project("labA-a1")!, /<b>asked for changes<\/b>/); assert.equal(broke({ reason: "STOP file present: result not merged", failure_class: "infra" }), "The factory was stopped while it ran, so its result was not used.");
});

test("a report that left its question open is no answer, and its plain paragraph stands in for missing words", () => {
  assert.equal(plainWords("x\nIn plain words: it works."), "it works."); assert.equal(opened("Text. The question is unanswered, not no [C1]."), "The question is unanswered, not no.");
  assert.equal(opened("All fine.\n## Appendix\nThe id question is still open too."), "");
  const x = setup(); for (const id of ["labA-a1", "labA-a2"]) x.project(id, { status: "reported", stage: "reported" });
  const m = x.model(), put = (id: string, s: string) => { mkdirSync(dirname(m.reportFile(id)), { recursive: true }); writeFileSync(m.reportFile(id), s); };
  put("labA-a1", "# T\nThe question is unanswered.\n"); put("labA-a2", `# T\nIn plain words: it works ${EVIL}.\n`);
  const h = new Pages([m]).results(); assert.match(h, /One answer so far\. One finished study left the question open\./); assert.ok(h.includes("It works &lt;img") && !h.includes(EVIL));
});

test("the stop is on every page, says what it does and needs no reason", () => {
  const x = setup(); x.project("labA-a1"); const pg = new Pages([x.model()]);
  for (const h of [pg.overview(), pg.results(), pg.notes(), pg.project("labA-a1")!]) assert.match(h, /still runs to its end[^]*<button data-action="stop">Stop now/);
  writeFileSync(join(pg.main.cfg.state, "STOP"), "x"); assert.ok(pg.overview().includes('data-action="resume"') && !pg.overview().includes('data-action="stop"'));
});

test("text of agents is quoted only when it reads as a sentence", () => {
  assert.equal(clean("The check failed (record 12). More."), "The check failed."); assert.equal(clean("h1_D_a is null."), "");
});

const move = (x: ReturnType<typeof setup>, to: string, at: number, o: any = {}) => x.db.prepare("INSERT INTO events(project, kind, body, created) VALUES('labA-a1','advanced',?,?)").run(JSON.stringify({ frm: o.frm, to, by: "lifecycle", ...o }), at);

test("since yesterday: what finished, moved, got stuck and what it cost, as data", () => {
  const x = setup(); for (const id of ["labA-a1", "labA-a2"]) x.project(id); x.project("labA-a3", { status: "reported", stage: "reported" });
  const now = Date.now() / 1000; move(x, "5-analysis", now - 1); x.run(1, "labA-a1", { at: now - 0.9, cost: 3 }); x.run(2, "labA-a2", { at: now - 0.8, cost: null });
  x.db.prepare("INSERT INTO events(project, kind, body, created) VALUES('labA-a3','advanced',?,?)").run(JSON.stringify({ to: "reported" }), now - 1);
  const m = x.model(), d = sinceYesterday([{ m, projects: m.projects(), stuck: new Set(["labA-a2"]) }]);
  assert.match(d.say, /A3 finished\. A1 moved to another stage\. A2 got stuck\. \$3 spent\./); assert.deepEqual(d.rows.map((r) => [r.code, r.cost.n]), [["A1", 1], ["A2", 1]]); assert.equal(d.total.unknown, 1);
  assert.ok(Math.abs(lastEvent(m) - now) < 2);
});

test("rounds count from the time a study came to its stage", () => {
  const x = setup(); x.project("labA-a1"); revise(x, 1, "Before."); move(x, "5-analysis", NOW - 98.5); revise(x, 2, "After."); revise(x, 3, "Again.");
  const m = x.model(); assert.equal(pace(m, m.projects(), []).get("labA-a1")!.rounds, 2);
});

test("the story of a study: parts with dates and cost, each send-back, each answer, the long wait and the way back", () => {
  const x = setup(), t = NOW - 6 * 86400; x.project("labA-a1", { stage: "3-design" });
  move(x, "5-analysis", t, { frm: "3-design" }); x.run(1, "labA-a1", { at: t + 10 });
  const back = x.run(2, "labA-a1", { at: t + 20 }); x.rec("labA-a1", "verdict", { verdict: "REVISE", role: "critic", findings: [{ severity: "major", issue: `The second calculation did not match the first one. ${EVIL}`, fix: "Do it again." }] }, { run: back, at: t + 21 });
  const q = x.rec("labA-a1", "interaction_point", { question: "May the plan change?", answer: "yes", decision: 1 }, { at: t + 30 });
  x.db.prepare("INSERT INTO decisions(id, project, verbatim, writer, record, created) VALUES(1,'labA-a1','A1: yes','owner:web',?,?)").run(q, t + 86400);
  x.db.prepare("INSERT INTO decisions(id, project, verbatim, writer, created) VALUES(2,'labA-a1','task 7 queued -> cancelled: replaced','owner',?)").run(t + 86400);
  move(x, "3-design", t + 86401, { frm: "5-analysis", by: "owner answer record 3", owner_note: "Change the plan once." }); x.run(3, "labA-a1", { at: t + 4 * 86400, stage: "3-design", outcome: "failed", reason: "script main.py failed (exit 1)", cost: 1 });
  x.rec("labA-a1", "handoff", { role: "analyst", text: `The new plan is ready for the review. ${EVIL}` }, { stage: "3-design", run: RUN(3), at: t + 4 * 86400 });
  const m = x.model(), p = m.projects()[0], vs = visits(m, p), h = progress(m, p);
  assert.deepEqual(vs.map((v) => [v.name, v.runs.length]), [["Design", 0], ["Analysis", 2], ["Design", 1]]);
  for (const say of [/The AI reviewer asked for changes\.<\/b> The second calculation did not match the first one\./, /You answered: yes\.<\/b> May the plan change\? It had waited 23h/, /1 task was cancelled/, /Went back to Design, by your answer/, /Nothing ran for 4\.0 d/, /1 run failed or paused, \$1/, /Latest note of the analyst:<\/span> The new plan is ready for the review\./, /Sent back once\./]) assert.match(h, say);
  assert.ok(h.includes(`href="/run/${back}"`) && !h.includes(EVIL));
  assert.ok(["about", "now", "progress", "context"].every((a) => new Pages([m]).project("labA-a1")!.includes(`id="${a}"`)));
});

test("what a study is about: the plain words when there are some, else the card in the lab's own words", () => {
  const x = setup(); x.project("labA-a1"); x.project("labA-a2"); x.rec("labA-a1", "card", { question: `Does it work? ${EVIL}`, data: "8 people", unblocks: "Helps A2." });
  let m = x.model(), a = about(m, m.projects()[0], (i) => i); assert.ok(a.includes("In the lab’s own words.") && a.includes("8 people") && !a.includes(EVIL));
  assert.deepEqual(related([{ m, projects: m.projects() }], m.projects()[0]).helps, ["labA-a2"]); assert.deepEqual(related([{ m, projects: m.projects() }], m.projects()[1]).named, ["labA-a1"]);
  x.words = { projects: { "labA-a1": { about: [{ h: "Why it matters", t: `Because ${EVIL}` }] } } }; m = x.model(); a = about(m, m.projects()[0], (i) => i);
  assert.ok(a.indexOf("Why it matters") < a.indexOf("The same in the lab’s own words") && !a.includes(EVIL));
});

test("only plain text files inside the folder of a study can be read", () => {
  const x = setup(); x.project("labA-a1"); const m = x.model(), root = join(m.cfg.state, "projects", "labA-a1"); mkdirSync(join(root, "notes"), { recursive: true }); mkdirSync(join(root, ".git"));
  writeFileSync(join(m.cfg.state, "secret.md"), "secret"); writeFileSync(join(root, "notes", "a.md"), `# Note\n${EVIL}`); writeFileSync(join(root, "people.csv"), "1"); writeFileSync(join(root, ".git", "x.md"), "1"); writeFileSync(join(root, "big.txt"), "x".repeat(1_000_001));
  symlinkSync(join(m.cfg.state, "secret.md"), join(root, "link.md")); symlinkSync(m.cfg.state, join(root, "out"));
  assert.deepEqual(docs(m, "labA-a1").map((d) => d.path), ["notes/a.md"]);
  for (const f of ["../../secret.md", "link.md", "out/secret.md", ".git/x.md", "people.csv", "big.txt", "notes/../notes/a.md"]) assert.equal(doc(m, "labA-a1", f), null, f);
  const h = new Pages([m]).file("labA-a1", "notes/a.md")!; assert.ok(h.includes("Note") && !h.includes(EVIL)); assert.equal(new Pages([m]).file("..", "secret.md"), null);
  assert.ok(context(m, m.projects()[0], [{ m, projects: m.projects() }], (i) => i).includes('href="/project/labA-a1/file/notes/a.md"'));
});

test("a short quote is a sentence that stands alone, without decision codes", () => {
  assert.equal(gist("D-048: the main number cannot be estimated"), "the main number cannot be estimated"); assert.equal(gist("`x_y` is 3. So it fails in the end here. The report names the wrong data set."), "The report names the wrong data set.");
});
