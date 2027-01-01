// Where the piers and the ships are. Only numbers and words, nothing is drawn here. All columns are equally wide, so a place always means the same time.
import { chipWide, codeWide, hallHigh, longest, plateSays, wide, wrap, type State, type Study, type Team } from "../kit.ts";

export type Level = { lines: 1 | 2 | 3; topic: boolean; says: boolean; low?: boolean };   // what a ship says: its code and the time, its topic, and with three lines how it stands. says: the plate of a lab has place for its counts. low: with a little less air
export const LEVELS: Level[] = [{ lines: 3, topic: true, says: true }, { lines: 2, topic: true, says: true }, { lines: 2, topic: true, says: true, low: true }, { lines: 2, topic: true, says: false }, { lines: 1, topic: true, says: true }, { lines: 1, topic: true, says: false }, { lines: 1, topic: false, says: false }];
export type Words = { time: string; topic: string; state: string; stage: string; tip: string };   // stage: only for open projects. tip: what the pointer says
export type Ship = { x: Study; dx: number; dy: number; w: number; h: number; topic: boolean; stage: "" | "time" | "topic" | "below"; to: number; q: Words };   // measured from the corner of its row. stage: where it stands. to: how far the water beside it is free
export type Pier = { team: Team; h: number; hall: number; ships: Ship[]; doors: Ship[] };
export type Plan = { level: Level; u: number; side: number; cols: number[]; names: string[][]; head: number; piers: Pier[]; h: number; chips: boolean };
export const BOW = 6, PAD = 7, HIGH = { 1: 21, 2: 33, 3: 51 }, GAP = 4, NOW = 11;
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), most = (xs: number[]) => Math.max(0, ...xs);

