// The home page below its first screen: what came out, what waits, what changed since yesterday and what it cost.
// Every part is one function that returns HTML, so the page can put them in any order.
import { count, day, dollars, esc, longDay, plural } from "./html.ts";
import type { Model, Proj } from "./model.ts";
import { blind, sinceYesterday, spent, yesterdayTable, type Seen } from "./now.ts";
import { EVIDENCE, type Row } from "./rows.ts";
import { dayStart, sumCost } from "./stats.ts";

const head = (h: string, note: string, go: string) => `<h2>${h}</h2><p class="note">${note}</p><p class="go2">${go}</p>`;
const when = (t: number, now: number) => (!t ? "" : t >= dayStart(now) ? "finished today" : t >= dayStart(now, -1) ? "finished yesterday" : `finished ${longDay(t)}`);
const ev = (r: Row) => (r.evidence ? EVIDENCE[r.evidence] : "");

export function found(rs: Row[], now = Date.now() / 1000): string {
  const all = rs.filter((r) => r.state === "done" && !r.outside && r.kind !== "e").sort((a, b) => b.finished - a.finished), big = all.slice(0, 3), four = all.slice(3, 7);
  const line = (r: Row) => `<p class="meta"><b>${esc(r.code)}</b>${[when(r.finished, now), r.costText].filter(Boolean).map((x) => `, ${esc(x)}`).join("")}</p>`;
  const verdict = (r: Row) => (r.outcome === "open" || r.outcome === "unknown" ? "Open." : r.verdict), rest = (r: Row) => [r.outcome === "open" || r.outcome === "unknown" ? r.answer : r.rest, ev(r) ? `${ev(r)}.` : ""].filter(Boolean).join(" ");
  return `<section class="sec grid" id="found">${head("What came out", all.length ? `${count(all.length)} ${all.length === 1 ? "study" : "studies"}, newest first` : "No finished study yet.", `<a href="/results">All results</a>`)}${
    big.map((r) => `<article class="find"><h3><a href="${esc(r.href)}">${esc(r.question)}</a></h3><p class="ver${verdict(r).length > 34 ? " long" : ""}">${esc(verdict(r))}</p><div class="res1"><p>${esc(rest(r))}</p>${line(r)}</div></article>`).join("")}${
    four.length ? `<ul class="four">${four.map((r) => `<li><p class="meta"><b>${esc(r.code)}</b>${ev(r) ? `, ${ev(r).toLowerCase()}` : ""}</p><h3><a href="${esc(r.href)}">${esc(r.question)}</a></h3><p><strong>${esc(verdict(r))}</strong> ${esc(r.outcome === "open" || r.outcome === "unknown" ? r.answer : r.rest)}</p></li>`).join("")}</ul>` : ""}</section>`;
}

const SHOWN = 8;
export const dot = (html: string) => (/[.?!…]$|<\/button>$/.test(html.trim()) || !html ? html : `${html}.`);
// state: where a study stands, as HTML
export function waiting(ps: { p: Proj; r: Row; state: string }[], ended: number): string {
  if (!ps.length && !ended) return "";
  const more = ps.length - SHOWN, gone = ended ? `${count(ended)} more ${ended === 1 ? "study" : "studies"} ended early.` : "";
  return `<section class="sec grid" id="waiting">${head("Waiting on the belts", `${ps.length ? "Nobody works on these now." : "Nothing waits."} ${gone}`, `<a href="/studies">All studies</a>`)}<ul class="four">${
    ps.slice(0, SHOWN).map(({ r, state }) => `<li><p class="meta"><b>${esc(r.code)}</b>, ${esc(r.kind === "e" ? r.stage.toLowerCase() : `at ${r.stage}`)}</p><h3><a href="${esc(r.href)}">${esc(r.question)}</a></h3><p>${r.answer && r.checked ? `<strong>${esc(r.verdict)}</strong> ` : ""}${dot(state)}</p></li>`).join("")}</ul>${
    more > 0 ? `<p class="note wide1">${plural(more, "more study waits", "more studies wait")}. <a href="/studies">See all</a></p>` : ""}</section>`;
}

export function days(models: Model[], now = Date.now() / 1000): { t: number; cost: ReturnType<typeof sumCost> }[] {
  return [6, 5, 4, 3, 2, 1, 0].map((k) => { const a = dayStart(now, -k), b = dayStart(now, 1 - k); return { t: a, cost: sumCost(models.flatMap((m) => m.stats.runsSince(a).filter((r) => r.started < b))) }; });
}
export function sinceThen(seen: Seen[], extra: string, now = Date.now() / 1000): string {
  const { lines, rows, total } = sinceYesterday(seen, now), week = days(seen.map((v) => v.m), now), top = Math.max(1, ...week.map((d) => d.cost.known)), d = new Date(now * 1000);
  const month = sumCost(seen.flatMap((v) => v.m.stats.runsSince(new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000))), name = (t: number, i: number) => (i === 6 ? "Today" : i === 0 || new Date(t * 1000).getDate() === 1 ? day(t) : String(new Date(t * 1000).getDate()));
  const price = (c: (typeof week)[0]["cost"]) => (!c.n ? "0" : spent(c));
  return `<section class="sec grid" id="since"><h2>Since yesterday</h2><div class="day">${lines.map((x) => `<p>${esc(x)}</p>`).join("")}${rows.length ? `<details class="yday" data-key="yday"><summary>Runs and cost of each study</summary>${yesterdayTable(rows)}${blind(total)}</details>` : ""}</div>
    <div class="cost"><ol class="bars" aria-label="Cost of each day, ${longDay(week[0].t)} to ${longDay(week[6].t)}">${week.map((x, i) => `<li style="--v:${Math.round((x.cost.known / top) * 1000) / 10}"><span class="vh">${longDay(x.t)}: </span>${esc(price(x.cost))}${x.cost.known ? "<i></i>" : ""}</li>`).join("")}</ol><ol class="days" aria-hidden="true">${week.map((x, i) => `<li>${name(x.t, i)}</li>`).join("")}</ol>
    <p>${month.n ? `${esc(dollars(month.known))} this month.` : "Nothing was spent this month."}${month.unknown ? ` ${plural(month.unknown, "run has", "runs have")} no known cost and ${month.unknown === 1 ? "is" : "are"} not in the sum.` : ""} ${extra}</p></div></section>`;
}
