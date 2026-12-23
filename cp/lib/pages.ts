// Page and fragment rendering from the read-only ledger and the `factory view` contract.
import { DatabaseSync } from "node:sqlite";
import { existsSync, readFileSync } from "node:fs";
import { createHash } from "node:crypto";
import { join } from "node:path";
import type { Config } from "./config.ts";
import { BRAND, chip, costText, def, dur, esc, floorAssets, icon, layout, money, num, pill, plural, stamp, usd, when } from "./html.ts";
import { dayStart, firstLine, pointTask, stageLine, Stats, sumCost, triage } from "./stats.ts";
import * as charts from "./charts.ts";
import { buildFloorModel, renderFloor } from "./floor.ts";

const RUN_ID = /^r[0-9]{14}-[0-9a-f]{6}$/;
export const WEB_TASK = { requeue: ["failed", "quarantine"], cancel: ["queued", "ready", "hold"] };   // owner_actions.py task()

const TAPE = 160, LOG = 60, COST_DAYS = 60, SHOWN_POINTS = 3, SHOWN_RUNS = 12, TIMELINE_RUNS = 1500;
type Look = { cls: string; glyph: string; text: string };

export class Pages {
  cfg: Config;
  db: DatabaseSync;
  stats: Stats;
  views: { overview?: any; points?: any } = {};
  viewError = "";
  lastRead = 0;

  constructor(cfg: Config, db: DatabaseSync) {
    this.cfg = cfg;
    this.db = db;
    this.stats = new Stats(db);
  }

  all(sql: string, ...p: any[]): any[] { return this.db.prepare(sql).all(...p) as any[]; }
  one(sql: string, ...p: any[]): any { return this.db.prepare(sql).get(...p) as any; }

  page(title: string, body: string, active = ""): string { return layout(title, body, active, this.status()); }
  panel(title: string, body: string, o: { sub?: string; def?: string; cls?: string; id?: string; frag?: string } = {}): string {
    return `<section class="panel ${o.cls || ""}"${o.id ? ` id="${o.id}"` : ""}><header><h2>${title}</h2>${o.def ? def(o.def, title.replace(/<[^>]*>/g, "")) : ""}${o.sub ? `<p>${o.sub}</p>` : ""}</header>${
      o.frag ? `<div data-frag="${o.frag}">${body}</div>` : body}</section>`;
  }

  // ---------- shared readings ----------
  stopped(): boolean { return existsSync(join(this.cfg.state, "STOP")); }
  runningRuns(): any[] { return (this.views.overview?.running || []) as any[]; }

  // every open point with what the ledger knows about it: does it still need an answer, or has its task moved on?
  points(project = ""): any[] {
    const pts = ((this.views.points?.points || []) as any[]).filter((p) => !project || p.project === project);
    const projects = new Map(this.all("SELECT id, status FROM projects").map((p) => [p.id, p]));
    const task = this.db.prepare("SELECT id, status, type FROM tasks WHERE id=?");
    const rec = this.db.prepare("SELECT created FROM records WHERE id=?");
    return pts.map((p) => {
      const t = pointTask(p);
      const row = t === null ? null : (task.get(t) as any) || null;
      return { ...p, task: row, created: p.record ? (rec.get(p.record) as any)?.created ?? null : null, ...triage(p, projects.get(p.project), row) };
    }).sort((a, b) => rank(a) - rank(b) || (b.record || 0) - (a.record || 0));
  }

  look(p: any, needs: number, running: number, queued: number): Look {
    if (p.status === "reported") return { cls: "ok", glyph: "check", text: "Reported" };
    if (["stopped", "dropped"].includes(p.status)) return { cls: "mute", glyph: "stop", text: p.status === "stopped" ? "Stopped" : "Dropped" };
    if (needs) return { cls: "human", glyph: "you", text: "Needs you" };
    if (running) return { cls: "agent", glyph: "dot", text: "Agent working" };
    if (String(p.status).startsWith("paused")) return { cls: "mute", glyph: "pause", text: p.status === "paused_spend" ? "Paused by spend" : "Paused" };
    if (queued) return { cls: "plan", glyph: "ring", text: "Queued" };
    if (p.state_class === "ok") return { cls: "ok", glyph: "next", text: "Gate open" };
    if (p.kind !== "project") return { cls: "mute", glyph: "open", text: "Idle" };
    if (p.state_class === "bad" && ["REVISE", "REJECT"].includes(p.last_verdict)) return { cls: "fail", glyph: "back", text: "Sent back" };
    return { cls: "mute", glyph: "lock", text: "Gate closed" };
  }

  labKey(lab: string | null): string {   // experiments write the lab as "C", labs as "labC"
    const labs = ((this.views.overview?.projects || []) as any[]).filter((p) => p.kind === "lab").map((p) => p.lab);
    return !lab ? "" : labs.includes(lab) || !labs.includes("lab" + lab) ? lab : "lab" + lab;
  }

  // ---------- fragments ----------
  fragment(name: string): string | null {
    const f: Record<string, () => string> = { status: () => this.status(), hero: () => this.hero(), needs: () => this.needs(), projects: () => this.projects(),
      running: () => this.running(), runs: () => this.recentRuns(), tape: () => this.tape(), log: () => this.log(), cost: () => this.cost(),
      labs: () => this.labs(), roles: () => this.roles(), stages: () => this.stages() };
    return Object.hasOwn(f, name) ? f[name]() : null;
  }

  status(): string {
    const run = this.runningRuns().length, today = this.today(), live = this.viewError ? 0 : this.points().filter((p) => p.live).length;
    const state = this.viewError ? chip("fail", "cross", "Read-only", this.viewError) : this.stopped() ? chip("fail", "stop", "Stopped", "The STOP file is set: no new run starts.")
      : run ? chip("agent", "dot", `${run} running`) : chip("mute", "open", "Idle", "No run is active and STOP is not set.");
    return `${live ? `<a class="chip human" href="/#needs">${icon("you")}${plural(live, "point")}</a>` : ""}${state}<span class="spend" data-tip="${esc(this.todayDef())}" tabindex="0">Today <b>${esc(costText(today))}</b></span>`;
  }

  today() { return sumCost(this.stats.runsSince(dayStart(Date.now() / 1000))); }
  todayDef(): string {
    const v = this.views.overview?.spend_today_usd;
    return `Known cost of the runs that started today, USD at list price.\nThe factory's own figure for its daily cap is ${v ?? "unknown"} USD: it counts a run of unknown cost at its budget limit.`;
  }

