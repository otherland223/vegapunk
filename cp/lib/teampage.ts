// The page "Teams": the core as one block, the teams that are plugged into it, and an empty place for a team of your own.
import { esc, plural } from "./html.ts";
import { teamName, TWICE } from "./lab.ts";

export type LabLink = { name: string; href: string; tone: string; wait: number; run: number };
export type Plug = { name: string; purpose: string; stages: string[]; problem: string; inside: boolean; more: string[]; twice: boolean; labs: LabLink[] };
export const DOCS = "https://github.com/otherland223/vegapunk/blob/main/docs/TEAMS.md";
// what every team gets from the core, each with the words of docs/HOW-IT-WORKS.md
const CORE: [string, string][] = [["Tasks and short runs", "Each piece of work is one short run of one agent."], ["Guard and sandbox", "An agent touches only what its role allows."], ["Checks and reviews", "A stage with a gate ends only when they pass."], ["Questions to you", "They wait here until you answer."], ["Ledger", "Every task, run, review and decision is on record."], ["Costs and limits", "Each run has a cost, each task a limit."], ["This web page", "One page for all teams and labs."]];
const state = (l: LabLink) => [l.wait ? `<b class="needs">${l.wait} ${l.wait === 1 ? "waits" : "wait"} for you</b>` : "", l.run ? `<b class="runs">${l.run} working</b>` : ""].filter(Boolean).join(", ") || "idle";

export function teamPage(ps: Plug[], known: boolean): string {
  const plug = (t: Plug) => `<li class="plug" id="${esc(t.name)}"><div class="team1"><h2>${esc(teamName(t.name))}</h2>${t.purpose ? `<p>${esc(t.purpose)}</p>` : `<p class="mut">${t.problem ? "Its folder has a problem. <code>factory teams check</code> names it." : "No description yet: this page has no team.toml of this team."}</p>`}
    ${t.stages.length ? `<p class="lb">${plural(t.stages.length, "stage")}</p><ol class="st1">${t.stages.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>` : ""}${t.more.length ? `<p class="mut">A confirmatory project tests a prediction that was fixed before. It has ${t.more.length} more: ${esc(t.more.join(" and "))}.</p>` : ""}${t.twice ? `<p class="mut">${TWICE}</p>` : ""}${t.inside ? `<p class="mut">No gates of the core. Commands start its stages, inside the factory of another team.</p>` : ""}</div>
    <div class="labs1"><p class="lb">${t.labs.length ? plural(t.labs.length, "lab") : "No lab yet"}</p>${t.labs.length ? `<ul>${t.labs.map((l) => `<li class="${l.tone}"><a href="${esc(l.href)}">${esc(l.name)}</a> <small>${state(l)}</small></li>`).join("")}</ul>` : `<p class="mut">No lab works with this team.</p>`}</div></li>`;
  return `<div class="top"><div><h1>One core, and the teams that plug into it</h1><p>The core does the same for every team. A team brings its own stages, roles, prompts, checks and limits. A lab is one team at work on one field or product.</p></div></div>
    <div class="plugs"><section class="core1" aria-label="The core"><h2>The core</h2><p>The same for every team</p><ul>${CORE.map(([a, b]) => `<li><b>${a}</b><span>${b}</span></li>`).join("")}</ul></section>
    <ol class="sockets">${ps.map(plug).join("")}<li class="plug empty"><div class="team1"><h2>Your team</h2><p>A team is a folder. It names the stages, who works at each one, what a program checks, who reviews, and when you are asked.</p><p><a class="btn" href="${DOCS}">How to define a team</a></p></div><div class="labs1"><p class="lb">Today</p><p class="mut">The factory finds the folder by itself. <code>team.toml</code> describes the team, and the code in <code>pack.py</code> runs it. You write both.</p></div></li></ol></div>${
    known ? "" : `<p class="mut">The factory did not say which teams are installed. These are the ones that this page knows.</p>`}`;
}
