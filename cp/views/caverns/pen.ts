// The small parts that this drawing is made of: lines, plates with codes, cards with questions, the head line.
import { codeText, codeWide, back, headline, longest, n, plural, span, studies, text, wide, wrap, type Lab, type Mark, type State, type Study } from "../kit.ts";

export const rect = (c: string, x: number, y: number, w: number, h: number, r = 0) => `<rect class="${c}" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"${r ? ` rx="${n(r)}"` : ""}/>`;
export const line = (c: string, ...p: number[]) => `<path class="${c}" d="M${p.map(n).join(" ")}"/>`;
export const poly = (c: string, ...p: number[]) => `<path class="${c}" d="M${p.map(n).join(" ")}Z"/>`;
export const path = (c: string, d: string) => `<path class="${c}" d="${d}"/>`;
export const oval = (c: string, x: number, y: number, a: number, b = a) => `<ellipse class="${c}" cx="${n(x)}" cy="${n(y)}" rx="${n(a)}" ry="${n(b)}"/>`;
export const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), range = (k: number) => Array.from({ length: Math.max(0, Math.floor(k)) }, (_, i) => i), clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
export const live = (x: Study) => x.state === "wait" || x.state === "run";
export const rounds = back;   // how often reviewers sent it back, at all stages together: the same number as in the views tracks and stages
export const again = (s: Study) => (back(s) ? `${back(s)}× back` : "");
export const cls = (s: Study) => (s.state === "wait" ? "need" : s.state === "run" ? "run" : s.state);
export const title = (l: Lab) => { const m = (l as Less).open || 0, d = (l as Less).done || 0; return `${l.name}${l.note ? `, ${l.note}` : ""}${m + d ? `, and ${m + d} more` : ""}`; };

// ---------- too much for the size: the most urgent and the newest stay, and the picture says how many more there are ----------
export type Less = Lab & { open?: number; done?: number };   // how many projects of the lab are not drawn
export type Part = State & { whole?: State; says?: string };
const LEVELS = [[9, 14, 8, 99], [6, 12, 6, 99], [4, 12, 5, 99], [3, 10, 4, 99], [2, 8, 3, 99], [2, 6, 2, 99], [1, 6, 1, 99], [1, 4, 1, 99], [1, 4, 1, 12], [1, 4, 1, 9], [1, 3, 1, 6], [0, 2, 0, 4], [0, 1, 0, 2]];   // finished ones of a lab, waiting ones of all, other open ones of a lab, labs
export function less(s: State, [done, wait, open, most]: number[]): Part {
  const keep = new Set(s.waiting.slice(0, wait)), hot = (l: Lab) => l.studies.reduce((a, q) => a + (keep.has(q.id) ? 100 : q.state === "run" ? 10 : 0), 0), stay = new Set([...s.labs].sort((a, b) => hot(b) - hot(a)).slice(0, most)), gone = s.labs.length - stay.size;
  const labs = s.labs.filter((l) => stay.has(l)).map((l): Less => { const by = (k: (q: Study) => boolean) => l.studies.filter(k).sort((a, b) => b.last - a.last), D = by((q) => q.state === "done"), O = [...by((q) => q.state === "rest"), ...by((q) => q.state === "ended")], W = by((q) => q.state === "wait"), show = new Set([...D.slice(0, done), ...O.slice(0, open), ...W.filter((q) => keep.has(q.id)), ...by((q) => q.state === "run").slice(0, most > 12 ? 4 : 1)]); return { ...l, studies: l.studies.filter((q) => show.has(q)), done: Math.max(0, D.length - done), open: l.studies.filter((q) => q.state !== "done" && !show.has(q)).length }; });
  const there = new Set(labs.flatMap((l) => l.studies.map((q) => q.id))), waiting = s.waiting.filter((id) => there.has(id)), over = s.waiting.length - waiting.length;
  return { ...s, labs, waiting, running: s.running.filter((id) => there.has(id)), whole: s, says: over || gone ? `Not shown: ${[over ? plural(over, "question") : "", gone ? plural(gone, "lab") : ""].filter(Boolean).join(", ")}` : "" };
}
export function fit<T>(s: State, lay: (s: Part, last: boolean) => T | null, phone = false): T {   // lay gives null when there is no room. A phone has room for all, but nobody scrolls that far
  const long = phone && (s.waiting.length > 14 || s.labs.some((l) => l.studies.filter((q) => q.state === "done").length > 9)), all = long ? null : lay(s, false); if (all && JSON.stringify(all).length < 390_000) return all; for (const [i, v] of LEVELS.entries()) { const d = lay(less(s, v), i === LEVELS.length - 1); if (d && JSON.stringify(d).length < 390_000) return d; } throw new Error("no room for this factory");
}
export const age = (s: State, x: Study) => (x.since ? span(s.now - x.since) : "");
export const thick = (s: State, x: Study) => { const h = (s.now - (x.since || s.now)) / 3600; return h < 24 ? 1.4 : h < 24 * 14 ? 2 : 2.8; };   // a line is thicker when its question is older
const KIND = { decision: "Decision", fault: "Fault", signature: "Signature", start: "Start" };
export const asked = (x: Study) => x.question?.text || (x.question ? KIND[x.question.kind] : "");
export const find = (s: State, id: string) => studies(s).find((x) => x.id === id)!;
export const part = (x: Study, svg: string, more = "") => `<g data-for="${x.id}" class="${cls(x)}${more}">${svg}</g>`;

