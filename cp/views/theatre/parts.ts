// The small parts of the theatre: chairs, plates with codes, rings, a person, the papers on your desk.
import { esc, n, span, text, wide, wrap, type Mark, type State, type Study } from "../kit.ts";

export const says = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const isLive = (x: Study) => x.state === "wait" || x.state === "run";
export const turned = (x: Study) => x.rounds.reduce((a, k) => a + (k > 0 ? k : 0), 0);   // how often it was sent back, at all stages together
export const plateW = (code: string) => Math.max(25, wide(code, 12, 700) + 4);
export const line = (x: number, y: number, parts: string[][], size: number, anchor = "start") => `<text x="${n(x)}" y="${n(y)}" font-size="${size}" font-weight="700" text-anchor="${anchor}">${parts.map(([t, c]) => `<tspan${c ? ` class="${c}"` : ""}>${esc(t)}</tspan>`).join("")}</text>`;
export function man(x: number, y: number, h: number): string {   // a plain standing person, feet at y
  const u = h / 10; return `<g class="man"><circle cx="${n(x)}" cy="${n(y - h + 1.3 * u)}" r="${n(1.3 * u)}"/><path d="M${n(x - 1.9 * u)} ${n(y - 3 * u)}V${n(y - 5.6 * u)}q0 ${n(-1.3 * u)} ${n(1.3 * u)} ${n(-1.3 * u)}h${n(1.2 * u)}q${n(1.3 * u)} 0 ${n(1.3 * u)} ${n(1.3 * u)}V${n(y - 3 * u)}h${n(-0.8 * u)}V${n(y)}h${n(-2.2 * u)}V${n(y - 3 * u)}z"/></g>`;
}
// a chair from above, its back to the audience: seat, arms and back as three paths, so that many chairs stay few parts
export function chair(x: number, y: number, w: number, h: number): { seat: string; back: string } {
  const a = x - w / 2, b = x + w / 2, t = y - h / 2, k = Math.min(2.6, w * 0.18), arms = h >= 9 && w >= 11 ? `M${n(a + k)} ${n(t + h * 0.42)}v${n(h * 0.48)}M${n(b - k)} ${n(t + h * 0.42)}v${n(h * 0.48)}` : "";
  return { seat: `M${n(a)} ${n(t)}h${n(w)}v${n(h * 0.9)}h${n(-w)}z${arms}`, back: `M${n(a - 0.8)} ${n(y + h / 2)}h${n(w + 1.6)}` };
}
export function plate(x: Study, px: number, y: number, h = 16): string {
  const w = plateW(x.code); return `${x.state === "run" ? `<rect class="halo" x="${n(px - w / 2 - 2.4)}" y="${n(y - h / 2 - 2.4)}" width="${n(w + 4.8)}" height="${n(h + 4.8)}"/>` : ""}<rect class="plate" x="${n(px - w / 2)}" y="${n(y - h / 2)}" width="${n(w)}" height="${h}"/>${text(px, y + 4.3, x.code, { size: 12, weight: x.state === "ended" ? 500 : 700, anchor: "middle", cls: isLive(x) ? "on" : "code" })}`;
}
// one ring for each time a study was sent back, in rows of six over its plate; too many become one ring and the number
export function rings(k: number, px: number, y: number): string {   // y: the lower edge
  if (!k) return ""; const r = 2, step = 4.3; if (k <= 12) return Array.from({ length: k }, (_, i) => { const row = Math.floor(i / 6), of = Math.min(6, k - row * 6); return `<circle class="ring" cx="${n(px + ((i % 6) - (of - 1) / 2) * step)}" cy="${n(y - r - 0.4 - row * 4.6)}" r="${r}"/>`; }).join("");
  const t = `${k}×`, w = wide(t, 12, 700); return `<rect class="clear" x="${n(px - w / 2 - 1)}" y="${n(y - 11.6)}" width="${n(w + 2)}" height="11.6"/>${text(px, y - 1.6, t, { size: 12, weight: 700, anchor: "middle" })}`;
}

// what waits: papers on your desk. 0: with the question, 1: with the topic, 2: only the plates
export function papers(xs: Study[], s: State, level: number, x: number, y: number, w: number, phone = false): { svg: string; h: number; marks: Mark[] } {
  const marks: Mark[] = [], P = phone ? 24 : 18, time = (q: Study) => (q.since ? span(s.now - q.since) : "waits"), pw = (q: Study) => wide(q.code, 13, 700) + wide(time(q), 13) + 20, tag = (q: Study, px: number, py: number) => `<rect class="plate" x="${n(px)}" y="${n(py)}" width="${n(pw(q))}" height="${P}"/>${text(px + 7, py + P / 2 + 4.6, q.code, { size: 13, weight: 700, cls: "on" })}${text(px + 13 + wide(q.code, 13, 700), py + P / 2 + 4.6, time(q), { size: 13, cls: "on" })}`; let svg = "", at = y;
  if (level === 2) { const cw = Math.max(0, ...xs.map(pw)) + 8, per = Math.max(1, Math.floor((w + 8) / cw)); xs.forEach((q, i) => { const px = x + (i % per) * cw, py = y + Math.floor(i / per) * (P + 3); svg += `<g data-for="${q.id}" class="need">${tag(q, px, py)}</g>`; marks.push({ id: q.id, what: "question", x: px, y: py, w: pw(q), h: P }); at = py + P; }); return { svg, h: at, marks }; }
  const per = phone ? 1 : Math.max(1, Math.min(xs.length, Math.floor((w + 12) / (level ? 150 : 172)))), cw = Math.min(phone ? w : 280, (w - (per - 1) * 12) / per);
  for (let i = 0; i < xs.length; i += per) { let low = at; xs.slice(i, i + per).forEach((q, j) => { const px = x + j * (cw + 12), side = q.short && pw(q) + 8 + wide(q.short, 13, 700) <= cw; let b = tag(q, px, at), ty = at + P + 14, mw = pw(q); if (side) { b += text(px + pw(q) + 8, at + P / 2 + 4.6, q.short, { size: 13, weight: 700 }); mw += 8 + wide(q.short, 13, 700); } else if (q.short) for (const t of wrap(q.short, cw, 13, 700)) { b += text(px, ty, t, { size: 13, weight: 700 }); mw = Math.max(mw, wide(t, 13, 700)); ty += 15; }
      if (level === 0) for (const t of wrap(q.question?.text || "", cw, 12.5)) { b += text(px, ty, t, { size: 12.5, cls: "soft" }); mw = Math.max(mw, wide(t, 12.5)); ty += 15; } const h = ty === at + P + 14 ? P : ty - 10 - at; svg += `<g data-for="${q.id}" class="need">${b}</g>`; marks.push({ id: q.id, what: "question", x: px, y: at, w: Math.min(cw, mw), h }); low = Math.max(low, at + h); }); at = low + 8; }
  return { svg, h: at - (xs.length ? 8 : 0), marks };
}
