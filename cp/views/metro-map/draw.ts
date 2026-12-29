// Metro map: each project is a line through the stages of its lab, with a loop for each time it was sent back. README.md has the idea.
import { back, costWord, hatching, headline, inOrder, keys, legend, n, none, path, plate, plateHigh, plural, ranked, rect, room, stateWord, text, wide, wings, wrap, type Draw, type Key, type Mark, type Size, type State, type Study, type Team } from "../kit.ts";
import { lean, plan, type Net, type Plan } from "./plan.ts";

const M = 2, NONE = "Each project gets a line here, with a station for each stage of its work.";
const label = (s: State) => { const h = headline(s); return `A map with a line for each project and a station for each stage of its work: ${plural(s.labs.reduce((a, l) => a + l.studies.length, 0), "line")} in ${plural(s.labs.length, "lab")}. ${h.waits}. ${h.runs}.`; };
const dot = (x: number, y: number, r: number, c: string) => `<circle cx="${n(x)}" cy="${n(y)}" r="${n(r)}" class="${c}"/>`;
const kind = (x: Study) => ({ wait: "need", run: "run", rest: "", done: "done", ended: "over" })[x.state];
// loops on the line before a station, one for each time. Too many for the place: one ring with their number
function loops(k: number, x: number, y: number, free: number, r: number, u: number): string {
  if (!k) return ""; const step = k > 1 ? Math.min(2 * r + 1, (free - 2 * r) / (k - 1)) : 0; if (k > 1 && step < 2.3 * u) return counter(k, x - free / 2, y, u);
  return Array.from({ length: k }, (_, i) => dot(x - r - (k - 1 - i) * step, y - r, r, "ring")).join("");
}
const counter = (k: number, x: number, y: number, u: number) => { const w = wide(String(k), 12 * u, 700) + 10 * u, h = 17 * u; return `<rect x="${n(x - w / 2)}" y="${n(y - h / 2)}" width="${n(w)}" height="${n(h)}" rx="${n(h / 2)}" class="ring count"/>` + text(x, y + 4.2 * u, String(k), { size: 12 * u, weight: 700, anchor: "middle", cls: "code" }); };
// one line: from the left to the station where the project is. The stations before it are passed, those after it are small points
function line(x: Study, stops: number[], y: number, from: number, rh: number, u: number, id: string): string {
  const at = Math.min(x.stage, stops.length - 1), X = stops[at], r = Math.min(5.5 * u, rh / 4 - 1), seg = stops.length > 1 ? stops[1] - stops[0] : 60 * u; let o = stops.slice(at + 1).map((q) => dot(q, y, 2 * u, "later")).join("");
  o += path(`M${n(from)} ${n(y)}H${n(X)}`, `track${x.state === "run" ? " flows moves" : ""}`); x.rounds.forEach((k, i) => { if (k && i <= at) { const end = stops[i] - (i === at ? 9 : 6) * u, start = i ? stops[i - 1] + 6 * u : from; o += loops(k, end, y, Math.min(end - start, seg - 14 * u), r, u); } });
  o += stops.slice(0, at).map((q) => dot(q, y, 3.4 * u, "stop")).join("");
  if (x.state === "ended") return o + rect(X - 7 * u, y - 7 * u, 14 * u, 14 * u, "here0") + rect(X - 7 * u, y - 7 * u, 14 * u, 14 * u, "end", ` fill="url(#${id}hatch)"`);
  return o + (x.state === "wait" ? rect(X - 9 * u, y - 7 * u, 18 * u, 14 * u, "door") : x.state === "done" ? rect(X - 3 * u, y - 8 * u, 6 * u, 16 * u, "halt") : dot(X, y, 6 * u, x.state === "run" ? "here1" : "here0"));
}
const signs = (s: State, id: string, one: boolean): Key[] => { const k = keys(s, id), xs = [...s.labs.flatMap((l) => l.studies)], has = (q: string) => xs.some((x) => x.state === q); return one ? [k.wait, k.run, k.over, ["a ring: how often work was sent back there", (x, y, u) => counter(4, x + 11 * u, y - 4 * u, u), xs.some(back)]] : [
  ["a loop: sent back once at the next station", (x, y, u) => path(`M${n(x)} ${n(y - 1)}H${n(x + 22 * u)}`, "track") + [6, 12, 18].map((q) => dot(x + (q - 1) * u, y - 5.5 * u, 4.5 * u, "ring")).join(""), xs.some(back)],
  ["waits for you", (x, y, u) => `<g class="need">${rect(x + 3 * u, y - 11 * u, 16 * u, 13 * u, "door")}</g>`, has("wait")], ["works now", (x, y, u) => dot(x + 11 * u, y - 5 * u, 6 * u, "here1"), has("run")], ["idle", (x, y, u) => dot(x + 11 * u, y - 5 * u, 6 * u, "here0"), has("rest")],
  ["finished", (x, y, u) => rect(x + 8 * u, y - 12 * u, 6 * u, 15 * u, "halt"), has("done")], ["ended early", (x, y, u) => rect(x + 4 * u, y - 11 * u, 14 * u, 13 * u, "end", ` fill="url(#${id}hatch)"`), has("ended")]]; };
