// @relation(SF-MON-001, SF-MON-002, SF-MON-003, SF-MON-004, SF-MON-005, scope=file)
// Where the money went, as plain values: each run of the ledger with its cost and the one group it belongs to, and the sums over them.
// No cost is guessed, and nothing that an agent wrote is judged here. lib/moneypage.ts writes the sentences and draws the picture.
import { broke } from "./broke.ts";
import { STAGES, type Kind, type Model, type Proj } from "./model.ts";
import { roleWord } from "./now.ts";
import { dayStart, ENDED, PAUSED, sumCost, type Cost } from "./stats.ts";

export type Fate = "done" | "work" | "own" | "check" | "stop" | "fail";
// The groups in the order of the picture. `fate` below gives a run the first one that fits, so it counts once and the parts add up to the whole.
export const FATES: { key: Fate; name: string; brief: string; text: string }[] = [
  { key: "done", name: "Finished work", brief: "Finished", text: "Making something in a project that has reached its result: a report, a release, or all runs of its main study." },
  { key: "work", name: "Work in progress", brief: "In progress", text: "Making something in a project that is still open. It works, waits or is paused." },
  { key: "own", name: "Work outside projects", brief: "No project", text: "Making something that belongs to no project: a lab looks for its next question or product, or the factory works on itself." },
  { key: "check", name: "Checking", brief: "Checking", text: "A run of a reviewer, critic, judge, adjudicator, auditor or checker that did not fail, in any project." },
  { key: "stop", name: "Stopped projects", brief: "Stopped", text: "Making something in a project that was stopped or dropped before it had a result." },
  { key: "fail", name: "Failed runs", brief: "Failed", text: "The run itself failed, whoever did it and in whatever project. A planned pause of a long script is not a failure." },
];
export type Tokens = { fresh: number; stored: number; cached: number; out: number; think: number | null };   // stored: the part of fresh that was also written to the cache. think: the part of out, null when the run does not say it
export type Paid = {
  id: string; usd: number | null; started: number; ended: number | null; fate: Fate; checking: boolean; failed: boolean; again: boolean; why: string;
  project: string; code: string; title: string; belt: Kind; inProject: boolean; state: string; factory: string; labKey: string; lab: string; stage: string; at: number; team: string; role: string; type: string; model: string; turns: number | null; tokens: Tokens | null;
};
export type Decision = { t: number; project: string; asked: boolean; changed: boolean | null };   // one decision of a check. changed: the next work at the same stage changed files. null: this ledger does not record files
export type Book = { paid: Paid[]; decisions: Decision[]; projects: { p: Proj; m: Model; lab: string; team: string }[] };

const CHECKER = /(^|_)(critic|reviewer|judge|adjudicator|auditor|checker)(_|$)/;
const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };
const amount = (v: unknown) => (typeof v === "number" && Number.isFinite(v) && v > 0 ? v : 0);
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const plain = (s: string) => cap(s.replace(/^\d+-/, "").replace(/[-_]/g, " "));

export function tokensOf(final: unknown, partial: unknown): Tokens | null {   // the counts at the end of the run, else the ones that a run which was cut off had reached
  for (const s of [final, partial]) {
    const u = parse(s), stored = amount(u.cache_creation_input_tokens), t = { fresh: amount(u.input_tokens) + stored, stored, cached: amount(u.cache_read_input_tokens), out: amount(u.output_tokens) }, k = u.output_tokens_details?.thinking_tokens;
    if (t.fresh + t.cached + t.out) return { ...t, think: typeof k === "number" && k >= 0 ? Math.min(k, t.out) : null };
  }
  return null;
}
export function fate(r: { failed: boolean; checking: boolean; inProject: boolean; state: string }): Fate {
  return r.failed ? "fail" : r.checking ? "check" : !r.inProject ? "own" : r.state === "done" ? "done" : r.state === "stop" ? "stop" : "work";
}

