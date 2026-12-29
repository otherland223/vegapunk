// What happened since yesterday and what each of the last seven days cost. It stands under the list of all studies.
import { day, dollars, esc, longDay, plural } from "./html.ts";
import type { Model } from "./model.ts";
import { blind, sinceYesterday, spent, yesterdayTable, type Seen } from "./now.ts";
import { dayStart, sumCost } from "./stats.ts";

export const dot = (html: string) => (/[.?!…]$|<\/button>$/.test(html.trim()) || !html ? html : `${html}.`);
export function days(models: Model[], now = Date.now() / 1000): { t: number; cost: ReturnType<typeof sumCost> }[] {
  return [6, 5, 4, 3, 2, 1, 0].map((k) => { const a = dayStart(now, -k), b = dayStart(now, 1 - k); return { t: a, cost: sumCost(models.flatMap((m) => m.stats.runsSince(a).filter((r) => r.started < b))) }; });
}
export function sinceThen(seen: Seen[], extra: string, now = Date.now() / 1000): string {
  const { lines, rows, total } = sinceYesterday(seen, now), week = days(seen.map((v) => v.m), now), top = Math.max(1, ...week.map((d) => d.cost.known)), d = new Date(now * 1000);
  const month = sumCost(seen.flatMap((v) => v.m.stats.runsSince(new Date(d.getFullYear(), d.getMonth(), 1).getTime() / 1000))), name = (t: number, i: number) => (i === 6 ? "Today" : i === 0 || new Date(t * 1000).getDate() === 1 ? day(t) : String(new Date(t * 1000).getDate()));
  const price = (c: (typeof week)[0]["cost"]) => (!c.n ? "0" : spent(c));
  return `<section class="group" id="since"><h2>Since yesterday</h2><div class="day">${lines.map((x) => `<p>${esc(x)}</p>`).join("")}${rows.length ? `<details class="yday" data-key="yday"><summary>Runs and cost of each project</summary>${yesterdayTable(rows)}${blind(total)}</details>` : ""}</div>
    <div class="cost"><ol class="bars" aria-label="Cost of each day, ${longDay(week[0].t)} to ${longDay(week[6].t)}">${week.map((x, i) => `<li style="--v:${Math.round((x.cost.known / top) * 1000) / 10}"><span class="vh">${longDay(x.t)}: </span>${esc(price(x.cost))}${x.cost.known ? "<i></i>" : ""}</li>`).join("")}</ol><ol class="days" aria-hidden="true">${week.map((x, i) => `<li>${name(x.t, i)}</li>`).join("")}</ol>
    <p>${month.n ? `${esc(dollars(month.known))} this month.` : "Nothing was spent this month."}${month.unknown ? ` ${plural(month.unknown, "run has", "runs have")} no known cost and ${month.unknown === 1 ? "is" : "are"} not in the sum.` : ""} ${extra}</p></div></section>`;
}
