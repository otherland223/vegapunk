// How the rooms of the stages lie along their halls. Only numbers, nothing is drawn here. All rooms of a hall are equally wide and every project
// in it is equally high, so the height of a pile says how much open work stands there.
import { codeWide, endings, longest, ranked, roomHigh, roomWide, wide, wings, wrap, type Says, type State, type Study, type Wing } from "../kit.ts";

export type Card = { x: Study; dx: number; dy: number; w: number; h: number };
export type Place = { stage: number; name: string[]; x: number; w: number; cards: Card[]; n: number; under: boolean; lines: number };   // n: how many open projects are in it. under: the number stands below the name. lines: of the topic, in a small box
export type Shelf = { titles: { t: string; x: number; y: number }[]; cards: Card[]; h: number };   // what is finished or ended: no open work, so it stands outside of the rooms
export type Floor = { wing: Wing; rooms: Place[]; h: number; hall: number; head: number; shelf: Shelf | null };   // head: the line above them that names the labs
export type Plan = { floors: Floor[]; h: number; l: Level; u: number; gap: number; top: number; shelf: Shelf | null };   // top: how much is in the fullest room
export type Level = { f: Says | null; most: number; join?: boolean };   // join: one shelf below all halls. f: a project is a room with the name of its lab. null: a small box with the number of its lab, as on the sign, and with its topic on at most so many lines where its hall has the width
const c = (topic: number, state: Says["state"]): Level => ({ f: { cost: false, topic, state, back: false, head: true, who: true }, most: 0 });
export const SMALL: Says = { cost: false, topic: 0, state: false, back: false, small: true, who: true };
export const LEVELS: Level[] = [c(1, true), c(2, true), { f: null, most: 2 }, { f: null, most: 1 }, { f: null, most: 1, join: true }, { f: null, most: 0 }, { f: null, most: 0, join: true }];
export const TILE = 15, boxHigh = (lines: number) => [25, 36, 50][lines];
// the least width of a small box with its topic on so many lines
function boxWide(x: Study, lines: number, u: number): number {
  const one = TILE * u + 11 * u + codeWide(x, 13 * u) + (x.state === "run" ? 11 * u : 0); if (!lines || !x.short) return one; let w = longest(x.short.split(" "), 13 * u); while (wrap(x.short, w, 13 * u).length > lines) w += 2; return Math.max(one, w + (TILE + 11) * u);
}
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), PAD = 5, G = 4;
export const closed = (x: Study) => x.state === "done" || x.state === "ended", NUMBER = 24;
const hallHigh = (doors: number, u: number, tight: boolean) => (doors ? Math.max(tight ? 15 : 20, doors * (tight ? 5 : 7) + 11) * u : 0);
// the finished and the ended ones in a line of small boxes behind one number
export function shelf(xs: Study[], end: string, x0: number, W: number, u: number, who: (x: Study) => string): Shelf | null {
  if (!xs.length) return null; const H = 24 * u, cards: Card[] = [], titles: Shelf["titles"] = [], to = x0 + W - 4 * u; let x = x0, y = 3 * u;
  for (const [t, qs] of endings(xs, end)) qs.forEach((q, i) => { const w = roomWide(q, SMALL, u, who(q)) + (q.state === "ended" ? 16 : 3) * u, air = !i && x > x0 ? 14 * u : 0, tw = i ? 0 : wide(t, 13 * u, 600) + 12 * u; if (x > x0 && x + air + tw + w > to) { x = x0; y += H + 3 * u; } else x += air; if (tw) { titles.push({ t, x, y: y + 16.5 * u }); x += tw; } cards.push({ x: q, dx: x, dy: y, w, h: H }); x += w + G * u; });
  return { titles, cards, h: y + H + 3 * u };
}
// the projects of one lab stand together, in the order of the signs above them
export function beside(s: State): (a: Study, b: Study) => number { const rank = ranked(s), lab = new Map(s.labs.flatMap((l, i) => l.studies.map((x) => [x.id, i]))); return (a, b) => lab.get(a.id)! - lab.get(b.id)! || rank(a, b); }
// in a room: what waits stands lowest, at its door to the hall. So no door lies under a project that works
export const atDoor = (by: (a: Study, b: Study) => number) => (a: Study, b: Study): number => Number(a.state === "wait") - Number(b.state === "wait") || by(a, b);
export const doneFirst = (by: (a: Study, b: Study) => number) => (a: Study, b: Study): number => Number(a.state === "ended") - Number(b.state === "ended") || by(a, b);
// the stages that get a room: all but the last one, where only finished work stands
export const stagesOf = (w: Wing): number[] => w.stages.map((_, i) => i).filter((i) => i < w.stages.length - 1 || w.stages.length === 1 || w.teams.some((t) => t.studies.some((x) => x.stage === i && !closed(x))));
export function plan(s: State, W: number, H: number, l: Level, u: number, who: (x: Study) => string, no: (x: Study) => string, head: (w: Wing) => number): Plan | null {
  const by = beside(s), P = PAD * u, g = G * u, tight = !l.f, last = tight && l.join && !l.most, gap = (last ? 4 : tight ? 8 : 12) * u, floors: Floor[] = []; let top = 0;
  for (const wing of wings(s)) {
    const at = stagesOf(wing), xs = wing.teams.flatMap((t) => t.studies), all = at.map((i) => xs.filter((x) => x.stage === i && !closed(x)).sort(atDoor(by))), w = W / at.length, cw = w - 2 * P, open = all.flat();
    const f = l.f, fits = (k: number) => open.every((x) => boxWide(x, k, u) <= cw), lines = f ? 0 : [1, 2].find((k) => k <= l.most && fits(k)) || 0; if (f ? open.some((x) => roomWide(x, f, u, who(x)) > cw) : !fits(lines)) return null;
    const ch = f ? Math.max(0, ...open.map((x) => roomHigh(x, cw, f, u))) : boxHigh(lines) * u, heads = (under: boolean) => at.map((i, k) => { const b = all[k].length ? 700 : 500, max = w - 2 * P - 2 * u - (all[k].length && !under ? wide(String(all[k].length), NUMBER * u, 700) + 9 * u : 0), t = wrap(wing.stages[i].name, max, 13 * u, b); return longest(t, 13 * u, b) > max ? null : t; }), beside1 = heads(false), under = beside1.some((t) => !t), names = (under ? heads(true) : beside1) as string[][]; if (names.some((t) => !t)) return null;
    const title = (under ? Math.max(...names.map((t) => t.length)) * 15 + 7 + NUMBER : Math.max(NUMBER + 5, Math.max(...names.map((t) => t.length)) * 15 + 7)) * u, most = Math.max(0, ...all.map((q) => q.length)), h = title + most * (ch + g) + 3 * u; top = Math.max(top, most);
    const rooms = all.map((q, k): Place => ({ stage: at[k], name: names[k], x: k * w, w, n: q.length, under, lines, cards: q.map((x, j) => ({ x, dx: P, dy: h - 2 * u - (q.length - j) * (ch + g), w: cw, h: ch })) }));
    floors.push({ wing, rooms, h, hall: hallHigh(open.filter((x) => x.state === "wait").length, u, tight) - (last && open.some((x) => x.state === "wait") ? u : 0), head: head(wing), shelf: l.join ? null : shelf(xs.filter(closed).sort(doneFirst(by)), wing.stages[wing.stages.length - 1].name, 8 * u, W - 8 * u, u, no) });
  }
  const all1 = l.join ? shelf(s.labs.flatMap((q) => q.studies).filter(closed).sort(doneFirst(by)), "Finished work", 8 * u, W - 8 * u, u, no) : null;
  const h = (all1 ? all1.h + gap : 0) + sum(floors.map((q) => q.head + q.h + q.hall + (q.shelf?.h || 0))) + gap * Math.max(0, floors.length - 1); if (h > H) return null;
  // the free height is air above the piles, which stand on the floor at the hall
  const more = Math.min((H - h) / Math.max(1, floors.length), 22 * u); for (const q of floors) { q.h += more; for (const r of q.rooms) for (const k of r.cards) k.dy += more; }
  return { floors, h: h + more * floors.length, l, u, gap, top, shelf: all1 };
}
