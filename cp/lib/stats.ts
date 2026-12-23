// Read-only queries behind the charts. Every number on the page comes from here or from `factory view`.
// Costs keep "unknown" apart from the known sum: a run without a cost never counts as 0.
import type { DatabaseSync } from "node:sqlite";
import type { Cost } from "./html.ts";

export type Run = { id: string; task: number; role: string; started: number; ended: number | null; outcome: string | null;
                    failure_class: string | null; cost_usd: number | null; project: string; stage: string; type: string };
export type Day = { t: number; n: number; passed: number; failed: number; cost: Cost };
export type StageStat = { id: string; label: string; state: "done" | "now" | "back" | "nodata" | "todo"; accept: number; sentBack: number;
                          runs: number; failed: number; cost: Cost; seconds: number };
export type Arc = { from: number; to: number; n: number; by: "review" | "owner" };
export type LogLine = { t: number; glyph: string; cls: string; project: string; text: string; run?: string; n: number };

const RUN_COLS = "u.id, u.task, u.role, u.started, u.ended, u.outcome, u.failure_class, u.cost_usd, t.project, t.stage, t.type";
const VERDICT = "CASE WHEN json_valid(body) THEN json_extract(body,'$.verdict') END";

function addCost(c: Cost, r: { cost_usd: number | null; ended: number | null }) {
  if (r.cost_usd !== null) c.known += r.cost_usd; else if (r.ended === null) c.open++; else c.unknown++;
}
export function sumCost(rs: { cost_usd: number | null; ended: number | null }[]): Cost {
  const c = { known: 0, unknown: 0, open: 0, n: rs.length };
  for (const r of rs) addCost(c, r);
  return c;
}

export function dayStart(t: number, shift = 0): number {   // local midnight, safe across a clock change
  const d = new Date(t * 1000);
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + shift).getTime() / 1000;
}

function json(s: unknown): any {
  try { return JSON.parse(String(s ?? "null")) ?? {}; } catch { return {}; }
}

export function firstLine(s: unknown, max = 140): string {
  const line = String(s ?? "").split("\n").find((x) => x.trim()) || "";
  return line.length > max ? line.slice(0, max - 1).trimEnd() + "…" : line;
}

export class Stats {
  db: DatabaseSync;
  constructor(db: DatabaseSync) { this.db = db; }
  all(sql: string, ...p: any[]): any[] { return this.db.prepare(sql).all(...p) as any[]; }

  runsSince(t: number): Run[] { return this.all(`SELECT ${RUN_COLS} FROM runs u JOIN tasks t ON t.id=u.task WHERE u.started>=? ORDER BY u.started`, t); }
  lastRuns(n: number): Run[] { return this.all(`SELECT ${RUN_COLS} FROM runs u JOIN tasks t ON t.id=u.task ORDER BY u.started DESC LIMIT ?`, n).reverse(); }
  projectRuns(id: string): Run[] { return this.all(`SELECT ${RUN_COLS} FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started`, id); }

  days(count: number, now = Date.now() / 1000): Day[] {
    const out: Day[] = [];
    for (let i = count - 1; i >= 0; i--) out.push({ t: dayStart(now, -i), n: 0, passed: 0, failed: 0, cost: sumCost([]) });
    const at = new Map(out.map((d) => [d.t, d]));
    for (const r of this.runsSince(out[0].t)) {
      const d = at.get(dayStart(r.started));
      if (!d) continue;
      d.n++; d.cost.n++;
      if (r.outcome === "passed") d.passed++; else if (r.outcome) d.failed++;
      addCost(d.cost, r);
    }
    return out;
  }

  // of the latest tasks with a finished first run: how many passed on that run
  firstTry(limit = 200, project = ""): { n: number; passed: number } {
    const r = this.all(`SELECT COUNT(*) AS n, COALESCE(SUM(outcome='passed'), 0) AS passed FROM (
      SELECT f.outcome FROM (SELECT u.task, u.outcome, u.ended, u.started, ROW_NUMBER() OVER (PARTITION BY u.task ORDER BY u.started, u.id) AS k
        FROM runs u JOIN tasks t ON t.id=u.task WHERE ?='' OR t.project=?) f
      WHERE f.k=1 AND f.ended IS NOT NULL ORDER BY f.started DESC LIMIT ?)`, project, project, limit)[0];
    return { n: r.n, passed: r.passed };
  }

