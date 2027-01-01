// The home page: the order of the questions, the plain list, a visualization with its marks, the catalog, the picture to keep, the real
// choices of a question, and the address of a view and a study. Invented data, no ledger. The visualizations have views.test.ts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { DatabaseSync } from "node:sqlite";
import { brief } from "../lib/brief.ts";
import { asks, labTeams, newest, numbers, runs, teams } from "../lib/teams.ts";
import { studyCard } from "../lib/details.ts";
import { frame } from "../lib/frame.ts";
import { order, type Front, type Live } from "../lib/front.ts";
import { STAGES, type Kind, type State } from "../lib/model.ts";
import { pace } from "../lib/pace.ts";
import { Pages } from "../lib/pages.ts";
import { level, levelSide, list, shelf } from "../lib/results.ts";
import { choice, keep, load, pick, place, preview, VIEWS } from "../lib/catalog.ts";
import { questions } from "../lib/questions.ts";
import { veil } from "../lib/state.ts";
import { CASES_OF } from "../views/cases.ts";
import { studies } from "../views/kit.ts";

const NOW = 1.8e9, EVIL = `"><script>x</script>`; let n = 0;
const proj = (state: State, at = 0, usd = 5, o: any = {}): any => { const id = `x${++n}`; return { id, code: `X${n}`, title: `Secret question ${n}`, full: "", ask: "", state, at, count: "", words: {}, runs: usd === 0 ? 0 : 3, cost: { known: usd, unknown: 0, open: 0, n: usd === 0 ? 0 : 3 }, reported: n, ...o }; };
const count = (h: string, s: string | RegExp) => h.split(s).length - 1;
const live = (need: boolean, kind: Kind, at: number, o: Partial<Live> = {}): Live => { const id = `s${++n}`; return { id, key: `A${n}`, href: `/project/${id}`, code: `A${n}`, short: `Topic number ${n}`, title: `Secret ${n}`, labKey: "", lab: "", kind, at, stage: "Data", need, type: need ? "decision" : "", ask: need ? "Which way?" : "", since: need ? NOW - n * 3600 : 0, runs: [NOW - 9e5, NOW - 8e5], last: NOW - 8e5, ...o }; };
function crowd(labs: number, needs: number, runs: number, seed = 3): Front {
  const r = () => (seed = (seed * 16807) % 2147483647) / 2147483647, kinds: Kind[] = ["r", "r", "e", "s"];
  const rooms = Array.from({ length: labs }, (_, i) => { const kind = kinds[i % 4]; return { key: `L${i}`, name: i % 3 ? `Lab number ${i}` : `Wandering Moss Lab ${i}`, kind, stages: STAGES[kind].length, finished: i % 4, busy: i === 1, live: [] as Live[] }; }), all: Live[] = [];
  for (let i = 0; i < needs + runs; i++) { const l = rooms[Math.floor(r() * labs)], s = live(i < needs, l.kind, Math.floor(r() * l.stages), { labKey: l.key, lab: l.name }); l.live.push(s); all.push(s); }
  return { live: all, rooms };
}
const mine = await load(new URL(".", import.meta.url).pathname), plain = mine["plain-view"];   // the two example views of this folder

test("what others wait for comes first, then the higher level, then the longest wait; what itself waits comes last", () => {
  const x = (code: string, level: number, since: number, text = "") => ({ code, level, since, text });
  assert.deepEqual(order([x("A1", 2, 50), x("A2", 4, 10, "Wait for A3?"), x("A3", 1, 90), x("A4", 3, 99), x("A5", 0, 20)]).map((s) => s.code), ["A3", "A4", "A5", "A1", "A2"]);
  assert.deepEqual(order([x("A1", 2, 5, "M10 is close")]).map((s) => s.code), ["A1"]);
});

