// The pages: Home, Studies, Results, one page for each project, report and run, and the older notes.
// They read one or more factories (each a Model); an id tells which one, because project and run ids are unique.
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { brief, steps } from "./brief.ts";
export { broke } from "./broke.ts";
import { broke } from "./broke.ts";
import { check, explain, type Case, figureText, PLAIN, secondLook, group, kindOf, type Fold, type Group } from "./decide.ts";
import { door, studyCard } from "./details.ts";
export { figure } from "./figure.ts";
import { figure, squares, strength } from "./figure.ts";
import { frame, type View1 } from "./frame.ts";
import { front, type Front } from "./front.ts";
import { dot, sinceThen } from "./home.ts";
import { count, dollars, dur, esc, layout, LOGO, longDay, money, num, plural, span, stamp, usd, when } from "./html.ts";
import { Model, opening, replacedBy, STAGES, stageWord, successors, type Card, type Kind, type Proj } from "./model.ts";
import { ago, alive, atWork, failures, lastRuns, runTable, sinceAccepted, spent, verdictOf, workOf, type Seen } from "./now.ts";
import { pace, type Pace } from "./pace.ts";
import { level, levelSide, LEVELS, list, resultSide, results, shelf } from "./results.ts";
import { outsideRow, questionOf, REVIEWED, rows, said, unanswered, lastTests, type Row } from "./rows.ts";
import { dayStart, ENDED, firstLine, PAUSED, sumCost } from "./stats.ts";
import { about, brief1, context, doc, docBody, endOf } from "./story.ts";
import { atIdeas, studies } from "./studies.ts";
import { allFacts, projectFacts, labFacts, strip, top, type More } from "./facts.ts";
import { chart, facts, points, report, type Fact } from "./study.ts";
import * as W from "./way.ts";
import { langfuse } from "./config.ts";
import { average, book, bought, PERIODS, since, type Paid } from "./money.ts";
import { homeMoney, labMoney, moneyPage, projectMoney } from "./moneypage.ts";
import { choice, keep, MOST, pick, place, preview, VIEWS } from "./catalog.ts";
import { KINDS } from "./carries.ts";
import { questions } from "./questions.ts";
import { HOW, KEY, SOURCE, size, twice, plan, planOf, ranked, sheets, stateWord, TEAM, teamName, type Plan } from "./lab.ts";
import { levelOf, riskLine, sign, why } from "./risk.ts";
import { DOCS, teamPage, type LabLink, type Plug } from "./teampage.ts";
import { profileOf } from "./profile.ts";
import { blocks, turns, type Lab } from "./belts.ts";
import { asks, labTeams, newest, numbers, runs, teams } from "./teams.ts";
import { drawState, groupsOf, veil } from "./state.ts";
import * as S from "./several.ts";
import * as I from "./interviews.ts";
import { labPane, labRow, paneHead, WORK } from "./pane.ts";
import { shortNames, tone, type State, type Study } from "../views/kit.ts";

const RUN_ID = /^[ri][0-9]{14}-[0-9a-f]{6}$/;
export const WEB_TASK = { requeue: ["failed", "quarantine"], cancel: ["queued", "ready", "hold"] };   // owner_actions.py task()
// the stages of the software lab as the factory names them, in the order of STAGES.s
const SOFT = ["0-requirements", "1-design", "2-tests", "3-build", "4-verify", "5-release"];
const STATIC = join(dirname(fileURLToPath(import.meta.url)), "..", "static");
const TASK_WORD: Record<string, string> = { trial: "test run", design_review: "design review", meta_audit: "self-check" };

const KIDS = ["you", "run", "pause", "done", "stop"];
type View = { m: Model; cards: Card[]; asks: Group[]; projects: Proj[]; pace: Map<string, Pace> };

const TELL = { yes: "shown", room: "only when there is room", no: "not shown" };
const TELL_KEY = `<p class="key"><span class="t-yes"><i></i> shown</span><span class="t-room"><i></i> only when there is room</span><span class="t-no"><i></i> missing</span></p>`;
export class Pages {
  models: Model[];
  constructor(models: Model[]) { this.models = models; for (const m of models) if (m instanceof Model) m.partOf = (lab) => S.partOf(this.models, m, lab); }
  get main(): Model { return this.models[0]; }

  page(title: string, body: string, active = ""): string { return layout(title, body, active, this.bar(), false, Math.max(...this.models.map((m) => m.lastRead))); }
  views(): View[] { const vs = this.models.map((m) => { const cards = m.cards(), projects = m.projects(cards), asks = group(m, cards), at = pace(m, projects, cards); for (const g of asks) { const f = at.get(g.main.project); if (f && g.since) f.since = g.since; } return { m, cards, asks, projects, pace: at };   // a project waits since its main question, not since an older one
    }), others = this.main.words.others || {}; successors(vs.flatMap((v) => v.projects), Object.entries(others).flatMap(([id, w]) => [id, String(w?.code || id)])); return vs; }
  // what the visualizations in cp/views draw, and what the questions and the right side need
  state(vs = this.views(), rs = this.rows(vs), d = this.front(vs, rs)): State { return drawState(vs, d, rs); }
  front(vs = this.views(), rs = this.rows(vs)): Front { return front(vs.map((v) => ({ m: v.m, projects: v.projects, asks: v.asks, since: (p) => v.pace.get(p.id)?.since || 0, ask: (c) => this.askOf(v, c) })), rs); }
  where(project: string): Model | null { return this.models.find((m) => m.one("SELECT 1 FROM projects WHERE id=?", project)) || null; }
  fac(m: Model): string { return (m.cfg.autostart ? " data-auto" : S.isSeveral(m) ? ` data-then="The next pass of factory-project acts on it."` : "") + (this.models.length > 1 ? ` data-factory="${esc(m.cfg.name)}"` : ""); }
  facName(m: Model): string { return this.models.length < 2 ? "the factory" : S.isSeveral(m) ? "the projects" : `the ${String(m.views.overview?.pack || m.cfg.name)} factory`; }
  // ---------- projects with a plan of one or more teams (several.ts) ----------
  several(): S.Project[] { return S.projectsOf(this.models); }
  look(vs: View[]): S.Look {
    const asks = new Set(vs.flatMap((v) => v.asks.map((g) => g.main.project))), runs = new Set(this.models.flatMap((m) => m.running().map((r) => r.project))), labs = new Map(this.models.flatMap((m) => m.ledgerProjects().filter((p) => p.kind === "lab").map((p) => [p.lab, p.id])));
    const has = (set: Set<string>) => (id: string) => set.has(id) || set.has(labs.get(id) || "");
    const job = (id: string): S.Job | null => { const v = vs.find((x) => x.projects.some((p) => p.id === id)), p = v?.projects.find((x) => x.id === id); if (!v || !p) return null;
      const rs = v.m.all("SELECT u.started, u.ended FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", id), ss = steps(v.m, p), now = Date.now() / 1000;
      return { stages: ss.map((s) => s.at), at: p.state === "done" ? "" : ss.find((s) => s.at === "now")?.name || "", runs: rs.length, back: ss.reduce((a, s) => a + s.back, 0), time: rs.reduce((a, r) => a + Math.max(0, (Number(r.ended) || now) - Number(r.started)), 0) }; };
    const ask = (id: string) => { for (const v of vs) for (const g of v.asks) if (g.main.project === id) return { short: this.askOf(v, g.main), since: g.since }; return null; };
    return { job, ask, asks: has(asks), runs: has(runs), href: (id) => (labs.has(id) || this.models.some((m) => m.ledgerProjects().some((p) => p.id === id)) ? `/project/${labs.get(id) || id}` : "") };
  }
  owner(id: string): S.Project | null { return S.owners(this.models).get(id) || null; }
  place(vs: View[], p: S.Project): S.Place { return S.placeOf(p, vs.flatMap((v) => v.projects)); }
  asked(vs: View[], p: S.Project, page = true): string {   // every open question of the project, of its labs and of its jobs
    const look = this.look(vs), own = vs.find((v) => v.m === p.m)!, ids = new Set(S.inside(p)), parts = ([] as [string, string][]).concat([["About the whole project", own.asks.filter((g) => g.main.project === p.id).map((g) => this.ask(own, g, page)).join("")]], p.turns.map((t): [string, string] => [`From the ${S.teamWord(t.team)} team`, vs.filter((v) => v.m.views.overview?.pack === t.team).flatMap((v) => v.asks.filter((g) => ids.has(g.main.project) && (t.jobs.some((j) => j.id === g.main.project) || v.m.ledgerProjects().some((l) => l.id === g.main.project && l.lab === t.lab))).map((g) => this.ask(v, g, page))).join("") + S.unread(p, look).filter((q) => q.project === t.lab || t.jobs.some((j) => j.id === q.project)).map((q) => S.byHand(q, p)).join("")])).filter(([, h]) => h);
    return parts.map(([t, h]) => (parts.length > 1 ? `<p class="lb">${esc(t)}</p>${h}` : h)).join("");   // one group needs no name
  }
  jobLine(vs: View[], p: S.Project): string {   // one team: the way to its job, and what its lab has spent before the job began, so that the sums on the page can be followed
    const q = this.place(vs, p), before = q.job ? S.spentBy(p) - q.job.cost.known : 0; if (p.teams.length > 1 || !q.job) return "";
    return `<p class="mut"><a href="/project/${esc(q.job.id)}">Open the job of the ${esc(S.teamWord(q.team))} team</a>, with the rounds of each stage.${before >= 0.005 ? ` Before it began, the lab read the goal for ${dollars(before)}.` : ""}</p>`;
  }
  severalPart(id: string, part: string, vs = this.views()): string | null {
    const p = this.several().find((x) => x.id === id); if (!p) return null;
    const look = this.look(vs), f: Record<string, () => string> = {
      head: () => `<header class="phead"><div><p class="crumb"><a href="/">Overview</a> / <a href="/studies">Projects</a> / ${esc(p.code)}</p><h1>${esc(p.title)}</h1><p class="stand">${S.stand(p, look, this.place(vs, p), this.front(vs).live.find((x) => x.id === p.id && x.need)?.since)}</p>${this.jobLine(vs, p)}${S.mark(S.legsOf(p))}</div></header>`,
      now: () => { const q = this.place(vs, p), v = vs.find((x) => x.m === q.m); if (p.teams.length === 1 && v && q.job) return `<div class="now-job">${this.jobWay(vs, v, q.job)}</div>`;   // one team: its stages are the way of the project
        return `<section class="wayp" id="now" aria-label="The way of the project">${S.path(p, look)}</section>`; },
      needs: () => { const h = this.asked(vs, p); return h ? `<section class="askc" id="needs"><h2 class="vh">Needs you</h2>${h}</section>` : ""; },
      results: () => S.results(p, look), costs: () => S.costs(p),
      more: () => { const ds = p.m.all("SELECT * FROM decisions WHERE project=? ORDER BY id DESC LIMIT 60", id), rs = p.m.all("SELECT id, kind, writer, created FROM records WHERE project=? ORDER BY id DESC LIMIT 80", id), W: Record<string, string> = { mission: "goal and limit", mission_step: "turn of a team", interaction_point: "question" }, fold = (k: string, t: string, b: string) => `<details class="fold" data-key="${k}"><summary>${t}</summary>${b}</details>`;
        return `${ds.length ? fold("dec", "Your decisions", `<ul class="plain">${ds.map((d) => `<li>${esc(d.verbatim)} <span class="mut">${esc(d.writer)}, ${stamp(d.created)}</span></li>`).join("")}</ul>`) : ""}${fold("ids", "Names of the jobs in the records", `<ul class="plain">${p.turns.map((t) => `<li>${esc(S.teamWord(t.team))}${t.round > 1 ? `, round ${t.round}` : ""}: lab <code>${esc(t.lab)}</code>${t.jobs.map((j) => `, job <code>${esc(j.id)}</code>`).join("")}</li>`).join("")}</ul>`)}${fold("rec", "Everything on record", `<ul class="plain">${rs.map((r) => `<li>${r.id} ${esc(W[r.kind] || r.kind.replace(/_/g, " "))} <span class="mut">${esc(r.writer)}, ${stamp(r.created)}</span></li>`).join("")}</ul>`)}${p.status === "active" ? fold("stop", "Stop this project", `<p>It cannot be paused, and a stopped project does not start again. All files and records stay. In a terminal:</p><code class="cmd" tabindex="0">factory-project project ${esc(id)} stop --reason "..." --writer owner:cli</code>`) : ""}`; } };
    return Object.hasOwn(f, part) ? f[part]() : null;
  }
  severalPage(id: string): string | null {
    const p = this.several().find((x) => x.id === id); if (!p) return null; const vs = this.views(), box = (part: string) => `<div data-frag="/frag/project/${esc(id)}/${part}">${this.severalPart(id, part, vs)}</div>`, asks = this.asked(vs, p);
    return this.page(p.title, `<div class="projp ${asks ? "waits1" : "calm1"}" data-at="">${box("head")}<div data-frag="/frag/alarm">${this.alarm(vs)}</div>${box("now")}<div class="askrow">${box("needs")}<section class="abt" id="goal"><h2>Goal</h2>${docBody("goal.md", p.goal)}</section></div>${box("results")}${box("costs")}<section class="band"><h2>Records</h2>${box("more")}</section></div><script src="/static/way.js"></script>`, "/studies");
  }

