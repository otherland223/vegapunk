// How a team works, in plain values: who works at each stage, what the program checks, who reviews, how often, when the owner is
// asked, and where the work can be sent back to. Everything is read from the team's own team.toml (docs/TEAMS.md), which arrives as JSON
// from `factory view teams`. Without that file only the names of the stages are known, and the page says so.
export type Role = { as: string; prompt?: string; program?: string; reviews?: boolean; tools?: string[]; writes?: string[]; records?: string[]; read_limited?: boolean; write_limited?: boolean; once_per?: string; outside?: string; about?: string };
type Work = { work?: string[]; may_add?: string[]; takes?: string[]; makes?: string[]; files?: string[]; checks?: string[]; carried_checks?: string[]; verdict?: string; owner?: string; limits?: Record<string, number> };
type Step = Work & { id: string; label: string; stage?: string; modes?: string[]; mode?: Record<string, Work> };
type Way = { from: string[]; to?: string; by: string[]; when: string; work?: string[]; limit?: string; modes?: string[] };
type Question = { id: string; when: string; from?: string[]; judges?: boolean; modes?: string[] };
type Limit = { meaning: string; value?: number; exploratory?: number; confirmatory?: number };
export type Form = { name: string; purpose?: string; problem?: string; modes?: string[]; limits?: Record<string, Limit>; roles?: Record<string, Role>; lab?: Work; steps?: Step[]; back?: Way[]; questions?: Question[]; startable?: boolean; profile?: unknown; core?: string[] };   // core: what the core asks for every team

// What a check by a program looks at, in plain words. gates.py says of every check "(every key number matched)", which is true for research only.
// The only place with these words: the page of a project and the text of a question both read them here.
const CHECKS: Record<string, string> = {
  req_check: "a program check of the requirements: each has its own number and clear words, and each one that a test must prove says what the test should see",
  design_check: "a program check of the design: every requirement that must be met has its place in it, no two parts of the work change the same files, and everything it needs can be installed",
  red_check: "a program check of the new tests, before the program is built: they run, every requirement that must be met has one, and none is already met",
  green_check: "a program check of what was built: it can be built and started, and every test passes",
  verify_check: "a second full program check: it can be built and started again, and every test passes",
  release_check: "a last full program check: every test passes, and the user guide, the list of changes and the notes for operation are there" };
export function checkSay(missing: string, numbers: boolean): string | null {   // missing: a line of gate_status() in gates.py. numbers: the team checks numbers and not software. null: the line is about something else
  const k = missing.match(/^a passing (\w+)/)?.[1]; return !k ? null : numbers && k === "green_check" ? "a check in which every key number matches" : Object.hasOwn(CHECKS, k) ? CHECKS[k] : `a program check that passes (${words(k).toLowerCase()})`;
}

export type Who = { key: string; name: string; task: string; kind: "agent" | "program"; role: Role; judge: boolean };   // judge: its verdict decides
export type Back = { to: string; toName: string; by: string[]; owner: boolean; when: string; who: string[]; limit: { n: number; meaning: string } | null };   // to "": a new round at the same stage
export type Station = {
  id: string; name: string;                 // id "lab": the lab itself, before a project exists
  work: Who[]; checks: Who[]; reviews: Who[]; helpers: Who[];
  must: string[]; carried: boolean; makes: string[]; files: string[]; takes: string[];   // must: records of checks that have to pass. carried: a miss goes on with a mark
  verdict: boolean; sign: string; asks: { when: string; judges: boolean }[]; rounds: number | null; repairs: number | null; limit: number | null;   // sign: what the owner decides here, always. asks: the questions that can arise here, judges: a panel of AI judges may answer first. rounds: how many reviews before it is stuck, repairs: how many after a failed program, limit: the first limit of any kind
  gate: boolean;                            // false: no gate moves the work here, a command or the code of the team does
  backs: Back[];
};

const obj = (v: unknown): v is Record<string, any> => !!v && typeof v === "object" && !Array.isArray(v), arr = (v: unknown): string[] => (Array.isArray(v) ? v.filter((x) => typeof x === "string") : []);
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// what came over the wire: a form without steps or roles is no form, and the page then knows the team by name only
export function forms(v: unknown): Form[] {
  const core = obj(v) ? arr(v.core_questions) : [];
  return (obj(v) && Array.isArray(v.teams) ? v.teams : []).filter((t: any) => obj(t) && typeof t.name === "string").map((t: any) => {
    const ok = Array.isArray(t.steps) && t.steps.length && t.steps.every((s: any) => obj(s) && typeof s.id === "string" && typeof s.label === "string") && obj(t.roles) && Object.values(t.roles).every((r) => obj(r) && typeof r.as === "string");
    return ok ? ({ ...t, core } as Form) : { name: t.name, purpose: typeof t.purpose === "string" ? t.purpose : "", problem: typeof t.problem === "string" ? t.problem : "" };
  });
}

