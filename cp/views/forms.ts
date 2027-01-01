// The forms of docs/IDENTITY.md for all drawings: room, name plate, bar, rings, hatching, legend. Views import them through kit.ts.
// Each form has a class for its paint. A view copies forms.css to the head of its style.css, because the check reads that file alone.
import { back, codeText, codeWide, longest, money, n, text, tone, wide, wrap, type Lab, type Mark, type Size, type State, type Study, type Weight } from "./kit.ts";

export const rect = (x: number, y: number, w: number, h: number, c: string, more = "") => `<rect x="${n(x)}" y="${n(y)}" width="${n(Math.max(0, w))}" height="${n(Math.max(0, h))}" class="${c}"${more}/>`;
export const path = (d: string, c: string) => `<path d="${d}" class="${c}"/>`;
export const hatching = (id: string) => `<defs><pattern id="${id}hatch" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M-1 8L8 -1M-1 1L1 -1M6 8L8 6" class="hatch"/></pattern></defs>`;
export const kind = (x: Study) => ({ wait: "need", run: "run", rest: "", done: "done", ended: "over" })[x.state];
// what stands on something that waits for you: the one place for these words, also for the pages (cp/lib)
export const ASKS = { decision: "Asks you", fault: "Failed, needs you", signature: "Needs your signature", start: "Start?" };
export const stateWord = (x: Study) => (x.state === "wait" ? ASKS[x.question?.kind || "decision"] : x.state === "run" ? "Working" : x.state === "done" ? x.answer || "Done" : x.state === "ended" ? (x.after ? "Replaced" : "Ended early") : "Idle");
export const costWord = (x: Study) => (x.cost === null ? "$?" : money(x.cost).replace("under $1", "<$1"));
export const open = (x: Study) => x.state === "wait" || x.state === "run";

