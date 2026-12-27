// The drawing: height is money, nobody who runs or needs the owner is left out or covered, the same data gives the same
// drawing whatever is chosen, and the picture to keep has no title. Invented data, no ledger except for pace.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { brief, line } from "../lib/brief.ts";
import { cell, studyCard } from "../lib/details.ts";
import { STAGES, type Kind, type State } from "../lib/model.ts";
import { pace } from "../lib/pace.ts";
import { layers, picture, plate } from "../lib/plate.ts";
import { wide } from "../lib/type.ts";

const NOW = 1.8e9; let n = 0;
const proj = (state: State, at = 0, usd = 5, o: any = {}): any => { const id = `x${++n}`; return { id, code: `X${n}`, title: `Secret question ${n}`, full: "", ask: "", state, at, count: "", words: {}, runs: usd === 0 ? 0 : 3, cost: { known: usd, unknown: 0, open: 0, n: usd === 0 ? 0 : 3 }, reported: n, ...o }; };
const lab = (key: string, items: any[] = [], done: any[] = [], name = `Lab ${key}`): any => ({ key, id: key, name, sub: "What it looks at", items, done });
const count = (h: string, s: string | RegExp) => h.split(s).length - 1;
const SIZES = [{ w: 920, h: 640 }, { w: 1344, h: 700, dir: "down" as const }, { w: 358, h: 390, compact: true }];
type B = [number, number, number, number];
const flags = (h: string) => [...h.matchAll(/data-study="(\w+)"(?:(?!<\/a>)[^])*?<rect class="flag"[^>]*?>/g)].map((m) => { const g = (k: string) => Number(m[0].match(new RegExp(` ${k}="([\\d.-]+)"[^<]*$`))![1]); return { id: m[1], b: [g("x"), g("y"), g("x") + g("width"), g("y") + g("height")] as B }; });
const over = (a: B, b: B) => a[0] < b[2] - 0.5 && b[0] < a[2] - 0.5 && a[1] < b[3] - 0.5 && b[1] < a[3] - 0.5;
function crowd(shape: [Kind, number][], total: number, asks: number, seed = 3) {   // total open studies over all labs, asks of them need the owner
  const r = () => (seed = (seed * 16807) % 2147483647) / 2147483647; let m = 0, k = 0;
  const bs = shape.map(([kind, q]) => ({ kind, labs: Array.from({ length: q }, () => lab(`L${++m}`, [], [proj("done", 0, 60)], m % 3 ? `Lab number ${m}` : `A Laboratory With A Very Long Name ${m}`)) })), labs = bs.flatMap((b) => b.labs.map((l: any) => ({ l, kind: b.kind })));
  for (; k < total; k++) { const { l, kind } = labs[k % labs.length]; l.items.push(proj(k < asks ? "you" : k < asks + 2 ? "run" : "pause", Math.floor(r() * STAGES[kind].length), r() * 150, { words: { short: "Some topic" } })); }
  return bs;
}

test("height is the money spent, and a cost that is not known is drawn as not known", () => {
  assert.deepEqual([0, 0.4, 10.4, 10.6, 50, 100.4, 101, 231].map((v) => layers(proj("pause", 0, v))), [0, 1, 1, 2, 2, 3, 4, 4]);
  const h = plate([{ kind: "r", labs: [lab("A", [proj("pause", 0, 0, { runs: 2, cost: { known: 0, unknown: 2, open: 0, n: 2 } })])] }], SIZES[0]);
  assert.ok(h.includes('class="blind"') && /aria-label="[^"]*not known/.test(h));
});

test("one lab, twelve labs, sixty studies, nobody at work, nobody asking: every lab, stage and study that matters is there", () => {
  const shapes: [[Kind, number][], number, number][] = [[[["r", 1]], 0, 0], [[["r", 1]], 1, 0], [[["e", 1]], 3, 1], [[["r", 4], ["e", 1], ["s", 1]], 9, 4], [[["r", 7], ["e", 3], ["s", 2]], 60, 8]];
  for (const o of SIZES) for (const [shape, total, asks] of shapes) {
    const bs = crowd(shape, total, asks), h = plate(bs, o), labs = bs.flatMap((b) => b.labs), at = `${o.w} ${total}`;
    assert.ok(!/NaN|Infinity|undefined/.test(h), at);
    for (const p of labs.flatMap((l: any) => l.items)) if (p.state !== "pause") assert.equal(count(h, `data-study="${p.id}"`), 1, `${p.id} ${at}`);
    if (!o.compact) { assert.equal(count(h, "data-lab="), labs.length, at); for (const [kind] of shape) for (const s of STAGES[kind]) assert.ok(h.includes(`>${s.name}</text>`), s.name); }
    const [, , W, H] = h.match(/viewBox="([^"]+)"/)![1].split(" ").map(Number), fs = flags(h); if (total <= 14) assert.ok(W <= o.w + 1 && H <= o.h + 1, `the drawing keeps the size it was given: ${W} ${H} ${at}`); else assert.ok(W <= o.w * 1.35, `a crowd makes the whole drawing smaller, within reason: ${W} ${at}`);
    for (const f of fs) assert.ok(f.b[0] >= 0 && f.b[1] >= 0 && f.b[2] <= W && f.b[3] <= H, `${f.id} inside ${at}`);
    if (total <= 9) fs.forEach((a, i) => fs.slice(i + 1).forEach((b) => assert.ok(!over(a.b, b.b), `${a.id} covers ${b.id} ${at}`)));
  }
  for (const o of SIZES) assert.equal(count(plate([], o), "data-study"), 0);
});

