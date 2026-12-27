// The factory as a drawing: one slab for each lab type, one belt for each lab, one stack for each study. Place = lab and
// stage, height = money spent, colour = state. Flags name what runs or needs the owner. Pure functions, all text escaped.
// The caller says how large it is, which way the belts run and which study is chosen; nothing about the page is known here.
// Plan coordinates: u runs along the belt, v across the belts towards the reader, z is height.
import type { Block, Lab } from "./belts.ts";
import { dollars, esc, longDay, num, plural } from "./html.ts";
import { STAGES, TYPES, type Kind, type Proj, type State } from "./model.ts";
import type { Pace } from "./pace.ts";
import { wide } from "./type.ts";

export type PlateOpt = {
  w: number; h: number;        // the box to fill. The drawing takes the largest scale that fits, letters keep their size
  dir?: "up" | "down";         // belts run up to the right, or down to the right
  compact?: boolean;           // for a phone: no stage names, no lab names, codes only
  bare?: boolean;              // for a picture to keep: no links, no topics, only codes and lab names
  sel?: string; pace?: Map<string, Pace>; cls?: string;
};
type P2 = [number, number];
type Box = [number, number, number, number];   // x0 y0 x1 y1 on the sheet
type Cell = { show: Proj[]; more: Proj[] };
type Text = { cls: string; size: number; s: string; u: number; v: number };   // lettering that lies on the model
type Stack = { p: Proj; kind: Kind; lane: number; at: number; u: number; v: number; z: number; top: number; layers: number; note: string; back?: Text; flag?: { box: Box; x: number; y: number; topic: string } };
type More = { at: string; ps: Proj[]; text?: Text; box?: Box };
type Slab = { kind: Kind; labs: Lab[]; u: number; v: number; L: number; W: number; cum: number[]; cells: Cell[][]; docks: Cell[]; dock: number };

const C = 0.87, S = 0.435;
const PITCH = 55, BELT = 28, PAD = 22, THICK = 16, FOOT = 28, LAYER = 8, STEP = LAYER + 1.4, BH = 2.5;
const FS = 13, TAG = 12.5, CODE = 12;
const fitsTop = (p: Proj, g: number) => wide(p.code, CODE, 700) <= FOOT * g * 0.97;   // else a small flag, or in a crowd only the link and its details
const CLS: Record<State, string> = { you: "need", run: "run", pause: "wait", stop: "wait", done: "done" };
export const WORD: Record<State, string> = { you: "needs you", run: "running", pause: "waiting", stop: "ended early", done: "finished" };
const GROUP: Record<Kind, string> = { r: "Research", e: "Experiments", s: "Software" };
const n1 = (v: number) => String(Math.round(v * 10) / 10);

// layers of a stack: none before the first run, then up to $10, $50, $100 and more, in the same rounding as the text
export const layers = (p: Proj): number => { const v = Math.round(p.cost.known); return !p.runs ? 0 : v <= 10 ? 1 : v <= 50 ? 2 : v <= 100 ? 3 : 4; };
export const blind = (p: Proj) => p.cost.n > 0 && p.cost.unknown + p.cost.open === p.cost.n;   // no run has a known cost
export const costWord = (p: Proj) => (blind(p) ? "cost not known" : p.runs ? `${dollars(p.cost.known)} spent` : "no run yet");
export const labId = (k: Kind, l: Lab) => (/^[A-Za-z0-9._-]{1,60}$/.test(l.key) ? `${k}/${l.key}` : "");
const must = (p: Proj) => p.state === "you" || p.state === "run";
const topicOf = (p: Proj) => { const t = String(p.words?.short || "").trim(); return t.length <= 24 ? t : ""; };

// who runs or needs the owner always stands there; of the rest one stands for all when it gets crowded
function pick(ps: Proj[]): Cell {
  const a = ps.filter(must).sort((x, y) => Number(y.state === "you") - Number(x.state === "you")), rest = ps.filter((p) => !must(p)), room = rest.length <= (a.length ? 1 : 2) ? rest.length : a.length ? 0 : 1;
  return { show: [...a, ...rest.slice(0, room)], more: rest.slice(room) };
}
const need = (c: Cell, compact: boolean) => { const n = c.show.length; return n < 2 ? 0 : 8 + n * (compact || n > 3 ? 35 : 42); };

