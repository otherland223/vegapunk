// Page and fragment rendering from the read-only ledger and the `factory view` contract.
import { DatabaseSync } from "node:sqlite";
import { existsSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import type { Config } from "./config.ts";
import { esc, layout, money, pill, when } from "./html.ts";

const RUN_ID = /^r[0-9]{14}-[0-9a-f]{6}$/;
export const WEB_TASK = { requeue: ["failed", "quarantine"], cancel: ["queued", "ready", "hold"] };   // owner_actions.py task()

export class Pages {
  cfg: Config;
  db: DatabaseSync;
  views: { overview?: any; points?: any } = {};
  viewError = "";
  lastRead = 0;

  constructor(cfg: Config, db: DatabaseSync) {
    this.cfg = cfg;
    this.db = db;
  }

  all(sql: string, ...p: any[]): any[] { return this.db.prepare(sql).all(...p) as any[]; }
  one(sql: string, ...p: any[]): any { return this.db.prepare(sql).get(...p) as any; }

  // ---------- fragments ----------
  needs(): string {
    if (this.viewError) return `<p class="bad">The view contract failed, the page stays read-only: ${esc(this.viewError)}</p>`;
    const pts = (this.views.points?.points || []) as any[];
    if (!pts.length) return `<p class="muted">Nothing waits for you.</p>`;
    return pts.map((p) => {
      const opts = (p.options || []).map((o: string) =>
        `<button data-action="answer" data-record="${esc(p.record)}" data-choice="${esc(o)}" data-sha="${esc(p.body_sha || "")}">${esc(o)}</button>`).join("");
      const sign = p.sign_command ? `<p>Sign it yourself in a terminal: <code class="copy">${esc(p.sign_command)}</code></p>` : "";
      const form = p.record ? `<div class="opts">${opts}<input class="note" placeholder="note (optional)"></div>` : "";
      return `<article class="point ${esc(p.kind)}"><h3>${esc(p.short)}</h3><p class="muted">${esc(p.title)} · ${esc(p.kind)}</p>
        <p>${esc(p.question)}</p>${p.default ? `<p class="muted">Default: ${esc(p.default)}</p>` : ""}${form}${sign}</article>`;
    }).join("");
  }

  projects(): string {
    const ps = (this.views.overview?.projects || []) as any[];
    const rows = ps.map((p) => `<tr><td><a href="/project/${esc(p.id)}">${esc(p.title)}</a><div class="muted">${esc(p.id)} · ${esc(p.kind)} · ${esc(p.mode)}</div></td>
      <td>${esc(p.stage_label)}<div class="muted">${esc(p.stage)}</div></td><td>${pill(p.state_class, p.status)}</td>
      <td>${esc(p.state_text)}</td><td>${esc(p.last_verdict || "")}</td></tr>`).join("");
    return `<table><thead><tr><th>Project</th><th>Stage</th><th>Status</th><th>State</th><th>Last verdict</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  running(): string {
    const rs = (this.views.overview?.running || []) as any[];
    const spend = this.views.overview?.spend_today_usd;
    const list = rs.length ? `<ul>${rs.map((r) => `<li><a href="/run/${esc(r.run)}">${esc(r.run)}</a> ${esc(r.role)} in ${esc(r.project)} (task ${esc(r.task)}) since ${when(r.started)}</li>`).join("")}</ul>`
                           : `<p class="muted">No run is active.</p>`;
    const stop = existsSync(join(this.cfg.state, "STOP"));
    return `${list}<p>Spend today: ${esc(spend ?? "?")} USD at list price. ${stop ? pill("bad", "STOP is set") : ""}</p>
      <div class="opts"><button data-action="${stop ? "resume" : "stop"}">${stop ? "Resume the factory" : "Stop the factory"}</button>
      <button data-action="pilot">Start the pilot</button></div>`;
  }

  recentRuns(): string {
    const rs = this.all("SELECT u.id, u.role, u.outcome, u.failure_class, u.cost_usd, u.started, t.project FROM runs u JOIN tasks t ON t.id=u.task ORDER BY u.started DESC LIMIT 25");
    return `<table><thead><tr><th>Run</th><th>Project</th><th>Role</th><th>Outcome</th><th>Cost</th></tr></thead><tbody>${rs.map((r) =>
      `<tr><td><a href="/run/${esc(r.id)}">${esc(r.id)}</a><div class="muted">${when(r.started)}</div></td><td>${esc(r.project)}</td><td>${esc(r.role)}</td>
       <td>${esc(r.outcome || "running")} ${esc(r.failure_class || "")}</td><td>${money(r.cost_usd)}</td></tr>`).join("")}</tbody></table>`;
  }

  // ---------- pages ----------
  overview(): string {
    const banner = this.views.overview?.terms?.banner;
    return layout("Factory", `${banner ? `<p class="banner">${esc(banner)}</p>` : ""}
      <section><h2>Needs you</h2><div data-frag="/frag/needs">${this.needs()}</div></section>
      <section><h2>Projects</h2><div data-frag="/frag/projects">${this.projects()}</div></section>
      <section><h2>Now</h2><div data-frag="/frag/running">${this.running()}</div></section>
      <section><h2>Latest runs</h2><div data-frag="/frag/runs">${this.recentRuns()}</div></section>
      <p class="muted" id="read">Last ledger read: ${when(this.lastRead)}</p>`, "/");
  }

  project(id: string): string | null {
    const p = this.one("SELECT * FROM projects WHERE id=?", id);
    if (!p) return null;
    const ov = ((this.views.overview?.projects || []) as any[]).find((x) => x.id === id);
    const tasks = this.all("SELECT * FROM tasks WHERE project=? ORDER BY id", id);
    const runs = this.all("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started", id);
    const recs = this.all("SELECT id, kind, stage, run, writer, created FROM records WHERE project=? ORDER BY id DESC LIMIT 60", id);
    const decisions = this.all("SELECT * FROM decisions WHERE project=? ORDER BY id DESC LIMIT 30", id);
    const gate = ov?.gate ? `<p>Gate ${ov.gate.ok ? pill("ok", "open") : pill("bad", "closed")} ${ov.gate.next ? `next: ${esc(ov.gate.next)}` : ""}</p>
      ${ov.gate.missing?.length ? `<ul>${ov.gate.missing.map((m: string) => `<li>${esc(m)}</li>`).join("")}</ul>` : ""}` : "";
    const details = (ov?.details || []).map((d: any) => `<details><summary>${esc(d.summary)}</summary>${d.html}</details>`).join("");
    const pause = p.status === "active" ? `<button data-action="pause" data-project="${esc(id)}">Pause this project</button>`
                : p.status === "paused" ? `<button data-action="unpause" data-project="${esc(id)}">Resume this project</button>` : "";
    const trows = tasks.map((t) => {
      // the same rules as owner_actions.task under the web channel
      const acts = (WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}">requeue</button>` : "")
                 + (WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}">cancel</button>` : "");
      return `<tr><td>${t.id}</td><td>${esc(t.type)}</td><td>${esc(t.stage)}</td><td>${esc(t.status)}</td><td class="muted">${esc(t.created_by || "")} ${esc(t.note || "")}</td><td>${acts}</td></tr>`;
    }).join("");
    const rrows = runs.map((r) => `<tr><td><a href="/run/${esc(r.id)}">${esc(r.id)}</a></td><td>${esc(r.role)}</td><td>${esc(r.outcome || "running")} ${esc(r.failure_class || "")}</td>
      <td>${money(r.cost_usd)}</td><td>${esc(r.turns ?? "")}</td><td class="muted">${esc((r.reason || "").slice(0, 160))}</td></tr>`).join("");
    const body = `<h1>${esc(p.title)}</h1><p class="muted">${esc(p.id)} · ${esc(p.kind || "project")} · ${esc(p.mode)} · stage ${esc(p.stage)} · ${esc(p.status)}</p>
      <p>${esc(ov?.state_text || "")}</p>${gate}<div class="opts">${pause}</div>${details}
      <section><h2>Tasks</h2><div data-frag="/frag/project/${esc(id)}/tasks"><table><thead><tr><th>Id</th><th>Type</th><th>Stage</th><th>Status</th><th>Origin</th><th></th></tr></thead><tbody>${trows}</tbody></table></div></section>
      <section><h2>Runs</h2><table><thead><tr><th>Run</th><th>Role</th><th>Outcome</th><th>Cost</th><th>Turns</th><th>Reason</th></tr></thead><tbody>${rrows}</tbody></table></section>
      <section><h2>Decisions</h2><ul>${decisions.map((d) => `<li>${d.id}: ${esc(d.verbatim)} <span class="muted">(${esc(d.writer)}, ${esc(d.source)})</span></li>`).join("")}</ul></section>
      <section><h2>Records</h2><ul>${recs.map((r) => `<li>${r.id} ${esc(r.kind)} at ${esc(r.stage)} <span class="muted">${esc(r.writer)} ${r.run ? `run <a href="/run/${esc(r.run)}">${esc(r.run)}</a>` : ""} ${when(r.created)}</span></li>`).join("")}</ul></section>`;
    return layout(p.title, body);
  }

  run(id: string): string | null {
    if (!RUN_ID.test(id)) return null;
    const r = this.one("SELECT u.*, t.project, t.type, t.stage FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=?", id);
    if (!r) return null;
    const dir = join(this.cfg.runs, id);
    const read = (f: string, max = 200_000) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8").slice(0, max) : "");
    const canary = read("canary.log").split("\n").filter(Boolean).slice(0, 300).map((l) => {
      try { const c = JSON.parse(l); return `<li>${esc(c.tool)} ${esc(c.target)} ${c.decision === "block" ? pill("bad", "blocked") : ""} <span class="muted">${esc(c.why || "")}</span></li>`; }
      catch { return `<li>${esc(l.slice(0, 200))}</li>`; }
    }).join("");
    const tooling = r.tooling ? JSON.parse(r.tooling) : {};
    const trace = createHash("sha256").update(id).digest("hex").slice(0, 32);
    const lf = this.cfg.langfuseProject ? `<a href="${esc(this.cfg.langfuseBase)}/project/${esc(this.cfg.langfuseProject)}/traces/${trace}">Langfuse trace</a>` : `Langfuse trace id ${trace}`;
    const recs = this.all("SELECT id, kind FROM records WHERE run=?", id);
    const body = `<h1>Run ${esc(id)}</h1><p><a href="/project/${esc(r.project)}">${esc(r.project)}</a> · ${esc(r.type)} at ${esc(r.stage)} · role ${esc(r.role)}</p>
      <table><tbody>
      <tr><th>Outcome</th><td>${esc(r.outcome || "running")} ${esc(r.failure_class || "")} ${esc(r.reason || "")}</td></tr>
      <tr><th>Cost and tokens</th><td>${money(r.cost_usd)} · turns ${esc(r.turns ?? "")} · ${esc(r.tokens || "")} ${r.partial_tokens ? `· partial ${esc(r.partial_tokens)}` : ""}</td></tr>
      <tr><th>Model</th><td>${esc(r.model || "")}</td></tr>
      <tr><th>Started, ended</th><td>${when(r.started)} to ${when(r.ended)}</td></tr>
      <tr><th>Tooling</th><td>claude ${esc(tooling.claude_version)} · tools ${esc((tooling.tools_allowed || []).join(", "))} · settings ${esc(tooling.settings_sha)} · guard ${esc(tooling.guard_sha)}</td></tr>
      <tr><th>Code and inputs</th><td>code ${esc(r.code_sha)} · prompt ${esc(r.prompt_sha)} · input ${esc(r.input_sha)} · result ${esc(r.result_sha)}</td></tr>
      <tr><th>Context records</th><td>${esc(r.context_records)}</td></tr>
      <tr><th>Files</th><td>${esc(r.files_changed)} · base ${esc(r.base_sha)} · commit ${esc(r.commit_sha)} · merged ${esc(r.merged)}</td></tr>
      <tr><th>Records written</th><td>${recs.map((x) => `${x.id} ${esc(x.kind)}`).join(", ")}</td></tr>
      <tr><th>Telemetry</th><td>${lf}</td></tr></tbody></table>
      <section><h2>Tool calls</h2><p>${esc(r.tool_calls)}</p><ul>${canary}</ul></section>`;
    return layout(`Run ${id}`, body);
  }

  datasets(): string {
    const ds = this.all("SELECT key, host, record, version, licence, release_date, fetched, unit_column, split_public, project FROM datasets ORDER BY key");
    const acc = this.all("SELECT * FROM data_access ORDER BY id DESC LIMIT 200");
    const body = `<h1>Data</h1><table><thead><tr><th>Store key</th><th>Record</th><th>Version</th><th>Licence</th><th>Fetched</th><th>Split by</th><th>Units</th></tr></thead><tbody>${ds.map((d) => {
      const sp = d.split_public ? JSON.parse(d.split_public) : {};
      return `<tr><td>${esc(d.key)}</td><td>${esc(d.record)}</td><td>${esc(d.version)}</td><td>${esc(d.licence)}</td><td>${esc(d.fetched)}</td><td>${esc(d.unit_column || "not split")}</td><td>${esc(sp.units ?? "")}</td></tr>`;
    }).join("")}</tbody></table>
      <section><h2>Data access log</h2><table><thead><tr><th>Time</th><th>Dataset</th><th>Project</th><th>Run</th><th>Kind</th><th>Part</th></tr></thead><tbody>${acc.map((a) =>
      `<tr><td>${when(a.created)}</td><td>${esc(a.dataset)}</td><td>${esc(a.project)}</td><td>${a.run ? `<a href="/run/${esc(a.run)}">${esc(a.run)}</a>` : ""}</td><td>${esc(a.kind)}</td><td>${esc(a.part)}</td></tr>`).join("")}</tbody></table></section>`;
    return layout("Data", body, "/datasets");
  }

  spec(): string {
    // the spec page as written by the live-spec skill; its own inline script does not run under the CSP
    if (!existsSync(this.cfg.spec)) return layout("Specification", `<p class="bad">Spec file not found: ${esc(this.cfg.spec)}</p>`, "/spec");
    // no action script on this page, and no meta refresh or other http-equiv tag from the file
    // every meta tag goes (the page needs none): the pattern skips ">" inside quoted attribute values
    const html = readFileSync(this.cfg.spec, "utf8").replace(/<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>/gi, "");
    const boot = `<script src="/static/vendor/mermaid.min.js"></script><script src="/static/spec-boot.js"></script><script src="/static/spec-live.js"></script>`;
    return html.includes("</body>") ? html.replace("</body>", `${boot}</body>`) : html + boot;
  }
}
