// The isometric view: height is money, only running work moves, nobody who runs or needs the owner is folded away,
// labels that matter cover nothing, and the picture to keep has no title. Invented data, no ledger except for pace.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { age, cell, cut, iso, layers, studyCard } from "../lib/iso.ts";
import { brief, line } from "../lib/brief.ts";
import { STAGES, type Kind, type State } from "../lib/model.ts";
import { pace } from "../lib/pace.ts";

const NOW = 1.8e9; let n = 0;
const proj = (state: State, at = 0, usd = 5, o: any = {}): any => { const id = `x${++n}`; return { id, code: `X${n}`, title: `Secret question ${n}`, state, at, count: "", runs: usd === 0 ? 0 : 3, cost: { known: usd, unknown: 0, open: 0, n: usd === 0 ? 0 : 3 }, reported: n, ...o }; };
const lab = (key: string, items: any[] = [], done: any[] = [], name = `Lab ${key}`): any => ({ key, name, sub: "What it looks at", items, done });
const count = (h: string, s: string | RegExp) => h.split(s).length - 1;
const SHAPES: [Kind, number][][] = [[["r", 3]], [["r", 2], ["e", 1]], [["r", 4], ["e", 1], ["s", 1]], [["r", 7], ["e", 3], ["s", 2]]];

test("height is the money spent, in the same rounding as the text", () => {
  assert.deepEqual([0, 0.4, 10.4, 10.6, 50, 100.4, 101, 231].map((v) => layers(proj("pause", 0, v))), [0, 1, 1, 2, 2, 3, 4, 4]);
  assert.deepEqual([30, 3 * 3600, 5 * 86400].map(age), ["1m", "3h", "5d"]);
  assert.equal(cut("one two three four", 12), "one two…");
  const blind = proj("pause", 0, 0, { runs: 2, cost: { known: 0, unknown: 2, open: 0, n: 2 } });
  const h = iso([{ kind: "r", labs: [lab("A", [blind])] }], { now: NOW }); for (const t of ['stroke-dasharray="3 2"', "waiting, cost not known", ">cost not known<"]) assert.ok(h.includes(t), t);
});

test("every shape draws every lab, every stage name and no broken number, also with no study at all", () => {
  assert.equal(iso([]), ""); assert.equal(iso([{ kind: "r", labs: [] }]), "");
  for (const shape of SHAPES) for (const per of [0, 5]) {
    let m = 0; const bs = shape.map(([kind, q]) => ({ kind, labs: Array.from({ length: q }, () => lab(`L${++m}`, Array.from({ length: per }, (_, i) => proj((["you", "run", "pause", "pause", "stop"] as State[])[i], (i * 3 + m) % STAGES[kind].length)), per ? [proj("done")] : [])) }));
    const h = iso(bs, { now: NOW });
    assert.ok(!/NaN|Infinity|undefined/.test(h)); assert.equal(count(h, "data-lab="), m);
    for (const [kind] of shape) for (const s of STAGES[kind]) assert.ok(h.includes(`>${s.name}</text>`), s.name);
  }
});

const tags = (h: string) => [...h.matchAll(/<a class="tag"[^>]*data-study="(\w+)"[^>]*><g><rect x="([\d.-]+)" y="([\d.-]+)" width="([\d.]+)" height="(\d+)"/g)].map((m) => ({ id: m[1], b: m.slice(2).map(Number) }));
test("with 12 labs and 60 studies the tags of running and asking studies cover no other tag and stay in the picture", () => {
  let seed = 3; const r = () => (seed = (seed * 16807) % 2147483647) / 2147483647; let m = 0; const must = new Set<string>();
  const bs = SHAPES[3].map(([kind, q]) => ({ kind, labs: Array.from({ length: q }, () => lab(`L${++m}`, Array.from({ length: 5 }, () => { const s = (["you", "run", "pause", "pause", "pause"] as State[])[Math.floor(r() * 5)], p = proj(s, Math.floor(r() * STAGES[kind].length), r() * 150); if (s !== "pause") must.add(p.id); return p; }))) }));
  const t = tags(iso(bs, { now: NOW })); for (const id of must) assert.ok(t.some((x) => x.id === id), id);
  t.forEach((a, i) => { assert.ok(a.b[0] >= 0 && a.b[1] >= 0 && a.b[0] + a.b[2] <= 1440); t.slice(i + 1).forEach((b) => assert.ok(a.b[0] >= b.b[0] + b.b[2] || b.b[0] >= a.b[0] + a.b[2] || a.b[1] >= b.b[1] + b.b[3] || b.b[1] >= a.b[1] + a.b[3], `${a.id} covers ${b.id}`)); });
});