  // known cost of every run of each project that reached "reported", oldest first
  reports(): { project: string; t: number; cost: Cost }[] {
    const at = new Map(this.all("SELECT project, MAX(created) AS t FROM events WHERE kind='advanced' AND json_valid(body) AND json_extract(body,'$.to')='reported' GROUP BY project").map((r) => [r.project, r.t]));
    return this.all(`SELECT p.id AS project, p.created, COUNT(u.id) AS n, COALESCE(SUM(u.cost_usd), 0) AS known, SUM(u.ended IS NOT NULL AND u.cost_usd IS NULL) AS unknown, SUM(u.id IS NOT NULL AND u.ended IS NULL AND u.cost_usd IS NULL) AS open
      FROM projects p LEFT JOIN tasks t ON t.project=p.id LEFT JOIN runs u ON u.task=t.id WHERE p.stage='reported' GROUP BY p.id`)
      .map((r) => ({ project: r.project, t: at.get(r.project) ?? r.created, cost: { known: r.known, unknown: r.unknown || 0, open: r.open || 0, n: r.n } })).sort((a, b) => a.t - b.t);
  }

  byRole(): { key: string; n: number; failed: number; seconds: number; cost: Cost }[] {
    return this.all(`SELECT role AS key, COUNT(*) AS n, SUM(outcome='failed') AS failed, COALESCE(SUM(ended-started), 0) AS seconds,
      COALESCE(SUM(cost_usd), 0) AS known, SUM(ended IS NOT NULL AND cost_usd IS NULL) AS unknown, SUM(ended IS NULL AND cost_usd IS NULL) AS open FROM runs GROUP BY role ORDER BY known DESC, n DESC`)
      .map((r) => ({ key: r.key, n: r.n, failed: r.failed || 0, seconds: r.seconds, cost: { known: r.known, unknown: r.unknown, open: r.open, n: r.n } }));
  }

  verdictsByStage(): { stage: string; accept: number; sentBack: number }[] {
    return this.all(`SELECT stage, SUM(v='ACCEPT') AS accept, SUM(v IN ('REVISE','REJECT')) AS sentBack FROM (SELECT stage, ${VERDICT} AS v FROM records WHERE kind='verdict')
      WHERE stage IS NOT NULL GROUP BY stage`).map((r) => ({ stage: r.stage, accept: r.accept || 0, sentBack: r.sentBack || 0 }));
  }

  perProject(): Map<string, { n: number; failed: number; last: number; cost: Cost }> {
    return new Map(this.all(`SELECT t.project, COUNT(*) AS n, SUM(u.outcome='failed') AS failed, MAX(COALESCE(u.ended, u.started)) AS last,
      COALESCE(SUM(u.cost_usd), 0) AS known, SUM(u.ended IS NOT NULL AND u.cost_usd IS NULL) AS unknown, SUM(u.ended IS NULL AND u.cost_usd IS NULL) AS open FROM runs u JOIN tasks t ON t.id=u.task GROUP BY t.project`)
      .map((r) => [r.project, { n: r.n, failed: r.failed || 0, last: r.last, cost: { known: r.known, unknown: r.unknown, open: r.open, n: r.n } }]));
  }

  queued(): Map<string, number> {
    return new Map(this.all("SELECT project, COUNT(*) AS n FROM tasks WHERE status='queued' GROUP BY project").map((r) => [r.project, r.n]));
  }

  moves(project = ""): Map<string, { frm: string; to: string; by: string; t: number }[]> {
    const out = new Map<string, any[]>();
    for (const e of this.all("SELECT project, body, created FROM events WHERE kind='advanced' AND (?='' OR project=?) ORDER BY id", project, project)) {
      const b = json(e.body);
      if (!out.has(e.project)) out.set(e.project, []);
      out.get(e.project)!.push({ frm: String(b.frm ?? ""), to: String(b.to ?? ""), by: String(b.by ?? ""), t: e.created });
    }
    return out;
  }