export function book(vs: { m: Model; projects: Proj[] }[], only?: { m: Model; ids: string[] }): Book {   // only: the runs of these projects of one factory
  const out: Book = { paid: [], decisions: [], projects: [] }, ids = only?.ids || [], some = (c: string, word: string) => (only ? ` ${word} ${c} IN (${ids.map(() => "?").join(",") || "NULL"})` : "");
  for (const { m, projects } of vs) {
    if (only && only.m !== m) continue;
    const cols = new Set(m.all("PRAGMA table_info(runs)").map((c) => String(c.name))), files = cols.has("files_changed");   // an older ledger has fewer columns
    const pack = String(m.views.overview?.pack || "research"), by = new Map(projects.map((p) => [p.id, p])), teamOf = (kind: string) => (kind === "experiment" ? "experiment" : pack);
    const labs = new Map<string, [string, string]>(), labOf = (raw: string | null, kind: string): [string, string] => {
      const k = kind === "meta" ? "\u0000meta" : raw || ""; let v = labs.get(k);
      if (!v) { const key = raw && kind !== "meta" ? m.labKey(raw) : ""; labs.set(k, (v = [key, kind === "meta" ? "The factory itself" : raw ? m.labName(key) : "No lab"])); }
      return v;
    };
    const judges = new Set(m.forms.filter((f) => f.name === pack || f.name === "experiment").flatMap((f) => Object.values(f.roles || {}).filter((r) => r.reviews).map((r) => r.as)));   // a team of your own names its reviewers in team.toml
    const stages = new Map<string, [string, number]>();
    for (const keys of Object.values(m.views.overview?.stages || {}) as string[][]) keys.forEach((k, i) => { if (!stages.has(k)) stages.set(k, [(pack === "research" || pack === "software" ? STAGES[pack === "software" ? "s" : "r"][i]?.name : "") || plain(k), i]); });

    // when a check first asked for changes at each stage of each project: later runs there are repeated work
    const asked = new Map<string, number>(), says = new Map<string, { t: number; asked: boolean }[]>(), work = new Map<string, { t: number; changed: boolean }[]>();
    for (const r of m.all(`SELECT project, stage, kind, created, CASE WHEN json_valid(body) THEN json_extract(body, '$.verdict') END AS verdict FROM records WHERE kind IN ('verdict','design_review','check_return')${some("project", "AND")} ORDER BY created, id`, ...ids)) {
      const no = r.kind === "check_return" || ["REVISE", "REJECT"].includes(r.verdict), k = `${r.project}|${r.stage}`; if (no && !asked.has(k)) asked.set(k, r.created);
      if (r.kind !== "check_return" && ["ACCEPT", "REVISE", "REJECT"].includes(r.verdict)) { const l = says.get(k); if (l) l.push({ t: r.created, asked: no }); else says.set(k, [{ t: r.created, asked: no }]); }
    }
    for (const r of m.all(`SELECT u.id, u.role, u.started, u.ended, u.outcome, u.failure_class, u.cost_usd, u.reason, ${["model", "tokens", "partial_tokens", "turns", "files_changed"].map((c) => (cols.has(c) ? `u.${c}` : `NULL AS ${c}`)).join(", ")}, ${PAUSED} AS paused, t.project, t.type, t.stage, p.lab, p.kind, p.status, p.stage AS at, p.title
      FROM runs u JOIN tasks t ON t.id=u.task LEFT JOIN projects p ON p.id=t.project${some("t.project", "WHERE")} ORDER BY u.started, u.id`, ...ids)) {
      const p = by.get(r.project), kind = String(r.kind || "project"), exp = kind === "experiment", role = String(r.role || ""), k = `${r.project}|${r.stage}`, first = asked.get(k), [labKey, lab] = labOf(r.lab, kind);
      const x = { failed: r.outcome === "failed" && !r.paused, checking: CHECKER.test(role) || judges.has(role), inProject: !["lab", "meta"].includes(kind), state: p ? p.state : r.status === "reported" || r.at === "reported" ? "done" : ENDED.includes(r.status) ? "stop" : "pause" };
      const [stage, at] = exp ? [r.type === "trial" ? "Test runs" : plain(String(r.type)), r.type === "trial" ? 1 : r.type === "export" ? 2 : 0] : stages.get(r.stage) || [plain(String(r.stage || "No stage")), 99];
      out.paid.push({ ...x, id: r.id, usd: r.cost_usd, started: Number(r.started || 0), ended: r.ended, fate: fate(x), again: x.inProject && first !== undefined && Number(r.started) > first && (!exp || r.type === "design_review"), why: x.failed ? broke(r) : "",
        project: r.project, code: p?.code || (x.inProject ? r.project : lab), title: p ? p.words.short || p.title : x.inProject ? String(r.title || r.project) : lab, belt: exp ? "e" : pack === "software" ? "s" : "r", factory: m.cfg.name, labKey, lab, stage, at, team: teamOf(kind),
        role: roleWord(role), type: String(r.type || ""), model: String(r.model || "").split(",").filter(Boolean).sort().join(" and ") || (role === "runner" ? "No model, a program" : "Not recorded"), turns: r.turns, tokens: tokensOf(r.tokens, r.partial_tokens) });
      if (files && !x.checking && r.outcome === "passed") { const w = { t: Number(r.started), changed: /^\s*\[\s*[^\]\s]/.test(String(r.files_changed || "")) }, l = work.get(k); if (l) l.push(w); else work.set(k, [w]); }
    }
    const records = [...work.values()].some((xs) => xs.some((x) => x.changed));
    for (const [k, ds] of says) ds.forEach((d, i) => out.decisions.push({ t: d.t, project: k.slice(0, k.indexOf("|")), asked: d.asked, changed: !d.asked || !records ? null : (work.get(k) || []).some((w) => w.changed && w.t > d.t && w.t < (ds[i + 1]?.t ?? Infinity)) }));
    for (const p of projects) if (!only || ids.includes(p.id)) out.projects.push({ p, m, lab: m.labName(p.lab), team: teamOf(p.kind) });
  }
  return out;
}

