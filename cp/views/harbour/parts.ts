// The small parts of the harbour: ships, rings, the harbour master, the questions.
import { esc, n, span, text, wide, wrap, type Lab, type Mark, type State, type Study } from "../kit.ts";

export const says = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const isLive = (x: Study) => x.state === "wait" || x.state === "run";
export const line = (x: number, y: number, parts: string[][], size: number) => `<text x="${n(x)}" y="${n(y)}" font-size="${size}" font-weight="700">${parts.map(([t, c]) => `<tspan${c ? ` class="${c}"` : ""}>${esc(t)}</tspan>`).join("")}</text>`;
export const turned = (x: Study) => x.rounds.reduce((a, k) => a + (k > 0 ? k : 0), 0);   // how often it was sent back, at all stages together
export const shipW = (code: string) => Math.max(42, wide(code, 12, 700) + 23);

export function man(x: number, y: number, h: number): string {   // a plain standing person, feet at y
  const u = h / 10; return `<g class="man"><circle cx="${n(x)}" cy="${n(y - h + 1.3 * u)}" r="${n(1.3 * u)}"/><path d="M${n(x - 1.9 * u)} ${n(y - 3 * u)}V${n(y - 5.6 * u)}q0 ${n(-1.3 * u)} ${n(1.3 * u)} ${n(-1.3 * u)}h${n(1.2 * u)}q${n(1.3 * u)} 0 ${n(1.3 * u)} ${n(1.3 * u)}V${n(y - 3 * u)}h${n(-0.8 * u)}V${n(y)}h${n(-2.2 * u)}V${n(y - 3 * u)}z"/></g>`;
}
export const you = (x: number, y: number, R: number, need: boolean) => `<g class="${need ? "need" : ""}"><circle class="you" cx="${n(x)}" cy="${n(y)}" r="${n(R)}"/><circle class="you2" cx="${n(x)}" cy="${n(y)}" r="${n(R - 4.5)}"/>${man(x, y + 1, R * 0.72)}${text(x, y + R * 0.52, "You", { size: R > 30 ? 16 : 14, weight: 700, anchor: "middle", cls: "name" })}</g>`;

// a ship from above, bow to the right; x is its middle. at sea it draws a wake
export function ship(x: Study, px: number, y: number, w: number, h: number, sea = false): string {
  const a = px - w / 2, b = px + w / 2, q = h / 2, bow = b - Math.min(13, w * 0.3); let s = "";
  if (sea) s += `<path class="wake" d="M${n(a - 1)} ${n(y - q * 0.6)}q-5 -.8 -9 -3M${n(a - 1)} ${n(y + q * 0.6)}q-5 .8 -9 3"/>`;
  if (x.state === "run") s += `<rect class="busy flows" x="${n(a - 3)}" y="${n(y - q - 2.6)}" width="${n(w + 6)}" height="${n(h + 5.2)}"/>`;
  s += `<path class="hull" d="M${n(a)} ${n(y - q + 3)}q0 -3 3 -3H${n(bow)}Q${n(b - 4)} ${n(y - q * 0.8)} ${n(b)} ${n(y)}Q${n(b - 4)} ${n(y + q * 0.8)} ${n(bow)} ${n(y + q)}H${n(a + 3)}q-3 0 -3 -3z"/>`;
  if (x.state !== "ended") s += `<path class="deck" d="M${n(a + 3)} ${n(y - q + 3)}h3v${n(h - 6)}h-3z${w > wide(x.code, 12, 700) + 21 ? `M${n(b - 7.5)} ${n(y - 2.5)}l3 2.5l-3 2.5` : ""}"/>`;
  return s + text(px + (x.state === "ended" ? -1 : 0), y + 4.3, x.code, { size: 12, weight: x.state === "ended" ? 500 : 700, anchor: "middle", cls: isLive(x) ? "on" : "code" });
}
// one ring for each time it was turned back; too many become one ring and the number
export const MANY = 12;
export function rings(k: number, px: number, y: number, w: number): { svg: string; h: number } {   // y: the top of the row of rings
  if (!k) return { svg: "", h: 0 }; const r = 2.3, step = Math.min(4.2, (w - 2 * r) / Math.max(1, k - 1));
  if (k <= MANY) return { svg: Array.from({ length: k }, (_, i) => `<circle class="ring" cx="${n(px - w / 2 + r + 1 + i * step)}" cy="${n(y + r)}" r="${r}"/>`).join(""), h: 5.4 };
  const t = `${k}×`; return { svg: `<circle class="ring" cx="${n(px - wide(t, 12, 700) / 2 - 4)}" cy="${n(y + 5.4)}" r="3"/>${text(px + 2, y + 9.6, t, { size: 12, weight: 700, anchor: "middle" })}`, h: 11.4 };
}

