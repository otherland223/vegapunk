// Harbour: each lab has a pier, and a project lies the further out the longer nothing has happened to it. README.md has the idea.
import { chip, chipWide, codeText, codeWide, esc, hatching, headline, inOrder, keys, legend, n, none, open, path, pen, plate, plateHigh, plateSays, plural, rect, span, stateWord, teams, text, wide, wrap, type Door, type Draw, type Key, type Mark, type Size, type State, type Study, type Team } from "../kit.ts";
import { BOW, HIGH, NOW, LEVELS, PAD, plan, shipWide, type Level, type Plan, type Ship, type Words } from "./plan.ts";

const M = 2, Q = 8, NONE = "Each lab gets a pier here, and its projects lie along it.", DAY = 86400, HEAD = "No change for";
// how far out: for how long nothing has changed. An agent at work changes something now, and what waits for you has not changed since it asked
const WHEN: [name: string, days: number][] = [["Less than a day", 1], ["1 to 3 days", 4], ["4 to 7 days", 8], ["1 to 4 weeks", 29], ["Over 4 weeks", Infinity]], NEVER = "Not known";
const moved = (x: Study, now: number) => (x.state === "run" ? now : (x.state === "wait" ? x.since : 0) || x.last), column = (x: Study, now: number) => { const t = moved(x, now); return t ? WHEN.findIndex(([, d]) => (now - t) / DAY < d) : WHEN.length; };
const ago = (x: Study, now: number) => (x.state === "run" ? "now" : moved(x, now) ? now - moved(x, now) < 60 ? "just now" : span(now - moved(x, now)).replace(/^(\d+) minutes?$/, "$1 min") : "");
const label = (s: State) => { const h = headline(s); return `A harbour with a pier for each lab: the further out a project lies, the longer nothing has happened to it. ${plural(s.labs.length, "pier")}. ${h.waits}. ${h.runs}.`; };
const TITLE = ["Each ship is a project. The further out it lies, the longer nothing has happened to it.", "The further out a ship lies, the longer nothing has happened to it."];
const signs = (s: State, id: string): Key[] => { const k = keys(s, id), xs = [...s.labs.flatMap((l) => l.studies), ...s.outside]; return [k.wait, ["works now", (x, y, u) => rect(x + 7 * u, y - 8 * u, 8 * u, 8 * u, "now"), xs.some((x) => x.state === "run")], ["finished", (x, y, u) => rect(x, y - 11 * u, 22 * u, 13 * u, "key shut"), xs.some((x) => x.state === "done")], k.over]; };
const fleet = (s: State): Team[] => [...teams(s), ...(s.outside.length ? [{ name: "Made outside", note: "", tone: "", own: false, busy: false, stages: [], studies: s.outside }] : [])];
// one ship: a box with a step for its bow, which points out to sea. First the code and the time, because the time is what this picture is about
function ship(x: Study, X: number, y: number, w: number, h: number, q: Words, l: Level, topic: boolean, stage: Ship["stage"], u: number, id: string): string {
  const up = Math.min(h * 0.28, 14 * u), more = stage === "below", b = y + (l.lines === 1 ? (more ? 15 * u : h / 2 + 4.6 * u) : (l.lines === 2 ? 14 : 15) * u), P = PAD * u, c = { wait: "need", run: "run", rest: "", done: "done", ended: "over" }[x.state]; let o = rect(X + w - 1, y + up, BOW * u - 1, h - 2 * up, "hull") + rect(X, y, w, h, "hull"), xx = X + P;
  if (x.state === "ended") o += rect(X + w - 15 * u, y + 1, 15 * u - 1, h - 2, "plain", ` fill="url(#${id}hatch)"`) + rect(X + 1, y + 16 * u, l.lines > 1 ? w - 2 : 0, h - 17 * u, "clear");
  if (x.state === "run") { o += rect(xx, b - 8 * u, 7 * u, 7 * u, "now beats"); xx += NOW * u; }
  o += codeText(xx, b, x, { size: 13 * u, weight: 700, cls: "code" }); xx += codeWide(x, 13 * u) + 6 * u; if (q.time) { o += text(xx, b, q.time, { size: 13 * u, weight: 600, cls: "time" }); xx += wide(q.time, 13 * u, 600) + 7 * u; }
  if (more) o += text(X + P, y + (l.lines === 1 ? 30 : 43) * u, q.stage, { size: 13 * u, cls: "quiet" }); else if (stage === "topic" && l.lines === 2) o += text(X + P + wide(q.topic, 13 * u) + 7 * u, y + 28 * u, q.stage, { size: 13 * u, cls: "quiet" }); else if (stage) o += text(xx + (stage === "topic" ? wide(q.topic, 13 * u) + 7 * u : 0), b, q.stage, { size: 13 * u, cls: "quiet" });
  if (topic && q.topic) o += l.lines === 1 ? text(xx, b, q.topic, { size: 13 * u, cls: "topic" }) : text(X + P, y + (l.lines === 2 ? 28 : 30) * u, q.topic, { size: 13 * u, cls: "topic" }); if (l.lines === 3) o += text(X + P, y + 45 * u, q.state, { size: 12 * u, weight: 600, cls: "state" });
  return `<g data-for="${x.id}" class="room ${c}">${o}<title>${esc(q.tip)}</title></g>`;
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  const ts = fleet(s), stage = new Map(ts.flatMap((t) => t.studies.map((x) => [x.id, t.stages[x.stage]?.name || ""]))), now = s.now, at = (x: Study) => column(x, now), order = (a: Study, b: Study) => (moved(b, now) || 0) - (moved(a, now) || 0) || (a.code < b.code ? -1 : 1);
  const words = (x: Study): Words => { const g = open(x) || x.state === "rest" ? stage.get(x.id) : ""; return { time: ago(x, now), topic: x.short, state: [stateWord(x), g].filter(Boolean).join(", "), stage: (open(x) || x.state === "rest" ? stage.get(x.id) : "") || "", tip: [x.title || x.short, stage.get(x.id)].filter(Boolean).join(", ") }; };
  if (size.phone) return phone(s, size, ts, at, order, words);
  const W = size.w - 2 * M, id = size.id, count = ts.reduce((a, t) => a + t.studies.length, 0), far = Math.max(2, ...ts.flatMap((t) => t.studies.map(at))), names = [...WHEN.map((w) => w[0]), NEVER].slice(0, far + 1), us = size.name === "large" ? [1.6, 1.4, 1.2, 1] : count < 12 ? [1.3, 1.15, 1] : count < 26 ? [1.15, 1] : [1]; let p: Plan | null = null;
  const title = (chips: boolean) => (s.stopped && chips ? [] : TITLE), high = (u: number, chips: boolean) => size.h - 2 * M - 12 * u - legend(s, title(chips), signs(s, id), M, 0, W, u).h;
  for (const l of LEVELS) for (const u of us) p ||= plan(s, ts, names, at, order, words, W - Q, high(u, false), l, u);
  const last = LEVELS[LEVELS.length - 1]; for (const tell of [true, false]) for (const [chips, even] of [[true, true], [false, false], [true, false]]) if (!chips || s.outside.length) p ||= plan(s, chips ? ts.filter((t) => t.own) : ts, names, at, order, words, W - Q, high(1, chips), last, 1, chips, even, tell);
  if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, side, level, cols } = p, marks: Mark[] = [], doors: Door[] = [], sx = M + side + Q, left = (i: number) => sx + cols.slice(0, i).reduce((a, b) => a + b, 0); let y = M + p.head, o = "", front = "", stubs = "", quay = "";
  p.names.forEach((t, i) => (o += t.map((v, j) => text(left(i) + 6 * u, M + p.head - (7 + (t.length - 1 - j) * 14) * u, v, { size: 12 * u, weight: 600 })).join("")));
  if (p.chips) { let x = M + 58 * u; o += text(M, M + 17 * u, "Outside", { size: 12 * u, cls: "quiet" }); for (const c of s.outside) { const w = chipWide(c, "bare", "") * u, box = { id: c.id, x, y: M + 1 * u, w, h: 23 * u }; front += chip(pen(u), c, x / u, box.y / u, w / u, 23, "bare", "", id); marks.push({ ...box, what: "study" }); x += w + 4 * u; } }
  else o += text(M + side - 6 * u, M + p.head - 7 * u, HEAD, { size: 12 * u, weight: 600, anchor: "end" }); const top = y;
  for (const t of p.piers) {
    const end = y + t.h; for (const c of t.ships) { const X = sx + c.dx - side, Y = y + c.dy; front += ship(c.x, X, Y, c.w, c.h, c.q, level, c.topic, c.stage, u, id); const box = { id: c.x.id, x: X, y: Y - u, w: c.w, h: c.h + 2 * u }; marks.push({ ...box, what: "study" }); if (c.x.state === "wait") marks.push({ ...box, what: "question" }); }
    const far1 = Math.max(0, ...t.ships.map((c) => sx + c.dx - side + c.w + BOW * u)); if (far1) front += path(`M${n(sx)} ${n(end)}H${n(far1)}`, "pier"); const rows = (wrap(t.team.name, side - 16 * u, 15 * u, 700).length * 17 + (wrap(t.team.note, side - 16 * u, 13 * u).length + wrap(plateSays(t.team)[0] || "", side - 16 * u, 13 * u).length) * 16 + 8) * u;
    // the counts stand there whole or not at all
    front += plate(M, y, side, t.h, rows > t.h ? { ...t.team, studies: [], busy: false } : t.team, u, true); quay += rect(M + side, y, Q, t.h, "halt");
    if (t.hall) { const k = t.doors.length; [...t.doors].sort((a, b) => a.dx - b.dx).forEach((c, i) => { const x = sx + c.dx - side + c.w / 2; stubs += rect(x - 10 * u, end - 1, 20 * u, 9 * u, "door"); doors.push({ id: c.x.id, x, y: end + 7 * u, lane: end + 7 * u + ((t.hall - 7 * u) * (i + 1)) / (k + 1) }); }); }
    y = end + t.hall;
  }
  const sea = rect(sx, top, W - side - Q, y - top + 4 * u, "hall") + cols.map((_, i) => (i ? path(`M${n(left(i))} ${n(top)}V${n(y + 4 * u)}`, "guide") : "")).join(""); y += 4 * u;
  const l = legend(s, title(p.chips), signs(s, id), M, y + 8 * u, W, u); return { h: y + 8 * u + l.h + M, label: label(s), svg: hatching(id) + sea + o + quay + front + (stubs ? `<g class="need">${stubs}</g>` : "") + l.svg, marks: inOrder(s, marks), doors };
};
// a phone: the piers one below the other, with a row for each time where a ship lies
function phone(s: State, size: Size, ts: Team[], at: (x: Study) => number, order: (a: Study, b: Study) => number, words: (x: Study) => Words): ReturnType<Draw> {
  const W = size.w - 2 * M, left = 92, id = size.id, marks: Mark[] = [], f = LEVELS[0]; let y = M, o = hatching(id) + text(M, y + 13, HEAD, { size: 13, weight: 600 }); y += 22;
  for (const t of ts) {
    const h = plateHigh(t.name, W, 1); o += plate(M, y, W, h, t, 1); y += h; const top = y; let ships = "";
    if (!t.studies.length) { o += rect(M, y, W, 40, "empty") + text(M + 8, y + 25, "No project yet", { size: 13, cls: "quiet" }); y += 56; continue; }
    [...WHEN.map((w) => w[0]), NEVER].forEach((name, i) => { const xs = t.studies.filter((x) => at(x) === i).sort(order); if (!xs.length) return; const R = W - left - 8 - 12; let yy = y + 7;
      for (const x of xs) { const box = { id: x.id, x: M + left + 8, y: yy, w: Math.min(R, Math.max(shipWide(x, words(x), f, true, 1), R)), h: HIGH[3] }; ships += ship(x, box.x, yy, box.w, box.h, words(x), f, true, "", 1, id); marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); yy += HIGH[3] + 6; }
      ships += wrap(name, left - 14, 13, 600).map((q, j) => text(M + 8, y + 22 + j * 15, q, { size: 13, weight: 600 })).join("") + (y > top ? path(`M${M} ${n(y)}h${W}`, "guide") : ""); y = yy + 1; });
    o += rect(M + left, top, W - left, y - top, "hall") + rect(M + left - 6, top, 6, y - top, "halt") + ships + rect(M, top, W, y - top, "frame"); y += 16;
  }
  const l = legend(s, TITLE.slice(1), signs(s, id), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
