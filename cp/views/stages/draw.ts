// Stage rooms: below the name plate of a lab stands a room for each stage of its work, in order, and each project is a plate in its room.
import { back, chip, chipWide, costWord, crews, hatching, headline, inOrder, key, kind, longest, nameplate, none, pen, ringWide, stateWord, wide, wrap, type Chip, type Crew, type Door, type Draw, type Mark, type Pen, type Size, type State, type Study } from "../kit.ts";

type Mode = { card: number; plate: number; gap: number; deep: number; side: number };   // card: the height of a project, 54 with all facts, 38 with the most important ones, 20 as a small plate. deep: so many rows of them in a room at most. side: the name plate stands at the left and is so wide
const MODES: Mode[] = [{ card: 54, plate: 25, gap: 10, deep: 1, side: 0 }, { card: 38, plate: 25, gap: 9, deep: 2, side: 0 }, { card: 38, plate: 22, gap: 7, deep: 2, side: 0 }, { card: 20, plate: 21, gap: 7, deep: 3, side: 0 }, { card: 20, plate: 20, gap: 6, deep: 4, side: 136 }, { card: 18, plate: 20, gap: 4, deep: 4, side: 124 }];
// rows in a room, with topics, how the stages are named: on one line, on two, and last only the ones where a project stands
const TRIES: [number, boolean, number][] = [...[1, 2, 3, 4].flatMap((k): [number, boolean, number][] => [[k, true, 0], [k, true, 1], [k, false, 0], [k, false, 1]]), ...[1, 2, 3, 4].map((k): [number, boolean, number] => [k, false, 2])];
const IN = 4, P = 6, SAYS = ["Each room is a stage of the work, from left to right. A plate in a room is a project.", "A room is a stage of the work, a plate in it a project.", "Room: a stage. Plate: a project."], NONE = "Each lab gets its rooms here, one for each stage of its work.";
const label = (s: State) => { const h = headline(s); return `The labs with a room for each stage of their work, and each project in the room where it stands. ${h.waits}. ${h.runs}.`; };
const closed = (x: Study) => x.state === "done" || x.state === "ended";
const ringed = (x: Study) => (back(x) ? ringWide(x) + 8 : 0);
function cardWide(x: Study, card: number, topic: boolean, end: string): number {
  if (card < 30) return Math.max(24, chipWide(x, card < 20 ? "bare" : "code", end)); const head = wide(x.code, 14, 700) + 8 + wide(costWord(x), 12), says = wide(stateWord(x), 13, 700);
  return Math.max(head + (card < 50 ? ringed(x) : 0), card > 50 && topic && !closed(x) ? wide(x.short, 13) : 0, says + (card > 50 && topic && !closed(x) ? ringed(x) : 0)) + 2 * P + 3;
}
type Lab = { c: Crew; w: number[]; names: string[][]; size: number; high: number; rows: Study[][][]; topic: boolean; h: number; title: string[]; plate: number };
function split(xs: Study[], k: number, w: (x: Study) => number): Study[][] {   // so many rows, about equally wide, in their order
  if (k < 2 || xs.length < 2) return xs.length ? [xs] : []; const all = xs.reduce((a, x) => a + w(x), 0) / k, out: Study[][] = [[]]; let at = 0; for (const x of xs) { if (at && at + w(x) / 2 > all && out.length < k) { out.push([]); at = 0; } out[out.length - 1].push(x); at += w(x); } return out;
}
function lay(c: Crew, m: Mode, W: number): Lab | null {
  const end = c.stages[c.stages.length - 1]?.name || "", by = c.stages.map((_, i) => [...c.open, ...c.rest].filter((x) => x.stage === i)), room = W - m.side, size0 = m.card < 30 ? 13 : 15, title = wrap(c.name, (m.side || W) - (c.shared ? 40 : 18), size0, 700);
  for (const [k, topic, lvl] of m.card > 50 ? TRIES : TRIES.filter((t) => !t[1])) { if (k > m.deep) continue;
    const size = lvl ? 12 : 13, names = c.stages.map((g, i) => (lvl === 0 ? [g.name] : lvl === 1 || by[i].length ? wrap(g.name, 1, size, 700) : [])); for (const two of names) while (two.length > 2) { const i = two.length - 2; two.splice(i, 2, `${two[i]} ${two[i + 1]}`); }
    const w1 = (x: Study) => cardWide(x, m.card, topic, end) + IN, rows = by.map((xs) => split(xs, k, w1)), want = rows.map((rs, i) => Math.max(names[i].length ? longest(names[i], size, 700) + 11 : 12, ...rs.map((r) => r.reduce((a, x) => a + w1(x), IN + 1)))), sum = want.reduce((a, b) => a + b, 0); if (sum > room) continue;
    const high = (Math.max(1, ...names.map((t) => t.length)) - 1) * 13 + 19, deep = Math.max(1, ...rows.map((r) => r.length)), body = high + deep * (m.card + IN) + 1, plate = m.side ? 0 : m.plate;
    return { c, w: want.map((w) => (w * room) / sum), names, size, high, rows, topic, h: Math.max(plate + body, m.side ? title.length * (size0 + 1) + 8 : 0), title, plate }; }
  return null;
}
function plan(cs: Crew[], W: number, H: number): { m: Mode; ls: Lab[] } | null {
  for (const m of MODES) { const ls = cs.map((c) => lay(c, m, W)); if (ls.every((l) => l !== null) && (ls as Lab[]).reduce((a, l) => a + l.h + m.gap, -m.gap) <= H) return { m, ls: ls as Lab[] }; } return null;
}
function card(p: Pen, x: Study, X: number, Y: number, w: number, h: number, id: string): string {
  const over = x.state === "ended", topic = h > 50 && wide(x.short, 13) <= w - 2 * P && (closed(x) ? wide(stateWord(x), 13, 700) + ringed(x) <= w - 2 * P : true) && !!x.short, k = back(x); let o = p.r(X, Y, w, h, "card"), b = Y + (h > 50 ? 14 : 14.5);
  if (over) o += p.r(X + 1, Y + 1, w - 2, h - 2, "plain", ` fill="url(#${id}hatch)"`) + p.r(X + 2, Y + 2, w - 4, h - (h > 50 ? 8 : 5), "clear");
  o += p.t(X + P, b, x.code, 14, 700, "code") + p.t(X + w - P, b, costWord(x), 12, 500, "quiet", "end"); if (h < 50 && k) o += p.ring(X + P + wide(x.code, 14, 700) + 7, b, k, "state");
  if (topic) o += p.t(X + P, (b += 14.5), x.short, 13, 500, "topic"); b += h > 50 ? 15 : 14; o += p.t(X + P, b, stateWord(x), 13, 700, "state");
  if (h > 50 && k) o += wide(stateWord(x), 13, 700) + ringed(x) <= w - 2 * P ? p.ring(X + w - P - ringWide(x), b, k, "state") : p.ring(X + P - 1, b + 15.5, k, "state"); if (x.state === "run") o += p.h(X + 5, X + w - 5, Y + h - 3, "work flows");
  return `<g data-for="${x.id}" class="room ${kind(x)}">${o}</g>`;
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s)); if (size.phone) return phone(s, size);
  const all = crews(s), cs = all.filter((c) => c.own), made = all.find((c) => !c.own), few = cs.reduce((a, c) => a + c.studies.length, 0), us = size.name === "large" ? [1.7, 1.5, 1.3, 1.15, 1] : few < 9 ? [1.2, 1.1, 1] : [1], M = 2, id = size.id; let u = 1, W = 0, got: ReturnType<typeof plan> = null; const OUT = made ? 26 : 0;
  for (const v of us) { u = v; W = (size.w - 2 * M) / u; got = plan(cs, W, (size.h - 2 * M) / u - key(s, pen(u, M), SAYS, 0, 0, W, id, true).h - 10 - (OUT ? OUT + 8 : 0)); if (got && got.m.card > 50) break; } if (!got) return { h: 40, label: label(s), svg: "", marks: [] };
  const { m, ls } = got, p = pen(u, M), marks: Mark[] = [], doors: Door[] = []; let y = M / u, o = hatching(id);
  for (const l of ls) { const c = l.c, end = c.stages[c.stages.length - 1]?.name || "", y1 = y + l.plate, bottom = y + l.h; let x = m.side, g = "", front = "";
    c.stages.forEach((_, i) => { const w = l.w[i], full = l.rows[i].length > 0; g += p.r(x, y1, w, bottom - y1, `cell${full ? " full" : ""}`); l.names[i].forEach((t, j) => (g += p.t(x + P, y1 + 14.5 + j * 13, t, l.size, full ? 700 : 500, full ? "" : "quiet")));
      l.rows[i].forEach((r, k) => { const wants = r.map((q) => cardWide(q, m.card, l.topic, end)), free = w - 2 * IN - (r.length - 1) * IN - wants.reduce((a, b) => a + b, 0), cy = y1 + l.high + 1 + k * (m.card + IN); let xx = x + IN;
        r.forEach((q, j) => { const cw = Math.min(wants[j] + (m.card < 30 ? 0 : free / r.length), Math.max(wants[j], 230)); front += m.card < 30 ? chip(p, q, xx, cy, cw, m.card, m.card < 20 ? "bare" : "code", end, id) : card(p, q, xx, cy, cw, m.card, id); const box = { id: q.id, ...p.box(xx, cy, cw, m.card) }; marks.push({ ...box, what: "study" });
          if (q.state === "wait") { marks.push({ ...box, what: "question" }); doors.push({ id: q.id, x: box.x + box.w / 2, y: (k === l.rows[i].length - 1 ? cy + m.card : bottom) * u, lane: (bottom + m.gap / 2) * u }); } xx += cw + IN; }); }); x += w; });
    o += `<g data-for="lab:${c.key}" class="block">${g}${p.r(0, y, W, l.h, "frame")}${nameplate(p, c, 0, y, m.side || W, m.side ? l.h : l.plate, m.card < 30 ? 13 : 15, l.title)}${front}</g>`; marks.push({ id: `lab:${c.key}`, what: "lab", ...p.box(0, y, m.side || W, m.side ? l.h : l.plate) }); y = bottom + m.gap; }
  if (made) { let how: Chip = "full"; const w = (h: Chip) => made.rest.reduce((a, x) => a + chipWide(x, h, "") + 5, 120); if (w(how) > W) how = "bare"; let x = 118; o += p.r(0, y, W, OUT, "bed frame") + p.t(9, y + 17.5, made.name, 13, 600); for (const q of made.rest) { const cw = chipWide(q, how, ""); o += chip(p, q, x, y + 3, cw, OUT - 6, how, "", id); marks.push({ id: q.id, what: "study", ...p.box(x, y + 3, cw, OUT - 6) }); x += cw + 5; } y += OUT + m.gap; }
  const l = key(s, p, SAYS, 0, y - m.gap + 10, W, id, m.card > 30); return { h: (y - m.gap + 10 + l.h) * u + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: the rooms of a lab stand below each other, the empty ones between them as one line
function phone(s: State, size: Size): ReturnType<Draw> {
  const M = 2, W = size.w - 2 * M, L = 98, p = pen(1, M), marks: Mark[] = [], id = size.id; let y = M, o = hatching(id);
  const cards = (xs: Study[], x: number, w: number): string => { let out = ""; for (const q of xs) { const h = q.short && wide(q.short, 13) <= w - 2 * P ? 54 : wide(stateWord(q), 13, 700) + ringed(q) > w - 2 * P && back(q) ? 54 : 38; out += card(p, q, x, y, w, h, id); const box = { id: q.id, x: M + x, y, w, h }; marks.push({ ...box, what: "study" }); if (q.state === "wait") marks.push({ ...box, what: "question" }); y += h + 5; } return out; };
  for (const c of crews(s)) { const y0 = y, title = wrap(c.name, W - (c.shared ? 40 : 18), 15, 700), head = title.length * 16 + 11; let g = "", front = "", none: string[] = []; y += head;
    const empty = () => { if (!none.length) return; const t = wrap(none.join(", "), W - 18, 12); g += p.r(0, y, W, t.length * 14 + 9, "cell"); t.forEach((q, i) => (g += p.t(9, y + 15 + i * 14, q, 12, 500, "quiet"))); y += t.length * 14 + 9; none = []; };
    if (!c.own) { y += 5; front += cards(c.rest, 6, W - 12); } else c.stages.forEach((t, i) => { const xs = [...c.open, ...c.rest].filter((x) => x.stage === i); if (!xs.length) return none.push(t.name); empty(); const top = y; y += 5; const inside = cards(xs, L, W - L - 6), name = wrap(t.name, L - 14, 13, 700); y = Math.max(y, top + name.length * 15 + 9); g += p.r(0, top, W, y - top, "cell full") + name.map((q, j) => p.t(9, top + 19 + j * 15, q, 13, 700)).join(""); front += inside; }); empty();
    o += `<g${c.key ? ` data-for="lab:${c.key}"` : ""} class="block">${g}${front}${p.r(0, y0, W, y - y0, "frame")}${nameplate(p, c, 0, y0, W, head, 15, title)}</g>`; if (c.key) marks.push({ id: `lab:${c.key}`, what: "lab", x: M, y: y0, w: W, h: head }); y += 12; }
  const l = key(s, p, SAYS.slice(1), 0, y, W, id, true); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
