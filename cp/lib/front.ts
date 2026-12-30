// What the four views of the home page draw: every study that runs or waits for the owner, and the labs. It is built from rows.ts, the
// open questions and the run times in the ledger. Plain values, nothing is escaped here and nothing is written by hand.
import { blocks } from "./belts.ts";
import type { Group, Kind as Ask } from "./decide.ts";
import { opening, STAGES, type Card, type Kind, type Model, type Proj } from "./model.ts";
import { levelOf } from "./risk.ts";
import { rows, type Row } from "./rows.ts";
import { inside, owners, placeOf, projectsOf } from "./several.ts";

export type Live = {
  id: string; key: string; href: string; code: string; short: string; title: string; labKey: string; lab: string; kind: Kind | "";   // kind "": a lab or the factory itself asks
  // key: how the address of the page names it
  at: number; stage: string; need: boolean; type: Ask | "start" | ""; ask: string; since: number; runs: number[]; last: number; level: number;   // level: of the question, 1 to 4, -1 a signature, 0 not known
};
export type Room = { key: string; name: string; kind: Kind | ""; stages: number; finished: number; busy: boolean; live: Live[] };
export type Front = { live: Live[]; rooms: Room[] };   // live: the questions in their order, then what runs
export type Source = { m: Model; projects: Proj[]; asks: Group[]; since: (p: Proj) => number; ask: (c: Card) => string };

// What another study waits for comes first, then the higher level, then the longest wait; last what itself waits for another answer.
// Without a level a question counts as 2, as in the core (TYPE_DEFAULT in hips.py). A fault has at least level 3 there.
export function order<T extends { code: string; level: number; since: number; text: string }>(xs: T[]): T[] {
  const names = new Map(xs.map((a) => [a, xs.filter((b) => b !== a && new RegExp(`\\b${b.code.replace(/[^\w-]/g, "\\$&")}\\b`).test(a.text))])), held = new Set([...names.values()].flat());
  const rank = (a: T) => (names.get(a)!.length ? 3 : held.has(a) ? 0 : 1);
  return [...xs].sort((a, b) => rank(a) - rank(b) || (b.level > 0 ? b.level : 2) - (a.level > 0 ? a.level : 2) || (a.since || Infinity) - (b.since || Infinity) || 0);
}

export function front(vs: Source[], rs: Row[] = rows(vs)): Front {
  const by = new Map(rs.map((r) => [r.id, r])), open: (Live & { text: string })[] = [], run: Live[] = [];
  const times = (m: Model, id: string) => m.all("SELECT u.started, u.ended FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND u.started IS NOT NULL ORDER BY u.started", id);
  for (const v of vs) {
    const of = (p: Proj): Live => { const r = by.get(p.id)!, ts = times(v.m, p.id); return { id: r.id, key: r.code, href: r.href, code: r.code, short: r.topic, title: r.title, labKey: r.labKey, lab: r.lab, kind: r.kind, at: r.at, stage: r.stage, need: false, type: "", ask: "", since: v.since(p), runs: ts.map((t) => Number(t.started)), last: ts.reduce((a, t) => Math.max(a, Number(t.ended || t.started)), 0), level: 0 }; };
    for (const g of v.asks) {
      const c = g.main, p = v.projects.find((x) => x.id === c.project), l = v.m.ledgerProjects().find((x) => x.id === c.project), lab = l?.lab ? v.m.labKey(l.lab) : "";
      const base: Live = p ? of(p) : { id: c.project, key: c.project, href: `/project/${c.project}`, code: l?.kind === "lab" ? "Lab" : l?.plan ? "Project" : "Factory", short: "", title: l?.kind === "lab" ? v.m.labName(lab) : String(l?.title || c.project), labKey: lab, lab: lab ? v.m.labName(lab) : l?.plan ? "Project" : "The factory", kind: "", at: 0, stage: "", need: true, type: "", ask: "", since: g.since, runs: [], last: 0, level: 0 };
      const start = (c.point?.options || []).some((o: string) => /^pick\b/.test(o));
      open.push({ ...base, need: true, type: start ? "start" : g.kind, ask: v.ask(c), since: g.since, level: levelOf(c), text: String(c.point?.question || "") });
    }
    run.push(...v.projects.filter((p) => p.state === "run").map(of));
  }
  // a project with a plan stands here once, whoever asks or works for it: the project, one of its labs or one of its jobs
  const ms = vs.map((v) => v.m), own = owners(ms), jobs = vs.flatMap((v) => v.projects), seen = new Set<string>(), live: Live[] = [], busy = new Set(ms.flatMap((m) => m.running().map((r) => own.get(r.project)?.id)));
  const whole = (p: ReturnType<typeof projectsOf>[number], x?: Live): Live => { const q = placeOf(p, jobs); return { type: "", ask: "", since: 0, runs: [], last: 0, level: 0, need: false, ...x, id: p.id, key: p.id, href: `/project/${p.id}`, code: p.code, short: x?.need ? p.m.words.projects[p.id]?.short || opening(p.title, 24) : "", title: p.title, labKey: q.lab, lab: q.name, kind: q.kind, at: Math.max(0, q.at - q.first), stage: q.stages[q.at].name }; };
  for (const x of [...order(open).map(({ text: _, ...x }) => x), ...run]) { const p = own.get(x.id); if (!p) live.push(x); else if (!seen.has(p.id)) { seen.add(p.id); live.push(whole(p, x)); } }
  for (const p of projectsOf(ms)) if (p.status === "active" && busy.has(p.id) && !seen.has(p.id)) { const ts = ms.flatMap((m) => inside(p).flatMap((id) => times(m, id))); live.push(whole(p, { runs: ts.map((t) => Number(t.started)), last: Math.max(0, ...ts.map((t) => Number(t.ended || t.started))), since: Math.min(...ts.filter((t) => !t.ended).map((t) => Number(t.started)), Date.now() / 1000) } as Live)); }   // the lab itself works, before the job exists
  const left = new Set(live), rooms: Room[] = [];
  for (const b of blocks(vs.map((v) => v.m), new Map(vs.map((v) => [v.m, v.projects])))) for (const l of b.labs) {
    const mine = live.filter((x) => left.has(x) && x.labKey === l.key && (x.kind === b.kind || (!x.kind && b.kind !== "e"))); mine.forEach((x) => left.delete(x));
    rooms.push({ key: l.key, name: l.name, kind: b.kind, stages: STAGES[b.kind].length, finished: l.done.length, busy: !!l.busy && !own.has(l.id), live: mine });
  }
  if (left.size) rooms.push({ key: "", name: "The factory", kind: "", stages: 1, finished: 0, busy: false, live: [...left] });   // a question that belongs to no lab is never left out
  return { live, rooms };
}