  hero(): string {
    const pts = this.viewError ? [] : this.points(), live = pts.filter((p) => p.live), gone = pts.length - live.length;
    const rs = this.runningRuns(), queued = [...this.stats.queued().values()].reduce((a, b) => a + b, 0), stop = this.stopped();
    const oldest = Math.min(...live.map((p) => p.created).filter(Boolean));
    const now = Date.now() / 1000;
    const head = this.viewError ? `<h1 class="fail">${icon("cross")}<span>The view failed. This page is read-only.</span></h1>`
      : live.length ? `<h1 class="human">${icon("you")}<span><a href="#needs">${plural(live.length, "point needs", "points need")} you</a></span></h1>`
      : `<h1 class="ok">${icon("check")}<span>Nothing needs you</span></h1>`;
    const sub = [Number.isFinite(oldest) ? `Oldest waits ${dur(now - oldest)}.` : "",
      stop ? "The factory is stopped." : rs.length ? `${plural(rs.length, "agent run is", "agent runs are")} active.` : "Nothing is running.",
      gone ? `${plural(gone, "older point looks", "older points look")} overtaken.` : ""].filter(Boolean).join(" ");
    const days = this.stats.days(30), week = days.slice(-7), before = days.slice(-14, -7);
    const sum = (ds: any[], f: (d: any) => number) => ds.reduce((a, d) => a + f(d), 0);
    const wn = sum(week, (d) => d.n), wf = sum(week, (d) => d.failed), bn = sum(before, (d) => d.n);
    const today = this.today(), first = this.stats.firstTry(), reports = this.stats.reports();
    const rc = reports.reduce((a, r) => ({ known: a.known + r.cost.known, unknown: a.unknown + r.cost.unknown }), { known: 0, unknown: 0 });
    const tile = (label: string, value: string, note: string, d: string, viz = "", cls = "") =>
      `<div class="tile ${cls}"><h3>${label}${def(d, label)}</h3><p class="big">${value}</p><p class="note">${note}</p>${viz}</div>`;
    return `<div class="lead"><div>${head}<p class="sub">${esc(sub)}</p></div>${this.controls()}</div>
      ${rs.length ? `<ul class="live-runs">${rs.slice(0, 12).map((r) => `<li><a href="/run/${esc(r.run)}" data-key="live-${esc(r.run)}">${icon("dot")}<b>${esc(r.role)}</b> ${esc(r.project)} <time data-since="${Number(r.started)}">${dur(now - r.started)}</time></a></li>`).join("")}${rs.length > 12 ? `<li>and ${rs.length - 12} more</li>` : ""}</ul>` : ""}
      <div class="tiles">
      ${tile("Running now", num(rs.length), plural(queued, "task") + " queued", "Tasks in state running with an open run. Queued counts every queued task, also those of paused projects.", "", rs.length ? "agent" : "")}
      ${tile("Spend today", esc(today.n && !today.known && today.unknown + today.open === today.n ? costText(today) : usd(today.known)), today.n ? `${plural(today.n, "run")}${today.unknown ? `, ${today.unknown} of unknown cost` : ""}${today.open ? `, ${today.open} still running` : ""}` : "no runs today", this.todayDef() + "\nColumns: known cost per day, last 30 days.", charts.spark(days.map((d) => d.cost.known), "Known cost per day, last 30 days"))}
      ${tile("Runs, last 7 days", num(wn), wn || bn ? `${wf} failed · ${num(bn)} the week before` : "none in 14 days", "Runs that started today or on the 6 days before. Columns: runs per day, last 30 days.", charts.spark(days.map((d) => d.n), "Runs per day, last 30 days"))}
      ${tile("Passed first try", first.n ? `${Math.round((first.passed / first.n) * 100)}%` : "no data", first.n ? `${first.passed} of the latest ${plural(first.n, "task")}` : "no finished task yet", "Of the latest 200 tasks with a finished first run: the share whose first run passed the runner's checks. It does not say what a reviewer thought of the result.", first.n ? charts.meter(first.passed / first.n, `${first.passed} of ${first.n} passed`) : "")}
      ${tile("Cost per report", reports.length ? esc(usd(rc.known / reports.length)) : "no data", reports.length ? `${plural(reports.length, "project")} reported${rc.unknown ? `, ${plural(rc.unknown, "run")} unknown` : ""}` : "no project reported yet", "Known cost of all runs of the reported projects, divided by their number. Runs of unknown cost are not in it, so the true mean is higher. Lab runs before a project starts are not in it. Columns: one per project, oldest first.", charts.spark(reports.map((r) => r.cost.known), "Known cost of each reported project"))}
      </div>`;
  }

  controls(): string {
    const stop = this.stopped();
    return `<div class="opts controls"><button data-action="${stop ? "resume" : "stop"}" class="${stop ? "go" : "halt"}">${icon(stop ? "next" : "stop")}${stop ? "Resume the factory" : "Stop the factory"}</button>
      <button data-action="pilot">${icon("next")}Start the pilot</button></div>`;
  }

  pointCard(p: any): string {
    const key = `p-${p.record ?? p.id}`, q = String(p.question || "");
    // a runner point repeats the start of its question as its title: show the short part once
    const short = String(p.short || ""), cut = q.startsWith(short.slice(0, 60)) && p.task ? short.split(": ")[0] : short;
    const said = (p.options || []).length > 0;
    const opts = (p.options || []).map((o: string) =>
      `<button data-action="answer" data-record="${esc(p.record)}" data-choice="${esc(o)}" data-sha="${esc(p.body_sha || "")}"${o === p.default && !/^stop\b/i.test(o) ? ' class="main"' : ""}>${esc(o)}</button>`).join("");
    const free = p.record && !said ? `<button data-action="answer" data-free data-record="${esc(p.record)}" data-sha="${esc(p.body_sha || "")}">Answer with this note</button>` : "";
    const t = p.task;
    const tasks = t ? (WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}">Requeue task ${t.id}</button>` : "")
                    + (WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}">Cancel task ${t.id}</button>` : "") : "";
    const form = p.record ? `<div class="opts">${opts}${tasks}<input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(cut)}" placeholder="${said ? "note (optional)" : "your answer"}">${free}</div>` : "";
    const sign = p.sign_command ? `<p class="signit">${icon("lock")}Sign it yourself in a terminal: <code class="copy" tabindex="0">${esc(p.sign_command)}</code></p>` : "";
    const long = q.length > 300;
    return `<article class="point ${esc(p.kind)}${p.live ? "" : " gone"}" data-key="${esc(key)}"><p class="meta">${chip(p.live ? "human" : "mute", p.kind === "checkpoint" ? "lock" : "you", p.kind)}<a href="/project/${esc(p.project)}" title="${esc(p.title)}">${esc(p.project)}</a>${
      p.created ? `<span>${p.live ? "waits " : "open "}${dur(Date.now() / 1000 - p.created)}</span>` : ""}</p>
      <h3>${esc(cut)}</h3>${p.live ? "" : `<p class="why">${icon("next")}${esc(p.why)}</p>`}
      <p class="q">${esc(long ? firstLine(q, 240) : q)}</p>${long ? `<details data-key="${esc(key)}-q"><summary>Full text</summary><p class="q all">${esc(q)}</p></details>` : ""}
      ${p.default ? `<p class="dflt">Default: ${esc(p.default)}</p>` : ""}${form}${sign}<p class="about">${esc(p.title)}</p></article>`;
  }

