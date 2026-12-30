// The page of an expert interview. The server holds the whole state; this file draws it and sends what the person does. Every text of the
// person, the agent or a file enters the page as text, never as HTML.
"use strict";
const $ = (id) => document.getElementById(id), app = $("app"), net = $("net"), sheet = $("sheet");
let S = null, W = WORDS.en, lang = null, record = null, lost = false, gone = false, mode = null, editing = null, picked = null, notice = null, sending = false, memo = {}, phase = "", flash = "", ending = null, sent = [], target = null, aside = null, removing = null, arrived = () => {};

// ---- small helpers ----
function h(tag, attrs, ...kids) {
  const [name, ...cls] = tag.split("."), e = document.createElement(name);
  if (cls.length) e.className = cls.join(" ");
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...kids.flat(9).filter((x) => x !== null && x !== undefined && x !== false));
  return e;
}
const btn = (text, onclick, cls = "", attrs = {}) => h("button" + cls, { type: "button", onclick, ...attrs }, text);
const store = (() => {   // a private window may refuse storage: then this page remembers as long as it is open
  const m = new Map();
  return { get: (k) => { try { return localStorage.getItem(k) ?? m.get(k) ?? null; } catch { return m.get(k) ?? null; } },
    set: (k, v) => { if (v) m.set(k, v); else m.delete(k); try { if (v) localStorage.setItem(k, v); else localStorage.removeItem(k); } catch { /* kept in m */ } } };
})();
const key = (what) => `interview:${record}:${what}`;
const queue = () => { try { return JSON.parse(store.get(key("out")) || "[]"); } catch { return []; } };
function rich(text) {   // `code` and ``` blocks, nothing else
  return text.split(/```(?:[\w+-]*\n)?([\s\S]*?)(?:```|$)/).flatMap((part, i) => i % 2 ? h("pre", { tabindex: 0 }, part.replace(/\n$/, "")) : part.replace(i ? /^\n+/ : "", "").split(/`([^`\n]+)`/).map((x, j) => j % 2 ? h("code", {}, x) : x));
}
function spoken(text) {   // lines that begin with "> " are copied from a file: they stand apart from the person's own words
  return text.includes("```") ? rich(text) : text.split(/((?:^[ \t]*>(?: [^\n]*)?(?:\n|$))+)/m).map((p, i) => i % 2 ? h("blockquote", {}, p.replace(/^[ \t]*> ?/gm, "").trimEnd()) : p.trim() ? rich(p.replace(/^\n+|\n+$/g, "")) : null);
}
const bare = (text) => text.replace(/```[\w+-]*\n?/g, "");   // in one line there is no room for a code box
const day = (t) => t ? new Date(t * 1000).toLocaleDateString(lang === "de" ? "de-DE" : "en-GB", { day: "numeric", month: "long" }) : "";
function part(name, data, make) {   // redraw a part only when its data changed: nothing jumps, a text under the cursor stays
  const k = JSON.stringify([lang, data]), box = document.querySelector(`[data-part="${name}"]`);
  if (!box || memo[name] === k) return;
  memo[name] = k;
  const had = box.contains(document.activeElement) ? document.activeElement.dataset.k : null;
  box.replaceChildren(...[make()].flat(9).filter(Boolean));
  if (had) box.querySelector(`[data-k="${had}"]`)?.focus({ preventScroll: true });
}
const slot = (name, tag = "div", attrs = {}) => h(tag, { "data-part": name, ...attrs });

// ---- the server ----
async function call(path, body) {
  const stop = new AbortController(), t = setTimeout(() => stop.abort(), 35000);
  try {
    const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Interview": "1" }, body: JSON.stringify(body), signal: stop.signal } : { signal: stop.signal });
    return { code: r.status, ...(await r.json()) };
  } finally { clearTimeout(t); }
}
const isLost = (yes) => { if (lost !== yes) { lost = yes; draw(); } };
async function act(what, body) {   // an action that is not a message: it needs the connection now
  if (sending) return null;
  sending = true;
  ending = { decline: "declined", stop: "stopped", finish: body?.cards?.length ? null : "nocardend" }[what] || null;   // these end the link too
  try {
    const r = await call(`/api/${record}/${what}`, body || {});
    if (r.code === 200) { if (ending) { forget(); end(ending); } else await Promise.race([new Promise((ok) => { arrived = ok; }), new Promise((ok) => setTimeout(ok, 3000))]); return true; }   // the page goes on when it shows the effect
    ending = null;
    if (r.code === 401) { end("nolink"); return null; }
    say(r); return r;
  } catch { ending = null; isLost(true); return null; } finally { sending = false; }
}
const forget = () => { store.set(key("draft"), ""); store.set(key("out"), ""); };
function say(r) {
  const n = r.why === "too_long" ? W.too_long(r.most) : W[{ card_changed: "card_changed", working: "working", empty: "empty", rate: "rate", full: "full", not_yours: "not_yours" }[r.why] || "failed"];
  notice = r.why === "secret" ? { secret: r } : { text: n };
  draw();
}
let flushing = false;
async function flush() {   // messages leave in order, each until the server says that it is saved. The same id twice is one message
  if (flushing) return;
  flushing = true;
  try {
    for (let q = queue(); q.length; q = queue()) {
      const m = q[0], r = await call(`/api/${record}/say`, m);
      if (r.code === 429) { await new Promise((ok) => setTimeout(ok, 4000)); continue; }
      store.set(key("out"), JSON.stringify(queue().slice(1)));
      if (r.code === 200 && r.n > S.n && m.kind !== "language") sent.push({ ...m, n: r.n });
      if (r.code === 401) return end("nolink");
      if (r.code !== 200) {   // the words go back into the field, nothing is lost
        const a = $("answer"), text = [m.text, a?.value].filter(Boolean).join("\n\n");
        if (a) { a.value = text; grow(a); }
        store.set(key("draft"), text);
        mode = ["wrong", "plan", "correct"].includes(m.kind) ? m.kind : null; target = m.corrects || null;
        say(r); if (r.why === "secret") notice.kind = m.kind;
        a?.focus();
        draw(); return;
      }
    }
  } catch { isLost(true); } finally { flushing = false; draw(); }
}
async function listen() {
  for (let wait = 1000; !gone;) {
    try {
      const r = await call(`/api/${record}/state?v=${S?.v || ""}`);
      if (r.code === 401) return end("nolink");
      if (r.why === "damaged") return end("damaged");
      if (r.code !== 200) throw new Error("state");
      wait = 1000; const back = lost; lost = false; S = r; sent = sent.filter((m) => m.n > S.n);
      if (!lang) speak(store.get(key("lang")) || S.language);
      if (phase.startsWith("before") && S.phase !== "before" && lang !== S.language) { const was = phase; speak(S.language); phase = was; }
      draw();
      arrived();
      if (back || queue().length) flush();
    } catch { isLost(true); await new Promise((ok) => setTimeout(ok, wait)); wait = Math.min(wait * 1.7, 10000); }
  }
}
function end(what) { what = ending || what; gone = true; S = null; if (full.open) full.close(); phase = ""; plain(W[what], W[what + "text"]); }

// ---- parts that every state has ----
function speak(l) {
  lang = WORDS[l] ? l : "en"; W = WORDS[lang]; memo = {}; phase = ""; document.documentElement.lang = lang;
  $("lang").textContent = W.other; $("lang").lang = lang === "de" ? "en" : "de"; $("theme").textContent = W.theme; $("what").textContent = W.what; $("sheet-x").textContent = W.close; $("sheet-h").textContent = W.sheet; document.title = `${W.what} · Vegapunk`;
}
const plain = (head, text, ...more) => { app.className = "plain"; app.replaceChildren(h("h1", {}, head), h("p", {}, text), ...more); $("when").textContent = ""; net.textContent = ""; };
const SIGNS = { open: "M8 2a6 6 0 1 0 .01 0", settled: "M3 8.5l3.2 3.2L13 5", unknown: "M8 2a6 6 0 1 0 .01 0M5 8h6", referred: "M2.5 8h10M9 4.5L12.5 8 9 11.5" };
function sign(name) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), p = document.createElementNS(NS, "path");
  s.setAttribute("viewBox", "0 0 16 16"); s.setAttribute("aria-hidden", "true"); s.setAttribute("class", "sign"); p.setAttribute("d", SIGNS[name]); s.append(p); return s;
}
const answered = () => S.topics.filter((t) => t.state !== "open").length;
const nowTopic = () => S.log.findLast((m) => m.id === S.current)?.about;
const judged = () => S.cards.filter((c) => c.verdict === "right");

function topics() {
  const now = S.phase === "talk" && !S.working && answered() < S.topics.length ? nowTopic() : null;
  return [h("h2", {}, W.topics), h("ol.topics", {}, S.topics.map((t) => h("li" + (t.id === now ? ".now" : "") + "." + t.state, { "aria-current": t.id === now ? "step" : null }, sign(t.state), h("div", {}, h("p", {}, t.question), h("p.st", {}, t.id === now ? W.now : t.missing ? W.partly(t.missing) : W[t.state])))))];
}
function timing() {
  if (S.role === "owner") return null;
  return [h("p.st", {}, W.time(S.used, S.minutes)), h("p.row", {}, btn(W.less, () => act("time", { minutes: Math.max(5, S.minutes - 5) }), ".ln", { "data-k": "less", disabled: S.minutes <= 5 }), btn(W.more, () => act("time", { minutes: Math.min(240, S.minutes + 5) }), ".ln", { "data-k": "more" }))];
}
const firm = (s) => W[s === "note" ? "noted" : s];
const FACTS = ["reason", "holds_for", "not_for", "otherwise_when", "referral"];
function card(c, foot, big) {
  const t = S.topics.find((x) => x.id === c.topic);
  return h("article.card" + (big ? ".big" : "") + (c.verdict === "right" ? ".good" : ""), { "aria-label": `${W["t_" + c.type]} ${c.id}` },
    h("header", {}, h("b", {}, c.id), h("span", {}, W["t_" + c.type]), c.type === "open" ? null : h("span.firm" + (c.strength === "must" ? ".must" : ""), {}, firm(c.strength))),
    h("div.in", {}, big && t ? h("p.of", {}, t.question) : null, h("p.stm", {}, rich(c.statement)),
      FACTS.some((k) => c[k]) ? h("dl", {}, FACTS.filter((k) => c[k]).map((k) => h("div", {}, h("dt", {}, W[k]), h("dd", {}, rich(c[k]))))) : null,
      c.quotes.length ? h("figure", {}, h("figcaption", {}, W.said, c.type === "open" ? "" : ` (${W["b_" + c.basis]})`), c.asked ? h("p.asked", {}, `${W.askedq}: ${bare(c.asked)}`) : null, c.quotes.map((q) => h("blockquote", {}, rich(q)))) : null,
      c.share === "statement" || c.words_private ? h("p.st", {}, W.private) : null),
    foot ? h("footer", {}, foot) : null);
}
function editor(c) {
  const f = {}, area = (k, rows) => h("label", {}, k === "statement" ? W.statement : W[k], f[k] = h("textarea", { rows, value: c[k] || "", "data-k": k }));
  const pick = (k, values, now, name) => h("label", {}, W[k], f[k] = h("select", { "data-k": k }, values.map((v) => h("option", { value: v, selected: v === now }, name(v)))));
  const send = async (sure) => {
    const r = await act("edit", { card: c.id, sha: c.sha, sure, new: Object.fromEntries(Object.entries(f).map(([k, e]) => [k, e.value])) });
    if (r === true) { editing = null; picked = c.id; flash = W.changed; notice = null; memo = {}; draw(); }
    else if (r?.why === "secret") { box.replaceChildren(secret(r, () => { f[r.field].value = r.clean; box.replaceChildren(); notice = null; f[r.field].focus(); }, () => send(true))); notice = null; box.querySelector("button").focus(); }
    else if (r) { box.replaceChildren(h("p", {}, notice?.text)); notice = null; }
  };
  const box = h("div.warn-in", { role: "alert" }), form = h("form.edit", { onsubmit: (e) => { e.preventDefault(); send(false); }, onkeydown: (e) => { if (e.key === "Escape") shut(); } },
    area("statement", 3), h("div.kinds", {}, pick("type", ["decision", "warning", "idea", "objection", "open"], c.type === "open" ? "decision" : c.type, (v) => W["t_" + v]), pick("strength", ["must", "should", "note"], c.strength, (v) => v === "must" ? W.s_must : firm(v)),
      pick("basis", ["experience", "practice", "opinion", "document"], c.basis, (v) => W["b_" + v]), pick("share", ["words", "statement"], c.share || "words", (v) => W["share_" + v])),
    area("reason", 2), area("holds_for", 2), area("not_for", 2), area("otherwise_when", 2), box, h("p.row", {}, h("button.go", { type: "submit" }, W.save), btn(W.back, () => shut())));
  const shut = () => { editing = null; memo = {}; draw(); app.querySelector(".card button")?.focus(); };
  return form;
}
const secret = (r, out, no) => [h("p", {}, W.secret(r.kinds.map((k) => W.kinds[k] || k).join(", "))), h("p.row", {}, btn(W.takeout, out, ".go"), btn(W.nosecret, no))];
const open = (id) => { editing = id; memo = {}; draw(); app.querySelector(".edit textarea")?.focus(); };
const judge = (c, what) => act("verdict", { card: c.id, sha: c.sha, verdict: what });
// to remove a card needs a reason, because it decides what the interviewer does next. It can be undone
const ask = (id) => { removing = id; draw(); app.querySelector(`[data-k="${id ? "r_not_said" : "right"}"]`)?.focus(); };
const why = (c, done) => [h("p.why", {}, `${W.remove}. ${W.whyremove}`), ["not_said", "wrong"].map((k) => btn(W["r_" + k], async () => { if (await judge(c, k) === true) { removing = null; done?.(); draw(); } }, "", { "data-k": "r_" + k })), btn(W.back, () => ask(null), ".ln")];
const removed = () => S.gone.map((c) => h("p.gone", {}, h("span", {}, W.removed(c.id), " ", h("s", {}, bare(c.statement))), S.role === "owner" ? null : btn(W.restore, () => judge(c, "back"), ".ln", { "data-k": "b" + c.id })));

// ---- before the start ----
function before() {
  const own = S.who === "owner", ms = [...new Set([10, 15, 25, 40, 60, S.minutes])].sort((a, b) => a - b);
  let minutes = S.minutes, asked = false;
  const form = () => { asked = true; panel(); $("field").focus(); };
  const box = h("section.ask1", { "aria-labelledby": "bh" });
  const panel = () => box.replaceChildren(...(asked ? (() => {
    const err = h("div.warn-in", { role: "alert" });
    return [h("h2", { id: "bh" }, W.wrongperson), h("form", { onsubmit: async (e) => { e.preventDefault(); const r = await act("decline", { field: $("field").value, note: $("note").value }); if (r && r !== true) { err.replaceChildren(h("p", {}, r.why === "secret" ? W.secret(r.kinds.map((k) => W.kinds[k] || k).join(", ")) : notice?.text)); notice = null; } } },
      h("label", {}, W.needed, h("input", { id: "field", maxlength: 200, autocomplete: "off" })), h("label", {}, W.note, h("textarea", { id: "note", rows: 3, maxlength: 1000 })), err, h("p.row", {}, h("button.go", { type: "submit" }, W.sendclose), btn(W.back, () => { asked = false; panel(); box.querySelector(".go").focus(); })))];
  })() : [h("h2", { id: "bh" }, W.before), h("dl.facts", {}, (own ? W.ownfacts : W.facts(day(S.until), S.person)).map(([a, b]) => h("div", {}, h("dt", {}, a), h("dd", {}, b)))),
    h("label.time", {}, W.have, h("select", { id: "minutes", onchange: (e) => { minutes = +e.target.value; } }, ms.map((m) => h("option", { value: m, selected: m === minutes }, `${m} ${W.minutes}`)))),
    h("p.row", {}, btn(W.start, () => act("accept", { minutes, language: lang }), ".go.main"), own ? null : btn(W.wrongperson, form)), h("p.st", {}, W.agree), slot("ready", "p", { class: "st", role: "status" })]));
  panel();
  app.className = "before";
  const qs = S.topics.filter((t) => !t.last);
  app.replaceChildren(h("div.lead", {}, h("h1", {}, W.title(S.project, qs.length, S.field)), S.why ? h("p.big1", {}, S.why) : null, own ? null : h("p", {}, W.who(S.asks.name, S.asks.contact)), h("p", {}, W.maker)),
    slot("about", "section", { class: "about" }),
    h("section.qs", {}, h("h2", {}, W.questions), h("ol", {}, qs.map((t) => h("li", {}, h("p.q", {}, t.question), t.decides ? h("p.dec", {}, h("span", {}, W.decides + " "), t.decides) : null,
      t.looked.length ? h("details", {}, h("summary", {}, W.looked), h("ul", {}, t.looked.map((l) => h("li", {}, h("b", {}, l.where), ": ", l.found)))) : null))), h("p.dec", {}, W.last)),
    h("section.way", {}, h("h2", {}, W.way), h("ol", {}, W.steps.map(([a, b]) => h("li", {}, h("b", {}, a), h("span", {}, b))))),
    S.role === "owner" ? slot("brief", "section", { class: "ask1" }) : box);
}

function about() {
  const a = S.summary;
  part("about", a, () => a ? [h("h2", {}, W.about), h("dl", {}, ["what", "for_whom", "where", "known"].map((k) => h("div", {}, h("dt", {}, W["a_" + k]), h("dd" + (a[k] ? "" : ".st"), {}, a[k] || W.notknown)))), h("p.st", {}, W.byteam)] : null);
}

// ---- the talk ----
const CONTROLS = ["why", "unclear", "unknown", "skip", "wrong", "plan"];
function talk() {
  app.className = "talk"; const look = S.role === "owner";
  app.replaceChildren(slot("topics", "nav", { class: "rail", "aria-label": W.topics }),
    h("div.mid", {}, h("div.tools", {}, h("h2", {}, W.thetalk), h("button.both", { type: "button", id: "both", onclick: openSheet }), h("button.files", { type: "button", id: "files", onclick: openFiles })), h("section.past", { id: "past", tabindex: 0, "aria-label": W.earlier }, slot("past", "ol")),
      slot("ask", "section", { class: "ask", "aria-live": "polite", "aria-atomic": "true" }), look ? slot("brief", "section", { class: "brief" }) : answerBox()),
    h("aside.side", { "aria-label": W.cards }, slot("time", "div", { class: "timing" }), slot("cards"), look ? null : slot("tocheck", "div", { class: "tocheck" })), paneBox());
  const b = $("past"); stick = true; keep.disconnect(); keep.observe(b); let top = 0;
  b.addEventListener("scroll", () => { stick = b.scrollHeight - b.scrollTop - b.clientHeight < 60 || stick && b.scrollTop >= top; top = b.scrollTop; b.classList.toggle("more", top > 0); });
}
function answerBox() {
  const a = h("textarea", { id: "answer", placeholder: innerWidth < 700 ? null : W.keys, rows: 2, value: store.get(key("draft")) || "", oninput: () => { store.set(key("draft"), a.value); grow(a); }, onkeydown: (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(mode || "text"); } } });
  requestAnimationFrame(() => grow(a));
  return h("form.reply", { onsubmit: (e) => { e.preventDefault(); send(mode || "text"); } }, slot("notice", "div", { role: "alert", class: "warn-in" }), slot("label", "label", { for: "answer" }), a, slot("buttons", "div", { class: "row send" }), slot("controls", "div", { class: "controls", role: "group", "aria-label": W.controls }));
}
let stick = true;   // the newest line stays in view when the field or the question gets taller, unless the person has scrolled up
const keep = new ResizeObserver(() => { const b = $("past"); if (b && stick) b.scrollTop = b.scrollHeight; });
const grow = (a) => { a.style.height = "auto"; a.style.height = `${Math.min(a.scrollHeight + 2, innerHeight * .34)}px`; };
const fill = (text) => { const a = $("answer"); a.value = text; store.set(key("draft"), text); grow(a); };
function send(kind, sure, alone) {   // alone: the text in the field stays where it is
  const a = $("answer"), text = alone ? "" : a.value.trim();
  if (!text && ["text", "plan", "correct"].includes(kind)) { notice = { text: W.empty }; draw(); a.focus(); return; }
  if (!S.current) return;
  store.set(key("out"), JSON.stringify([...queue(), { cid: crypto.randomUUID?.() || [...crypto.getRandomValues(new Uint8Array(16))].map((x) => x.toString(16).padStart(2, "0")).join(""), kind, text, answers: S.current, ...(kind === "correct" && { corrects: target }), ...(sure && { sure: true }) }]));
  if (!alone) fill(kind === "correct" && aside || "");
  mode = target = aside = notice = null; draw(); a.focus({ preventScroll: true }); flush();
}
function control(k) {
  if (k === "why") return act("why", { about: nowTopic() });
  if (k === "wrong" || k === "plan") { if (mode === "correct") leaveMode(); mode = k; notice = null; draw(); $("answer").focus(); return; }
  if ($("answer").value.trim()) { notice = { ask: k }; draw(); document.querySelector('[data-k="both"]')?.focus(); return; }   // what is in the field is not sent by surprise
  send(k);
}
function correct(m) {   // the old words stand in the field. What was being written waits aside
  if (mode !== "correct") aside = $("answer").value;
  mode = "correct"; target = m.id; notice = null; stick = false; fill(m.text); draw(); document.querySelector(".fixing")?.scrollIntoView({ block: "nearest" }); $("answer").focus({ preventScroll: true });
}
function leaveMode() { if (mode === "correct") fill(aside || ""); mode = target = aside = null; }
function entry(m) {
  const who = { interviewer: W.ai, person: S.role === "owner" ? S.person : W.you, owner: W.owner, host: W.because }[m.from], kind = m.from === "person" && m.kind !== "text" ? W["k_" + m.kind] : null, text = m.say || m.text;
  const state = m.corrected ? W.corrected : m.state, mine = m.from === "person" && m.id && m.text && !m.corrected && S.role === "expert";
  return h("li." + m.from + (m.corrected ? ".old" : "") + (mode === "correct" && m.id && m.id === target ? ".fixing" : ""), {}, h("p.who", {}, m.from === "interviewer" ? face() : null, h("b", {}, who), state ? h("span", {}, `, ${state}`) : null, mine ? btn(W.c_correct, () => correct(m), ".ln", { "data-k": "c" + m.id }) : null), kind ? h("p.kind", {}, kind) : null,
    m.from === "host" ? reasons(S.topics.find((t) => t.id === m.about)) : text ? h("div.tx", {}, m.from === "person" ? spoken(text) : rich(text)) : null, m.show ? showButton(m) : null);
}
const face = () => document.querySelector(".logo")?.cloneNode(true);   // the interviewer speaks for the factory
const reasons = (t) => h("div.tx", {}, h("p", {}, `${W.decides} ${t.decides}`), t.looked.length ? h("p", {}, `${W.looked}: ${t.looked.map((l) => `${l.where} (${l.found})`).join("; ")}`) : null, h("p", {}, t.assumption === null ? W.guesslater : t.assumption ? `${W.guess}: ${t.assumption}` : ""));
function drawTalk() {
  const out = queue().filter((m) => m.kind !== "language"), busy = S.waiting > 0 || out.length > 0 || sent.length > 0, look = S.role === "owner", cur = S.log.findLast((m) => m.id === S.current), at = S.log.indexOf(cur);
  // the open question is the last message of the interviewer. What came before it, and what was said since, is the talk so far
  const idle = !busy && cur, late = S.log.slice(at + 1).some((m) => m.from === "host");
  const past = S.log.filter((m, i) => !(idle && i === at)).map((m, i, l) => ({ ...m, state: m.from === "owner" && i === l.length - 1 ? W.next : "" }));
  const all = [...past, ...sent.map((m) => ({ ...m, from: "person" })), ...out.map((m) => ({ ...m, from: "person", state: W.sending }))], box = $("past");
  if (late) stick = true;
  part("past", [all, mode === "correct" && target, S.topics.map((t) => t.assumption), S.files], () => all.map(entry));
  const n = cur ? S.topics.findIndex((t) => t.id === cur.about) + 1 : 0, last = cur && S.topics[n - 1]?.last, done = answered() === S.topics.length;
  part("ask", [idle && cur, S.error, busy, out.length, lost, last, done, look, S.ready, S.files], () => {
    if (S.error) return [h("p.lab", {}, W["e_" + S.error] || W.e_other), h("p", {}, W.e_saved), look || S.error === "limit" ? null : h("p.row", {}, btn(W.again, () => act("retry"), ".go", { "data-k": "again" }))];
    if (!idle) return [h("p.lab.calm", {}, out.length ? (lost ? W.unsent : W.beingsent) : cur || busy ? W.reading : W.first), h("p.st", {}, out.length && lost ? W.goon : W.takes), out.length && lost ? null : h("div.work", { "aria-hidden": "true" }, h("i"), h("i"), h("i"))];
    const [, lead, q] = cur.say.includes("```") ? [0, "", cur.say] : cur.say.match(/^(?:([\s\S]*\S)\s*\n\s*\n)?([\s\S]*)$/);   // what explains the question is smaller than the question
    return [h("p.who", {}, face(), h("b", {}, W.ai), done ? null : h("span.lab" + (look ? ".calm" : ""), {}, last ? W.asklast : W.asks(n, S.topics.length), look ? "" : `, ${W.waits}`)), lead ? h("div.tx", {}, rich(lead)) : null, h("div.q", {}, rich(q)), cur.show ? showButton(cur) : null,
      done && !look ? h("p.row", {}, btn(W.tocheck, () => act("closing", { on: true }), ".go", { "data-k": "tocheck2" })) : null];
  });
  document.querySelector(".ask").classList.toggle("open", Boolean(idle && !done && !look || S.error));
  part("topics", [S.topics, S.working, S.current, busy], topics);
  part("cards", [S.cards, S.gone, editing, removing], () => cardList());
  part("time", [S.used, S.minutes, S.used >= S.minutes], () => [timing(), S.used >= S.minutes && !look ? h("p", {}, W.over(S.minutes)) : null]);
  part("tocheck", 0, () => btn(W.tocheck, () => act("closing", { on: true }), "", { "data-k": "tocheck" }));
  if (stick) box.scrollTop = box.scrollHeight;
  $("both").textContent = W.both(answered(), S.topics.length, S.cards.length);
  drawPane();
  if (look) return brief();
  part("notice", notice, () => notice?.secret ? secret(notice.secret, () => { const a = $("answer"); a.value = notice.secret.clean; store.set(key("draft"), a.value); grow(a); notice = null; draw(); a.focus(); }, () => send(notice.kind || "text", true)) : notice?.ask ? [h("p", {}, W.withtext), h("p.row", {}, btn(W.sendboth(W["c_" + notice.ask]), () => send(notice.ask), "", { "data-k": "both" }), btn(W.sendonly(W["c_" + notice.ask]), () => send(notice.ask, false, true)), btn(W.cancel, () => { notice = null; draw(); $("answer").focus(); }, ".ln"))] : notice?.text ? h("p", {}, notice.text) : null);
  part("label", [mode, done], () => h("span", {}, mode ? W["p_" + mode] : done ? W.add : W.answer));
  part("buttons", [mode, !S.current, done], () => [h("button" + (done && !mode ? "" : ".go"), { type: "submit", disabled: !S.current, "data-k": "send" }, mode ? W["s_" + mode] : W.send), mode ? btn(W.cancel, () => { leaveMode(); draw(); $("answer").focus(); }) : null, h("span.st", {}, W.keys)]);
  part("controls", [mode, !S.current || busy, done || !S.topics[n - 1]?.decides], () => CONTROLS.filter((k) => mode !== "correct" && !(done && k !== "plan") && !(k === "why" && (done || !S.topics[n - 1]?.decides))).map((k) => btn(W["c_" + k], () => control(k), "", { "data-k": k, disabled: !S.current || (busy && k !== "plan"), "aria-pressed": k === "wrong" || k === "plan" ? String(mode === k) : null })));
}
const cardList = () => [h("h2", {}, W.cards, S.cards.length ? h("span", {}, ` ${S.cards.length}`) : ""), h("p.st", {}, S.cards.length ? W.drafts : W.nocards), S.cards.map((c) => S.role === "owner" ? card(c) : editing === c.id ? h("article.card", {}, h("header", {}, h("b", {}, c.id)), editor(c)) : card(c, removing === c.id ? why(c) : [btn(W.change, () => { sheet.open && shutSheet(); open(c.id); }, ".ln", { "data-k": "e" + c.id }), btn(W.remove, () => ask(c.id), ".ln", { "data-k": "n" + c.id })])), removed()];
function brief() {
  part("brief", [S.briefing, S.usd, S.faults], () => [h("p.lab.calm", {}, W.look), S.briefing ? [h("h2", {}, W.briefing), h("p.pre", {}, S.briefing)] : null, h("p.st", {}, `${W.cost}: $${S.usd}`), S.faults ? h("p.st", {}, S.faults.join("; ")) : null]);
}