// ---------- sums ----------
export const costOf = (ps: Paid[]): Cost => sumCost(ps.map((p) => ({ cost_usd: p.usd, ended: p.ended })));
export const total = (ps: Paid[]) => ps.reduce((a, p) => a + (p.usd ?? 0), 0);
export const unknown = (ps: Paid[]) => ps.filter((p) => p.usd === null && p.ended !== null);
export const open = (ps: Paid[]) => ps.filter((p) => p.usd === null && p.ended === null);
export function groups<K>(ps: Paid[], key: (p: Paid) => K): Map<K, Paid[]> { const out = new Map<K, Paid[]>(); for (const p of ps) { const k = key(p), l = out.get(k); if (l) l.push(p); else out.set(k, [p]); } return out; }

export type Row = { key: string; name: string; href: string; tone: string; runs: number; cents: Record<Fate, number>; sum: number };
export type Flow = { rows: Row[]; cents: Record<Fate, number>; sum: number; runs: number };
const none = (): Record<Fate, number> => ({ done: 0, work: 0, own: 0, check: 0, stop: 0, fail: 0 });
// The picture in whole cents. The cents that rounding would lose go to the parts with the largest remainder, so the parts add up to the whole on the page as well.
export function flow(ps: Paid[], of: (p: Paid) => { key: string; name: string; href?: string; tone?: string }, most = 8, rest = "others", ranked = true): Flow {
  type Cell = { row: Row; f: Fate; v: number };
  const known = ps.filter((p) => p.usd !== null), rows = new Map<string, Row>(), cells = new Map<string, Cell>();
  for (const p of known) {
    const o = of(p), k = `${p.fate}|${o.key}`; let row = rows.get(o.key), c = cells.get(k);
    if (!row) rows.set(o.key, (row = { key: o.key, name: o.name, href: o.href || "", tone: o.tone || "", runs: 0, cents: none(), sum: 0 }));
    if (!c) cells.set(k, (c = { row, f: p.fate, v: 0 })); row.runs++; c.v += p.usd! * 100;
  }
  const exact = [...cells.values()], part = (c: Cell) => c.v - Math.floor(c.v); let left = Math.round(exact.reduce((a, c) => a + c.v, 0)) - exact.reduce((a, c) => a + Math.floor(c.v), 0);
  for (const c of [...exact].sort((a, b) => part(b) - part(a))) c.row.cents[c.f] += Math.floor(c.v) + (left-- > 0 ? 1 : 0);
  const add = (a: Row[]) => { const s = none(); for (const r of a) for (const f of FATES) s[f.key] += r.cents[f.key]; return s; }, whole = (c: Record<Fate, number>) => FATES.reduce((a, f) => a + c[f.key], 0);
  let all = [...rows.values()]; for (const r of all) r.sum = whole(r.cents); if (ranked) all.sort((a, b) => b.sum - a.sum);   // else in the order in which they came
  if (all.length > most) {   // the small ones stand together, and still count
    const large = [...all].sort((a, b) => b.sum - a.sum), keep = new Set(large.slice(0, most - 1)), small = large.slice(most - 1), cents = add(small);
    all = [...all.filter((r) => keep.has(r)), { key: "\u0000rest", name: `${small.length} ${rest}`, href: "", tone: "", runs: small.reduce((a, r) => a + r.runs, 0), cents, sum: whole(cents) }];
  }
  const cents = add(all); return { rows: all, cents, sum: whole(cents), runs: known.length };
}