test("the plain list names every study that runs or waits, for none, one and many, and text from the ledger is inert", () => {
  for (const d of [{ live: [], rooms: [] } as Front, crowd(1, 1, 0), crowd(9, 12, 5)]) { const h = questions(d); assert.ok(h && !/NaN|Infinity|undefined/.test(h)); for (const s of d.live) assert.ok(h.includes(`data-study="${s.id}"`) && h.includes(`data-code="${s.key}"`), s.code); }
  const d = crowd(2, 2, 1); for (const s of d.live) Object.assign(s, { code: EVIL, key: EVIL, short: EVIL, title: EVIL, ask: EVIL, stage: EVIL, href: EVIL }); assert.ok(!questions(d).includes("<script"));
});

test("the list beside the picture shows seven questions at once, and with more than seven it shows six and folds the others", () => {
  const s = structuredClone(CASES_OF.today); for (const n of [7, 8, 15]) { const h = asks(crowd(1, n, 0), s), [open, fold = ""] = h.split("<details"); assert.equal(count(h, 'class="need ask1') || count(h, "data-study="), n, `${n} are there`); assert.equal(count(open, "data-study="), n > 7 ? 6 : n); assert.equal(count(fold, "data-study="), n > 7 ? n - 6 : 0); if (n > 7) assert.ok(fold.includes(`${n - 6} more`)); }
});

