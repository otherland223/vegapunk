// The profile of a team on the page Teams: a grid of stages against rights to be read at a glance, and the exact words behind each row.
// The data is made by factory/core/profile.py from the settings that the factory runs with. Nothing is judged here.
import { esc } from "./html.ts";
import { RISK } from "./risk.ts";
import { you } from "./lab.ts";

type Worker = { name: string; kind: "agent" | "program"; core: boolean; reviews: boolean; steps: string[]; tools: string[]; web: string[]; reads: string; writes: string[]; writes_set_by_code: boolean; sandbox: string; agent_code: string; online: string; after_yes: string; outside: string; level: number; why: string; held_by: string; model: string; say: Record<string, string> };
type Point = { id: string; at: string[]; when: string; say: { level: string; who: string; silent: string } };
type Gate = { kind: string; run?: string; agents?: string[]; decides?: string; later?: string[]; brief?: string; who?: string; of?: string[]; passes: string; fails?: string; mode?: string };
type Box = { name: string; used_by: string[]; online_for: string[]; places: Record<string, { how: string[]; what: string }> };
type Step = { id: string; label: string; modes: string[]; level: number; back: { to: string; when: string; limit: string }[]; gate?: Gate[] };
export type Profile = { fresh: string; steps: Step[]; workers: Worker[]; people: Point[]; judges: boolean; boxes: Box[]; limits: Record<string, { meaning: string; numbers: Record<string, unknown> }>; in: { starts_with: string[]; packages: string[] }; out: { files: string[]; package: string }; rules: { held: boolean; text: string }[]; rule: Record<string, string>; risk: { level: number; workers: string[]; why: string[]; held_by: string[]; after_yes: { name: string; level: number; why: string }[] } };

// what came over the wire. An older factory sends no profile
export const profileOf = (v: any): Profile | null => (v && typeof v === "object" && [v.steps, v.workers, v.people, v.boxes, v.rules, v.risk?.workers].every(Array.isArray) ? (v as Profile) : null);

const plain = (s: string) => s.replace(/_/g, " "), cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1), dot = (s: string) => cap(s).replace(/\.$/, "") + ".", names = (xs: string[]) => xs.map(plain).join(", ");
const bars = (n: number) => `<span class="lvl"><i aria-hidden="true">${[1, 2, 3, 4].map((k) => `<b${k <= n ? ' class="on"' : ""}></b>`).join("")}</i>${n}</span>`;
type Has = "yes" | "part" | "";
const COLS: [string, string, (ws: Worker[], at: Point[]) => Has][] = [
  ["Reads", "An agent opens files of the project. Half: only the files named for it", (ws) => (ws.some((w) => w.reads === "project") ? "yes" : ws.some((w) => w.reads === "some") ? "part" : "")],
  ["Writes", "Changes files of the project, after a check", (ws) => (ws.some((w) => w.writes.length || w.writes_set_by_code) ? "yes" : "")],
  ["Web", "An agent uses the web", (ws) => (ws.some((w) => w.web.length) ? "yes" : "")],
  ["Runs", "Starts code that agents wrote, in a sandbox", (ws) => (ws.some((w) => w.agent_code) ? "yes" : "")],
  ["Net", "A program reaches the network", (ws) => (ws.some((w) => w.online) ? "yes" : "")],
  ["Asks", "Has a question of its own to a person", (_, at) => (at.length ? "yes" : "")],
];
const KEY = `<dl class="pf-key">${COLS.map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join("")}<div><dt>Risk</dt><dd>The highest level of one worker in this stage</dd></div></dl>`;

