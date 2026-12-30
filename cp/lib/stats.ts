// Read-only queries behind the charts. Every number on the page comes from here or from `factory view`.
// Costs keep "unknown" apart from the known sum: a run without a cost never counts as 0.
import type { DatabaseSync } from "node:sqlite";
import type { Cost } from "./html.ts";
export type { Cost };

export type Run = { id: string; task: number; role: string; started: number; ended: number | null; outcome: string | null;
                    failure_class: string | null; cost_usd: number | null; project: string; stage: string; type: string };

// a script that stopped at its time limit on purpose and went on later; the same rule as paused_sql in factory/core/db.py
export const PAUSED = "COALESCE(u.outcome='paused' OR u.outcome='failed' AND u.started < COALESCE((SELECT CAST(value AS REAL) FROM meta WHERE key='paused_outcome_since'), 9e99) AND (u.reason LIKE '%time budget%' AND u.reason NOT LIKE '%SCRIPT STOP%' OR u.id IN (SELECT json_extract(body, '$.run') FROM events WHERE kind='script_pause')), 0)";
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
  projectRuns(id: string): Run[] { return this.all(`SELECT ${RUN_COLS} FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started`, id); }

  // known cost of every run of each project that reached "reported", oldest first
  reports(): { project: string; t: number; cost: Cost }[] {
    const at = new Map(this.all("SELECT project, MAX(created) AS t FROM events WHERE kind='advanced' AND json_valid(body) AND json_extract(body,'$.to')='reported' GROUP BY project").map((r) => [r.project, r.t]));
    return this.all(`SELECT p.id AS project, p.created, COUNT(u.id) AS n, COALESCE(SUM(u.cost_usd), 0) AS known, SUM(u.ended IS NOT NULL AND u.cost_usd IS NULL) AS unknown, SUM(u.id IS NOT NULL AND u.ended IS NULL AND u.cost_usd IS NULL) AS open
      FROM projects p LEFT JOIN tasks t ON t.project=p.id LEFT JOIN runs u ON u.task=t.id WHERE p.stage='reported' GROUP BY p.id`)
      .map((r) => ({ project: r.project, t: at.get(r.project) ?? r.created, cost: { known: r.known, unknown: r.unknown || 0, open: r.open || 0, n: r.n } })).sort((a, b) => a.t - b.t);
  }

  perProject(): Map<string, { n: number; failed: number; last: number; cost: Cost }> {
    return new Map(this.all(`SELECT t.project, COUNT(*) AS n, SUM(u.outcome='failed' AND NOT ${PAUSED}) AS failed, MAX(COALESCE(u.ended, u.started)) AS last,
      COALESCE(SUM(u.cost_usd), 0) AS known, SUM(u.ended IS NOT NULL AND u.cost_usd IS NULL) AS unknown, SUM(u.ended IS NULL AND u.cost_usd IS NULL) AS open FROM runs u JOIN tasks t ON t.id=u.task GROUP BY t.project`)
      .map((r) => [r.project, { n: r.n, failed: r.failed || 0, last: r.last, cost: { known: r.known, unknown: r.unknown, open: r.open, n: r.n } }]));
  }

  queued(): Map<string, number> {
    return new Map(this.all("SELECT project, COUNT(*) AS n FROM tasks WHERE status='queued' GROUP BY project").map((r) => [r.project, r.n]));
  }

}

// ---------- triage of the open points ----------
// The ledger keeps a point open until it is answered, also when its task has moved on. This says what the ledger
// knows about that. Nothing is hidden: the page lists the overtaken points too, with every button.
// The questions whose answer decides how a study goes on, the same list as DECIDES in core/points.py and in the software pack. A study that ended takes no answer to them.
export const DECIDES = /^(idle:|round_limit|revise_limit:|lab_head_wait|confirm_release:|confirm_mismatch:|carried_primary:|not_estimable_primary:|spend_stop:|infra_stop:|(hang|stuck|design_conflict|incomplete_review|trace_infra|limit|report|silent)$)/;
export const ENDED = ["reported", "stopped", "dropped"];
export function triage(point: any, project: any, task: any, body: any = {}, main = ""): { live: boolean; why: string } {
  if (project && ENDED.includes(project.status)) return { live: false, why: `the project is ${project.status}` };
  if (task && !["hold", "quarantine", "failed"].includes(task.status)) return { live: false, why: `task ${task.id} is ${task.status} now` };
  // the factory refuses the answer to a round limit of a stage that the project is not at (software pack, apply_answer)
  // these questions of the research pack are about one stage: once the study has left it, the factory takes no answer and asks anew (core/points.py, deciding)
  if (point.stage && project?.stage && point.stage !== project.stage && /^(idle:|round_limit$|revise_limit:|lab_head_wait$)/.test(String(body.action || "")))
    return { live: false, why: `it is about ${point.stage}, the study is at ${project.stage}` };
  if (body.action === "round_limit" && body.stage && project?.stage && body.stage !== project.stage && body.reopen_from !== project.stage)
    return { live: false, why: `it is about ${body.stage}, the project is at ${project.stage}` };
  // it asks about the numbers of one run; a newer analysis has other numbers and is compared on its own
  const about = String(body.action || "").match(/^carried_primary:(r[0-9]{14}-[0-9a-f]{6})$/);
  if (about && main && about[1] !== main) return { live: false, why: "a newer analysis run has replaced the one it asks about" };
  return { live: true, why: "" };
}
export function pointTask(point: any): number | null {   // the runner writes "Task <id> (<type>) is on hold: ..."
  const m = String(point.question || "").match(/^Task (\d{1,12}) \(/);
  return m ? Number(m[1]) : null;
}