export function shipWide(x: Study, q: Words, l: Level, topic: boolean, u: number): number {
  const first = codeWide(x, 13 * u) + (q.time ? 6 * u + wide(q.time, 13 * u, 600) : 0) + (x.state === "ended" ? 16 * u : 0) + (x.state === "run" ? NOW * u : 0), name = topic && q.topic ? wide(q.topic, 13 * u) : 0;
  return Math.max(l.lines === 1 ? first + (name ? 7 * u + name : 0) : Math.max(first, name), l.lines === 3 ? wide(q.state, 12 * u, 600) : 0, 22 * u) + 2 * PAD * u;
}
// an open project also says its stage behind the time, or behind its topic in a single line, when the water beside it is free. So this never costs a row
function berth(c: Ship, named: boolean, two: boolean, to: number, u: number): void {
  c.to = to; if (!c.q.stage) return; const w = 2 * PAD * u + (named && c.q.topic ? wide(c.q.topic, 13 * u) + 7 * u : 0) + (c.x.state === "run" ? NOW * u : 0) + codeWide(c.x, 13 * u) + 6 * u + (c.q.time ? wide(c.q.time, 13 * u, 600) + 7 * u : 0) + wide(c.q.stage, 13 * u); if (c.dx + Math.max(c.w, w) <= to) { c.w = Math.max(c.w, w); c.stage = named ? "topic" : "time"; return; }
  const w2 = 2 * PAD * u + wide(c.q.topic, 13 * u) + 7 * u + wide(c.q.stage, 13 * u); if (two && c.q.topic && c.dx + Math.max(c.w, w2) <= to) { c.w = Math.max(c.w, w2); c.stage = "topic"; }
}
// or below its topic, when the water above it is free
function raise(c: Ship, all: Ship[], u: number): void {
  const more = 15 * u, top = c.dy - more, w = Math.max(c.w, wide(c.q.stage, 13 * u) + 2 * PAD * u); if (c.stage || !c.q.stage || top < 2 * u || c.dx + w > c.to || all.some((o) => o !== c && o.dy < c.dy && o.dy + o.h + GAP * u > top && o.dx < c.dx + w + (BOW + GAP) * u && o.dx + o.w + (BOW + GAP) * u > c.dx)) return;
  c.dy = top; c.h += more; c.w = w; c.stage = "below";
}
// or in place of the topic, when that is the name of the pier
function instead(c: Ship, pier: string, u: number): void {
  if (c.stage || !c.q.stage || !c.q.topic || !pier.startsWith(c.q.topic)) return; const w = wide(c.q.stage, 13 * u) + 2 * PAD * u; if (c.dx + w <= c.to) { c.w = Math.max(c.w, w); c.q = { ...c.q, topic: c.q.stage }; }
}
export function plan(s: State, ts: Team[], names: string[], at: (x: Study) => number, order: (a: Study, b: Study) => number, words: (x: Study) => Words, W: number, H: number, level: Level, u: number, chips = false, even = true, tell = true): Plan | null {
  const says = (t: Team) => (level.says ? [...t.note.split(" "), ...(plateSays(t)[0] || "").split(" ")] : []); let side = Math.max(longest(ts.flatMap((t) => t.name.split(" ")), 15 * u, 700), longest(ts.flatMap(says), 13 * u), 78 * u) + 18 * u; while (side < W * 0.19 && ts.some((t) => wrap(t.name, side - 16 * u, 15 * u, 700).length > 2)) side += 4;
  if (chips && sum(s.outside.map((x) => chipWide(x, "bare", "") * u + 4 * u)) > side - 62 * u) return null;
  const R = W - side, said = words; words = (x) => (tell || (x.state !== "done" && x.state !== "ended") ? said(x) : { ...said(x), time: "" });
  const gap = (level.low ? 2 : level.lines === 2 && !level.says ? 3 : GAP) * u, high = (level.low ? 32 : HIGH[level.lines]) * u, full = (x: Study, topic = level.topic) => shipWide(x, words(x), level, topic, u) + BOW * u + gap, cell = (t: Team, i: number) => t.studies.filter((x) => at(x) === i).sort(order);
  let cols = names.map(() => R / names.length); const tooWide = (x: Study, w: number) => full(x) > w - gap;
  if (!even) { const least = names.map((g, i) => Math.max(longest(g.split(" "), 12 * u, 600) + 12 * u, ...ts.flatMap((t) => cell(t, i).map((x) => full(x, false) + gap)))), want = names.map((_, i) => Math.max(least[i], ...ts.map((t) => sum(cell(t, i).map((x) => full(x, false))) + gap))), free = R - sum(least), more = sum(want.map((w, i) => w - least[i])); if (free < 0) return null; cols = least.map((l, i) => l + (free >= more ? want[i] - l + (free - more) / names.length : (free * (want[i] - l)) / more)); }
  if (ts.some((t) => t.studies.some((x) => full(x, level.lines > 1) > cols[at(x)] - gap))) return null;
  const left = cols.map((_, i) => side + sum(cols.slice(0, i))), step = high + gap;
  const piers = ts.map((t): Pier => {
    const all = names.map((_, i) => { const rows: Ship[][] = []; let used = Infinity; for (const x of cell(t, i)) { const topic = level.topic && (level.lines > 1 || !tooWide(x, cols[i])), w = full(x, topic); if (used + w > cols[i] + 0.5) { rows.push([]); used = gap; } rows[rows.length - 1].push({ x, dx: left[i] + used, dy: 0, w: w - gap - BOW * u, h: high, topic, stage: "", to: 0, q: words(x) }); used += w; } for (const r of rows) if (level.lines < 3) r.forEach((c, j) => berth(c, level.lines === 1 && c.topic, level.lines === 2, (r[j + 1]?.dx ?? left[i] + cols[i]) - gap - BOW * u, u)); return rows; });
    const k = Math.max(1, ...all.map((q) => q.length)), h = Math.max(k * step + (level.says && !level.low ? 5 : 2) * u, (wrap(t.name, side - 16 * u, 15 * u, 700).length * 17 + (level.says ? wrap(t.note, side - 16 * u, 13 * u).length + wrap(plateSays(t)[0] || "", side - 16 * u, 13 * u).length : 0) * 16 + (level.low ? 9 : 10)) * u);
    // the longest time stands at the bottom, beside the pier, so the reading goes down and out
    for (const q of all) q.forEach((r, j) => r.forEach((c) => (c.dy = h - (q.length - j) * step)));
    const ships = all.flatMap((q) => q.flat()), doors = ships.filter((c) => c.x.state === "wait" && c.dy + step > h - 1); return { team: t, h, hall: hallHigh(doors.length, u, level.lines < 3) - (level.low && doors.length ? 2 * u : 0), ships, doors };
  });
  const heads = names.map((g, i) => wrap(g, cols[i] - 9 * u, 12 * u, 600)), head = Math.max(chips ? 28 : 0, most(heads.map((q) => q.length)) * 14 + 10) * u, h = head + sum(piers.map((r) => r.h + r.hall)); if (h > H) return null;
  const up = Math.min((H - h) / piers.length, 16 * u); for (const r of piers) { r.h += up; for (const c of r.ships) c.dy += up; if (level.lines < 3) for (const c of r.ships) { raise(c, r.ships, u); if (level.lines === 2) instead(c, r.team.name, u); } }
  return { level, u, side, cols, names: heads, head, piers, h: h + up * piers.length, chips };
}
