// The parts of a study page: the report with its contents list, the agents' charts, and the thin line of stages.
// Report text is written by agents. It goes through markdown(), which escapes it; here only fixed tags are added to the result.
import { existsSync, lstatSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { dollars, esc, num } from "./html.ts";
import { markdown } from "./markdown.ts";
import { STAGES, type Model, type Proj } from "./model.ts";
import { PAUSED } from "./stats.ts";
import type { ProjectWords } from "./words.ts";

const RUN_ID = /^r[0-9]{14}-[0-9a-f]{6}$/, CHART = /^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,80}\.png$/;
const PNG = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

// ---------- charts ----------
// the folder with the charts of the newest analysis that drew any; the run id comes from the ledger
function chartDir(m: Model, project: string): string {
  for (const { run } of m.all("SELECT run FROM records WHERE project=? AND kind='result' AND run IS NOT NULL ORDER BY id DESC LIMIT 12", project)) {
    const d = join(m.cfg.state, "results", String(run), "out", "figures");
    if (RUN_ID.test(run) && existsSync(d) && readdirSync(d).some((f) => CHART.test(f))) return d;
  }
  return "";
}
export function chartNames(m: Model, project: string): string[] {
  const d = chartDir(m, project);
  return d ? readdirSync(d).filter((f) => CHART.test(f)).sort().slice(0, 12) : [];
}
export function chartFile(m: Model, project: string, name: string): Buffer | null {   // a real picture file of this project, or nothing
  if (!CHART.test(name) || !chartNames(m, project).includes(name)) return null;
  try {
    const f = join(chartDir(m, project), name), s = lstatSync(f);
    if (!s.isFile() || s.size > 5_000_000) return null;
    const b = readFileSync(f);
    return b.subarray(0, 8).equals(PNG) ? b : null;
  } catch { return null; }
}
export function chart(project: string, name: string, caption: string): string {
  return `<figure class="pic"><img src="/chart/${esc(project)}/${esc(name)}" alt="${esc(caption)}" loading="lazy"><figcaption>${esc(caption)}</figcaption></figure>`;
}
function axis(m: Model, project: string, name: string): string {   // what the script itself says the chart shows
  try {
    const l = JSON.parse(readFileSync(join(chartDir(m, project), name.replace(/\.png$/, ".json")), "utf8")).labels;
    return Array.isArray(l) && l.length ? `${l.slice(0, 2).join(", against ")}.` : "";
  } catch { return ""; }
}

