// @relation(SF-MON-001, SF-MON-002, SF-MON-003, SF-MON-004, SF-MON-005, scope=file)
// The money page and its smaller forms for the start page, one lab and one project. Every sentence here is fixed: the numbers come from lib/money.ts.
import { average, bought, costOf, FATES, flow, groups, open, PERIODS, steps, total, unknown, type Book, type Fate, type Flow, type Paid, type Step } from "./money.ts";
import { day, dollars, esc, longDay, num, plural, stamp, usd } from "./html.ts";
import { costBar } from "./bar.ts";
import { teamName } from "./lab.ts";
import { outcome, spent, taskWord } from "./now.ts";
import { wide } from "./type.ts";
import { wrap } from "../views/kit.ts";

const cents = (v: number) => "$" + (v / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const share = (v: number, of: number) => (of <= 0 ? "0%" : v > 0 && v / of < 0.01 ? "under 1%" : `${Math.round((100 * v) / of)}%`);
const big = (v: number) => (v >= 1e9 ? `${(v / 1e9).toFixed(1)} billion` : v >= 1e6 ? `${(v / 1e6).toFixed(1)} million` : v >= 1e4 ? `${num(Math.round(v / 1e3))} thousand` : num(v));
const up = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
type Head = string | [string];   // [name]: a column of words, the others hold numbers
// sum: the column that stands beside the name when a phone shows each row as a small block. said: shorter names of the columns there
const table = (label: string, head: Head[], rows: string[][], sum: number, foot?: string[], said: string[] = []) => {
  const names = head.map((h, i) => said[i] || (typeof h === "string" ? h : h[0])), cell = (c: string, i: number) => { const cls = [typeof head[i] === "string" ? "n" : "", i === sum ? "sum" : "", !c || c === ZERO ? "nil" : ""].filter(Boolean).join(" "); return i ? `<td role="cell"${cls ? ` class="${cls}"` : ""} data-l="${esc(names[i])}">${c}</td>` : `<th scope="row" role="rowheader">${c}</th>`; }, line = (r: string[]) => `<tr role="row">${r.map(cell).join("")}</tr>`;
  return `<div class="wide" tabindex="0" role="group" aria-label="${esc(label)}"><table class="stack" role="table"><thead role="rowgroup"><tr role="row">${head.map((h, i) => `<th scope="col" role="columnheader"${i && typeof h === "string" ? ' class="n"' : ""}>${esc(typeof h === "string" ? h : h[0])}</th>`).join("")}</tr></thead><tbody role="rowgroup">${rows.map(line).join("")}</tbody>${foot ? `<tfoot role="rowgroup">${line(foot)}</tfoot>` : ""}</table></div>`;
};
const ZERO = `<span class="mut">$0</span>`;
const fold = (key: string, title: string, body: string) => `<details class="fold" data-key="${key}"><summary>${title}</summary>${body}</details>`;

// ---------- the picture ----------
// Three columns: all money, a name plate for each part, and what became of it. A band is as thick as its share. A plate is as high as its bands,
// or as high as its words need. All words stand on a plate or beside the bands, never on them.
type Box = { y: number; h: number; mid: number; room: number };
function column(vs: number[], k: number, slots: number[], gap: number): { boxes: Box[]; height: number } {
  let y = 0; const boxes = vs.map((v, i) => { const h = v > 0 ? Math.max(1.5, v * k) : 0, room = Math.max(h, slots[i]), b = { y: y + (room - h) / 2, h, mid: y + room / 2, room }; y += room + gap; return b; });
  return { boxes, height: Math.max(0, y - gap) };
}
const fit = (s: string, max: number, size: number) => { if (wide(s, size, 600) <= max) return s; let t = s; while (t.length > 1 && wide(`${t}…`, size, 600) > max) t = t.slice(0, -1); return `${t.trimEnd()}…`; };
function named(s: string, max: number, size: number): string[] {   // a long name takes two lines, or three. Only a longer one is cut
  const ls = wrap(s, max, size, 600); return (ls.length > 3 ? [...ls.slice(0, 2), ls.slice(2).join(" ")] : ls).map((l) => fit(l, max, size));
}
function svg(f: Flow, slim: boolean): string {
  const W = slim ? 350 : 1200, bar = slim ? 8 : 16, plate = slim ? 132 : 290, X = slim ? [0, 52, 248] : [0, 380, 984], size = slim ? 13 : 16, slot = slim ? 40 : 48, gap = slim ? 8 : 12, top = slim ? 30 : 36, high = slim ? 360 : 340, k = high / f.sum;
  const fates = FATES.filter((x) => f.cents[x.key] > 0), say = f.rows.map((r) => named(r.name, plate - (slim ? 14 : 28), size)), a = column(f.rows.map((r) => r.sum), k, say.map((l) => slot + (l.length - 1) * size * 1.2), gap), b = column(fates.map((x) => f.cents[x.key]), k, fates.map(() => slot), gap), H = Math.max(a.height, b.height, high), shift = (c: { height: number }) => top + (H - c.height) / 2, ya = shift(a), yb = shift(b), y0 = top;
  const n = (v: number) => String(Math.round(v * 10) / 10), band = (x1: number, y1: number, h1: number, x2: number, y2: number, h2: number) => { const m = (x1 + x2) / 2; return `M${n(x1)} ${n(y1)}C${n(m)} ${n(y1)} ${n(m)} ${n(y2)} ${n(x2)} ${n(y2)}V${n(y2 + h2)}C${n(m)} ${n(y2 + h2)} ${n(m)} ${n(y1 + h1)} ${n(x1)} ${n(y1 + h1)}Z`; };
  const label = (x: number, mid: number, name: string[], v: number) => `<text x="${n(x)}" y="${n(mid - 3 - (name.length - 1) * size * 0.6)}" font-size="${size}">${name.map((l, i) => `<tspan class="b"${i ? ` x="${n(x)}" dy="${n(size * 1.2)}"` : ""}>${esc(l)}</tspan>`).join(" ")}<tspan x="${n(x)}" dy="${n(size * 1.2)}">${esc(dollars(v / 100))}, ${share(v, f.sum)}</tspan></text>`;
  let from = y0; const bands: { h: number; s: string }[] = [], texts: string[] = [], bars = [`<rect class="all" x="0" y="${n(y0)}" width="${bar}" height="${high}"/>`], used = fates.map(() => 0);
  f.rows.forEach((r, i) => {
    const box = a.boxes[i], y = ya + box.y, h0 = r.sum * k, tone = esc(r.tone || "other"); if (!r.sum) return;
    bands.push({ h: h0, s: `<path class="${tone}${h0 < 5 ? " thin" : ""}" d="${band(X[0] + bar, from, Math.max(1, h0), X[1], y, box.h)}"><title>${esc(r.name)}: ${cents(r.sum)}</title></path>` }); from += h0; let out = 0;
    fates.forEach((x, j) => { const v = r.cents[x.key]; if (!v) return; const to = b.boxes[j], p = box.h / r.sum, q = to.h / f.cents[x.key];
      bands.push({ h: v * k, s: `<path class="${tone}${v * k < 5 ? " thin" : ""}" d="${band(X[1] + plate, y + out * p, Math.max(1, v * p), X[2], yb + to.y + used[j] * q, Math.max(1, v * q))}"><title>${esc(r.name)}, ${x.name.toLowerCase()}: ${cents(v)}</title></path>` }); out += v; used[j] += v; });
    const t = `<g class="plate1 ${tone}"><rect x="${X[1] + 0.5}" y="${n(ya + box.mid - box.room / 2)}" width="${plate - 1}" height="${n(box.room)}"/>${label(X[1] + (slim ? 8 : 14), ya + box.mid, say[i], r.sum)}</g>`; texts.push(r.href ? `<a href="${esc(r.href)}" tabindex="-1">${t}</a>` : t);
  });
  fates.forEach((x, j) => { const box = b.boxes[j]; bars.push(`<rect class="all" x="${X[2]}" y="${n(yb + box.y)}" width="${bar}" height="${n(box.h)}"/>`); texts.push(label(X[2] + bar + (slim ? 6 : 14), yb + box.mid, [slim ? x.brief : x.name], f.cents[x.key])); });
  const whole = `<text x="0" y="${n(y0 - 12)}" font-size="${size}"><tspan class="b">All money, ${esc(dollars(f.sum / 100))}</tspan></text>`;
  return `<svg class="${slim ? "slim" : "wide1"}" viewBox="0 0 ${W} ${n(top + H + 2)}" role="group" aria-label="The money from left to right: from the whole to ${plural(f.rows.length, "part")}, and from there to what became of it. The table below has the same numbers.">${bands.sort((x, y) => y.h - x.h).map((x) => x.s).join("")}${bars.join("")}${texts.join("")}${whole}</svg>`;   // the thin bands last, so that a broad one never hides them
}
// The picture with its table. The table is the picture for a screen reader and for the exact amounts.
function flowTable(f: Flow, what: string): string {
  const used = FATES.filter((x) => f.cents[x.key] > 0), cell = (v: number) => (v ? cents(v) : ZERO);
  return table(`What became of the money, by ${what.toLowerCase()}`, [what, ...used.map((x) => x.name), "Sum", "Runs"], f.rows.map((r) => [r.href ? `<a href="${esc(r.href)}">${esc(r.name)}</a>` : esc(r.name), ...used.map((x) => cell(r.cents[x.key])), `<b>${cents(r.sum)}</b>`, num(r.runs)]), used.length + 1, ["All", ...used.map((x) => cents(f.cents[x.key])), cents(f.sum), num(f.runs)], ["", ...used.map((x) => x.brief), "Sum", "Runs"]);
}
export function picture(f: Flow, what: string, shut = "", note = ""): string {
  if (f.sum <= 0) return `<p class="none">No cost is known here yet.</p>`; const t = flowTable(f, what) + note;
  return `<div class="flow">${svg(f, false)}${svg(f, true)}</div>${shut ? fold(shut, "The same numbers as a table", t) : t}`;
}
// why the table can have fewer runs than the page names above it
const counted = (ps: Paid[]) => { const c = unknown(ps).length, l = open(ps).length, all = ps.length; return c + l ? `<p class="mut s">The table has the ${num(all - c - l)} runs with a known cost, of ${num(all)} in all.${c ? ` ${num(c)} ended without a known cost.` : ""}${l ? ` ${num(l)} ${l === 1 ? "is" : "are"} still at work.` : ""}</p>` : ""; };
export const meaning = () => `<details class="fold defs" id="groups" data-key="groups"><summary>What the groups mean</summary><p>Each run with a known cost counts once. It goes to the first group that fits, in this order: failed runs, checking, work outside projects, finished work, stopped projects, work in progress. So the parts add up to the whole.</p><dl>${FATES.map((x) => `<div><dt>${esc(x.name)}</dt><dd>${esc(x.text)}</dd></div>`).join("")}</dl></details>`;

// ---------- lists of bars ----------
type Bar = { name: string; href?: string; v: number; say: string; small?: string };
export function bars(xs: Bar[], label: string, key = "", most = 10): string {
  const top = Math.max(1e-9, ...xs.map((x) => x.v)), li = (x: Bar) => `<li><span>${x.href ? `<a href="${esc(x.href)}">${esc(x.name)}</a>` : esc(x.name)}${x.small ? `<small>${esc(x.small)}</small>` : ""}</span><i style="--v:${((x.v / top) * 100).toFixed(1)}"></i><b>${esc(x.say)}</b></li>`, list = (ys: Bar[]) => `<ul class="cb" aria-label="${esc(label)}">${ys.map(li).join("")}</ul>`;
  return xs.length <= most + 1 ? list(xs) : `${list(xs.slice(0, most))}${fold(key || "more", `${num(xs.length - most)} more`, list(xs.slice(most)))}`;
}
const by = (ps: Paid[], key: (p: Paid) => string): Bar[] => [...groups(ps, key)].map(([name, rs]) => ({ name, v: total(rs), say: spent(costOf(rs)), small: plural(rs.length, "run") })).sort((a, b) => b.v - a.v);
export function byStage(ps: Paid[]): Bar[] {   // in the order of the work, not of the cost
  const at = new Map(ps.map((p) => [p.stage, p.at])); return by(ps.filter((p) => p.inProject), (p) => p.stage).sort((a, b) => at.get(a.name)! - at.get(b.name)!).concat(by(ps.filter((p) => !p.inProject), () => "Outside projects"));
}
export const byRole = (ps: Paid[]) => bars(by(ps, (p) => p.role), "Cost by role", "roles", 8);

export function checking(ps: Paid[], b: Book, from = 0, only?: Set<string>): string {
  const check = ps.filter((p) => p.checking), c = total(check), all = total(ps), ds = b.decisions.filter((d) => d.t >= from && (!only || only.has(d.project))), asked = ds.filter((d) => d.asked), known = asked.filter((d) => d.changed !== null), changed = known.filter((d) => d.changed).length, failed = total(check.filter((p) => p.failed));
  if (!all) return "";
  return `<p><b>${share(c, all)} of the money went into checking</b>, ${esc(dollars(c))} of ${esc(dollars(all))}.${failed ? ` This share also counts checks that failed, ${esc(dollars(failed))}. The picture shows those as failed runs.` : ""}</p>${ds.length ? `<p>The checks made ${plural(ds.length, "decision")} and asked for changes in ${num(asked.length)}.${known.length ? ` After ${num(changed)} of these ${num(known.length)}, the next work at the same stage changed files.` : asked.length ? " The records do not say whether files changed after that." : ""}</p>` : `<p class="mut">No decision of a check is recorded here.</p>`}`;
}
// ---------- why it was expensive ----------
export function again(ps: Paid[]): string {
  const rs = ps.filter((p) => p.again), v = total(rs), all = total(ps); if (!all) return "";
  return rs.length ? `<p><b>${share(v, all)} of the money went into repeated rounds</b>, ${esc(spent(costOf(rs)))} in ${plural(rs.length, "run")}. A run counts as repeated when a check had already asked for changes at the same stage of the same project. Its new check counts too.</p>` : `<p><b>No round was repeated.</b> No run came after a check that asked for changes at the same stage.</p>`;
}
export function failed(ps: Paid[], key = "fails"): string {
  const fs = ps.filter((p) => p.failed); if (!fs.length) return `<p><b>No run failed.</b></p>`;
  const xs = [...groups(fs, (p) => p.why)].map(([name, rs]) => ({ name, v: total(rs), say: spent(costOf(rs)), small: plural(rs.length, "run") })).sort((a, b) => b.v - a.v);
  return `<p><b>${plural(fs.length, "run")} failed</b>, ${total(fs) ? `for ${esc(spent(costOf(fs)))}` : "with no known cost"}.</p>${bars(xs, "Failed runs by reason", key, 6)}`;
}
export function tokens(ps: Paid[]): string {
  const known = ps.filter((p) => p.tokens), sum = (f: (t: NonNullable<Paid["tokens"]>) => number) => known.reduce((a, p) => a + f(p.tokens!), 0), fresh = sum((t) => t.fresh), cached = sum((t) => t.cached), out = sum((t) => t.out), think = sum((t) => t.think || 0), told = known.filter((p) => p.tokens!.think !== null).length, stored = sum((t) => t.stored), all = fresh + cached + out;
  if (!all) return `<p class="none">No token counts are recorded here.</p>`;
  const none = known.length - told, row = (name: string, v: number, small: string) => ({ name, v, say: share(v, all), small: `${big(v)}${small ? `, ${small}` : ""}` });
  return `<p>${up(big(all))} tokens in ${plural(known.length, "run")}. A token is a short piece of text, often a part of a word.</p>${bars([row("Cached input", cached, "read again at each step"), row("New input", fresh, stored ? `${big(stored)} also stored in the cache` : ""), ...(told ? [row("Thinking", think, none ? `from ${num(told)} of ${plural(known.length, "run")}` : "")] : []), row("Output", out - think, told ? (none ? "with the thinking of the other runs" : "without thinking") : "with thinking, not told apart")], "Share of tokens by kind")}<p class="mut s">These are shares of tokens, not of money. The kinds have different prices, and only one price is recorded for a whole run.</p>`;
}
export function dearest(ps: Paid[], n = 10, inside = false): string {
  const xs = ps.filter((p) => p.usd).sort((a, b) => b.usd! - a.usd!).slice(0, n); if (!xs.length) return "";
  const res = (p: Paid) => outcome({ outcome: p.failed ? "failed" : p.ended === null ? null : "passed" });
  return table("The dearest runs", ["Run", "Cost", ...(inside ? [] : [["Project"] as Head]), ["What it did"], ["Result"], "Steps", "Tokens"], xs.map((p) => [`<a href="/run/${esc(p.id)}">${stamp(p.started)}</a>`, `<b>${esc(usd(p.usd))}</b>`, ...(inside ? [] : [p.inProject ? `<a href="/project/${esc(p.project)}">${esc(p.code)}</a>` : esc(p.lab)]), `${esc(p.role)}: ${esc(taskWord(p.type))}`, res(p), p.turns === null ? "" : num(p.turns), p.tokens ? big(p.tokens.fresh + p.tokens.cached + p.tokens.out) : ""]), 1);
}
export function notKnown(ps: Paid[], key = "blind"): string {
  const xs = unknown(ps), live = open(ps), li = (p: Paid) => `<li><a href="/run/${esc(p.id)}">${stamp(p.started)}</a> ${esc(p.code)}, ${esc(p.role)}: ${esc(taskWord(p.type))}${p.why ? ` <span class="mut">${esc(p.why)}</span>` : ""}</li>`;
  return `${xs.length ? `<p><b>${plural(xs.length, "run has", "runs have")} no known cost.</b> ${xs.length === 1 ? "It is" : "They are"} in no sum on this page, so the true total is higher.</p>${xs.length > 12 ? fold(key, `Name all ${num(xs.length)}`, `<ul class="plain">${xs.map(li).join("")}</ul>`) : `<ul class="plain">${xs.map(li).join("")}</ul>`}` : `<p><b>The cost of every finished run is known.</b></p>`}${live.length ? `<p class="mut">${plural(live.length, "run is", "runs are")} still at work. The cost is known when a run ends.</p>` : ""}`;
}

// ---------- what it bought ----------
const THING: Record<string, [string, string]> = { research: ["study", "studies"], software: ["product", "products"], experiment: ["experiment", "experiments"] };
export function results(b: Book): string {
  const ts = bought(b).filter((t) => t.items.length || t.stopped || t.outside); if (!ts.some((t) => t.items.length)) return `<p class="none">No project is finished yet.</p>`;
  return `<div class="buys">${ts.map((t) => { const [one, many] = Object.hasOwn(THING, t.team) ? THING[t.team] : ["project", "projects"], a = average(t), n = t.items.length;
    return `<section><h3>${esc(teamName(t.team))}</h3>${n ? `<p class="two"><span><b>${esc(dollars(a.plain))}</b> on average for a finished ${one}</span><span><b>${esc(dollars(a.all))}</b> with stopped projects and work outside projects</span></p><p class="mut s">${esc(dollars(t.own))} for ${plural(n, `finished ${one}`, `finished ${many}`)}, ${esc(dollars(t.stopped))} for stopped ones and ${esc(dollars(t.outside))} outside projects, divided by ${num(n)}. Open projects are left out: ${esc(dollars(t.open))} so far.</p>${bars(t.items.map((x) => ({ name: `${x.p.code} ${x.p.words.short || x.p.title}`, href: `/project/${x.p.id}`, v: x.c.known, say: spent(x.c), small: [x.check ? `${dollars(x.check)} for checks` : "", x.fail ? `${dollars(x.fail)} in failed runs` : "", x.c.unknown ? `${plural(x.c.unknown, "run")} without a known cost` : ""].filter(Boolean).join(", ") })), `Cost of each finished ${one}`, `buys-${t.team}`, 8)}` : `<p>No finished ${one} yet. ${esc(dollars(t.stopped + t.outside))} went into stopped ones and into work outside projects.</p>`}</section>`; }).join("")}</div>`;
}

// ---------- over time ----------
export function time(ps: Paid[], from: number, now: number): string {
  const { unit, steps: xs } = steps(ps, from, now), sum = (s: Step) => s.made + s.check + s.lost, top = Math.max(0, ...xs.map(sum)); if (!top) return `<p class="none">Nothing was spent in this time.</p>`;
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], name = (s: Step) => (unit === "month" ? `${MON[new Date(s.from * 1000).getMonth()]} ${new Date(s.from * 1000).getFullYear()}` : `${unit === "week" ? "Week of " : ""}${day(s.from)}`), short = (s: Step) => (unit === "month" ? MON[new Date(s.from * 1000).getMonth()] : day(s.from)), high = xs.findIndex((s) => sum(s) === top), every = Math.ceil(xs.length / 7), pc = (v: number) => ((v / top) * 100).toFixed(2);
  const KEY: [keyof Step & ("made" | "check" | "lost"), string][] = [["made", "Making"], ["check", "Checking"], ["lost", "Stopped or failed"]];
  return `<p>The most in one ${unit} was <b>${esc(dollars(top))}</b>, ${unit === "week" ? "in the week of" : unit === "month" ? "in" : "on"} ${unit === "month" ? esc(name(xs[high])) : longDay(xs[high].from)}. A run counts at the time it started.</p><ul class="lg">${KEY.map(([k, t]) => `<li><i class="${k}"></i>${t}</li>`).join("")}</ul>
    <div class="cols" aria-hidden="true" style="--n:${xs.length}">${xs.map((s, i) => `<div title="${esc(name(s))}: ${esc(usd(sum(s)))}"><span>${i === high ? esc(dollars(top)) : ""}</span>${[...KEY].reverse().map(([k]) => (s[k] ? `<i class="${k}" style="--v:${pc(s[k])}"></i>` : "")).join("")}<em>${(xs.length - 1 - i) % every === 0 ? esc(short(s)) : ""}</em></div>`).join("")}</div>${
    fold("steps", `The same numbers for each ${unit}`, table(`Cost for each ${unit}`, [up(unit), "Making", "Checking", "Stopped or failed", "Sum", "Runs", "Runs without a known cost"], [...xs].reverse().map((s) => [esc(name(s)), usd(s.made), usd(s.check), usd(s.lost), `<b>${usd(sum(s))}</b>`, num(s.runs), num(s.unknown)]), 4))}`;
}

