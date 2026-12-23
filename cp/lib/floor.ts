// The factory floor: one conveyor loop per lab team around the egg core, drawn from the ledger.
// buildFloorModel() turns the overview view plus read-only ledger queries into a plain FloorModel.
// renderFloor() is pure: FloorModel in, HTML with one SVG out. It never invents activity: a belt moves only
// when the model has a live run in that lane. All text goes through esc().
import type { DatabaseSync } from "node:sqlite";
import { esc } from "./html.ts";

export type CrateState = "work" | "owner" | "fault" | "ready" | "queued" | "idle" | "paused" | "stopped" | "done";
export type FloorRun = { run: string; role: string; type: string; started: number };
export type SendBack = { from: number; to: number; times: number };
export type Crate = {
  id: string; title: string; state: CrateState; status: string; note: string;
  at: number;                 // station index; stations.length = the dock at the end of the belt
  runs: FloorRun[]; points: number; fault?: string; back?: SendBack;
};
export type Counts = { done: number; open: number; running: number; failed: number };
export type Station = { key: string; label: string; counts?: Counts };
export type Lane = { id: string; name: string; steps: boolean; stations: Station[]; crates: Crate[]; head?: Crate; dock: string };
export type FloorModel = { lanes: Lane[]; core: Crate[]; stop: boolean; error: string; demo: boolean; spend: number | null };

export const WORD: Record<CrateState, string> = {
  work: "agent working", owner: "waits for you", fault: "failed", ready: "gate open", queued: "queued", idle: "no open task",
  paused: "paused", stopped: "stopped", done: "finished",
};
// what needs eyes first: used for the order on a belt and for the one flag of a station
const RANK: CrateState[] = ["owner", "fault", "work", "ready", "queued", "idle", "paused", "stopped", "done"];
const rank = (c: Crate) => RANK.indexOf(c.state);
const byRank = (a: Crate, b: Crate) => rank(a) - rank(b) || (a.id < b.id ? -1 : 1);
const tidy = (s: string) => { const t = s.replace(/^\d+-/, "").replace(/[-_]+/g, " ").trim() || s; return t.charAt(0).toUpperCase() + t.slice(1); };

// ---------------------------------------------------------------- model

export function buildFloorModel(overview: any, points: any, db: DatabaseSync,
                                opt: { stop?: boolean; error?: string; demo?: boolean; now?: number } = {}): FloorModel {
  const now = opt.now ?? Date.now() / 1000;
  const all = (sql: string) => db.prepare(sql).all() as any[];
  const projects = (overview?.projects || []) as any[];
  const table = (overview?.stages || {}) as Record<string, string[]>;
  const labels = (overview?.terms?.stage_labels || []) as string[];
  const label = (key: string) => { const n = /^(\d+)-/.exec(key); return (n && labels[Number(n[1])]) || tidy(key); };

  const group = <T,>(rows: any[], key: (r: any) => string, val: (r: any) => T) => {
    const m = new Map<string, T[]>();
    for (const r of rows) { const k = key(r); (m.get(k) || m.set(k, []).get(k)!).push(val(r)); }
    return m;
  };
  // a run counts as live only while its lease holds: a crashed runner must not look like work
  const lease = new Map(all("SELECT id, lease_deadline AS d FROM tasks WHERE status='running'").map((t) => [t.id, t.d]));
  const live = (r: any) => { const d = lease.get(r.task); return d === null || d === undefined || d > now; };
  const running = (overview?.running || []) as any[];
  const runs = group(running.filter(live), (r) => r.project, (r): FloorRun => ({ run: String(r.run), role: String(r.role || ""), type: String(r.type || ""), started: Number(r.started) || 0 }));
  const lost = group(running.filter((r) => !live(r)), (r) => r.project, (r) => `${r.type}: the lease of run ${r.run} ran out`);
  const asks = group((points?.points || []) as any[], (p) => p.project, (p) => { const s = String(p.short || ""), t = `${p.title}: `; return s.startsWith(t) ? s.slice(t.length) : s; });
  const tasks = group(all("SELECT project, type, status, COUNT(*) AS n, MIN(id) AS lo, MAX(id) AS hi FROM tasks GROUP BY project, type, status"), (t) => t.project, (t) => t);
  // a failure is current only if no later task of the same type replaced it
  const faults = group(all(`SELECT t.project, t.type, t.stage, t.status FROM tasks t WHERE t.status IN ('failed','hold','quarantine')
    AND NOT EXISTS (SELECT 1 FROM tasks o WHERE o.project=t.project AND o.type=t.type AND o.id>t.id AND o.status IN ('done','running','queued','ready'))
    ORDER BY t.id DESC`), (t) => t.project, (t) => t);
  const moves = group(all("SELECT project, body FROM events WHERE kind IN ('advanced','reopened') AND project IS NOT NULL ORDER BY id"), (e) => e.project,
    (e) => { try { return JSON.parse(e.body || "{}"); } catch { return {}; } });

  const crate = (p: any, stations: Station[], steps: boolean): Crate => {
    const mine = tasks.get(p.id) || [], act = runs.get(p.id) || [], ask = asks.get(p.id) || [];
    const status = String(p.status || "");
    const f = (faults.get(p.id) || []).find((x) => steps || x.stage === p.stage);
    const fault = lost.get(p.id)?.[0] || (f ? `${f.type} ${f.status === "hold" ? "is on hold" : f.status === "quarantine" ? "is in quarantine" : "failed"}` : "");
    const queued = mine.some((t) => t.status === "queued" || t.status === "ready");
    const ended = ["reported", "released"].includes(status);
    const state: CrateState = ended ? "done" : ["stopped", "dropped"].includes(status) ? "stopped" : act.length ? "work" : ask.length ? "owner" : fault ? "fault"
      : status.startsWith("paused") ? "paused" : p.gate?.ok ? "ready" : queued ? "queued" : "idle";
    let at: number;
    if (ended) at = stations.length;
    else if (steps) {   // the step with work now, else the oldest open task, else the newest task
      const open = mine.filter((t) => ["queued", "ready", "running"].includes(t.status)).sort((a, b) => a.lo - b.lo)[0];
      const type = act[0]?.type || open?.type || [...mine].sort((a, b) => b.hi - a.hi)[0]?.type;
      at = Math.max(0, stations.findIndex((s) => s.key === type));
    } else at = Math.max(0, stations.findIndex((s) => s.key === p.stage));
    const c: Crate = { id: String(p.id), title: String(p.title || p.id), state, status, at, runs: act, points: ask.length, note: "" };
    if (fault && !ended && state !== "stopped") c.fault = fault;
    let times = 0, last: SendBack | undefined;
    for (const m of moves.get(p.id) || []) {
      const from = stations.findIndex((s) => s.key === m.frm), to = stations.findIndex((s) => s.key === m.to);
      if (from >= 0 && to >= 0 && to < from) { times++; last = { from, to, times }; }
    }
    if (last && at < last.from && !ended && state !== "stopped") c.back = last;   // the loop stays until the project is through again
    c.note = state === "work" ? [...new Set(act.map((r) => r.type || r.role))].map((x) => { const q = act.filter((r) => (r.type || r.role) === x).length; return q > 1 ? `${q} x ${x}` : x; }).join(", ") : state === "owner" ? ask[0] : state === "fault" ? fault
      : state === "ready" ? "ready for the next stage" : state === "queued" ? "the next task waits for a runner"
      : state === "paused" && (status !== "paused" || queued) ? (status === "paused_limit" ? "paused at the usage limit" : status === "paused_spend" ? "paused at its spend ceiling" : "its queued tasks wait until it resumes")
      : steps && state === "idle" ? "no task is open" : String(p.state_text || "");
    return c;
  };

  const lanes: Lane[] = [], core: Crate[] = [];
  const known = new Set(Object.values(table).flat());
  const buckets = new Map<string, { lab: string; steps: boolean; ps: any[]; head?: any }>();
  for (const p of projects) {
    const steps = p.kind !== "lab" && !known.has(p.stage) && !["reported", "released"].includes(p.stage);
    if (steps && !p.lab) { core.push(crate(p, [], false)); continue; }   // the factory's own projects, such as the meta audit
    const lab = String(p.lab || "no lab"), k = `${steps ? "steps" : "line"}:${lab}`;
    const b = buckets.get(k) || buckets.set(k, { lab, steps, ps: [] }).get(k)!;
    if (p.kind === "lab" && !b.head) b.head = p; else b.ps.push(p);
  }
  for (const [id, b] of buckets) {
    let stations: Station[];
    if (b.steps) {   // no stage table for this kind of project: its steps are its task types, in the order they first ran
      const seen = new Map<string, { lo: number; c: Counts }>();
      for (const p of b.ps) for (const t of tasks.get(p.id) || []) {
        const s = seen.get(t.type) || seen.set(t.type, { lo: t.lo, c: { done: 0, open: 0, running: 0, failed: 0 } }).get(t.type)!;
        s.lo = Math.min(s.lo, t.lo);
        if (t.status === "done") s.c.done += t.n; else if (t.status === "running") s.c.running += t.n;
        else if (t.status === "queued" || t.status === "ready") s.c.open += t.n; else if (t.status !== "cancelled") s.c.failed += t.n;
      }
      stations = [...seen].sort((a, z) => a[1].lo - z[1].lo).map(([key, s]) => ({ key, label: tidy(key), counts: s.c }));
      if (!stations.length) stations = [{ key: b.ps[0]?.stage || "work", label: tidy(b.ps[0]?.stage || "work") }];
    } else {   // the stages of the modes this lab really uses, in contract order
      const modes = [...new Set((b.ps.length ? b.ps : [b.head]).map((p) => String(p.mode)))];
      const keys = [...new Set(modes.map((m) => table[m] || table[Object.keys(table)[0]] || []).sort((a, z) => z.length - a.length).flat())];
      stations = keys.map((key) => ({ key, label: label(key) }));
    }
    const crates = b.ps.map((p) => crate(p, stations, b.steps)).sort(byRank);
    const ends = [...new Set(crates.filter((c) => c.state === "done").map((c) => tidy(c.status)))];
    const lane: Lane = { id, name: b.head ? String(b.head.title) : b.steps ? `${b.lab}: ${tidy(String(b.ps[0]?.kind || "steps")).toLowerCase()}s` : b.lab,
                         steps: b.steps, stations, crates, dock: ends.length === 1 ? ends[0] : "Finished" };
    if (b.head) lane.head = crate(b.head, stations, false);
    lanes.push(lane);
  }
  return { lanes, core, stop: !!opt.stop, error: opt.error || "", demo: !!opt.demo, spend: overview?.spend_today_usd ?? null };
}

