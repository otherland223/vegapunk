// The ground floor: a plan of one building. See README.md in this folder for the idea and for how it grows.
import { back, headline, longest, money, n, plural, span, studies, text, wide, wrap, type Draw, type Lab, type Mark, type State, type Study, type Weight } from "../kit.ts";
import { FH, furniture, FW } from "./furniture.ts";

const rect = (c: string, x: number, y: number, w: number, h: number, more = "") => `<rect class="${c}" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"${more}/>`;
const line = (c: string, ...p: number[]) => `<path class="${c}" d="M${p.map(n).join(" ")}"/>`;
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), range = (k: number) => Array.from({ length: Math.max(0, k) }, (_, i) => i);
const live = (x: Study) => x.state === "wait" || x.state === "run", thick = (hours: number) => (hours < 24 ? 2.2 : hours < 24 * 14 ? 3.2 : 5);
const KIND = { decision: "Decision", fault: "Fault", signature: "Signature", start: "Start" };

// ---------- the rooms of one lab ----------
type Tag = { s: Study; x: number; y: number; w: number; h: number; label: string; lx: number; under?: string[] };
type Room = { i: number; x: number; y: number; w: number; h: number; up: boolean; beside: boolean; name: string[]; tags: Tag[] };
type Plan = { rooms: Room[]; co: number; cy: number };   // co: height of the corridor, cy: its upper edge
type Form = { tag: number; gap: number };
const tagW = (s: Study) => Math.max(27, wide(s.code, 12, 700) + 7), rounds = (s: Study) => (s.state === "done" || s.state === "ended" ? 0 : s.rounds[s.stage] || 0), halo = (k: number) => (k > 1 ? Math.min(k, 13) * 2.7 + 3 : 0);
const said = (s: Study) => (s.state === "done" ? s.answer : live(s) || s.state === "rest" ? s.short : "");
// What a room needs for its studies: a list with words beside the tags, or only tags in columns.
function hold(xs: Study[], h: number, f: Form, words: boolean): { w: number; list: boolean; cols: number } | null {
  if (!xs.length) return { w: 0, list: false, cols: 0 }; const step = f.tag + f.gap, rows = Math.floor((h + f.gap) / step); if (rows < 1) return null;
  const rings = xs.map((s) => halo(rounds(s)));
  if (words && xs.length <= rows && xs.some(said) && (xs.length === 1 || !rings.some(Boolean))) { const r = rings[0]; return { w: 7 + r + Math.max(...xs.map(tagW)) + r + 6 + longest(xs.map(said), 12, 600) + 5, list: true, cols: 1 }; }
  const cols = Math.ceil(xs.length / rows); return { w: cols * (Math.max(...xs.map(tagW)) + f.gap) - f.gap + 7, list: false, cols };
}
type Words = "all" | "answers" | "none";
const wordy = (xs: Study[], m: Words) => m === "all" || (m === "answers" && xs.every((s) => s.state === "done"));
function rooms(lab: Lab, W: number, H: number, f: Form): Plan | null {
  const N = lab.stages.length, at = lab.stages.map((_, i) => lab.studies.filter((s) => s.stage === i).sort((a, b) => Number(b.state === "wait") - Number(a.state === "wait") || Number(live(b)) - Number(live(a)))), lines = lab.studies.filter((s) => s.state === "wait").length, co = Math.min(46, Math.max(H > 150 ? 22 : H > 110 ? 17 : 13, H > 110 ? 9 + lines * 5 : 6 + lines * 3.8)), free = H - co;
  let best: { score: number; plan: Plan; words: Words } | null = null;
  // Every way to cut the row of stages in two is tried. Good is: many names can be read, answers stand beside the studies, and the rooms are alike
  for (const words of ["all", "answers", "none"] as Words[]) for (const share of [0.5, 0.44, 0.56, 0.38, 0.62, 0.32, 0.68]) for (const k of N < 2 ? [N] : range(N - 1).map((i) => i + 1)) {
    const parts = N < 2 ? [{ ids: range(N), h: free }] : [{ ids: range(k), h: free * share }, { ids: range(N - k).map((i) => i + k), h: free * (1 - share) }]; let names = 0, bad = false;
    const need = parts.map((p) => { const ws = p.ids.map((i) => {
        const strong = at[i].some(live) || i === N - 1, weight: Weight = strong ? 700 : 500, name = lab.stages[i].name, word = longest(name.split(/\s+/), 12, weight) + 11, cut = wrap(name, word - 11, 12, weight).length;
        const w = (lines: number, min: number) => { const c = lines * 13 + 14 <= p.h ? hold(at[i], p.h - 9 - lines * 13 - (at[i].length ? 2 : 0), f, wordy(at[i], words)) : null; return c ? Math.max(min, c.w) : 9e3; };
        const line = p.h >= 21 && (p.h < 42 || !at[i].length) ? hold(at[i], p.h - 5, f, false) : null, aside = line ? wide(name, 12, weight) + 11 + line.w : 9e3, named = Math.min(w(1, wide(name, 12, weight) + 11), w(cut, word), aside), bare = at[i].some(live) ? 9e3 : w(0, 20); return { named, bare, w: named, keep: Number(at[i].length > 0) + Number(i === N - 1) }; });
      let over = sum(ws.map((v) => v.w)) - W; while (over > 0) { const v = ws.filter((q) => q.w === q.named && q.bare < q.named).sort((a, b) => a.keep - b.keep || b.named - b.bare - (a.named - a.bare))[0]; if (!v) break; over -= v.named - v.bare; v.w = v.bare; }
      if (over > 0) bad = true; names += ws.filter((v) => v.w === v.named).length; return ws.map((v) => v.w); }); if (bad) continue;
    const slack = need.map((v) => W - sum(v)), score = names * 100 + (words === "all" ? 50 : words === "answers" ? 40 : 0) + Math.min(30, ...slack.map((v, i) => v / parts[i].ids.length)) - Math.abs(share - 0.5) * 60 - Math.abs(k - N / 2) * 7; if (best && score <= best.score) continue;
    const out: Room[] = []; let y = 0;
    parts.forEach((p, q) => { let x = 0; const weight = p.ids.map((i) => 1 + (at[i].length ? 0.5 : 0) + (at[i].some(live) ? 0.4 : 0)), all = sum(weight);
      p.ids.forEach((i, j) => { const w = need[q][j] + (slack[q] * weight[j]) / all; out.push({ i, x, y, w, h: p.h, up: q === 0, beside: false, name: [], tags: [] }); x += w; }); y += p.h + co; });
    best = { score, words, plan: { rooms: out, co, cy: parts[0].h } };
  }
  if (!best) return null;
  for (const r of best.plan.rooms) { const xs = at[r.i], hot = xs.some(live), weight: Weight = hot || r.i === N - 1 ? 700 : 500, name = lab.stages[r.i].name;
    for (const t of [[name], wrap(name, r.w - 9, 12, weight)]) if (longest(t, 12, weight) <= r.w - 8) { const c = hold(xs, r.h - 9 - t.length * 13 - (xs.length ? 2 : 0), f, false); if (c && c.w <= r.w + 0.01) { r.name = t; break; } }
    if (!r.name.length && r.h >= 21) { const c = hold(xs, r.h - 5, f, false); if (c && c.w + wide(name, 12, weight) + 11 <= r.w + 0.01) { r.name = [name]; r.beside = true; const cols = Math.max(c.cols, 1), tw = Math.max(0, ...xs.map(tagW)), rows = Math.ceil(xs.length / cols), y = r.y + (r.h - rows * (f.tag + f.gap) + f.gap) / 2;
        xs.forEach((s, j) => r.tags.push({ s, x: r.x + r.w - 5 - (cols - (j % cols)) * (tw + f.gap) + f.gap, y: y + Math.floor(j / cols) * (f.tag + f.gap), w: tw, h: f.tag, label: "", lx: 0 })); continue; } }
    const h = r.h - 9 - r.name.length * 13 - (xs.length ? 2 : 0), full = hold(xs, h, f, wordy(xs, best.words)), c = full && full.w <= r.w + 0.01 ? full : hold(xs, h, f, false)!; if (!xs.length) continue;
    const step = f.tag + f.gap, tw = Math.max(...xs.map(tagW)), cols = c.list ? 1 : Math.min(xs.length, Math.max(c.cols, Math.floor((r.w - 7 + f.gap) / (tw + f.gap)) >= xs.length ? xs.length : c.cols)), one = xs.length === 1, ring = halo(rounds(xs[0]));
    const gx = !c.list && cols > 1 && xs.some((s) => rounds(s) > 1) ? Math.min(26, (r.w - 7 - cols * tw) / (cols - 1)) : Math.min(8, cols > 1 ? (r.w - 7 - cols * tw) / (cols - 1) : 0), span0 = cols * tw + (cols - 1) * gx, from = c.list ? r.x + 7 + ring : r.x + (r.w - span0) / 2;
    const inset = Math.max(4, Math.min(h - (Math.ceil(xs.length / cols) * step - f.gap), one ? 11 : 6));
    xs.forEach((s, j) => { const row = Math.floor(j / cols), x = from + (j % cols) * (tw + gx), y = r.up ? r.y + r.h - inset - (row + 1) * step + f.gap : r.y + inset + row * step;
      const free = h - inset - f.tag - 4, u = one && !c.list && !r.up && rounds(s) < 2 && said(s) ? wrap(said(s), r.w - 12, 12, 600) : [], under = u.length && u.length * 14 <= free && longest(u, 12, 600) <= r.w - 11 ? u : [];
      r.tags.push({ s, under, x, y, w: tw, h: f.tag, label: c.list ? said(s) : "", lx: x + tw + ring + 6 }); }); }
  return best.plan;
}
const least = (lab: Lab, W: number, f: Form, from: number): number => { for (let h = from; h < 1500; h += 2) if (rooms(lab, W, h, f)) return h; return 1500; };