// ---------- a study: a plate with its code ----------
export const tagW = (s: Study) => Math.max(28, codeWide(s, 12) + 8);
export function plate(s: Study, x: number, y: number, w: number, h: number, marks: Mark[], extra = ""): string {
  marks.push({ id: s.id, what: "study", x, y, w, h });
  return part(s, `${extra}${rect("tag", x, y, w, h, 2)}${codeText(x + w / 2, y + h / 2 + 4.3, s, { size: 12, weight: s.state === "ended" ? 500 : 700, anchor: "middle", cls: "code" })}`);
}

// ---------- a card with a question ----------
export const HEAD = 19;
export type Card = { s: Study; w: number; h: number; lines: string[]; fs: number; low: boolean; when: string };   // low: the time stands under the code
export function card(s: State, x: Study, w: number, fs: number, full: boolean): Card | null {
  const when = age(s, x), low = !!when && codeWide(x, 13) + wide(when, 12, 600) + 20 > w, lines = full ? wrap(asked(x), w - 15, fs, 500) : [];
  if (longest(lines, fs, 500) > w - 14 || (low && wide(when, 12, 600) > w - 5)) return null;
  return { s: x, w, h: HEAD + (low ? 18 : 0) + (lines.length ? lines.length * fs * 1.24 + 9 : 0), lines, fs, low, when };
}
export function cardAt(q: Card, x: number, y: number, marks: Mark[], h = q.h): string {
  marks.push({ id: q.s.id, what: "question", x, y, w: q.w, h }); const y1 = y + HEAD + (q.low ? 18 : 0);
  return part(q.s, `${rect("sheet", x, y, q.w, h)}${rect("strip", x, y, q.w, HEAD)}${codeText(q.low ? x + q.w / 2 : x + 7, y + 14, q.s, { size: 13, weight: 700, cls: "on", anchor: q.low ? "middle" : "start" })}${q.when ? (q.low ? text(x + q.w / 2, y + HEAD + 13.5, q.when, { size: 12, weight: 600, anchor: "middle" }) : text(x + q.w - 7, y + 14, q.when, { size: 12, weight: 600, anchor: "end", cls: "on" })) : ""}${q.lines.map((t, i) => text(x + 7, y1 + 3 + q.fs + i * q.fs * 1.24, t, { size: q.fs })).join("")}`);
}

