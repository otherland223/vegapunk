import { codeText, codeWide, back, count, headline, money, plural, span, studies, text, wide, wrap, type Draw, type Lab, type Mark, type Size, type State, type Study, type Weight } from "../kit.ts";
import { type Eye } from "./eye.ts";
import { circle, line, lines, rect, type P } from "./pen.ts";
import { build, GAP, plan, type Drawn, type Kit, type Plan } from "./yard.ts";
import { lanes } from "./ways.ts";

type Way = { s: Study; ps: P[]; x: number; up: boolean };
const kind = (s: Study) => (s.state === "wait" ? "need" : s.state);
const waited = (s: State, x: Study) => (x.since ? span(s.now - x.since) : ""), brief = (t: string) => t.replace(/ ([a-z])[a-z]+$/, " $1");
const tagW = (s: Study, min: number) => Math.max(min, codeWide(s, 12.5) + (min < 33 ? 5 : 9));   // below 33: a crowded row, everything stands closer
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

const plates = (lab: Lab, phone: boolean, size: number): Kit => ({ tw: Math.max(phone ? 38 : size > 1 ? 46 : 32, ...lab.studies.map((x) => codeWide(x, 12.5) + (size > 1 ? 18 : 7))), th: phone ? 24 : [16, 17, 20][size], bow: phone ? 15 : [11, 13, 20][size] });
const way = (w: { s: Study; ps: P[] }) => `<g data-for="${w.s.id}" class="need">${line("back", w.ps)}${line("wire", w.ps)}</g>`;
const mark = (d: Drawn, marks: Mark[]) => { for (const t of d.spots) marks.push({ id: t.s.id, what: "study", x: t.x, y: t.y, w: t.w, h: t.h }); return d.ships; };
function water(x: number, y: number, w: number, h: number): string {   // short strokes, the same each time
  const ws: [P, P][] = []; for (let r = 0, yy = y + 8; yy < y + h - 4; yy += 11, r++) for (let xx = x + 8 + ((r * 37) % 60); xx < x + w - 24; xx += 74 + ((r * 13) % 21)) ws.push([[xx, yy], [xx + 13, yy]], [[xx + 17, yy], [xx + 21, yy]]); return lines("wave", ws);
}

