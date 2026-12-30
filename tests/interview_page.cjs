// The page of an expert interview without a browser: a small stand-in for the document, the real words.js and page.js, and the buttons a
// person presses. Started by tests/test_interviewer.py. It says what the page shows and sends. How it looks is not checked here.
const fs = require("fs"), vm = require("vm"), path = require("path"), assert = require("assert");
const PAGE = path.join(__dirname, "../factory/interview_page");

class El {
  constructor(tag) { this.tag = tag; this.kids = []; this.attrs = {}; this.on = {}; this.dataset = {}; this.style = {}; this.className = ""; this.value = ""; this.parent = null; this.scrollHeight = this.scrollTop = this.clientHeight = 0; }
  get classList() { return { toggle: (c, on) => { this.className = this.className.split(" ").filter((x) => x && x !== c).concat(on ? c : []).join(" "); } }; }
  setAttribute(k, v) { this.attrs[k] = v; if (k === "class") this.className = v; if (k === "id") this.id = v; if (k.startsWith("data-")) this.dataset[k.slice(5)] = v; }
  addEventListener(k, f) { this.on[k] = f; }
  append(...xs) { for (const x of xs) { if (x instanceof El) { x.parent = this; } this.kids.push(x instanceof El ? x : String(x)); } }
  prepend(x) { x.parent = this; this.kids.unshift(x); }
  replaceChildren(...xs) { this.kids = []; this.append(...xs); }
  get textContent() { return this.kids.map((k) => k instanceof El ? k.textContent : k).join(""); }
  set textContent(t) { this.kids = [t]; }
  all() { return this.kids.flatMap((k) => k instanceof El ? [k, ...k.all()] : []); }
  is(sel) { const m = sel.match(/^([\w]*)((?:\.[\w-]+)*)(?:\[([\w-]+)="([^"]*)"\])?$/); return m && (!m[1] || this.tag === m[1]) && m[2].split(".").filter(Boolean).every((c) => this.className.split(" ").includes(c)) && (!m[3] || String(this.attrs[m[3]]) === m[4]); }
  querySelectorAll(sel) { const p = sel.split(" "), last = p.pop(), pool = p.length ? this.querySelectorAll(p.join(" ")).flatMap((x) => x.all()) : this.all(); return pool.filter((x) => x.is(last)); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  contains(x) { return this === x || this.all().includes(x); }
  get children() { return this.kids.filter((k) => k instanceof El); }
  getBoundingClientRect() { return { top: 0, bottom: 0 }; }
  focus() { document.activeElement = this; } close() { if (this.open) { this.open = false; this.on.close?.({}); } } scrollIntoView() {} showModal() { this.open = true; }
}
const root = new El("body"), document = { body: root, documentElement: new El("html"), activeElement: null, createElement: (t) => new El(t), createElementNS: (_, t) => new El(t), querySelector: (s) => root.querySelector(s), addEventListener() {}, getElementById: (id) => root.all().find((x) => x.id === id) || null };
for (const id of ["app", "net", "sheet", "sheet-in", "sheet-x", "sheet-h", "full", "what", "when", "lang", "theme"]) { const e = new El("div"); e.setAttribute("id", id); root.append(e); }
const posts = [], kept = {}, answer = { ok: true, n: 0 }, served = {}, asked = [];   // served: the files of the server, by their place in the list
const ctx = vm.createContext({ document, console, setTimeout: (f, ms) => ms < 1000 || ms === 3000 ? setTimeout(f, 0) : 0, clearTimeout, AbortController, navigator: { language: "en" }, location: { hash: "", pathname: "/i/" }, history: { replaceState() {} }, innerWidth: 1000, innerHeight: 800, scrollTo() {},
  requestAnimationFrame() {}, crypto: { randomUUID: () => `id-${posts.length}-aaaa` }, ResizeObserver: class { observe() {} disconnect() {} }, addEventListener() {}, localStorage: { getItem: (k) => kept[k] ?? null, setItem: (k, v) => { kept[k] = v; }, removeItem: (k) => { delete kept[k]; } },
  getSelection: () => ctx.picked, fetch: async (url, o) => { const n = url.match(/\/file\/(\d+)$/)?.[1]; if (n) { asked.push(+n); const f = served[n]; return typeof f === "string" ? { status: 200, text: async () => f } : { status: f.status, json: async () => f }; } posts.push([url.split("/").pop(), o?.body && JSON.parse(o.body)]); return { status: 200, json: async () => answer }; } });
for (const f of ["words.js", "pane.js", "page.js"]) vm.runInContext(fs.readFileSync(path.join(PAGE, f), "utf8"), ctx, { filename: f });
const run = (code) => vm.runInContext(code, ctx), text = () => document.getElementById("app").textContent, buttons = () => document.getElementById("app").querySelectorAll("button");
const has = (...xs) => xs.forEach((x) => assert(text().includes(x), `the page does not say: ${x}\n${text()}`)), hasNot = (...xs) => xs.forEach((x) => assert(!text().includes(x), `the page says: ${x}`));
const button = (label) => { const b = buttons().find((x) => x.textContent === label); assert(b, `no button ${label}, there are: ${buttons().map((x) => x.textContent).join(" | ")}`); return b; };
const press = async (label) => { button(label).on.click({}); await new Promise((ok) => setTimeout(ok, 15)); };
const show = (state) => { ctx.STATE = JSON.parse(JSON.stringify(state)); run(`gone = false; record = 1; sent = []; mode = target = aside = editing = picked = removing = notice = null; phase = ""; memo = {}; S = STATE; speak("${state.language}"); draw();`); posts.length = 0; };
const field = () => document.getElementById("answer");

const topic = (id, more) => ({ id, question: `Question ${id}?`, decides: `what ${id} decides`, looked: [{ where: "docs/goal.md", found: "nothing" }], assumption: null, state: "open", missing: "", last: id === "LAST", ...more });
const card = { id: "C1", v: 1, sha: "s1", topic: "T1", type: "decision", strength: "must", basis: "opinion", quotes: ["Only TLS 1.3."], verdict: null, statement: "Only TLS 1.3.", share: "words" };
const S = { record: 1, role: "expert", phase: "talk", working: false, language: "en", field: "TLS", who: "expert", person: "TLS engineer", project: "Crypto module", why: "Why.", purpose: "decide", minutes: 25, used: 1, ready: true, current: "A2", error: null, over: null, waiting: 0,
  topics: [topic("T1", { state: "settled", assumption: "TLS 1.3 only", missing: "the ciphers" }), topic("T2"), { ...topic("LAST"), decides: "", looked: [] }],
  log: [{ id: "A1", say: "First?", about: "T1", from: "interviewer" }, { id: "P1", kind: "text", text: "Only TLS 1.3.", answers: "A1", from: "person" }, { id: "A2", say: "Second?", about: "T2", from: "interviewer" }],
  cards: [card], gone: [], files: [], saved: false, until: 1800000000, n: 5, summary: { what: "A module.", for_whom: "", where: "On a server.", known: "Nothing yet." }, asks: { name: "", contact: "" }, forgotten: false };

(async () => {
  // before the start: who asks, what is kept, what the project is
  const before = { ...S, phase: "before", log: [], cards: [] };
  show(before);
  has("The person who sent you this link runs this project. Ask them if you want to know more.", "until they delete it", "public if the project is", "stays in the history of the files", "Leave out names that point to you or your employer", "Keep the message with your link",
    "A module.", "For whomnot known", "Written by the AI team");
  show({ ...before, asks: { name: "Kim", contact: "kim@example.org" } }); has("Kim runs this project", "kim@example.org"); hasNot("The person who sent you");
  await press("I am not the right person"); has("Only the owner reads this note");
  run(`end("nolink")`); has("Please open the original link from your message.");
  run(`end("damaged")`); has("damaged");

  // the talk
  show(S);
  has("you said: no exceptions", "has an answer, not known: the ciphers", "The whole approach is wrong"); hasNot("must be followed", "Not said by me", "The plan is wrong");
  assert.equal(document.getElementById("both") && root.querySelector("button.both").textContent, "Topics: 1 of 3 with a result. Cards: 1");
  assert(!root.all().some((x) => x.attrs.title), "a meaning stands only in a hover title");
  show({ ...S, topics: S.topics.map((t) => t.last ? t : { ...t, state: "settled" }), current: "A3", log: [...S.log, { id: "A3", say: "What did we not ask?", about: "LAST", from: "interviewer" }] });
  has("Last question"); assert.equal(root.querySelector("button.both").textContent, "Topics: 2 of 3 with a result. Cards: 1");
  assert.equal(buttons().filter((b) => b.textContent === "Check the cards and finish").length, 1, "the talk looks finished while the last question waits");

  // why do you ask: what was looked up and what is assumed, but not before the own view
  const why = (about) => ({ ...S, log: [...S.log, { from: "host", kind: "why", about }] });
  show(why("T1")); has("This decides: what T1 decides", "docs/goal.md (nothing)", "The team's guess: TLS 1.3 only");
  show(why("T2")); has("You see it after your own answer."); hasNot("The team's guess:");

  // another answer with text in the field asks once
  for (const [label, kind] of [["Skip", "skip"], ["I do not know", "unknown"]]) {
    show(S); field().value = "a draft";
    await press(label); assert.equal(posts.length, 0, "text was sent by surprise"); has("There is text in the field");
    await press(`Send only “${label}”`); assert.deepEqual([posts[0][1].kind, posts[0][1].text, field().value], [kind, "", "a draft"]);
    show(S); field().value = "a draft";
    await press(label); await press(`Send “${label}” with the text`); assert.deepEqual([posts[0][1].kind, posts[0][1].text, field().value], [kind, "a draft", ""]);
    show(S); field().value = ""; await press(label); assert.equal(posts[0][1].kind, kind);
  }

  // correct an own answer. What was being written waits
  show(S); field().value = "a draft";
  await press("Correct this"); assert.equal(field().value, "Only TLS 1.3."); has("Your old answer then no longer counts");
  await press("Cancel"); assert.equal(field().value, "a draft");
  await press("Correct this"); field().value = "TLS 1.2 too."; await press("Send the correction").catch(() => {});
  if (!posts.length) { root.querySelector("form.reply").on.submit({ preventDefault() {} }); await new Promise((ok) => setTimeout(ok, 15)); }
  assert.deepEqual([posts[0][1].kind, posts[0][1].corrects, posts[0][1].text, field().value], ["correct", "P1", "TLS 1.2 too.", "a draft"]);
  show({ ...S, log: S.log.map((m) => m.id === "P1" ? { ...m, corrected: true } : m) }); has("corrected later"); assert(!buttons().some((b) => b.textContent === "Correct this"));

  // remove a card: a reason, and the way back
  for (const phase of ["talk", "check"]) for (const [label, verdict] of [["I did not say this", "not_said"], ["I said it, but it is wrong", "wrong"]]) {
    show({ ...S, phase }); await press("Remove this card"); assert.equal(posts.length, 0); await press(label);
    assert.deepEqual(posts[0], ["verdict", { card: "C1", sha: "s1", verdict }]);
    show({ ...S, phase, cards: [], gone: [{ id: "C1", sha: "s1", statement: "Only TLS 1.3.", removed: verdict }] }); has("C1 is removed."); await press("Undo"); assert.equal(posts[0][1].verdict, "back");
  }

  // change a card: kind, strength, basis and what goes to the team
  show({ ...S, phase: "check" }); await press("Change");
  const pick = (k) => root.querySelectorAll("select").find((x) => x.dataset.k === k);
  for (const k of ["type", "strength", "basis", "share"]) assert(pick(k), `no choice for ${k}`);
  root.querySelectorAll("textarea").forEach((x) => { x.value = x.dataset.k === "statement" ? "Only 1.3." : ""; });
  Object.assign(pick("type"), { value: "warning" }); Object.assign(pick("strength"), { value: "note" }); Object.assign(pick("basis"), { value: "experience" }); Object.assign(pick("share"), { value: "statement" });
  root.querySelector("form.edit").on.submit({ preventDefault() {} }); await new Promise((ok) => setTimeout(ok, 15));
  assert.deepEqual(posts[0][1].new, { statement: "Only 1.3.", type: "warning", strength: "note", basis: "experience", share: "statement", reason: "", holds_for: "", not_for: "", otherwise_when: "" });
  show({ ...S, phase: "check", cards: [{ ...card, share: "statement" }] }); has("Your exact words stay in the private talk.");

  // code stands in a box of its own, and its marks nowhere
  const code = "See\n```python\nx = 1\n```\nand ```\ny = 2";
  show({ ...S, log: [...S.log.slice(0, 1), { ...S.log[1], text: code }, { ...S.log[2], say: code }], cards: [{ ...card, statement: code, quotes: [code], asked: code }], gone: [{ id: "C2", sha: "x", statement: code, removed: "wrong" }] });
  hasNot("```"); assert(root.querySelectorAll("pre").length >= 6);
  show({ ...S, phase: "check", cards: [{ ...card, statement: code }] }); hasNot("```");
  assert.match(fs.readFileSync(path.join(PAGE, "page.css"), "utf8"), /\npre\{white-space:pre;[^}]*overflow:auto/);

  // the pane: Markdown as nodes. What looks like HTML stays text, and every block knows its lines
  const box = new El("div"), md = (t) => { ctx.MD = t; box.replaceChildren(run("markdown(MD)")); return box; }, at = (e) => [e.attrs["data-from"], e.attrs["data-to"]].join("-"), all = (tag) => box.querySelectorAll(tag);
  md("# Title\n\nA **bold** and *soft* `a|b` word_with_marks.\nSecond line, see [the RFC](https://example.org/x).\n\n<script>alert(1)</script>\n<img src=x onerror=alert(1)>\n\n- one\n  - deep\n- two\n\n1. first\n\n| A | B |\n|:--|--:|\n| `x` | 1 \\| 2 |\n| <b>y</b> | |\n\n> quoted\n> twice\n\n```js\nlet a = 1;\n\n<i>b</i>\n```\nlast");
  assert.deepEqual([all("h3").map(at), all("p").map(at), all("li").map(at), all("tr").map(at), all("blockquote").map(at), all("pre").map(at), all("span.l").map(at)],
    [["1-1"], ["3-4", "6-7", "9-9", "10-10", "11-11", "13-13", "20-21", "28-28"], ["9-10", "10-10", "11-11", "13-13"], ["15-15", "17-17", "18-18"], ["20-21"], ["23-27"], ["24-24", "25-25", "26-26"]]);
  for (const x of ["<script>alert(1)</script>", "<img src=x onerror=alert(1)>", "<b>y</b>", "<i>b</i>", "the RFC (https://example.org/x)", "1 | 2", "word_with_marks"]) assert(box.textContent.includes(x), `lost: ${x}`);
  for (const x of ["script", "img", "b", "i", "a", "iframe"]) assert.equal(all(x).length, 0, `the file made a <${x}>`);
  assert.deepEqual([all("strong")[0].textContent, all("em")[0].textContent, all("code")[0].textContent, all("td.r").length], ["bold", "soft", "a|b", 2]);
  const marked = (t, a, b) => { md(t); ctx.BOX = box; ctx.A = a; ctx.B = b; run("mark(BOX, A, B)"); return box.all().filter((e) => e.attrs["aria-current"]).map((e) => `${e.tag} ${at(e)}`); };
  const doc = "# T\n\n| A | B |\n|--|--|\n| 1 | 2 |\n| 3 | 4 |\n\n- a\n- b\n\n```\nx\ny\n```";
  assert.deepEqual([marked(doc, 3, 6), marked(doc, 5, 5), marked(doc, 9, 12), marked(doc, 1, 1)], [["div 3-6"], ["tr 5-5"], ["li 9-9", "span 12-12"], ["h3 1-1"]]);
  for (const bad of ["", "```", "|", "- ", ">", "[](", "**", "- - -\n- a\n    - b\n        - c", ">".repeat(5000), "- ".repeat(5000), "`".repeat(20000), "[".repeat(20000), "*a ".repeat(9000), "- a\n" + "\n".repeat(30000), "|" + "-".repeat(30000) + "x"]) { const t = Date.now(); md(`${bad}\n${bad}`); assert(Date.now() - t < 3000, `slow: ${bad.slice(0, 9)}`); }
  // a diff: added and removed lines are elements of their own and keep their sign. A line that only looks like one is none
  ctx.MD = "--- a/x\n+++ b/x\n@@ -1,3 +1,3 @@\n same\n--- old\n-gone\n+++ new\n+here\n--- a/y"; box.replaceChildren(run("lines(MD, true)"));
  assert.deepEqual([all("del.l").map((e) => e.textContent), all("ins.l").map((e) => e.textContent), all("div.meta").length, all("ins.l")[0].attrs["data-n"]], [["--- old", "-gone"], ["+++ new", "+here"], 4, 7]);

  // what the interviewer shows opens beside the talk, at its place. The focus stays where the person writes
  const settle = () => new Promise((ok) => setTimeout(ok, 15)), pane = () => document.getElementById("pane"), full = document.getElementById("full"), inPane = (label) => { const b = [...pane().querySelectorAll("button")].find((x) => x.textContent === label); assert(b, `no ${label} in the pane`); return b; };
  const fresh = () => { run(`Object.assign(P, { open: false, view: "list", seen: null, place: null, go: false, from: null, picked: null }); docs.clear();`); document.body.dataset.pane = ""; for (const k of Object.keys(kept)) delete kept[k]; asked.length = 0; };
  const files = [{ name: "docs/plan.md", kind: "markdown" }, { name: "docs/a.svg", kind: "image" }, { name: "x.bin", kind: "text" }, { name: "src/plan.md", kind: "markdown" }];
  Object.assign(served, { 0: "# Plan\n\nFirst.\n\nSecond.\n", 2: { status: 415, why: "binary" }, 3: "Other." });
  const F = { ...S, files }, shows = (id, show) => ({ ...F, current: id, log: [...S.log, { id, say: "Look. Right?", about: "T2", from: "interviewer", show }] });
  const next = (state) => { ctx.STATE = JSON.parse(JSON.stringify(state)); run("S = STATE; draw();"); };
  ctx.innerWidth = 1400; fresh(); show(F); assert.notEqual(document.body.dataset.pane, "open"); assert.equal(asked.length, 0, "a file was loaded that nobody opened");
  field().focus(); field().value = "a draft";
  next(shows("A3", { file: "docs/plan.md", from: 5, to: 5 })); await settle();
  assert.deepEqual([document.body.dataset.pane, document.activeElement === field(), field().value], ["open", true, "a draft"]);
  assert.equal(pane().querySelector('p[aria-current="true"]').textContent, "Second."); has("Marked: line 5", "Show: docs/plan.md, line 5");
  await press("Close"); assert.notEqual(document.body.dataset.pane, "open");
  next({ ...shows("A3", { file: "docs/plan.md", from: 5, to: 5 }), used: 2 }); assert.notEqual(document.body.dataset.pane, "open", "a closed pane opened by itself");
  const again = () => { run(`Object.assign(P, { open: false, view: "list", seen: null, place: null })`); document.body.dataset.pane = ""; };   // the page is loaded anew
  again(); show(shows("A3", { file: "docs/plan.md", from: 5, to: 5 })); assert.notEqual(document.body.dataset.pane, "open", "a closed pane opened after a reload");
  again(); run(`store.set(key("closed"), "")`); show({ ...shows("A3", { file: "docs/plan.md", from: 5, to: 5 }), current: "A2" }); assert.notEqual(document.body.dataset.pane, "open", "an old place opened after a reload");
  show(shows("A3", { file: "docs/plan.md", from: 5, to: 5 })); field().value = "a draft";
  await press("Show: docs/plan.md, line 5"); assert.equal(document.body.dataset.pane, "open"); assert.equal(document.activeElement.id, "doc", "the person opened it: the focus goes there");
  await press("Files: 4"); has("The page does not record what you open."); inPane("x.bin").on.click({}); await settle(); has("This file is no text and no picture that the page can show.", "Shown in the talk: docs/plan.md, line 5");
  await press("Back to the shown place"); assert.equal(pane().querySelector('p[aria-current="true"]').textContent, "Second.");
  next(shows("A4", { file: "docs/a.svg", from: null, to: null })); await settle(); has("Show: a.svg"); assert.equal(pane().querySelector("img").attrs.src, "/api/1/file/1");
  assert.equal(asked.filter((n) => n === 1).length, 0, "an image is loaded by the browser as an image"); assert.equal(posts.length, 0, "the page told the server what was read");

  // a quote: normal text in the field, with the sign by which the server knows it
  await press("Files: 4"); inPane("docs/plan.md").on.click({}); await settle();
  assert.equal(inPane("Quote in my answer").attrs.disabled, "");
  const ps = pane().querySelectorAll("p").filter((x) => x.attrs["data-from"]); pane().querySelectorAll("p").forEach((x) => { x.nodeType = 1; x.closest = () => x; });
  ctx.picked = { isCollapsed: false, toString: () => "First.\n\nSecond.", anchorNode: ps[1], focusNode: ps[0], removeAllRanges() {} };
  run("P.picked = selected(); foot();"); inPane("Quote in my answer").on.click({});
  assert.equal(field().value, "a draft\n\n> docs/plan.md, lines 3 to 5:\n> First.\n> Second.\n\n"); assert.equal(document.activeElement, field()); assert.equal(posts.length, 0);
  ctx.picked = { ...ctx.picked, anchorNode: field() }; assert.equal(run("selected()"), null, "text outside the pane was taken");
  show({ ...F, log: [{ ...S.log[0] }, { ...S.log[1], text: "Mine.\n> docs/plan.md, line 3:\n> First." }, S.log[2]] }); assert.equal(root.querySelector("li.person").querySelector("blockquote").textContent, "docs/plan.md, line 3:\nFirst.");

  // who looks on sees the same place and can quote nothing. On a phone the pane covers the question, so only the person opens it
  fresh(); show({ ...shows("A3", { file: "docs/plan.md", from: 5, to: 5 }), role: "owner" }); await settle(); assert.equal(document.body.dataset.pane, "open"); has("Marked: line 5"); hasNot("Quote in my answer");
  ctx.innerWidth = 390; fresh(); show(shows("A3", { file: "docs/plan.md", from: 5, to: 5 })); await settle(); assert(!full.open, "the pane covers the question"); field().value = "a draft";
  await press("Show: docs/plan.md, line 5"); assert(full.open && full.contains(pane())); inPane("Back to the question").on.click({}); assert(!full.open); assert.equal(field().value, "a draft"); assert(document.getElementById("app").contains(pane()));
  await press("Show: docs/plan.md, line 5"); run(`end("nolink")`); assert(!full.open, "the pane covers what the page says");
  ctx.innerWidth = 1000; fresh();

  // afterwards
  const after = { ...S, phase: "after", saved: true, results: [{ ...card, id: "EC-01", quotes: [], words_private: true, use: [] }] };
  show(after); has("Your exact words stay in the private talk.", "Download the talk"); show({ ...after, forgotten: true }); has("The owner has deleted the talk"); hasNot("Download the talk");
  await press("Take this card back"); has("It stays in the history of the project's files");

  // German
  show({ ...before, language: "de" }); has("Es antwortet Ihnen kein Mensch", "ist für das Ergebnis verantwortlich", "Das entscheidet über: what T1 decides");
  show({ ...S, language: "de" }); has("Interviewer, KI", "Karte entfernen"); run(`end("nolink")`); has("Dieser Link funktioniert nicht");
  console.log("ok"); process.exit(0);
})().catch((e) => { console.error(e.stack || e); process.exit(1); });