function slab(b: Block, g: number, o: PlateOpt): Slab {
  const st = STAGES[b.kind], base = o.compact ? 20 : { r: 55, e: 50, s: 39 }[b.kind], least = o.compact ? 0 : 33 / g;   // stage names stand one under the other: they need a line each
  const cells = b.labs.map((l) => st.map((_, i) => pick(l.items.filter((p) => p.at === i && p.state !== "stop"))));
  const docks = b.labs.map((l): Cell => { const d = [...l.done].sort((x, y) => y.reported - x.reported); return { show: d.slice(0, 1), more: d.slice(1) }; });
  const cum = [PAD]; st.forEach((_, i) => cum.push(cum[i] + Math.max(base, least, ...cells.map((c) => (c[i].show.length ? Math.max(need(c[i], !!o.compact), FOOT + 8) : 0)))));
  const dock = Math.max(b.kind === "r" ? 72 : 56, least);
  return { kind: b.kind, labs: b.labs, u: 0, v: 0, cum, cells, docks, dock, L: cum[st.length] + dock + 8, W: b.labs.length * PITCH + PAD * 0.6 };
}
type Proj2 = (u: number, v: number, z?: number) => P2;
const project = (g: number, ox: number, oy: number, up: boolean): Proj2 => (u, v, z = 0) => (up ? [ox + (u + v) * C * g, oy + (v - u) * S * g - z * g] : [ox + (u - v) * C * g, oy + (u + v) * S * g - z * g]);
const lane = (s: Slab, i: number) => s.v + PITCH * (i + 1) - BELT + PAD * 0.1;   // the far edge of belt i
const hits = (a: Box, b: Box, m = 2) => a[0] < b[2] + m && a[2] > b[0] - m && a[1] < b[3] + m && a[3] > b[1] - m;
const around = (q: P2[]): Box => [Math.min(...q.map((p) => p[0])), Math.min(...q.map((p) => p[1])), Math.max(...q.map((p) => p[0])), Math.max(...q.map((p) => p[1]))];
const inside = (q: P2[], x: number, y: number) => { let k = false; q.forEach((a, i) => { const b = q[(i + 1) % q.length]; if (a[1] > y !== b[1] > y && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0]) k = !k; }); return k; };

type Scene = { slabs: Slab[]; stacks: Stack[]; more: More[]; names: { t: Text; lab: Lab; kind: Kind; busy?: Text }[]; stages: { x: number; y: number; s: string; end: boolean; anchor: "start" | "end" }[]; box: Box };