test("eight open decisions keep their flags apart", () => {
  const h = plate(crowd([["r", 4], ["e", 1], ["s", 1]], 14, 8), SIZES[0]), fs = flags(h); assert.ok(fs.length >= 8);
  fs.forEach((a, i) => fs.slice(i + 1).forEach((b) => assert.ok(!over(a.b, b.b), `${a.id} covers ${b.id}`)));
});

test("choosing a study marks it and moves nothing", () => {
  const bs = crowd([["r", 3], ["e", 1]], 8, 3), p = bs[0].labs[1].items[0], bare = plate(bs, SIZES[0]), on = plate(bs, { ...SIZES[0], sel: p.id });
  assert.equal(count(on, " hot"), 1); assert.equal(on.replace(" hot", ""), bare); assert.equal(plate(bs, SIZES[0]), bare);
});

test("the script that chooses never scrolls the page and never touches the drawing", () => {
  const code = readFileSync(new URL("../static/pick.js", import.meta.url), "utf8").replace(/\/\/.*$/gm, ""); assert.ok(!/scrollIntoView|scrollTo\(|scrollBy|viewBox|\.style\b/.test(code));
  assert.equal(count(code, ".focus("), count(code, ".focus({ preventScroll: true })"));
});

test("a flag says code and topic, and only the code when no topic is written; a long topic is cut", () => {
  const h = (words: any) => plate([{ kind: "r", labs: [lab("A", [proj("you", 3, 20, { code: "Z16", words })])] }], SIZES[0]);
  assert.ok(h({ short: "Brain waves" }).includes("Brain waves")); assert.ok(!/>[^<]*Secret/.test(h({})), "a title is said, not drawn"); assert.ok(!h({ short: "x".repeat(80) }).includes("x".repeat(25)));
  assert.ok(wide("Wide", 13, 700) > wide("Wide", 13, 500) && wide("iii", 13) < wide("WWW", 13));
});

test("a crowded stage folds only what waits, and its label opens the whole list", () => {
  const items = [proj("you"), proj("run"), proj("you"), proj("pause"), proj("pause"), proj("pause"), proj("stop")], bs = [{ kind: "r" as Kind, labs: [lab("A", items)] }], h = plate(bs, SIZES[0]);
  for (const p of items.slice(0, 3)) assert.ok(h.includes(`data-study="${p.id}"`));
  assert.ok(/data-more="r\/A\/0"/.test(h) && !h.includes(`data-study="${items[6].id}"`));
  assert.equal(count(cell(bs, "r", "A", "0")!, "<li"), 6); assert.equal(cell(bs, "e", "A", "0"), null);
});

test("only the belt under a running study is lit", () => {
  const h = (...s: State[]) => plate([{ kind: "r", labs: [lab("A", s.map((x, i) => proj(x, i)))] }], SIZES[0]);
  assert.equal(count(h("you", "pause", "stop"), 'class="livebelt"'), 0); assert.equal(count(h("you", "run", "run"), 'class="livebelt"'), 2);
});

test("the picture to keep shows codes and lab names, no title, no topic, no link; light and dark", () => {
  const p = proj("you", 2, 40, { words: { short: "Hidden topic", title: "Hidden" } }), bs = [{ kind: "r" as Kind, labs: [lab("A", [p]), lab("B", [proj("run", 1)])] }], css = "/* secret */.x{fill:red}</style>";
  for (const dark of [false, true]) { const x = picture(bs, { css, dark, now: NOW }); assert.ok(x.includes(`>${p.code}<`) && x.includes("Lab B") && x.includes('width="2400" height="1350"')); assert.ok(!/Secret|Hidden|secret|<a |aria-label="X|<script/.test(x)); assert.equal(x.includes('data-theme="dark"'), dark); }
  assert.equal(picture([], { css }), "");
});

test("names from the ledger are inert, and a lab without a page has no link", () => {
  const evil = `"><script>x</script>`, h = SIZES.map((o) => plate([{ kind: "r", labs: [{ ...lab(evil, [proj("you", 0, 5, { code: evil, title: evil, count: evil, words: { short: evil } })], [], evil), id: "" }] }], o)).join("");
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
  const order = ["Plain?", "Because.", "BUTTONS", "Where it stands", 'class="way"', "Open the full study", "#about", "#progress", "#context"].map((x) => html.indexOf(x)); assert.ok(order.every((x, i) => x > (order[i - 1] ?? -1)), String(order)); assert.ok(!html.includes("Later."));
  assert.equal(brief(m, p("pause", { title: "T", about: [{ h: "", t: "Why." }] }), undefined, "", NOW).ask, ""); assert.ok(line(raw.steps).includes("sent back 2 times"));
});
