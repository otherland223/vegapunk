// The small parts of the metro map, for the wide drawing and for the phone.
import { esc, longest, n, plural, span, text, wide, wrap, type Lab, type Mark, type Stage, type State, type Study } from "../kit.ts";

export const AIR = 9;   // between the code of a study and its answer, so that a long answer reads as a sentence of its own
export const says = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const circle = (x: number, y: number, r: number, cls: string) => `<circle class="${cls}" cx="${n(x)}" cy="${n(y)}" r="${n(r)}"/>`;
export const plate = (x: number, y: number, w: number, h: number) => `<rect class="plate" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"/>`;
export const line = (x: number, y: number, parts: string[][], size: number) => `<text x="${n(x)}" y="${n(y)}" font-size="${size}" font-weight="700">${parts.map(([t, c]) => `<tspan${c ? ` class="${c}"` : ""}>${esc(t)}</tspan>`).join("")}</text>`;
export const isLive = (x: Study) => x.state === "wait" || x.state === "run";
export function man(x: number, y: number, h: number): string {   // a plain standing person, feet at y
  const u = h / 10; return `<g class="man">${circle(x, y - h + 1.3 * u, 1.3 * u, "")}<path d="M${n(x - 1.9 * u)} ${n(y - 3 * u)}V${n(y - 5.6 * u)}q0 ${n(-1.3 * u)} ${n(1.3 * u)} ${n(-1.3 * u)}h${n(1.2 * u)}q${n(1.3 * u)} 0 ${n(1.3 * u)} ${n(1.3 * u)}V${n(y - 3 * u)}h${n(-0.8 * u)}V${n(y)}h${n(-2.2 * u)}V${n(y - 3 * u)}z"/></g>`;
}

export type Net = { stages: Stage[]; labs: Lab[] };
export function nets(s: State): Net[] {   // labs with the same stages share their stations; the largest network comes first
  const by = new Map<string, Net>(); for (const l of s.labs) { const k = l.stages.map((q) => q.name).join("\n"), o = by.get(k); if (o) o.labs.push(l); else by.set(k, { stages: l.stages, labs: [l] }); }
  const size = (q: Net) => q.labs.reduce((a, l) => a + l.studies.length, 0) + 2 * q.stages.length; return [...by.values()].map((q, i) => ({ q, i })).sort((a, b) => size(b.q) - size(a.q) || a.i - b.i).map((x) => x.q);
}

// k loops that end at x and stand on the line y = 0; where they have no room, or are too many to count, one loop and the number
export const MANY = 12, STEP = 1.2;
export function loops(x: number, k: number, r: number, room: number, near: number, hang = false): { svg: string; words: string; x: number; X: number; up: number; whole: boolean } {
  const step = r * STEP, need = 2 * r + (k - 1) * step, v = hang ? 1 : -1;
  if (k === 1 || (k <= MANY && need <= room)) return { svg: Array.from({ length: k }, (_, i) => circle(x - r - i * step, v * r, r, "loop")).join(""), words: "", x: x - need, X: x, up: 2 * r + 0.8, whole: true };
  const t = `${k}×`, big = Math.max(r, 3.6), own = wide(t, 12, 600), w = own + 2 * big + 3; if (w > room && own + 2 <= room) return { svg: "", words: text(x - 2, hang ? 11 : -2.6, t, { size: 12, weight: 600, anchor: "end" }), x: x - own - 2, X: x, up: hang ? 13.4 : 11.8, whole: own <= near };
  return { svg: circle(x - big, v * big, big, "loop"), words: text(x - 2 * big - 3, hang ? 11 : -2.6, t, { size: 12, weight: 600, anchor: "end" }), x: x - w, X: x, up: hang ? 13.4 : 11.8, whole: w <= Math.min(room, near) };
}

export function status(l: Lab): string[] {
  const c = (k: string) => l.studies.filter((x) => x.state === k).length, w = c("wait"), r = c("run"), d = c("done");
  return [[w ? `${w} ${w === 1 ? "waits" : "wait"}` : "", r ? `${r} ${r === 1 ? "runs" : "run"}` : "", !w && !r && d ? `${d} reported` : "", !l.studies.length ? "no study" : ""].filter(Boolean).join(", "), l.busy ? "looks for ideas" : ""].filter(Boolean);
}

