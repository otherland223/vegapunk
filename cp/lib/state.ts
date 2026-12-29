// The state of the factory as the visualizations get it (views/kit.ts). Everything comes from the open questions, from rows.ts and
// from the ledger; what they do not say stays "" or null. No other place prepares data for a drawing.
import type { Lab, Sign, Stage, State, Study } from "../views/kit.ts";
import { blocks, turns } from "./belts.ts";
import { sentBack } from "./brief.ts";
import type { Front, Live } from "./front.ts";
import { days } from "./home.ts";
import { jobsOf, projectsOf, stateOf, stops, teamWord, type Project } from "./several.ts";
import { DONE, short, STAGES, type Kind, type Model, type Proj } from "./model.ts";
import { OUTCOME, type Row } from "./rows.ts";

export type Source = { m: Model; projects: Proj[] };
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
// The stages of a lab as the factory lists them for a mode. A lab of a kind that this program does not know keeps the names of the factory.
export function stagesOf(m: Model, kind: Kind, mode: string): { stages: Stage[]; keys: string[] } {
  const o = m.views.overview, end = (name: string): Stage => ({ name, sign: "rest" }), known: Stage[] = STAGES[kind].map((s) => ({ name: s.name, sign: s.sign as Sign })), keys: string[] = kind === "e" ? [] : o?.stages?.[mode] || [];
  if (!keys.length) return { stages: [...known, end(DONE[kind])], keys: [] };
  const same = [undefined, "research", "software", "discovery"].includes(o?.pack) && keys.length >= known.length;
  return { keys, stages: [...keys.map((k, i): Stage => (same && known[i]) || { name: cap(k.replace(/^\d+[-_ ]*/, "").replace(/[-_]/g, " ")) || k, sign: "" }), end(same ? DONE[kind] : "Finished")] };
}
// A lab has one list of stages, that of most of its studies; a study of another mode whose stage is not in it gets a list of its own.
export type Way = { mode: string; stages: Stage[]; keys: string[]; ps: Proj[] };
export function groupsOf(m: Model, kind: Kind, all: Proj[]): Way[] {
  const most = (x: string) => all.filter((p) => p.mode === x).length, modes = [...new Set(all.map((p) => p.mode))].sort((a, b) => most(b) - most(a)), groups: Way[] = [];
  for (const mode of modes.length ? modes : Object.keys(m.views.overview?.stages || { "": 0 }).slice(0, 1)) { const g = stagesOf(m, kind, mode);
    for (const p of all.filter((x) => x.mode === mode)) { const fits = groups.find((x) => !g.keys.length || p.state === "done" || x.keys.includes(p.stage)); if (fits) fits.ps.push(p); else groups.push({ mode, ...g, ps: [p] }); }
    if (!groups.length) groups.push({ mode, ...g, ps: [] }); }
  return groups;
}
const answer = (r: Row | undefined) => { const v = (r?.verdict || "").replace(/[.]$/, ""); return !r || !r.answer ? "" : v && v.length <= 24 ? v : r.outcome ? OUTCOME[r.outcome] : ""; };
const word = (s: string, n: number) => short(s, n).replace(/…$/, "");