// everything that has a place: slabs first, then the stacks, then lettering and flags where nothing else is
function scene(bs: Block[], g: number, shift: number, o: PlateOpt, force = false): Scene | null {   // nothing when the slabs alone do not fit
  const up = o.dir !== "down", P = project(g, 0, 0, up), all = bs.map((b) => slab(b, g, o)), [first, ...front] = all, gap = (o.compact ? 70 : 112) * Math.max(0.8, Math.min(1.5, 1 / g));
  const base = (s: Slab): P2[] => { const t = -THICK; return [P(s.u, s.v), P(s.u + s.L, s.v), P(s.u + s.L, s.v + s.W), P(s.u + s.L, s.v + s.W, t), P(s.u, s.v + s.W, t), P(s.u, s.v), P(s.u, s.v, t)]; };
  const stages = (s: Slab) => (o.compact ? [] : [...STAGES[s.kind].map((x) => x.name), TYPES[s.kind].end].map((name, j, xs) => {
    const m = j < xs.length - 1 ? (s.cum[j] + s.cum[j + 1]) / 2 : s.cum[j] + s.dock / 2 + 2, [x, y] = P(s.u + m, s.v + s.W, -THICK); return { x, y, s: name, end: j === xs.length - 1, anchor: up ? ("start" as const) : ("end" as const) }; }));
  const label = (q: ReturnType<typeof stages>[0]): Box => { const w = wide(q.s, TAG, q.end ? 700 : 500), x = q.anchor === "start" ? q.x + 11 : q.x - 11 - w; return [x, q.y - 2, x + w, q.y + 12]; };
  // the plates in front stand side by side; the second one moves on along the belts until it is clear of the first and its names
  let v = first.W + gap, at = -shift * first.L;
  front.forEach((s, i) => {
    s.u = at; s.v = v + (i ? 34 : 0);
    if (i) for (let k = 0; k < 80; k++) { const mine = base(s), a = around(mine), prev = front[i - 1], busy = [...stages(prev).map(label), ...prev.docks.flatMap((c, j): Box[] => { const [x, y] = P(prev.u + prev.L, lane(prev, j) + BELT / 2); return c.more.length ? [[x, y - 20, x + 58, y]] : []; })]; if (!busy.some((b) => hits(b, a, 4) && [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]].some(([x, y]) => inside(mine, x, y)))) break; s.u += 8; }
    at = s.u + s.L + 34;
  });
  const plain = all.flatMap(base), wideBox = around([...plain, ...all.flatMap(stages).map(label).flatMap((b): P2[] => [[b[0], b[1]], [b[2], b[3]]])]);
  if (!force && (wideBox[2] - wideBox[0] > o.w || wideBox[3] - wideBox[1] > o.h)) return null;
  const sc: Scene = { slabs: all, stacks: [], more: [], names: [], stages: all.flatMap(stages), box: [0, 0, 0, 0] };
  const strips = new Map<string, [number, number][]>(), free = (key: string, a: number, b: number) => !(strips.get(key) || []).some(([x, y]) => a < y + 6 && b > x - 6), take = (key: string, a: number, b: number) => strips.set(key, [...(strips.get(key) || []), [a, b]]);
  const long = (s: string, size: number, w: 500 | 600 | 700 = 500) => wide(s, size, w) / g;   // lettering keeps its size on the sheet, so on a small model it is longer
  const fs = o.compact ? 12 : FS, z = (n: number) => (n ? n * STEP - 1.4 : 3);
  // 1. lab names and stacks
  for (const s of all) s.labs.forEach((l, i) => {
    const vb = lane(s, i), key = `${s.kind}${i}`, u0 = s.u + PAD * 0.6;
    [...s.cells[i], s.docks[i]].forEach((c, j) => {
      const end = j === s.cells[i].length, a = end ? s.u + s.cum[j] + 10 : s.u + s.cum[j], w = end ? s.dock - 18 : s.cum[j + 1] - s.cum[j];
      c.show.forEach((p, k) => { const n = layers(p), zz = end ? 0 : BH; sc.stacks.push({ p, kind: s.kind, lane: i, at: j * 10 + k, u: a + (w * (k + 0.5)) / c.show.length, v: vb + BELT / 2, z: zz, top: zz + (blind(p) ? LAYER : z(n)), layers: n, note: "" }); });
      if (c.more.length) sc.more.push({ at: `${labId(s.kind, l)}/${end ? "done" : j}`, ps: c.more });
    });
  });
  const h = FOOT / 2, body = (q: Stack): P2[] => { const { u, v: w, z: a, top: b } = q; return up ? [P(u - h, w - h, b), P(u + h, w - h, b), P(u + h, w + h, b), P(u + h, w + h, a), P(u - h, w + h, a), P(u - h, w - h, a)] : [P(u - h, w - h, b), P(u + h, w - h, b), P(u + h, w - h, a), P(u + h, w + h, a), P(u - h, w + h, a), P(u - h, w + h, b)]; };
  const bodies = sc.stacks.map(body), solid = bodies.map(around);
  const clear = (t: Text, w: number) => { for (let d = 0; d <= w; d += 5) for (const e of [0, -8 / g]) { const [x, y] = P(t.u + d, t.v + e); if (bodies.some((q) => inside(q, x, y))) return false; } return true; };
  const letters: Box[] = [], lay = (t: Text, w: number) => { for (let d = 0; d < w; d += 10) letters.push(around([P(t.u + d, t.v), P(Math.min(t.u + d + 10, t.u + w), t.v - 9 / g)])); };
  // the name of a lab stands behind its belt, at the start or after the stacks that would hide it
  if (!o.compact) for (const s of all) s.labs.forEach((l, i) => {
    const key = `${s.kind}${i}`, say = "works on its ideas", w = long(l.name, fs, 600), more = l.busy ? 7 / g + long(say, fs - 0.8) : 0, v0 = lane(s, i) - Math.min(15, 13 / Math.min(1, g)), u0 = s.u + PAD * 0.6;
    let u = u0; for (let k = 0; k < s.L * 0.6; k += 6) if (clear({ cls: "", size: fs, s: "", u: u0 + k, v: v0 }, w + more)) { u = u0 + k; break; }
    take(key, u, u + w + more); sc.names.push({ t: { cls: "lab", size: fs, s: l.name, u, v: v0 }, lab: l, kind: s.kind, busy: l.busy ? { cls: "busy", size: fs - 0.8, s: say, u: u + w + 7 / g, v: v0 } : undefined });
  });
  for (const x of sc.names) { lay(x.t, long(x.t.s, fs, 600)); if (x.busy) lay(x.busy, long(x.busy.s, fs - 0.8)); }
  const put = (s: string, spots: [string, number, number][]): Text | undefined => { const w = long(s, fs - 0.6); for (const [key, u, vv] of spots) { const t = { cls: "back", size: fs - 0.6, s, u, v: vv }; if (free(key, u, u + w) && clear(t, w)) { take(key, u, u + w); lay(t, w); return t; } } return undefined; };
  const few = sc.stacks.length <= 14;
  // 2. how often a study was sent back lies in front of its stack, "+n more" behind it; where that is taken the flag says it
  for (const q of sc.stacks) {
    const r = o.pace?.get(q.p.id)?.rounds || 0; if (!r || q.p.state === "done") continue;
    const s = all.find((x) => x.kind === q.kind)!, i = Math.round((q.v - BELT / 2 - lane(s, 0)) / PITCH), last = i === s.labs.length - 1, ve = q.v + BELT / 2, vb = q.v - BELT / 2;
    q.back = o.compact ? undefined : put(`${num(r)}× back`, [...(last ? [] : [[`${q.kind}${i + 1}`, q.u - h, ve + 17], [`${q.kind}${i + 1}`, q.u + 4, ve + 17]] as [string, number, number][]), [`${q.kind}${i}`, q.u + h + 18, vb - 9]]);
    if (!q.back && (must(q.p) || few)) q.note = `${num(r)}×`;   // in a crowd only what runs or needs the owner says it; the rest says it in its details
  }
  const texts: Box[] = sc.stages.map(label);
  for (const m of sc.more) {
    const [kind, , where] = [m.at[0] as Kind, 0, m.at.split("/").pop()!], s = all.find((x) => x.kind === kind)!, i = s.labs.findIndex((l) => m.at === `${labId(kind, l)}/${where}`), vb = lane(s, Math.max(0, i)), say = `+${num(m.ps.length)} more`;
    if (where === "done") { const [x, y] = P(s.u + s.L, vb + BELT / 2); m.box = [x + 3, y - 18, x + 3 + wide(say, TAG), y - 4]; if (o.compact) m.box = undefined; else texts.push(m.box); }
    else if (!o.compact) { const mid = s.u + (s.cum[+where] + s.cum[+where + 1]) / 2, near = sc.stacks.filter((q) => q.v === vb + BELT / 2 && q.kind === kind && q.u > s.u + s.cum[+where] && q.u < s.u + s.cum[+where + 1]), edge = near.length ? Math.max(...near.map((q) => q.u)) : mid;
      m.text = put(say, [...(up ? [] : [[`${kind}${i}`, edge + h - 4, vb - 10.5]] as [string, number, number][]), [`${kind}${i}`, edge + h + 26, vb - 10.5], [`${kind}${i}`, edge + h + 44, vb - 10.5], ...(i < s.labs.length - 1 ? [[`${kind}${i + 1}`, edge - h, vb + BELT + 17], [`${kind}${i + 1}`, edge + h + 6, vb + BELT + 17]] as [string, number, number][] : [])]); }
    if (!m.text && !m.box) { const q = sc.stacks.filter((x) => x.kind === kind && x.v === vb + BELT / 2 && (where === "done" ? x.z === 0 : x.z > 0 && x.u > s.u + s.cum[+where] && x.u < s.u + s.cum[+where + 1])).pop(); if (q) q.note = [q.note, `+${num(m.ps.length)}`].filter(Boolean).join(" "); }
  }
  // 3. flags: beside the model when that is near, never over a stack, a name or another flag
  const tops = all.map((s) => [P(s.u, s.v), P(s.u + s.L, s.v), P(s.u + s.L, s.v + s.W), P(s.u, s.v + s.W)]), marked = sc.stacks.map((q, i) => ({ q, i, x: P(q.u, q.v)[0] })).filter(({ q }) => must(q.p) || q.note || (few && !fitsTop(q.p, g)));
  const first1 = (a: Stack, b: Stack) => Number(must(b.p)) - Number(must(a.p)), corners = (b: Box): P2[] => [[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]]];
  const hang = (order: typeof marked) => {   // one flag after the other, each at its cheapest free place
    const flags: Box[] = [], pins: Box[] = [], set = new Map<Stack, NonNullable<Stack["flag"]>>(); let sum = 0; const bad: Stack[] = [];
    for (const { q, i } of order) {
      const [x, y] = P(q.u, q.v, q.top); let best: { cost: number; box: Box; right: boolean; topic: string } | null = null;
      for (const topic of new Set([o.compact || o.bare || !must(q.p) ? "" : topicOf(q.p), ""])) {
        const w = wide(q.p.code, TAG, 700) + (topic ? 5 + wide(topic, TAG) : 0) + (q.note ? 5 + wide(q.note, TAG) : 0) + 11, tall = TAG * 1.6;
        for (let lift = 12; lift < 420; lift += 4) for (const right of [false, true]) {
          const x0 = right ? x - 0.4 : x - w + 0.4, box: Box = [x0, y - lift - tall, x0 + w, y - lift], pin: Box = [x - 0.5, y - lift, x + 0.5, y - 2];
          let cost = lift * 0.45 + (right ? 9 : 0) + (tops.some((t) => corners(box).some(([a, b]) => inside(t, a, b))) ? 34 : 0); if (best && cost >= best.cost) continue;
          cost += 4000 * flags.filter((f) => hits(box, f, 5)).length + 1000 * (flags.filter((f) => hits(pin, f, 3)).length + pins.filter((f) => hits(box, f, 4)).length + solid.filter((f, j) => j !== i && hits(box, f, 1)).length)
            + 600 * solid.filter((f, j) => j !== i && hits(pin, f, -1)).length + 400 * [...texts, ...letters].filter((f) => hits(box, f, 1)).length + 60 * letters.filter((f) => hits(pin, f, 0)).length + 300 * texts.filter((f) => hits(pin, f, 1)).length;
          if (!best || cost < best.cost) best = { cost, box, right, topic };
        }
        if (best!.cost < 400) break;
      }
      flags.push(best!.box); pins.push([x - 0.5, best!.box[3], x + 0.5, y - 2]); set.set(q, { box: best!.box, x, y, topic: best!.topic }); sum += best!.cost; if (best!.cost >= 400) bad.push(q);
    }
    return { set, sum, flags, bad, order };
  };
  // the order decides who gives way: four orders are tried, then whoever found no clean place goes before the others
  const ways = [(a: any, b: any) => a.x - b.x, (a: any, b: any) => b.x - a.x, (a: any, b: any) => a.q.v - b.q.v || a.x - b.x, (a: any, b: any) => a.q.v - b.q.v || b.x - a.x];
  let won = ways.map((f) => hang([...marked].sort((a, b) => first1(a.q, b.q) || f(a, b)))).reduce((a, b) => (b.sum < a.sum - 0.01 ? b : a));
  for (let k = 0, tried = new Set<Stack>(); k < 8; k++) { const q = won.bad.find((x) => !tried.has(x)); if (!q) break; tried.add(q); const next = hang([...won.order.filter((x) => x.q === q), ...won.order.filter((x) => x.q !== q)]); if (next.sum < won.sum - 0.01) won = next; }
  const flags = won.flags;
  for (const [q, f] of won.set) q.flag = f;
  const pts = [...all.flatMap((s) => base(s).map((p): Box => [p[0], p[1], p[0] + 1, p[1] + 1])), ...texts, ...flags, ...solid]; sc.box = [Math.min(...pts.map((b) => b[0])), Math.min(...pts.map((b) => b[1])), Math.max(...pts.map((b) => b[2])) + 1, Math.max(...pts.map((b) => b[3])) + 5];
  return sc;
}

