// The metro map. Labs with the same stages share their stations; every study is a line of its own, from the runner to where it is.
// Two arrangements: with room, finished lines bend down to a list of answers and small networks stand under the large one; when it gets
// full, codes move to the stops, answers to the right edge, and small networks side by side. The first look that fits is taken.
import { headline, longest, n, plural, text, wide, wrap, type Draw, type Mark, type State, type Study } from "../kit.ts";
import { network, type Laid, type Look } from "./net.ts";
import { AIR, circle, line, man, nets, says, signW, tasks, waits } from "./parts.ts";
import { phone } from "./phone.ts";

type Out = { h: number; svg: string; marks: Mark[] };
const ROOMY: (Look & { notes: number })[] = [[24, 26, 0, 4.6], [19, 18, 0, 4.4], [15, 12, 0, 4.2], [14, 10, 0, 4], [14, 6, 0, 4], [14, 8, 1, 4], [14, 5, 1, 3.8], [14, 5, 2, 3.8]].map(([pitch, gap, notes, r]) => ({ codes: true, pitch, done: pitch, gap, notes, r }));
const FULL: Look[] = [[9, 6.5, 10, 3], [7.5, 5.5, 8, 2.8], [7, 4.4, 6, 2.6], [6.4, 3.2, 4, 2.5], [6, 2.6, 3, 2.4], [4.6, 2.6, 2.4, 2.2], [4, 2.4, 1, 2.1], [3.7, 2.2, 0, 2]].map(([pitch, done, gap, r]) => ({ codes: false, pitch, done, gap, r }));

// ---------- the way to you ----------
function reds() {
  let under = "", over = "";
  const go = (d: string, k: number) => { const w = Math.min(8, 2.7 + (k - 1) * 0.6); under += `<path class="under" stroke-width="${n(w + 4)}" d="${d}"/>`; over += `<path class="reds" stroke-width="${n(w)}" d="${d}"/>`; };
  // down behind the stations, along the channel under the network, to the place x = goal. More of them make it broader
  const feed = (L: Laid, goal: number) => {
    const at = new Map<number, Laid["reds"]>(); for (const r of L.reds) at.set(r.x, [...(at.get(r.x) || []), r]); const cols = [...at].sort((a, b) => a[0] - b[0]);
    for (const [x, rs] of cols) { rs.sort((a, b) => a.y - b.y); rs.forEach((r, i) => { const last = i === rs.length - 1; go(`M${n(r.from)} ${n(r.y)}H${n(x - 4)}Q${n(x)} ${n(r.y)} ${n(x)} ${n(r.y + 4)}V${n(!last ? rs[i + 1].y + 4 : x === goal ? L.channel : L.channel - 6)}${last && x !== goal ? `Q${n(x)} ${n(L.channel)} ${n(x + (x < goal ? 6 : -6))} ${n(L.channel)}` : ""}`, i + 1); }); }
    for (const [xs, s] of [[cols.filter(([x]) => x < goal), 1], [cols.filter(([x]) => x >= goal).reverse(), -1]] as const) { let k = 0; xs.forEach(([x, rs], i) => { k += rs.length; if (x !== goal || xs[i + 1]) go(`M${n(x + 5 * s)} ${n(L.channel)}H${n(xs[i + 1] ? xs[i + 1][0] + 5 * s : goal)}`, k); }); }
  };
  return { go, feed, svg: () => (over ? `<g>${under}</g><g class="need">${over}</g>` : "") };
}
const you = (x: number, y: number, R: number, need: boolean) => `<g class="${need ? "need" : ""}">${circle(x, y, R, "you")}${circle(x, y, R - 4.5, "you2")}${man(x, y + 1, R * 0.72)}${text(x, y + R * 0.52, "You", { size: R > 30 ? 16 : 14, weight: 700, anchor: "middle", cls: "name" })}</g>`;
const band = (s: State, x: number, L: Laid | null, bottom: number, up = 11) => (L ? `<rect class="${s.stopped ? "off" : "band"}" x="${n(x)}" y="${n((L.rows[0] ?? bottom) - up)}" width="8" height="${n(bottom - (L.rows[0] ?? bottom) + 11 + up)}"/>` : "");
const head = (s: State, size: number) => { const h = headline(s); return line(0, 17, [[h.waits, s.waiting.length ? "waits" : ""], [". ", ""], [h.runs, s.running.length && !s.stopped ? "runs" : ""], [".", ""]], size); };
const listed = (s: State): Study[] => { const by = new Map(s.labs.flatMap((l) => l.studies).map((x) => [x.id, x])); return s.waiting.map((i) => by.get(i)).filter((x) => x !== undefined); };
const nameWidth = (s: State) => Math.max(96, Math.min(136, 18 + longest(s.labs.flatMap((l) => wrap(l.name, 118, 13, 700)), 13, 700)));
const layers = (ls: (Laid | null)[], red: string) => { const f = (k: "back" | "lines" | "stops" | "words") => ls.map((l) => l?.[k] || "").join(""); return f("back") + f("lines") + red + f("stops") + f("words"); };
const width = (x: Study) => wide(x.code, 12) + (x.answer ? AIR + wide(x.answer, 12.5, 700) : 0);

