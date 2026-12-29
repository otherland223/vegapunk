// What the house for a window and the house for a phone share: a box with its spring, its words, and the sizes of both.
import { back, longest, money, n, span, text, wide, wrap, type State, type Study, type Weight } from "../kit.ts";

// the team of a storey, from the last part of the key of its lab (lib/state.ts)
export const team = (l: { key: string; note: string }): string => (l.note === "Other stages" ? "" : l.note) || ({ r: "Research", s: "Software", e: "Experiments" } as Record<string, string>)[l.key.match(/\/([rse])\d*$/)?.[1] || ""] || l.note;
export const BH = 21;
export const rect = (x: number, y: number, w: number, h: number, c: string) => `<rect x="${n(x)}" y="${n(y)}" width="${n(Math.max(0, w))}" height="${n(Math.max(0, h))}" class="${c}"/>`;
export const path = (d: string, c: string) => `<path d="${d}" class="${c}"/>`;
export const poly = (p: number[][], c: string) => path(`M${p.map((q) => `${n(q[0])} ${n(q[1])}`).join("L")}Z`, c);
export const live = (x: Study) => x.state === "wait" || x.state === "run";
export const cls = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const boxW = (x: Study, min = 32, pad = 8) => Math.max(min, Math.ceil(wide(x.code, 12, 700)) + pad);
export const times = (x: Study) => `${back(x)}× back`;
export const short = (seconds: number) => span(seconds).replace(/ (h)ours?| (d)ays?| (min)utes?/, (_, a, b, c) => ` ${a || b || c}`);