// ---------- drawing ----------
type Wing = { lab: Lab; x: number; y: number; w: number; h: number; left: boolean; title: string[]; plan: Plan };
type Way = { s: Study; from: [number, number]; corridor: number; wing: Wing; order: number };
function tagged(t: Tag, marks: Mark[], extra = ""): string {
  const { s } = t; marks.push({ id: s.id, what: "study", x: t.x, y: t.y, w: t.w, h: t.h });
  return `<g data-for="${s.id}" class="${s.state === "wait" ? "need" : s.state === "run" ? "run" : s.state}">${extra}${rect("tag", t.x, t.y, t.w, t.h)}${text(t.x + t.w / 2, t.y + t.h / 2 + 4.3, s.code, { size: 12, weight: s.state === "ended" ? 500 : 700, anchor: "middle" })}${t.label ? text(t.lx, t.y + t.h / 2 + 4.3, t.label, { size: 12, weight: 600, cls: "say" }) : ""}${(t.under || []).map((v, i) => text(t.x + t.w / 2, t.y + t.h + 15 + i * 14, v, { size: 12, weight: 600, anchor: "middle", cls: "say" })).join("")}</g>`;
}
// Rings around a study, one for each round. Each line ends at the edge of the free zone (a to b, c to d), so none runs into a name or into another study
function around(count: number, x: number, y: number, w: number, h: number, a: number, b: number, c: number, d: number): string {
  let out = ""; const ins = (px: number, py: number) => px >= a && px <= b && py >= c && py <= d;
  for (let q = 0; q < count; q++) { const e = 3 + q * 2.7, r = Math.min(4 + e * 0.8, h / 2 + e), x0 = x - e, x1 = x + w + e, y0 = y - e, y1 = y + h + e, u = Math.max(a, x0 + r), v = Math.min(b, x1 - r), s = Math.max(c, y0 + r), t = Math.min(d, y1 - r);
    for (const Y of [y0, y1]) if (Y >= c && Y <= d && v > u) out += `M${n(u)} ${n(Y)}H${n(v)}`; for (const X of [x0, x1]) if (X >= a && X <= b && t > s) out += `M${n(X)} ${n(s)}V${n(t)}`;
    for (const [cx, cy, sx, sy] of [[x0 + r, y0 + r, -1, -1], [x1 - r, y0 + r, 1, -1], [x1 - r, y1 - r, 1, 1], [x0 + r, y1 - r, -1, 1]]) { const ex = cx + sx * r, ey = cy + sy * r; if (ins(cx, ey) && ins(ex, cy)) { out += `M${n(cx)} ${n(ey)}A${n(r)} ${n(r)} 0 0 ${sx * sy < 0 ? 1 : 0} ${n(ex)} ${n(cy)}`; continue; }
      let on = false; for (let i = 0; i <= 8; i++) { const g = (i * Math.PI) / 16, px = cx + sx * r * Math.sin(g), py = cy + sy * r * Math.cos(g); if (ins(px, py)) { out += `${on ? "L" : "M"}${n(px)} ${n(py)}`; on = true; } else on = false; } } }
  return out ? `<path class="ring" d="${out}"/>` : "";
}
function wing(w: Wing, id: string, marks: Mark[], ways: Way[], trunk: boolean): { floor: string; top: string } {
  const { lab, plan: p } = w, N = lab.stages.length, cuts: number[][] = []; let floor = "", top = "";
  floor += rect("room", w.x, w.y, w.w, w.h) + rect("hall", w.x, w.y + p.cy, w.w, p.co);
  const outer = [...p.rooms].filter((r) => r.tags.some((t) => t.s.state === "wait")), way: { t: Tag; r: Room; x: number }[] = [];
  for (const r of outer) { const col = new Map<number, number>(); for (const t of r.tags.filter((q) => q.s.state === "wait")) { const c = col.get(t.x) || 0; col.set(t.x, c + 1); way.push({ t, r, x: t.x + t.w / 2 + (c ? (c % 2 ? 1 : -1) * Math.ceil(c / 2) * 6 : 0) }); } }
  // each line gets a lane of its own in the corridor, in the one order in which no two cross
  const far = (x: number) => (w.left ? -x : x); way.sort((a, b) => Number(b.r.up) - Number(a.r.up) || (a.r.up ? far(a.x) - far(b.x) : far(b.x) - far(a.x)));
  const lane = Math.min(5.5, (p.co - 6) / Math.max(1, way.length)); way.forEach((v, j) => ways.push({ s: v.t.s, from: [w.x + v.x, w.y + v.t.y + (v.r.up ? v.t.h : 0)], corridor: w.y + p.cy + p.co / 2 + (j - (way.length - 1) / 2) * lane, wing: w, order: j }));
  for (const r of p.rooms) {
    const x = w.x + r.x, y = w.y + r.y, xs = r.tags.map((t) => t.s), hot = xs.find((s) => s.state === "wait") || xs.find((s) => s.state === "run"), end = r.i === N - 1, block = xs.length ? Math.max(...r.tags.map((t) => t.y + t.h)) - Math.min(...r.tags.map((t) => t.y)) : 0, names = r.beside ? 0 : r.name.length * 13 + 5, ringOut = Math.max(0, ...r.tags.map((t) => halo(rounds(t.s)))), said2 = Math.max(0, ...r.tags.map((t) => (t.under || []).length * 14));
    if (hot) floor += rect(hot.state === "wait" ? "asks" : "works", x, y, r.w, r.h);
    const ringed = r.tags.filter((t) => rounds(t.s) > 1), near = r.tags.length ? (r.up ? r.y + r.h - Math.max(...r.tags.map((t) => t.y + t.h)) : Math.min(...r.tags.map((t) => t.y)) - r.y) : 0, signed = (t: Tag) => t.s.state === "run" && rounds(t.s) < 2 && r.h - names - block > 24 && !(t.under || []).length, used = block ? near + block + said2 + Math.max(r.tags.some(signed) ? 14 : 4, ringOut + 3) : 0, fh = r.beside ? 0 : r.h - names - used - (block ? 4 : 6), fw = r.w - 8;
    if (!end || (!xs.length && lab.stages[r.i].sign !== "rest")) { const k = Math.min(1.25, fw / FW, fh / FH); if (k >= 0.5) { const cy = r.up ? y + names + fh / 2 + 1 : y + r.h - names - fh / 2 - 1; floor += `<g class="kit">${furniture(lab.stages[r.i].sign, x + r.w / 2, cy, k, fw / k)}</g>`; } }
    else if (!xs.length && fh > 14 && fw > 66) floor += text(x + 7, r.up ? y + names + 14 : y + r.h - names - 6, "nothing yet", { size: 12, cls: "soft" });
    ringed.forEach((t) => { const q0 = r.tags.filter((v) => v !== t), mid = (lo: number, hi: number) => (lo + hi) / 2, x2 = Math.max(x + (r.beside ? wide(r.name[0], 12, 700) + 9 : 2), ...q0.filter((v) => v.x < t.x - 1).map((v) => w.x + mid(v.x + v.w, t.x))), x3 = Math.min(x + r.w - 2, ...q0.filter((v) => v.x > t.x + 1).map((v) => w.x + mid(v.x, t.x + t.w))), a = Math.max(r.up ? y + names : y + 2, ...q0.filter((v) => v.y < t.y - 1).map((v) => w.y + mid(v.y + v.h, t.y))), b = Math.min(r.up ? y + r.h - 2 : y + r.h - names, ...q0.filter((v) => v.y > t.y + 1).map((v) => w.y + mid(v.y, t.y + t.h)));
      floor += `<g data-for="${t.s.id}" class="rings ${t.s.state === "wait" ? "need" : t.s.state === "run" ? "run" : "rest"}">${around(Math.min(rounds(t.s), 13), w.x + t.x, w.y + t.y, t.w, t.h, x2, x3, a, b)}</g>`; });
    r.name.forEach((t, j) => { top += text(x + 6, r.beside ? y + r.h / 2 + 4.3 : r.up ? y + 15 + j * 13 : y + r.h - 7 - (r.name.length - 1 - j) * 13, t, { size: 12, weight: hot || end ? 700 : 500 }); });
    for (const t of r.tags) { const q = { ...t, x: t.x + w.x, y: t.y + w.y, lx: t.lx + w.x }, up = r.up ? -1 : 1, px = q.x + 6, py = up < 0 ? q.y - 7 : q.y + q.h + 7;
      top += tagged(q, marks, t.s.state === "run" && signed(t) ? `<g class="beats"><circle class="who" cx="${n(px)}" cy="${n(py)}" r="3.7"/>${line("arm", px + 3.7, py, px + 9, py)}</g>` : ""); }
    // the door stands where the line goes out, or at the end of the room
    const wy = r.up ? y + r.h : y, out = way.filter((v) => v.r === r).map((v) => w.x + v.x), d = Math.min(13, p.co * 0.46, r.w * 0.4), a = out.length ? Math.min(...out) - 7 : x + r.w - d - 6, b = out.length ? Math.max(...out) + 7 : a + d, dir = r.up ? 1 : -1;
    top += line("wall", x, wy, a, wy) + line("wall", b, wy, x + r.w, wy); if (!out.length) top += line("leaf", b, wy, b, wy + dir * d) + `<path class="swing" d="M${n(a)} ${n(wy)}A${n(d)} ${n(d)} 0 0 ${r.up ? 0 : 1} ${n(b)} ${n(wy + dir * d)}"/>`;
    if (r.x > 0.5) top += line("wall", x, y, x, y + r.h);
    const oy = r.up ? w.y : w.y + w.h, m = Math.max(1, Math.round(r.w / 74)), len = Math.min(34, r.w / m - 14); if (len > 8) for (const q of range(m)) cuts.push([x + (r.w * (q + 0.5)) / m - len / 2, oy, len]);
  }
  // outer walls, with the windows cut in
  const inner = w.left ? w.x + w.w : w.x, away = w.left ? w.x : w.x + w.w, c0 = w.y + p.cy, c1 = c0 + p.co, open = trunk ? w.x : inner, shut = trunk ? w.x + w.w : away;
  top += line("outer", w.x - 2, w.y, w.x + w.w + 2, w.y) + line("outer", w.x - 2, w.y + w.h, w.x + w.w + 2, w.y + w.h) + line("outer", shut, w.y, shut, w.y + w.h) + line("outer", open, w.y, open, c0) + line("outer", open, c1, open, w.y + w.h);
  top += cuts.map(([x, y, l]) => rect("glass", x, y - 2, l, 4) + line("pane", x, y, x + l, y)).join("") + (p.co > 15 ? rect("glass", shut - 2, c0 + 4, 4, p.co - 8) + line("pane", shut, c0 + 4, shut, c1 - 4) : "");
  // the name of the lab, over its wing
  const k = (q: Study["state"]) => lab.studies.filter((s) => s.state === q).length, a = k("wait"), b = k("run"), state = [a ? `${a} ${a === 1 ? "waits" : "wait"}` : "", b ? `${b} ${b === 1 ? "runs" : "run"}` : "", !b && lab.busy ? "at work on ideas" : ""].filter(Boolean).join(", ") || "at rest", last = w.title[w.title.length - 1];
  w.title.forEach((t, j) => { top += text(w.x + (w.left ? 0 : 7), w.y - 7 - (w.title.length - 1 - j) * 16, t, { size: 14, weight: 700 }); });
  if (wide(last, 14, 700) + wide(state, 12, 600) + 24 <= w.w) top += text(w.x + w.w - (w.left ? 7 : 0), w.y - 7, state, { size: 12, weight: a || b ? 600 : 500, anchor: "end", cls: a ? "" : b ? "blue" : "soft" });
  return { floor, top };
}