const TITLE = (one: boolean) => (one ? ["Each line is a lab. Its projects stand at the station of their stage."] : ["Each line is a project and each station a stage of its work.", "Each line is a project."]);

const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s));
  if (size.phone) return phone(s, size);
  const W = size.w - 2 * M, id = size.id, few = s.labs.reduce((a, l) => a + l.studies.length, 0), us = size.name === "large" ? [1.6, 1.4, 1.2, 1.1, 1] : few < 12 ? [1.3, 1.15, 1] : [1.1, 1]; let p: Plan | null = null;
  const title = (one: boolean, tight: boolean) => (tight && s.stopped ? [] : TITLE(one)), high = (u: number, one: boolean, tight = false) => size.h - 2 * M - 10 * u - legend(s, title(one, tight), signs(s, id, one), M, 0, W, u).h;
  for (const k of [[1, 2], [0]] as const) for (const u of us) for (const q of k) p ||= plan(s, W, high(u, false), u, q); for (const tight of [false, true]) for (const u of us) p ||= lean(s, W, high(u, true, tight), u, tight); if (!p) return { h: 40, label: label(s), svg: "", marks: [] };
  const { u, side } = p, marks: Mark[] = []; let y = M, o = "", front = "";
  for (const q of p.nets) {
    if (q.wing) { o += rect(M, y, W, q.head, "hall"); q.names.forEach((t, i) => { const live = q.wing!.teams.some((z) => z.studies.some((x) => x.stage === i && (x.state === "wait" || x.state === "run"))), low = Math.max(...q.names.map((z) => (z.low ? z.t.length : 0))), base = y + q.head - (7 + (t.low ? 0 : low * 14 + 4)) * u;
        if (!t.low) o += path(`M${n(M + q.stops[i])} ${n(base + 4 * u)}V${n(y + q.head)}`, "guide"); o += t.t.map((v, j) => text(M + t.x, base - (t.t.length - 1 - j) * 14 * u, v, { size: 12 * u, weight: live ? 700 : 500, anchor: "middle", cls: live ? "" : "quiet" })).join(""); });
      if (!p.one && q === p.nets[0]) { const e = M + W - 8 * u; o += text(e, y + q.head - 7 * u, "Cost", { size: 12 * u, anchor: "end", cls: "quiet" }) + (p.back ? text(e - p.cost, y + q.head - 7 * u, "Back", { size: 12 * u, anchor: "end", cls: "quiet" }) : ""); } }
    if (q === p.nets[0] && p.chips.length) { let x = M + 68 * u; front += text(M + 8 * u, y + q.head - 10 * u, "Outside", { size: 12 * u, cls: "quiet" }); for (const c of p.chips) { const w = wide(c.code, 13 * u, 700) + 12 * u, box = { id: c.id, x, y: y + q.head - 26 * u, w, h: 21 * u }; front += room(c, x, box.y, w, box.h, { cost: false, topic: 0, state: false, back: false, small: true }, { u, id, edge: "wall" }); marks.push({ ...box, what: "study" }); x += w + 4 * u; } }
    y += q.head;
    for (const b of q.blocks) {
      o += rect(M + side, y, W - side, b.h, "ground") + q.stops.map((x) => path(`M${n(M + x)} ${n(y)}v${n(b.h)}`, "guide")).join("");
      if (p.one) front += full(b, q, y, u, id, marks, side, p.chips.length > 0); else for (const r of b.rows) { const Y = y + r.y, x = r.x, lines = (ts: string[], X: number, c: string, weight: 500 | 700) => ts.map((t, i) => text(X, Y + (4.6 + (i - (ts.length - 1) / 2) * 15) * u, t, { size: 13 * u, weight, cls: c })).join(""), x0 = M + side + 8 * u, end = M + W - 8 * u, xs = end - p.cost - p.back - p.state;
        const own = q.wing ? line(x, q.stops.map((t) => M + t), Y, x0 + p.code + p.topic, p.rh, u, id) : ""; front += `<g data-for="${x.id}" class="row ${kind(x)}">${rect(M + side + 1.5, Y - p.rh / 2, W - side - 3, p.rh, "strip")}${own}${text(x0, Y + 5.2 * u, x.code, { size: 15 * u, weight: 700, cls: "code" })}${lines(r.topic, x0 + p.code, "topic", 500)}${lines(r.state, xs, "state", 700)}${back(x) ? text(end - p.cost, Y + 4.4 * u, `${back(x)}×`, { size: 12 * u, anchor: "end", cls: "quiet" }) : ""}${text(end, Y + 4.4 * u, costWord(x), { size: 12 * u, anchor: "end", cls: "quiet" })}</g>`;
        const box = { id: x.id, x: M + side, y: Y - p.rh / 2, w: W - side, h: p.rh }; marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); }
      front += rect(M, y, W, b.h, "frame") + plate(M, y, side, b.h, b.team, u, true); y += b.h;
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
      const cost = costWord(x), said = [t.own && t.stages[x.stage].name !== stateWord(x) ? t.stages[x.stage].name : "", back(x) ? `${back(x)}× back` : ""].filter(Boolean).join(", "), state = stateWord(x), topic = wrap(x.short, W - 24 - wide(x.code, 15, 700) - wide(cost, 12) - 16, 13), two = wide(state, 13, 700) + 10 + wide(said, 12) <= W - 16, high = 22 + Math.max(1, topic.length) * 15 - 15 + 18 + (two || !said ? 0 : 15) + (t.own ? 26 : 6), box = { id: x.id, x: M, y, w: W, h: high };
      let q = rect(M, y, W, high, "ground") + (i ? path(`M${M} ${n(y)}h${W}`, "guide") : "") + text(M + 8, y + 19, x.code, { size: 15, weight: 700, cls: "code" }) + topic.map((v, j) => text(M + 16 + wide(x.code, 15, 700), y + 19 + j * 15, v, { size: 13, cls: "topic" })).join("") + text(M + W - 8, y + 19, cost, { size: 12, anchor: "end", cls: "quiet" }), yy = y + 22 + Math.max(0, topic.length - 1) * 15 + 14;
      q += text(M + 8, yy, state, { size: 13, weight: 700, cls: "state" }) + (said ? text(M + 8 + (two ? wide(state, 13, 700) + 8 : 0), yy + (two ? 0 : 15), said, { size: 12, cls: "quiet" }) : ""); if (t.own) q += line(x, stops, y + high - 13, M + 8, 24, 1, id);
      o += `<g data-for="${x.id}" class="row ${kind(x)}">${q}</g>`; marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); y += high; });
    o += rect(M, top + h, W, y - top - h, "frame"); y += 16;
  }
  const l = legend(s, TITLE(false), signs(s, id, false), M, y, W, 1); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks: inOrder(s, marks) };
}
export default draw;