  needs(project = ""): string {
    if (this.viewError) return `<p class="bad">${icon("cross")}The view contract failed, the page stays read-only: ${esc(this.viewError)}</p>`;
    const pts = this.points(project), live = pts.filter((p) => p.live), gone = pts.filter((p) => !p.live);
    if (!pts.length) return project ? "" : `<p class="clear">${icon("check")}Nothing waits for you.</p>`;
    const top = live.slice(0, SHOWN_POINTS), rest = live.slice(SHOWN_POINTS);
    return `${live.length ? `<div class="points">${top.map((p) => this.pointCard(p)).join("")}</div>` : `<p class="clear">${icon("check")}No open point still needs an answer.</p>`}
      ${rest.length ? `<details class="more" data-key="needs-rest${esc(project)}"><summary>${rest.length} more ${rest.length === 1 ? "needs" : "need"} you</summary><div class="points">${rest.map((p) => this.pointCard(p)).join("")}</div></details>` : ""}
      ${gone.length ? `<details class="more old" data-key="needs-gone${esc(project)}"><summary>${plural(gone.length, "open point looks", "open points look")} overtaken</summary>
        <p class="muted">Nobody answered these, but the ledger shows that their task moved on or their project ended. You can still answer each one.</p><div class="points">${gone.map((p) => this.pointCard(p)).join("")}</div></details>` : ""}`;
  }

  // the floor gets only the points that still need an answer: the same rule as "Needs you"
  floor(): string {
    return renderFloor(buildFloorModel(this.views.overview, { points: this.points().filter((p) => p.live) }, this.db,
      { stop: this.stopped(), error: this.viewError, demo: process.env.FACTORY_CP_DEMO === "1" }));
  }

  floorPage(): string {
    return this.page("Factory floor", `<h1 class="fl-h1">Factory floor</h1>
      <div data-floor="/frag/floor">${this.floor()}</div><script src="/static/floor.js" defer></script>`, "/floor");
  }

  floorSlot(): string {   // floor.js fills this slot when the floor module is installed; without it: one card per lab team
    const on = floorAssets().page && floorAssets().js;
    return `<section class="floor-slot" id="floor" aria-label="Lab teams"><div ${on ? `data-floor="/frag/floor"` : `data-frag="/frag/labs"`}>${on ? this.floor() : this.labs()}</div></section>${
      on ? `<script src="/static/floor.js" defer></script>` : ""}`;
  }

  labs(): string {
    const ps = (this.views.overview?.projects || []) as any[], per = this.stats.perProject(), queued = this.stats.queued(), running = this.runningRuns();
    const live = new Map<string, number>();
    for (const p of this.viewError ? [] : this.points()) if (p.live) live.set(p.project, (live.get(p.project) || 0) + 1);
    const labs = ps.filter((p) => p.kind === "lab");
    if (!labs.length) return `<div class="panel"><header><h2>Lab teams</h2></header><p class="empty">No lab team yet. Create one in a terminal with <code>factory lab</code>.</p></div>`;
    return `<div class="labs">${labs.map((l) => {
      const mine = ps.filter((p) => this.labKey(p.lab) === l.lab), kids = mine.filter((p) => p !== l), ids = new Set(mine.map((p) => p.id));
      const c = { known: 0, unknown: 0, open: 0, n: 0 };
      let last = 0;
      for (const p of mine) { const s = per.get(p.id); if (s) { c.known += s.cost.known; c.unknown += s.cost.unknown; c.open += s.cost.open; c.n += s.n; last = Math.max(last, s.last); } }
      const run = running.filter((r) => ids.has(r.project)).length, need = [...live].reduce((a, [k, n]) => a + (ids.has(k) ? n : 0), 0), q = [...queued].reduce((a, [k, n]) => a + (ids.has(k) ? n : 0), 0);
      const count = (f: (p: any) => boolean) => kids.filter(f).length;
      const mix = [["ok", "reported", count((p) => p.status === "reported")], ["agent", "active", count((p) => p.status === "active")], ["mute", "paused", count((p) => String(p.status).startsWith("paused"))],
        ["out", "stopped", count((p) => ["stopped", "dropped"].includes(p.status))]] as [string, string, number][];
      return `<article class="lab"><h3><a href="/project/${esc(l.id)}">${esc(l.title)}</a></h3>
        <p class="chips">${need ? chip("human", "you", `${need} for you`) : ""}${run ? chip("agent", "dot", `${run} running`) : ""}${q ? chip("plan", "ring", `${q} queued`) : ""}${!need && !run && !q ? chip("mute", "open", "Idle") : ""}</p>
        <div class="slots" role="img" aria-label="${esc(mix.map(([, t, n]) => `${n} ${t}`).join(", "))}">${mix.flatMap(([cls, t, n]) => Array.from({ length: Math.min(n, 24) }, () => `<i class="${cls}" data-tip="${esc(`${n} ${t}`)}"></i>`)).join("") || `<i class="none"></i>`}</div>
        <p class="note">${kids.length ? `${plural(kids.length, "project")}: ${mix.filter((m) => m[2]).map(([, t, n]) => `${n} ${t}`).join(", ")}` : "no project yet"}</p>
        <p class="note"><b>${esc(c.n ? costText(c) : "$0")}</b> in ${plural(c.n, "run")}${last ? `, last ${stamp(last)}` : ""}</p></article>`;
    }).join("")}</div>`;
  }

