// The costs of one project as one bar, with its numbers in one line below. The large picture of the money stands only on /money (moneypage.ts).
import { esc } from "./html.ts";

export type Part = { name: string; v: number; say: string; fill: "made" | "check" | "lost" | "free" };   // say: the amount in words. fill: how the part looks, the same as in the pictures of the money
export function costBar(xs: Part[], lead: string /* HTML */, whole = 0): string {   // whole: the limit, when there is one. What is not spent of it stays empty
  const parts = xs.filter((x) => x.v > 0), top = Math.max(whole, parts.reduce((a, x) => a + x.v, 0), 1e-9);
  return `<div class="bar1" aria-hidden="true">${parts.map((x) => `<i class="${x.fill}" style="--v:${((x.v / top) * 100).toFixed(2)}"></i>`).join("")}</div><p class="bar1l">${lead ? `<span>${lead}</span> ` : ""}${xs.map((x) => `<span><i class="${x.fill}" aria-hidden="true"></i>${esc(x.name)} <b>${esc(x.say)}</b></span>`).join(" ")}</p>`;
}
