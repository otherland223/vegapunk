// The isometric view of the factory: one plate for each lab type, one belt for each lab, one stack for each study.
// Fixed 2:1 projection. Place = lab and stage, height = money spent, colour = state, the number on top = how often
// reviewers sent it back, and only the belt under a running study moves. Pure functions, all text escaped.
import type { Block, Lab } from "./belts.ts";
import { dollars, dur, esc, longDay, num, plural } from "./html.ts";
import { STAGES, TYPES, type Kind, type Proj, type State } from "./model.ts";
import { line, type Brief } from "./brief.ts";
import type { Pace } from "./pace.ts";

export type Opt = { lab?: string; export?: boolean; now?: number; pace?: Map<string, Pace>; plan?: "stack" | "pair"; w?: number; h?: number;
  free?: number; focus?: string };   // free: the part of the width left of an open card, focus: the lab that must stay in it
type P2 = [number, number];
type Box = [number, number, number, number];
type Cell = { show: Proj[]; more: Proj[]; x: number; w: number };
type Lane = { lab: Lab; y: number; cells: Cell[]; dock: Cell };
type Plate = { kind: Kind; x: number; y: number; w: number; d: number; cols: { x: number; w: number }[]; end: number; lanes: Lane[]; pitch: number };

const C = 0.70711, S = 0.35355, Z = 0.86603;
const SIDE = 44, STEP = 51, LAYER = 11, BELT = 62, BH = 10, EDGE = 20, BACK = 42, HEAD = 34, GAP = 150, SPLIT = 215, RUNG = 12;   // plan units
const TOP: Record<State, string> = { you: "#F0B65C", run: "#8CCFE3", pause: "#8593A0", stop: "#4A5661", done: "#E8ECEF" };
const INK = "#171C21", TX = "#E8ECEF", MUT = "#A9B3BD", BG = "#20262D", DIM = "#94A0AB";
const LEGEND = [500, 88];   // the size of the legend
const RANK: State[] = ["you", "run", "pause", "stop", "done"];
const FONT = `font-family="system-ui, Inter, 'Segoe UI', sans-serif"`;