// on a phone the topics and cards are behind one button: the same nodes move into the sheet and back
function openSheet() { $("sheet-in").append(document.querySelector(".rail"), document.querySelector(".side")); sheet.showModal(); }
function shutSheet() { sheet.close(); }
sheet.addEventListener("close", () => { const r = sheet.querySelector(".rail"), s = sheet.querySelector(".side"); if (r && app.className === "talk") { app.prepend(r); app.querySelector(".mid").after(s); } else $("sheet-in").replaceChildren(); $("both")?.focus(); });
$("sheet-x").addEventListener("click", shutSheet);

// ---- the check of the cards ----
function check() { app.className = "check"; app.replaceChildren(slot("one", "section", { class: "one", "aria-live": "polite" }), slot("list", "aside", { class: "side" })); }
function drawCheck() {
  const cs = S.cards, look = S.role === "owner", left = cs.filter((c) => c.verdict !== "right"), i = Math.max(0, cs.findIndex((c) => c.id === picked)), c = picked ? cs[i] : left[0];
  const on = async (what) => {
    if (await act("verdict", { card: c.id, sha: c.sha, verdict: what }) !== true) return;
    picked = null; flash = ""; notice = null; fresh = what !== "undo";
  };
  if (editing && !cs.some((x) => x.id === editing)) editing = null;
  if (!editing) part("one", [cs, picked, S.waiting, flash, notice, S.error, removing], () => {
    const top = S.waiting && !S.error ? h("p.note", {}, W.savedcards) : null, err = notice?.text ? h("p.note.bad", { role: "alert" }, notice.text) : S.error ? h("p.note", {}, W["e_" + S.error] || W.e_other, " ", btn(W.again, () => act("retry"), ".ln")) : null;
    if (!c) return [top, err, h("h1", { tabindex: -1 }, cs.length ? W.alldone : W.nonecards), h("p", {}, cs.length ? W.finishwhat(cs.length) : W.nonetext), look ? null : h("p.row", {}, btn(W.finish, finish, cs.length ? ".go.main" : ""), btn(W.backtalk, () => act("closing", { on: false })))];
    const good = c.verdict === "right";
    return [top, err, h("p.lab" + (good || look ? ".calm" : ""), {}, W.nth(cs.indexOf(c) + 1, cs.length), good ? `, ${W.goodmark.toLowerCase()}` : ""), h("h1", { tabindex: -1 }, W.check), h("p", {}, flash || W.checkhelp),
      card(c, look ? null : removing === c.id ? why(c, () => { picked = null; flash = ""; fresh = true; }) : good ? [btn(W.undo, () => on("undo"), "", { "data-k": "undo" }), btn(W.change, () => open(c.id), "", { "data-k": "ed" })] : [btn(W.right, () => on("right"), ".go", { "data-k": "right" }), btn(W.change, () => open(c.id), "", { "data-k": "ed" }), btn(W.remove, () => ask(c.id), "", { "data-k": "no" })], true)];
  });
  else part("one", [editing], () => { const e = cs.find((x) => x.id === editing); return [h("p.lab", {}, `${e.id}`), h("h1", { tabindex: -1 }, W.change), h("article.card.big", {}, e.quotes.length ? h("figure", {}, h("figcaption", {}, W.said), e.quotes.map((q) => h("blockquote", {}, rich(q)))) : null, editor(e))]; });
  if (fresh) { fresh = false; app.querySelector(".one h1")?.focus({ preventScroll: true }); app.querySelector(".one").scrollIntoView({ block: "nearest" }); }
  const stays = S.topics.filter((t) => !t.last && !cs.some((x) => x.topic === t.id && x.type !== "open"));
  part("list", [cs, S.gone, picked, S.topics, editing, c?.id], () => [h("h2", {}, W.cards), h("ol.cards", {}, cs.map((x) => h("li", {}, btn([sign(x.verdict === "right" ? "settled" : "open"), h("span", {}, h("b", {}, x.id), " ", bare(x.statement)), h("span.st", {}, x.verdict === "right" ? W.goodmark : W.unchecked)], () => { if (editing) return; picked = x.id; flash = ""; draw(); app.querySelector(".one h1")?.focus(); }, ".pick", { "aria-current": x === c ? "true" : null, "data-k": x.id })))), removed(),
    stays.length ? [h("h2", {}, W.staysopen), h("ul.stays", {}, stays.map((t) => h("li", {}, t.question)))] : null,
    look ? null : h("div.ends", {}, left.length ? [btn(W.finishopen(left.length), finish, "", { "data-k": "fin" }), h("p.st", {}, W.finishwhat(cs.length - left.length))] : null, btn(W.backtalk, () => act("closing", { on: false }), ".ln", { "data-k": "back" }), leaving())]);
}
let fresh = false;
const finish = async () => { const r = await act("finish", { cards: judged().map((c) => c.sha) }); if (r === true) forget(); };
function leaving() {
  const box = h("div.leave"), ask = () => { box.replaceChildren(h("p", {}, W.leavesure), h("p.row", {}, btn(W.leaveyes, () => act("stop")), btn(W.back, first))); box.querySelector("button").focus(); };
  const first = () => { box.replaceChildren(btn(W.leave, ask, ".ln")); };
  first(); return box;
}