// ---------- with room ----------
function roomy(s: State, W: number, H: number, m: (typeof ROOMY)[number]): Out {
  const marks: Mark[] = [], [big, ...small] = nets(s), sub = m.notes < 2 || !big, xBand = nameWidth(s), many = s.waiting.length > 0; let svg = head(s, 19);
  if (sub) svg += text(0, 38, big ? "Every line is a study. Every loop is one time sent back." : "No lab yet. The first one gets its lines here.", { size: 12.5, cls: "soft" });
  const top = sub ? 52 : 30, fin = big ? big.labs.flatMap((l) => l.studies).filter((x) => x.stage === big.stages.length - 1) : [], step = 7, A = big ? network(big, m, { y: top, band: xBand, xr: W - (fin.length ? fin.length * step + 34 : 48), ends: "bend" }) : null, under = A ? A.bottom + 14 : top + 20; if (A) marks.push(...A.marks);
  // answers: the innermost line ends highest
  const down = [...(A?.done || [])], xList = W - 3 - Math.max(0, fin.length - 1) * step - 17, pitch = m.notes < 2 ? 16 : 14.4, answer = (x: Study, y: number) => { marks.push({ id: x.id, what: "study", x: xList - 10 - Math.max(width(x), 22), y: y - 8, w: Math.max(width(x), 22) + 2, h: 16 }); const w = x.answer ? wide(x.answer, 12.5, 700) + AIR : 0; return circle(xList, y, 4, "stop") + text(xList - 9 - w, y + 4.3, x.code, { size: 12, anchor: "end", cls: w ? "soft" : "" }) + (w ? text(xList - 9, y + 4.4, x.answer, { size: 12.5, weight: 700, anchor: "end" }) : ""); };
  let y = under + 4, ans = ""; [...down].reverse().forEach(({ x, y: from }, i) => { const v = W - 3 - (down.length - 1 - i) * step; ans += `<g data-for="${x.id}" class="${says(x)}"><path class="l" d="M${n(A!.X[A!.X.length - 1])} ${n(from)}H${n(v - 20)}L${n(v)} ${n(from + 20)}V${n(y - 7)}Q${n(v)} ${n(y)} ${n(v - 7)} ${n(y)}H${n(xList)}"/>${answer(x, y)}</g>`; y += pitch; });
  let ansW = Math.max(0, ...down.map((d) => width(d.x))); if (s.outside.length) { y += 6; ans += text(xList - 9, y + 2, "Made outside the factory", { size: 12, anchor: "end", cls: "soft" }); ansW = Math.max(ansW, wide("Made outside the factory", 12), ...s.outside.map(width)); y += 17; for (const x of s.outside) { ans += `<g data-for="${x.id}" class="done">${answer(x, y)}</g>`; y += pitch; } }
  const xAns = xList - ansW - 24, xMid = small.length ? Math.min(xAns - (m.notes === 2 ? 172 : 206), W * 0.5) : Math.min(xAns - 230, W * 0.36), laid: Laid[] = []; let ys = under;
  for (const q of small) { const last = q.labs.flatMap((l) => l.studies.filter((x) => x.stage === q.stages.length - 1)), L = network(q, m, { y: ys, band: xBand, xr: xMid - 18 - Math.max(30, last.length ? 14 + longest(last.map((x) => x.answer), 12, 700) : 0), ends: "here" }); laid.push(L); marks.push(...L.marks); ys = L.bottom + 14; } if (laid.length) ys += 6;
  if (big) svg += band(s, xBand, A, Math.max(...(A?.rows || []), ...laid.flatMap((l) => l.rows), under - 30));
  const t = tasks(0, ys, s, Math.max(xBand + 150, 190), true), u = ys + t.h <= H ? t : tasks(0, ys, s, 0, false); svg += u.svg; const foot = ys + u.h;
  const R = m.notes === 2 ? 27 : 33, xWish = xMid + R + 8, xYou = A?.reds.map((r) => r.x).find((x) => x >= xWish - 4 && x < xWish + 40) ?? xWish, yYou = under + R + (A?.reds.length ? 8 : 0), red = reds(), bus = xMid - 6, low = laid.filter((l) => l.reds.length);
  if (A?.reds.length) { red.feed(A, xYou); red.go(`M${n(xYou)} ${n(A.channel)}V${n(yYou)}`, A.reds.length); }
  let k = 0; low.forEach((l) => red.feed(l, bus)); [...low].reverse().forEach((l, i, xs) => { k += l.reds.length; red.go(`M${n(bus)} ${n(l.channel)}V${n(Math.max(yYou, xs[i + 1]?.channel ?? 0))}`, k); }); if (k) red.go(`M${n(bus)} ${n(yYou)}H${n(xYou)}`, k);
  const beside = m.notes === 2, xn = beside ? xYou + R + 12 : xMid + 8, N = waits(listed(s), s, m.notes, xn, beside ? under + 4 : yYou + R + 12, xAns - xn + 14); marks.push(...N.marks);
  if (!big) svg += `<rect class="${s.stopped ? "off" : "band"}" x="196" y="${n(yYou - 30)}" width="8" height="60"/><path class="tick" d="M204 ${n(yYou)}H${n(xYou - R)}"/>`;   // the runner is there, and the way to you is free
  if (!many) svg += wrap(s.labs.length ? "Nothing to decide" : "Your place", Math.max(60, xAns - xYou - R - 10), 13).map((q, i) => text(xYou + R + 10, yYou + 4 + i * 15, q, { size: 13, cls: "soft" })).join("");
  return { h: Math.max(foot, yYou + R + 4, N.h, y) + 2 + (small.length && xMid < xBand + 250 ? 999 : 0), svg: svg + layers([A, ...laid], red.svg()) + ans + you(xYou, yYou, R, many) + N.svg, marks };
}

