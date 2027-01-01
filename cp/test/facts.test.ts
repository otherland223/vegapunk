// @relation(SF-PAG-001, SF-PAG-002, scope=file)
// The facts above every picture and at the top of the display area (lib/facts.ts): each kind of information that a project or the factory has is
// there, for each view, at a fixed place, as plain text that cannot act, and the page shows one of them at a time.
import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, test } from "node:test";
import { KINDS } from "../lib/carries.ts";
import { place, VIEWS } from "../lib/catalog.ts";
import { allFacts, projectFacts, strip, top } from "../lib/facts.ts";
import { teams } from "../lib/teams.ts";
import { frame } from "../lib/frame.ts";
import { CASES_OF } from "../views/cases.ts";
import { studies, type State, type Study } from "../views/kit.ts";

const slug = (name: string) => name.toLowerCase(), made = (s: State) => strip(allFacts(s, { slug })), plain = (h: string) => h.replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();
const entry = (h: string, id: string) => h.split(`data-facts="${id}"`)[1].split('<div class="fc3"')[0], EVIL = `"><script>x</script><img src=x onerror=y>`;

test("every kind of information that the state holds is in the strip: change it, and the strip says something else", () => {
  const seen = new Set<string>();
  for (const [name, s] of Object.entries(CASES_OF)) { const was = made(s); for (const k of KINDS) { const t = k.change(s); if (JSON.stringify(t) === JSON.stringify(s)) continue;
    seen.add(k.key); const now = made(t); assert.notEqual(now, was, `${name}: ${k.name} is not in the strip`);
    for (const x of studies(s)) { const y = studies(t).find((q) => q.id === x.id)!; if (JSON.stringify(x) !== JSON.stringify(y)) assert.notEqual(entry(now, x.id), entry(was, x.id), `${name}: ${k.name} of ${x.code}`); } } }
  assert.deepEqual(KINDS.map((k) => k.key).filter((k) => !seen.has(k)), [], "each kind was tried");
});
for (const v of Object.values(VIEWS)) test(`the strip has the facts of everything that can be pointed at in the view ${v.id}, and the view has no texts of its own for the pointer`, () => {
  for (const name of ["today", "worn, five wait", "projects of teams", "9 labs, 60 studies"]) { const s = CASES_OF[name], ids = new Set([...made(s).matchAll(/data-facts="([^"]*)"/g)].map((m) => m[1])), h = place(v, s, String, String, slug), marks = [...h.matchAll(/<a class="mark[^>]* data-study="([^"]+)"[^>]*>.*?<\/a>/g)];
    assert.ok(marks.length > 0); for (const m of marks) { assert.ok(ids.has(m[1]), `${name}: ${m[1]}`); assert.ok(!m[0].includes("<title>")); assert.ok(/aria-label="[^"]+"|aria-hidden="true"/.test(m[0]), "a screen reader still hears its name"); } }
});
test("the facts stand at fixed places, in plain words, and a value that is not there is named", () => {
  const s = CASES_OF.today, l = { ...s.labs[0], name: "Moss Lab", kind: "Research", stages: ["Data", "Analysis", "Check", "Done"].map((name) => ({ name, sign: "" as const })) };
  const x: Study = { id: "a", code: "C01", short: "Dry soil", title: "Does dry soil make heat?", state: "wait", stage: 1, rounds: [0, 6, 3, 0], cost: 68, question: { text: "Six more rounds?", kind: "decision" }, since: s.now - 5 * 3600, last: s.now - 6 * 3600, answer: "", after: "" }, say = (o: Partial<Study>, more = {}) => plain(strip([projectFacts({ ...x, ...o }, l, s, "", more)], "a"));
  assert.equal(say({}), "C01 Dry soil Waits for you for 5 hours Analysis, 2 of 3 $68 Asks you: Six more rounds? Sent back 9 times: Analysis 6, Check 3 Last activity 6 hours ago Moss Lab, research About: Does dry soil make heat?");
  assert.match(say({ cost: null, last: 0, since: 0, rounds: [0, 0, 0, 0] }), /since when is not known .* Cost not known .*Never sent back Last activity not known/); assert.match(say({ rounds: [0, 1, 0, 0] }), /Sent back once: Analysis /); assert.match(say({ rounds: [] }), /Sent back: not known/);
  const end = { state: "ended" as const, question: null };
  assert.match(say({ ...end, after: "G07" }, { why: "The data had a gap." }), /Replaced Analysis.*Replaced by G07\. The data had a gap\./); assert.match(say(end, { why: "Too noisy." }), /Ended early .*Reason: Too noisy\./); assert.match(say(end), /Reason: not written down/);
  assert.match(say({ state: "done", stage: 3, question: null, answer: "Yes" }, { answer: "Yes. It does." }), /Finished on .* All 3 stages passed .*Result: Yes\. It does\./); assert.match(say({ state: "rest", question: null }), /Idle .*No result yet/);
  assert.match(say({ state: "done", stage: 3, question: null, answer: "Yes", after: "G07" }, { answer: "Yes. It does." }), /Finished on .*Result, replaced by G07: Yes\. It does\./, "a result does not go away");
  const both = { ...x, state: "done" as const, stage: 3, question: null, answer: "Yes", after: "G07" }, f = projectFacts(both, l, s, ""); assert.match(plain(top(f)), /Replaced by G07\./); assert.match(top({ ...f, next: projectFacts({ ...both, after: EVIL }, l, s, "").next }), /&lt;script&gt;/);
  const t1 = teams({ ...s, labs: [{ ...l, studies: [both] }], outside: [] })[0]; assert.deepEqual([t1.done, t1.of, t1.old], [1, 1, 0], "a finished one counts, also when another took its place");
  assert.match(say({ teams: [{ name: "Discovery", kind: "d", state: "past", cost: 1 }, { name: "Software", kind: "s", state: "now", cost: 1 }] }), /Discovery, now Software/);
  const t = plain(top(projectFacts(x, l, s, ""))); for (const w of ["Waits for you for 5 hours", "$68", "Analysis, 2 of 3.", "Last activity 6 hours ago.", "Sent back 9 times: Analysis 6, Check 3.", "Research team."]) assert.ok(t.includes(w), `${w} in the display area: ${t}`); assert.ok(!t.includes("Six more rounds?"), "the question stands below as a headline");
});
test("texts of agents stay text, in the strip and in the display area", () => {
  const s = structuredClone(CASES_OF.today), all: Study[] = []; for (const l of s.labs) { l.name = l.kind = EVIL; for (const g of l.stages) g.name = EVIL; }
  for (const x of studies(s)) { Object.assign(x, { id: x.id + EVIL, code: EVIL, short: EVIL, title: `${EVIL}2`, answer: x.answer && EVIL, after: x.after && EVIL }); if (x.question) x.question.text = EVIL; if (x.teams) for (const t of x.teams) t.name = EVIL; all.push(x); }
  const more = () => ({ stage: EVIL, cost: EVIL, answer: EVIL, why: EVIL, title: `${EVIL}3`, day: EVIL }), fs = allFacts(s, { slug, more, purpose: () => EVIL }), h = strip(fs, all[0].id) + fs.map(top).join("");
  assert.ok(h.includes("&lt;script&gt;")); assert.ok(!/<(?:script|img)/.test(h)); for (const [tag] of h.matchAll(/<[^>]*>/g)) assert.match(tag, /^<\/?(?:div|p|b|i|span|time)(?: (?:class|data-facts|data-since|data-fit|data-keep|hidden)(?:="[^"<>]*")?)*>$/, "no tag and no attribute comes from a text");
});
test("the strip shows one entry, the chosen one or the whole factory, and has nothing to click and no live region", () => {
  const fs = allFacts(CASES_OF.today, { slug }), on = (h: string) => [...h.matchAll(/data-facts="([^"]*)">/g)].map((m) => m[1]);
  assert.deepEqual(on(strip(fs)), [""]); assert.deepEqual(on(strip(fs, fs[9].id)), [fs[9].id]); assert.deepEqual(on(strip(fs, "nobody")), [""]); assert.ok(!/<a |<button|aria-live|role=|title=/.test(strip(fs)));
  const h = frame({ label: "V", views: [{ id: "a", name: "Tracks", frag: "/a", html: "PICTURE" }, { id: "b", name: "Map", frag: "/b", html: "2" }], view: "a", side: "", study: "", url: "", quiet: true, desk: true, labs: "LABS", strip: "FACTS" }), order = ['aria-current="true">Tracks', ">Map<", "LABS", 'id="facts"', "FACTS", "PICTURE"].map((x) => h.indexOf(x));
  assert.ok(order.every((x, i) => x > (order[i - 1] ?? -1)), `the name of the picture, its tabs, the labs and the facts stand above it: ${order}`); assert.ok(!h.includes("<details"));
});

// the real page, with the ledger of the demo
const TMP = mkdtempSync(join(tmpdir(), "facts-")); after(() => rmSync(TMP, { recursive: true, force: true }));
test("each view of the overview has the strip with every project and lab of the page, and a project that ended says why", async () => {
  const { execFileSync } = await import("node:child_process"), { mkdirSync, writeFileSync } = await import("node:fs"), { DatabaseSync } = await import("node:sqlite"), ROOT = join(import.meta.dirname, "..", "..");
  for (const k of Object.keys(process.env)) if (k.startsWith("FACTORY_")) delete process.env[k];
  Object.assign(process.env, { FACTORY_TEST_PROCESS: "1", FACTORY_STATE: TMP, FACTORY_CP_CONFIG: join(TMP, "config"), FACTORY_BIN: join(ROOT, "bin", "factory"), FACTORY_DISK_FLOOR: "0" }); mkdirSync(join(TMP, "control")); for (const f of ["DEMO", "TEST_STATE"]) writeFileSync(join(TMP, f), ""); execFileSync("python3", [join(ROOT, "cp", "demo", "seed.py"), "create"], { env: process.env });
  const { loadConfig } = await import("../lib/config.ts"), { Model } = await import("../lib/model.ts"), { Pages } = await import("../lib/pages.ts"), { viewJson } = await import("../lib/factory.ts"), cfg = loadConfig(), m = new Model(cfg, new DatabaseSync(cfg.ledger, { readOnly: true })); m.views = { overview: await viewJson(cfg, ["overview"]), points: await viewJson(cfg, ["points"]) };
  const pages = new Pages([m]), s = pages.state(), xs = studies(s);
  for (const v of Object.keys(VIEWS)) { const h = pages.overview(v), box = h.split('id="facts"')[1].split('<section class="view')[0]; for (const x of xs) assert.ok(box.includes(`data-facts="${x.id}"`), `${v}: ${x.code}`); for (const l of s.labs) assert.ok(plain(box).includes(l.name)); assert.match(h, new RegExp(`data-v="${v}"[^>]* aria-current="true"`)); }
  const over = xs.filter((x) => x.state === "ended"), h = pages.fragment("facts")!; assert.ok(over.length > 0); for (const x of over) { const t = plain(entry(h, x.id)); assert.ok(x.after ? t.includes(`Replaced by ${x.after}.`) : /Reason: (?!not written)/.test(t), t); }
  for (const x of xs) { const still = (h: string) => plain(h).replace(/\d+ (second|minute|hour|day)s?/g, "some time"), side = still(pages.side(x.id)!), t = top(projectFacts(x, s.labs.find((l) => l.studies.includes(x)) || null, s, "", pages.moreOf(pages.views(), pages.rows())(x))); assert.ok(side.includes(still(t).slice(0, 40)), `${x.code}: the display area starts with the same facts`); }
  const one = xs.find((x) => x.state === "done")!; assert.match(pages.overview("", one.code), new RegExp(`data-facts="${one.id}">`), "the chosen project, also before any script runs");
});
