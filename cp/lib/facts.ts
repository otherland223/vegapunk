// The facts of one project, of one lab or of the whole factory, each fact always at the same place. They stand in the strip above every
// picture and at the top of the display area, so no picture has to carry them all (views/README.md). One function makes them for both.
// Most come from the state that the picture is drawn from. What only the ledger knows, such as a whole answer, comes as `More`.
// Every value is escaped here. static/facts.js shows the facts of what the pointer or the focus is on.
// @relation(SF-PAG-001, SF-PAG-002, scope=file)
import { ASKS, type Lab, type State, type Study } from "../views/kit.ts";
import { dollars, esc, longDay, plural, span } from "./html.ts";
import { teams, type Team } from "./teams.ts";

export type More = { stage?: string; cost?: string; answer?: string; why?: string; title?: string; day?: string };   // plain text. why: why it ended. day: when it was finished, when only words say so
type Cell = string;   // HTML, already escaped
export type Facts = { id: string; tone: string; name: Cell; state: Cell; stage: Cell; cost: Cell; back: Cell; last: Cell; teams: Cell; crew: Cell; say: Cell; about: Cell; over: boolean; done?: boolean; next?: Cell };   // crew: the teams without the name of the lab. over: say tells why it ended or what took its place. next: what took the place of a finished one

