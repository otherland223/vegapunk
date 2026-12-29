// A row for each lab behind its name plate, and columns that all labs of a sheet share: how wide each column is and how high each row.
// House uses it with the stages as columns, Harbour with the time. Only numbers, nothing is drawn here.
import { longest, open, plateSays, ranked, roomHigh, roomWide, wrap, type Says, type State, type Study, type Team } from "./kit.ts";

export type Cell = { x: Study; dx: number; dy: number; w: number; h: number };   // a project in its place, measured from the corner of the row
export type Lane = { team: Team; h: number; hall: number; cells: Cell[]; doors: Cell[] };
export type Sheet = { names: string[]; teams: Team[] };
export type How = { at: (x: Study) => number; who?: (x: Study) => string; pad?: { w: number; h: number }; says?: (x: Study, f: Says) => Says };   // at: the column of a project. who: a word beside its code. pad: free place around it. says: what one project says, where that differs from the others
export type Laid = { sheet: Sheet; cols: number[]; names: string[][]; head: number; rows: Lane[] };   // cols: the widths of the columns
export type Grid = { sheets: Laid[]; side: number; h: number; f: Says; u: number };

export type GridMode = { f: Says; squeeze: boolean };   // squeeze: a column without a project may lose its name
export const hallHigh = (doors: number, u: number, tight = false) => (doors ? Math.max(tight ? 14 : 16, doors * (tight ? 5 : 7) + 9) * u : 0);

export function grid(s: State, ws: Sheet[], how: How, W: number, H: number, { f, squeeze }: GridMode, u: number): Grid | null {
  const pad = { w: (how.pad?.w || 0) * u, h: (how.pad?.h || 0) * u }, F = (x: Study) => how.says?.(x, f) || f, wideOf = (x: Study) => roomWide(x, F(x), u, how.who?.(x)) + pad.w, highOf = (x: Study, w: number) => roomHigh(x, w - pad.w, F(x), u) + pad.h, by = ranked(s), all = ws.flatMap((w) => w.teams), tight = !!f.small, words = longest([...all.flatMap((t) => [...t.note.split(" "), ...plateSays(t).slice(0, 1).flatMap((q) => q.split(" "))])], 13 * u);
  let side = tight ? Math.min(W * 0.26, longest(all.map((t) => t.name), 15 * u, 700) + 18 * u) : Math.max(longest(all.flatMap((t) => t.name.split(" ")), 15 * u, 700), words, 78 * u) + 18 * u; while (!tight && side < W * 0.19 && all.some((t) => wrap(t.name, side - 16 * u, 15 * u, 700).length > 2)) side += 4;
  const R = W - side, laid: Laid[] = [];
  for (const sheet of ws) {
    const n = sheet.names.length, teams = sheet.teams.map((t) => ({ t, at: Array.from({ length: n }, (_, i) => t.studies.filter((x) => how.at(x) === i).sort((a, b) => by(b, a))) }));
    const min = sheet.names.map((_, i) => Math.max(0, ...teams.flatMap((t) => t.at[i].map(wideOf)))), live = sheet.names.map((_, i) => teams.some((t) => t.at[i].some(open))), name = sheet.names.map((g, i) => (squeeze && !live[i] ? 24 * u : longest(g.split(" "), 12 * u, 700) + 10 * u)), across = min.map(() => 1), width = (i: number, k = across[i]) => Math.max(name[i], k * min[i]);
    if (min.reduce((a, _, i) => a + width(i), 0) > R) return null;
    // how high one row is: in each column the projects stand side by side, then in the next line
    const lines = (xs: Study[], k: number) => Array.from({ length: Math.ceil(xs.length / k) }, (_, r) => xs.slice(Math.max(0, xs.length - (Math.ceil(xs.length / k) - r) * k), xs.length - (Math.ceil(xs.length / k) - r - 1) * k));
    const tall = (cols: number[]) => teams.map(({ t, at }) => Math.max((wrap(t.name, side - 16 * u, 15 * u, 700).length * 17 + (f.cost ? wrap(t.note, side - 16 * u, 13 * u).length + wrap(plateSays(t)[0] || "", side - 16 * u, 13 * u).length : 0) * 16 + (tight ? 7 : 14)) * u, ...at.map((xs, i) => lines(xs, across[i]).reduce((a, r) => a + Math.max(...r.map((x) => highOf(x, cols[i] / across[i]))), 0))));
    const spread = () => { const base = min.map((_, i) => width(i)), free = R - base.reduce((a, b) => a + b, 0), k = min.map((m, i) => (m ? 3 * across[i] : 1)), all = k.reduce((a, b) => a + b, 0); return base.map((b, i) => b + (k[i] / all) * free); }, sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
    // a column gets a second and a third place side by side where that makes the drawing lower
    for (let best = sum(tall(spread())); ; ) { let to = -1; for (let i = 0; i < n; i++) { if (teams.every((t) => t.at[i].length <= across[i])) continue; across[i]++; if (sum(min.map((_, j) => width(j))) <= R) { const h = sum(tall(spread())); if (h < best - 1) { best = h; to = i; } } across[i]--; } if (to < 0) break; across[to]++; }
    const cols = spread(), hs = tall(cols), left = cols.map((_, i) => side + sum(cols.slice(0, i))), names = sheet.names.map((g, i) => { const t = wrap(g, cols[i] - 9 * u, 12 * u, live[i] ? 700 : 500); return longest(t, 12 * u, live[i] ? 700 : 500) > cols[i] - 8 * u ? [] : t; });
    laid.push({ sheet, cols, names, head: (Math.max(...names.map((q) => q.length)) * 14 + 10) * u, rows: teams.map(({ t, at }, j): Lane => {
      const cells = at.flatMap((xs, i) => { let y = 0; const rs = lines(xs, across[i]); return rs.flatMap((r, q) => { const h = q === rs.length - 1 ? hs[j] - y : Math.max(...r.map((x) => highOf(x, cols[i] / across[i]))), w = cols[i] / r.length, out = r.map((x, z): Cell => ({ x, dx: left[i] + z * w, dy: y, w, h })); y += h; return out; }); }), doors = cells.filter((c) => c.x.state === "wait" && Math.abs(c.dy + c.h - hs[j]) < 1);
      return { team: t, h: hs[j], hall: hallHigh(doors.length, u, tight), cells, doors }; }) });
  }
  const h = laid.reduce((a, q) => a + q.head + q.rows.reduce((b, t) => b + t.h + t.hall, 0), 0); if (h > H) return null;
  // the free height goes to the rows
  const all1 = laid.flatMap((q) => q.rows), more = Math.min((H - h) / all1.length, 26 * u); for (const t of all1) { for (const c of t.cells) if (Math.abs(c.dy + c.h - t.h) < 1) c.h += more; t.h += more; }
  return { sheets: laid, side, h, f, u };
}