const evil = structuredClone(CASES_OF.today); for (const l of evil.labs) { l.name = EVIL; for (const x of l.studies) { x.code = x.short = x.title = EVIL; if (x.question) x.question.text = EVIL; } }
test("the frame lays one link that can be reached over each study, and it says the question", () => {
  const s = CASES_OF.today, h = place(plain, s, (id) => `/project/${id}`, (id) => id.slice(4).toUpperCase());
  for (const size of ["broad", "wide", "mid", "slim"]) { const part = h.split(`<svg class="${size}"`)[1].split("</svg>")[0]; assert.equal(count(part, "aria-label=") - 1, studies(s).length, size); for (const x of studies(s)) assert.equal([...part.matchAll(new RegExp(`data-study="${x.id}" data-code="${x.code}" aria-label="`, "g"))].length, 1, x.code); }
  assert.match(h, /aria-label="W21 Slow moss, waits for you: Does W21 claim too much\? Keep the claim, or make it smaller\?"/); assert.ok(!place(plain, evil, () => EVIL, () => EVIL).includes("<script") && !preview(plain, evil).includes("<script"));
});
test("a view that breaks or holds something forbidden is not shown, and the page goes on", () => {
  const log = console.error; console.error = () => undefined;
  try { assert.equal(place(mine["bad-view"], CASES_OF.today, String, String), ""); assert.match(preview({ ...plain, draw: () => { throw new Error("x"); } }, CASES_OF.today), /Left out/); assert.match(preview({ ...plain, draw: null }, CASES_OF.today), /Left out/); } finally { console.error = log; }
  assert.equal(pick("constructor"), pick("")); assert.equal(pick("nope"), pick("")); for (const id of Object.keys(VIEWS)) assert.equal(pick(id), id);
});
test("code that breaks a rule is not loaded, the reason stands in the catalog, and Home keeps to a few tabs", () => {
  assert.equal(mine["bad-view"].draw, null); assert.match(mine["bad-view"].why, /files|code/); assert.equal(mine["bad-view"].css, "");
  const many = Object.fromEntries(["aa", "bb", "cc", "dd", "ee", "ff", "stages", "metro-map", "tracks"].map((id) => [id, { ...plain, id }])), all = { ...many, broken: { ...mine["bad-view"], id: "broken" } };
  assert.deepEqual(choice("", "", all), { first: "tracks", tabs: ["tracks", "stages", "metro-map"], lost: [] }); assert.deepEqual(choice("cc", "aa.cc.ff", all).tabs, ["cc", "aa", "ff"]); assert.equal(choice("aa", Object.keys(many).join("."), all).tabs.length, 5);
  assert.deepEqual(choice("broken", "bb.broken", all), { first: "tracks", tabs: ["tracks", "bb"], lost: ["broken"] }); assert.deepEqual(choice("<x>", "constructor.nope", all), { first: "tracks", tabs: ["tracks"], lost: [] }); assert.deepEqual(choice("", "", {}), { first: "", tabs: [], lost: [] });
});
test("the picture to keep shows codes and names of labs, no title, topic, question, answer or link; light and dark", async () => {
  const css = "/* secret */.x{fill:var(--ink)}</style>";
  for (const dark of [false, true]) { const x = keep(plain, veil(CASES_OF.today), css, dark); assert.ok(x.includes(">W21<") && x.includes("Paper Boats") && x.includes('width="2400" height="1350"')); assert.ok(!/Slow moss|longer title|too much|No difference|secret|<a |<script|data-for|lab-w21/.test(x)); assert.equal(x.includes('data-theme="dark"'), dark); }
  assert.equal(keep(plain, CASES_OF["no labs"], css, false), "");
  // --c, the red and the blue of a part, is set by draw.css under .draw: the picture has to be such a drawing too
  const installed = await load(fileURLToPath(new URL("../views", import.meta.url)).replace(/\/$/, "")), real = readFileSync(new URL("../static/draw.css", import.meta.url), "utf8"), one = { ...plain, css: ".thing{fill:var(--c)}", draw: () => ({ h: 900, label: "x", svg: '<g class="need"><rect class="thing" width="9" height="9"/></g>', marks: [] }) } as typeof plain, x = keep(one, veil(CASES_OF.today), real, false);
  // it is a file of its own, so it has to be good XML: a bare & of a nested rule in a style would leave it empty
  for (const v of [plain, ...Object.values(installed)]) assert.ok(!/&(?!amp;|lt;|gt;|quot;|#\d+;)/.test(keep(v, veil(CASES_OF.today), `& .a{fill:var(--ink)}${real}`, false)), v.id);
  assert.match(x, /^<svg class="draw[ "]/); assert.match(x, /\.draw \.need\{--c:var\(--need\)\}/); assert.match(x, /<g class="need"><rect class="d-thing"/);
});

test("the scripts that choose never scroll the page and never touch the drawing", () => {
  const code = readFileSync(new URL("../static/pick.js", import.meta.url), "utf8").replace(/\/\/.*$/gm, ""); assert.ok(!/scrollIntoView|scrollTo\(|scrollBy|viewBox|\.style\b/.test(code.replaceAll("below.style.bottom", "")));   // below: the small line in the display area
  assert.equal(count(code, ".focus("), count(code, "preventScroll:")); assert.ok(!/\.click\(\)|\/action|"POST"/.test(code), "choosing never answers");
});

test("the frame opens the view and the study of the address, and an unknown view is the first", () => {
  const views = [{ id: "a", name: "A", frag: "/frag/a", html: "1" }, { id: "b", name: "B", frag: "/frag/b", html: "2", list: true }], f = (view: string) => frame({ label: "V", views, view, side: "S", study: "x", url: "/frag/side/x" });
  assert.match(f("b"), /data-view="a"[^>]* hidden>/); assert.ok(!/data-view="b"[^>]* hidden/.test(f("b")) && f("b").includes("data-list")); assert.match(f("nope"), /data-view="b"[^>]* hidden>/);
  const z = frame({ label: "V", views: views.map((v) => ({ ...v, lazy: true })), view: "b", side: "", study: "", url: "" }); assert.ok(z.includes('data-lazy="/frag/a"></div>') && z.includes('data-frag="/frag/b">2</div>'), "only the shown view is drawn");
});

test("one form of a time everywhere, one bar for the costs, and plain words for what waits", async () => {
  const { dur, span } = await import("../lib/html.ts"), kit = await import("../views/kit.ts"), { costBar } = await import("../lib/bar.ts");
  assert.deepEqual([59, 5369, 5400, 42 * 3600, 3 * 86400].map((s) => span(s)), ["59 seconds", "89 minutes", "2 hours", "42 hours", "3 days"]); assert.equal(dur(42 * 3600), span(42 * 3600)); assert.equal(dur(null), "unknown"); assert.equal(kit.span, span);
  assert.ok(readFileSync(new URL("../static/app.js", import.meta.url), "utf8").includes("s < 5370") , "the running clock changes the unit at the same point");
  const b = costBar([{ name: "<i>A", v: 30, say: "$30", fill: "made" }, { name: "B", v: 10, say: "$10", fill: "check" }], "<b>$40</b> of $80", 80); assert.match(b, /--v:37\.50.*--v:12\.50/); assert.ok(b.includes("&lt;i&gt;A") && b.includes("<b>$10</b>"));
  assert.deepEqual([kit.ASKS.fault, kit.ASKS.signature], ["Failed, needs you", "Needs your signature"]);
});

// ---------- the choices of a question ----------
const card = (body: any, point: any = {}, words?: any) => {
  const m: any = { cfg: { name: "main" }, db: new DatabaseSync(":memory:"), one: () => undefined, all: () => [], points: () => [], labName: () => "Lab", words: { foot: "" }, solved: () => ({ ok: 0, n: 0 }) }, pg = Object.create(Pages.prototype), p = proj("you", 2, 5, { belt: "r", stage: "2-data" });
  for (const [k, value] of Object.entries({ main: m, fac: () => "", direction: () => "" })) Object.defineProperty(pg, k, { value });
  return pg.card({ m, projects: [p], asks: [] }, { key: "k", project: p.id, point: { record: 7, body_sha: "a", kind: "decision", question: body.question || "Which?", short: "Which?", options: body.options || [], body, ...point }, repeats: [], words, created: NOW }) as string;
};
const buttons = (h: string) => [...h.matchAll(/<button[^>]*data-choice="([^"]*)"[^>]*>([^<]*)</g)].map((m) => [m[1], m[2]]);

test("the buttons are the choices in the ledger, all of them, and a plainer label keeps the words of the factory beside it", () => {
  const h = card({ options: ["carry it", "stop the project", "send back"] }, {}, { title: "T", text: "x", buttons: [{ choice: "carry it", label: "Invented label", help: "It goes on." }] });
  assert.deepEqual(buttons(h), [["carry it", "Invented label"], ["stop the project", "Stop the project"], ["send back", "Send back"]]); assert.ok(h.includes("In the factory’s words: “carry it”.") && h.includes("It goes on.")); assert.equal(h.split("In the factory’s words").length, 2); assert.ok(!h.includes("Recommended"));
});
test("the new spending limit has its own field, filled with the preset one, and the preset is no note any more", () => {
  const body = { action: "spend_stop:x", options: ["resume", "stop"], effects: { resume: "The note must say it, for example: ceiling 50.", stop: "S" }, reason: "R" }, words = (note: string) => ({ title: "T", text: "x", buttons: [{ choice: "resume", label: "Finish it", help: "H", note }] });
  const h = card(body, {}, words("ceiling 30")); assert.match(h, /<input class="money" type="number"[^>]*value="30">/); assert.match(h, /data-choice="resume"[^>]*>Finish it</); assert.match(h, /<button[^>]*data-action="answer" data-ceiling[^>]*data-choice="resume"/); assert.ok(!h.includes("data-note"));
  const plain = card(body); assert.match(plain, /<input class="money"[^>]*value="">/); assert.ok(!plain.includes("note must say it")); assert.equal(plain.split("data-ceiling").length, 2, "only the choice that sets it");
  const other = card({ ...body, action: "infra_stop:x" }, {}, words("ceiling 30")); assert.ok(!other.includes('class="money"') && other.includes('data-note="ceiling 30"'));
});
test("a question without choices says so", () => { const h = card({ options: [] }); assert.deepEqual(buttons(h), []); assert.match(h, /The factory wrote no choices for this question\./); assert.match(h, /data-free/); });
test("recommendation, effects and what happens without an answer are shown when the question has them", () => {
  const own = { happened: "It broke.", question: "It broke. Go on?", options: ["go on", "stop"], effects: { "go on": "Costs two rounds." }, recommendation: "go on", reason: "It is cheap.", if_nothing: "It waits." }, h = card(own);
  assert.match(h, /class="go"[^>]*data-choice="go on"/); assert.ok(h.includes("Recommended by the factory.") && h.includes("It is cheap.") && h.includes("Costs two rounds.") && h.includes("If you do nothing:</b> It waits.") && h.includes(">Go on?</h3>"));
  const none = card({ ...own, recommendation: "" }); assert.ok(none.includes("No recommendation.") && !/class="go" data-action="answer"/.test(none)); assert.ok(!/class="go" data-action="answer"/.test(card({ ...own, recommendation: "not a choice" })));
  assert.ok(!card({ ...own, effects: { "go on": EVIL }, reason: EVIL, if_nothing: EVIL, happened: EVIL, question: EVIL }).includes("<script"));
});

test("a result stands in one row, at its grade, and what has none is not a result", () => {
  const r = (o: any): any => ({ id: `r${++n}`, href: "#", code: `R${n}`, title: "T", question: "Q?", topic: "", lab: "L", kind: "r", outside: false, state: "done", outcome: "yes", evidence: "", answer: "Yes. It does.", verdict: "Yes.", why: "", replacedBy: "", finished: n, last: n, dateText: "", costText: "$1", check: null, checkNote: "", ...o });
  const xs = [r({ evidence: "strong" }), r({ evidence: "weak" }), r({ outcome: "open" }), r({ kind: "e", state: "pause" }), r({ outside: true, evidence: "weak" }), r({}), r({ state: "run" }), r({ state: "stop", replacedBy: "z", why: "x" }), r({ state: "stop", why: "Too noisy." })];
  assert.deepEqual(xs.map(level), ["strong", "weak", "open", "test", "none", "none", "", "", "open"]);
  const many = Array.from({ length: 23 }, () => r({ evidence: "weak", topic: EVIL, answer: EVIL, question: EVIL })), s = shelf(many), l = list(many); assert.ok(!/NaN|undefined|<script/.test(s + l)); for (const x of many) assert.equal(count(s, `data-study="${x.id}"`), 1); assert.equal(count(l, "data-study="), 23);
  const g = shelf(xs); assert.match(g, /No result has reached this grade yet: <a[^>]*data-study="level:moderate"[^>]*>moderate<\/a>\./); assert.equal(count(g, 'class="grade"'), 5, "a grade without a result has no row"); assert.match(shelf(xs, () => "labb"), /class="sq labb"/); assert.match(g, /class="sq nolab"/);
  assert.equal(levelSide(xs, "other"), null); assert.match(levelSide(xs, "moderate")!, /No result/);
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
  const w = brief(m, p("run", { title: "Short", ask: "Plain?", about: [{ h: "Why", t: "Because." }, { h: "No", t: "Later." }] }), { rounds: 2, since: NOW - 600 }, "", NOW), html = studyCard(p("run"), w, "<p>BUTTONS</p>");
  assert.match(w.doing, /Runs now: the analysis script/);
  const order = ["BUTTONS", "Plain?", "Because.", "At this stage since", "3 runs", "Your answer sent it back", "Open the full project"].map((x) => html.indexOf(x)); assert.ok(order.every((x, i) => x > (order[i - 1] ?? -1)), String(order)); assert.ok(!html.includes("Later.")); assert.ok(!/stage 3 of 10|\$5|sent back \d|is running/i.test(html), "the facts above it say these already");
  assert.equal(brief(m, p("pause", { title: "T", about: [{ h: "", t: "Why." }] }), undefined, "", NOW).ask, "");
});
test("the lab teams: a lab that also runs experiments is one team, a paused project does not make it active, and hostile text stays text", () => {
  const st = (id: string, state: string, o: any = {}) => ({ id, code: id.toUpperCase(), short: `<b>${id}`, title: id, state, stage: 0, rounds: [0], cost: 2, last: NOW - 86400, answer: "", after: "", question: null, since: 0, ...o });
  const lab = (key: string, name: string, studies: any[], busy = false) => ({ key, name, note: "", busy, stages: [{ name: "Plan", sign: "" }, { name: "Done", sign: "rest" }], studies });
  const s: any = { labs: [lab("a/r", "Ant Lab", [st("a1", "wait"), st("a2", "done", { stage: 1, answer: "Yes" })]), lab("a/e", "Ant Lab", [st("a3", "run")]), lab("b/r", "Bee Lab", [st("b1", "rest"), st("b2", "ended", { after: "B1" })])], waiting: ["a1"], running: ["a3"], record: { days: [1, 2], month: 3, runs: 1, data: null } };
  const ts = teams(s); assert.deepEqual(ts.map((t) => [t.name, t.on, t.wait, t.run, t.done, t.of, t.cost]), [["Ant Lab", true, 1, 1, 1, 3, 6], ["Bee Lab", false, 0, 0, 0, 1, 4]]); assert.notEqual(ts[0].tone, ts[1].tone);
  assert.match(numbers(s), /1 of 2<\/b> labs active.*1<\/b> waiting.*1<\/b> working.*\$3/); const html = labTeams(s, (n) => (n === "Bee Lab" ? "Counts <i>bees" : ""));
  assert.match(html, /idle since/); assert.match(html, /Counts &lt;i&gt;bees/); assert.match(html, /data-lab="a1 a2 a3"/); assert.match(html, /Research and Experiment team/); assert.match(html, /0 of 1 project finished, 1 replaced, \$4/); assert.match(labTeams(s, () => "", undefined, (n) => (n === "Bee Lab" ? 2 : 0)), /1 replaced, \$6/, "the lab's own cost is in the sum, as on its page");
  assert.ok(!html.includes("/project/") && !html.includes("&lt;b&gt;a1"), "the picture shows the projects, the cards do not repeat them"); assert.match(runs({ live: [{ id: "a3", key: "A3", href: "/project/a3", short: "Sums", title: "Sums", need: false, lab: "Ant Lab", stage: "Plan" }], rooms: [] } as any, s), /data-study="a3"[^>]* data-open/, "a click below the picture opens the page of the project, not an area that is out of sight");
  const live = { id: "a3", key: "A3", href: "/project/a3", short: "Sums", title: "Sums", need: false, lab: "Ant Lab", stage: "Plan" }, r = runs({ live: [live], rooms: [] } as any, s, () => [{ role: "panel_primed", type: "write_report", started: NOW - 720, beat: 0 }]); s.now = NOW;
  assert.match(runs({ live: [live], rooms: [] } as any, s, () => [{ role: "reviewer_primed", type: "write_report", started: NOW - 720, beat: NOW - 60 }]), /Reviewer with context, writing the report.*sign of life/); assert.match(runs({ live: [live], rooms: [] } as any, s, () => [{ role: "x", type: "fetch", started: NOW - 720, beat: 0 }]), /for <time[^>]*>12 minutes<\/time>.*no sign of life recorded/); assert.ok(!r.includes(">Plan<"));
  assert.match(asks({ live: [], rooms: [] } as any, s), /Nothing waits for you/); assert.match(newest([]), /No project has a result yet/);
});
test("how often work was sent back has one form: the ring sign, the number, and words for a screen reader", async () => {
  const { rounds } = await import("../lib/html.ts"); assert.equal(rounds(0), ""); assert.match(rounds(1), /<b aria-hidden="true">1<\/b><span class="vh">sent back once</); assert.match(rounds(9), /class="rnd"><svg[^]*<b aria-hidden="true">9<\/b><span class="vh">sent back 9 times</);
});
