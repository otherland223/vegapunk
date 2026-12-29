// The right side of every page: the chosen study with its question and the choices, or what it has found out. The place and the size
// of the area belong to the page (frame.ts).
import { line, route, type Brief } from "./brief.ts";
import { dollars, esc, plural } from "./html.ts";
import type { Proj, State } from "./model.ts";

export const TONE: Record<State, string> = { you: "need", run: "run", pause: "", stop: "", done: "" };
const SAYS: Record<State, string> = { you: "needs you", run: "is running", pause: "waits", stop: "ended early", done: "is finished" };
// "M30 needs you 5 hours": the line above every title, here and on the study page. more is HTML.
export function meta(p: Pick<Proj, "code" | "state">, more = ""): string { return `<p class="k ${TONE[p.state]}"><b>${esc(p.code)} ${SAYS[p.state]}</b>${more ? ` <span>${more}</span>` : ""}</p>`; }
export const door = (href: string) => `<p><a class="door" href="${esc(href)}">Open the full project</a></p>`;

const blind = (p: Proj) => p.cost.n > 0 && p.cost.unknown + p.cost.open === p.cost.n;   // no run has a known cost
export const costWord = (p: Proj) => (blind(p) ? "Cost not known" : p.runs ? `${dollars(p.cost.known)} spent${p.cost.unknown ? `, ${plural(p.cost.unknown, "run")} without a known cost` : ""}` : "No run yet");
// The head above it (pane.ts) says code, name and lab, so an open question comes at once and the title stands in the fold.
// question: the open question as HTML, or "" when there is none. now: what works at this moment, as HTML
export function studyCard(p: Proj, lab: string, b: Brief, question: string, since = "", now = ""): string {
  const rest = question ? "" : p.state === "run" ? `<h3 class="ask">${esc(b.stage.replace(/, since .*$/, ""))}</h3>${now}` : `<p class="gap">${b.doing}</p>${b.answer ? `<p>${esc(b.answer)}</p>` : ""}`;
  return `${route(b.steps, TONE[p.state], p.state === "you" ? `waits here ${since.replace(/, something failed$/, "")}`.trim() : p.state === "run" ? `runs ${since}`.trim() : p.state === "stop" ? "ended here" : p.state === "done" ? "passed" : "rests here")}${question || `${meta(p, since)}<h2 class="ttl">${esc(b.title)}</h2>${b.ask ? `<p>${esc(b.ask)}</p>` : ""}${rest}`}
    <details class="gap" data-key="about-${esc(p.id)}"><summary>About this project</summary>${question ? `<p><b>${esc(b.title)}</b>${b.ask ? ` ${esc(b.ask)}` : ""}</p>` : ""}${b.about ? `<p>${esc(b.about.t)}</p>` : ""}${line(b.steps)}<p>${esc(b.stage)}.${b.moved ? ` ${esc(b.moved)}` : ""}</p><p>${esc(lab)}. ${esc(costWord(p))}${p.runs ? `, ${plural(p.runs, "run")}` : ""}.</p></details>${door(`/project/${p.id}`)}`;
}