  fragment(name: string, chosen = "", favourites = ""): string | null {
    const f: Record<string, () => string> = { status: () => this.bar(), alarm: () => this.alarm(this.views()), notes: () => this.notesBody(), start: () => this.start(this.views()), since: () => this.sinceBody(this.views()),
      bystate: () => this.studyList("state"), bylab: () => this.studyList("lab"), shelf: () => this.grades(), list: () => list(this.rows()), questions: () => questions(this.front()), ...this.parts(), views: () => this.shelfOfViews(chosen, favourites) };
    return Object.hasOwn(f, name) ? f[name]() : null;
  }
  // the rows for a list of projects: a project with a plan stands there once, in place of its jobs
  listRows(vs: View[], rs: Row[]): Row[] {
    const own = S.owners(this.models), look = this.look(vs), n = (r: Row | undefined, k: "last" | "finished" | "started") => r?.[k] || 0;
    return [...rs.filter((r) => !own.has(r.id)), ...this.several().map((p): Row => { const q = this.place(vs, p), r = rs.find((x) => x.id === q.job?.id), state = S.stateOf(p, look), spent = S.spentBy(p), ps = S.jobsOf(p).map((id) => rs.find((x) => x.id === id));
      return { ...(r || outsideRow(p.id, {})), id: p.id, href: `/project/${p.id}`, code: p.code, title: p.title, question: p.title, topic: opening(p.title, 24), lab: q.name, labKey: q.lab, kind: q.kind, outside: false, state, stage: q.stages[q.at].name, at: q.at, of: q.stages.length - 1, count: "", cost: { known: spent, unknown: 0, open: 0, n: p.turns.length }, costText: usd(spent), last: Math.max(0, ...ps.map((x) => n(x, "last"))), finished: state === "done" ? n(r, "finished") : 0, outcome: state === "done" ? r?.outcome || "" : "", replacedBy: "", paused: "" }; })];
  }
  purpose(name: string): string { for (const m of this.models) for (const [k, w] of Object.entries(m.words.labs)) if (m.labName(k) === name && w.sub) return w.sub; return ""; }
  // what the lab itself has cost, beside its projects. A lab that was made for a project has no money of its own: the project has it
  ownCost(name: string): number { return this.models.reduce((a, m) => a + m.ledgerProjects().filter((p) => p.kind === "lab" && m.labName(p.lab) === name).reduce((b, p) => b + (m.partOf(p.lab) ? 0 : m.stats.perProject().get(p.id)?.cost.known || 0), 0), 0); }
  // what only the ledger knows about a project in the picture (facts.ts)
  moreOf(vs: View[], rs: Row[]): (x: Study) => More {
    const row = new Map(rs.map((r) => [r.id, r])), at = new Map(vs.flatMap((v) => v.projects.map((p) => [p.id, { v, p }] as const))), plans = new Map(this.several().map((p) => [p.id, p]));
    return (x) => { const big = plans.get(x.id), r = row.get(x.id), one = at.get(x.id);
      if (big) return { stage: S.stageSay(this.place(vs, big)).replace(", stage ", ", "), cost: S.spentOf(big), title: big.title, why: x.state === "ended" ? endOf(big.m, big.id)?.why : "" };
      if (!r) return {}; const full = x.answer || r.state === "done" ? r.answer : "";
      if (!one) return { answer: full, cost: r.costText, day: r.dateText, title: r.question };
      return { answer: full, title: r.question, why: x.state === "ended" ? r.why || endOf(one.v.m, x.id)?.why : "", ...(x.cost === null ? {} : { cost: dollars(one.p.cost) }), ...(one.p.state === "done" && (one.p.passed ?? STAGES[one.p.belt].length) < STAGES[one.p.belt].length ? { stage: "All runs are done, no export yet" } : {}) }; };
  }
  facts(vs: View[], rs: Row[], s: State, shown = ""): string { return strip(allFacts(s, { more: this.moreOf(vs, rs), slug: (name) => this.slugOf(name), own: (name) => this.ownCost(name), purpose: (name) => this.purpose(name) }), shown); }
  factsOf(id: string, vs: View[], rs: Row[], s: State): string {   // for the display area
    for (const l of s.labs) for (const x of l.studies) if (x.id === id) return top(projectFacts(x, l, s, "", this.moreOf(vs, rs)(x))); const x = s.outside.find((q) => q.id === id); return x ? top(projectFacts(x, null, s, "", this.moreOf(vs, rs)(x))) : "";
  }
  // the parts of Home beside the drawing
  parts(vs?: View[], rs?: Row[], d?: Front): Record<string, () => string> {
    const get = () => { vs ||= this.views(); rs ||= this.rows(vs); d ||= this.front(vs, rs); return { rs, d, s: this.state(vs, rs, d) }; };
    return { facts: () => { const x = get(); return this.facts(vs!, x.rs, x.s); }, nums: () => numbers(get().s, get().d.live.filter((x) => x.need).length), asks: () => { const x = get(); return asks(x.d, x.s); }, runs: () => { const x = get(); return runs(x.d, x.s, (id) => { const p = this.several().find((q) => q.id === id), ids = p ? [...new Set([...S.jobsOf(p), ...[...S.owners(this.models)].filter(([, q]) => q.id === p.id).map(([k]) => k)])] : [id]; return vs!.flatMap((v) => ids.flatMap((k) => workOf(v.m, k))); }); }, teams: () => { const x = get(); return labTeams(x.s, (name) => this.purpose(name), (name) => this.labByName(name), (name) => this.ownCost(name)); }, newest: () => newest(get().rs), spend: () => { get(); return homeMoney(book(vs!), Date.now() / 1000); } };
  }
  // one visualization with the state of now
  drawn(id: string, vs = this.views(), rs = this.rows(vs), d = this.front(vs, rs)): string | null {
    if (!Object.hasOwn(VIEWS, id) || !VIEWS[id].draw) return null; const live = new Map(d.live.map((s) => [s.id, s])), code = new Map(rs.map((r) => [r.id, r.code]));
    return place(VIEWS[id], this.state(vs, rs, d), (x) => live.get(x)?.href || rs.find((r) => r.id === x)?.href || `/project/${x}`, (x) => live.get(x)?.key || code.get(x) || x, (name) => this.slugOf(name)) || `<p class="left-out">${esc(VIEWS[id].name)} is left out: it stopped with an error. These are the questions.</p>${questions(d)}`;
  }
  // the picture to keep shows codes and names of labs and stages, never a topic, a question or an answer
  picture(dark = false, view = ""): string {
    const id = pick(view); if (!id) return "";
    const font = readFileSync(join(STATIC, "fonts/bricolage-grotesque-wght.woff2")).toString("base64"), css = ["tokens.css", "draw.css"].map((f) => readFileSync(join(STATIC, f), "utf8")).join("").replace("url(/static/fonts/bricolage-grotesque-wght.woff2)", `url(data:font/woff2;base64,${font})`);
    return keep(VIEWS[id], veil(this.state()), css, dark);
  }
  // the right side: one study with its question, or what it found out, or one shelf of the results
  // with its head: what kind of thing it is, its name, and the colour of its lab
  side(id: string, vs = this.views()): string | null {
    if (id.startsWith("lab:")) return this.labSide(id.slice(4), vs);
    const big = this.owner(id); if (big) id = big.id;   // a job or a lab of a project: the project is shown
    const body = this.sideBody(id, vs); if (body === null) return null;
    if (!id || id.startsWith("level:")) return `${paneHead({ kind: id ? "Results" : "Nothing is chosen", name: id ? LEVELS.find((l) => l.key === id.slice(6))?.head || "" : "Click a lab or a project to see it here", tone: "", sign: "" })}${body}`;
    const v = vs.find((x) => x.projects.some((p) => p.id === id)), p = v?.projects.find((x) => x.id === id), rs = this.rows(vs), f = this.front(vs, rs), r = rs.find((x) => x.id === id), fact = this.factsOf(id, vs, rs, this.state(vs, rs, f)), q = big && this.place(vs, big), d = big && f.live.find((x) => x.id === big.id && x.need), g0 = vs.flatMap((x) => x.asks).find((g) => g.main.project === id), open = !!g0 || !!d, first = open ? "Most urgent question" : "";
    if (big && q) return `${paneHead({ kind: open ? "Question" : "Project", more: esc(q.name), name: `${big.code} ${big.title}`, tone: this.labTone(vs, q.name), sign: q.kind, first })}${fact}${body}`;
    if (!p) return `${paneHead({ kind: open ? "Question" : "Study", more: esc(r?.lab || ""), name: r ? `${r.code} ${r.topic || r.title}` : "The factory", tone: "", sign: "", first })}${fact}${body}`;
    const lab = v!.m.labName(p.lab); return `${paneHead({ kind: open ? "Question" : WORK[p.belt], more: esc(lab), name: `${p.code} ${r?.topic || p.title}`, tone: this.labTone(vs, lab), sign: p.belt, first })}${fact}${body}`;
  }
  // how the address names a lab: as its page does
  slugOf(name: string): string { return decodeURIComponent(this.labByName(name).replace(/^\/lab\//, "").replace(/\?in=.*$/, "")); }
  labSide(slug: string, vs = this.views()): string | null {
    const rs = this.rows(vs), d = this.front(vs, rs), s = this.state(vs, rs, d), ls = s.labs.filter((l) => this.slugOf(l.name) === slug); if (!slug || !ls.length) return null;
    const name = ls[0].name, xs = ls.flatMap((l) => l.studies).map((x) => (x.teams ? { ...x, cost: x.teams.find((l) => l.state === "now")?.cost ?? x.teams[x.teams.length - 1].cost } : x)), ids = new Set(xs.map((x) => x.id)), mine = d.live.filter((x) => ids.has(x.id) || x.lab === name), row = new Map(rs.map((r) => [r.id, r])), at = (id: string) => { const v = vs.find((x) => x.projects.some((p) => p.id === id)); return v ? { v, p: v.projects.find((p) => p.id === id)! } : null; };
    const own = this.ownCost(name), purpose = this.purpose(name), cost = xs.reduce((a, x) => a + (x.cost || 0), own), all = this.models.reduce((a, m) => a + [...m.stats.perProject().values()].reduce((b, x) => b + x.cost.known, 0), 0), topic = (x: (typeof mine)[number]) => x.short || x.title;
    return labPane({ name, purpose, kinds: [...new Set(ls.map((l) => l.key.split("/").pop()![0] as Kind).filter((k) => WORK[k]))], tone: tone(s.labs, name), href: this.labByName(name), studies: xs, busy: ls.some((l) => l.busy), facts: top(labFacts(teams(s).find((t) => t.name === name)!, slug, s, own, purpose)), own, share: all > 0 ? Math.round((cost / all) * 100) : null,
      asks: mine.filter((x) => x.need).map((x) => ({ id: x.id, href: x.href, key: x.key, code: x.code, topic: topic(x), ask: x.ask, since: x.since ? span(s.now - x.since) : "" })), works: mine.filter((x) => !x.need).map((x) => { const big = this.owner(x.id), q = at((big && this.place(vs, big).job?.id) || x.id); return { id: x.id, href: x.href, code: x.code, topic: topic(x), now: q ? atWork(q.v.m, q.p) : "" }; }) }, (x) => row.get(x.id)?.href || `/project/${x.id}`);
  }
  sideBody(id: string, vs = this.views()): string | null {
    if (!id) return this.quiet(vs);
    if (id.startsWith("level:")) return levelSide(this.rows(vs), id.slice(6));
    const big = this.owner(id); if (big) { const q = this.place(vs, big), v = vs.find((x) => x.m === q.m), now = q.job?.state === "run" && v ? atWork(v.m, q.job) : ""; return S.card(big, this.look(vs), this.asked(vs, big, false), q) + now; }
    const v = vs.find((x) => x.projects.some((p) => p.id === id)), p = v?.projects.find((x) => x.id === id);
    if (!v || !p) {   // a study from outside, or a lab or the factory itself that asks
      const w = vs.find((x) => x.asks.some((g) => g.main.project === id)), r = this.rows(vs).find((x) => x.id === id);
      return r ? resultSide(r) : w ? `${this.needs(w, id)}${door(`/project/${id}`)}` : null;
    }
    const f = v.pace.get(id), g = v.asks.find((x) => x.main.project === id), r = this.rows(vs).find((x) => x.id === id)!, off = this.putOff(v, p), back = off && `<p class="gap">${off}</p>`;
    if (level(r)) return resultSide(r) + back;
    const body = studyCard(p, brief(v.m, p, f, this.stateLine(v, p)), g ? this.ask(v, g) : "", p.state === "run" ? atWork(v.m, p) : "") + back;
    if (g) return body;
    const next = this.front(vs).live.find((s) => s.need); return next ? `${body}<p><a class="btn next" href="${esc(next.href)}" data-study="${esc(next.id)}" data-code="${esc(next.key)}" data-next>Next question, ${esc(next.code)}</a></p>` : body;
  }
  quiet(vs: View[]): string {
    if (vs.some((v) => v.m.viewError)) return `<p class="k"><span>The state is not known</span></p><h2 class="ttl">Nobody can say what needs you</h2><p>${vs.some((v) => v.m.viewError && v.m.lastGood) ? "Nothing needed you when the factory was last read." : "The factory could not be read yet."}</p>`;
    const ideas = atIdeas(this.front(vs)); if (ideas) return `<p class="k run"><b>At work</b></p><h2 class="ttl">Nothing needs you</h2>${ideas}`;
    const off = vs.length > 0 && vs.every((v) => v.m.stopped()); return `<p class="k"><span>${off ? "The factory is stopped" : "Nothing runs"}</span></p><h2 class="ttl">Nothing needs you</h2><p>${off ? "You can allow new runs again at the top of the page." : `<a href="/studies#ready">See what would start</a>`}</p>`; }
  // the id behind a code or an id in the address
  find(code: string, rs: Row[], d: Front): string { return code && (this.owner(code)?.id || this.several().find((p) => p.code === code)?.id || rs.find((r) => r.code === code || r.id === code)?.id || d.live.find((s) => s.key === code)?.id || (LEVELS.some((l) => l.key === code) ? `level:${code}` : "")) || ""; }

  // on every page: who needs you, what runs, how old the newest event is, the theme, and the stop. The stop needs no reason and asks nothing back.
  bar(vs = this.views()): string {
    const stopped = this.models.filter((m) => m.stopped()), both = this.models.length > 1, ready = this.models.reduce((a, m) => a + (m.viewError ? 0 : m.ready().reduce((b, r) => b + r.n, 0)), 0);
    const stop = `<details class="stop" data-key="stop"><summary>Stop the factory</summary><div class="stopbox"><p><b>Stops ${both ? (this.models.length > 2 ? "everything on this page" : "both factories") : "the factory"} at once.</b></p><ul><li>No new run starts.${ready ? ` ${plural(ready, "task is", "tasks are")} ready to run and will wait.` : ""}</li><li>An agent at work can use no more tools, so it ends without finishing.</li><li>A script or test run already under way still runs to its end.</li><li>The result of a run that ends after the stop is not used. Most such work is queued again.</li></ul>
      <p>Nothing is deleted. You can allow new runs again at any time.</p><label>Why? You can leave it empty.<input class="note" data-key="stop-why" maxlength="500"></label><button class="go" data-action="stop">Stop now</button></div></details>`;
    const today = sumCost(this.models.flatMap((m) => m.stats.runsSince(dayStart(Date.now() / 1000))));
    const own = S.owners(this.models), one = (id: string) => own.get(id)?.id || id, asks = new Set(vs.flatMap((v) => v.asks.map((g) => one(g.main.project)))), runs = new Set([...vs.flatMap((v) => v.projects.filter((p) => p.state === "run").map((p) => one(p.id))), ...this.models.flatMap((m) => m.running().flatMap((r) => own.get(r.project)?.id || []))].filter((id) => !asks.has(id)));   // a project counts once, as on the overview
    return `${alive(this.models, asks.size, runs.size)}<a class="today" href="/studies#since">${today.n ? `${esc(spent(today))} today` : "No runs today"}</a><button type="button" class="ln theme" data-theme-switch><span class="vh">Switch to the </span><span class="to-dark">Dark</span><span class="to-light">Light</span><span class="vh"> theme</span></button>${
      stopped.some((m) => !m.viewError) ? `<button class="go" data-action="resume">Allow new runs again</button>` : ""}${stopped.length < this.models.length ? stop : ""}`;
  }

  // ---------- home ----------
  alarm(vs: View[]): string {   // a factory that cannot be read, and labs that work without a study
    const bad = vs.filter((v) => v.m.viewError), name = (v: View) => (this.models.length > 1 ? this.facName(v.m)[0].toUpperCase() + this.facName(v.m).slice(1) : "The factory");
    return bad.map((v) => `<div class="alarm" role="alert"><p><b>The state of ${esc(name(v)[0].toLowerCase() + name(v).slice(1))} is not known.</b> ${v.m.lastGood ? `It cannot be read now. What stands here is its last known state, from ${stamp(v.m.lastGood)}.` : "It could not be read since this page was started, so nothing about it can be shown."} You can answer again when it can be read.</p><details data-key="alarm-${esc(v.m.cfg.name)}"><summary>The exact message</summary><p class="pre">${esc(v.m.viewError)}</p></details></div>`).join("");
  }
  // while the factory cannot be read, a button would act on an old state: its words stay, the button goes. Only the stop always works.
  mute(m: Model, h: string): string { return m.viewError ? h.replace(/<button\b[^>]*\bdata-action="(?!stop")[^>]*>([^]*?)<\/button>/g, '<b class="was">$1</b>') : h; }
  explained(v: View, p: Proj | undefined, c: Card): Case {   // the words of a question. A project of several teams names its jobs in words
    const e = explain(v.m, p, c), big = S.isSeveral(v.m) ? this.several().find((x) => x.id === c.project) : null, t = (x: string) => S.named(big!, x);
    return big ? { ...e, title: t(e.title), lead: e.lead.map(t), effect: Object.fromEntries(Object.entries(e.effect).map(([k, x]) => [k, t(x)])), reason: t(e.reason), nothing: t(e.nothing), hint: t(e.hint) } : e;
  }
  askOf(v: View, c: Card): string {   // the question itself, in one line
    const p = v.projects.find((x) => x.id === c.project), n = c.design ? Math.min(50, c.design.trials - c.design.done) : 0;
    return c.words?.title || (c.design ? (c.design.done ? `Run the next ${plural(n, "run")} of ${p?.code || c.project}?` : `Start the main study of ${p?.code || c.project}?`) : this.explained(v, p, c).title);
  }

  // what would run, and what it would cost, before anything starts
  start(vs: View[]): string {
    const parts = vs.filter((v) => !v.m.viewError && !v.m.stopped()).map((v) => ({ v, ready: v.m.ready(), out: v.m.all("SELECT id FROM projects WHERE kind='meta' AND status='paused'") })).filter((x) => x.ready.length || x.out.length);
    const total = parts.reduce((a, x) => a + x.ready.reduce((b, r) => b + r.n, 0), 0);
    if (!parts.length) return `<p class="mut">${vs.length && vs.every((v) => v.m.stopped()) ? "The factory is stopped." : vs.some((v) => v.m.viewError) ? "Not known: the factory cannot be read." : "Nothing is ready to run."}</p>`;
    const name = (v: View, id: string) => { const p = v.projects.find((x) => x.id === id), l = v.m.ledgerProjects().find((x) => x.id === id); return p ? `${p.code}, ${p.title}` : l?.kind === "meta" ? "Self-checks of the factory" : l?.lab ? v.m.labName(v.m.labKey(l.lab)) : id; };
    const word = (r: any) => plural(r.n, TASK_WORD[r.type] || r.type.replace(/_/g, " ") + " task");
    return `<details class="start" data-key="start"><summary>${total ? `${plural(total, "task is", "tasks are")} ready to run. See what would start` : "Nothing is ready to run"}</summary>${parts.map(({ v, ready, out }) => {
      const ids = [...new Set(ready.map((r) => r.project))], known = ready.reduce((a, r) => a + (r.known ? r.usd! : 0), 0), blind = ready.some((r) => !r.known);
      return `<div class="starts">${this.models.length > 1 ? `<h3>${esc(this.facName(v.m)[0].toUpperCase() + this.facName(v.m).slice(1))}</h3>` : ""}${ids.map((id) => { const rs = ready.filter((r) => r.project === id), usdSum = rs.every((r) => r.known) ? `about ${dollars(rs.reduce((a, r) => a + r.usd!, 0))}` : "cost not known";
        return `<div class="r3"><span>${esc(name(v, id))}</span><span class="mut">${esc(rs.map(word).join(", "))}, ${usdSum}</span><button data-action="pause" data-project="${esc(id)}" data-reason="left out of this start"${this.fac(v.m)}>Leave out</button></div>`; }).join("")}${
        out.map((p) => `<div class="r3"><span>${esc(name(v, p.id))}</span><span class="mut">left out</span><button data-action="unpause" data-project="${esc(p.id)}"${this.fac(v.m)}>Take in again</button></div>`).join("")}${
        ready.length ? `<p><button class="go" data-action="pilot"${this.fac(v.m)} data-confirm="Start ${esc(this.facName(v.m))} now? It runs AI agents and costs money.">Start ${esc(this.facName(v.m))}</button> <span class="mut">${known || !blind ? `About ${dollars(known)}${blind ? " plus the part with no known cost" : ""}, guessed from past runs. ` : ""}These tasks can queue more work. It runs until nothing is left or you stop it.${v.m.cfg.autostart ? " You do not have to press this: queued projects also start by themselves within ten minutes. “Leave out” stops that." : ""}</span></p>` : ""}</div>`; }).join("")}</details>`;
  }

  needs(v: View, id: string): string { return v.asks.filter((g) => g.main.project === id).map((g) => this.ask(v, g)).join(""); }

  // one question of one study. Everything else that is open about it is folded behind it. page: on the page of the project each one is a card of its own
  ask(v: View, g: Group, page = false): string {
    const id = g.main.project, p = v.projects.find((x) => x.id === id), old = v.m.points(id).filter((x) => !x.live && /^a newer analysis/.test(x.why)).length;
    const over = old ? `<p class="mut">${plural(old, "older question")} about this project ${old === 1 ? "is" : "are"} overtaken: a newer analysis has replaced the run. See <a href="/notes">older notes</a>.</p>` : "";
    if (page) return [g.main, ...g.also].map((c, i) => this.card(v, c, i ? "" : over, true)).join("");
    const also = g.also.map((c) => `<details data-key="also-${esc(v.m.cfg.name)}-${esc(c.key)}"><summary>Also open: ${esc(c.words?.title || (c.point ? this.explained(v, p, c).title : "the start of its main study"))}</summary>${this.card(v, c)}</details>`).join("");
    return this.card(v, g.main, `${also}${over}`);
  }

  // the new spending limit has a field of its own: a free note never steers an amount
  ceiling(m: Model, pt: any, choice: string, key: string, preset = ""): { field: string; attr: string } {
    if (m.viewError || choice !== "resume" || !String(pt.body?.action || "").startsWith("spend_stop:")) return { field: "", attr: "" };
    return { field: `<label class="money">New ${S.isSeveral(m) ? "limit for the whole project" : "ceiling"} in $ <input class="money" type="number" inputmode="decimal" min="0" step="any" data-key="${esc(key)}-ceiling" value="${esc(preset)}"></label>`, attr: " data-ceiling" };
  }
  // The buttons are the choices of the ledger, all of them and nothing else. words.json may give one a plainer label; then the words of the factory stand under it.
  card(v: View, c: Card, after = "", page = false): string {
    const p = v.projects.find((x) => x.id === c.project), pt = c.point, w = c.words, d = c.design, f = this.fac(v.m), key = `card-${v.m.cfg.name}-${c.key}`, up = (o: string) => o[0].toUpperCase() + o.slice(1);
    const asks = pt ? I.talkOf(v.m, pt.body) : null, risk = sign(levelOf(c)), reason = page && pt ? why(pt) : "", asWhy = reason ? `<details data-key="${esc(key)}-why"><summary>Why it comes to you</summary><p>${esc(reason)}</p></details>` : "";
    const numbers = page ? `<dl class="nmb">${(asks ? I.facts(v.m, asks) : W.proof(v.m, p, c)).map((x) => `<div><dt>${esc(x.k)}</dt><dd>${esc(x.v)}${x.s ? ` <small>${esc(x.s)}</small>` : ""}</dd></div>`).join("")}${risk ? `<div><dt>If you choose wrong</dt><dd>${risk}</dd></div>` : ""}</dl>` : "";
    const wrap = (h: string, lead: string, choices: string, more = "", folds = "", seen = "") => page ? `<article class="point qc ${kindOf(c)}" data-key="${esc(key)}" data-of="${esc(c.project)}"><h2 class="ask" tabindex="-1">${esc(h)}</h2>${lead}${numbers}${seen}${choices ? this.mute(v.m, `<ul class="an">${choices}</ul>`) : ""}${this.mute(v.m, more)}${folds || asWhy ? `<div class="flds">${this.mute(v.m, folds)}${asWhy}</div>` : ""}${after}</article>` : `<article class="point ${kindOf(c)}" data-key="${esc(key)}" data-of="${esc(c.project)}"><h3 class="ask" tabindex="-1">${esc(h)}</h3>${riskLine(c)}${seen ? lead.replace(/^<p>/, '<p class="led">') : lead}${seen}${choices ? this.mute(v.m, `<ul class="an">${choices}</ul>`) : ""}${this.mute(v.m, more + folds)}${after}</article>`;
    // beside the picture the evidence comes first: only the recommended choice says at once why, all choices say what they do in one fold and to the pointer
    const others: string[] = [], brief = !page && !!pt?.options?.length && !!this.explained(v, p, c).best;
    const choice = (button: string, help: string, good = true) => { if (!brief || !help) return `<li>${button}${help ? `<p>${help}</p>` : ""}</li>`; const cut = good ? help.replace(/^((?:<b>[^<]*<\/b> )?.{20,110}?[.!?]) .*$/s, "$1") : ""; if (cut !== help) others.push(`<p><b>${button.replace(/^.*?<button[^>]*>|<\/button>$/g, "")}.</b> ${help}</p>`); return `<li>${button.replace("<button", `<button title="${esc(help.replace(/<[^>]*>/g, ""))}"`)}${cut ? `<p>${cut}</p>` : ""}</li>`; };
    if (d) {
      const n = Math.min(50, d.trials - d.done), id = c.project, more = d.done > 0, ask = `This approves the plan and starts ${plural(n, "run")} now. ${w?.start || "They cost real money."}\n\nType ${id} to start.`;
      return wrap(this.askOf(v, c), `<p>${esc(w?.text || (more ? `${num(d.done)} of ${num(d.trials)} runs are done. Nothing more runs until you say so.` : `The plan has ${num(d.trials)} runs and the AI reviewer accepted it.`))}</p>`,
        choice(`<button data-action="start" data-project="${esc(id)}" data-item="${esc(c.key)}" data-type="${esc(ask)}"${f}>${more ? "Run" : "Start"} ${plural(n, "run")}</button>`, esc(`${w?.start ? `${w.start} ` : "Nobody has estimated what this costs. "}Only this project runs, and it stops after ${n === 1 ? "it" : `these ${num(n)}`}. You type ${id} to confirm.`))
        + choice(`<button data-action="later" data-item="${esc(c.key)}"${f}>Not now</button>`, esc(w?.later || "Nothing runs and nothing waits for it. It moves to the list of waiting projects.")));
    }
    if (asks) return this.talkCard(v, c, asks, key, page, (h, lead, choices, more, folds) => wrap(h, lead, choices, more, folds));
    const e = this.explained(v, p, c), opts: string[] = pt.options || [], t = pt.task, told = new Map((w?.buttons || []).map((b) => [b.choice, b]));
    const own = opts.map((o) => { const b = told.get(o), amount = b?.note?.trim().match(/^ceiling\s+(\d+(?:\.\d+)?)$/i)?.[1], cap = this.ceiling(v.m, pt, o, key, amount), preset = cap.attr && amount ? "" : b?.note, good = o === e.best, confirm = b?.confirm || (/^stop/i.test(o) ? `Answer “${o}”?` : "");
      return choice(`${cap.field}<button${good ? ' class="go"' : ""} data-action="answer"${cap.attr} data-record="${esc(pt.record)}" data-choice="${esc(o)}" data-sha="${esc(pt.body_sha || "")}"${preset ? ` data-note="${esc(preset)}"` : ""}${confirm ? ` data-confirm="${esc(confirm)}"` : ""}${f}>${esc(up(b?.label || PLAIN[o.toLowerCase()] || o))}</button>`,
        `${good ? `<b>Recommended by the factory.</b> ${e.reason ? `${esc(e.reason)} ` : ""}` : ""}${esc(b?.help || e.effect[o] || "")}${(b?.label || PLAIN[o.toLowerCase()] || o).toLowerCase() !== o.toLowerCase() ? ` In the factory’s words: “${esc(o)}”.` : ""}${preset ? ` Sends the note “${esc(preset)}”. Your own note goes with it.` : ""}`, good); }).join(""), effs = others.length ? `<details data-key="${esc(key)}-effs"><summary>What each choice does</summary>${others.join("")}</details>` : "";
    const task = t ? (WEB_TASK.requeue.includes(t.status) ? choice(`<button data-action="requeue" data-task="${t.id}"${f}>Try the task again</button>`, "The same task runs once more. Nobody has estimated what this costs.") : "") + (WEB_TASK.cancel.includes(t.status) ? choice(`<button data-action="cancel" data-task="${t.id}"${f}>Cancel the task</button>`, "This task does not run. The project stays.") : "") : "";
    const fold = (x: Fold) => `<details data-key="${esc(key)}-${x.key}"><summary>${esc(x.title || `The ${plural(x.runs!.length, "failed run")}`)}</summary>${x.text ? `<p class="pre">${esc(x.text)}</p>` : ""}${x.runs ? `<ul class="plain">${x.runs.map((r) => `<li><a href="/run/${esc(r.id)}">${longDay(r.t)}</a> ${esc(r.why)}<br><span class="mut mono">${esc(r.exact.replace(/\s+/g, " ").slice(0, 300) || "no message")}</span></li>`).join("")}</ul>` : ""}</details>`;
    const none = opts.length ? "" : `<p class="without">${pt.sign_command ? "This is signed in your own terminal, not here." : `The factory wrote no choices for this question.${pt.record ? " You can close it with a note." : ""}`}</p>`, title = w?.title || e.title;
    const text = w ? `<p>${esc(w.text)}</p>` : e.full ? e.lead.map((x) => `<p class="pre">${esc(x)}</p>`).join("") : e.lead.length ? `<p>${esc(e.lead.join(" "))}</p>` : "";
    const note = pt.record ? (opts.length ? `<details data-key="${esc(key)}-add"${e.hint && !w ? " open" : ""}><summary>Add a note</summary>${e.hint && !w ? `<p>${esc(e.hint)}</p>` : ""}<div class="opts"><input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(title)}" placeholder="Sent with your answer"></div></details>`
      : `<div class="opts"><input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(title)}" placeholder="Your note"><button data-action="answer" data-free data-record="${esc(pt.record)}" data-sha="${esc(pt.body_sha || "")}"${f}>Close with this note</button></div>`) : "";
    const seen = e.facts.length ? `<ul class="seen${page ? " rows2" : ""}">${e.facts.map((x) => `<li><b>${esc(x.what)}</b>${x.got ? `<span>${esc(x.got)}</span>` : ""}</li>`).join("")}</ul>` : "";
    return wrap(title, `${text}${none}`, own + task, `${effs}${e.price ? `<p class="mut">${esc(e.price)}</p>` : ""}${!e.best && e.reason ? `<p><b>No recommendation.</b> ${esc(e.reason)}</p>` : ""}${e.nothing ? `<p><b>If you do nothing:</b> ${esc(e.nothing)}</p>` : ""}${pt.sign_command ? `<code class="cmd" tabindex="0">${esc(pt.sign_command)}</code>` : ""}${
      c.repeats.length ? `<p class="mut">An answer also closes ${c.repeats.length === 1 ? "one older copy" : `${c.repeats.length} older copies`} of this question.</p>` : ""}${opts.length ? "" : note}`, `${opts.length ? note : ""}${this.direction(v.m, pt, key, w?.example)}${e.folds.map(fold).join("")}`, seen);
  }

  // A team asks for a talk with an expert. To approve it is a command of its own, so two of the choices are no answers of the ledger. "Go on without" and the stop are
  talkCard(v: View, c: Card, t: I.Talk, key: string, page: boolean, wrap: (h: string, lead: string, choices: string, more: string, folds: string) => string): string {
    const pt = c.point, f = this.fac(v.m), asked = t.status === "requested", mine = t.who === "owner", data = `data-record="${t.record}"${I.about(t, this.serve(v.m))}${f}`, li = (b: string, help: string) => `<li>${b}${help ? `<p>${esc(help)}</p>` : ""}</li>`;
    const answer = (o: string, label: string, more = "") => (pt.options || []).includes(o) ? `<button data-action="answer" data-record="${esc(pt.record)}" data-choice="${esc(o)}" data-sha="${esc(pt.body_sha || "")}"${more}${f}>${label}</button>` : "";
    const without = answer(I.GO_ON, "Go on without", asked ? "" : ` data-confirm="Close the interview and go on without it?"`), stop = answer("stop the project", "Stop the project", ` data-confirm="Answer “stop the project”?"`);
    const first = asked ? li(`<button class="go" data-action="approve" data-who="expert" ${data}>Invite an expert</button>`, "You get a private link to send. An AI asks the questions in the browser, in writing.") + li(`<button data-action="approve" data-who="owner" ${data}>Take it myself</button>`, "You answer the same questions. The cards will say that no expert was asked.")
      : li(`<button class="go" data-action="link" ${data}>${mine ? "Open my interview" : "Make a new link"}</button>`, mine ? "It opens with a new link. An older one ends." : "The old one stays closed. The new one is valid for 14 days.");
    const set = asked ? I.settings(t, key) : "", e = this.explained(v, undefined, c);
    const lead = `${e.lead.map((x) => `<p>${esc(x)}</p>`).join("")}${asked ? `${page ? "" : `<p>What waits: ${esc(I.facts(v.m, t)[1].v.replace(/^./, (x) => x.toLowerCase()))}. ${esc(I.facts(v.m, t)[2].v)} goes on.</p>`}${I.topics(t, page)}` : ""}${page ? set : set ? `<details data-key="${esc(key)}-set"><summary>Who, how long, which language and files</summary>${set}</details>` : ""}`;
    const note = `<details data-key="${esc(key)}-add"><summary>Add a note</summary><div class="opts"><input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(e.title)}" placeholder="Sent with “Go on without”"></div></details>`;
    return wrap(e.title, lead, first + li(without, e.effect[I.GO_ON]), e.nothing ? `<p><b>If you do nothing:</b> ${esc(e.nothing)}</p>` : "", `${without ? note : ""}${asked ? (page ? I.rest(t, key).replace(/^<details[^>]*-known">.*?<\/details>/s, "") : I.rest(t, key)) : ""}${stop ? `<details data-key="${esc(key)}-stop"><summary>Stop the project instead</summary><p>The project ends here without a result. All records stay.</p><div class="opts">${stop}</div></details>` : ""}`);
  }
  serve(m: Model): string { return `${basename(m.cfg.factoryBin || "factory")} interview serve`; }   // the program behind the links
  talks(v: View, id: string): string { return this.mute(v.m, I.section(v.m, id, !ENDED.includes(v.projects.find((p) => p.id === id)?.status || ""), this.fac(v.m), this.serve(v.m))); }

  // neither option fits: your own words, and the stage from which the work goes on with them (software lab)
  direction(m: Model, pt: any, key: string, example = ""): string {
    const p = m.ledgerProjects().find((x) => x.id === pt.project), at = p ? SOFT.indexOf(p.stage) : -1;
    if (m.views.overview?.pack !== "software" || !pt.record || !pt.options?.length || p?.status !== "active" || at < 0 || I.isTalk(pt.body) || I.fromCard(pt.body)) return "";   // an interview and a card take only the choices of the ledger
    const from = SOFT.slice(0, Math.min(at, 3) + 1).map((s, i) => `<option value="${s}"${i === Math.min(at, 3) ? " selected" : ""}>${esc(STAGES.s[i].name)}</option>`).join("");
    return `<details class="dir" data-key="${esc(key)}-dir"><summary>Give another direction</summary><textarea class="note" data-key="${esc(key)}-text" maxlength="2000" rows="4" aria-label="Your direction" placeholder="${esc(example || "What should the lab do instead?")}"></textarea>
      <div class="opts"><label>Go on from <select data-key="${esc(key)}-from">${from}</select></label><button data-action="answer" data-direct data-record="${esc(pt.record)}" data-sha="${esc(pt.body_sha || "")}"${this.fac(m)}>Send direction</button></div>
      <p class="mut">The lab works on from that stage with your words and the open problems. An earlier stage repeats more of the work. A new wish belongs to Requirements.</p></details>`;
  }

  // what a question holds up, what each choice does, the recommendation and what happens without an answer (points since 2026-12-28)
  advice(pt: any): string {
    const effects = Object.entries(pt.effects || {}).map(([o, e]) => `<dt>${esc(o)}</dt><dd>${esc(e)}</dd>`).join("");
    return `<p>Holds up: ${esc(pt.blocks || "")}</p>${effects ? `<dl>${effects}</dl>` : ""}<p>${pt.recommendation ? `Recommendation: <b>${esc(pt.recommendation)}</b>. ` : "No recommendation. "}${esc(pt.reason)}</p><p class="mut">If you do nothing: ${esc(pt.if_nothing || "")}</p>`;
  }

  // a question as the factory wrote it, with every button that the factory accepts
  plainPoint(m: Model, pt: any, top: string, key: string, again = ""): string {
    const f = this.fac(m), held = !!pt.held, q = String(pt.question || ""), short = String(pt.short || ""), said = (pt.options || []).length > 0, t = pt.task;
    const cap = (o: string) => this.ceiling(m, pt, o, key), opts = (pt.settled ? [] : pt.options || []).map((o: string) => `${cap(o).field}<button data-action="answer"${cap(o).attr} data-record="${esc(pt.record)}" data-choice="${esc(o)}" data-sha="${esc(pt.body_sha || "")}"${/^stop/i.test(o) ? ` data-confirm="Answer “${esc(o)}”?"` : o === (pt.reason ? pt.recommendation : pt.default) ? ' class="go"' : ""}${f}>${esc(o[0].toUpperCase() + o.slice(1))}</button>`).join("");
    const tasks = t ? (WEB_TASK.requeue.includes(t.status) && !ENDED.includes(pt.status) ? `<button data-action="requeue" data-task="${t.id}"${f}>Try the task again</button>` : "") + (WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}"${f}>Cancel the task</button>` : "") : "";
    const free = pt.record && !said ? `<button data-action="answer" data-free data-record="${esc(pt.record)}" data-sha="${esc(pt.body_sha || "")}"${f}>Close with this note</button>` : "";
    return this.mute(m, `<article class="point q${pt.live ? "" : " gone"}" data-key="${esc(key)}" data-of="${esc(pt.project)}">${top}<h3>${esc(short)}</h3>${riskLine({ point: pt, design: null } as Card)}${pt.live ? "" : `<p class="mut">${held ? "Not asked now" : "Probably settled"}: ${esc(pt.why)}.</p>`}${q && q !== short ? `<p>${esc(firstLine(q, 420))}</p>${q.length > 420 ? `<details data-key="${esc(key)}-q"><summary>Full text</summary><p class="pre">${esc(q)}</p></details>` : ""}` : ""}${
      pt.reason ? this.advice(pt) : pt.default ? `<p class="mut">The factory would choose: ${esc(pt.default)}</p>` : ""}${again ? `<p class="mut">${esc(again.trim())}</p>` : ""}${
      pt.record && !held && !pt.settled ? `<div class="opts">${opts}${tasks}<input class="note" data-key="${esc(key)}-note" aria-label="Note for: ${esc(short)}" placeholder="${said ? "Note (optional)" : "Your note"}">${free}</div>` : ""}${
      held || pt.settled ? "" : this.direction(m, pt, key)}${
      pt.sign_command ? `<p>Sign it in your own terminal.<code class="cmd" tabindex="0">${esc(pt.sign_command)}</code></p>` : ""}</article>`);
  }

  // ---------- findings ----------
  rows(vs = this.views()): Row[] { return rows(vs, this.main.words.others); }
  stateLine(v: View, p: Proj): string {
    if (p.fresh && p.words.state) return bold(p.words.state);
    const last = p.last ? ` Last run ${longDay(p.last)}.` : " No run yet.";
    if (p.status === "paused") return `<b>Paused by you.</b>${last}`;
    if (String(p.status).startsWith("paused")) return `<b>Paused by the factory</b> (${esc(p.status.replace("paused_", ""))}).${last}`;
    if (["stopped", "dropped"].includes(p.status)) return `<b>${p.status === "dropped" ? "Dropped" : "Stopped"}</b> at ${esc(stageWord(p.belt, p.at))}.${last}`;
    if (p.belt === "e") return `<b>${esc(STAGES.e[p.at].name)}.</b>${p.count ? ` ${esc(p.count.replace("/", " of "))} runs done.` : ""}${last}`;
    return `<b>At ${esc(stageWord(p.belt, p.at))}.</b>${v.m.stats.queued().get(p.id) ? " Its next task is ready to run." : ""}${last}`;
  }

  putOff(v: View, p: Proj): string { const k = Object.keys(v.m.later()).find((x) => p.design && x === `design:${p.design.id}:${p.design.sha}`); return k ? this.mute(v.m, ` You put it off. <button class="ln" data-action="back" data-item="${esc(k)}"${this.fac(v.m)}>Ask me again</button>`) : ""; }
  sinceBody(vs: View[]): string {
    const from = dayStart(Date.now() / 1000, -1), seen: Seen[] = vs.map((v) => ({ m: v.m, projects: v.projects, stuck: new Set(v.asks.filter((g) => [g.main, ...g.also].some((c) => (c.created || (c.design ? g.since : 0)) >= from)).map((g) => g.main.project)) }));
    return sinceThen(seen, this.foot(vs));
  }
  foot(vs: View[]): string {
    const lab = vs.filter((v) => ["research", undefined].includes(v.m.views.overview?.pack)), done = lab.reduce((a, v) => a + v.projects.filter((p) => p.belt === "r" && p.state === "done").length, 0), live = this.openNotes().filter((x) => x.pt.live).length, gone = this.models.reduce((a, m) => a + m.retired().size, 0);
    const t = done ? bought(book(lab)).find((x) => x.team === "research") : undefined;   // the same average as on the page Money
    return `${t?.items.length ? `A finished study has cost <a href="/money#bought">${dollars(average(t).all)} on average</a>, with stopped projects and work outside projects. ` : ""}${this.main.words.foot ? `${esc(this.main.words.foot)} ` : ""}${live ? `<a href="/notes">${plural(live, "older note")}</a> ${live === 1 ? "is" : "are"} still open.` : `<a href="/notes">Older notes</a>`}${gone ? ` ${plural(gone, "entry", "entries")} of a test accident ${gone === 1 ? "is" : "are"} not shown. Their cost is in the totals.` : ""} <span class="nb">Picture of the factory: <button type="button" class="ln" data-save="png">PNG</button>, <button type="button" class="ln" data-save="svg">SVG</button></span>`;
  }

  // a page in the frame: the views on the left, the chosen study on the right. The address names both.
  framed(title: string, active: string, o: { label: string; views: View1[]; view: string; study: string; first: string; under?: string; over?: string; more?: string; side1?: string; side2?: string; below?: string; head?: string; desk?: boolean; quiet?: boolean; labs?: string; strip?: string; start?: string }, vs: View[]): string {
    let id = o.study, side = id ? this.side(id, vs) : null; if (side === null) { id = o.first; side = this.side(id, vs) || ""; }
    return this.page(title, `${o.head || `<h1 class="ph">${esc(title)}</h1>`}<div data-frag="/frag/alarm">${this.alarm(vs)}</div>${o.over || ""}${frame({ ...o, side, study: id, url: `/frag/side/${id || "none"}` })}<script src="/static/pick.js" defer></script>${o.desk ? '<script src="/static/facts.js" defer></script><script src="/static/join.js" defer></script>' : ""}`, active);
  }
  // Home: the chosen visualization, the other ones when they are asked for, and the plain list of questions
  overview(view = "", study = "", chosen = "", favourites = "", lab = ""): string {
    const vs = this.views(), rs = this.rows(vs), d = this.front(vs, rs), c = choice(chosen, favourites), first = c.first || "questions", now = view === "questions" || (Object.hasOwn(VIEWS, view) && VIEWS[view].draw) ? view : first;
    const views: View1[] = [...c.tabs, ...(now !== "questions" && !c.tabs.includes(now) ? [now] : [])].map((id) => VIEWS[id]).map((v) => ({ id: v.id, name: v.name, frag: `/frag/view/${v.id}`, lazy: true, html: v.id === now ? this.drawn(v.id, vs, rs, d)! : "" }));
    const at = this.find(study, rs, d) || (lab && this.labSide(lab, vs) ? `lab:${lab}` : "");
    const part = this.parts(vs, rs, d), box = (id: string, cls: string) => `<section class="tile ${cls}" id="${id}" data-frag="/frag/${id}">${part[id]()}</section>`;
    return this.framed("Vegapunk", "/", { head: `<div class="hero">${LOGO}<div><h1>Vegapunk</h1><p>Teams of AI agents do studies and build software. You decide when they are stuck.</p></div><div data-frag="/frag/nums">${part.nums()}</div></div>`, desk: true, side1: box("asks", "asks1"), under: `<div class="under1">${box("runs", "runs1")}${box("newest", "newest1")}${box("spend", "spend1")}</div>`, below: box("teams", "teams1"), label: "View of the factory", quiet: true, view: now, study: at, strip: this.facts(vs, rs, this.state(vs, rs, d), at), first: d.live[0]?.id || "", start: d.live[0]?.id || "", labs: labRow(this.labsOf(this.state(vs, rs, d))), views: [...views, { id: "questions", name: "Questions", frag: "/frag/questions", html: questions(d) }], over: c.lost.length ? `<p class="left-out">${esc(c.lost.map((id) => VIEWS[id].name).join(", "))} ${c.lost.length === 1 ? "is" : "are"} left out. <a href="/views">See why</a></p>` : "", more: `<a class="more" href="/views">All views (${Object.keys(VIEWS).length})</a>` }, vs);
  }
  labsOf(s: State) { const labs = s.labs, short = shortNames(s); return [...new Set(labs.map((l) => l.name))].map((name) => ({ slug: this.slugOf(name), name: short.get(name) || name, full: name })).filter((l) => l.slug); }
  // The catalog. The previews are drawn into the page, so no frame is ever empty.
  shelfOfViews(chosen = "", favourites = ""): string {
    const c = choice(chosen, favourites), xs = Object.values(VIEWS); if (!xs.length) return `<p class="none">No view is installed. The overview shows the questions as a list.</p>`;
    const good = xs.filter((v) => v.draw), order = [...c.tabs.map((id) => VIEWS[id]), ...good.filter((v) => !c.tabs.includes(v.id))], bad = xs.filter((v) => !v.draw);
    return `${this.tellGaps(order, c.tabs)}${TELL_KEY}<ul class="cat">${order.map((v) => { const first = v.id === c.first, tab = c.tabs.includes(v.id); return `<li data-id="${esc(v.id)}"><a class="shot" href="/?view=${esc(v.id)}" tabindex="-1" aria-hidden="true">${this.shot(v.id)}</a><h2><a href="/?view=${esc(v.id)}">${esc(v.name)}</a></h2>${this.tellList(v)}
      <p class="use"><button type="button" data-use="${esc(v.id)}" aria-pressed="${first}">Start page</button><button type="button" data-fav="${esc(v.id)}" aria-pressed="${tab}"${first ? " disabled" : ""}>Tab on Home</button></p></li>`; }).join("")}</ul>${this.tellTable(order, c.tabs)}${bad.length ? `<section class="group"><h2>Left out</h2><p class="mut">These views break a rule or an error stops them. The others are not affected.</p><ul class="plain">${bad.map((v) => `<li><b>${esc(v.name)}</b> ${esc(v.why)}</li>`).join("")}</ul></section>` : ""}`;
  }
  // below each picture: what it shows and what is missing, side by side, each in the order of KINDS
  tellList(v: (typeof VIEWS)[string]): string {
    const has = KINDS.filter((k) => v.tells[k.key]), not = KINDS.filter((k) => !v.tells[k.key]), li = (k: (typeof KINDS)[number]) => { const w = v.tells[k.key] || "no"; return `<li class="t-${w}" title="${esc(k.what)}"><i aria-hidden="true"></i>${esc(k.name)}${w === "room" ? `<span class="vh">, ${TELL.room}</span>` : ""}</li>`; };
    return `<div class="tell"><div><h3>Shows ${has.length}</h3><ul>${has.map(li).join("")}</ul></div><div><h3>Missing ${not.length}</h3><ul>${not.map(li).join("")}</ul></div></div>`;
  }
  // what the tabs of this browser do not tell together, and where it is
  tellGaps(order: (typeof VIEWS)[string][], tabs: string[]): string {
    const gone = KINDS.filter((k) => !order.some((v) => tabs.includes(v.id) && v.tells[k.key])); if (!gone.length) return `<section class="gaps"><h2>Your tabs show everything</h2></section>`;
    return `<section class="gaps"><h2>Missing in your tabs</h2><p class="mut">The strip above each picture says it for the project that you point at.</p><ul>${gone.map((k) => { const xs = order.filter((v) => v.tells[k.key]); return `<li><b>${esc(k.name)}</b><span>${xs.length ? `in ${xs.map((v) => `<a href="/?view=${esc(v.id)}">${esc(v.name)}</a>`).join(", ")}` : "in no view"}</span></li>`; }).join("")}</ul></section>`;
  }
  // which picture tells what, as the test measured it, and what the tabs of this browser tell together
  tellTable(order: (typeof VIEWS)[string][], tabs: string[]): string {
    const cell = (w: "yes" | "room" | "no") => `<td class="t-${w}"><i aria-hidden="true"></i><span class="vh">${TELL[w]}</span></td>`;
    const best = (xs: typeof order, k: string) => (xs.some((v) => v.tells[k] === "yes") ? "yes" : xs.some((v) => v.tells[k]) ? "room" : "no"), mine = order.filter((v) => tabs.includes(v.id));
    return `<section class="tells"><h2>All views in one table</h2>
      <div class="wide1" tabindex="0" role="region" aria-label="Which view tells what"><table><thead><tr><th scope="col">View</th>${KINDS.map((k) => `<th scope="col" title="${esc(k.what)}">${esc(k.name)}</th>`).join("")}</tr></thead><tbody>${order.map((v) => `<tr${tabs.includes(v.id) ? ' class="mine"' : ""}><th scope="row"><a href="/?view=${esc(v.id)}">${esc(v.name)}</a></th>${KINDS.map((k) => cell(v.tells[k.key] || "no")).join("")}</tr>`).join("")}</tbody><tfoot><tr><th scope="row">Your tabs together</th>${KINDS.map((k) => cell(best(mine, k.key))).join("")}</tr></tfoot></table></div></section>`;
  }
  catalog(chosen = "", favourites = ""): string { return this.page("Views", `<div class="top"><div><h1>Views</h1><p>Pictures of the factory, all with its state of now. The overview starts with one and has up to ${MOST} as tabs. This browser remembers your choice.</p><p><b>Above every picture:</b> the facts of the project that you point at. Click it to see all about it.</p></div></div><div data-frag="/frag/views">${this.shelfOfViews(chosen, favourites)}</div>`, "/"); }
  // one preview. The state is the expensive part, so all previews of a few seconds share it.
  shared: { at: number; s: State } | null = null;
  shot(id: string): string | null { if (!Object.hasOwn(VIEWS, id)) return null; const t = Date.now(); if (!this.shared || t - this.shared.at > 10_000) this.shared = { at: t, s: this.state() }; return preview(VIEWS[id], this.shared.s); }

  // ---------- all studies ----------
  studyList(by: "state" | "lab", vs = this.views()): string { const rs = this.rows(vs); return this.listed(vs, rs, this.front(vs, rs), by); }
  listed(vs: View[], rs: Row[], d: Front, by: "state" | "lab"): string {
    const labs = blocksOf(vs), legs = new Map(this.several().map((p) => [p.id, S.mark(S.legsOf(p))]));
    return studies(this.listRows(vs, rs), d, by, (r: Row) => (labs.some((l) => l.name === r.lab) ? { tone: tone(labs, r.lab), href: this.labByName(r.lab) } : null), (r) => legs.get(r.id) || "");
  }
  studies(view = "", study = ""): string {
    const vs = this.views(), rs = this.rows(vs), d = this.front(vs, rs);
    return this.framed("Projects", "/studies", { label: "Order of the projects", view, study: this.find(study, rs, d), first: d.live[0]?.id || rs[0]?.id || "",
      views: [{ id: "state", name: "By state", frag: "/frag/bystate", html: this.listed(vs, rs, d, "state"), list: true }, { id: "lab", name: "By lab", frag: "/frag/bylab", html: this.listed(vs, rs, d, "lab"), list: true }],
      under: `<section class="group" id="ready"><h2>Ready to run</h2><div data-frag="/frag/start">${this.start(vs)}</div></section><div data-frag="/frag/since">${this.sinceBody(vs)}</div>` }, vs);
  }

  // ---------- older notes ----------
  openNotes(): { m: Model; pt: any }[] { return this.models.flatMap((m) => m.points().filter((p) => !m.isCard(p) && !I.isTalk(p.body)).map((pt) => ({ m, pt }))); }
  notesBody(project = ""): string {
    const all = this.openNotes().filter((x) => !project || x.pt.project === project), live = all.filter((x) => x.pt.live), gone = all.filter((x) => !x.pt.live);
    const one = ({ m, pt }: { m: Model; pt: any }) => this.plainPoint(m, pt, `<p class="lb"><a href="/project/${esc(pt.project)}">${esc(pt.title)}</a>${pt.created ? ` · ${longDay(pt.created)}` : ""}</p>`, `note-${m.cfg.name}-${pt.record ?? pt.id}`);
    return `${live.map(one).join("") || `<p class="mut">No older note is open.</p>`}${gone.length ? `<details class="gone" data-key="gone${esc(project)}"><summary>${plural(gone.length, "note is", "notes are")} probably settled</summary><p class="mut">Nobody answered them, but the project ended or the task moved on. Where an answer still changes something, you can give it.</p>${gone.map(one).join("")}</details>` : ""}`;
  }
  notes(): string { return this.page("Older notes", `<div class="top"><div><h1>Older notes</h1><p>Old questions and messages. No project that is under way waits for them.</p></div></div><div class="notes" data-frag="/frag/notes">${this.notesBody()}</div>`); }

  // ---------- results ----------
  grades(vs = this.views(), rs = this.rows(vs)): string {
    const labs = blocksOf(vs), seen = new Map<string, string>();
    return shelf(rs, (r) => { let t = seen.get(r.lab); if (t === undefined) seen.set(r.lab, (t = labs.some((l) => l.name === r.lab) ? tone(labs, r.lab) : "")); return t; });
  }
  results(view = "", study = ""): string {
    const vs = this.views(), rs = this.rows(vs), got = results(rs), d = this.front(vs, rs), id = this.find(study, got, { live: [], rooms: [] }), first = LEVELS.flatMap((l) => got.filter((r) => level(r) === l.key))[0]?.id || "level:open";
    return this.framed("Results", "/results", { label: "View of the results", view, study: d.live.some((s) => s.id === id) ? "" : id, first, views: [{ id: "shelf", name: "By grade", frag: "/frag/shelf", html: this.grades(vs, rs) }, { id: "list", name: "List", frag: "/frag/list", html: list(rs), list: true }] }, vs);
  }

  // a study that ran outside the factory, on the same kind of page
  other(id: string): string | null {
    const w = Object.hasOwn(this.main.words.others, id) ? this.main.words.others[id] : null, f = join(this.main.cfg.control, "studies", `${id}.md`);
    if (!w) return null;
    const src = existsSync(f) ? readFileSync(f, "utf8") : "", code = w.code || id.toUpperCase();
    return this.page(`${code} ${w.title || ""}`, `<div class="projp"><header class="phead"><div><p class="crumb"><a href="/results">Results</a> / ${esc(w.lab || "Other projects")} / ${esc(code)}</p><h1>${esc(w.title || code)}</h1>${w.ask ? `<p class="stand">${esc(w.ask)}</p>` : ""}</div></header>
      ${this.answer("Answer", w.answer || "", w.why || "", src ? `<p><a class="btn go" href="#report">Read the report</a></p>` : "", figure(w.figure) + (w.caption ? `<figcaption>${esc(w.caption)}</figcaption>` : ""), [["Evidence", unanswered(outsideRow(id, w).outcome) ? "No answer" : strength(w.evidence)], ["Re-check", esc(w.check || "None")], ["Finished", esc(w.date || "")], ["Cost", esc(w.cost || "not known"), esc(w.runs || "")]])}${src ? report(null, id, src, w) : ""}${w.points?.length ? `<section class="band"><h2>What it is about</h2><div>${points(w, (x) => this.see(x), "h3")}</div></section>` : ""}</div>`, "/results");
  }

  // ---------- one project ----------
  projectFragment(id: string, part: string): string | null {
    const m = this.where(id);
    if (!m) return null;
    const vs = this.views(), v = vs.find((x) => x.m === m)!, big = this.severalPart(id, part, vs); if (big !== null) return this.mute(m, big);
    const p = v.projects.find((x) => x.id === id);
    return part === "more" ? this.mute(m, this.projectMore(v, id)) : p ? (part === "top" ? this.projectTop(vs, v, p) : part === "foot" ? this.projectFoot(vs, v, p) : part === "talks" ? this.projectTalks(v, p.id) : null) : part === "head" ? this.mute(m, this.projectHead(v, id)) : part === "needs" ? this.needs(v, id) : null;
  }

  // the question, small, and what the owner can do with the project
  projectHead(v: View, id: string): string {
    const m = v.m, row = m.one("SELECT * FROM projects WHERE id=?", id), p = v.projects.find((x) => x.id === id), f = this.fac(m);
    const pause = row.status === "active" ? `<button data-action="pause" data-project="${esc(id)}"${f}>Pause</button>` : row.status === "paused" && p?.state !== "stop" ? `<button data-action="unpause" data-project="${esc(id)}"${f}>Take up again</button>` : "";
    const top = (crumb: string, h: string, sub: string) => `<p class="crumb"><a href="/">Overview</a> / ${crumb}</p><div class="top"><div><h1>${h}</h1><p>${sub}</p></div><div class="act">${pause}</div></div>`;
    if (!p) {   // a lab, or the factory's own checks
      const kids = v.projects.filter((x) => x.lab === m.labKey(row.lab) && row.kind === "lab"), c = m.stats.perProject().get(id);
      return `${top(row.kind === "lab" ? "Lab" : "Factory", esc(row.kind === "lab" ? m.labName(row.lab) : row.title), `${esc(row.kind === "lab" ? m.words.labs[row.lab]?.sub || row.title : "")}${c ? ` ${esc(spent(c.cost))} in ${plural(c.n, "run")} of its own.` : ""}`)}${kids.length ? kids.sort((a, b) => KIDS.indexOf(a.state) - KIDS.indexOf(b.state) || b.last - a.last).map((k) => `<div class="r"><a class="id" href="/project/${esc(k.id)}">${esc(k.code)}</a><span>${esc(k.title)}</span><span class="st">${k.state === "done" ? "<b>Finished.</b>" : k.state === "you" ? "<b>Needs you.</b>" : k.state === "run" ? "<b>Running.</b>" : this.stateLine(v, k)}</span><span class="c">${esc(spent(k.cost))}</span></div>`).join("") : `<p class="mut">No project yet.</p>`}${points(m.words.labs[m.labKey(row.lab)] || {}, (x) => this.see(x))}`;
    }
    const lab = p.lab, q = questionOf(p), part = m.partOf(lab), more = [p.title.endsWith("…") ? "" : p.title, p.ask].filter((x) => x && x !== q);
    return `<header class="phead"><div><p class="crumb"><a href="/">Overview</a> / ${part ? `<a href="/project/${esc(part.project)}">${esc(part.title)}</a> / ` : ""}${lab ? `<a href="${esc(this.labHref(m, p.lab))}">${esc(m.labName(p.lab))}</a>` : esc(m.labName(p.lab))} / ${esc(p.code)}</p><h1${q.length > 90 ? ' class="long"' : ""}>${esc(q)}</h1>${more.map((x) => `<p class="mut">${esc(x)}</p>`).join("")}<p class="stand">${this.stand(v, p)}</p></div>${pause ? `<div class="act">${pause}</div>` : ""}</header>`;
  }
  // where it stands, in one sentence below the title
  stand(v: View, p: Proj): string {
    const f = v.pace.get(p.id), fault = v.asks.find((g) => g.main.project === p.id)?.kind === "fault", run = v.m.running().some((r) => r.project === p.id), last = lastRuns(v.m, p.id, 1)[0], t = last?.ended || last?.started, ended = run ? "" : t ? ` The last run ended ${ago(t)} ago.` : " No run yet.", for_ = f?.since ? ` for ${ago(f.since)}` : "";
    const told = p.fresh && p.words.state && !p.words.answer ? ` ${esc(p.words.state)}` : "", talk = I.under(v.m, p.id), beside = talk ? ` <a href="#interviews">${talk.status === "running" ? "An interview" : "An invitation to an interview"} about ${esc(talk.field)}</a> ${talk.status === "running" ? "is running" : "is out"}.` : "";
    if (p.state === "you") return `<b class="needs">${fault ? "Something failed and waits for you" : "Waits for you"}</b>${for_}.${ended}${beside}`;
    if (p.state === "run") return `<b>Working</b>${for_}. Nothing waits for you.${told}${beside}`;
    if (p.state === "done") return `<b>${p.belt === "s" ? "Released" : "Finished"}</b>${p.reported ? ` on ${longDay(p.reported)}` : ""}.`;
    if (p.state === "stop") { const e = v.m.one("SELECT created FROM events WHERE project=? AND kind IN ('project_stopped','project_paused') ORDER BY id DESC LIMIT 1", p.id)?.created || p.last; return `<b>${p.at === 0 && !p.runs ? "Never started" : replacedBy(p) ? "Replaced" : "Ended early"}</b>${e ? ` on ${longDay(e)}` : ""}${p.at === 0 && !p.runs ? "" : `, at ${esc(stageWord(p.belt, p.at))}`}.`; }
    return this.stateLine(v, p) + beside;
  }

  answer(label: string, head: string, why: string, more: string, pic: string, fs: Fact[], plain = false, id = ' id="now"'): string {   // the one large sentence of the page, and beside it what it rests on
    return `<section class="answ"${id}><div><p class="lead1">${esc(label)}</p><h2${plain ? ' class="text"' : ""}>${esc(head)}</h2>${why ? `<p class="why1">${esc(why)}</p>` : ""}${more}${pic ? `<figure>${pic}</figure>` : ""}</div>${facts(fs)}</section>`;
  }
  see(id: string, vs = this.views()): string {   // a related study, by its plain title
    const o = this.main.words.others[id], p = o ? null : vs.flatMap((v) => v.projects).find((x) => x.id === id);
    if (!o && !p) { const l = this.models.flatMap((m) => m.ledgerProjects().filter((x) => x.id === id).map((x) => m.labName(x.lab)))[0]; if (l) return `<a href="/project/${esc(id)}">${esc(l)}</a>`; }
    return o ? `<a href="/study/${esc(id)}">${esc(o.code || id)}</a> ${esc(o.title || "")}` : p ? `<a href="/project/${esc(id)}">${esc(p.code)}</a> ${esc(p.title)}` : esc(id);
  }

  // what came out, or why it ended. A project under way has a summary of its own only when words or test cells say something
  projectSum(v: View, p: Proj): string {
    const m = v.m, id = p.id, w = p.words, has = existsSync(m.reportFile(id)), secs = m.one("SELECT COALESCE(SUM(u.ended-u.started), 0) AS s FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", id).s;
    const breaks = m.one(`SELECT COUNT(*) AS n FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND ${PAUSED}`, id).n, since = sinceAccepted(m, id);
    const work: Fact = ["Agent work", secs ? esc(dur(secs)) : "None", `${esc(spent(p.cost))} in ${plural(p.runs, "run")}, ${p.failed} failed${breaks ? `, ${plural(breaks, "planned pause")}` : ""}${p.cost.unknown ? `. ${plural(p.cost.unknown, "run")} without a known cost` : ""}`];
    const read = has ? `<p><a class="btn go" href="#report">Read the ${p.belt === "d" ? "brief" : "report"}</a></p>` : "", cells = squares((w.groups || []).map((g) => ({ label: g.label, ...m.solved(id, g.design, g.cells) })));
    const pic = figure(w.figure) + cells + (w.caption ? `<figcaption>${esc(w.caption)}</figcaption>` : cells ? `<figcaption>Each square is one run, filled when the task was solved.</figcaption>` : "");
    const box = (label: string, head: string, why: string, more: string, fs: Fact[], plain = false, fig = pic) => this.answer(label, head, why, more, fig, fs, plain, ["done", "stop"].includes(p.state) ? ' id="now"' : "");
    if (p.state === "done" && p.belt !== "e") {
      const res = said(m, p), ok = res.ok, soft = p.belt === "s", last = soft ? lastTests(m, id) : null, k = check(m, id), stale = !ok && w.answer ? `<p class="mut">${REVIEWED}</p>` : "";
      const fs: Fact[] = [...(soft ? [["Tests", last ? `${num(last.passed)} of ${num(last.n)} passed` : "Not recorded", last ? `In the last full check, ${longDay(last.t)}` : ""] as Fact] : p.belt === "d" ? [["It recommends", esc(brief1(m, id).choice || "Not recorded"), "You decide, not the team"] as Fact] : [unanswered(res.outcome) ? ["Evidence", "No answer", "The question is still open"] : ["Evidence", strength(ok ? w.evidence : ""), ok ? "Exploratory, not yet confirmed" : ""], ["Main number", k ? (k.value === null ? "No value" : figureText(k.value)) : "Not recorded", k ? `${esc(k.name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()))}. ${secondLook(k)}.${ok && w.check && !/^\d+ of \d+ matched$/.test(w.check) ? ` All: ${esc(w.check)}` : ""}` : esc((ok && w.check) || "")]] as Fact[]), work];
      return ok ? box(soft ? "What it does" : "Answer", w.answer!, w.why || "", read, fs) : res.plain ? box(`${res.open ? "The question stayed open" : soft ? "What it does" : "Answer"}, from the report`, res.plain, "", stale + read, fs, true) : box(soft ? "Released" : "Finished", res.text, "", read, fs);
    }
    if (p.state === "stop") {
      const e = p.fresh ? w.end : undefined, ev = m.one("SELECT body FROM events WHERE project=? AND kind IN ('project_stopped','project_paused') ORDER BY id DESC LIMIT 1", id), b = parse(ev?.body), file = e?.chart, shot = file ? `<h3>${esc(file.title)}</h3>${chart(id, file.file, file.text)}` : "";
      return box(p.at === 0 && !p.runs ? "Never started" : replacedBy(p) ? "Replaced, no answer" : "Ended early, no answer", e?.head || (p.fresh && w.state) || (p.status === "dropped" ? "This project was dropped." : "This project was stopped."), e?.why || "", (e?.not ? `<p class="mut">${esc(e.not)}</p>` : "") + (!e && b.reason ? `<h3>What the records say</h3><p>${esc(b.reason)}</p>` : "") + read,
        [["Evidence", "None", "No result to rate"], ["Ended by", esc(e?.by || (/^owner/.test(b.writer || "") ? "You" : b.writer ? "The factory" : "not recorded")), esc(e?.how || "")], work], false, shot);
    }
    const over = p.state === "done", ok = p.fresh && !!w.answer; if (!over && !ok && !cells) return "";
    const head = ok ? w.answer! : !cells ? `${p.count ? `${p.count.replace("/", " of ")} test runs are done.` : "All its runs are done."}` : w.answer ? "Something changed since the last summary. The squares are up to date." : "No summary yet. The squares are up to date.";
    const fs: Fact[] = [...(p.count ? [["Test runs", esc(p.count.replace("/", " of ")), "done"] as Fact] : []), work, ...(!over && since ? [["Since the last accepted stage", esc(spent(since.cost)), `${plural(since.cost.n, "run")} since ${longDay(since.t)}`] as Fact] : [])];
    return box(over ? "What came out" : "So far", head, ok ? w.why || "" : "", over ? read : "", fs);
  }
  // what goes on at this moment, where a question would stand if one was open
  projectNow(v: View, p: Proj): string {
    const m = v.m, f = v.pace.get(p.id), miss = p.belt === "e" ? [] : m.ledgerProjects().find((x) => x.id === p.id)?.gate?.missing || [], next = STAGES[p.belt][p.at + 1]?.name, since = sinceAccepted(m, p.id);
    return `<article class="point qc still"><h2>Now</h2>${atWork(m, p)}<p class="mut">${f?.rounds ? `Sent back ${f.rounds === 1 ? "once" : `${num(f.rounds)} times`} at this stage. ` : ""}${since ? `${plural(since.cost.n, "run")} since the last accepted stage on ${longDay(since.t)}, ${esc(spent(since.cost).replace(/^not/, "cost not"))}.` : ""}</p>${this.putOff(v, p)}${miss.length ? `<h3>Before it can ${next ? `go on to ${esc(next)}` : "finish"}</h3><ul class="miss">${W.needs(miss, p.belt).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : ""}</article>`;
  }
  // its stages as rooms, in the colour of its lab
  jobWay(vs: View[], v: View, p: Proj, stage = ""): string {
    const m = v.m, over = p.state === "done" || p.state === "stop", rooms = W.roomsOf(m, p, planOf(m, p.belt, groupsOf(m, p.belt, [p])[0], this.forms())), at = rooms.findIndex((x) => ["wait", "work", "rest", "ended"].includes(x.state)), asked = Number(stage) - 1, open = Number.isInteger(asked) && rooms[asked]?.v ? asked : over || !rooms[at]?.v ? -1 : at;
    const f = v.pace.get(p.id), g = v.asks.find((x) => x.main.project === p.id), name = m.labName(p.lab), href = p.lab ? this.labHref(m, p.lab) : "";
    return W.way(m, p, rooms, { tone: this.labTone(vs, name), kind: p.belt, lab: href ? `<a href="${esc(href)}">${esc(name)}</a>` : esc(name), note: "", since: f?.since || 0, fault: g?.kind === "fault", open, href: `/project/${esc(p.id)}` });
  }
  // the upper part: the title, then the way with the question at its room, or the answer with the way below it, and the rounds of one stage
  projectTop(vs: View[], v: View, p: Proj, stage = ""): string {
    const m = v.m, over = p.state === "done" || p.state === "stop", w = groupsOf(m, p.belt, [p])[0], pl = planOf(m, p.belt, w, this.forms()), rooms = W.roomsOf(m, p, pl), at = rooms.findIndex((x) => ["wait", "work", "rest", "ended"].includes(x.state));
    const asked = Number(stage) - 1, open = Number.isInteger(asked) && rooms[asked]?.v ? asked : over || !rooms[at]?.v ? -1 : at, g = v.asks.find((x) => x.main.project === p.id); const line = this.jobWay(vs, v, p, stage);
    const stages = `<div class="slot">${rooms.map((x, i) => W.stage(x, i, i === open)).join("")}</div>`, see = (x: string) => this.see(x, vs), head = this.mute(m, this.projectHead(v, p.id)), sum = this.projectSum(v, p);
    if (over) return `<div class="projp over">${head}${sum}${line}${stages}</div>`;
    const title = g ? this.askOf(v, g.main) : "";
    return `<div class="projp ${g ? "waits1" : "calm1"}" data-at="${at}">${head}${line}<div class="askrow"><div class="askc" id="now">${g ? `<div class="qshort"><b>${esc(title)}</b><button class="go" type="button" data-open-ask>Open the question</button></div>${this.ask(v, g, true)}` : this.projectNow(v, p)}</div>${about(m, p, see)}</div>${sum}${stages}</div>`;
  }
  projectTalks(v: View, id: string): string { const h = this.talks(v, id); return h && `<div class="projp">${h}</div>`; }
  projectFoot(vs: View[], v: View, p: Proj): string {
    const m = v.m, over = p.state === "done" || p.state === "stop", see = (x: string) => this.see(x, vs), src = over && existsSync(m.reportFile(p.id)) ? readFileSync(m.reportFile(p.id), "utf8") : "";
    return `<div class="projp">${over ? about(m, p, see, src, true) : ""}${context(m, p, vs, see, this.projectCosts(m, p), this.mute(m, this.projectMore(v, p.id)))}</div>`;
  }
  projectCosts(m: Model, p: Proj): string {
    const url = langfuse(m.cfg, "sessions", p.id); return projectMoney(book([{ m, projects: [p] }], { m, ids: [p.id] }), url ? `<a href="${esc(url)}" rel="noreferrer">Open the runs of this project in Langfuse</a>` : "");
  }
  projectMore(v: View, id: string): string {
    const m = v.m, f = this.fac(m), fold = (key: string, title: string, body: string) => `<details class="fold" data-key="${key}"><summary>${title}</summary>${body}</details>`;
    const total = m.one("SELECT COUNT(*) AS n FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", id).n;
    const tasks = m.all("SELECT * FROM tasks WHERE project=? ORDER BY id DESC", id), open = tasks.filter((t) => !["done", "cancelled"].includes(t.status)), closed = tasks.length - open.length;
    const trow = (t: any) => `<tr><td>${t.id}</td><td>${esc(t.type.replace(/_/g, " "))}</td><td>${esc(t.status)}</td><td class="mut">${esc(firstLine(t.note, 200))}</td><td class="acts">${WEB_TASK.requeue.includes(t.status) ? `<button data-action="requeue" data-task="${t.id}"${f}>Try again</button>` : ""}${WEB_TASK.cancel.includes(t.status) ? `<button data-action="cancel" data-task="${t.id}"${f}>Cancel</button>` : ""}</td></tr>`;
    const recs = m.all("SELECT id, kind, stage, run, writer, created FROM records WHERE project=? ORDER BY id DESC LIMIT 80", id), decs = m.all("SELECT * FROM decisions WHERE project=? ORDER BY id DESC LIMIT 60", id);
    const pack = ((m.ledgerProjects().find((x) => x.id === id)?.details || []) as any[]).filter((d) => d.html);
    const table = (head: string[], rows: string[]) => `<div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
    const fails = failures(m, id), latest = lastRuns(m, id, 400);
    const notes = this.openNotes().filter((x) => x.pt.project === id).length, p = v.projects.find((x) => x.id === id), miss = p?.state === "you" && p.belt !== "e" ? m.ledgerProjects().find((x) => x.id === id)?.gate?.missing || [] : [];
    return [miss.length ? fold("gate", "What it still needs before the next stage", `<ul class="plain">${W.needs(miss, p!.belt).map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`) : "",
      notes ? fold("notes", `${plural(notes, "older note")} about this project`, `<div class="notes">${this.notesBody(id)}</div>`) : "",
      open.length ? fold("open", `${plural(open.length, "task")} ${p && ["done", "stop"].includes(p.state) ? "left over" : "not finished"}`, table(["Task", "What", "State", "Note", ""], open.slice(0, 200).map(trow))) : "",
      fails.n ? fold("failed", `Why ${plural(fails.n, "run")} failed or paused`, `<div class="fails">${fails.html}</div>`) : "",
      latest.length ? fold("runs", total > latest.length ? `Latest ${latest.length} of ${num(total)} runs` : `All ${plural(total, "run")}`, runTable(latest)) : latest.length ? "" : `<p class="mut">No runs yet.</p>`,
      decs.length ? fold("dec", "Decisions", `<ul class="plain">${decs.map((d) => `<li>${esc(d.verbatim)} <span class="mut">${esc(d.writer)}, ${esc(d.source)}</span></li>`).join("")}</ul>`) : "",
      pack.length ? fold("pack", "Lab notes", pack.map((d, i) => `<details class="pack" data-key="pack-${i}"><summary>${esc(d.summary)}</summary>${d.html}</details>`).join("")) : "",
      recs.length || closed ? fold("rec", "Everything on record", `${closed ? `<p class="mut">${plural(closed, "closed task")}.</p>` : ""}<ul class="plain">${recs.map((r) => `<li>${r.id} ${esc(r.kind.replace(/_/g, " "))} at ${esc(r.stage)} <span class="mut">${esc(r.writer)}${r.run ? `, <a href="/run/${esc(r.run)}">run</a>` : ""}, ${stamp(r.created)}</span></li>`).join("")}</ul>`) : ""].join("");
  }

  project(id: string, stage = ""): string | null {
    const m = this.where(id);
    if (!m) return null;
    const big = this.severalPage(id); if (big) return big;
    const vs = this.views(), v = vs.find((x) => x.m === m)!, p = v.projects.find((x) => x.id === id), g = `/frag/project/${esc(id)}`, src = p && existsSync(m.reportFile(id)) ? readFileSync(m.reportFile(id), "utf8") : "";
    if (!p) return this.page(m.one("SELECT title FROM projects WHERE id=?", id).title, `<div data-frag="${g}/head">${this.mute(m, this.projectHead(v, id))}</div><div class="single" data-frag="${g}/needs">${this.needs(v, id)}</div><section class="rows"><h2>Runs, tasks and records</h2><div data-frag="${g}/more">${this.mute(m, this.projectMore(v, id))}</div></section>`);
    return this.page(`${p.code} ${p.title}`, `<div data-frag="${g}/top">${this.projectTop(vs, v, p, stage)}</div><div data-frag="${g}/talks">${this.projectTalks(v, id)}</div>${src ? `<div class="projp">${report(m, id, src, p.words.report === m.reportSha(id) ? p.words : {})}</div>` : ""}<div data-frag="${g}/foot">${this.projectFoot(vs, v, p)}</div><script src="/static/way.js"></script>`);
  }

  // ---------- one lab ----------
  labHref(m: Model, key: string): string {   // two factories can both have a lab with this key: then the address names the factory
    const two = this.models.filter((x) => x.ledgerProjects().some((p) => x.labKey(p.lab) === key)).length > 1; return `/lab/${encodeURIComponent(key)}${two ? `?in=${encodeURIComponent(m.cfg.name)}` : ""}`;
  }
  labByName(name: string): string { for (const m of this.models) for (const p of m.ledgerProjects()) if (p.lab && ["lab", "project", "experiment"].includes(p.kind) && m.labName(m.labKey(p.lab)) === name) return this.labHref(m, m.labKey(p.lab)); return ""; }
  labOfProject(id: string): string { const m = this.where(id), p = m?.one("SELECT lab, kind, title FROM projects WHERE id=?", id); return m && p?.kind === "lab" && p.lab && this.oneLab(this.views(), m.labKey(p.lab), m.cfg.name) ? this.labHref(m, m.labKey(p.lab)) : ""; }
  // the work of a lab: one plan for each kind of work and each list of stages. A lab that also runs experiments has two.
  oneLab(vs: View[], key: string, inn = ""): { v: View; id: string; name: string; parts: { l: Lab; plan: Plan; ps: Proj[] }[] } | null {
    for (const v of vs.filter((x) => !inn || x.m.cfg.name === inn)) {
      const found = blocks([v.m], new Map([[v.m, v.projects]])).flatMap((b) => b.labs.filter((l) => l.key === key).map((l) => ({ kind: b.kind, l }))); if (!found.length) continue;
      const own = found.filter((x) => x.kind !== "e" && x.l.items.length + x.l.done.length), use = found.some((x) => x.kind === "e") && !own.length ? found.filter((x) => x.kind === "e") : found;   // a lab that has only experiments shows no empty plan of another team
      return { v, id: found.map((x) => x.l.id).find(Boolean) || "", name: found[0].l.name, parts: use.flatMap(({ kind, l }) => groupsOf(v.m, kind, [...l.items, ...l.done]).map((w) => ({ l, ps: w.ps, plan: planOf(v.m, kind, w, this.forms()) }))) };
    }
    return null;
  }
  forms() { const by = new Map(this.models.flatMap((m) => m.forms).map((f) => [f.name, f])); for (const m of this.models) for (const f of m.forms) if (f.steps) by.set(f.name, f); return [...by.values()]; }
  labTone(vs: View[], name: string): string { return tone(blocksOf(vs), name); }

  labFragment(key: string, inn: string, part: string, vs = this.views()): string | null {
    const x = this.oneLab(vs, key, inn); if (!x) return null; const { v } = x, g = part.match(/^plan([a-z])$/), k = g ? g[1].charCodeAt(0) - 97 : -1;
    if (g) return x.parts[k] ? plan(x.parts[k].plan, x.parts[k].ps, k, !!x.parts[k].l.busy, this.labAsks(x)) : null;
    const f: Record<string, () => string> = { head: () => this.labHead(x), act: () => this.mute(v.m, this.labAct(x)), about: () => this.labAbout(x), needs: () => (x.id ? this.needs(v, x.id) : ""), now: () => this.labNow(x), projects: () => this.labProjects(x, vs), results: () => this.labResults(x), costs: () => this.labCosts(x, vs), more: () => (x.id ? this.mute(v.m, this.projectMore(v, x.id)) : "") };
    return Object.hasOwn(f, part) ? f[part]() : null;
  }
  labAsks(x: OneLab): string { const g = x.id ? x.v.asks.find((q) => q.main.project === x.id) : null; return g ? this.askOf(x.v, g.main) : ""; }
  // the name plate: whose rooms these are, and beside it what goes on in numbers
  labHead(x: OneLab): string {
    const row = x.id ? x.v.m.one("SELECT title FROM projects WHERE id=?", x.id) : null, sub = x.v.m.words.labs[x.parts[0].l.key]?.sub || String(row?.title || "").split(":").slice(1).join(":").trim(); return `<h1>${esc(x.name)}</h1>${sub ? `<p>${esc(sub)}</p>` : ""}`;
  }
  labAct(x: OneLab): string {
    const { v: { m }, id } = x, row = id ? m.one("SELECT status FROM projects WHERE id=?", id) : null; return row?.status === "active" ? `<button data-action="pause" data-project="${esc(id)}"${this.fac(m)}>Pause the lab</button>` : row?.status === "paused" ? `<button data-action="unpause" data-project="${esc(id)}"${this.fac(m)}>Take the lab up again</button>` : "";
  }
  labAbout(x: OneLab): string {
    const { v: { m }, id, parts } = x, charter = id ? String(parse(m.one("SELECT body FROM records WHERE project=? AND kind='charter' ORDER BY id DESC LIMIT 1", id)?.body).text || "").trim() : "", names = [...new Set(parts.map((p) => p.plan.form?.name || (p.plan.kind === "r" ? String(m.views.overview?.pack || TEAM.r) : TEAM[p.plan.kind])))];
    const why = parts.map((p) => p.plan.form?.purpose || "").filter((t, i, a) => t && a.indexOf(t) === i);
    return `<p>A lab of the ${names.map((n) => `<a href="/teams#${esc(n)}">${esc(teamName(n))}</a>`).join(" and the ")}. ${esc(why.join(" "))}</p>${charter ? `<details data-key="charter"><summary>Its charter, the task you gave it</summary><p class="pre">${esc(charter)}</p></details>` : ""}`;
  }
  labNow(x: OneLab): string {
    const ps = x.parts.flatMap((p) => p.ps), busy = x.parts.some((p) => p.l.busy), own = this.labAsks(x), last = Math.max(0, ...ps.map((p) => p.last)), n = (k: string) => ps.filter((p) => p.state === k).length, w = n("you"), r = n("run"), old = ps.filter((p) => p.state === "stop" && replacedBy(p)).length;
    const xs = [own ? `<a href="#ask"><b>The lab itself waits for you</b></a>` : "", w ? `<b>${w} waiting</b>` : "", busy ? "<b>looks for new work</b>" : "", r ? `<b>${r} working</b>` : "", !own && !w && !busy && !r ? `<b>Nothing runs and nothing waits for you</b>${last ? `, last run on ${longDay(last)}` : ""}` : "", n("pause") ? `${n("pause")} idle` : "", n("done") ? `${n("done")} finished` : "", n("stop") - old ? `${n("stop") - old} ended early` : "", old ? `${old} replaced` : "", ps.length ? "" : "This lab has no project yet"].filter(Boolean);
    return `<ul>${xs.map((t) => `<li>${t}</li>`).join("")}</ul>`;
  }
  labProjects(x: OneLab, vs = this.views()): string {   // each project once: where it stands, and what it asks when it waits
    const where = new Map(x.parts.flatMap((g) => g.ps.map((p): [string, string] => { const i = g.plan.place(p); return [p.id, p.state === "done" ? g.plan.end : g.plan.kind === "e" ? STAGES.e[p.at].name : g.plan.stops[i]?.name || p.stage]; }))), live = new Map(this.front(vs).live.map((s) => [s.id, s])), ps = ranked(x.parts.flatMap((p) => p.ps)), CLS = { you: "need", run: "run", pause: "", stop: "", done: "" };
    return `<h2>Projects</h2>${ps.length ? `<ol class="lp">${ps.map((p) => { const q = live.get(p.id), ask = q?.need ? q : null; return `<li><a class="${CLS[p.state]}" href="/project/${esc(p.id)}"><b>${esc(p.code)}</b><span>${esc(p.title)}</span><small><b>${ask?.type === "fault" ? "Failed, " : ""}${esc(ask?.type === "fault" ? stateWord(p) : stateWord(p)[0].toUpperCase() + stateWord(p).slice(1))}</b>${p.state === "done" ? "" : ` at ${esc(where.get(p.id) || "")}`}</small><em>${p.runs ? esc(spent(p.cost)) : "no run"}</em>${ask ? `<span class="q1">${esc(ask.ask)}${sign(ask.level, true)}</span>` : ""}</a></li>`; }).join("")}</ol>` : `<p class="none">No project yet. The lab starts one when it has a question or a product that passed its review.</p>`}`;
  }
  labResults(x: OneLab): string {
    const ids = new Set(x.parts.flatMap((p) => p.ps.map((q) => q.id))), rs = this.rows([x.v]).filter((r) => ids.has(r.id) && r.answer).sort((a, b) => (b.finished || b.last) - (a.finished || a.last));
    return `<h2>Results</h2>${rs.length ? `<ol class="newest">${rs.map((r) => `<li><a href="${esc(r.href)}"><span>${esc(r.answer)}</span><small>${esc(r.code)}, ${esc(r.topic || r.title)}${unanswered(r.outcome) ? ", no answer" : r.evidence ? `, ${esc(r.evidence)} evidence` : ""}</small></a></li>`).join("")}</ol>` : `<p class="none">No project of this lab has a result yet.</p>`}`;
  }
  labCosts(x: OneLab, vs = this.views(), now = Date.now() / 1000): string {
    const m = x.v.m, ids = [...x.parts.flatMap((p) => p.ps.map((q) => q.id)), ...(x.id ? [x.id] : [])], d = new Date(now * 1000), t = this.labTone(vs, x.name);
    return labMoney(book([x.v], { m, ids }), now, new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000, dayStart(now, -6), x.name, (p) => (p.inProject ? { key: p.project, name: `${p.code} ${p.title}`, href: `/project/${p.project}`, tone: t } : { key: "", name: "The lab itself", tone: t }));
  }
  lab(key: string, inn = "", stage = ""): string | null {
    const vs = this.views(), x = this.oneLab(vs, key, inn); if (!x) return null; const { v, id, parts } = x, u = (p: string) => `/frag/lab/${encodeURIComponent(key)}/${p}${inn ? `?in=${encodeURIComponent(inn)}` : ""}`, part = (p: string) => this.labFragment(key, inn, p, vs) || "", want = stage.match(/^(\d)\.(lab|\d{1,2})$/), box = (p: string, cls: string) => `<section class="tile ${cls}" id="${p}" data-frag="${esc(u(p))}">${part(p)}</section>`;
    const crumb = ((q) => (q ? `<a href="/project/${esc(q.project)}">${esc(q.title)}</a> / ${esc(x.name)}` : esc(x.name)))(v.m.partOf(parts[0].l.key)), div = (p: string, cls = "") => `<div${cls ? ` class="${cls}"` : ""} data-frag="${esc(u(p))}">${part(p)}</div>`;
    return this.page(x.name, `<div class="labp ${this.labTone(vs, x.name)}"><div class="lab-top"><p class="crumb"><a href="/">Overview</a> / ${crumb}</p>${div("act", "act")}</div><div data-frag="/frag/alarm">${this.alarm(vs)}</div>
      <header class="lab-plate">${div("head")}${div("now", "lab-now")}</header>${parts.map((p, i) => { const w = want && Number(want[1]) === i ? want[2] : "", n = parts.length > 1 ? `${p.plan.form ? teamName(p.plan.form.name) : TEAM[p.plan.kind]}${p.plan.mode && parts.some((q, j) => j !== i && q.plan.kind === p.plan.kind) ? `, ${p.plan.mode} projects` : ""}` : "";
        return `<section class="way1 n${size(p.plan)}" data-way aria-label="How the work goes${n ? `: ${esc(n)}` : ""}"><h2 class="${n ? "lab-part" : "vh"}">${n ? esc(n) : "How the work goes"}</h2><div data-frag="${esc(u(`plan${String.fromCharCode(97 + i)}`))}">${plan(p.plan, p.ps, i, !!p.l.busy, this.labAsks(x), w)}</div>${sheets(p.plan, i, DOCS, w)}${KEY(p.plan)}<div class="lab-how">${i ? "" : div("about")}<div>${HOW(p.plan)}${SOURCE(p.plan)}</div></div></section>`; }).join("")}
      <div class="single" id="ask" data-frag="${esc(u("needs"))}">${part("needs")}</div><div class="lab-two">${box("projects", "")}${box("results", "")}</div>${box("costs", "cost1")}${id ? `<section class="rows"><h2>Runs of the lab itself</h2><div data-frag="${esc(u("more"))}">${part("more")}</div></section>` : ""}</div><script src="/static/lab.js" defer></script>`);
  }

  // ---------- the money ----------
  money(days = ""): string {
    const vs = this.views(), now = Date.now() / 1000, key = PERIODS.some((p) => p.key === days) ? days : "all", labs = blocksOf(vs), at = new Map<string, { key: string; name: string; href: string; tone: string }>();
    const mid = (p: Paid) => { const k = `${p.factory}/${p.labKey || p.lab}`; let x = at.get(k); if (!x) at.set(k, (x = { key: k, name: p.lab, href: p.labKey && this.oneLab(vs, p.labKey, p.factory) ? this.labHref(this.models.find((m) => m.cfg.name === p.factory)!, p.labKey) : "", tone: labs.some((l) => l.name === p.lab) ? tone(labs, p.lab) : "" })); return x; };
    return layout("Money", moneyPage(book(vs), key, since(key, now), now, mid), "/money", this.bar(vs), false, Math.max(...this.models.map((m) => m.lastRead)));
  }

  // ---------- the teams ----------
  teams(): string {
    const vs = this.views(), forms = this.forms(), labs = blocksOf(vs), of = (n: string): LabLink[] => vs.flatMap((v) => [...new Set(blocks([v.m], new Map([[v.m, v.projects]])).filter((b) => (b.kind === "e" ? "experiment" : String(v.m.views.overview?.pack || TEAM[b.kind])) === n).flatMap((b) => b.labs.map((l) => l.key)))].flatMap((key) => { const x = this.oneLab([v], key), mine = x?.parts.filter((p) => (p.plan.kind === "e" ? "experiment" : String(v.m.views.overview?.pack || TEAM[p.plan.kind])) === n) || []; if (!x || !mine.length) return []; const ps = mine.flatMap((p) => p.ps), k = (s: string) => ps.filter((p) => p.state === s).length; const own = v.m.partOf(key), whole = own && this.several().find((p) => p.id === own.project), st = whole && S.stateOf(whole, this.look(vs)); if (own?.now === false) return [];
      return [{ name: x.name, href: this.labHref(v.m, key), tone: tone(labs, x.name), wait: whole ? Number(st === "you") : k("you"), run: whole ? Number(st === "run") : k("run") }]; }));
    const KIND = { research: "r", experiment: "e", software: "s", discovery: "d" } as Record<string, Kind>, ORDER = ["discovery", "research", "software", "experiment"], names = [...new Set([...(forms.length ? forms.map((f) => f.name) : ORDER), ...vs.filter((v) => !S.isSeveral(v.m)).map((v) => String(v.m.views.overview?.pack || "")).filter(Boolean)])], at = (n: string) => (ORDER.indexOf(n) + 1 || 99);
    const plugs = names.sort((a, b) => at(a) - at(b) || (a < b ? -1 : 1)).map((name): Plug => { const f = forms.find((y) => y.name === name), k = Object.hasOwn(KIND, name) ? KIND[name] : null, run = this.models.find((m) => m.views.overview?.pack === name)?.views.overview?.stages, known = k && STAGES[k].map((s) => s.name), keys = Object.values(run || {})[0] as string[] | undefined;
      const steps = f?.steps?.filter((s) => !s.modes || !f.modes || s.modes.includes(f.modes[0])).map((s) => s.label);
      return { name, profile: profileOf(f?.profile), purpose: f?.purpose || "", problem: f?.problem || "", inside: !!f?.steps && f.startable === false, labs: of(name), judged: f?.questions ? f.questions.filter((q) => q.judges === true).map((q) => String(q.when)) : null, own: (f?.questions || []).filter((q) => q.judges !== true).length, more: (f?.steps || []).filter((s) => s.modes && f!.modes && !s.modes.includes(f!.modes[0])).map((s) => s.label), twice: k === "e" && !!f?.steps && twice(f), stages: k && (k !== "e" || !f?.steps || twice(f)) ? known! : steps || known || (keys || []).map((s) => { const t = s.replace(/^\d+[-_ ]*/, "").replace(/[-_]/g, " "); return t[0]?.toUpperCase() + t.slice(1); }) }; });
    return this.page("Teams", teamPage(plugs, forms.length > 0), "/teams");
  }

  // ---------- one file of a study ----------
  file(id: string, rel: string): string | null {
    const m = this.where(id), src = m && doc(m, id, rel), p = m && this.views().find((x) => x.m === m)!.projects.find((x) => x.id === id);
    if (!m || typeof src !== "string") return null;
    return this.page(rel, `<div class="projp"><header class="phead"><div><p class="crumb"><a href="/">Overview</a> / <a href="/project/${esc(id)}#context">${esc(p?.code || id)}</a> / ${esc(rel)}</p><h1>${esc(rel.split("/").pop())}</h1><p>Written by the agents of this project. Read only.</p></div></header>${docBody(rel, src)}</div>`);
  }

  // ---------- one run ----------
  run(id: string): string | null {
    if (!RUN_ID.test(id)) return null;
    const sql = `SELECT u.*, ${PAUSED} AS paused, t.project, t.type, t.stage FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=?`, m = this.models.find((x) => x.one(sql, id)), r = m?.one(sql, id);
    if (!m || !r) return null;
    const dir = join(m.cfg.runs, id), read = (f: string, max = 200_000) => (existsSync(join(dir, f)) ? readFileSync(join(dir, f), "utf8").slice(0, max) : "");
    let blocked = 0;
    const calls = read("canary.log").split("\n").filter(Boolean).slice(0, 300).map((l) => {
      try { const c = JSON.parse(l); if (c.decision === "block") blocked++; return `<li>${esc(c.tool)} ${esc(c.target)}${c.decision === "block" ? ` <span class="bad">blocked</span>` : ""} <span class="mut">${esc(c.why || "")}</span></li>`; }
      catch { return `<li>${esc(l.slice(0, 200))}</li>`; }
    });
    const tooling = parse(r.tooling), out = parse(r.structured), counts = Object.entries(parse(r.tool_calls)).filter(([, n]) => typeof n === "number").sort((a: any, b: any) => b[1] - a[1]);
    const trace = createHash("sha256").update(id).digest("hex").slice(0, 32), open = langfuse(m.cfg, "traces", trace), lf = open ? `<a href="${esc(open)}" rel="noreferrer">Open this run in Langfuse</a>` : `Langfuse trace id ${trace}`;
    const tries = m.all(`SELECT u.id, CASE WHEN ${PAUSED} THEN 'paused' ELSE u.outcome END AS outcome FROM runs u WHERE u.task=? ORDER BY u.started, u.id`, r.task), k = tries.findIndex((t) => t.id === id) + 1;
    const beside = (op: string, d: string) => m.one(`SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND (u.started ${op} ? OR (u.started=? AND u.id ${op} ?)) ORDER BY u.started ${d}, u.id ${d} LIMIT 1`, r.project, r.started, r.started, id)?.id;
    const prev = beside("<", "DESC"), next = beside(">", "ASC"), v = this.views().find((x) => x.m === m)!, p = v.projects.find((x) => x.id === r.project);
    const verdict = typeof out.verdict === "string" ? out.verdict : "", findings = Array.isArray(out.findings) ? out.findings : [], others = Object.fromEntries(Object.entries(out).filter(([key]) => !["handoff", "verdict", "findings"].includes(key)));
    const fold = (key: string, title: string, body: string) => `<details class="fold" data-key="${key}"><summary>${title}</summary>${body}</details>`, role = String(r.role).replace(/_/g, " ");
    return this.page(`Run of ${r.role}`, `<div${r.ended ? "" : " data-live-run"}></div><div class="projp"><header class="phead"><div><p class="crumb"><a href="/">Overview</a> / <a href="/project/${esc(r.project)}">${esc(p?.code || r.project)}</a> / run</p><h1>${esc(role[0]?.toUpperCase() + role.slice(1))}: ${r.outcome === "passed" ? verdictOf(r) || "done" : r.paused ? "paused" : r.outcome ? "failed" : "running"}</h1><p>${stamp(r.started)}. ${r.ended ? dur(r.ended - r.started) : `<time data-since="${Number(r.started)}">${span(Date.now() / 1000 - r.started)}</time> so far`}. ${r.cost_usd === null ? (r.ended ? "Cost not known." : "The cost is known when it ends.") : `${esc(usd(r.cost_usd))}.`}${tries.length > 1 ? ` Try ${k} of ${tries.length} for this task.` : ""}</p>${open ? `<p>${lf}</p>` : ""}</div><nav class="act" aria-label="Runs of this project">${prev ? `<a class="btn" href="/run/${esc(prev)}">Earlier run</a>` : ""}${next ? `<a class="btn" href="/run/${esc(next)}">Later run</a>` : ""}</nav></header>
      ${r.outcome && r.outcome !== "passed" ? `<section class="band"><h2>${r.paused ? "Why it stopped" : "What broke"}</h2><div><p class="say">${esc(broke(r))}</p>${r.reason ? fold("why", "The exact message", `<pre>${esc(r.reason)}</pre>`) : ""}</div></section>` : r.reason ? `<p class="mut">${esc(firstLine(r.reason, 400))}</p>` : ""}
      ${tries.length > 1 ? `<p class="facts">${tries.map((t, i) => (t.id === id ? `<b>Try ${i + 1}</b>` : `<a href="/run/${esc(t.id)}">Try ${i + 1}, ${esc(t.outcome || "running")}</a>`)).join(" ")}</p>` : ""}
      ${out.handoff || verdict || findings.length ? `<section class="band"><h2>What it reported</h2><div>${verdict ? `<p class="say">Verdict: ${esc(verdictOf(r) || verdict)}</p>` : ""}${out.handoff ? `<p class="pre">${esc(out.handoff)}</p>` : ""}${findings.length ? `<ol class="findings">${findings.map((x: any) => `<li>${x?.severity ? `<b>${esc(x.severity)}.</b> ` : ""}${esc(x?.issue ?? (typeof x === "string" ? x : JSON.stringify(x)))}${x?.fix ? `<p class="mut">Fix: ${esc(x.fix)}</p>` : ""}</li>`).join("")}</ol>` : ""}</div></section>` : ""}
      <section class="band"><h2>Behind it</h2><div>${Object.keys(others).length ? fold("out", "Other result fields", `<pre>${esc(JSON.stringify(others, null, 2).slice(0, 20000))}</pre>`) : ""}${calls.length ? fold("calls", `${plural(calls.length, "tool call")}${blocked ? `, ${blocked} blocked` : ""}`, `<ul class="plain mono">${calls.join("")}</ul>`) : ""}${fold("raw", "Raw details", `<div class="wide" tabindex="0" role="group" aria-label="Table"><table class="kv"><tbody>${[
        ["Run", `${esc(id)}, ${esc(r.type)} at ${esc(r.stage)}, task ${esc(r.task)}`], ["Outcome", `${esc(r.outcome || "running")} ${esc(r.failure_class || "")}`], ["Model", `${esc(r.model || "")}, ${esc(r.turns ?? "?")} turns, ${money(r.cost_usd)}`], ["Tokens", `${esc(r.tokens || "")} ${esc(r.partial_tokens || "")}`], ["Tools", counts.map(([n, c]) => `${esc(n)} ${c}`).join(", ")],
        ["Started, ended (UTC)", `${when(r.started)} to ${when(r.ended)}`], ["Tooling", `claude ${esc(tooling.claude_version)}, tools ${esc((Array.isArray(tooling.tools_allowed) ? tooling.tools_allowed : []).join(", "))}, settings ${esc(tooling.settings_sha)}, guard ${esc(tooling.guard_sha)}`], ["Code and inputs", `code ${esc(r.code_sha)}, prompt ${esc(r.prompt_sha)}, input ${esc(r.input_sha)}, result ${esc(r.result_sha)}`],
        ["Context records", esc(r.context_records)], ["Files", `${esc(r.files_changed)}, base ${esc(r.base_sha)}, commit ${esc(r.commit_sha)}, merged ${esc(r.merged)}`], ["Records written", m.all("SELECT id, kind FROM records WHERE run=?", id).map((x) => `${x.id} ${esc(x.kind)}`).join(", ")], ["Telemetry", lf]].map(([a, b]) => `<tr><th>${a}</th><td>${b}</td></tr>`).join("")}</tbody></table></div>`)}</div></section></div>`);
  }

  spec(): string {
    // the spec page as written by the live-spec skill; its own inline script does not run under the CSP
    const file = this.main.cfg.spec;
    if (!file) return this.page("Specification", `<p>No specification is set. Name an HTML file in FACTORY_SPEC, or as "spec" in config.json.</p>`);
    if (!existsSync(file)) return this.page("Specification", `<p class="bad">Spec file not found: ${esc(file)}</p>`);
    // no action script on this page, and no meta refresh or other http-equiv tag from the file
    // every meta tag goes (the page needs none): the pattern skips ">" inside quoted attribute values
    const html = readFileSync(file, "utf8").replace(/<meta\b(?:[^>"']|"[^"]*"|'[^']*')*>/gi, "");
    const boot = `<script src="/static/vendor/mermaid.min.js"></script><script src="/static/spec-boot.js"></script><script src="/static/spec-live.js"></script>`;
    return html.includes("</body>") ? html.replace("</body>", `${boot}</body>`) : html + boot;
  }
}

type Button = { choice: string; label: string; help?: string; note?: string; confirm?: string };
type OneLab = NonNullable<ReturnType<Pages["oneLab"]>>;
// The labs in the order of the drawing: it gives each one its colour. A lab of an earlier team of a project is not drawn (state.ts), so it comes last
const blocksOf = (vs: View[]) => {
  const all = vs.flatMap((v) => blocks([v.m], new Map([[v.m, v.projects]])).flatMap((b) => b.labs.map((l) => ({ l, kind: b.kind, of: `${v.m.cfg.name}/${l.key}`, over: v.m.partOf?.(l.key)?.now === false }))));
  return [false, true].flatMap((over) => turns(all.filter((x) => x.over === over), (x) => x.kind, (x) => x.of)).map((x) => x.l);
};
function parse(s: unknown): any {   // an object from a ledger column, or {} when it is missing or broken
  try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; }
}
function bold(s: string): string { const i = s.indexOf(". "), j = i < 0 ? s.length : i + 1; return `<b>${esc(s.slice(0, j))}</b>${esc(s.slice(j))}`; }
