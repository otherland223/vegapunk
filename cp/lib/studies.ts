// The list of all studies, grouped by state or by lab. Everything comes from rows.ts and from the open questions (front.ts).
import type { Front } from "./front.ts";
import { count, day, dollars, esc, plural, span } from "./html.ts";
import { ASKS } from "../views/kit.ts";
import { SIGNED } from "./risk.ts";
import { OUTCOME, type Row } from "./rows.ts";
import { finished } from "./teams.ts";

const GROUPS = [["you", "Need you"], ["run", "Running"], ["pause", "Idle"], ["done", "Finished"], ["stop", "Ended early"], ["old", "Replaced"], ["out", "Outside the factory"]] as const, FULL = 12, SHOWN = 10;
const group = (r: Row) => (r.outside ? "out" : r.state === "stop" && r.replacedBy ? "old" : r.state), rank = (r: Row) => GROUPS.findIndex(([k]) => k === group(r));

// a lab that looks for new questions works without a study, so no row would show it
export const atIdeas = (d: Front): string => d.rooms.filter((r) => r.busy).map((r) => `<p class="ideas">The ${esc(r.name)} works on its ideas.</p>`).join("");

type Plate = (r: Row) => { tone: string; href: string; sign?: string } | null;   // sign: a job of a project has the sign of its team, and no colour of a lab
export const studyRows = (xs: Row[], all: Row[], d: Front, plate: Plate = () => null): string => (xs.length ? `<ol class="studies">${xs.map(rowOf(all, d, "state", plate)).join("")}</ol>` : "");
function rowOf(rs: Row[], d: Front, by: "state" | "lab", plate: Plate = () => null, now = Date.now() / 1000): (r: Row) => string {
  const live = new Map(d.live.map((s) => [s.id, s])), code = new Map(rs.map((r) => [r.id, r.topic || r.code]));
  const fact = (r: Row) => { const s = live.get(r.id), g = group(r); return g === "you" ? s?.ask || "" : g === "run" ? r.stage : g === "old" ? `Replaced by ${code.get(r.replacedBy) || r.replacedBy}` : g === "stop" ? (by === "lab" ? "Ended early" : `At ${r.stage[0].toLowerCase()}${r.stage.slice(1)}`) : g === "pause" ? `${r.paused ? `Paused by ${r.paused === "you" ? "you" : "the factory"}. ` : ""}${r.kind === "e" || r.at < 1 ? r.stage : `At ${r.stage[0].toLowerCase()}${r.stage.slice(1)}`}` : r.outcome ? (by === "lab" ? finished(OUTCOME[r.outcome]) : OUTCOME[r.outcome]) : "Finished"; };
  const word = (r: Row) => { const s = live.get(r.id); return group(r) !== "you" ? "" : `<i class="word">${ASKS[s?.type === "fault" ? "fault" : s?.level === SIGNED ? "signature" : "decision"]}</i> `; };   // the one word in the colour of what waits, as in the drawing
  const when = (r: Row) => { const s = live.get(r.id); return s?.need ? (s.since ? span(now - s.since) : "") : s ? "now" : r.finished || r.last ? day(r.finished || r.last) : r.dateText.replace(/^(\d+ [A-Z][a-z]{2})[a-z]*$/, "$1") || "never"; };
  return (r: Row) => `<li><a class="row${r.state === "you" ? " need" : r.state === "run" ? " run" : ""}" href="${esc(r.href)}" data-study="${esc(r.id)}" data-code="${esc(r.code)}"><b>${by === "state" && plate(r) ? `${plate(r)!.sign || `<i class="sq ${plate(r)!.tone}"></i>`}<span class="vh">${esc(r.lab)}, </span>` : ""}${esc(r.code)}</b><strong>${esc(r.title || r.question)}</strong><small>${word(r)}${esc(fact(r))}</small><em>${esc(when(r))}</em></a></li>`;
}
export function studies(rs: Row[], d: Front, by: "state" | "lab", plate: (r: Row) => { tone: string; href: string } | null = () => null): string {   // plate: the colour and the page of the lab of a project
  const live = new Map(d.live.map((s) => [s.id, s])), turn = new Map(d.live.map((s, i) => [s.id, i])), row = rowOf(rs, d, by, plate);
  const sorted = [...rs].sort((a, b) => rank(a) - rank(b) || (turn.get(a.id) ?? 0) - (turn.get(b.id) ?? 0) || (b.finished || b.last) - (a.finished || a.last));
  const labs = [...new Set(sorted.map((r) => r.lab || "No lab"))].sort((a, b) => a.localeCompare(b));
  const parts: { key: string; name: string; xs: Row[] }[] = by === "state" ? GROUPS.map(([key, name]) => ({ key, name, xs: sorted.filter((r) => group(r) === key) })) : labs.map((name) => ({ key: name, name, xs: sorted.filter((r) => (r.lab || "No lab") === name) }));
  // what the studies without a result have cost together
  const total = (xs: Row[]) => { const cs = xs.flatMap((r) => (r.cost && r.cost.n ? [r.cost] : [])), blind = cs.reduce((a, c) => a + c.unknown, 0); return `<p class="mut total">${plural(xs.length, "project")}, ${dollars(cs.reduce((a, c) => a + c.known, 0))} in total${blind ? `, ${plural(blind, "run")} without a known cost` : ""}.</p>`; };
  const head = (p: (typeof parts)[number]) => { const t = by === "lab" ? plate(p.xs[0]) : null, n = p.xs.filter((r) => group(r) === "you").length, cost = p.xs.reduce((a, { cost: c }) => (c ? { known: a.known + c.known, unknown: a.unknown + c.unknown, open: a.open + c.open, n: a.n + c.n } : a), { known: 0, unknown: 0, open: 0, n: 0 }); return t ? `<h2 class="lab-name ${t.tone}">${t.href ? `<a href="${esc(t.href)}">${esc(p.name)}</a>` : esc(p.name)}<span>${n ? `<b>${n} ${n === 1 ? "waits" : "wait"} for you</b>` : ""}<span>${plural(p.xs.length, "project")}</span><span>${dollars(cost)}</span></span></h2>` : `<h2>${esc(p.name)}</h2>`; };
  const ideas = atIdeas(d), more = ideas ? `<section class="group"><h2>Labs at work</h2>${ideas}</section>` : "";
  return more + parts.filter((p) => p.xs.length).map((p) => { const must = p.xs.filter((r) => live.has(r.id)).length, cut = p.xs.length > FULL ? Math.max(SHOWN, must) : p.xs.length;
    return `<section class="group">${head(p)}${p.key === "stop" || p.key === "old" ? total(p.xs) : ""}<ol class="studies">${p.xs.slice(0, cut).map(row).join("")}</ol>${p.xs.length > cut ? `<details data-key="more-${by}-${esc(p.key)}"><summary>${count(p.xs.length - cut)} more</summary><ol class="studies">${p.xs.slice(cut).map(row).join("")}</ol></details>` : ""}</section>`; }).join("") || `<p class="none">No project yet.</p>`;
}
