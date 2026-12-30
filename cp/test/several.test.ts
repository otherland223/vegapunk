// Projects with a plan of one or more teams (lib/several.ts): the page of a project, the list, the overview, an answer that reaches the ledger of
// the projects, a locked result that was changed, and a team ledger that the page does not read. Real functions of the factory made the data (demo/seed.py).
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { appendFileSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { after, test } from "node:test";

const ROOT = join(import.meta.dirname, "..", ".."), TMP = mkdtempSync(join(tmpdir(), "several-")), at = (n: string) => join(TMP, n), TEAMS = ["research", "software", "discovery", "projects"];
for (const k of Object.keys(process.env)) if (k.startsWith("FACTORY_")) delete process.env[k];
Object.assign(process.env, { FACTORY_TEST_PROCESS: "1", FACTORY_STATE: at("research"), FACTORY_CP_CONFIG: at("config"), FACTORY_BIN: join(ROOT, "bin", "factory"), FACTORY_DISK_FLOOR: "0", HOME: TMP,
  FACTORY_TEAM_STATES: JSON.stringify({ research: at("research"), experiment: at("research"), software: at("software"), discovery: at("discovery") }) });
for (const n of TEAMS) { mkdirSync(join(at(n), "control"), { recursive: true }); for (const f of ["DEMO", "TEST_STATE"]) writeFileSync(join(at(n), f), ""); }
for (const [what, n] of [["create", "research"], ["software", "software"], ["discovery", "discovery"], ["projects", "projects"]]) execFileSync("python3", [join(ROOT, "cp", "demo", "seed.py"), what], { env: { ...process.env, FACTORY_STATE: at(n) } });
after(() => rmSync(TMP, { recursive: true, force: true }));

const { loadConfig, other } = await import("../lib/config.ts"), { Model } = await import("../lib/model.ts"), { Pages } = await import("../lib/pages.ts"), { run: action, viewJson } = await import("../lib/factory.ts"), S = await import("../lib/several.ts"), { VIEWS } = await import("../lib/catalog.ts"), { SIZES } = await import("../views/kit.ts"), { checkSay } = await import("../lib/mechanics.ts"), { checkDrawing, fitting } = await import("../lib/viewcheck.ts");
const EXTRA = [{ name: "software", state: at("software"), bin: join(ROOT, "bin", "factory-sw") }, { name: "discovery", state: at("discovery"), team: "discovery" }, { name: "projects", state: at("projects"), bin: join(ROOT, "bin", "factory-project") }];
const site = async (names = TEAMS) => { const cfg = loadConfig(), ms = [cfg, ...EXTRA.map((e) => other(cfg, e))].map((c) => new Model(c, new DatabaseSync(c.ledger, { readOnly: true }))).filter((m, i) => names.includes(TEAMS[i])); for (const m of ms) m.views = { overview: await viewJson(m.cfg, ["overview"]), points: await viewJson(m.cfg, ["points"]) }; return new Pages(ms); };
const text = (h: string) => h.replace(/<[^>]*>/g, " ").replace(/\s+/g, " "), part = (h: string, id: string) => h.split(`id="${id}"`)[1].split("</section>")[0];
let all = await site();

test("the page of a project has its goal, its teams with their state, the locked text, the costs, your decision and links to its jobs", () => {
  const h = all.project("notes")!, way = text(part(h, "now"));
  assert.match(text(part(h, "goal")), /We are a group of four/);
  assert.match(way, /Team 1 of 2 Discovery Done .*You Go on .*Only on our own computers\. It must never change a note\..*Team 2 of 2 Software Works now/);
  assert.match(text(part(h, "results")), /From the Discovery team Locked\. The next team gets exactly these 2 files.*brief\.md.*Smallest useful version.*sources\.md/);
  assert.match(text(part(h, "costs")), /\$47\.60 of \$150 spent, \$77\.40 left .*Discovery \$13\.60 Software \$34\.00 Held \$25\.00 \$25\.00 is held and not spent/);
  for (const j of ["notess1-d1", "notess2-s01"]) { assert.ok(h.includes(`href="/project/${j}"`), j); assert.ok(all.project(j)!.includes('<a href="/project/notes">Lab notebook search</a>'), `${j} leads back`); }
  assert.ok(!h.includes('id="needs"')); assert.ok(!/mission/i.test(text(h)), "the word of the code stays in the code");
});
test("a project that waits between two teams shows its question with all choices, and the way says it is your turn", () => {
  const h = all.project("cites")!; assert.match(text(part(h, "now")), /Discovery Done .*You Your turn .*Software Later/);
  for (const c of ["build", "change direction", "stop"]) assert.ok(part(h, "needs").includes(`data-choice="${c}"`), c);
  assert.match(text(part(h, "needs")), /“Change direction” needs a note/); assert.ok(!text(part(h, "needs")).includes("/packages/"), "the result stands below, so its path is left out");
});
test("no raw id, path or checksum stands in a sentence, an answer still carries the choice and the text of the ledger, and each team room says how far its job is", () => {
  const h = all.project("cites")!, open = h.replace(/<details[^>]*data-key="(?:pkg-[^"]*-where|ids)"[\s\S]*?<\/details>/g, ""), t = text(open.replace(/<script[\s\S]*?<\/script>/g, ""));
  assert.ok(!/citess1|SHA-256|\/packages\//.test(t), t.match(/.{60}(?:citess1|SHA-256|\/packages\/).{60}/)?.[0]); assert.match(t, /The discovery team has finished the discovery job\./);
  const m = all.models.find((x) => S.isSeveral(x))!, c = m.cards().find((x) => x.point.project === "cites")!; assert.ok(part(h, "needs").includes(`data-sha="${c.point.body_sha}"`) && c.point.body.question.includes("citess1-d1"), "the stored text is as it was");
  assert.match(text(part(h, "now")), /Discovery Done Open its job All 4 stages \$9\.40 8 runs \d+ (?:hours|minutes) You Your turn for \d+ hours? Go on, change direction or stop\? Team 2/);
  assert.match(text(part(all.project("notes")!, "now")), /Software .*Stage \d of 6, /); assert.ok(part(h, "costs").includes('class="bar1"') && !part(h, "costs").includes("<table"));
  const p = all.several().find((x) => x.id === "cites")!; assert.equal(S.named(p, "job citess1-d1, xcitess1-d1, /a/citess1-d1/b"), "The discovery job, xcitess1-d1, /a/citess1-d1/b", "only a whole id, and never inside a path");
});
test("in the list a project stands once, in place of its jobs, with its teams as a mark and the stage of the team that works on it", () => {
  for (const by of ["state", "lab"] as const) { const list = all.studyList(by); assert.ok(!/Projects with/.test(text(list)));
    for (const p of ["cites", "notes"]) assert.equal(list.split(`href="/project/${p}"`).length - 1, 1, p); for (const j of ["citess1-d1", "notess1-d1", "notess2-s01"]) assert.ok(!list.includes(`/project/${j}"`), j);
    assert.match(text(list), /NOTES Lab notebook search 2 teams/); }
});
// The error of 2026-12-30: a project with one team stood in an area of its own with "Software" as its only stage, so nobody could see that it was at Requirements.
// @relation(SF-PRJ-010, scope=range_start)
test("the stage of a project with one team can be read on the overview in every drawing, in the list and on its page, and its cost is one sum", async () => {
  const TITLE = "Sort the seeds of a small garden by season", at1 = async (job: boolean) => { const pages = await site(), row = pages.models.find((x) => S.isSeveral(x))!.views.overview!.projects.find((p: any) => p.id === "notes")!; row.title = TITLE; row.plan.teams = ["software"];
    row.plan.steps = [{ ...row.plan.steps[row.plan.steps.length - 1], step: 1, ...(job ? {} : { jobs: [], state: "working" }) }]; row.plan.packages = [];
    const gone = ["notess1-d1", ...(job ? [] : ["notess2-s01"])]; for (const m of pages.models) m.views.overview!.projects = m.views.overview!.projects.filter((p: any) => !gone.includes(p.id));   // no job of an earlier team
    return pages; };
  for (const [job, stage] of [[true, "Tests"], [false, "Reads the goal"]] as const) { const pages = await at1(job), s = pages.state(), x = s.labs.flatMap((l) => l.studies.map((x) => ({ x, l }))).filter((q) => q.x.id === "notes");
    assert.equal(x.length, 1); assert.equal(x[0].l.stages[x[0].x.stage].name, stage); assert.equal(x[0].l.name, "Sort the seeds, Software"); assert.equal(x[0].l.stages.length, job ? 7 : 8, "six stages of the team, the end, and the place before them"); assert.equal(x[0].x.teams, undefined, "one team needs no mark");
    const own = { ...s, labs: s.labs.map((l) => (l === x[0].l ? { ...l, stages: l.stages.map((q, i) => (i === x[0].x.stage ? { ...q, name: "Here" } : q)) } : l)) };   // a name that no other lab has
    for (const [id, v] of Object.entries(VIEWS)) for (const z of SIZES) { const d = fitting(v.draw!, own, { ...z, id: "t-" }, v.css); assert.equal(d.marks.filter((m) => m.id === "notes" && m.what === "study").length, 1, `${id}, ${z.name}: once`);
      const words = [...d.svg.matchAll(/<text[^>]*>([^<]*)/g)].map((m) => m[1]).join(" "); assert.ok(words.includes("Here") || /<title>[^<]*Here/.test(d.svg), `${id}, ${z.name}: the stage of this lab is named`);   // Running track says the rarest names only under the pointer
      const real = [...fitting(v.draw!, s, { ...z, id: "t-" }, v.css).svg.matchAll(/<text[^>]*>([^<]*)/g)].map((m) => m[1]).join(" "); assert.ok(stage.split(" ").every((w) => real.includes(w)), `${id}, ${z.name}: "${stage}" can be read`); }
    const home = pages.overview(); assert.ok(!/Projects with|data-frag="\/frag\/projects/.test(home)); const list = pages.studyList("state"); assert.equal(list.split('href="/project/notes"').length - 1, 1); assert.match(text(list), new RegExp(`NOTES ${TITLE} ${stage}`));
    if (!job) continue; const spent = S.spentBy(pages.several().find((p) => p.id === "notes")!), sum = `$${spent.toFixed(2)}`; assert.equal(x[0].x.cost, spent);
    const side = text(pages.side("notes")!), page = pages.project("notes")!; for (const [where, t] of [["side", side], ["page", text(part(page, "costs"))]]) { assert.ok(t.includes(`${sum} of $150`), `${where}: ${t}`); } assert.match(side, /Tests, stage 3 of 6/); assert.match(text(page), /Stage 3 of 6/);
    assert.ok(page.includes('href="/project/notess2-s01"') && pages.project("notess2-s01")!.includes('href="/project/notes"'), "both pages lead to each other"); assert.equal(pages.side("notess2-s01"), pages.side("notes"), "a job opens its project"); }
});
// @relation(SF-PRJ-010, scope=range_end)
// The fixed cases of cp/views/cases.ts are less full than the demo, and there the tiles of two teams once ran out of their boxes
test("with all labs of the demo every drawing holds the interface, also when the tiles of the teams do not fit", () => {
  const s = all.state(), seen = new Set<string>(); assert.ok(s.labs.length >= 8);
  for (const [id, v] of Object.entries(VIEWS)) for (const z of SIZES) { const { bad, d } = checkDrawing((q, y) => fitting(v.draw!, q, y, v.css), s, { ...z, id: "q-" }, v.css); assert.deepEqual(bad.filter((b) => !b.startsWith("teams:")), [], `${id}, ${z.name}`); seen.add(/teamsign/.test(d!.svg) ? "tiles" : /teamnow/.test(d!.svg) ? "number" : "none"); }
  assert.ok(seen.has("tiles") && seen.has("number"), [...seen].join());
});
test("a job that the plan does not name yet belongs to its project already, so it never stands beside it", async () => {
  const pages = await site(), row = pages.models.find((x) => S.isSeveral(x))!.views.overview!.projects.find((p: any) => p.id === "notes")!; row.plan.steps[1].jobs = [];
  const ids = pages.state().labs.flatMap((l) => l.studies.map((x) => `${x.id} ${l.stages[x.stage].name}`)); assert.ok(ids.includes("notes Tests"), ids.join()); assert.ok(!ids.some((x) => x.startsWith("notess2")) && !pages.state().running.includes("notess2-s01") && !pages.studyList("state").includes("/project/notess2-s01"));
});
test("the lab of a project says how long it works, and the page Teams says when the project waits for you", async () => {
  const pages = await site(), x = pages.state().labs.flatMap((l) => l.studies).find((x) => x.id === "notes")!; assert.equal(x.state, "run"); assert.ok(x.since > 0, "since when it works");
  const t = text(pages.teams()); assert.match(t, /A citation checker, Discovery 1 waits for you/); assert.match(t, /Lab notebook search, Software 1 working/); assert.ok(!/A job is the part/.test(t));
});
test("every check of the software team is said in plain words, and what a check of another team looks for stays right", () => {
  const src = readFileSync(join(ROOT, "factory", "packs", "software", "pack.py"), "utf8"), kinds = [...new Set([...src.matchAll(/pass:(\w+)/g)].map((m) => m[1]))]; assert.ok(kinds.length >= 5, String(kinds));
  for (const k of kinds) { const t = checkSay(`a passing ${k} (every key number matched)`, false)!; assert.ok(t.length > 40 && !/_|key number|pass that/.test(t), `${k}: ${t}`); }
  assert.match(checkSay("a passing green_check (every key number matched)", true)!, /every key number matches/); assert.equal(checkSay("reviewer verdict ACCEPT", false), null);
});
test("when the page does not read the ledgers of the teams, the plan and the costs stay and the links to the jobs are gone", async () => {
  const h = (await site(["research", "projects"])).project("notes")!;
  assert.match(text(part(h, "now")), /Discovery Done Its job has no page here \$13\.60/); assert.match(text(h), /Discovery: lab notess1 , job notess1-d1/); assert.ok(!h.includes('href="/project/notess1-d1"'));
  const q = S.byHand({ project: "x", record: 7, short: "<b>Which?</b>", options: ["yes"], command: 'factory answer 7 "..." --writer owner:cli' });
  assert.ok(q.includes("&lt;b&gt;Which?") && q.includes("factory answer 7 &quot;...&quot; --writer owner:cli"), q);
});
test("an answer on the page reaches the ledger of the projects, and a change of direction needs a note", async () => {
  const m = all.models.find((x) => S.isSeveral(x))!, card = m.cards().find((c) => c.point.project === "cites")!, args = { record: String(card.point.record), body_sha: card.point.body_sha };
  const no = await action(m.cfg, "answer", { ...args, choice: "change direction" }, crypto.randomUUID()); assert.equal(no.status, "refused"); assert.match(String(no.out?.why), /needs a note/);
  const yes = await action(m.cfg, "answer", { ...args, choice: "change direction", note: "We try the free checker first." }, crypto.randomUUID()); assert.equal(yes.status, "applied", JSON.stringify(yes));
  all = await site(); const h = all.project("cites")!; assert.ok(!h.includes('id="needs"')); assert.match(text(part(h, "now")), /Discovery .*Starts next Round 2\. .*You Change direction .*We try the free checker first\./);
});
test("a locked result that was changed on the disk is not shown", () => {
  const d = join(at("projects"), "packages", "notes"), f = join(d, readdirSync(d).find((x) => x.startsWith("notess1-d1-"))!, "files", "brief.md"); appendFileSync(f, "\nOne more line.\n");
  const r = text(part(all.project("notes")!, "results")); assert.match(r, /brief\.md was changed after it was locked\. The next team does not start from it\./); assert.ok(!r.includes("Smallest useful version"));
});