// ---------- the whole page, and its small forms ----------
export type Mid = (p: Paid) => { key: string; name: string; href?: string; tone?: string };
// three sentences to begin with: the dearest lab, the share of the checks, the share of the repeated rounds. What the ledger cannot tell is said
function short3(ps: Paid[], b: Book, mid: Mid): string {
  const all = total(ps); if (!all) return `<p class="say">The dearest lab, the share of checking and the share of repeated rounds are not known, because no run has a known cost.</p>`;
  const top = flow(ps.filter((p) => p.labKey), mid, Infinity).rows[0], ids = new Set(ps.map((p) => p.project)), told = ps.some((p) => p.again) || b.decisions.some((d) => ids.has(d.project));
  return `<p class="say">${top?.sum ? `<b>${esc(top.name)}</b> cost the most, ${esc(dollars(top.sum / 100))}.` : "Which lab cost the most is not known, because no run names one."} <b>Checking</b> took ${share(total(ps.filter((p) => p.checking)), all)} of the money. ${told ? `<b>Repeated rounds</b> took ${share(total(ps.filter((p) => p.again)), all)}.` : "What repeated rounds took is not known, because no decision of a check is recorded."}</p>`;
}
export function moneyPage(b: Book, key: string, from: number, now: number, mid: Mid): string {
  const ps = b.paid.filter((p) => p.started >= from), c = costOf(ps), sec = (id: string, h: string, body: string, lead = "") => `<section class="tile" id="${id}"><h2>${h}</h2>${lead ? `<p class="mut">${lead}</p>` : ""}${body}</section>`, name = key === "all" ? "" : ` in ${PERIODS.find((p) => p.key === key)!.name}`;
  const shut = (id: string, h: string, say: string, body: string) => `<details class="tile part1" id="${id}" data-key="money-${id}"><summary><h2>${h}</h2><span>${say}</span></summary>${body}</details>`;
  const nav = `<nav class="sw" aria-label="Time">${PERIODS.map((p) => `<a href="/money${p.key === "all" ? "" : `?days=${p.key}`}" data-l="${p.name}"${p.key === key ? ' aria-current="true"' : ""}>${p.name}</a>`).join("")}</nav>`;
  const top = `<div class="top money0"><div><h1>Where the money went</h1>${ps.length ? short3(ps, b, mid) : ""}<p>${ps.length ? `<b>${esc(spent(c))}</b>${name || " in all"}, in ${plural(ps.length, "run")}${from ? "" : ` since ${longDay(ps[0].started)}`}.${c.unknown ? ` <a href="#unknown">${plural(c.unknown, "run has", "runs have")} no known cost</a> and ${c.unknown === 1 ? "is" : "are"} not in this sum.` : ""}` : `No run started${name || " yet"}.`} All numbers come from the ledger, the factory’s own record of every run.</p></div>${nav}</div>`;
  if (!ps.length) return `<div class="moneyp">${top}${b.paid.length ? sec("bought", "What it bought", results(b), "Always over the whole time.") : ""}</div>`;
  const models = by(ps, (p) => p.model), teams = [...groups(ps, (p) => p.team)], all = total(ps), part = (rs: Paid[]) => share(total(rs), all), { unit, steps: xs } = steps(ps, from, now), most = Math.max(...xs.map((s) => s.made + s.check + s.lost)), role = by(ps, (p) => p.role)[0], again1 = ps.filter((p) => p.again), fails = ps.filter((p) => p.failed).length;
  return `<div class="moneyp">${top}${sec("flow", "What became of it", picture(flow(ps, mid, 8, "smaller labs"), "Lab", "", counted(ps)) + meaning())}
    ${sec("bought", "What it bought", results(b), key === "all" ? "" : "Always over the whole time, because a project can take longer than the time chosen above.")}
    ${shut("spent", "Who spent it", `By role, model and stage.${all ? ` The most went to the role ${esc(role.name.toLowerCase())}, <b>${esc(role.say)}</b>.` : ""}`, `<div class="m3"><div><h3>By role</h3>${byRole(ps)}</div><div><h3>By model</h3>${bars(models, "Cost by model", "models", 8)}</div><div><h3>Making and checking</h3>${checking(ps, b, from)}</div></div><div class="m4">${teams.map(([t, rs]) => `<div><h3>By stage${teams.length > 1 ? `, ${esc(teamName(t).toLowerCase())}` : ""}</h3>${bars(byStage(rs), `Cost by stage, ${teamName(t)}`, `stages-${t}`, 12)}</div>`).join("")}</div>`)}
    ${shut("why", "Why it was expensive", `Repeated rounds, failed runs, tokens and the dearest runs.${again1.length && all ? ` <b>${part(again1)}</b> went into repeated rounds.` : fails ? ` <b>${plural(fails, "run")}</b> failed.` : ""}`, `<div class="m2"><div><h3>Repeated rounds</h3>${again(ps)}<h3>Failed runs</h3>${failed(ps)}</div><div><h3>Tokens</h3>${tokens(ps)}</div></div><h3>The ${Math.min(10, ps.filter((p) => p.usd).length)} dearest runs</h3>${dearest(ps)}`)}
    ${shut("time", "Over time", `Each ${unit}, and the runs with no known cost.${most ? ` The most in one ${unit} was <b>${esc(dollars(most))}</b>.` : ""}`, `${time(ps, from, now)}<div id="unknown"><h3>Runs with no known cost</h3>${notKnown(ps)}</div>`)}</div>`;
}
export function homeMoney(b: Book, now: number): string {   // the short block of the start page
  const f = flow(b.paid, () => ({ key: "", name: "" })); if (f.sum <= 0) return `<h2>Where the money went</h2><p class="none">No cost is known yet.</p>`;
  return `<h2>Where the money went</h2><p class="mut">${esc(dollars(f.sum / 100))} in all since ${longDay(b.paid[0].started || now)}.</p>${bars(FATES.filter((x) => f.cents[x.key] > 0).map((x) => ({ name: x.name, v: f.cents[x.key as Fate], say: dollars(f.cents[x.key] / 100) })), "What became of the money")}<p><a href="/money">The full breakdown</a></p>`;
}
export function labMoney(b: Book, now: number, month: number, week: number, lab: string, mid: Mid): string {
  const ps = b.paid, c = costOf(ps), part = (from: number) => esc(spent(costOf(ps.filter((p) => p.started >= from)))); if (!ps.length) return `<h2>Costs</h2><p class="none">Nothing was spent yet.</p>`;
  const done = b.projects.filter((x) => x.p.state === "done").length;
  return `<h2>Costs</h2><p><b>${esc(spent(c))}</b> in all, ${part(month)} this month, ${part(week)} in 7 days. ${plural(ps.length, "run")}, ${plural(done, "finished project")}. <a href="/money">The whole factory</a></p>${picture(flow(ps, mid, 8, "smaller projects"), "Project", "lab-flow", counted(ps))}<div class="m3"><div><h3>By stage</h3>${bars(byStage(ps), "Cost by stage", "lab-stages", 12)}</div><div><h3>By role</h3>${byRole(ps)}</div><div><h3>Checking</h3>${checking(ps, b)}<h3>Repeated rounds</h3>${again(ps)}</div></div>${c.unknown ? `<h3>Runs with no known cost</h3>${notKnown(ps, "lab-blind")}` : ""}`;
}
// one project: what became of its money as one bar. The costs of its stages stand in the rooms above
const FILL: Record<Fate, "made" | "check" | "lost" | "free"> = { done: "made", work: "made", own: "free", check: "check", stop: "free", fail: "lost" };
function fateBar(f: Flow, note: string): string {
  return f.sum <= 0 ? `<p class="none">No cost is known here yet.</p>` : costBar(FATES.filter((x) => f.cents[x.key] > 0).map((x) => ({ name: x.name, v: f.cents[x.key], say: dollars(f.cents[x.key] / 100), fill: FILL[x.key] })), `<b>${esc(dollars(f.sum / 100))}</b> in all`) + fold("one-flow", "The numbers for each stage", flowTable(f, "Stage") + note);
}
export function projectMoney(b: Book, session: string): string {
  const ps = b.paid; if (!ps.length) return "";
  const at = new Map(ps.map((p) => [p.stage, p.at])), f = flow([...ps].sort((x, y) => at.get(x.stage)! - at.get(y.stage)!), (p) => ({ key: p.stage, name: p.stage }), 10, "smaller stages", false);
  return `<section class="band" id="money"><h2>Costs</h2><div>${fateBar(f, counted(ps))}<div class="m2"><div><h3>By role</h3>${byRole(ps)}<h3>Checking</h3>${checking(ps, b)}</div><div><h3>Repeated rounds</h3>${again(ps)}<h3>Failed runs</h3>${failed(ps, "one-fails")}</div></div>${fold("one-top", "The dearest runs, and the tokens", `${dearest(ps, 5, true)}${tokens(ps)}`)}${unknown(ps).length ? `<h3>Runs with no known cost</h3>${notKnown(ps, "one-blind")}` : ""}<p class="mut s"><a href="/money#groups">What the groups mean</a>${session ? ` ${session}` : ""}</p></div></section>`;
}