export function tally(m: FloorModel) {
  const cs = [...m.core, ...m.lanes.flatMap((l) => [...(l.head ? [l.head] : []), ...l.crates])];
  const n = (s: CrateState) => cs.filter((c) => c.state === s).length;
  return { agents: cs.reduce((a, c) => a + c.runs.length, 0), owner: cs.filter((c) => c.points && !["done", "stopped"].includes(c.state)).length, fault: n("fault"),
           back: cs.filter((c) => c.back).length, queued: n("queued"), still: n("paused") + n("stopped"), done: n("done"), projects: m.lanes.reduce((a, l) => a + l.crates.length, 0) };
}

/** The state of a lab's figure: its own work and its projects together. */
export type LampState = "work" | "owner" | "fault" | "idle";
export function laneState(l: Lane): LampState {
  const cs = l.head ? [l.head, ...l.crates] : l.crates;
  for (const s of ["work", "owner", "fault"] as const) if (cs.some((c) => c.state === s)) return s;
  return "idle";
}

// ---------------------------------------------------------------- geometry
// floor coordinates: u runs down-left (along the belts), v runs down-right (towards the viewer), z is height

const C = 0.8660254;
const r1 = (n: number) => Math.round(n * 10) / 10;
type Pt = [number, number];
const pt = (u: number, v: number, z = 0): Pt => [r1((v - u) * C), r1((u + v) / 2 - z)];
const poly = (ps: Pt[], cls: string) => `<path class="${cls}" d="M${ps.map((p) => p.join(" ")).join("L")}Z"/>`;
const plane = (z: number) => `matrix(${-C} .5 ${C} .5 0 ${-z})`;            // draw in floor coordinates at height z
const onFloor = (u: number, v: number, z = 0) => `matrix(${C} -.5 ${C} .5 ${pt(u, v, z).join(" ")})`;   // text that lies on the floor
const onFront = (u: number, v: number, z = 0) => `matrix(${C} -.5 0 1 ${pt(u, v, z).join(" ")})`;       // text on a face towards +v