// ---------- your room ----------
function card(s: State, x: Study, bx: number, by: number, w: number, h: number, q: string[], short: boolean, marks: Mark[]): string {
  marks.push({ id: x.id, what: "question", x: bx, y: by, w, h }); const t = short ? brief(waited(s, x)) : waited(s, x), one = q.length > 0 || h < 34, c = one ? bx + 13 : bx + w / 2 + 2, n = Math.min(4, Math.ceil(back(x) / 4)); let below = ""; for (let i = n; i > 0; i--) below += rect("sheet", bx + i * 1.3, by + i * 1.3, w, h);
  return `<g data-for="${x.id}" class="need">${below}${rect("paper w i", bx, by, w, h)}${rect("flag", bx, by, 5, h)}${codeText(c, by + (one ? 20 : h < 40 ? 16 : 18), x, { size: 14, weight: 700, cls: "red", anchor: one ? "start" : "middle" })}${t ? text(one ? bx + w - 8 : c, by + (one ? 20 : h < 40 ? 31 : 34), t, { size: 12, weight: 600, cls: "red", anchor: one ? "end" : "middle" }) : ""}${q.map((l, i) => text(bx + 13, by + 38 + i * 16, l, { size: 13, weight: 600 })).join("")}</g>`;
}
function you(s: State, x: number, y: number, low = false): string {
  const c = s.waiting.length ? "asked" : ""; return `<g class="${c}">${text(x, y - (low ? 13 : 18), "You", { size: low ? 14 : 17, weight: 700, anchor: "middle", cls: "name" })}${rect("w i", x - 16, y + 7, 32, 11)}${rect("w i", x - 20, y - 6, 5, 20)}${rect("w i", x + 15, y - 6, 5, 20)}<ellipse class="you" cx="${x}" cy="${y + 1}" rx="15" ry="7.5"/>${circle("head", x, y, 6)}</g>`;
}
function wheel(s: State, x: number, y: number, r: number): string {
  const n = r > 18 ? 24 : 12, ray = (a: number, q: number): P => [x + Math.cos(a) * q, y + Math.sin(a) * q], all = Array.from({ length: n }, (_, i) => (i * 2 * Math.PI) / n), on = s.running.length > 0 && !s.stopped;
  return `<g class="${on ? "turns" : ""}">${circle("w o", x, y, r)}${circle("f", x, y, r * 0.86)}${lines("f", all.map((a): [P, P] => [ray(a, r * 0.3), ray(a, r * 0.86)]))}${lines("i", all.map((a): [P, P] => [ray(a, r), ray(a, r * 1.1)]))}${circle("w i", x, y, r * 0.3)}${circle("k", x, y, r * 0.09)}</g>`;
}
function ends(s: State, x: number, y: number, w: number, h: number, right: boolean): string {   // the runner on the left, the record on the right
  const all = right ? [["The record", 700], [plural(s.record.runs, "run"), 500], [s.record.data === null ? "" : plural(s.record.data, "data set"), 500], [`${money(s.record.month)} this month`, 500]] : [["The runner", 700], [s.stopped ? "is stopped" : "starts all work", 500], [`${s.queue.ready.toLocaleString("en-US")} can start`, 500], [`${s.queue.held.toLocaleString("en-US")} held`, 500]];
  const ls = (all as [string, Weight][]).filter(([t, b]) => t && wide(t, 12, b) <= w - 7), side = w > 190, tall = h >= ls.length * 15 + 50, n = tall || side ? ls.length : Math.min(ls.length, Math.floor((h - 8) / 14.5)), th = n * 15, r = Math.min(side ? h / 2 - 12 : (h - th - 18) / 2, side ? 44 : w / 2 - 14, 40);
  let svg = rect("g", x, y, w, h); if (s.stopped && !right) svg += lines("strike", Array.from({ length: Math.ceil((w + h) / 12) }, (_, i): [P, P] => { const c = i * 12; return [[x + Math.max(0, c - h), y + Math.min(h, c)], [x + Math.min(w, c), y + Math.max(0, c - w)]]; }));
  const ty = side ? y + (h - th) / 2 + 11 : y + h - th + 6, tx = side ? x + 2 * r + 30 : x + w / 2; if ((side || tall) && r > 12) { if (!right) svg += wheel(s, side ? x + r + 14 : x + w / 2, side ? y + h / 2 : y + r + 8, r); else { const k = side ? 4 : 5, bw = side ? (2 * r) / k - 4 : Math.min(15, (w - 20) / k - 3), bh = 2 * r, x0 = side ? x + 14 : x + w / 2 - (k * (bw + 3)) / 2, y0 = side ? y + h / 2 - r : y + 8; for (let i = 0; i < k; i++) { svg += rect("w i", x0 + i * (bw + 3), y0, bw, bh) + lines("f", Array.from({ length: Math.floor(bh / 3.4) - 1 }, (_, q): [P, P] => [[x0 + i * (bw + 3) + 1.5, y0 + 3.4 + q * 3.4 + ((q * 7 + i) % 3) * 0.5], [x0 + i * (bw + 3) + bw - 1.5, y0 + 3.4 + q * 3.4 + ((q * 7 + i) % 3) * 0.5]])); } } }
  const base = side || tall ? ty : y + (h - n * 14.5) / 2 + 11; ls.slice(0, n).forEach(([t, b], i) => { if (s.stopped && !right) svg += rect("g", (side ? tx : tx - wide(t, 12, b) / 2) - 3, base + i * 15 - 11, wide(t, 12, b) + 6, 15); svg += text(tx, base + i * (side || tall ? 15 : 14.5), t, { size: 12, weight: b, anchor: side ? "start" : "middle", cls: b === 700 ? "" : "soft" }); });
  return svg;
}
function title(s: State, w: number): { svg: string; w: number } {
  const h = headline(s), a = wide(h.waits, 19, 700), b = wide(h.runs, 14, 700), all = s.labs.flatMap((l) => l.studies), c = all.length ? `${count(all.filter((x) => x.state === "done").length)} of ${all.length} finished` : "", far = c && a + b + 32 + wide(c, 14) < w;
  return { w: far ? a + b + 30 + wide(c, 14) : a + b + 16, svg: text(0, 18, h.waits, { size: 19, weight: 700 }) + text(a + 16, 18, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" }) + (far ? text(a + b + 30, 18, c, { size: 14, cls: "soft" }) : "") };
}
function outside(ss: readonly Study[], x: number, y: number, min: number, h: number, marks: Mark[]): string {
  let c = x; return ss.map((o) => { const w = tagW(o, min); marks.push({ id: o.id, what: "study", x: c, y, w, h }); const g = `<g data-for="${o.id}" class="${o.state}">${rect("tag", c, y, w, h)}${codeText(c + w / 2, y + h / 2 + 4.5, o, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`; c += w + 6; return g; }).join("");
}

// ---------- the width of the yards ----------
// Each shore starts with narrow yards. Width goes, piece by piece, to the yard that needs the most height.
type Row = { ws: number[]; plans: Plan[]; h: number };
function shore(ls: readonly Lab[], full: number, size: number, bare: boolean, room: number): Row | null {
  const ks = ls.map((l) => plates(l, false, size)), ws = ls.map(() => Math.min(118, full / Math.max(1, ls.length))), one = (j: number, w: number) => plan(ls[j], w, ks[j], bare); for (let j = 0; j < ls.length; j++) while (!one(j, ws[j]) && ws[j] < full) ws[j] += 6; let left = full - sum(ws); if (left < 0) return null; const even = full / ls.length, hs = ws.map((w, j) => one(j, w)!.h);
  while (left >= 6) { let j = 0; const tall = Math.max(...hs); if (tall > room) j = hs.indexOf(tall); else j = ws.reduce((a, w, i) => (w / even < ws[a] / even ? i : a), 0); ws[j] += 6; left -= 6; hs[j] = one(j, ws[j])!.h; if (tall > room && ws[j] > full * 0.6) break; }
  ws.forEach((_, j) => (ws[j] += left / ls.length)); const plans = ws.map((w, j) => one(j, w)!); return { ws, plans, h: Math.max(0, ...plans.map((p) => p.h)) };
}

// ---------- the sheet ----------
function sheet(s: State, w: number, h: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], svg: string[] = [], L = s.labs.length, north = Math.ceil(L / 2), waits = s.waiting.length, ttl = title(s, w), ow = sum(s.outside.map((o) => tagW(o, 33) + 6));
  const beside = ttl.w + 78 + ow <= w, orow: Study[][] = []; if (!beside) { let c = 1e9; for (const o of s.outside) { if (c + tagW(o, 33) + 6 > w - 60) { orow.push([]); c = 0; } orow[orow.length - 1].push(o); c += tagW(o, 33) + 6; } }
  const snug = h < 600 && L > 6, air = snug ? 9 : 14, first = snug ? 5.5 : 8, head = (snug ? 28 : 31) + orow.length * 24; svg.push(ttl.svg); if (ow) { if (beside) svg.push(text(w - ow - 2, 17, "Outside", { size: 12, anchor: "end", cls: "soft" }), outside(s.outside, w - ow + 6, 3, 33, 18, marks)); else orow.forEach((r, i) => svg.push(i ? "" : text(0, 44, "Outside", { size: 12, cls: "soft" }), outside(r, 56, 30 + i * 24, 33, 18, marks))); }
  const shores = [s.labs.slice(0, north), s.labs.slice(north)].filter((x) => x.length), R = shores.length, up = (i: number) => i === 0;
  // your room: cards at both sides of you, the runner and the record at the ends
  const youW = 66, endMin = waits > 6 ? 104 : 124, gap = waits > 8 ? 5 : 9, bw = waits ? Math.max(40, Math.min(196, (w - youW - 2 * endMin - 22) / Math.max(2, waits + (waits > 1 ? waits % 2 : 1)) - gap)) : 0, map = new Map(studies(s).map((x) => [x.id, x])), ask = s.waiting.map((id) => wrap(map.get(id)?.question?.text || "", bw - 21, 13, 600)), tall = Math.max(0, ...ask.map((q) => q.length)), talk = tall > 0 && bw > 112 && tall <= (L < 7 || h > 600 ? 5 : 4) && ask.every((q) => q.every((l) => wide(l, 13, 600) <= bw - 18)), bh = !waits ? 70 : talk ? 32 + tall * 16 : snug ? 38 : 42, short = s.waiting.some((id) => wide(waited(s, map.get(id)!), 12, 600) > bw - 9);
  let laneU = waits ? 2 : 0, laneD = waits && R > 1 ? 2 : 0, best: { svg: string; marks: Mark[]; h: number } | null = null;
  for (let pass = 0; pass < 5; pass++) {
    const ms: Mark[] = [], out: string[] = [], tu = air + laneU * GAP, td = air + laneD * GAP, hall = tu + bh + (snug ? 11 : 14) + td, room = h - head - 6 - hall, space = 9;
    // both shores: as tall as they need, what is left goes to both
    const steps: [number, boolean][] = [[2, false], [1, false], [0, false], [1, true], [0, true]], pick = shores.map(() => 0), lay = (i: number) => shore(shores[i], Math.min(440 * shores[i].length, w - 4 - space * (shores[i].length - 1)), ...steps[pick[i]], room / R), rowsOf = shores.map((_, i) => lay(i));
    for (let z = 0; z < 9 && (rowsOf.some((v) => !v) || sum(rowsOf.map((v) => v!.h)) > room); z++) { const tall = rowsOf.map((v, i) => (pick[i] > 3 ? -1 : v ? v.h : 1e9)), i = tall.indexOf(Math.max(...tall)); if (tall[i] < 0) break; pick[i]++; rowsOf[i] = lay(i); } const sizes = pick.map((v) => steps[v]);
    const base = rowsOf.map((q) => q?.h || 60), more = Math.max(0, room - sum(base)) / Math.max(1, R), hs = base.map((v) => Math.min(Math.max(v, Math.min(v + more, 330)), v + more)), ys: number[] = []; let y = head + 3, hallY = y; hs.forEach((v, i) => { ys.push(y); y += v; if (i === 0) { hallY = y; y += hall; } }); if (!L) y += hall;
    const eye: Eye = { x: w / 2, y: (head + y) / 2, k: 0.96 }, rooms = rowsOf.map((q, i) => { let x = Math.max(2, (w - sum(q?.ws || []) - space * (shores[i].length - 1)) / 2); return shores[i].map((lab, j) => { const wd = q?.ws[j] || 100, d = q ? build(lab, q.plans[j], x, ys[i], wd, hs[i], up(i), plates(lab, false, sizes[i][0] as number), eye, kind) : null; x += wd + space; return d; }); });
    out.push(water(0, hallY - (L ? 30 : 0), w, hall + (R > 1 ? 60 : L ? 30 : 0))); const ways: Way[] = rooms.flatMap((rs, i) => rs.flatMap((r) => (r?.exits || []).map((o) => ({ s: o.s, ps: o.ps, x: o.x, up: up(i) })))); ways.sort((a, b) => a.x - b.x);
    // your hall: the cards in the order in which the ways arrive
    const nl = waits === 1 ? (ways[0]?.x > w / 2 ? 0 : 1) : Math.ceil(waits / 2), nr = waits - nl, cw = bw + gap, cx = (i: number) => (i < nl ? w / 2 - youW / 2 - (nl - i) * cw : w / 2 + youW / 2 + gap + (i - nl) * cw), cy = hallY + tu + (snug ? 4 : 7), wt = hallY + tu - 3, wb = cy + bh + (snug ? 7 : 10); let nu = 0, nd = 0; const doors: { x: number; up: boolean }[] = [];
    for (const u of [true, false]) { const g = ways.map((q, i) => ({ q, i })).filter((z) => z.q.up === u); if (!g.length) continue; const xs = g.map(({ q, i }) => ({ x: q.x, to: Math.max(cx(i) + 14, Math.min(cx(i) + bw - 12, q.x)) })), ln = lanes(xs, GAP - 1), deep = Math.max(...ln) + 1; if (u) nu = deep; else nd = deep; g.forEach(({ q }, z) => { const ly = u ? hallY + first + ln[z] * GAP : hallY + hall - first - ln[z] * GAP, end = u ? cy : cy + bh; if (Math.abs(xs[z].to - xs[z].x) > 0.6) q.ps.push([xs[z].x, ly], [xs[z].to, ly]); q.ps.push([xs[z].to, end]); doors.push({ x: xs[z].to, up: u }); }); }
    const all = rooms.flat().filter((r) => r !== null) as Drawn[]; out.push(...all.map((r) => r.svg));
    // the hall and the two towers
    const dw = 160, sideL = nl ? nl * cw : dw, sideR = nr ? nr * cw + gap : dw, x0 = w / 2 - youW / 2 - sideL - 8, x1 = w / 2 + youW / 2 + sideR + 8, eL = Math.min(x0 - 16, 240), eR = Math.min(w - x1 - 16, 240), eh = wb - wt;
    out.push(rect("w o", x0, wt, x1 - x0, eh), lines("h", Array.from({ length: Math.floor((x1 - x0) / 9) }, (_, i): [P, P] => [[x0 + (i + 1) * 9, wt], [x0 + (i + 1) * 9, wb]])), lines("f", [4, eh - 4].map((q): [P, P] => [[x0, wt + q], [x1, wt + q]])));
    const tower = (x: number, tw: number, right: boolean) => { if (tw < 64) return; out.push(ends(s, x, wt, tw, eh, right), rect("o", x, wt, tw, eh), ...[[x, wt], [x + tw, wt], [x, wb], [x + tw, wb]].map(([a, b]) => circle("w i", a, b, 4) + circle("k", a, b, 1.4))); }; tower(6, eL, false); tower(w - 6 - eR, eR, true);
    const count_ = Math.max(4, Math.round((x1 - x0) / 34)), pil: string[] = []; for (let i = 0; i <= count_; i++) { const bx = x0 + ((x1 - x0) * i) / count_; for (const [yy, u] of [[wt - 3, true], [wb + 3, false]] as [number, boolean][]) if (!doors.some((d) => d.up === u && Math.abs(d.x - bx) < 9)) pil.push(circle("w i", bx, yy, 3.2), circle("k", bx, yy, 1.1)); }
    if (!waits) out.push(text(w / 2 - youW / 2 - dw / 2, (wt + wb) / 2 + 5, L ? "Nothing waits here" : "There is no lab yet", { size: 14, weight: 700, anchor: "middle" }), rect("w i", w / 2 + youW / 2 + 14, wt + 18, dw - 28, eh - 36), rect("w i", w / 2 + youW / 2 + 30, wt + 25, 38, eh - 50), lines("h", Array.from({ length: 6 }, (_, i): [P, P] => [[w / 2 + youW / 2 + 35, wt + 32 + i * 6], [w / 2 + youW / 2 + (i % 3 ? 63 : 55), wt + 32 + i * 6]])), circle("w i", w / 2 + youW / 2 + 112, wt + 40, 9), circle("f", w / 2 + youW / 2 + 112, wt + 40, 6));
    out.push(pil.join(""), you(s, w / 2, (wt + wb) / 2 + (eh < 62 ? 6 : 7), eh < 62));
    out.push(...ways.map(way), ...all.map((r) => mark(r, ms)), ...ways.map((q, i) => card(s, q.s, cx(i), cy, bw, bh, talk ? wrap(q.s.question!.text, bw - 21, 13, 600) : [], short, ms)));
    best = { svg: svg.join("") + out.join(""), marks: [...marks, ...ms], h: y + 3 }; const same = nu === laneU && nd === laneD; laneU = Math.max(pass > 2 ? laneU : 0, nu); laneD = Math.max(pass > 2 ? laneD : 0, nd); if (same) break;
  }
  return best!;
}

// ---------- a phone: room after room, each question at its own door ----------
function strip(s: State, w: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], svg: string[] = [], h = headline(s); svg.push(text(0, 20, h.waits, { size: 19, weight: 700 }), text(0, 41, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" })); let y = 58;
  for (const lab of s.labs) {
    const m = lab.studies.filter((q) => q.state === "wait").length, k = plates(lab, true, 1), q = plan(lab, w - 4, k, false) || plan(lab, w - 4, k, true); if (!q) continue; const rh = q.h + 14;
    const eye: Eye = { x: w / 2, y: y + rh / 2, k: 0.96 }, d = build(lab, q, 2, y, w - 4, rh, true, k, eye, kind), edge = y + rh, bx = 14 + m * 8, bw = w - bx - 7, ways: { s: Study; ps: P[] }[] = [], cards: string[] = []; let by = edge + 16 + m * 6;
    [...d.exits].reverse().forEach((o, z) => { const i = m - 1 - z, ls = wrap(o.s.question!.text, bw - 21, 13, 600), bh = 30 + ls.length * 16, l = 6 + i * 8, oy = edge + 9 + i * 6; ways.push({ s: o.s, ps: [...o.ps, [o.x, oy], [l, oy], [l, by + 15], [bx, by + 15]] }); cards.push(card(s, o.s, bx, by, bw, bh, ls, false, marks)); by += bh + 11; });
    svg.push(water(0, edge - 34, w, by - edge + 34), d.svg, ...ways.map(way), mark(d, marks), ...cards); y = m ? by + 16 : edge + 26;
  }
  if (!s.labs.length) { svg.push(rect("g", 2, y, w - 4, 84), text(w / 2, y + 47, "There is no lab yet", { size: 14, anchor: "middle", cls: "soft" }), rect("cut", 2, y, w - 4, 84)); y += 104; }
  if (s.outside.length) { svg.push(text(0, y + 6, "Outside the factory", { size: 14, weight: 700 })); const per = Math.max(1, Math.floor(w / 56)); for (let i = 0; i < s.outside.length; i += per) { svg.push(outside(s.outside.slice(i, i + per), 1, y + 16, 40, 24, marks)); y += 34; } y += 20; }
  const half = (w - 10) / 2; for (const q of [false, true]) { const x = q ? half + 10 : 0; svg.push(ends(s, x + 2, y, half - 4, 140, q), rect("cut", x + 2, y, half - 4, 140)); } y += 142;
  return { h: y + 2, svg: svg.join(""), marks };
}

const draw: Draw = (s: State, size: Size) => {
  const h = headline(s), label = `${h.waits}. ${h.runs}. Each lab is a yard at the shore; hulls move from its shed to the water, your pier is in the middle.`;
  if (size.phone) return { ...strip(s, size.w), label };
  const k = size.w > 1200 ? 1.3 : 1, d = sheet(s, size.w / k, size.h / k);
  return { h: d.h * k, label, svg: k === 1 ? d.svg : `<g transform="scale(${k})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) };
};
export default draw;
