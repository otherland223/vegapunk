// The decision cards, the home page, the belts and the study pages: what each says about a case, from in-memory ledgers.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdirSync, mkdtempSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { broke } from "../lib/broke.ts";
import { check, clean, explain, group, rounds } from "../lib/decide.ts";
import { Model, short } from "../lib/model.ts";
import { failures, lastEvent, sinceYesterday, verdictOf } from "../lib/now.ts";
import { pace } from "../lib/pace.ts";
import { riskOf, sign, why } from "../lib/risk.ts";
import { teamPage } from "../lib/teampage.ts";
import { Pages } from "../lib/pages.ts";
import { about, context, doc, docs, gist, related, visits } from "../lib/story.ts";
import { opened, plainWords } from "../lib/study.ts";

const NOW = Date.now() / 1000, STAGES = ["0-question", "1-novelty", "2-data", "3-design", "4-access", "5-analysis", "6-claims"], EVIL = `<img src=x onerror=alert(1)>`;
const RUN = (n: number) => `r20261101000000-${n.toString(16).padStart(6, "0")}`;
function setup() {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL); CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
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

// the first screen with the details of every study it names: that is where the owner answers
const asked = (pg: Pages) => { const h = pg.overview(); return h + [...new Set([...h.matchAll(/data-study="([^"]+)"/g)].map((x) => x[1]))].map((id) => pg.side(id) || "").join(""); };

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
  assert.match(e.effect["stop the project"], /^Ends the project without a result\. All records stay\.$/);
  const h = asked(new Pages([m]));
  assert.ok(h.includes("Proposed fix") && !h.includes("<b>200</b>") && !h.includes(EVIL) && !/Recommended/.test(h) && !/class="go" data-action="answer"/.test(h));
  assert.ok(h.includes(">Allow 6 more rounds</button>") && h.includes(">Stop the project</button>"), "a choice is written as the ledger has it");
});

test("a study without planned work: what happened and what is asked in plain words, the choices stay as the ledger has them", () => {
  const gate = "The gate is closed (the owner's answer 'carry it' on the mismatched primary number k_a (point 7); reviewer verdict ACCEPT (from the run's own result file, at this stage, started after the inputs)) and no task is queued.", options = ["queue a lab head round", "stop the project"];
  const one = (body: any) => { const x = setup(); x.project("labA-a1"); x.ask("labA-a1", { action: "idle:5-analysis", short: "A1: no work planned at 5-analysis", options, default: options[0], ...body }); const m = x.model(), h = asked(new Pages([m])); return { e: explain(m, m.projects()[0], m.cards()[0]), h }; };
  const old = one({ question: `${gate} Queue one more lab head round, or stop the project?` }); assert.equal(old.e.title, "A1 has run out of work at analysis. Plan more, or stop it?");
  assert.equal(old.e.lead.join(" "), "To pass this stage it still needs your answer about a main number that did not match and the approval of the AI reviewer. No task is planned to get there.");
  assert.ok(!/no work planned/.test(old.h) && old.h.includes('data-choice="queue a lab head round"') && old.h.includes('data-choice="stop the project"') && old.h.includes("The question as the factory wrote it")); assert.match(old.e.effect["stop the project"], /All records stay/);
  const own = one({ question: `${gate} Queue one more?`, happened: gate, blocks: "All of project A1.", effects: { "stop the project": "It ends here." }, recommendation: options[0], reason: "Cheap.", if_nothing: "It stands still." });
  assert.equal(own.e.title, old.e.title); assert.match(own.e.lead.join(" "), /No task is planned to get there\. Waiting for your answer: All of project A1\.$/); assert.equal(own.e.effect["stop the project"], "It ends here."); assert.equal(own.e.nothing, "It stands still.");
  assert.match(one({ question: "The gate is closed (a new condition; reviewer verdict ACCEPT (x)) and no task is queued. Go on?" }).e.lead[0], /needs the approval of the AI reviewer, and more that is listed below\./); assert.match(one({ question: "Something else" }).e.lead[0], /^It has not passed this stage yet\./);
});
test("a study that has used its rounds: the next steps in plain words, the choices stay as the ledger has them", () => {
  const steps = ["analysis_script", "run_script", "critic", "lab_head"], options = ["allow 15 more rounds", "stop here"];
  const one = (body: any) => { const x = setup(); x.project("labA-a1"); x.ask("labA-a1", { action: "round_limit", short: "A1: round limit reached (15 lab head rounds)", options, default: "stop here", planned_tasks: steps, ...body }); const m = x.model(); return { e: explain(m, m.projects()[0], m.cards()[0]), h: asked(new Pages([m])) }; };
  const old = one({ question: "The lab head wants to continue with ['analysis_script', 'run_script']. Allow more rounds?" }), lead = old.e.lead.join(" ");
  assert.equal(old.e.title, "A1 has used all 15 rounds of work. Allow more?"); assert.match(lead, /^The lab head wants to go on\. The next round has \d steps: /); assert.ok(!/_|\[|'/.test(lead), lead);
  assert.match(old.e.effect[options[0]], /After 15 more rounds you are asked again/); assert.ok(old.h.includes('data-choice="allow 15 more rounds"') && old.h.includes('data-choice="stop here"') && old.h.includes("The question as the factory wrote it"));
  const own = one({ question: "The owner allowed the held round ['critic'], but the lab head round limit is reached. Allow more rounds?", happened: "The owner allowed the held round ['critic'], but the lab head round limit is reached.", blocks: "The next planned round of A1.", effects: { "stop here": "It stops." } });
  assert.equal(own.e.title, old.e.title); assert.match(own.e.lead.join(" "), /^You allowed the next round, but the limit is reached\..*Waiting for your answer: The next planned round of A1\.$/); assert.equal(own.e.effect["stop here"], "It stops.");
});
test("a number that was never checked is not one that differs", () => {
  const x = setup(); x.project("labA-a1");
  const plan = x.rec("labA-a1", "plan", { primary: "k" }), run = x.run(1, "labA-a1"); assert.ok(plan);
  x.rec("labA-a1", "result", { numbers: { k: { value: 0.5 } } }, { run });
  const look = (row: any) => { x.rec("labA-a1", "rederivation", { result_run: run, comparison: [{ name: "k", ...row }] }); return check(x.model(), "labA-a1")!.state; };
  assert.equal(check(x.model(), "labA-a1")!.state, "unchecked");
  assert.equal(look({ derived: null, match: false, rule: "not estimable" }), "unchecked");
  x.ask("labA-a1", { action: `carried_primary:${run}`, question: "k differs. Continue?", options: ["carry it", "stop the project"], default: "stop the project" });
  assert.match(asked(new Pages([x.model()])), /was never checked[^]*gave no value for it, so nothing was compared/);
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
  const m = x.model(), gs = group(m, m.cards()), h = asked(new Pages([m]));
  assert.deepEqual(gs.map((g) => [g.main.project, g.kind, g.also.length]), [["labA-a3", "fault", 0], ["labA-a2", "decision", 0], ["labA-a1", "decision", 1]]);
  assert.match(h, /Three need you/); assert.match(h, /Also open: First\?/);
  assert.ok(h.includes(`href="/run/${RUN(5)}"`) && h.includes("do not say whether the cause is fixed") && !h.includes(EVIL));
});

test("a retired test entry is hidden, a study that was merely stopped is not, and the cost of both counts", () => {
  const x = setup(); x.project("p-1", { status: "stopped" }); x.project("labA-a1", { status: "stopped" }); x.project("labA-a2", { status: "active" });
  const say = (id: string, t: string) => x.db.prepare("INSERT INTO decisions(project, verbatim) VALUES(?,?)").run(id, t);
  say("p-1", "project p-1 waiting -> stopped: not a study: written by a test run"); say("labA-a1", "project labA-a1 active -> stopped: too costly"); say("labA-a2", "project labA-a2 active -> stopped: not a study: x");
  say("labA-a1", "see project p-1 waiting -> stopped: not a study: x");
  x.run(1, "p-1", { at: Date.now() / 1000 - 0.6, cost: 7 });
  const m = x.model(), pg = new Pages([m]);
  assert.deepEqual([...m.retired()], ["p-1"]); assert.deepEqual(m.projects().map((p) => p.id), ["labA-a1", "labA-a2"]);
  assert.match(pg.studies(), /1 entry of a test accident is not shown/); assert.match(pg.studies(), /A test accident, not a study/);
});

test("titles are cut between words, and the full question stands on the study page", () => {
  assert.equal(short("one two three", 9), "one two…"); assert.equal(short("a rate (20 seconds long) of", 16), "a rate…"); assert.equal(short("short", 9), "short");
  const x = setup(), full = "Does the early sign of a wandering mind show itself in the rhythm of the heart before a person notices it?";
  x.project("labA-a1", { title: `A1: ${full.slice(0, 80)}` }); x.rec("labA-a1", "card", { question: full });
  const m = x.model(); assert.match(m.projects()[0].title, /^Does the early.*\w…$/);
  assert.ok(new Pages([m]).project("labA-a1")!.includes(`<h1 class="long">${full}</h1>`));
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
  const h = new Pages([m]).results(); assert.match(h, /No answer, 1"/); assert.match(h, /Not graded, 1"/); assert.ok(h.includes("It works &lt;img") && !h.includes(EVIL));
});

test("the stop is on every page, says what it does and needs no reason", () => {
  const x = setup(); x.project("labA-a1"); const pg = new Pages([x.model()]);
  for (const h of [pg.overview(), pg.results(), pg.notes(), pg.project("labA-a1")!]) assert.match(h, /still runs to its end[^]*<button class="go" data-action="stop">Stop now/);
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
  assert.match(d.lines.join(" "), /A3 finished\. A1 moved to Analysis\. A2 got stuck and needs you\. 2 runs, \$3\./); assert.deepEqual(d.rows.map((r) => [r.code, r.cost.n]), [["A1", 1], ["A2", 1]]); assert.equal(d.total.unknown, 1);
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
  const m = x.model(), p = m.projects()[0], vs = visits(m, p), h = new Pages([m]).project("labA-a1")!;
  assert.deepEqual(vs.map((v) => [v.name, v.runs.length]), [["Design", 0], ["Analysis", 2], ["Design", 1]]);
  for (const say of [/<b>Asked for changes\.<\/b> The second calculation did not match the first one\./, /<b>You answered: yes\.<\/b> May the plan change\? It had waited 24 hours\./, /1 task was cancelled/, /Went back to Design, by your answer/, /Nothing ran for 4 days/, /1 run failed or paused, \$1/, /Last note of the analyst:<\/span> The new plan is ready for the review\.|Latest note of the analyst:<\/span> The new plan is ready for the review\./, /<h2>Analysis<\/h2><p><b>Sent back once<\/b>/]) assert.match(h, say);
  assert.ok(h.includes(`href="/run/${back}"`) && !h.includes(EVIL));
  assert.ok(["about", "now", "progress", "context"].every((a) => new Pages([m]).project("labA-a1")!.includes(`id="${a}"`)));
});

test("the way: a room for each stage in one of its states, links that work without a script, and the rounds of one stage", () => {
  const x = setup(), t = NOW - 3 * 86400; x.project("labA-a1"); x.run(9, "labA-a1", { at: t - 100, stage: "3-design", cost: 2 }); move(x, "5-analysis", t, { frm: "3-design" });
  for (const n of [1, 2]) revise(x, n, `The unit is missing. ${EVIL}`); x.ask("labA-a1", { action: "revise_limit:5-analysis", importance: 2, options: ["go on", "stop"] }); x.ask("labA-a1", { action: "hip", importance: 3, question: "Who sees the names?", options: ["a", "b"] });
  const pg = new Pages([x.model()]), h = pg.project("labA-a1")!, room = (g: string, n: string) => g.split('class="rms')[1].split("</ol>")[0].split('<li class="rm ').find((r) => r.includes(`<b>${n}</b>`))!;
  assert.match(room(h, "Design"), /^done">/); assert.match(room(h, "Design"), /href="\/project\/labA-a1\?stage=4#stage-3" data-room="3" aria-expanded="false"/);
  assert.match(room(h, "Analysis"), /^wait" aria-current="step">[^]*Waits for you[^]*2× back/); assert.match(room(h, "Claims"), /^later">[^]*not begun/); assert.ok(!room(h, "Claims").includes("<a "), "nothing to open there");
  assert.match(h, /id="stage-5">/); assert.match(h, /id="stage-3" hidden>/);
  for (const [n, open, shut] of [["4", 3, 5], ["6", 5, 3], ["9", 5, 3], [EVIL, 5, 3]] as [string, number, number][]) { const g = pg.project("labA-a1", n)!; assert.ok(g.includes(`id="stage-${open}">`) && g.includes(`id="stage-${shut}" hidden>`) && !g.includes("<img"), n); }
  assert.equal(h.split('class="point qc').length - 1, 2, "a second open question is a card of its own"); assert.match(h, /Risk level 2 of 4/); assert.match(h, /Risk level 3 of 4/);
  assert.ok(!/ style="/.test(h.split('id="money"')[0].split('id="progress"')[1]) && !h.includes("<img"));
  assert.equal(pg.projectFragment("labA-a1", "nothing"), null); for (const k of ["top", "foot", "more"]) assert.ok(pg.projectFragment("labA-a1", k), k);
});

test("what a study is about: the plain words when there are some, else the card in the lab's own words", () => {
  const x = setup(); x.project("labA-a1"); x.project("labA-a2"); x.rec("labA-a1", "card", { question: `Does it work? ${EVIL}`, data: "8 people", unblocks: "Helps A2." });
  let m = x.model(), a = about(m, m.projects()[0], (i) => i); assert.ok(a.includes("In the lab’s own words.") && a.includes("8 people") && !a.includes(EVIL));
  assert.deepEqual(related([{ m, projects: m.projects() }], m.projects()[0]).helps, ["labA-a2"]); assert.deepEqual(related([{ m, projects: m.projects() }], m.projects()[1]).named, ["labA-a1"]);
  x.words = { projects: { "labA-a1": { about: [{ h: "Why it matters", t: `Because ${EVIL}` }, { h: "The data", t: "8 people in *one* town." }] } } }; m = x.model(); a = about(m, m.projects()[0], (i) => i);
  const less = about(m, m.projects()[0], (i) => i, "# Report\n\n8 people in one town.", true); assert.ok(!less.includes("8 people in *one* town") && less.includes("Why it matters"), "what the report says already is left out beside it");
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
  assert.equal(gist("D-123: the main number cannot be estimated"), "the main number cannot be estimated"); assert.equal(gist("`x_y` is 3. So it fails in the end here. The report names the wrong data set."), "The report names the wrong data set.");
});

test("the level of a question: a sign with words, why it was raised, and who may answer", () => {
  assert.match(sign(3), /Risk level 3 of 4: costly to undo/); assert.equal((sign(3).match(/class="on"/g) || []).length, 3); assert.equal(sign(0), ""); assert.match(sign(-1), /a signature/);
  const low = { importance: 3, judge_level: 2, owner_only: false, body: { importance: 3, importance_given: 1, class: "security", raised_by: "designer" } };
  assert.equal(why(low), "The agent that asks gave it risk level 1. The program raised it to 3, the lowest level for a question about security. AI judges answer up to risk level 2 here. This one is above that line, so it is yours.");
  assert.equal(why({ ...low, judge_level: 0, body: { importance: 3 } }), "You set no level for AI judges here, so every question comes to you.");   // from before both levels were kept: nothing is said about the raise
  assert.match(why({ ...low, judge_level: null, body: { importance_given: null } }), /^No agent rated this question\. 3 is .* No AI judges work for this team/);
  assert.match(why({ ...low, owner_only: true }), /always comes to you/); assert.match(why({ ...low, judge_level: 4 }), /may answer it before you/); assert.match(why({ ...low, judge_level: 4, body: { panel: "queued" } }), /at work on it/);
  assert.equal(riskOf({ body: {} }), 0); assert.equal(why({ body: {} }), ""); assert.equal(riskOf({ body: { importance: 9 } }), 4);
});

test("the level stands on the question and in the lists, and the team page says which questions AI judges may answer", () => {
  const x = setup(); x.project("labA-a1"); x.ask("labA-a1", { importance: 3, importance_given: 1, class: EVIL, raised_by: "designer", question: "Who sees the names?", options: ["a", "b"] });
  const pg = new Pages([x.model()]), want = /Risk level 3 of 4: costly to undo/; for (const [h, re] of [[pg.project("labA-a1")!, want], [pg.fragment("questions")!, want], [pg.fragment("asks")!, /Level 3: costly/], [pg.lab("labA")!, /Risk level 3: costly/]] as [string, RegExp][]) { assert.match(h, re); assert.ok(!h.includes(EVIL)); }
  const plug = { name: "software", purpose: "", stages: [], problem: "", inside: false, more: [], twice: false, labs: [], own: 2 }, page = (judged: string[] | null) => teamPage([{ ...plug, judged }], true);
  assert.match(page(["a step has used its rounds"]), /AI judges may answer 1 of 3 kinds[^]*a step has used its rounds/); assert.match(page([]), /This team has no AI judges/); assert.doesNotMatch(page(null), /Who answers its questions/);
});