// ---------- who the labs are ----------
export type Team = { name: string; note: string; tone: string; own: boolean; busy: boolean; stages: Lab["stages"]; studies: Study[] };
export const teams = (s: State): Team[] => s.labs.map((l) => ({ name: l.name, note: l.note, tone: tone(s.labs, l.name), own: true, busy: l.busy, stages: l.stages, studies: l.studies }));
export type Wing = { stages: Lab["stages"]; teams: Team[] };   // the labs that work through the same stages
export function wings(s: State): Wing[] {
  const out: Wing[] = [], key = (t: Pick<Lab, "stages">) => JSON.stringify(t.stages.map((g) => g.name)); for (const t of teams(s)) { const w = out.find((q) => key(q) === key(t)); if (w) w.teams.push(t); else out.push({ stages: t.stages, teams: [t] }); } return out;
}
// one or two words that tell a lab from all others: "Wandering" for "Wandering Moss Lab". A lab that was made for a project has the name of the project before a comma
export function shortNames(s: State): Map<string, string> {
  const all = [...new Set(s.labs.map((l) => l.name))]; return new Map(all.map((a) => { const p = a.split(", ")[0]; if (p !== a && all.filter((b) => b === p || b.startsWith(`${p}, `)).length === 1) return [a, p]; const w = a.split(/\s+/); for (let k = 1; k < w.length; k++) { const t = w.slice(0, k).join(" "); if (t.length > 2 && !/^(the|an?)$/i.test(w[k - 1]) && all.filter((b) => b === t || b.startsWith(`${t} `)).length === 1) return [a, t.replace(/[,.:]$/, "")]; } return [a, a]; }));
}
export const toneOf = (s: State): Map<string, string> => new Map(teams(s).flatMap((t) => t.studies.map((x) => [x.id, t.tone])));
const RANK = ["wait", "run", "rest", "done", "ended"];
export function ranked(s: State): (a: Study, b: Study) => number { const at = new Map(s.waiting.map((id, i) => [id, i])); return (a, b) => (at.get(a.id) ?? 999) - (at.get(b.id) ?? 999) || RANK.indexOf(a.state) - RANK.indexOf(b.state) || (b.cost || 0) - (a.cost || 0); }
// what the plate says beside the name, the longest version first
export function plateSays(t: Pick<Team, "studies" | "busy" | "own">): string[] {
  const w = t.studies.filter((x) => x.state === "wait").length, r = t.studies.filter((x) => x.state === "run").length, v = w === 1 ? "waits" : "wait";
  return [w && r ? `${w} ${v}, ${r} working` : "", w ? `${w} ${v} for you` : "", w ? `${w} ${v}` : "", r ? `${r} working` : "", !w && !r ? (t.busy ? "seeks ideas" : t.own && t.studies.length ? "idle" : "") : ""].filter(Boolean);
}
// a full bar in the colour of the lab. The name stands at the left, what the lab does at the right or, in a high plate, below the name
export function plate(x: number, y: number, w: number, h: number, t: Pick<Team, "name" | "note" | "tone" | "own" | "studies" | "busy">, u: number, below = false, c = "plate"): string {
  const P = 8 * u, on = t.own ? "name" : "", said = plateSays(t), size = 15 * u; let title = wrap(t.name, w - 2 * P, size, 700);
  // a name on one line leaves no place for what waits and works: then it takes two, when the plate is high enough
  if (!below && h > 44 * u && title.length === 1 && said.length && title[0].includes(" ") && !(t.studies.some((x) => x.state === "wait") && t.studies.some((x) => x.state === "run") ? said.slice(0, 1) : said).some((q) => wide(q, 13 * u) <= w - 2 * P - wide(title[0], size, 700) - 16 * u)) title = wrap(t.name, wide(title[0], size, 700) - 1, size, 700);
  const last = wide(title[title.length - 1] || "", 15 * u, 700);
  let o = rect(x, y, w, h, t.own ? c : `${c} out`);
  if (below) { const more = [...wrap(t.note, w - 2 * P, 13 * u), ...(plateSays(t).slice(0, 1).flatMap((q) => wrap(q, w - 2 * P, 13 * u)))], all = title.length * 17 + more.length * 16, top = y + Math.min(20 * u, Math.max(15 * u, (h - all * u) / 2 + 12 * u)), fit = more.filter((_, i) => top + (title.length * 17 + i * 16 - 1) * u <= y + h - 4 * u);
    return `<g class="lab ${t.tone}">${o}${title.map((q, i) => text(x + P, top + i * 17 * u, q, { size: 15 * u, weight: 700, cls: on })).join("")}${fit.map((q, i) => text(x + P, top + (title.length * 17 + i * 16 - 1) * u, q, { size: 13 * u, cls: on })).join("")}</g>`; }
  const base = y + h / 2 + 5 * u - ((title.length - 1) * 17 * u) / 2, say = [...(t.note ? said.map((q) => `${t.note}, ${q}`) : []), ...said, t.note].find((q) => q && wide(q, 13 * u) <= w - 2 * P - last - 16 * u) || "";
  o += title.map((q, i) => text(x + P, base + i * 17 * u, q, { size: 15 * u, weight: 700, cls: on })).join("") + (say ? text(x + w - P, base + (title.length - 1) * 17 * u, say, { size: 13 * u, anchor: "end", cls: on }) : ""); return `<g class="lab ${t.tone}">${o}</g>`;
}
export const plateHigh = (name: string, w: number, u: number) => (wrap(name, w - 16 * u, 15 * u, 700).length * 17 + 12) * u;