const ask = (q: Point) => `<li><b>${esc(dot(you(q.when)))}</b><span>${esc(/^\d$/.test(q.say.level) ? `Level ${q.say.level}` : cap(q.say.level))}. ${esc(dot(q.say.who))} No answer: ${esc(q.say.silent.charAt(0).toLowerCase() + q.say.silent.slice(1))}.</span></li>`;
function worker(w: Worker): string {
  const s = w.say, rows: [string, string][] = [["Reads", s.reads], ["Writes", s.writes], ...(w.kind === "agent" ? [["Web", s.web] as [string, string]] : []), ...(s.runs !== "nothing" ? [["Runs in a sandbox", s.runs] as [string, string]] : []), ...(w.online ? [["Network", w.online.split(". ")[0]] as [string, string]] : []), ["Time", s.time], ...(w.kind === "agent" ? [["Money", `${s.money}, model ${w.model}`] as [string, string]] : [])];
  return `<li><h4>${esc(cap(plain(w.name)))}</h4><p class="pf-kind">${w.kind === "agent" ? (w.reviews ? "Agent, reviews" : "Agent") : "Program"}, risk ${bars(w.level)}</p><dl>${rows.map(([a, b]) => `<div><dt>${a}</dt><dd>${esc(b)}</dd></div>`).join("")}</dl>${w.level > 1 ? `<p>${esc(w.why)} <b>What holds it:</b> ${esc(dot(w.held_by))}</p>` : ""}${w.after_yes ? "<p><b>It starts only after your yes.</b></p>" : ""}${w.outside ? `<p>${esc(dot(w.outside))}</p>` : ""}</li>`;
}
function row(team: string, id: string, label: string, note: string, ws: Worker[], at: Point[], more = ""): string {
  ws = [...ws].sort((a, b) => Number(a.reviews) - Number(b.reviews));   // who makes something stands before who judges it
  const level = Math.max(1, ...ws.filter((w) => !w.after_yes).map((w) => w.level)), cells = COLS.map(([name, , f]) => { const h = f(ws, at); return `<span class="pf-c">${h ? `<i class="${h}${name === "Asks" ? " who" : ""}" aria-hidden="true"></i>` : ""}<span class="vh">${name}: ${h === "yes" ? "yes" : h ? "in part" : "no"}. </span></span>`; }).join("");
  return `<details class="pf-row" data-key="pf-${esc(team)}-${esc(id)}"><summary><span class="pf-n">${esc(label)}${note ? `<small>${esc(note)}</small>` : ""}</span>${cells}<span class="pf-c">${bars(level)}</span></summary><div class="pf-in"><ul class="pf-ws">${ws.map(worker).join("")}</ul>${at.length ? `<h4>Asks a person</h4><ul class="pf-qs">${at.map(ask).join("")}</ul>` : ""}${more}</div></details>`;
}
const KIND: Record<string, string> = { program: "Program", review: "Review", person: "Person" };
const gate = (s: Step) => (s.gate?.length ? `<h4>Its gate: all of this must pass</h4><ul>${s.gate.map((g) => `<li><b>${KIND[g.kind] || esc(g.kind)}</b> ${esc(plain(g.run || (g.agents || []).join(", ") || (g.who === "owner" ? "you" : g.who || "")))}${g.decides ? `, ${esc(plain(g.decides))} decides` : ""}${g.of?.length ? `, for each ${esc(names(g.of))}` : ""}: ${esc(dot(g.passes))}${g.mode ? ` Only ${esc(g.mode)}.` : ""}${g.fails ? ` If not: ${esc(dot(g.fails))}` : ""}${g.later?.length ? ` A changed part goes only to ${esc(names(g.later))}.` : ""}${g.brief ? ` <i>What it looks for:</i> ${esc(dot(g.brief.replace(/\s+/g, " ").trim()))}` : ""}</li>`).join("")}</ul>` : "");
const backs = (p: Profile, s: Step) => (s.back.length ? `<h4>Where the work can go back</h4><ul>${s.back.map((b) => `<li>${esc(b.to && b.to !== s.id ? `To ${p.steps.find((x) => x.id === b.to)?.label || b.to}` : "Again in this stage")}: ${esc(you(b.when))}.${b.limit && p.limits[b.limit] ? ` Limit: ${esc(plain(b.limit))}, ${esc(Object.entries(p.limits[b.limit].numbers).map(([k, v]) => (k === "value" ? v : `${v} ${k}`)).join(", "))}.` : ""}</li>`).join("")}</ul>` : "");
const how = (h: string[]) => (h.every((x) => x === "read") ? "read" : h.includes("write") ? (h.includes("layer") ? "write, in some steps into a layer that vanishes" : h.includes("read") ? "read, in some steps write" : "write") : "write, then it vanishes");
function box(b: Box): string {   // places with the same meaning share a line
  const by = new Map<string, string[]>(); for (const [k, x] of Object.entries(b.places)) { const t = `${dot(x.what)} It may ${how(x.how)}.`; by.set(t, [...(by.get(t) || []), k]); }
  return `<h4>${esc(cap(names(b.used_by)))}</h4><p>${b.online_for.length ? "The network is on only while packages are installed." : "No network."} It sees only:</p><dl class="pf-places">${[...by].map(([t, ks]) => `<div><dt>${ks.map((k) => `<code>${esc(k)}</code>`).join(" ")}</dt><dd>${esc(t)}</dd></div>`).join("")}</dl>`;
}

