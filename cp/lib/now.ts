// What happens at this moment and what happened since yesterday, from the ledger only.
import { broke } from "./broke.ts";
import { count, dollars, esc, num, plural, span, stamp, usd } from "./html.ts";
import { words } from "./mechanics.ts";
import { replacedBy, STAGES, stageWord, type Model, type Proj } from "./model.ts";
import { dayStart, PAUSED, sumCost, type Cost } from "./stats.ts";

const LEASE = 300;   // LEASE_SECONDS in runner.py: a run at work renews its lease each minute to this long from then
const QUIET = LEASE + 60;   // longer than this without a sign of life is odd while something should be running

const TASK: Record<string, string> = { trial: "a test run", design_review: "a review of the test plan", meta_audit: "a self-check of the factory", critic: "a review", panel_primed: "a review", panel_unprimed: "a review", review_primed: "a review",
  review_unprimed: "a review", adjudicator: "the decision over the reviews", lab_head: "the next step of the lab head", critic_rederive: "a second calculation, being written", run_rederive: "a second calculation", analysis_script: "writing the analysis script",
  run_script: "the analysis script", analysis_plan: "the analysis plan", data_plan: "the data plan", fetch: "loading the data", fetch_docs: "loading documents", write_report: "writing the report", build_report: "building the report", novelty: "the novelty check",
  interpret: "reading the results", converge: "weighing the claims", verify: "checking the claims", implement: "building the software", interview: "an interview with an expert" };
export const taskWord = (t: string) => !t ? "a task" : (/^hip_/.test(t) ? "a judgement on an open question" : TASK[t]) || `${String(t).replace(/_/g, " ")}`;
export const roleWord = (r: unknown) => words(/^hip_/.test(String(r)) ? "judge" : String(r ?? ""));   // the same names as on the page of a lab
const VERDICT: Record<string, string> = { ACCEPT: "accepted", REVISE: "asked for changes", REJECT: "rejected" };
export function verdictOf(r: { structured?: unknown }): string { try { return VERDICT[JSON.parse(String(r.structured ?? "null"))?.verdict] || ""; } catch { return ""; } }
// a review that asked for changes did its own work well, but nobody should read it as "passed"
export const outcome = (r: any) => (!r.outcome ? "running" : r.paused ? "paused" : r.outcome !== "passed" ? `<span class="bad">failed</span>` : verdictOf(r) ? `<b>${verdictOf(r)}</b>` : "passed");

// ---------- signs of life ----------
export function beat(m: Model, run = ""): number {   // the last time a run at work renewed its lease
  const r = m.one(`SELECT MAX(t.lease_deadline) AS t FROM tasks t JOIN runs u ON u.task=t.id WHERE t.status='running' AND u.ended IS NULL${run ? " AND u.id=?" : ""}`, ...(run ? [run] : []));
  return r?.t ? r.t - LEASE : 0;
}
export function lastEvent(m: Model): number {
  return Math.max(0, m.one("SELECT MAX(created) AS t FROM events").t || 0, m.one("SELECT MAX(created) AS t FROM records").t || 0, m.one("SELECT MAX(COALESCE(ended, started)) AS t FROM runs").t || 0, beat(m));
}
export const ago = (t: number, busy = false) => `<time data-ago="${Number(t)}"${busy ? ` data-quiet="${QUIET}"` : ""}>${span(Date.now() / 1000 - t)}</time>`;
// the line on every page: who needs you, what runs, and the age of the newest event; it stands out when a factory at work has gone quiet
export function alive(models: Model[], need: number, run: number): string {
  const now = Date.now() / 1000, all = models.map((m) => ({ busy: m.running().length > 0, t: lastEvent(m) })).filter((x) => x.t), work = all.filter((x) => x.busy), stopped = models.length > 0 && models.every((m) => m.stopped());
  const lost = models.filter((m) => m.viewError), seen = Math.min(...lost.map((m) => m.lastGood));
  if (lost.length) return `<span class="pulse">${lost.length === models.length ? "State not known" : "State of one factory not known"}.${seen > 0 ? ` Last read ${ago(seen)} ago.` : ""}</span>`;
  const say = `${need ? `${count(need)} ${need === 1 ? "needs" : "need"} you` : "Nothing needs you"}, ${stopped ? "the factory is stopped" : run ? `${count(run).toLowerCase()} ${run === 1 ? "runs" : "run"}` : work.length ? "agents are at work" : "nothing runs"}.`;
  const t = work.length ? Math.min(...work.map((x) => x.t)) : Math.max(0, ...all.map((x) => x.t));
  const loud = stopped || (work.length > 0 && now - t > QUIET);   // else only a screen reader hears it: the pages stay calm while all is well
  return `<span class="pulse${loud ? "" : " vh"}">${say} ${t ? `<span class="age${work.length && now - t > QUIET ? " old" : ""}">Last event ${ago(t, work.length > 0)} ago</span>` : "No event yet"}</span>`;
}