const age = (t: number, now: number) => `<time data-since="${Number(t)}">${span(now - t)}</time>`;   // app.js counts on
const long = (t: string, keep = false) => `<span data-fit${keep ? " data-keep" : ""}>${esc(t)}</span>`;   // may be longer than its place: facts.js ends it at a whole word. keep: it never goes away
const active = (t: number, now: number) => (t ? `Last activity ${age(t, now)} ago` : "Last activity not known");
const need = (h: Cell) => `<b class="need">${h}</b>`;
const price = (c: string) => esc(c === "not known" ? "Cost not known" : c);
const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// "Sent back 9 times: Analysis 6, Check 3": the place with the most comes first
export function sentBack(x: Study, lab: Lab | null): string {
  if (!x.rounds.length) return "Sent back: not known";
  const at = x.rounds.map((n, i) => ({ n, name: lab?.stages[i]?.name || `stage ${i + 1}` })).filter((r) => r.n).sort((a, b) => b.n - a.n), all = at.reduce((a, r) => a + r.n, 0);
  return all ? `Sent back ${all === 1 ? "once" : `${all} times`}: ${at.length === 1 ? at[0].name : at.map((r) => `${r.name} ${r.n}`).join(", ")}` : "Never sent back";
}
function stageOf(x: Study, lab: Lab | null): string {
  if (!lab) return "Done outside the factory"; const n = lab.stages.length - 1, name = lab.stages[x.stage]?.name || "Stage not known";
  return !x.rounds.length ? "At no stage" : x.stage >= n ? (x.state === "done" ? `All ${n} stages passed` : name) : `${name}, ${x.stage + 1} of ${n}`;
}
const team = (kind = "") => (kind ? `${kind.replace(/s$/, "")} team`.toLowerCase() : "one team");
const crewOf = (x: Study, lab: Lab | null): string => upper(x.teams ? x.teams.map((l) => `${{ past: "", now: "now ", later: "then " }[l.state]}${l.name}`).join(", ") : lab ? team(lab.kind) : "no team");
export function projectFacts(x: Study, lab: Lab | null, s: State, tone: string, more: More = {}): Facts {
  const title = more.title || x.title, name = x.short || title, done = more.day || (x.last ? longDay(x.last) : ""), answer = more.answer || x.answer, gone = !!x.after && x.state !== "done";   // what is finished keeps its result, also when another project took its place
  const state = x.state === "wait" ? need(`Waits for you${x.since ? ` for ${age(x.since, s.now)}` : ", since when is not known"}`) : x.state === "run" ? `Working${x.since ? ` for ${age(x.since, s.now)}` : ""}` : gone ? "Replaced" : x.state === "done" ? `Finished${done ? ` on ${esc(done)}` : ""}` : x.state === "ended" ? "Ended early" : "Idle";
  const say = x.question ? [`${ASKS[x.question.kind]}:`, x.question.text] : gone ? [`Replaced by ${x.after}.`, more.why || ""] : x.state === "ended" ? ["Reason:", more.why || "not written down"] : answer ? [`Result${x.after ? `, replaced by ${x.after}` : ""}:`, answer] : [x.state === "done" ? "Result: not known" : "No result yet", ""];
  return { id: x.id, tone, name: long(`${x.code} ${name}`, true), state, stage: long(more.stage || stageOf(x, lab)), cost: price(more.cost || (x.cost === null ? "not known" : dollars(x.cost))), back: long(sentBack(x, lab)), last: active(x.last, s.now), teams: long(lab && !x.teams ? `${lab.name}${lab.kind ? `, ${team(lab.kind).replace(/ team$/, "")}` : ""}` : crewOf(x, lab)), crew: esc(crewOf(x, lab)),
    say: `<b>${esc(say[0])}</b>${say[1] ? ` ${long(say[1])}` : ""}`, about: title && title !== name ? long(`About: ${title}`) : "", over: !x.question && (gone || x.state === "ended"), done: x.state === "done" && !!done, next: x.after && !gone ? `Replaced by ${esc(x.after)}` : "" };
}
const busy = (wait: number, run: number, ideas = false) => `${wait ? need(`${wait} waiting`) : "0 waiting"}, ${run} working${ideas && !wait && !run ? ", looks for new questions" : ""}`;
export function labFacts(t: Team, slug: string, s: State, own: number, purpose: string): Facts {
  const n = (f: (x: Study) => boolean) => t.studies.filter(f).length, quiet = [[n((x) => x.state === "rest" && !x.after), "idle"], [n((x) => x.state === "ended" && !x.after), "ended early"], [t.old, "replaced"]].filter(([k]) => k).map(([k, w]) => `${k} ${w}`), kinds = [...new Set(s.labs.filter((l) => l.name === t.name).map((l) => team(l.kind)))];
  return { id: `lab:${slug}`, tone: t.tone, name: long(t.name, true), state: busy(t.wait, t.run, t.busy), stage: `${t.done} of ${plural(t.of, "project")} finished`, cost: esc(dollars(t.cost + own)), back: quiet.length ? quiet.join(", ") : "None idle or ended early", last: active(t.last, s.now), teams: long(upper(kinds.join(" and "))), crew: "", say: long(purpose || "What this lab is for is not written down"), about: "", over: false };
}
export function wholeFacts(s: State): Facts {   // while nothing is chosen. What waits and works, and the cost of 7 days, stand in the head of the page
  const ts = teams(s), sum = (f: (t: Team) => number) => ts.reduce((a, t) => a + f(t), 0), r = s.record, done = sum((t) => t.done) + s.outside.length, of = sum((t) => t.of) + s.outside.length;
  return { id: "", tone: "", name: "The whole factory", state: `${plural(s.queue.ready, "task")} can start, ${s.queue.held} held`, stage: `${done} of ${plural(of, "project")} finished`, cost: `${esc(dollars(r.month))} this month`,
    back: `${plural(r.runs, "run")}, ${r.data === null ? "data sets not known" : plural(r.data, "data set")}`, last: "", teams: "", crew: "",
    say: s.stopped ? "<b>The factory is stopped.</b> Nothing new starts." : "Point at a project or a lab to read its facts here. Click it to see all about it.", about: "", over: false };
}
// the strip: the facts of everything in the picture come with the page, and one of them is shown. Nothing in it can be clicked. Two lines: the second
// one begins with what matters most, and a fact that has no room there is left out whole. The display area says it after a click
export function strip(all: Facts[], shown = ""): string {
  const on = all.some((f) => f.id === shown) ? shown : "";
  const one = (f: Facts) => `<div class="fc3" data-facts="${esc(f.id)}"${f.id === on ? "" : " hidden"}><p class="fa"><b>${f.tone ? `<i class="sq ${esc(f.tone)}"></i>` : ""}${f.name}</b> <span>${f.state}</span> <span>${f.stage}</span> <span>${f.cost}</span></p> <p class="fb"><span class="fs"><span>${f.say}</span> <span${f.back.includes(":") ? "" : ` class="sh"`}>${f.back}</span></span>${[f.last, f.teams, f.about].filter(Boolean).map((x) => ` <span>${x}</span>`).join("")}</p></div>`;
  return all.map(one).join("");
}
// the same facts at the top of the display area. Its head says the name, and the question or the answer comes at once below
export function top(f: Facts): string {   // as sentences, because this column is narrow. What is finished has its day in the first line
  return `<div class="fc1"><p><span class="st">${f.state}</span> <span>${f.cost}</span></p><p>${[f.stage, f.done ? "" : f.last, f.back, f.next, f.crew].filter(Boolean).map((x) => `<span>${x}.</span>`).join(" ")}</p>${f.over ? `<p>${f.say}</p>` : ""}</div>`.replaceAll(" data-fit", "");
}
// every project, every lab and the whole factory. slug: how the address names a lab, "" when it has no page
export function allFacts(s: State, o: { more?: (x: Study) => More; slug?: (name: string) => string; own?: (name: string) => number; purpose?: (name: string) => string } = {}): Facts[] {
  const ts = teams(s), tone = new Map(ts.map((t) => [t.name, t.tone])), seen = new Set<string>(), more = o.more || (() => ({}));
  return [wholeFacts(s), ...ts.flatMap((t) => { const slug = o.slug?.(t.name) || ""; if (!slug || seen.has(slug)) return []; seen.add(slug); return [labFacts(t, slug, s, o.own?.(t.name) || 0, o.purpose?.(t.name) || "")]; }),
    ...s.labs.flatMap((l) => l.studies.map((x) => projectFacts(x, l, s, tone.get(l.name) || "", more(x)))), ...s.outside.map((x) => projectFacts(x, null, s, "", more(x)))];
}
