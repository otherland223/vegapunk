// One wing of the station: two rows of rooms along a corridor. The first room lies at the hub, the way goes out in the upper row and back in the lower one.
import { longest, n, text, wide, wrap, type Lab, type Mark, type Sign, type Study, type Weight } from "../kit.ts";
import { again, line, live, oval, path, plate, range, rect, sum, tagW, title } from "./pen.ts";

type Option = { w: number; score: number; lines: string[]; cols: number; words: boolean };
type Room = { i: number; u: number; w: number; o: Option };   // u: its distance from the hub side of the wing
export type Wing = { w: number; h: number; room: number; hall: number; head: number; pad: number; rows: Room[][]; score: number };
export type Way = { s: Study; x: number; y: number; lane: number };
export const FACE = 9, said = (q: Study) => (q.state === "done" ? q.answer : q.short);

function options(lab: Lab, i: number, h: number, th: number, PAD: number): Option[] {
  const xs = lab.studies.filter((q) => q.stage === i), hot = xs.some(live), end = i === lab.stages.length - 1, weight: Weight = hot || end ? 700 : 500, name = lab.stages[i].name, word = longest(name.split(/\s+/), 12, weight), tw = Math.max(0, ...xs.map(tagW)), man = xs.some((q) => q.state === "run") ? 18 : 0, out: Option[] = [];
  const tags = (lines: number) => { const rows = Math.floor((h - lines * 13 - (lines ? 6 : 4)) / (th + 3)); return xs.length ? (rows ? Math.ceil(xs.length / rows) : 0) : -1; };
  for (const lines of [[name], wrap(name, (word + wide(name, 12, weight)) / 2 + 2, 12, weight), wrap(name, word + 1, 12, weight)]) { const cols = tags(lines.length); if (!cols || lines.length * 13 + 4 > h) continue; const w = longest(lines, 12, weight) + (PAD > 2 ? 12 : 7), need = cols > 0 ? cols * (tw + 4) + PAD * 2 - 4 + man : 0, score = 100 + (xs.length ? 30 : 0) + (end ? 20 : 0) - lines.length * 3;
    const count = xs.length === 1 && again(xs[0]) ? wide(again(xs[0]), 12) + 9.5 : 0; out.push({ w: Math.max(w, need), score, lines, cols: Math.max(0, cols), words: false }); if (count > Math.max(w, need)) out.push({ w: count, score: score + (hot ? 20 : 6), lines, cols, words: false }); if (cols === 1 && xs.some(said)) out.push({ w: Math.max(w, need + 8 + longest(xs.flatMap((q) => [said(q), again(q)]), 12, 600)), score: score + (hot ? 24 : end ? 45 : 10), lines, cols, words: true }); }
  if (!hot) { const cols = tags(0); if (cols) out.push({ w: cols > 0 ? cols * (tw + 4) + PAD * 2 - 4 : PAD > 2 ? 13 : 9, score: 0, lines: [], cols: Math.max(0, cols), words: false }); }
  return out.sort((a, b) => b.score - a.score || a.w - b.w);
}
function choose(all: Option[][], W: number): { pick: Option[]; score: number } | null {   // the best choice for one row of rooms
  if (all.some((o) => !o.length) || sum(all.map((o) => Math.min(...o.map((v) => v.w)))) > W) return null; const pick = all.map((o) => o[0]); let over = sum(pick.map((p) => p.w)) - W;
  while (over > 0.01) { let best: { i: number; o: Option; cost: number } | null = null; all.forEach((os, i) => os.forEach((o) => { const gain = pick[i].w - o.w; if (gain < 0.5) return; const cost = Math.max(0, pick[i].score - o.score) / Math.min(gain, over + 6); if (!best || cost < best.cost) best = { i, o, cost }; })); if (!best) return null; const b = best as { i: number; o: Option }; over -= pick[b.i].w - b.o.w; pick[b.i] = b.o; }
  return { pick, score: sum(pick.map((p) => p.score)) };
}
export function wing(lab: Lab, w: number, h: number, th: number, pad = 5): Wing | null {
  const N = lab.stages.length, waits = lab.studies.filter((q) => q.state === "wait").length, hall = Math.max(14, 9 + waits * 4.5), head = wrap(title(lab), w - 4, 14, 700).length * 17 + 3, rows = N > 1 ? 2 : 1, room = (h - head - hall - FACE) / rows; if (room < th + 5) return null;
  const all = range(N).map((i) => options(lab, i, room, th, pad)); let best: Wing | null = null;
  for (let a = rows > 1 ? 1 : N; a <= (rows > 1 ? N - 1 : N); a++) { const parts = [range(a), range(N - a).map((i) => N - 1 - i)].filter((v) => v.length), got = parts.map((p) => choose(p.map((i) => all[i]), w)); if (got.some((g) => !g)) continue; const score = sum(got.map((g) => g!.score)) / N - Math.abs(a - N / 2) * 1.5; if (best && score <= best.score) continue;
    best = { w, h, room, hall, head, pad, score, rows: got.map((g, r) => { const slack = w - sum(g!.pick.map((o) => o.w)), weight = g!.pick.map((o) => (o.lines.length ? 1 : 0.15) + (o.cols ? 0.3 : 0)), W = sum(weight); let u = 0; return g!.pick.map((o, j) => { const v = o.w + (slack * weight[j]) / W, q = { i: parts[r][j], u, w: v, o }; u += v; return q; }); }) }; }
  return best || (pad > 2 ? wing(lab, w, h, th, 2) : null);
}
export const agent = (x: number, y: number, k: number) => { const X = (v: number) => n(x + v * k), Y = (v: number) => n(y + v * k); return `<g class="beats">${path("man", `M${X(-11)} ${Y(1)}C${X(-14)} ${Y(-6)} ${X(-10)} ${Y(-11)} ${X(-7)} ${Y(-12)}L${X(-5)} ${Y(-9)}L${X(-7)} ${Y(-3)}ZM${X(11)} ${Y(1)}C${X(14)} ${Y(-6)} ${X(10)} ${Y(-11)} ${X(7)} ${Y(-12)}L${X(5)} ${Y(-9)}L${X(7)} ${Y(-3)}Z`)}${oval("man", x, y, 12 * k, 5.5 * k)}${oval("man", x, y - k, 5 * k)}</g>`; };   // an agent at work, from above