// ---------- a study under way ----------
export const lastRuns = (m: Model, id: string, n: number): any[] => m.all(`SELECT u.*, ${PAUSED} AS paused, t.type FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started DESC, u.id DESC LIMIT ?`, id, n);
export function sinceAccepted(m: Model, id: string): { t: number; cost: Cost } | null {
  const t = m.one("SELECT MAX(created) AS t FROM events WHERE project=? AND kind='advanced'", id)?.t;
  return t ? { t, cost: sumCost(m.all("SELECT u.cost_usd, u.ended FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND u.started>=?", id, t)) } : null;
}
export type Work = { role: string; type: string; started: number; beat: number };   // a run at this moment. beat: its last sign of life, 0 when none is recorded
export const workOf = (m: Model, id: string): Work[] => m.running().filter((r) => r.project === id).map((r) => ({ role: r.role, type: r.type, started: Number(r.started), beat: beat(m, r.run) }));
export function atWork(m: Model, p: Proj): string {
  const live = m.running().filter((r) => r.project === p.id);
  if (live.length) return live.map((r) => { const b = beat(m, r.run), quiet = b > 0 && Date.now() / 1000 - b > QUIET;
    return `<p class="say">${esc(roleWord(r.role))}: ${esc(taskWord(r.type))}</p><p class="mut">For <time data-since="${Number(r.started)}">${span(Date.now() / 1000 - r.started)}</time>. ${b ? `<span class="age${quiet ? " old" : ""}">Last sign of life ${ago(b, true)} ago.</span>` : "No sign of life is recorded."}${r.run ? ` <a href="/run/${esc(r.run)}">Open this run</a>` : ""}</p>`; }).join("");
  const [r] = lastRuns(m, p.id, 1), next = m.one("SELECT type FROM tasks WHERE project=? AND status IN ('queued','ready') ORDER BY id LIMIT 1", p.id);
  return `<p class="say">Nothing is running.</p><p class="mut">${r ? `The last run ended ${ago(r.ended || r.started)} ago: ${esc(roleWord(r.role))}, ${esc(taskWord(r.type))}, ${r.outcome === "passed" ? verdictOf(r) || "passed" : r.paused ? "paused" : "failed"}.` : "No run yet."}${next ? ` Next in line: ${esc(taskWord(next.type))}.` : ""}</p>`;
}
export function runTable(rs: any[]): string {
  return `<div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr><th>When</th><th>Who</th><th>What</th><th>Result</th><th>Why</th><th class="n">Cost</th></tr></thead><tbody>${rs.map((r) => `<tr><td><a href="/run/${esc(r.id)}">${stamp(r.started)}</a></td><td>${esc(roleWord(r.role))}</td><td>${esc(taskWord(r.type))}</td><td>${outcome(r)}</td><td>${r.paused || r.outcome === "failed" ? esc(broke(r)) : ""}</td><td class="n">${esc(r.ended ? usd(r.cost_usd) : "not known yet")}</td></tr>`).join("")}</tbody></table></div>`;
}
// failed runs by what broke, the most frequent first
export function failures(m: Model, id: string): { n: number; html: string } {
  const all = m.all(`SELECT u.id, u.role, u.started, u.ended, u.reason, u.failure_class, u.cost_usd, ${PAUSED} AS paused FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND (u.outcome='failed' OR ${PAUSED}) ORDER BY u.started DESC`, id), by = new Map<string, any[]>();
  for (const r of all) { const k = broke(r); by.set(k, [...(by.get(k) || []), r]); }
  return { n: all.length, html: [...by].sort((a, b) => b[1].length - a[1].length).map(([why, rs]) => `<details class="fail" data-key="fail-${esc(why)}"><summary><span>${esc(why)}</span><span class="mut">${num(rs.length)}×</span><span class="mut">${esc(dollars(sumCost(rs)))}</span></summary><ul class="plain">${
    rs.slice(0, 50).map((r) => `<li><a href="/run/${esc(r.id)}">${stamp(r.started)}</a> ${esc(roleWord(r.role))} <span class="mut mono">${esc(String(r.reason || "no message").replace(/\s+/g, " ").slice(0, 160))}</span></li>`).join("")}${rs.length > 50 ? `<li class="mut">and ${num(rs.length - 50)} older ones</li>` : ""}</ul></details>`).join("") };
}

