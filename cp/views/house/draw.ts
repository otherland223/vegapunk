// House: each lab is a storey, each stage a room, and the projects stand in their rooms. README.md has the idea.
import { door, grid, headline, hatching, inOrder, keys, legend, money, n, none, open, path, plate, plateHigh, plural, rect, room, roomHigh, roomWide, text, wrap, wings, type Door, type Draw, type Grid, type Mark, type Says, type Size, type State, type Study, type Team } from "../kit.ts";
import { MODES } from "./plan.ts";

const M = 2, NONE = "Each lab gets a storey here, with a room for each stage of its work.";
const label = (s: State) => { const h = headline(s); return `A house with a storey for each lab and a room for each stage: ${plural(s.labs.length, "storey", "storeys")}. ${h.waits}. ${h.runs}.`; };
const outer = (s: State): Team => ({ name: "Made outside", note: "", tone: "", own: false, busy: false, stages: [], studies: s.outside });
const signs = (s: State, id: string, back: boolean) => { const k = keys(s, id); return [k.wait, k.run, k.over, ...(back ? [k.back] : [])]; };
const TITLE = ["Each storey is a lab, each room a stage of its work, from left to right. A lit room holds a project.", "Each storey is a lab, each room a stage. A lit room holds a project.", "Each storey is a lab, each row a stage of its work."];

