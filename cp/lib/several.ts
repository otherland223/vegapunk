// Projects that several teams work on, one after the other. Each team does one job in a lab of its own, and you decide between two teams.
// The plan comes from `factory view overview` of the project ledger (factory/core/views.py): the states and the costs are worked out there
// and nowhere else. The jobs themselves stand in the ledgers of their teams. Every value is escaped here.
import { createHash } from "node:crypto";
import { lstatSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { esc, longDay, plural } from "./html.ts";
import { SEVERAL, type Kind, type Model, type Part, type State } from "./model.ts";
import { docBody } from "./story.ts";
import { signOf } from "./way.ts";

export type Turn = { step: number; round: number; team: string; lab: string; state: "missing" | "working" | "ready" | "failed" | "unknown"; why: string; spent: number | null; estimated: number; jobs: { id: string; status: string; stage: string }[] };
export type Package = { step: number; round: number; folder: string; sha256: string; from: { team: string; study: string } };
export type Asked = { project: string; record: number; short: string; options: string[]; command: string };
export type Project = { id: string; title: string; status: string; goal: string; teams: string[]; limit: number; spent: number; turns: Turn[]; packages: Package[]; questions: Asked[]; m: Model };
export type Look = { asks: (id: string) => boolean; runs: (id: string) => boolean; href: (id: string) => string };   // what the other ledgers say about a job or its lab. href "": no page here

export const isSeveral = (m: Model) => m.views?.overview?.pack === SEVERAL;
export function projectsOf(models: Model[]): Project[] {
  return models.filter(isSeveral).flatMap((m) => m.ledgerProjects().filter((p) => p.plan).map((p): Project => ({ id: p.id, title: String(p.title || p.id), status: p.status, goal: String(p.plan.goal || ""), teams: p.plan.teams || [],
    limit: Number(p.plan.limit) || 0, spent: Number(p.plan.spent) || 0, turns: p.plan.steps || [], packages: p.plan.packages || [], questions: p.plan.questions || [], m })));
}
export const teamWord = (t: string) => { const s = t.replace(/[_-]+/g, " "); return s.charAt(0).toUpperCase() + s.slice(1); };
export function partOf(models: Model[], m: Model, lab: string): Part | null {   // the project that a lab was made for
  for (const p of projectsOf(models)) for (const t of p.turns) if (t.lab === lab && t.team === m.views.overview?.pack) return { project: p.id, title: p.title, team: teamWord(t.team), step: t.step, round: t.round };
  return null;
}
export const jobsOf = (p: Project) => p.turns.flatMap((t) => t.jobs.map((j) => j.id));
export const inside = (p: Project) => [...p.turns.map((t) => t.lab), ...jobsOf(p)];   // its labs and its jobs
export const unread = (p: Project, look: Look) => p.questions.filter((q) => q.project !== p.id && !look.href(q.project));   // open questions in a ledger that this page does not read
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

// one line for a list: "Discovery done, you decide, Software later"
export function way(p: Project, look: Look): string {
  const ss = stops(p, look);
  return `<ol class="ways">${ss.map((s, i) => `<li class="${s.state}"><b>${esc(teamWord(s.team))}</b> ${esc(s.word.toLowerCase())}</li>${waitsAfter(p, s, look) ? `<li class="yours"><b>You</b> decide</li>` : i < ss.length - 1 && !(s.state === "past" && ss[i + 1].turns.length) ? `<li class="later"><b>You</b> decide</li>` : ""}`).join("")}</ol>`;
}
export const spentOf = (p: Project) => `${cents(p.spent)} of ${cents(p.limit)}`;

// the large way of the page of one project: a room for each team with its plate, and yours between two of them
const TEAMS: Record<string, [string, Kind]> = { discovery: ["laba", "d"], research: ["labb", "r"], software: ["labc", "s"], experiment: ["labd", "e"], experiments: ["labd", "e"] };
export function path(p: Project, look: Look): string {
  const ss = stops(p, look), said = decisions(p), own = p.status === "active" && look.asks(p.id), plate = (team: string) => { const [tone, kind] = TEAMS[team] || ["lab0", null]; return `<header class="npl ${tone}">${kind ? signOf(kind) : ""}<h3>${esc(teamWord(team))}</h3></header>`; }, one = (s: Stop) => {
    const many = s.turns.length > 1, turn = (t: Turn) => `<li>${many ? `<b>Round ${t.round}.</b> ` : ""}${t.jobs.length ? t.jobs.map((j) => (look.href(j.id) ? `<a href="${esc(look.href(j.id))}">Open its job</a>` : `Its job is <code>${esc(j.id)}</code>`)).join(", ") : look.href(t.lab) ? `<a href="${esc(look.href(t.lab))}">Its lab</a> has no job yet` : t.state === "missing" ? "Its lab is made at the next pass" : "No job yet"}${t.spent === null ? "" : `<span class="mut">, ${cents(t.spent)}</span>`}${t.why ? `<p class="mut">${esc(t.why)}</p>` : ""}</li>`;
    const state = s.state === "past" ? "done" : s.state === "later" ? "later" : s.you ? "wait" : s.state === "bad" ? "ended" : "work";
    return `<li class="rm tm ${state}"${!own && ["wait", "work"].includes(state) ? ' aria-current="step"' : ""}><p class="nth">Team ${s.step} of ${p.teams.length}</p>${plate(s.team)}<div class="in1"><p class="t"><strong>${esc(s.word)}</strong></p>${s.turns.length ? `<ul>${s.turns.map(turn).join("")}</ul>` : ""}</div></li>`; };
  const between = (s: Stop) => { const mine = said.filter((d) => d.step === s.step), open = waitsAfter(p, s, look), last = s.step === p.teams.length;
    if (!open && !mine.length && (last || p.status !== "active")) return "";
    return `<li class="rm yo ${open ? "wait" : mine.length ? "done" : "later"}"${open ? ' aria-current="step"' : ""}><div class="in1"><h3>You</h3>${mine.map((d) => `<p><b>${esc(ANSWER[d.answer] || d.answer)}</b> <small>${longDay(d.t)}</small>${d.note ? `<q>${esc(d.note)}</q>` : ""}</p>`).join("")}${open ? `<p class="t"><strong>Your turn</strong></p>` : mine.length ? "" : `<p class="f">Decide later</p>`}</div></li>`; };
  return `<h2 class="vh">The teams</h2><ol class="rms teams1">${ss.map((s) => one(s) + between(s)).join("")}</ol>`;
}
export function stand(p: Project, look: Look): string {   // where it stands, in one sentence
  const ss = stops(p, look), now = ss.find((s) => s.state === "now" || s.state === "bad"), st = stateOf(p, look);
  if (st === "done") return "<b>Finished.</b> The last team has delivered its result.";
  if (p.status === "stopping") return "<b>Stopping.</b> A task that runs may still end.";
  if (st === "stop") return "<b>Stopped.</b> All files and records are still there.";
  if (look.asks(p.id)) return "<b>Waits for you.</b> No team works until you answer.";
  if (st === "you") return `<b>Waits for you.</b> The ${esc(teamWord(now?.team || p.teams[0]))} team has a question about its job.`;
  return `<b>The ${esc(teamWord(now?.team || p.teams[0]))} team is at work.</b> ${st === "run" ? "An agent runs now." : "No agent runs at this moment."}`;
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
  const end = p.status === "reported" && last ? `<h3>The result of the ${esc(teamWord(p.teams[p.teams.length - 1]))} team</h3><p>${look.href(last.id) ? `<a href="${esc(look.href(last.id))}">Open its job</a>` : `It is in job <code>${esc(last.id)}</code>`}. Nothing is handed over after the last team, so this result is not locked.</p>` : "";
  const one = (k: Package, newest: boolean) => {
    const o = open(k), many = p.packages.filter((x) => x.step === k.step).length > 1, [main, ...rest] = o.files, key = `pkg-${k.step}-${k.round}`;
    const fold = (name: string, text: string, on = false) => `<details data-key="${esc(`${key}-${name}`)}"${on ? " open" : ""}><summary>${esc(name)}</summary>${docBody(name, text)}</details>`;
    return `<article class="locked"><h3>From the ${esc(teamWord(k.from.team))} team${many ? `, round ${k.round}` : ""}</h3>${o.problem ? `<p class="bad">${esc(o.problem)} The next team does not start from it.</p>` : `<p class="mut">Locked. The next team gets exactly these ${plural(o.files.length + o.hidden.length, "file")}, and a changed file is refused.</p>${main ? fold(main.name, main.text, newest) : ""}${rest.map((f) => fold(f.name, f.text)).join("")}${o.hidden.length ? `<p class="mut">Not shown, because it is no text: ${esc(o.hidden.join(", "))}.</p>` : ""}`}<p class="mut s">In <code>${esc(k.folder)}</code>, SHA-256 <code>${esc(k.sha256.slice(0, 16))}</code></p></article>`; };
  return `<section class="band" id="results"><h2>Results</h2><div>${end}${[...p.packages].reverse().map((k, i) => one(k, i === 0 && !end)).join("") || end || `<p class="mut">No team has finished yet.</p>`}</div></section>`;
}

// ---------- the money ----------
export function costs(p: Project): string {
  const top = Math.max(p.limit, p.spent, 0.01), guess = p.turns.reduce((a, t) => a + t.estimated, 0), left = p.limit - p.spent, name = (t: Turn) => `${teamWord(t.team)}${p.turns.some((x) => x.step === t.step && x.round > 1) ? `, round ${t.round}` : ""}`;
  let at1 = 0;
  return `<section class="band" id="costs"><h2>Costs</h2><div><p class="say"><b>${cents(p.spent)}</b> of ${cents(p.limit)} spent${left > 0 ? `, ${cents(left)} left` : ""}</p>
    <svg class="meter${left <= 0 ? " full" : ""}" role="img" aria-label="${esc(spentOf(p))} spent">${p.turns.filter((t) => t.spent).map((t) => { const x = at1; at1 += (t.spent! / top) * 100; return `<rect x="${x.toFixed(2)}%" width="${((t.spent! / top) * 100).toFixed(2)}%" height="100%"/>`; }).join("")}</svg>
    <table><thead><tr><th>Team</th><th class="n">Cost</th></tr></thead><tbody>${p.turns.map((t) => `<tr><td>${esc(name(t))}</td><td class="n">${t.spent === null ? "not known" : cents(t.spent)}</td></tr>`).join("")}</tbody></table>
    <p class="mut">The limit covers all teams together. It is soft: no new run starts above it, but a run that has started ends first.${guess ? ` ${plural(guess, "run has", "runs have")} no known cost yet and ${guess === 1 ? "counts" : "count"} with the limit of the run.` : ""}</p></div></section>`;
}

// ---------- the parts that other pages show ----------
const TONE: Record<State, string> = { you: "need", run: "run", pause: "", stop: "", done: "" };
export function tile(ps: Project[], look: Look): string {   // the overview: only what is not over yet
  const open = ps.filter((p) => ["active", "stopping"].includes(p.status)); if (!open.length) return "";
  return `<section class="tile prjs" id="projects"><h2>Projects with their teams</h2><ol>${open.map((p) => { const st = stateOf(p, look); return `<li><a class="prj ${TONE[st]}" href="/project/${esc(p.id)}" data-study="${esc(p.id)}" data-code="${esc(p.id)}"><b>${esc(p.title)}</b>${way(p, look)}<em>${esc(spentOf(p))}</em></a></li>`; }).join("")}</ol></section>`;
}
export function group(ps: Project[], look: Look, jobs: (p: Project) => string): string {   // the list: each project, and below it its jobs
  const rank = ["you", "run", "pause", "done", "stop"], xs = ps.map((p) => ({ p, st: stateOf(p, look) })).sort((a, b) => rank.indexOf(a.st) - rank.indexOf(b.st)); if (!xs.length) return "";
  return `<section class="group"><h2>Projects with their teams</h2><p class="mut">Each team does one job, and the jobs stand below their project.</p>${xs.map(({ p, st }) => `<div class="prj1"><a class="prj ${TONE[st]}" href="/project/${esc(p.id)}" data-study="${esc(p.id)}" data-code="${esc(p.id)}"><b>${esc(p.title)}</b>${st === "done" || st === "stop" ? `<span class="mut">${st === "done" ? "Finished" : "Stopped"}</span>` : way(p, look)}<em>${esc(spentOf(p))}</em></a>${jobs(p)}</div>`).join("")}</section>`;
}
export function card(p: Project, look: Look, needs: string): string {   // the right side of the overview and of the list
  const st = stateOf(p, look), first = p.goal.split(/\n\s*\n/).map((x) => x.replace(/^#+\s.*\n?/, "").trim()).find(Boolean) || "";
  return `<p class="k ${TONE[st]}"><b>${{ you: "Waits for you", run: "At work", pause: "Between two runs", stop: "Stopped", done: "Finished" }[st]}</b> <span>${esc(spentOf(p))}</span></p><h2 class="ttl">${esc(p.title)}</h2>${first ? `<p>${esc(first.length > 260 ? `${first.slice(0, 260).replace(/\s+\S*$/, "")}…` : first)}</p>` : ""}${way(p, look)}${needs || `<p class="gap">${stand(p, look)}</p>`}<p><a class="door" href="/project/${esc(p.id)}">Open the project</a></p>`;
}
// a question that this page cannot send, because it does not read that ledger: the text and the exact command
export const byHand = (q: Asked) => `<article class="point qc decision"><h2 class="ask">${esc(q.short)}</h2>${q.options.length ? `<p>The choices: ${q.options.map((o) => `“${esc(o)}”`).join(", ")}.</p>` : ""}<p>Answer it in a terminal:</p><code class="cmd" tabindex="0">${esc(q.command)}</code></article>`;
