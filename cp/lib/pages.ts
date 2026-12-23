// The pages: Home, Results, one page for each project, report and run, and the older notes.
// They read one or more factories (each a Model); an id tells which one, because project and run ids are unique.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { blocks, flat, floor3d, legend, phone, scene, type Block } from "./belts.ts";
import { count, dollars, dur, esc, layout, longDay, money, num, plural, stamp, usd, when } from "./html.ts";
import { STAGES, stageWord, type Card, type Model, type Proj } from "./model.ts";
import { dayStart, firstLine, sumCost } from "./stats.ts";
import { chart, facts, path, plainWords, points, report, type Fact } from "./study.ts";
import type { Figure, Other } from "./words.ts";

const RUN_ID = /^r[0-9]{14}-[0-9a-f]{6}$/;
export const WEB_TASK = { requeue: ["failed", "quarantine"], cancel: ["queued", "ready", "hold"] };   // owner_actions.py task()
const PLANNED = "u.outcome='failed' AND u.reason LIKE '%TIME BUDGET%'";   // a long analysis that stopped at its time limit and went on from its saved state
// the stages of the software lab as the factory names them, in the order of STAGES.s
const SOFT = ["0-requirements", "1-design", "2-tests", "3-build", "4-verify", "5-release"];
const LEVEL = { weak: 1, moderate: 2, strong: 3 } as const;
const TASK_WORD: Record<string, string> = { trial: "test run", design_review: "design review", meta_audit: "self-check" };

type View = { m: Model; cards: Card[]; projects: Proj[] };

export class Pages {
  models: Model[];
  constructor(models: Model[]) { this.models = models; }
  get main(): Model { return this.models[0]; }

  page(title: string, body: string, active = ""): string { return layout(title, body, active, this.status()); }
  views(): View[] { return this.models.map((m) => { const cards = m.cards(); return { m, cards, projects: m.projects(cards) }; }); }
  blocks(vs: View[]): Block[] { return blocks(vs.map((v) => v.m), new Map(vs.map((v) => [v.m, v.projects]))); }
  where(project: string): Model | null { return this.models.find((m) => m.one("SELECT 1 FROM projects WHERE id=?", project)) || null; }
  fac(m: Model): string { return (m.cfg.autostart ? " data-auto" : "") + (this.models.length > 1 ? ` data-factory="${esc(m.cfg.name)}"` : ""); }
  facName(m: Model): string { return this.models.length < 2 ? "the factory" : m.views.overview?.pack === "software" ? "the software factory" : "the research factory"; }

  fragment(name: string): string | null {
    const f: Record<string, () => string> = { status: () => this.status(), top: () => this.top(this.views()), belts: () => this.belts(this.views()), needs: () => this.needs(this.views()),
      found: () => this.found(this.views()), rest: () => this.rest(this.views()), notes: () => this.notesBody(), results: () => this.resultsBody() };
    return Object.hasOwn(f, name) ? f[name]() : null;
  }
  scene(): string { return JSON.stringify(scene(this.blocks(this.views()))); }

  status(): string {
    const c = sumCost(this.models.flatMap((m) => m.stats.runsSince(dayStart(Date.now() / 1000))));
    return c.n ? `${dollars(c)} today, ${plural(c.n, "run")}` : "no runs today";
  }

  // ---------- home ----------
  top(vs: View[]): string {
    const bad = vs.filter((v) => v.m.viewError), n = vs.reduce((a, v) => a + v.cards.length, 0), run = vs.flatMap((v) => v.projects.filter((p) => p.state === "run" || v.m.running().some((r) => r.project === p.id)));
    const runs = vs.reduce((a, v) => a + v.m.running().length, 0), stopped = vs.filter((v) => v.m.stopped());
    const work = runs ? (run.length ? `${run.length === 1 ? "1 study is" : `${run.length} studies are`} running.` : `${plural(runs, "agent is", "agents are")} at work.`) : stopped.length === vs.length ? "The factory is stopped." : "Nothing is running.";
    const h = bad.length === vs.length ? "The page cannot read the factory right now." : `${n ? `${plural(n, "decision needs", "decisions need")} you.` : "Nothing needs you."} ${work}`;
    const lines = [...vs.flatMap((v) => v.cards.map((c) => c.words?.line || this.cardLine(v, c))), ...run.map((p) => (p.count ? `${p.code} is at ${p.count.replace("/", " of ")} runs.` : `${p.code} is at ${stageWord(p.belt, p.at)}.`)),
      ...vs.flatMap((v) => v.m.ledgerProjects().filter((x) => x.kind === "lab" && v.m.running().some((q) => q.project === x.id)).map((x) => `The ${v.m.labName(x.lab)} works on its ideas.`))];
    const err = bad.map((v) => `<p class="bad">${esc(this.models.length > 1 ? this.facName(v.m)[0].toUpperCase() + this.facName(v.m).slice(1) : "The factory")} cannot be read, so nothing can be changed there: ${esc(v.m.viewError)}</p>`).join("");
    const stop = `<button data-action="stop">Stop the factory</button>`, go = `<button class="go" data-action="resume">Allow new runs again</button>`;
    return `<div class="top"><div><h1>${esc(h)}</h1><p>${esc(lines.slice(0, 5).join(" "))}</p>${err}</div><div class="act"><span class="grp3" role="group" aria-label="Floor view"><button type="button" data-floor="flat" aria-pressed="true">Flat</button><button type="button" data-floor="3d" aria-pressed="false">3D</button></span>${stopped.length ? go : runs ? stop : ""}</div></div>${this.start(vs)}`;
  }
  cardLine(v: View, c: Card): string {
    const p = v.projects.find((x) => x.id === c.project);
    return `${p?.code || c.project} ${c.design ? (c.design.done ? "can go on with its main study." : "is ready for its main study.") : "has a question."}`;
  }

