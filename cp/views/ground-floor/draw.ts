// Ground floor: the stages are rooms along a hall, and the projects of all labs stand in them. README.md has the idea.
import { board, door, hatching, headline, inOrder, keys, labNames, legend, n, none, open, path, plural, rect, room, roomHigh, roomWide, text, wide, wings, wrap, type Door, type Draw, type LabName, type Key, type Mark, type Says, type Size, type State, type Study, type Wing } from "../kit.ts";
import { beside, MODES, plan, type Place, type Plan } from "./plan.ts";

const M = 2, NONE = "Each stage of the work gets a room here, and the projects of all labs stand in it.";
const label = (s: State) => { const h = headline(s); return `A floor plan with a room for each stage of the work, where the projects of all labs stand: ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "project")}. ${h.waits}. ${h.runs}.`; };
const TITLE = ["Each hall is one kind of lab, and labs of one kind go through the same stages. Each room is a stage.", "Each room is a stage of the work. The projects of all labs stand in it."];
const signs = (s: State, id: string, back: boolean): Key[] => { const k = keys(s, id); return [["an empty room", (x, y, u) => rect(x, y - 11 * u, 22 * u, 13 * u, "key dark"), true], k.wait, k.run, k.over, ...(back ? [k.back] : [])]; };
function chamber(r: Place, y: number, h: number, f: Says, u: number, id: string, who: (x: Study) => LabName, marks: Mark[]): string {
  const x = M + r.x, top = f.small ? 16 : 19, live = r.cards.some((c) => open(c.x)); let o = rect(x, y, r.w, h, r.n ? "wall floor" : "wall dark") + r.name.map((t, i) => text(x + 6 * u, y + (top + i * 15) * u, t, { size: 13 * u, weight: live ? 700 : 500, cls: r.n ? "" : "quiet" })).join("");
  const last = r.name[r.name.length - 1] || "", w1 = wide(last, 13 * u, live ? 700 : 500), c = String(r.n); if (r.n > 1 && r.w > w1 + wide(c, 13 * u) + 26 * u) o += text(x + r.w - 7 * u, y + (top + (r.name.length - 1) * 15) * u, c, { size: 13 * u, anchor: "end", cls: "quiet" });
  for (const q of r.cards) { const l = who(q.x), box = { id: q.x.id, x: x + q.dx, y: y + q.dy, w: q.w, h: q.h }; o += room(q.x, box.x, box.y, q.w, q.h, f, { u, id, edge: "thin", tone: l.t.tone, who: f.small ? l.no : l.short }); marks.push({ ...box, what: "study" }); if (q.x.state === "wait") marks.push({ ...box, what: "question" }); } return o;
}
// the signs of the labs that work in a hall, on the wall above its rooms. What was made outside of all labs stands beside the first
function labsOf(s: State, ls: LabName[], w: Wing, x: number, y: number, W: number, u: number, nos: boolean, id: string, marks: Mark[]): { svg: string; h: number } {
  const here = w.teams.map((t): LabName => ({ ...ls.find((l) => l.t.name === t.name)!, t })), first = wings(s)[0].stages === w.stages;
  // the first plate says what kind of lab works here: labs of one kind go through the same stages. On a phone it lies above the signs
  const lab = s.labs.find((q) => q.stages === w.stages)!, kind = lab.kind || "", title = kind ? `${kind}${/s$/.test(kind) ? "" : here.length === 1 ? " lab" : " labs"}` : "", more = `${w.stages.length} stages`, line = wide(title, 15 * u, 700) + 10 * u + wide(more, 13 * u) + 16 * u, over = line > W * 0.3, pw = title && !over ? line : 0, head = title && over ? 28 * u : 0;
  const key = (l: LabName) => s.labs.find((q) => q.name === l.t.name && q.stages === l.t.stages)!.key, b = board({ ...s, outside: first ? s.outside : [] }, here.map((l) => ({ ...l, t: { ...l.t, note: kind ? "" : l.t.note } })), x + pw, y + head, W - pw, u, nos, id, marks, key), h = head || b.h, base = y + h / 2 + 5 * u;
  const sign = title ? rect(x, y, over ? W : pw, h, "plate out") + text(x + 8 * u, base, title, { size: 15 * u, weight: 700 }) + text(x + (over ? W : pw) - 8 * u, base, more, { size: 13 * u, anchor: "end" }) : ""; return { svg: sign + b.svg, h: head + b.h };
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  const ls = labNames(s), of = new Map(ls.flatMap((l) => l.t.studies.map((x) => [x.id, l]))), who = (x: Study) => of.get(x.id)!; if (size.phone) return phone(s, size, ls, who);
  const W = size.w - 2 * M, id = size.id, few = of.size, us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : few < 12 ? [1.3, 1.15, 1] : few < 26 ? [1.1, 1] : [1]; let p: Plan | null = null;
  for (const f of MODES) for (const u of us) { if (p) continue; const key = legend(s, s.stopped && f.small ? [] : TITLE, signs(s, id, f.back), M, 0, W, u).h + 10 * u; p = plan(s, W, size.h - 2 * M - key, f, u, (x) => (f.small ? who(x).no : who(x).short), (w) => labsOf(s, ls, w, M, 0, W, u, !!f.small, id, []).h); }
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, f } = p, marks: Mark[] = [], doors: Door[] = []; let y = M, o = "", stubs = "";
  for (const q of p.floors) {
    o += labsOf(s, ls, q.wing, M, y, W, u, !!f.small, id, marks).svg; y += q.head;
    const y1 = y + q.up.h, y2 = y1 + q.hall; if (q.hall) o += rect(M, y1, W, q.hall, "hall"); for (const r of q.up.rooms) o += chamber(r, y, q.up.h, f, u, id, who, marks); for (const r of q.down?.rooms || []) o += chamber(r, y2, q.down!.h, f, u, id, who, marks);
    if (!q.down && q.hall) o += path(`M${n(M)} ${n(y1)}V${n(y2)}H${n(M + W)}V${n(y1)}`, "line");
    const at = (rs: Place[]) => rs.flatMap((r) => { const w = r.cards.filter((c) => c.x.state === "wait").sort((a, b) => a.dx - b.dx || a.dy - b.dy); return w.map((c, i) => ({ id: c.x.id, x: M + r.x + (r.w * (i + 1)) / (w.length + 1), wide: Math.min(20 * u, (0.65 * r.w) / (w.length + 1)) })); }), up = at(q.up.rooms), down = at(q.down?.rooms || []), k = up.length + down.length, step = Math.min(8 * u, (q.hall - 14) / Math.max(1, k)), first = y1 + (q.hall - (k - 1) * step) / 2;
    up.forEach((d, i) => { stubs += door(d.x, y1, u, d.wide); doors.push({ id: d.id, x: d.x, y: y1 + 6, lane: first + i * step }); }); down.forEach((d, i) => { stubs += door(d.x, y2, u, d.wide); doors.push({ id: d.id, x: d.x, y: y2 - 6, lane: first + (k - 1 - i) * step }); });
    y = y2 + (q.down?.h || 0) + p.gap;
  }
  y -= p.gap; const l = legend(s, s.stopped && f.small ? [] : TITLE, signs(s, id, f.back), M, y + 10 * u, W, u);
  return { h: y + 10 * u + l.h + M, label: label(s), svg: hatching(id) + o + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: one room below the other, and the empty ones in one line
function phone(s: State, size: Size, ls: LabName[], who: (x: Study) => LabName): ReturnType<Draw> {
  const W = size.w - 2 * M, id = size.id, marks: Mark[] = [], by = beside(s), f: Says = { cost: "below", topic: 3, state: true, back: true, head: true, who: true }; let y = M, o = hatching(id);
  for (const w of wings(s)) {
    const top = labsOf(s, ls, w, M, y, W, 1, false, id, marks); o += top.svg; y += top.h;
    let empty: string[] = []; const flush = () => { if (!empty.length) return; const t = wrap(`Empty: ${empty.join(", ")}`, W - 16, 13); o += rect(M, y, W, t.length * 16 + 12, "wall dark") + t.map((q, i) => text(M + 8, y + 19 + i * 16, q, { size: 13, cls: "quiet" })).join(""); y += t.length * 16 + 12; empty = []; };
    w.stages.forEach((g, i) => { const xs = w.teams.flatMap((t) => t.studies.filter((x) => x.stage === i)).sort(by); if (!xs.length) { empty.push(g.name); return; } flush();
      const cw = Math.max(...xs.map((x) => roomWide(x, f, 1, who(x).short))), k = Math.max(1, Math.min(xs.length, Math.floor((W - 12 + 6) / (cw + 6)), 3)), c = (W - 16 + 6) / k - 6, name = wrap(`${i + 1}. ${g.name}`, W - 60, 13, 700), rs: { xs: Study[]; h: number }[] = []; for (let j = 0; j < xs.length; j += k) { const q = xs.slice(j, j + k); rs.push({ xs: q, h: Math.max(...q.map((x) => roomHigh(x, c, f, 1))) }); }
      const h = name.length * 15 + 11 + rs.reduce((a, r) => a + r.h + 6, 0) + 3; o += rect(M, y, W, h, "wall floor") + name.map((q, j) => text(M + 8, y + 18 + j * 15, q, { size: 13, weight: 700 })).join("") + (xs.length > 1 ? text(M + W - 8, y + 18, plural(xs.length, "project"), { size: 12, anchor: "end", cls: "quiet" }) : ""); let yy = y + name.length * 15 + 11;
      for (const r of rs) { r.xs.forEach((x, j) => { const l = who(x), box = { id: x.id, x: M + 8 + j * (c + 6), y: yy, w: c, h: r.h }; o += room(x, box.x, yy, c, r.h, f, { u: 1, id, edge: "thin", tone: l.t.tone, who: l.short }); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }); yy += r.h + 6; } y += h; });
    flush(); y += 16;
  }
  const l = legend(s, TITLE.slice(1), signs(s, id, true).slice(1), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
