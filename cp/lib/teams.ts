// The parts of Home beside the drawing: what waits for you and what runs, the lab teams, the newest results, and one line of numbers.
// They read the same state as the drawing (state.ts), so the page and the picture never say different things. Every value is escaped here.
import { ASKS, span, tone, type State, type Study } from "../views/kit.ts";
import type { Front, Live } from "./front.ts";
import { ago, roleWord, taskWord, type Work } from "./now.ts";
import { day, dollars, esc, plural } from "./html.ts";
import { sign } from "./risk.ts";
import { OUTCOME, type Row } from "./rows.ts";

export type Team = { name: string; tone: string; studies: Study[]; wait: number; run: number; busy: boolean; done: number; of: number; old: number; cost: number; last: number; on: boolean };
// One team for each name: a lab that also runs experiments stands twice in the drawing, but it is one team.
// A lab is active when it has a project that runs or waits for you, or when it works on its own ideas. A paused project does not count.
export function teams(s: State): Team[] {
  return [...new Set(s.labs.filter((l) => !l.shared).map((l) => l.name))].map((name) => {
    const ls = s.labs.filter((l) => l.name === name), xs = ls.flatMap((l) => l.studies), n = (k: Study["state"]) => xs.filter((x) => x.state === k).length, wait = n("wait"), run = n("run"), busy = ls.some((l) => l.busy);
    return { name, tone: tone(s.labs, name), studies: xs, wait, run, busy, done: n("done"), of: xs.filter((x) => !x.after).length, old: xs.filter((x) => x.after).length, cost: xs.reduce((a, x) => a + (x.cost || 0), 0), last: Math.max(0, ...xs.map((x) => x.last)), on: wait + run > 0 || busy };
  });
}
const waits = (n: number) => `${n} ${n === 1 ? "waits" : "wait"} for you`;
// jobs: the labs that were made for one job of a project with several teams. They are no standing labs, so nothing counts them as labs
export function numbers(s: State, asked = s.waiting.length, jobs: Set<string> = new Set()): string {   // asked: with the questions of projects, which no lab of the drawing shows
  const ts = teams(s).filter((t) => !jobs.has(t.name)), on = ts.filter((t) => t.on).length, w = asked, week = s.record.days.reduce((a, d) => a + d, 0);
  return `<p class="nums"><span><b>${on} of ${ts.length}</b> labs active</span><a href="#asks"${w ? ' class="needs"' : ""}><b>${w}</b> ${w === 1 ? "waits" : "wait"} for you</a><span${s.running.length ? ' class="runs"' : ""}><b>${s.running.length}</b> working</span><span><b>${esc(dollars(week))}</b> in 7 days</span></p>`;
}
const link = (id: string, href: string, key: string, cls: string, body: string, open = false) => `<a class="${cls}" href="${esc(href)}" data-study="${esc(id)}" data-code="${esc(key)}"${open ? " data-open" : ""}>${body}</a>`;
const topic = (x: Live) => x.short || x.title;
const WORD: Record<string, string> = { fault: `${ASKS.fault}. `, start: "Start. " };
const row = (s: State, x: Live, time: string) => `<li>${link(x.id, x.href, x.key, `ask1 ${x.need ? "need" : "run"} ${tone(s.labs, x.lab)}`, `<b>${esc(topic(x))}</b><small class="t">${sign(x.level, "mini")}${esc(time)}</small><span class="q1">${WORD[x.type] ? `<i class="word">${WORD[x.type]}</i>` : ""}${esc(x.need ? x.ask : x.stage)}</span><small class="of">${esc(x.lab)}</small>`)}</li>`;
export const MANY = 5, SHOWN = 7;   // more than SHOWN: the list shows six and folds the others
export function asks(d: Front, s: State): string {
  const xs = d.live.filter((x) => x.need);
  const one = (x: Live) => row(s, x, x.since ? span(s.now - x.since) : ""), top = xs.length > SHOWN ? xs.slice(0, SHOWN - 1) : xs, rest = xs.slice(top.length), cls = `asks${xs.length > MANY ? " many" : ""}`;
  return `${xs.length > 1 ? `<span class="how">Hardest to undo first</span>` : ""}<h2${xs.length ? ' class="waits"' : ""}>${xs.length ? waits(xs.length) : "Nothing waits for you"}</h2>${xs.length ? `<ol class="${cls}">${top.map(one).join("")}</ol>${rest.length ? `<details class="rest" data-key="asks-rest"><summary>${rest.length} more</summary><ol class="${cls}">${rest.map(one).join("")}</ol></details>` : ""}` : ""}`;
}
// what runs, with the facts that the picture does not have: who works, for how long, and the last sign of life. work: the runs of one project
export function runs(d: Front, s: State, work: (id: string) => Work[] = () => []): string {
  const xs = d.live.filter((x) => !x.need);
  return `<h2>${xs.length ? `${xs.length} working now` : "Nothing runs now"}</h2>${xs.length ? `<ol class="wk">${xs.map((x) => { const ws = work(x.id);
    return `<li>${link(x.id, x.href, x.key, "", `<b>${esc(topic(x))}</b>${ws.map((w, i) => `${i ? "<b></b>" : ""}<em>for <time data-since="${Number(w.started)}">${span(s.now - w.started)}</time></em><span>${esc(roleWord(w.role))}, ${esc(taskWord(w.type))}</span><small>${w.beat ? `sign of life <span class="age">${ago(w.beat, true)} ago</span>` : "no sign of life recorded"}</small>`).join("") || "<em></em><span>Between two runs</span>"}`)}</li>`; }).join("")}</ol>` : ""}`;
}
// what a finished project says as a state: "Yes" is "Finished: yes"
export const finished = (a: string) => { const t = a.replace(/[.]$/, ""); return /^released\b/i.test(t) ? "Released" : !t || t === OUTCOME.answered || t === OUTCOME.unknown ? "Finished" : t === OUTCOME.open ? "Finished, still open" : `Finished: ${/^[A-Z][a-z]/.test(t) ? t[0].toLowerCase() + t.slice(1) : t}`; };
const KIND: Record<string, string> = { r: "Research", e: "Experiment", s: "Software", d: "Discovery" };   // the last part of a lab's key
// one low card for each standing lab, with what the picture does not say: its team, its purpose, how much is finished and what it cost
export function labTeams(s: State, purpose: (name: string) => string, href: (name: string) => string = () => "", own: (name: string) => number = () => 0, jobs: Set<string> = new Set()): string {   // own: what the lab itself has cost, beside its projects
  return `<h2>Labs</h2><p class="mut">A lab is one team of AI agents at work on its own field or product. Open a lab to see how it works, or see <a href="/teams">all teams</a>.</p><div class="teams">${teams(s).filter((t) => !jobs.has(t.name)).map((t) => {
    const kinds = [...new Set(s.labs.filter((l) => l.name === t.name).map((l) => KIND[l.key.split("/").pop() || ""]).filter(Boolean))].join(" and "), what = purpose(t.name);
    const facts = [`${t.done} of ${plural(t.of, "project")} finished`, t.old ? `${t.old} replaced` : "", esc(dollars(t.cost + own(t.name))), t.busy ? "looks for new questions" : t.on ? "" : `idle${t.last ? ` since ${day(t.last)}` : ""}`].filter(Boolean).join(", ");
    return `<section class="team ${t.tone}" data-lab="${esc(t.studies.map((x) => x.id).join(" "))}"><h3>${href(t.name) ? `<a href="${esc(href(t.name))}">${esc(t.name)}</a>` : `<span>${esc(t.name)}</span>`}${kinds ? `<small>${kinds} team</small>` : ""}</h3>${what ? `<p title="${esc(what)}">${esc(what)}</p>` : ""}<p class="mut">${facts}</p></section>`; }).join("")}</div>`;
}
export function newest(rs: Row[], n = 5): string {
  const xs = rs.filter((r) => r.state === "done" && r.answer && r.finished).sort((a, b) => b.finished - a.finished).slice(0, n);
  return `<h2>Latest results</h2>${xs.length ? `<ol class="newest">${xs.map((r) => `<li>${link(r.id, r.href, r.code, "", `<span>${esc(r.answer)}</span><small>${esc(r.topic || r.title)}${r.outcome === "untested" ? `, ${OUTCOME.untested.toLowerCase()}` : ""}</small><em>${esc(day(r.finished))}</em>`, true)}</li>`).join("")}</ol><p><a href="/results">All results</a></p>` : `<p class="none">No project has a result yet.</p>`}`;
}