// ---------- the desk: any number of questions ----------
type Sheet = { s: Study; x: number; y: number; w: number; h: number; lines: string[]; fs: number; side: -1 | 1 };
const age = (s: State, x: Study) => (x.since ? span(s.now - x.since) : ""), ask = (x: Study) => x.question?.text || (x.question ? KIND[x.question.kind] : "");
const HEAD = 19, sheetH = (l: number, fs = 12) => HEAD + (l ? l * fs * 1.21 + 8 : 0);
function desk(s: State, L: Way[], R: Way[], x: number, w: number, y: number, h: number, you: number): { sheets: Sheet[]; mid: number; top: number; bottom: number; lefts: Way[]; rights: Way[] } {
  const G = 6, rank = (v: Way) => s.waiting.indexOf(v.s.id), build = (cols: Way[][], cw: number, full: boolean, fs = 12): Sheet[][] | null => {
    const words = cols.map((c) => c.map((v) => wrap(ask(v.s), cw - 14, fs, 600))), show = cols.map((c) => c.map(() => full)), part = (lower: boolean) => Math.max(0, ...cols.map((c, ci) => sum(c.map((_, i) => (i >= Math.ceil(c.length / 2)) === lower ? sheetH(show[ci][i] ? words[ci][i].length : 0, fs) + G : 0)))), fits = () => part(false) + part(true) + G * 2 + you <= h;
    if (full) { if (!fits()) return null; } else for (const v of cols.flat().sort((a, b) => rank(a) - rank(b))) { const c = cols.findIndex((q) => q.includes(v)), i = cols[c].indexOf(v); show[c][i] = true; if (!fits()) show[c][i] = false; }
    return cols.map((c, ci) => c.map((v, i) => ({ s: v.s, x: 0, y: 0, w: cw, h: sheetH(show[ci][i] ? words[ci][i].length : 0, fs), fs, lines: show[ci][i] ? words[ci][i] : [], side: v.wing.left ? -1 : 1 }))); };
  // one column in the order of the state, as far as the lines allow it
  const one: Way[] = [], a = [...L], b = [...R]; while (a.length || b.length) one.push(!b.length || (a.length && rank(a[0]) < rank(b[0])) ? a.shift()! : b.shift()!);
  let sheets = [16, 15, 14, 13, 12].reduce<Sheet[][] | null>((a, fs) => a || build([one], w - G * 2, true, fs), null) || (sum(one.map(() => HEAD + G)) + G * 2 + you <= h ? build([one], w - G * 2, false) : null), lefts = L, rights = R; const two = (w - G * 3) / 2;
  if (!sheets) { const over: Way[] = []; lefts = [...L]; rights = [...R];   // two columns; what is too much on one side goes round the desk to the other
    while (lefts.length - rights.length - over.length > 1) over.unshift(lefts.shift()!); if (over.length) rights = [...over, ...rights]; else { while (rights.length - lefts.length - over.length > 1) over.unshift(rights.shift()!); lefts = [...over, ...lefts]; }
    sheets = build([lefts, rights], two, true) || build([lefts, rights], two, false)!; sheets[0].forEach((q) => { q.side = -1; }); sheets[1].forEach((q) => { q.side = 1; }); }
  const half = sheets.map((c) => { let k = Math.ceil(c.length / 2); return [c.slice(0, k), c.slice(k)]; }), tall = (c: Sheet[]) => sum(c.map((q) => q.h + G)), above = Math.max(0, ...half.map((c) => tall(c[0]))), below = Math.max(0, ...half.map((c) => tall(c[1]))), total = above + below + you + G * 2, space = Math.max(0, h - total);
  const top = y + Math.min(space / 2, space), mid = top + G + above;
  half.forEach((c, i) => { const cx = x + G + i * (two + G); let q = mid - tall(c[0]); for (const t of c[0]) { t.x = cx; t.y = q; q += t.h + G; } q = mid + you + G; for (const t of c[1]) { t.x = cx; t.y = q; q += t.h + G; } });
  return { sheets: sheets.flat(), mid, top, bottom: top + total, lefts, rights };
}
function paper(q: Sheet, s: State, marks: Mark[]): string {
  marks.push({ id: q.s.id, what: "question", x: q.x, y: q.y, w: q.w, h: q.h }); const when = age(s, q.s), room = q.w - 14 - wide(q.s.code, 13, 700) - 8;
  return `<g data-for="${q.s.id}" class="need">${rect("sheet", q.x, q.y, q.w, q.h)}${rect("strip", q.x, q.y, q.w, HEAD)}${text(q.x + 7, q.y + 14, q.s.code, { size: 13, weight: 700, cls: "on" })}${when && wide(when, 12, 600) <= room ? text(q.x + q.w - 7, q.y + 14, when, { size: 12, weight: 600, anchor: "end", cls: "on" }) : ""}${q.lines.map((t, i) => text(q.x + 7, q.y + HEAD + 3 + q.fs + i * q.fs * 1.21, t, { size: q.fs, weight: 600 })).join("")}</g>`;
}
function seat(x: number, y: number, w: number, h: number, waits: boolean): string {   // the inner side of the desk, where you sit
  const c = h / 2 - 1, r = Math.min(12, h / 2 - 7), tx = x + w / 2 - 34, side = (w - 128) / 2 - 12; let g = rect("well", x + w / 2 - 64, y + 1, 128, h - 2);
  g += `<g class="chair${waits ? " hot" : ""}"><circle cx="${n(tx)}" cy="${n(y + c)}" r="${n(r - 1)}"/><path class="rest" d="M${n(tx - r - 1)} ${n(y + c + 3)}A${n(r + 1)} ${n(r + 1)} 0 0 0 ${n(tx + r + 1)} ${n(y + c + 3)}"/><path d="M${n(tx - r - 3)} ${n(y + c - 6)}v10M${n(tx + r + 3)} ${n(y + c - 6)}v10"/></g>${text(tx + r + 15, y + c + 7, "You", { size: 20, weight: 700 })}`;
  if (side > 22) { const a = x + 9, b = x + w - 9 - side, t = y + 5, k = h - 10; g += `<g class="kit">${rect("", a, t, side, k)}${range(Math.floor((k - 6) / 6)).map((i) => line("", a + 5, t + 7 + i * 6, a + side - 5 - (i % 2) * 8, t + 7 + i * 6)).join("")}${rect("deep", b, t, side, k * 0.62)}${rect("", b + 3, t + 3, side - 6, k * 0.62 - 6)}${rect("", b + 4, t + k * 0.72, side - 8, k * 0.26)}</g>`; }
  return g;
}

