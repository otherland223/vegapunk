// What the exchange for a window and the one for a phone share.
import { longest, n, span, wrap, type State, type Study, type Weight } from "../kit.ts";

export const rect = (x: number, y: number, w: number, h: number, c: string) => `<rect x="${n(x)}" y="${n(y)}" width="${n(Math.max(0, w))}" height="${n(Math.max(0, h))}" class="${c}"/>`;
export const path = (d: string, c: string) => `<path d="${d}" class="${c}"/>`;
export const live = (x: Study) => x.state === "wait" || x.state === "run";
export const cls = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const short = (seconds: number) => span(seconds).replace(/ (h)ours?| (d)ays?| (min)utes?/, (_, a, b, c) => ` ${a || b || c}`);
export const since = (s: State, x: Study) => (x.since ? short(s.now - x.since) : "");
export const told = (s: State, x: Study) => `${x.question?.kind === "fault" ? "fault, " : ""}${x.state === "run" ? "runs " : ""}${x.since ? span(s.now - x.since) : ""}`.trim();
// the same number of lines as wrap gives, but about equally long
export function even(s: string, max: number, size = 13, weight: Weight = 500): string[] { const k = wrap(s, max, size, weight); if (k.length < 2) return k; for (let m = max * 0.5; m < max; m += 4) { const l = wrap(s, m, size, weight); if (l.length === k.length && longest(l, size, weight) <= max) return l; } return k; }