function box(u0: number, u1: number, v0: number, v1: number, z0: number, z1: number, cls = ""): string {
  return `<g class="bx ${cls}">${poly([pt(u1, v0, z1), pt(u1, v1, z1), pt(u1, v1, z0), pt(u1, v0, z0)], "sd")}`
    + `${poly([pt(u0, v1, z1), pt(u1, v1, z1), pt(u1, v1, z0), pt(u0, v1, z0)], "fr")}${poly([pt(u0, v0, z1), pt(u1, v0, z1), pt(u1, v1, z1), pt(u0, v1, z1)], "tp")}</g>`;
}
function drum(u: number, v: number, ra: number, z0: number, z1: number, cls = "", rb = ra): string {   // rb: radius at the top
  const [x, y0] = pt(u, v, z0), y1 = pt(u, v, z1)[1], a = r1(ra * 1.2247), b = r1(ra * 0.7071), c = r1(rb * 1.2247), d = r1(rb * 0.7071);
  return `<g class="bx ${cls}"><path class="cy" d="M${r1(x - a)} ${y0}A${a} ${b} 0 0 0 ${r1(x + a)} ${y0}L${r1(x + c)} ${y1}H${r1(x - c)}Z"/><ellipse class="tp" cx="${x}" cy="${y1}" rx="${c}" ry="${d}"/></g>`;
}
/** A flat shape in floor coordinates, given thickness by stacked copies. */
function slab(shape: (cls: string) => string, z0: number, z1: number, side: string, top: string): string {
  let s = "";
  for (let z = z0; z < z1; z += 2) s += `<g transform="${plane(z)}">${shape(side)}</g>`;
  return `${s}<g transform="${plane(z1)}">${shape(top)}</g>`;
}
const rrect = (u0: number, u1: number, v0: number, v1: number, r: number) => (cls: string) =>
  `<rect class="${cls}" x="${r1(u0)}" y="${r1(v0)}" width="${r1(u1 - u0)}" height="${r1(v1 - v0)}" rx="${r}"/>`;

