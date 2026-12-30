// The small parts that the line drawings Airport, Station hall and City have in common: words, lines, you, and the sheets with questions.
import { longest, n, plural, span, studies, text, wide, wrap, type Mark, type State, type Study } from "../kit.ts";
import { whole } from "./fold.ts";

export type Word = { x: number; y: number; t: string; size?: number; weight?: 500 | 600 | 700; end?: boolean; mid?: boolean; cls?: string };
export const range = (k: number) => Array.from({ length: Math.max(0, Math.floor(k)) }, (_, i) => i), sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v));
export const path = (c: string, d: string, more = "") => `<path class="${c}" d="${d}"${more}/>`, line = (c: string, ...p: number[]) => path(c, `M${p.map(n).join(" ")}`), ring = (c: string, x: number, y: number, r: number) => `<circle class="${c}" cx="${n(x)}" cy="${n(y)}" r="${n(r)}"/>`;
export const rect = (c: string, x: number, y: number, w: number, h: number, r = 0) => `<rect class="${c}" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"${r ? ` rx="${n(r)}"` : ""}/>`;
export const poly = (c: string, p: [number, number][], open = false) => path(c, `M${p.map((q) => q.map(n).join(" ")).join("L")}${open ? "" : "Z"}`);
// a line around corners, with the corners rounded
export function bend(c: string, p: [number, number][], r: number, more = ""): string {
  const q = p.filter((v, i) => !i || Math.abs(v[0] - p[i - 1][0]) + Math.abs(v[1] - p[i - 1][1]) > 0.1); let d = `M${q[0].map(n).join(" ")}`;
  for (let i = 1; i < q.length; i++) { const [a, b, e] = [q[i - 1], q[i], q[i + 1]]; if (!e) { d += `L${b.map(n).join(" ")}`; break; } const la = Math.hypot(b[0] - a[0], b[1] - a[1]), lb = Math.hypot(e[0] - b[0], e[1] - b[1]), k = Math.min(r, la / 2, lb / 2); d += `L${n(b[0] + ((a[0] - b[0]) * k) / la)} ${n(b[1] + ((a[1] - b[1]) * k) / la)}Q${n(b[0])} ${n(b[1])} ${n(b[0] + ((e[0] - b[0]) * k) / lb)} ${n(b[1] + ((e[1] - b[1]) * k) / lb)}`; }
  return path(c, d, more);
}
export const live = (s: Study) => s.state === "wait" || s.state === "run", kind = (s: Study) => (s.state === "wait" ? "need" : s.state === "run" ? "run" : s.state), tag = (s: Study) => s.code || s.short || s.title, tagW = (s: Study) => wide(tag(s), 12, 700);
export const urgent = (a: Study, b: Study) => { const v = (s: Study) => (s.state === "wait" ? 0 : s.state === "run" ? 1 : s.state === "ended" ? 3 : 2); return v(a) - v(b); };
export const age = (s: State, x: Study) => (x.since ? span(s.now - x.since) : ""), thick = (s: State, x: Study) => { const h = (s.now - (x.since || s.now)) / 3600; return h < 24 ? 1.2 : h < 24 * 14 ? 1.7 : 2.4; };   // a line that waits for longer is thicker
export const say = (w: Word) => text(w.x, w.y, w.t, { size: w.size || 12, weight: w.weight || 500, anchor: w.end ? "end" : w.mid ? "middle" : "start", cls: w.cls });
export function tight(t: string, lines: number, size = 12, weight: 500 | 600 | 700 = 500): string[] {   // as narrow as it can be in this number of lines
  let w = longest(t.split(/\s+/), size, weight), out = wrap(t, w, size, weight); while (out.length > lines && w < 600) out = wrap(t, (w += 2), size, weight); return out;
}
// Numbers that look free but are always the same for the same name
export function dice(key: string): () => number { let h = 7; for (const c of key) h = (h * 31 + c.charCodeAt(0)) % 2147483647; h = h || 1; return () => (h = (h * 16807) % 2147483647) / 2147483647; }
export function person(x: number, y: number, h: number, cls = "man"): string {   // stands on y
  const k = h / 46, P = (a: number, b: number) => `${n(x + a * k)} ${n(y - b * k)}`;
  return ring(cls, x, y - 40.5 * k, 5 * k) + path(cls, `M${P(-8, 16)}V${n(y - 26 * k)}Q${P(-8, 33)} ${P(-2, 33)}H${n(x + 2 * k)}Q${P(8, 33)} ${P(8, 26)}V${n(y - 16 * k)}H${n(x + 5 * k)}V${n(y)}H${n(x - 5 * k)}V${n(y - 16 * k)}Z`);
}
export function counts(s: State): { said: string; queue: string } {
  s = whole(s); const xs = studies(s), done = xs.filter((x) => x.state === "done").length, ended = xs.filter((x) => x.state === "ended").length;
  return { said: xs.length ? `${done} of ${xs.length} finished${ended ? `, ${ended} ended early (dashed)` : ""}` : "", queue: s.queue.ready + s.queue.held ? `${plural(s.queue.ready, "task")} can start, ${s.queue.held.toLocaleString("en-US")} held` : "" };
}
// ---------- sheets with questions ----------
const TOP = 19, KIND = { decision: "Decision", fault: "Fault", signature: "Signature", start: "Start" };
export type Sheet = { s: Study; x: number; y: number; w: number; h: number; lines: string[]; fs: number };
export function sheet(x: Study, w: number, fs: number, full: boolean): Sheet | null {
  const lines = full ? wrap(x.question?.text || KIND[x.question?.kind || "decision"], w - 14, fs) : []; if (longest(lines, fs) > w - 13) return null;
  return { s: x, x: 0, y: 0, w, h: TOP + (lines.length ? lines.length * fs * 1.22 + 8 : 0), lines, fs };
}
export const sheetFits = (s: State, x: Study, w: number) => wide(tag(x), 13, 700) + wide(age(s, x), 12, 600) + 20 <= w;
export function paper(q: Sheet, s: State, marks: Mark[], pad = 0): string {
  marks.push({ id: q.s.id, what: "question", x: q.x, y: q.y - pad, w: q.w, h: q.h + pad * 2 }); const when = age(s, q.s), two = !sheetFits(s, q.s, q.w);
  return `<g data-for="${q.s.id}" class="need">${rect("sheet", q.x, q.y, q.w, q.h)}${rect("strip", q.x, q.y, q.w, TOP)}${text(q.x + 7, q.y + 14, tag(q.s), { size: 13, weight: 700, cls: "on" })}${when && !two ? text(q.x + q.w - 7, q.y + 14, when, { size: 12, weight: 600, anchor: "end", cls: "on" }) : ""}${q.lines.map((t, i) => text(q.x + 7, q.y + TOP + 3 + q.fs + i * q.fs * 1.22, t, { size: q.fs })).join("")}</g>`;
}
