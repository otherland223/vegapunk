// The small parts of the street: a house, a crane, a person, a paper on the desk.
import { codeText, codeWide, esc, n, span, text, wide, wrap, type Mark, type State, type Study } from "../kit.ts";

export const says = (x: Study) => (x.state === "wait" ? "need" : x.state);
export const isLive = (x: Study) => x.state === "wait" || x.state === "run";
export const line = (x: number, y: number, parts: string[][], size: number) => `<text x="${n(x)}" y="${n(y)}" font-size="${size}" font-weight="700">${parts.map(([t, c]) => `<tspan${c ? ` class="${c}"` : ""}>${esc(t)}</tspan>`).join("")}</text>`;
export function man(x: number, y: number, h: number): string {   // a plain standing person, feet at y
  const u = h / 10; return `<g class="man"><circle cx="${n(x)}" cy="${n(y - h + 1.3 * u)}" r="${n(1.3 * u)}"/><path d="M${n(x - 1.9 * u)} ${n(y - 3 * u)}V${n(y - 5.6 * u)}q0 ${n(-1.3 * u)} ${n(1.3 * u)} ${n(-1.3 * u)}h${n(1.2 * u)}q${n(1.3 * u)} 0 ${n(1.3 * u)} ${n(1.3 * u)}V${n(y - 3 * u)}h${n(-0.8 * u)}V${n(y)}h${n(-2.2 * u)}V${n(y - 3 * u)}z"/></g>`;
}
export const roofOf = (w: number) => Math.min(w * 0.72, 22);