// ---------- what all labs share ----------
function shared(s: State, x: number, y: number, w: number, h: number, upper: boolean): string {
  const half = w / 2, id = (v: number, by: number, most: number) => range(Math.min(v, most)).map((i) => [i % by, Math.floor(i / by)]); let g = rect("room", x, y, w, h);
  if (upper) { const d = s.record.data, fit = (c: number) => Math.floor((half - 14) / c) * Math.floor((h - 26) / c), c = [17, 15, 13, 11.5].find((v) => (d || 0) <= fit(v)) || 9.6, by = Math.floor((half - 14) / c), rows = Math.floor((h - 26) / c);
    if (d !== null) g += text(x + 9, y + 16, plural(d, "data set"), { size: 12, weight: 700 }) + (d <= by * rows ? `<g class="kit dark">${id(d, by, 200).map(([i, j]) => `<circle cx="${n(x + 9 + c * (i + 0.42))}" cy="${n(y + 23 + c * (j + 0.42))}" r="${n(c * 0.38)}"/><circle cx="${n(x + 9 + c * (i + 0.42))}" cy="${n(y + 23 + c * (j + 0.42))}" r="${n(c * 0.13)}"/>`).join("")}</g>` : "");
    else g += `<g class="kit">${furniture("shelf", x + half / 2, y + h / 2, Math.min(1, (h - 12) / FH), 60)}</g>`;
    const week = sum(s.record.days), most = Math.max(...s.record.days, 1), bh = h - 43, bw = Math.min(12, (half - 20) / s.record.days.length - 3), bx = x + half + 9; g += text(bx, y + 16, plural(s.record.runs, "run"), { size: 12, weight: 700 }) + text(bx, y + 31, wide(`${money(week)} in 7 days`, 12) < half - 14 ? `${money(week)} in 7 days` : money(week), { size: 12, cls: "soft" });
    if (bh > 8) g += s.record.days.map((v, i) => rect("bar", bx + i * (bw + 3), y + h - 6 - (v / most) * bh, bw, Math.max(0.8, (v / most) * bh))).join("");
    return g + line("wall", x + half, y, x + half, y + h); }
  const words = wrap(s.stopped ? "Runner stopped" : "The runner", half - 58, 12, 700), r = Math.min(19, h / 2 - 7, (half - longest(words, 12, 700) - 27) / 2), cx = x + half - r - 8, cy = y + h / 2, turns = s.running.length && !s.stopped; g += rect(s.stopped ? "halted" : "core", x, y, half, h);
  g += `<g class="wheel${s.stopped ? " off" : ""}"><g${turns ? ' class="turns"' : ""}><circle cx="${n(cx)}" cy="${n(cy)}" r="${n(r)}"/><circle cx="${n(cx)}" cy="${n(cy)}" r="${n(r * 0.26)}"/>${range(8).map((i) => { const a = (i * Math.PI) / 4; return line("", cx + r * 0.26 * Math.cos(a), cy + r * 0.26 * Math.sin(a), cx + r * Math.cos(a), cy + r * Math.sin(a)); }).join("")}</g>${s.stopped ? line("bolt", cx - r - 5, cy + r + 2, cx + r + 5, cy - r - 2) : ""}</g>`;
  const cls = s.stopped ? "" : "inv"; g += words.map((t, i) => text(x + 9, y + 17 + i * 15, t, { size: 12, weight: 700, cls })).join("");
  const { ready, held } = s.queue, all = ready + held, by = Math.floor((half - 16) / 8), rows = Math.floor((h - 41) / 10), qx = x + half + 9;
  g += text(qx, y + 16, plural(ready, "task") + " ready", { size: 12, weight: 700 }) + text(qx, y + 31, held ? `${held.toLocaleString("en-US")} on hold` : "none on hold", { size: 12, cls: "soft" });
  if (all <= by * rows) g += id(all, by, 400).map(([i, j]) => rect(j * by + i < ready ? "task go" : "task", qx + i * 8, y + 38 + j * 10, 5.6, 7)).join("");
  return g + line("wall", x + half, y, x + half, y + h);
}
function outside(s: State, x: number, y: number, w: number, h: number, marks: Mark[], f: Form): string {   // a hut in front of the building
  let g = rect("plot", x, y, w, h), cx = x + 9, cy = y + (h < 40 ? h / 2 - f.tag / 2 : 24); const name = "Outside", one = h < 40; g += text(x + 9, one ? y + h / 2 + 4.3 : y + 16, name, { size: 12, weight: 700 }); if (one) cx += wide(name, 12, 700) + 10;
  const from = cx; for (const [i, q] of s.outside.entries()) { const tw = tagW(q), lw = s.outside.length < 4 && q.answer ? wide(q.answer, 12, 600) + 6 : 0, label = cx + tw + lw + 6 <= x + w ? q.answer : ""; if (cx + tw > x + w - 4 && i) { cx = from; cy += f.tag + 3; }
    g += tagged({ s: q, x: cx, y: cy, w: tw, h: f.tag, label: lw ? label : "", lx: cx + tw + 6 }, marks); cx += tw + (lw && label ? lw + 12 : 4); }
  return g;
}
function plot(x: number, y: number, w: number, h: number, words: string): string {   // ground that waits for a lab: the outline of a wing, not built
  const c = Math.min(24, h * 0.13), m = y + h / 2; return rect("plot", x, y, w, h) + (h > 110 ? line("plan", x, m - c / 2, x + w, m - c / 2) + line("plan", x, m + c / 2, x + w, m + c / 2) + [1, 2, 3, 4].map((i) => line("plan", x + (w * i) / 5, y, x + (w * i) / 5, m - c / 2) + line("plan", x + (w * i) / 5, m + c / 2, x + (w * i) / 5, y + h)).join("") : "") + text(x + w / 2, m + 4.3, words, { size: 12, anchor: "middle", weight: 600, cls: "soft" });
}
const hutH = (s: State, w: number, f: Form) => { if (!s.outside.length) return 0; const per = Math.max(1, Math.floor((w - 80) / (Math.max(...s.outside.map(tagW)) + 4))); return s.outside.length <= per ? f.tag + 12 : 28 + Math.ceil(s.outside.length / Math.max(1, Math.floor((w - 14) / (Math.max(...s.outside.map(tagW)) + 4)))) * (f.tag + 3); };
const titles = (l: Lab, w: number) => wrap(`${l.name}${l.note ? `, ${l.note}` : ""}`, w, 14, 700);
const route = (id: string, w: number, p: number[]) => `<g data-for="${id}" class="need">${line("under", ...p).replace("<path", `<path stroke-width="${w + 3}"`)}${line("way", ...p).replace("<path", `<path stroke-width="${w}"`)}</g>`;
const label = (s: State) => { const h = headline(s); return `A floor plan of the factory. ${h.waits}. ${h.runs}. ${plural(s.labs.length, "lab")}, ${plural(studies(s).length, "study", "studies")}.`; };
const late = (s: State, x: Study) => thick((s.now - (x.since || s.now)) / 3600);

