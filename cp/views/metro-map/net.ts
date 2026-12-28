// One network of the metro map: labs that share their stations. It places every line and says where the red ones come down.
import { longest, n, text, wide, wrap, type Mark, type Study } from "../kit.ts";
import { AIR, circle, isLive, loops, plate, says, status, STEP, MANY, type Net } from "./parts.ts";

export type Look = { codes: boolean; pitch: number; done: number; gap: number; r: number };   // codes: they stand in front of the lines; else at the stops
export type Row = { x: Study; y: number };
export type Laid = { back: string; lines: string; stops: string; words: string; marks: Mark[]; bottom: number; done: Row[]; reds: { x: number; y: number; from: number }[]; channel: number; X: number[]; rows: number[]; bad: boolean };
// bend: finished lines go on to a list elsewhere. here: each ends with its answer. fan: they spread to answers on the right. codes: only the codes there
type Where = { y: number; band: number; xr: number; ends: "bend" | "here" | "fan" | "codes"; nameTop?: boolean; right?: number; short?: boolean };
const g = (x: Study, body: string) => (body ? `<g data-for="${x.id}" class="${says(x)}">${body}</g>` : "");
export const word = (x: Study, px: number, y: number, anchor: "start" | "middle" | "end" = "start") => text(px, y + 4.3, x.code, { size: 12, weight: x.state === "rest" || x.state === "ended" ? 500 : 700, anchor, cls: "code" });