const WORDS: Record<string, string> = { req: "requirements", ux: "user interface", primed: "with context", unprimed: "without context", rederive: "recalculation", rederivation: "recalculation", "critic rederive": "write a recalculation", convergence: "claims assessor", converge: "weigh the claims" };
export const words = (s: string) => { const t = s.replace(/_/g, " "); return cap(WORDS[t] || t.split(" ").map((w) => WORDS[w] || w).join(" ")); };
export function who(f: Form, key: string): Who {
  const role = f.roles?.[key] || { as: key }, kind = role.program ? "program" : "agent";
  return { key, role, kind, name: words(kind === "program" ? key : role.as), task: words(key), judge: !!role.reviews && (role.as === "critic" || role.as === "adjudicator") };
}

// the stages of a team in one mode. names: what the page calls them already, by the id of the step, so that all pages use one word
export function mechanics(f: Form, mode: string, names: Map<string, string> = new Map()): { stations: Station[]; lab: Station | null } {
  if (!f.steps) return { stations: [], lab: null };
  const m = f.modes?.includes(mode) || !f.modes?.length ? mode : f.modes[0], steps = f.steps.filter((s) => !s.modes || s.modes.includes(m)).map((s) => ({ ...s, ...(s.mode?.[m] || {}) }));
  const name = (id: string) => (id === "lab" ? "the lab" : names.get(id) || steps.find((s) => s.id === id)?.label || id);
  const station = (id: string, s: Work & { stage?: string }): Station => {
    const crew = arr(s.work).map((k) => who(f, k)), added = arr(s.may_add).map((k) => who(f, k)), all = new Set([...arr(s.work), ...arr(s.may_add)]), must = [...arr(s.checks), ...arr(s.carried_checks)], isReview = (w: Who) => w.kind === "agent" && !!w.role.reviews, isCheck = (w: Who) => w.kind === "program" && arr(w.role.records).some((r) => must.includes(r));
    const limit = (n?: string) => { const l = n ? f.limits?.[n] : undefined, v = s.limits?.[n!] ?? (l as any)?.[m] ?? l?.value; return l && typeof v === "number" ? { n: v, meaning: l.meaning } : null; };
    const backs = (f.back || []).filter((b) => arr(b.from).includes(id) && (!b.modes || b.modes.includes(m)) && (!b.to || b.to !== id) && (!b.to || steps.some((x) => x.id === b.to))).map((b): Back & { keys: string[] } => {
      const by = arr(b.by).filter((k) => all.has(k)); return { keys: by, to: b.to || "", toName: b.to ? name(b.to) : "", by: by.map((k) => who(f, k).name), owner: arr(b.by).includes("owner"), when: String(b.when || ""), who: [...new Set(arr(b.work).map((k) => who(f, k).name))], limit: limit(b.limit) }; }).filter((b) => b.by.length || b.owner);
    const reviews = crew.filter(isReview), judged = backs.find((b) => b.limit && b.keys.some((k) => reviews.some((r) => r.key === k)));
    return { id, name: cap(name(id)), work: crew.filter((w) => !isReview(w) && !isCheck(w)), checks: crew.filter(isCheck), reviews, helpers: added, must: arr(s.checks), carried: arr(s.carried_checks).length > 0, makes: arr(s.makes), files: arr(s.files), takes: arr(s.takes),
      gate: id !== "lab" && !s.stage, verdict: !!s.verdict, sign: s.owner || "", asks: (Array.isArray(f.questions) ? f.questions : []).filter((q) => obj(q) && typeof q.when === "string" && (q.from ? arr(q.from).includes(id) : true) && (!q.modes || q.modes.includes(m))).map((q) => ({ when: q.when, judges: q.judges === true })), rounds: judged?.limit?.n ?? null, repairs: backs.find((b) => b.limit && b.keys.some((k) => f.roles?.[k]?.program))?.limit?.n ?? null, limit: backs.find((b) => b.limit)?.limit?.n ?? null, backs: backs.map(({ keys: _, ...b }) => b) };
  };
  return { stations: steps.map((s) => station(s.id, s)), lab: f.lab ? station("lab", f.lab) : null };
}
