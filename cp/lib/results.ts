// What the studies found out, sorted by how far one can trust it: a row for each grade, the list, and one result on the right side.
// Everything comes from rows.ts. A result that nobody has graded or put in plain words says so.
import { door } from "./details.ts";
import { figure, squares } from "./figure.ts";
import { count, esc, plural } from "./html.ts";
import { OUTCOME, type Row } from "./rows.ts";

export const LEVELS = [
  { key: "strong", name: "Strong", head: "Strong evidence", text: "Nothing has reached this grade yet.", full: "The answer is well supported." },
  { key: "moderate", name: "Moderate", head: "Moderate evidence", text: "Firmer than a first sign, but not proof yet." },
  { key: "weak", name: "Weak", head: "Weak evidence", text: "A first sign. Test again before you build on it." },
  { key: "test", name: "Small test", head: "Small tests", text: "Too few tasks to be sure." },
  { key: "open", name: "No answer", head: "No answer", text: "The question is still open." },
  { key: "released", name: "Released", head: "Released software", text: "Programs that passed their last review and were released." },
  { key: "none", name: "Not graded", head: "Not graded", text: "Nobody has rated how strong the evidence is." }] as const;
export type Level = (typeof LEVELS)[number]["key"];
// "" is a study without a result: it is still open, it was replaced, or it never got that far
export function level(r: Row): Level | "" {
  if (r.outside) return "none";
  if (r.state === "you" || r.state === "run") return "";
  if (r.kind === "e") return r.state === "stop" ? (r.replacedBy ? "" : r.why ? "open" : "") : r.state === "done" ? (r.answer ? "none" : "") : r.answer ? "test" : "";
  if (r.state === "stop") return !r.replacedBy && r.why ? "open" : "";
  if (r.state !== "done") return "";
  if (r.outcome === "released") return "released";
  return r.outcome === "open" || r.outcome === "untested" ? "open" : r.evidence || "none";
}
export const results = (rs: Row[]) => rs.filter(level).sort((a, b) => (b.finished || b.last) - (a.finished || a.last));
const on = (rs: Row[], k: string) => rs.filter((r) => level(r) === k), says = (r: Row) => r.answer || r.why, name = (r: Row) => r.topic || r.code;
const at = (r: Row) => `href="${esc(r.href)}" data-study="${esc(r.id)}" data-code="${esc(r.code)}"`;

// ---------- the grades: one flat row for each that has a result, with a small room for each project ----------
const word = (r: Row) => { const v = r.verdict.replace(/^It recommends: /, "").replace(/[.]$/, ""), o = level(r) === "open" ? OUTCOME.untested : r.outcome ? OUTCOME[r.outcome] : "Finished"; return level(r) !== "open" && v && v.length <= 24 ? v[0].toUpperCase() + v.slice(1) : o; };
export function shelf(all: Row[], tone: (r: Row) => string = () => ""): string {   // tone: the colour of the lab, "" for one without
  const rs = results(all); if (!rs.length) return `<p class="none">No result yet.</p>`;
  const link = (l: (typeof LEVELS)[number], cls: string, n: number, body: string) => `<a class="${cls}" href="?study=${l.key}" data-study="level:${l.key}" data-code="${l.key}" aria-label="${l.name === l.head ? l.head : `${l.name}. ${l.head}`}, ${n}">${body}</a>`;
  const empty = LEVELS.slice(0, 4).filter((l) => !on(rs, l.key).length);
  return `<div class="grades">${LEVELS.map((l) => { const g = on(rs, l.key); return g.length ? `<section>${link(l, "grade", g.length, `<b>${l.name}</b><span>${plural(g.length, "result")}</span>`)}<div><p>${l.key === "strong" ? l.full : l.text}</p><ul>${g.map((r) => `<li><a class="room1" ${at(r)} aria-label="${esc(`${r.code} ${name(r)}: ${says(r)}`)}"><span><i class="sq ${esc(tone(r) || "nolab")}"></i><b>${esc(r.code)}</b> ${esc(word(r))}</span><small>${esc(name(r))}</small></a></li>`).join("")}</ul></div></section>` : ""; }).join("")}</div>${
    empty.length ? `<p class="none1">No result has reached ${empty.length === 1 ? "this grade" : "these grades"} yet: ${empty.map((l) => link(l, "", 0, l.name.toLowerCase())).join(", ")}.</p>` : ""}`;
}
export function list(all: Row[]): string {
  const rs = results(all); if (!rs.length) return `<p class="none">No result yet.</p>`;
  return `<ol class="answers">${LEVELS.map((l) => on(rs, l.key).map((r, i) => `<li><a class="row" ${at(r)}><span>${i ? `<span class="vh">${l.name}</span>` : l.name}</span><strong>${esc(says(r))}</strong><small>${esc(r.question)}</small></a></li>`).join("")).join("")}</ol>`;
}

// ---------- the right side ----------
export function levelSide(all: Row[], key: string): string | null {
  const l = LEVELS.find((x) => x.key === key), g = on(results(all), key); if (!l) return null;
  return `<p class="k"><span>${g.length ? `${count(g.length)} ${g.length === 1 ? "result" : "results"}` : "No result"}</span></p><h2 class="ttl">${l.head}</h2><p>${l.key === "strong" && g.length ? l.full : l.text}</p>${g.length ? `<ul class="on5">${g.map((r) => `<li><a ${at(r)}><span>${esc(name(r))}</span>${esc(r.verdict.length > 6 ? r.verdict : says(r))}</a></li>`).join("")}</ul>` : ""}`;
}
export function resultSide(r: Row): string {   // the facts above it (facts.ts) say when, and what it cost
  const l = LEVELS.find((x) => x.key === level(r)), pic = figure(r.figure) + squares(r.squares), checks = r.check ? [`${r.check.text}.`, r.checkNote ? `All key numbers: ${r.checkNote}.` : ""] : r.checkNote ? [`Re-check: ${r.checkNote}.`] : r.outcome === "released" ? [r.tests ? `${r.tests} in the last full check.` : "No test result is recorded."] : r.kind === "e" || l?.key === "open" ? [] : ["No independent re-check is recorded."];
  if (l) checks.unshift(`${l.head.replace("Small tests", "Small test")}.`);   // how sure it is, and what was checked, in one line
  const told = r.state === "stop" && !!r.why && says(r) === r.why;   // the facts above say why it ended
  return `<p>${esc(r.question)}</p>${told ? "" : `<h2 class="ttl said">${esc(says(r) || "No result is written yet.")}</h2>`}${r.answer && r.why ? `<p>${esc(r.why)}</p>` : ""}${pic ? `<figure>${pic}${r.caption ? `<figcaption>${esc(r.caption)}</figcaption>` : ""}</figure>` : ""}${
    checks.length ? `<p class="gap">${esc(checks.filter(Boolean).join(" "))}</p>` : ""}${r.outside ? `<p class="gap">Run by hand, outside the factory and without its checks.</p>` : ""}${door(r.href)}`;
}