// ---------- full ----------
function full(s: State, W: number, _H: number, m: Look, ends: "fan" | "codes", cols: number, share: number): Out {
  const marks: Mark[] = [], [big, ...small] = nets(s), xBand = nameWidth(s), many = s.waiting.length > 0, last = big.labs.flatMap((l) => l.studies).filter((x) => x.stage === big.stages.length - 1);
  let svg = head(s, 19); const q = `${plural(s.queue.ready, "task")} can start, ${s.queue.held.toLocaleString("en-US")} held`; if (wide(q, 12) + 420 < W) svg += text(W, 16, q, { size: 12, anchor: "end", cls: "soft" });
  const right = last.length ? (ends === "fan" ? 44 + Math.max(...last.map((x) => wide(x.code, 12) + (x.answer ? AIR + wide(x.answer, 12, 700) : 0))) : (m.pitch < 5 ? 2 : Math.min(3, Math.max(2, Math.ceil(last.length / 9)))) * (longest(last.map((x) => x.code), 12, 700) + (m.pitch < 5 ? 28 : 7)) + 12) : 40;
  const A = network(big, m, { y: m.pitch < 5 ? 25 : 30, band: xBand, xr: W - right, ends, right: W }), under = A.bottom + (m.pitch < 5 ? 4 : 9); marks.push(...A.marks); svg += band(s, xBand, A, Math.max(...A.rows));
  const list = listed(s), pw = signW(list, s.now), forYou = !many ? 150 : cols === 1 ? Math.max(160, pw + 67) : Math.max(205, 2 * pw + 8), wide1 = W - forYou - 14, k = small.length > 1 ? 2 : 1, cw = small.length ? Math.min((wide1 - (k - 1) * 22) / k, 420) : 0, ys = Array.from({ length: k }, () => under), laid: { L: Laid; c: number }[] = [];
  const all2 = k * cw, w0 = k === 2 ? Math.min(all2 * share, 460) : cw; for (const net of small) { const c = ys.indexOf(Math.min(...ys)), x = c * (w0 + 22), cw = c ? all2 - w0 : w0, fin = net.labs.flatMap((l) => l.studies.filter((v) => v.stage === net.stages.length - 1)), L = network(net, m, { y: ys[c], band: x, xr: x + cw - 16 - Math.max(24, fin.length ? 14 + Math.max(...fin.map((v) => wide(v.code, 12, 700) + (v.answer && ends !== "codes" ? AIR + wide(v.answer, 12, 700) : 0))) : 0), ends: "here", nameTop: true, right: x + cw, short: ends === "codes" }); laid.push({ L, c }); marks.push(...L.marks); svg += band(s, x, L, Math.max(...L.rows, ys[c]), 7); ys[c] = L.bottom + 8; }
  // you, at the right end of the channel
  const R = 26, x1 = W - forYou, xYou = x1 + R + 2, yYou = under + R + 5, red = reds(); if (A.reds.length) { red.feed(A, xYou); red.go(`M${n(xYou)} ${n(A.channel)}V${n(yYou)}`, A.reds.length); }
  // the channels of the small networks run together under them and come up to you
  const low = laid.filter((l) => l.L.reds.length), floor = Math.max(0, ...low.map((l) => l.L.channel)), bus = x1 - 9; low.forEach(({ L }) => { L.channel = floor; }); const all = low.flatMap((l) => l.L.reds);
  if (all.length) { red.feed({ ...low[0].L, reds: all, channel: floor }, bus); red.go(`M${n(bus)} ${n(floor)}V${n(yYou)}`, all.length); red.go(`M${n(bus - 1)} ${n(yYou)}H${n(xYou)}`, all.length); }
  const N = waits(list, s, 2, cols === 1 ? xYou + R + 12 : x1, cols === 1 ? under + 2 : yYou + R + 8, cols === 1 ? pw + 1 : forYou); marks.push(...N.marks); let h = (laid.some((l) => l.L.bad) ? 60 : 0) + Math.max(...ys, floor + 4, yYou + R + 3, N.h);
  if (!many) svg += text(xYou + R + 8, yYou + 4, "Nothing", { size: 12.5, cls: "soft" }) + text(xYou + R + 8, yYou + 19, "to decide", { size: 12.5, cls: "soft" });
  // made by hand, outside the factory: one row, where it is free
  let extra = ""; const h0 = Math.max(N.h, yYou + R + 3) + 16 * (s.outside.length + 1); if (s.outside.length && h0 <= h + 1 && forYou > 158) { let y = Math.max(N.h, yYou + R + 3) + 15; extra += text(W, y, "Made outside the factory", { size: 12, anchor: "end", cls: "soft" }); for (const v of s.outside) { y += 15; const w = width(v); extra += `<g data-for="${v.id}" class="done">${text(W - (v.answer ? wide(v.answer, 12, 700) + AIR : 0), y, v.code, { size: 12, anchor: "end", cls: "soft" })}${v.answer ? text(W, y, v.answer, { size: 12, weight: 700, anchor: "end" }) : ""}</g>`; marks.push({ id: v.id, what: "study", x: W - Math.max(w, 22), y: y - 12.3, w: Math.max(w, 22), h: 16 }); } h = Math.max(h, y + 4); }
  else if (s.outside.length) { const lead = "Made outside the factory: ", hs = headline(s), a0 = wide(`${hs.waits}. ${hs.runs}.`, 19, 700) + 28, up = m.pitch < 5 && a0 + wide(lead, 12) + s.outside.reduce((a, v) => a + width(v) + 20, 0) < W - wide(q, 12) - 14, a = up ? a0 : 0, y = up ? 11.7 : h + 9; let x = a + wide(lead, 12) + 6; extra += text(a, y + 4.3, lead.trim(), { size: 12, cls: "soft" }); for (const v of s.outside) { const w = width(v); extra += `<g data-for="${v.id}" class="done">${text(x, y + 4.3, v.code, { size: 12, cls: "soft" })}${v.answer ? text(x + wide(v.code, 12) + AIR, y + 4.3, v.answer, { size: 12, weight: 700 }) : ""}</g>`; marks.push({ id: v.id, what: "study", x: x - 1, y: y - 8, w: Math.max(w + 2, 22), h: 16 }); x += w + 20; } h = Math.max(h, y + 8); }
  return { h: h + 1, svg: svg + layers([A, ...laid.map((l) => l.L)], red.svg()) + you(xYou, yYou, R, many) + N.svg + extra, marks };
}

const draw: Draw = (s, z) => {
  const h = headline(s), label = `Metro map of the factory. ${h.waits}. ${h.runs}. ${plural(s.labs.length, "lab")}, ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "study", "studies")}.`;
  if (z.phone) return { ...phone(s, z.w), label };
  const k = z.name === "large" ? 1.3 : 1, W = z.w / k, H = z.h / k; let best: Out | null = null; const tryIt = (p: Out) => { if (!best || p.h < best.h) best = p; return p.h <= H; };
  if (!ROOMY.some((m) => tryIt(roomy(s, W, H, m))) && s.labs.length) (["fan", "codes"] as const).some((e) => FULL.some((m) => [1, 2].some((c) => (m.pitch < 5 ? [0.5, 0.55, 0.6, 0.64] : [0.5]).some((share) => tryIt(full(s, W, H, m, e, c, share))))));
  const o = best! as Out; if (k === 1) return { ...o, label };
  return { h: o.h * k, label, svg: `<g transform="scale(${k})">${o.svg}</g>`, marks: o.marks.map((q) => ({ ...q, x: q.x * k, y: q.y * k + 1.2, w: q.w * k, h: q.h * k - 2.4 })) };
};
export default draw;