test("a crowded stage folds only what waits, and the plate opens the whole list", () => {
  const items = [proj("you"), proj("run"), proj("you"), proj("pause"), proj("pause"), proj("stop")], bs = [{ kind: "r" as Kind, labs: [lab("A", items)] }], h = iso(bs, { now: NOW });
  for (const p of items.slice(0, 3)) assert.ok(h.includes(`data-study="${p.id}"`));
  assert.ok(h.includes(">+2</text>") && h.includes('data-more="r/A/0"') && !h.includes(`data-study="${items[5].id}"`) && h.includes("1 ended early"));
  assert.equal(count(cell(bs, "r", "A", "0")!, "<li>"), 5); assert.equal(count(cell(bs, "r", "A", "0-all")!, "<li>"), 6); assert.equal(cell(bs, "e", "A", "0"), null);
});

test("only the belt under a running study moves", () => {
  const h = (...s: State[]) => iso([{ kind: "r", labs: [lab("A", s.map((x, i) => proj(x, i)))] }], { now: NOW });
  assert.equal(count(h("you", "pause", "stop"), 'class="mvi"'), 0); assert.equal(count(h("you", "run", "run"), 'class="mvi"'), 2);
});

test("the zoom shows one lab with short titles, the picture to keep shows codes only", () => {
  const p = proj("pause", 2, 40), bs = [{ kind: "r" as Kind, labs: [lab("A", [p, proj("stop", 1)]), lab("B", [proj("run")])] }], z = iso(bs, { now: NOW, lab: "r.A" }), x = iso(bs, { now: NOW, lab: "r.A", export: true });
  assert.ok(z.includes("Secret question") && z.includes("$40 spent") && !z.includes("Lab B") && z.includes("ended early"));
  for (const e of [x, iso(bs, { now: NOW, export: true })]) assert.ok(!/Secret question|<a |mvi|aria-label="X/.test(e) && e.includes(`>${p.code}<`));
  assert.equal(iso(bs, { lab: "r.none" }), "");
});

test("names from the ledger are inert, and a lab without a safe key has no link", () => {
  const evil = `"><script>x</script>`, h = iso([{ kind: "r", labs: [lab(evil, [proj("you", 0, 5, { code: evil, title: evil, count: evil })], [], evil)] }], { now: NOW });
  assert.ok(!h.includes("<script") && !h.includes("data-lab"));
  const b: any = { title: evil, ask: evil, about: { h: evil, t: evil }, answer: evil, stage: evil, doing: "", steps: [{ name: evil, back: 2, at: "now" }], moved: evil };
  assert.ok(!studyCard(proj("you", 0, 5, { title: evil, code: evil }), evil, b, "").includes("<script"));
});

test("rounds count the deciding reviewer since the study came to its stage; a missing time is not known", () => {
  const db = new DatabaseSync(":memory:");
  db.exec(`CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, created REAL); CREATE TABLE events(project TEXT, kind TEXT, body TEXT, created REAL);
    CREATE TABLE tasks(id INTEGER, project TEXT); CREATE TABLE runs(task INTEGER, started REAL, ended REAL); INSERT INTO tasks VALUES(1,'a'); INSERT INTO runs VALUES(1,900,NULL),(1,700,800);
    INSERT INTO events VALUES('a','advanced','{"to":"5-x"}',100),('a','advanced','{broken',999)`);
  const add = (role: string, verdict: string, t: number, stage = "5-x") => db.prepare("INSERT INTO records(project,kind,stage,body,created) VALUES('a','verdict',?,?,?)").run(stage, JSON.stringify({ role, verdict }), t);
  add("critic", "REVISE", 50); add("critic", "REVISE", 150); add("panel_primed", "REVISE", 160); add("adjudicator", "REVISE", 170); add("critic", "ACCEPT", 180); add("critic", "REVISE", 190, "4-x");
  db.exec("INSERT INTO records(project,kind,stage,body,created) VALUES('a','verdict','5-x','{broken',200)");
  const go = (state: State, cards: any[] = []) => pace({ db } as any, [{ id: "a", state, stage: "5-x", belt: "r", last: 800 } as any], cards).get("a");
  assert.deepEqual(go("run"), { rounds: 2, since: 900 }); assert.deepEqual(go("pause"), { rounds: 2, since: 800 });
  assert.deepEqual(go("you", [{ project: "a", created: 400 }, { project: "a", created: 300 }]), { rounds: 2, since: 300 }); assert.equal(go("you", [{ project: "a", created: 0 }])!.since, 0);
});

const box = (h: string, id: string) => tags(h).find((x) => x.id === id)!.b;
test("beside an open card the chosen study, its lab and every tag stay in the free part, on the floor and in the zoom", () => {
  const run = proj("run", 5, 90), end = proj("done", 9, 200), you = proj("you", 2, 120), bs = [{ kind: "r" as Kind, labs: [lab("A", [run], [end]), lab("B", [proj("pause", 8, 150)])] }, { kind: "e" as Kind, labs: [lab("A", [proj("you", 4, 101)])] }, { kind: "s" as Kind, labs: [lab("C", [you])] }];
  for (const o of [{ focus: "r.A" }, { focus: "r.A", lab: "r.A" }]) { const h = iso(bs, { now: NOW, w: 1440, h: 740, free: 0.68, ...o }); assert.ok(h.includes(">Lab A</text>") && !h.includes("Height: money spent"));
    for (const id of [run.id, end.id]) { const b = box(h, id); assert.ok(b[0] >= 0 && b[0] + b[2] <= 1440 * 0.68, `${id} ${b}`); } }
});

test("in the zoom every text on a study stands in front of the plate and covers no other", () => {
  const items = [proj("you", 2, 120), proj("run", 5, 90), proj("you", 5, 60)], h = iso([{ kind: "r", labs: [lab("A", items, [proj("done", 9, 40)])] }], { now: NOW, w: 1440, h: 740, lab: "r.A" }), t = tags(h);
  assert.equal(t.length, 4); t.forEach((a, i) => t.slice(i + 1).forEach((b) => assert.ok(a.b[0] >= b.b[0] + b.b[2] || b.b[0] >= a.b[0] + a.b[2] || a.b[1] >= b.b[1] + b.b[3] || b.b[1] >= a.b[1] + a.b[3])));
});

test("a stage with a study is tied to its name, and no text is under 12 px", () => {
  const h = iso([{ kind: "s", labs: [lab("A", [proj("you", 3, 150)])] }], { now: NOW });
  assert.match(h, /fill="#FFFFFF"[^>]*>Build</); assert.ok(!/fill="#FFFFFF"[^>]*>Tests</.test(h) && h.includes('stroke="#DDE3E8"'));
  for (const m of h.matchAll(/font-size="([\d.]+)"/g)) assert.ok(Number(m[1]) >= 12, m[1]);
});

test("the card says what the study is about, where it stands and how often it went back; only the ledger's words when no others are there", () => {
  const db = new DatabaseSync(":memory:"), long = "Does a very long question that the ledger cuts in its title stay whole on the card of the study, to its last word?";
  db.exec(`CREATE TABLE records(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, stage TEXT, body TEXT, created REAL); CREATE TABLE events(project TEXT, kind TEXT, body TEXT, created REAL); CREATE TABLE tasks(id INTEGER, project TEXT, type TEXT, status TEXT);
    INSERT INTO tasks VALUES(1,'a','critic','queued'); INSERT INTO events VALUES('a','advanced','{"frm":"2","to":"1","by":"owner answer record 7"}',${NOW - 86400}),('a','advanced','{"frm":"1","to":"2","by":"lifecycle"}',${NOW - 3600});`);
  const put = db.prepare("INSERT INTO records(project,kind,stage,body,created) VALUES('a',?,?,?,1)"); put.run("card", "0", JSON.stringify({ question: long })); for (const s of ["0", "2", "2"]) put.run("verdict", s, JSON.stringify({ role: "critic", verdict: "REVISE" })); put.run("verdict", "2", "{broken");
  const m: any = { views: { overview: { stages: { x: ["0", "1", "2", "3"] } } }, running: () => [{ project: "a", type: "run_script" }], reportSha: () => "", all: (q: string, ...p: any[]) => db.prepare(q).all(...p), one: (q: string, ...p: any[]) => db.prepare(q).get(...p) };
  const p = (state: State, words: any = {}, o: any = {}) => proj(state, 2, 5, { id: "a", belt: "r", mode: "x", status: "active", words, title: words.title || long.slice(0, 40), last: NOW - 9000, reported: 0, ...o });
  const raw = brief(m, p("pause"), undefined, "", NOW); assert.equal(raw.title, long); assert.equal(raw.ask, ""); assert.match(raw.doing, /next task: a review/); assert.match(raw.stage, /^Data, stage 3 of 10, since /);
  assert.deepEqual(raw.steps.slice(0, 4).map((s) => [s.at, s.back]), [["past", 1], ["past", 0], ["now", 2], ["next", 0]]); assert.match(raw.moved, /^Your answer sent it back from Data to Is it new\? on /);
  const w = brief(m, p("run", { title: "Short", ask: "Plain?", about: [{ h: "Why", t: "Because." }, { h: "No", t: "Later." }] }), { rounds: 2, since: NOW - 600 }, "", NOW), html = studyCard(p("run"), "Lab", w, "<p>BUTTONS</p>");
  assert.match(w.doing, /Runs now: the analysis script/);
  const order = ["Short", "Plain?", "Because.", "Where it stands", 'class="way"', "BUTTONS", "Open the full study", "#about", "#progress", "#context"].map((x) => html.indexOf(x)); assert.ok(order.every((x, i) => x > (order[i - 1] ?? -1)), String(order)); assert.ok(!html.includes("Later."));
  assert.equal(brief(m, p("pause", { title: "T", about: [{ h: "", t: "Why." }] }), undefined, "", NOW).ask, ""); assert.ok(line(raw.steps).includes("sent back 2 times"));
});
