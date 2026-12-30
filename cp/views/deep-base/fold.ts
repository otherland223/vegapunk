// When there is more than the picture can hold: show the most urgent and the newest, and say how many more there are. The same file is in each view that uses it.
import { studies, type Drawing, type Lab, type Size, type State, type Study } from "../kit.ts";

type Keep = { done: number; open: number; wait: number; run: number };   // done and open (rests or ended early): for each lab. wait and run: for the whole factory
export type Less = State & { whole?: State };
export const labOf = (l: Lab): Lab => (l as Lab & { whole?: Lab }).whole || l;
export const whole = (s: State): State => (s as Less).whole || s;   // for all numbers and headlines
export const more = (k: number, what = "") => (k > 0 ? `and ${k.toLocaleString("en-US")} more${what}` : "");
export const waitMore = (s: State) => whole(s).waiting.length - s.waiting.length;
export const outside = (s: State) => { const k = whole(s).outside.length - s.outside.length; return `Outside of the labs${k ? `, ${more(k)}` : ""}`; };

const LADDER: Keep[] = [[40, 30, 60, 30], [28, 20, 40, 20], [20, 14, 30, 16], [14, 10, 24, 14], [10, 8, 18, 12], [8, 6, 14, 10], [6, 5, 11, 8], [5, 4, 9, 7], [4, 3, 7, 6], [3, 2, 6, 5], [2, 2, 5, 4], [2, 1, 4, 4], [1, 1, 3, 3], [1, 0, 2, 2], [1, 0, 1, 1]].map(([done, open, wait, run]) => ({ done, open, wait, run }));
const newest = (xs: Study[], k: number) => [...xs].sort((a, b) => b.last - a.last).slice(0, k);
function fold(s: State, k: Keep, all: boolean): Less {   // all: the finished ones stand together, so their number is not said at each lab
  const waiting = s.waiting.slice(0, k.wait), running = s.running.slice(0, k.run), keep = new Set([...waiting, ...running]), pool = all ? new Set(newest(studies(s).filter((v) => v.state === "done"), k.done * 3).map((v) => v.id)) : null;
  const labs = s.labs.map((l): Lab & { whole: Lab } => { const of = (f: (v: Study) => boolean) => l.studies.filter(f); for (const v of newest(of((q) => q.state === "done"), pool ? 1e6 : k.done)) if (!pool || pool.has(v.id)) keep.add(v.id); for (const v of [...newest(of((q) => q.state === "rest"), k.open), ...newest(of((q) => q.state === "ended"), k.open)].slice(0, k.open)) keep.add(v.id);
    const xs = of((v) => keep.has(v.id)), gone = l.studies.filter((v) => !keep.has(v.id) && !(all && v.state === "done")).length; return { ...l, studies: xs, note: [l.note, more(gone)].filter(Boolean).join(", "), whole: l }; });
  return { ...s, labs, waiting, running, outside: pool ? s.outside.filter((v) => pool.has(v.id)) : newest(s.outside, Math.min(k.done, 6)), whole: s };
}
// A picture is good when everything is inside, no two studies lie on each other and it is not too heavy
function good(d: Drawing, z: Size): boolean {
  if (d.svg.length > 38e4 || d.marks.some((m) => m.x < -1 || m.y < -1 || m.x + m.w > z.w + 1 || m.y + m.h > d.h + 1)) return false; const xs = d.marks.filter((m) => m.what === "study").sort((a, b) => a.y - b.y);
  return !xs.some((a, i) => { for (let j = i + 1; j < xs.length && xs[j].y < a.y + a.h - 1; j++) if (Math.min(a.x + a.w, xs[j].x + xs[j].w) - Math.max(a.x, xs[j].x) > 1) return true; return false; });
}
export function drawn(s: State, z: Size, draw: (s: State) => Drawing, all = false): Drawing {
  let last: unknown = null; const attempt = (q: State): Drawing | null => { try { const d = draw(q); if (good(d, z)) return d; last ||= d; } catch (e) { last ||= e; } return null; }; const d = attempt(s); if (d) return d;
  // the richest step that fits, by halves, then a little more of each kind: first of what waits
  let lo = 0, hi = LADDER.length - 1, at = -1, best: Drawing | null = null; while (lo <= hi) { const m = (lo + hi) >> 1, e = attempt(fold(s, LADDER[m], all)); if (e) { best = e; at = m; hi = m - 1; } else lo = m + 1; }
  if (best) { let k = LADDER[at]; for (const key of ["wait", "run", "open", "done"] as const) for (const j of [at - 3, at - 1]) { if (j < 0) continue; const q = { ...k, [key]: LADDER[j][key] }, e = attempt(fold(s, q, all)); if (e) { best = e; k = q; break; } } return best; }
  if (last instanceof Error) throw last; return last as Drawing;
}
