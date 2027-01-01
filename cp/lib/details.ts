// The right side of every page: the chosen study with its question and the choices, or what it has found out. The place and the size
// of the area belong to the page (frame.ts).
import type { Brief } from "./brief.ts";
import { esc, plural } from "./html.ts";
import type { Proj } from "./model.ts";

export const door = (href: string) => `<p><a class="door" href="${esc(href)}">Open the full project</a></p>`;

// What stands below the facts (facts.ts) says nothing a second time: state, stage, returns, cost and last activity are there already.
// question: the open question as HTML, or "" when there is none. now: what works at this moment, as HTML
export function studyCard(p: Proj, b: Brief, question: string, now = ""): string {
  const told = p.state === "stop" && !(p.fresh && p.words.state) ? "" : p.state === "done" ? "" : b.doing.replace(/ (?:Last run [^.<]*|No run yet)\.$/, ""), rest = question ? "" : p.state === "run" ? now : `${told ? `<p class="gap">${told}</p>` : ""}${b.answer ? `<p>${esc(b.answer)}</p>` : ""}`;
  const since = b.stage.match(/, since (.*)$/)?.[1], unknown = p.cost.unknown, runs = p.runs ? `${plural(p.runs, "run")}${unknown ? `, ${unknown} without a known cost` : ""}.` : "";
  const more = [b.about ? `<p>${esc(b.about.t)}</p>` : "", b.moved || since || runs ? `<p>${esc([since ? `At this stage since ${since}.` : "", runs, b.moved].filter(Boolean).join(" "))}</p>` : ""].join("");
  const fold = `${question ? `<p><b>${esc(b.title)}</b>${b.ask ? ` ${esc(b.ask)}` : ""}</p>` : ""}${more}`;
  return `${question || `<h2 class="ttl">${esc(b.title)}</h2>${b.ask ? `<p>${esc(b.ask)}</p>` : ""}${rest}`}
    ${fold ? `<details class="gap about1" data-key="about-${esc(p.id)}"><summary>About this project</summary>${fold}</details>` : ""}${door(`/project/${p.id}`)}`;
}