  // what would run, and what it would cost, before anything starts
  start(vs: View[]): string {
    const parts = vs.filter((v) => !v.m.viewError && !v.m.stopped()).map((v) => ({ v, ready: v.m.ready(), out: v.m.all("SELECT id FROM projects WHERE kind='meta' AND status='paused'") })).filter((x) => x.ready.length || x.out.length);
    const total = parts.reduce((a, x) => a + x.ready.reduce((b, r) => b + r.n, 0), 0);
    if (!parts.length) return "";
    const name = (v: View, id: string) => { const p = v.projects.find((x) => x.id === id), l = v.m.ledgerProjects().find((x) => x.id === id); return p ? `${p.code}, ${p.title}` : l?.kind === "meta" ? "Self-checks of the factory" : l?.lab ? v.m.labName(v.m.labKey(l.lab)) : id; };
    const word = (r: any) => plural(r.n, TASK_WORD[r.type] || r.type.replace(/_/g, " ") + " task");
    return `<details class="start" data-key="start"><summary>${total ? `${plural(total, "task is", "tasks are")} ready to run. See what would start` : "Nothing is ready to run"}</summary>${parts.map(({ v, ready, out }) => {
      const ids = [...new Set(ready.map((r) => r.project))], known = ready.reduce((a, r) => a + (r.known ? r.usd! : 0), 0), blind = ready.some((r) => !r.known);
      return `<div class="starts">${this.models.length > 1 ? `<h3>${esc(this.facName(v.m)[0].toUpperCase() + this.facName(v.m).slice(1))}</h3>` : ""}${ids.map((id) => { const rs = ready.filter((r) => r.project === id), usdSum = rs.every((r) => r.known) ? `about ${dollars(rs.reduce((a, r) => a + r.usd!, 0))}` : "cost not known";
        return `<div class="r3"><span>${esc(name(v, id))}</span><span class="mut">${esc(rs.map(word).join(", "))}, ${usdSum}</span><button data-action="pause" data-project="${esc(id)}" data-reason="left out of this start"${this.fac(v.m)}>Leave out</button></div>`; }).join("")}${
        out.map((p) => `<div class="r3"><span>${esc(name(v, p.id))}</span><span class="mut">left out</span><button data-action="unpause" data-project="${esc(p.id)}"${this.fac(v.m)}>Take in again</button></div>`).join("")}${
        ready.length ? `<p><button class="go" data-action="pilot"${this.fac(v.m)} data-confirm="Start ${esc(this.facName(v.m))} now? It runs AI agents and costs money.">Start ${esc(this.facName(v.m))}</button> <span class="mut">${known || !blind ? `About ${dollars(known)}${blind ? " plus the part with no known cost" : ""}, guessed from past runs. ` : ""}These tasks can queue more work. It runs until nothing is left or you stop it.${v.m.cfg.autostart ? " You do not have to press this: queued studies also start by themselves within ten minutes. “Leave out” stops that." : ""}</span></p>` : ""}</div>`; }).join("")}</details>`;
  }

  belts(vs: View[]): string { const b = this.blocks(vs); return `${flat(b)}${legend(b)}`; }

  needs(vs: View[], project = ""): string {
    const cards = vs.flatMap((v) => v.cards.filter((c) => !project || c.project === project).map((c) => ({ v, c }))).sort((a, b) => Number(!!a.c.design) - Number(!!b.c.design) || b.c.created - a.c.created);
    return `<h2>Needs you</h2>${cards.map(({ v, c }) => this.card(v, c)).join("") || `<p class="mut">Nothing right now.</p>`}`;
  }

  card(v: View, c: Card): string {
    const p = v.projects.find((x) => x.id === c.project), pt = c.point, w = c.words, d = c.design, f = this.fac(v.m), key = `card-${c.key}`;
    const lab = p ? v.m.labName(p.lab) : v.m.ledgerProjects().find((x) => x.id === c.project)?.title || "";
    const top = `<p class="lb">${esc(lab)} · <a href="/project/${esc(c.project)}">${esc(p?.code || c.project)}</a></p>`;
    const again = c.repeats.length ? ` It also closes ${c.repeats.length === 1 ? "one older copy" : `${c.repeats.length} older copies`} of this question.` : "";
    if (d) {
      const n = Math.min(50, d.trials - d.done), id = c.project, more = d.done > 0;
      const ask = `This approves the plan and starts ${plural(n, "run")} now. ${w?.start || "They cost real money."}\n\nType ${id} to start.`;
      return `<article class="point q" data-key="${esc(key)}">${top}<h3>${esc(w?.title || (more ? `Run the next ${plural(n, "run")} of ${p?.code || id}?` : `Start the main study of ${p?.code || id}?`))}</h3><p>${esc(w?.text || (more ? `${num(d.done)} of ${num(d.trials)} runs are done. Nothing more runs until you say so.` : `The plan has ${num(d.trials)} runs and the AI reviewer accepted it.`))}</p>
        <dl><dt><button class="go" data-action="start" data-project="${esc(id)}" data-item="${esc(c.key)}" data-type="${esc(ask)}"${f}>${more ? "Run" : "Start"} ${plural(n, "run")}</button></dt><dd>${esc(`${w?.start ? w.start + " " : ""}Only this study runs, and it stops after ${n === 1 ? "it" : `these ${num(n)}`}. You type ${id} to confirm.`)}</dd><dt><button data-action="later" data-item="${esc(c.key)}"${f}>Not now</button></dt><dd>${esc(w?.later || "Nothing runs and nothing waits for it. It moves to the list of waiting projects.")}</dd></dl></article>`;
    }
    const ans = (choice: string, label: string, main: boolean, note = "", confirm = "") => `<button${main ? ' class="go"' : ""} data-action="answer" data-record="${esc(pt.record)}" data-choice="${esc(choice)}" data-sha="${esc(pt.body_sha || "")}"${note ? ` data-note="${esc(note)}"` : ""}${confirm ? ` data-confirm="${esc(confirm)}"` : ""}${f}>${esc(label)}</button>`;
    if (w?.buttons?.length && pt.options?.length && w.buttons.every((b) => pt.options.includes(b.choice)))
      return `<article class="point q" data-key="${esc(key)}">${top}<h3>${esc(w.title)}</h3><p>${esc(w.text)}</p><dl>${w.buttons.map((b) => `<dt>${ans(b.choice, b.label, !!b.main, b.note, b.confirm)}</dt><dd>${esc(b.help)}${esc(again)}</dd>`).join("")}</dl>${this.direction(v.m, pt, key, w.example)}</article>`;
    return this.plainPoint(v.m, pt, top, key, again);
  }

  // neither option fits: your own words, and the stage from which the work goes on with them (software lab)
  direction(m: Model, pt: any, key: string, example = ""): string {
    const p = m.ledgerProjects().find((x) => x.id === pt.project), at = p ? SOFT.indexOf(p.stage) : -1;
    if (m.views.overview?.pack !== "software" || !pt.record || !pt.options?.length || p?.status !== "active" || at < 0) return "";
    const from = SOFT.slice(0, Math.min(at, 3) + 1).map((s, i) => `<option value="${s}"${i === Math.min(at, 3) ? " selected" : ""}>${esc(STAGES.s[i].name)}</option>`).join("");
    return `<details class="dir" data-key="${esc(key)}-dir"><summary>Give another direction</summary><textarea class="note" data-key="${esc(key)}-text" maxlength="2000" rows="4" aria-label="Your direction" placeholder="${esc(example || "What should the lab do instead?")}"></textarea>
      <div class="opts"><label>Go on from <select data-key="${esc(key)}-from">${from}</select></label><button data-action="answer" data-direct data-record="${esc(pt.record)}" data-sha="${esc(pt.body_sha || "")}"${this.fac(m)}>Send direction</button></div>
      <p class="mut">The lab works on from that stage with your words and the open problems. An earlier stage repeats more of the work. A new wish belongs to Requirements.</p></details>`;
  }