// what all labs share, and what was made outside: the lowest storey
function cellar(s: State, y: number, side: number, W: number, h: number, u: number, id: string, marks: Mark[]): string {
  const facts: [string, string][] = [[plural(s.queue.ready, "task"), "can start"], [plural(s.queue.held, "task"), "on hold"], [plural(s.record.runs, "run"), "so far"], ...(s.record.data === null ? [] : [[plural(s.record.data, "data set"), "on record"] as [string, string]]), [money(s.record.month), "this month"]];
  let o = rect(M, y, W, h, "hall"), x = M + W, right = 0;
  if (s.outside.length) { const f: Says = { cost: false, topic: 0, state: true, back: false }, ws = s.outside.map((q) => Math.max(roomWide(q, f, u), 56 * u)), all = ws.reduce((a, b) => a + b, 0), t = outer(s), pw = 74 * u; right = all + pw; x -= right;
    if (right < W * 0.45) { o += `<g>${rect(x, y, pw, h, "plate out")}${wrap(t.name, pw - 16 * u, 13 * u, 700).map((q, i) => text(x + 8 * u, y + (17 + i * 15) * u, q, { size: 13 * u, weight: 700 })).join("")}</g>`; let xx = x + pw; s.outside.forEach((q, i) => { o += room(q, xx, y, ws[i], h, f, { u, id, edge: "wall" }); marks.push({ id: q.id, what: "study", x: xx, y, w: ws[i], h }); xx += ws[i]; }); } }
  const room1 = W - right - side, w = room1 / facts.length; o += rect(M, y, W - right, h, "frame") + wrap("Shared by all labs", side - 16 * u, 13 * u, 700).map((q, i) => text(M + 8 * u, y + (17 + i * 15) * u, q, { size: 13 * u, weight: 700 })).join("");
  facts.forEach(([a, b], i) => { o += text(M + side + i * w + 8 * u, y + 17 * u, a, { size: 13 * u, weight: 700 }) + text(M + side + i * w + 8 * u, y + 32 * u, b, { size: 12 * u, cls: "quiet" }); }); return o;
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  if (size.phone) return phone(s, size);
  const W = size.w - 2 * M, few = s.labs.reduce((a, l) => a + l.studies.length, 0), us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : few < 9 ? [1.4, 1.3, 1.2, 1.1, 1] : few < 26 ? [1.2, 1.1, 1] : few < 40 ? [1.1, 1] : [1]; const sheets = wings(s).map((w) => ({ names: w.stages.map((g) => g.name), teams: w.teams })); let p: Grid | null = null, low = 0;
  for (const m of MODES) for (const u of us) for (const cellar of m.f.cost && !s.outside.length ? [44, 0] : [44]) { if (p) continue; const key = legend(s, TITLE, signs(s, size.id, m.f.back), M, 0, W, u).h + 10 * u, q = grid(s, sheets, { at: (x) => x.stage }, W, size.h - key - cellar * u - 2 * M, m, u); if (q && cellar && 5 * 92 * u + q.side + (s.outside.length ? 170 * u : 0) > W && u > 1) continue; p = q; low = cellar * u; }
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, f, side } = p, marks: Mark[] = [], doors: Door[] = [], id = size.id; let y = M, back = "", front = "", stubs = "";
  for (const q of p.sheets) {
    back += rect(M, y, W, q.head, "hall"); q.names.forEach((t, i) => { const x = M + side + q.cols.slice(0, i).reduce((a, b) => a + b, 0); back += t.map((v, j) => text(x + 6 * u, y + q.head - (7 + (t.length - 1 - j) * 14) * u, v, { size: 12 * u, weight: q.sheet.teams.some((t) => t.studies.some((z) => z.stage === i && open(z))) ? 700 : 500, cls: q.sheet.teams.some((t) => t.studies.some((z) => z.stage === i)) ? "" : "quiet" })).join(""); }); y += q.head;
    for (const t of q.rows) {
      back += rect(M + side, y, W - side, t.h, "dark"); q.cols.forEach((_, i) => { if (i) back += path(`M${n(M + side + q.cols.slice(0, i).reduce((a, b) => a + b, 0))} ${n(y)}v${n(t.h)}`, "thin"); });
      for (const c of t.cells) { const box = { id: c.x.id, x: M + c.dx, y: y + c.dy, w: c.w, h: c.h }; front += room(c.x, box.x, box.y, c.w, c.h, f, { u, id, edge: "wall", low: c.x.state === "run" }); marks.push({ ...box, what: "study" }); if (c.x.state === "wait") marks.push({ ...box, what: "question" }); }
      front += rect(M, y, W, t.h, "frame") + plate(M, y, side, t.h, t.team, u, true);
      if (t.hall) { const y0 = y + t.h, k = t.doors.length; back += rect(M, y0, W, t.hall, "hall"); [...t.doors].sort((a, b) => a.dx - b.dx).forEach((c, i) => { const x = M + c.dx + c.w / 2; stubs += door(x, y0, u); doors.push({ id: c.x.id, x, y: y0 + 6, lane: y0 + 6 + ((t.hall - 6) * (i + 1)) / (k + 1) }); }); }
      y += t.h + t.hall;
    }
  }
  if (low) { front += cellar(s, y, side, W, low, u, id, marks); y += low; }
  const l = legend(s, TITLE, signs(s, id, f.back), M, y + 10 * u, W, u);
  return { h: y + 10 * u + l.h + M, label: label(s), svg: hatching(id) + back + front + rect(M, M, W, y - M, "frame") + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: a storey stands open from top to bottom, with a row for each stage where a project is
function phone(s: State, size: Size): ReturnType<Draw> {
  const W = size.w - 2 * M, left = 92, id = size.id, marks: Mark[] = [], f: Says = { cost: true, topic: 3, state: true, back: true }; let y = M, o = hatching(id);
  const row = (xs: Study[], x0: number, w0: number): { h: number; go: (y: number) => void } => { const min = Math.max(...xs.map((x) => roomWide(x, f, 1))), k = Math.max(1, Math.min(xs.length, Math.floor(w0 / min))), rs: Study[][] = []; for (let i = 0; i < xs.length; i += k) rs.push(xs.slice(i, i + k)); const hs = rs.map((r) => Math.max(40, ...r.map((x) => roomHigh(x, w0 / r.length, f, 1))));
    return { h: hs.reduce((a, b) => a + b, 0), go: (y) => rs.forEach((r, i) => { r.forEach((x, j) => { const w = w0 / r.length, box = { id: x.id, x: x0 + j * w, y, w, h: hs[i] }; o += room(x, box.x, y, w, hs[i], f, { u: 1, id, edge: "wall" }); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }); y += hs[i]; }) }; };
  for (const t of [...wings(s).flatMap((w) => w.teams), ...(s.outside.length ? [outer(s)] : [])]) {
    const h = plateHigh(t.name, W, 1); o += plate(M, y, W, h, t, 1); y += h;
    if (!t.own) { const r = row(t.studies, M, W); r.go(y); y += r.h; }
    else if (!t.studies.length) { o += rect(M, y, W, 40, "empty") + text(M + 8, y + 25, "No project yet", { size: 13, cls: "quiet" }); y += 40; }
    else t.stages.forEach((g, i) => { const xs = t.studies.filter((x) => x.stage === i); if (!xs.length) return; const r = row(xs, M + left, W - left), name = wrap(g.name, left - 14, 13, 600), h = Math.max(r.h, name.length * 15 + 24); o += rect(M, y, left, r.h, "hall wall") + name.map((q, j) => text(M + 8, y + 18 + j * 15, q, { size: 13, weight: 600 })).join("") + (h <= r.h ? text(M + 8, y + 18 + name.length * 15, `${i + 1} of ${t.stages.length}`, { size: 12, cls: "quiet" }) : ""); r.go(y); y += r.h; });
    y += 16;
  }
  const l = legend(s, TITLE.slice(2), signs(s, id, true), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