  verdicts(project = ""): any[] {
    return this.all(`SELECT id, project, stage, run, created, ${VERDICT} AS verdict FROM records WHERE kind='verdict' AND (?='' OR project=?) ORDER BY id`, project, project);
  }

  // ---------- the log ----------
  log(limit: number): LogLine[] {
    const skip = ["work_started", "worker_started", "worker_ends", "operator_action", "owner_action", "idle"];
    const ev = this.all(`SELECT project, kind, body, created FROM events WHERE kind NOT IN (${skip.map(() => "?").join(",")}) ORDER BY id DESC LIMIT ?`, ...skip, limit * 2);
    const runs = this.all(`SELECT ${RUN_COLS} FROM runs u JOIN tasks t ON t.id=u.task ORDER BY COALESCE(u.ended, u.started) DESC LIMIT ?`, limit * 2) as Run[];
    const lines: LogLine[] = [...ev.map(eventLine), ...runs.map(runLine)].sort((a, b) => b.t - a.t);
    const out: LogLine[] = [];
    for (const l of lines) {   // equal neighbours fold into one line with a count
      const p = out[out.length - 1];
      if (p && p.project === l.project && p.text === l.text && p.cls === l.cls) { p.n++; continue; }
      if (out.length === limit) break;
      out.push(l);
    }
    return out;
  }
}

function runLine(r: Run): LogLine {
  const base = { project: r.project, run: r.id, n: 1 };
  if (!r.ended) return { ...base, t: r.started, glyph: "dot", cls: "agent", text: `${r.role} started ${r.type}` };
  return r.outcome === "passed" ? { ...base, t: r.ended, glyph: "check", cls: "ok", text: `${r.role} passed ${r.type}` }
                                : { ...base, t: r.ended, glyph: "cross", cls: "fail", text: `${r.role} failed ${r.type}${r.failure_class ? ` (${r.failure_class})` : ""}` };
}

export function stageIndex(stage: string): number {
  const h = String(stage).split("-")[0];
  return /^\d+$/.test(h) ? Number(h) : stage === "reported" ? 99 : -1;
}

export function eventLine(e: { project: string | null; kind: string; body: string | null; created: number }): LogLine {
  const b = json(e.body);
  const L = (glyph: string, cls: string, text: string): LogLine => ({ t: e.created, project: e.project || "", glyph, cls, text, n: 1 });
  const why = firstLine(b.reason, 110);
  switch (e.kind) {
    case "advanced":
      if (b.to === "reported") return L("check", "ok", "reported");
      return stageIndex(b.to) < stageIndex(b.frm)
        ? L("back", String(b.by).startsWith("owner") ? "human" : "fail", `sent back ${b.frm} → ${b.to}`)
        : L("next", "ok", `gate passed ${b.frm} → ${b.to}`);
    case "fix_loop": return L("back", "mute", `fix round queued, task ${b.task}`);
    case "task_hold": return L("you", "human", `task ${b.task} on hold: ${why}`);
    case "task_quarantine": return L("you", "human", `task ${b.task} in quarantine: ${why}`);
    case "task_requeue": return L("next", "mute", `task ${b.task} requeued by ${b.writer}`);
    case "task_cancel": return L("cross", "mute", `task ${b.task} cancelled by ${b.writer}`);
    case "task_queued": return L("ring", "mute", `task ${b.task} queued${why ? `: ${why}` : ""}`);
    case "answer_applied": return L("you", "human", `answer applied: ${firstLine(b.effect, 110)}`);
    case "owner_signed": return L("lock", "human", `owner signed ${b.stage}: ${b.verdict}`);
    case "design_frozen": return L("lock", "mute", `design ${b.design} frozen`);
    case "trials_scheduled": return L("ring", "mute", `${b.n} trials scheduled for ${b.design}`);
    case "small_run_scheduled": return L("ring", "mute", `small run scheduled for ${b.design}`);
    case "spawned": return L("next", "ok", `project started from card ${b.card}`);
    case "meta_trigger": return L("ring", "mute", `meta-audit triggered: ${b.trigger}`);
    case "spend_stop": return L("stop", "fail", `spend stop on ${b.design}: $${Number(b.spent).toFixed(2)} of $${b.ceiling}`);
    case "budget_cap": return L("stop", "fail", `daily cap reached: $${b.spent} of $${b.cap}`);
    case "infra_stop": return L("stop", "fail", `infrastructure stop on ${b.design}`);
    case "disk_floor": return L("stop", "fail", "disk floor reached");
    case "runner_exception": return L("cross", "fail", `task ${b.task}: ${why}`);
    case "stopped": return L("stop", "human", "factory stopped");
    case "resumed": return L("next", "human", "factory resumed");
    case "project_stopped": return L("stop", "human", `project stopped: ${why}`);
    case "project_paused": return L("pause", "human", `project paused: ${why}`);
    case "project_resumed": return L("next", "human", "project resumed");
    default: return L("open", "mute", e.kind.replace(/_/g, " ") + (b.task ? `, task ${b.task}` : ""));
  }
}