// ---- afterwards ----
const uses = (c) => Object.values(c.use || {}).filter((u) => u && typeof u === "object");
function after() {
  if (!S.saved) return plain(W.what, W.saving);
  app.className = "after";
  const keep = S.results.filter((c) => !c.withdrawn);
  app.replaceChildren(h("div.lead", {}, h("h1", { tabindex: -1 }, W.donehead(keep.length)), h("p", {}, W.doneold(day(S.until))), S.forgotten ? h("p.st", {}, W.forgotten) : h("p", {}, h("a", { href: `/api/${record}/copy`, download: "" }, W.download))),
    h("ol.res", {}, S.results.map((c) => {
      const box = h("div.leave"), us = uses(c), first = () => box.replaceChildren(btn(W.withdraw, ask, ".ln")), ask = () => { box.replaceChildren(h("p", {}, W.withdrawsure), h("p.row", {}, btn(W.withdraw, async () => { const r = await act("withdraw", { card: c.id }); if (r && r !== true) { box.replaceChildren(h("p", { role: "alert" }, notice?.text)); notice = null; } }), btn(W.back, first))); box.querySelector("button").focus(); };
      if (S.role !== "owner" && !c.withdrawn && !c.replaced_by) first();
      const state = c.withdrawn ? h("p.use", {}, h("b", {}, W.withdrawn)) : c.replaced_by ? h("p.use", {}, h("b", {}, W.replaced(c.replaced_by))) : us.length ? us.map((u) => h("p.use", {}, h("b", {}, W[u.status === "not here" ? "nothere" : u.status] || u.status), u.where ? [` ${W.in} `, h("code", {}, u.where)] : null, u.why ? h("span", {}, `${W.reasonwas}: ${u.why}`) : null)) : h("p.use.none", {}, W.notyet);
      return h("li" + (c.withdrawn ? ".off" : ""), {}, card({ ...c, verdict: null }, null), h("div.fate", {}, state, box));
    })));
}
function closed() {
  const k = S.over === "stopped" ? (S.declined ? "declined" : "stopped") : S.over === "finish" ? "nocardend" : "closed";
  plain(W[k], W[k + "text"]);
}

