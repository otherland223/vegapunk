// Projects with a plan: one team works on it, or more than one, each after the other in a lab of its own, and you decide between two teams.
// Everywhere on the page such a project is one ordinary project, in the lab of the team that works on it now and with the stages of that team
// (placeOf). When there is more than one team, a mark behind its code says so (views/teams.ts), and the display area shows the whole way.
// The plan comes from `factory view overview` of the project ledger (factory/core/views.py): the states and the costs are worked out there
// and nowhere else. The jobs themselves stand in the ledgers of their teams. Every value is escaped here.
import { ago } from "./now.ts";
import { createHash } from "node:crypto";
import { lstatSync, readFileSync } from "node:fs";
import { basename, join } from "node:path";
import { costBar } from "./bar.ts";
import { dur, esc, longDay, plural, rounds, span } from "./html.ts";
import { tile, type Leg } from "../views/kit.ts";
import type { Stage } from "../views/kit.ts";
import { codeOf, DONE, opening, SEVERAL, STAGES, type Kind, type Model, type Part, type Proj, type State } from "./model.ts";
import { stagesOf } from "./state.ts";
import { docBody } from "./story.ts";
import { signOf } from "./way.ts";

export type Turn = { step: number; round: number; team: string; lab: string; state: "missing" | "working" | "ready" | "failed" | "unknown"; why: string; spent: number | null; estimated: number; jobs: { id: string; status: string; stage: string }[] };
export type Package = { step: number; round: number; folder: string; sha256: string; from: { team: string; study: string } };
export type Asked = { project: string; record: number; short: string; options: string[]; command: string };
export type Project = { id: string; code: string; title: string; status: string; goal: string; teams: string[]; limit: number; spent: number; turns: Turn[]; packages: Package[]; questions: Asked[]; m: Model; all: Model[] };   // all: the ledgers of this page, for what a team has really spent
export type Job = { stages: ("past" | "now" | "next")[]; at: string; runs: number; back: number; time: number };   // at: the stage where it stands, "" when it is done. time: seconds of work of its agents
export type Look = { asks: (id: string) => boolean; runs: (id: string) => boolean; href: (id: string) => string; job: (id: string) => Job | null; ask: (id: string) => { short: string; since: number } | null };   // what the other ledgers say about a job or its lab. href "": no page here