  projects(): string {
    const ps = (this.views.overview?.projects || []) as any[];
    if (!ps.length) return `<p class="empty">No projects yet.</p>`;
    const per = this.stats.perProject(), queued = this.stats.queued(), running = this.runningRuns(), moves = this.stats.moves(), verdicts = this.stats.verdicts();
    const live = new Map<string, number>();
    for (const p of this.viewError ? [] : this.points()) if (p.live) live.set(p.project, (live.get(p.project) || 0) + 1);
    const byLab = new Map<string, any[]>();
    for (const p of ps) { const k = this.labKey(p.lab); if (!byLab.has(k)) byLab.set(k, []); byLab.get(k)!.push(p); }
    const order = (p: any) => (p.kind === "lab" ? 0 : { active: 1, paused: 2, paused_spend: 2, reported: 3 }[p.status as string] ?? 4);
    const row = (p: any) => {
      const s = per.get(p.id), run = running.filter((r) => r.project === p.id).length;
      const k = this.look(p, live.get(p.id) || 0, run, queued.get(p.id) || 0);
      const stages = p.kind === "project" ? this.stageIds(p.mode) : [];
      const line = stages.length ? stageLine(p, stages, this.labels(), this.stats.projectRuns(p.id), verdicts.filter((v) => v.project === p.id), moves.get(p.id) || []) : null;
      return `<tr><td class="who"><a href="/project/${esc(p.id)}">${esc(p.title)}</a><div class="muted">${esc(p.id)} · ${esc(p.kind)} · ${esc(p.mode)}</div></td>
        <td class="at">${line ? charts.pips(line.stages, k.cls, p.stage === "reported" ? "Reported" : `At ${p.stage_label}, stage ${stages.indexOf(p.stage) + 1} of ${stages.length}`) : ""}<span>${esc(p.stage_label === "reported" ? "Reported" : p.stage_label)}</span> <span class="muted">${p.stage !== p.stage_label ? esc(p.stage) : ""}</span></td>
        <td class="st">${chip(k.cls, k.glyph, k.text)}<div class="muted">${esc(p.status)}</div></td>
        <td class="tx"><span>${esc(p.state_text)}</span>${p.last_verdict ? `<div class="muted">Last verdict ${esc(p.last_verdict)}</div>` : ""}</td>
        <td class="n">${s ? esc(costText(s.cost)) : "no runs"}${s ? `<div class="muted">${plural(s.n, "run")}, ${s.failed} failed<br>${stamp(s.last)}</div>` : ""}</td></tr>`;
    };
    const lab = (k: string) => ps.find((p) => p.kind === "lab" && p.lab === k)?.title || (k ? k : "Factory");
    const head = `<thead><tr><th>Project</th><th>Stage</th><th>Status</th><th>State</th><th class="n">Known cost</th></tr></thead>`;
    return [...byLab].sort((a, b) => (a[0] || "~").localeCompare(b[0] || "~")).map(([k, list]) => {
      list.sort((a, b) => order(a) - order(b));
      const top = list.slice(0, 40), rest = list.slice(40);
      return `<div class="group"><h3>${esc(lab(k))}</h3><table class="projects">${head}<tbody>${top.map(row).join("")}</tbody></table>${
        rest.length ? `<details class="more" data-key="lab-${esc(k)}"><summary>${rest.length} more</summary><table class="projects">${head}<tbody>${rest.map(row).join("")}</tbody></table></details>` : ""}</div>`;
    }).join("");
  }

  running(): string {   // the plain list behind the hero chips
    const rs = this.runningRuns(), spend = this.views.overview?.spend_today_usd;
    const list = rs.length ? `<ul class="plain">${rs.map((r) => `<li><a href="/run/${esc(r.run)}">${esc(r.run)}</a> ${esc(r.role)} in ${esc(r.project)} (task ${esc(r.task)}) since ${stamp(r.started)}</li>`).join("")}</ul>` : `<p class="muted">No run is active.</p>`;
    return `${list}<p class="muted">Spend today: ${esc(spend ?? "?")} USD at list price, as the daily cap counts it.</p>`;
  }

  tape(): string { return charts.tape(this.stats.lastRuns(TAPE)); }

  recentRuns(): string {
    const rs = this.all("SELECT u.id, u.role, u.outcome, u.failure_class, u.cost_usd, u.started, u.ended, t.project FROM runs u JOIN tasks t ON t.id=u.task ORDER BY u.started DESC LIMIT 25");
    return `<div class="wide"><table><thead><tr><th>Run</th><th>Project</th><th>Role</th><th>Outcome</th><th class="n">Duration</th><th class="n">Cost</th></tr></thead><tbody>${rs.map((r) =>
      `<tr><td><a href="/run/${esc(r.id)}">${esc(r.id)}</a><div class="muted">${stamp(r.started)}</div></td><td><a href="/project/${esc(r.project)}">${esc(r.project)}</a></td><td>${esc(r.role)}</td>
       <td>${outcomeChip(r)}</td><td class="n">${r.ended ? dur(r.ended - r.started) : ""}</td><td class="n">${money(r.cost_usd)}</td></tr>`).join("")}</tbody></table></div>`;
  }

  log(): string {
    const ls = this.stats.log(LOG);
    if (!ls.length) return `<p class="empty">Nothing has happened yet.</p>`;
    let last = "";
    return `<ol class="log" data-scroll="log" tabindex="0" aria-label="Latest events, newest first">${ls.map((l) => {
      const s = stamp(l.t), d = s.replace(/<[^>]*>/g, "").replace(/ \d\d:\d\d$/, ""), hm = s.replace(/>[^<]* (\d\d:\d\d)</, ">$1<");
      const head = d === last ? "" : `<li class="d">${d}</li>`;
      last = d;
      const text = `${esc(l.text)}${l.n > 1 ? ` <b>×${l.n}</b>` : ""}`;
      return `${head}<li class="${l.cls}">${hm}${icon(l.glyph)}<p>${l.project ? `<a class="pj" href="/project/${esc(l.project)}">${esc(l.project)}</a> ` : ""}${l.run ? `<a href="/run/${esc(l.run)}">${text}</a>` : text}</p></li>`;
    }).join("")}</ol>`;
  }

  cost(): string {
    const days = this.stats.days(COST_DAYS), all = this.one("SELECT COUNT(*) AS n, COALESCE(SUM(cost_usd), 0) AS known, SUM(ended IS NOT NULL AND cost_usd IS NULL) AS unknown FROM runs");
    const win = days.reduce((a, d) => ({ known: a.known + d.cost.known, unknown: a.unknown + d.cost.unknown, n: a.n + d.n }), { known: 0, unknown: 0, n: 0 });
    const top = days.reduce((a, d) => (d.cost.known > a.cost.known ? d : a), days[0]);
    return `<p class="reading"><b>${esc(usd(win.known))}</b> known in ${COST_DAYS} days${win.unknown ? `, plus ${plural(win.unknown, "run")} of unknown cost` : ""}${top.cost.known ? `; most on ${stamp(top.t).replace(/ \d\d:\d\d</, "<")} (${esc(usd(top.cost.known))})` : ""}. <span class="muted">All time: ${esc(usd(all.known))} known in ${plural(all.n, "run")}.</span></p>${charts.dayColumns(days)}`;
  }

  roles(): string {
    const rows = this.stats.byRole(), top = rows.slice(0, 9), rest = rows.slice(9);
    const bar = (r: any) => ({ label: r.key, cost: r.cost.known, costLabel: r.cost.unknown + r.cost.open === r.n ? costText(r.cost) : usd(r.cost.known), seconds: r.seconds,
      tip: `${r.key}: ${costText(r.cost)}\n${plural(r.n, "run")}, ${r.failed} failed · ${dur(r.seconds)} of run time` });
    const more = rest.length ? [rest.reduce((a, r) => ({ key: a.key, n: a.n + r.n, failed: a.failed + r.failed, seconds: a.seconds + r.seconds,
      cost: { known: a.cost.known + r.cost.known, unknown: a.cost.unknown + r.cost.unknown, open: a.cost.open + r.cost.open, n: a.n + r.n } }), { key: `${rest.length} other roles`, n: 0, failed: 0, seconds: 0, cost: { known: 0, unknown: 0, open: 0, n: 0 } })] : [];
    return charts.pairedBars([...top, ...more].map(bar));
  }

  stages(): string {
    const vs = this.stats.verdictsByStage(), labels = this.labels();
    const ids = [...new Set([...this.stageIds("exploratory"), ...this.stageIds("confirmatory")])];
    const rows = [...ids, ...vs.map((v) => v.stage).filter((s) => !ids.includes(s))].map((id) => {
      const v = vs.find((x) => x.stage === id);
      return { label: String(labels[Number.parseInt(id)] ?? id), accept: v?.accept || 0, sentBack: v?.sentBack || 0 };
    });
    return charts.butterfly(rows);
  }

