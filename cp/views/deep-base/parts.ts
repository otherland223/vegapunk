// The small parts of the drawing: studies, sheets with questions, how much room a stage needs, and furniture seen from the front.
import { codeText, codeWide, back, longest, n, plural, span, text, wide, wrap, type Lab, type Mark, type Sign, type State, type Study, type Weight } from "../kit.ts";

export const rect = (c: string, x: number, y: number, w: number, h: number, more = "") => `<rect class="${c}" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"${more}/>`;
export const line = (c: string, ...p: number[]) => `<path class="${c}" d="M${p.map(n).join(" ")}"/>`;
export const poly = (c: string, ...p: number[]) => `<path class="${c}" d="M${p.map(n).join(" ")}Z"/>`;
export const oval = (c: string, x: number, y: number, a: number, b = a) => `<ellipse class="${c}" cx="${n(x)}" cy="${n(y)}" rx="${n(a)}" ry="${n(b)}"/>`;
export const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), range = (k: number) => Array.from({ length: Math.max(0, Math.floor(k)) }, (_, i) => i), clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
export const live = (x: Study) => x.state === "wait" || x.state === "run", rounds = (s: Study) => (s.state === "done" || s.state === "ended" ? 0 : back(s));
export const thick = (s: State, x: Study) => { const h = (s.now - (x.since || s.now)) / 3600; return h < 24 ? 1.6 : h < 24 * 14 ? 2.4 : 3.4; };
export const said = (s: Study) => (s.state === "done" ? s.answer : live(s) || s.state === "rest" ? s.short : ""), tagW = (s: Study) => Math.max(27, codeWide(s, 12) + 7);
const KIND = { decision: "Decision", fault: "Fault", signature: "Signature", start: "Start" };
export const ask = (x: Study) => x.question?.text || (x.question ? KIND[x.question.kind] : ""), age = (s: State, x: Study) => (x.since ? span(s.now - x.since) : "");
export const cls = (s: Study) => (s.state === "wait" ? "need" : s.state === "run" ? "run" : s.state);

// ---------- studies ----------
export type Form = { tag: number; gap: number; bend: number; low?: boolean };   // bend: how square a vault or an arch is
export type Tag = { s: Study; x: number; y: number; w: number; h: number; label: string; lx: number };
export function tagged(t: Tag, marks: Mark[], extra = ""): string {
  const { s } = t; marks.push({ id: s.id, what: "study", x: t.x, y: t.y, w: t.w, h: t.h });
  return `<g data-for="${s.id}" class="${cls(s)}">${extra}${rect("tag", t.x, t.y, t.w, t.h)}${codeText(t.x + t.w / 2, t.y + t.h / 2 + 4.3, s, { size: 12, weight: s.state === "ended" ? 500 : 700, anchor: "middle" })}${t.label ? text(t.lx, t.y + t.h / 2 + 4.3, t.label, { size: 12, weight: 600 }) : ""}</g>`;
}
export const order = (xs: Study[]) => [...xs].sort((a, b) => Number(b.state === "wait") - Number(a.state === "wait") || Number(live(b)) - Number(live(a)));
export function hold(xs: Study[], h: number, f: Form, words: boolean): { w: number; list: boolean; cols: number } | null {   // tags in columns, or a list with words beside the tags
  if (!xs.length) return { w: 0, list: false, cols: 0 }; const rows = Math.floor((h + f.gap) / (f.tag + f.gap)); if (rows < 1) return null; const tw = Math.max(...xs.map(tagW));
  if (words) return xs.length <= rows && xs.some(said) ? { w: tw + 12 + longest(xs.map(said), 12, 600) + 5, list: true, cols: 1 } : null;
  const cols = Math.ceil(xs.length / rows); return { w: cols * (tw + f.gap) - f.gap + 8, list: false, cols };
}
export const states = (l: Lab): { s: string; c: string } => { const k = (q: Study["state"]) => l.studies.filter((s) => s.state === q).length, a = k("wait"), b = k("run"); return { s: [a ? `${a} ${a === 1 ? "waits" : "wait"}` : "", b ? `${b} ${b === 1 ? "runs" : "run"}` : "", !b && l.busy ? "at work on ideas" : ""].filter(Boolean).join(", ") || "at rest", c: a ? "red" : b || l.busy ? "blue" : "soft" }; };
export const titles = (l: Lab, w: number) => wrap(`${l.name}${l.note ? `, ${l.note}` : ""}`, w, 14, 700);

