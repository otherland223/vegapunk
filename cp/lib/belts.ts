// The labs of the factory, grouped by type, each with its studies in the order in which they matter: the data behind the drawing (plate.ts).
import { beltOf, type Kind, type Model, type Proj, type State } from "./model.ts";

export type Lab = { key: string; id: string; name: string; sub: string; items: Proj[]; done: Proj[]; busy?: boolean };
export type Block = { kind: Kind; labs: Lab[] };
// The labs one team after the other, so that each kind of team is seen at once: the first lab of research, of software, of experiments and of discovery, then
// the second ones. Inside a team the order is that of the ledger, the oldest first, so it changes only when a lab comes or goes.
export function turns<T>(xs: T[], kind: (x: T) => Kind, lab: (x: T) => string): T[] {
  const rows = (["r", "s", "e", "d"] as Kind[]).map((k) => { const by = new Map<string, T[]>(); for (const x of xs) if (kind(x) === k) by.set(lab(x), [...(by.get(lab(x)) || []), x]); return [...by.values()]; });
  return Array.from({ length: Math.max(0, ...rows.map((r) => r.length)) }, (_, i) => rows.flatMap((r) => r[i] || [])).flat();
}
const ORDER: State[] = ["you", "run", "pause", "stop"];

export function blocks(models: Model[], projects: Map<Model, Proj[]>): Block[] {
  const out: Block[] = (["r", "e", "s", "d"] as Kind[]).map((kind) => ({ kind, labs: [] }));
  for (const m of models) {
    const ps = projects.get(m) || [], words = m.words.labs, own1 = beltOf(m);
    const labs = [...new Set(m.ledgerProjects().filter((p) => p.kind === "lab" && !["stopped", "dropped"].includes(p.status)).map((p) => p.lab as string))];
    const own = (lab: string) => m.running().some((r) => m.ledgerProjects().some((p) => p.id === r.project && p.kind === "lab" && p.lab === lab));   // the lab itself works, on ideas
    const add = (kind: Kind, lab: string, sub: string, mine: Proj[]) => out.find((b) => b.kind === kind)!.labs.push({ key: lab, id: m.ledgerProjects().find((p) => p.kind === "lab" && p.lab === lab)?.id || "", name: m.labName(lab), sub, busy: kind !== "e" && own(lab),
      items: mine.filter((p) => p.state !== "done").sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) || b.last - a.last), done: mine.filter((p) => p.state === "done").sort((a, b) => a.reported - b.reported) });
    for (const lab of [...labs, ...new Set(ps.filter((p) => p.belt !== "e" && !labs.includes(p.lab)).map((p) => p.lab))]) add(own1, lab, words[lab]?.sub || "", ps.filter((p) => p.belt !== "e" && p.lab === lab));
    for (const lab of new Set(ps.filter((p) => p.belt === "e").map((p) => p.lab))) add("e", lab, words[lab]?.tests || "", ps.filter((p) => p.belt === "e" && p.lab === lab));
  }
  return out;
}