// ---------- the head line: what waits, what runs, what is finished, and the work from outside of the labs ----------
export function facts(s: State): string { const xs = studies(s), k = (q: Study["state"]) => xs.filter((x) => x.state === q).length, gone = k("ended"); return xs.length ? `${k("done")} of ${xs.length} finished${gone ? `, ${gone} ended early (dashed)` : ""}` : ""; }
export function head(some: Part, W: number, phone: boolean, notes: string[], marks: Mark[]): { svg: string; h: number } {   // notes: what the signs mean, the most useful one first
  const s = some.whole || some, h = headline(s), says = some.says || "", big = 20, a = wide(h.waits, big, 700), b = wide(h.runs, big, 700), red = s.waiting.length ? "red" : "", blue = s.running.length && !s.stopped ? "blue" : ""; const f = says ? facts(s).replace(" (dashed)", "") : facts(s), th = phone ? 24 : 18;
  const lead = "Outside of the labs", tasks = s.queue.ready + s.queue.held ? `${plural(s.queue.ready, "task")} can start, ${s.queue.held.toLocaleString("en-US")} held` : "", words = s.outside.length < 3, most = (() => { let room = phone ? W - wide(lead, 12) - 90 : W - a - b - 60 - wide(f, 13) - (says ? wide(says, 13) + 20 : 0) - wide(lead, 12) - 80, k = 0; for (const q of s.outside) { room -= tagW(q) + (words && q.answer ? wide(q.answer, 12, 600) + 18 : 6); if (room < 0 && k) break; k++; } return k; })(), outer = s.outside.slice(0, most), rest = s.outside.length - most, plus = rest ? `and ${rest} more` : "", one = outer.map((q) => tagW(q) + (words && q.answer ? wide(q.answer, 12, 600) + 18 : 6)), out = s.outside.length ? wide(lead, 12) + 10 + sum(one) + (plus ? wide(plus, 12) + 4 : 0) : 0;
  const outside = (x: number, y: number) => { let u = x + wide(lead, 12) + 10, g = text(x, y + 4.3, lead, { size: 12, cls: "soft" }); outer.forEach((q, i) => { g += plate(q, u, y - th / 2, tagW(q), th, marks) + (words && q.answer ? text(u + tagW(q) + 6, y + 4.3, q.answer, { size: 12, weight: 600 }) : ""); u += one[i]; }); return g + (plus ? text(u + 2, y + 4.3, plus, { size: 12, cls: "soft" }) : ""); };
  let svg = text(0, 18, h.waits, { size: big, weight: 700, cls: red });
  if (phone) { svg += text(0, 42, h.runs, { size: big, weight: 700, cls: blue }); let y = 62; for (const t of [says, f, ...notes].filter(Boolean)) for (const l of wrap(t, W, 12)) { svg += text(0, y, l, { size: 12, cls: "soft" }); y += 16; } if (out) { svg += outside(0, y + 6); y += 26; } return { svg, h: y }; }
  svg += text(a + 18, 18, h.runs, { size: big, weight: 700, cls: blue }); let x = a + b + 38, right = W; const say = (t: string) => { const z = x + wide(t, 13) <= right ? 13 : 12; if (!t || x + wide(t, z) > right) return; svg += text(x, 18, t, { size: z, cls: "soft" }); x += wide(t, z) + (says ? 14 : 20); };
  if (out && x + out <= W) { svg += outside(W - out, 12); right = W - out - (says ? 12 : 20); }
  say(says); say(f); notes.forEach(say); if (tasks && x + wide(tasks, 13) <= right) { svg += text(right, 18, tasks, { size: 13, cls: "soft", anchor: "end" }); }
  return { svg, h: 28 };
}
// the owner, standing: feet at y, about 40 high at k = 1
export const owner = (x: number, y: number, k: number, hot: boolean) => { const X = (v: number) => n(x + v * k), Y = (v: number) => n(y - v * k); return `<g class="you${hot ? " hot" : ""}">${oval("limb", x, y - 35 * k, 4.6 * k)}<path class="limb" d="M${X(-3)} ${Y(0)}V${Y(15)}M${X(3)} ${Y(0)}V${Y(15)}M${X(-7)} ${Y(14)}V${Y(24)}a${n(4 * k)} ${n(4 * k)} 0 0 1 ${n(4 * k)} ${n(-4 * k)}H${X(3)}a${n(4 * k)} ${n(4 * k)} 0 0 1 ${n(4 * k)} ${n(4 * k)}V${Y(14)}M${X(-3)} ${Y(15)}V${Y(22)}M${X(3)} ${Y(15)}V${Y(22)}"/></g>`; };
// the picture to keep is the same drawing on less ground, drawn larger
export const LARGE = 1.3;
