// Charts as plain HTML and CSS boxes (no library, no client drawing): they stretch with the page, their text
// never scales, and each mark carries its values in data-tip (shown by app.js as text, never as HTML).
// Pure functions: data in, string out. All text goes through esc().
import { clock, costText, day, dur, esc, icon, num, plural, usd } from "./html.ts";
import type { Arc, Day, Run, StageStat } from "./stats.ts";

const pct = (v: number) => `${Math.max(0, Math.min(100, v)).toFixed(3).replace(/\.?0+$/, "")}%`;

export function niceMax(v: number): number {   // the next clean axis end: 1, 2, 4, 5 or 10 times a power of ten
  if (!(v > 0)) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 4, 5, 10]) if (v <= m * p * (1 + 1e-9)) return m * p;
  return 10 * p;
}

export function outcomeOf(r: { outcome: string | null; ended?: number | null; failure_class?: string | null }): { cls: string; glyph: string; text: string } {
  if (r.outcome === "passed") return { cls: "ok", glyph: "check", text: "passed" };
  if (r.outcome) return { cls: "fail", glyph: "cross", text: r.outcome + (r.failure_class ? ` (${r.failure_class})` : "") };
  return { cls: "agent", glyph: "dot", text: "running" };
}

export function runTip(r: Run): string {
  return `${r.role} ${outcomeOf(r).text}\n${r.type} in ${r.project}, ${r.stage}\n${day(r.started)} ${clock(r.started)} · ${r.ended ? dur(r.ended - r.started) : "still running"} · ${usd(r.cost_usd)}`;
}

// small columns, one per day or per item; the last one is the current one
export function spark(values: (number | null)[], label: string): string {
  if (!values.length) return "";
  const max = Math.max(...values.map((v) => v ?? 0), 0);
  return `<div class="spark" role="img" aria-label="${esc(label)}">${values.map((v, i) =>
    `<i${i === values.length - 1 ? ' class="now"' : ""} style="height:${v ? pct(Math.max(6, (v / max) * 100)) : "0"}"></i>`).join("")}</div>`;
}

export function meter(share: number, label: string): string {
  return `<div class="meter" role="img" aria-label="${esc(label)}"><i style="width:${pct(share * 100)}"></i></div>`;
}

// ---------- run tape: up = passed, down = failed, height = duration on a log scale ----------
export function tapeHeight(seconds: number): number {   // 10 s or less = 12 %, 2 h or more = 100 %
  const a = Math.log(10), b = Math.log(7200);
  return 12 + 88 * Math.max(0, Math.min(1, (Math.log(Math.max(1, seconds)) - a) / (b - a)));
}
export function tape(runs: Run[], now = Date.now() / 1000): string {
  if (!runs.length) return `<p class="empty">No runs in the ledger yet.</p>`;
  const groups: { t: number; runs: Run[] }[] = [];
  for (const r of runs) {
    const g = groups[groups.length - 1];
    if (g && day(g.t) === day(r.started) && r.started - g.t < 90000) g.runs.push(r); else groups.push({ t: r.started, runs: [r] });
  }
  const passed = runs.filter((r) => r.outcome === "passed").length, failed = runs.filter((r) => r.outcome && r.outcome !== "passed").length;
  const mark = (r: Run) => {
    const o = outcomeOf(r);
    return `<a class="${o.cls}" href="/run/${esc(r.id)}" tabindex="-1" data-key="tape-${esc(r.id)}" data-tip="${esc(runTip(r))}" aria-label="${esc(runTip(r))}"><i style="height:${pct(tapeHeight((r.ended ?? now) - r.started))}"></i></a>`;
  };
  return `<div class="runtape" role="group" data-roving aria-label="Latest ${runs.length} runs, oldest first: ${passed} passed, ${failed} failed. Use the arrow keys.">${groups.map((g) =>
    `<div class="tday" style="flex-grow:${g.runs.length}"><div class="tbars">${g.runs.map(mark).join("")}</div><span>${g.runs.length * 100 >= runs.length * 5 ? day(g.t) : ""}</span></div>`).join("")}</div>`;
}

