// A street under construction. Every study is a house and grows by one floor for each stage of its lab.
// Labs stand side by side; when one street is full the next one starts below it. Red lanes under the houses lead to your desk.
import { headline, longest, n, plural, text, wide, wrap, type Draw, type Lab, type Mark, type State, type Study } from "../kit.ts";
import { crane, house, isLive, line, man, papers, roofOf, says } from "./parts.ts";

type Plot = { lab: Lab; xs: Study[]; more: boolean; w: number; name: string[]; note: string };   // a lab, or a part of it, in one street
type Block = { stages: Lab["stages"]; key: string; gutter: number; plots: Plot[] };               // labs with the same stages share the names of the floors
type Out = { h: number; f: number; svg: string; marks: Mark[] };
const MAST = 10, GAP = 13, ONE = 12.5;

const rank = (x: Study) => (x.state === "wait" ? 2 : x.state === "run" ? 1 : 0);
const own = (x: Study, pitch: number) => Math.max(pitch, wide(x.code, 12, 700) + 4.4, ...x.rounds.filter((k) => k > 9).map((k) => wide(`${k}×`, 12, 700) + 9));   // a broad code, or a broad number on the wall, gets more room
const cell = (x: Study, pitch: number) => own(x, pitch) + (isLive(x) ? MAST : 0);
function plot(lab: Lab, xs: Study[], more: boolean, pitch: number, broad: number): Plot {
  const w = xs.reduce((a, x) => a + cell(x, pitch), 0), word = longest(lab.name.split(" "), 13, 700), note = more ? "goes on" : [lab.note, xs.length ? "" : "no study", lab.busy ? "looks for ideas" : ""].filter(Boolean).join(", "), name = wrap(lab.name, Math.max(w + 6, word, broad), 13, 700);
  return { lab, xs, more, name, note, w: Math.max(w, longest(name, 13, 700) + 3, wide(note, 12) + 3) };
}
const gutterOf = (stages: Lab["stages"]) => longest(stages.flatMap((q) => wrap(q.name, 92, ONE)), ONE, 600) + 12;
// fill streets from left to right; null: more streets than allowed
function streets(s: State, W: number, pitch: number, most: number, split: boolean, broad: number): Block[][] | null {
  const by = new Map<string, Lab[]>(); for (const l of s.labs) { const k = l.stages.map((q) => q.name).join("\n"); by.set(k, [...(by.get(k) || []), l]); }
  const out: Block[][] = [[]]; let used = 0; const next = () => { out.push([]); used = 0; };
  for (const [key, labs] of [...by].sort((a, b) => b[1].length * 9 + b[1][0].stages.length - a[1].length * 9 - a[1][0].stages.length)) for (const lab of labs) {
    let xs = lab.studies.map((x, i) => ({ x, i })).sort((a, b) => b.x.stage - a.x.stage || rank(a.x) - rank(b.x) || a.i - b.i).map((q) => q.x), more = false;
    for (;;) { const row = out[out.length - 1], last = row[row.length - 1], open = last?.key === key, before = open ? GAP : gutterOf(lab.stages) + (row.length ? GAP : 0), room = W - used - before, p = plot(lab, xs, more, pitch, broad); let take = p;
      if (p.w > room) { let k = xs.length; while (k > 0 && plot(lab, xs.slice(0, k), more, pitch, broad).w > room) k--; if (row.length && (!split || k < 3)) { next(); continue; } if (k < 1) return null; take = plot(lab, xs.slice(0, k), more, pitch, broad); }
      if (open) last.plots.push(take); else row.push({ stages: lab.stages, key, gutter: gutterOf(lab.stages), plots: [take] }); used += before + take.w; if (out.length > most) return null; xs = xs.slice(take.xs.length); more = true; if (!xs.length) break; next(); }
  }
  return out;
}