function best(bs: Block[], o: PlateOpt, w: number, h: number): { sc: Scene; g: number } {   // the largest scale that fits, over some ways to place the front row
  const shifts = bs.length < 2 ? [0] : o.compact ? [0.5, 0.85] : [0.2, 0, 0.4]; let last: { sc: Scene; g: number } | null = null;
  for (let g = 2.2; g > 0.42; g *= 0.965) for (const s of shifts) { const sc = scene(bs, g, s, o); if (!sc) continue; last = { sc, g }; if (sc.box[2] - sc.box[0] <= w && sc.box[3] - sc.box[1] <= h) return last; }
  return last || { sc: scene(bs, 0.42, shifts[0], o, true)!, g: 0.42 };   // more labs than the sheet can hold at a readable scale: the whole drawing gets smaller, nothing is left out
}

export function say(p: Proj, f?: Pace): string { return `${p.code}, ${WORD[p.state]}: ${p.title}${/[.?!…]$/.test(p.title) ? "" : "."}${f?.rounds && p.state !== "done" ? ` Sent back ${f.rounds === 1 ? "once" : `${num(f.rounds)} times`} at this stage.` : ""} ${costWord(p)[0].toUpperCase()}${costWord(p).slice(1)}.`; }

export function plate(all: Block[], o: PlateOpt): string {
  const bs = all.filter((b) => b.labs.length); if (!bs.length) return "";
  const { sc, g } = best(bs, o, o.w, o.h), up = o.dir !== "down", [bx, by, bX, bY] = sc.box, grow = Math.max(1, (bX - bx) / o.w, (bY - by) / o.h), W = o.w * grow, H = o.h * grow;
  const P = project(g, (W - bx - bX) / 2, (H - by - bY) / 2, up), dx = (W - bx - bX) / 2, dy = (H - by - bY) / 2, out: string[] = [];
  const d = (q: P2[]) => `M${q.map(([x, y]) => `${n1(x)} ${n1(y)}`).join("L")}`, poly = (q: P2[], cls: string) => `<path class="${cls}" d="${d(q)}z"/>`;
  const box = (u: number, v: number, a: number, b: number, z: number, h: number, cls: string) => (up ? poly([P(u, v, z), P(u, v + b, z), P(u, v + b, z + h), P(u, v, z + h)], `${cls} l`) : poly([P(u + a, v, z), P(u + a, v + b, z), P(u + a, v + b, z + h), P(u + a, v, z + h)], `${cls} r`))
    + poly([P(u, v + b, z), P(u + a, v + b, z), P(u + a, v + b, z + h), P(u, v + b, z + h)], `${cls} ${up ? "r" : "l"}`) + poly([P(u, v, z + h), P(u + a, v, z + h), P(u + a, v + b, z + h), P(u, v + b, z + h)], `${cls} t`);
  const lie = up ? [C, -S, C, S] : [C, S, -C, S], flat = (t: Text, z = 0) => { const [x, y] = P(t.u, t.v, z); return `<text class="${t.cls}" font-size="${n1(t.size)}" transform="matrix(${lie.join(" ")} ${n1(x)} ${n1(y)})">${esc(t.s)}</text>`; };
  const link = (href: string, attrs: string, name: string, inner: string) => (o.bare ? `<g ${attrs.replace(/ ?data-[a-z]+="[^"]*"/g, "")}>${inner}</g>` : `<a href="${esc(href)}" ${attrs} aria-label="${esc(name)}">${inner}</a>`);

  const stack = (q: Stack): string => {
    const { p, u, v, z } = q, h = FOOT / 2, a = u - h, b = v - h, n = q.layers, k = up ? -1 : 1; let s = "";
    s += up ? poly([P(a - 2 - n, b + 4, z), P(a - 2 - n, b + FOOT + 2 + n, z), P(a + FOOT - 4, b + FOOT + 2 + n, z), P(a + FOOT, b + FOOT, z), P(a, b + 4, z)], "shade2") : poly([P(a + 4, b + FOOT, z), P(a + 4, b + FOOT + 2 + n, z), P(a + FOOT + 2 + n, b + FOOT + 2 + n, z), P(a + FOOT + 2 + n, b + 4, z), P(a + FOOT, b, z)], "shade2");
    s += poly([P(a - 5, b - 5, z), P(a + FOOT + 5, b - 5, z), P(a + FOOT + 5, b + FOOT + 5, z), P(a - 5, b + FOOT + 5, z)], "ring");
    if (blind(p)) { const e = k < 0 ? a : a + FOOT; s += box(a, b, FOOT, FOOT, z, 2, "b") + `<path class="blind" d="${d([P(a, b, q.top), P(a + FOOT, b, q.top), P(a + FOOT, b + FOOT, q.top), P(a, b + FOOT, q.top)])}z${d([P(e, b, z), P(e, b, q.top)])}${d([P(a, b + FOOT, z), P(a, b + FOOT, q.top)])}${d([P(a + FOOT, b + FOOT, z), P(a + FOOT, b + FOOT, q.top)])}"/>`; }
    else for (let i = 0; i < Math.max(1, n); i++) s += box(a, b, FOOT, FOOT, z + i * STEP, n ? LAYER : 3, "b");
    if (q.back) s += flat(q.back);
    if (q.flag) {
      const { box: f, topic } = q.flag, x = q.flag.x + dx, y = q.flag.y + dy, x0 = f[0] + dx, y0 = f[1] + dy, H2 = f[3] - f[1];
      s += `<path class="pin" d="M${n1(x)} ${n1(y)}V${n1(y0 + H2)}"/><circle class="pin" cx="${n1(x)}" cy="${n1(y)}" r="1.6"/><rect class="flag" x="${n1(x0)}" y="${n1(y0)}" width="${n1(f[2] - f[0])}" height="${n1(H2)}"/><text class="tag" font-size="${TAG}" x="${n1(x0 + 5.5)}" y="${n1(y0 + H2 - TAG * 0.46)}"><tspan class="c">${esc(p.code)}</tspan>${topic ? `<tspan dx="5">${esc(topic)}</tspan>` : ""}${q.note ? `<tspan dx="5">${esc(q.note)}</tspan>` : ""}</text>`;
    } else if (fitsTop(p, g)) { const w = wide(p.code, CODE, 700) / g; s += flat({ cls: "code", size: CODE, s: p.code, u: u - w / 2, v: v + (CODE * 0.355) / g }, q.top); }
    return link(`/project/${p.id}`, `class="st ${CLS[p.state]}${o.sel === p.id ? " hot" : ""}" data-study="${esc(p.id)}" data-code="${esc(p.code)}" data-at="${"res".indexOf(q.kind)}/${q.lane}/${q.at}"`, say(p, o.pace?.get(p.id)), s);
  };

  // far slabs first; in one lane the far stack first
  for (const s of [...sc.slabs].sort((a, b) => (up ? a.v - a.u - (b.v - b.u) : a.v + a.u - (b.v + b.u)))) {
    out.push(poly(up ? [P(s.u - 7, s.v + 16, -THICK), P(s.u - 7, s.v + s.W + 13, -THICK), P(s.u + s.L - 7, s.v + s.W + 13, -THICK), P(s.u + s.L, s.v + s.W, -THICK)] : [P(s.u + 16, s.v + s.W, -THICK), P(s.u + 16, s.v + s.W + 9, -THICK), P(s.u + s.L + 9, s.v + s.W + 9, -THICK), P(s.u + s.L + 9, s.v + 16, -THICK), P(s.u + s.L, s.v, -THICK)], "shade"), box(s.u, s.v, s.L, s.W, -THICK, THICK, "slab"));
    if (!o.compact) { const e = Math.max(0, (THICK * g - 10.5) / 2), [x, y] = P(up ? s.u + PAD * 0.7 : s.u + PAD * 0.7, s.v + s.W, -THICK); if (THICK * g >= 12) out.push(`<text class="edge" font-size="${n1(Math.min(12.5, 10.5 * Math.max(1, g)))}" transform="matrix(${up ? `${C * 1.05} ${-S * 1.05}` : `${C * 1.05} ${S * 1.05}`} 0 1 ${n1(x)} ${n1(y - e - 1.4)})">${GROUP[s.kind]}</text>`); }
    const st = STAGES[s.kind], ends = s.u + s.cum[st.length], mine = sc.stacks.filter((q) => q.kind === s.kind);
    s.labs.forEach((l, i) => {
      const vb = lane(s, i), a = s.u + PAD, name = sc.names.find((x) => x.lab === l && x.kind === s.kind);
      if (name) { const t = flat(name.t); out.push(l.id ? link(`/project/${l.id}`, `class="lb" data-lab="${esc(l.id)}"`, `Open ${l.name}`, t) : t); if (name.busy) out.push(flat(name.busy)); }
      out.push(box(a, vb, ends - a, BELT, 0, BH, "belt"));
      s.cells[i].forEach((c, j) => { if (c.show.some((p) => p.state === "run")) { const q0 = s.u + s.cum[j], q1 = s.u + s.cum[j + 1]; out.push(poly([P(q0, vb, BH), P(q1, vb, BH), P(q1, vb + BELT, BH), P(q0, vb + BELT, BH)], "livebelt")); } });
      let hatch = ""; for (let u = a + 5; u < ends - 1; u += 5) hatch += d([P(u, vb + 2, BH), P(u, vb + BELT - 2, BH)]);
      out.push(`<path class="hatch" d="${hatch}"/>`);
      st.forEach((x, j) => { const q = s.u + s.cum[j + 1]; out.push(x.mark ? box(q - 1.6, vb - 1.5, 3.2, BELT + 3, BH, x.mark === "sign" ? 6 : 3, x.mark === "sign" ? "gate sign" : "gate") : d([P(q, vb, BH), P(q, vb + BELT, BH)]).replace(/^(.*)$/, '<path class="thin" d="$1"/>')); });
      const e0 = ends + 10, ew = s.dock - 18; out.push(poly([P(e0, vb - 2), P(e0 + ew, vb - 2), P(e0 + ew, vb + BELT + 2), P(e0, vb + BELT + 2)], "pad"));
      for (const q of mine.filter((x) => x.v === vb + BELT / 2).sort((x, y) => (up ? y.u - x.u : x.u - y.u))) out.push(stack(q));
    });
    for (const m of sc.more.filter((x) => x.at[0] === s.kind)) { const say2 = `+${num(m.ps.length)} more`, t = m.text ? flat(m.text) : m.box ? `<text font-size="${TAG}" x="${n1(m.box[0] + dx)}" y="${n1(m.box[3] + dy - 3)}">${say2}</text>` : ""; if (t) out.push(m.at.includes("/") && m.at.split("/")[1] ? link(`/studies#${m.at.split("/")[1]}`, `class="more" data-more="${esc(m.at)}"`, `${plural(m.ps.length, "more study", "more studies")} here: ${m.ps.map((p) => p.code).join(", ")}`, t) : t); }
  }
  for (const q of sc.stages) { const k = q.anchor === "start" ? 1 : -1, x = q.x + dx, y = q.y + dy; out.push(`<path class="tick" d="M${n1(x)} ${n1(y)}l${7 * k} 3.5"/><text class="stage${q.end ? " endn" : ""}" font-size="${TAG}" x="${n1(x + 11 * k)}" y="${n1(y + 8.5)}"${k < 0 ? ' text-anchor="end"' : ""}>${esc(q.s)}</text>`); }
  return `<svg class="plate${o.cls ? ` ${o.cls}` : ""}" viewBox="0 0 ${n1(W)} ${n1(H)}" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="The factory. Every study is a stack on the belt of its lab. The height is the money spent.">${out.join("")}</svg>`;
}