  labels(): string[] { return this.views.overview?.terms?.stage_labels || []; }
  stageIds(mode: string): string[] { return this.views.overview?.stages?.[mode] || []; }

  // ---------- pages ----------
  overview(): string {
    const banner = this.views.overview?.terms?.banner;
    return this.page("Vegapunk", `<div class="hero deep"><div class="ghost">${BRAND}</div><div data-frag="/frag/hero">${this.hero()}</div></div>
      ${this.panel(`${icon("you")}Needs you`, this.needs(), { id: "needs", frag: "/frag/needs", cls: "needs", def: "Every open interaction point and checkpoint. A point counts as needing you until its task has left hold, quarantine or failed, or its project has ended." })}
      ${this.floorSlot()}
      ${this.panel("Run tape", this.tape(), { frag: "/frag/tape", def: `The latest ${TAPE} runs, oldest first. Up: the run passed the runner's checks. Down: it failed. Height: duration on a log scale, from 10 seconds to 2 hours.`,
        sub: `<span class="key ok">${icon("check")}passed, up</span> <span class="key fail">${icon("cross")}failed, down</span> <span class="key agent">${icon("dot")}running</span> <span class="muted">height = duration, log scale</span>` })}
      <div class="grid"><div class="main-col">
      ${this.panel("Cost over time", this.cost(), { frag: "/frag/cost", def: "Known cost per local day of run start, USD at list price. A ? marks a day with runs of unknown cost: they are not in the column." })}
      <div class="duo">${this.panel("Where cost and time go", this.roles(), { frag: "/frag/roles", def: "All runs in the ledger, by role. Cost: known cost only. Run time: start to end of each run; parallel runs add up. The runner role also runs trials and scripts." })}
      ${this.panel("Where work is sent back", this.stages(), { frag: "/frag/stages", def: "Final review verdicts in the ledger, by stage. Sent back: REVISE or REJECT. Accepted: ACCEPT. A project can get several verdicts at one stage." })}</div>
      </div>${this.panel("What just happened", this.log(), { frag: "/frag/log", cls: "deep logs", def: `The latest ${LOG} ledger events and run results, newest first. Equal neighbours fold into one line. Worker starts and operator bookkeeping are left out.` })}</div>
      ${this.panel("Projects", this.projects(), { frag: "/frag/projects", id: "projects", cls: "flush" })}
      <details class="panel fold" data-key="latest-runs"><summary>Latest runs as a table</summary><div data-frag="/frag/running">${this.running()}</div><div data-frag="/frag/runs">${this.recentRuns()}</div></details>
      <p class="foot">${banner ? `<span class="banner">${esc(banner)}</span>` : ""}<span id="read">Last ledger read: ${stamp(this.lastRead)}</span></p>`, "/");
  }

  projectNow(id: string) {
    const p = this.one("SELECT * FROM projects WHERE id=?", id);
    if (!p) return null;
    const ov = ((this.views.overview?.projects || []) as any[]).find((x) => x.id === id);
    const runs = this.stats.projectRuns(id), kind = p.kind || "project";
    const live = this.viewError ? 0 : this.points(id).filter((x) => x.live).length;
    const look = this.look({ ...p, kind, state_class: ov?.state_class, last_verdict: ov?.last_verdict }, live, this.runningRuns().filter((r) => r.project === id).length, this.stats.queued().get(id) || 0);
    return { p, ov, runs, kind, look };
  }

  projectFragment(id: string, part: string): string | null {
    const x = this.projectNow(id);
    if (!x) return null;
    if (part === "head") return this.projectHead(x);
    if (part === "needs") return this.needs(id);
    if (part === "track") return this.projectTrack(x);
    if (part === "timeline") return this.projectTimeline(x);
    if (part === "tasks") return this.projectTasks(id);
    return null;
  }

  projectHead({ p, ov, runs, kind, look }: any): string {
    const c = sumCost(runs), failed = runs.filter((r: any) => r.outcome === "failed").length, first = this.stats.firstTry(100000, p.id);
    const vs = this.stats.verdicts(p.id), back = vs.filter((v) => ["REVISE", "REJECT"].includes(v.verdict)).length;
    const secs = runs.reduce((a: number, r: any) => a + (r.ended ? r.ended - r.started : 0), 0);
    const pause = p.status === "active" ? `<button data-action="pause" data-project="${esc(p.id)}">${icon("pause")}Pause this project</button>`
                : p.status === "paused" ? `<button data-action="unpause" data-project="${esc(p.id)}">${icon("next")}Resume this project</button>` : "";
    const tile = (label: string, value: string, note: string, d: string, viz = "") => `<div class="tile"><h3>${label}${def(d, label)}</h3><p class="big">${value}</p><p class="note">${note}</p>${viz}</div>`;
    return `<div class="lead"><div><p class="crumb"><a href="/#projects">Projects</a> / ${esc(p.id)}</p><h1>${esc(p.title)}</h1>
      <p class="chips">${chip(look.cls, look.glyph, look.text)}<span>${esc(kind)} · ${esc(p.mode)} · stage ${esc(p.stage)} · ${esc(p.status)}</span></p><p class="sub">${esc(ov?.state_text || "")}</p></div><div class="opts controls">${pause}</div></div>
      <div class="tiles four">${tile("Known cost", esc(runs.length ? (c.unknown + c.open === c.n ? costText(c) : usd(c.known)) : "$0"), c.unknown ? `${plural(c.unknown, "run")} of unknown cost` : c.open ? `${c.open} still running` : runs.length ? "every run has a cost" : "no runs yet", "Known cost of all runs of this project, USD at list price.")}
      ${tile("Runs", num(runs.length), `${failed} failed · ${dur(secs)} of run time`, "All runs of this project. Run time adds up parallel runs.")}
      ${tile("Passed first try", first.n ? `${Math.round((first.passed / first.n) * 100)}%` : "no data", first.n ? `${first.passed} of ${plural(first.n, "task")}` : "no finished task yet", "The share of this project's tasks whose first run passed the runner's checks.", first.n ? charts.meter(first.passed / first.n, `${first.passed} of ${first.n}`) : "")}
      ${tile("Sent back", num(back), `of ${plural(vs.length, "review verdict")}`, "Final review verdicts REVISE or REJECT at any stage of this project.")}</div>`;
  }

  projectTrack({ p, ov, runs, kind, look }: any): string {
    const stages = this.stageIds(p.mode);
    if (kind !== "project" || !stages.length) {
      const kids = ((this.views.overview?.projects || []) as any[]).filter((x) => x.id !== p.id && p.lab && this.labKey(x.lab) === p.lab);
      const note = kind === "lab" ? "A lab has no stage line: its approved cards become projects." : `A ${esc(kind)} project has no stage line.`;
      return `<p class="muted">${note}</p>${kind === "lab" && kids.length ? `<ul class="kids">${kids.map((k) => `<li><a href="/project/${esc(k.id)}">${esc(k.title)}</a><span class="muted">${esc(k.stage_label === k.status ? k.status : `${k.stage_label} · ${k.status}`)}</span></li>`).join("")}</ul>` : ""}`;
    }
    const line = stageLine(p, stages, this.labels(), runs, this.stats.verdicts(p.id), this.stats.moves(p.id).get(p.id) || []);
    const g = ov?.gate;
    const gate = g && p.stage !== "reported" ? `<div class="gatebox"><p>${g.ok ? chip("ok", "check", "Gate open") : chip("mute", "lock", "Gate closed")}${g.next ? ` next: ${esc(g.next)}` : ""}</p>${
      g.missing?.length ? `<p class="muted">Still missing:</p><ul>${g.missing.map((m: string) => `<li>${esc(m)}</li>`).join("")}</ul>` : ""}</div>` : "";
    return charts.stageTrack(line.stages, line.arcs, look, p.stage === "reported") + gate;
  }

  projectTimeline({ p, runs }: any): string {
    const stages = [...new Set(runs.map((r: any) => r.stage))] as string[], shown = runs.slice(-TIMELINE_RUNS);
    const cut = shown.length < runs.length ? `<p class="muted">The latest ${num(shown.length)} of ${num(runs.length)} runs.</p>` : "";
    if (stages.length > 1) {
      const order = [...this.stageIds(p.mode), ...stages].filter((s, i, a) => a.indexOf(s) === i);
      return cut + charts.timeline(shown, order.map((s) => ({ key: s, label: String(this.labels()[Number.parseInt(s)] ?? s) })), (r) => r.stage);
    }
    const n = new Map<string, number>();
    for (const r of shown) n.set(r.role, (n.get(r.role) || 0) + 1);
    const top = [...n].sort((a, b) => b[1] - a[1]).slice(0, 9).map(([k]) => k);
    return cut + charts.timeline(shown, [...top.map((k) => ({ key: k, label: k })), { key: "~", label: "other roles" }], (r) => (top.includes(r.role) ? r.role : "~"));
  }

  projectTasks(id: string): string {
    const tasks = this.all("SELECT * FROM tasks WHERE project=? ORDER BY id", id);
    if (!tasks.length) return `<p class="empty">No tasks yet.</p>`;
    const row = (t: any) => {
      // the same rules as owner_actions.task under the web channel
      const acts = (WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}">requeue</button>` : "")
                 + (WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}">cancel</button>` : "");
      return `<tr><td>${t.id}</td><td>${esc(t.type)}</td><td>${esc(t.stage)}</td><td>${taskChip(t.status)}</td><td class="muted">${esc(t.created_by || "")} ${esc(t.note || "")}</td><td class="acts">${acts}</td></tr>`;
    };
    const table = (ts: any[]) => `<div class="wide"><table class="tasks"><thead><tr><th>Id</th><th>Type</th><th>Stage</th><th>Status</th><th>Origin</th><th></th></tr></thead><tbody>${ts.map(row).join("")}</tbody></table></div>`;
    const open = tasks.filter((t) => !["done", "cancelled"].includes(t.status)).reverse(), closed = tasks.filter((t) => ["done", "cancelled"].includes(t.status)).reverse();
    return `${open.length ? table(open.slice(0, SHOWN_RUNS)) + (open.length > SHOWN_RUNS ? `<details class="more" data-key="tasks-open"><summary>${plural(open.length - SHOWN_RUNS, "more open task")}</summary>${table(open.slice(SHOWN_RUNS))}</details>` : "") : `<p class="clear">${icon("check")}No open task.</p>`}${closed.length ? `<details class="more" data-key="tasks-closed"><summary>${plural(closed.length, "closed task")}</summary>${table(closed)}</details>` : ""}`;
  }

  project(id: string): string | null {
    const x = this.projectNow(id);
    if (!x) return null;
    const { p, ov } = x, frag = `/frag/project/${esc(id)}`;
    const runs = this.all("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started DESC", id);
    const recs = this.all("SELECT id, kind, stage, run, writer, created FROM records WHERE project=? ORDER BY id DESC LIMIT 60", id);
    const decisions = this.all("SELECT * FROM decisions WHERE project=? ORDER BY id DESC LIMIT 30", id);
    const details = (ov?.details || []).map((d: any, i: number) => !d.html ? `<p class="muted">${esc(d.summary)}</p>` : `<details class="pack" data-key="pack-${i}"><summary>${esc(d.summary)}</summary>${d.html}</details>`).join("");
    const rrow = (r: any) => `<tr><td><a href="/run/${esc(r.id)}">${esc(r.id)}</a><div class="muted">${stamp(r.started)}</div></td><td>${esc(r.role)}</td><td>${outcomeChip(r)}</td>
      <td class="n">${money(r.cost_usd)}</td><td class="n">${esc(r.turns ?? "")}</td><td class="muted">${esc((r.reason || "").slice(0, 160))}</td></tr>`;
    const rtable = (rs: any[]) => `<div class="wide"><table><thead><tr><th>Run</th><th>Role</th><th>Outcome</th><th class="n">Cost</th><th class="n">Turns</th><th>Reason</th></tr></thead><tbody>${rs.map(rrow).join("")}</tbody></table></div>`;
    const list = (items: string[], n: number, key: string) => `<ul class="plain">${items.slice(0, n).join("")}</ul>${items.length > n ? `<details class="more" data-key="${key}"><summary>${items.length - n} more</summary><ul class="plain">${items.slice(n).join("")}</ul></details>` : ""}`;
    const needs = this.needs(id);
    const body = `<div class="hero deep small"><div data-frag="${frag}/head">${this.projectHead(x)}</div></div>
      ${this.panel(`${icon("you")}Needs you`, needs, { frag: `${frag}/needs`, cls: "needs" })}
      ${this.panel(x.kind === "lab" ? "Projects of this lab" : "Stage line", this.projectTrack(x), { frag: `${frag}/track`, def: "A tick means the ledger holds a gate event out of that stage. An arc shows how often the project went back, amber when the owner sent it. The small counts are review verdicts: accepted and sent back." })}
      ${this.panel("Run timeline", this.projectTimeline(x), { frag: `${frag}/timeline`, def: "Each bar is one run, from start to end. Gaps of more than one hour without a run are folded; hover a fold to see its length.",
        sub: `<span class="key ok">${icon("check")}passed, up</span> <span class="key fail">${icon("cross")}failed, down</span> <span class="key agent">${icon("dot")}running</span> <span class="key fld"><i></i>idle, folded</span>` })}
      ${details ? this.panel("Lab notes", details) : ""}
      <section class="panel"><header><h2>Tasks</h2></header><div data-frag="${frag}/tasks">${this.projectTasks(id)}</div></section>
      ${this.panel("Runs", runs.length ? `${rtable(runs.slice(0, SHOWN_RUNS))}${runs.length > SHOWN_RUNS ? `<details class="more" data-key="runs-rest"><summary>${plural(runs.length - SHOWN_RUNS, "earlier run")}</summary>${rtable(runs.slice(SHOWN_RUNS))}</details>` : ""}` : `<p class="empty">No runs yet.</p>`)}
      <div class="duo">${this.panel("Decisions", decisions.length ? list(decisions.map((d) => `<li><b>${d.id}</b> ${esc(d.verbatim)} <span class="muted">(${esc(d.writer)}, ${esc(d.source)})</span></li>`), 8, "dec-rest") : `<p class="empty">No decisions yet.</p>`)}
      ${this.panel("Records", recs.length ? list(recs.map((r) => `<li><b>${r.id}</b> ${esc(r.kind)} at ${esc(r.stage)} <span class="muted">${esc(r.writer)} ${r.run ? `run <a href="/run/${esc(r.run)}">${esc(r.run)}</a>` : ""} ${stamp(r.created)}</span></li>`), 12, "rec-rest") : `<p class="empty">No records yet.</p>`)}</div>`;
    return this.page(p.title, body);
  }

  run(id: string): string | null {
    if (!RUN_ID.test(id)) return null;
    const r = this.one("SELECT u.*, t.project, t.type, t.stage FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=?", id);
    if (!r) return null;
    const dir = join(this.cfg.runs, id);
    const read = (f: string, max = 200_000) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8").slice(0, max) : "");
    let blocked = 0;
    const calls = read("canary.log").split("\n").filter(Boolean).slice(0, 300).map((l) => {
      try { const c = JSON.parse(l); if (c.decision === "block") blocked++; return `<li>${esc(c.tool)} ${esc(c.target)} ${c.decision === "block" ? pill("bad", "blocked") : ""} <span class="muted">${esc(c.why || "")}</span></li>`; }
      catch { return `<li>${esc(l.slice(0, 200))}</li>`; }
    });
    const tooling = parse(r.tooling), out = parse(r.structured), tok = parse(r.tokens || r.partial_tokens);
    const trace = createHash("sha256").update(id).digest("hex").slice(0, 32);
    const lf = this.cfg.langfuseProject ? `<a href="${esc(this.cfg.langfuseBase)}/project/${esc(this.cfg.langfuseProject)}/traces/${trace}">Langfuse trace</a>` : `Langfuse trace id ${trace}`;
    const recs = this.all("SELECT id, kind FROM records WHERE run=?", id);
    const tries = this.all("SELECT id, role, outcome, failure_class, started, ended, cost_usd FROM runs WHERE task=? ORDER BY started, id", r.task);
    const beside = (op: string, dir: string) => this.one(`SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND (u.started ${op} ? OR (u.started=? AND u.id ${op} ?)) ORDER BY u.started ${dir}, u.id ${dir} LIMIT 1`, r.project, r.started, r.started, id)?.id;
    const prev = beside("<", "DESC"), next = beside(">", "ASC");
    const o = charts.outcomeOf(r), k = tries.findIndex((t) => t.id === id) + 1;
    const tile = (label: string, value: string, note: string) => `<div class="tile"><h3>${label}</h3><p class="big">${value}</p><p class="note">${note}</p></div>`;
    const counts = Object.entries(parse(r.tool_calls)).filter(([, v]) => typeof v === "number").sort((a: any, b: any) => b[1] - a[1]) as [string, number][];
    const T = (n: string) => Number(tok[n]) || 0;
    const tokenBar = charts.parts([{ label: "Cache read", value: T("cache_read_input_tokens"), cls: "p1" }, { label: "Cache write", value: T("cache_creation_input_tokens"), cls: "p2" },
      { label: "New input", value: T("input_tokens"), cls: "p3" }, { label: "Output", value: T("output_tokens"), cls: "p4" }], "Tokens");
    const reasonLines = String(r.reason || "").split("\n").filter((l) => l.trim());   // a long log says what matters in its first and last line
    const verdict = typeof out.verdict === "string" ? out.verdict : "", findings = Array.isArray(out.findings) ? out.findings : [];
    const others = Object.fromEntries(Object.entries(out).filter(([key]) => !["handoff", "verdict", "findings"].includes(key)));
    const serious = (f: any) => ["critical", "major"].includes(f?.severity);
    const said = out.handoff || verdict || findings.length || Object.keys(others).length ? this.panel("What it reported",
      `${verdict ? `<p>${chip(verdict === "ACCEPT" ? "ok" : "fail", verdict === "ACCEPT" ? "check" : "back", `Verdict ${verdict}`)}</p>` : ""}${out.handoff ? `<p class="prose">${esc(out.handoff)}</p>` : ""}
       ${findings.length ? `<h3>${plural(findings.length, "finding")}</h3><ol class="findings">${findings.map((f: any) => `<li>${f?.severity ? chip(serious(f) ? "fail" : "mute", serious(f) ? "cross" : "open", f.severity) : ""}<p>${esc(f?.issue ?? (typeof f === "string" ? f : JSON.stringify(f)))}</p>${f?.fix ? `<p class="muted">Fix: ${esc(f.fix)}</p>` : ""}</li>`).join("")}</ol>` : ""}
       ${Object.keys(others).length ? `<details data-key="out-rest"><summary>Other result fields</summary><pre>${esc(JSON.stringify(others, null, 2).slice(0, 20000))}</pre></details>` : ""}`, { cls: "said" }) : "";
    const body = `<div class="hero deep small ${o.cls}"${r.ended ? "" : " data-live-run"}><div class="lead"><div><p class="crumb"><a href="/project/${esc(r.project)}">${esc(r.project)}</a> / ${esc(r.stage)} / task ${esc(r.task)}</p>
      <h1 class="${o.cls}">${icon(o.glyph)}<span>${esc(r.role)} ${esc(o.text)}</span></h1><p class="sub">Run ${esc(id)}: ${esc(r.type)}, ${stamp(r.started)}</p></div>
      <nav class="opts controls" aria-label="Runs of this project">${prev ? `<a class="btn" href="/run/${esc(prev)}">Previous run</a>` : ""}${next ? `<a class="btn" href="/run/${esc(next)}">Next run</a>` : ""}</nav></div>
      <div class="tiles four">${tile("Duration", r.ended ? dur(r.ended - r.started) : `<time data-since="${Number(r.started)}">${dur(Date.now() / 1000 - r.started)}</time>`, r.ended ? "start to end" : "still running")}
      ${tile("Cost", esc(usd(r.cost_usd)), r.cost_usd === null ? (r.ended ? "the run left no cost" : "known when the run ends") : "USD at list price")}
      ${tile("Turns", r.turns === null ? "unknown" : num(r.turns), esc(r.model || "no model recorded"))}
      ${tile("Attempt", `${k} of ${tries.length}`, `for task ${esc(r.task)}`)}</div></div>
      ${r.reason ? this.panel(r.outcome === "passed" ? "Note" : `${icon("cross")}Why it failed`, `${reasonLines.length > 6 ? `<p class="prose">${esc(firstLine(reasonLines[0], 400))}</p><p class="prose">${esc(firstLine(reasonLines[reasonLines.length - 1], 600))}</p>` : ""}<pre class="reason" tabindex="0">${esc(r.reason)}</pre>`, { cls: r.outcome === "passed" ? "" : "failed" }) : ""}
      ${tries.length > 1 ? this.panel("Attempts at this task", `<ol class="tries">${tries.map((t, i) => { const q = charts.outcomeOf(t); return `<li><a class="${q.cls}${t.id === id ? " on" : ""}" href="/run/${esc(t.id)}"${t.id === id ? ' aria-current="page"' : ""}>${icon(q.glyph)}<b>${i + 1}</b> ${esc(q.text)} <span>${t.ended ? dur(t.ended - t.started) : ""} · ${esc(usd(t.cost_usd))}</span></a></li>`; }).join("")}</ol>`) : ""}
      ${said}
      ${counts.length || tokenBar ? `<div class="duo">${counts.length ? this.panel("Tools used", charts.countBars(counts.map(([label, value]) => ({ label, value, cls: label.startsWith("blocked:") ? "fail" : "cost" })))) : ""}${tokenBar ? this.panel("Tokens", tokenBar) : ""}</div>` : ""}
      ${calls.length ? this.panel("Tool calls", `<details data-key="calls"${calls.length <= 12 ? " open" : ""}><summary>${plural(calls.length, "call")}${blocked ? `, ${blocked} blocked` : ""}</summary><ul class="plain mono">${calls.join("")}</ul></details>`) : ""}
      <details class="panel fold" data-key="raw"><summary>Raw details: hashes, tooling, files, telemetry</summary><div class="wide"><table class="kv"><tbody>
      <tr><th>Outcome</th><td>${esc(r.outcome || "running")} ${esc(r.failure_class || "")} ${esc(r.reason || "")}</td></tr>
      <tr><th>Cost and tokens</th><td>${money(r.cost_usd)} · turns ${esc(r.turns ?? "")} · ${esc(r.tokens || "")} ${r.partial_tokens ? `· partial ${esc(r.partial_tokens)}` : ""}</td></tr>
      <tr><th>Model</th><td>${esc(r.model || "")}</td></tr>
      <tr><th>Started, ended (UTC)</th><td>${when(r.started)} to ${when(r.ended)}</td></tr>
      <tr><th>Tooling</th><td>claude ${esc(tooling.claude_version)} · tools ${esc((Array.isArray(tooling.tools_allowed) ? tooling.tools_allowed : []).join(", "))} · settings ${esc(tooling.settings_sha)} · guard ${esc(tooling.guard_sha)}</td></tr>
      <tr><th>Code and inputs</th><td>code ${esc(r.code_sha)} · prompt ${esc(r.prompt_sha)} · input ${esc(r.input_sha)} · result ${esc(r.result_sha)}</td></tr>
      <tr><th>Context records</th><td>${esc(r.context_records)}</td></tr>
      <tr><th>Files</th><td>${esc(r.files_changed)} · base ${esc(r.base_sha)} · commit ${esc(r.commit_sha)} · merged ${esc(r.merged)}</td></tr>
      <tr><th>Records written</th><td>${recs.map((x) => `${x.id} ${esc(x.kind)}`).join(", ")}</td></tr>
      <tr><th>Tool counts</th><td>${esc(r.tool_calls)}</td></tr>
      <tr><th>Telemetry</th><td>${lf}</td></tr></tbody></table></div></details>`;
    return this.page(`Run ${id}`, body);
  }

  datasets(): string {
    const ds = this.all("SELECT key, host, record, version, licence, release_date, fetched, unit_column, split_public, project FROM datasets ORDER BY key");
    const acc = this.all("SELECT * FROM data_access ORDER BY id DESC LIMIT 200");
    const body = `<h1 class="plain-title">Data</h1>${this.panel("Data store", ds.length ? `<div class="wide"><table><thead><tr><th>Store key</th><th>Record</th><th>Version</th><th>Licence</th><th>Fetched</th><th>Split by</th><th class="n">Units</th></tr></thead><tbody>${ds.map((d) => {
      const sp = parse(d.split_public);
      return `<tr><td>${esc(d.key)}</td><td>${esc(d.record)}</td><td>${esc(d.version)}</td><td>${esc(d.licence)}</td><td>${esc(d.fetched)}</td><td>${esc(d.unit_column || "not split")}</td><td class="n">${esc(sp.units ?? "")}</td></tr>`;
    }).join("")}</tbody></table></div>` : `<p class="empty">No dataset yet.</p>`)}
      ${this.panel("Data access log", acc.length ? `<div class="wide"><table><thead><tr><th>Time</th><th>Dataset</th><th>Project</th><th>Run</th><th>Kind</th><th>Part</th></tr></thead><tbody>${acc.map((a) =>
      `<tr><td>${stamp(a.created)}</td><td>${esc(a.dataset)}</td><td>${esc(a.project)}</td><td>${a.run ? `<a href="/run/${esc(a.run)}">${esc(a.run)}</a>` : ""}</td><td>${esc(a.kind)}</td><td>${esc(a.part)}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No data access yet.</p>`)}`;
    return this.page("Data", body, "/datasets");
  }

  spec(): string {
    // the spec page as written by the live-spec skill; its own inline script does not run under the CSP
    if (!existsSync(this.cfg.spec)) return this.page("Specification", `<p class="bad">Spec file not found: ${esc(this.cfg.spec)}</p>`, "/spec");
    // no action script on this page, and no meta refresh or other http-equiv tag from the file
    // every meta tag goes (the page needs none): the pattern skips ">" inside quoted attribute values
    const html = readFileSync(this.cfg.spec, "utf8").replace(/<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>/gi, "");
    const boot = `<script src="/static/vendor/mermaid.min.js"></script><script src="/static/spec-boot.js"></script><script src="/static/spec-live.js"></script>`;
    return html.includes("</body>") ? html.replace("</body>", `${boot}</body>`) : html + boot;
  }
}

function parse(s: unknown): any {   // an object from a ledger column, or {} when it is missing or broken
  try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; }
}
function rank(p: any): number {   // answer buttons first, then stuck tasks, then what is signed in a terminal
  return p.options?.length ? 0 : p.kind === "checkpoint" ? 2 : 1;
}
function outcomeChip(r: any): string {
  const o = charts.outcomeOf(r);
  return chip(o.cls, o.glyph, o.text);
}
function taskChip(s: string): string {
  const m: Record<string, [string, string]> = { done: ["ok", "check"], running: ["agent", "dot"], queued: ["plan", "ring"], ready: ["plan", "ring"], hold: ["human", "you"], quarantine: ["human", "you"], failed: ["fail", "cross"], cancelled: ["mute", "cross"] };
  const [cls, glyph] = m[s] || ["mute", "open"];
  return chip(cls, glyph, s);
}