export function profile(team: string, title: string, p: Profile, special: string): string {
  const r = p.risk, inn = (id: string) => p.workers.filter((w) => w.steps.includes(id)), out = p.workers.filter((w) => !w.steps.length && !w.core), core = p.workers.filter((w) => w.core), any = p.people.filter((q) => !q.at.length), modes = new Set(p.steps.flatMap((s) => s.modes));
  const fold = (key: string, name: string, body: string) => `<details data-key="pf-${esc(team)}-${key}"><summary>${name}</summary><div class="pf-in">${body}</div></details>`;
  return `<section class="pf" id="rights-${esc(team)}"><header><h3>${esc(title)}</h3><p class="pf-top">${bars(r.level)} <b>Highest risk level: ${esc(RISK[r.level] || "")}</b></p><p>By ${esc(names(r.workers))}. ${esc(r.why.join(" "))}</p><p><b>What holds it:</b> ${esc(r.held_by.map(dot).join(" "))}</p>${r.after_yes.map((x) => `<p><b>Only after your yes:</b> ${esc(plain(x.name))}, level ${x.level}.</p>`).join("")}
    <p class="pf-io"><b>In:</b> ${esc(names(p.in.starts_with))}${p.in.packages.length ? `, or a ${esc(names(p.in.packages))}` : ""}. <b>Out:</b> ${esc(p.out.files.join(", ") || "records")}.</p></header>
    <div class="pf-grid"><div class="pf-head" aria-hidden="true"><span>Stage</span>${COLS.map(([n]) => `<span>${n}</span>`).join("")}<span>Risk</span></div>
    ${p.steps.filter((s) => inn(s.id).length || p.people.some((q) => q.at.includes(s.id))).map((s) => row(team, s.id, s.label, modes.size && s.modes.length === 1 ? `only ${s.modes[0]}` : "", inn(s.id), p.people.filter((q) => q.at.includes(s.id)), gate(s) + backs(p, s))).join("")}${out.length ? row(team, "out", "Outside the stages", out.filter((w) => w.after_yes).map((w) => `${plain(w.name)}: level ${w.level}, only after your yes`).join(", "), out, []) : ""}${core.length ? row(team, "core", "Judges of questions", "", core, []) : ""}
    <div class="pf-more">${any.length ? fold("ask", `Questions from any stage: ${any.length}`, `<ul class="pf-qs">${any.map(ask).join("")}</ul>${p.judges ? "<p>AI judges answer only up to the level that you set. Without it, every question is yours.</p>" : ""}`) : ""}${p.boxes.length ? fold("box", "What a sandbox sees", p.boxes.map(box).join("")) : ""}${special ? fold("way", "What is special", special) : ""}</div></div></section>`;
}
// what is the same for every team stands once
export const profiles = (body: string, p: Profile): string => `<h2 class="tm-more" id="rights">Who may do what</h2><p class="pf-fresh">${esc(p.fresh)}</p>${KEY}${body}
  <section class="pf-rules"><div><h3>What a program holds</h3><ul>${p.rules.filter((x) => x.held).map((x) => `<li>${esc(x.text)}</li>`).join("")}</ul></div><div><h3>What no program holds</h3><ul>${p.rules.filter((x) => !x.held).map((x) => `<li>${esc(x.text)}</li>`).join("")}</ul></div><div><h3>How the risk is set</h3><ul>${[4, 3, 2, 1].map((n) => `<li>${bars(n)} ${esc(p.rule[n] || "")}</li>`).join("")}</ul><p>A team has the highest level that one worker reaches without you. It says how bad it could be, not how likely it is.</p></div></section>`;
