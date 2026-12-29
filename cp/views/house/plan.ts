// Which storeys the house has, how wide each stage is and how high each storey. Only numbers, nothing is drawn here.
import { longest, open, plateSays, ranked, roomHigh, roomWide, wrap, type Says, type State, type Study, type Team, type Wing, wings } from "../kit.ts";

export type Cell = { x: Study; dx: number; dy: number; w: number; h: number };   // a project in its room, measured from the corner of the storey
export type Storey = { team: Team; h: number; hall: number; cells: Cell[]; doors: Cell[] };
export type Floors = { wing: Wing; cols: number[]; names: string[][]; head: number; storeys: Storey[] };   // cols: the widths of the stages
export type Plan = { floors: Floors[]; side: number; h: number; f: Says; u: number };

const says = (cost: Says["cost"], topic: number, state: Says["state"], back: boolean): Says => ({ cost, topic, state, back });
const LINES: Says[] = [says(true, 3, true, true), says(true, 3, "answers", true), says("below", 4, "answers", true), says(true, 2, false, true), says(true, 2, "answers", false), says(true, 3, false, false), says("below", 3, false, false), says(false, 3, false, false), says("below", 0, "answers", true), says("below", 0, false, true), says("below", 0, false, false), { ...says(false, 0, false, false), small: true }];
export type Mode = { f: Says; squeeze: boolean };   // squeeze: a stage without a project may lose its name
export const MODES: Mode[] = LINES.flatMap((f) => (f.small ? [{ f, squeeze: true }] : [{ f, squeeze: false }, { f, squeeze: true }]));
export const hallHigh = (doors: number, u: number, tight = false) => (doors ? Math.max(tight ? 14 : 16, doors * (tight ? 5 : 7) + 9) * u : 0);
const inStage = (xs: Study[], i: number) => xs.filter((x) => x.stage === i);

export function plan(s: State, W: number, H: number, { f, squeeze }: Mode, u: number): Plan | null {
  const ws = wings(s), by = ranked(s), all = ws.flatMap((w) => w.teams), tight = !!f.small, words = longest([...all.flatMap((t) => [...t.note.split(" "), ...plateSays(t).slice(0, 1).flatMap((q) => q.split(" "))])], 13 * u);
  let side = tight ? Math.min(W * 0.26, longest(all.map((t) => t.name), 15 * u, 700) + 18 * u) : Math.max(longest(all.flatMap((t) => t.name.split(" ")), 15 * u, 700), words, 78 * u) + 18 * u; while (!tight && side < W * 0.19 && all.some((t) => wrap(t.name, side - 16 * u, 15 * u, 700).length > 2)) side += 4;
  const R = W - side, floors: Floors[] = [];
  for (const wing of ws) {
    const n = wing.stages.length, teams = wing.teams.map((t) => ({ t, at: Array.from({ length: n }, (_, i) => inStage(t.studies, i).sort((a, b) => by(b, a))) }));
    const min = wing.stages.map((_, i) => Math.max(0, ...teams.flatMap((t) => t.at[i].map((x) => roomWide(x, f, u))))), live = wing.stages.map((_, i) => teams.some((t) => t.at[i].some(open))), name = wing.stages.map((g, i) => (squeeze && !live[i] ? 24 * u : longest(g.name.split(" "), 12 * u, 700) + 10 * u)), across = min.map(() => 1), width = (i: number, k = across[i]) => Math.max(name[i], k * min[i]);
    if (min.reduce((a, _, i) => a + width(i), 0) > R) return null;
    // how high one storey is: in each stage the projects stand side by side, then in the next line
    const rows = (xs: Study[], k: number) => Array.from({ length: Math.ceil(xs.length / k) }, (_, r) => xs.slice(Math.max(0, xs.length - (Math.ceil(xs.length / k) - r) * k), xs.length - (Math.ceil(xs.length / k) - r - 1) * k));
    const tall = (cols: number[]) => teams.map(({ t, at }) => Math.max((wrap(t.name, side - 16 * u, 15 * u, 700).length * 17 + (f.cost ? wrap(t.note, side - 16 * u, 13 * u).length + wrap(plateSays(t)[0] || "", side - 16 * u, 13 * u).length : 0) * 16 + (tight ? 7 : 14)) * u, ...at.map((xs, i) => rows(xs, across[i]).reduce((a, r) => a + Math.max(...r.map((x) => roomHigh(x, cols[i] / across[i], f, u))), 0))));
    const spread = () => { const base = min.map((_, i) => width(i)), free = R - base.reduce((a, b) => a + b, 0), k = min.map((m, i) => (m ? 3 * across[i] : 1)), all = k.reduce((a, b) => a + b, 0); return base.map((b, i) => b + (k[i] / all) * free); }, sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
    // a stage gets a second and a third place side by side where that makes the house lower
    for (let best = sum(tall(spread())); ; ) { let to = -1; for (let i = 0; i < n; i++) { if (teams.every((t) => t.at[i].length <= across[i])) continue; across[i]++; if (sum(min.map((_, j) => width(j))) <= R) { const h = sum(tall(spread())); if (h < best - 1) { best = h; to = i; } } across[i]--; } if (to < 0) break; across[to]++; }
    const cols = spread(), hs = tall(cols), left = cols.map((_, i) => side + sum(cols.slice(0, i))), names = wing.stages.map((g, i) => { const t = wrap(g.name, cols[i] - 9 * u, 12 * u, live[i] ? 700 : 500); return longest(t, 12 * u, live[i] ? 700 : 500) > cols[i] - 8 * u ? [] : t; });
    floors.push({ wing, cols, names, head: (Math.max(...names.map((q) => q.length)) * 14 + 10) * u, storeys: teams.map(({ t, at }, j): Storey => {
      const cells = at.flatMap((xs, i) => { let y = 0; const rs = rows(xs, across[i]); return rs.flatMap((r, q) => { const h = q === rs.length - 1 ? hs[j] - y : Math.max(...r.map((x) => roomHigh(x, cols[i] / across[i], f, u))), w = cols[i] / r.length, out = r.map((x, z): Cell => ({ x, dx: left[i] + z * w, dy: y, w, h })); y += h; return out; }); }), doors = cells.filter((c) => c.x.state === "wait" && Math.abs(c.dy + c.h - hs[j]) < 1);
      return { team: t, h: hs[j], hall: hallHigh(doors.length, u, tight), cells, doors }; }) });
  }
  const h = floors.reduce((a, q) => a + q.head + q.storeys.reduce((b, t) => b + t.h + t.hall, 0), 0); if (h > H) return null;
  // the free height goes to the storeys
  const all1 = floors.flatMap((q) => q.storeys), more = Math.min((H - h) / all1.length, 26 * u); for (const t of all1) { for (const c of t.cells) if (Math.abs(c.dy + c.h - t.h) < 1) c.h += more; t.h += more; }
  return { floors, side, h, f, u };
}
