// The details of one study beside the drawing: what it is about, where it stands, the way it came, the decision, the door
// to the whole study. And the list behind "+n more". The place and the size of the area belong to the page.
import type { Block } from "./belts.ts";
import { line, type Brief } from "./brief.ts";
import { esc, plural } from "./html.ts";
import { STAGES, TYPES, type Kind, type Proj, type State } from "./model.ts";
import { blind, costWord, WORD } from "./plate.ts";
import { questionOf } from "./rows.ts";

export const TONE: Record<State, string> = { you: "need", run: "run", pause: "", stop: "", done: "" };
const SAYS: Record<State, string> = { you: "needs you", run: "is running", pause: "waits", stop: "ended early", done: "is finished" };
// "Z16 needs you, waiting 5 hours. Example Lab": the line above every question, here and on the study page. more is HTML.
export function meta(p: Pick<Proj, "code" | "state">, lab: string, more = ""): string { return `<p class="meta ${TONE[p.state]}"><b>${esc(p.code)} ${SAYS[p.state]}</b>${more ? `, ${more}` : ""}. ${esc(lab)}</p>`; }

const cost = (p: Proj) => { const c = costWord(p); return `${c[0].toUpperCase()}${c.slice(1)}${!blind(p) && p.cost.unknown ? `, ${plural(p.cost.unknown, "run")} without a known cost` : ""}`; };
export function studyCard(p: Proj, lab: string, b: Brief, questions: string, since = ""): string {
  const url = `/project/${esc(p.id)}`, q = questionOf({ title: b.title, ask: p.ask, full: p.full }), ask = b.ask && b.ask !== q ? b.ask : "";
  return `${meta(p, lab, since)}<h2 class="hq${q.length > 90 ? " long" : ""}">${esc(q)}</h2>${ask ? `<p>${esc(ask)}</p>` : ""}${b.about ? `${b.about.h ? `<h3>${esc(b.about.h)}</h3>` : ""}<p>${esc(b.about.t)}</p>` : ""}${b.answer ? `<h3>What came out</h3><p class="out">${esc(b.answer)}</p>` : ""}
    ${questions ? `<h3>Your decision</h3>${questions}` : ""}<h3>Where it stands</h3><p>${esc(b.stage)}. ${b.doing}</p>${line(b.steps)}${b.moved ? `<p class="mut">${esc(b.moved)}</p>` : ""}<p class="mut">${esc(cost(p))}, ${plural(p.runs, "run")}.</p>
    <p class="door"><a class="btn go" href="${url}">Open the full study</a><a href="${url}#about">About</a><a href="${url}#progress">Progress</a><a href="${url}#context">Context</a></p>`;
}
export function cell(bs: Block[], kind: string, lab: string, at: string): string | null {
  const l = bs.find((b) => b.kind === kind)?.labs.find((x) => x.key === lab); if (!l) return null;
  const k = kind as Kind, i = parseInt(at), rank: State[] = ["you", "run", "pause", "stop", "done"];
  const ps = at === "done" ? [...l.done].sort((a, b) => b.reported - a.reported) : l.items.filter((p) => p.at === i && p.state !== "stop").sort((a, b) => rank.indexOf(a.state) - rank.indexOf(b.state));
  return `<p class="meta">${esc(l.name)}</p><h2 class="hq long">${esc(at === "done" ? TYPES[k].end : STAGES[k][i]?.name || "")}</h2><ul class="plain">${ps.map((p) => `<li class="${TONE[p.state]}"><b>${esc(p.code)}</b> <a href="/project/${esc(p.id)}" data-study="${esc(p.id)}" data-code="${esc(p.code)}">${esc(questionOf(p))}</a> <span class="mut">${WORD[p.state]}, ${esc(costWord(p))}</span></li>`).join("") || "<li>Nothing here now.</li>"}</ul>`;
}