// a house from its ground line up. f: height of a floor. Courses of bricks: one for each time the study was sent back on that floor
export function house(x: Study, stages: number, px: number, ground: number, w: number, f: number, plan: boolean): { svg: string; top: number; more: string } {
  const end = stages - 1, s = x.stage, fin = s >= end, r = px + w, topOf = (i: number) => ground - i * f; let b = "", more = "", signs = "";
  const built = fin ? end : s, part = fin ? 0 : 0.56, top = topOf(built + part), roof = roofOf(w);
  if (plan && isLive(x)) b += `<path class="plan" d="M${n(px)} ${n(top)}V${n(topOf(end))}H${n(r)}V${n(top)}"/>`;
  b += `<rect class="wall" x="${n(px)}" y="${n(top)}" width="${n(w)}" height="${n(ground - top)}"/>`;
  let floors = "", win = "", brick = ""; const rows = Math.max(1, Math.round(f / 40)), ww = (w - 7) / 2, over: number[] = [];
  for (let i = 0; i < Math.max(built + (fin ? 0 : 1), 1); i++) {
    const y = topOf(i), whole = i < built, k = x.rounds[i] || 0, high = whole ? f : f * part; if (i && whole) floors += `M${n(px)} ${n(y)}h${n(w)}`; else if (i) floors += `M${n(px)} ${n(y)}h${n(w)}`;
    const room = high - 1.5, step = Math.max(1.9, Math.min(2.8, f / 12)), said = k > 0 && k * step > room; if (said) over.push(i); else for (let j = 1; j <= k; j++) brick += `M${n(px)} ${n(y - j * step)}h${n(w)}`;
    if (!whole || said && f >= 14) continue; const used = k * step;
    for (let q = 0; q < rows; q++) { const h = f / rows, y0 = y - q * h, wh = Math.min(h * 0.56, h - 3, 17), wy = y0 - h / 2 - wh / 2 - (h > 20 ? 1 : 0); if (!i && !q) { const dh = Math.min(h * 0.62, 17); win += `M${n(px + w / 2 - 3)} ${n(y)}v${n(-dh)}h6v${n(dh)}`; continue; } if (y0 - used < wy + wh - 1 && f >= 14 && !q && used > h * 0.5) continue;
      for (const wx of [px + 2.5, r - 2.5 - ww]) { win += `M${n(wx)} ${n(wy)}h${n(ww)}v${n(wh)}h${n(-ww)}z`; if (f >= 20) win += `M${n(wx + ww / 2)} ${n(wy)}v${n(wh)}M${n(wx)} ${n(wy + wh * 0.42)}h${n(ww)}`; } }
  }
  b += `<path class="floor" d="${floors || "M0 0"}"/>${brick ? `<path class="brick" d="${brick}"/>` : ""}${win ? `<path class="win" d="${win}"/>` : ""}`;
  // more courses than a floor can show: the number, on the wall or over the house
  const sum = x.rounds.reduce((a, k) => a + (k > 0 ? k : 0), 0); if (over.length) { if (f >= 14 && w >= 18) for (const i of over) { const y = topOf(i) - (i < built ? f : f * part) / 2, t = `${x.rounds[i]}×`; signs += `<rect class="sign" x="${n(px + w / 2 - wide(t, 12, 700) / 2 - 1.5)}" y="${n(y - 6.5)}" width="${n(wide(t, 12, 700) + 3)}" height="13"/>${text(px + w / 2, y + 4.3, t, { size: 12, weight: 700, anchor: "middle" })}`; } else more = `${sum}×`; }
  if (fin) { const o = Math.min(2.5, w * 0.1); b += `<path class="roof" d="M${n(px - o)} ${n(top)}L${n(px + w / 2)} ${n(top - roof)}L${n(r + o)} ${n(top)}z"/><path class="roof" d="M${n(r - w * 0.28)} ${n(top - roof * 0.56)}V${n(top - roof * 0.98)}h${n(w * 0.13)}V${n(top - roof * 0.3)}"/>${roof > 11 ? `<circle class="roof" cx="${n(px + w / 2)}" cy="${n(top - roof * 0.36)}" r="${n(roof * 0.13)}"/>` : ""}`; }
  else if (x.state === "ended") b += `<path class="cover" d="M${n(px - 2)} ${n(top - Math.min(6, f * 0.3) - 1)}L${n(r + 2.5)} ${n(top + 0.5)}"/>`;
  if (!fin && x.state !== "ended" || fin && x.state !== "done") { const lo = Math.min(ground, topOf(built) + f * 0.3), hi = top - Math.min(6, f * 0.3), a = px - 2.4, z = r + 2.4, mid = (lo + hi) / 2; b += `<path class="scaf" d="M${n(a)} ${n(lo)}V${n(hi - 1)}M${n(z)} ${n(lo)}V${n(hi - 1)}M${n(a - 1.5)} ${n(hi)}H${n(z + 1.5)}M${n(a - 1.5)} ${n(mid)}H${n(z + 1.5)}M${n(a - 1.5)} ${n(lo - 1)}H${n(z + 1.5)}M${n(a)} ${n(mid)}L${n(z)} ${n(hi)}"/>`; }
  return { svg: b + signs, top: fin ? top - roof : top - Math.min(6, f * 0.3), more };
}

// a tower crane right of a house. Its hook is empty, or it carries a load down to the top of the house
export function crane(x: number, ground: number, y: number, reach: number, load: number | null, u: number): string {
  let z = `M${n(x)} ${n(ground)}V${n(y)}M${n(x + 4)} ${n(ground)}V${n(y)}`, up = ground, k = 0; const step = 5; let mast = `M${n(x)} ${n(ground)}`; while (up - step > y) { up -= step; mast += `L${n(x + (k++ % 2 ? 0 : 4))} ${n(up)}`; }
  const a = x - reach, b = x + 4 + 7 * u; z += `M${n(a)} ${n(y)}H${n(b)}M${n(a + 2)} ${n(y - 3.4)}H${n(x)}M${n(a)} ${n(y)}l2 -3.4M${n(x)} ${n(y)}L${n(x + 2)} ${n(y - 10 * u)}L${n(x + 4)} ${n(y)}M${n(x + 2)} ${n(y - 10 * u)}L${n(a + reach * 0.35)} ${n(y - 3.4)}M${n(x + 2)} ${n(y - 10 * u)}L${n(b)} ${n(y)}`;
  let web = `M${n(a + 2)} ${n(y - 3.4)}`; for (let q = a + 2, i = 0; q + 3 <= x; i++) { q += 3; web += `L${n(q)} ${n(i % 2 ? y - 3.4 : y)}`; } const hx = a + Math.min(reach * 0.42, reach - 8);
  const hang = load === null ? `<path class="cr" d="M${n(hx)} ${n(y)}v${n(7 * u)}m0 0v2.2a2.2 2.2 0 1 1 -2.2 2.2"/>` : `<g class="beats"><path class="cr" d="M${n(hx)} ${n(y)}V${n(Math.max(y + 3, load - 7))}l-5 3.4M${n(hx)} ${n(Math.max(y + 3, load - 7))}l5 3.4"/><rect class="load" x="${n(hx - 6)}" y="${n(Math.max(y + 6.4, load - 3.6))}" width="12" height="4.4"/></g>`;
  return `<path class="cr" d="${z}"/><path class="web" d="${mast}${web}"/><rect class="heavy" x="${n(b - 4 * u)}" y="${n(y)}" width="${n(4.4 * u)}" height="${n(5 * u)}"/>${hang}`;
}

