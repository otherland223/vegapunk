// What the studies found out, sorted by how far one can trust it: the shelf, the list, and one result on the right side.
// Everything comes from rows.ts. A result that nobody has graded or put in plain words says so.
import { door } from "./details.ts";
import { figure, squares } from "./figure.ts";
import { count, esc, longDay } from "./html.ts";
import type { Row } from "./rows.ts";
import { wide } from "./type.ts";

export const LEVELS = [
  { key: "strong", name: "Strong", head: "Strong evidence", text: "Nothing has reached this shelf yet.", full: "The question is well supported." },
  { key: "moderate", name: "Moderate", head: "Moderate evidence", text: "Firmer than a first sign, but not proof yet." },
  { key: "weak", name: "Weak", head: "Weak evidence", text: "A first sign. Test again before you build on it." },
  { key: "test", name: "Small test", head: "Small tests", text: "Too few tasks to be sure." },
  { key: "open", name: "No answer", head: "No answer", text: "The question is still open." },
  { key: "released", name: "Released", head: "Released software", text: "Programs that passed their last review and were released." },
  { key: "none", name: "Not graded", head: "Not graded", text: "No grade is recorded for these." }] as const;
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

// ---------- the shelf: seen from the front and a little from above ----------
type Rack = { W: number; x0: number; bw: number; bh: number; gap: number; step: number; top: number; dx: number; dy: number; above: boolean; cls: string };
function lines(s: string, w: number, size: number): string[] {
  const out: string[] = []; for (const x of s.split(/\s+/)) { const l = out.length - 1; if (l >= 0 && wide(`${out[l]} ${x}`, size) <= w) out[l] += ` ${x}`; else out.push(x); }
  const cut = (t: string) => { let c = t; while (wide(c, size) > w && c.length > 2) c = `${c.replace(/…$/, "").slice(0, -1)}…`; return c; };
  return (out.length > 2 ? [out[0], `${out[1]}…`] : out).map(cut);
}
function rack(rs: Row[], o: Rack): string {
  const { W, x0, bw, bh, gap, step, dx, dy } = o, B = 9, X = x0 + (o.above ? 8 : 14), per = Math.floor((W - 26 - X + gap) / (bw + gap)); let y = o.top, h = "";
  const block = (x: number, t: number, w: number, hh: number, a: number, b: number) => `<path class="t" d="M${x} ${t}l${a} ${-b}h${w}l${-a} ${b}z"/><path class="r" d="M${x + w} ${t}l${a} ${-b}v${hh}l${-a} ${b}z"/><path class="f" d="M${x} ${t}h${w}v${hh}h${-w}z"/>`;
  for (const l of LEVELS) { const g = on(rs, l.key); if ((l.key === "none" || l.key === "released") && !g.length) continue;
    for (let i = 0; i === 0 || i < g.length; i += per) {
      const one = g.slice(i, i + per), board = l.key === "none" ? "" : block(x0, y, W - x0 - 26, B, 26, 16), text = i ? "" : `<text class="lab" x="0" y="${o.above ? y - bh - 19 : y - bh / 2 + 1}">${l.name}</text>`;
      h += i ? board : `<a class="shelf1" href="?study=${l.key}" data-study="level:${l.key}" data-code="${l.key}" aria-label="${l.name === l.head ? l.head : `${l.name}. ${l.head}`}, ${g.length}"><rect class="hit" x="0" y="${y - bh - 20}" width="${W}" height="${step - 2}"/>${board}${text}</a>`;
      one.forEach((r, j) => { const x = X + j * (bw + gap), t = y - bh - 5, ls = o.above ? [r.code] : lines(name(r), bw - 18, 15); h += `<a class="box ${l.key}" ${at(r)} aria-label="${esc(`${r.code} ${name(r)}: ${says(r)}`)}">${block(x, t, bw, bh, dx, dy)}${ls.map((s, n) => `<text x="${o.above ? x + bw / 2 : x + 11}"${o.above ? ' text-anchor="middle"' : ""} y="${t + bh / 2 + 5.5 + (n - (ls.length - 1) / 2) * 18}">${esc(s)}</text>`).join(" ")}</a>`; });
      y += step;
    } }
  return `<svg class="rack ${o.cls}" viewBox="0 0 ${W} ${y - step + 14}" role="group" aria-label="Results on shelves, the firmest on top">${h}</svg>`;
}
export function shelf(all: Row[]): string {
  const rs = results(all); if (!rs.length) return `<p class="none">No result yet.</p>`;
  return rack(rs, { cls: "wide", above: false, W: 884, x0: 118, bw: 122, bh: 52, gap: 24, step: 99, top: 72, dx: 12, dy: 8 }) + rack(rs, { cls: "slim", above: true, W: 350, x0: 0, bw: 50, bh: 32, gap: 12, step: 86, top: 58, dx: 7, dy: 5 });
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
export function resultSide(r: Row): string {
  const l = LEVELS.find((x) => x.key === level(r)), pic = figure(r.figure) + squares(r.squares), checks = r.check ? [`${r.check.text}.`, r.checkNote ? `All key numbers: ${r.checkNote}.` : ""] : r.checkNote ? [`Re-check: ${r.checkNote}.`] : r.outcome === "released" ? [r.tests ? `${r.tests} in the last full check.` : "No test result is recorded."] : r.kind === "e" || l?.key === "open" ? [] : ["No independent re-check is recorded."];
  const when = r.finished ? longDay(r.finished) : r.dateText;
  return `<p class="k"><b>${esc(r.code)}</b> <span>${l ? l.head.replace("Small tests", "Small test") : ""}</span></p><p>${esc(r.question)}</p><h2 class="ttl said">${esc(says(r) || "No result is written yet.")}</h2>${r.answer && r.why ? `<p>${esc(r.why)}</p>` : ""}${pic ? `<figure>${pic}${r.caption ? `<figcaption>${esc(r.caption)}</figcaption>` : ""}</figure>` : ""}${
    checks.length ? `<p class="gap">${esc(checks.filter(Boolean).join(" "))}</p>` : ""}${r.outside ? `<p class="gap">Run by hand, outside the factory and without its checks.</p>` : ""}<p class="mut">${esc([r.lab, when, r.costText === "not known" ? "cost not known" : r.costText].filter(Boolean).join(", "))}</p>${door(r.href)}`;
}
