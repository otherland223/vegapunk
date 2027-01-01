// The one arrangement of Home, Studies and Results: a line of views, the view on the left, the chosen study on the right.
// static/pick.js switches the view and the study. View and study stand in the address (?view=questions&study=M30).
import { esc } from "./html.ts";

export type View1 = { id: string; name: string; frag: string; html: string; list?: boolean; lazy?: boolean };   // lazy: read when it is first shown. list: on a phone its right side is hidden until something is chosen
export function frame(o: { label: string; views: View1[]; view: string; side: string; study: string; url: string; under?: string; more?: string; side1?: string; side2?: string; below?: string; quiet?: boolean; desk?: boolean; labs?: string; strip?: string; start?: string }): string {   // labs: the row of labs above the view. strip: the facts of what is chosen or pointed at (facts.ts), between that row and the view. start: what is shown while nothing is chosen. desk: the start page, the questions with the chosen one at the left, the view at the right, and static/join.js draws lines between them. quiet: the row of views is small, because the picture below it is the page. url: the fragment of the right side; study: the id shown there
  const now = o.views.find((v) => v.id === o.view) || o.views[0], first = o.views[0].id;
  const nav = `<nav class="sw${o.quiet ? " quiet" : ""}" aria-label="${esc(o.label)}">${o.views.map((v) => `<a href="?view=${esc(v.id)}" data-v="${esc(v.id)}" data-l="${esc(v.name)}"${v === now ? ' aria-current="true"' : ""}>${esc(v.name)}</a>`).join("")}${o.more || ""}</nav>`;
  const shown = `<aside class="side" data-side data-id="${esc(o.study)}"${o.start !== undefined ? ` data-start="${esc(o.start)}"${o.start === o.study ? " data-first-shown" : ""}` : ""} tabindex="-1" aria-label="What is chosen"><button type="button" class="ln shut" data-shut>Close</button><div data-side-body data-frag="${esc(o.url)}">${o.side}</div></aside>`;
  const left = `<div class="left">${nav}${o.labs || ""}${o.strip === undefined ? "" : `<div class="strip" id="facts" data-frag="/frag/facts">${o.strip}</div>`}
    ${o.views.map((v) => `<section class="view v-${esc(v.id)}" data-view="${esc(v.id)}"${v.list ? " data-long" : ""} aria-label="${esc(v.name)}"${v === now ? "" : " hidden"}><div data-${v.lazy && v !== now ? "lazy" : "frag"}="${esc(v.frag)}">${v.lazy && v !== now ? "" : v.html}</div></section>`).join("")}${o.desk ? "" : o.under || ""}</div>`;
  if (o.desk) return `<div class="desk${o.side1?.includes('class="asks many"') ? " many" : ""}" data-frame data-desk data-first="${esc(first)}"><div class="ask0">${o.side1 || ""}${shown}</div>${left}<svg class="join" data-join aria-hidden="true"></svg></div>${o.under || ""}${o.below || ""}`;
  return `<div class="frame" data-frame data-first="${esc(first)}"${now.list ? ' data-list=""' : ""}>
    <div class="col">${left}${o.below || ""}</div>
    <div class="col">${o.side1 || ""}${shown}${o.side2 || ""}</div></div>`;
}