// ---------- one building ----------
function building(s: State, W: number, H: number, id: string): { svg: string; marks: Mark[]; h: number } {
  const f: Form = { tag: 16, gap: 2.4 }, marks: Mark[] = [], labs = s.labs, rowsN = Math.max(1, Math.ceil(labs.length / 2)), hot = s.waiting.length, HW = Math.round(Math.max(236, Math.min(330, W * (hot > 6 ? 0.33 : hot > 4 ? 0.315 : 0.292)))), WW = (W - HW - 8) / 2, x0 = 4 + WW, x1 = x0 + HW, TOP = 4;
  // rows of wings, both sides alike; each as high as it needs, the rest is shared
  const at = range(rowsN).map((r) => [labs[r], labs[r + rowsN]].filter(Boolean)), tt = at.map((r) => Math.max(16, ...r.map((l) => titles(l, WW).length * 16)) + 7), cap = 262;
  const small = at.map((r) => Math.max(56, ...r.map((l) => least(l, WW, f, 56)))), room = H - TOP - sum(tt); let hs = small; const nice = (v: number) => small.map((m) => Math.max(m, Math.min(cap, v)));
  for (let v = 56; v <= cap; v += 1) if (sum(nice(v)) <= room) hs = nice(v); const wingsH = sum(hs) + sum(tt), height = Math.max(Math.min(H, Math.max(wingsH + 90, 360 + hot * 92)), wingsH + TOP);
  const hut = hutH(s, HW, f), spare = labs.length % 2 === 1, hutIn = spare && hut > 0, crown = 44, y0 = crown, y1 = height - 3 - (hut && !hutIn ? hut + 7 : 0), up = Math.min(hot > 6 ? 66 : 92, Math.max(48, (y1 - y0) * (hot > 6 ? 0.115 : 0.14))), lo = up + 2;
  let y = TOP + Math.max(0, (height - TOP - 3 - wingsH) / 2), floor = "", top = ""; const ways: Way[] = [], wings: Wing[] = [];
  at.forEach((r, i) => { y += tt[i]; [0, 1].forEach((side) => { const l = side ? labs[i + rowsN] : labs[i], x = side ? x1 : 4;
    if (l) { const w: Wing = { lab: l, x, y, w: WW, h: hs[i], left: !side, title: titles(l, WW), plan: rooms(l, WW, hs[i], f)! }; wings.push(w); const g = wing(w, `${id}w${i}${side}`, marks, ways, false); floor += g.floor; top += g.top; }
    else { if (hutIn && side) { floor += outside(s, x + 10, y, WW - 10, Math.max(hut, 34), marks, f); } const py = hutIn && side ? y + Math.max(hut, 34) + 7 : y, ph = y + hs[i] - py; if (ph > 26) floor += plot(x + (side ? 10 : 0), py, WW - 10, ph, "Room for a lab"); } });
    y += hs[i]; });
  // the hall
  const hy0 = y0 + up, hy1 = y1 - lo; floor += rect("room", x0, y0, HW, y1 - y0); let grid = ""; for (let gx = x0 + 22; gx < x1 - 4; gx += 22) grid += `M${n(gx)} ${n(y0)}V${n(y1)}`; for (let gy = y0 + 22; gy < y1 - 4; gy += 22) grid += `M${n(x0)} ${n(gy)}H${n(x1)}`; floor += `<path class="grid" d="${grid}"/>`;
  const L = ways.filter((v) => v.wing.left).sort((a, b) => a.corridor - b.corridor), R = ways.filter((v) => !v.wing.left).sort((a, b) => a.corridor - b.corridor), STEP = hot > 6 || W < 900 ? 4.4 : 5.6, most = Math.max(L.length, R.length), pad = (k: number) => Math.max(17, Math.min(k, 12) * STEP + 11), even = hot > 12 ? Math.ceil(hot / 2) : 0, pl = pad(Math.max(L.length, hot > 6 ? even : most)), pr = pad(Math.max(R.length, hot > 6 ? even : most)), dx = x0 + pl, dw = HW - pl - pr;
  floor += shared(s, dx, y0, dw, up, true) + shared(s, dx, y1 - lo, dw, lo, false);
  const over = Math.max(0, Math.floor(Math.abs(L.length - R.length) / 2)), pass = hot > 12 ? over * 4.4 + 12 : 10, d = desk(s, L, R, dx, dw, hy0 + pass, hy1 - hy0 - pass - 9, 44);
  floor += rect("desk", dx, d.top, dw, d.bottom - d.top) + rect("rim", dx + 3, d.top + 3, dw - 6, d.bottom - d.top - 6) + (hot ? seat(dx, d.mid, dw, 44, true) : "");
  if (!hot) { const m = Math.min(2, Math.floor((hy1 - hy0 - 110) / 2 / 58)), t = d.mid - m * 58 - 6, all = 44 + m * 116 + 12; floor += rect("desk", dx, t, dw, all) + rect("rim", dx + 3, t + 3, dw - 6, all - 6) + range(m).map((i) => rect("free", dx + 6, d.mid - (i + 1) * 58 + 2, dw - 12, 50) + rect("free", dx + 6, d.mid + 50 + i * 58, dw - 12, 50)).join("") + seat(dx, d.mid, dw, 44, false); }
  // Lanes in the hall. Of two lines that go down the upper one keeps nearer to the desk, of two that go up the lower one: so no two ever cross
  const sheet = new Map(d.sheets.map((q) => [q.s.id, q])), single = d.sheets.every((q) => q.w > dw * 0.6);
  for (const left of [true, false]) { const xs = left ? L : R, far = (v: Way) => !single && sheet.get(v.s.id)!.side !== (left ? -1 : 1), away = xs.filter(far), guests = (left ? R : L).filter((v) => !single && sheet.get(v.s.id)!.side === (left ? -1 : 1)).length, step = Math.min(STEP, ((left ? pl : pr) - 10) / Math.max(1, xs.length + guests)), there = Math.min(STEP, ((left ? pr : pl) - 10) / Math.max(1, (left ? R : L).length + away.length)), edge = left ? dx : dx + dw, dir = left ? -1 : 1;
    const own = xs.map((v) => { const q = sheet.get(v.s.id)!; return { v, q, ty: far(v) ? hy0 + 6 + away.indexOf(v) * 4.4 : q.y + HEAD / 2 }; }), down = own.filter((o) => o.ty > o.v.corridor), rise = own.filter((o) => o.ty <= o.v.corridor).reverse();
    for (const o of own) { const i = Math.max(down.indexOf(o), rise.indexOf(o)), lx = edge + dir * (6 + (guests + i) * step), start = [o.v.from[0], o.v.from[1], o.v.from[0], o.v.corridor, lx, o.v.corridor, lx, o.ty];
      if (far(o.v)) { const bx = left ? dx + dw + 6 + (away.length - 1 - away.indexOf(o.v)) * there : dx - 6 - (away.length - 1 - away.indexOf(o.v)) * there, y = o.q.y + HEAD / 2; floor += route(o.v.s.id, late(s, o.v.s), [...start, bx, o.ty, bx, y, left ? o.q.x + o.q.w : o.q.x, y]); }
      else floor += route(o.v.s.id, late(s, o.v.s), [...start, left ? o.q.x : o.q.x + o.q.w, o.ty]); } }
  top += d.sheets.map((q) => paper(q, s, marks)).join("");
  // walls of the hall, open where a corridor comes in
  for (const left of [true, false]) { const x = left ? x0 : x1; let from = y0; for (const q of wings.filter((v) => v.left === left)) { const a = q.y + q.plan.cy, b = a + q.plan.co; if (b <= y0 || a >= y1) continue; if (a > from) top += line("outer", x, from, x, a); from = Math.max(from, b); } top += line("outer", x, from, x, y1); }
  const dA = dx + dw * 0.18, dB = dx + dw * 0.82, D = 16; for (const wy of [hy0, hy1]) top += line("wall", dx, wy, dA, wy) + line("wall", dA + D, wy, dB - D, wy) + line("wall", dB, wy, dx + dw, wy); for (const wx of [dx, dx + dw]) top += line("wall", wx, y0, wx, hy0) + line("wall", wx, hy1, wx, y1);
  top += line("outer", x0 - 2, y0, x1 + 2, y0) + line("outer", x0 - 2, y1, x1 + 2, y1); if (hut && !hutIn) top += outside(s, x0, y1 + 7, HW, hut, marks, f);
  const h = headline(s); top += text((x0 + x1) / 2, 17, h.waits, { size: 17, weight: 700, anchor: "middle" }) + text((x0 + x1) / 2, 35, h.runs, { size: 13, weight: 600, anchor: "middle", cls: s.running.length && !s.stopped ? "blue" : "soft" });
  return { svg: floor + top, marks, h: height };
}