// ---------- how much width a stage needs, from rich to poor ----------
export type Option = { w: number; score: number; name: string[]; aside: boolean; words: boolean };
const KNOWN = new WeakMap<Lab, Map<string, Option[]>>();   // the same question comes for many widths
export function options(lab: Lab, i: number, h: number, f: Form): Option[] {
  const all = KNOWN.get(lab) || new Map<string, Option[]>(), key = `${i} ${h.toFixed(2)} ${f.tag}`, had = all.get(key); KNOWN.set(lab, all); if (had) return had; const made = offer(lab, i, h, f); all.set(key, made); return made;
}
function offer(lab: Lab, i: number, h: number, f: Form): Option[] {
  const xs = lab.studies.filter((s) => s.stage === i), hot = xs.some(live), end = i === lab.stages.length - 1, weight: Weight = hot || end ? 700 : 500, name = lab.stages[i].name, keep = 100 + (xs.length ? 25 : 0) + (end ? 25 : 0), out: Option[] = [];
  const split = (max: number) => wrap(name, max, 12, weight), word = longest(name.split(/\s+/), 12, weight), rich = end ? 45 : hot ? 24 : 9;
  for (const lines of [[name], split(word), split((word + wide(name, 12, weight)) / 2)]) { const top = lines.length * 13 + 3, min = longest(lines, 12, weight) + 11; if (top > h - 1) continue;
    for (const words of [true, false]) { const c = xs.length || !words ? hold(xs, h - top - 5, f, words) : null; if (c) out.push({ w: Math.max(min, c.w), score: keep + (words ? rich : 0) - (lines.length - 1) * 3, name: lines, aside: false, words }); } }
  if (xs.length) { const c = hold(xs, h - 5, f, false); if (c) { out.push({ w: c.w + wide(name, 12, weight) + 9, score: keep - 6, name: [name], aside: true, words: false }); const two = split(word); if (two.length > 1 && two.length * 12.5 + 6 <= h) out.push({ w: c.w + word + 9, score: keep - 9, name: two, aside: true, words: false }); if (!hot) out.push({ w: c.w, score: 0, name: [], aside: false, words: false }); } }
  else out.push({ w: 20, score: 0, name: [], aside: false, words: false });
  return out.sort((a, b) => b.score - a.score || a.w - b.w);
}
// the best choice for a row of stages in a given width; null when even the poorest is too wide
export function choose(all: Option[][], W: number): { pick: Option[]; score: number } | null {
  const pick = all.map((o) => o[0]); if (pick.some((p) => !p) || sum(all.map((o) => Math.min(...o.map((v) => v.w)))) > W) return null; let over = sum(pick.map((p) => p.w)) - W;
  while (over > 0.01) { let best: { i: number; o: Option; cost: number } | null = null; all.forEach((os, i) => os.forEach((o) => { const gain = pick[i].w - o.w; if (gain < 0.5) return; const cost = Math.max(0, pick[i].score - o.score) / Math.min(gain, over + 6); if (!best || cost < best.cost) best = { i, o, cost }; })); if (!best) return null; const b = best as { i: number; o: Option }; over -= pick[b.i].w - b.o.w; pick[b.i] = b.o; }
  return { pick, score: sum(pick.map((p) => p.score)) };
}
// the tags of one room, standing on its floor
export function place(xs0: Study[], o: Option, x: number, y: number, w: number, h: number, f: Form): Tag[] {
  const xs = order(xs0); if (!xs.length) return []; const top = o.aside || !o.name.length ? 0 : o.name.length * 13 + 3, c = hold(xs, h - top - 5 + 0.01, f, o.words)!, tw = Math.max(...xs.map(tagW)), room = Math.max(1, Math.floor((w - 8 + f.gap) / (tw + f.gap))), cols = c.list ? 1 : o.aside ? c.cols : Math.max(c.cols, Math.min(xs.length, room)), free = w - 8 - cols * tw, gap = cols > 1 ? Math.min(o.aside ? f.gap : xs.some((s) => rounds(s) > 1) ? 26 : 8, free / (cols - 1)) : 0, all = cols * tw + (cols - 1) * gap;
  const ring = c.list ? Math.min(halo(rounds(xs[0])), Math.max(0, (w - c.w - 4) / 2)) : 0, x0 = c.list ? x + 6 + ring : o.aside ? x + w - 5 - all : x + (w - all) / 2;
  return xs.map((s, j) => ({ s, x: x0 + (j % cols) * (tw + gap), y: y + h - 4 - f.tag - Math.floor(j / cols) * (f.tag + f.gap), w: tw, h: f.tag, label: c.list ? said(s) : "", lx: x0 + tw + 6 + ring }));
}
export const halo = (k: number) => (k > 1 ? Math.min(k, 13) * 2.7 + 3 : 0);
// Rings around a study, one for each round. Each line ends at the edge of the free zone (a to b, c to d), so none runs into a name or into another study
export function around(count: number, x: number, y: number, w: number, h: number, a: number, b: number, c: number, d: number): string {
  let out = ""; const ins = (px: number, py: number) => px >= a && px <= b && py >= c && py <= d;
  for (let q = 0; q < count; q++) { const e = 3 + q * 2.7, r = Math.min(4 + e * 0.8, h / 2 + e), x0 = x - e, x1 = x + w + e, y0 = y - e, y1 = y + h + e, u = Math.max(a, x0 + r), v = Math.min(b, x1 - r), s = Math.max(c, y0 + r), t = Math.min(d, y1 - r);
    for (const Y of [y0, y1]) if (Y >= c && Y <= d && v > u) out += `M${n(u)} ${n(Y)}H${n(v)}`; for (const X of [x0, x1]) if (X >= a && X <= b && t > s) out += `M${n(X)} ${n(s)}V${n(t)}`;
    for (const [cx, cy, sx, sy] of [[x0 + r, y0 + r, -1, -1], [x1 - r, y0 + r, 1, -1], [x1 - r, y1 - r, 1, 1], [x0 + r, y1 - r, -1, 1]]) { const ex = cx + sx * r, ey = cy + sy * r; if (ins(cx, ey) && ins(ex, cy)) { out += `M${n(cx)} ${n(ey)}A${n(r)} ${n(r)} 0 0 ${sx * sy < 0 ? 1 : 0} ${n(ex)} ${n(cy)}`; continue; }
      let on = false; for (let i = 0; i <= 8; i++) { const g = (i * Math.PI) / 16, px = cx + sx * r * Math.sin(g), py = cy + sy * r * Math.cos(g); if (ins(px, py)) { out += `${on ? "L" : "M"}${n(px)} ${n(py)}`; on = true; } else on = false; } } }
  return out ? `<path class="ring" d="${out}"/>` : "";
}
export function rings(t: Tag, others: Tag[], id: string, x: number, y: number, X: number, Y: number): string {   // one ring for each round, only inside of its own room and not over the others
  const k = rounds(t.s); if (!k) return ""; const mid = (a: number, b: number) => (a + b) / 2, q = others.filter((v) => v !== t), same = (v: Tag) => Math.abs(v.y - t.y) < 2, a = Math.max(x, ...q.filter((v) => v.x < t.x - 1 && same(v)).map((v) => mid(v.x + v.w, t.x))), b = Math.min(X, ...q.filter((v) => v.x > t.x + 1 && same(v)).map((v) => mid(v.x, t.x + t.w)), t.label ? t.lx - 3 : X), c = Math.max(y, ...q.filter((v) => v.y < t.y - 1).map((v) => mid(v.y + v.h, t.y))), d = Math.min(Y, ...q.filter((v) => v.y > t.y + 1).map((v) => mid(v.y, t.y + t.h)));
  return `<g data-for="${t.s.id}" class="rings ${cls(t.s)}">${around(Math.min(k, 13), t.x, t.y, t.w, t.h, a, b, c, d)}</g>`;
}
export const person = (x: number, y: number) => `<g class="beats"><circle class="who" cx="${n(x)}" cy="${n(y - 13)}" r="3.2"/><path class="who" d="M${n(x - 4)} ${n(y)}v-4.500a4 4 0 0 1 8 0v4.500Z"/></g>`;   // an agent at work

