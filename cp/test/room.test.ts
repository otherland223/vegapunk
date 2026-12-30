// The pages: honest unknown costs, triage of open points, where a project stands, words that match their state,
// what a start would run, empty and large data, and inert ledger text. In-memory ledgers, no server, no factory CLI.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { mkdirSync, mkdtempSync, readFileSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { costText, dollars, dur, layout, usd } from "../lib/html.ts";
import { markdown } from "../lib/markdown.ts";
import { codeOf, Model } from "../lib/model.ts";
import { DECIDES, pointTask, sumCost, triage } from "../lib/stats.ts";
import { broke, figure, Pages } from "../lib/pages.ts";
import { chartFile } from "../lib/study.ts";

const EVIL = `<img src=x onerror=alert(1)>"'`;
const NOW = Date.now() / 1000;
const STAGES = ["0-question", "1-novelty", "2-data", "3-design"];
const LABELS = ["Question", "Novelty", "Data", "Design"];

function ledger(): DatabaseSync {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE projects(id TEXT PRIMARY KEY, lab TEXT, title TEXT, stage TEXT, status TEXT, mode TEXT, created REAL, kind TEXT);
    CREATE TABLE tasks(id INTEGER PRIMARY KEY, project TEXT, type TEXT, stage TEXT, status TEXT, note TEXT, created_by TEXT, lease_deadline REAL, input TEXT);
    CREATE TABLE owner_verdicts(id INTEGER PRIMARY KEY, project TEXT, stage TEXT, item TEXT, verdict TEXT);
    CREATE TABLE runs(id TEXT PRIMARY KEY, task INTEGER, role TEXT, started REAL, ended REAL, outcome TEXT, failure_class TEXT, cost_usd REAL, model TEXT, tokens TEXT,
      partial_tokens TEXT, turns INTEGER, structured TEXT, reason TEXT, tooling TEXT, tool_calls TEXT, code_sha TEXT, prompt_sha TEXT, input_sha TEXT, result_sha TEXT, context_records TEXT,
      files_changed TEXT, base_sha TEXT, commit_sha TEXT, merged INTEGER);
    CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, run TEXT, created REAL, writer TEXT);
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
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
function modelFor(db: DatabaseSync, points: any[] = [], running: any[] = [], words?: any): Model {
  const state = mkdtempSync(join(tmpdir(), "cp-room-")), control = join(state, "control");
  mkdirSync(control);
  if (words) writeFileSync(join(control, "words.json"), typeof words === "string" ? words : JSON.stringify(words));
  const m = new Model({ name: "main", state, control, runs: "/nonexistent", spec: "/nonexistent" } as any, db);
  const projects = (db.prepare("SELECT * FROM projects").all() as any[]).map((x) => ({ ...x, stage_label: LABELS[Number.parseInt(x.stage)] ?? x.stage, state_text: `Gate closed ${x.title}`, gate: { ok: false, next: "x", missing: [x.title] }, details: [] }));
  m.views = { overview: { pack: "research", terms: {}, stages: { exploratory: STAGES, confirmatory: STAGES }, projects, running }, points: { points } };
  m.lastRead = NOW;
  return m;
}
const pagesFor = (...a: Parameters<typeof modelFor>) => new Pages([modelFor(...a)]);
const addRec = (db: DatabaseSync, project: string, kind: string, body: any) => Number(db.prepare("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,'x',?,'runner',?)").run(project, kind, JSON.stringify(body), NOW).lastInsertRowid);
// the first screen with the details of every study it names: that is where the owner answers
const asked = (pg: Pages) => { const h = pg.overview(); return h + [...new Set([...h.matchAll(/data-study="([^"]+)"/g)].map((x) => x[1]))].map((id) => pg.side(id) || "").join(""); };
const point = (o: any = {}) => ({ id: "p1", record: 7, project: "p", title: "T", kind: "decision", short: "Which one?", question: "Which one?", options: ["yes", "no"], default: "yes", body_sha: "a".repeat(64), sign_command: null, ...o });

test("a cost that is not known never reads as 0", () => {
  assert.equal(costText(sumCost([{ cost_usd: 2, ended: 1 }, { cost_usd: null, ended: 1 }])), "$2.00 + 1 unknown");
  assert.equal(costText(sumCost([{ cost_usd: null, ended: 1 }])), "unknown");
  assert.equal(costText(sumCost([{ cost_usd: null, ended: null }])), "not known yet");
  assert.equal(costText(sumCost([{ cost_usd: 2, ended: 1 }, { cost_usd: null, ended: null }])), "$2.00");
  assert.equal(costText(sumCost([])), "$0.00");
  assert.equal(usd(null), "unknown");
  assert.equal(dur(null), "unknown");
  assert.equal(dollars(sumCost([{ cost_usd: 2.4, ended: 1 }, { cost_usd: null, ended: 1 }])), "$2 or more");
  assert.equal(dollars(sumCost([{ cost_usd: null, ended: 1 }])), "not known");
  assert.equal(dollars(0.4), "under $1");
  const db = ledger(); addProject(db, "p"); addTask(db, 1, "p"); addRun(db, 1, { cost: null, started: NOW - 1, ended: NOW });
  const h = pagesFor(db).studies(); assert.match(h, /1 run, not known\./); assert.match(h, /1 run has no known cost and is not in the sum/);
});

test("an open point stays live until its task moved on or its project ended, and none is dropped", () => {
  const q = "Task 12 (fetch) is on hold: DataError";
  assert.equal(pointTask({ question: q }), 12);
  assert.equal(pointTask({ question: "About Task 12 (fetch)" }), null);
  assert.equal(triage({}, { status: "active" }, { id: 12, status: "hold" }).live, true);
  assert.equal(triage({}, { status: "active" }, { id: 12, status: "done" }).live, false);
  assert.equal(triage({}, { status: "reported" }, null).live, false);
  const lim = { action: "round_limit", stage: "2-tests", reopen_from: "3-build" };
  assert.deepEqual(["3-build", "2-tests", "4-verify"].map((stage) => triage({}, { status: "active", stage }, null, lim).live), [true, true, false], "the factory refuses this answer at any other stage");
  const db = ledger(); addProject(db, "p"); addTask(db, 12, "p", { status: "quarantine" }); addTask(db, 13, "p");
  for (const id of [7, 8, 9]) db.prepare("INSERT INTO records(id, project, kind, body, created) VALUES(?,'p','interaction_point',?,?)").run(id, JSON.stringify({ blocking: true }), id === 8 ? NOW - 90 * 86400 : NOW);
  const pts = [point(), point({ record: 8, question: q, short: q, options: [], default: "" }), point({ record: 9, question: q.replace("12", "13"), short: "s", options: [], default: "" }),
    point({ record: null, id: "pc", kind: "checkpoint", options: [], default: "", sign_command: "factory sign p 2-data <item> approve" })];
  const pg = pagesFor(db, pts), home = asked(pg), notes = pg.notes();
  assert.ok(home.includes('data-record="7"') && !home.includes('data-record="8"') && !home.includes('data-record="9"'));
  assert.ok(notes.includes('data-record="8"') && notes.includes('data-record="9"') && !notes.includes('data-record="7"'), "what is no card is a note");
  assert.ok(notes.includes('data-action="requeue" data-task="12"') && !notes.includes('data-task="13"'));
  assert.ok(home.includes("factory sign p 2-data &lt;item&gt; approve"));
  assert.match(home, /One needs you, nothing runs\./);
  assert.match(notes, /1 note is probably settled/);
});

test("an experiment stands where its designs and runs say, and an accepted main study asks for the signature", () => {
  const db = ledger(); addProject(db, "c1", { kind: "experiment", stage: "experiment" });
  const m = modelFor(db), at = () => { const d = m.design("c1"); return [d.at, d.now?.done, d.finished]; }, sha = "b".repeat(64);
  const trial = (id: number, design: string, status: string) => db.prepare("INSERT INTO tasks(id, project, type, status, input) VALUES(?, 'c1', 'trial', ?, ?)").run(id, status, JSON.stringify({ design_id: design, n: id }));
  assert.equal(at()[0], 0);
  addRec(db, "c1", "design", { id: "pilot", sha, pilot: true, trials: 2 }); assert.equal(at()[0], 0);
  trial(1, "pilot", "done"); trial(2, "pilot", "queued"); assert.deepEqual(at(), [1, 1, false]);
  assert.equal(m.projects()[0].count, "1/2");
  db.exec("UPDATE tasks SET status='done'"); assert.deepEqual(at(), [2, 2, false]);
  addRec(db, "c1", "design", { id: "main", sha, pilot: false, trials: 2 }); assert.equal(at()[0], 2, "not reviewed yet");
  addRec(db, "c1", "design_review", { design_id: "main", design_sha: "c".repeat(64), verdict: "ACCEPT" }); assert.equal(at()[0], 2, "the review of another version does not count");
  addRec(db, "c1", "design_review", { design_id: "main", design_sha: sha, verdict: "ACCEPT" }); assert.equal(at()[0], 2);
  const h = asked(new Pages([m]));
  assert.ok(h.includes(`data-action="start" data-project="c1" data-item="design:main:${sha}"`) && h.includes("Start 2 runs") && h.includes('data-action="later"') && !/data-action="(sign|experiment)"/.test(h));
  writeFileSync(join(m.cfg.control, "later.json"), JSON.stringify({ [`design:main:${sha}`]: 1 }));
  const put = asked(new Pages([m])) + new Pages([m]).side("c1");
  assert.ok(/Nothing needs you/.test(put) && put.includes('data-action="back"'), "put off is still visible, with a way back");
  trial(3, "main", "done"); assert.deepEqual(at(), [3, 1, false]);
  writeFileSync(join(m.cfg.control, "later.json"), "{}");
  assert.match(asked(new Pages([m])), /1 of 2 runs are done[^]*Run 1 run</, "the next part waits for the owner again");
  trial(4, "main", "done"); assert.deepEqual(at(), [3, 2, true]);
  const p = () => m.projects().find((x) => x.id === "c1")!; assert.deepEqual([p().state, p().passed], ["done", 4], "no export yet");
  addRec(db, "c1", "export", { design_id: "main" }); assert.equal(p().passed, 5);
});

test("plain words hold only for the state they were written for", () => {
  const db = ledger(); addProject(db, "labA-a1", { status: "paused" });
  const stamp = modelFor(db).stamp({ id: "labA-a1", status: "paused", stage: "2-data" });
  const words = { labs: { labA: { name: "Moss Lab" } }, projects: { "labA-a1": { title: "Moss clocks", stamp, state: "Dropped by you. No data", ended: true } } };
  const pg = pagesFor(db, [], [], words), ended = pg.side("labA-a1")!, old = pg.studies();
  assert.ok(ended.includes("Dropped by you.") && old.includes("<h2>Ended early</h2>") && old.includes("Moss Lab"));
  addRec(db, "labA-a1", "card", {});
  const now = pagesFor(db, [], [], words).side("labA-a1")!;
  assert.ok(!now.includes("Dropped by you.") && now.includes("Paused by you.") && now.includes("Moss clocks"));
  for (const broken of ["{", "[]", "7", '{"labs":[],"projects":3}']) assert.match(pagesFor(db, [], [], broken).overview(), /Nothing needs you/);
});

test("a finished report: its answer goes away when the report changes", () => {
  const db = ledger(); addProject(db, "labA-a1", { status: "reported", stage: "reported" });
  const words: any = { projects: { "labA-a1": { ask: "Why?", answer: "Because.", evidence: "moderate", report: "x" } } }, m = modelFor(db, [], [], words), pg = new Pages([m]);
  assert.ok(!pg.project("labA-a1")!.includes('id="report"'));
  mkdirSync(join(m.cfg.state, "projects", "labA-a1", "report"), { recursive: true }); writeFileSync(m.reportFile("labA-a1"), `# T ${EVIL}\n\ntext`);
  assert.ok(!pg.results().includes("Because.") && pg.results().includes("The report changed"));
  words.projects["labA-a1"].report = m.reportSha("labA-a1"); writeFileSync(join(m.cfg.control, "words.json"), JSON.stringify(words) + " ");
  const again = new Pages([new Model(m.cfg, db)]); again.main.views = m.views;
  assert.match(again.results(), /Moderate evidence, 1"/); assert.ok(again.results().includes("Because."));
  assert.ok(again.project("labA-a1")!.includes('<h2>Because.</h2>') && !again.project("labA-a1")!.includes("<img"));
});

test("a study page holds the report: contents, claims, unchecked numbers, folded appendix, charts only from its own results", () => {
  const db = ledger(); addProject(db, "labA-a1", { status: "reported", stage: "reported" });
  const m = modelFor(db), dir = join(m.cfg.state, "projects", "labA-a1", "report"), run = rid(), figs = join(m.cfg.state, "results", run, "out", "figures");
  mkdirSync(dir, { recursive: true }); mkdirSync(figs, { recursive: true });
  writeFileSync(join(dir, "report.md"), `# Long title\n\n## Summary\n\nIt is 0.5 (not re-derived) and -0.25 (differs from the re-derivation) (differs) [C1], \`x [C1]\` [C9].\n\n## Results\n\ntext ${EVIL}\n\n\`\`\`\n## not a heading\n\`\`\`\n\n## Discussion\n\nIn plain language: it was a coin toss.\n\n## Appendix: provenance\n\n### Numbers\n\nn\n\n### Claims\n\n| Claim | Strength |\n|---|---|\n| C1 | weak |\n`);
  db.prepare("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('labA-a1','result','x','{}',?,'runner',?)").run(run, NOW);
  const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1]);
  writeFileSync(join(figs, "a.png"), png); writeFileSync(join(figs, "fake.png"), "<svg onload=x>"); symlinkSync("/etc/hostname", join(figs, "link.png")); writeFileSync(join(figs, "a.json"), JSON.stringify({ labels: [EVIL, "count"] }));
  const h = new Pages([m]).project("labA-a1")!;
  for (const x of ['<a href="#s-results">Results</a>', '<a href="#s-charts">', '<h2 id="s-summary">Summary</h2>', '<span class="nr" title="Not re-checked">0.5</span>', '>-0.25</span>', 'href="#claim-C1" title="Claim C1, weak evidence"', '<span class="cl">C9</span>', "<code>x [C1]</code>", '<tr id="claim-C1">', "from the report", "it was a coin toss", 'src="/chart/labA-a1/a.png"']) assert.ok(h.includes(x), x);
  assert.ok(!h.includes("<img src=x") && !h.includes('<h2 id="s-not-a-heading"') && h.indexOf('<details class="fold" id="s-appendix-provenance">') > h.indexOf("coin toss"));
  assert.ok(chartFile(m, "labA-a1", "a.png")!.equals(png));
  for (const n of ["fake.png", "link.png", "a.json", "../a.png", "none.png"]) assert.equal(chartFile(m, "labA-a1", n), null, n);
  assert.equal(chartFile(m, "labA-a2", "a.png"), null);
});

test("an ended study says why, only while the reason fits its state, and else what the ledger says", () => {
  const db = ledger(); addProject(db, "labA-a1", { status: "stopped" }); addTask(db, 1, "labA-a1"); addRun(db, 1);
  db.prepare("INSERT INTO events(project, kind, body, created) VALUES('labA-a1','project_stopped',?,?)").run(JSON.stringify({ reason: `raw reason ${EVIL}`, writer: "owner" }), NOW);
  const end = { head: "We could not measure it.", why: "No error was found.", not: "This does not show that it is harmless.", by: "The factory" }, words = (stamp: string) => ({ projects: { "labA-a1": { stamp, end } } });
  const good = pagesFor(db, [], [], words("stopped|2-data|0")).project("labA-a1")!, old = pagesFor(db, [], [], words("stopped|2-data|9")).project("labA-a1")!;
  assert.ok(good.includes("Ended early, no answer") && good.includes(end.head) && good.includes(end.not) && !/raw reason/.test(good.slice(good.indexOf('id="now"'), good.indexOf('id="progress"'))) && good.includes("at data.") && good.includes("Stage 3 of 4") && good.includes("Ended here"));
  assert.ok(!old.includes(end.head) && old.includes("raw reason") && !old.includes("<img") && old.includes("<dd>You</dd>"));
});

test("a study from outside the factory has its own page and is on Results", () => {
  const db = ledger(), pg = pagesFor(db, [], [], { others: { b07: { code: "B07", title: "Knots", ask: "Do knots hold?", answer: "Not here.", evidence: "weak" } } });
  assert.ok(pg.results().includes("Run by hand, outside the factory") && pg.studies().includes("<h2>Outside the factory</h2>") && pg.results().includes('href="/study/b07"'));
  mkdirSync(join(pg.main.cfg.control, "studies")); writeFileSync(join(pg.main.cfg.control, "studies", "b07.md"), `# T\n\n## Results\n\n${EVIL}`);
  const h = pg.other("b07")!; assert.ok(h.includes("Not here.") && h.includes('id="s-results"') && !h.includes("<img")); assert.equal(pg.other("b08"), null);
});

test("before a start the page says what would run and what stays blocked", () => {
  const db = ledger(); addProject(db, "p"); addProject(db, "q"); addProject(db, "z", { status: "paused" }); addProject(db, "meta", { kind: "meta", lab: null });
  addTask(db, 1, "p"); addRun(db, 1, { cost: 3 });
  addTask(db, 2, "p", { status: "queued" }); addTask(db, 3, "p", { status: "queued", type: "new_kind" });
  addTask(db, 4, "q", { status: "quarantine" }); addTask(db, 5, "q", { status: "queued" }); addTask(db, 6, "z", { status: "queued" });
  addTask(db, 7, "meta", { status: "hold", type: "meta_audit" }); addTask(db, 8, "meta", { status: "queued", type: "meta_audit" });
  const pg = pagesFor(db), r = pg.main.ready();
  assert.deepEqual(r.map((x) => [x.project, x.type, x.n, x.known ? x.usd : null]), [["p", "critic", 1, 3], ["p", "new_kind", 1, null], ["meta", "meta_audit", 1, null]]);
  const h = pg.studies(); assert.ok(pg.side("")!.includes('href="/studies#ready"'));
  assert.ok(h.includes("3 tasks are ready to run") && h.includes("cost not known") && h.includes('data-action="pause" data-project="meta"') && h.includes('data-confirm="Start'));
  writeFileSync(join(pg.main.cfg.state, "STOP"), ""); assert.ok(!pg.studies().includes('data-action="pilot"') && pg.overview().includes('data-action="resume"'));
});

test("the pages hold for one, many and long names, and code names are short",  () => {
  assert.deepEqual(["labT-t36", "k43", "moss-01", "study1"].map(codeOf), ["T36", "K43", "M01", "STUDY1"]);
  const db = ledger(); addProject(db, "lab", { title: "A very long lab name that never fits: x", kind: "lab", stage: "0-question" });
  for (let i = 0; i < 300; i++) addProject(db, `labA-a${i}`, { stage: ["0-question", "2-data", "reported"][i % 3], status: i % 3 === 2 ? "reported" : i % 2 ? "active" : "stopped" });
  const h = pagesFor(db, [], [{ run: "r", role: "x", project: "labA-a1", task: 1, started: NOW }]).overview();
  assert.ok(!/NaN|Infinity|undefined/.test(h)); assert.match(pagesFor(db).studies(), /<summary>90 more<\/summary>/);
  assert.match(h, /Nothing needs you, one runs\./);
});

test("a report is text: no markup, script or remote picture gets through", () => {
  const h = markdown(`# A ${EVIL}\n\n**bold** and *slanted* \`<b>\` [x](javascript:alert(1)) [ok](https://e.org/a?b=1&c="2) ![p](http://evil/x.png)\n\n- one\n- two <script>x</script>\n\n| a | b |\n|---|---|\n| 1 | ${EVIL} |\n\n\`\`\`\n<i>\n\`\`\`\n> q\n\n---`);
  assert.ok(!/<(img|script|i|b)\b/.test(h) && !/href="(?!https:\/\/e\.org)/.test(h) && !/<[^>]*\son\w+=/.test(h));
  for (const t of ["<strong>bold</strong>", "<em>slanted</em>", "<code>&lt;b&gt;</code>", "<ul>", "<table>", "<blockquote>", "<hr>", "[picture: p]"]) assert.ok(h.includes(t), t);
});

test("what broke is said in plain words", () => {
  assert.match(broke({ failure_class: "infra", reason: "usage limit or rate limit (api 429)" }), /usage limit was reached/);
  assert.match(broke({ failure_class: "budget", reason: "error_max_turns" }), /number of steps/);
  assert.match(broke({ failure_class: "check", reason: "structured output missing" }), /without handing in/);
  assert.match(broke({ failure_class: "check", reason: "x" }), /automatic check/);
  assert.match(broke({}), /It failed/);
});

test("a planned pause counts neither as failed nor as passed, also in old rows", () => {
  const db = ledger(); addProject(db, "p"); addTask(db, 1, "p", { type: "run_script" });
  const ids = [["paused", "SCRIPT STOP pause: x"], ["failed", "TIME BUDGET: rerun"], ["failed", "sandbox time budget reached"], ["failed", "SCRIPT STOP pause: time budget nearly used"],
    ["failed", "SCRIPT STOP pause: time budget nearly used"], ["failed", null], ["passed", null]].map(([outcome, reason]) => addRun(db, 1, { role: "runner", outcome, reason }));
  db.prepare("INSERT INTO events(project, kind, body, created) VALUES('p','script_pause',?,?)").run(JSON.stringify({ run: ids[3] }), NOW);   // resumed; the next one was not
  db.prepare("INSERT INTO meta VALUES('paused_outcome_since', ?)").run(String(NOW - 30));   // the rows above started before it
  addRun(db, 1, { role: "runner", outcome: "failed", reason: "TIME BUDGET: rerun", started: NOW - 10 });   // a new row counts as it is stored
  const pg = pagesFor(db), v = pg.views()[0], h = pg.projectMore(v, "p");
  assert.equal(v.projects[0].failed, 3);
  assert.match(pg.project("p")!, /<p>8 runs, [^<]*3 failed, 4 planned pauses<\/p>/); assert.match(pg.project("p")!, /<span>8 runs, 3 failed<\/span>/);
  assert.equal(h.split("<td>paused</td>").length - 1, 4);   // in the list of all runs; the list of what broke groups them by reason
  assert.ok(h.split("A planned pause").length - 1 >= 5);
  assert.match(pg.run(ids[1])!, /Runner: paused<\/h1>[^]*Why it stopped/);
  assert.match(pg.run(ids[4])!, /Runner: failed<\/h1>[^]*What broke/);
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
  const pg = pagesFor(db, [point({ title: EVIL, short: EVIL, question: EVIL + "x".repeat(400), options: [EVIL], default: EVIL, kind: EVIL, sign_command: EVIL })], [{ run: id, role: EVIL, project: "p", task: 1, started: NOW }],
    { labs: { labA: { name: EVIL, sub: EVIL, tests: EVIL } }, foot: EVIL, projects: { p: { code: EVIL, title: EVIL, ask: EVIL } }, cards: { ["a".repeat(64)]: { title: EVIL, text: EVIL, line: EVIL, buttons: [{ choice: EVIL, label: EVIL, help: EVIL, note: EVIL, confirm: EVIL }] } } });
  assert.ok(!figure({ type: "ci", lo: EVIL, hi: 1, min: 0, max: 0, ref: 0, refLabel: EVIL, left: EVIL, right: EVIL } as any).includes("<img"));
  for (const h of [pg.overview(), pg.results(), pg.notes(), pg.project("p")!, pg.project("lab")!, pg.run(id)!, pg.studies(), pg.picture(), pg.side("p")!, pg.overview("you", "p"), pg.overview("recorder"), pg.overview("questions"), pg.results("list"), pg.studies("lab")]) {
    assert.ok(!h.includes("<img"), "markup from the ledger");
    assert.ok(!/on\w+=alert\(1\)>/.test(h.replace(/<script type="application\/json"[^]*?<\/script>/, "")));
    assert.ok(!/<script(?! src="\/static\/| type="application\/json")/.test(h), "no inline script");
  }
  pg.main.viewError = EVIL;
  assert.ok(!pg.overview().includes("<img"));
});

test("an empty ledger renders every page", () => {
  const pg = pagesFor(ledger()), h = pg.overview() + pg.results() + pg.notes() + pg.studies();
  assert.match(h, /Nothing needs you/); assert.equal(pg.picture(), ""); assert.equal(pg.side("none"), null); assert.equal(pg.side("level:nope"), null);
  assert.ok(!/NaN|Infinity|undefined/.test(h));
  assert.equal(pg.project("none"), null);
  assert.equal(pg.fragment("constructor"), null);
});

test("the shell: login pages load no app script, the style respects reduced motion", () => {
  assert.ok(!layout("Log in", "x", "", "", true).includes("app.js") && layout("t", "x").includes("app.js"));
  const read = (f: string) => readFileSync(join(dirname(fileURLToPath(import.meta.url)), "..", "static", f), "utf8"), css = read("style.css"), h = layout("t", "x");
  assert.ok(h.indexOf('<script src="/static/theme.js">') < h.indexOf("<link rel=\"stylesheet\"") && h.includes("data-theme-switch") === false && /Bricolage/.test(read("fonts/bricolage-grotesque-OFL.txt") + read("tokens.css")));
  assert.ok(css.includes("prefers-reduced-motion:reduce") && !/url\(|@import/.test(css));
  assert.ok(!/#[0-9a-f]{3,8}\b|rgb\(/i.test(css + read("draw.css")), "colours stand in tokens.css alone"); assert.deepEqual([...read("tokens.css").matchAll(/url\(([^)]*)\)/g)].map((x) => x[1]), ["/static/fonts/bricolage-grotesque-wght.woff2"]);
});

test("the state for the drawings: a stopped lab is not in it, a lab at work on its ideas is busy, and every study stands at one of its stages", () => {
  const db = ledger(); addProject(db, "labA-one", { kind: "lab", title: "Lab A" }); addProject(db, "labA-old", { kind: "lab", title: "Lab A", status: "stopped" }); addProject(db, "labA-a1"); addProject(db, "labA-a2", { status: "reported", stage: "reported" });
  const s = pagesFor(db, [], [{ project: "labA-one", role: "critic", id: "r1" }]).state(); assert.deepEqual(s.labs.map((l) => [l.name, l.busy]), [["Lab A", true]]);
  const l = s.labs[0]; assert.deepEqual(new Set(l.studies.map((x) => x.id)), new Set(["labA-a1", "labA-a2"])); assert.equal(l.stages[l.studies.find((x) => x.id === "labA-a2")!.stage].sign, "rest");
  for (const x of l.studies) { assert.ok(l.stages[x.stage]); assert.equal(x.rounds.length, l.stages.length); assert.equal(x.state === "wait", x.question !== null); } assert.ok(!/NaN|null,null/.test(JSON.stringify(s)));
});
test("a lab kind that nobody knows brings its own stages from the factory", () => {
  const db = ledger(); addProject(db, "labG", { kind: "lab", title: "Glass" }); addProject(db, "labG-g1", { stage: "2-slow-cooling" });
  const pg = pagesFor(db), o = (pg.main as any).views.overview; o.pack = "glass"; for (const k of Object.keys(o.stages)) o.stages[k] = ["0-sand", "1-fire", "2-slow-cooling"];
  const l = pg.state().labs.find((x) => x.name === "Glass")!; assert.deepEqual(l.stages, [{ name: "Sand", sign: "" }, { name: "Fire", sign: "" }, { name: "Slow cooling", sign: "" }, { name: "Finished", sign: "rest" }]); assert.equal(l.studies[0].stage, 2);
});
test("one lab keeps one list of stages when a study has another mode, as long as its stage is in the list", () => {
  const db = ledger(); addProject(db, "labA-one", { kind: "lab", title: "Lab A" }); for (const k of ["a1", "a2", "a3"]) addProject(db, `labA-${k}`); db.exec("UPDATE projects SET mode='confirmatory' WHERE id IN ('labA-a2','labA-a3'); UPDATE projects SET stage='4-release' WHERE id='labA-a3'"); addProject(db, "labA-a4");
  const pg = pagesFor(db), o = (pg.main as any).views.overview; o.stages = { exploratory: STAGES, confirmatory: [...STAGES, "4-release"] };
  const labs = pg.state().labs; assert.deepEqual(labs.map((l) => [l.note, l.stages.length, l.studies.map((x) => x.id).sort()]), [["", 5, ["labA-a1", "labA-a2", "labA-a4"]], ["Other stages", 6, ["labA-a3"]]]);
});

test("of two questions that depend on each other, only the one that matters is asked, and none while work is open", () => {
  const db = ledger(); addProject(db, "p"); const recs = [[7, "round_limit", ["allow 15 more rounds", "stop here"]], [8, "idle:2-data", ["queue a lab head round", "stop the project"]]] as [number, string, string[]][];
  for (const [id, action, options] of recs) db.prepare("INSERT INTO records(id, project, kind, stage, body, created) VALUES(?,'p','interaction_point','2-data',?,?)").run(id, JSON.stringify({ action, stage: "2-data", blocking: id === 7, options }), NOW);
  const pt = ([record, action, options]: (typeof recs)[0]) => point({ record, short: action, question: action, options, default: "", stage: "2-data" }), home = (xs: any[]) => { const pg = pagesFor(db, xs); return pg.side("p")! + pg.project("p")!; };
  const both = home(recs.map(pt));
  assert.ok(both.includes('data-choice="allow 15 more rounds"') && !both.includes('data-choice="queue a lab head round"'), "the round that is planned already is not offered a second time");
  addTask(db, 1, "p", { status: "queued" });   // the limit is answered: its tasks are queued
  const working = home([pt(recs[1])]); assert.ok(!working.includes('data-choice="queue a lab head round"')); assert.ok(!working.includes("No task is planned"));
  const notes = pagesFor(db, [pt(recs[1])]).notes(); assert.match(notes, /Not asked now: one task of this study is queued or at work/); assert.ok(!notes.includes("data-choice"));
  db.exec("UPDATE tasks SET status='done'");
  assert.ok(home([pt(recs[1])]).includes('data-choice="queue a lab head round"'), "nothing is planned any more: now it is a real offer");
});

test("a question that holds a study stays on Home whatever its age; one of another stage does not hide the need for a new one", () => {
  const db = ledger(); addProject(db, "p"); addProject(db, "e", { status: "reported" }); const old = NOW - 60 * 86400, options = ["allow 15 more rounds", "stop here"];
  const put = (id: number, project: string, action: string, stage: string, created = old) => db.prepare("INSERT INTO records(id, project, kind, stage, body, created) VALUES(?,?,'interaction_point',?,?,?)").run(id, project, stage, JSON.stringify({ action, options }), created);
  const pt = (record: number, project = "p", o = options) => point({ record, project, short: `s${record}`, question: `q${record}`, options: o, default: "" }), cards = (xs: any[]) => modelFor(db, xs).cards().map((c) => c.point.record);
  put(7, "p", "round_limit", "2-data"); assert.deepEqual(cards([pt(7)]), [7], "it is 60 days old, and the study still waits for it");
  put(8, "p", "round_limit", "0-question"); put(9, "p", "idle:2-data", "2-data", NOW); assert.deepEqual(cards([pt(8), pt(9)]), [9], "the study has left that stage: the new question counts");
  put(10, "p", "idle:2-data", "2-data", NOW); assert.deepEqual(cards([pt(9), pt(10)]), [10], "never the same question twice");
  put(11, "p", "", "2-data", NOW); assert.ok(cards([pt(10), pt(11)]).includes(10), "a mere note does not hide it");
  addTask(db, 1, "p", { status: "queued" }); assert.deepEqual(cards([pt(7)]), [], "the round is bought already"); db.exec("DELETE FROM tasks");
  // an ended study: the question is listed, without a choice, and a plain note can still be closed
  put(20, "e", "idle:2-data", "2-data"); put(21, "e", "", "2-data"); addTask(db, 5, "e", { status: "failed" });
  const h = pagesFor(db, [pt(20, "e", ["queue a lab head round", "stop the project"]), pt(21, "e", ["noted"]), point({ record: null, id: "x", project: "e", question: "Task 5 (critic) is on hold: x", short: "t", options: [], default: "" })]).notes();
  assert.ok(h.includes("q20") && !h.includes('data-record="20"') && h.includes('data-record="21"') && !h.includes('data-action="requeue"'));
});

test("a paused study says who paused it, and studies that ended early have their total", () => {
  const db = ledger(); addProject(db, "p1", { status: "paused" }); addProject(db, "p2", { status: "paused_limit" }); addProject(db, "p3"); addProject(db, "s1", { status: "stopped" }); addProject(db, "s2", { status: "stopped" });
  ["s1", "s2"].forEach((p, i) => { addTask(db, i + 1, p); addRun(db, i + 1, { cost: i + 2, started: NOW - 5 * 86400 }); });
  const h = pagesFor(db).studies(); const row = (id: string) => h.match(new RegExp(`<li[^>]*>(?:(?!</li>)[^])*data-study="${id}"[^]*?</li>`))![0];
  assert.match(row("p1"), /Paused by you\./); assert.match(row("p2"), /Paused by the factory\./); assert.ok(!row("p3").includes("Paused"));
  assert.match(h, /2 projects, \$5(\.00)? in total/);
});

test("the head has the cost of today, and a lab that works without a study is named", () => {
  const db = ledger(); addProject(db, "labA-lab", { kind: "lab", title: "Lab A" }); addTask(db, 1, "labA-lab", { status: "running" });
  const none = pagesFor(db); assert.match(none.fragment("status")!, /No runs today/); assert.ok(!none.studies().includes("works on its ideas"));
  addRun(db, 1, { cost: 3, started: NOW - 1, ended: NOW }); const id = addRun(db, 1, { ended: null, outcome: null, cost: null });
  const pg = pagesFor(db, [], [{ run: id, role: "critic", project: "labA-lab", task: 1, started: NOW }]);
  assert.match(pg.fragment("status")!, /<a class="today" href="\/studies#since">\$3(\.00)?[^<]* today</); for (const h of [pg.studies(), pg.overview("questions"), pg.side("none") ?? pg.overview()]) assert.match(h, /works on its ideas/);
});

test("the page knows the same questions that hold a study as the core and the software team", () => {
  const py = (f: string) => readFileSync(join(import.meta.dirname, "../../factory", f), "utf8"), list = (f: string, name: string) => [...py(f).match(new RegExp(`^${name} = .*?\\(([^)]*)\\)`, "m"))![1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const core = [...list("core/points.py", "STAGE_BOUND"), ...list("core/points.py", "DECIDES")], soft = ["design_conflict", ...list("packs/software/pack.py", "DECIDES")]; assert.equal(core.length, 10); assert.equal(soft.length, 8);
  for (const a of [...core, ...soft]) assert.ok(DECIDES.test(a), a);
  assert.ok(!DECIDES.test("pick_candidate:X1") && !DECIDES.test("hip") && !DECIDES.test("hangs"));
});
