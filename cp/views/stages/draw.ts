// Stage rooms: below the name plate of a lab stands a room for each stage of its work, in order, and each project is a plate in its room.
import { codeWide, back, chip, chipWide, costWord, crews, hatching, headline, inOrder, key, kind, longest, nameplate, none, pen, ringWide, stateWord, wide, wrap, type Chip, type Crew, type Door, type Draw, type Mark, type Pen, type Size, type State, type Study } from "../kit.ts";

type Mode = { card: number; plate: number; gap: number; deep: number; side: number };   // card: the height of a project, 54 with all facts, 34 with its code and topic, 47 with the topic on two lines, 20 as a small plate. deep: so many rows of them in a room at most. side: the name plate stands at the left and is so wide
const MODES: Mode[] = [{ card: 54, plate: 25, gap: 10, deep: 1, side: 0 }, { card: 54, plate: 23, gap: 8, deep: 2, side: 0 }, { card: 36, plate: 23, gap: 8, deep: 1, side: 0 }, { card: 34, plate: 21, gap: 6, deep: 2, side: 0 }, { card: 33, plate: 20, gap: 4, deep: 2, side: 0 }, { card: 33, plate: 20, gap: 5, deep: 2, side: 124 }, { card: 47, plate: 23, gap: 8, deep: 1, side: 0 }, { card: 47, plate: 20, gap: 5, deep: 2, side: 0 }, { card: 20, plate: 21, gap: 7, deep: 3, side: 0 }, { card: 20, plate: 20, gap: 6, deep: 4, side: 136 }, { card: 18, plate: 20, gap: 4, deep: 4, side: 124 }];
const TRIES = [1, 2, 3, 4].flatMap((k) => [[k, false, false], [k, false, true], [k, true, true]] as [number, boolean, boolean][]);   // rows in a room, the names of the stages on one line or on two, and empty neighbours each with a room or folded into one
const IN = 4, P = 6, NOW = 11, HATCHED = 15, SAYS = ["Each room is a stage of the work, from left to right. A plate in a room is a project.", "A room is a stage of the work, a plate in it a project.", "Room: a stage. Plate: a project."], NONE = "Each lab gets its rooms here, one for each stage of its work.";
const label = (s: State) => { const h = headline(s); return `The labs with a room for each stage of their work, and each project in the room where it stands. ${h.waits}. ${h.runs}.`; };
const closed = (x: Study) => x.state === "done" || x.state === "ended";
const ringed = (x: Study) => (back(x) ? ringWide(x) + 8 : 0);
// the least width for a topic on two lines
const two = (x: Study) => { let w = longest(x.short.split(" "), 13); while (wrap(x.short, w, 13).length > 2) w += 3; return Math.ceil(w); };
// what a low plate says at its right. The same kind of word stands on all plates or on none. 4: how all of them stand, 3: in short words, 2: only what waits, 1: that in short words, 0: nothing
type Say = 0 | 1 | 2 | 3 | 4;
const SHORT: Record<string, string> = { "Needs your signature": "To sign", "Failed, needs you": "Failed", "Ended early": "Ended" };
function wordOf(x: Study, end: string, say: Say): string {
  if (x.state === "rest" || x.state === "run" || !say || (say < 3 && x.state !== "wait")) return ""; const w = stateWord(x); return w === end ? "" : say % 2 ? SHORT[w] || w : w;
}
function cardWide(x: Study, card: number, end: string, say: Say): number {
  if (card < 30) return Math.max(24, chipWide(x, card < 20 ? "bare" : "code", end)); const code = codeWide(x, 14) + (x.state === "run" ? NOW : 0), name = card > 40 && card < 50 ? two(x) : wide(x.short, 13), end0 = x.state === "ended" ? HATCHED : 0;
  return (card > 50 ? Math.max(code + 8 + wide(costWord(x), 12), name, wide(stateWord(x), 13, 700) + ringed(x)) : Math.max(code + ringed(x) + (wordOf(x, end, say) ? wide(wordOf(x, end, say), 12, 600) + 10 : 0), name)) + 2 * P + 3 + end0;
}
type Room = { at: number[]; names: string[]; rows: Study[][]; w: number };   // at: its stages. Neighbours without a project share one narrow room
type Lab = { c: Crew; rooms: Room[]; size: number; high: number; h: number; title: string[]; plate: number };
function split(xs: Study[], k: number, w: (x: Study) => number): Study[][] {   // so many rows, about equally wide, in their order
  if (k < 2 || xs.length < 2) return xs.length ? [xs] : []; const all = xs.reduce((a, x) => a + w(x), 0) / k, out: Study[][] = [[]]; let at = 0; for (const x of xs) { if (at && at + w(x) / 2 > all && out.length < k) { out.push([]); at = 0; } out[out.length - 1].push(x); at += w(x); } return out;
}
function lay(c: Crew, m: Mode, W: number, say: Say): Lab | null {
  const end = c.stages[c.stages.length - 1]?.name || "", by = c.stages.map((_, i) => [...c.open, ...c.rest].filter((x) => x.stage === i)), all = W - m.side, size0 = m.card < 30 || m.side ? 13 : 15, title = wrap(c.name, (m.side || W) - 18, size0, 700), folded: number[][] = []; by.forEach((xs, i) => { const g = folded[folded.length - 1]; if (!xs.length && g && !by[g[0]].length) g.push(i); else folded.push([i]); });
  for (const [k, two, fold] of TRIES) { if (k > m.deep) continue; const groups = fold ? folded : by.map((_, i) => [i]);
    const size = two ? 12 : 13, full = (g: number[]) => by[g[0]].length > 0, name = (i: number) => { const t = two ? wrap(c.stages[i].name, 1, size, 700) : [c.stages[i].name]; while (t.length > 2) { const j = t.length - 2; t.splice(j, 2, `${t[j]} ${t[j + 1]}`); } return t; }, heads = groups.map((g) => (full(g) ? name(g[0]) : []));
    const w1 = (x: Study) => cardWide(x, m.card, end, say) + IN, rows = groups.map((g) => split(by[g[0]], k, w1)), high = (Math.max(1, ...heads.map((t) => t.length)) - 1) * 13 + 19, deep = Math.max(1, ...rows.map((r) => r.length)), plate = m.side ? 0 : m.plate, h = Math.max(plate + high + deep * (m.card + IN) + 1, m.side ? title.length * (size0 + 1) + 8 : 0), lines = Math.floor((h - plate - 6) / 13);
    // the names of empty stages stand below each other, or one behind the other when they are too many for that
    const still = (g: number[]): string[] => { const ns = g.map((i) => c.stages[i].name); if (ns.length <= lines) return ns; let w = longest(ns, 12); const join = () => wrap(ns.map((t, i) => (i < ns.length - 1 ? `${t},` : t)).join(" "), w, 12); while (join().length > lines) w += 6; return join(); };
    const names = groups.map((g, i) => (full(g) ? heads[i] : still(g))), want = groups.map((g, i) => (full(g) ? Math.max(longest(names[i], size, 700) + 11, ...rows[i].map((r) => r.reduce((a, x) => a + w1(x), IN + 1))) : longest(names[i], 12) + 12)), sum = want.reduce((a, b) => a + b, 0); if (sum > all) continue;
    const load = groups.map((g, i) => (full(g) ? 4 * Math.max(...rows[i].map((r) => r.length)) : 1)), share = (all - sum) / load.reduce((a, b) => a + b, 0);   // the free width goes to the plates
    return { c, rooms: groups.map((g, i) => ({ at: g, names: names[i], rows: rows[i], w: want[i] + share * load[i] })), size, high, h, title, plate }; }
  return null;
}
function plan(cs: Crew[], W: number, H: number): { m: Mode; ls: Lab[]; say: Say } | null {
  for (const m of MODES) for (const say of (m.card > 50 || m.card < 30 ? [0] : [4, 3, 2, 1, 0]) as Say[]) { const ls = cs.map((c) => lay(c, m, W, say)); if (ls.every((l) => l !== null) && (ls as Lab[]).reduce((a, l) => a + l.h + m.gap, -m.gap) <= H) return { m, ls: ls as Lab[], say }; } return null;
}
function card(p: Pen, x: Study, X: number, Y: number, w: number, h: number, id: string, end = "", say: Say = 0): string {   // end: the last stage, whose name a low plate does not say again
  const over = x.state === "ended", big = h > 50, k = back(x), word = stateWord(x), R = X + w - P - (over ? HATCHED : 0), x1 = X + P + (x.state === "run" ? NOW : 0); let o = p.r(X, Y, w, h, "card"), b = Y + (big || h > 40 ? 14 : h / 2 - 3);
  if (over) o += p.r(X + w - HATCHED, Y + 1, HATCHED - 1, h - 2, "plain", ` fill="url(#${id}hatch)"`); if (x.state === "run") o += p.r(X + P, b - 8, 7, 7, "now beats");
  o += p.code(x1, b, x, 14); if (big) o += p.t(R, b, costWord(x), 12, 500, "quiet", "end");
  else { const xx = x1 + codeWide(x, 14) + 7; if (k) { o += p.ring(xx, b, k, "state"); } const w1 = wordOf(x, end, say); if (w1) o += p.t(R, b, w1, 12, 600, "state", "end"); }
  if (x.short) for (const t of h > 40 && !big ? wrap(x.short, R - X - P + 1, 13) : [x.short]) o += p.t(X + P, (b += 14), t, 13, 500, "topic"); if (big) { b += 15; o += p.t(X + P, b, word, 13, 700, "state"); if (k) o += p.ring(R - ringWide(x), b, k, "state"); }
  return `<g data-for="${x.id}" class="room ${kind(x)}">${o}</g>`;
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s)); if (size.phone) return phone(s, size);
  const all = crews(s), cs = all.filter((c) => c.own), made = all.find((c) => !c.own), few = cs.reduce((a, c) => a + c.studies.length, 0), us = size.name === "large" ? [1.7, 1.5, 1.3, 1.15, 1] : few < 9 ? [1.2, 1.1, 1] : [1], M = 2, id = size.id; let u = 1, W = 0, got: ReturnType<typeof plan> = null; const OUT = made ? 26 : 0;
  for (const v of us) { u = v; W = (size.w - 2 * M) / u; got = plan(cs, W, (size.h - 2 * M) / u - key(s, pen(u, M), SAYS, 0, 0, W, id).h - 10 - (OUT ? OUT + 8 : 0)); if (got && got.m.card > 30) break; } if (!got) return { h: 40, label: label(s), svg: "", marks: [] };
  const { m, ls, say } = got, p = pen(u, M), marks: Mark[] = [], doors: Door[] = []; let y = M / u, o = hatching(id);
  for (const l of ls) { const c = l.c, end = c.stages[c.stages.length - 1]?.name || "", y1 = y + l.plate, bottom = y + l.h; let x = m.side, g = "", front = "";
    for (const q of l.rooms) { const w = q.w, full = q.rows.length > 0; g += p.r(x, y1, w, bottom - y1, `cell${full ? " full" : ""}`) + q.names.map((t, j) => p.t(x + P, y1 + (full ? 14.5 : 15) + j * 13, t, full ? l.size : 12, full ? 700 : 500, full ? "" : "quiet")).join("");
      q.rows.forEach((r, k) => { const wants = r.map((z) => cardWide(z, m.card, end, say)), free = Math.max(0, w - 2 * IN - (r.length - 1) * IN - wants.reduce((a, b) => a + b, 0)) / r.length, cy = y1 + l.high + 1 + k * (m.card + IN); let xx = x + IN;
        r.forEach((z, j) => { const cw = wants[j] + free; front += m.card < 30 ? chip(p, z, xx, cy, cw, m.card, m.card < 20 ? "bare" : "code", end, id) : card(p, z, xx, cy, cw, m.card, id, end, say); const box = { id: z.id, ...p.box(xx, cy, cw, m.card) }; marks.push({ ...box, what: "study" });
          if (z.state === "wait") { marks.push({ ...box, what: "question" }); doors.push({ id: z.id, x: box.x + box.w / 2, y: (k === q.rows.length - 1 ? cy + m.card : bottom) * u, lane: (bottom + m.gap / 2) * u }); } xx += cw + IN; }); }); x += w; }
    o += `<g data-for="lab:${c.key}" class="block">${g}${p.r(0, y, W, l.h, "frame")}${nameplate(p, c, 0, y, m.side || W, m.side ? l.h : l.plate, m.card < 30 || m.side ? 13 : 15, l.title)}${front}</g>`; marks.push({ id: `lab:${c.key}`, what: "lab", ...p.box(0, y, m.side || W, m.side ? l.h : l.plate) }); y = bottom + m.gap; }
  if (made) { let how: Chip = "full"; const w = (h: Chip) => made.rest.reduce((a, x) => a + chipWide(x, h, "") + 5, 120); if (w(how) > W) how = "bare"; let x = 118; o += p.r(0, y, W, OUT, "bed frame") + p.t(9, y + 17.5, made.name, 13, 600); for (const q of made.rest) { const cw = chipWide(q, how, ""); o += chip(p, q, x, y + 3, cw, OUT - 6, how, "", id); marks.push({ id: q.id, what: "study", ...p.box(x, y + 3, cw, OUT - 6) }); x += cw + 5; } y += OUT + m.gap; }
  const l = key(s, p, SAYS, 0, y - m.gap + 10, W, id); return { h: (y - m.gap + 10 + l.h) * u + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: the rooms of a lab stand below each other, the empty ones between them as one line
function phone(s: State, size: Size): ReturnType<Draw> {
  const M = 2, W = size.w - 2 * M, L = 98, p = pen(1, M), marks: Mark[] = [], id = size.id; let y = M, o = hatching(id);
  const cards = (xs: Study[], x: number, w: number): string => { let out = ""; for (const q of xs) { const h = 54; out += card(p, q, x, y, w, h, id); const box = { id: q.id, x: M + x, y, w, h }; marks.push({ ...box, what: "study" }); if (q.state === "wait") marks.push({ ...box, what: "question" }); y += h + 5; } return out; };
  for (const c of crews(s)) { const y0 = y, title = wrap(c.name, W - 18, 15, 700), head = title.length * 16 + 11; let g = "", front = "", none: string[] = []; y += head;
    const empty = () => { if (!none.length) return; const t = wrap(none.join(", "), W - 18, 12); g += p.r(0, y, W, t.length * 14 + 9, "cell"); t.forEach((q, i) => (g += p.t(9, y + 15 + i * 14, q, 12, 500, "quiet"))); y += t.length * 14 + 9; none = []; };
    if (!c.own) { y += 5; front += cards(c.rest, 6, W - 12); } else c.stages.forEach((t, i) => { const xs = [...c.open, ...c.rest].filter((x) => x.stage === i); if (!xs.length) return none.push(t.name); empty(); const top = y; y += 5; const inside = cards(xs, L, W - L - 6), name = wrap(t.name, L - 14, 13, 700); y = Math.max(y, top + name.length * 15 + 9); g += p.r(0, top, W, y - top, "cell full") + name.map((q, j) => p.t(9, top + 19 + j * 15, q, 13, 700)).join(""); front += inside; }); empty();
    o += `<g${c.key ? ` data-for="lab:${c.key}"` : ""} class="block">${g}${front}${p.r(0, y0, W, y - y0, "frame")}${nameplate(p, c, 0, y0, W, head, 15, title)}</g>`; if (c.key) marks.push({ id: `lab:${c.key}`, what: "lab", x: M, y: y0, w: W, h: head }); y += 12; }
  const l = key(s, p, SAYS.slice(1), 0, y, W, id); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