// Where a project is on its stage line. "done" needs an `advanced` event out of that stage. A stage before the
// current one without such an event is "nodata" (the project joined the ledger later). "back" was reached before
// and lies ahead again after a send-back.
export function stageLine(p: { stage: string }, stages: string[], labels: string[], runs: Run[], verdicts: any[], moves: { frm: string; to: string; by: string }[]): { stages: StageStat[]; arcs: Arc[] } {
  const cur = p.stage === "reported" ? stages.length : stages.indexOf(p.stage);
  const left = new Set(moves.filter((m) => stages.indexOf(m.frm) < (m.to === "reported" ? 1e9 : stages.indexOf(m.to))).map((m) => m.frm));
  const seen = new Set(moves.flatMap((m) => [m.frm, m.to]));
  const out: StageStat[] = stages.map((id, i) => {
    const rs = runs.filter((r) => r.stage === id), vs = verdicts.filter((v) => v.stage === id);
    const state = i === cur ? "now" : i < cur ? (left.has(id) ? "done" : "nodata") : seen.has(id) || rs.length ? "back" : "todo";
    const idx = stageIndex(id);
    return { id, label: String(labels[idx] ?? id), state, accept: vs.filter((v) => v.verdict === "ACCEPT").length,
             sentBack: vs.filter((v) => v.verdict === "REVISE" || v.verdict === "REJECT").length, runs: rs.length,
             failed: rs.filter((r) => r.outcome === "failed").length, cost: sumCost(rs), seconds: rs.reduce((a, r) => a + (r.ended ? r.ended - r.started : 0), 0) };
  });
  const arcs = new Map<string, Arc>();
  for (const m of moves) {
    const f = stages.indexOf(m.frm), t = stages.indexOf(m.to);
    if (f < 0 || t < 0 || t >= f) continue;
    const by = m.by.startsWith("owner") ? "owner" : "review";
    const k = `${f}>${t}:${by}`;
    if (!arcs.has(k)) arcs.set(k, { from: f, to: t, n: 0, by });
    arcs.get(k)!.n++;
  }
  return { stages: out, arcs: [...arcs.values()] };
}

// ---------- triage of the open points ----------
// The ledger keeps a point open until it is answered, also when its task has moved on. This says what the ledger
// knows about that. Nothing is hidden: the page lists the overtaken points too, with every button.
export function triage(point: any, project: any, task: any): { live: boolean; why: string } {
  if (project && ["reported", "stopped", "dropped"].includes(project.status)) return { live: false, why: `the project is ${project.status}` };
  if (task && !["hold", "quarantine", "failed"].includes(task.status)) return { live: false, why: `task ${task.id} is ${task.status} now` };
  return { live: true, why: "" };
}
export function pointTask(point: any): number | null {   // the runner writes "Task <id> (<type>) is on hold: ..."
  const m = String(point.question || "").match(/^Task (\d{1,12}) \(/);
  return m ? Number(m[1]) : null;
}