  // a question as the factory wrote it, with every button that the factory accepts
  plainPoint(m: Model, pt: any, top: string, key: string, again = ""): string {
    const f = this.fac(m), q = String(pt.question || ""), short = String(pt.short || ""), said = (pt.options || []).length > 0, t = pt.task;
    const opts = (pt.options || []).map((o: string) => `<button data-action="answer" data-record="${esc(pt.record)}" data-choice="${esc(o)}" data-sha="${esc(pt.body_sha || "")}"${/^stop/i.test(o) ? ` data-confirm="Answer “${esc(o)}”?"` : o === pt.default ? ' class="go"' : ""}${f}>${esc(o[0].toUpperCase() + o.slice(1))}</button>`).join("");
    const tasks = t ? (WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}"${f}>Try the task again</button>` : "") + (WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}"${f}>Cancel the task</button>` : "") : "";
    const free = pt.record && !said ? `<button data-action="answer" data-free data-record="${esc(pt.record)}" data-sha="${esc(pt.body_sha || "")}"${f}>Close with this note</button>` : "";
    return `<article class="point q${pt.live ? "" : " gone"}" data-key="${esc(key)}">${top}<h3>${esc(short)}</h3>${pt.live ? "" : `<p class="mut">Probably settled: ${esc(pt.why)}.</p>`}${q && q !== short ? `<p>${esc(firstLine(q, 420))}</p>${q.length > 420 ? `<details data-key="${esc(key)}-q"><summary>Full text</summary><p class="pre">${esc(q)}</p></details>` : ""}` : ""}${
      pt.default ? `<p class="mut">The factory would choose: ${esc(pt.default)}</p>` : ""}${again ? `<p class="mut">${esc(again.trim())}</p>` : ""}${
      pt.record ? `<div class="opts">${opts}${tasks}<input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(short)}" placeholder="${said ? "Note (optional)" : "Your note"}">${free}</div>` : ""}${
      this.direction(m, pt, key)}${
      pt.sign_command ? `<p>Sign it in your own terminal.<code class="cmd" tabindex="0">${esc(pt.sign_command)}</code></p>` : ""}</article>`;
  }

  // ---------- findings ----------
  answered(vs: View[]): { v: View; p: Proj; ok: boolean }[] {
    return vs.flatMap((v) => v.projects.filter((p) => p.state === "done" && p.belt !== "e").map((p) => ({ v, p, ok: !!p.words.answer && p.words.report === v.m.reportSha(p.id) }))).sort((a, b) => b.p.reported - a.p.reported);
  }
  strength(w?: string): string {
    const n = LEVEL[w as keyof typeof LEVEL];
    return n ? `<span><span class="str" aria-hidden="true">${[1, 2, 3].map((i) => `<i${i <= n ? ' class="on"' : ""}></i>`).join("")}</span>${esc(w![0].toUpperCase() + w!.slice(1))} evidence</span>` : "";
  }
  link(v: View, p: Proj): string { const u = `/project/${esc(p.id)}`; return `<a href="${u}">Open the study</a>${existsSync(v.m.reportFile(p.id)) ? `<a href="${u}#report">Report</a>` : ""}`; }

  found(vs: View[]): string {
    const all = this.answered(vs), good = all.filter((a) => a.ok), top = good.filter((a) => a !== good[0]).sort((a, b) => (LEVEL[b.p.words.evidence!] || 0) - (LEVEL[a.p.words.evidence!] || 0))[0];
    const show = good.length ? [["Newest", good[0]], ...(top && (LEVEL[top.p.words.evidence!] || 0) > (LEVEL[good[0].p.words.evidence!] || 0) ? [["Strongest", top]] : top ? [["Earlier", top]] : [])] as [string, typeof good[0]][] : all.slice(0, 2).map((a) => ["Finished", a] as [string, typeof a]);
    const xs = vs.flatMap((v) => v.projects.filter((p) => p.belt === "e")).length;
    return `<h2>Found</h2>${show.map(([tag, { v, p, ok }]) => `<article class="f"><p class="lb">${tag} · ${esc(v.m.labName(p.lab))} · ${esc(p.code)}</p><p class="ask">${esc(p.ask || p.title)}</p><h3><a href="/project/${esc(p.id)}">${esc(ok ? p.words.answer : "A new report is ready.")}</a></h3>${ok ? figure(p.words.figure) : ""}<p class="meta">${ok ? this.strength(p.words.evidence) : ""}<span>${esc(dollars(p.cost))}</span>${this.link(v, p)}</p></article>`).join("") || `<p class="mut">No finished study yet.</p>`}${
      all.length || xs ? `<p class="more"><a href="/results">All ${plural(all.length, "result")}${xs ? ` and ${plural(xs, "experiment")}` : ""}</a></p>` : ""}`;
  }

  stateLine(v: View, p: Proj): string {
    if (p.fresh && p.words.state) return bold(p.words.state);
    const last = p.last ? ` Last run ${longDay(p.last)}.` : " No run yet.";
    if (p.status === "paused") return `<b>Paused by you.</b>${last}`;
    if (String(p.status).startsWith("paused")) return `<b>Paused by the factory</b> (${esc(p.status.replace("paused_", ""))}).${last}`;
    if (["stopped", "dropped"].includes(p.status)) return `<b>${p.status === "dropped" ? "Dropped" : "Stopped"}</b> at ${esc(stageWord(p.belt, p.at))}.${last}`;
    if (p.belt === "e") return `<b>${esc(STAGES.e[p.at].name)}.</b>${p.count ? ` ${esc(p.count.replace("/", " of "))} runs done.` : ""}${last}`;
    return `<b>At ${esc(stageWord(p.belt, p.at))}.</b>${v.m.stats.queued().get(p.id) ? " Its next task is ready to run." : ""}${last}`;
  }

  rest(vs: View[]): string {
    const row = (v: View, p: Proj, extra = "") => `<div class="r"><a class="id" href="/project/${esc(p.id)}">${esc(p.code)}</a><span>${esc(p.title)}</span><span class="st">${this.stateLine(v, p)}${extra}</span><span class="c">${esc(dollars(p.cost))}</span></div>`;
    const put = (v: View, p: Proj) => { const k = Object.keys(v.m.later()).find((x) => p.design && x === `design:${p.design.id}:${p.design.sha}`); return k ? ` You put it off. <button class="ln" data-action="back" data-item="${esc(k)}"${this.fac(v.m)}>Ask me again</button>` : ""; };
    const wait = vs.flatMap((v) => v.projects.filter((p) => p.state === "pause").map((p) => row(v, p, put(v, p)))), end = vs.flatMap((v) => v.projects.filter((p) => p.state === "stop").map((p) => ({ p, h: row(v, p) }))).sort((a, b) => b.p.cost.known - a.p.cost.known);
    const lab = vs.flatMap((v) => (v.m.views.overview?.pack === "software" ? [] : [v])), done = lab.reduce((a, v) => a + v.projects.filter((p) => p.belt === "r" && p.state === "done").length, 0);
    const paid = lab.reduce((a, v) => a + v.m.one("SELECT COALESCE(SUM(u.cost_usd), 0) AS s FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE COALESCE(p.kind, '')!='experiment'").s, 0);
    const d = new Date(), month = sumCost(this.models.flatMap((m) => m.stats.runsSince(new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000)));
    const live = this.openNotes().filter((x) => x.pt.live).length, runs = this.models.some((m) => m.running().length);
    return `${wait.length ? `<section class="rows"><h2>Waiting, not for you</h2>${wait.join("")}</section>` : ""}${end.length ? `<section class="rows tight"><details data-key="ended"><summary>${end.length} ended early, ${esc(dollars(end.reduce((a, x) => a + x.p.cost.known, 0)))}</summary>${end.map((x) => x.h).join("")}</details></section>` : ""}
      <p class="foot">${done ? `A finished report has cost about ${dollars(paid / done)} on average, with lab work and stopped projects included. ` : ""}${month.n ? `${dollars(month)} was counted this month.` : "Nothing was spent this month."}${this.main.words.foot ? ` ${esc(this.main.words.foot)}` : ""} ${live ? `<a href="/notes">${plural(live, "older note")}</a> ${live === 1 ? "is" : "are"} still open.` : `<a href="/notes">Older notes</a>`}${
        runs || this.models.every((m) => m.stopped()) ? "" : ` <button class="ln" data-action="stop">Stop the factory</button>`}</p>`;
  }

  overview(): string {
    const vs = this.views(), b = this.blocks(vs);
    return this.page("Vegapunk", `<div data-frag="/frag/top">${this.top(vs)}</div><div class="flat" data-frag="/frag/belts">${this.belts(vs)}</div>${floor3d(b)}
      <div class="two"><section><div data-frag="/frag/needs">${this.needs(vs)}</div>${phone(b)}</section><section data-frag="/frag/found">${this.found(vs)}</section></div><div data-frag="/frag/rest">${this.rest(vs)}</div>`, "/");
  }

  // ---------- older notes ----------
  openNotes(): { m: Model; pt: any }[] { return this.models.flatMap((m) => (m.viewError ? [] : m.points().filter((p) => !m.isCard(p)).map((pt) => ({ m, pt })))); }
  notesBody(project = ""): string {
    const all = this.openNotes().filter((x) => !project || x.pt.project === project), live = all.filter((x) => x.pt.live), gone = all.filter((x) => !x.pt.live);
    const one = ({ m, pt }: { m: Model; pt: any }) => this.plainPoint(m, pt, `<p class="lb"><a href="/project/${esc(pt.project)}">${esc(pt.title)}</a>${pt.created ? ` · ${longDay(pt.created)}` : ""}</p>`, `note-${m.cfg.name}-${pt.record ?? pt.id}`);
    return `${live.map(one).join("") || `<p class="mut">No older note is open.</p>`}${gone.length ? `<details class="gone" data-key="gone${esc(project)}"><summary>${plural(gone.length, "note is", "notes are")} probably settled</summary><p class="mut">Nobody answered them, but the project ended or the task moved on. You can still answer each one.</p>${gone.map(one).join("")}</details>` : ""}`;
  }
  notes(): string { return this.page("Older notes", `<div class="top"><div><h1>Older notes</h1><p>Old questions and messages. No study that is under way waits for them.</p></div></div><div class="notes" data-frag="/frag/notes">${this.notesBody()}</div>`); }

  // ---------- results ----------
  resultsBody(): string {
    const vs = this.views(), all = this.answered(vs), firm = all.filter((a) => a.ok && (LEVEL[a.p.words.evidence!] || 0) > 1).length;
    const xs = vs.flatMap((v) => v.projects.filter((p) => p.belt === "e").map((p) => ({ v, p }))).sort((a, b) => Number(b.p.fresh && !!b.p.words.answer) - Number(a.p.fresh && !!a.p.words.answer) || b.p.last - a.p.last);
    const others = Object.entries(this.main.words.others) as [string, Other][];
    const head = all.length ? `${count(all.length)} ${all.length === 1 ? "answer" : "answers"} so far${firm ? `, ${count(firm).toLowerCase()} of them on firmer ground` : ""}.` : "No finished study yet.";
    return `<div class="top"><div><h1>${head}</h1>${all.length ? `<p>Everything here is exploratory: good for choosing what to test next, not yet proof.</p>` : ""}</div></div>${all.map(({ v, p, ok }) => `<article class="res"><div><p class="lb">${esc(v.m.labName(p.lab))} · ${esc(p.code)}</p><p class="ask">${esc(p.ask || p.title)}</p><h3><a href="/project/${esc(p.id)}">${esc(ok ? p.words.answer : p.words.answer ? "The report changed since its answer was put in plain words." : "Finished. Its answer is not in plain words yet.")}</a></h3>${ok && p.words.why ? `<p class="why">${esc(p.words.why)}</p>` : ""}<p class="meta">${ok ? this.strength(p.words.evidence) + (p.words.check ? `<span>${esc(p.words.check)}</span>` : "") : ""}<span>${esc(dollars(p.cost))}</span>${this.link(v, p)}</p></div><figure>${ok ? figure(p.words.figure) + (p.words.caption ? `<figcaption>${esc(p.words.caption)}</figcaption>` : "") : ""}</figure></article>`).join("")}${
      xs.length ? `<div class="sec"><h2>Experiments</h2><span class="mut">Each square is one run, filled when the task was solved</span></div>${xs.map(({ v, p }) => this.experiment(v, p)).join("")}` : ""}${
      others.length ? `<div class="sec"><h2>Outside the factory</h2><span class="mut">Run by hand, without the factory’s checks</span></div>${others.map(([id, w]) => `<article class="res"><div><p class="lb">${esc(w.lab || "")}${w.lab ? " · " : ""}${esc(w.code || id)}</p><p class="ask">${esc(w.ask || w.title)}</p><h3><a href="/study/${esc(id)}">${esc(w.answer || "No summary yet.")}</a></h3>${w.why ? `<p class="why">${esc(w.why)}</p>` : ""}<p class="meta">${this.strength(w.evidence)}<span>${esc(w.check || "")}</span><span>${esc(w.cost || "")}</span><a href="/study/${esc(id)}">Open the study</a></p></div><figure>${figure(w.figure)}${w.caption ? `<figcaption>${esc(w.caption)}</figcaption>` : ""}</figure></article>`).join("")}` : ""}`;
  }
  experiment(v: View, p: Proj): string {
    const ok = p.fresh && !!p.words.answer;
    return `<article class="res"><div><p class="lb">${esc(v.m.labName(p.lab))} · ${esc(p.code)}</p><p class="ask">${esc(p.ask || p.title)}</p><h3><a href="/project/${esc(p.id)}">${esc(ok ? p.words.answer : p.words.answer ? "Something changed since the last summary. The squares are up to date." : "No summary yet.")}</a></h3>${ok && p.words.why ? `<p class="why">${esc(p.words.why)}</p>` : ""}<p class="meta"><span>${esc(STAGES.e[p.at].name)}${p.count ? `, ${esc(p.count.replace("/", " of "))}` : ""}</span><span>${esc(dollars(p.cost))}</span><a href="/project/${esc(p.id)}">Open the study</a></p></div><figure>${this.squares(v.m, p)}</figure></article>`;
  }
  squares(m: Model, p: Proj): string {
    return (p.words.groups || []).map((g) => { const { ok, n } = m.solved(p.id, g.design, g.cells); return n ? `<div class="cell"><span>${esc(g.label)}</span><span class="dots${n < 9 ? " b" : ""}" aria-hidden="true">${'<i class="on"></i>'.repeat(ok)}${"<i></i>".repeat(n - ok)}</span><span class="n">${ok} of ${n}</span></div>` : ""; }).join("");
  }
  results(): string { return this.page("Results", `<div data-frag="/frag/results">${this.resultsBody()}</div>`, "/results"); }

  // a study that ran outside the factory, on the same kind of page
  other(id: string): string | null {
    const w = Object.hasOwn(this.main.words.others, id) ? this.main.words.others[id] : null, f = join(this.main.cfg.control, "studies", `${id}.md`);
    if (!w) return null;
    const src = existsSync(f) ? readFileSync(f, "utf8") : "", code = w.code || id.toUpperCase();
    return this.page(`${code} ${w.title || ""}`, `<p class="crumb"><a href="/results">Results</a> / ${esc(w.lab || "Other studies")} / ${esc(code)}</p><div class="sid"><div><h1>${esc(w.title || code)}</h1><p>${esc(w.ask || "")}</p></div></div>
      ${this.sum("Answer", w.answer || "", w.why || "", src ? `<a class="btn" href="#report">Read the report</a>` : "", figure(w.figure) + (w.caption ? `<figcaption>${esc(w.caption)}</figcaption>` : ""))}${facts([["Evidence", this.evid(w.evidence)], ["Re-check", esc(w.check || "None")], ["Finished", esc(w.date || "")], ["Cost", esc(w.cost || "not known"), esc(w.runs || "")]])}${points(w, (x) => this.see(x))}${src ? report(null, id, src, w) : ""}`, "/results");
  }

  // ---------- one project ----------
  projectFragment(id: string, part: string): string | null {
    const m = this.where(id);
    if (!m) return null;
    const v = this.views().find((x) => x.m === m)!;
    return part === "head" ? this.projectHead(v, id) : part === "needs" ? this.projectNeeds(v, id) : part === "sum" ? this.projectSum(v, id) : part === "more" ? this.projectMore(v, id) : null;
  }

  // the question, small, and what the owner can do with the project
  projectHead(v: View, id: string): string {
    const m = v.m, row = m.one("SELECT * FROM projects WHERE id=?", id), p = v.projects.find((x) => x.id === id), f = this.fac(m);
    const pause = row.status === "active" ? `<button data-action="pause" data-project="${esc(id)}"${f}>Pause</button>` : row.status === "paused" && p?.state !== "stop" ? `<button data-action="unpause" data-project="${esc(id)}"${f}>Take up again</button>` : "";
    const top = (crumb: string, h: string, sub: string) => `<p class="crumb"><a href="/">Home</a> / ${crumb}</p><div class="top"><div><h1>${h}</h1><p>${sub}</p></div><div class="act">${pause}</div></div>`;
    if (!p) {   // a lab, or the factory's own checks
      const kids = v.projects.filter((x) => x.lab === m.labKey(row.lab) && row.kind === "lab"), c = m.stats.perProject().get(id);
      return `${top(row.kind === "lab" ? "Lab" : "Factory", esc(row.kind === "lab" ? m.labName(row.lab) : row.title), `${esc(row.kind === "lab" ? m.words.labs[row.lab]?.sub || row.title : "")}${c ? ` ${esc(dollars(c.cost))} in ${plural(c.n, "run")} of its own.` : ""}`)}${kids.length ? kids.map((k) => `<div class="r"><a class="id" href="/project/${esc(k.id)}">${esc(k.code)}</a><span>${esc(k.title)}</span><span class="st">${k.state === "done" ? "<b>Finished.</b>" : k.state === "you" ? "<b>Needs you.</b>" : k.state === "run" ? "<b>Running.</b>" : this.stateLine(v, k)}</span><span class="c">${esc(dollars(k.cost))}</span></div>`).join("") : `<p class="mut">No study yet.</p>`}${points(m.words.labs[m.labKey(row.lab)] || {}, (x) => this.see(x))}`;
    }
    const lab = m.ledgerProjects().find((x) => x.kind === "lab" && x.lab === p.lab);
    return `<p class="crumb"><a href="/">Home</a> / ${lab ? `<a href="/project/${esc(lab.id)}">${esc(m.labName(p.lab))}</a>` : esc(m.labName(p.lab))} / ${esc(p.code)}</p><div class="sid"><div><h1>${esc(p.title)}</h1>${p.ask && p.ask !== p.title ? `<p>${esc(p.ask)}</p>` : ""}</div>${pause ? `<div class="act">${pause}</div>` : ""}</div>`;
  }

  sum(label: string, head: string, why: string, more: string, pic: string): string {   // the one large sentence of the page
    return `<section class="sum${pic ? "" : " solo"}"><div><p class="lb">${esc(label)}</p><p class="ans">${esc(head)}</p>${why ? `<p class="why">${esc(why)}</p>` : ""}${more}</div>${pic ? `<figure>${pic}</figure>` : ""}</section>`;
  }
  evid(w?: string): string { const n = LEVEL[w as keyof typeof LEVEL]; return n ? this.strength(w).replace(/ evidence<\/span>$/, "</span>") : "Not rated"; }
  see(id: string): string {   // a related study, by its plain title
    const o = this.main.words.others[id], p = o ? null : this.views().flatMap((v) => v.projects).find((x) => x.id === id);
    return o ? `<a href="/study/${esc(id)}">${esc(o.code || id)}</a> ${esc(o.title || "")}` : p ? `<a href="/project/${esc(id)}">${esc(p.code)}</a> ${esc(p.title)}` : esc(id);
  }

  // what came out, or where it stands, or why it ended
  projectSum(v: View, id: string): string {
    const m = v.m, p = v.projects.find((x) => x.id === id);
    if (!p) return "";
    const w = p.words, has = existsSync(m.reportFile(id)), secs = m.one("SELECT COALESCE(SUM(u.ended-u.started), 0) AS s FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", id).s;
    const work = `${secs >= 86400 ? `${(secs / 86400).toFixed(1)} days` : esc(dur(secs))} of agent work`, breaks = m.one(`SELECT COUNT(*) AS n FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND ${PLANNED}`, id).n, cost: Fact = ["Cost", esc(dollars(p.cost)), `${plural(p.runs, "run")}, ${p.failed - breaks} failed${breaks ? `, ${plural(breaks, "planned pause")}` : ""}`];
    const read = has ? `<a class="btn" href="#report">Read the report</a>` : "", pts = (ok: boolean) => (ok ? points(w, (x) => this.see(x)) : ""), squares = this.squares(m, p);
    const pic = figure(w.figure) + squares + (w.caption ? `<figcaption>${esc(w.caption)}</figcaption>` : squares ? `<figcaption>Each square is one run, filled when the task was solved.</figcaption>` : "");
    if (p.state === "done" && p.belt !== "e") {
      const ok = !!w.answer && w.report === m.reportSha(id), plain = ok || !has ? "" : plainWords(readFileSync(m.reportFile(id), "utf8"));
      return `${ok ? this.sum("Answer", w.answer!, w.why || "", read, pic) : this.sum("Finished", w.answer ? "The report changed since its answer was put in plain words." : "Finished. Its answer is not in plain words yet.", "", (plain ? `<p class="lb from">From the report</p><p>${esc(plain)}</p>` : "") + read, "")}${
        facts([["Evidence", this.evid(ok ? w.evidence : ""), ok ? "Exploratory, not yet confirmed" : ""], ["Re-check", esc((ok && w.check) || "See the report")], ["Finished", p.reported ? longDay(p.reported) : "not known", work], cost])}${pts(ok)}${path(m, p)}`;
    }
    if (p.state === "stop") {
      const e = p.fresh ? w.end : undefined, ev = m.one("SELECT body, created FROM events WHERE project=? AND kind IN ('project_stopped','project_paused') ORDER BY id DESC LIMIT 1", id), b = parse(ev?.body), t = ev?.created || p.last;
      const file = e?.chart, shot = file ? `<p class="lb">${esc(file.title)}</p>${chart(id, file.file, file.text)}` : "";
      const said = !e && b.reason ? `<p class="lb from">What the ledger says</p><p>${esc(b.reason)}</p>` : "";
      return `${this.sum(p.at === 0 && !p.runs ? "Never started" : "Ended early, no answer", e?.head || (p.fresh && w.state) || (p.status === "dropped" ? "This study was dropped." : "This study was stopped."), e?.why || "", (e?.not ? `<p class="why mut">${esc(e.not)}</p>` : "") + said + read, shot)}${
        facts([["Evidence", "None", "No result to rate"], ["Ended by", esc(e?.by || (/^owner/.test(b.writer || "") ? "You" : b.writer ? "The factory" : "not recorded")), esc(e?.how || "")], ["Ended", t ? longDay(t) : "not known", secs ? work : ""], cost])}${pts(p.fresh)}${path(m, p)}`;
    }
    const ok = p.fresh && !!w.answer, now = this.stateLine(v, p), at = STAGES[p.belt][p.at].name;
    const state = p.state === "you" ? "Waits for you" : p.state === "run" ? "Running now" : p.status === "active" ? "Not running" : "Paused";
    const label = ok ? (p.belt === "e" ? "So far" : "Where it stands") : state;
    const head = ok ? w.answer! : squares ? (w.answer ? "Something changed since the last summary. The squares are up to date." : "No summary yet. The squares are up to date.") : p.fresh && w.state ? w.state.replace(/\.?$/, ".") : `${state} at ${stageWord(p.belt, p.at)}.`;
    const next = m.stats.queued().get(id), run = m.running().filter((r) => r.project === id).length;
    return `${this.sum(label, head, ok ? w.why || "" : "", ok || squares ? `<p class="mut then">${now}</p>` : "", pic)}${
      facts([["Now", esc(state), run ? `${plural(run, "agent")} at work` : next ? "The next task is ready" : p.last ? `Last run ${longDay(p.last)}` : "No run yet"], ["Stage", esc(at), p.count ? `${esc(p.count.replace("/", " of "))} runs` : `${p.at + 1} of ${STAGES[p.belt].length}`], ["Work so far", secs ? work.replace(" of agent work", "") : "None", ""], cost])}${pts(ok)}${path(m, p)}`;
  }
  projectNeeds(v: View, id: string): string { return v.cards.some((c) => c.project === id) ? this.needs([v], id) : ""; }

  projectMore(v: View, id: string): string {
    const m = v.m, f = this.fac(m), fold = (key: string, title: string, body: string) => `<details class="fold" data-key="${key}"><summary>${title}</summary>${body}</details>`;
    const runs = m.all("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started DESC LIMIT 400", id), bad = runs.filter((r) => r.outcome === "failed"), total = m.one("SELECT COUNT(*) AS n FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", id).n;
    const tasks = m.all("SELECT * FROM tasks WHERE project=? ORDER BY id DESC", id), open = tasks.filter((t) => !["done", "cancelled"].includes(t.status)), closed = tasks.length - open.length;
    const trow = (t: any) => `<tr><td>${t.id}</td><td>${esc(t.type.replace(/_/g, " "))}</td><td>${esc(t.status)}</td><td class="mut">${esc(firstLine(t.note, 200))}</td><td class="acts">${WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}"${f}>Try again</button>` : ""}${WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}"${f}>Cancel</button>` : ""}</td></tr>`;
    const recs = m.all("SELECT id, kind, stage, run, writer, created FROM records WHERE project=? ORDER BY id DESC LIMIT 80", id), decs = m.all("SELECT * FROM decisions WHERE project=? ORDER BY id DESC LIMIT 60", id);
    const pack = ((m.ledgerProjects().find((x) => x.id === id)?.details || []) as any[]).filter((d) => d.html);
    const table = (head: string[], rows: string[]) => `<div class="wide"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
    const rrow = (r: any) => `<tr><td><a href="/run/${esc(r.id)}">${stamp(r.started)}</a></td><td>${esc(r.role)}</td><td>${r.outcome === "passed" ? "passed" : r.outcome ? `<span class="bad">failed</span>` : "running"}</td><td>${r.outcome === "failed" ? esc(broke(r)) : ""}</td><td class="n">${esc(usd(r.cost_usd))}</td></tr>`;
    const notes = this.openNotes().filter((x) => x.pt.project === id).length, p = v.projects.find((x) => x.id === id), miss = p && p.belt !== "e" && !["done", "stop"].includes(p.state) ? m.ledgerProjects().find((x) => x.id === id)?.gate?.missing || [] : [];
    return [miss.length ? fold("gate", "What it still needs before the next stage", `<ul class="plain">${miss.map((x: string) => `<li>${esc(x)}</li>`).join("")}</ul>`) : "",
      notes ? fold("notes", `${plural(notes, "older note")} about this project`, `<div class="notes">${this.notesBody(id)}</div>`) : "",
      open.length ? fold("open", `${plural(open.length, "task")} ${p && ["done", "stop"].includes(p.state) ? "left over" : "not finished"}`, table(["Task", "What", "State", "Note", ""], open.slice(0, 200).map(trow))) : "",
      bad.length ? fold("failed", `${plural(bad.length, "failed or paused run")}, and why`, table(["When", "Who", "", "Why", "Cost"], bad.slice(0, 100).map(rrow))) : "",
      runs.length ? fold("runs", total > runs.length ? `Latest ${runs.length} of ${num(total)} runs` : `All ${plural(total, "run")}`, table(["When", "Who", "", "Why", "Cost"], runs.map(rrow))) : `<p class="mut">No runs yet.</p>`,
      decs.length ? fold("dec", "Decisions", `<ul class="plain">${decs.map((d) => `<li>${esc(d.verbatim)} <span class="mut">${esc(d.writer)}, ${esc(d.source)}</span></li>`).join("")}</ul>`) : "",
      pack.length ? fold("pack", "Lab notes", pack.map((d, i) => `<details class="pack" data-key="pack-${i}"><summary>${esc(d.summary)}</summary>${d.html}</details>`).join("")) : "",
      recs.length || closed ? fold("rec", "Ledger records", `${closed ? `<p class="mut">${plural(closed, "closed task")}.</p>` : ""}<ul class="plain">${recs.map((r) => `<li>${r.id} ${esc(r.kind.replace(/_/g, " "))} at ${esc(r.stage)} <span class="mut">${esc(r.writer)}${r.run ? `, <a href="/run/${esc(r.run)}">run</a>` : ""}, ${stamp(r.created)}</span></li>`).join("")}</ul>`) : ""].join("");
  }

  project(id: string): string | null {
    const m = this.where(id);
    if (!m) return null;
    const v = this.views().find((x) => x.m === m)!, p = v.projects.find((x) => x.id === id), g = `/frag/project/${esc(id)}`, src = p && existsSync(m.reportFile(id)) ? readFileSync(m.reportFile(id), "utf8") : "";
    return this.page(p ? `${p.code} ${p.title}` : m.one("SELECT title FROM projects WHERE id=?", id).title, `<div data-frag="${g}/head">${this.projectHead(v, id)}</div><div class="single" data-frag="${g}/needs">${this.projectNeeds(v, id)}</div>${p ? `<div data-frag="${g}/sum">${this.projectSum(v, id)}</div>` : ""}${src ? report(m, id, src, p!.words.report === m.reportSha(id) ? p!.words : {}) : ""}<section class="rows"><h2>Behind it</h2><div data-frag="${g}/more">${this.projectMore(v, id)}</div></section>`);
  }

  // ---------- one run ----------
  run(id: string): string | null {
    if (!RUN_ID.test(id)) return null;
    const sql = "SELECT u.*, t.project, t.type, t.stage FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=?", m = this.models.find((x) => x.one(sql, id)), r = m?.one(sql, id);
    if (!m || !r) return null;
    const dir = join(m.cfg.runs, id), read = (f: string, max = 200_000) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8").slice(0, max) : "");
    let blocked = 0;
    const calls = read("canary.log").split("\n").filter(Boolean).slice(0, 300).map((l) => {
      try { const c = JSON.parse(l); if (c.decision === "block") blocked++; return `<li>${esc(c.tool)} ${esc(c.target)}${c.decision === "block" ? ` <span class="bad">blocked</span>` : ""} <span class="mut">${esc(c.why || "")}</span></li>`; }
      catch { return `<li>${esc(l.slice(0, 200))}</li>`; }
    });
    const tooling = parse(r.tooling), out = parse(r.structured), counts = Object.entries(parse(r.tool_calls)).filter(([, n]) => typeof n === "number").sort((a: any, b: any) => b[1] - a[1]);
    const trace = createHash("sha256").update(id).digest("hex").slice(0, 32), lf = m.cfg.langfuseProject ? `<a href="${esc(m.cfg.langfuseBase)}/project/${esc(m.cfg.langfuseProject)}/traces/${trace}">Langfuse trace</a>` : `Langfuse trace id ${trace}`;
    const tries = m.all("SELECT id, outcome FROM runs WHERE task=? ORDER BY started, id", r.task), k = tries.findIndex((t) => t.id === id) + 1;
    const beside = (op: string, d: string) => m.one(`SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND (u.started ${op} ? OR (u.started=? AND u.id ${op} ?)) ORDER BY u.started ${d}, u.id ${d} LIMIT 1`, r.project, r.started, r.started, id)?.id;
    const prev = beside("<", "DESC"), next = beside(">", "ASC"), v = this.views().find((x) => x.m === m)!, p = v.projects.find((x) => x.id === r.project);
    const verdict = typeof out.verdict === "string" ? out.verdict : "", findings = Array.isArray(out.findings) ? out.findings : [], others = Object.fromEntries(Object.entries(out).filter(([key]) => !["handoff", "verdict", "findings"].includes(key)));
    const fold = (key: string, title: string, body: string) => `<details class="fold" data-key="${key}"><summary>${title}</summary>${body}</details>`, role = String(r.role).replace(/_/g, " ");
    return this.page(`Run of ${r.role}`, `<div${r.ended ? "" : " data-live-run"}></div><p class="crumb"><a href="/">Home</a> / <a href="/project/${esc(r.project)}">${esc(p?.code || r.project)}</a> / run</p>
      <div class="top"><div><h1>${esc(role[0]?.toUpperCase() + role.slice(1))}: ${r.outcome === "passed" ? "done" : r.outcome ? "failed" : "running"}</h1><p>${stamp(r.started)}. ${r.ended ? dur(r.ended - r.started) : `<time data-since="${Number(r.started)}">${dur(Date.now() / 1000 - r.started)}</time> so far`}. ${r.cost_usd === null ? (r.ended ? "Cost not known." : "The cost is known when it ends.") : `${esc(usd(r.cost_usd))}.`}${tries.length > 1 ? ` Try ${k} of ${tries.length} for this task.` : ""}</p></div><nav class="act" aria-label="Runs of this project">${prev ? `<a class="btn" href="/run/${esc(prev)}">Earlier run</a>` : ""}${next ? `<a class="btn" href="/run/${esc(next)}">Later run</a>` : ""}</nav></div>
      ${r.outcome && r.outcome !== "passed" ? `<section class="rows tight"><h2>What broke</h2><p class="say">${esc(broke(r))}</p>${r.reason ? fold("why", "The exact message", `<pre>${esc(r.reason)}</pre>`) : ""}</section>` : r.reason ? `<p class="mut">${esc(firstLine(r.reason, 400))}</p>` : ""}
      ${tries.length > 1 ? `<p class="facts">${tries.map((t, i) => (t.id === id ? `<b>Try ${i + 1}</b>` : `<a href="/run/${esc(t.id)}">Try ${i + 1}, ${esc(t.outcome || "running")}</a>`)).join(" ")}</p>` : ""}
      ${out.handoff || verdict || findings.length ? `<section class="rows"><h2>What it reported</h2>${verdict ? `<p class="say">Verdict: ${esc(verdict)}</p>` : ""}${out.handoff ? `<p class="pre">${esc(out.handoff)}</p>` : ""}${findings.length ? `<ol class="findings">${findings.map((x: any) => `<li>${x?.severity ? `<b>${esc(x.severity)}.</b> ` : ""}${esc(x?.issue ?? (typeof x === "string" ? x : JSON.stringify(x)))}${x?.fix ? `<p class="mut">Fix: ${esc(x.fix)}</p>` : ""}</li>`).join("")}</ol>` : ""}</section>` : ""}
      <section class="rows"><h2>Behind it</h2>${Object.keys(others).length ? fold("out", "Other result fields", `<pre>${esc(JSON.stringify(others, null, 2).slice(0, 20000))}</pre>`) : ""}${calls.length ? fold("calls", `${plural(calls.length, "tool call")}${blocked ? `, ${blocked} blocked` : ""}`, `<ul class="plain mono">${calls.join("")}</ul>`) : ""}${fold("raw", "Raw details", `<div class="wide"><table class="kv"><tbody>${[
        ["Run", `${esc(id)}, ${esc(r.type)} at ${esc(r.stage)}, task ${esc(r.task)}`], ["Outcome", `${esc(r.outcome || "running")} ${esc(r.failure_class || "")}`], ["Model", `${esc(r.model || "")}, ${esc(r.turns ?? "?")} turns, ${money(r.cost_usd)}`], ["Tokens", `${esc(r.tokens || "")} ${esc(r.partial_tokens || "")}`], ["Tools", counts.map(([n, c]) => `${esc(n)} ${c}`).join(", ")],
        ["Started, ended (UTC)", `${when(r.started)} to ${when(r.ended)}`], ["Tooling", `claude ${esc(tooling.claude_version)}, tools ${esc((Array.isArray(tooling.tools_allowed) ? tooling.tools_allowed : []).join(", "))}, settings ${esc(tooling.settings_sha)}, guard ${esc(tooling.guard_sha)}`], ["Code and inputs", `code ${esc(r.code_sha)}, prompt ${esc(r.prompt_sha)}, input ${esc(r.input_sha)}, result ${esc(r.result_sha)}`],
        ["Context records", esc(r.context_records)], ["Files", `${esc(r.files_changed)}, base ${esc(r.base_sha)}, commit ${esc(r.commit_sha)}, merged ${esc(r.merged)}`], ["Records written", m.all("SELECT id, kind FROM records WHERE run=?", id).map((x) => `${x.id} ${esc(x.kind)}`).join(", ")], ["Telemetry", lf]].map(([a, b]) => `<tr><th>${a}</th><td>${b}</td></tr>`).join("")}</tbody></table></div>`)}</section>`);
  }

  spec(): string {
    // the spec page as written by the live-spec skill; its own inline script does not run under the CSP
    const file = this.main.cfg.spec;
    if (!existsSync(file)) return this.page("Specification", `<p class="bad">Spec file not found: ${esc(file)}</p>`);
    // no action script on this page, and no meta refresh or other http-equiv tag from the file
    // every meta tag goes (the page needs none): the pattern skips ">" inside quoted attribute values
    const html = readFileSync(file, "utf8").replace(/<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>/gi, "");
    const boot = `<script src="/static/vendor/mermaid.min.js"></script><script src="/static/spec-boot.js"></script><script src="/static/spec-live.js"></script>`;
    return html.includes("</body>") ? html.replace("</body>", `${boot}</body>`) : html + boot;
  }
}

function parse(s: unknown): any {   // an object from a ledger column, or {} when it is missing or broken
  try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; }
}
function bold(s: string): string { const i = s.indexOf(". "), j = i < 0 ? s.length : i + 1; return `<b>${esc(s.slice(0, j))}</b>${esc(s.slice(j))}`; }

// what broke, in plain words; the exact message stays one click away
export function broke(r: { failure_class?: string | null; reason?: string | null }): string {
  const s = String(r.reason || ""), has = (x: RegExp) => x.test(s);
  if (has(/TIME BUDGET/)) return "A planned pause. It saved its work and went on in the next run.";
  if (has(/usage limit|rate limit|429/i)) return "The Claude usage limit was reached. The work itself was not at fault.";
  if (has(/reaped|lease expired|worker gone/i)) return "The program that ran it went away, for example at a restart.";
  if (has(/max_turns/i)) return "It used up its allowed number of steps.";
  if (has(/timeout|timed out/i)) return "It ran out of time.";
  if (has(/max_budget|budget/i) || r.failure_class === "budget") return "It used up its budget.";
  if (has(/structured output missing/i)) return "It ended without handing in its result.";
  if (has(/changed no file/i)) return "It ended without changing anything.";
  if (has(/outside write scope/i)) return "It changed files that it may not touch.";
  if (r.failure_class === "policy") return "It broke a rule of the factory.";
  if (r.failure_class === "infra") return "The machine or the connection failed. The work itself was not at fault.";
  if (r.failure_class === "check") return "Its result did not pass the automatic check.";
  return "It failed. The exact message is below.";
}

const N = (v: unknown) => (Number.isFinite(Number(v)) ? Number(v) : 0);
export function figure(f?: Figure): string {   // a result on one line: where it lies, how sure it is, and what it is compared with
  if (!f || (f.type !== "ci" && f.type !== "step")) return "";
  const W = 440, X = (v: unknown) => Math.round(Math.max(0, Math.min(W, ((N(v) - N(f.min)) / (N(f.max) - N(f.min) || 1)) * W)) * 10) / 10, rx = X(f.ref), anc = rx < 60 ? "start" : rx > 380 ? "end" : "middle";
  const frame = (label: string, body: string) => `<svg viewBox="0 0 ${W} 84" width="100%" role="img" aria-label="${esc(label)}"><path d="M0 40H${W}" stroke="#69747F" stroke-width="2"/><path d="M${rx} 20V58" stroke="#C3CBD3" stroke-width="2" stroke-dasharray="4 3"/><text x="${rx}" y="13" text-anchor="${anc}" font-size="13" fill="#C3CBD3">${esc(f.refLabel)}</text>${body}<text x="0" y="78" font-size="13" fill="#A9B3BD">${esc(f.left)}</text><text x="${W}" y="78" text-anchor="end" font-size="13" fill="#A9B3BD">${esc(f.right)}</text></svg>`;
  if (f.type === "step") {
    const a = X(f.from), b = X(f.to), t = (x: number, s: string) => `<rect x="${x - 1.5}" y="28" width="3" height="24" fill="#E8ECEF"/><text x="${x}" y="22" text-anchor="middle" font-size="13" fill="#E8ECEF">${esc(s)}</text>`;
    return frame(`${f.fromLabel}: ${N(f.from)}. ${f.toLabel}: ${N(f.to)}. ${f.refLabel} is at ${N(f.ref)}.`, `<path d="M${a} 40H${b - 9}" stroke="#8CCFE3" stroke-width="2"/><path d="M${b - 10} 34l9 6-9 6z" fill="#8CCFE3"/>${t(a, f.fromLabel)}${t(b, f.toLabel)}`);
  }
  let a = X(f.lo), b = X(f.hi);
  if (b - a < 6) [a, b] = [(a + b) / 2 - 3, (a + b) / 2 + 3];
  return frame(`From ${N(f.lo)} to ${N(f.hi)}. ${f.refLabel} is at ${N(f.ref)}.`, `<rect x="${a}" y="34" width="${Math.round((b - a) * 10) / 10}" height="12" fill="#8CCFE3"/>${f.pt === undefined ? "" : `<rect x="${X(f.pt) - 1.5}" y="28" width="3" height="24" fill="#E8ECEF"/>`}`);
}