// ---------- lines ----------
export const route = (s: State, x: Study, p: number[]) => { const w = thick(s, x), q: number[] = []; for (let i = 0; i < p.length; i += 2) if (!i || Math.abs(p[i] - q[q.length - 2]) > 0.05 || Math.abs(p[i + 1] - q[q.length - 1]) > 0.05) q.push(p[i], p[i + 1]); return `<g data-for="${x.id}" class="need">${line("under", ...q).replace("<path", `<path stroke-width="${n(w + 2.6)}"`)}${line("way", ...q).replace("<path", `<path stroke-width="${w}"`)}</g>`; };
// Lanes for lines that keep their order from the points a to the points b. Two that move to the same side never cross when the one behind goes nearer to b
export function lanes(a: number[], b: number[]): { lane: number[]; most: number } {
  const right = a.map((v, i) => i).filter((i) => b[i] > a[i] + 0.1), left = a.map((v, i) => i).filter((i) => b[i] < a[i] - 0.1).reverse(), lane = a.map(() => 0); right.forEach((i, j) => { lane[i] = j; }); left.forEach((i, j) => { lane[i] = j; }); return { lane, most: Math.max(right.length, left.length) };
}

// ---------- sheets with questions ----------
export const HEAD = 19;
export type Sheet = { s: Study; x: number; y: number; w: number; h: number; lines: string[]; fs: number; low: boolean };   // low: the time stands under the code
const narrow = (s: State, x: Study, w: number) => codeWide(x, 13) + wide(age(s, x), 12, 600) + 17 > w;
export function sheet(s: State, x: Study, w: number, fs: number, full: boolean, under = false): Sheet | null {
  const when = age(s, x), low = !!when && (under || narrow(s, x, w)), lines = full ? wrap(ask(x), w - 14, fs, 600) : []; if (longest(lines, fs, 600) > w - 13) return null;
  return { s: x, x: 0, y: 0, w, h: HEAD + (low ? 18 : 0) + (lines.length ? lines.length * fs * 1.21 + 8 : 0), lines, fs, low };
}
export function paper(q: Sheet, s: State, marks: Mark[]): string {
  marks.push({ id: q.s.id, what: "question", x: q.x, y: q.y, w: q.w, h: q.h }); const when = age(s, q.s), y = q.y + HEAD + (q.low ? 18 : 0), fits = wide(when, 12, 600) < q.w - 3;
  return `<g data-for="${q.s.id}" class="need">${rect("sheet", q.x, q.y, q.w, q.h)}${rect("strip", q.x, q.y, q.w, HEAD)}${codeText(q.low ? q.x + q.w / 2 : q.x + 6, q.y + 14, q.s, { size: 13, weight: 700, cls: "on", anchor: q.low ? "middle" : "start" })}${when && fits ? (q.low ? text(q.x + q.w / 2, q.y + HEAD + 13.5, when, { size: 12, weight: 600, anchor: "middle" }) : text(q.x + q.w - 6, q.y + 14, when, { size: 12, weight: 600, anchor: "end", cls: "on" })) : ""}${q.lines.map((t, i) => text(q.x + 7, y + 3 + q.fs + i * q.fs * 1.21, t, { size: q.fs, weight: 600 })).join("")}</g>`;
}
// Sheets in a row, in the order in which their lines come, each as near to its line as it can be. Too many for one row stand in two or more
export function sheetRow(s: State, xs: { s: Study; x: number }[], areas: [number, number][], most: number): { sheets: Sheet[]; to: number[]; h: number } {
  const G = 6, size = (a: [number, number]) => a[1] - a[0], total = sum(areas.map(size)), LEAST = 58; let rows = 1; while (rows < 6 && sum(areas.map((a) => Math.floor((size(a) + G) / (LEAST + G)))) * rows < xs.length) rows++;
  const room = areas.map((a) => Math.floor((size(a) + G) / (LEAST + G)) * rows), cut = areas.length < 2 ? xs.length : clamp(clamp(xs.filter((v) => v.x < (areas[0][1] + areas[1][0]) / 2).length, Math.floor(xs.length / 2), Math.ceil(xs.length / 2)), xs.length - room[1], room[0]), parts = areas.length < 2 ? [xs] : [xs.slice(0, cut), xs.slice(cut)], sheets: Sheet[] = [], to: number[] = []; void total;
  const w0 = Math.min(...parts.map((p, i) => (p.length ? (size(areas[i]) + G) / Math.ceil(p.length / rows) - G : 9e3))), cw = Math.min(rows > 1 ? 110 : xs.length < 3 ? 250 : 200, w0), w = rows > 1 ? cw - (rows - 1) * 5 : cw; const low = xs.some((v) => narrow(s, v.s, w)); let full: Sheet[] | null = null;
  if (rows === 1 && w >= 84) for (const fs of xs.length < 4 ? [15, 14, 13, 12] : [14, 13, 12]) { const q = xs.map((v) => sheet(s, v.s, w, fs, true, low)); if (q.every((v) => v && v.h <= most)) { full = q as Sheet[]; break; } }
  const list = full || xs.map((v) => sheet(s, v.s, w, 12, false, low)!); if (!full && rows === 1 && w >= 84) for (const id of s.waiting) { const i = xs.findIndex((v) => v.s.id === id), q = i < 0 ? null : sheet(s, xs[i].s, w, 12, true, low); if (q && q.h <= most) list[i] = q; }
  const h1 = Math.max(0, ...list.map((q) => q.h)), h = rows * (h1 + G) - G; let at = 0;
  parts.forEach((p, pi) => { const cols = Math.ceil(p.length / rows), xa = areas[pi][0], xb = areas[pi][1], want = range(cols).map((c) => { const g = p.slice(c * rows, (c + 1) * rows); return sum(g.map((v) => v.x)) / g.length - cw / 2; }); let last = xa - G;
    for (let c = 0; c < cols; c++) { want[c] = Math.max(want[c], last + G); last = want[c] + cw; } let lim = xb + G; for (let c = cols - 1; c >= 0; c--) { want[c] = Math.min(want[c], lim - G - cw); lim = want[c]; }
    p.forEach((v, j) => { const c = Math.floor(j / rows), r = j % rows, q = list[at + j]; q.x = want[c] + (rows - 1) * 5; q.y = 0; if (rows > 1) { q.y = r * (h1 + G); to.push(r === rows - 1 ? q.x + q.w / 2 : want[c] + 2.5 + r * 5); } else to.push(clamp(v.x, q.x + 9, q.x + q.w - 9)); sheets.push(q); }); at += p.length; });
  return { sheets, to, h };
}