// ---------- cost per day ----------
export function dayColumns(days: Day[]): string {
  const top = niceMax(Math.max(...days.map((d) => d.cost.known), 0));
  const every = Math.max(1, Math.ceil(days.length / 9));
  const cols = days.map((d, i) => {
    const tip = `${day(d.t)}: ${d.n ? costText(d.cost) : "no runs"}${d.n ? `\n${plural(d.n, "run")}, ${d.failed} failed` : ""}`;
    const today = i === days.length - 1;
    const unknown = d.cost.unknown ? `<b class="unk" aria-hidden="true">?</b>` : "";
    return `<div class="col${today ? " today" : ""}" tabindex="-1" role="img" data-key="day-${d.t}" data-tip="${esc(tip)}" aria-label="${esc(tip)}"><div class="plot">${unknown}<i style="height:${d.cost.known > 0 ? pct(Math.max(0.8, (d.cost.known / top) * 100)) : "0"}"></i></div><span>${
      (days.length - 1 - i) % every === 0 ? (today ? "today" : day(d.t)) : ""}</span></div>`;
  }).join("");
  return `<div class="cols" role="group" data-roving aria-label="Known cost per day. Use the arrow keys."><div class="axis" aria-hidden="true"><span>${usd(top).replace(/\.00$/, "")}</span><span>${usd(top / 2).replace(/\.00$/, "")}</span><span>$0</span></div><div class="cells">${cols}</div></div>`;
}

// ---------- paired bars: cost and time share the rows, each has its own scale ----------
export type Bar = { label: string; cost: number; costLabel: string; seconds: number; tip: string };
export function pairedBars(rows: Bar[]): string {
  if (!rows.length) return `<p class="empty">No runs in the ledger yet.</p>`;
  const c = Math.max(...rows.map((r) => r.cost), 1e-9), s = Math.max(...rows.map((r) => r.seconds), 1e-9);
  return `<div class="pairs" role="table" aria-label="Cost and run time by role"><div class="prow head" role="row"><span role="columnheader">Role</span><span role="columnheader">Cost</span><span role="columnheader">Run time</span></div>${rows.map((r) =>
    `<div class="prow" role="row" data-tip="${esc(r.tip)}"><span role="cell">${esc(r.label)}</span><span role="cell" class="hb cost"><i style="width:${pct((r.cost / c) * 100)}"></i><b>${esc(r.costLabel)}</b></span><span role="cell" class="hb time"><i style="width:${pct((r.seconds / s) * 100)}"></i><b>${dur(r.seconds)}</b></span></div>`).join("")}</div>`;
}

// ---------- review results by stage: sent back to the left, accepted to the right, one shared scale ----------
export function butterfly(rows: { label: string; accept: number; sentBack: number }[]): string {
  if (!rows.some((r) => r.accept + r.sentBack)) return `<p class="empty">No review verdicts yet.</p>`;
  const max = Math.max(...rows.map((r) => Math.max(r.accept, r.sentBack)), 1);
  return `<div class="fly" role="table" aria-label="Review verdicts by stage"><div class="frow head" role="row"><span role="columnheader">${icon("back")}Sent back</span><span role="columnheader">Stage</span><span role="columnheader">${icon("check")}Accepted</span></div>${rows.map((r) => {
    const n = r.accept + r.sentBack;
    const tip = n ? `${r.label}: ${Math.round((r.sentBack / n) * 100)}% sent back\n${r.sentBack} sent back, ${r.accept} accepted` : `${r.label}: no verdicts yet`;
    return `<div class="frow${n ? "" : " none"}" role="row" data-tip="${esc(tip)}"><span role="cell" class="hb fail"><b>${r.sentBack || "0"}</b><i style="width:${pct((r.sentBack / max) * 84)}"></i></span><span role="cell">${esc(r.label)}</span><span role="cell" class="hb ok"><i style="width:${pct((r.accept / max) * 84)}"></i><b>${r.accept || "0"}</b></span></div>`;
  }).join("")}</div>`;
}