// ---------- a phone: the same building, one wing under the other, with one main corridor along its side ----------
function tower(s: State, W: number, id: string): { svg: string; marks: Mark[]; h: number } {
  const f: Form = { tag: 24, gap: 4 }, marks: Mark[] = [], ways: Way[] = [], CW = 24, x0 = CW + 2, WW = W - x0 - 3, h = headline(s); let floor = "", top = text(0, 18, h.waits, { size: 19, weight: 700 }) + text(0, 38, h.runs, { size: 14, weight: 600, cls: s.running.length && !s.stopped ? "blue" : "soft" });
  const y0 = 50, deskY = y0 + 12, asked = s.waiting.map((v) => studies(s).find((x) => x.id === v)!).filter(Boolean), dx = x0 + 6, dw = WW - 12;
  const sheets: Sheet[] = []; let y = deskY + 50; for (const q of asked) { const lines = wrap(ask(q), dw - 30, 14, 600); sheets.push({ s: q, x: dx + 8, y, w: dw - 16, h: Math.max(sheetH(lines.length, 14), 26), lines, fs: 14, side: -1 }); y += sheets[sheets.length - 1].h + 8; }
  const dEnd = y + (asked.length ? 0 : 4), SH = 64, a0 = dEnd + 14, a1 = a0 + SH, hallEnd = a1 + SH; y = hallEnd; const wings: Wing[] = [];
  s.labs.forEach((l, i) => { const t = titles(l, WW), H = least(l, WW, f, 176), w: Wing = { lab: l, x: x0, y: y + t.length * 16 + 12, w: WW, h: H, left: false, title: t, plan: rooms(l, WW, H, f)! }; wings.push(w); y = w.y + H; });
  if (!s.labs.length) { floor += plot(x0 + 8, y + 12, WW - 8, 130, "Room for a lab"); y += 144; }
  const end = s.labs.length ? y : hallEnd; floor += rect("room", 2, y0, W - 5, hallEnd - y0) + rect("hall", 2, y0, CW, end - y0) + rect("desk", dx, deskY, dw, dEnd - deskY) + rect("rim", dx + 3, deskY + 3, dw - 6, dEnd - deskY - 6) + seat(dx, deskY + 5, dw, 40, asked.length > 0) + shared(s, x0, a0, WW, SH, true) + shared(s, x0, a1, WW, SH, false);
  wings.forEach((w, i) => { const g = wing(w, `${id}w${i}`, marks, ways, true); floor += g.floor; top += g.top; });
  const tx = 2 + CW / 2; const runs: [string, string][] = []; for (const v of ways) { const q = sheets.find((p) => p.s.id === v.s.id)!; const g = route(v.s.id, late(s, v.s), [v.from[0], v.from[1], v.from[0], v.corridor, tx, v.corridor, tx, q.y + HEAD / 2, q.x, q.y + HEAD / 2]), cut = g.indexOf("<path", g.indexOf("<path") + 1), open = g.slice(0, g.indexOf("<path")); runs.push([g.slice(0, cut) + "</g>", open + g.slice(cut)]); }
  floor += runs.map((v) => v[0]).join("") + runs.map((v) => v[1]).join("");
  top += sheets.map((q) => paper(q, s, marks)).join("");
  top += line("wall", x0, a0, x0 + WW, a0) + line("wall", x0, a1, x0 + WW, a1) + line("wall", x0, a0, x0, hallEnd) + line("outer", 0, y0, W - 1, y0) + line("outer", 2, y0, 2, end) + line("outer", W - 3, y0, W - 3, hallEnd) + line("outer", x0, hallEnd, W - 1, hallEnd) + line("outer", 0, end, x0, end); let from = hallEnd;
  for (const w of wings) { top += line("outer", x0, from, x0, w.y + 1); from = w.y + w.h - 1; } y += 4;
  if (s.outside.length) { const hh = Math.max(hutH(s, WW, f), 38); floor += outside(s, x0, y + 8, WW, hh, marks, f); y += hh + 10; }
  return { svg: floor + top, marks, h: y + 2 };
}