// ---------- furniture from the front: 60 wide, 38 high, it stands on the floor ----------
export const FW = 58, FH = 37;
export function furniture(sign: Sign, cx: number, floor: number, k: number, free: number): string {
  const X = (v: number) => n(cx + v * k), Y = (v: number) => n(floor - v * k), R = (x: number, y: number, w: number, h: number, c = "") => `<rect${c ? ` class="${c}"` : ""} x="${X(x)}" y="${Y(y)}" width="${n(w * k)}" height="${n(h * k)}"/>`, L = (...p: number[]) => `<path d="M${p.map((v, i) => (i % 2 ? Y(v) : X(v))).join(" ")}"/>`, P = (...p: number[]) => `<path d="M${p.map((v, i) => (i % 2 ? Y(v) : X(v))).join(" ")}Z"/>`, O = (x: number, y: number, r: number, c = "") => `<circle${c ? ` class="${c}"` : ""} cx="${X(x)}" cy="${Y(y)}" r="${n(r * k)}"/>`;
  const each = (m: number, f: (i: number) => string) => range(m).map(f).join(""), row = (w: number, most: number) => Math.max(1, Math.min(most, Math.floor(free / w))), mid = (i: number, m: number, w: number) => (i - (m - 1) / 2) * w, legs = (a: number, b: number, h: number) => L(a, h, a, 0) + L(b, h, b, 0);
  const g: Record<string, () => string> = {
    desk: () => R(-21, 17, 42, 2.6, "deep") + legs(-17, 17, 14.5) + R(-10, 23, 11, 6) + L(9, 17, 13, 26, 5, 29) + L(2, 27, 7, 31),
    shelf: () => R(-24, 35, 48, 35) + each(3, (i) => L(-24, 24 - i * 11.7, 24, 24 - i * 11.7) + each(10, (j) => ((i * 5 + j * 3) % 7 ? R(-22 + j * 4.4, 33 - i * 11.7 - (j % 3), 2.8, 8.6 - (j % 3), "deep") : ""))),
    cabinets: () => { const m = row(17, 7); return each(m, (i) => { const x = mid(i, m, 17); return R(x - 7, 29, 14, 29) + L(x - 7, 23, x + 7, 23) + L(x - 7, 15, x + 7, 15) + L(x - 7, 7, x + 7, 7); }); },
    board: () => P(-22, 15, 14, 31, 16, 27, -20, 11) + L(-8, 19, -14, 0) + L(2, 23, 12, 0) + L(-11, 9, 7, 9) + L(-6, 24, 0, 33),
    door: () => R(-14, 36, 28, 36) + R(-10.5, 32, 21, 32, "deep") + O(5, 16, 1.9) + R(18, 24, 5, 8),
    screen: () => { const m = row(23, 9); return R(-m * 11.5, 10, m * 23, 2.6, "deep") + each(m, (i) => { const x = mid(i, m, 23); return R(x - 8.5, 28, 17, 12.5) + L(x - 6, 19, x - 3, 22, x, 20, x + 5, 25) + L(x, 15.5, x, 10); }) + legs(-m * 11.5 + 3, m * 11.5 - 3, 7.5); },
    cards: () => R(-25, 35, 50, 24) + each(7, (i) => R(-21 + (i % 4) * 11, 32 - Math.floor(i / 4) * 10.5, 8, 7, "deep")) + legs(-17, 17, 11),
    scales: () => L(0, 34, 0, 2) + L(-20, 30, 20, 30) + R(-9, 2.6, 18, 2.6, "deep") + [-18, 18].map((a) => L(a - 7, 15, a, 30, a + 7, 15) + `<path d="M${X(a - 8)} ${Y(15)}H${X(a + 8)}a${n(8 * k)} ${n(6 * k)} 0 0 1 ${n(-16 * k)} 0Z"/>`).join(""),
    typewriter: () => R(-22, 17, 44, 2.6, "deep") + legs(-18, 18, 14.5) + R(-12, 25, 19, 8) + R(-8, 33, 11, 8) + L(-6, 30, 1, 30) + L(12, 17, 12, 28, 18, 28),
    table: () => R(-16, 17, 32, 2.6, "deep") + L(0, 14.5, 0, 0) + L(-26, 24, -26, 0) + L(-26, 11, -19, 11, -19, 0) + L(26, 24, 26, 0) + L(26, 11, 19, 11, 19, 0),
    flask: () => { const m = row(22, 6); return R(-m * 11, 14, m * 22, 2.6, "deep") + legs(-m * 11 + 3, m * 11 - 3, 11.5) + each(m, (i) => { const x = mid(i, m, 22); return P(x - 2, 31, x + 2, 31, x + 2, 25, x + 7, 14, x - 7, 14, x - 2, 25) + L(x - 5, 18, x + 5, 18); }); },
    racks: () => { const m = row(16, 9); return each(m, (i) => { const x = mid(i, m, 16); return R(x - 7, 34, 14, 34) + each(4, (j) => L(x - 7, 27 - j * 7, x + 7, 27 - j * 7) + O(x + 3.5, 30.500 - j * 7, 0.9)); }); },
    paper: () => R(-23, 16, 46, 2.6, "deep") + legs(-19, 19, 13.5) + each(3, (i) => R(-19 + i * 13.5, 33, 11, 15) + L(-17 + i * 13.5, 29, -10.500 + i * 13.5, 29) + L(-17 + i * 13.5, 25, -10.500 + i * 13.5, 25)),
    tubes: () => R(-24, 12, 48, 2.6, "deep") + legs(-20, 20, 9.5) + R(-21, 24, 42, 3) + each(7, (i) => `<path d="M${X(-18.500 + i * 6)} ${Y(30)}V${Y(16)}a${n(2 * k)} ${n(2 * k)} 0 0 0 ${n(4 * k)} 0V${Y(30)}Z"/>`),
    crane: () => R(-28, 36, 56, 3.4, "deep") + legs(-25, 25, 32) + R(-5, 33, 10, 4) + L(0, 29, 0, 19) + R(-8, 19, 16, 11) + L(-8, 19, 8, 8) + L(8, 19, -8, 8),
    "open door": () => R(-13, 36, 24, 36) + P(-13, 36, -24, 31, -24, -3, -13, 0) + O(-21.5, 15, 1.2) + L(16, 14, 27, 14) + L(23, 18, 27, 14, 23, 10),
    "": () => R(-18, 17, 36, 2.6, "deep") + legs(-14, 14, 14.5) + R(-7, 25, 14, 8) };
  return `<g class="kit">${(g[sign] || g[""])()}</g>`;
}

