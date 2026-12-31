// How the rooms of the stages lie along their halls. Only numbers, nothing is drawn here.
import { longest, open, ranked, roomHigh, roomWide, wings, wrap, type Says, type State, type Study, type Wing } from "../kit.ts";

export type Card = { x: Study; dx: number; dy: number; w: number; h: number };
export type Place = { stage: number; name: string[]; x: number; w: number; cards: Card[]; n: number };   // x: from the left edge of the plan. n: how many projects are in it
export type Side = { rooms: Place[]; h: number; waits: number };
export type Floor = { wing: Wing; up: Side; down: Side | null; hall: number; head: number };   // the rooms above and below the hall. head: the line above them that names the labs
export type Plan = { floors: Floor[]; h: number; f: Says; u: number; gap: number };
const c = (topic: number, state: Says["state"], back: boolean, cost: Says["cost"]): Says => ({ cost, topic, state, back, head: true, who: true });
export const MODES: Says[] = [c(2, true, true, "below"), c(3, true, true, "below"), c(2, true, false, "below"), c(3, "answers", false, "below"), c(3, true, false, false), c(3, false, false, false), c(0, true, false, "below"), c(0, false, false, "below"), c(0, false, false, false), { cost: false, topic: 0, state: false, back: false, small: true, who: true }];
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), PAD = 6;
export const hallHigh = (doors: number, u: number, two: boolean, tight: boolean) => (doors || two ? Math.max(tight ? 16 : 28, doors * (tight ? 5 : 7) + (tight ? 11 : 14)) * u : 0);

// one row of rooms. A room gets places side by side until the row is as low as it can be
function row(all: Study[][], stages: Wing["stages"], from: number, W: number, f: Says, u: number, who: (x: Study) => string): Side | null {
  const P = PAD * u, G = (f.small ? 4 : 5) * u, live = all.map((xs) => xs.some(open)), label = (i: number) => `${from + i + 1}. ${stages[from + i].name}`, name = all.map((_, i) => longest(label(i).split(" "), 13 * u, 700) + 2 * P + 3), card = all.map((xs) => Math.max(0, ...xs.map((x) => roomWide(x, f, u, who(x))))), across = all.map((xs) => (xs.length ? 1 : 0));
  const need = (i: number, k = across[i]) => Math.max(name[i], k ? k * (card[i] + G) - G + 2 * P + 3 : 0); if (sum(all.map((_, i) => need(i))) > W) return null;
  const widths = () => { const base = all.map((_, i) => need(i)), free = W - sum(base), k = across.map((a) => (a ? 3 * a : 1)), t = sum(k); return base.map((b, i) => b + (free * k[i]) / t); };
  const lines = (xs: Study[], k: number, w: number) => { const out: { xs: Study[]; h: number }[] = [], cw = (w - 2 * P + G) / k - G; for (let i = 0; i < xs.length; i += k) { const q = xs.slice(i, i + k); out.push({ xs: q, h: Math.max(...q.map((x) => roomHigh(x, cw, f, u))) }); } return { out, cw }; };
  const high = (w: number[]) => Math.max(...all.map((xs, i) => { const head = wrap(label(i), w[i] - 2 * P, 13 * u, live[i] ? 700 : 500).length * 15 * u + (f.small ? 9 : 12) * u; return head + (xs.length ? sum(lines(xs, across[i], w[i]).out.map((q) => q.h + G)) + P - G + 2 : 4 * u); }));
  for (let best = high(widths()); ; ) { let to = -1; for (let i = 0; i < all.length; i++) { if (across[i] >= all[i].length) continue; across[i]++; if (sum(all.map((_, j) => need(j))) <= W) { const h = high(widths()); if (h < best - 1) { best = h; to = i; } } across[i]--; } if (to < 0) break; across[to]++; }
  const w = widths(), h = high(w); let x = 0;
  const rooms = all.map((xs, i): Place => { const t = wrap(label(i), w[i] - 2 * P, 13 * u, live[i] ? 700 : 500), cards: Card[] = []; let y = t.length * 15 * u + (f.small ? 9 : 12) * u; if (xs.length) { const { out, cw } = lines(xs, across[i], w[i]); for (const q of out) { q.xs.forEach((z, j) => cards.push({ x: z, dx: P + j * (cw + G), dy: y, w: cw, h: q.h })); y += q.h + G; } } const p = { stage: from + i, name: t, x, w: w[i], cards, n: xs.length }; x += w[i]; return p; });
  return { rooms, h, waits: all.flat().filter((z) => z.state === "wait").length };
}
// the projects of one lab stand together, in the order of the signs above them
export function beside(s: State): (a: Study, b: Study) => number { const rank = ranked(s), lab = new Map(s.labs.flatMap((l, i) => l.studies.map((x) => [x.id, i]))); return (a, b) => lab.get(a.id)! - lab.get(b.id)! || rank(a, b); }
export function plan(s: State, W: number, H: number, f: Says, u: number, who: (x: Study) => string, head: (w: Wing) => number): Plan | null {
  const by = beside(s);
  const floors: Floor[] = [], gap = (f.small ? 8 : 16) * u;
  for (const wing of wings(s)) {
    const of = wing.teams, all = wing.stages.map((_, i) => wing.teams.flatMap((t) => t.studies.filter((x) => x.stage === i)).sort(by)), n = all.length; let best: Floor | null = null; const tall = (q: Floor) => q.up.h + q.hall + (q.down?.h || 0);
    const try1 = (cut: number) => { const up = row(all.slice(0, cut), wing.stages, 0, W, f, u, who), down = cut < n ? row(all.slice(cut), wing.stages, cut, W, f, u, who) : null; if (!up || (cut < n && !down)) return; const q: Floor = { wing, up, down, hall: hallHigh(up.waits + (down?.waits || 0), u, !!down, !!f.small), head: head(wing) }; if (!best || tall(q) < tall(best) - 1) best = q; };
    try1(n); if (n > 3 && of.length + all.flat().length > 4) for (const cut of new Set([0.4, 0.55, 0.65, 0.75].map((q) => Math.round(q * n)))) try1(cut); if (!best) return null; floors.push(best);
  }
  const h = sum(floors.map((q) => q.head + q.up.h + q.hall + (q.down?.h || 0))) + gap * Math.max(0, floors.length - 1); if (h > H) return null;
  // the free height goes to the rows of rooms and to the cards in them
  const rows = floors.flatMap((q) => [q.up, ...(q.down ? [q.down] : [])]), more = Math.min((H - h) / Math.max(1, rows.length), 16 * u); for (const r of rows) r.h += more;
  return { floors, h: h + more * rows.length, f, u, gap };
}
