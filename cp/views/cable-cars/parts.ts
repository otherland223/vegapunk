// The small parts: a cabin with its hanger, a mast, a flag, the wheel of a cable, a ticket with a question, and lines that stop before words.
import { codeText, codeWide, codeOver, tilesWide, longest, n, span, text, wide, wrap, type Mark, type State, type Study } from "../kit.ts";

export type Box = { x: number; y: number; X: number; Y: number };
export type Word = { x: number; y: number; t: string; size?: number; weight?: 500 | 600 | 700; end?: boolean; mid?: boolean; cls?: string };
export const range = (k: number) => Array.from({ length: Math.max(0, Math.floor(k)) }, (_, i) => i), sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
export const path = (c: string, d: string, more = "") => `<path class="${c}" d="${d}"${more}/>`, line = (c: string, ...p: number[]) => path(c, `M${p.map(n).join(" ")}`), ring = (c: string, x: number, y: number, r: number) => `<circle class="${c}" cx="${n(x)}" cy="${n(y)}" r="${n(r)}"/>`;
export const live = (s: Study) => s.state === "wait" || s.state === "run", kind = (s: Study) => (s.state === "wait" ? "need" : s.state === "run" ? "run" : s.state);
export const age = (s: State, x: Study) => (x.since ? span(s.now - x.since) : "");
export const thick = (s: State, x: Study) => { const h = (s.now - (x.since || s.now)) / 3600; return h < 24 ? 1.5 : h < 24 * 14 ? 2.2 : 3.2; };   // a cable held for longer is thicker
export const say = (w: Word) => text(w.x, w.y, w.t, { size: w.size || 12, weight: w.weight || 500, anchor: w.end ? "end" : w.mid ? "middle" : "start", cls: w.cls });
export function boxOf(w: Word, pad = 4): Box { const z = w.size || 12, l = wide(w.t, z, w.weight || 500), x = w.end ? w.x - l : w.mid ? w.x - l / 2 : w.x; return { x: x - pad, X: x + l + pad, y: w.y - z * 0.76 - pad + 1, Y: w.y + z * 0.22 + pad - 1 }; }

// A line that stops before each box and goes on behind it
export function cut(p: [number, number][], boxes: Box[]): string {
  let d = "", on = false; const pt = (x: number, y: number) => `${n(x)} ${n(y)}`;
  for (let i = 1; i < p.length; i++) { const [ax, ay] = p[i - 1], [bx, by] = p[i], dx = bx - ax, dy = by - ay, no: [number, number][] = [];
    for (const b of boxes) { let t0 = 0, t1 = 1; for (const [q, v, lo, hi] of [[ax, dx, b.x, b.X], [ay, dy, b.y, b.Y]]) { if (Math.abs(v) < 1e-6) { if (q <= lo || q >= hi) t1 = -1; } else { const a = (lo - q) / v, c = (hi - q) / v; t0 = Math.max(t0, Math.min(a, c)); t1 = Math.min(t1, Math.max(a, c)); } } if (t1 > t0) no.push([t0, t1]); }
    no.sort((a, b) => a[0] - b[0]); let t = 0;
    for (const [a, b] of [...no, [1, 1] as [number, number]]) { if (a > t + 1e-4) { if (!on || t > 0) d += `M${pt(ax + dx * t, ay + dy * t)}`; d += `L${pt(ax + dx * a, ay + dy * a)}`; on = a >= 1; } else if (b > t) on = false; if (a < 1) on = false; t = Math.max(t, b); } }
  return d;
}
// Numbers that look free but are always the same for the same lab
export function dice(key: string): () => number { let h = 7; for (const c of key) h = (h * 31 + c.charCodeAt(0)) % 2147483647; h = (h || 1); return () => (h = (h * 16807) % 2147483647) / 2147483647; }