type Placed = { x: Study; px: number; w: number; end: number };
function build(s: State, W: number, H: number, rows: Block[][], pitch: number, o: { answers: boolean; desk: number; phone: boolean; tight: boolean }): Out {
  const marks: Mark[] = [], left = o.phone ? 0 : 14, right = o.phone ? W - 14 : W, hw = Math.min(pitch - 4.7, 34), codeH = o.phone ? 24 : 16, many = s.waiting.length > 0, all = new Map(s.labs.flatMap((l) => l.studies).map((x) => [x.id, x])), list = s.waiting.map((i) => all.get(i)).filter((x) => x !== undefined), hd = headline(s);
  let svg = "", top = 0;
  // ---------- the head ----------
  const q = s.queue, total = q.ready + q.held, say = `${s.stopped ? "The runner is stopped" : "One runner starts every job"}: ${q.ready.toLocaleString("en-US")} can start${q.held ? `, ${q.held.toLocaleString("en-US")} held` : ""}`, hint = s.labs.length ? "Every house is a study and grows by one floor for each stage. A course of bricks is one time sent back." : "No lab yet. The first one builds its houses here.";
  const outside = (x: number, y: number, end: boolean): void => { if (!s.outside.length) return; const lead = "Made outside the factory:", wOf = (v: Study) => wide(v.code, 12, 700) + (v.answer ? 5 + wide(v.answer, 12) : 0), sum = wide(lead, 12) + s.outside.reduce((a, v) => a + 8 + Math.max(24, wOf(v)), 0); let at = end ? x - sum - 2 : x; svg += text(at, y, lead, { size: 12, cls: "soft" }); at += wide(lead, 12) + 8; for (const v of s.outside) { svg += `<g data-for="${v.id}" class="done">${text(at, y, v.code, { size: 12, weight: 700 })}${v.answer ? text(at + wide(v.code, 12, 700) + 5, y, v.answer, { size: 12 }) : ""}</g>`; const mh = o.phone ? 24 : 16; marks.push({ id: v.id, what: "study", x: at - 1, y: y - 4.3 - mh / 2, w: Math.max(24, wOf(v) + 2), h: mh }); at += 8 + Math.max(24, wOf(v)); } };
  if (o.phone) { svg += line(0, 17, [[`${hd.waits}.`, many ? "waits" : ""]], 19) + line(0, 41, [[`${hd.runs}.`, s.running.length && !s.stopped ? "runs" : ""]], 19); top = 56; }
  else { svg += line(0, 17, [[hd.waits, many ? "waits" : ""], [". ", ""], [hd.runs, s.running.length && !s.stopped ? "runs" : ""], [".", ""]], 19) + text(W, 14, say, { size: 12, anchor: "end", cls: "soft" });
    if (o.tight) { outside(W, 30, true); top = 30; } else { svg += text(0, 38, hint, { size: 12.5, cls: "soft" }); const boxes = total > 0 && total <= 60; if (boxes) for (let i = 0; i < total; i++) svg += `<rect class="task${i < q.ready ? " full" : ""}" x="${n(W - (total - i) * 6 + 1)}" y="20.5" width="4" height="7.5"/>`; const low = wide(hint, 12.5) + 270 > W; outside(W, low ? 54 : 43, true); top = low ? 58 : 48; } }
  // ---------- your desk: above the streets on the phone, else below them ----------
  const youW = 92, sheet = (y: number) => o.phone ? papers(list, s, 0, 0, y, W - 66, true) : papers(list, s, o.desk, left + youW, y, W - left - youW); let deskTop = 0, yYou = 0, xYou = 0;
  if (o.phone) { const p = sheet(top); marks.push(...p.marks); xYou = W - 30; yYou = top + 46; svg += p.svg + `<g class="${many ? "need" : ""}">${man(xYou, yYou, 42)}${text(xYou, yYou + 15, "You", { size: 16, weight: 700, anchor: "middle", cls: "name" })}</g>`; if (!many) svg += text(0, top + 16, s.labs.length ? "Nothing to sign." : hint, { size: 12.5, cls: "soft" }); top = Math.max(p.h, yYou + 20) + 14; if (s.labs.length) { svg += text(0, top + 6, "Every house is a study, every floor a stage.", { size: 12.5, cls: "soft" }) + text(0, top + 22, "A course of bricks is one time sent back.", { size: 12.5, cls: "soft" }); top += 34; } }
  const deskH = o.phone ? 0 : Math.max(many ? sheet(0).h : 0, o.tight ? 34 : 44) + (o.tight ? 11 : 23);
  // ---------- where every house stands ----------
  const plan = rows.map((row) => { const used = row.reduce((a, b, i) => a + b.gutter + (i ? GAP : 0) + b.plots.reduce((c, p, j) => c + p.w + (j ? GAP : 0), 0), 0), gaps = row.reduce((a, b) => a + b.plots.length, 0) - 1 || 1, air = Math.min((right - left - used) / gaps, 34); let x = left; const put: Placed[] = [], plots: { p: Plot; x: number; b: Block }[] = [], sides: { b: Block; x: number; X: number }[] = [];
    row.forEach((b, i) => { if (i) x += GAP + air; const x0 = (x += b.gutter); b.plots.forEach((p, j) => { if (j) x += GAP + air; plots.push({ p, x, b }); let hx = x; for (const v of p.xs) { put.push({ x: v, px: hx + (own(v, pitch) - Math.min(own(v, pitch) - 4.7, 34)) / 2, w: Math.min(own(v, pitch) - 4.7, 34), end: b.stages.length - 1 }); hx += cell(v, pitch); } x += p.w; }); sides.push({ b, x: x0, X: x }); });
    // answers over the roofs, from right to left; each goes as low as it can
    const highCranes = o.answers && rows.length === 1, cranes = put.filter((h) => isLive(h.x) && (highCranes || h.end - h.x.stage < 3)).map((h) => ({ x: h.px - 6, X: h.px + h.w + 14, lo: -1, hi: highCranes ? 2.8 : 1 })), tags: { h: Placed; tier: number; x: number; w: number }[] = [], boxes: { x: number; X: number; lo: number; hi: number }[] = [...cranes]; let tiers = 0;
    if (o.answers) for (const h of [...put].reverse()) if (h.x.stage === h.end && h.x.answer) { const c = h.px + h.w / 2, w = wide(h.x.answer, 12.5, 700), end = c + w > W, a = end ? c - w + 4 : c - 4; let t = 0; while (boxes.some((b) => a - 4 < b.X && b.x < a + w + 4 && t < b.hi && b.lo < t + 1)) t += 1; boxes.push({ x: a, X: a + w, lo: t, hi: t + 1 }, { x: c - 1, X: c + 1, lo: 0, hi: t }); tags.push({ h, tier: t, x: a, w }); tiers = Math.max(tiers, t + 1); }
    const live = put.some((h) => isLive(h.x)), names = Math.max(...plots.map(({ p }) => p.name.length * 14 + (p.note ? 13 : 0))), red = put.filter((h) => h.x.state === "wait"), roof = roofOf(hw), over = Math.max(roof + 2, o.answers ? Math.max(roof + 5 + tiers * 14, live && highCranes ? roof + 46 : 0) : live && put.some((h) => isLive(h.x) && h.end - h.x.stage < 3) || put.some((h) => h.x.stage === h.end && h.x.rounds.some((k) => k > 3)) ? roof + (o.tight ? 11 : 16) : 0);
    return { put, plots, sides, tags, red, over, names, fixed: over + codeH + 4 + (red.length ? 11 : 5) + names + (o.tight ? 7 : 13), roof }; });
  const fixed = plan.reduce((a, r) => a + r.fixed, 0), room = (H - top - deskH - fixed) / Math.max(1, plan.length), F = o.phone ? 158 : Math.min(room, 420), deep = Math.max(2, ...rows.flat().map((b) => b.stages.length)) - 1, f0 = Math.min(F / deep, 40), high = f0 * deep, floor = (b: Block) => Math.min(high / Math.max(1, b.stages.length - 1), Math.max(46, f0 * 1.9));
  let y = top + (o.phone ? 0 : Math.max(0, Math.min(24, (H - top - deskH - fixed - high * plan.length) / 2))); let red = "", bus: { y: number; k: number }[] = [];
  if (!s.labs.length && !o.phone) { const g = y + 120; for (let i = 0; i < 5; i++) svg += `<path class="plan" d="M${n(left + 92 + i * 60)} ${n(g)}v${-[92, 74, 56, 38, 20][i]}h34v${[92, 74, 56, 38, 20][i]}"/>`; svg += `<path class="earth" d="M${left} ${n(g)}H${n(W)}"/>`; y = g + 26; }   // plots for the first houses
  for (const r of plan) {
    const ground = y + r.over + high, yc = ground + 4; let back = "", front = "", tall = "";
    for (const { b, x, X } of r.sides) {
      const f = floor(b), end = b.stages.length - 1, mid = (i: number) => (i === end ? ground - i * f - (f0 >= 14 ? r.roof / 2 : 3) : Math.min(ground - (i + 0.5) * f, ground - 8)), here = new Set(r.put.filter((h) => isLive(h.x) && r.plots.some((p) => p.b === b && p.p.xs.includes(h.x))).map((h) => h.x.stage)), names = b.stages.map((q) => wrap(q.name, 92, ONE)), tall1 = (i: number) => names[i].length * 13;
      // all names if they have room, else first those where something waits or runs
      const shown: { i: number; y: number }[] = [...here].sort((p, q) => q - p).map((i) => ({ i, y: mid(i) })); for (let k = 1; k < shown.length; k++) shown[k].y = Math.max(shown[k].y, shown[k - 1].y + (tall1(shown[k].i) + tall1(shown[k - 1].i)) / 2 - 0.6); let limit = ground - 1.5; for (let k = shown.length - 1; k >= 0; k--) { shown[k].y = Math.min(shown[k].y, limit - tall1(shown[k].i) / 2); limit = shown[k].y - tall1(shown[k].i) / 2 + 0.6; }
      for (const i of [end, 0, ...b.stages.map((_, k) => k)]) if (!shown.some((q) => q.i === i || Math.abs(q.y - mid(i)) < (tall1(i) + tall1(q.i)) / 2 - 0.6)) shown.push({ i, y: mid(i) });
      for (const { i, y: ty } of shown) { names[i].forEach((t, k) => (front += text(x - 9, ty + 4.4 + (k - (names[i].length - 1) / 2) * 13, t, { size: ONE, anchor: "end", weight: i === end ? 700 : here.has(i) ? 600 : 500 }))); if (Math.abs(ty - mid(i)) > 1.5) back += `<path class="tick" d="M${n(x - 7)} ${n(ty)}L${n(x - 1)} ${n(mid(i))}"/>`; }
      for (let i = 1; i <= end; i++) back += `<path class="level" d="M${n(x - 5)} ${n(ground - i * f)}H${n(X)}"/>`;
    }
    for (const h of r.put) { const b = r.plots.find((p) => p.p.xs.includes(h.x))!.b, f = floor(b), H1 = house(h.x, b.stages.length, h.px, ground, h.w, f, f0 >= 14), x = h.x; let v = H1.svg;
      if (isLive(x)) { const u = f0 >= 14 ? 1 : 0.7, jib = o.answers && rows.length === 1 ? ground - (b.stages.length - 1) * f - r.roof - 24 : Math.max(y + 7.5, Math.min(H1.top - (x.state === "run" ? 16 : 14) * u - 2, ground - Math.min(high, 40))); v += crane(h.px + h.w + 4, ground, jib, h.w + 8, x.state === "run" ? H1.top : null, u); }
      const c = h.px + h.w / 2, cw = wide(x.code, 12, 700), pw = Math.max(cw + (isLive(x) ? 5 : 1), 22); if (H1.more) { const cy = !isLive(x) ? H1.top - 2.5 : ground - H1.top > 30 ? H1.top + 26 : H1.top + 12, sw = wide(H1.more, 12, 700) + 4.4; if (isLive(x)) v += `<rect class="sign" x="${n(c - sw / 2)}" y="${n(cy - 11)}" width="${n(sw)}" height="13.4"/>`; v += text(c, cy, H1.more, { size: 12, weight: 700, anchor: "middle" }); }
      v += isLive(x) ? `<rect class="plate" x="${n(c - pw / 2)}" y="${n(yc + (codeH - 16) / 2)}" width="${n(pw)}" height="16"/>${text(c, yc + codeH / 2 + 4.3, x.code, { size: 12, weight: 700, anchor: "middle", cls: "on" })}` : text(c, yc + codeH / 2 + 4.3, x.code, { size: 12, weight: x.state === "done" ? 700 : 500, anchor: "middle", cls: "code" });
      const tag = r.tags.find((t) => t.h === h); if (tag) { const side = r.sides.find((q) => h.px >= q.x && h.px < q.X)!, up = tag.x > side.x - 8 && tag.x + tag.w < side.X + 8 ? (b.stages.length - 1) * f : high, ty = ground - up - r.roof - 7 - tag.tier * 14, peak = ground - (b.stages.length - 1) * f - r.roof; v += `<path class="tick" d="M${n(c)} ${n(peak - 1)}V${n(ty + 2.5)}"/>${text(tag.x, ty, x.answer, { size: 12.5, weight: 700 })}`; }
      tall += `<g data-for="${x.id}" class="${says(x)}">${v}</g>`; marks.push({ id: x.id, what: "study", x: c - pw / 2, y: yc, w: pw, h: codeH }); }
    const a = o.phone ? 0 : left, z = o.phone ? right : W; svg += back + `<path class="earth" d="M${n(a)} ${n(ground + 0.8)}H${n(z)}"/>` + tall + front;
    // the red lane under the codes
    const lane = yc + codeH + 6; let below = yc + codeH + (r.red.length ? 11 : 4);
    if (r.red.length) { const xs = r.red.map((h) => h.px + h.w / 2).sort((p, q) => (o.phone ? p - q : q - p)), edge = o.phone ? W - 5 : 5; xs.forEach((x, k) => { const w = Math.min(7, 2.6 + k * 0.7); red += `<path class="reds" stroke-width="${n(w)}" d="M${n(x)} ${n(lane - 7)}V${n(lane)}H${n(xs[k + 1] ?? edge)}"/>`; }); bus.push({ y: lane, k: xs.length }); }
    for (const { p, x } of r.plots) { const hs = r.put.filter((h) => p.xs.includes(h.x)), w = hs.length ? hs.reduce((q, h) => q + cell(h.x, pitch), 0) : p.w; svg += `<path class="brace" d="M${n(x + 2)} ${n(below)}v3H${n(x + w - 2)}v-3"/>`; if (!hs.length) svg += `<path class="plan" d="M${n(x + 4)} ${n(ground)}v-24h${n(Math.min(w - 8, 40))}v24"/>`;
      let ty = below + 15; for (const t of p.name) { svg += text(x + 2, ty, t, { size: 13, weight: 700 }); ty += 14; } if (p.note) svg += text(x + 2, ty - 1, p.note, { size: 12, cls: "soft" }); }
    y += r.fixed + high;
  }
  // ---------- the desk ----------
  if (!o.phone) { const p = sheet((deskTop = Math.max(y + 4, Math.min(y + 22, H - deskH + 4)))), base = Math.max(p.h, deskTop + (o.tight ? 34 : 44)) + 1; marks.push(...p.marks); xYou = left + 14; yYou = base; svg += `<g class="${many ? "need" : ""}">${man(xYou, base - 1, o.tight ? 32 : 42)}${text(xYou + 16, base - (o.tight ? 11 : 20), "You", { size: 17, weight: 700, cls: "name" })}${o.tight ? "" : text(xYou + 16, base - 5, many ? "sign here" : "", { size: 12, cls: "soft" }).replace(/<text[^>]*><\/text>/, "")}</g>${p.svg}`;
    if (!many) svg += text(left + youW, base - (o.tight ? 11 : 20), s.labs.length ? "Nothing to sign." : "Your desk", { size: 13, cls: "soft" }); svg += `<path class="desk" d="M0 ${n(base)}H${n(W)}"/><path class="desk2" d="M0 ${n(base + 3.6)}H${n(W)}"/>`; if (!o.tight) svg += `<path class="desk" d="M18 ${n(base + 4)}v12M${n(W - 18)} ${n(base + 4)}v12"/>`; y = base + (o.tight ? 5 : 17); }
  else { svg += text(0, y + 8, say, { size: 12, cls: "soft" }); y += 14; if (s.outside.length) { outside(0, y + 14, false); y += 28; } }
  // the lanes come together at the edge and lead to you
  if (bus.length) { const edge = o.phone ? W - 5 : 5, to = o.phone ? yYou - 24 : yYou - 14; if (o.phone) bus.reverse(); let k = 0; bus.forEach((b, i) => { k += b.k; const w = Math.min(8, 2.6 + (k - 1) * 0.6), last = i === bus.length - 1; red += `<path class="reds" stroke-width="${n(w)}" d="M${n(edge)} ${n(b.y)}V${n(last ? to : bus[i + 1].y)}${last ? `H${n(o.phone ? xYou + 11 : xYou - 9)}` : ""}"/>`; }); svg += `<g class="need">${red}</g>`; }
  return { h: y, f: f0, svg, marks };
}

