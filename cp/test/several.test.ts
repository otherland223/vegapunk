// Projects that several teams work on (lib/several.ts): the page of a project, the list, the overview, an answer that reaches the ledger of
// the projects, a locked result that was changed, and a team ledger that the page does not read. Real functions of the factory made the data (demo/seed.py).
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { appendFileSync, mkdirSync, mkdtempSync, readdirSync, rmSync, writeFileSync } from "node:fs";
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

const { loadConfig, other } = await import("../lib/config.ts"), { Model } = await import("../lib/model.ts"), { Pages } = await import("../lib/pages.ts"), { run: action, viewJson } = await import("../lib/factory.ts"), S = await import("../lib/several.ts");
const EXTRA = [{ name: "software", state: at("software"), bin: join(ROOT, "bin", "factory-sw") }, { name: "discovery", state: at("discovery"), team: "discovery" }, { name: "projects", state: at("projects"), bin: join(ROOT, "bin", "factory-project") }];
const site = async (names = TEAMS) => { const cfg = loadConfig(), ms = [cfg, ...EXTRA.map((e) => other(cfg, e))].map((c) => new Model(c, new DatabaseSync(c.ledger, { readOnly: true }))).filter((m, i) => names.includes(TEAMS[i])); for (const m of ms) m.views = { overview: await viewJson(m.cfg, ["overview"]), points: await viewJson(m.cfg, ["points"]) }; return new Pages(ms); };
const text = (h: string) => h.replace(/<[^>]*>/g, " ").replace(/\s+/g, " "), part = (h: string, id: string) => h.split(`id="${id}"`)[1].split("</section>")[0];
let all = await site();

test("the page of a project has its goal, its teams with their state, the locked text, the costs, your decision and links to its jobs", () => {
  const h = all.project("notes")!, way = text(part(h, "now"));
  assert.match(text(part(h, "goal")), /We are a group of four/);
  assert.match(way, /Team 1 of 2 Discovery Done .*You Go on .*Only on our own computers\. It must never change a note\..*Team 2 of 2 Software Works now/);
  assert.match(text(part(h, "results")), /From the Discovery team Locked\. The next team gets exactly these 2 files.*brief\.md.*Smallest useful version.*sources\.md/);
  assert.match(text(part(h, "costs")), /\$72\.60 of \$150 used or held, \$77\.40 left .*Discovery \$13\.60 Software \$59\.00/);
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
test("in the list and on the overview a project stands above its jobs, and it is no lab and no job of the drawing", () => {
  const list = all.studyList("state"), top = list.split("Projects with their teams")[1].split("</section>")[0], rest = list.split("</section>").slice(1).join("");
  for (const [p, j] of [["cites", "citess1-d1"], ["notes", "notess1-d1"], ["notes", "notess2-s01"]]) { assert.ok(top.indexOf(`href="/project/${p}"`) >= 0 && top.indexOf(`href="/project/${p}"`) < top.indexOf(`href="/project/${j}"`), `${j} below ${p}`); assert.ok(!rest.includes(`/project/${j}"`), `${j} stands once`); }
  const home = all.fragment("projects")!; assert.match(text(home), /Lab notebook search Discovery done Software works now \$72\.60 of \$150/); assert.match(text(home), /A citation checker Discovery done You decide Software later/);
  const labs = all.studyList("lab"); assert.ok(!labs.split("</section>").slice(1).join("").includes("notess2-s01"));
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
