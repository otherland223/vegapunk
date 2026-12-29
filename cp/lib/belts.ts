// The labs of the factory, grouped by type, each with its studies in the order in which they matter: the data behind the drawing (plate.ts).
import type { Kind, Model, Proj, State } from "./model.ts";

export type Lab = { key: string; id: string; name: string; sub: string; items: Proj[]; done: Proj[]; busy?: boolean };
export type Block = { kind: Kind; labs: Lab[] };
const ORDER: State[] = ["you", "run", "pause", "stop"];

export function blocks(models: Model[], projects: Map<Model, Proj[]>): Block[] {
  const out: Block[] = (["r", "e", "s"] as Kind[]).map((kind) => ({ kind, labs: [] }));
  for (const m of models) {
    const ps = projects.get(m) || [], words = m.words.labs, soft = m.views.overview?.pack === "software";
    const labs = [...new Set(m.ledgerProjects().filter((p) => p.kind === "lab" && !["stopped", "dropped"].includes(p.status)).map((p) => p.lab as string))];
    const own = (lab: string) => m.running().some((r) => m.ledgerProjects().some((p) => p.id === r.project && p.kind === "lab" && p.lab === lab));   // the lab itself works, on ideas
    const add = (kind: Kind, lab: string, sub: string, mine: Proj[]) => out.find((b) => b.kind === kind)!.labs.push({ key: lab, id: m.ledgerProjects().find((p) => p.kind === "lab" && p.lab === lab)?.id || "", name: m.labName(lab), sub, busy: kind !== "e" && own(lab),
      items: mine.filter((p) => p.state !== "done").sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) || b.last - a.last), done: mine.filter((p) => p.state === "done").sort((a, b) => a.reported - b.reported) });
    for (const lab of [...labs, ...new Set(ps.filter((p) => p.belt !== "e" && !labs.includes(p.lab)).map((p) => p.lab))]) add(soft ? "s" : "r", lab, words[lab]?.sub || "", ps.filter((p) => p.belt !== "e" && p.lab === lab));
    for (const lab of new Set(ps.filter((p) => p.belt === "e").map((p) => p.lab))) add("e", lab, words[lab]?.tests || "", ps.filter((p) => p.belt === "e" && p.lab === lab));
  }
  return out;
}
