// Metro map: each project is a line through the stages of its lab, with a loop for each time it was sent back. README.md has the idea.
import { chip, pen, codeText, codeWide, back, costWord, hatching, headline, inOrder, keys, legend, n, none, path, plate, plateHigh, plural, ranked, rect, room, stateWord, text, wide, wings, wrap, type Draw, type Key, type Mark, type Size, type State, type Study, type Team } from "../kit.ts";
import { lean, plan, type Net, type Plan } from "./plan.ts";

const M = 2, NONE = "Each project gets a line here, with a station for each stage of its work.";
const label = (s: State) => { const h = headline(s); return `A map with a line for each project and a station for each stage of its work: ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "line")} in ${plural(s.labs.length, "lab")}. ${h.waits}. ${h.runs}.`; };
const dot = (x: number, y: number, r: number, c: string) => `<circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" class="${c}"/>`;
const kind = (x: Study) => ({ wait: "need", run: "run", rest: "", done: "done", ended: "over" })[x.state];
// how often work was sent back at a station: one ring or two on the line, from three on a ring with the number. side: where the project stands its
// sign has the place, so the rings stand behind it (1), or before it at the last station (-1)
function loops(k: number, x: number, y: number, side: -1 | 0 | 1, r: number, u: number): string {
  if (!k) return ""; const step = 2 * r + 2.5 * u, w = k > 2 ? ringOf(k, u) : 2 * r + (k - 1) * step, X = x + side * (11.5 * u + w / 2); if (k > 2) return counter(k, X, y, u);
  return Array.from({ length: k }, (_, i) => dot(X + (i - (k - 1) / 2) * step, y, r, "ring")).join("");
}
const ringOf = (k: number, u: number) => wide(String(k), 12 * u, 700) + 10 * u;
const counter = (k: number, x: number, y: number, u: number) => { const w = ringOf(k, u), h = 17 * u; return `<rect x="${n(x - w / 2)}" y="${n(y - h / 2)}" width="${n(w)}" height="${n(h)}" rx="${n(h / 2)}" class="ring count"/>` + text(x, y + 4.2 * u, String(k), { size: 12 * u, weight: 700, anchor: "middle" }); };
// one line: from the left to the station where the project is. The stations before it are passed, those after it are small points
function line(x: Study, stops: number[], y: number, from: number, rh: number, u: number, id: string): string {
  const at = Math.min(x.stage, stops.length - 1), X = stops[at], r = Math.min(5.5 * u, rh / 4); let o = stops.slice(at + 1).map((q) => dot(q, y, 2 * u, "later")).join("");
  o += path(`M${n(from)} ${n(y)}H${n(X)}`, `track${x.state === "run" ? " flows moves" : ""}`) + stops.slice(0, at).map((q) => dot(q, y, 3 * u, "stop")).join("") + x.rounds.map((k, i) => (i <= at ? loops(k, stops[i], y, i !== at ? 0 : i === stops.length - 1 ? -1 : 1, r, u) : "")).join("");
  if (x.state === "ended") return o + halted(X, y, u, id);
  return o + (x.state === "wait" ? rect(X - 9 * u, y - 7 * u, 18 * u, 14 * u, "door") : x.state === "done" ? rect(X - 3 * u, y - 8 * u, 6 * u, 16 * u, "halt") : x.state === "run" ? dot(X, y, 6 * u, "here1") : rect(X - 5.5 * u, y - 5.5 * u, 11 * u, 11 * u, "here0"));
}   // idle is an empty room, so that no circle but a ring means sent back
const halted = (x: number, y: number, u: number, id: string) => rect(x - 7 * u, y - 7 * u, 14 * u, 14 * u, "here0") + rect(x - 7 * u, y - 7 * u, 14 * u, 14 * u, "end", ` fill="url(#${id}hatch)"`);
// the finished and the ended projects of a lab: their plates where the others have their names, and one line with the returns of all of them
function shut(b: Net["blocks"][number], stops: number[], y: number, x0: number, from: number, rh: number, u: number, id: string, marks: Mark[]): string {
  const q = b.shut!, Y = y + q.y, done = q.xs.some((x) => x.state === "done"), last = stops.length - 1, at = done ? last : Math.max(...q.xs.map((x) => x.stage)), h = Math.min(rh - 3 * u, 24 * u), r = Math.min(5.5 * u, rh / 4); let o = "";
  if (stops.length) { o += stops.slice(at + 1).map((t) => dot(t, Y, 2 * u, "later")).join("") + path(`M${n(from)} ${n(Y)}H${n(stops[at])}`, "track") + stops.slice(0, at).map((t) => dot(t, Y, 3 * u, "stop")).join("") + stops.map((t, i) => loops(q.xs.reduce((a, x) => a + (x.rounds[i] || 0), 0), t, Y, done && i === last ? -1 : !done && i === at ? 1 : 0, r, u)).join("") + (done ? rect(stops[last] - 3 * u, Y - 8 * u, 6 * u, 16 * u, "halt") : halted(stops[at], Y, u, id)); }
  q.xs.forEach((x, i) => { const box = { id: x.id, x: x0 + (i % q.k) * (q.w + 4 * u), y: Y + Math.floor(i / q.k) * rh - h / 2, w: q.w, h }; o += chip(pen(u), x, box.x / u, box.y / u, q.w / u, h / u, "bare", "", id, x.state === "ended" ? b.team.stages[x.stage]?.name : ""); marks.push({ ...box, what: "study" }); });
  return o;
}
const signs = (s: State, id: string, one: boolean): Key[] => { const k = keys(s, id), xs = [...s.labs.flatMap((l) => l.studies)], has = (q: string) => xs.some((x) => x.state === q); return one ? [k.wait, k.run, k.over, ["a ring: how often work was sent back there", (x, y, u) => counter(4, x + 11 * u, y - 4 * u, u), xs.some(back)]] : [
  ["sent back once", (x, y, u) => path(`M${n(x)} ${n(y - 4 * u)}H${n(x + 22 * u)}`, "track") + dot(x + 11 * u, y - 4 * u, 5.5 * u, "ring"), xs.some(back)], ["sent back 4 times", (x, y, u) => counter(4, x + 11 * u, y - 4 * u, u), xs.some((x) => x.rounds.some((q) => q > 2))],
  ["waits for you", (x, y, u) => `<g class="need">${rect(x + 3 * u, y - 11 * u, 16 * u, 13 * u, "door")}</g>`, has("wait")], ["works now", (x, y, u) => dot(x + 11 * u, y - 5 * u, 6 * u, "here1"), has("run")], ["idle", (x, y, u) => rect(x + 5.5 * u, y - 10 * u, 11 * u, 11 * u, "here0"), has("rest")],
  ["finished", (x, y, u) => rect(x + 8 * u, y - 12 * u, 6 * u, 15 * u, "halt"), has("done")], ["ended early", (x, y, u) => rect(x + 4 * u, y - 11 * u, 14 * u, 13 * u, "end", ` fill="url(#${id}hatch)"`), has("ended")]]; };