// ---------- since yesterday ----------
export type Seen = { m: Model; projects: Proj[]; stuck: Set<string> };
const names = (ps: Proj[]) => { const c = ps.map((p) => p.code), k = c.length > 4 ? [...c.slice(0, 3), `${c.length - 3} more`] : c; return k.length < 2 ? k.join("") : `${k.slice(0, -1).join(", ")} and ${k[k.length - 1]}`; };
export type Since = { lines: string[]; rows: { project: string; code: string; title: string; now: string; cost: Cost }[]; total: Cost };
export function sinceYesterday(vs: Seen[], now = Date.now() / 1000): Since {   // plain text and numbers, for any layout
  const from = dayStart(now, -1), all = vs.flatMap((v) => v.projects.map((p) => ({ v, p }))), ids = new Map(all.map((x) => [x.p.id, x.p]));
  const done = all.filter((x) => x.p.state === "done" && x.p.reported >= from).map((x) => x.p), gone = new Set(done.map((p) => p.id)), pick = (kind: string) => new Set(vs.flatMap((v) => v.m.all("SELECT DISTINCT project FROM events WHERE kind=? AND created>=?", kind, from).map((r) => String(r.project))));
  const adv = pick("advanced"), end = pick("project_stopped"), moved = all.filter((x) => adv.has(x.p.id) && !gone.has(x.p.id)).map((x) => x.p), ended = all.filter((x) => end.has(x.p.id) && x.p.state === "stop").map((x) => x.p), stuck = all.filter((x) => x.v.stuck.has(x.p.id)).map((x) => x.p);
  const runs = vs.flatMap((v) => v.m.stats.runsSince(from).map((r) => ({ r, v }))), total = sumCost(runs.map((x) => x.r)), by = new Map<string, any[]>();
  for (const { r, v } of runs) {
    const p = ids.get(r.project), l = p ? null : v.m.ledgerProjects().find((x) => x.id === r.project);
    const k = p ? r.project : v.m.retired().has(r.project) ? "\u0000A test accident, not a study" : l?.kind === "lab" ? `\u0000${v.m.labName(l.lab)}, own work` : l?.kind === "meta" ? "\u0000Self-checks of the factory" : `\u0000${r.project}`;
    by.set(k, [...(by.get(k) || []), r]);
  }
  const old = ended.filter((p) => replacedBy(p)), early = ended.filter((p) => !old.includes(p));
  const lines = [done.length ? `${names(done)} finished.` : "", ...(moved.length > 3 ? [`${names(moved)} moved to another stage.`] : moved.map((p) => `${p.code} moved to ${STAGES[p.belt][p.at].name}.`)), stuck.length ? `${names(stuck)} got stuck and ${stuck.length === 1 ? "needs" : "need"} you.` : "", early.length ? `${names(early)} ended early.` : "", old.length ? `${names(old)} ${old.length === 1 ? "was" : "were"} replaced.` : "",
    total.n ? `${plural(total.n, "run")}, ${spent(total)}.` : "No runs, nothing was spent."].filter(Boolean);
  const at = (p: Proj) => (gone.has(p.id) ? "finished" : stuck.includes(p) ? `needs you at ${stageWord(p.belt, p.at)}` : p.state === "stop" ? (replacedBy(p) ? "replaced" : "ended early") : `${p.state === "run" ? "running" : "waiting"} at ${stageWord(p.belt, p.at)}`);
  const rows = [...by].map(([k, rs]) => { const p = ids.get(k); return { project: p?.id || "", code: p?.code || "", title: p?.title || k.replace("\u0000", ""), now: p ? at(p) : "", cost: sumCost(rs) }; }).sort((a, b) => b.cost.known - a.cost.known);
  return { lines, rows, total };
}
export const yesterdayTable = (rows: Since["rows"]) => `<div class="wide" tabindex="0" role="group" aria-label="Table"><table><tbody>${rows.map((r) => `<tr><td>${r.project ? `<a href="/project/${esc(r.project)}">${esc(r.code)}</a> ` : ""}${esc(r.title)}</td><td class="mut">${esc(r.now)}</td><td class="n">${plural(r.cost.n, "run")}</td><td class="n">${esc(spent(r.cost))}</td></tr>`).join("")}</tbody></table></div>`;
export const spent = (c: Cost) => dollars({ ...c, unknown: c.unknown + c.open === c.n ? c.unknown : 0 });   // the known part; what is not known is said beside it
export const blind = (c: Cost) => (c.unknown && c.unknown < c.n ? `<p class="mut s">${plural(c.unknown, "run has", "runs have")} no known cost and ${c.unknown === 1 ? "is" : "are"} not in the sum.</p>` : "");