// The page has classes of its own with short names. So each class that is only for the paint of this view starts with "gf-"
const COMMON = new Set(["need", "run", "sel", "turns", "beats"]), own = (svg: string) => svg.replace(/ class="([^"]*)"/g, (_, v: string) => (v.trim() ? ` class="${v.trim().split(/\s+/).map((c) => (COMMON.has(c) ? c : `gf-${c}`)).join(" ")}"` : ""));
const plan: Draw = (s, size) => {
  if (size.phone) { const d = tower(s, size.w, size.id); return { ...d, label: label(s) }; }
  // the picture to keep is the same plan, larger. A factory with more labs than fit is drawn smaller as a whole
  const base = Math.max(1, size.w / 1180), d0 = building(s, size.w / base, size.h / base, size.id), k = Math.min(1, size.h / base / d0.h) * base, d = k === base ? d0 : building(s, size.w / k, size.h / k, size.id), q = Math.min(k, size.h / d.h), dx = (size.w - (size.w / k) * q) / 2;
  if (q === 1) return { ...d, label: label(s) };
  return { h: Math.min(size.h, d.h * q), label: label(s), svg: `<g transform="translate(${n(dx)} 0) scale(${q})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: dx + m.x * q, y: m.y * q, w: m.w * q, h: m.h * q })) };
};
const draw: Draw = (s, size) => { const d = plan(s, size); return { ...d, svg: own(d.svg) }; };
export default draw;