const cut = (s: string, n: number) => { const a = [...s]; return a.length > n ? a.slice(0, n - 1).join("").trimEnd() + "…" : s; };
const wide = (s: string, px: number) => [...s].reduce((w, c) => w + (/[ilj.,:;'|!]/.test(c) ? 0.3 : /[A-ZmwMW@]/.test(c) ? 0.76 : c.charCodeAt(0) > 0x2e80 ? 1.05 : 0.56), 0) * px;

/** A title on one or two lines of whole words. Only a title that is longer still ends in an ellipsis. */
export const lines = (s: string, n = 24): string[] => {
  const words = s.trim().split(/\s+/), out: string[] = [];
  let i = 0;
  for (; out.length < 2 && i < words.length;) {
    let l = words[i++];
    while (i < words.length && `${l} ${words[i]}`.length <= n) l += ` ${words[i++]}`;
    out.push(cut(l, n));
  }
  if (i < words.length) { const l = out[1].replace(/[,;:.…]$/, ""); out[1] = `${l.length < n ? l : cut(l, n - 1).replace(/…$/, "")}…`; }
  return out;
};
const fit = (s: string, px: number, max: number) => { let n = [...s].length; while (n > 2 && wide(cut(s, n), px) > max) n--; return cut(s, n); };

/** State glyphs as paths in a 12 x 12 box: the second cue beside colour, independent of fonts. */
const GLYPH: Record<CrateState | "back", string> = {
  work: '<path class="gf" d="M3 1.6L10.4 6L3 10.4Z"/>', owner: '<path class="gs" d="M6 1.6V6.6M6 10.2V10.3"/>', fault: '<path class="gs" d="M2.4 2.4L9.6 9.6M9.6 2.4L2.4 9.6"/>',
  ready: '<path class="gs" d="M2 2.4L5.4 6L2 9.6M6.6 2.4L10 6L6.6 9.6"/>', queued: '<path class="gf" d="M1 4.8h2.4v2.4H1zM4.8 4.8h2.4v2.4H4.8zM8.6 4.8H11v2.4H8.6z"/>',
  idle: '<path class="gs" d="M2.4 6H9.6"/>', paused: '<path class="gf" d="M2.4 1.8h2.6v8.4H2.4zM7 1.8h2.6v8.4H7z"/>', stopped: '<path class="gf" d="M2.2 2.2h7.6v7.6H2.2z"/>',
  done: '<path class="gs" d="M1.8 6.4L4.8 9.4L10.4 2.8"/>', back: '<path class="gs" d="M4.4 1.4L1.6 4.2L4.4 7M1.8 4.2H7.6A2.9 2.9 0 0 1 7.6 10H4.6"/>',
};
export const glyph = (k: CrateState | "back") => `<svg class="fl-g s-${k}" viewBox="0 0 12 12" width="12" height="12" aria-hidden="true">${GLYPH[k]}</svg>`;

// ---------------------------------------------------------------- scene

const PITCH = 96, ROW = 224, BAND = 420, DECK = 96, COL0 = 60, TURN = 76;
const ZP = 18, ZB = 26;   // top of a plinth, top of a belt

/** A generic machine by the kind of work in the stage label. Decoration only; an unknown label takes a turn by position. */
function machine(label: string, i: number, u: number, v: number): { back: string; front: string } {
  const l = label.toLowerCase(), z = ZP;
  const k = /question|requir|idea|intake|card/.test(l) ? 0 : /data|store|access|fetch/.test(l) ? 1 : /design|plan|claim/.test(l) ? 2
    : /verif|test|check|novel/.test(l) ? 3 : /review|audit|after/.test(l) ? 4 : /analy|build|trial|run|experiment/.test(l) ? 5 : /writ|report|release|export/.test(l) ? 6 : i % 7;
  const b = v - 32;
  switch (k) {
    case 0: return { back: box(u - 20, u + 20, b - 12, b + 12, z, z + 12) + drum(u, b, 9, z + 12, z + 32, "alt", 18) + drum(u, b, 12, z + 32, z + 32, "ink"), front: "" };
    case 1: return { back: drum(u - 17, b, 13, z, z + 28) + drum(u - 17, b, 8, z + 28, z + 32, "alt") + drum(u + 17, b, 13, z, z + 18) + drum(u + 17, b, 8, z + 18, z + 22, "alt"), front: "" };
    case 2: return { back: box(u - 28, u + 28, b - 12, b + 12, z, z + 10) + box(u - 28, u - 20, b - 10, b + 10, z + 10, z + 30, "alt") + box(u + 20, u + 28, b - 10, b + 10, z + 10, z + 30, "alt")
                 + box(u - 28, u + 28, b - 11, b + 11, z + 27, z + 35) + drum(u, b, 8, z + 15, z + 27, "alt"), front: "" };
    case 3: return { back: box(u - 8, u + 8, b - 8, b + 8, z, z + 30) + box(u - 20, u + 20, b - 11, b + 13, z + 30, z + 41, "alt"), front: "" };
    case 4: return { back: box(u - 26, u + 26, b - 10, b + 12, z, z + 13) + `<g class="scr">${poly([pt(u - 22, b - 2, z + 37), pt(u + 22, b - 2, z + 37), pt(u + 22, b + 4, z + 14), pt(u - 22, b + 4, z + 14)], "scn")}`
                 + `<g transform="${onFront(u + 16, b, z + 26)}"><path class="scl" d="M0 0H26M0 6H18"/></g></g>`, front: "" };
    case 5: return { back: box(u - 30, u + 30, b - 13, b + 13, z, z + 18) + drum(u - 14, b, 10, z + 18, z + 34, "alt") + drum(u + 14, b, 10, z + 18, z + 26, "alt")
                 + `<g transform="${onFront(u + 22, b + 13, z + 12)}"><rect class="lit" width="44" height="5" rx="2.5"/></g>`, front: "" };
    default: return { back: box(u - 26, u + 26, b - 12, b + 12, z, z + 16) + box(u - 16, u + 16, b - 4, b, z + 16, z + 37, "paper") + `<g transform="${onFront(u + 11, b, z + 32)}"><path class="ln" d="M0 0H20M0 5H20M0 10H12"/></g>`, front: "" };
  }
}

/** "Moss Lab: clocks in plants" is painted as "Moss Lab". */
const short = (name: string) => { const h = name.split(":")[0].trim(); return h.length >= 4 ? cut(h, 24) : cut(name, 24); };

const S = 13;   // half a crate
function crateBody(state: CrateState): string {
  const top = box(-S, S, -S, S, 0, 22, "cr");
  const tape = poly([pt(-3, -S, 22), pt(3, -S, 22), pt(3, S, 22), pt(-3, S, 22)], "tape");
  return `${top}${tape}<g transform="${onFront(7.4, S, 18)}"><g transform="scale(1.24)">${GLYPH[state]}</g></g>`;
}

export function renderFloor(m: FloorModel): string {
  const T = tally(m);
  const bands = Math.max(1, Math.ceil(m.lanes.length / 2));
  // the core stands a little in front of a band, where it hides no dock and no sign behind it
  const mid = Math.max(1, Math.floor(bands / 2)) * BAND + 66, V = Math.max(bands * BAND - 40, mid + 112);
  // the belt loop of a lane: `cols` stations out on the back row, the rest home on the front row
  const plan = m.lanes.map((l, i) => {
    const side = i % 2 === 0 ? 1 : -1, v0 = Math.floor(i / 2) * BAND + 46;   // even lanes run down-left, odd lanes up-right
    const cols = l.steps && l.stations.length <= 3 ? l.stations.length : Math.max(1, Math.ceil(l.stations.length / 2));
    return { l, i, side, v0, cols, pitch: l.steps ? Math.max(PITCH, Math.min(190, 480 / cols)) : PITCH };
  });
  const reach = Math.max(300, ...plan.map((p) => p.cols * p.pitch)) + DECK + COL0 + TURN + (plan.some((p) => p.l.steps) ? 74 : 40);
  const lim = [0, 0, 0, 0];   // the drawn area: left, top, right, bottom
  const see = (x: number, y: number) => { lim[0] = Math.min(lim[0], x); lim[1] = Math.min(lim[1], y); lim[2] = Math.max(lim[2], x); lim[3] = Math.max(lim[3], y); };
  const odd = m.lanes.length > 2 && m.lanes.length % 2 === 1, V1 = (bands - 1) * BAND - 16;   // an unused bay is not drawn
  for (const [u, v] of [[-reach, -14], [reach, -14], [odd ? -DECK - 24 : -reach, V], [-reach, odd ? V1 : V], [reach, V]]) { const p = pt(u, v, -14); see(...p); }
  for (const p of plan) { const [x, y] = pt(p.side * (DECK + COL0 + (p.side < 0 ? p.cols * p.pitch : 0)), p.v0 - 46, 70); see(x, y); }
  const tip = (...lines: string[]) => ` data-tip="${esc(lines.filter(Boolean).join("\n"))}"`;

  // Flags are screen-aligned cards on a pole. They are placed last: each one takes the spot that hides least, and it
  // never covers another flag. `solid` holds what a flag may hide, with a weight: crates first, painted text last.
  type Box = [number, number, number, number];
  const solid: { b: Box; w: number }[] = [], asked: { x: number; y: number; state: CrateState; a: string; b: string; k: string; more: number }[] = [];
  const keep = (w: number, x: number, y: number, dx: number, up: number, down = 0) => { solid.push({ b: [x - dx, y - up, x + dx, y + down], w }); };
  const flag = (u: number, v: number, z: number, state: CrateState, a: string, b: string, k: string, more = 0) => { const [x, y] = pt(u, v, z); asked.push({ x, y, state, a, b, k, more }); };
  const share = (p: Box, q: Box, m = 0) => Math.max(0, Math.min(p[2], q[2]) - Math.max(p[0], q[0]) + m) * Math.max(0, Math.min(p[3], q[3]) - Math.max(p[1], q[1]) + m);
  const raise = (): string => {
    const taken: Box[] = [];
    let poles = "", cards = "";
    for (const f of [...asked].sort((p, q) => RANK.indexOf(p.state) - RANK.indexOf(q.state))) {
      // the title gets up to two lines; a one-line title of a waiting or failed project has room for the reason
      const t = lines(f.a), sub = t.length < 2 && f.b ? fit(f.b, 14, 200) : "", n = t.length + (sub ? 1 : 0), h = 9 + n * 19;
      const w = Math.ceil(Math.max(...t.map((x, i) => wide(x, 15.2) + (f.more && i === t.length - 1 ? 30 : 0)), wide(sub, 14.6)) + 40);
      let best: Box = [0, 0, 0, 0], cost = Infinity, bent = 0;
      // a long pole must not run through crates and signs of the lane behind
      const crossed = (from: number) => solid.reduce((sum, o) => sum + (o.w >= 4 && o.b[0] < f.x && o.b[2] > f.x && o.b[3] < f.y - 14 && o.b[3] > from ? 5000 : 0), 0)
        + taken.reduce((sum, q) => sum + (q[0] - 6 < f.x && q[2] + 6 > f.x && q[1] < f.y && q[3] > from ? 5000 : 0), 0);
      for (let lift = 0; lift < 160; lift++) {
        for (const [at, side] of [[0.5, 0], [0.4, 0], [0.6, 0], [0.3, 0], [0.7, 0], [0.2, 0], [0.8, 0], [0.1, 0], [0.9, 0], [1, -26], [0, 26], [1, -48], [0, 48]]) {   // with a side: beside the pole, on a bent leader
          const x = f.x - at * w + side, bottom = f.y - (side ? -6 : 14) - lift * 4, b: Box = [x, bottom - h, x + w, bottom];
          if (taken.some((q) => share(b, q, 9))) continue;
          const c = lift * 54 + lift * lift * 11 + (side ? 200 : Math.abs(at - 0.5) * 120) + crossed(b[3]) + solid.reduce((sum, o) => sum + share(b, o.b, 11) * o.w, 0);
          if (c < cost) { cost = c; best = b; bent = side; }
        }
      }
      taken.push(best, [f.x - 3, best[3], f.x + 3, f.y]);   // no later label on this leader
      const [x0, top] = [r1(best[0]), r1(best[1])];
      see(x0, top - 4); see(x0 + w, f.y);
      poles += `<path class="pole s-${f.state}" data-k="${esc(f.k)}/pole" d="M${f.x} ${f.y}V${bent ? `${r1(top + h / 2)}H${r1(bent > 0 ? x0 : x0 + w)}` : r1(top + h)}"/>`;
      const text = [...t.map((x) => ["f1", x]), ...(sub ? [["f2", sub]] : [])].map(([c, x], i) => `<text class="${c}" x="${r1(x0 + 29)}" y="${r1(top + 19 + i * 19)}">${esc(x)}${f.more && i === t.length - 1 ? `<tspan class="mo" dx="7">+${f.more}</tspan>` : ""}</text>`).join("");
      cards += `<g class="flag s-${f.state}" data-k="${esc(f.k)}"><rect class="fb" x="${x0}" y="${top}" width="${w}" height="${h}" rx="7"/><g transform="translate(${r1(x0 + 10)} ${r1(top + 8)})">${GLYPH[f.state]}</g>${text}</g>`;
    }
    return `<g aria-hidden="true" data-k="flags">${poles}${cards}</g>`;
  };
  const ground = (cls: string) => odd ? rrect(-reach, reach, -14, V1, 26)(cls) + rrect(-DECK - 24, reach, V1 - 60, V, 26)(cls) : rrect(-reach, reach, -14, V, 26)(cls);
  const floor = slab(ground, -14, 0, "fl-sd", "fl-tp");

  // ---- lanes
  const drawLane = (p: typeof plan[0]): string => {
    const { l, side, v0, cols, pitch } = p, k = l.id, n = l.stations.length;
    const st = laneState(l), moving = [l.head, ...l.crates].some((c) => c && c.runs.length);
    const vA = v0, vB = v0 + ROW, uc = (c: number) => side * (DECK + COL0 + c * pitch), far = DECK + COL0 + cols * pitch + TURN + (l.steps ? 40 : 6);
    const where = (s: number): [number, number] => s >= n ? [uc(0), vB] : s < cols ? [uc(s + 1), vA] : [uc(cols - (s - cols)), vB];
    const flow = (s: number) => (s < cols ? side : -side);   // direction of travel along u
    const R = 34, e = side * far, d0 = side * (DECK - 6);
    // one path for the whole loop, in floor coordinates
    const turn = side > 0 ? 1 : 0;
    const loop = `M${d0} ${vA}H${e - side * R}A${R} ${R} 0 0 ${turn} ${e} ${vA + R}V${vB - R}A${R} ${R} 0 0 ${turn} ${e - side * R} ${vB}H${d0}`;
    const belt = slab((cls) => `<path class="${cls}" d="${loop}"/>`, ZP - 4, ZB, "bl-sd", "bl-rim") + `<g transform="${plane(ZB)}"><path class="bl-tp" d="${loop}"/></g>`;
    for (let u = DECK; u < far - R; u += 22) for (const v of [vA, vB]) { const [x, y] = pt(side * u, v, ZB); keep(5, x, y, 11, 12, 12); }
    const cleats = `<g transform="${plane(ZB)}"><path class="cleat" d="${loop}"/></g>`;
    const path: Pt[] = [pt(uc(0), vA, ZB), pt(e - side * R, vA, ZB), pt(e - side * 8, vA + 12, ZB), pt(e, vA + R, ZB), pt(e, vB - R, ZB), pt(e - side * 8, vB - 12, ZB), pt(e - side * R, vB, ZB), pt(uc(0), vB, ZB)];

    const at = l.stations.map((_, i) => l.crates.filter((c) => c.at === i && c.state !== "done"));
    const done = l.crates.filter((c) => c.state === "done");
    const layers = { a: "", b: "", crates: "", front: "" };
    let hot = "";
    const hw = Math.min(pitch - 10, 150) / 2;

    const name = (full: string, u: number, v: number, w: number, extra = "") => {
      const text = fit(full, 16, (2 * w - 10) * 1.2);   // a little too long: squeezed; much too long: cut, the readout has it all
      const len = Math.min(2 * w - 8, wide(text, 16) + (extra ? 40 : 0));
      for (let q = 0; q < 4; q++) { const [x, y] = pt(u + w - 5 - (q + 0.5) * len / 4, v, 4); keep(30, x, y, len / 8, 14, 3); }
      return `<text class="pl" transform="${onFront(u + w - 5, v, 4)}"${wide(text, 16) > 2 * w - 10 ? ` textLength="${r1(2 * w - 10)}" lengthAdjust="spacingAndGlyphs"` : ""}>${esc(text)}${extra}</text>`;
    };

    l.stations.forEach((s, i) => {
      const [u, v] = where(i), here = at[i], lead = here[0], row = v === vA ? "a" : "b";
      const lit = lead && ["work", "owner", "fault"].includes(lead.state) ? ` s-${here.some((c) => c.state === "work") ? "work" : lead.state}` : "";
      let back: string, front = "";
      if (s.counts) {   // hundreds of trials: at most 24 trays, each stands for the same number of tasks
        const t = s.counts, total = t.done + t.open + t.running + t.failed, unit = Math.max(1, Math.ceil(total / 24));
        const kinds = (["done", "running", "failed", "open"] as const).flatMap((q) => Array(Math.ceil(t[q] / unit)).fill(q)) as string[];
        const per = 8, bw = Math.min(13, (2 * hw - 12) / per);
        const cells = kinds.slice(0, 27).map((q, j) => ({ q, c: j % per, r: Math.floor(j / per) }));
        back = box(u - hw + 4, u + hw - 4, v - 46, v - 22, ZP, ZP + 5) + cells.map(({ q, c, r }) => {
          const uu = u + hw - 8 - bw / 2 - c * bw; return box(uu - bw / 2 + 1, uu + bw / 2 - 1, v - 40, v - 26, ZP + 5 + r * 11, ZP + 14 + r * 11, `tray t-${q}`);
        }).join("");
        const words = [`${t.done} done`, t.running && `${t.running} running`, t.open && `${t.open} queued`, t.failed && `${t.failed} failed`].filter(Boolean).join(", ");
        back = `<g${tip(`${s.label}: ${words}`, `One tray is ${unit === 1 ? "1 task" : `up to ${unit} tasks`}`)}>${back}</g>`;
      } else { const mc = machine(s.label, i, u, v); back = mc.back; front = mc.front; }
      if (lit) for (let q = -hw + 6; q < hw; q += 12) { const [x, y] = pt(u + q, v + 27, 0); keep(40, x, y, 6, 20, 2); }
      const href = here.flatMap((c) => c.runs)[0]?.run ? `/run/${esc(here.flatMap((c) => c.runs)[0].run)}` : lead ? `/project/${esc(lead.id)}` : "";
      const count = s.counts ? `<tspan class="pc" dx="7">${s.counts.done}/${s.counts.done + s.counts.open + s.counts.running + s.counts.failed}</tspan>` : "";
      { const [x, y] = pt(u, v - 32, ZP); keep(0.8, x, y, 26, 40, 8); }
      const body = `${box(u - hw, u + hw, v - 50, v + 27, 0, ZP, "plinth")}${name(s.label, u, v + 27, hw, count)}${back}`;
      const info = tip(`${i + 1}. ${s.label}`, here.length ? here.slice(0, 4).map((c) => `${cut(c.title, 44)}: ${WORD[c.state]}`).join("\n") : s.counts ? "" : "Empty", here.length > 4 ? `and ${here.length - 4} more` : "");
      const wrap = (inner: string, kk: string, more: string) => href ? `<a href="${href}" tabindex="-1" aria-hidden="true" class="st${lit}" data-k="${esc(kk)}"${more}>${inner}</a>` : `<g class="st${lit}" data-k="${esc(kk)}"${more}>${inner}</g>`;
      layers[row] += wrap(body, `${k}/st/${s.key}`, info);
      if (front) layers.front += `<g class="st${lit} over" data-k="${esc(`${k}/fr/${s.key}`)}">${front}</g>`;
    });

    // the dock at the end of the belt
    { const [u, v] = [uc(0), vB];
      layers.b += `<g class="st dock${done.length ? " s-done" : ""}" data-k="${esc(k)}/dock"${tip(`${l.dock}: ${done.length} ${done.length === 1 ? "project" : "projects"}`)}>${box(u - 43, u + 43, v - 50, v + 27, 0, ZP, "plinth")}${name(l.dock, u, v + 27, 43, `<tspan class="pc" dx="7">${done.length}</tspan>`)}`
        + `${box(u - 39, u + 39, v - 47, v - 22, ZP, ZP + 4, "alt")}</g>`; }
    const place = (c: Crate, u: number, v: number, z: number, t: number, mini = false) => {
      const [x, y] = pt(u, v, z); keep(mini ? 6 : 26, x, y, mini ? 13 : 23, mini ? 20 : 36, mini ? 6 : 12);
      const back = c.back ? `sent back ${c.back.times === 1 ? "once" : `${c.back.times} times`}, last from ${l.stations[c.back.from].label} to ${l.stations[c.back.to].label}` : "";
      const spot = c.state === "done" ? l.dock : l.stations[c.at]?.label || "";
      const say = `${c.title}. ${WORD[c.state]}${c.state === "done" ? "" : ` at ${spot}`}. ${c.note}${back ? `. ${back}` : ""}`;
      const line = `${WORD[c.state]}${c.status.startsWith("paused") && c.state !== "paused" ? " (paused)" : ""} · ${spot}`;
      return `<a href="/project/${esc(c.id)}" class="crate s-${c.state}${mini ? " mini" : ""}" data-k="${esc(`p/${c.id}`)}" data-t="${r1(t)}" style="transform:translate(${x}px,${y}px)" aria-label="${esc(say)}"`
        + `${tip(c.title, line, c.note, back, c.state !== "owner" && c.points && !mini ? `${c.points} open point${c.points > 1 ? "s" : ""}` : "", c.fault && c.state !== "fault" ? c.fault : "")}><g class="ci"${mini ? ' transform="scale(.56)"' : ""}>${crateBody(c.state)}</g></a>`;
    };
    const t = (u: number, v: number) => v === vA ? Math.abs(u) - DECK - COL0 : 2 * (far - DECK - COL0) + ROW - (Math.abs(u) - DECK - COL0);
    const stack = (cs: Crate[], u: number, v: number, z: number, s: CrateState, where: string) => {
      const [x, y] = pt(u, v, z);
      return `<a href="#fl-lane-${p.i}" class="crate stack s-${s}" data-k="${esc(`${k}/more/${where}`)}" style="transform:translate(${x}px,${y}px)" aria-label="${cs.length} more projects at ${esc(where)}"${tip(`${cs.length} more at ${where}`, ...cs.slice(0, 5).map((c) => `${cut(c.title, 40)}: ${WORD[c.state]}`), cs.length > 5 ? "…" : "")}>`
        + `${box(-S, S, -S, S, 0, 8, "cr")}${box(-S, S, -S, S, 9, 17, "cr")}${box(-S, S, -S, S, 18, 26, "cr")}<text class="cnt" transform="${onFloor(9, 5, 26)}">+${cs.length}</text></a>`;
    };

    l.stations.forEach((s, i) => {
      const here = at[i]; if (!here.length) return;
      const [u, v] = where(i), dir = flow(i), show = here.length > 3 ? here.slice(0, 2) : here, gap = l.steps ? 42 : 31;
      const lead = here[0], off = (j: number) => dir * (Math.min(here.length, 3) === 1 ? 0 : (Math.min(here.length, 3) - 1) * gap / 2 - j * gap);   // the lead crate stands at the exit
      const items = show.map((c, j) => ({ u: u + off(j), s: place(c, u + off(j), v, ZB, t(u + off(j), v)) }));
      if (here.length > 3) items.push({ u: u + off(2), s: stack(here.slice(2), u + off(2), v, ZB, here[2].state, s.label) });
      layers.crates += items.sort((a, b) => a.u - b.u).map((x) => x.s).join("");
      if (lead.state === "owner") {   // the amber gate across the belt
        const g = u + off(0) + dir * (here.length > 1 ? 32 : 40);
        const bar = [0, 1, 2, 3, 4, 5].map((q) => box(g - 2, g + 2, v - 15 + q * 5, v - 10 + q * 5, ZB + 16, ZB + 22, q % 2 ? "am2" : "am")).join("");
        { const [x, y] = pt(g, v, ZB); keep(26, x, y, 20, 42, 14); }
        layers.front += `<g class="gate" data-k="${esc(`${k}/gate/${s.key}`)}">${box(g - 3, g + 3, v - 21, v - 15, ZP, ZB + 28, "am")}${bar}${box(g - 3, g + 3, v + 15, v + 21, ZP, ZB + 28, "am")}${drum(g, v + 18, 5, ZB + 28, ZB + 35, "lamp")}</g>`;
      }
      if (here.some((c) => c.runs.length)) {   // the belt is lit only where an agent works
        const seg = `M${u - 46} ${v}H${u + 46}`;
        hot += `<g transform="${plane(ZB)}"><circle class="pool" cx="${r1(u + off(0))}" cy="${v}" r="74"/><path class="bl-rim hot" d="${seg}"/><path class="bl-tp" d="${seg}"/><path class="cleat hot" d="${dir > 0 ? seg : `M${u + 46} ${v}H${u - 46}`}"/></g>`;
      }
      if (["owner", "fault", "work"].includes(lead.state)) {
        const second = lead.state === "fault" ? lead.note : lead.state === "owner" ? "waits for you" : "";
        flag(u + off(0), v, ZB + 24, lead.state, lead.title, second, `${k}/flag/${s.key}`, here.length - 1);
      }
    });
    // finished crates on the rack
    const shelf = done.slice(0, done.length > 10 ? 9 : 10);
    layers.crates = shelf.map((c, j) => place(c, uc(0) + 30 - (j % 5) * 15, vB - 34, ZP + 4 + Math.floor(j / 5) * 13, 2 * (far - DECK - COL0) + ROW, true)).join("") + layers.crates;

    // sent back: a dashed line on the floor inside the loop, to the stage that owns the defect
    let rails = "";
    for (const c of l.crates.filter((x) => x.back)) {
      const [ua, va] = where(c.back!.from), [ub, vb] = where(c.back!.to), vm = vA + 72, edge = (v: number) => (v === vA ? vA + 36 : vB - 54);
      const ps = [pt(ua, edge(va)), pt(ua, vm), pt(ub, vm), pt(ub, edge(vb))], [mx, my] = pt((ua + ub) / 2, vm), up = vb === vA ? -1 : 1;
      const tip2 = [pt(ub - 6, edge(vb) - up * 8), ps[3], pt(ub + 6, edge(vb) - up * 8)];
      rails += `<g class="rail" data-k="${esc(`${k}/rail/${c.id}`)}"><path class="rl" d="M${ps.map((q) => q.join(" ")).join("L")}"/><path class="ra" d="M${tip2.map((q) => q.join(" ")).join("L")}"/>`
        + `<g transform="translate(${mx} ${my})"><circle r="10" class="rb"/><g transform="translate(-6 -6)">${GLYPH.back}</g></g></g>`;
      ps.forEach((q, i) => { if (i) for (let j = 0; j <= 8; j++) { const p0 = ps[i - 1]; keep(12, p0[0] + (q[0] - p0[0]) * j / 8, p0[1] + (q[1] - p0[1]) * j / 8, 9, 7, 7); } });
      keep(20, mx, my, 12, 12, 12);
    }

    // the lab itself stands at the head of its belt, only when it has something to say
    const hs = l.head, says = [`${l.name}: ${st === "work" ? "agents working" : st === "owner" ? "waits for you" : st === "fault" ? "a task failed" : "idle"}`, hs && hs.state !== "idle" && hs.note ? `The lab itself: ${hs.note}` : ""];
    let own = "";
    if (hs && ["work", "owner", "fault"].includes(hs.state)) {
      const [x, y] = pt(uc(0), vA, ZB); keep(26, x, y, 23, 36, 12);
      own = `<a href="/project/${esc(hs.id)}" class="crate s-${hs.state}" data-k="${esc(k)}/own" style="transform:translate(${x}px,${y}px)" aria-label="${esc(says.filter(Boolean).join(". "))}"${tip(...says)}><g class="ci">${crateBody(hs.state)}</g></a>`;
      flag(uc(0), vA, ZB + 24, hs.state, short(l.name), hs.state === "owner" ? "the lab waits for you" : hs.note, `${k}/flag/lab`);
    }

    // the lane sign painted on the floor in front of the loop
    const start = side > 0 ? far : -(DECK + 84), nm = short(l.name), w1 = wide(nm, 21);
    const text = `<text class="nm" transform="${onFloor(start, vB + 64)}">${esc(nm)}</text>`;
    const sign = hs ? `<a href="/project/${esc(hs.id)}" class="sign" data-k="${esc(k)}/sign" aria-label="${esc(says.filter(Boolean).join(". "))}"${tip(...says)}>${text}</a>` : `<g class="sign" data-k="${esc(k)}/sign"${tip(...says)}>${text}</g>`;
    for (let q = 0; q < 8; q++) { const [x, y] = pt(start - (q + 0.5) * w1 / 8, vB + 64); keep(14, x, y, w1 / 16, 16, 3); }
    const pad = `<g transform="${plane(0)}">${rrect(Math.min(side * DECK, side * (far + 26)), Math.max(side * DECK, side * (far + 26)), vA - 62, vB + 84, 20)("pad")}</g>`;
    // plinths and machines first, then the belt over all plinths, then what stands on or over the belt
    const ports = [vA, vB].map((v) => box(side > 0 ? DECK - 20 : -DECK + 2, side > 0 ? DECK - 2 : -DECK + 20, v - 20, v + 20, 8, ZB + 9, "port")).join("");
    const g = (part: string, body: string) => `<g data-k="${esc(`${k}/${part}`)}">${body}</g>`;
    return `<g class="lane s-${st}${moving && !m.error ? " run" : ""}" data-k="${esc(k)}" data-path="${path.map((q) => q.join(",")).join(" ")}">${g("ground", pad + rails)}${g("a", layers.a)}${g("b", layers.b)}`
      + `<g class="belt" data-k="${esc(k)}/belt">${belt}${cleats}${hot}${ports}</g>${g("own", own)}${g("crates", layers.crates)}${g("front", layers.front)}${g("name", sign)}</g>`;
  };

  // ---- the core: deck, conduits and the core block
  const conduits = plan.map((p) => {
    const e = p.side * (DECK - 6), a = p.v0, b = p.v0 + ROW, s = laneState(p.l), q = p.side * 34;
    const go = (v: number) => Math.abs(v - mid) < 24 ? `M0 ${mid}V${v}H${e}` : `M0 ${mid}H${q}V${v}H${e}`;
    const busy = p.l.crates.concat(p.l.head || []).some((c) => c.runs.length) && !m.error;
    return `<path class="cond s-${s}" data-k="cond/${esc(p.l.id)}" d="${go(a)}${go(b)}"/>${busy ? `<path class="pulse" data-k="pulse/${esc(p.l.id)}" d="${go(a)}"/>` : ""}`;
  }).join("");
  const deck = slab(rrect(-DECK, DECK, 0, V - 14, 24), 0, 8, "dk-sd", "dk-tp") + `<g transform="${plane(8)}">${conduits}</g>`;
  const [ex, ey] = pt(0, mid, 14);
  const core = `<g class="core" data-k="core">${box(-30, 30, mid - 30, mid + 30, 8, 14, "hub")}<g transform="${plane(14)}">${rrect(-17, 17, mid - 17, mid + 17, 5)("seam")}</g></g>`;
  // the factory's own projects stand on the deck in front of the core
  const desk = m.core.slice(0, 3).map((c, i) => {
    const [x, y] = pt(34 - i * 34, mid + 70, 8); keep(26, x, y, 23, 36, 12);
    if (["owner", "fault", "work"].includes(c.state)) flag(34 - i * 34, mid + 70, 32, c.state, c.title.replace(/\s*\(.*\)$/, ""), c.state === "owner" ? "waits for you" : c.note, `core/flag/${c.id}`);
    return `<a href="/project/${esc(c.id)}" class="crate s-${c.state}" data-k="${esc(`p/${c.id}`)}" style="transform:translate(${x}px,${y}px)" aria-label="${esc(`${c.title}. ${WORD[c.state]}. ${c.note}`)}"${tip(c.title, `${WORD[c.state]} · factory project`, c.note)}><g class="ci">${crateBody(c.state)}</g></a>`;
  }).join("");

  // a free bay, dashed like everything that is planned
  const slot = (i: number) => {
    const side = i % 2 === 0 ? 1 : -1, v0 = Math.floor(i / 2) * BAND + 46, a = side * (DECK + 26), b = side * (reach - 40);
    return `<g class="free"><g transform="${plane(0)}">${rrect(Math.min(a, b), Math.max(a, b), v0 - 40, v0 + ROW + 50, 22)("plan")}</g><text class="ft" transform="${onFloor((a + b) / 2, v0 + ROW / 2 + 12)}">Free bay for a lab team</text></g>`;
  };
  const free = m.lanes.length === 0 ? slot(0) + slot(1) : m.lanes.length === 1 ? slot(1) : "";

  // back to front: the lanes, then the core (no lane reaches in front of it), then all flags
  keep(4, ex, ey + 20, 52, 40);
  const drawn = plan.map(drawLane).join("");
  const flags = raise();
  const pad = 22, vb = [lim[0] - pad, lim[1] - pad, lim[2] - lim[0] + 2 * pad, lim[3] - lim[1] + 2 * pad].map(Math.round);
  const tall = bands > 3 ? " tall" : "";   // a big floor fills the corners: the numbers and the legend move out of the picture
  const nothing = m.lanes.length ? "" : `<p class="fl-empty">No lab team yet. A lab appears here with its own belt as soon as it is in the ledger.</p>`;

  const svg = `<svg class="fl-svg" data-k="svg" viewBox="${vb.join(" ")}" style="min-width:${Math.round(vb[2] * 0.56)}px;max-width:${Math.round(vb[2] * 1.3)}px" role="group" aria-label="Factory floor: ${m.lanes.length} lab ${m.lanes.length === 1 ? "team" : "teams"}. The same content is in the list below." data-core="${r1((ex - vb[0]) / vb[2])}">
<defs><radialGradient id="fl-pool"><stop class="po0"/><stop offset="1" class="po1"/></radialGradient></defs>
<g aria-hidden="true" data-k="floor">${floor}${free}</g><g aria-hidden="true" data-k="deck">${deck}</g>${drawn}<g data-k="mid">${core}${desk}</g>${flags}</svg>`;

  return `<section class="floor${m.error ? " stale" : ""}${tall}" data-k="floor-root" aria-label="Factory floor">${hud(m, T, nothing)}<div class="fl-scroll" data-k="scroll" tabindex="-1">${svg}</div>${key()}${list(m)}</section>`;
}

function hud(m: FloorModel, T: ReturnType<typeof tally>, nothing: string): string {
  const chip = (s: CrateState | "back", n: number, one: string, many: string) => `<li class="s-${s}${n ? "" : " zero"}">${glyph(s)}<b>${n}</b> ${n === 1 ? one : many}</li>`;
  const asks = [...m.core, ...m.lanes.flatMap((l) => [...l.crates, ...(l.head ? [l.head] : [])])].filter((c) => c.state === "owner").reduce((n, c) => n + c.points, 0);
  const also = asks > T.owner ? ` (${asks} points)` : "";   // one project can have several open points
  return `<div class="fl-hud" data-k="hud">${m.error ? `<p class="fl-warn">${glyph("fault")} The ledger view failed. This is the last good picture, and nothing moves: ${esc(m.error)}</p>` : ""}
    ${m.stop ? `<p class="fl-warn">${glyph("stopped")} STOP is set. No new run starts.</p>` : ""}
    <ul>${chip("work", T.agents, "agent working", "agents working")}${chip("owner", T.owner, `project waits for you${also}`, `projects wait for you${also}`)}${chip("fault", T.fault, "failed", "failed")}${chip("back", T.back, "sent back", "sent back")}${chip("done", T.done, "finished", "finished")}</ul>${nothing}</div>`;
}

/** One row for the overview, where the headline already has the numbers. */
function key(): string {
  const item = (s: CrateState, t: string) => `<li class="s-${s}">${glyph(s)}${t}</li>`;
  return `<ul class="fl-key" data-k="key" aria-label="Colours">${item("work", "agent working")}${item("owner", "waits for you")}${item("fault", "failed")}${item("done", "finished")}</ul>`;
}

function legend(): string {
  const item = (s: CrateState | "back", t: string) => `<li class="s-${s}">${glyph(s)}${t}</li>`;
  return `<ul class="fl-legend" data-k="legend" aria-label="Legend">${item("work", "agent working, belt moves")}${item("owner", "waits for you")}${item("fault", "failed")}${item("back", "sent back")}${item("ready", "gate open")}${item("queued", "queued")}${item("idle", "no open task")}${item("paused", "paused")}${item("stopped", "stopped")}${item("done", "finished")}<li class="s-plan"><i></i>planned or free</li></ul>`;
}

/** The text equivalent: the same facts and links as the scene. */
function list(m: FloorModel): string {
  const row = (c: Crate, where: string, l?: Lane) => `<li class="s-${c.state}">${glyph(c.state)}<span><a href="/project/${esc(c.id)}">${esc(c.title)}</a> <b>${WORD[c.state]}</b>${where ? `, ${esc(where)}` : ""}${c.note && !["done", "work"].includes(c.state) ? `. ${esc(cut(c.note, 200))}` : ""}`
    + `${c.runs.map((r) => ` <a href="/run/${esc(r.run)}">${esc(r.type)} by ${esc(r.role)}</a>`).join("")}${c.back && l ? ` Sent back ${c.back.times}x, last from ${esc(l.stations[c.back.from].label)} to ${esc(l.stations[c.back.to].label)}.` : ""}</span></li>`;
  const lanes = m.lanes.map((l, i) => `<section id="fl-lane-${i}" data-k="list/${esc(l.id)}"><h3>${esc(l.name)}</h3><p class="fl-line">${l.stations.map((s) => esc(s.label) + (s.counts ? ` (${s.counts.done} done, ${s.counts.running} running, ${s.counts.open} queued, ${s.counts.failed} failed)` : "")).join(" → ")}</p>
    <ul>${l.head ? row({ ...l.head, title: "The lab itself", note: ["owner", "fault"].includes(l.head.state) ? l.head.note : "" }, "") : ""}${l.crates.map((c) => row(c, c.state === "done" ? "" : l.stations[c.at]?.label || "", l)).join("")}</ul>${l.crates.length ? "" : `<p>No project on this belt.</p>`}</section>`).join("");
  const own = m.core.length ? `<section data-k="list/core"><h3>The factory itself</h3><ul>${m.core.map((c) => row(c, "")).join("")}</ul></section>` : "";
  return `<details class="fl-list" data-k="list"><summary>The floor as a list</summary>${legend()}<div class="fl-cols">${lanes}${own}</div></details>`;
}
