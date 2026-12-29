// The plain wording of the pages: lab names, short titles, answers, card texts. It is private (it holds real results),
// so it lives in STATE/control/words.json, never in the repo. Every text about a state is tied to that state by a stamp:
// when the ledger has moved on, the page falls back to what the ledger says. A missing or broken file is no error.
import { readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export type Figure = { type: "ci"; lo: number; hi: number; pt?: number; min: number; max: number; ref: number; refLabel: string; left: string; right: string }
  | { type: "step"; min: number; max: number; ref: number; refLabel: string; left: string; right: string; from: number; to: number; fromLabel: string; toLabel: string };
export type ProjectWords = {
  code?: string; title?: string; ask?: string;
  short?: string;              // two or three words for the flag in the drawing, at most 24 letters; without it the flag shows the code alone
  replaced?: string;           // id or code of the study that took its place; else read from "Replaced by M36." in `state`
  report?: string;             // first 16 hex digits of the sha256 of the report the answer below was written from
  stamp?: string;              // status|stage|newest record id: `state`, `ended` and an experiment's `answer` hold only for it
  answer?: string; why?: string; evidence?: "weak" | "moderate" | "strong"; check?: string; caption?: string; figure?: Figure;
  state?: string; ended?: boolean; line?: string;
  groups?: { label: string; design: string; cells: string[] }[];
  points?: { h: string; t?: string; l?: string[]; see?: string[] }[];   // short texts under the answer; see: ids of related studies
  about?: { h: string; t?: string; l?: string[]; see?: string[] }[];    // what the study is about, for somebody new to it; the first entry says why it matters; true at any state
  letters?: [string, string][];           // what the short names in the report stand for
  charts?: Record<string, string>;        // file name of an agents' chart -> caption
  end?: { head: string; why?: string; not?: string; by: string; how?: string; chart?: { file: string; title: string; text: string } };   // why it ended; holds only for `stamp`
};
// a study that ran outside the factory: its report lies in STATE/control/studies/<id>.md
export type Other = ProjectWords & { lab?: string; cost?: string; date?: string; runs?: string };
export type CardWords = { title: string; text: string; line?: string; start?: string; later?: string;
  example?: string;   // what an own direction could say
  buttons?: { choice: string; label: string; help: string; note?: string; main?: boolean; confirm?: string }[] };
export type Words = { labs: Record<string, { name?: string; sub?: string; tests?: string; points?: ProjectWords["points"] }>; projects: Record<string, ProjectWords>; cards: Record<string, CardWords>; foot?: string; others: Record<string, Other> };

const cache = new Map<string, { at: number; words: Words }>();
export function loadWords(control: string): Words {
  const f = join(control || "/nonexistent", "words.json");
  let at = 0;
  try { at = statSync(f).mtimeMs; } catch { return { labs: {}, projects: {}, cards: {}, others: {} }; }
  const hit = cache.get(f);
  if (hit && hit.at === at) return hit.words;
  let words: Words = { labs: {}, projects: {}, cards: {}, others: {} };
  try {
    const w = JSON.parse(readFileSync(f, "utf8"));
    const map = (v: any) => (v && typeof v === "object" && !Array.isArray(v) ? Object.assign(Object.create(null), v) : Object.create(null));
    words = { labs: map(w.labs), projects: map(w.projects), cards: map(w.cards), others: map(w.others), foot: typeof w.foot === "string" ? w.foot : undefined };
  } catch { /* half written or broken: the ledger's own words stand in */ }
  cache.set(f, { at, words });
  return words;
}