// ---------- one project ----------
// what a room says: which facts, and on how many lines the topic may stand. head: the code stands on a plate in the colour of the lab
export type Says = { cost: boolean | "below"; topic: number; state: boolean | "answers"; back: boolean; bar?: number; stage?: string; head?: boolean; small?: boolean; who?: boolean };   // answers: only the answer of a finished one. small: the code alone, or with the stage beside it. who: beside the code stands which lab it is. below: the cost stands with the times it was sent back
const speaks = (x: Study, f: Says) => (f.state === "answers" ? x.state === "done" && !!x.answer : f.state);
type Line = { t: string; size: number; weight: Weight; cls: string; h: number };
// a plan asks for the same words many times: each study keeps what was measured
const kept = new WeakMap<Study, Map<string, unknown>>();
function keep<T>(x: Study, key: string, make: () => T): T { let m = kept.get(x); if (!m) kept.set(x, (m = new Map())); let v = m.get(key) as T | undefined; if (v === undefined) m.set(key, (v = make())); return v; }
const mode = (f: Says) => `${f.cost} ${f.topic} ${f.state} ${f.back} ${f.stage || ""} ${f.small} ${f.who} ${f.head}`;
const words = (x: Study, w: number, f: Says, u: number): Line[] => keep(x, `${Math.floor(w)} ${u} ${mode(f)}`, () => worded(x, Math.floor(w), f, u));
function worded(x: Study, w: number, f: Says, u: number): Line[] {
  if (f.small) return []; const max = w - 16 * u, line = (t: string, size: number, weight: Weight, cls: string, h: number) => wrap(t, max, size * u, weight).map((q): Line => ({ t: q, size: size * u, weight, cls, h: h * u }));
  return [...(f.topic ? line(x.short, 13, 500, "topic", 15) : []), ...(speaks(x, f) ? line(stateWord(x), 13, 700, "state", 15) : []), ...(f.stage ? (wide(f.stage, 12 * u) <= max ? [f.stage] : f.stage.split(/, (?=\d+ to go$)/)).flatMap((q) => line(q, 12, 500, "quiet", 14)) : []), ...(f.cost === "below" ? [`${costWord(x)}${f.back && back(x) ? `, ${back(x)}× back` : ""}`].flatMap((q) => (wide(q, 12 * u) <= max ? [q] : q.split(", "))).flatMap((q) => line(q, 12, 500, "quiet", 14)) : f.back && back(x) ? line(`${back(x)}× back`, 12, 500, "quiet", 14) : [])];
}
const HEAD = 24, headOf = (f: Says) => (f.small ? 25 : HEAD), codeOf = (f: Says) => (f.small ? 13 : 15);
export const roomHigh = (x: Study, w: number, f: Says, u: number) => (headOf(f) + (f.head ? 3 : 0)) * u + words(x, w, f, u).reduce((a, q) => a + q.h, 0) + (f.bar ? 12 * u : 0) + (f.small ? 0 : (x.state === "ended" ? 19 : 9) * u);   // what ended has place for its hatching
export const roomWide = (x: Study, f: Says, u: number, who = ""): number => keep(x, `wide ${u} ${mode(f)} ${who}`, () => least(x, f, u, who));
function least(x: Study, f: Says, u: number, who: string): number {   // the least width: no word is cut and the topic keeps to its lines
  const one = (t: string, size: number, weight: Weight) => Math.max(0, ...t.split(" ").map((q) => wide(q, size * u, weight)));
  let m = Math.max(codeWide(x, codeOf(f) * u) + (f.small && f.stage ? wide(f.stage, 12 * u) + 6 * u : 0) + (f.who && !f.small ? wide(who, 12 * u) + 8 * u : f.cost === true ? wide(costWord(x), 12 * u) + 8 * u : 0), f.topic ? one(x.short, 13, 500) : 0, speaks(x, f) ? one(stateWord(x), 13, 700) : 0, f.stage && !f.small ? one(f.stage, 12, 500) : 0, f.back && back(x) ? wide(`${back(x)}× back`, 12 * u) : 0) + (f.small ? (f.who ? 25 : 10) : 16) * u + 1;
  if (f.topic) while (wrap(x.short, m - 16 * u, 13 * u).length > f.topic) m += 4; return m;
}
// one room. edge: "wall" with its ink edge, or "bare" for a part of a larger room. low: the dashes of a working agent run at the lower edge
export function room(x: Study, X: number, Y: number, w: number, h: number, f: Says, o: { u: number; id: string; edge: string; tone?: string; who?: string; stages?: number; low?: boolean }): string {
  const { u, id } = o, P = (f.small ? 5 : 8) * u, low = f.small ? 3 : 4, base = Y + (f.small ? Math.min(15.5 * u, h - 6.5 * u) : (f.head ? 16 : 18) * u), over = x.state === "ended"; let s = rect(X, Y, w, h, `${o.edge} ground`), y = Y + headOf(f) * u;
  const ls = words(x, w, f, u), high = roomHigh(x, w, f, u); if (over) s += rect(X + 1.5, Y + 1.5, w - 3, h - 3, "plain", ` fill="url(#${id}hatch)"`) + (f.small ? rect(X + 1.5, Y + 1.5, codeWide(x, 13 * u) + (f.who ? 23 : 8) * u, h - 3, "clear") : rect(X + 1.5, Y + 1.5, w - 3, Math.min(h - 3, high - 12 * u), "clear"));
  if (f.head) s += `<g class="${o.tone || "none"}">${rect(X, Y, w, (f.small ? 20 : HEAD - 2) * u, o.tone ? `${o.edge} plate` : `${o.edge} plate out`)}</g>`;
  const strip = f.small && f.who ? 15 * u : 0; if (strip) s += `<g class="${o.tone || "none"}">${rect(X, Y, strip, h, o.tone ? `${o.edge} plate` : `${o.edge} plate out`)}</g>` + text(X + strip / 2, Y + h / 2 + 4.3 * u, o.who || "", { size: 12 * u, weight: 700, anchor: "middle", cls: o.tone ? "name" : "" });
  s += codeText(X + P + strip, base, x, { size: codeOf(f) * u, weight: 700, cls: f.head ? (o.tone ? "name" : "") : "code" }) + (f.who && !f.small && o.who ? text(X + w - P, base, o.who, { size: 12 * u, anchor: "end", cls: f.head && o.tone ? "name" : "quiet" }) : f.cost === true ? text(X + w - P, base, costWord(x), { size: 12 * u, anchor: "end", cls: f.head ? (o.tone ? "name" : "") : "quiet" }) : "");
  if (f.small && f.stage) s += text(X + P + strip + codeWide(x, 13 * u) + 6 * u, base, f.stage, { size: 12 * u, cls: "quiet" });
  if (f.head) y += 3 * u; for (const q of ls) { y += q.h; s += text(X + P, y - 4 * u, q.t, { size: q.size, weight: q.weight, cls: q.cls }); }
  if (f.bar && o.stages) s += bar(X + P, y + 3 * u, Math.min(w - 2 * P, 96 * u), x, o.stages, u);
  if (x.state === "run") s += path(f.small && f.who ? `M${n(X + 19 * u)} ${n(Y + h - low)}H${n(X + w - 4)}` : o.low === false ? `M${n(X + 6)} ${n(Y + 4)}H${n(X + w - 6)}` : `M${n(X + 6)} ${n(Y + h - low)}H${n(X + w - 6)}`, "work flows");
  return `<g data-for="${x.id}" class="room ${kind(x)}">${s}</g>`;
}
export function bar(x: number, y: number, w: number, s: Study, stages: number, u: number): string {   // one part for each stage before the last one, filled when done
  const k = Math.max(1, stages - 1), p = w / k; return Array.from({ length: k }, (_, i) => rect(x + i * p, y, p - (k > 1 ? 2 : 0), 5 * u, i < s.stage ? "past" : i === s.stage ? `here${s.state === "run" ? " beats" : ""}` : "next")).join("");
}
export const door = (x: number, y: number, u: number, w = 20 * u) => rect(x - w / 2, y - 6, w, 12, "door");   // in the wall between a room and a hall

