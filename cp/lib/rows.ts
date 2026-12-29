// One row for each study, whatever its kind: what it asks, what came out, how sure that is, where it stands, what it cost.
// The Studies list, the Results page and the findings on the home page read only this. Plain values, nothing is escaped here.
import { check, CHECKED } from "./decide.ts";
import { num, type Cost } from "./html.ts";
import { existsSync, readFileSync } from "node:fs";
import { short, STAGES, type Kind, type Model, type Proj, type State } from "./model.ts";
import { spent } from "./now.ts";
import { brief1 } from "./story.ts";
import { opened, plainWords } from "./study.ts";
import type { Figure, Other } from "./words.ts";

export type Outcome = "yes" | "no" | "answered" | "released" | "open" | "untested" | "unknown" | "";   // "" while a study has not ended with a report
export type Row = {
  id: string; href: string; code: string; title: string; question: string; topic: string;
  lab: string; labKey: string; kind: Kind | ""; outside: boolean;     // outside: run by hand, without the factory's checks
  state: State; stage: string; at: number; of: number; count: string;
  answer: string; verdict: string; rest: string;                     // the answer whole, and split after its first sentence
  why: string; outcome: Outcome; evidence: "weak" | "moderate" | "strong" | "";
  checked: boolean;                                                  // the answer was written from the report as it is now
  check: { state: "matched" | "differed" | "mixed" | "unchecked"; text: string } | null; checkNote: string;
  tests: string;                                                     // released software: how many tests passed in the last full check
  figure: Figure | null; caption: string; squares: { label: string; ok: number; n: number }[];
  cost: Cost | null; costText: string; runs: number;
  started: number; last: number; finished: number; dateText: string;   // seconds; 0 = not known. dateText only for studies from outside
  replacedBy: string;                                                // id of the study that took its place
  paused: "you" | "factory" | "";                                    // who took it out of the queue
  note: string;                                                      // where it stands, in one plain sentence, only while that is true
};