export type Label = { lines: { t: string; w: Weight }[]; w: number };
const make = (xs: [string, Weight][]): Label | null => (xs.length ? { lines: xs.map(([t, w]) => ({ t, w })), w: Math.max(...xs.map(([t, w]) => wide(t, 12, w))) } : null);
// two lines of about the same width
export function halves(s: string, size = 12, weight: Weight = 700, most = 2): string[] {
  const all = wide(s, size, weight); if (!s) return []; if (all < 56 || !s.includes(" ")) return [s];
  for (let max = all / most; max < all; max += 4) { const l = wrap(s, max, size, weight); if (l.length <= most && longest(l, size, weight) <= max + 0.5) return l; }
  return [s];
}
// the same number of lines as wrap gives, but about equally long
export function even(s: string, max: number, size = 13, weight: Weight = 500): string[] { const k = wrap(s, max, size, weight); if (k.length < 2) return k; for (let m = max * 0.5; m < max; m += 4) { const l = wrap(s, m, size, weight); if (l.length === k.length && longest(l, size, weight) <= max) return l; } return k; }
// level 2: topic, returns and cost, or the answer; level 1: returns and cost, short. room: how many lines fit
export function label(x: Study, level: number, room: number): Label | null {
  if (!level || room < 1) return null; const b = back(x);
  if (x.state === "done") return level > 1 ? make(halves(x.answer, 12, 500, room > 1 ? 2 : 1).map((t) => [t, 500])) : null;
  if (x.state === "ended") return level > 1 && x.after ? make([[`now ${x.after}`, 500]]) : null;
  if (level === 1) return b || live(x) ? make([...(b ? [[`${b}×`, 500]] : []), ...(x.cost !== null && room > 1 ? [[money(x.cost).replace("under ", "<"), 500]] : [])] as [string, Weight][]) : null;
  const t = halves(x.short, 12, 700, room > 1 ? 2 : 1), out: [string, Weight][] = t.length <= room ? t.map((q) => [q, 700]) : []; if (b && out.length < room) out.push([times(x), 500]); if (x.cost !== null && out.length < room) out.push([money(x.cost), 500]);
  return make(out);
}
// a box that stands on y1, on a spring that is as high as reviewers sent the study back
export function box(x: Study, left: number, y1: number, w: number, spring: number, l: Label | null): { svg: string; top: number; lt: number } {
  const m = left + w / 2, t = y1 - spring - BH; let g = "";
  if (spring) { const k = Math.max(1, Math.round(spring / 6)), p = spring / k; let d = `M${n(m)} ${n(y1)}V${n(y1 - spring)}`; for (let j = 0; j < k; j++) { const a = y1 - j * p; d += `M${n(m - 11)} ${n(a - p * 0.35)}C${n(m - 11)} ${n(a + p * 0.25)} ${n(m + 11)} ${n(a + p * 0.1)} ${n(m + 11)} ${n(a - p * 0.6)}`; } g += path(d, "coil"); }
  g += rect(left, t, w, BH, "box") + text(m, t + 15, x.code, { size: 12, weight: 700, anchor: "middle", cls: "on" }); let lt = t;
  if (l) { const z = l.lines.length === 1 && !spring ? t + 15 : y1 - 4 - (l.lines.length - 1) * 13.5; lt = z - 11; g += l.lines.map((q, i) => text(left + w + 5, z + i * 13.5, q.t, { size: 12, weight: q.w })).join(""); }
  return { svg: g, top: t, lt: Math.min(t, lt) };
}
export const chair = (x: number, y: number, k: number) => `<g transform="translate(${n(x)} ${n(y)}) scale(${k})">${path("M27-84Q22-60 24-42H-20M2-42V-14M-20-6Q2-20 24-6M23-58H-6", "ink thick")}<rect x="-22" y="-46" width="47" height="7" class="inkf"/>${[-20, 2, 24].map((q) => `<circle cx="${q}" cy="-3" r="3" class="inkf"/>`).join("")}</g>`;
// the lever that stops the factory: up while it works, down when it is stopped
export const lever = (x: number, y: number, off: boolean) => rect(x - 8, y, 16, 32, "ink") + path(off ? `M${n(x)} ${n(y + 16)}l-15 12` : `M${n(x)} ${n(y + 16)}l-15-12`, "ink thick") + `<circle cx="${n(x - 16)}" cy="${n(off ? y + 29 : y + 3)}" r="4.6" class="inkf"/>`;
export function wheel(x: number, y: number, r: number, on: boolean): string { let d = ""; for (let j = 0; j < 6; j++) { const a = (j * Math.PI) / 3; d += `M${n(x)} ${n(y)}L${n(x + r * Math.cos(a))} ${n(y + r * Math.sin(a))}`; } return `<g${on ? ' class="turns"' : ""}><circle cx="${n(x)}" cy="${n(y)}" r="${r}" class="ink"/>${path(d, "ink")}</g>`; }
export const works = (s: State) => !s.stopped && s.running.length > 0;

// the key: only what stands in the drawing
const KEY: [string, string, (x: Study) => boolean][] = [["need", "waits", (x) => x.state === "wait"], ["run", "working", (x) => x.state === "run"], ["done", "finished", (x) => x.state === "done"], ["rest", "idle", (x) => x.state === "rest"], ["ended", "ended early", (x) => x.state === "ended"], ["", "sent back", (x) => back(x) > 0 && (live(x) || x.state === "rest")]];
const keys = (s: State) => KEY.filter((k) => [...s.labs.flatMap((l) => l.studies), ...s.outside].some(k[2]));
export const keyW = (s: State) => keys(s).reduce((a, k) => a + 20 + wide(k[1], 12) + 16, -16);
export function key(s: State, x: number, y: number, max = 9999): string {
  let g = "", l = x; for (const [c, t] of keys(s)) { const w = 20 + wide(t, 12); if (l > x && l + w > x + max) { l = x; y += 18; } g += (c ? `<g class="${c}">${rect(l, y - 9, 14, 10, "box")}</g>` : path(`M${n(l + 7)} ${n(y + 1)}v-10M${n(l + 1)} ${n(y - 1)}c0 3 12 2 12-2M${n(l + 1)} ${n(y - 6)}c0 3 12 2 12-2`, "coil")) + text(l + 20, y, t, { size: 12, cls: "grey" }); l += w + 16; }
  return g;
}