// ---------- the board: a name plate for each lab, for drawings where the projects of several labs stand together ----------
export type LabName = { t: Team; no: string; short: string };
export function labNames(s: State): LabName[] { const short = shortNames(s), out: LabName[] = []; for (const t of teams(s)) { const q = out.find((z) => z.t.name === t.name); if (q) q.t = { ...q.t, busy: q.t.busy || t.busy, studies: [...q.t.studies, ...t.studies] }; else out.push({ t: { ...t, note: "" }, no: String(out.length + 1), short: short.get(t.name) || t.name }); } return out; }

// the least width of a plate with its name on so many lines and, in the last one, all that waits and works
function plateLeast(name: string, t: Team, lines: number, u: number): number {
  const both = t.studies.some((x) => x.state === "wait") && t.studies.some((x) => x.state === "run"), say = plateSays(t).slice(both ? 0 : -1)[0], size = 15 * u; let w = longest(name.split(" "), size, 700) + 1, q = wrap(name, w, size, 700);
  while (q.length > lines) q = wrap(name, (w += 3), size, 700); return Math.max(w, wide(q[q.length - 1], size, 700) + (say ? wide(say, 13 * u) + 17 * u : 0)) + 17 * u;
}
// the board: a name plate for each lab. nos: with the number that stands on its projects. key: gives the lab of a plate, then one can point at it
export function board(s: State, ls: LabName[], x0: number, y: number, W: number, u: number, nos: boolean, id: string, marks: Mark[], key?: (l: LabName) => string): { svg: string; h: number } {
  const outs = s.outside.map((x) => wide(x.code, 13 * u, 700) + 12 * u), ow = outs.length ? wide("Outside", 13 * u) + 20 * u + outs.reduce((a, b) => a + b + 4 * u, 0) : 0, name = (l: LabName) => (nos ? `${l.no} ${l.t.name}` : l.t.name), least = Math.max(0, ...ls.map((l) => longest(name(l).split(" "), 15 * u, 700))) + 18 * u, k = Math.max(1, Math.min(ls.length, Math.floor((W - ow) / Math.max(least, 118 * u)))), rows = Math.ceil(ls.length / k); let o = "", yy = y;
  for (let r = 0; r < rows; r++) { const xs = ls.slice(r * Math.ceil(ls.length / rows), (r + 1) * Math.ceil(ls.length / rows)), all = W - (r === 0 ? ow : 0), w = all / xs.length, sum = (q: number[]) => q.reduce((a, b) => a + b, 0), both = nos ? [1, 2].map((n) => xs.map((l) => plateLeast(name(l), l.t, n, u))) : [], need = both.find((q) => sum(q) <= all), least2 = need && need === both[1] ? 2 : 1, ws = xs.map((_, i) => (need ? need[i] + (all - sum(need)) / xs.length : w)), two = (l: LabName, i: number) => wrap(name(l), ws[i] - 16 * u, 15 * u, 700).length, say = xs.some((l) => plateSays(l.t).length && wide(name(l), 15 * u, 700) + 32 * u + wide(plateSays(l.t).slice(-1)[0], 13 * u) > w), h = (Math.max(least2, ...xs.map(two)) * 17 + (say && !nos ? 16 : 0) + 12) * u;
    xs.forEach((l, i) => { const x = x0 + sum(ws.slice(0, i)), w = ws[i], q = plate(x, yy, w, h, { ...l.t, name: name(l) }, u, say && !nos); o += key ? `<g data-for="lab:${key(l)}">${q}</g>` : q; if (key) marks.push({ id: `lab:${key(l)}`, what: "lab", x, y: yy, w, h }); });
    if (r === 0 && ow) { let x = x0 + W - ow; o += rect(x, yy, ow, h, "plate out") + text(x + 8 * u, yy + h / 2 + 4.5 * u, "Outside", { size: 13 * u }); x += wide("Outside", 13 * u) + 16 * u; s.outside.forEach((q, i) => { const box = { id: q.id, x, y: yy + h / 2 - 12 * u, w: outs[i], h: 24 * u }; o += room(q, x, box.y, box.w, box.h, { cost: false, topic: 0, state: false, back: false, small: true }, { u, id, edge: "thin" }); marks.push({ ...box, what: "study" }); x += outs[i] + 4 * u; }); }
    yy += h; }
  return { svg: o, h: yy - y };
}

