// Harbour: each lab has a pier, and a project lies the further out the longer nothing has happened to it. README.md has the idea.
import { door, grid, hatching, headline, inOrder, keys, legend, n, none, open, path, plate, plateHigh, plural, ranked, rect, resting, room, roomHigh, roomWide, span, teams, text, wrap, type Door, type Draw, type Grid, type GridMode, type Key, type Mark, type Says, type Size, type State, type Study, type Team } from "../kit.ts";
import { dense } from "./dense.ts";

const M = 2, NONE = "Each lab gets a pier here, and its projects lie along it.", DAY = 86400;
// how far out: the time since something happened. An agent at work counts as now, and what waits for you has stood still since then
const WHEN: [name: string, days: number][] = [["Today", 1], ["1 to 3 days", 4], ["4 to 7 days", 8], ["1 to 4 weeks", 29], ["Over 4 weeks", Infinity]], NEVER = "Not known";
const moved = (x: Study, now: number) => (x.state === "run" ? now : (x.state === "wait" ? x.since : 0) || x.last), column = (x: Study, now: number) => { const t = moved(x, now); return t ? WHEN.findIndex(([, d]) => (now - t) / DAY < d) : WHEN.length; };
const ago = (x: Study, now: number) => (x.state === "run" ? "now" : moved(x, now) ? span(now - moved(x, now)).replace(/^(\d+) (minute|hour|day)s?$/, (_, k, w) => `${k} ${w === "minute" ? "min" : w}${w === "minute" || k === "1" ? "" : "s"}`) : "");
const label = (s: State) => { const h = headline(s); return `A harbour with a pier for each lab: the further out a project lies, the longer nothing has happened to it. ${plural(s.labs.length, "pier")}. ${h.waits}. ${h.runs}.`; };
const TITLE = ["Each ship is a project. The further out it lies, the longer nothing has happened to it.", "The further out a ship lies, the longer nothing has happened to it."];
const says = (cost: Says["cost"], topic: number, state: Says["state"], back: boolean): Says => ({ cost, topic, state, back, who: true });
const MODES: GridMode[] = [says("below", 3, true, true), says("below", 2, true, false), says(false, 3, true, false), says(false, 2, "answers", false), says(false, 3, "answers", false), says(false, 2, false, false), says(false, 0, true, false)].map((f) => ({ f, squeeze: false }));
const signs = (s: State, id: string, back: boolean): Key[] => { const k = keys(s, id); return [k.wait, k.run, k.over, ...(back ? [k.back] : [])]; };
const fleet = (s: State): Team[] => [...teams(s), ...(s.outside.length ? [{ name: "Made outside", note: "", tone: "", own: false, busy: false, stages: [], studies: s.outside }] : [])];
// one ship: a room with a step for its bow, which points out to sea
function ship(x: Study, X: number, y: number, w: number, h: number, f: Says, u: number, id: string, who: string): string {
  const b = (f.small ? 4 : 6) * u, up = Math.min(h * 0.28, 14 * u); return `<g data-for="${x.id}" class="${x.state === "wait" ? "need" : ""}">${rect(X + w - 1, y + up, b + 1, h - 2 * up, "thin ground")}</g>` + room(x, X, y, w, h, f, { u, id, edge: "thin", who });
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  const ts = fleet(s), stage = new Map(ts.flatMap((t) => t.studies.map((x) => [x.id, t.stages[x.stage]?.name || ""]))), still = resting(ts.flatMap((t) => t.studies)), sayOf = (x: Study, f: Says): Says => ({ ...f, stage: open(x) || still.includes(x) || (f.cost && x.state !== "done") ? stage.get(x.id) : "" });
  if (size.phone) return phone(s, size, ts, sayOf);
  const W = size.w - 2 * M, id = size.id, count = ts.reduce((a, t) => a + t.studies.length, 0), far = Math.max(2, ...ts.flatMap((t) => t.studies.map((x) => column(x, s.now)))), names = [...WHEN.map((w) => w[0]), NEVER].slice(0, far + 1), us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : count < 12 ? [1.3, 1.15, 1] : count < 26 ? [1.15, 1] : [1]; let p: Grid | null = null;
  const title = (f: Says) => (s.stopped && f.small ? [] : TITLE), Q = 8, high = (f: Says, u: number) => size.h - 2 * M - 12 * u - legend(s, title(f), signs(s, id, f.back), M, 0, W, u).h;
  for (const m of MODES) for (const u of us) p ||= grid(s, [{ names, teams: ts }], { at: (x) => column(x, s.now), who: (x) => ago(x, s.now), pad: { w: 18, h: 12 }, says: sayOf }, W - Q, high(m.f, u), m, u);
  const small: Says = { cost: false, topic: 0, state: false, back: false, small: true }; let chips = false; for (const c of s.outside.length ? [false, true] : [false]) for (const u of us) if (!p && (p = dense(s, c ? ts.filter((t) => t.own) : ts, names, (x) => column(x, s.now), sayOf, W - Q, high(small, u), c, u))) chips = c;
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, f, side } = p, q = p.sheets[0], marks: Mark[] = [], doors: Door[] = [], sx = M + side + Q, left = (i: number) => sx + q.cols.slice(0, i).reduce((a, b) => a + b, 0), gap = (f.small ? 2 : 5) * u; let y = M + q.head, o = "", front = "", stubs = "";
  q.names.forEach((t, i) => (o += t.map((v, j) => text(left(i) + 6 * u, M + q.head - (7 + (t.length - 1 - j) * 14) * u, v, { size: 12 * u, weight: 600 })).join("")));
  if (chips) { let x = M + 58 * u; o += text(M, M + 17 * u, "Outside", { size: 12 * u, cls: "quiet" }); for (const c of s.outside) { const w = roomWide(c, small, u), box = { id: c.id, x, y: M + 2 * u, w, h: 21 * u }; front += room(c, x, box.y, w, box.h, small, { u, id, edge: "thin" }); marks.push({ ...box, what: "study" }); x += w + 4 * u; } }
  else o += text(M + side - 6 * u, M + q.head - 7 * u, "Last moved", { size: 12 * u, anchor: "end", cls: "quiet" }); const top = y;
  for (const t of q.rows) {
    const end = y + t.h; for (const c of t.cells) { const g = sayOf(c.x, f), w = c.w - (f.small ? 11 : 18) * u, low = y + c.dy + c.h - gap, h = f.small ? 21 * u : roomHigh(c.x, w, g, u), box = { id: c.x.id, x: sx + c.dx - side + (f.small ? 3 : 5) * u, y: low - h, w, h }; front += ship(c.x, box.x, box.y, w, h, g, u, id, ago(c.x, s.now)); marks.push({ ...box, what: "study" }); if (c.x.state === "wait") marks.push({ ...box, what: "question" }); }
    const last = Math.max(0, ...t.cells.map((c) => sx + c.dx - side + c.w)); if (last) front += path(`M${n(sx)} ${n(end)}H${n(last)}`, "pier"); front += plate(M, y, side, t.h, t.team, u, true);
    if (t.hall) { const k = t.doors.length; [...t.doors].sort((a, b) => a.dx - b.dx).forEach((c, i) => { const x = sx + c.dx - side + (c.w - 8 * u) / 2; stubs += door(x, end, u); doors.push({ id: c.x.id, x, y: end + 6, lane: end + 6 + ((t.hall - 6) * (i + 1)) / (k + 1) }); }); }
    y = end + t.hall;
  }
  const sea = rect(sx, top, W - side - Q, y - top + 4 * u, "hall") + q.cols.map((_, i) => (i ? path(`M${n(left(i))} ${n(top)}V${n(y + 4 * u)}`, "guide") : "")).join(""); y += 4 * u;
  let quay = "", yy = top; for (const t of q.rows) { quay += rect(M + side, yy, Q, t.h, "halt"); yy += t.h; if (t.hall) yy += t.hall; }
  const l = legend(s, title(f), signs(s, id, f.back), M, y + 8 * u, W, u); return { h: y + 8 * u + l.h + M, label: label(s), svg: hatching(id) + sea + o + quay + front + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: the piers one below the other, with a row for each distance where a ship lies
function phone(s: State, size: Size, ts: Team[], sayOf: (x: Study, f: Says) => Says): ReturnType<Draw> {
  const W = size.w - 2 * M, left = 92, id = size.id, marks: Mark[] = [], by = ranked(s), f = says("below", 3, true, true); let y = M, o = hatching(id);
  for (const t of ts) {
    const h = plateHigh(t.name, W, 1); o += plate(M, y, W, h, t, 1); y += h; const top = y; let ships = "";
    if (!t.studies.length) { o += rect(M, y, W, 40, "empty") + text(M + 8, y + 25, "No project yet", { size: 13, cls: "quiet" }); y += 56; continue; }
    [...WHEN.map((w) => w[0]), NEVER].forEach((name, i) => { const xs = t.studies.filter((x) => column(x, s.now) === i).sort(by); if (!xs.length) return; const R = W - left - 12, min = Math.max(...xs.map((x) => roomWide(x, sayOf(x, f), 1, ago(x, s.now)))) + 14, k = Math.max(1, Math.min(xs.length, Math.floor(R / min))), w = R / k - 14; let yy = y + 7;
      for (let j = 0; j < xs.length; j += k) { const r = xs.slice(j, j + k), high = Math.max(...r.map((x) => roomHigh(x, w, sayOf(x, f), 1))); r.forEach((x, z) => { const box = { id: x.id, x: M + left + 8 + z * (w + 14), y: yy, w, h: high }; ships += ship(x, box.x, yy, w, high, sayOf(x, f), 1, id, ago(x, s.now)); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }); yy += high + 7; }
      ships += wrap(name, left - 14, 13, 600).map((q, j) => text(M + 8, y + 22 + j * 15, q, { size: 13, weight: 600 })).join("") + (y > top ? path(`M${M} ${n(y)}h${W}`, "guide") : ""); y = yy; });
    o += rect(M + left, top, W - left, y - top, "hall") + rect(M + left - 6, top, 6, y - top, "halt") + ships + rect(M, top, W, y - top, "frame"); y += 16;
  }
  const l = legend(s, TITLE.slice(1), signs(s, id, true), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
