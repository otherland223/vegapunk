// Theatre: what is finished stands on the stage, and the nearer a project sits to it, the nearer it is to its end. README.md has the idea.
import { board, door, hatching, headline, inOrder, keys, labNames, legend, none, plural, rect, room, roomHigh, roomWide, text, wrap, wide, type Door, type Draw, type Key, type LabName, type Mark, type Size, type State, type Study } from "../kit.ts";
import { groups, MODES, plan, saysOf, type Mode, type Plan } from "./plan.ts";

const M = 2, NONE = "What is finished stands on the stage here, and the projects on their way sit before it.";
const label = (s: State) => { const h = headline(s), g = groups(s); return `A theatre with ${plural(g[0].xs.length, "finished project")} on the stage, ${g[1].xs.length} in the front rows, ${g[2].xs.length} in the middle rows and ${g[3].xs.length} in the back rows. ${h.waits}. ${h.runs}.`; };
const TITLE = ["The nearer a project sits to the stage, the more of its stages are done. The number says how many are still to go.", "The nearer a project sits to the stage, the more of its stages are done."];
const signs = (s: State, id: string, back: boolean): Key[] => { const k = keys(s, id); return [k.wait, k.run, k.over, ...(back ? [k.back] : [])]; };

const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  const ls = labNames(s), of = new Map(ls.flatMap((l) => l.t.studies.map((x) => [x.id, l]))), who = (x: Study) => of.get(x.id)!; if (size.phone) return phone(s, size, ls, who);
  const W = size.w - 2 * M, id = size.id, us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : of.size < 12 ? [1.3, 1.15, 1] : of.size < 26 ? [1.15, 1] : [1]; let p: Plan | null = null; const title = (m: Mode) => (m.tags && s.stopped ? [] : m.f.small ? TITLE.slice(1) : TITLE);
  for (const m of MODES) for (const u of us) p ||= plan(s, W, size.h - 2 * M - legend(s, title(m), signs(s, id, m.f.back), M, 0, W, u).h - 10 * u - board(s, ls, M, 0, W, u, m.tags, id, []).h - (m.tags ? 8 : 16) * u, m, u, who);
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, m, side } = p, marks: Mark[] = [], doors: Door[] = [], b = board(s, ls, M, M, W, u, m.tags, id, marks); let y = M + b.h + (m.tags ? 8 : 16) * u, o = b.svg, stubs = "";
  p.parts.forEach((q, i) => {
    o += rect(M, y, W, q.h, i ? "wall floor" : "wall ground"); const t = wrap(q.name, side - 16 * u - (q.n > 9 ? 16 : 10) * u, 15 * u, 700), note = wrap(q.note, side - 16 * u, 12 * u), room1 = q.h - (t.length * 17 + 8) * u;
    o += t.map((v, j) => text(M + 8 * u, y + (20 + j * 17) * u, v, { size: 15 * u, weight: 700 })).join("") + text(M + side - 6 * u, y + 20 * u, String(q.n), { size: 13 * u, anchor: "end", cls: "quiet" }) + (note.length * 14 * u <= room1 ? note.map((v, j) => text(M + 8 * u, y + (19 + t.length * 17 + j * 14) * u, v, { size: 12 * u, cls: "quiet" })).join("") : "");
    for (const c of q.seats) { const l = who(c.x), box = { id: c.x.id, x: M + c.dx, y: y + c.dy, w: c.w, h: c.h }; o += room(c.x, box.x, box.y, c.w, c.h, c.f, { u, id, edge: "thin", tone: l.t.tone, who: c.f.small ? l.no : l.short }); marks.push({ ...box, what: "study" }); if (c.x.state === "wait") marks.push({ ...box, what: "question" }); }
    y += q.h; if (!i) { o += rect(M - 1.5, y - 1.5, W + 3, 8 * u, "halt"); y += 8 * u - 3; }
    if (q.hall) { o += rect(M, y, W, q.hall, "wall hall"); const k = q.doors.length; [...q.doors].sort((a, b) => a.dx - b.dx).forEach((c, j) => { const x = M + c.dx + c.w / 2; stubs += door(x, y, u); doors.push({ id: c.x.id, x, y: y + 6, lane: y + 6 + ((q.hall - 6) * (j + 1)) / (k + 1) }); }); y += q.hall; }
  });
  const l = legend(s, title(m), signs(s, id, m.f.back), M, y + 10 * u, W, u);
  return { h: y + 10 * u + l.h + M, label: label(s), svg: hatching(id) + o + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: one part of the house below the other
function phone(s: State, size: Size, ls: LabName[], who: (x: Study) => LabName): ReturnType<Draw> {
  const W = size.w - 2 * M, id = size.id, marks: Mark[] = [], says = saysOf(s, { cost: "below", topic: 3, state: true, back: true, head: true, who: true }), b = board(s, ls, M, M, W, 1, false, id, marks); let y = M + b.h + 16, o = hatching(id) + b.svg;
  groups(s).forEach((g, gi) => {
    const min = Math.max(120, ...g.xs.map((x) => roomWide(x, says(x), 1, who(x).short))), k = Math.max(1, Math.min(g.xs.length || 1, Math.floor((W - 10) / (min + 6)))), c = (W - 10) / k - 6, rows: { xs: Study[]; h: number }[] = []; for (let i = 0; i < g.xs.length; i += k) { const xs = g.xs.slice(i, i + k); rows.push({ xs, h: Math.max(...xs.map((x) => roomHigh(x, c, says(x), 1))) }); }
    const w1 = wide(g.name, 15, 700), one = w1 + wide(g.note, 12) + 60 < W, h = (one ? 30 : 46) + rows.reduce((a, r) => a + r.h + 6, 0) + (rows.length ? 3 : 0); o += rect(M, y, W, h, gi ? "wall floor" : "wall ground") + text(M + 8, y + 20, g.name, { size: 15, weight: 700 }) + text(M + (one ? 18 + w1 : 8), y + (one ? 20 : 36), g.note, { size: 12, cls: "quiet" }) + text(M + W - 8, y + 20, String(g.xs.length), { size: 13, anchor: "end", cls: "quiet" }); let yy = y + (one ? 30 : 46);
    for (const r of rows) { r.xs.forEach((x, j) => { const l = who(x), box = { id: x.id, x: M + 8 + j * (c + 6), y: yy, w: c, h: r.h }; o += room(x, box.x, yy, c, r.h, says(x), { u: 1, id, edge: "thin", tone: l.t.tone, who: l.short }); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }); yy += r.h + 6; }
    y += h; if (!gi) { o += rect(M - 1.5, y - 1.5, W + 3, 8, "halt"); y += 5; }
  });
  const l = legend(s, TITLE, signs(s, id, true), M, y + 8, W, 1); return { h: y + 8 + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