// ---------- the sea ----------
export const wave = (a: number, b: number, y: number, h: number, c: string) => { const m = Math.max(2, Math.round((b - a) / 18)), w = (b - a) / m; return `<path class="${c}" d="M${n(a)} ${n(y)}${range(m).map((i) => `q${n(w / 2)} ${n(i % 2 ? -h * 2 : h * 2)} ${n(w)} 0`).join("")}"/>`; };
export const sand = (a: number, b: number, y: number) => (b - a < 26 ? "" : range(Math.min(5, (b - a) / 34)).map((i) => { const x = a + 4 + i * 34, v = y + (i % 2 ? 5 : 0); return `<path class="grain" d="M${n(x)} ${n(v)}q5 -3 10 0t9 0"/>`; }).join(""));
export const kelp = (x: number, y: number, h: number, k: number) => `<path class="kelp" d="${[-3.5, 0.5, 4].map((d, i) => { const m = Math.max(2, Math.round((h * [0.7, 1, 0.55][(i + k) % 3]) / 9)); return `M${n(x + d)} ${n(y)}${range(m).map((j) => `q${(j + i) % 2 ? 3 : -3} -4.5 0 -9`).join("")}`; }).join("")}"/>`;
export const bubbles = (id: string, x: number, y: number, h: number) => `<g data-for="${id}" class="run"><g class="beats">${range(clamp(h / 9, 0, 6)).map((i) => oval("bubble", x + [0, 4, -3, 5, -1, 3][i], y - 2 - i * 9, 1.6 + i * 0.35)).join("")}</g></g>`;   // air rises where an agent works
export const fish = (x: number, y: number) => `<path class="fish" d="${[[0, 0], [17, -8], [20, 6], [36, -3], [40, 10], [55, 2]].map(([a, b]) => `M${n(x + a)} ${n(y + b)}q5 -4 10 0q-5 4 -10 0l-3.500 -2.500v5z`).join("")}"/>`;
export function whale(x: number, y: number, k: number): string {   // seen from the side, swimming to the left
  const P = (...v: number[]) => v.map((q, i) => n(i % 2 ? y + q * k : x + q * k)).join(" ");
  return `<path class="whale" d="M${P(-92, 6)}C${P(-88, -20, -52, -31, -14, -28)}C${P(26, -25, 56, -8, 84, -5)}C${P(92, -14, 98, -22, 112, -25)}C${P(110, -14, 104, -6, 98, -1)}C${P(106, 3, 113, 9, 116, 18)}C${P(102, 17, 92, 10, 84, 3)}C${P(56, 10, 28, 24, -10, 27)}C${P(-52, 30, -86, 24, -92, 6)}ZM${P(-92, 6)}C${P(-74, 5, -60, 7, -48, 14)}M${P(-26, 17)}C${P(-22, 28, -12, 38, 2, 42)}C${P(3, 32, -2, 22, -8, 15)}"/>${oval("eye", x - 50 * k, y + 3 * k, 1.2)}`;
}