// ---------- the report ----------
type Part = { id: string; title: string; src: string };
function split(src: string, mark: string): Part[] {   // cut at headings of one level, but not inside a code block
  const parts: Part[] = [{ id: "", title: "", src: "" }];
  let code = false;
  for (const l of src.split("\n")) {
    if (/^\s*```/.test(l)) code = !code;
    if (!code && l.startsWith(mark + " ")) { const title = l.slice(mark.length + 1).trim(); parts.push({ id: "s-" + title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40), title, src: "" }); }
    else parts[parts.length - 1].src += l + "\n";
  }
  return parts;
}
// "[C1]" becomes a link to the claim, and "0.3 (not re-derived)" a marked number. Code and tags stay untouched.
function marks(html: string, strength: Map<string, string>): string {
  return html.split(/(<pre>[\s\S]*?<\/pre>|<code>[\s\S]*?<\/code>|<[^>]+>)/).map((t, i) => (i % 2 ? t : t
    .replace(/\[(C\d{1,3})\]/g, (_, c) => (strength.has(c) ? `<a class="cl" href="#claim-${c}" title="Claim ${c}, ${esc(strength.get(c))} evidence">${c}</a>` : `<span class="cl">${c}</span>`))
    .replace(/(-?\d[\d.,]*(?:e-?\d+)?)((?: \((?:not re-derived|differs from the re-derivation|differs)\))+)/g, (_, n, tag) => (tag.includes("differs")
      ? `<span class="nd" title="The re-check gave a different number">${n}</span>` : `<span class="nr" title="Not re-checked">${n}</span>`)))).join("");
}
export function plainWords(src: string): string { return src.match(/^In plain (?:language|words):\s*(\S.*)$/m)?.[1] ?? ""; }
// the report itself says, before its appendix, that its question got no answer; the sentence that says so
export function opened(src: string): string {
  return src.split(/^## Appendix/im)[0].match(/[^.\n]*\bthe (?:\w+ ){0,2}question (?:is|remains|stays|was left) (?:still )?(?:unanswered|open)\b[^.\n]*\./i)?.[0].replace(/\s*\[C\d+\]/g, "").trim() ?? "";
}

export function report(m: Model | null, project: string, src: string, w: ProjectWords): string {
  const parts = split(src.replace(/\r/g, "").slice(0, 600_000), "##"), full = parts[0].src.match(/^#\s+(.+)$/m)?.[1] || "", lead = parts[0].src.replace(/^#\s+.+$/m, "").trim();
  const strength = new Map([...src.matchAll(/^\|\s*(C\d{1,3})\s*\|\s*([a-z ]{1,30}?)\s*\|/gm)].map((x) => [x[1], x[2]]));
  const main = parts.slice(1).filter((p) => !/^appendix/i.test(p.title)), back = parts.slice(1).filter((p) => /^appendix/i.test(p.title));
  const names = m ? chartNames(m, project) : [], html = (s: string) => marks(markdown(s), strength);
  const pics = names.length ? `<h2 id="s-charts">Charts</h2><p class="mut">Drawn by the agents’ own scripts.</p>${names.map((n) => chart(project, n, w.charts?.[n] || axis(m!, project, n) || n)).join("")}` : "";
  const toc = `<ol>${main.map((p) => `<li><a href="#${p.id}">${esc(p.title)}</a></li>${/^results$/i.test(p.title) && pics ? `<li><a href="#s-charts">Charts</a></li>` : ""}`).join("")}${
    pics && !main.some((p) => /^results$/i.test(p.title)) ? `<li><a href="#s-charts">Charts</a></li>` : ""}${back.map((p) => `<li><a href="#${p.id}">Appendix</a></li>`).join("")}</ol>`;
  const tagged = / \((?:not re-derived|differs)/.test(src), key = [
    w.letters?.length ? `In this report: ${w.letters.map(([a, b]) => `<b>${esc(a)}</b> is ${esc(b)}`).join(", ")}.` : "",
    strength.size ? "C1, C2 and so on lead to the claim that a sentence rests on." : "",
    tagged ? `A <span class="nr">dotted</span> number was not re-checked. For a <span class="nd">double-lined</span> number the re-check gave another value.` : ""].filter(Boolean).join(" ");
  const body = main.map((p) => `<h2 id="${p.id}">${esc(p.title)}</h2>${html(p.src)}${/^results$/i.test(p.title) ? pics : ""}`).join("");
  const appendix = back.map((p) => {
    const subs = split(p.src, "###");
    return `<details class="fold" id="${p.id}"><summary>Appendix: numbers, claims, sources and costs</summary>${html(subs[0].src)}${subs.slice(1).map((s) => {
      let h = html(s.src);
      if (/^claims\b/i.test(s.title)) h = h.replace(/<tr><td>(C\d{1,3})<\/td>/g, '<tr id="claim-$1"><td>$1</td>');
      return /^claims\b/i.test(s.title) ? `<h3>${esc(s.title)}</h3>${h}` : `<details class="fold"><summary>${esc(s.title)}</summary>${h}</details>`;
    }).join("")}</details>`; }).join("");
  return `<section class="rep" id="report"><nav class="toc" aria-label="Contents of the report"><p class="lb">Report</p>${toc}</nav><article class="md"><details class="ptoc"><summary>Contents of the report</summary>${toc}</details>
    <p class="mut fullt">${full ? `“${esc(full)}”. ` : ""}Written by the agents, in their terms.</p>${key ? `<p class="key">${key}</p>` : ""}${lead ? html(lead) : ""}${body}${main.some((p) => /^results$/i.test(p.title)) ? "" : pics}${appendix}</article></section>`;
}

// ---------- the line of stages ----------
export function path(m: Model, p: Proj): string {
  const all = STAGES[p.belt], done = p.state === "done", keys: string[] = p.belt === "e" ? [] : m.views.overview?.stages?.[p.mode] || [];
  const rows = m.all(`SELECT ${p.belt === "e" ? "t.type" : "t.stage"} AS k, COUNT(*) AS n, SUM(u.outcome='failed' AND NOT ${PAUSED}) AS bad, SUM(u.cost_usd) AS usd, SUM(u.cost_usd IS NULL) AS blind FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? GROUP BY 1`, p.id);
  const name = (k: string) => (p.belt === "e" ? (k === "trial" ? "Test runs" : cap(String(k).replace(/_/g, " "))) : all[keys.indexOf(k)]?.name || cap(String(k).replace(/^\d-/, "").replace(/-/g, " ")));
  if (p.belt !== "e") rows.sort((a, b) => (keys.indexOf(a.k) + 99) % 99 - (keys.indexOf(b.k) + 99) % 99);
  const past = done ? p.passed ?? all.length : p.at, say = done && past < all.length ? "All runs done, no export yet" : done ? `All ${all.length} stages done` : p.state === "stop" ? `Ended in ${all[p.at].name}, stage ${p.at + 1} of ${all.length}` : `${all[p.at].name}, stage ${p.at + 1} of ${all.length}`;
  return `<details class="path" data-key="path"><summary data-s="${esc(say)}. Runs and cost by ${p.belt === "e" ? "kind" : "stage"}" aria-label="${esc(all.map((s) => s.name).join(" "))}. ${esc(say)}. Open for runs and cost." style="--n:${all.length}">${all.map((s, i) => `<span${i < past ? "" : i === p.at && !done ? ' class="now"' : ' class="no"'}>${esc(s.name)}</span>`).join(" ")}</summary>${
    rows.length ? `<div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr><th>${p.belt === "e" ? "Kind" : "Stage"}</th><th class="n">Runs</th><th class="n">Failed</th><th class="n">Cost</th></tr></thead><tbody>${rows.map((r) => `<tr><td>${esc(name(r.k))}</td><td class="n">${num(r.n)}</td><td class="n">${num(r.bad || 0)}</td><td class="n">${r.usd === null ? "not known" : esc(dollars(r.usd)) + (r.blind ? " or more" : "")}</td></tr>`).join("")}</tbody></table></div>` : `<p class="mut">No runs yet.</p>`}</details>`;
}
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export type Fact = [string, string, string?];   // name, value, small print; values are HTML, already escaped
export const facts = (xs: Fact[]) => `<dl class="sfacts">${xs.map(([k, v, s]) => `<div><dt>${esc(k)}</dt><dd>${v}</dd>${s ? `<dd>${s}</dd>` : ""}</div>`).join("")}</dl>`;

// short texts under the summary: what was done, what it means, what it does not say
export function points(w: { points?: ProjectWords["points"] }, link: (id: string) => string): string {
  return w.points?.length ? `<section class="pts">${w.points.map((x) => `<div><h2>${esc(x.h)}</h2>${x.t ? `<p>${esc(x.t)}</p>` : ""}${x.l ? `<ul>${x.l.map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}${(x.see || []).map((id) => `<p>${link(id)}</p>`).join("")}</div>`).join("")}</section>` : "";
}
