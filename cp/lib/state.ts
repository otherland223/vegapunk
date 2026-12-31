// The state of the factory as the visualizations get it (views/kit.ts). Everything comes from the open questions, from rows.ts and
// from the ledger; what they do not say stays "" or null. No other place prepares data for a drawing.
import type { Lab, Sign, Stage, State, Study } from "../views/kit.ts";
import { blocks, turns } from "./belts.ts";
import { sentBack } from "./brief.ts";
import type { Front, Live } from "./front.ts";
import { days } from "./home.ts";
import { legsOf, owners, placeOf, projectsOf, spentBy, teamWord, type Project } from "./several.ts";
import { opening, DONE, short, STAGES, type Kind, type Model, type Proj } from "./model.ts";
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
const KINDS: Record<Kind, string> = { r: "Research", e: "Experiments", s: "Software", d: "Discovery" }, kindOf = (m: Model | undefined, k: Kind) => { const own = String(m?.views.overview?.pack || ""); return k === "r" && own && own !== "research" ? cap(own) : KINDS[k]; };   // a team that this program does not know keeps its own name
const word = (s: string, n: number) => short(s, n).replace(/…$/, "");

export function drawState(vs: Source[], f: Front, rs: Row[], now = Date.now() / 1000): State {
  const row = new Map(rs.map((r) => [r.id, r])), live = new Map(f.live.map((s) => [s.id, s])), made: { kind: Kind; of: string; lab: Lab }[] = [], placed = new Set<string>();
  const ask = (s?: Live): Pick<Study, "question" | "since"> => ({ question: s?.need ? { text: s.ask, kind: (s.type || "decision") as "decision" } : null, since: s?.need ? s.since : 0 });
  const guest = (s: Live): Study => { placed.add(s.id); return { id: s.id, code: s.code.slice(0, 7), short: "", title: s.title, state: "wait", stage: 0, rounds: [], cost: null, last: 0, answer: "", after: "", ...ask(s) }; };   // the lab itself or the factory asks
  const projects = projectsOf(vs.map((v) => v.m)), jobs = vs.flatMap((v) => v.projects), shown = new Set<string>(), own = owners(vs.map((v) => v.m));
  // A project with a plan is one row in the lab of the team that works on it now, with the stages of this team (placeOf in several.ts)
  const labFor = (p: Project): Lab => { const q = placeOf(p, jobs), s = live.get(p.id), st = q.m && q.job ? sentBack(q.m, q.job) : new Map<number, number>(), legs = legsOf(p), end = q.stages.length - 1, run = q.m?.running().filter((x) => own.get(x.project)?.id === p.id).map((x) => Number(x.started)).filter(Boolean) || [], r = q.job ? row.get(q.job.id) : undefined, over = p.status === "reported" || (p.status === "active" && q.at === end); placed.add(p.id);
    const x: Study = { id: p.id, code: p.code, short: p.m.words.projects[p.id]?.short || opening(p.title, 24), title: p.title, state: s?.need ? "wait" : s ? "run" : over ? "done" : ["active", "stopping"].includes(p.status) ? "rest" : "ended", stage: q.at, rounds: q.stages.map((_, i) => (i < q.first ? 0 : st.get(i - q.first) || 0)), cost: spentBy(p), ...ask(s), ...(s?.need ? {} : { since: run.length ? Math.min(...run) : 0 }), last: r?.finished || q.job?.last || Number(p.m.one("SELECT created FROM projects WHERE id=?", p.id)?.created) || 0, answer: over ? answer(r) : "", after: "", ...(legs ? { teams: legs } : {}) };
    return { key: `${q.lab}/${q.kind}`, name: q.name, note: "", kind: kindOf(q.m, q.kind), busy: false, project: teamWord(q.team), stages: q.stages, studies: [x] }; };
  for (const v of vs) for (const b of blocks([v.m], new Map([[v.m, v.projects]]))) for (const l of b.labs) {
    const part = v.m.partOf?.(l.key); if (part) { const p = projects.find((x) => x.id === part.project)!; if (part.now && !shown.has(p.id)) { shown.add(p.id); made.push({ kind: b.kind, of: `${v.m.cfg?.name}/${l.key}`, lab: labFor(p) }); } continue; }   // an earlier team stands only in the mark of the project
    const groups = groupsOf(v.m, b.kind, [...l.items, ...l.done]);
    let i = 0; for (const g of groups) {
      const end = g.stages.length - 1, study = (p: Proj): Study => { const r = row.get(p.id), s = live.get(p.id), st = sentBack(v.m, p); placed.add(p.id);
        const at = p.state === "done" ? end : g.keys.length ? Math.max(0, g.keys.indexOf(p.stage)) : Math.min(p.at, end), old = r?.replacedBy ? row.get(r.replacedBy)?.code || "" : "", run = v.m.running().filter((x) => x.project === p.id).map((x) => Number(x.started)).filter(Boolean);
        return { id: p.id, code: p.code, short: word(r?.topic || "", 24), title: p.title, state: s?.need ? "wait" : p.state === "run" ? "run" : p.state === "done" ? "done" : p.state === "stop" ? "ended" : "rest", stage: at, rounds: g.stages.map((_, j) => st.get(j) || 0),
          cost: p.cost.n && p.cost.unknown + p.cost.open === p.cost.n ? null : p.cost.known, ...ask(s), ...(s?.need ? {} : { since: run.length ? Math.min(...run) : 0 }), last: r?.finished || p.last, answer: p.state === "done" || p.state === "pause" ? answer(r) : "", after: old }; };
      made.push({ kind: b.kind, of: `${v.m.cfg?.name}/${l.key}`, lab: { key: `${l.key}/${b.kind}${i || ""}`, name: l.name, note: b.kind === "e" ? "Experiments" : i ? "Other stages" : "", kind: kindOf(v.m, b.kind), busy: !!l.busy && !i, stages: g.stages,
        studies: [...g.ps.map(study), ...(i || b.kind === "e" ? [] : f.live.filter((s) => !s.kind && s.labKey === l.key && !placed.has(s.id)).map(guest))].sort((x, y) => x.stage - y.stage || x.last - y.last || (x.code < y.code ? -1 : 1)) } }); i++;
    }
  }
  const labs = turns(made, (x) => x.kind, (x) => x.of).map((x) => x.lab); labs.push(...projects.filter((p) => !shown.has(p.id)).map(labFor));   // the lab does not exist yet, or this page does not read its ledger
  const lost = f.live.filter((s) => s.need && !placed.has(s.id)).map(guest); if (lost.length) labs.push({ key: "factory", name: "The factory", note: "", busy: false, stages: [{ name: "Asks you", sign: "desk" }, { name: "Done", sign: "rest" }], studies: lost });
  const one = (m: Model, q: string) => { try { return Number(Object.values(m.one(q) || {})[0]) || 0; } catch { return 0; } }, sum = (q: string) => vs.reduce((a, v) => a + one(v.m, q), 0), d = new Date(now * 1000), month = new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000;
  const ready = vs.reduce((a, v) => a + v.m.ready().reduce((b, r) => b + r.n, 0), 0), open = sum("SELECT COUNT(*) FROM tasks t JOIN projects p ON p.id=t.project WHERE p.status NOT IN ('stopped','dropped','reported') AND t.status IN ('queued','ready','hold','quarantine')"), data = sum("SELECT COUNT(*) FROM datasets");
  return { now, stopped: vs.length > 0 && vs.every((v) => v.m.stopped()), labs, waiting: f.live.filter((s) => s.need).map((s) => s.id), running: f.live.filter((s) => !s.need).map((s) => s.id),
    outside: rs.filter((r) => r.outside).map((r) => ({ id: r.id, code: r.code, short: word(r.topic, 24), title: r.title, state: "done", stage: 0, rounds: [], cost: r.cost, question: null, since: 0, last: r.finished || 0, answer: answer(r), after: "" })),
    queue: { ready, held: Math.max(0, open - ready) }, record: { runs: sum("SELECT COUNT(*) FROM runs"), data: data || null, days: days(vs.map((v) => v.m), now).map((x) => x.cost.known), month: sum(`SELECT SUM(cost_usd) FROM runs WHERE started>=${month}`) } };
}
// what the picture to keep may show: codes and names of labs and stages. No topic, no question, no answer. A lab that was made for a project has its title in its name, so the code stands there.
export const veil = (s: State): State => { const v = (x: Study): Study => ({ ...x, short: "", title: "", answer: "", question: x.question && { ...x.question, text: "" }, ...(x.teams ? { teams: x.teams.map((l) => ({ ...l, cost: null })) } : {}) }); return { ...s, labs: s.labs.map((l) => ({ ...l, ...(l.project ? { name: `${l.studies[0]?.code}, ${l.project}` } : {}), studies: l.studies.map(v) })), outside: s.outside.map(v) }; };