// When one cable holds several cabins, each waiting one has a number, the same on its cabin and on its ticket: its place in the order in which they wait
export type Nums = Map<string, number>;
export const numW = (k: number | undefined) => (k ? wide(String(k), 12, 600) + 9 : 0);
export const cabinW = (s: Study, phone: boolean, k?: number) => Math.max(phone ? 38 : 30, codeWide(s, 12) + 10) + numW(k);
export function cabin(s: Study, x: number, rail: number, hang: number, w: number, h: number, marks: Mark[], k?: number): string {
  const u = numW(k), y = rail + hang, c = x + w / 2; marks.push({ id: s.id, what: "study", x, y, w, h });
  return `<g data-for="${s.id}" class="${kind(s)}">${path("grip", `M${n(c - 5)} ${n(rail)}h10`)}${path("hang", `M${n(c)} ${n(rail)}V${n(y)}`)}<rect class="cabin" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}" rx="4"/>${k ? `${text(x + 5, y + h / 2 + 4.3, String(k), { size: 12, weight: 600 })}${path("split", `M${n(x + u)} ${n(y + 2.5)}V${n(y + h - 2.5)}`)}` : ""}${codeText(c + u / 2, y + h / 2 + 4.3, s, { size: 12, weight: s.state === "ended" ? 500 : 700, anchor: "middle" })}</g>`;
}
export const mast = (x: number, y: number, h: number) => path("mast", `M${n(x - 5.5)} ${n(y)}h11M${n(x)} ${n(y)}L${n(x - 3)} ${n(y + h)}M${n(x)} ${n(y)}L${n(x + 3)} ${n(y + h)}`);
export type Flag = { s: Study; lines: string[]; w: number; h: number; tall?: boolean };   // tall: the tiles of the teams stand below the code
export function flagOf(s: Study, room: number, words: boolean, high: number): Flag {
  const c = codeWide(s, 12), bare = { s, lines: [] as string[], w: c + 18, h: high }; if (s.teams && c + 18 > room) return { ...bare, w: Math.max(wide(s.code, 12, 700), tilesWide(s.teams, 12)) + 18, h: Math.max(high, 31), tall: true }; if (!words || !s.answer) return bare;
  const lines = wrap(s.answer, room - c - 26, 12); if (lines.length > 2 || longest(lines, 12) > room - c - 26) return bare; return { s, lines, w: c + 26 + longest(lines, 12), h: Math.max(high, lines.length * 13 + 6) };
}
export function flag(f: Flag, x: number, y: number, left: boolean, marks: Mark[]): string {   // a pennant from the pole at x to one side
  const d = left ? -1 : 1, X = x + d * f.w, m = y + f.h / 2, a = left ? X + 11 : x + 6, c = codeWide(f.s, 12); marks.push({ id: f.s.id, what: "study", x: Math.min(x, X), y, w: f.w, h: f.h });
  return `<g data-for="${f.s.id}" class="${kind(f.s)}">${path("flag", `M${n(x)} ${n(y)}H${n(X)}L${n(X - d * 6)} ${n(m)}L${n(X)} ${n(y + f.h)}H${n(x)}Z`)}${f.tall ? codeOver((x + X - d * 6) / 2, m + 4.3, f.s, { size: 12, weight: 700 }) : codeText(a, m + 4.3, f.s, { size: 12, weight: 700 })}${f.lines.map((t, i) => text(a + c + 6, m + 4.3 + (i - (f.lines.length - 1) / 2) * 13, t, { size: 12 })).join("")}</g>`;
}
export function wheel(x: number, y: number, r: number, s: State, held: boolean, turns: boolean): string {
  const g = `${ring("rim", x, y, r)}${ring("rim", x, y, r * 0.3)}${path("spoke", range(6).map((i) => { const a = (i * Math.PI) / 3; return `M${n(x + r * 0.3 * Math.cos(a))} ${n(y + r * 0.3 * Math.sin(a))}L${n(x + r * Math.cos(a))} ${n(y + r * Math.sin(a))}`; }).join(""))}`;
  return `<g class="wheel${held ? " held" : ""}"><g${turns && !s.stopped ? ' class="turns"' : ""}>${g}</g>${s.stopped ? line("bolt", x - r - 3, y + r + 3, x + r + 3, y - r - 3) : ""}</g>`;
}
export function person(x: number, y: number, h: number, held: boolean): string {   // you, with one hand on the lever
  const k = h / 46, P = (a: number, b: number) => `${n(x + a * k)} ${n(y - b * k)}`;
  return `<g class="you${held ? " held" : ""}">${ring("man", x, y - 40 * k, 5 * k)}${path("man", `M${P(-7, 14)}V${n(y - 26 * k)}a${n(7 * k)} ${n(6 * k)} 0 0 1 ${n(14 * k)} 0V${n(y - 14 * k)}M${P(-4, 26)}V${n(y)}M${P(4, 26)}V${n(y)}M${P(0, 14)}V${n(y)}M${P(7, 26)}L${P(17, 24)}`)}${path("lever", `M${P(22, 0)}L${P(16, 33)}`)}${ring("knob", x + 16 * k, y - 34 * k, 2.6 * k)}${path("man", `M${P(14, 0)}H${n(x + 30 * k)}`)}</g>`;
}
export const fir = (x: number, y: number, h: number) => path("fir", `M${n(x)} ${n(y)}V${n(y - h * 0.18)}M${n(x - h * 0.24)} ${n(y - h * 0.18)}H${n(x + h * 0.24)}L${n(x + h * 0.1)} ${n(y - h * 0.5)}H${n(x + h * 0.18)}L${n(x)} ${n(y - h)}L${n(x - h * 0.18)} ${n(y - h * 0.5)}H${n(x - h * 0.1)}Z`);