// what the runner has to do. Boxes only when they can be counted
export function tasks(x: number, y: number, s: State, w: number, roomy: boolean): { svg: string; h: number } {
  const { ready, held } = s.queue, all = ready + held, say = [`${ready.toLocaleString("en-US")} can start`, held ? `${held.toLocaleString("en-US")} held` : ""].filter(Boolean).join(", ");
  const top = text(x, y + 14, s.stopped ? "The runner is stopped" : "The runner starts every job", { size: 13, weight: 700 }), last = `${say}. ${plural(s.record.runs, "run")} so far.`;
  if (!roomy || !all || all > 88) return { svg: top + text(x, y + 30, last, { size: 12, cls: "soft" }), h: 34 };
  const rows = Math.ceil(all / Math.max(11, Math.floor(w / 7))), per = Math.ceil(all / rows); let b = "";
  for (let i = 0; i < all; i++) b += `<rect class="task${i < ready ? " full" : ""}" x="${n(x + 0.5 + (i % per) * 7)}" y="${n(y + 21.5 + Math.floor(i / per) * 11)}" width="5" height="8"/>`;
  return { svg: top + b + text(x, y + 34 + rows * 11, last, { size: 12, cls: "soft" }), h: 38 + rows * 11 };
}

// the questions, in the order in which they matter. 0: with the question, 1: with the topic, 2: only the plates
const since = (x: Study, now: number) => (x.since ? span(now - x.since) : "waits");
const sign = (x: Study, now: number, px: number, y: number, h: number) => { const t = since(x, now), c = wide(x.code, 13, 700), w = c + wide(t, 13) + 20; return { w, svg: `${plate(px, y, w, h)}${text(px + 7, y + h / 2 + 4.6, x.code, { size: 13, weight: 700, cls: "on" })}${text(px + 13 + c, y + h / 2 + 4.6, t, { size: 13, cls: "on" })}` }; };
export const signW = (xs: Study[], now: number) => Math.max(0, ...xs.map((q) => sign(q, now, 0, 0, 17).w));
const IN = 7;   // texts below a plate start where its code starts, so the frame around a chosen question keeps clear of them on both sides
export function waits(xs: Study[], s: State, level: number, x: number, y: number, w: number, phone = false): { svg: string; h: number; marks: Mark[] } {
  const marks: Mark[] = []; let svg = "", yy = y; const h = phone ? 24 : level === 2 ? 17 : 19;
  if (level === 2) { const cw = Math.max(0, ...xs.map((q) => sign(q, s.now, 0, 0, h).w)) + 7, per = Math.max(1, Math.floor((w + 7) / cw)); xs.forEach((q, i) => { const px = x + (i % per) * cw, py = y + Math.floor(i / per) * (h + 2.5), p = sign(q, s.now, px, py, h); svg += `<g data-for="${q.id}" class="need">${p.svg}</g>`; marks.push({ id: q.id, what: "question", x: px, y: py, w: p.w, h }); yy = py + h; }); return { svg, h: yy, marks }; }
  for (const q of xs) { const p = sign(q, s.now, x, yy, h); let b = p.svg, hh = h, ww = p.w;
    const side = q.short && p.w + 8 + wide(q.short, 13, 700) <= w; if (side) { b += text(x + p.w + 8, yy + h / 2 + 4.6, q.short, { size: 13, weight: 700 }); ww += 8 + wide(q.short, 13, 700); }
    const low = level === 1 && !!q.short && !side; if (low) wrap(q.short, w - IN, 13, 700).forEach((t) => { hh += 15; b += text(x + IN, yy + hh - 1, t, { size: 13, weight: 700 }); ww = Math.max(ww, IN + wide(t, 13, 700)); });
    if (level === 0) { let ty = yy + h + 14; if (q.short && !side) for (const t of wrap(q.short, w - IN, 13, 700)) { b += text(x + IN, ty, t, { size: 13, weight: 700 }); ww = Math.max(ww, IN + wide(t, 13, 700)); ty += 15; } const ls = wrap(q.question?.text || "", w - IN, 12.5); ls.forEach((t) => { b += text(x + IN, ty, t, { size: 12.5, cls: "soft" }); ty += 15; }); ww = Math.max(ww, IN + longest(ls, 12.5)); hh = ty - 10 - yy; }
    svg += `<g data-for="${q.id}" class="need">${b}</g>`; marks.push({ id: q.id, what: "question", x, y: yy, w: Math.min(ww, w) + (ww > p.w ? IN : 0), h: hh + (low ? 3 : 0) }); yy += hh + (level === 0 ? 9 : phone ? 4 : 5); }
  return { svg, h: yy, marks };
}
