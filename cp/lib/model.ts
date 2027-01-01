// What one factory looks like right now: its projects with their place on the belt, the questions that need the owner,
// and the work that would start. Every number comes from the read-only ledger or from `factory view`.
import type { DatabaseSync } from "node:sqlite";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import type { Config } from "./config.ts";
import { DECIDES, ENDED, pointTask, Stats, triage, type Cost } from "./stats.ts";
import type { Form } from "./mechanics.ts";
import { remember } from "./remember.ts";
import { isTalk, talkOf, yours } from "./interviews.ts";
import { loadWords, type CardWords, type ProjectWords, type Words } from "./words.ts";

export type State = "you" | "run" | "pause" | "stop" | "done";
export type Kind = "r" | "e" | "s" | "d";
const BELT: Record<string, Kind> = { software: "s", discovery: "d" };   // the team of a ledger. Another team takes the look of research, with its own stages
export const beltOf = (m: { views: { overview?: any } }): Kind => BELT[String(m.views.overview?.pack)] || "r";
export const SEVERAL = "mission";   // the ledger of the projects with a plan of one or more teams (factory/core/missions.py). The page never says this word
export type Part = { project: string; code: string; title: string; team: string; step: number; round: number; now: boolean };   // the project and the turn that a lab was made for. now: this team works on it at present
export type Proj = {
  id: string; code: string; title: string; ask: string; lab: string; kind: string; belt: Kind; status: string; stage: string; at: number; count: string; mode: string;
  full: string; state: State; words: ProjectWords; fresh: boolean; cost: Cost; runs: number; last: number; failed: number; reported: number; design: Design | null; passed?: number; after?: string; view: any;   // passed: how many of its stages a finished project has behind it. after: what took its place, when that exists (successors)
};
export type Design = { id: string; sha: string; pilot: boolean; trials: number; accepted: boolean; signed: boolean; done: number; open: number };
export type Card = { key: string; project: string; point: any | null; design: Design | null; words: CardWords | null; repeats: number[]; created: number };
export type Ready = { project: string; type: string; n: number; usd: number | null; known: boolean };

export const TYPES: Record<Kind, { name: string; text: string; end: string }> = {
  r: { name: "Research labs", text: "Study data that already exists. 10 stages, AI reviewers must accept 8 of them. Ends in a report.", end: "Reported" },
  e: { name: "Experiment labs", text: "Run their own tests and grade them by machine. You sign every main study. Ends in a new data set.", end: "Finished" },
  s: { name: "Software labs", text: "Turn a product brief into working software. 6 stages, each tested by machine and reviewed by AI. Ends in a release.", end: "Released" },
  d: { name: "Discovery labs", text: "Find out whether an idea should be built. 4 stages, AI reviewers must accept the brief. Ends in a product brief.", end: "Brief ready" },
};
// mark: "ok" = AI reviewers must accept before the project goes on, "sign" = the owner signs
// sign: what the stage is about, for the furniture and symbols of a drawing (SIGNS in views/kit.ts)
const list = (xs: [string, string, string][]) => xs.map(([name, mark, sign]) => ({ name, mark, sign }));
export const STAGES: Record<Kind, { name: string; mark: string; sign: string }[]> = {
  r: list([["Question", "ok", "desk"], ["Is it new?", "ok", "shelf"], ["Data", "ok", "cabinets"], ["Design", "ok", "board"], ["Data access", "", "door"], ["Analysis", "ok", "screen"], ["Claims", "ok", "cards"], ["Check", "ok", "scales"], ["Writing", "", "typewriter"], ["Review", "ok", "table"]]),
  e: list([["Small test review", "ok", "board"], ["Small test runs", "", "flask"], ["Main study review", "sign", "desk"], ["Main study runs", "", "racks"], ["Export", "", "paper"]]),   // the team's three steps (factory/packs/experiment/team.toml), the first two once for each kind of design
  s: list([["Requirements", "ok", "paper"], ["Design", "ok", "board"], ["Tests", "ok", "tubes"], ["Build", "ok", "crane"], ["Verify", "ok", "scales"], ["Release", "ok", "open door"]]),
  d: list([["Search", "", "shelf"], ["Check", "", "scales"], ["Brief", "", "typewriter"], ["Review", "ok", "table"]]),
};
export const DONE: Record<Kind, string> = { r: "Reported", e: "Finished", s: "Released", d: "Brief ready" };   // where a finished study stands
export const stageWord = (k: Kind, at: number) => { const n = STAGES[k][at].name; return n === "Is it new?" ? "the novelty check" : n.toLowerCase(); };
const RECENT = 14 * 86400;   // an open note older than this no longer calls for the owner on the home page