// ---------- tickets with questions ----------
const HEAD = 19, KIND = { decision: "Decision", fault: "Fault", signature: "Signature", start: "Start" };
export type Ticket = { s: Study; x: number; y: number; w: number; h: number; lines: string[]; fs: number; low: boolean; num?: number; stage: string };   // low: the time stands under the code
const narrow = (s: State, x: Study, w: number, k?: number) => numW(k) + codeWide(x, 13) + wide(age(s, x), 12, 600) + 19 > w;
export function ticket(s: State, x: Study, w: number, fs: number, full: boolean, low: boolean, num?: number): Ticket | null {
  const lines = full ? wrap(x.question?.text || KIND[x.question?.kind || "decision"], w - 14, fs) : []; if (longest(lines, fs) > w - 13) return null;
  const stage = s.labs.find((l) => l.studies.some((q) => q.id === x.id))?.stages[x.stage]?.name || "", room = w - 14 - numW(num) - codeWide(x, 13) - (low ? 0 : wide(age(s, x), 12, 600) + 10) - 9;
  return { s: x, num, stage: wide(stage, 12, 600) <= room ? stage : "", x: 0, y: 0, w, h: HEAD + (low ? 17 : 0) + (lines.length ? lines.length * fs * 1.22 + 8 : 0), lines, fs, low };
}
export function paper(q: Ticket, s: State, marks: Mark[]): string {
  marks.push({ id: q.s.id, what: "question", x: q.x, y: q.y, w: q.w, h: q.h }); const u = numW(q.num), when = age(s, q.s), y = q.y + HEAD + (q.low ? 17 : 0), box = (c: string, h: number) => `<rect class="${c}" x="${n(q.x)}" y="${n(q.y)}" width="${n(q.w)}" height="${n(h)}"/>`;
  return `<g data-for="${q.s.id}" class="need">${box("ticket", q.h)}${box("top", HEAD)}${q.num ? `${text(q.x + 6, q.y + 14, String(q.num), { size: 12, weight: 600, cls: "on" })}${path("split", `M${n(q.x + 1 + u)} ${n(q.y + 3)}V${n(q.y + HEAD - 3)}`)}` : ""}${codeText(q.x + 7 + u, q.y + 14, q.s, { size: 13, weight: 700, cls: "on" })}${q.stage ? text(q.x + 7 + u + codeWide(q.s, 13) + 9, q.y + 14, q.stage, { size: 12, weight: 600, cls: "on" }) : ""}${when ? (q.low ? text(q.x + 7, q.y + HEAD + 13, when, { size: 12, weight: 600 }) : text(q.x + q.w - 7, q.y + 14, when, { size: 12, weight: 600, anchor: "end", cls: "on" })) : ""}${q.lines.map((t, i) => text(q.x + 7, y + 3 + q.fs + i * q.fs * 1.22, t, { size: q.fs })).join("")}</g>`;
}
// Tickets in the order of their cables, each as near to its own as it can be. Too many for one row stand in two
export function desk(s: State, xs: { s: Study; x: number }[], x0: number, x1: number, most: number, nums: Nums): { list: Ticket[]; to: number[]; h: number } {
  const G = 8, N = xs.length; if (!N) return { list: [], to: [], h: 0 }; let rows = 1; while ((x1 - x0 + G) / Math.ceil(N / rows) - G < 62) rows++;
  const cols = Math.ceil(N / rows), cw = Math.min((x1 - x0 + G) / cols - G, 340), w = cw - (rows - 1) * 6, low = xs.some((v) => narrow(s, v.s, w, nums.get(v.s.id))); let list: Ticket[] | null = null;
  if (rows === 1 && w >= 96) for (const fs of [15, 14, 13, 12]) { const q = xs.map((v) => ticket(s, v.s, w, fs, true, low, nums.get(v.s.id))); if (q.every((v) => v && v.h <= most)) { list = q as Ticket[]; break; } }
  list ||= xs.map((v) => ticket(s, v.s, w, 12, false, low, nums.get(v.s.id))!); const h1 = Math.max(...list.map((q) => q.h)), to: number[] = [], want = range(cols).map((c) => { const g = xs.slice(c * rows, (c + 1) * rows); return sum(g.map((v) => v.x)) / g.length - cw / 2; }); let last = x0 - G;
  for (let c = 0; c < cols; c++) { want[c] = Math.max(want[c], last + G); last = want[c] + cw; } let lim = x1 + G; for (let c = cols - 1; c >= 0; c--) { want[c] = Math.min(want[c], lim - G - cw); lim = want[c]; }
  list.forEach((q, i) => { const c = Math.floor(i / rows), n0 = Math.min(rows, N - c * rows), r = n0 - 1 - (i % rows); q.x = want[c] + (rows - 1) * 6; q.y = r * (h1 + G - 2); to.push(r ? want[c] + 2 + (n0 - 1 - r) * 5 : clamp(xs[i].x, q.x + 10, q.x + q.w - 10)); });
  return { list, to, h: Math.max(...list.map((q) => q.y + q.h)) };
}
// Lanes for lines that keep their order from the points a to the points b, so that none crosses another. Lane 0 is the nearest to b
export function lanes(a: number[], b: number[]): { lane: number[]; most: number } {
  const right = a.map((_, i) => i).filter((i) => b[i] > a[i] + 0.1), left = a.map((_, i) => i).filter((i) => b[i] < a[i] - 0.1).reverse(), lane = a.map(() => 0); right.forEach((i, j) => { lane[i] = j; }); left.forEach((i, j) => { lane[i] = j; }); return { lane, most: Math.max(right.length, left.length) };
}