const draw: Draw = (s, z) => {
  const h = headline(s), label = `A street under construction. ${h.waits}. ${h.runs}. ${plural(s.labs.length, "lab")}, ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "study", "studies")}.`, k = z.name === "large" ? 1.3 : 1, W = z.w / k, H = z.h / k, inner = W - 14, low = z.phone ? 27 : 25.5;
  // as few streets as possible, then the broadest houses that still fit
  const fit = (split: boolean) => { for (let c = 1; c < 40; c++) if (streets(s, inner, low, c, split, 66)) { let p = 46; while (p > low && !streets(s, inner, p, c, split, 66)) p -= 0.5; return { rows: [120, 100, 84, 66].map((b) => streets(s, inner, p, c, split, b)).find((q) => q)!, p }; } return { rows: [] as Block[][], p: low }; };
  const whole = fit(false), cut = fit(true), use = !s.labs.length ? { rows: [] as Block[][], p: 40 } : cut.rows.length < whole.rows.length ? cut : whole, go = (answers: boolean, desk: number, tight: boolean) => build(s, W, H, use.rows, use.p, { answers, desk, tight, phone: z.phone });
  let o: Out; if (z.phone) o = go(false, 0, false); else { const tries: [boolean, number, boolean, number][] = [[true, 0, false, 19], [true, 0, false, 14], [true, 1, false, 14], [true, 2, false, 14], [false, 0, false, 14], [false, 2, false, 14], [false, 2, true, 0]]; o = go(...(tries[0].slice(0, 3) as [boolean, number, boolean])); for (const [a, d, t, min] of tries) { o = go(a, d, t); if (o.h <= H && o.f >= min || !s.labs.length) break; } }
  if (k === 1) return { h: o.h, label, svg: o.svg, marks: o.marks };
  return { h: o.h * k, label, svg: `<g transform="scale(${k})">${o.svg}</g>`, marks: o.marks.map((q) => ({ ...q, x: q.x * k, y: q.y * k + 1.2, w: q.w * k, h: q.h * k - 2.4 })) };
};
export default draw;