const shade = (h: string, k: number) => "#" + [1, 3, 5].map((i) => Math.max(0, Math.min(255, Math.round(parseInt(h.slice(i, i + 2), 16) * k))).toString(16).padStart(2, "0")).join("");
const n1 = (v: number) => String(Math.round(v * 10) / 10);
export const wide = (s: string, size: number, bold = false) => [...s].reduce((a, c) => a + (/[ilj.,'|!:;() ]/.test(c) ? 0.31 : /[mwMW@]/.test(c) ? 0.92 : /[A-Z0-9$]/.test(c) ? 0.65 : 0.57), 0) * size * (bold ? 1.06 : 1);
export const cut = (s: string, max: number) => { if (s.length <= max) return s; const t = s.slice(0, max - 1), i = t.lastIndexOf(" "); return (i > max / 2 ? t.slice(0, i) : t).replace(/[\s,;:.]+$/, "") + "…"; };
const lines = (s: string, max: number): string[] => { if (s.length <= max) return [s]; const i = s.lastIndexOf(" ", max), a = s.slice(0, i > 0 ? i : max); return [a, cut(s.slice(a.length).trim(), max)]; };   // two lines at most
export function age(s: number): string { return s < 3600 ? `${Math.max(1, Math.floor(s / 60))}m` : s < 86400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86400)}d`; }
// layers of a stack: none before the first run, then up to $10, $50, $100 and more
export const layers = (p: Proj): number => { const v = Math.round(p.cost.known); return !p.runs ? 0 : v <= 10 ? 1 : v <= 50 ? 2 : v <= 100 ? 3 : 4; };   // the same rounding as the text
const blind = (p: Proj) => p.cost.n > 0 && p.cost.unknown + p.cost.open === p.cost.n;   // no run has a known cost
export const labId = (k: Kind, l: Lab) => (/^[A-Za-z0-9._-]{1,60}$/.test(l.key) ? `${k}.${l.key}` : "");

// what stands in a cell: who runs or needs you always stands there, the rest folds into "+n" when it gets crowded
function pick(ps: Proj[], room: number): { show: Proj[]; more: Proj[] } {
  const by = [...ps].sort((a, b) => RANK.indexOf(a.state) - RANK.indexOf(b.state)), must = by.filter((p) => p.state === "you" || p.state === "run").length;
  const n = by.length <= Math.max(room, must) ? by.length : Math.max(must, room - 1), show = by.slice(0, n);
  return { show: show.sort((a, b) => layers(b) - layers(a)), more: by.slice(n) };   // the tallest stands behind
}
const need = (c: { show: Proj[]; more: Proj[] }) => { const n = c.show.length + (c.more.length ? 1 : 0); return n ? SIDE + (n - 1) * STEP + (c.show.some((p) => p.state === "run") ? 72 : 22) : 0; };

function plate(b: Block, pitch: number, length: number, solo: boolean): Plate {
  const n = STAGES[b.kind].length, cells = b.labs.map((l) => STAGES[b.kind].map((_, i) => pick([...l.items].filter((p) => p.at === i && (solo || p.state !== "stop")), solo ? 3 : 2)));
  const least = b.kind === "r" ? 50 : 64, base = Array.from({ length: n }, (_, i) => Math.max(least, ...cells.map((c) => need(c[i])))), sum = base.reduce((a, v) => a + v, 0), add = Math.max(0, length - sum) / n;
  let x = HEAD; const cols = base.map((v) => { const c = { x, w: v + add }; x += c.w; return c; }), end = x;
  const docks = b.labs.map((l) => pick([...l.done].sort((p, q) => q.reported - p.reported), solo ? 4 : 2)), dw = Math.max(74, ...docks.map((d) => need(d)));
  const lanes = b.labs.map((lab, i) => ({ lab, y: BACK + pitch * (i + 0.5), cells: cells[i].map((c, j) => ({ ...c, ...cols[j] })), dock: { ...docks[i], x: end + 16, w: dw } }));
  return { kind: b.kind, x: 0, y: 0, w: end + 16 + dw + 14, d: BACK + EDGE + pitch * b.labs.length, cols, end, lanes, pitch };
}
// two ways to put the plates: one behind the other, or the first alone and the others side by side in front of it
function arrange(bs: Block[], plan: "stack" | "pair", solo: boolean): Plate[] {
  const labs = bs.reduce((a, b) => a + b.labs.length, 0), pitch = solo ? 124 : labs <= 6 ? 106 : labs <= 8 ? 96 : 84;
  const depth = labs * pitch + bs.length * (BACK + EDGE) + (bs.length - 1) * GAP, want = solo ? 760 : Math.max(600, Math.min(900, depth - 150));
  if (plan === "pair" && bs.length === 3) {
    const small = bs.slice(1).map((b) => plate(b, pitch, 450, solo)), wide2 = small.reduce((a, p) => a + p.w, 0) + SPLIT, one = plate(bs[0], pitch, 0, solo), first = plate(bs[0], pitch, wide2 - (one.w - (one.end - HEAD)), solo);
    small[0].y = small[1].y = first.d + GAP; small[1].x = small[0].w + SPLIT;
    return [first, ...small];
  }
  let ps = bs.map((b) => plate(b, pitch, want, solo)); const run = Math.max(...ps.map((p) => p.end - HEAD)); ps = bs.map((b) => plate(b, pitch, run, solo));
  let y = 0; for (const p of ps) { p.y = y; y += p.d + GAP; }
  return ps;
}

export function iso(all: Block[], o: Opt = {}): string {
  const W = o.w || 1440, H = o.h || 700, now = o.now ?? Date.now() / 1000, solo = !!o.lab;
  const bs = all.map((b) => ({ ...b, labs: b.labs.filter((l) => !o.lab || labId(b.kind, l) === o.lab) })).filter((b) => b.labs.length);
  if (!bs.length) return "";
  // side by side fills the picture better while the plates in front are short; with many labs they would hide each other
  const plan = o.plan || (bs.length === 3 && bs.slice(1).every((b) => b.labs.length < 3) && bs.reduce((a, b) => a + b.labs.length, 0) <= 8 ? "pair" : "stack");
  const ps = arrange(bs, plan, solo), room = Math.round(W * Math.max(0.4, Math.min(1, o.free || 1)));
  const one = solo ? fitLab(ps[0], room, H, now, o) : null, { k, ox, oy } = one || beside(ps, fit(ps, W, H, solo, !!o.export), room, H, o), notes = one?.notes || new Map<string, Box>();
  return draw(ps, k, ox, oy, W, H, now, solo, o, notes);
}

const at = (k: number, ox: number, oy: number) => (x: number, y: number, z = 0): P2 => [ox + (x - y) * C * k, oy + ((x + y) * S - z * Z) * k];
const sub = (l: Lab) => { const n = l.items.filter((p) => p.state === "stop").length; return [l.busy ? "works on its ideas" : l.sub, n ? `${n} ended early` : ""].filter(Boolean).join(" · "); };
const roomy = (p: Plate, k: number) => p.pitch * S * k >= 28;
type Txt = { box: Box; s: string; x: number; y: number; size: number; anchor: "start" | "end"; fill: string; bold?: boolean; lab?: Lab; kind?: Kind };
// the nearest lane with a study at this stage (-1: finished); its cell is tied to the stage name by a line on the plate
const taken = (p: Plate, i: number) => p.lanes.reduce((a, l, j) => { const c = i < 0 ? l.dock : l.cells[i]; return c.show.length || c.more.length ? j : a; }, -1);
// every fixed text of the view: lab names left of the belts, stage names over the far edge of their own plate
function texts(ps: Plate[], P: ReturnType<typeof at>, k: number, solo: boolean): Txt[] {
  const out: Txt[] = [], put = (s: string, x: number, y: number, size: number, anchor: "start" | "end", fill: string, bold = false, more = {}) => { const w = wide(s, size, bold); out.push({ s, x, y, size, anchor, fill, bold, box: anchor === "end" ? [x - w, y - size, x, y + 4] : [x, y - size, x + w, y + 4], ...more }); };
  for (const p of ps) {
    const a = P(p.x, p.y - 16);
    put(TYPES[p.kind].name, a[0] - 12, a[1] - 2, 13, "end", MUT, true);
    STAGES[p.kind].forEach((s, i) => { const q = P(p.x + p.cols[i].x + p.cols[i].w / 2, p.y); put(s.name, q[0] + 22, q[1] - 7, 13, "start", taken(p, i) >= 0 ? "#FFFFFF" : DIM, taken(p, i) >= 0); });
    const e = P(p.x + p.lanes[0].dock.x + p.lanes[0].dock.w / 2, p.y); put(TYPES[p.kind].end, e[0] + 22, e[1] - 7, 13, "start", taken(p, -1) >= 0 ? "#FFFFFF" : DIM, true);
    for (const l of p.lanes) { const q = P(p.x, p.y + l.y), two = sub(l.lab) && (roomy(p, k) || solo); put(l.lab.name, q[0] - 14, q[1] + (two ? -2 : 5), 14.5, "end", TX, true, { lab: l.lab, kind: p.kind }); if (two) put(sub(l.lab), q[0] - 14, q[1] + 12, 12, "end", MUT); }
  }
  return out;
}
function fit(ps: Plate[], W: number, H: number, solo: boolean, head: boolean, bare = false): { k: number; ox: number; oy: number } {   // bare: no legend
  const top = head ? 40 : 22, foot: P2 = [LEGEND[0] + (head ? 24 : 48) + 14, H - LEGEND[1] - 22];   // the legend keeps the lower left corner
  for (let k = solo ? 1.9 : 1.6; k > 0.3; k -= 0.01) {
    const P = at(k, 0, 0), pts = ps.flatMap((p) => [P(p.x, p.y), P(p.x + p.w, p.y), P(p.x, p.y + p.d, -14), P(p.x + p.w, p.y + p.d, -14), P(p.x + p.w, p.y, 60)]), tx = texts(ps, P, k, solo).map((t) => t.box);
    const x0 = Math.min(...pts.map((q) => q[0]), ...tx.map((b) => b[0])), x1 = Math.max(...pts.map((q) => q[0]), ...tx.map((b) => b[2])), y0 = Math.min(...pts.map((q) => q[1]), ...tx.map((b) => b[1])), y1 = Math.max(...pts.map((q) => q[1]));
    if (x1 - x0 > W - 48 || y1 - y0 > H - top - 18) continue;
    const ox = (W - x0 - x1) / 2, oy = top + (H - top - 18 - (y1 - y0)) / 2 - y0;
    // the near edge of every plate must pass above the legend
    if (!bare && ps.some((p) => { const u = P(p.x, p.y + p.d, -14), v = P(p.x + p.w, p.y + p.d, -14), x = Math.min(foot[0], v[0] + ox); return x > u[0] + ox && u[1] + oy + (x - u[0] - ox) / 2 > foot[1]; })) continue;
    return { k, ox, oy };
  }
  return { k: 0.3, ox: W / 2, oy: H / 3 };
}

// a card covers the right side: the view moves, and shrinks only when it must, until the belt of the chosen lab stands beside it
function beside(ps: Plate[], f: { k: number; ox: number; oy: number }, room: number, H: number, o: Opt): { k: number; ox: number; oy: number } {
  const small = o.focus ? fit(ps, room, H, false, false, true) : null; if (small && small.k >= 0.42) return small;   // all of it fits beside the card
  const p = ps.find((q) => q.lanes.some((l) => labId(q.kind, l.lab) === o.focus)), l = p?.lanes.find((q) => labId(p.kind, q.lab) === o.focus); if (!p || !l) return f;
  for (let k = f.k; ; k -= 0.02) {
    const P = at(k, 0, 0), y = p.y + l.y, a = P(p.x, y)[0] - 14 - Math.max(wide(l.lab.name, 14.5, true), roomy(p, k) ? wide(sub(l.lab), 12) : 0), b = P(p.x + p.w, y)[0] + 8;
    if (b - a > room - 40 && k > 0.5) continue;
    const ox = Math.max(24 - a, Math.min(f.ox, room - 16 - b)); return { k, ox, oy: k === f.k ? f.oy : f.oy + ((f.k - k) * (p.x + p.y + p.w + p.d) * S) / 2 };
  }
}
// one lab: what is said about its studies stands in front of the plate, each text on a line down from its stack
type Note = { p: Proj; x: number; w: number; h: number };
const facts = (p: Proj, o: Opt, n: number) => [...(o.export || !n ? [] : n > 1 ? lines(p.title, 34) : [cut(p.title, 34)]), blind(p) ? "cost not known" : p.runs ? `${dollars(p.cost.known)} spent` : "no run yet"];
const seats = (c: Cell): number[] => { const n = c.show.length + (c.more.length ? 1 : 0); return Array.from({ length: n }, (_, i) => c.x + c.w / 2 + (i - (n - 1) / 2) * STEP); };
function fitLab(p: Plate, W: number, H: number, now: number, o: Opt): { k: number; ox: number; oy: number; notes: Map<string, Box> } | null {
  const l = p.lanes[0], top = o.export ? 84 : 44, legend: Box = [0, H - LEGEND[1] - 20, LEGEND[0] + 60, H];
  for (const n of o.export ? [0] : [2, 1, 0]) for (let k = 1.5; k > (n ? 0.85 : 0.55); k -= 0.02) {
    const Q = at(k, 0, 0), tx = texts([p], Q, k, true).map((t) => t.box), x0 = Math.min(Q(0, p.d)[0], ...tx.map((b) => b[0])), x1 = Math.max(Q(p.w, 0)[0], ...tx.map((b) => b[2])); if (x1 - x0 > W - 48) continue;
    const ox = (W - x0 - x1) / 2, oy = top - Math.min(...tx.map((b) => b[1])), P = at(k, ox, oy), low = P(p.w, p.d, -14), left = P(0, p.d, -14)[0];
    if (low[1] > H - 24 || (!o.focus && low[0] - legend[2] < 0 && low[1] > legend[1])) continue;
    const edge = (x: number) => low[1] - Math.abs(low[0] - x) / 2, notes = new Map<string, Box>(), set: { b: Box; x: number }[] = [];
    const all: Note[] = [...l.cells, l.dock].flatMap((c) => c.show.map((q, i) => { const m = facts(q, o, n); return { p: q, x: P(seats(c)[i], l.y)[0], w: Math.max(head(q, o, now, false).w, ...m.map((s) => wide(s, 12) + 14)), h: 23 + m.length * 16 }; })).sort((a, b) => a.x - b.x);
    const ok = all.every((a) => {
      const x = Math.max(12, a.x + 12 - a.w), r = x + a.w; let y = edge(Math.max(left, Math.min(low[0], Math.max(x, Math.min(r, low[0]))))) + 18;
      for (const s of set) if (x < s.b[2] + 8 && r > s.b[0] - 8) y = Math.max(y, s.b[3] + 8);
      const b: Box = [x, y, r, y + a.h]; if (b[3] > H - 6 || r > W - 6 || (!o.focus && hit(b, legend)) || set.some((s) => a.x > s.b[0] - 3 && a.x < s.b[2] + 3 && s.b[1] < y)) return false;
      set.push({ b, x: a.x }); notes.set(a.p.id, b); return true;
    });
    if (ok) return { k, ox, oy, notes };
  }
  return null;
}
// the first line of a tag: a mark for the state, the code, how far, how long
function head(p: Proj, o: Opt, now: number, short: boolean): { bits: string[]; mark: number; w: number } {
  const f = o.pace?.get(p.id), mark = p.state === "you" ? 9 : p.state === "run" ? 12 : 0, bits = short ? [] : [p.count, f?.since && p.state !== "done" && p.state !== "stop" ? age(now - f.since) : ""].filter(Boolean);
  return { bits, mark, w: 13 + mark + wide(p.code, 13, true) + bits.reduce((a, s) => a + 7 + wide(s, 12), 0) };
}

const hit = (a: Box, b: Box) => a[0] < b[2] + 2 && a[2] > b[0] - 2 && a[1] < b[3] + 1 && a[3] > b[1] - 1;

function draw(ps: Plate[], k: number, ox: number, oy: number, W: number, H: number, now: number, solo: boolean, o: Opt, notes: Map<string, Box>): string {
  const P = at(k, ox, oy), out: string[] = [], tags: { p: Proj; top: P2; foot: number }[] = [], spots: P2[] = [], home = new Map<string, string>(); let clip = 0;
  const d = (q: P2[]) => `M${q.map((v) => `${n1(v[0])} ${n1(v[1])}`).join("L")}`;
  const face = (q: P2[], fill: string, more = "") => `<path d="${d(q)}z" fill="${fill}"${more}/>`;
  const flat = (x0: number, y0: number, x1: number, y1: number, z: number, fill: string, more = "") => face([P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)], fill, more);
  // one light from the upper left: the top is full, the left face 74 %, the right face 50 %, and the near edges catch it
  const box = (x0: number, y0: number, x1: number, y1: number, z0: number, z1: number, c: string, rim = 1.16) =>
    face([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], shade(c, 0.74)) + face([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], shade(c, 0.5)) + flat(x0, y0, x1, y1, z1, c) +
    (rim ? `<path d="${d([P(x0, y1, z1), P(x1, y1, z1), P(x1, y0, z1)])}" fill="none" stroke="${shade(c, rim)}" stroke-width="1"/>` : "");
  const link = (href: string, data: string, say: string, body: string) => (o.export ? body : `<a href="${href}" ${data} aria-label="${esc(say)}">${body}</a>`);
  const ground = (x: number, y: number, z: number) => `<g transform="matrix(${[C * k, S * k, -C * k, S * k].map((v) => v.toFixed(4)).join(" ")} ${P(x, y, z).map(n1).join(" ")})">`;   // plan units inside

  const stack = (p: Proj, x: number, y: number, z: number): string => {
    const h = SIDE / 2, c = TOP[p.state], n = p.state === "stop" ? 0 : layers(p), high = n ? n * LAYER : 3, sh = high * 0.62 + 3; let s = face([P(x - h, y + h, z), P(x + h, y + h, z), P(x + h + sh, y + h, z), P(x + h + sh, y - h, z), P(x + h, y - h, z)], "#0D1115", ' opacity=".45"');
    if (blind(p)) s += box(x - h, y - h, x + h, y + h, z, z + 3, c) + `<path d="${d([P(x - h, y + h, z + 3), P(x - h, y + h, z + LAYER), P(x + h, y + h, z + LAYER), P(x + h, y - h, z + LAYER), P(x + h, y - h, z + 3)])}M${P(x + h, y + h, z + 3).map(n1).join(" ")}L${P(x + h, y + h, z + LAYER).map(n1).join(" ")}" fill="none" stroke="${c}" stroke-width="1" stroke-dasharray="3 2"/>`;
    else for (let i = 0; i < Math.max(1, n); i++) s += box(x - h, y - h, x + h, y + h, z + i * LAYER, z + (n ? (i + 1) * LAYER - (i < n - 1 ? 1.6 : 0) : 3), c, i === n - 1 || !n ? 1.22 : 1.06);
    const t = z + high, i = 4; if (p.state !== "stop") s += flat(x - h + i, y - h + i, x + h - i, y + h - i, t, "none", ` stroke="${shade(c, 0.84)}" stroke-width="1"`);
    const r = o.pace?.get(p.id)?.rounds || 0, m = P(x, y, t); if (r && p.state !== "done" && p.state !== "stop") s += `<text x="${n1(m[0])}" y="${n1(m[1] + 5)}" text-anchor="middle" font-size="${n1(Math.min(17, 14 * Math.max(1, k)))}" font-weight="700" fill="${INK}">${r}</text>`;
    tags.push({ p, top: P(x - h, y - h, t), foot: P(x + h, y + h, z)[1] }); spots.push(m); return s;
  };
  const cell = (pl: Plate, l: Lane, c: Cell, key: string, z: number): string => {
    const xs = seats(c).map((x) => pl.x + x), y = pl.y + l.y, h = SIDE / 2, inn = labId(pl.kind, l.lab); let s = "";
    c.show.forEach((p, i) => { home.set(p.id, inn); s += link(`/project/${esc(p.id)}`, `data-study="${esc(p.id)}" data-in="${esc(inn)}"`, `${p.code}: ${p.title}, ${say(p, o, now)}`, `<g>${stack(p, xs[i], y, z)}</g>`); });
    if (c.more.length) { const x = xs[c.show.length], m = P(x, y, z + 3), id = labId(pl.kind, l.lab); spots.push(m); const body = `<g>${box(x - h, y - h, x + h, y + h, z, z + 3, "#56636F")}<text x="${n1(m[0])}" y="${n1(m[1] + 5)}" text-anchor="middle" font-size="13" font-weight="700" fill="${TX}">+${c.more.length}</text></g>`;
      s += id ? link(`/results`, `data-more="${esc(`${id.replace(".", "/")}/${key}`)}" data-in="${esc(id)}"`, `${c.more.length} more: ${c.more.map((p) => p.code).join(", ")}`, body) : body; }
    return s;
  };

  for (const p of [...ps].sort((a, b) => a.x + a.y - b.x - b.y)) {
    const marks = STAGES[p.kind], X = (v: number) => p.x + v;
    out.push(face([P(p.x, p.y + p.d, -14), P(p.x + p.w, p.y + p.d, -14), P(p.x + p.w, p.y, -14), P(p.x + p.w + 16, p.y + 16, -14), P(p.x + p.w + 16, p.y + p.d + 16, -14), P(p.x + 16, p.y + p.d + 16, -14)], "#14191E", ' opacity=".6"'));
    out.push(box(p.x, p.y, p.x + p.w, p.y + p.d, -14, 0, "#333D47", 1.5));
    out.push(flat(p.x + 7, p.y + 7, p.x + p.w - 7, p.y + p.d - 7, 0, "none", ' stroke="#414D58" stroke-width="1"'));
    // the scale on the far edge: a tick for each stage, its name stands above
    out.push(`<path d="${p.cols.map((c) => { const q = P(X(c.x + c.w / 2), p.y); return `M${n1(q[0])} ${n1(q[1])}l18 -9`; }).join("")}${(() => { const q = P(X(p.lanes[0].dock.x + p.lanes[0].dock.w / 2), p.y); return `M${n1(q[0])} ${n1(q[1])}l18 -9`; })()}" stroke="#69747F" fill="none"/>`);
    const ties = [...p.cols.map((c, i) => ({ x: X(c.x + c.w / 2), i })), { x: X(p.lanes[0].dock.x + p.lanes[0].dock.w / 2), i: -1 }].map((t) => ({ ...t, to: taken(p, t.i) })).filter((t) => t.to >= 0), tie = (t: { x: number }, y0: number, y1: number, z: number, dim = "") => `<path d="${d([P(t.x, y0, z), P(t.x, y1, z)])}" stroke="#DDE3E8" stroke-width="1.3"${dim}/>`;
    for (const t of ties) { const q = P(t.x, p.y); out.push(tie(t, p.y, p.y + p.lanes[t.to].y, 0) + `<path d="M${n1(q[0])} ${n1(q[1])}l18 -9" stroke="#DDE3E8" stroke-width="1.3"/>`); }
    for (const [j, l] of p.lanes.entries()) {
      const y = p.y + l.y, a = y - BELT / 2, b = y + BELT / 2, x0 = X(HEAD), x1 = X(p.end);
      out.push(flat(x0 + 6, b, x1 + 6, b + 8, 0, "#0D1115", ' opacity=".4"') + box(x0, a, x1, b, 0, BH, "#4E5B67", 1.3) + flat(x0 + 3, a + 4, x1 - 3, b - 4, BH, "#262E36") + l.cells.map((c) => (c.show.length || c.more.length ? flat(X(c.x) + 3, a + 4, X(c.x + c.w) - 3, b - 4, BH, "#3A4651") : "")).join(""));
      out.push(`${ground(x0, a + 4, BH)}<path d="${Array.from({ length: Math.floor((p.end - HEAD - 6) / RUNG) }, (_, i) => `M${(i + 1) * RUNG} 0V${BELT - 8}`).join("")}" stroke="#313B45" stroke-width="1.6"/></g>`);
      l.cells.forEach((c, i) => {
        const last = i === l.cells.length - 1, m = marks[i].mark, xe = X(c.x + c.w);
        if (c.show.some((q) => q.state === "run")) { const id = `iso-${o.export ? "x" : "p"}${clip++}`, w = c.w - 6;
          out.push(`${ground(X(c.x) + 3, a + 4, BH)}<clipPath id="${id}"><rect width="${n1(w)}" height="${BELT - 8}"/></clipPath><g clip-path="url(#${id})"><rect width="${n1(w)}" height="${BELT - 8}" fill="#2C6173"/><g class="${o.export ? "" : "mvi"}"><path d="${Array.from({ length: Math.ceil(w / 24) + 2 }, (_, j) => `M${j * 24 - 24} 6l9 ${BELT / 2 - 10}l-9 ${BELT / 2 - 10}`).join("")}" fill="none" stroke="#8CCFE3" stroke-width="2.4"/></g></g></g>`); }
        if (m) out.push(box(xe - 3, a, xe + 3, b, BH, BH + 3, m === "sign" ? "#F0B65C" : "#A3B0BC", 0)); else if (!last) out.push(flat(xe - 1, a + 4, xe + 1, b - 4, BH, "#4E5B67"));
        const run = c.show.find((q) => q.count); if (run) { const [x, n] = run.count.split("/").map(Number), u0 = X(c.x) + 6, u1 = xe - 6, z = BH - 3, bar = (u: number, f: string) => `<path d="${d([P(u0, b, z - 2), P(u, b, z - 2)])}" stroke="${f}" stroke-width="${n1(3.4 * k)}"/>`; out.push(bar(u1, "#171C21") + (n > 0 && x > 0 ? bar(u0 + (u1 - u0) * Math.min(1, x / n), TOP[run.state]) : "")); }
      });
      for (const t of ties) if (t.i >= 0 && t.to >= j) out.push(tie(t, a, t.to === j ? y : b, BH, t.to === j ? "" : ' opacity=".45"'));
      l.cells.forEach((c, i) => { if (c.show.length || c.more.length) out.push(cell(p, l, c, `${i}${solo ? "-all" : ""}`, BH)); });
      out.push(flat(X(l.dock.x), y - BELT / 2, X(l.dock.x + l.dock.w), y + BELT / 2, 0, "#262E36", ' stroke="#4E5B67" stroke-width="1"'));
      for (const t of ties) if (t.i < 0 && t.to >= j) out.push(tie(t, p.y + (j ? p.lanes[j - 1].y + BELT / 2 : 0), t.to === j ? y : y + BELT / 2, 0));
      if (l.dock.show.length) out.push(cell(p, l, l.dock, "done", 0));
    }
  }

  // names, then the tags of the studies: the important ones first, and a tag moves until it covers nothing
  const names = texts(ps, P, k, solo), lit = names.filter((t) => t.fill !== DIM), fixed = o.focus ? lit : names;
  if (o.focus) for (const t of names) if (t.fill === DIM && !fixed.some((u) => hit([t.box[0], t.box[1] + 3, t.box[2], t.box[3] - 2], u.box))) fixed.push(t);   // small beside a card: an empty stage gives way to the names that count
  const used: Box[] = [...fixed.map((t) => t.box), ...spots.map((m): Box => [m[0] - 10, m[1] - 8, m[0] + 10, m[1] + 6])];
  for (const t of fixed) { const body = `<text x="${n1(t.x)}" y="${n1(t.y)}" font-size="${t.size}" fill="${t.fill}" text-anchor="${t.anchor}"${t.bold ? ' font-weight="600"' : ""}>${esc(t.s)}</text>`, id = t.lab && t.kind ? labId(t.kind, t.lab) : "";
    out.push(id && !solo ? link(`#lab-${esc(id)}`, `data-lab="${esc(id)}"`, `Zoom in: ${t.s}`, body) : body); }
  const lead: string[] = [], boxes: string[] = [], tight = k < 0.8 && !solo;   // many labs: the tag of a waiting study shows its code alone, the card has the rest
  for (const { p, top, foot } of tags.sort((a, b) => RANK.indexOf(a.p.state) - RANK.indexOf(b.p.state))) {
    const solid = p.state === "you" || p.state === "run", c = TOP[p.state === "stop" ? "pause" : p.state], { bits, mark, w: w1 } = head(p, o, now, tight && !solid), note = notes.get(p.id);
    if (!note && (top[0] < 0 || top[0] > W)) continue;   // moved out of the picture beside a card
    const more = note ? facts(p, o, Math.round((note[3] - note[1] - 23) / 16) - 1) : [], w = note ? note[2] - note[0] : w1, h = note ? Math.round(note[3] - note[1]) : 19;
    const bx = top[0] - w / 2, by = top[1] - h - 4, right = o.focus ? W * (o.free || 1) : W; let best: { b: Box; n: number } | null = note ? { b: note, n: 0 } : null;
    if (!note) for (const up of [0, 6, 12, 18, 24, -8, by - foot - 5, by - foot - 14, 30, 38, 48, 60]) { for (const dx of [0, -10, 10, -20, 20, -32, 32, -46, 46, 60, -60, 76, -76, 96]) { const b: Box = [bx + dx, by - up, bx + dx + w, by - up + h], n = used.reduce((a, u, i) => a + (hit(b, u) ? (i < fixed.length ? 6 : 1) : 0), 0) + (b[0] < 4 || (top[0] < right && b[2] > right - 4) || b[1] < 26 || b[3] > H - 4 ? 60 : 0); if (!best || n < best.n) best = { b, n }; if (!n) break; } if (!best!.n) break; }
    if (best!.n && !solid) continue;   // no free place: the name comes with the pointer or the focus, and stands in the link
    const [x, y] = best!.b, lx = Math.max(x + 6, Math.min(x + w - 6, top[0])); used.push(best!.b); const ink = solid ? INK : TX;
    const low = y > top[1]; if (low ? y > foot + 3 : y + h < top[1] - 5) lead.push(`<path d="M${n1(lx)} ${n1(low ? y : y + h)}L${n1(top[0])} ${n1(low ? foot : top[1])}" stroke="${c}" stroke-width="1"/>`);
    boxes.push(`${o.export ? "" : `<a class="tag" href="/project/${esc(p.id)}" data-study="${esc(p.id)}" data-in="${esc(home.get(p.id) || "")}" tabindex="-1" aria-hidden="true">`}<g><rect x="${n1(x)}" y="${n1(y)}" width="${n1(w)}" height="${h}" rx="2" fill="${solid && !note ? c : INK}"${note ? ` stroke="${c}"` : solid ? "" : ' fill-opacity=".88"'}/>${note && solid ? `<rect x="${n1(x)}" y="${n1(y)}" width="${n1(w)}" height="20" rx="2" fill="${c}"/>` : ""}${
      p.state === "run" ? `<path d="M${n1(x + 7)} ${n1(y + 5)}l8 4.5-8 4.5z" fill="${INK}"/>` : p.state === "you" ? `<text x="${n1(x + 7)}" y="${n1(y + 14)}" font-size="13" font-weight="800" fill="${INK}">!</text>` : ""}<text x="${n1(x + 7 + mark)}" y="${n1(y + 14)}" font-size="13" font-weight="700" fill="${ink}">${esc(p.code)}${bits.map((s) => `<tspan dx="7" font-size="12" font-weight="400"${solid ? "" : ` fill="${MUT}"`}>${esc(s)}</tspan>`).join("")}</text>${
      more.map((s, i) => `<text x="${n1(x + 7)}" y="${n1(y + 34 + i * 16)}" font-size="12" fill="${i === more.length - 1 ? MUT : TX}">${esc(s)}</text>`).join("")}</g>${o.export ? "" : "</a>"}`);
  }
  out.push(...lead, ...boxes);
  return `<svg class="iso" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" ${o.export ? `width="${W * 1.5}" height="${H * 1.5}"` : 'width="100%"'} ${FONT} role="group" aria-label="Every study as a stack on the belt of its lab. Height is the money spent."${o.export ? "" : ""}>${o.export ? `<rect width="${W}" height="${H}" fill="${BG}"/>` : ""}${out.join("")}${o.focus ? "" : legend(ps, H, o)}${o.export ? title(ps, now) : ""}</svg>`;
}

function title(ps: Plate[], now: number): string {   // the heading of a picture to keep
  const labs = ps.flatMap((p) => p.lanes.map((l) => l.lab)), open = labs.flatMap((l) => l.items.filter((p) => p.state !== "stop")), n = (s: State) => open.filter((p) => p.state === s).length;
  return `<text x="24" y="44" font-size="22" font-weight="700" fill="${TX}">Vegapunk</text><text x="24" y="66" font-size="13" fill="${MUT}">${esc(`${longDay(now)} ${new Date(now * 1000).getFullYear()}. ${plural(labs.length, "lab")}, ${plural(open.length, "open study", "open studies")}: ${n("run")} running, ${n("you")} waiting for the owner.`)}</text>`;
}

export const WORD: Record<State, string> = { you: "needs you", run: "running", pause: "waiting", stop: "ended early", done: "finished" };
function say(p: Proj, o: Opt, now: number): string {
  const f = o.pace?.get(p.id); return `${WORD[p.state]}${f?.since && p.state !== "done" ? ` for ${age(now - f.since)}` : ""}${f?.rounds ? `, sent back ${f.rounds} times at this stage` : ""}, ${blind(p) ? "cost not known" : `${dollars(p.cost.known)} spent`}`;
}

function legend(ps: Plate[], H: number, o: Opt): string {   // one block: the height, the colours, the signs
  const all = ps.flatMap((p) => p.lanes.flatMap((l) => [...l.cells, l.dock].flatMap((c) => [...c.show, ...c.more]))), open = all.filter((p) => p.state !== "done" && p.state !== "stop"), has = new Set(all.map((p) => p.state));
  const x = o.export ? 24 : 48, y = H - LEGEND[1] - 12, t = (s: string, a: number, b: number, fill = MUT, bold = false) => `<text x="${n1(a)}" y="${n1(b)}" font-size="12" fill="${fill}"${bold ? ' font-weight="600"' : ""}>${esc(s)}</text>`;
  const pile = (cx: number, base: number, n: number) => Array.from({ length: n }, (_, i) => { const b = base - i * 6; return `<path d="M${cx - 14} ${b - 7}l14 7v-5l-14-7z" fill="${shade(TOP.pause, 0.74)}"/><path d="M${cx} ${b}l14-7v-5l-14 7z" fill="${shade(TOP.pause, 0.5)}"/><path d="M${cx - 14} ${b - 12}l14 7 14-7-14-7z" fill="${TOP.pause}"/>`; }).join("");
  let s = t("Height: money spent", x, y + 10, TX, true); ["to $10", "to $50", "to $100", "more"].forEach((w, i) => { s += pile(x + 14 + i * 50, y + 66, i + 1) + t(w, x + i * 50, y + 84); });
  RANK.filter((k) => has.has(k)).forEach((k, i) => { s += `<rect x="${x + 222}" y="${y + i * 18.5}" width="11" height="11" rx="1" fill="${TOP[k]}"/>` + t(WORD[k], x + 240, y + 10 + i * 18.5); });
  const bar = (c: string) => (yy: number) => `<rect x="${x + 336}" y="${n1(yy - 11)}" width="4" height="13" fill="${c}"/>`, sign = (m: string) => ps.some((p) => STAGES[p.kind].some((q) => q.mark === m)), rows: [(yy: number) => string, string][] = [];
  if (open.some((p) => o.pace?.get(p.id)?.rounds)) rows.push([(yy) => `<path d="M${x + 324} ${n1(yy - 4)}l14-7 14 7-14 7z" fill="${TOP.pause}"/><text x="${x + 338}" y="${n1(yy)}" text-anchor="middle" font-size="12" font-weight="700" fill="${INK}">3</text>`, "times sent back here"]);
  if (open.some((p) => o.pace?.get(p.id)?.since)) rows.push([(yy) => `<text x="${x + 338}" y="${n1(yy)}" text-anchor="middle" font-size="12" fill="${TX}">3d</text>`, "waits or runs since"]);
  if (sign("ok")) rows.push([bar("#A3B0BC"), "AI reviewers must accept"]); if (sign("sign")) rows.push([bar("#F0B65C"), "you sign"]);
  if (open.some(blind)) rows.push([(yy) => `<path d="M${x + 326} ${n1(yy - 4)}h24" stroke="${TOP.pause}" stroke-dasharray="3 2"/>`, "cost not known"]);
  rows.forEach(([f, w], i) => { s += f(y + 10 + i * 18.5) + t(w, x + 360, y + 10 + i * 18.5); });
  return `<g>${s}</g>`;
}

// ---------- the page around the view ----------
export function isoBox(svg: string): string {
  return `<section id="iso" aria-label="Isometric view" hidden><div class="isobar"><span class="isopath"><button type="button" class="ln" data-iso="back" hidden>All labs</button><b data-iso-lab></b><span class="mut" data-iso-hint>Click a study for its card, a lab name to zoom in.</span></span><span class="isoexp"><span class="mut">Export picture</span><button type="button" class="ln" data-iso="png">PNG</button><button type="button" class="ln" data-iso="svg">SVG</button></span></div>
    <div data-frag="/frag/iso" data-iso-view>${svg}</div><aside data-iso-card aria-label="The chosen study" tabindex="-1" hidden><button type="button" class="x" data-iso="close" aria-label="Close">×</button><div data-iso-body></div></aside></section><script src="/static/iso.js" defer></script>`;
}
const cost = (p: Proj) => (blind(p) ? "not known" : dollars(p.cost.known) + (p.cost.unknown ? ` (${plural(p.cost.unknown, "run")} without a known cost)` : ""));
// the card of one study: what it is about, where it stands, the way it came, the decision, the door to the whole study
export function studyCard(p: Proj, lab: string, b: Brief, questions: string): string {
  const facts = [blind(p) ? "cost not known" : `${cost(p)} spent`, plural(p.runs, "run")], url = `/project/${esc(p.id)}`;
  return `<p class="lb"><i class="st-${p.state}"></i>${esc(lab)} · ${esc(p.code)} · ${WORD[p.state]}</p><h3${b.title.length > 90 ? ' class="long"' : ""}>${esc(b.title)}</h3>${b.ask ? `<p>${esc(b.ask)}</p>` : ""}${b.about ? `${b.about.h ? `<h4>${esc(b.about.h)}</h4>` : ""}<p>${esc(b.about.t)}</p>` : ""}${b.answer ? `<h4>What came out</h4><p>${esc(b.answer)}</p>` : ""}
    <h4>Where it stands</h4><p>${esc(b.stage)}. ${b.doing}</p>${line(b.steps)}${b.moved ? `<p class="mut s">${esc(b.moved)}</p>` : ""}<p class="isof">${facts.map((x) => `<span>${esc(x)}</span>`).join("")}</p>
    ${questions ? `<h4>Your decision</h4>${questions}` : ""}<p class="door"><a class="btn" href="${url}">Open the full study</a><span><a href="${url}#about">About</a><a href="${url}#progress">Progress</a><a href="${url}#context">Context</a></span></p>`;
}
export function cell(bs: Block[], kind: string, lab: string, at: string): string | null {
  const l = bs.find((b) => b.kind === kind)?.labs.find((x) => x.key === lab); if (!l) return null;
  const k = kind as Kind, i = parseInt(at), all = at.endsWith("-all");   // -all: with the ones that ended early, as the zoom shows them
  const ps = at === "done" ? [...l.done].sort((a, b) => b.reported - a.reported) : l.items.filter((p) => p.at === i && (all || p.state !== "stop")).sort((a, b) => RANK.indexOf(a.state) - RANK.indexOf(b.state));
  return `<p class="lb">${esc(l.name)} · ${esc(at === "done" ? TYPES[k].end : STAGES[k][i]?.name || "")}</p><ul class="plain">${ps.map((p) => `<li><a href="/project/${esc(p.id)}" data-study="${esc(p.id)}" data-in="${esc(labId(k, l))}"><i class="st-${p.state}"></i>${esc(p.code)}: ${esc(p.title)}</a> <span class="mut">${WORD[p.state]}, ${esc(cost(p))}</span></li>`).join("") || "<li>Nothing here now.</li>"}</ul>`;
}