export function drawState(vs: Source[], f: Front, rs: Row[], now = Date.now() / 1000): State {
  const row = new Map(rs.map((r) => [r.id, r])), live = new Map(f.live.map((s) => [s.id, s])), made: { kind: Kind; of: string; lab: Lab }[] = [], placed = new Set<string>();
  const ask = (s?: Live): Pick<Study, "question" | "since"> => ({ question: s?.need ? { text: s.ask, kind: (s.type || "decision") as "decision" } : null, since: s?.need ? s.since : 0 });
  const guest = (s: Live): Study => { placed.add(s.id); return { id: s.id, code: s.code.slice(0, 7), short: "", title: s.title, state: "wait", stage: 0, rounds: [], cost: null, last: 0, answer: "", after: "", ...ask(s) }; };   // the lab itself or the factory asks
  // a lab that was made for one job of a project is empty once the job has ended: its result stands at the project
  const gone = new Set(projectsOf(vs.map((v) => v.m)).flatMap(jobsOf)), projects = projectsOf(vs.map((v) => v.m)), empty = (v: Source, l: { key: string; items: Proj[]; busy?: boolean }) => !!v.m.partOf?.(l.key) && !l.items.some((p) => p.state !== "stop") && !l.busy && !f.live.some((s) => s.need && s.labKey === l.key);
  for (const v of vs) for (const b of blocks([v.m], new Map([[v.m, v.projects]]))) for (const l of b.labs) {
    if (projects.length && v.m.partOf?.(l.key)) continue;   // it stands in the row of its project
    if (empty(v, l) && [...l.items, ...l.done].some((p) => gone.has(p.id))) continue;
    const groups = groupsOf(v.m, b.kind, [...l.items, ...l.done]);
    let i = 0; for (const g of groups) {
      const end = g.stages.length - 1, study = (p: Proj): Study => { const r = row.get(p.id), s = live.get(p.id), st = sentBack(v.m, p); placed.add(p.id);
        const at = p.state === "done" ? end : g.keys.length ? Math.max(0, g.keys.indexOf(p.stage)) : Math.min(p.at, end), old = r?.replacedBy ? row.get(r.replacedBy)?.code || "" : "", run = v.m.running().filter((x) => x.project === p.id).map((x) => Number(x.started)).filter(Boolean);
        return { id: p.id, code: p.code, short: word(r?.topic || "", 24), title: p.title, state: s?.need ? "wait" : p.state === "run" ? "run" : p.state === "done" ? "done" : p.state === "stop" ? "ended" : "rest", stage: at, rounds: g.stages.map((_, j) => st.get(j) || 0),
          cost: p.cost.n && p.cost.unknown + p.cost.open === p.cost.n ? null : p.cost.known, ...ask(s), ...(s?.need ? {} : { since: run.length ? Math.min(...run) : 0 }), last: r?.finished || p.last, answer: p.state === "done" || p.state === "pause" ? answer(r) : "", after: old }; };
      made.push({ kind: b.kind, of: `${v.m.cfg?.name}/${l.key}`, lab: { key: `${l.key}/${b.kind}${i || ""}`, name: l.name, note: b.kind === "e" ? "Experiments" : i ? "Other stages" : "", busy: !!l.busy && !i, stages: g.stages,
        studies: [...g.ps.map(study), ...(i || b.kind === "e" ? [] : f.live.filter((s) => !s.kind && s.labKey === l.key && !placed.has(s.id)).map(guest))].sort((x, y) => x.stage - y.stage || x.last - y.last || (x.code < y.code ? -1 : 1)) } }); i++;
    }
  }
  const labs = turns(made, (x) => x.kind, (x) => x.of).map((x) => x.lab);
  labs.push(...several(projects, f, placed, new Map(vs.flatMap((v) => v.projects.map((p) => [p.id, p.cost.known]))))); const lost = f.live.filter((s) => s.need && !placed.has(s.id)).map(guest); if (lost.length) labs.push({ key: "factory", name: "The factory", note: "", busy: false, stages: [{ name: "Asks you", sign: "desk" }, { name: "Done", sign: "rest" }], studies: lost });
  const one = (m: Model, q: string) => { try { return Number(Object.values(m.one(q) || {})[0]) || 0; } catch { return 0; } }, sum = (q: string) => vs.reduce((a, v) => a + one(v.m, q), 0), d = new Date(now * 1000), month = new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000;
  const ready = vs.reduce((a, v) => a + v.m.ready().reduce((b, r) => b + r.n, 0), 0), open = sum("SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id=t.project WHERE p.status NOT IN ('stopped','dropped','reported') AND t.status IN ('queued','ready','hold','quarantine')"), data = sum("SELECT COUNT(*) FROM datasets");
  return { now, stopped: vs.length > 0 && vs.every((v) => v.m.stopped()), labs, waiting: f.live.filter((s) => s.need).map((s) => s.id), running: [...new Set(f.live.filter((s) => !s.need).map((s) => projects.find((p) => jobsOf(p).includes(s.id))?.id || s.id))],
    outside: rs.filter((r) => r.outside).map((r) => ({ id: r.id, code: r.code, short: word(r.topic, 24), title: r.title, state: "done", stage: 0, rounds: [], cost: r.cost, question: null, since: 0, last: r.finished || 0, answer: answer(r), after: "" })),
    queue: { ready, held: Math.max(0, open - ready) }, record: { runs: sum("SELECT COUNT(*) FROM runs"), data: data || null, days: days(vs.map((v) => v.m), now).map((x) => x.cost.known), month: sum(`SELECT SUM(cost_usd) FROM runs WHERE started>=${month}`) } };
}
// The projects on which several teams work: a row for each one, or for each question when two are open in one project. Its stages are the
// teams, and your decision between two of them. Projects with other teams get a list of their own.
function several(ps: Project[], f: Front, placed: Set<string>, paid: Map<string, number>): Lab[] {   // paid: what each job has cost
  const out: Lab[] = [], alive = (p: Project) => p.status !== "reported" && (p.status === "active" || p.status === "stopping");
  for (const p of ps) { const labs = p.turns.map((t) => t.lab), mine = f.live.filter((s) => s.id === p.id || jobsOf(p).includes(s.id) || (s.labKey && labs.includes(s.labKey))), asks = mine.filter((s) => s.need), look = { asks: (id: string) => asks.some((s) => s.id === id || s.labKey === id), runs: (id: string) => mine.some((s) => !s.need && (s.id === id || s.labKey === id)), href: () => "/" };
    mine.forEach((s) => placed.add(s.id)); const ss = stops(p, look), now = ss.reduce((a, s, i) => (s.turns.length ? i : a), 0), st = stateOf(p, look);
    const stages: Stage[] = [...p.teams.flatMap((t, i): Stage[] => [{ name: teamWord(t), sign: "" }, ...(i < p.teams.length - 1 ? [{ name: "You decide", sign: "" as Sign }] : [])]), { name: DONE.r, sign: "rest" }], end = stages.length - 1;
    const one = (s?: Live): Study => ({ id: s?.id || p.id, code: "", short: word(p.title, 24), title: p.title, state: s ? "wait" : st === "run" ? "run" : st === "done" ? "done" : alive(p) ? "rest" : "ended", stage: st === "done" ? end : Math.min(end, now * 2 + (s?.id === p.id ? 1 : 0)), rounds: stages.map(() => 0), cost: jobsOf(p).reduce((a, id) => a + (paid.get(id) || 0), 0), question: s ? { text: s.ask, kind: (s.type || "decision") as "decision" } : null, since: s?.since || 0, last: 0, answer: "", after: "" });
    const key = JSON.stringify(stages), home = out.find((l) => JSON.stringify(l.stages) === key), xs = asks.length ? asks.map(one) : [one()]; if (home) home.studies.push(...xs); else out.push({ key: `shared${out.length || ""}`, name: "Projects with several teams", note: "", busy: false, shared: true, stages, studies: xs }); }
  return out;
}
// what the picture to keep may show: codes and names of labs and stages. No topic, no question, no answer.
export const veil = (s: State): State => { const v = (x: Study): Study => ({ ...x, short: "", title: "", answer: "", question: x.question && { ...x.question, text: "" } }); return { ...s, labs: s.labs.map((l) => ({ ...l, studies: l.studies.map(v) })), outside: s.outside.map(v) }; };
