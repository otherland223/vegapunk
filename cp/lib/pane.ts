// The display area of the frame: a head that says what is shown, then the content. Lab, project and question all stand in the same
// place and in the same order. The head has the colour of the lab, as its bar in the picture.
import type { Study } from "../views/kit.ts";
import { dollars, esc, plural } from "./html.ts";
import type { Kind } from "./model.ts";
import { signOf } from "./way.ts";

export const WORK: Record<Kind, string> = { r: "Study", e: "Experiment", s: "Software", d: "Discovery" }, CREW: Record<Kind, string> = { r: "Research team", e: "Experiment team", s: "Software team", d: "Discovery team" };
// kind: "Lab", "Study", "Question". first: said in place of it as long as the owner has chosen nothing. tone "": no lab, so no colour
export function paneHead(o: { kind: string; more?: string; name: string; tone: string; sign: Kind | ""; first?: string }): string {
  return `<header class="pane-hd ${o.tone || "plain"}">${o.sign ? signOf(o.sign) : ""}<p><small><span class="if-chosen">${esc(o.kind)}</span><span class="if-first">${esc(o.first || o.kind)}</span>${o.more ? `, ${o.more}` : ""}</small><b>${esc(o.name)}</b></p></header>`;
}
export type LabCard = { name: string; purpose: string; kinds: Kind[]; tone: string; href: string; studies: Study[]; asks: { id: string; href: string; key: string; code: string; topic: string; ask: string; since: string }[]; works: { id: string; href: string; code: string; topic: string; now: string }[]; busy: boolean; facts: string; own: number; share: number | null };
const study = (id: string, href: string, key: string, body: string) => `<a href="${esc(href)}" data-study="${esc(id)}" data-code="${esc(key)}">${body}</a>`;
export function labPane(l: LabCard, hrefOf: (x: Study) => string): string {
  const done = l.studies.filter((x) => x.state === "done").sort((a, b) => b.last - a.last), rest = l.studies.filter((x) => x.state === "rest" && !x.after), old = l.studies.filter((x) => x.after), ended = l.studies.filter((x) => x.state === "ended" && !x.after), some = done.slice(0, 5);
  const names = (xs: Study[]) => xs.map((x) => study(x.id, hrefOf(x), x.code, `${esc(x.code)} ${esc(x.short)}`)).join(", ");
  const paid = [...l.studies.map((x) => ({ x, name: `${x.code} ${x.short}`.trim(), v: x.cost || 0 })), ...(l.own >= 0.5 ? [{ x: null, name: "The lab itself", v: l.own }] : [])].sort((a, b) => b.v - a.v), top = paid.slice(0, 6), left = paid.slice(6), most = Math.max(1, ...top.map((q) => q.v));
  return `${paneHead({ kind: "Lab", more: esc(l.kinds.map((k) => CREW[k]).join(" and ")), name: l.name, tone: l.tone, sign: l.kinds[0] || "" })}${l.facts}<div class="lab-pane">${l.purpose ? `<p>${esc(l.purpose)}</p>` : ""}
    ${l.asks.length ? `<h3>Waits for you</h3><ul class="need">${l.asks.map((x) => `<li>${study(x.id, x.href, x.key, `<b>${esc(x.code)} ${esc(x.topic)}</b>`)}${x.since ? ` <small>${esc(x.since)}</small>` : ""}<br>${esc(x.ask)}</li>`).join("")}</ul>` : ""}
    ${l.works.length ? `<h3>Works now</h3><ul class="now1">${l.works.map((x) => `<li>${study(x.id, x.href, x.code, `<b>${esc(x.code)} ${esc(x.topic)}</b>`)}${x.now}</li>`).join("")}</ul>` : ""}
    ${some.length ? `<h3>Newest results</h3><ul>${some.map((x) => `<li>${study(x.id, hrefOf(x), x.code, `<b>${esc(x.code)}</b> ${esc(x.short || x.title)}`)}${x.answer ? `: ${esc(x.answer)}` : ""}</li>`).join("")}</ul>` : ""}
    ${rest.length ? `<h3>Idle</h3><p>${names(rest)}</p>` : ""}${ended.length ? `<h3>Ended early</h3><p>${names(ended)}</p>` : ""}${old.length ? `<h3>Replaced</h3><p>${old.map((x) => `${names([x])} by ${esc(x.after)}`).join(", ")}</p>` : ""}
    <h3>Cost by project${l.share === null ? "" : `, together ${l.share}% of all money`}</h3><table class="paid"><tbody>${top.map((q) => `<tr><th scope="row">${q.x ? study(q.x.id, hrefOf(q.x), q.x.code, esc(q.name)) : esc(q.name)}</th><td aria-hidden="true"><i style="--w:${Math.round((q.v / most) * 100)}%"></i></td><td class="n">${esc(dollars(q.v))}</td></tr>`).join("")}${left.length ? `<tr><th scope="row">${plural(left.length, "other", "others")}</th><td></td><td class="n">${esc(dollars(left.reduce((a, q) => a + q.v, 0)))}</td></tr>` : ""}</tbody></table>
    </div>${l.href ? `<p class="foot1"><a class="btn go" href="${esc(l.href)}">Open the lab</a></p>` : ""}`;
}
// the short row above the picture: another way to a lab
export const labRow = (ls: { slug: string; name: string; full: string }[]): string => ls.length < 2 ? "" : `<nav class="pick" aria-label="Show one lab"><a href="/" data-lab-of="" aria-current="true">All labs</a>${ls.map((l) => `<a href="/?lab=${esc(encodeURIComponent(l.slug))}" data-lab-of="${esc(l.slug)}" title="${esc(l.full)}">${esc(l.name)}</a>`).join("")}</nav>`;