const TITLE = (one: boolean) => (one ? ["Each line is a lab. Its projects stand at their stage."] : ["Each line is a project, each station a stage. A ring shows where reviewers sent the work back.", "Each line is a project and each station a stage of its work.", "Each line is a project."]);

const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  if (size.phone) return phone(s, size);
  const W = size.w - 2 * M, id = size.id, few = s.labs.reduce((a, l) => a + l.studies.length, 0), us = size.name === "large" ? [1.6, 1.4, 1.2, 1.1, 1] : few < 12 ? [1.3, 1.15, 1] : [1.1, 1]; let p: Plan | null = null;
  const title = (one: boolean, tight: boolean) => (tight && s.stopped ? [] : TITLE(one)), high = (u: number, one: boolean, tight = false) => size.h - 2 * M - 10 * u - legend(s, title(one, tight), signs(s, id, one), M, 0, W, u).h;
  for (const fold of [false, true]) for (const u of us) for (const q of [1, 2] as const) p ||= plan(s, W, high(u, false), u, q, fold); for (const fold of [false, true]) p ||= plan(s, W, high(1, false), 1, 0, fold);
  for (const [tight, count] of [[false, true], [false, false], [true, true], [true, false]]) for (const u of us) p ||= lean(s, W, high(u, true, tight), u, tight, count); if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, side } = p, marks: Mark[] = []; let y = M, o = "", front = "";
  for (const q of p.nets) {
    if (q.wing) { o += rect(M, y, W, q.head, "hall"); q.names.forEach((t, i) => { const live = q.wing!.teams.some((z) => z.studies.some((x) => x.stage === i && (x.state === "wait" || x.state === "run"))), low = Math.max(...q.names.map((z) => (z.low ? z.t.length : 0))), base = y + q.head - (7 + (q.total.length ? 15 : 0) + (t.low ? 0 : low * 14 + 4)) * u;
        if (!t.low) o += path(`M${n(M + q.stops[i])} ${n(base + 4 * u)}V${n(y + q.head - (q.total.length ? 17 * u : 0))}`, "guide"); o += t.t.map((v, j) => text(M + t.x, base - (t.t.length - 1 - j) * 14 * u, v, { size: 12 * u, weight: live ? 700 : 500, anchor: "middle", cls: live ? "" : "quiet" })).join(""); });
      const all = q.total.reduce((a, b) => a + b, 0), top = Math.max(...q.total), e = M + W - 8 * u, b0 = y + q.head - 6 * u; if (all) o += (p.chips.length && q === p.nets[0] ? "" : text(M + 8 * u, b0, "Sent back", { size: 12 * u, weight: 600 })) + q.total.map((k, i) => (k ? text(M + q.stops[i], b0, String(k), { size: 12 * u, weight: k === top ? 700 : 500, anchor: "middle" }) : "")).join("") + (p.back ? text(e - p.cost, b0, String(all), { size: 12 * u, weight: 700, anchor: "end" }) : "");
      if (!p.one && q === p.nets[0]) o += (p.cost ? text(e, b0, "Cost", { size: 12 * u, anchor: "end", cls: "quiet" }) : "") + (p.back ? text(e - p.cost, b0 - 15 * u, "In all", { size: 12 * u, anchor: "end", cls: "quiet" }) : ""); }
    if (q === p.nets[0] && p.chips.length) { let x = M + 68 * u; front += text(M + 8 * u, y + q.head - 10 * u, "Outside", { size: 12 * u, cls: "quiet" }); for (const c of p.chips) { const w = codeWide(c, 13 * u) + 12 * u, box = { id: c.id, x, y: y + q.head - 26 * u, w, h: 21 * u }; front += room(c, x, box.y, w, box.h, { cost: false, topic: 0, state: false, back: false, small: true }, { u, id, edge: "wall" }); marks.push({ ...box, what: "study" }); x += w + 4 * u; } }
    y += q.head;
    for (const b of q.blocks) {
      o += rect(M + side, y, W - side, b.h, "ground") + q.stops.map((x) => path(`M${n(M + x)} ${n(y)}v${n(b.h)}`, "guide")).join("");
      const x00 = M + side + 8 * u; if (b.shut) front += (q.stops.length ? rect(M + side, y + b.shut.y - p.rh / 2, W - side, b.shut.lines * p.rh, "hall") : "") + shut(b, q.stops.map((t) => M + t), y, x00, x00 + p.code + p.topic, p.rh, u, id, marks);
      if (p.one) front += full(b, q, y, u, id, marks, side, p.chips.length > 0); else for (const r of b.rows) { const Y = y + r.y, x = r.x, lines = (ts: string[], X: number, c: string, weight: 500 | 700) => ts.map((t, i) => text(X, Y + (4.6 + (i - (ts.length - 1) / 2) * 15) * u, t, { size: 13 * u, weight, cls: c })).join(""), x0 = M + side + 8 * u, end = M + W - 8 * u, xs = end - p.cost - p.back - p.state;
        const own = q.wing ? line(x, q.stops.map((t) => M + t), Y, x0 + p.code + p.topic, p.rh, u, id) : ""; front += `<g data-for="${x.id}" class="row ${kind(x)}">${rect(M + side + 1.5, Y - p.rh / 2, W - side - 3, p.rh, "strip")}${own}${codeText(x0, Y + 5.2 * u, x, { size: 15 * u, weight: 700, cls: "code" })}${lines(r.topic, x0 + Math.max(p.code, codeWide(x, 15 * u) + 8 * u), "topic", 500)}${p.state ? lines(r.state, xs, "state", 700) : ""}${back(x) ? text(end - p.cost, Y + 4.4 * u, String(back(x)), { size: 12 * u, weight: 600, anchor: "end" }) : ""}${p.cost ? text(end, Y + 4.4 * u, costWord(x), { size: 12 * u, anchor: "end", cls: "quiet" }) : ""}</g>`;
        const box = { id: x.id, x: M + side, y: Y - p.rh / 2, w: W - side, h: p.rh }; marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }
      front += rect(M, y, W, b.h, "frame") + plate(M, y, side, b.h, p.fold ? { ...b.team, own: b.team.own, studies: [], busy: false } : b.team, u, true); y += b.h;
    }
  }
  const l = legend(s, title(p.one, p.chips.length > 0), signs(s, id, p.one), M, y + 10 * u, W, u); return { h: y + 10 * u + l.h + M, label: label(s), svg: hatching(id) + o + front + rect(M, M, W, y - M, "frame") + l.svg, marks: inOrder(s, marks) };
};
function full(b: Net["blocks"][number], q: Net, y: number, u: number, id: string, marks: Mark[], side: number, tight: boolean): string {   // one line for the lab, its projects below their station
  const top = y + Math.min(...b.all.map((t) => t.dy), b.h - 14 * u) - (tight ? 10 : 13) * u; let o = "";
  if (q.wing) { const at = Math.max(0, ...b.team.studies.map((x) => x.stage)); o += path(`M${n(M + side)} ${n(top)}H${n(M + q.stops[at])}`, "track whole"); q.stops.forEach((x, i) => { const k = b.team.studies.reduce((a, z) => a + (z.rounds[i] || 0), 0); o += k ? counter(k, M + x, top, u) : dot(M + x, top, 3.4 * u, i <= at ? "stop" : "later"); }); }
  for (const t of b.all) { const box = { id: t.x.id, x: M + t.dx, y: y + t.dy, w: t.w, h: (tight ? 20 : 24) * u }; o += room(t.x, box.x, box.y, box.w, box.h, { cost: false, topic: 0, state: false, back: false, small: true }, { u, id, edge: "wall" }) + (t.x.state === "wait" ? `<g class="need">${rect(box.x + box.w - 9 * u, box.y + 4, 6 * u, box.h - 8, "door")}</g>` : ""); marks.push({ ...box, what: "study" }); if (t.x.state === "wait") marks.push({ ...box, what: "question" }); } return o;
}
// a phone: each project has its words and its line below them
function phone(s: State, size: Size): ReturnType<Draw> {
  const W = size.w - 2 * M, id = size.id, marks: Mark[] = [], by = ranked(s); let y = M, o = hatching(id);
  const out: Team = { name: "Made outside", note: "", tone: "", own: false, busy: false, stages: [], studies: s.outside };
  for (const t of [...wings(s).flatMap((w) => w.teams), ...(s.outside.length ? [out] : [])]) {
    const h = plateHigh(t.name, W, 1), top = y; o += plate(M, y, W, h, t, 1); y += h; const seg = (W - 24) / Math.max(1, t.stages.length), stops = t.stages.map((_, i) => M + 12 + (i + 0.7) * seg);
    if (!t.studies.length) { o += text(M + 8, y + 25, "No project yet", { size: 13, cls: "quiet" }); y += 40; }
    [...t.studies].sort(by).forEach((x, i) => {
      const cost = costWord(x), said = [t.own && t.stages[x.stage].name !== stateWord(x) ? t.stages[x.stage].name : "", back(x) ? `${back(x)}× back` : ""].filter(Boolean).join(", "), state = stateWord(x), topic = wrap(x.short, W - 24 - codeWide(x, 15) - wide(cost, 12) - 16, 13), two = wide(state, 13, 700) + 10 + wide(said, 12) <= W - 16, high = 22 + Math.max(1, topic.length) * 15 - 15 + 18 + (two || !said ? 0 : 15) + (t.own ? 26 : 6), box = { id: x.id, x: M, y, w: W, h: high };
      let q = rect(M, y, W, high, "ground") + (i ? path(`M${M} ${n(y)}h${W}`, "guide") : "") + codeText(M + 8, y + 19, x, { size: 15, weight: 700, cls: "code" }) + topic.map((v, j) => text(M + 16 + codeWide(x, 15), y + 19 + j * 15, v, { size: 13, cls: "topic" })).join("") + text(M + W - 8, y + 19, cost, { size: 12, anchor: "end", cls: "quiet" }), yy = y + 22 + Math.max(0, topic.length - 1) * 15 + 14;
      q += text(M + 8, yy, state, { size: 13, weight: 700, cls: "state" }) + (said ? text(M + 8 + (two ? wide(state, 13, 700) + 8 : 0), yy + (two ? 0 : 15), said, { size: 12, cls: "quiet" }) : ""); if (t.own) q += line(x, stops, y + high - 13, M + 8, 24, 1, id);
      o += `<g data-for="${x.id}" class="row ${kind(x)}">${q}</g>`; marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); y += high; });
    o += rect(M, top + h, W, y - top - h, "frame"); y += 16;
  }
  const l = legend(s, TITLE(false), signs(s, id, false), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