// what waits: papers on your desk. 0: with the question, 1: with the topic, 2: only the plates
export function papers(xs: Study[], s: State, level: number, x: number, y: number, w: number, phone = false): { svg: string; h: number; marks: Mark[] } {
  const marks: Mark[] = [], P = phone ? 24 : 18, plateW = (q: Study) => codeWide(q, 13) + wide(q.since ? span(s.now - q.since) : "waits", 13) + 20;
  const plate = (q: Study, px: number, py: number) => `<rect class="plate" x="${n(px)}" y="${n(py)}" width="${n(plateW(q))}" height="${P}"/>${codeText(px + 7, py + P / 2 + 4.6, q, { size: 13, weight: 700, cls: "on" })}${text(px + 13 + codeWide(q, 13), py + P / 2 + 4.6, q.since ? span(s.now - q.since) : "waits", { size: 13, cls: "on" })}`;
  const most = Math.max(0, ...xs.map(plateW)); let svg = "", at = y;
  if (level === 2) { const cw = most + 8, per = Math.max(1, Math.floor((w + 8) / cw)); xs.forEach((q, i) => { const px = x + (i % per) * cw, py = y + Math.floor(i / per) * (P + 4); svg += `<g data-for="${q.id}" class="need">${plate(q, px, py)}</g>`; marks.push({ id: q.id, what: "question", x: px, y: py, w: plateW(q), h: P }); at = py + P; }); return { svg, h: at, marks }; }
  const per = phone ? 1 : Math.max(1, Math.min(xs.length, Math.floor((w + 10) / (level ? 150 : 176)))), cw = Math.min(phone ? w : 270, (w - (per - 1) * 10) / per);
  for (let i = 0; i < xs.length; i += per) { const row = xs.slice(i, i + per).map((q) => ({ q, top: q.short ? wrap(q.short, cw - 16, 13, 700) : [], ask: level ? [] : wrap(q.question?.text || "", cw - 16, 12.5) })), h = Math.max(...row.map((r) => P + 13 + r.top.length * 15 + r.ask.length * 15 + (r.top.length + r.ask.length ? 5 : 0)));
    row.forEach(({ q, top, ask }, j) => { const px = x + j * (cw + 10); let ty = at + 7 + P + 15, b = `<rect class="sheet" x="${n(px)}" y="${n(at)}" width="${n(cw)}" height="${n(h)}"/>${plate(q, px + 8, at + 7)}`; const lx = px + 8 + plateW(q) + 12; if (px + cw - 10 - lx > 14) b += `<path class="sign2" d="M${n(lx)} ${n(at + 7 + P - 4)}H${n(px + cw - 10)}"/>`;
      top.forEach((t) => { b += text(px + 8, ty, t, { size: 13, weight: 700 }); ty += 15; }); ask.forEach((t) => { b += text(px + 8, ty, t, { size: 12.5, cls: "soft" }); ty += 15; }); svg += `<g data-for="${q.id}" class="need">${b}</g>`; marks.push({ id: q.id, what: "question", x: px, y: at, w: cw, h }); }); at += h + 7; }
  return { svg, h: at - (xs.length ? 7 : 0), marks };
}