// the picture to keep: codes and lab names only, with a heading and the meaning of the colours; css holds the colours and the typeface
export function picture(all: Block[], o: { css: string; dark?: boolean; now?: number; pace?: Map<string, Pace>; dir?: "up" | "down" }): string {
  const bs = all.filter((b) => b.labs.length); if (!bs.length) return "";
  const W = 1600, H = 900, now = o.now ?? Date.now() / 1000, labs = bs.flatMap((b) => b.labs), open = labs.flatMap((l) => l.items.filter((p) => p.state !== "stop")), n = (s: State) => open.filter((p) => p.state === s).length, day = new Date(now * 1000);
  const inner = plate(bs, { w: W - 120, h: H - 150, bare: true, pace: o.pace, dir: o.dir }).replace('<svg class="plate"', `<svg x="60" y="90" width="${W - 120}" height="${H - 150}"`).replace(/ role="group" aria-label="[^"]*"/, "");
  const names = new Set(labs.map((l) => l.name)).size;
  return `<svg class="plate" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W * 1.5}" height="${H * 1.5}"${o.dark ? ' data-theme="dark"' : ""}><style>${o.css.replace(/\/\*[^]*?\*\//g, "").replace(/<\//g, "")}</style><rect width="${W}" height="${H}" fill="var(--paper)"/><text class="name" x="48" y="58" font-size="26">Vegapunk</text><text class="key" x="48" y="82" font-size="15">${
    esc(`${longDay(now)} ${day.getFullYear()}. ${plural(names, "lab")}, ${plural(open.length, "open study", "open studies")}: ${n("run")} running, ${n("you")} waiting for the owner`)}</text>${inner}<text class="key" x="48" y="${H - 34}" font-size="15">Each stack is a study. The higher, the more it has cost. Red needs the owner, blue runs, grey waits, white is finished.</text></svg>`;
}