// ---------- your ship, and the runner ----------
export function bridge(cx: number, floor: number, waits: boolean, k = 1, name = "You"): string {   // about 126 wide and 84 high, with you at the wheel
  const X = (v: number) => n(cx + v * k), Y = (v: number) => n(floor - v * k), P = (c: string, ...v: number[]) => `<path class="${c}" d="M${v.map((q, i) => (i % 2 ? Y(q) : X(q))).join(" ")}"/>`;
  return `<path class="thing" d="M${X(-52)} ${Y(0)}L${X(-48)} ${Y(32)}H${X(48)}L${X(52)} ${Y(0)}Z"/><path class="thing" d="M${X(-58)} ${Y(32)}H${X(58)}V${Y(36)}H${X(-58)}Z"/><path class="thing" d="M${X(-34)} ${Y(36)}L${X(-39)} ${Y(74)}H${X(39)}L${X(34)} ${Y(36)}Z"/><path class="thing" d="M${X(-46)} ${Y(74)}H${X(46)}V${Y(79)}H${X(-46)}Z"/>` + P("thin", -15, 36, -17, 74) + P("thin", 15, 36, 17, 74) + P("thin", 26, 79, 26, 92) + P("thin", 21, 88, 31, 88) + P("rail", -57, 36, -57, 44, -37, 44) + P("rail", 57, 36, 57, 44, 37, 44)
    + `<g class="you${waits ? " hot" : ""}">${oval("head", cx, floor - 64 * k, 4.6 * k)}<path class="man" d="M${X(-7)} ${Y(36)}V${Y(50)}a${n(7 * k)} ${n(7 * k)} 0 0 1 ${n(14 * k)} 0V${Y(36)}Z"/></g>` + (name ? text(cx, floor - 9.5 * k, name, { size: 17, weight: 700, anchor: "middle", cls: waits ? "red" : "" }) : "");
}
export function wheel(cx: number, cy: number, r: number, s: State): string {
  const turns = s.running.length && !s.stopped; return `<g class="wheel${s.stopped ? " off" : ""}"><g${turns ? ' class="turns"' : ""}><circle cx="${n(cx)}" cy="${n(cy)}" r="${n(r)}"/><circle cx="${n(cx)}" cy="${n(cy)}" r="${n(r * 0.28)}"/>${range(6).map((i) => { const a = (i * Math.PI) / 3; return line("", cx + r * 0.28 * Math.cos(a), cy + r * 0.28 * Math.sin(a), cx + r * Math.cos(a), cy + r * Math.sin(a)); }).join("")}</g>${s.stopped ? line("bolt", cx - r - 3, cy + r + 1, cx + r + 3, cy - r - 1) : ""}</g>`;
}
export function strip(s: State, x: number, y: number, w: number, record: boolean): { svg: string; h: number } {   // the black line that carries all labs: runner, tasks, data sets
  const { ready, held } = s.queue, d = s.record.data, all = ready + held, two = w < 520, h = two ? 50 : 27, T = (a: number, b: number, t: string, anchor: "start" | "end" = "start") => text(a, b, t, { size: 12, weight: 700, anchor });
  let g = rect(s.stopped ? "core halted" : "core", x, y, w, h) + wheel(x + 16, y + 13.5, 8.5, s) + T(x + 32, y + 18, s.stopped ? "Runner stopped" : "The runner"); const tasks = `${plural(ready, "task")} ready, ${held.toLocaleString("en-US")} on hold`, sets = d === null ? "" : plural(d, "data set"), runs = record ? plural(s.record.runs, "run") : "";
  const right = [sets, runs].filter(Boolean).join(", "), rw = wide(right, 12, 700), tx = two ? x + 8 : x + 150, ty = two ? y + 41 : y + 18, tw = wide(tasks, 12, 700); g += T(tx, ty, tasks); if (right) g += T(x + w - 9, two ? y + 18 : ty, right, "end");
  const dots = !two && d !== null && d <= 40 ? d * 8 : 0, end = x + w - 18 - rw - (dots ? dots + 6 : 0), from = tx + tw + 9, fit = Math.floor((end - 10 - from) / 6.4); if (!two && dots && end > from) g += range(d!).map((i) => oval("coin", end + 6 + i * 8, y + 13.5, 2.9, 5.2)).join("");
  if (all <= fit && all) g += range(all).map((i) => rect(i < ready ? "task go" : "task", from + i * 6.4, y + 7.5, 4.2, 12)).join(""); return { svg: g, h };
}