const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };

// the project that took the place of this one, as its words say it: an id or a code, "" when none did
export const replacedBy = (p: Pick<Proj, "words" | "fresh" | "after">): string => p.after ?? said(p);
// the words can name a project that does not exist. Only where all projects are known can that be seen, and then every page says the same
export function successors(ps: Proj[], others: string[] = []): void { const known = new Set([...ps.flatMap((p) => [p.id, p.code]), ...others]); for (const p of ps) { const to = said(p); p.after = known.has(to) && to !== p.id && to !== p.code ? to : ""; } }
const said = (p: Pick<Proj, "words" | "fresh">): string => p.words.replaced || (p.fresh && p.words.state?.match(/\bReplaced by ([A-Z]{1,2}\d{1,3})\b/)?.[1]) || "";
export function short(s: string, max: number): string {   // never cuts inside a word
  const t = s.replace(/\s+/g, " ").trim();
  return t.length <= max ? t : t.slice(0, max).replace(/\s+\S*$/, "").replace(/\s*\([^()]*$/, "").replace(/[\s,;:\-]+$/, "") + "…";
}

// the beginning of a title that can stand alone: whole words, no dots, and no "of" or "the" at its end
export const opening = (s: string, max: number) => { let t = short(s, max).replace(/…$/, ""); if (t !== s.trim()) while (/\s(a|an|the|of|for|to|in|on|at|by|with|from|and|or|that|which|is|as|per)$/i.test(t)) t = t.replace(/\s+\S+$/, ""); return t; };

export function codeOf(id: string): string {   // "labT-t36" is T36, "k43" is K43, "moss-01" is M01
  const last = id.split("-").pop() || id;
  return (/^[a-z]{1,2}\d+$/i.test(last) ? last : /^\d+$/.test(last) ? id[0] + last : id).toUpperCase().slice(0, 6);
}

export class Model {
  cfg: Config;
  db: DatabaseSync;
  stats: Stats;
  views: { overview?: any; points?: any } = {};
  viewError = "";      // why the factory cannot be read now: `views` then holds what was known at `lastGood`, and nothing can be answered
  lastGood = 0;        // when `views` was last read without an error, 0: never
  forms: Form[] = [];  // the teams that are installed, from `factory view teams`. Empty: an older factory, or not read yet
  answered = new Set<number>();   // questions this page has answered: closed for good, also while an older reading still lists them
  lastRead = 0;
  partOf: (lab: string) => Part | null = () => null;   // set by the pages, which know the other ledgers

  constructor(cfg: Config, db: DatabaseSync) { this.cfg = cfg; this.db = remember(db); this.stats = new Stats(this.db); }
  all(sql: string, ...p: any[]): any[] { return this.db.prepare(sql).all(...p) as any[]; }
  one(sql: string, ...p: any[]): any { return this.db.prepare(sql).get(...p) as any; }

  get words(): Words { return loadWords(this.cfg.control); }
  stopped(): boolean { return existsSync(join(this.cfg.state, "STOP")); }
  running(): any[] { return (this.views.overview?.running || []) as any[]; }
  ledgerProjects(): any[] { const gone = this.retired(); return ((this.views.overview?.projects || []) as any[]).filter((p) => !gone.has(p.id)); }

  // What was never a study: a test run once wrote its own projects into the real ledger, and the owner retired them with
  // the words below. Only a stopped project with exactly this decision about itself is left out, so a real study that is
  // merely stopped always stays. Its runs keep their cost in every total.
  retired(): Set<string> {
    const said = new Set(this.all("SELECT project, verbatim FROM decisions WHERE verbatim LIKE '%-> stopped: not a study:%'")
      .filter((d) => new RegExp(`^project ${String(d.project).replace(/[^A-Za-z0-9_-]/g, "\\$&")} \\S+ -> stopped: not a study: `).test(d.verbatim)).map((d) => d.project));
    return said.size ? new Set(this.all("SELECT id FROM projects WHERE status='stopped'").map((p) => p.id).filter((id) => said.has(id))) : said;
  }

  labKey(lab: string | null): string {   // experiments write the lab as "C", labs as "labC"
    const labs = this.ledgerProjects().filter((p) => p.kind === "lab").map((p) => p.lab);
    return !lab ? "" : labs.includes(lab) || !labs.includes("lab" + lab) ? lab : "lab" + lab;
  }
  labName(lab: string): string {
    const own = this.ledgerProjects().find((p) => p.kind === "lab" && p.lab === lab);
    const part = this.partOf(lab);   // a lab that was made for a project has no name of its own: it gets the beginning of the title, and its team
    return this.words.labs[lab]?.name || (part ? `${opening(part.title, 24)}, ${part.team}${part.round > 1 ? ` ${part.round}` : ""}` : own ? String(own.title).split(":")[0] : lab || "No lab");
  }

  stamp(p: { id: string; status: string; stage: string }): string {
    return `${p.status}|${p.stage}|${this.one("SELECT COALESCE(MAX(id), 0) AS m FROM records WHERE project=?", p.id).m}`;
  }
  reportFile(id: string): string { return join(this.cfg.state, "projects", id, ...(beltOf(this) === "d" ? ["brief.md"] : ["report", "report.md"])); }   // what a job leaves to read
  reportSha(id: string): string {
    try { return createHash("sha256").update(readFileSync(this.reportFile(id))).digest("hex").slice(0, 16); } catch { return ""; }
  }

  // ---------- experiments: the design in work and how far its trials are ----------
  design(id: string): { now: Design | null; at: number; finished: boolean } {
    const revs = this.all("SELECT body FROM records WHERE project=? AND kind='design_review' ORDER BY id", id).map((r) => parse(r.body));
    const count = new Map<string, { done: number; open: number }>();
    for (const t of this.all("SELECT status, input, COUNT(*) AS n FROM tasks WHERE project=? AND type='trial' AND status!='cancelled' GROUP BY status, input", id)) {
      const d = String(parse(t.input).design_id ?? ""), c = count.get(d) || { done: 0, open: 0 };
      if (["done", "failed"].includes(t.status)) c.done += t.n; else c.open += t.n;
      count.set(d, c);
    }
    const signs = this.all("SELECT item, verdict FROM owner_verdicts WHERE project=? AND stage='design' ORDER BY id", id);
    const ds: Design[] = this.all("SELECT body FROM records WHERE project=? AND kind='design' ORDER BY id", id).map((r) => {
      const b = parse(r.body), rev = revs.filter((v) => v.design_id === b.id && v.design_sha === b.sha).pop();
      const c = count.get(b.id) || { done: 0, open: 0 };
      return { id: String(b.id), sha: String(b.sha), pilot: b.pilot !== false, trials: Number(b.trials) || c.done + c.open, accepted: rev?.verdict === "ACCEPT",
               signed: signs.filter((s) => s.item === `design:${b.id}:${b.sha}`).pop()?.verdict === "approve", ...c };
    });
    const main = ds.filter((d) => !d.pilot), ran = (d: Design) => d.done + d.open > 0;
    const m = main.filter(ran).pop();
    if (m) return { now: m, at: 3, finished: !m.open && m.done >= m.trials };
    const open = ds.filter((d) => d.pilot && d.open).pop();
    if (open) return { now: open, at: 1, finished: false };
    const ready = main[main.length - 1];
    if (ready) return { now: ready, at: 2, finished: false };
    const did = ds.filter((d) => d.pilot && d.done).pop();
    if (did) return { now: did, at: 2, finished: false };
    if (!ds.length && count.size) { const c = [...count.values()].reduce((a, x) => ({ done: a.done + x.done, open: a.open + x.open })); return { now: null, at: c.open ? 1 : 2, finished: false }; }
    return { now: ds[ds.length - 1] || null, at: 0, finished: false };
  }

  solved(id: string, design: string, cells: string[]): { ok: number; n: number } {
    const rows = this.all("SELECT body FROM records WHERE project=? AND kind='trial'", id).map((r) => parse(r.body)).filter((b) => b.design_id === design && cells.includes(b.cell_id));
    return { ok: rows.filter((b) => Number(b.all_pass) === 1).length, n: rows.length };
  }

  // ---------- projects ----------
  projects(cards = this.cards()): Proj[] {
    const per = this.stats.perProject(), words = this.words, need = new Set(cards.map((c) => c.project)), run = new Set(this.running().map((r) => r.project));
    const when = new Map(this.stats.reports().map((r) => [r.project, r.t]));
    const own = beltOf(this), none = { known: 0, unknown: 0, open: 0, n: 0 };
    const out = { get: (id: string) => this.one("SELECT 1 AS x FROM records WHERE project=? AND kind='export' LIMIT 1", id) };   // an experiment ends with its last run, the export comes after it
    const card = this.db.prepare("SELECT body FROM records WHERE project=? AND kind='card' ORDER BY id LIMIT 1");
    return this.ledgerProjects().filter((p) => p.kind === "project" || p.kind === "experiment").map((p) => {
      const w = words.projects[p.id] || {}, belt: Kind = p.kind === "experiment" ? "e" : own;
      const d = belt === "e" ? this.design(p.id) : null, s = per.get(p.id), fresh = !!w.stamp && w.stamp === this.stamp(p);
      const stages: string[] = this.views.overview?.stages?.[p.mode] || [];
      const reported = p.status === "reported" || p.stage === "reported" || !!d?.finished;
      const at = d ? d.at : Math.max(0, Math.min(STAGES[belt].length - 1, stages.indexOf(p.stage)));
      const n = d?.now && (d.at === 1 || d.at === 3) ? `${d.now.done}/${Math.max(d.now.trials, d.now.done + d.now.open)}` : "";
      const state: State = reported ? "done" : ["stopped", "dropped"].includes(p.status) || (fresh && w.ended) ? "stop" : need.has(p.id) ? "you" : run.has(p.id) ? "run" : "pause";
      // the ledger cuts the question of a study at 80 characters, its card has all of it
      const part = this.partOf(p.lab), cut = String(p.title).replace(/^[A-Z]{1,2}\d+[: ]+/, ""), asked = p.kind === "project" ? String(parse((card.get(p.id) as any)?.body).question || "").trim() : "", full = cut && asked.startsWith(cut.trim()) ? asked : "";
      return { id: p.id, code: w.code || (part ? `${part.code.slice(0, 4)}-${part.step}` : codeOf(p.id)), title: w.title || (full ? short(full, 80) : cut), full, ask: w.ask || "", lab: this.labKey(p.lab), kind: p.kind, belt, status: p.status, stage: p.stage,
               at, count: n, mode: p.mode, state, words: w, fresh, cost: s?.cost || none, runs: s?.n || 0, failed: s?.failed || 0, last: s?.last || 0, reported: reported ? when.get(p.id) || s?.last || 0 : 0, design: d?.now || null, passed: belt === "e" && !out.get(p.id) ? STAGES.e.length - 1 : STAGES[belt].length, view: p };
    });
  }

  // ---------- questions ----------
  // every open point, with what the ledger knows about it. Nothing is dropped: what is not a card is on the notes page.
  points(project = ""): any[] {
    const gone = this.retired(), pts = ((this.views.points?.points || []) as any[]).filter((p) => (!project || p.project === project) && !gone.has(p.project) && !this.answered.has(p.record));
    const projects = new Map(this.all("SELECT id, status, stage, kind FROM projects").map((p) => [p.id, p]));
    const task = this.db.prepare("SELECT id, status, type FROM tasks WHERE id=?"), rec = this.db.prepare("SELECT created, stage, body FROM records WHERE id=?");
    const out = pts.map((p) => {
      const t = pointTask(p), row = t === null ? null : (task.get(t) as any) || null, r = p.record ? (rec.get(p.record) as any) : null;
      const at = projects.get(p.project), body = parse(r?.body), acts = DECIDES.test(String(body.action || "")), research = this.views.overview?.pack !== "software";
      // decides: the study waits for this answer. settled: the study has ended, and the factory takes no answer any more
      return { ...p, task: row, created: r?.created ?? 0, body, status: at?.status, settled: acts && ENDED.includes(at?.status),
               decides: at?.kind !== "lab" && (acts || (!body.action && body.blocking === true && p.options?.length > 0)), ...triage(research ? { ...p, stage: r?.stage } : p, at, row, body, this.mainRun(p.project)) };
    }).sort((a, b) => (b.record || 0) - (a.record || 0));
    // the factory asks a round limit again each time it hits it: the newest one stands for all of them
    // Only the software pack closes a copy without an effect: the research pack takes any free answer as "ask me again".
    if (this.views.overview?.pack === SEVERAL) for (const p of out) if (p.live && p.status !== "active") { p.live = false; p.why = "the project stops"; }
    const newest = new Map<string, any>(), closes = this.views.overview?.pack === "software";
    for (const p of out) {
      if (!p.live || !p.record || p.body.action !== "round_limit") continue;
      const k = `${p.project}|${p.short}`, first = newest.get(k), any = newest.get(p.project);
      if (first) { p.live = false; p.why = `the same question as note ${first.record}${closes ? ", which closes this one too" : ""}`; if (closes) p.repeatOf = first.record; }
      else if (any) { p.live = false; p.why = `it comes back when the question in note ${any.record} is answered`; newest.set(k, p); }
      else { newest.set(k, p); newest.set(p.project, p); }
    }
    // "nothing is planned, buy a round?" is no question while work is open, or while another question decides whether the study goes on.
    // The factory refuses that round too (refusal() in the research pack), so it is not offered. `held`: it may come back.
    const seen = new Set<string>(), open = this.db.prepare("SELECT COUNT(*) AS n FROM tasks WHERE project=? AND status IN ('queued','ready','running','hold','quarantine')");
    for (const p of out) {
      const idle = /^idle:/.test(String(p.body.action || "")); if (!p.live || !(idle || (p.body.action === "round_limit" && !closes))) continue;
      const n = Number((open.get(p.project) as any).n), first = n || !idle ? null : out.find((q) => q !== p && q.live && q.project === p.project && !/^idle:/.test(String(q.body.action || "")) && (q.decides || q.kind === "checkpoint") && this.isCard(q));
      if (n || first) { p.live = false; p.held = true; p.why = n ? `${n === 1 ? "one task of this study is" : `${n} tasks of this study are`} queued or at work` : `${first.record ? `question ${first.record} of this study` : "the signature this study waits for"} comes first`; }
      else if (idle && seen.has(p.project)) { p.live = false; p.held = true; p.why = "a newer note asks the same"; }
      else if (idle) seen.add(p.project);
    }
    return out;
  }

  // the run whose numbers are the main result now (the rule of newest_analysis_result in the research pack)
  mainRun(project: string): string {
    return this.one("SELECT run FROM records WHERE project=? AND kind='result' AND writer='runner' AND json_valid(body) AND COALESCE(json_extract(body,'$.source'), 'analysis')='analysis' ORDER BY id DESC LIMIT 1", project)?.run || "";
  }

  isCard(p: any, now = Date.now() / 1000): boolean {
    if (!p.live || p.status === "paused") return false;
    if (isTalk(p.body)) return yours(talkOf(this, p.body));   // from the invitation to the end of the talk it waits for the expert, not for the owner
    if (p.options?.length === 1 && p.options[0] === "noted") return false;
    if (p.kind === "checkpoint") return true;
    return p.decides || (p.body.blocking === true && p.options?.length > 0) || now - p.created < RECENT;
  }

  cards(): Card[] {
    const words = this.words.cards, pts = this.points();
    const out: Card[] = pts.filter((p) => this.isCard(p)).map((p) => ({ key: `point:${p.record ?? p.id}`, project: p.project, point: p, design: null, words: words[p.body_sha] || null, created: p.created,
      repeats: pts.filter((q) => q.repeatOf && q.repeatOf === p.record).map((q) => q.record) }));
    // a main study that a reviewer accepted waits for the signature. The factory raises no point for it.
    for (const p of this.ledgerProjects()) {
      if (p.kind !== "experiment" || p.status !== "active" || out.some((c) => c.project === p.id)) continue;
      const { now, at } = this.design(p.id);
      // the plan is ready, or a part of it ran and the next part waits for the owner
      if (!now || now.pilot || !now.accepted || !(at === 2 || (at === 3 && !now.open && now.done < now.trials))) continue;
      const key = `design:${now.id}:${now.sha}`;
      out.push({ key, project: p.id, point: null, design: now, words: now.done ? null : words[key] || null, repeats: [], created: 0 });
    }
    return out.filter((c) => !this.later()[c.key]);
  }
  later(): Record<string, number> { return parse(readText(join(this.cfg.control || "/nonexistent", "later.json"))); }

  // ---------- what starts when the factory starts (the rules of runner.lease_next) ----------
  ready(): Ready[] {
    const rows = this.all(`SELECT t.id, t.project, t.type, t.input, t.status FROM tasks t JOIN projects p ON p.id=t.project WHERE p.status='active' AND t.status IN ('queued','ready','hold','quarantine') ORDER BY t.id`);
    const mean = this.db.prepare("SELECT AVG(u.cost_usd) AS usd FROM runs u JOIN tasks t ON t.id=u.task WHERE t.type=? AND (?='' OR t.project=?) AND u.cost_usd IS NOT NULL");
    const held = new Set<string>(), out = new Map<string, Ready>();
    for (const t of rows) {
      if (["hold", "quarantine"].includes(t.status)) { if (t.project !== "meta") held.add(t.project); continue; }
      if (held.has(t.project)) continue;
      const k = `${t.project}|${t.type}`, r = out.get(k) || { project: t.project, type: t.type, n: 0, usd: 0, known: true };
      const usd = (mean.get(t.type, t.type === "trial" ? t.project : "", t.project) as any)?.usd;
      r.n++;
      if (usd === null || usd === undefined) r.known = false; else r.usd! += usd;
      out.set(k, r);
    }
    return [...out.values()];
  }
}

function readText(f: string): string { try { return readFileSync(f, "utf8"); } catch { return ""; } }