export function network(net: Net, m: Look, at0: Where): Laid {
  const st = net.stages, end = st.length - 1, { band, xr, ends, nameTop = false } = at0, y0 = at0.y + (nameTop ? 19 : 0), codeW = longest(net.labs.flatMap((l) => l.studies.map((x) => x.code)), 12, 700), x0 = band + (m.codes ? codeW + 22 : 12);
  const at1 = (i: number) => Math.max(0, ...net.labs.flatMap((l) => l.studies.map((x) => (i <= x.stage ? x.rounds[i] || 0 : 0)))), most = at1(0), span = xr - x0, F = end === 0 ? span / 2 : Math.max((0.6 * span) / (end + 0.6), Math.min(most > MANY ? 46 : (most - 1) * m.r * STEP + 2 * m.r + (m.codes ? 14 : 24), span * 0.22)), room = span - F, even = room / Math.max(1, end), marks: Mark[] = [], gut = m.codes ? 15 : codeW / 2 + 13;
  // what each way between two stations needs: room for its loops, or for their number, beside a red line that comes down there
  const want = st.map((_, i) => { const k = i ? at1(i) : 0; return k ? (k > MANY ? 32 : 2 * m.r + (k - 1) * m.r * STEP) + (net.labs.some((l) => l.studies.some((x) => x.state === "wait" && x.stage === i - 1)) ? gut + 16 : 18) : 0; });
  // the names: one row if they fit, else two. Two names in the same row always keep their distance, however much room the loops ask for
  const sum = (v: number[]) => v.slice(1).reduce((p, w) => p + w, 0), wrapAll = (by: number) => st.map((q) => wrap(q.name, by * even - 8, 12.5)), least = (ls: string[][], by: number) => { const w = ls.map((l, i) => longest(l, 12.5, i === end ? 700 : 500)); return st.map((_, i) => (i ? Math.max(12, ...Array.from({ length: by }, (_, j) => i - by + j).filter((p) => p >= 0 && p + by <= end).map((p) => ((w[p] + w[p + by]) / 2 + 8) / by), by === 2 ? w[i % 2 ? i - 1 : i] / 2 + 4.5 : 0) : 0)); };   // in two rows the small line of the upper name passes between two lower ones
  let names = wrapAll(1), tiers = 1, hard = least(names, 1); if (names.some((l) => l.length > 2) || sum(hard.map((h, i) => Math.max(h, want[i]))) > room) { names = wrapAll(2); tiers = 2; hard = least(names, 2); }
  const bad = tiers === 2 && sum(hard) > room * 1.07, tight = tiers === 2 && sum(hard) > room, full = hard.map((h, i) => Math.max(h, want[i])); let sized: number[];
  if (sum(full) <= room) { let lo = 0, hi = room; for (let i = 0; i < 40; i++) { const t = (lo + hi) / 2; if (sum(full.map((w) => Math.max(w, t))) > room) hi = t; else lo = t; } sized = full.map((w) => Math.max(w, lo)); }   // the rest makes the ways as even as it can
  else { const k = tight ? 0 : (room - sum(hard)) / (sum(full) - sum(hard)), f = tight ? room / sum(hard) : 1; sized = hard.map((h, i) => (h + (full[i] - h) * k) * f); }
  const X: number[] = []; sized.forEach((w, i) => X.push(i ? X[i - 1] + w : x0 + F));
  const tiny = !m.codes && m.pitch < 5, dot = tiny ? 2.6 : 3.6, ph = tiny ? 14 : 16, ring = tiny ? 1 : 2, more1 = new Map<string, string>();   // very full: small stops, and the loops before the end as a number at the code
  let back = "", tracks = "", lines = "", stops = "", words = "";
  const high = (t: number) => 13 * Math.max(0, ...names.filter((_, i) => tiers === 1 || i % 2 === t).map((l) => l.length)), h0 = high(0), h1 = tiers === 2 ? high(1) : 0, yN = y0 + h0 + h1;
  names.forEach((l, i) => { const low = tiers === 1 || i % 2 === 0, base = y0 + h1 + (low ? h0 : 0) - 2; const shift = i || tiers === 1 ? 0 : Math.max(0, longest(l, 12.5) / 2 - (X[1] - X[0]) + 5); l.forEach((t, j) => (words += text(X[i] - shift, base - 13 * (l.length - 1 - j), t, { size: 12.5, anchor: "middle", weight: i === end ? 700 : 500 }))); if (!low) back += `<path class="tick" d="M${n(X[i])} ${n(base + 4)}V${n(yN + 3)}"/>`; });
  type Box = { x: number; X: number; Y: number; label?: boolean };
  const taken: Box[] = [{ x: -99, X: 9999, Y: yN + 1 }], done: Row[] = [], reds: Laid["reds"] = [], rows: number[] = [], caps: { i: number; a: number; b: number }[] = [];
  let low = yN + (m.codes ? 14 : tiny ? 6 : 8) - m.gap, lastAnswer = yN;
  const yCaps = low + m.gap;
  for (const l of net.labs) {
    const rank = (x: Study) => (x.state === "wait" ? 2 : x.state === "run" ? 1 : 0), xs = l.studies.map((x, i) => ({ x, i })).sort((a, b) => (m.codes ? Number(b.x.stage === end) - Number(a.x.stage === end) || rank(a.x) - rank(b.x) : 0) || b.x.stage - a.x.stage || rank(b.x) - rank(a.x) || a.i - b.i).map((q) => q.x), note = [l.note, ...status(l)].filter(Boolean);
    let start = low + m.gap, prev = NaN, last = start; const from = new Map<number, number>(), to = new Map<number, number>(), mine: number[] = [];
    if (nameTop) { const first = l === net.labs[0]; const at = first ? at0.y + 10 : start + 7; words += text(band, at, l.name, { size: 13, weight: 700 }); const w = wide(l.name, 13, 700) + 8; if (note.length && w + wide(note.join(", "), 12) < (at0.right || xr) - band) words += text(band + w, at, note.join(", "), { size: 12, cls: "soft" }); if (!first) { taken.push({ x: -99, X: 9999, Y: start + 10 }); start += 17; last = start; } }
    xs.forEach((x, j) => {
      const at = X[x.stage], live = isLive(x), fin = x.stage === end, hang = !m.codes && !live && !fin, twins = xs.slice(j + 1).filter((q) => q.stage === x.stage && !isLive(q)).length, w = wide(x.code, 12, 700), red = x.state === "wait" ? at + gut : 0;
      type Need = { x: number; X: number; up: number; down: number; label?: boolean }; const need: Need[] = [{ x: band, X: red || at, up: 1.6, down: 1.6 }];
      // loops go back to the last station with loops of its own, or to the last red line; without room the number stands at the code
      let count = 0; const made = x.rounds.map((k, i) => { if (!(k > 0) || i > x.stage) return null; const here = i === x.stage, right = X[i] - (here && live && !m.codes ? w / 2 + 7 : 9), before = x.rounds.slice(0, i).findLastIndex((v) => v > 0), walls = reds.map((q) => q.x).filter((c) => c < X[i]), wall = Math.max(x0 - 3, before >= 0 ? X[before] + 7 : 0, ...walls.map((c) => c + 6));
        const q = loops(right, k, m.r, right - wall, right - (i ? X[i - 1] + 6 : x0), hang); if (here && fin && tiny && ends === "codes") { more1.set(x.id, `${k}×`); return null; } if (here && !m.codes && !q.whole && !fin) { count = k; return null; } return q; });
      made.forEach((q) => q && need.push({ x: q.x, X: q.X, up: hang ? 0 : q.up, down: hang ? q.up : 0 }));
      const more = count ? `${count}×` : "", mw = more ? wide(more, 12, 500) + 5 : 0; let lx = 0;
      if (m.codes) { need.push({ x: band + 8, X: x0, up: 7, down: 7 }); if (fin) lx = at + 10; }
      else if (live) need.push({ x: at - w / 2 - mw - 7, X: at + w / 2 + 7, up: ph / 2 + (x.state === "run" ? ring : 0.2), down: ph / 2 + (x.state === "run" ? ring : 0.2) });
      else if (!fin) { lx = at + 10 + (twins % 3) * (codeW + 14); for (const c of reds.map((q) => q.x).sort((a, b) => a - b)) if (c > lx - 8 && c < lx + w + mw + 6) lx = c + 8; need.push({ x: at - 4, X: at + 7, up: dot + 0.5, down: dot + 0.5 }, { x: at + 4, X: lx, up: 1.2, down: 1.2 }, { x: lx - 2, X: lx + Math.max(w + mw, 22) + 2, up: 0, down: 0, label: true }); }
      else if (ends === "here") { lx = at + 10; need.push({ x: lx, X: lx + w + AIR + 1 + (at0.short ? 0 : wide(x.answer, 12, 700)), up: 7, down: 7 }); }
      // the code hangs under its line as little as it must
      const placeAt = (sink: number) => { let v = Number.isNaN(prev) ? start : prev + (fin ? m.done : m.pitch); for (const q of need) for (const b of taken) if (q.x < b.X && b.x < q.X) v = Math.max(v, b.Y + (q.label ? 6.4 - sink + (b.label ? 1 : 0) : q.up) + 0.4); return v; };
      const best = placeAt(6), sink = [0, 1.5, 3, 4.5, 6].find((v) => placeAt(v) <= best + 0.01) ?? 6, y = best; for (const q of need) if (q.label) q.down = 6.6 + sink;
      prev = y; rows.push(y); mine.push(y); for (const q of need) { taken.push({ x: q.x, X: q.X, Y: y + q.down, label: q.label }); last = Math.max(last, y + q.down); }
      for (let i = 0; i <= x.stage; i++) { if (!from.has(i)) from.set(i, y); to.set(i, y); }
      let b = `<path class="l" d="M${n(band + (m.codes ? codeW + 18 : 8))} ${n(y)}H${n(at)}"/>`, c = "";
      if (x.state === "run") b += `<path class="moves flows" d="M${n(x0)} ${n(y)}H${n(at - 8)}"/>`;
      made.forEach((q) => { if (q) { b += `<g transform="translate(0 ${n(y)})">${q.svg}</g>`; if (q.words) c += `<g transform="translate(0 ${n(y)})">${q.words}</g>`; } });
      if (m.codes) {
        for (let i = 0; i < x.stage; i++) b += circle(X[i], y, 2.3, "dot"); if (!fin) tracks += `<path class="track" d="M${n(at)} ${n(y)}H${n(X[end])}"/>`;
        c += word(x, band + codeW + 14, y, "end"); marks.push({ id: x.id, what: "study", x: band + 10, y: y - 8, w: Math.max(codeW + 6, 22), h: 16 });
        if (x.state === "run" && x.short) { const t = wide(x.short, 12.5) + 12, a = at + 15; if (!reds.some((q) => q.x > a - 6 && q.x < a + t + 6) && a + t < xr + 40) c += plate(a, y - 8, t, 16) + text(a + 6, y + 4.4, x.short, { size: 12.5, cls: "on" }); }
        if (!fin) c += (x.state === "run" ? circle(at, y, 9.5, "halo turns") + circle(at, y, 6, "stop") : circle(at, y, x.state === "wait" ? 6.8 : x.state === "rest" ? 4.4 : 3.4, "stop")) + (x.state === "ended" ? `<path class="end" d="M${n(at + 7)} ${n(y - 4.5)}v9"/>` : "");
      } else if (live) {
        const px = at - w / 2 - 5 - mw, pw = Math.max(w + mw + 10, 22); c += plate(px, y - ph / 2, pw, ph) + text(px + 5, y + 4.3, x.code, { size: 12, weight: 700, cls: "on" }) + (more ? text(px + 10 + w, y + 4.3, more, { size: 12, cls: "on" }) : "") + (x.state === "run" ? `<rect class="halo" x="${n(px - 2.4)}" y="${n(y - ph / 2 - ring)}" width="${n(pw + 4.8)}" height="${ph + 2 * ring}"/>` : ""); marks.push({ id: x.id, what: "study", x: px, y: y - 8, w: pw, h: 16 });
      } else if (!fin) {
        c += (lx > at + 12 ? `<path class="lead" d="M${n(at + 4)} ${n(y)}H${n(lx - 8)}L${n(lx - 2)} ${n(y + sink)}"/>` : "") + circle(at, y, x.state === "rest" ? dot : dot - 0.5, "stop") + (x.state === "ended" ? `<path class="end" d="M${n(at + 6)} ${n(y - 4)}v8"/>` : "") + word(x, lx, y + sink) + (more ? text(lx + w + 4, y + sink + 4.3, more, { size: 12 }) : ""); marks.push({ id: x.id, what: "study", x: lx - 1, y: y + sink - 8, w: Math.max(22, w + mw + 2), h: 16 });
      }
      if (fin) {
        if (ends === "here") { c += circle(at, y, 4, "stop") + (m.codes ? "" : word(x, lx, y)) + (x.answer ? text(lx + (m.codes ? 0 : w + AIR), y + 4.3, at0.short ? "" : x.answer, { size: 12, weight: 700 }) : ""); if (!m.codes) marks.push({ id: x.id, what: "study", x: lx - 1, y: y - 8, w: Math.max(22, w + 3), h: 16 }); }
        else done.push({ x, y });
      }
      if (red) reds.push({ x: red, y, from: at + (m.codes ? 8 : w / 2 + 5) });
      lines += g(x, b); stops += g(x, c);
    });
    // finished: spread to the answers on the right, or only the codes there
    const ds = done.filter((d) => xs.includes(d.x)), xE = X[end];
    if (ends === "fan") { const ys: number[] = []; ds.forEach((d) => { const y = Math.max(d.y, lastAnswer + 14.6); ys.push(y); lastAnswer = y; }); const slope = 0.5, far = 34;
      ds.forEach((d, i) => { const dy = ys[i] - d.y, a = xE + 9, t = `<path class="l" d="M${n(xE)} ${n(d.y)}H${n(a)}${dy > 0.5 ? `L${n(a + Math.min(dy * slope, far - 12))} ${n(ys[i])}` : ""}H${n(xE + far)}"/>`; lines += g(d.x, t); const w = wide(d.x.code, 12), aw = d.x.answer ? wide(d.x.answer, 12, 700) + AIR : 0; stops += g(d.x, circle(xE + far, ys[i], 3.6, "stop") + text(xE + far + 8, ys[i] + 4.3, d.x.code, { size: 12, cls: aw ? "soft" : "" }) + (aw ? text(xE + far + 8 + AIR + w, ys[i] + 4.3, d.x.answer, { size: 12, weight: 700 }) : "")); marks.push({ id: d.x.id, what: "study", x: xE + far + 7, y: ys[i] - 8, w: Math.max(22, w + aw + 2), h: 16 }); });
      if (ds.length) last = Math.max(last, lastAnswer + 4); }
    else if (ends === "codes" && ds.length) {
      const cw = codeW + 7 + (ds.some((d) => more1.has(d.x.id)) ? wide("9×", 12) + 6.4 : 0), per = Math.max(1, Math.floor(((at0.right || xr + 100) - xE - 10) / cw)); let y = 0;
      ds.forEach((d, i) => { const c = i % per; if (!c) y = i ? y + 14.6 : Math.max(ds[0].y, lastAnswer + 14.6); const px = xE + 12 + c * cw, w = wide(d.x.code, 12, 700), t = more1.get(d.x.id); lines += g(d.x, `<path class="l" d="M${n(xE)} ${n(d.y)}h3"/>`); stops += g(d.x, text(px, y + 4.3, d.x.code, { size: 12, weight: 700 }) + (t ? text(px + w + 4.2, y + 4.3, t, { size: 12 }) : "")); marks.push({ id: d.x.id, what: "study", x: px - 1, y: y - 8, w: Math.max(22, w + 3 + (t ? wide(t, 12) + 3.2 : 0)), h: 16 }); });
      lastAnswer = y; last = Math.max(last, y + 5); }
    // the name of the lab, and a brace over its lines
    const ny = mine[0] ?? start, nl = mine[mine.length - 1] ?? start; from.forEach((a, i) => caps.push({ i, a, b: to.get(i)! })); let floor = last;
    if (!nameTop) { const name = wrap(l.name, band - 16, 13, 700); name.forEach((t, i) => (words += text(0, ny + 4.5 + i * 14, t, { size: 13, weight: 700 }))); let ly = ny + 4.5 + name.length * 14; floor = Math.max(floor, ly - 14 + 7 - m.gap);
      for (const t of note) for (const q of wrap(t, band - 16, 12)) { if (!m.codes && ly + 6 > last + m.gap) break; words += text(0, ly, q, { size: 12, cls: "soft" }); floor = Math.max(floor, ly + (m.codes ? 10 : 7) - m.gap); ly += 13; }
      if (mine.length > 1) words += `<path class="brace" d="M${n(band - 4)} ${n(ny - 4)}h-4V${n(nl + 4)}h4"/>`; }
    if (!mine.length) { tracks += `<path class="track" d="M${n(band + 8)} ${n(ny)}H${n(X[end])}"/>`; floor = Math.max(floor, ny + 4); }
    low = floor;
  }
  const yEnd = rows.length ? Math.max(...rows) : low;
  if (m.codes) for (const x of X) back += `<rect class="cap" x="${n(x - 5)}" y="${n(yCaps - 9)}" width="10" height="${n(yEnd - yCaps + 18)}" rx="5"/>`;
  else { for (const x of X) back += `<path class="track" d="M${n(x)} ${n(yN + 1)}V${n(yCaps)}"/>`; for (const c of caps) back += `<rect class="cap" x="${n(X[c.i] - 4.5)}" y="${n(c.a - 4)}" width="9" height="${n(c.b - c.a + 8)}" rx="4.5"/>`; }
  const channel = low + (reds.length ? (tiny ? 5 : 8) : 0);
  return { back: back + tracks, lines, stops, words, marks, bottom: channel + (reds.length ? 5 : 0), done, reds, channel, X, rows, bad };
}