// the question of a study as a headline: a title that asks, else the plain question, else the whole question on its card
export function questionOf(p: Pick<Proj, "title" | "ask" | "full">): string { const t = p.title.trim(), a = p.ask.trim(); return /\?$/.test(t) ? t : /\?/.test(a) ? a : /…$/.test(t) && p.full ? p.full : t; }
// "No. It predicted worse." is "No." and "It predicted worse."
export function splitAnswer(s: string): [string, string] { const m = s.trim().match(/^(.*?[.!?])\s+(?=[A-Z0-9“"])([^]*)$/); return m ? [m[1], m[2]] : [s.trim(), ""]; }
export const OUTCOME: Record<Exclude<Outcome, "">, string> = { yes: "Yes", no: "No", answered: "Answered", released: "Released", open: "Open", untested: "No answer", unknown: "Not known" };
export const REVIEWED = "The report changed since its answer was put in plain words.";

// the newest check that ran all tests of a program (FULL in factory/packs/software/baseline.py)
export function lastTests(m: Model, id: string): { n: number; passed: number; t: number } | null {
  const r = m.one("SELECT created, json_extract(body,'$.cases') AS n, json_extract(body,'$.failed') AS bad FROM records WHERE project=? AND kind IN ('green_check','verify_check','release_check') AND json_valid(body) AND json_extract(body,'$.cases')>0 ORDER BY id DESC LIMIT 1", id);
  return r ? { n: Number(r.n), passed: Number(r.n) - Number(r.bad || 0), t: Number(r.created) } : null;
}
const testLine = (x: ReturnType<typeof lastTests>) => (x ? `${num(x.passed)} of ${num(x.n)} tests passed` : "");

// only a plain "Yes." or "No," is a verdict: "No difference larger than ..." is an answer
const outcomeOf = (text: string): Outcome => { const y = text.match(/^(yes|no)(?=[.,:;!]|$)/i)?.[1].toLowerCase(); return /could not be tested/i.test(text) ? "untested" : y === "yes" || y === "no" ? y : "answered"; };
export const unanswered = (o: Outcome) => o === "open" || o === "untested";   // a question without an answer has no grade, whatever the words say
// what a finished study says: the checked plain words, or the plain paragraph of its report. A report may also say that its question stayed open.
export function said(m: Model, p: Proj): { text: string; plain: string; open: boolean; ok: boolean; outcome: Outcome } {
  if (p.belt === "d") { const b = brief1(m, p.id), text = b.choice ? `It recommends: ${b.choice.toLowerCase()}. ${b.claim}`.trim() : "Finished. The brief is ready to read."; return { text, plain: "", open: false, ok: false, outcome: "" }; }   // a recommendation is no answer to a question
  const f = m.reportFile(p.id), src = existsSync(f) ? readFileSync(f, "utf8") : "", plain = plainWords(src).replace(/\*\*/g, "").replace(/^[a-z]/, (c) => c.toUpperCase()), why = opened(src), ok = !!p.words.answer && p.words.report === m.reportSha(p.id);
  const text = ok ? p.words.answer! : why ? short(why, 220) : plain ? short(plain, 220) : p.words.answer ? REVIEWED : "Finished. Its answer is not in plain words yet.", soft = p.belt === "s", o = soft ? "released" : ok ? outcomeOf(text) : "answered";
  if (soft) return { text: ok || plain ? text : "Released.", plain, open: false, ok, outcome: "released" };
  return { text, plain, open: !!why, ok, outcome: o === "untested" ? o : why ? "open" : ok || plain ? o : "unknown" };
}

export function row(m: Model, p: Proj, born = Number(m.one("SELECT created FROM projects WHERE id=?", p.id)?.created || 0)): Row {
  const w = p.words, over = p.state === "done" && p.belt !== "e", s = over ? said(m, p) : null, fresh = p.fresh, answer = s ? s.text : p.belt === "e" && fresh ? w.answer || "" : "", ok = s ? s.ok : !!answer, [verdict, rest] = splitAnswer(answer), k = over ? check(m, p.id) : null;
  const next = w.replaced || (fresh && w.state?.match(/\bReplaced by ([A-Z]{1,2}\d{1,3})\b/)?.[1]) || "";
  return { id: p.id, href: `/project/${p.id}`, code: p.code, title: p.title, question: questionOf(p), topic: w.short || "", lab: m.labName(p.lab), labKey: p.lab, kind: p.belt, outside: false,
    state: p.state, stage: STAGES[p.belt][p.at].name, at: p.at, of: STAGES[p.belt].length, count: p.count, answer, verdict: s?.outcome === "untested" ? "No answer." : verdict, rest, why: ok ? w.why || "" : p.state === "stop" && fresh ? w.end?.head || "" : "", outcome: s ? s.outcome : "", evidence: ok && over && !unanswered(s!.outcome) ? w.evidence || "" : "", checked: ok,
    check: k && { state: k.state, text: CHECKED[k.state] }, checkNote: ok ? w.check || "" : "", tests: over && p.belt === "s" ? testLine(lastTests(m, p.id)) : "", figure: ok ? w.figure || null : null, caption: ok ? w.caption || "" : "",
    squares: (w.groups || []).map((g) => ({ label: g.label, ...m.solved(p.id, g.design, g.cells) })).filter((g) => g.n), cost: p.cost, costText: spent(p.cost), runs: p.runs, started: born, last: p.last, finished: p.reported, dateText: "", replacedBy: next, paused: p.state !== "pause" ? "" : p.status === "paused" ? "you" : String(p.status).startsWith("paused") ? "factory" : "", note: fresh ? w.state || "" : "" };
}
export function outsideRow(id: string, w: Other): Row {
  const answer = w.answer || "", [verdict, rest] = splitAnswer(answer);
  return { id, href: `/study/${id}`, code: w.code || id.toUpperCase(), title: w.title || "", question: questionOf({ title: w.title || "", ask: w.ask || "", full: "" }), topic: w.short || "", lab: w.lab || "", labKey: "", kind: "", outside: true, state: "done", stage: "", at: 0, of: 0, count: "", answer, verdict: answer && outcomeOf(answer) === "untested" ? "No answer." : verdict, rest, why: w.why || "",
    outcome: answer ? outcomeOf(answer) : "unknown", evidence: unanswered(outcomeOf(answer)) ? "" : w.evidence || "", checked: !!answer, check: null, checkNote: w.check || "", tests: "", figure: w.figure || null, caption: w.caption || "", squares: [], cost: null, costText: w.cost || "not known", runs: 0, started: 0, last: 0, finished: 0, dateText: w.date || "", replacedBy: "", paused: "", note: "" };
}
// all studies of all factories, and the ones from outside. What a test accident left behind is no study (Model.retired).
export function rows(vs: { m: Model; projects: Proj[] }[], others: Record<string, Other> = {}): Row[] {
  const out = vs.flatMap(({ m, projects }) => { const born = new Map(m.all("SELECT id, created FROM projects").map((r) => [r.id, Number(r.created || 0)])); return projects.map((p) => row(m, p, born.get(p.id) || 0)); });
  const all = [...out, ...Object.entries(others).map(([id, w]) => outsideRow(id, w))], id = new Map(all.map((r) => [r.code, r.id]));
  for (const r of all) if (r.replacedBy) { const to = id.get(r.replacedBy) || (all.some((x) => x.id === r.replacedBy) ? r.replacedBy : ""); r.replacedBy = to === r.id ? "" : to; }
  return all;
}
