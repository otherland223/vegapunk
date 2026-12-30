// What a visualization must hold before it may stand in the catalog. check() gives the list of complaints, empty = good.
// test/views.test.ts runs it over every folder in cp/views, views/try.ts runs it while you draw.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { esc, SIZES, studies, wide, type Draw, type Drawing, type Size, type State, type Weight } from "../views/kit.ts";
import { DONE, STAGES } from "./model.ts";

const NEEDS = ["name", "what", "shows", "lacks"] as const;
export type Info = Record<(typeof NEEDS)[number], string>;
export function toml(s: string): Record<string, string> {   // only lines of the form  key = "words"
  return Object.fromEntries(s.split("\n").map((l) => l.match(/^\s*([a-z]+)\s*=\s*("(?:[^"\\]|\\.)*")\s*(?:#.*)?$/)).filter((m) => m !== null).map((m) => [m[1], JSON.parse(m[2])]));
}

// ---------- the code ----------
const BANNED = /\b(fetch|XMLHttpRequest|WebSocket|EventSource|require|process|globalThis|global|window|document|navigator|localStorage|sessionStorage|eval|Function|constructor|__proto__|Deno|Bun|Worker|setTimeout|setInterval|Date|performance|crypto|console|Intl)\b(?!\s*:)|\bMath\s*\.\s*random\b|\bimport\s*\(|\bimport\s*\.\s*meta\b/g;
const bare = (s: string) => s.replace(/\/\*[^]*?\*\//g, " ").replace(/(^|[\s;{}(,])\/\/[^\n]*/g, "$1");   // without comments
const COLOUR = /#[0-9a-f]{3,8}\b(?!;)|\b(?:rgb|rgba|hsl|hsla|oklch|oklab|lab|lch)\(|(?:fill|stroke|color|background)\s*[:=]\s*"?(?!none|var|currentColor|inherit|transparent|url|color-mix)[a-z]+\b/i;
export function checkCode(dir: string): string[] {
  const bad: string[] = [], files = existsSync(dir) ? (readdirSync(dir, { recursive: true }) as string[]) : [];
  for (const f of ["README.md", "view.toml", "draw.ts"]) if (!files.includes(f)) bad.push(`files: ${f} is missing`);
  if (files.includes("view.toml")) { const t = toml(readFileSync(join(dir, "view.toml"), "utf8")); for (const k of NEEDS) if (!t[k]?.trim()) bad.push(`view.toml: ${k} is missing`); if ((t.name || "").length > 20) bad.push("view.toml: the name is longer than 20 letters"); }
  const names = new Set([...Object.values(STAGES).flat().map((s) => s.name), ...Object.values(DONE)]);
  for (const f of files.filter((x) => /\.[cm]?[jt]s$/.test(x))) {
    const s = bare(readFileSync(join(dir, f), "utf8"));
    for (const m of s.matchAll(/\bfrom\s*["']([^"']+)["']|\bimport\s*["']([^"']+)["']/g)) { const x = m[1] || m[2]; if (!/^(\.\.\/)+kit\.ts$/.test(x) && !(x.startsWith("./") && !x.includes(".."))) bad.push(`code: ${f} imports ${x}; only ../kit.ts and files of its own folder are allowed`); }
    for (const w of new Set([...s.matchAll(BANNED)].map((m) => m[0]))) bad.push(`code: ${f} uses ${w}`);
    for (const m of s.matchAll(/"([^"\n]*)"|'([^'\n]*)'|`([^`]*)`/g)) { const x = (m[1] ?? m[2] ?? m[3]).trim(); if (names.has(x) || [...names].some((k) => x.includes(`>${k}<`))) bad.push(`code: ${f} names the stage "${x}"; names come from the state`); }
  }
  for (const f of files.filter((x) => x.endsWith(".css"))) {
    if (f !== "style.css") bad.push(`css: ${f} is not used, only style.css is`);
    const s = readFileSync(join(dir, f), "utf8").replace(/\/\*[^]*?\*\//g, " ");
    if (/@import|@font-face|@keyframes|url\((?!#)|<\/|expression\(|:root|\bbody\b|\bhtml\b/i.test(s)) bad.push("css: style.css loads something or reaches outside the drawing");
    if (s.split("{").length !== s.split("}").length || /^[^{]*\}/.test(s)) bad.push("css: the braces do not match, so the rules would reach outside the drawing");
    if (COLOUR.test(s)) bad.push(`css: a colour stands in style.css (${s.match(COLOUR)![0].trim()}); use the variables of static/tokens.css`);
    if (/\b(font-size|font-weight|font|letter-spacing|text-anchor|display|position|transform|visibility)\s*:/.test(s)) bad.push("css: size, weight or place is set in style.css; the test and the page could then not trust the numbers in the drawing");
    for (const m of s.matchAll(/([^{}]*(?::hover|:focus|\.sel)[^{}]*)\{([^{}]*)\}/g)) for (const p of m[2].split(";").map((d) => d.split(":")[0].trim()).filter(Boolean)) if (!/^(fill|stroke|stroke-width|stroke-dasharray|opacity|fill-opacity|stroke-opacity|--[\w-]+)$/.test(p)) bad.push(`css: choosing a study changes ${p}; only paint may change, or the drawing jumps`);
  }
  return [...new Set(bad)];
}

// ---------- one drawing ----------
const TAGS = new Set(["g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon", "text", "tspan", "defs", "clipPath", "pattern", "title"]);
type Box = { x: number; y: number; X: number; Y: number };
type Word = Box & { s: string; size: number; of: string };
export function unsafe(svg: string): string[] {   // what the page refuses to show, checked again each time a view is drawn
  const bad: string[] = [];
  for (const m of svg.matchAll(/<\/?([a-zA-Z][\w:-]*)/g)) if (!TAGS.has(m[1])) bad.push(`markup: <${m[1]}> is not allowed`);
  if (/<[^>]*\s(on\w+|href|xlink:href|src|data-(?!for\b)[\w-]+|tabindex|role|aria-[\w-]+)\s*=/i.test(svg)) bad.push("markup: links, handlers and roles belong to the frame");
  if (/url\(\s*["']?(?!#)/i.test(svg) || /<!|<\?/.test(svg)) bad.push("markup: something is loaded from outside");
  return [...new Set(bad)];
}
const attr = (a: string, k: string) => a.match(new RegExp(`\\s${k}="([^"]*)"`))?.[1], plain = (s: string) => s.replace(/&#(\d+);/g, (_, c) => String.fromCharCode(Number(c))).replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
export function read(svg: string): { words: Word[]; classes: Map<string, Set<string>>; ids: string[]; notes: string[]; tips: string[] } {
  const words: Word[] = [], classes = new Map<string, Set<string>>(), ids: string[] = [], notes: string[] = [];
  type At = { x: number; y: number; k: number; turned: boolean; of: string; hidden: boolean }; const stack: At[] = [{ x: 0, y: 0, k: 1, turned: false, of: "", hidden: false }];
  let t: { x: number; y: number; size: number; weight: number; anchor: string; w: number; s: string; at: At } | null = null, weights: number[] = [], titled = false; const tips: string[] = [];
  for (const m of svg.matchAll(/<(\/?)([a-zA-Z]+)((?:\s+[\w:-]+="[^"]*")*)\s*(\/?)>|([^<]+)|</g)) {
    const [, close, tag, a = "", self, chars] = m;
    if (!tag && chars === undefined) { notes.push("markup: a tag that cannot be read"); continue; }
    if (chars !== undefined) { if (titled) { tips.push(plain(chars)); continue; } if (t) { const s = plain(chars); t.s += s; t.w += wide(s, t.size, (weights[weights.length - 1] || t.weight) as Weight); } else if (chars.trim()) notes.push(`markup: words outside of a text element: ${chars.trim().slice(0, 20)}`); continue; }
    if (tag === "title") { titled = !close; continue; }   // what the pointer says when it rests there
    if (close) { if (tag === "text" && t) { const { at, size } = t, x = at.x + (t.x - (t.anchor === "end" ? t.w : t.anchor === "middle" ? t.w / 2 : 0)) * at.k, y = at.y + t.y * at.k; if (t.s.trim()) { words.push({ s: t.s.trim(), of: at.of, size: size * at.k, x, X: x + t.w * at.k, y: y - size * 0.72 * at.k, Y: y + size * 0.2 * at.k }); if (at.turned) notes.push(`text: "${t.s}" stands in a turned group and cannot be measured`); } t = null; }
      if (tag === "tspan") weights.pop(); else stack.pop(); continue; }
    const top = stack[stack.length - 1], id = attr(a, "id"), of = attr(a, "data-for") ?? top.of, tr = attr(a, "transform") || "", mv = tr.match(/translate\(\s*(-?[\d.]+)(?:[\s,]+(-?[\d.]+))?\s*\)/), sc = tr.match(/scale\(\s*(-?[\d.]+)\s*\)/), k = sc ? Number(sc[1]) : 1;
    if (id !== undefined) ids.push(id);
    if (of) { const c = classes.get(of) || new Set<string>(); (attr(a, "class") || "").split(/\s+/).forEach((x) => c.add(x)); classes.set(of, c); }
    if (!of) { const c = classes.get("") || new Set<string>(); (attr(a, "class") || "").split(/\s+/).forEach((x) => c.add(x)); classes.set("", c); }
    if (tag === "tspan") { const w = attr(a, "font-weight"); if (/\s(x|y|dy|font-size)=/.test(a)) notes.push("text: a tspan may only have dx, font-weight and class"); weights.push(Number(w) || 0); if (t) t.w += Number(attr(a, "dx") || 0); if (self) weights.pop(); continue; }
    const here: At = { x: top.x + (mv ? Number(mv[1]) : 0) * top.k, y: top.y + (mv ? Number(mv[2] || 0) : 0) * top.k, k: top.k * k, turned: top.turned || /rotate|skew|matrix|scale\([^)]*[\s,]/.test(tr), of, hidden: false };
    if (tag === "text") { const g = (q: string) => Number(attr(a, q)); if ([g("x"), g("y"), g("font-size"), g("font-weight")].some((v) => !Number.isFinite(v))) notes.push("text: x, y, font-size and font-weight must be numbers on the element (use text() of the kit)"); t = { x: g("x") || 0, y: g("y") || 0, size: g("font-size") || 13, weight: [500, 600, 700].includes(g("font-weight")) ? g("font-weight") : 500, anchor: attr(a, "text-anchor") || "start", w: 0, s: "", at: here }; weights = []; }
    if (!self) stack.push(here);
  }
  return { words, classes, ids, notes, tips };
}
// ---------- the boxes around the words ----------
type Paint = { fill: string; stroke: string };
// the paint that style.css gives a part: enough of CSS for what a view may write there (classes, one inside the other, &, > and *)
export function painter(css: string): (own: Set<string>, over: Set<string>[], tag: string, from: Paint) => Paint {
  const vars = new Map<string, string>(), rules: { sel: string[]; k: number; v: Partial<Paint> }[] = [];
  for (const m of css.replace(/\/\*[^]*?\*\//g, " ").matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
    const v: Partial<Paint> = {}; for (const d of m[2].split(";")) { const i = d.indexOf(":"), k = d.slice(0, i).trim(), x = d.slice(i + 1).trim(); if (k.startsWith("--")) vars.set(k, x); else if (k === "fill" || k === "stroke") v[k] = x; }
    if (Object.keys(v).length) for (const one of m[1].split(",")) if (!/:|\.sel\b/.test(one)) { const sel = one.replace(/[&>]/g, " ").trim().split(/\s+/).filter(Boolean); rules.push({ sel, k: sel.join("").split(".").length, v }); }
  }
  rules.sort((a, b) => a.k - b.k);   // sort() keeps the order of equal ones
  const fits = (q: string, c: Set<string>, tag: string) => q.split(".").every((x, i) => (i ? c.has(x) : !x || x === "*" || x === tag)), solve = (x: string) => { for (let i = 0; i < 4; i++) { const v = vars.get(x.match(/^var\((--[\w-]+)\)$/)?.[1] || ""); if (!v) break; x = v; } return x; };
  return (own, over, tag, from) => { const out = { ...from }; for (const r of rules) if (fits(r.sel[r.sel.length - 1] || "-", own, tag) && r.sel.slice(0, -1).every((q) => over.some((c) => fits(q, c, "g")))) Object.assign(out, r.v); return { fill: solve(out.fill), stroke: solve(out.stroke) }; };
}
const STRONG = /^var\(--(ink|grey|need|run|c|edge)\)$|^black$/;   // without a line only a strong fill has an edge that a reader sees; a tint clears the ground for the words
type Frame = Box & { seen: boolean; solid: boolean; tile: string };   // tile: the project whose teams it shows (teams.ts), "" for others. seen: its edge can be seen; solid: it hides what was drawn before it
export function boxes(svg: string, css: string): Frame[] {   // the upright boxes in the order in which they are drawn
  const out: Frame[] = [], paint = painter(css), stack: { x: number; y: number; k: number; c: Set<string>; p: Paint; off: boolean; of: string }[] = [{ of: "", x: 0, y: 0, k: 1, c: new Set(), p: { fill: "black", stroke: "none" }, off: false }];
  for (const m of svg.matchAll(/<(\/?)([a-zA-Z]+)((?:\s+[\w:-]+="[^"]*")*)\s*(\/?)>/g)) {
    const [, close, tag, a, self] = m; if (close) { stack.pop(); continue; }
    const top = stack[stack.length - 1], c = new Set((attr(a, "class") || "").split(/\s+/).filter(Boolean)), tr = attr(a, "transform") || "", mv = tr.match(/translate\(\s*(-?[\d.]+)(?:[\s,]+(-?[\d.]+))?/), k = Number(tr.match(/scale\(\s*(-?[\d.]+)\s*\)/)?.[1] || 1);
    const p = paint(c, stack.map((q) => q.c), tag, { fill: attr(a, "fill") || top.p.fill, stroke: attr(a, "stroke") || top.p.stroke }), at = { x: top.x + Number(mv?.[1] || 0) * top.k, y: top.y + Number(mv?.[2] || 0) * top.k, k: top.k * k, c, p, of: attr(a, "data-for") ?? top.of, off: top.off || /^(defs|clipPath|pattern)$/.test(tag) || /rotate|skew|matrix/.test(tr) };
    if (!at.off) {
      const g = (q: string) => Number(attr(a, q) || 0), d = tag === "path" ? attr(a, "d")?.match(/^M\s*(-?[\d.]+)[\s,]+(-?[\d.]+)\s*H\s*(-?[\d.]+)\s*V\s*(-?[\d.]+)\s*H\s*(-?[\d.]+)\s*[zZ]$/)?.slice(1).map(Number) : null;
      const r = tag === "rect" ? [g("x"), g("y"), g("x") + g("width"), g("y") + g("height")] : d && d[4] === d[0] ? [Math.min(d[0], d[2]), Math.min(d[1], d[3]), Math.max(d[0], d[2]), Math.max(d[1], d[3])] : null;
      if (r) out.push({ x: at.x + r[0] * at.k, y: at.y + r[1] * at.k, X: at.x + r[2] * at.k, Y: at.y + r[3] * at.k, seen: p.stroke !== "none" || STRONG.test(p.fill), solid: !/^(none|transparent)$/.test(p.fill), tile: ["teampast", "teamnow", "teamlater"].some((q) => top.c.has(q)) ? at.of : "" });
    }
    if (!self) stack.push(at);
  }
  return out;
}
// The air that names need, as a part of the size of the letters. A space between two words is a quarter. Two names as close as that read as
// one, so they need a third. Two letters of a word are a twelfth apart. An edge as close as that sticks to the word, so it needs twice that.
export const APART = 1 / 3, INSIDE = 1 / 6;
export function air(words: Word[], bs: Frame[]): string[] {
  const hidden = (i: number, x: number, y: number) => bs.some((c, k) => k > i && c.solid && x > c.x + 0.3 && x < c.X - 0.3 && y > c.y + 0.3 && y < c.Y - 0.3);
  const bad: string[] = [], px = (v: number) => `${Math.max(0, v).toFixed(1)} px`;
  words.forEach((a, i) => words.slice(i + 1).forEach((b) => { const both = Math.min(a.Y, b.Y) - Math.max(a.y, b.y), gap = Math.max(a.x - b.X, b.x - a.X), need = Math.max(a.size, b.size) * APART; if (both > Math.min(a.Y - a.y, b.Y - b.y) / 2 && gap >= -1 && gap < need - 0.2) bad.push(`air: "${a.x < b.x ? a.s : b.s}" and "${a.x < b.x ? b.s : a.s}" are ${px(gap)} apart, they need ${need.toFixed(1)}`); }));
  for (const w of words) { const cx = (w.x + w.X) / 2, cy = (w.y + w.Y) / 2, need = w.size * INSIDE, base = w.Y - w.size * 0.2; let min = 1e9, side = "";
    for (const [i, b] of bs.entries()) { if (!b.seen || cx < b.x || cx > b.X || cy < b.y || cy > b.Y || b.X - b.x < (w.X - w.x) * 0.6 || b.Y - b.y < w.size * 0.8) continue; for (const [v, t, x, y] of [[w.x - b.x, "left", b.x, cy], [b.X - w.X, "right", b.X, cy], [w.y - b.y, "upper", cx, b.y], [b.Y - base, "lower", cx, b.Y]] as const) if (v < min && !hidden(i, x, y)) { min = v; side = t; } }
    if (min < need - 0.2) bad.push(min < 0 ? `air: the ${side} edge of a box runs through "${w.s}"` : `air: "${w.s}" is ${px(min)} from the ${side} edge of its box, it needs ${need.toFixed(1)}`); }
  return bad;
}
// the tiles of a project do not run over the edge of the thing that carries its code
export const spill = (bs: Frame[], ms: { id: string; x: number; y: number; X: number; Y: number }[]) => bs.filter((b) => { const on = ms.filter((m) => m.id === b.tile && meet(b, m)); return on.length && !on.some((m) => b.x > m.x - 1 && b.X < m.X + 1 && b.y > m.y - 1 && b.Y < m.Y + 1); }).map((b) => b.tile);
const meet = (a: Box, b: Box, by = 1) => a.x < b.X - by && b.x < a.X - by && a.y < b.Y - by && b.y < a.Y - by;
const freeze = (o: any): any => { if (o && typeof o === "object" && !Object.isFrozen(o)) { Object.freeze(o); Object.values(o).forEach(freeze); } return o; };
const tokens = (s: string) => s.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter(Boolean);

export function checkDrawing(draw: Draw, state: State, size: Size, css = ""): { bad: string[]; d: Drawing | null } {
  const s = freeze(structuredClone(state)) as State, bad: string[] = []; let d: Drawing;
  try { d = draw(s, freeze({ ...size })); const again = draw(s, freeze({ ...size })); if (JSON.stringify(d) !== JSON.stringify(again)) bad.push("drawing: the same state gives another drawing the second time"); } catch (e) { return { bad: [`drawing: it stops with an error: ${(e as Error).message}`], d: null }; }
  if (!d || typeof d.svg !== "string" || !Array.isArray(d.marks) || !(d.h > 0)) return { bad: ["drawing: it must give h, label, svg and marks"], d: null };
  if (!d.label?.trim()) bad.push("drawing: the label for people who do not see it is empty");
  bad.push(...unsafe(d.svg)); if (/NaN|Infinity|undefined|\[object/.test(d.svg + JSON.stringify(d.marks))) bad.push("drawing: NaN, undefined or an object stands in it");
  if (!size.phone && d.h > size.h + 0.5) bad.push(`size: ${Math.round(d.h)} high, but only ${size.h} are there`); if (d.svg.length > 400_000) bad.push(`size: ${Math.round(d.svg.length / 1000)} KB of drawing`);
  if (COLOUR.test(d.svg.replace(/>[^<]*</g, "><").replace(/url\(#[^)]*\)/g, "url()"))) bad.push("colour: a fixed colour stands in the drawing; light and dark need the variables of static/tokens.css");
  const { words, classes, ids, notes, tips } = read(d.svg), page = { x: 0, y: 0, X: size.w, Y: d.h }; bad.push(...notes);
  for (const i of ids) if (!i.startsWith(size.id)) bad.push(`ids: "${i}" does not start with size.id`); if (new Set(ids).size !== ids.length) bad.push("ids: one stands twice");
  // text
  for (const w of words) { if (w.x < -0.5 || w.y < -0.5 || w.X > page.X + 0.5 || w.Y > page.Y + 0.5) bad.push(`text: "${w.s}" is cut by the edge`); if (w.size < 11.95) bad.push(`text: "${w.s}" is smaller than 12`); if (w.s.includes("…")) bad.push(`text: "${w.s}" is cut`); }
  words.forEach((a, i) => words.slice(i + 1).forEach((b) => { if (meet(a, b)) bad.push(`text: "${a.s}" and "${b.s}" overlap`); }));
  bad.push(...air(words, boxes(d.svg, css)));
  // marks
  const all = studies(s), box = new Map<string, Box[]>();
  for (const m of d.marks) { const b = { x: m.x, y: m.y, X: m.x + m.w, Y: m.y + m.h }, x = m.what === "lab" ? s.labs.map((l) => ({ id: `lab:${l.key}`, code: l.name })).find((q) => q.id === m.id) : all.find((q) => q.id === m.id); if (!x) { bad.push(`marks: "${m.id}" is no study`); continue; } if (b.x < -0.5 || b.y < -0.5 || b.X > page.X + 0.5 || b.Y > page.Y + 0.5) bad.push(`marks: ${x.code} is outside of the drawing`); if (m.w < 22 || m.h < 16 || (size.phone && m.h < 24)) bad.push(`marks: ${x.code} is too small to hit`); box.set(m.id, [...(box.get(m.id) || []), b]); }
  const flat = [...box].flatMap(([id, bs]) => bs.map((b) => ({ id, b }))), code = new Map(all.map((x) => [x.id, x.code]));
  flat.forEach((a, i) => flat.slice(i + 1).forEach((b) => { if (a.id !== b.id && meet(a.b, b.b, 2)) bad.push(`marks: ${code.get(a.id)} and ${code.get(b.id)} lie on each other`); }));
  for (const id of new Set(spill(boxes(d.svg, css), flat.map((f) => ({ id: f.id, ...f.b }))))) bad.push(`teams: the tiles of ${code.get(id)} run out of its box`);
  for (const w of words) for (const m of flat) if (w.of !== m.id && code.has(m.id) && meet(w, m.b, 2)) bad.push(`text: "${w.s}" runs into ${code.get(m.id)}`);
  const said = new Set(words.flatMap((w) => w.s.split(/[\s,.:()]+/)));
  for (const x of all) {
    if (x.state === "ended" && !d.marks.some((m) => m.id === x.id)) { if (!/\d+ ended early/.test(words.map((w) => w.s).join(" "))) bad.push(`text: ${x.code} ended early, but nothing says so`); continue; }   // what ended may be folded to its number
    if (x.teams && !["now", "past", "later"].some((k) => classes.get(x.id)?.has(`team${k}`))) bad.push(`teams: ${x.code} does not show that more than one team works on it, codeText() and codeWide() do`);
    if (!d.marks.some((m) => m.id === x.id && m.what === "study")) bad.push(`marks: the study ${x.code} is not there`); else if (!said.has(x.code)) bad.push(`text: the code ${x.code} cannot be read`);
    if (x.state === "wait" && !d.marks.some((m) => m.id === x.id && m.what === "question")) bad.push(`marks: the question of ${x.code} is not there`);
    const c = classes.get(x.id); if (!c) bad.push(`parts: nothing in the drawing has data-for of ${x.code}, so the frame cannot show that it is chosen`);
    else { if ((x.state === "wait") !== c.has("need")) bad.push(`state: ${x.code} ${x.state === "wait" ? "waits, but has no part with the class need" : "does not wait, but has the class need"}`); if ((x.state === "run") !== c.has("run")) bad.push(`state: ${x.code} ${x.state === "run" ? "runs, but has no part with the class run" : "does not run, but has the class run"}`); }
  }
  if (!s.waiting.length && classes.get("")?.has("need")) bad.push("state: nothing waits, but something has the class need");
  // names
  const have = new Set(words.flatMap((w) => tokens(w.s))), reads = (t: string) => tokens(t).every((w) => have.has(w));
  for (const l of s.labs) { if (!reads(l.name)) bad.push(`names: the lab ${l.name} is not named`); for (const i of new Set(l.studies.filter((x) => x.state === "wait" || x.state === "run").map((x) => x.stage))) if (!reads(l.stages[i].name) && !tips.some((t) => t.includes(l.stages[i].name))) bad.push(`names: the stage ${l.stages[i].name} of ${l.name} is not named, and a study waits or runs there`); }
  return { bad: [...new Set(bad)], d };
}

// ---------- all of it ----------
// A crowded drawing may have no room for the tiles of a project with more than one team. Then it is drawn again: with one tile that holds the
// number of teams, and as the last step with the code alone. The display area always says which teams they are.
export function fitting(draw: Draw, s: State, size: Size, css: string): Drawing {
  const first = draw(s, size), all = studies(s); if (!all.some((x) => x.teams)) return first;
  const fits = (d: Drawing) => { const { words } = read(d.svg), bs = boxes(d.svg, css), ms = d.marks.filter((m) => m.what !== "lab").map((m) => ({ id: m.id, x: m.x, y: m.y, X: m.x + m.w, Y: m.y + m.h }));
    return d.h > 0 && all.every((x) => x.state === "ended" || ms.some((m) => m.id === x.id)) && !ms.some((a, i) => a.x < -0.5 || a.X > size.w + 0.5 || ms.slice(i + 1).some((b) => a.id !== b.id && meet(a, b, 2))) && !words.some((a, i) => words.slice(i + 1).some((b) => meet(a, b)) || ms.some((m) => a.of !== m.id && meet(a, m, 2))) && !air(words, bs).length && !spill(bs, ms).length; };
  if (fits(first)) return first; for (const how of [{ tight: true }, { teams: undefined }]) { const d = draw({ ...s, labs: s.labs.map((l) => ({ ...l, studies: l.studies.map((x) => (x.teams ? { ...x, ...how } : x)) })) }, size); if (fits(d)) return d; } return first;
}
export async function check(dir: string, cases: Record<string, State>): Promise<string[]> {
  const bad = checkCode(dir); if (!existsSync(join(dir, "draw.ts"))) return bad;
  let draw: Draw; try { draw = (await import(join(dir, "draw.ts"))).default; } catch (e) { return [...bad, `code: draw.ts cannot be loaded: ${(e as Error).message}`]; }
  if (typeof draw !== "function") return [...bad, "code: draw.ts has no default function"];
  const css = existsSync(join(dir, "style.css")) ? readFileSync(join(dir, "style.css"), "utf8") : "", raw = draw; draw = (s, z) => fitting(raw, s, z, css);   // as the page draws it
  for (const z of SIZES) { const size: Size = { ...z, id: `t-${z.name}-` }, out: Record<string, string> = {};
    for (const [name, s] of Object.entries(cases)) { const { bad: b, d } = checkDrawing(draw, s, size, css); bad.push(...b.map((x) => `${name}, ${z.name}: ${x}`)); if (d) out[name] = d.svg;
      if (d) { const { bad: q, d: off } = checkDrawing(draw, { ...s, stopped: true }, size, css); bad.push(...q.map((x) => `${name} stopped, ${z.name}: ${x}`)); if (off?.svg === d.svg) bad.push(`${name}, ${z.name}: state: nobody can see that the factory is stopped`); } }
  }
  return [...new Set(bad)];
}
