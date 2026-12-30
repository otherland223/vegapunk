// The pane beside the talk: a file that the owner released, shown whole. A small renderer for Markdown builds nodes and never HTML, so
// whatever a file holds stays text. Loaded before page.js and uses its helpers.
"use strict";

// ---- Markdown: headings, lists, tables, code, quotes. Every block knows the lines of the file it came from ----
const MARKS = new RegExp([
  /\\([!-/:-@[-`{-~])/, /(`{1,3})(?!`)([^]{1,2000}?)(?<!`)\2(?!`)/, /!?\[([^\]\n]{0,500})\]\(<?([^()\s<>]{0,1000}(?:\([^()\s]{0,200}\)[^()\s<>]{0,500})?)>?(?: +"[^"\n]{0,300}")?\)/,
  /\*\*(?=\S)([^]{1,2000}?)(?<=\S)\*\*/, /(?<!\w)__(?=\S)([^]{1,2000}?)(?<=\S)__(?!\w)/, /\*(?=[^\s*])([^]{1,2000}?)(?<=[^\s*])\*(?!\*)/, /(?<!\w)_(?=[^\s_])([^]{1,2000}?)(?<=[^\s_])_(?!\w)/, /~~(?=\S)([^]{1,2000}?)(?<=\S)~~/,
].map((r) => r.source).join("|"), "g");
function inline(text, deep = 0) {
  if (deep > 6 || text.length > 40000) return [text];
  const out = [];
  let at = 0;
  for (const m of text.matchAll(MARKS)) {
    if (m.index > at) out.push(text.slice(at, m.index));
    at = m.index + m[0].length;
    const [, sign, , code, label, address, b1, b2, i1, i2, gone] = m;
    if (sign) out.push(sign);
    else if (code) out.push(h("code", {}, code.replace(/^ ([^]*[^ ][^]*) $/, "$1")));
    else if (address !== undefined) out.push(m[0][0] === "!" ? `${W.picturein}: ` : null, inline(label, deep + 1), !label ? address : label === address ? null : h("span.st", {}, ` (${address})`));   // an address is told and not followed
    else out.push(h(b1 || b2 ? "strong" : gone ? "del" : "em", {}, inline(b1 || b2 || i1 || i2 || gone, deep + 1)));
  }
  if (at < text.length) out.push(text.slice(at));
  return out;
}
const lined = (e, a, b = a) => { e.setAttribute("data-from", a); e.setAttribute("data-to", b); return e; };
const put = (e, nodes) => { for (const n of nodes) e.append(n); return e; };   // one by one: a file may have more lines than a call takes arguments
const BLANK = /^\s*$/, FENCE = /^ {0,3}(`{3,}|~{3,})([^`]*)$/, HEAD = /^ {0,3}(#{1,6})(?:\s|$)/, RULE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/, ITEM = /^( *)([-*+]|\d{1,9}[.)])(?: +|$)/, QUOTE = /^ {0,3}> ?/, UNDER = /^ {0,3}(=+|-+) *$/;
const cells = (line) => line.trim().replace(/^\|/, "").replace(/(?<!\\)\|$/, "").split(/(?<!\\)\|/).map((c) => c.trim().replace(/\\\|/g, "|"));
const isTable = (L, i) => L[i].includes("|") && /^[ |:-]+$/.test(L[i + 1] || "") && L[i + 1].includes("|") && L[i + 1].includes("-") && cells(L[i]).length === cells(L[i + 1]).length;
const code = (L, at) => put(h("pre", { tabindex: 0 }), L.map((t, i) => lined(h("span.l", {}, t || "\n"), at + i)));
function blocks(L, at, deep = 0) {   // L: lines, at: the number of the first one in the file
  const out = [], from = (i) => at + i;
  if (deep > 12) return [lined(h("p", {}, L.join("\n")), at, from(L.length - 1))];
  const begins = (t) => FENCE.test(t) || HEAD.test(t) || RULE.test(t) || QUOTE.test(t) || /^ {0,3}(?:[-*+]|1[.)]) +\S/.test(t);
  for (let i = 0, j; i < L.length; i = j) {
    const t = L[i]; let m;
    j = i + 1;
    if (BLANK.test(t)) continue;
    if ((m = t.match(FENCE))) {
      const end = new RegExp(`^ {0,3}${m[1][0]}{${m[1].length},} *$`);
      while (j < L.length && !end.test(L[j])) j++;
      out.push(j - i > 1 ? lined(code(L.slice(i + 1, j), from(i + 1)), from(i), from(Math.min(j, L.length - 1))) : lined(h("pre", {}, ""), from(i)));
      j++;
    } else if ((m = t.match(HEAD))) out.push(lined(h(`h${Math.min(6, m[1].length + 2)}.h${m[1].length}`, {}, inline(t.trim().slice(m[1].length).trim().replace(/(?:^| )#+$/, ""))), from(i)));
    else if (RULE.test(t)) out.push(lined(h("hr"), from(i)));
    else if (isTable(L, i)) {
      const way = cells(L[i + 1]).map((c) => c.endsWith(":") ? c.startsWith(":") ? "td.c" : "td.r" : "td"), body = h("tbody");
      for (j = i + 2; j < L.length && !BLANK.test(L[j]) && !begins(L[j]); j++) { const c = cells(L[j]); body.append(lined(h("tr", {}, way.map((w, k) => h(w, {}, inline(c[k] || "")))), from(j))); }
      out.push(lined(h("div.wide", { tabindex: 0 }, h("table", {}, h("thead", {}, lined(h("tr", {}, cells(t).map((c, k) => h(way[k].replace("td", "th"), { scope: "col" }, inline(c)))), from(i))), body)), from(i), from(j - 1)));
    } else if (QUOTE.test(t)) {
      while (j < L.length && QUOTE.test(L[j])) j++;
      out.push(lined(put(h("blockquote"), blocks(L.slice(i, j).map((x) => x.replace(QUOTE, "")), from(i), deep + 1)), from(i), from(j - 1)));
    } else if ((m = t.match(ITEM)) && m[1].length < 4) {
      const ordered = /\d/.test(m[2]), list = h(ordered ? "ol" : "ul", { start: ordered && parseInt(m[2], 10) !== 1 ? parseInt(m[2], 10) : null }), base = m[1].length;
      for (j = i; j < L.length;) {
        const k = j, it = L[j].match(ITEM);
        if (!it || it[1].length >= base + 2 || /\d/.test(it[2]) !== ordered || RULE.test(L[j])) break;
        const deepIn = (x) => x.search(/\S/) >= base + 2;
        for (j++; j < L.length; j++) {
          if (!BLANK.test(L[j])) { if (!deepIn(L[j]) && (ITEM.test(L[j]) || begins(L[j]))) break; continue; }
          let n = j; while (n < L.length && BLANK.test(L[n])) n++;   // after empty lines only what is indented still belongs to the item
          if (n === L.length || !deepIn(L[n])) break;
          j = n;
        }
        const width = it[0].length;
        list.append(lined(put(h("li"), blocks(L.slice(k, j).map((x, n) => n ? x.slice(Math.min(width, Math.max(0, x.search(/\S/)))) : x.slice(width)), from(k), deep + 1)), from(k), from(j - 1)));
        let next = j; while (next < L.length && BLANK.test(L[next])) next++;   // items may stand apart
        if (next < L.length && ITEM.test(L[next]) && L[next].search(/\S/) < base + 2) j = next;
      }
      out.push(lined(list, from(i), from(j - 1)));
    } else if (/^ {4}/.test(t)) {
      while (j < L.length && /^ {4}/.test(L[j])) j++;
      out.push(lined(code(L.slice(i, j).map((x) => x.slice(4)), from(i)), from(i), from(j - 1)));
    } else {
      while (j < L.length && !BLANK.test(L[j]) && !UNDER.test(L[j]) && !begins(L[j]) && !isTable(L, j)) j++;
      const text = L.slice(i, j).map((x) => x.trimStart()).join("\n"), under = j < L.length && L[j].match(UNDER);
      out.push(lined(h(under ? (under[1][0] === "=" ? "h3.h1" : "h4.h2") : "p", {}, text.split(/ {2}\n|\\\n/).flatMap((x, n) => [n ? h("br") : null, ...inline(x.trimEnd())])), from(i), from(under ? j : j - 1)));
      if (under) j++;
    }
  }
  return out;
}
function markdown(text) {
  const L = text.split("\n").map((l) => l.replace(/^[ \t]+/, (s) => s.replace(/\t/g, "    "))), end = L[0] === "---" ? L.indexOf("---", 1) : -1;
  return put(h("div.md"), [...(end > 0 ? [lined(code(L.slice(0, end + 1), 1), 1, end + 1)] : []), ...blocks(L.slice(Math.max(0, end + 1)), Math.max(1, end + 2))]);
}

// ---- other texts: every line with its number. A diff also says what was added and what was removed ----
const MOST_LINES = 20000;
function lines(text, diff) {
  const L = text.split("\n"), rest = L.splice(MOST_LINES);
  let old = 0, now = 0;
  const row = (t, n) => {
    let tag = "div.l", m;
    if (diff && (old > 0 || now > 0) && !t.startsWith("\\")) {
      if (t[0] === "+") { tag = "ins.l"; now--; } else if (t[0] === "-") { tag = "del.l"; old--; } else { old--; now--; }
    } else if (diff) { tag = "div.l.meta"; if ((m = t.match(/^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@/))) { old = +(m[1] ?? 1); now = +(m[2] ?? 1); } }
    return lined(h(tag, { "data-n": n }, t || "\n"), n);
  };
  const box = put(h("div.src" + (diff ? ".diff" : "")), L.map((t, i) => row(t, i + 1)));
  if (rest.length) box.append(lined(h("div.l", { "data-n": MOST_LINES + 1 }, rest.join("\n")), MOST_LINES + 1, MOST_LINES + rest.length));
  return box;
}
function mark(box, a, b) {   // the largest blocks that lie in the lines a to b. A block that only touches them is marked when it cannot be divided
  const found = [];
  for (const e of box.children) {
    const f = +e.dataset.from, t = +e.dataset.to;
    if (f && (t < a || f > b)) continue;
    const inner = f >= a && t <= b ? [] : mark(e, a, b);
    if (inner.length) found.push(...inner); else if (f) { e.setAttribute("aria-current", "true"); found.push(e); }
  }
  return found;
}

// ---- the pane ----
const NARROW = 1080, full = document.getElementById("full");
// view: "list" or the place of a file in S.files. place: what the interviewer showed last. go: scroll there when the file is on the page
const P = { open: false, view: "list", seen: null, place: null, go: false, from: null, picked: null, sheet: false }, docs = new Map();
const narrow = () => innerWidth <= NARROW;
const where = (s) => (s.from ? W.lines(s.from, s.to) : "");
const short = (name) => { const end = name.split("/").pop(); return S.files.filter((f) => f.name.split("/").pop() === end).length > 1 ? name : end; };
const placeOf = (s) => S.files.findIndex((f) => f.name === s.file);
const showButton = (m) => placeOf(m.show) < 0 ? null : h("p.at", {}, btn(W.show(short(m.show.file), where(m.show)), () => openShown(m, `s${m.id}`), "", { "data-k": `s${m.id}` }));
function paneBox() {
  full.replaceChildren();
  return h("aside.pane", { id: "pane", "aria-label": W.files, onkeydown: (e) => { if (e.key === "Escape" && !narrow()) { e.preventDefault(); closePane(); } } },
    slot("panehead", "header"), h("div.doc", { id: "doc", tabindex: 0, role: "region", "aria-label": W.files }, slot("doc")), S.role === "owner" ? null : slot("panefoot", "footer"));
}
const focusOn = (k) => (document.querySelector(`[data-k="${k}"]`) || $(k) || $("files"))?.focus({ preventScroll: true });
function openShown(m, from) { P.place = m.show; P.view = placeOf(m.show); P.go = true; openPane(from); }
function openFiles() { P.view = "list"; openPane("files"); }
function openPane(from) {   // the person opened it: the focus goes there. When the interviewer shows something, it stays where it is
  P.open = true; P.from = from; store.set(key("closed"), ""); drawPane();
  $("doc").focus({ preventScroll: true });
}
function closePane(to) {
  P.open = false; P.picked = null; if (P.seen) store.set(key("closed"), P.seen);
  drawPane(); focusOn(to || P.from || "files"); P.from = null;
}
async function load(n) {
  if (docs.has(n) && docs.get(n).why !== "failed") return;
  docs.set(n, { why: "fileopening" });
  let d = { why: "failed" };
  try {
    const r = await fetch(`/api/${record}/file/${n}`);
    if (r.status === 401) return end("nolink");
    d = r.status !== 200 ? { why: (await r.json()).why } : S.files[n].kind === "image" ? { why: "failed" } : { text: await r.text() };
  } catch { /* the words say it */ }
  docs.set(n, d); if (S?.phase === "talk") drawPane();
}
function body(n) {
  const f = S.files[n], d = docs.get(n);
  if (f.kind === "image" && !d) return h("img" + (/\.svg$/i.test(f.name) ? ".svg" : ""), { src: `/api/${record}/file/${n}`, alt: W.picture(f.name), onerror: () => load(n) });   // asks the server for the reason
  if (d.text === undefined) return [h("p", { role: "status" }, W[d.why] || W[`f_${d.why}`] || W.f_failed), d.why === "fileopening" || W[`f_${d.why}`] && d.why !== "failed" ? null : h("p.row", {}, btn(W.again, () => { if (f.kind === "image") { docs.delete(n); drawPane(); } else load(n), drawPane(); }))];
  if (!d.text) return h("p", {}, W.f_empty);
  return f.kind === "markdown" ? markdown(d.text) : lines(d.text, f.kind === "diff");
}
function steady(f) {   // the pane takes width from the talk: the line that was at the top of it stays there
  const b = $("past"), top = b.getBoundingClientRect().top, first = stick ? null : [...b.querySelectorAll("li")].find((x) => x.getBoundingClientRect().bottom > top), was = first?.getBoundingClientRect().top;
  f();
  if ($("answer")) grow($("answer"));
  if (first) b.scrollTop += first.getBoundingClientRect().top - was; else if (stick) b.scrollTop = b.scrollHeight;
}
function drawPane() {
  const box = $("pane");
  if (!box || !S) return;
  const last = S.log.findLast((m) => m.show && placeOf(m.show) >= 0);
  if (last && last.id !== P.seen) {   // a new place, or the page was just loaded
    const fresh = P.seen !== null || last.id === S.current && store.get(key("closed")) !== last.id;
    P.seen = last.id; P.place = last.show;
    if (fresh && (!narrow() || P.open)) { P.open = true; P.view = placeOf(last.show); P.go = true; }   // on a phone the pane would cover the question: there the button opens it
  }
  P.sheet = narrow();
  if (P.view !== "list" && !S.files[P.view]) P.view = "list";
  const n = P.view, f = S.files[n], small = narrow(), beside = P.open && !small;
  if ((document.body.dataset.pane === "open") !== beside) steady(() => { document.body.dataset.pane = beside ? "open" : ""; });
  if (P.open && small) { if (!full.contains(box)) full.append(box); if (!full.open) full.showModal(); }
  else { if (full.contains(box)) app.append(box); if (full.open) full.close(); }
  $("files").textContent = W.nfiles(S.files.length); $("files").hidden = !S.files.length;
  if (!P.open) return;
  if (f && f.kind !== "image" && !docs.has(n)) load(n);
  const here = P.place && f && placeOf(P.place) === n;
  part("panehead", [n, small, P.place, S.files], () => [h("div.row", {}, h("h2", {}, f ? f.name : W.files), f && small ? btn(W.allfiles, () => { P.view = "list"; P.picked = null; drawPane(); $("doc").focus({ preventScroll: true }); }, ".ln", { "data-k": "all" }) : null, btn(small ? W.toquestion : W.close, () => closePane(), "", { "data-k": "shut" })),
    P.place && !(here && f.kind === "image") || f?.kind === "diff" ? h("p.st", {}, [P.place && (!here || P.place.from) ? h("span", {}, here ? W.marked(where(P.place)) : W.shownin(short(P.place.file), where(P.place))) : null, P.place && !(here && f.kind === "image") ? btn(W.toshown, () => { P.view = placeOf(P.place); P.go = true; drawPane(); }, ".ln", { "data-k": "toshown" }) : null, f?.kind === "diff" ? h("span", {}, W.plusminus) : null]) : null]);
  $("doc").setAttribute("aria-label", f ? f.name : W.files);
  const was = memo.doc;
  part("doc", [n, f && docs.get(n)?.why, f && Boolean(docs.get(n)?.text), here && P.place, !f && [S.files, P.place]], () => {
    if (!f) return [h("p.st", {}, S.role === "owner" ? W.releasedlook : W.released), h("ul.names", {}, S.files.map((x, i) => h("li", {}, btn([h("span", {}, x.name), P.place && placeOf(P.place) === i ? h("span.st", {}, W.shownfile) : null], () => { P.view = i; P.go = Boolean(P.place) && placeOf(P.place) === i; drawPane(); $("doc").focus({ preventScroll: true }); }, "", { "data-k": `f${i}` }))))];
    const b = [body(n)].flat();
    if (here && P.place.from && b[0].dataset.from === undefined && docs.get(n)?.text && !mark(b[0], P.place.from, P.place.to).length) mark(b[0], 1, P.place.to).slice(0, -1).forEach((e) => e.removeAttribute("aria-current"));   // only empty lines: the block before them
    return b;
  });
  if (memo.doc !== was) $("doc").scrollTop = 0;
  if (P.go && (!f || f.kind === "image" || docs.get(n)?.why !== "fileopening")) { P.go = false; toPlace(); }
  foot();
}
function toPlace() {
  const d = $("doc"), e = d.querySelector('[aria-current="true"]');
  if (e) d.scrollTop += e.getBoundingClientRect().top - d.getBoundingClientRect().top - d.clientHeight * .12;
}
full.addEventListener("close", () => { if (P.open && narrow()) closePane(); });
addEventListener("resize", () => { if (S?.phase === "talk" && !gone && narrow() !== P.sheet) { if (narrow()) P.open = false; drawPane(); } });

// ---- a quote from the file in the answer ----
function selected() {   // the marked text of the pane with its lines, or null
  const s = getSelection(), d = $("doc"), text = s && !s.isCollapsed ? s.toString().replace(/\n\s*\n/g, "\n").trim() : "", table = S.files[P.view]?.kind === "markdown";
  if (!text || !d || !d.contains(s.anchorNode) || !d.contains(s.focusNode) || P.view === "list") return null;
  const line = (x) => (x.nodeType === 1 ? x : x.parentElement).closest("[data-from]"), at = [line(s.anchorNode), line(s.focusNode)].filter(Boolean);
  return at.length ? { text: (table ? text.replace(/\t/g, " | ") : text).slice(0, 3000), from: Math.min(...at.map((e) => +e.dataset.from)), to: Math.max(...at.map((e) => +e.dataset.to)) } : null;
}
function foot() {
  const f = S.files[P.view];
  part("panefoot", [Boolean(f && docs.get(P.view)?.text), Boolean(P.picked)], () => f && docs.get(P.view)?.text ? h("div.row", {}, btn(W.quote, quote, "", { disabled: !P.picked, "data-k": "quote", onpointerdown: (e) => e.preventDefault() }), P.picked ? null : h("span.st", {}, W.selectq)) : null);   // to press it keeps the selection
}
function quote() {   // as normal text that can be edited. The server knows by the "> " that these are not the person's own words
  const q = P.picked, a = $("answer");
  if (!q) return;
  const head = W.quotefrom(S.files[P.view].name, W.lines(q.from, q.to));
  fill([a.value.trimEnd(), `${[head, ...q.text.split("\n")].map((l) => `> ${l}`).join("\n")}\n\n`].filter(Boolean).join("\n\n"));
  P.picked = null; getSelection()?.removeAllRanges();
  if (narrow()) closePane("answer"); else { foot(); a.focus({ preventScroll: true }); }
  a.setSelectionRange?.(a.value.length, a.value.length); a.scrollTop = a.scrollHeight;
}
document.addEventListener("selectionchange", () => { if (S?.phase !== "talk" || !P.open || gone) return; P.picked = selected(); foot(); });
