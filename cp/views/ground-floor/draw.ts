// Ground floor: the stages are rooms along a hall, and the projects of all labs stand in them. README.md has the idea.
import { board, codeText, door, kind, hatching, headline, inOrder, keys, labNames, legend, none, plural, rect, room, roomHigh, text, wide, wings, wrap, type Door, type Draw, type LabName, type Key, type Mark, type Says, type Size, type State, type Study, type Wing } from "../kit.ts";
import { beside, closed, doneFirst, LEVELS, NUMBER, plan, shelf, SMALL, stagesOf, TILE, type Place, type Plan, type Shelf } from "./plan.ts";

const M = 2, NONE = "Each stage of the work gets a room here, and the projects of all labs stand in it.";
const label = (s: State) => { const h = headline(s); return `A floor plan with a room for each stage of the work, where the projects of all labs stand: ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "project")}. ${h.waits}. ${h.runs}.`; };
const TITLE = ["Each hall is one kind of lab and each room a stage of its work. The large number counts the open projects in a room.", "Each room is a stage. Its number counts the open projects in it."];
const signs = (s: State, id: string, small: boolean): Key[] => { const k = keys(s, id); return [k.wait, small ? ["works now", (x, y, u) => rect(x + 7 * u, y - 8 * u, 8 * u, 8 * u, "now"), k.run[2]] : k.run, k.over]; };
// a small box: the colour and the number of its lab, its code, and its topic where the hall has the width
function small(x: Study, b: { x: number; y: number; w: number; h: number }, lines: number, u: number, l: LabName): string {
  const X = b.x + (TILE + 6) * u, t = lines ? wrap(x.short, b.w - (TILE + 10) * u, 13 * u) : [], y = b.y + (lines ? 15 : 17) * u, k = x.state === "run" ? 11 * u : 0;
  return `<g data-for="${x.id}" class="room ${kind(x)}">${rect(b.x, b.y, b.w, b.h, "thin ground")}<g class="${l.t.tone}">${rect(b.x, b.y, TILE * u, b.h, "thin plate")}</g>${text(b.x + (TILE * u) / 2, b.y + b.h / 2 + 4.3 * u, l.no, { size: 12 * u, weight: 700, anchor: "middle", cls: "name" })}${k ? rect(X, y - 8 * u, 7 * u, 7 * u, "now beats") : ""}${codeText(X + k, y, x, { size: 13 * u, weight: 700, cls: "code" })}${t.map((q, i) => text(X, y + (i + 1) * 14.5 * u, q, { size: 13 * u, cls: "topic" })).join("")}</g>`;
}
// a room with its pile. top: how much is in the fullest room of all. That one is the strongest, when something piles up at all
function chamber(r: Place, y: number, h: number, f: Says | null, top: number, u: number, id: string, who: (x: Study) => LabName, marks: Mark[]): string {
  const x = M + r.x, full = r.n > 1 && r.n === top; let o = rect(x, y, r.w, h, `wall ${full ? "crowd" : r.n ? "floor" : "dark"}`) + r.name.map((t, i) => text(x + 6 * u, y + (18 + i * 15) * u, t, { size: 13 * u, weight: r.n ? 700 : 500, cls: r.n ? "" : "quiet" })).join("") + (r.n ? text(r.under ? x + 6 * u : x + r.w - 6 * u, y + (r.under ? r.name.length * 15 + 24 : 24) * u, String(r.n), { size: NUMBER * u, weight: full ? 700 : 500, anchor: r.under ? "start" : "end", cls: full ? "" : "quiet" }) : "");
  for (const q of r.cards) { const l = who(q.x), box = { id: q.x.id, x: x + q.dx, y: y + q.dy, w: q.w, h: q.h }; o += f ? room(q.x, box.x, box.y, q.w, q.h, f, { u, id, edge: "thin", tone: l.t.tone, who: l.short }) : small(q.x, box, r.lines, u, l); marks.push({ ...box, what: "study" }); if (q.x.state === "wait") marks.push({ ...box, what: "question" }); } return o;
}
function shelved(q: Shelf, y: number, W: number, u: number, id: string, who: (x: Study) => LabName, marks: Mark[]): string {
  let o = rect(M, y, W, q.h, "line paper") + q.titles.map((t) => text(M + t.x, y + t.y, t.t, { size: 13 * u, weight: 600 })).join("");
  for (const c of q.cards) { const l = who(c.x), box = { id: c.x.id, x: M + c.dx, y: y + c.dy, w: c.w, h: c.h }; o += room(c.x, box.x, box.y, c.w, c.h, SMALL, { u, id, edge: "thin", tone: l.t.tone, who: l.no }); marks.push({ ...box, what: "study" }); } return o;
}
// the signs of the labs that work in a hall, on the wall above its rooms. What was made outside of all labs stands beside the first
function labsOf(s: State, ls: LabName[], w: Wing, x: number, y: number, W: number, u: number, nos: boolean, id: string, marks: Mark[]): { svg: string; h: number } {
  const here = w.teams.map((t): LabName => ({ ...ls.find((l) => l.t.name === t.name)!, t })), first = wings(s)[0].stages === w.stages;
  // the end, where finished work stands, is no stage of the work: the facts of a project count the same way
  // the first plate says what kind of lab works here: labs of one kind go through the same stages. On a phone it lies above the signs
  const lab = s.labs.find((q) => q.stages === w.stages)!, kind = lab.kind || "", title = kind ? `${kind}${/s$/.test(kind) ? "" : here.length === 1 ? " lab" : " labs"}` : "", more = plural(w.stages.length - 1, "stage"), line = wide(title, 15 * u, 700) + 10 * u + wide(more, 13 * u) + 16 * u, over = line > W * 0.3, pw = title && !over ? line : 0, head = title && over ? 28 * u : 0;
  const key = (l: LabName) => s.labs.find((q) => q.name === l.t.name && q.stages === l.t.stages)!.key, b = board({ ...s, outside: first ? s.outside : [] }, here.map((l) => ({ ...l, t: { ...l.t, note: kind ? "" : l.t.note } })), x + pw, y + head, W - pw, u, nos, id, marks, key), h = head || b.h, base = y + h / 2 + 5 * u;
  const sign = title ? rect(x, y, over ? W : pw, h, "plate out") + text(x + 8 * u, base, title, { size: 15 * u, weight: 700 }) + text(x + (over ? W : pw) - 8 * u, base, more, { size: 13 * u, anchor: "end" }) : ""; return { svg: sign + b.svg, h: head + b.h };
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  const ls = labNames(s), of = new Map(ls.flatMap((l) => l.t.studies.map((x) => [x.id, l]))), who = (x: Study) => of.get(x.id)!; if (size.phone) return phone(s, size, ls, who);
  const W = size.w - 2 * M, id = size.id, few = of.size, us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : few < 12 ? [1.3, 1.15, 1] : few < 26 ? [1.1, 1] : [1]; let p: Plan | null = null;
  const title = (small: boolean) => (s.stopped && small ? [] : TITLE);
  for (const l of LEVELS) for (const u of us) p ||= plan(s, W, size.h - 2 * M - legend(s, title(!l.f), signs(s, id, !l.f), M, 0, W, u).h - 10 * u, l, u, (x) => who(x).short, (x) => who(x).no, (w) => labsOf(s, ls, w, M, 0, W, u, true, id, []).h);
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, l: { f } } = p, marks: Mark[] = [], doors: Door[] = []; let y = M, o = "", stubs = "";
  for (const q of p.floors) {
    o += labsOf(s, ls, q.wing, M, y, W, u, true, id, marks).svg; y += q.head; const y1 = y + q.h, y2 = y1 + q.hall; if (q.hall) o += rect(M, y1, W, q.hall, "line hall"); for (const r of q.rooms) o += chamber(r, y, q.h, f, p.top, u, id, who, marks);
    const ds = q.rooms.flatMap((r) => { const w = r.cards.filter((c) => c.x.state === "wait"); return w.map((c, i) => ({ id: c.x.id, x: M + r.x + (r.w * (i + 1)) / (w.length + 1), wide: Math.min(20 * u, (0.65 * r.w) / (w.length + 1)) })); }), step = Math.min(8 * u, (q.hall - 14) / Math.max(1, ds.length)), first = y1 + (q.hall - (ds.length - 1) * step) / 2;
    ds.forEach((d, i) => { stubs += door(d.x, y1, u, d.wide); doors.push({ id: d.id, x: d.x, y: y1 + 6, lane: first + i * step }); });
    if (q.shelf) o += shelved(q.shelf, y2, W, u, id, who, marks); y = y2 + (q.shelf?.h || 0) + p.gap;
  }
  if (p.shelf) { o += shelved(p.shelf, y, W, u, id, who, marks); y += p.shelf.h + p.gap; }
  y -= p.gap; const l = legend(s, title(!f), signs(s, id, !f), M, y + 10 * u, W, u);
  return { h: y + 10 * u + l.h + M, label: label(s), svg: hatching(id) + o + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: one room below the other, the empty ones in one line, and last what is finished
function phone(s: State, size: Size, ls: LabName[], who: (x: Study) => LabName): ReturnType<Draw> {
  const W = size.w - 2 * M, id = size.id, marks: Mark[] = [], by = beside(s), f: Says = { cost: false, topic: 1, state: true, back: false, head: true, who: true }; let y = M, o = hatching(id); const here = (w: Wing, i: number) => w.teams.flatMap((t) => t.studies.filter((x) => x.stage === i && !closed(x))).sort(by), most = Math.max(0, ...wings(s).flatMap((w) => w.stages.map((_, i) => here(w, i).length)));
  for (const w of wings(s)) {
    const top = labsOf(s, ls, w, M, y, W, 1, true, id, marks); o += top.svg; y += top.h;
    let empty: string[] = []; const flush = () => { if (!empty.length) return; const t = wrap(`Empty: ${empty.join(", ")}`, W - 16, 13); o += rect(M, y, W, t.length * 16 + 12, "wall dark") + t.map((q, i) => text(M + 8, y + 19 + i * 16, q, { size: 13, cls: "quiet" })).join(""); y += t.length * 16 + 12; empty = []; };
    for (const i of stagesOf(w)) { const xs = here(w, i); if (!xs.length) { empty.push(w.stages[i].name); continue; } flush(); const c = W - 64, ch = Math.max(...xs.map((x) => roomHigh(x, c, f, 1))), name = wrap(w.stages[i].name, W - 60, 13, 700), h = name.length * 15 + 11 + xs.length * (ch + 5) + 3, full = xs.length > 1 && xs.length === most;
      o += rect(M, y, W, h, `wall ${full ? "crowd" : "floor"}`) + name.map((q, j) => text(M + 8, y + 18 + j * 15, q, { size: 13, weight: 700 })).join("") + text(M + W - 12, y + 26, String(xs.length), { size: NUMBER, weight: full ? 700 : 500, anchor: "end", cls: full ? "" : "quiet" }); let yy = y + name.length * 15 + 11;
      for (const x of xs) { const l = who(x), box = { id: x.id, x: M + 8, y: yy, w: c, h: ch }; o += room(x, box.x, yy, c, ch, f, { u: 1, id, edge: "thin", tone: l.t.tone, who: l.short }); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); yy += ch + 5; } y += h; }
    flush(); const q = shelf(w.teams.flatMap((t) => t.studies.filter(closed)).sort(doneFirst(by)), w.stages[w.stages.length - 1].name, 8, W - 8, 1, (x) => who(x).no); if (q) { o += shelved(q, y, W, 1, id, who, marks); y += q.h; } y += 16;
  }
  const l = legend(s, TITLE.slice(1), signs(s, id, false), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