export const isSeveral = (m: Model) => m.views?.overview?.pack === SEVERAL;
export function projectsOf(models: Model[]): Project[] {
  const used = new Set<string>(), codeFor = (id: string) => { const c = codeOf(id).replace(/[^A-Z0-9]+$/, ""); let out = c; for (let i = 2; used.has(out); i++) out = c.slice(0, 5) + i; used.add(out); return out; };
  return models.filter(isSeveral).flatMap((m) => m.ledgerProjects().filter((p) => p.plan).map((p): Project => ({ id: p.id, code: m.words.projects[p.id]?.code || codeFor(p.id), title: String(p.title || p.id), status: p.status, goal: String(p.plan.goal || ""), teams: p.plan.teams || [],
    limit: Number(p.plan.limit) || 0, spent: Number(p.plan.spent) || 0, turns: (p.plan.steps || []).map((t: Turn) => ({ ...t, jobs: [...t.jobs, ...fresh(models, t)] })), packages: p.plan.packages || [], questions: p.plan.questions || [], m, all: models })));
}
// A job that the ledger of the team has already and the plan does not name yet: the plan is read a moment later. The lab was made for this project, so the job is its own
const fresh = (models: Model[], t: Turn): Turn["jobs"] => models.filter((m) => !isSeveral(m) && m.views?.overview?.pack === t.team).flatMap((m) => m.ledgerProjects().filter((x) => x.lab === t.lab && !["lab", "meta"].includes(x.kind) && !t.jobs.some((j) => j.id === x.id)).map((x) => ({ id: x.id, status: String(x.status), stage: String(x.stage || "") })));
export const teamWord = (t: string) => { const s = t.replace(/[_-]+/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
export const present = (p: Project): Turn | undefined => p.turns[p.turns.length - 1];
export function partOf(models: Model[], m: Model, lab: string): Part | null {   // the project that a lab was made for
  for (const p of projectsOf(models)) for (const t of p.turns) if (t.lab === lab && t.team === m.views.overview?.pack) return { project: p.id, code: p.code, title: p.title, team: teamWord(t.team), step: t.step, round: t.round, now: t === present(p) };
  return null;
}
// the project behind an id: its own one, a job of it, or a lab that was made for it
export function owners(models: Model[]): Map<string, Project> {
  const out = new Map<string, Project>(); for (const p of projectsOf(models)) { out.set(p.id, p); for (const t of p.turns) { for (const j of t.jobs) out.set(j.id, p); for (const l of labsOf(p, t)) out.set(l, p); } } return out;
}
const homeOf = (p: Project, t: Turn) => p.all.find((m) => !isSeveral(m) && m.views.overview?.pack === t.team && m.ledgerProjects().some((x) => x.lab === t.lab)) || null;   // the ledger of the team, when this page reads it
const labsOf = (p: Project, t: Turn): string[] => homeOf(p, t)?.ledgerProjects().filter((x) => x.kind === "lab" && x.lab === t.lab).map((x) => x.id) || [];
export const jobsOf = (p: Project) => p.turns.flatMap((t) => t.jobs.map((j) => j.id));
export const inside = (p: Project) => [...p.turns.map((t) => t.lab), ...jobsOf(p)];   // its labs and its jobs
export const unread = (p: Project, look: Look) => p.questions.filter((q) => q.project !== p.id && !look.href(q.project));   // open questions in a ledger that this page does not read
// A stored text names a job by its id. A reader gets words for it, and only where the text is shown: what an answer sends stays as it is stored
export function named(p: Project, text: string): string {
  const say = new Map<string, string>(); for (const t of p.turns) { const w = `the ${t.team.replace(/[_-]+/g, " ")} job${p.turns.some((x) => x.step === t.step && x.round > 1) ? ` of round ${t.round}` : ""}`; for (const id of [...t.jobs.map((j) => j.id), t.lab]) if (id) say.set(id, w); }
  const ids = [...say.keys()].sort((a, b) => b.length - a.length).map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")); if (!ids.length) return text;
  return text.replace(new RegExp(`(?:\\b[Tt]he )?(?:\\b(?:job|lab) )?(?<![\\w/-])(${ids.join("|")})(?![\\w/-])`, "g"), (_, id, at) => (at === 0 || /[.?!:]\s$/.test(text.slice(0, at)) ? say.get(id)!.replace("the", "The") : say.get(id)!)).replace(/ USD \./g, " USD.");
}

// ---------- where it stands: the lab of the present team, and the stages of this team ----------
export const TEAMS: Record<string, Kind> = { discovery: "d", research: "r", software: "s", experiment: "e", experiments: "e" };
export type Place = { m: Model | null; job: Proj | null; kind: Kind; team: string; lab: string; name: string; stages: Stage[]; keys: string[]; at: number; first: number };   // at: its place in stages. first: how many of the stages in front are none of the team, because the job does not exist yet
// @relation(SF-PRJ-010, scope=range_start)
export function placeOf(p: Project, projects: Proj[]): Place {   // projects: all jobs that this page knows
  const t = present(p), team = t?.team || p.teams[0] || "", m = t ? homeOf(p, t) : null, kind = TEAMS[team] || "r", ref = t?.jobs[t.jobs.length - 1], job = projects.find((x) => x.id === ref?.id) || null, known = !!m || Object.hasOwn(TEAMS, team);
  const g = m ? stagesOf(m, kind, job?.mode || Object.keys(m.views.overview?.stages || {})[0] || "") : { stages: known ? [...STAGES[kind].map((s): Stage => ({ name: s.name, sign: s.sign as Stage["sign"] })), { name: DONE[kind], sign: "rest" } as Stage] : [{ name: teamWord(team), sign: "" } as Stage, { name: "Finished", sign: "rest" } as Stage], keys: [] as string[] };
  const out = { m, job, kind, team, lab: t?.lab || p.id, name: m && t ? m.labName(t.lab) : `${opening(p.title, 24)}, ${teamWord(team)}`, keys: g.keys }, end = g.stages.length - 1, put = (i: number, name: string): Stage[] => [...g.stages.slice(0, i), { name, sign: "desk" }, ...g.stages.slice(i)];
  if (p.status === "reported") return { ...out, stages: g.stages, at: end, first: 0 };
  if (t?.state === "ready") return t.step === p.teams.length ? { ...out, stages: g.stages, at: end, first: 0 } : { ...out, stages: put(end, "You decide"), at: end, first: 0 };   // its work is done, and the next team starts only when you say so
  if (!ref) return { ...out, stages: put(0, t && t.state !== "missing" ? "Reads the goal" : "Not started yet"), at: 0, first: 1 };
  const i = g.keys.length ? g.keys.indexOf(ref.stage) : job ? job.at : Number.parseInt(ref.stage); return { ...out, stages: g.stages, at: Math.max(0, Math.min(end, i || 0)), first: 0 };
}
// @relation(SF-PRJ-010, scope=range_end)
// "Tests, stage 3 of 6", or the words of a place that is no stage of the team
export const stageSay = (q: Place) => { const n = q.stages.length - 1 - q.first, own = q.at >= q.first && q.at < q.stages.length - 1 && q.stages[q.at].name !== "You decide"; return own ? `${q.stages[q.at].name}, stage ${q.at - q.first + 1} of ${n}` : q.stages[q.at].name; };

// ---------- what it has cost ----------
// The ledger of the projects counts a task that runs with the most it may cost. What was really spent stands in the ledger of the team.
export function paid(p: Project, t: Turn): { spent: number | null; held: number; open: boolean } {   // held: counted, but not spent. open: a task that runs holds it. spent null: not known
  const m = homeOf(p, t); if (!m) return { spent: t.spent, held: 0, open: false };
  const per = m.stats.perProject(), xs = [...t.jobs.map((j) => j.id), ...labsOf(p, t)].map((id) => per.get(id)?.cost).filter((c) => !!c), known = xs.reduce((a, c) => a + c.known, 0), lost = xs.reduce((a, c) => a + c.unknown, 0), held = t.spent === null ? 0 : Math.max(0, t.spent - known);
  return { spent: known, held: held < 0.005 ? 0 : held, open: !lost };
}
export const spentBy = (p: Project) => p.turns.reduce((a, t) => a + (paid(p, t).spent || 0), 0);
// the teams of the mark, only when there is more than one
export function legsOf(p: Project): Leg[] | undefined {
  if (p.teams.length < 2) return undefined; const at = present(p)?.step || 1;
  return p.teams.map((team, i): Leg => { const ts = p.turns.filter((t) => t.step === i + 1); return { name: teamWord(team), kind: TEAMS[team] || "", state: i + 1 < at || p.status === "reported" ? "past" : i + 1 === at ? "now" : "later", cost: ts.length ? ts.reduce((a, t) => a + (paid(p, t).spent || 0), 0) : null }; });
}
export const mark = (ls: Leg[] | undefined) => (ls ? `<span class="legs"><svg viewBox="0 0 ${ls.length * 18 - 2} 16" width="${ls.length * 18 - 2}" height="16" aria-hidden="true">${ls.map((l, i) => tile(l, i * 18 + 0.5, 0.5, 15)).join("")}</svg>${ls.length} teams</span>` : "");
const cents = (v: number) => `$${v >= 100 ? Math.round(v).toLocaleString("en-US") : v.toFixed(2)}`;

export function stateOf(p: Project, look: Look): State {
  if (p.status === "reported") return "done";
  if (p.status !== "active") return "stop";
  return look.asks(p.id) || inside(p).some(look.asks) || unread(p, look).length ? "you" : inside(p).some(look.runs) ? "run" : "pause";
}

// ---------- the way: one stop for each team, and your decision between two of them ----------
export type Stop = { team: string; step: number; state: "past" | "now" | "later" | "bad"; word: string; turns: Turn[]; you: boolean };
type Said = { step: number; round: number; answer: string; note: string; t: number };
const ANSWER: Record<string, string> = { build: "Go on", "change direction": "Change direction", stop: "Stop" };

export function decisions(p: Project): Said[] {   // what you answered between two teams. A question that the program closed itself is no decision
  return p.m.all("SELECT r.body, d.created FROM records r JOIN decisions d ON d.record=r.id WHERE r.project=? AND r.kind='interaction_point' ORDER BY d.id", p.id).flatMap((r) => {
    let b: any; try { b = JSON.parse(r.body); } catch { return []; }
    return /^(handover|step_failed):/.test(String(b?.action)) && b.answer ? [{ step: Number(b.step), round: Number(b.round), answer: String(b.answer), note: String(b.note || ""), t: Number(r.created) }] : [];
  });
}
export function stops(p: Project, look: Look): Stop[] {
  const at = Math.max(1, ...p.turns.map((t) => t.step)), over = p.status !== "active";
  return p.teams.map((team, i) => {
    const step = i + 1, turns = p.turns.filter((t) => t.step === step), t = turns[turns.length - 1], you = !!t && step === at && [t.lab, ...t.jobs.map((j) => j.id)].some(look.asks);
    if (!t) return { team, step, turns, you: false, state: "later", word: over ? "Did not start" : "Later" };
    if (t.state === "ready") return { team, step, turns, you, state: "past", word: "Done" };
    if (over) return { team, step, turns, you, state: "bad", word: "Stopped" };
    if (t.state === "failed" || t.state === "unknown") return { team, step, turns, you, state: "bad", word: t.state === "failed" ? "No result" : "Not known" };
    return { team, step, turns, you, state: "now", word: you ? "Asks you" : t.state === "missing" ? "Starts next" : [t.lab, ...t.jobs.map((j) => j.id)].some(look.runs) ? "Works now" : "Waits for its next run" };
  });
}
const waitsAfter = (p: Project, s: Stop, look: Look) => p.status === "active" && look.asks(p.id) && s.step === Math.max(1, ...p.turns.map((t) => t.step));

export const spentOf = (p: Project) => `${cents(spentBy(p))} of ${cents(p.limit)}`;

// the whole way, for the display area: each team with how it stands and what it cost, and your decision between two of them
const stageBar = (q: Place) => `<span class="sbar" aria-hidden="true"><span>${q.stages.slice(q.first, -1).filter((g) => g.name !== "You decide").map((_, i) => `<i class="${i + q.first < q.at ? "past" : i + q.first === q.at ? "now" : "next"}"></i>`).join("")}</span></span>`;
export function way(p: Project, look: Look, q: Place): string {
  const ss = stops(p, look), said = decisions(p), legs = legsOf(p), sign = (s: Stop, i: number) => (legs ? `<svg viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">${tile(legs[i], 0.5, 0.5, 15)}</svg>` : TEAMS[s.team] ? signOf(TEAMS[s.team]) : "");
  return `<ol class="ways">${ss.map((s, i) => { const cost = s.turns.reduce((a, t) => a + (paid(p, t).spent || 0), 0), d = said.filter((x) => x.step === s.step).pop(), last = i === ss.length - 1, on = s.state === "now" || s.state === "bad", open = waitsAfter(p, s, look);
    return `<li class="${s.state}${s.you ? " yours" : ""}">${sign(s, i)}<p><b>${esc(teamWord(s.team))}</b> ${esc(on ? `${s.word}. ${stageSay(q)}` : s.word)}</p><em>${s.turns.length ? cents(cost) : ""}</em>${on ? stageBar(q) : ""}</li>${last && !open ? "" : `<li class="${open ? "yours" : d ? "past" : "later"}"><i></i><p><b>You</b> ${open ? "decide now" : d ? esc((ANSWER[d.answer] || d.answer).toLowerCase()) : "decide"}</p></li>`}`; }).join("")}</ol>`;
}

// the large way of the page of one project: a room for each team with its plate, and yours between two of them
const stageLine = (j: Job) => { const at = j.stages.indexOf("now"), n = j.stages.length; return `<p class="sbar"><span aria-hidden="true">${j.stages.map((x) => `<i class="${x}"></i>`).join("")}</span>${at < 0 ? `All ${n} stages` : `Stage ${at + 1} of ${n}, ${esc(j.at)}`}</p>`; };
export function path(p: Project, look: Look): string {
  const ss = stops(p, look), said = decisions(p), own = p.status === "active" && look.asks(p.id), one = (s: Stop) => {
    const kind = TEAMS[s.team], many = s.turns.length > 1, state = s.state === "past" ? "done" : s.state === "later" ? "later" : s.you ? "wait" : s.state === "bad" ? "ended" : "work";
    const turn = (t: Turn) => { const js = t.jobs.map((j) => look.job(j.id)).filter((x): x is Job => !!x), sum = (f: (j: Job) => number) => js.reduce((a, j) => a + f(j), 0);
      const link = t.jobs.length ? t.jobs.map((j) => (look.href(j.id) ? `<a href="${esc(look.href(j.id))}">Open its job</a>` : "")).join(" ") || "Its job has no page here" : look.href(t.lab) ? `<a href="${esc(look.href(t.lab))}">Its lab</a> has no job yet` : t.state === "missing" ? "Its lab is made at the next pass" : "No job yet";
      const cost = paid(p, t).spent, facts = [cost === null || !cost && !t.jobs.length ? "" : `<b>${cents(cost)}</b>`, sum((j) => j.runs) ? plural(sum((j) => j.runs), "run") : "", rounds(sum((j) => j.back)), sum((j) => j.time) ? dur(sum((j) => j.time)) : ""].filter(Boolean);
      return { head: `${many ? `<b>Round ${t.round}.</b> ` : ""}<span>${link}</span>`, body: `${js.map(stageLine).join("")}${facts.length ? `<p class="fx">${facts.map((x) => `<span>${x}</span>`).join(" ")}</p>` : ""}${t.why ? `<p class="mut">${esc(named(p, t.why))}</p>` : ""}` }; };
    const turns = s.turns.map(turn), word = `<strong>${esc(s.word)}</strong>`;
    return `<li class="rm tm ${state}"${!own && ["wait", "work"].includes(state) ? ' aria-current="step"' : ""}><header class="npl team0">${kind ? signOf(kind) : ""}${p.teams.length > 1 ? `<p class="nth">Team ${s.step} of ${p.teams.length}</p>` : ""}<h3>${esc(teamWord(s.team))}</h3></header><div class="in1">${turns.length ? turns.map((t, i) => `<div><p class="t">${i === turns.length - 1 ? `${word} ` : ""}${t.head}</p>${t.body}</div>`).join("") : `<p class="t">${word}</p>`}</div></li>`; };
  const between = (s: Stop) => { const mine = said.filter((d) => d.step === s.step), open = waitsAfter(p, s, look), last = s.step === p.teams.length, q = open ? look.ask(p.id) : null;
    if (!open && !mine.length && (last || p.status !== "active")) return "";
    return `<li class="rm yo ${open ? "wait" : mine.length ? "done" : "later"}"${open ? ' aria-current="step"' : ""}><div class="in1"><h3>You</h3>${mine.map((d) => `<p><b>${esc(ANSWER[d.answer] || d.answer)}</b> <small>${longDay(d.t)}</small></p>${d.note ? `<q>${esc(d.note)}</q>` : ""}`).join("")}${open ? `<p class="t"><strong>Your turn${q?.since ? ` for ${span(Date.now() / 1000 - q.since)}` : ""}</strong></p>${q ? `<p>${esc(q.short)}</p>` : ""}` : mine.length ? "" : `<p class="f">Decide later</p>`}</div></li>`; };
  return `<h2 class="vh">The teams</h2><ol class="rms teams1">${ss.map((s) => one(s) + between(s)).join("")}</ol>`;
}
export function stand(p: Project, look: Look, q: Place, since = 0): string {   // where it stands, in one sentence. since: its question is open so long
  const ss = stops(p, look), now = ss.find((s) => s.state === "now" || s.state === "bad"), st = stateOf(p, look);
  if (st === "done") return "<b>Finished.</b> The last team has delivered its result.";
  if (p.status === "stopping") return "<b>Stopping.</b> A task that runs may still end.";
  if (st === "stop") return "<b>Stopped.</b> All files and records are still there.";
  if (look.asks(p.id)) return `<b class="needs">Waits for you</b>${since ? ` for ${ago(since)}` : ""}. No team works until you answer.`;
  if (st === "you") return `<b class="needs">Waits for you</b>${since ? ` for ${ago(since)}` : ""}. The ${esc(teamWord(now?.team || p.teams[0]))} team has a question about its job.`;
  return `<b>The ${esc(teamWord(now?.team || p.teams[0]))} team is at work.</b> ${q.first ? (q.stages[0].name === "Not started yet" ? "It has not started yet" : "It reads the goal, before its first stage") : esc(stageSay(q))}. ${st === "run" ? "An agent runs now." : "No agent runs at this moment."}`;
}

// ---------- the locked results ----------
const NAME = /^[A-Za-z0-9_][A-Za-z0-9_. -]*(?:\/[A-Za-z0-9_][A-Za-z0-9_. -]*)*$/, sha = (b: Buffer) => createHash("sha256").update(b).digest("hex");
// The files of a package as they lie on the disk, compared with the hash in the ledger, because they are shown as "locked"
export function open(p: Package): { files: { name: string; text: string }[]; hidden: string[]; problem: string } {
  try {
    const raw = readFileSync(join(p.folder, "package.json")); if (sha(raw) !== p.sha256) return { files: [], hidden: [], problem: "Its list of files was changed after it was locked." };
    const body = JSON.parse(raw.toString()), files: { name: string; text: string }[] = [], hidden: string[] = [];
    for (const name of body.order as string[]) {
      const f = join(p.folder, "files", name); if (!NAME.test(name) || !lstatSync(f).isFile()) return { files: [], hidden: [], problem: `${name} is no plain file.` };
      const b = readFileSync(f); if (sha(b) !== body.files[name]?.sha256) return { files: [], hidden: [], problem: `${name} was changed after it was locked.` };
      if (b.includes(0)) hidden.push(name); else files.push({ name, text: b.toString() });
    }
    return { files, hidden, problem: "" };
  } catch (e) { return { files: [], hidden: [], problem: `It cannot be read: ${(e as Error).message}` }; }
}
export function results(p: Project, look: Look): string {
  const last = p.turns.filter((t) => t.step === p.teams.length && t.state === "ready").flatMap((t) => t.jobs).filter((j) => j.status === "reported")[0];
  const end = p.status === "reported" && last ? `<h3>The result of the ${esc(teamWord(p.teams[p.teams.length - 1]))} team</h3><p>${look.href(last.id) ? `<a href="${esc(look.href(last.id))}">Open its job</a>` : "This page cannot open its job"}. Nothing is handed over after the last team, so this result is not locked.</p>` : "";
  const one = (k: Package, newest: boolean) => {
    const o = open(k), many = p.packages.filter((x) => x.step === k.step).length > 1, [main, ...rest] = o.files, key = `pkg-${k.step}-${k.round}`;
    const fold = (name: string, text: string, on = false) => `<details data-key="${esc(`${key}-${name}`)}"${on ? " open" : ""}><summary>${esc(name)}</summary>${docBody(name, text)}</details>`;
    return `<article class="locked"><h3>From the ${esc(teamWord(k.from.team))} team${many ? `, round ${k.round}` : ""}</h3>${o.problem ? `<p class="bad">${esc(o.problem)} The next team does not start from it.</p>` : `<p class="mut">Locked. The next team gets exactly these ${plural(o.files.length + o.hidden.length, "file")}, and a changed file is refused.</p>${o.files.some((f) => f.name === "sources.md") && /\[[A-Z]\d+\]/.test(main?.text || "") ? `<p class="mut">A mark such as ${esc(main.text.match(/\[[A-Z]\d+\]/)![0])} names a source. The list of sources is in sources.md.</p>` : ""}${main ? fold(main.name, main.text, newest) : ""}${rest.map((f) => fold(f.name, f.text)).join("")}${o.hidden.length ? `<p class="mut">Not shown, because it is no text: ${esc(o.hidden.join(", "))}.</p>` : ""}`}<details class="fold" data-key="${key}-where"><summary>Folder and checksum</summary><p class="mut s">In the packages of this project: <code>${esc(basename(k.folder))}</code>, SHA-256 <code>${esc(k.sha256.slice(0, 16))}</code></p></details></article>`; };
  return `<section class="band" id="results"><h2>Results</h2><div>${end}${[...p.packages].reverse().map((k, i) => one(k, i === 0 && !end)).join("") || end || `<p class="mut">${p.teams.length > 1 ? "No team has finished yet." : "The team has not finished yet."}</p>`}</div></section>`;
}

// ---------- the money ----------
export function costs(p: Project): string {
  const xs = p.turns.map((t) => ({ t, ...paid(p, t) })), spent = spentBy(p), held = xs.reduce((a, x) => a + x.held, 0), left = p.limit - spent - held, blind = xs.filter((x) => !homeOf(p, x.t)).reduce((a, x) => a + x.t.estimated, 0), name = (t: Turn) => `${teamWord(t.team)}${p.turns.some((x) => x.step === t.step && x.round > 1) ? `, round ${t.round}` : ""}`;
  return `<section class="band" id="costs"><h2>Costs</h2><div>${costBar([...xs.map((x, i) => ({ name: name(x.t), v: x.spent || 0, say: x.spent === null ? "not known" : cents(x.spent), fill: (i % 2 ? "check" : "made") as "check" | "made" })), ...(held ? [{ name: "Held", v: held, say: cents(held), fill: "lost" as const }] : [])], `<b>${cents(spent)}</b> of ${cents(p.limit)} spent, ${left > 0 ? `${cents(left)} left` : "nothing left"}`, p.limit)}
    ${held ? `<p class="mut">${cents(held)} is held and not spent: ${xs.every((x) => !x.held || x.open) ? "the most that the task at work may still cost. What it does not use is free again when it ends." : "the most that the task at work, or a run without a known cost, may have cost."}</p>` : ""}<p class="mut">The limit covers ${p.teams.length > 1 ? "all teams together" : "the whole project"}. A run starts only when the most it may cost still fits, and it is ended at that amount.${blind ? ` This page cannot read the costs of each run here, so ${plural(blind, "run")} without a known cost ${blind === 1 ? "counts" : "count"} with the limit of the run.` : ""}</p></div></section>`;
}

// ---------- the parts that other pages show ----------
const TONE: Record<State, string> = { you: "need", run: "run", pause: "", stop: "", done: "" };
export function card(p: Project, look: Look, needs: string, q: Place): string {   // the display area: the whole way of the project, and its question first when it has one
  const st = stateOf(p, look), first = p.goal.split(/\n\s*\n/).map((x) => x.replace(/^#+\s.*\n?/, "").trim()).find(Boolean) || "";
  const goal = first ? `<p>${esc(first.length > 260 ? `${first.slice(0, 260).replace(/\s+\S*$/, "")}…` : first)}</p>` : "", open1 = `<p><a class="door" href="/project/${esc(p.id)}">Open the project</a></p>`, cost = `${esc(spentOf(p))} spent`;
  if (needs) return `${needs}${way(p, look, q)}<details class="gap" data-key="about-${esc(p.id)}"><summary>About this project</summary>${goal}<p>${cost}.</p></details>${open1}`;   // the head above (pane.ts) says its name, so the question comes first
  return `<p class="k ${TONE[st]}"><b>${{ you: "Waits for you", run: "Working", pause: "Idle", stop: "Stopped", done: "Finished" }[st]}</b> <span>${cost}</span></p>${way(p, look, q)}${goal}${open1}`;
}
// a question that this page cannot send, because it does not read that ledger: the text and the exact command
export const byHand = (q: Asked, p?: Project) => `<article class="point qc decision"><h2 class="ask">${esc(p ? named(p, q.short) : q.short)}</h2>${q.options.length ? `<p>The choices: ${q.options.map((o) => `“${esc(o)}”`).join(", ")}.</p>` : ""}<p>Answer it in a terminal:</p><code class="cmd" tabindex="0">${esc(q.command)}</code></article>`;