// ---------- what the signs mean ----------
export type Key = [words: string, sign: (x: number, y: number, u: number) => string, there: boolean];   // a sign is 22 wide and stands on the line y
export function keys(s: State, id: string): Record<"wait" | "run" | "over" | "back" | "door", Key> {
  const xs = [...s.labs.flatMap((l) => l.studies), ...s.outside], has = (k: string) => xs.some((x) => x.state === k), box = (x: number, y: number, u: number) => rect(x, y - 11 * u, 22 * u, 13 * u, "key");
  return { wait: ["waits for you", (x, y, u) => `<g class="need">${rect(x, y - 11 * u, 22 * u, 13 * u, "key ground")}${rect(x + 4 * u, y - 4 * u, 14 * u, 6 * u, "door")}</g>`, has("wait")],
    door: ["a door: your answer goes in here", (x, y, u) => `<g class="need">${rect(x + 1, y - 10 * u, 20 * u, 11 * u, "door")}</g>`, has("wait")],
    run: ["works now", (x, y, u) => box(x, y, u) + path(`M${n(x + 3)} ${n(y - 2)}H${n(x + 22 * u - 3)}`, "work"), has("run")],
    over: ["ended early", (x, y, u) => box(x, y, u) + rect(x + 1, y - 10 * u, 20 * u, 11 * u, "plain", ` fill="url(#${id}hatch)"`), has("ended")],
    back: ["times that reviewers sent it back", (x, y, u) => text(x + 11 * u, y, "2×", { size: 12 * u, anchor: "middle", cls: "quiet" }), xs.some((x) => back(x) > 0)] };
}
export function legend(s: State, title: string[], items: Key[], x0: number, y: number, W: number, u: number): { svg: string; h: number } {
  let x = x0, yy = y + 13 * u, o = s.stopped ? off(x0, yy, u) : ""; if (s.stopped) yy += 22 * u;
  const first = title.find((t) => wide(t, 13 * u, 600) <= W) || title[title.length - 1] || ""; for (const t of wrap(first, W, 13 * u, 600)) { o += text(x0, yy, t, { size: 13 * u, weight: 600 }); yy += 17 * u; } if (first) yy += 5 * u;
  for (const [t, sign, on] of items) { if (!on) continue; const w = 29 * u + wide(t, 12 * u); if (x > x0 && x + w > x0 + W) { x = x0; yy += 20 * u; } o += sign(x, yy, u) + text(x + 29 * u, yy, t, { size: 12 * u, cls: "quiet" }); x += w + 22 * u; }
  return { svg: o, h: yy - y + 6 * u };
}
export const off = (x: number, y: number, u: number) => rect(x, y - 12 * u, 12 * u, 12 * u, "halt") + text(x + 20 * u, y - 1 * u, "The factory is stopped. No new run starts.", { size: 14 * u, weight: 700 });
export const none = (size: Size, s: State, words: string, label: string) => ({ h: 120, label, svg: rect(2, 2, size.w - 4, 116, "empty") + text(24, 46, "No lab yet", { size: 18, weight: 700 }) + wrap(words, size.w - 48, 13).slice(0, 2).map((t, i) => text(24, 68 + i * 17, t, { size: 13, cls: "quiet" })).join("") + (s.stopped ? text(24, 106, "The factory is stopped.", { size: 13, weight: 700 }) : ""), marks: [] });
// the same signs for every list of marks: what waits comes first, in its order
export const inOrder = <T extends { id: string }>(s: State, xs: T[]): T[] => { const at = new Map(s.waiting.map((id, i) => [id, i])); return xs.sort((a, b) => (at.get(a.id) ?? 999) - (at.get(b.id) ?? 999)); };