// ---------- furniture in plan: about 46 wide and 26 deep at k = 1, its middle at x, y ----------
export function furniture(sign: Sign, x: number, y: number, k: number, free: number): string {
  const R = (a: number, b: number, w: number, h: number) => `<rect x="${n(x + a * k)}" y="${n(y + b * k)}" width="${n(w * k)}" height="${n(h * k)}"/>`, O = (a: number, b: number, r: number) => `<circle cx="${n(x + a * k)}" cy="${n(y + b * k)}" r="${n(r * k)}"/>`, L = (...p: number[]) => `<path d="M${p.map((v, i) => n(i % 2 ? y + v * k : x + v * k)).join(" ")}"/>`;
  const each = (m: number, f: (i: number) => string) => range(m).map(f).join(""), row = (w: number, most: number) => Math.max(1, Math.min(most, Math.floor(free / (w * k)))), mid = (i: number, m: number, w: number) => (i - (m - 1) / 2) * w;
  const g: Record<string, () => string> = {
    desk: () => R(-21, -11, 42, 14) + R(-7, -8, 12, 8) + L(11, -8, 16, -3) + O(0, 9, 4.5),
    shelf: () => { const m = row(50, 3); return each(m, (j) => R(-23 + mid(j, m, 50), -11, 46, 8) + each(11, (i) => L(-19 + i * 3.8 + mid(j, m, 50), -11, -19 + i * 3.8 + mid(j, m, 50), -3)) + R(-23 + mid(j, m, 50), 3, 46, 8) + each(11, (i) => ((i * 3) % 5 ? L(-19 + i * 3.8 + mid(j, m, 50), 3, -19 + i * 3.8 + mid(j, m, 50), 11) : ""))); },
    cabinets: () => { const m = row(14, 8); return each(m, (i) => R(mid(i, m, 14) - 6, -9, 12, 15) + L(mid(i, m, 14) - 3, 3, mid(i, m, 14) + 3, 3)); },
    board: () => R(-22, -11, 44, 20) + L(-16, 4, -6, -6, 2, 2, 15, -7) + L(-22, 12, 22, 12),
    door: () => R(-13, -11, 26, 22) + O(0, 0, 7) + O(0, 0, 2) + L(0, -7, 0, 7) + L(-7, 0, 7, 0),
    screen: () => { const m = row(24, 6); return each(m, (i) => R(mid(i, m, 24) - 10.5, -10, 21, 11) + L(mid(i, m, 24) - 6, -7, mid(i, m, 24) + 6, -7) + O(mid(i, m, 24), 7, 3.6)); },
    cards: () => R(-23, -11, 46, 22) + each(8, (i) => R(-19 + (i % 4) * 10, -8 + Math.floor(i / 4) * 9.5, 7.5, 6)),
    scales: () => L(-14, 0, 14, 0) + O(-15, 0, 8) + O(15, 0, 8) + R(-3, -4, 6, 8),
    typewriter: () => R(-21, -11, 42, 14) + R(-9, -9, 18, 6) + R(-6, -3, 12, 4) + O(0, 9, 4.5),
    table: () => `<ellipse cx="${n(x)}" cy="${n(y)}" rx="${n(13 * k)}" ry="${n(7 * k)}"/>` + O(-19, 0, 3.6) + O(19, 0, 3.6) + O(-7, -11, 3.4) + O(7, -11, 3.4) + O(-7, 11, 3.4) + O(7, 11, 3.4),
    flask: () => { const m = row(15, 9); return R(-m * 7.5, -8, m * 15, 15) + each(m, (i) => O(mid(i, m, 15), -0.5, 4.6) + O(mid(i, m, 15), -0.5, 1.6)); },
    racks: () => { const m = row(15, 9); return each(m, (i) => R(mid(i, m, 15) - 6, -11, 12, 22) + each(4, (j) => L(mid(i, m, 15) - 4, -7 + j * 5, mid(i, m, 15) + 4, -7 + j * 5))); },
    paper: () => R(-22, -11, 44, 20) + each(3, (i) => R(-18 + i * 13, -8, 9, 12) + L(-16 + i * 13, -4, -11 + i * 13, -4) + L(-16 + i * 13, -1, -11 + i * 13, -1)),
    tubes: () => R(-22, -8, 44, 15) + each(12, (i) => O(-17 + (i % 6) * 6.8, -4 + Math.floor(i / 6) * 7, 2.2)),
    crane: () => R(-22, -11, 44, 22) + L(-22, -7, 22, -7) + L(-22, 7, 22, 7) + R(-6, -7, 12, 14) + L(-6, -7, 6, 7) + L(6, -7, -6, 7),
    "open door": () => L(-14, 10, 14, 10) + L(-14, 10, -14, -12) + `<path d="M${n(x - 14 * k)} ${n(y - 12 * k)}A${n(22 * k)} ${n(22 * k)} 0 0 1 ${n(x + 8 * k)} ${n(y + 10 * k)}"/>` + L(17, -4, 17, 6) + L(14, -1, 17, -5, 20, -1),
    "": () => R(-16, -8, 32, 15) + O(-8, 11, 3) + O(8, 11, 3) };
  return `<g class="kit">${(g[sign] || g[""])()}</g>`;
}