// What each finished project cost: all its runs, also the failed ones and the checks. Beside it what the same team spent on stopped projects, outside projects and on open ones.
export type Bought = { team: string; items: { p: Proj; lab: string; c: Cost; check: number; fail: number }[]; own: number; stopped: number; outside: number; open: number };
export function bought(b: Book): Bought[] {
  const runs = groups(b.paid, (p) => `${p.factory}|${p.project}`), teams = new Map<string, Bought>(), seen = new Set<string>();
  const at = (team: string) => { let t = teams.get(team); if (!t) teams.set(team, (t = { team, items: [], own: 0, stopped: 0, outside: 0, open: 0 })); return t; };
  for (const { p, m, lab, team } of b.projects) if (p.state === "done") { const k = `${m.cfg.name}|${p.id}`, rs = runs.get(k) || [], t = at(team); seen.add(k); t.items.push({ p, lab, c: costOf(rs), check: total(rs.filter((r) => r.checking)), fail: total(rs.filter((r) => r.failed)) }); t.own += total(rs); }
  for (const [k, rs] of runs) if (!seen.has(k)) at(rs[0].team)[!rs[0].inProject ? "outside" : rs[0].state === "stop" ? "stopped" : rs[0].state === "done" ? "own" : "open"] += total(rs);
  for (const t of teams.values()) t.items.sort((a, c) => c.c.known - a.c.known);
  return [...teams.values()].sort((a, c) => c.own - a.own);
}
export const average = (t: { items: unknown[]; own: number; stopped: number; outside: number }) => ({ plain: t.items.length ? t.own / t.items.length : 0, all: t.items.length ? (t.own + t.stopped + t.outside) / t.items.length : 0 });

// ---------- time ----------
export const PERIODS = [{ key: "7", days: 7, name: "7 days" }, { key: "30", days: 30, name: "30 days" }, { key: "all", days: 0, name: "All" }];
export const since = (key: string, now: number) => { const p = PERIODS.find((x) => x.key === key); return p?.days ? dayStart(now, 1 - p.days) : 0; };
export type Step = { from: number; made: number; check: number; lost: number; unknown: number; runs: number };
export function steps(ps: Paid[], from: number, now: number): { unit: "day" | "week" | "month"; steps: Step[] } {   // every step of the time, also an empty one
  const start = dayStart(from || ps.reduce((a, p) => Math.min(a, p.started || a), now)), days = Math.round((dayStart(now) - start) / 86400) + 1, unit = days <= 31 ? "day" : days <= 60 * 7 ? "week" : "month", out: Step[] = [], d = new Date(start * 1000);
  let t = unit === "day" ? start : unit === "week" ? dayStart(start, -((d.getDay() + 6) % 7)) : new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000;
  while (t <= now) { out.push({ from: t, made: 0, check: 0, lost: 0, unknown: 0, runs: 0 }); const x = new Date(t * 1000); t = unit === "month" ? new Date(x.getFullYear(), x.getMonth() + 1, 1).getTime() / 1000 : dayStart(t, unit === "week" ? 7 : 1); }
  let i = 0;
  for (const p of ps) {   // oldest first
    if (i && p.started < out[i].from) i = 0; while (i + 1 < out.length && p.started >= out[i + 1].from) i++;
    const s = out[i]; s.runs++; if (p.usd === null) { if (p.ended !== null) s.unknown++; } else s[p.fate === "check" ? "check" : p.fate === "stop" || p.fate === "fail" ? "lost" : "made"] += p.usd;
  }
  return { unit, steps: out };
}

// the start of the first run. An old run may have none
export const begun = (ps: Paid[]): number => ps.reduce((a, p) => (p.started > 0 && (!a || p.started < a) ? p.started : a), 0);