// ---------- stage line of a project ----------
const STATE_TEXT: Record<string, string> = { done: "gate passed", now: "the project is here", back: "reached before, to do again", nodata: "before the ledger's first gate event", todo: "not reached yet" };
export function stageTip(s: StageStat): string {
  return `${s.label}: ${STATE_TEXT[s.state]}\n${s.runs ? `${plural(s.runs, "run")}, ${s.failed} failed · ${costText(s.cost)} · ${dur(s.seconds)}` : "no runs"}${s.accept + s.sentBack ? `\n${s.accept} accepted, ${s.sentBack} sent back` : ""}`;
}
export function pips(stages: StageStat[], cls: string, where: string): string {   // the small form, for the project list
  return `<div class="pips" role="img" aria-label="${esc(where)}">${stages.map((s) => `<i class="${s.state}${s.state === "now" ? ` ${cls}` : ""}" data-tip="${esc(stageTip(s))}"></i>`).join("")}</div>`;
}
export function stageTrack(stages: StageStat[], arcs: Arc[], cur: { cls: string; glyph: string }, reported: boolean): string {
  const n = stages.length, x = (i: number) => ((i + 0.5) / n) * 100;
  const shown = [...arcs].sort((a, b) => (b.from - b.to) - (a.from - a.to));
  const lift = (a: Arc) => Math.min(90, 26 + (a.from - a.to - 1) * 16 + (a.by === "owner" ? 26 : 0));   // % of the arc area
  const paths = shown.map((a) => {
    const off = a.by === "owner" ? 0.35 : -0.35, x1 = x(a.from) + off, x2 = x(a.to) - off, y = 100 - lift(a), r = Math.min(1.4, (x1 - x2) / 4);
    return `<path class="${a.by === "owner" ? "human" : "fail"}" vector-effect="non-scaling-stroke" d="M${x1.toFixed(2)} 100 V${y + 12} Q${x1.toFixed(2)} ${y} ${(x1 - r).toFixed(2)} ${y} H${(x2 + r).toFixed(2)} Q${x2.toFixed(2)} ${y} ${x2.toFixed(2)} ${y + 12} V100"/>`;
  }).join("");
  const tags = shown.map((a) => {
    const tip = `Sent back ${plural(a.n, "time")}: ${stages[a.from].label} → ${stages[a.to].label}\nby ${a.by === "owner" ? "the owner" : "review"}`;
    return `<span class="arctag ${a.by === "owner" ? "human" : "fail"}" tabindex="0" style="left:${pct((x(a.from) + x(a.to)) / 2)};bottom:${pct(lift(a))}" data-tip="${esc(tip)}" aria-label="${esc(tip)}">${icon("back")}${a.n}</span>`;
  }).join("");
  const glyph = (s: StageStat) => ({ done: "check", now: cur.glyph, back: "back", nodata: "open", todo: "ring" })[s.state];
  return `<div class="scroller" tabindex="0" role="group" aria-label="Stage line"><div class="track" style="--n:${n}">
    ${shown.length ? `<div class="arcs"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">${paths}</svg>${tags}</div>` : ""}
    <ol>${stages.map((s) => `<li class="${s.state}${s.state === "now" ? ` ${cur.cls}` : ""}" data-tip="${esc(stageTip(s))}"${s.state === "now" ? ' aria-current="step"' : ""}><span class="node">${icon(glyph(s))}</span><strong>${esc(s.label)}</strong><span class="sr">${esc(STATE_TEXT[s.state])}</span>
      <span class="tally">${s.accept || s.sentBack ? `<b class="ok">${icon("check")}${s.accept}</b><b class="fail">${icon("back")}${s.sentBack}</b>` : ""}</span><small>${s.runs ? `${plural(s.runs, "run")}<br>${esc(costText(s.cost))}` : "no runs"}</small></li>`).join("")}</ol>
    ${reported ? `<p class="arrived">${icon("check")}Reported: every stage is behind it.</p>` : ""}</div></div>`;
}

// ---------- run timeline: lanes over time, long idle gaps folded ----------
export type Seg = { a: number; b: number; x: number; w: number };
export function foldTime(spans: [number, number][], foldS = 3600, gapPct = 1.2): { segs: Seg[]; at: (t: number) => number } {
  const s = [...spans].sort((p, q) => p[0] - q[0]);
  const segs: Seg[] = [];
  for (const [a, b] of s) {
    const l = segs[segs.length - 1];
    if (l && a - l.b <= foldS) l.b = Math.max(l.b, b); else segs.push({ a, b, x: 0, w: 0 });
  }
  const gap = segs.length > 1 ? Math.min(gapPct, 30 / (segs.length - 1)) : 0;
  const room = 100 - gap * (segs.length - 1);
  const min = Math.min(1, room / segs.length / 2);   // a very short burst stays visible
  const len = segs.map((g) => Math.max(g.b - g.a, 1)), total = len.reduce((p, q) => p + q, 0);
  let x = 0;
  segs.forEach((g, i) => { g.x = x; g.w = min + (len[i] / total) * (room - min * segs.length); x += g.w + gap; });
  const at = (t: number) => {
    for (const g of segs) if (t <= g.b) return t <= g.a ? g.x : g.x + ((t - g.a) / Math.max(g.b - g.a, 1)) * g.w;
    return 100;
  };
  return { segs, at };
}

export function timeline(runs: Run[], lanes: { key: string; label: string }[], laneOf: (r: Run) => string, now = Date.now() / 1000): string {
  if (!runs.length) return `<p class="empty">No runs yet.</p>`;
  const end = (r: Run) => r.ended ?? now;
  const { segs, at } = foldTime(runs.map((r) => [r.started, end(r)]));
  const folds = segs.slice(1).map((g, i) => {
    const p = segs[i], tip = `${dur(g.a - p.b)} without a run\n${day(p.b)} ${clock(p.b)} to ${day(g.a)} ${clock(g.a)}`;
    return `<i class="fold" style="left:${pct(p.x + p.w)};width:${pct(g.x - p.x - p.w)}" data-tip="${esc(tip)}"></i>`;
  }).join("");
  let lastX = -99, lastDay = "";
  const ticks = segs.map((g) => {
    const d = day(g.a);
    if (d === lastDay || g.x - lastX < 6 || g.x > 95) return "";
    lastX = g.x; lastDay = d;
    return `<span style="left:${pct(g.x)}">${d}</span>`;
  }).join("");
  const rows = lanes.map((l) => {
    const mine = runs.filter((r) => laneOf(r) === l.key);
    if (!mine.length) return "";
    const ends: number[] = [];   // parallel runs get up to three rows of the lane
    const marks = mine.map((r) => {
      let k = ends.findIndex((e) => e <= r.started);
      if (k < 0) k = ends.length < 3 ? ends.length : 2;
      ends[k] = end(r);
      const o = outcomeOf(r), a = at(r.started);
      return `<a class="${o.cls} k${k}" tabindex="-1" href="/run/${esc(r.id)}" data-key="tl-${esc(r.id)}" style="left:${pct(a)};width:${pct(at(end(r)) - a)}" data-tip="${esc(runTip(r))}" aria-label="${esc(runTip(r))}"></a>`;
    }).join("");
    return `<div class="tlane r${Math.min(3, Math.max(1, ends.length))}"><span title="${esc(l.label)}">${esc(l.label)}</span><div>${marks}</div></div>`;
  }).join("");
  return `<div class="scroller"><div class="tl" role="group" data-roving aria-label="${plural(runs.length, "run")} over time. Use the arrow keys."><div class="folds">${folds}</div>${rows}<div class="ticks" aria-hidden="true">${ticks}</div></div></div>`;
}

// ---------- parts of one whole ----------
export function parts(rows: { label: string; value: number; cls: string }[], label: string): string {
  const total = rows.reduce((a, r) => a + r.value, 0);
  if (!total) return "";
  return `<div class="parts" role="img" aria-label="${esc(`${label}: ${rows.map((r) => `${r.label} ${num(r.value)}`).join(", ")}`)}">${rows.filter((r) => r.value).map((r) =>
    `<i class="${r.cls}" style="flex-grow:${r.value}" data-tip="${esc(`${num(r.value)} ${r.label.toLowerCase()}\n${((r.value / total) * 100).toFixed(1)}% of ${num(total)}`)}"></i>`).join("")}</div>
    <ul class="legend">${rows.map((r) => `<li><i class="${r.cls}"></i>${esc(r.label)} <b>${num(r.value)}</b></li>`).join("")}</ul>`;
}
export function countBars(rows: { label: string; value: number; cls?: string }[]): string {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return `<div class="counts" role="table" aria-label="Counts">${rows.map((r) => `<div role="row"><span role="cell">${esc(r.label)}</span><span role="cell" class="hb ${r.cls || "cost"}"><i style="width:${pct((r.value / max) * 100)}"></i><b>${num(r.value)}</b></span></div>`).join("")}</div>`;
}