export function status(l: Lab): string {
  const c = (k: string) => l.studies.filter((x) => x.state === k).length, w = c("wait"), r = c("run"), d = c("done");
  return [w ? `${w} ${w === 1 ? "waits" : "wait"}` : "", r ? `${r} ${r === 1 ? "runs" : "run"}` : "", !w && !r && d ? `${d} reported` : "", !l.studies.length ? "no study" : "", l.busy ? "looks for ideas" : ""].filter(Boolean).join(", ");
}

// what waits, in its order. 0: with the question, 1: with the topic, 2: only the plates
// a frame around a question keeps its distance on all sides, so x and y must leave 5 px free around the text
export function waits(xs: Study[], s: State, level: number, x: number, y: number, w: number, phone = false): { svg: string; h: number; marks: Mark[] } {
  const marks: Mark[] = [], h = phone ? 24 : level === 2 ? 17 : 19, time = (q: Study) => (q.since ? span(s.now - q.since) : "waits"), pw = (q: Study) => wide(q.code, 13, 700) + wide(time(q), 13) + 18; let svg = "", at = y;
  const plate = (q: Study, px: number, py: number) => `<rect class="plate" x="${n(px)}" y="${n(py)}" width="${n(pw(q))}" height="${h}"/>${text(px + 6, py + h / 2 + 4.6, q.code, { size: 13, weight: 700, cls: "on" })}${text(px + 12 + wide(q.code, 13, 700), py + h / 2 + 4.6, time(q), { size: 13, cls: "on" })}`;
  if (level === 2) { const cw = Math.max(0, ...xs.map(pw)) + 6, per = Math.max(1, Math.floor((w + 6) / cw)); xs.forEach((q, i) => { const px = x + (i % per) * cw, py = y + Math.floor(i / per) * (h + 2.5); svg += `<g data-for="${q.id}" class="need">${plate(q, px, py)}</g>`; marks.push({ id: q.id, what: "question", x: px - 2, y: py - 1.2, w: pw(q) + 4, h: h + 2.4 }); at = py + h; }); return { svg, h: at, marks }; }
  for (const q of xs) { const side = q.short && pw(q) + 8 + wide(q.short, 13, 700) <= w; let b = plate(q, x, at), ty = at + h + 14, mw = pw(q); if (side) { b += text(x + pw(q) + 8, at + h / 2 + 4.6, q.short, { size: 13, weight: 700 }); mw += 8 + wide(q.short, 13, 700); }
    else if (q.short) for (const t of wrap(q.short, w, 13, 700)) { b += text(x, ty, t, { size: 13, weight: 700 }); mw = Math.max(mw, wide(t, 13, 700)); ty += 15; }
    if (level === 0) for (const t of wrap(q.question?.text || "", w, 12.5)) { b += text(x, ty, t, { size: 12.5, cls: "soft" }); mw = Math.max(mw, wide(t, 12.5)); ty += 15; } const hh = ty - 10 - at - (ty === at + h + 14 ? 4 : 0);
    svg += `<g data-for="${q.id}" class="need">${b}</g>`; marks.push({ id: q.id, what: "question", x: x - 5, y: at - 4, w: Math.min(w, mw) + 10, h: hh + 8 }); at += hh + (level ? 8.5 : 11); }
  return { svg, h: at, marks };
}