// ---- draw what the state says ----
const VIEWS = { before, talk, check, after, closed };
function draw() {
  net.textContent = lost ? W.lost : S?.role === "expert" && S.owner_here && ["talk", "check"].includes(S.phase) ? W.here : S?.role === "owner" ? W.look : ""; net.className = lost ? "bad" : "";
  if (!S || gone) return;
  const p = S.phase, all = `${p}${S.role}`;
  if (phase !== all || p === "after" && memo.after !== JSON.stringify([S.results, S.saved, lang]) || p === "closed" && phase !== all) {
    const moved = phase && !phase.startsWith(p); if (sheet.open) sheet.close(); if (full.open) full.close();
    phase = all; memo = { after: JSON.stringify([S.results, S.saved, lang]) }; editing = removing = null; if (moved && mode === "correct") store.set(key("draft"), aside || ""); if (moved) mode = target = aside = null; notice = moved ? null : notice; VIEWS[p](); document.body.dataset.phase = p;
    if (moved) { scrollTo(0, 0); (p === "talk" ? $("answer") : app.querySelector("h1") || app)?.focus({ preventScroll: true }); if (p === "check") fresh = true; }
  }
  $("when").textContent = p === "talk" ? W.time(S.used, S.minutes) : "";
  $("what").textContent = ["talk", "check"].includes(p) ? `${S.project}: ${S.field}` : W.what;
  if (p === "before") { about(); if (S.role === "owner") brief(); part("ready", S.ready, () => S.ready ? null : W.preparing); }
  if (p === "talk") drawTalk();
  if (p === "check") drawCheck();
}
$("lang").addEventListener("click", () => {
  const l = lang === "de" ? "en" : "de"; store.set(key("lang"), l);
  if (S?.phase === "talk" && S.role === "expert" && S.current) { store.set(key("out"), JSON.stringify([...queue(), { cid: "lang-" + Date.now() + "-" + l, kind: "language", text: l, answers: S.current }])); flush(); }
  speak(l); gone ? end("nolink") : draw();
});
addEventListener("online", () => { if (lost) flush(); });
addEventListener("hashchange", () => { if (location.hash.length > 20) location.reload(); });   // another link pasted into this tab

(async () => {
  speak((navigator.language || "en").startsWith("de") ? "de" : "en"); lang = null;
  const token = location.hash.slice(1);
  if (token) {
    plain(W.what, W.opening); history.replaceState(null, "", "/i/");   // the link stays out of the history of the browser
    for (let r; !record;) {
      try { r = await call("/api/enter", { token }); } catch { lost = true; draw(); await new Promise((ok) => setTimeout(ok, 2000)); continue; }
      if (r.code === 429) { await new Promise((ok) => setTimeout(ok, 5000)); continue; }
      if (r.code !== 200) return end("nolink");
      record = r.record; history.replaceState(null, "", `/i/${record}`);
    }
  } else record = location.pathname.match(/^\/i\/(\d+)$/)?.[1];
  if (!record) return end("openlink");
  if (!S) plain(W.what, W.opening);
  listen();
})();