// ---------- a wing, drawn: hub is the side where the hub lies ----------
export function wingAt(lab: Lab, v: Wing, left: boolean, x: number, y: number, th: number, marks: Mark[]): { back: string; front: string; ways: Way[]; hallY: number } {
  const { w, room, hall, head, pad: PAD } = v, y0 = y + head, X = (u: number, bw: number) => (left ? x + w - u - bw : x + u), N = lab.stages.length, deep = room * v.rows.length + hall, hallY = y0 + room, ways: Way[] = [];   // left: the wing lies left of the hub
  let back = path("face", `M${n(x)} ${n(y0 + deep)}H${n(x + w)}L${n(x + w - 7)} ${n(y0 + deep + FACE)}H${n(x + 7)}Z`) + path("rib", range(w / 16).map((i) => `M${n(x + 12 + i * 16)} ${n(y0 + deep)}v${FACE}`).join("")) + rect("floor", x, y0, w, deep), front = "", walls = "", tints = "";
  wrap(title(lab), w - 4, 14, 700).forEach((t, j) => { const tw = wide(t, 14, 700), tx = left ? x : x + w - tw - 2; back = rect("patch", tx - 4, y + j * 17 - 1, tw + 8, 18) + back; front += text(tx, y + 13 + j * 17, t, { size: 14, weight: 700 }); });
  v.rows.forEach((row, r) => { const ry = r ? hallY + hall : y0, gate = r ? hallY + hall : hallY; for (const q of row) { const rx = X(q.u, q.w), xs = [...lab.studies.filter((s) => s.stage === q.i)].sort((a, b) => Number(b.state === "wait") - Number(a.state === "wait") || Number(live(b)) - Number(live(a))), hot = xs.find((s) => s.state === "wait") || xs.find(live), end = q.i === N - 1, weight: Weight = hot || end ? 700 : 500, nh = q.o.lines.length * 13;
    if (hot) tints += rect(hot.state === "wait" ? "asks" : "works", rx, ry, q.w, room);
    // names stand at the outer wall, the studies near the door
    const nameY = r ? ry + room - nh - 3 : ry + 2; q.o.lines.forEach((t, j) => { front += text(rx + q.w / 2, nameY + 11 + j * 13, t, { size: 12, weight, anchor: "middle", cls: weight === 700 ? "" : "soft" }); });
    const a = r ? ry + 3 : ry + nh + (nh ? 4 : 2), b = r ? ry + room - nh - (nh ? 4 : 2) : ry + room - 3, doors: number[] = []; let taken = 0;
    if (xs.length) { const back1 = xs.length === 1 && !!again(xs[0]) && wide(again(xs[0]), 12) < q.w - 9, tw = Math.max(...xs.map(tagW)), rows = Math.max(1, Math.floor((b - a + 3.01) / (th + 3))), man = xs.some((s) => s.state === "run") ? 18 : 0, cols = q.o.words ? 1 : Math.max(Math.ceil(xs.length / rows), Math.min(xs.length, Math.floor((q.w - PAD * 2 + 4 - man * 2) / (tw + 4)), 6)), used = q.o.words ? tw + 8 + longest(xs.flatMap((s) => [said(s), again(s)]), 12, 600) + man : cols * (tw + 4) - 4 + man, x0 = rx + (q.w - used) / 2 + man; taken = (Math.ceil(xs.length / cols)) * (th + 3) + 2;
      const block = Math.ceil(xs.length / cols) * (th + 3) - 3, off = Math.min(12, Math.max(0, (b - a - block) / 2), back1 && !q.o.words ? Math.max(0, b - a - block - 17.5) : 99);
      xs.forEach((s, j) => { const col = j % cols, k = Math.floor(j / cols), tx = x0 + col * (tw + 4), ty = r ? a + off + k * (th + 3) : b - off - th - k * (th + 3), t = said(s), g = again(s); let extra = "";
        if (s.state === "run" && !col) extra = agent(tx - 9, ty + th / 2 + 1, 0.62); front += plate(s, tx, ty, tw, th, marks, extra);
        if (q.o.words) { const two = !!t && !!g && xs.length === 1 && b - a > 30, c = s.state === "wait" ? "red" : s.state === "run" ? "blue" : s.state === "done" ? "" : "soft", yy = ty + th / 2 + 4.3; if (t) front += text(tx + tw + 7, yy - (two ? (r ? 0 : 13) : 0), t, { size: 12, weight: 600, cls: c }); if (two || (!t && g)) front += text(tx + tw + 7, yy + (two && r ? 13 : 0), g, { size: 12, cls: "soft" }); }
        else if (back1 && b - a > th + 17 + off) front += text(Math.max(rx + 4 + wide(g, 12) / 2, Math.min(rx + q.w - 5 - wide(g, 12) / 2, tx + tw / 2)), r ? ty + th + 13 : ty - 5, g, { size: 12, anchor: "middle", cls: "soft" });
        if (s.state === "wait") { const lx = tx + tw / 2 + (k ? (k % 2 ? 7 : -7) * Math.ceil(k / 2) : 0); ways.push({ s, x: lx, y: r ? ty + 1 : ty + th - 1, lane: r }); doors.push(lx); } }); if (back1) taken += 16; taken += off; }
    // furniture at the outer side of what is free
    const fh = b - a - taken, sign = lab.stages[q.i].sign; if (fh > 15 && q.w > 26 && sign !== "rest") { const k = Math.min(1.35, (fh - 3) / 26, (q.w - 9) / 46); if (k > 0.5) back += furniture(sign, rx + q.w / 2, r ? b - fh / 2 + 1 : a + fh / 2 - 1, k, q.w - 10); } else if (end && !xs.length && q.w > 66 && fh > 15) front += text(rx + q.w / 2, (a + b) / 2 + 4, "nothing yet", { size: 12, cls: "soft", anchor: "middle" });
    // walls, with a door to the corridor
    if (q.u + q.w < w - 1) { const wx = left ? rx : rx + q.w; walls += line("wall", wx, ry, wx, ry + room); } if (!doors.length) doors.push(rx + q.w / 2); let at = rx; const gaps = doors.sort((p, z) => p - z), half = Math.min(6, q.w / 4); for (const d of gaps) { if (d - half > at) walls += line("wall", at, gate, d - half, gate); at = d + half; } if (rx + q.w > at) walls += line("wall", at, gate, rx + q.w, gate); } });
  if (v.rows.length < 2) walls += line("wall", x, hallY, x, hallY + hall);
  // lanes in the corridor: from the upper rooms the nearest to the hub lies highest, from the lower rooms it lies lowest
  const near = (p: Way) => (left ? -p.x : p.x), order = [...ways.filter((p) => !p.lane).sort((p, q) => near(p) - near(q)), ...ways.filter((p) => p.lane).sort((p, q) => near(q) - near(p))]; order.forEach((p, i) => { p.lane = hallY + hall / 2 + (i - (order.length - 1) / 2) * 4.5; });
  return { back: back + tints + walls + rect("open", left ? x + w - 1.5 : x - 1.5, hallY + 1, 3, hall - 2), front, ways: order, hallY: hallY + hall / 2 };
}
