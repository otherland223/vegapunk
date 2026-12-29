// The house, cut open. Top: the room of the owner with the desk. Below: a storey for each lab, a room for each stage, studies from left to
// right. Cellar: what all labs share. README.md has the idea and how the house grows.
import { tone, headline, money, n, plural, span, text, wide, wrap, type Draw, type Lab, type Mark, type Size, type State, type Study } from "../kit.ts";
import { BH, box, even, key, keyW, boxW, chair, cls, label, lever, live, path, poly, rect, short, team, wheel, works, type Label } from "./parts.ts";
import { phone } from "./phone.ts";
import { SIGN } from "./signs.ts";

type R = [number, number, number, number];
type Col = { items: Study[]; level: number; w: number; label: Label | null };
type Floor = { lab: Lab; h: number; words?: number; rows: number; name: string[]; busy: boolean; y: number; cells: Col[][] };
type Band = { floors: Floor[]; names: string[]; min: number[]; xs: number[] };
const LANE = 4.5, BAND = 20, SLAB = 4, LINE = 13.5;

const rowsOf = (h: number) => Math.max(1, Math.floor((h - 5) / (BH + 3)));
const roomOf = (h: number) => Math.floor((h - 12) / LINE);
const boxOf = (x: Study, dense: boolean) => (dense ? boxW(x, 26, 4) : boxW(x));
// The columns of one room: who waits or runs is always on top of its column, the others stand below or in columns of their own.
function columns(xs: Study[], rows: number, level: (x: Study) => number, h: number, dense: boolean): Col[] {
 
  const said = xs.filter((x) => level(x) && label(x, level(x), roomOf(h))), rest = xs.filter((x) => !said.includes(x)), top = rest.filter(live), low = rest.filter((x) => !live(x)), k = Math.max(top.length, Math.ceil(rest.length / rows)), cols: Col[] = [];
  for (let i = 0; i < k; i++) { const t = top[i - (k - top.length)], items = low.splice(0, rows - (t ? 1 : 0)); if (t) items.push(t); if (items.length) cols.push({ items, level: 0, label: null, w: Math.max(...items.map((x) => boxOf(x, dense))) }); }
  for (const x of said) { const l = label(x, level(x), roomOf(h))!; cols.push({ items: [x], level: level(x), label: l, w: boxOf(x, dense) + 6 + l.w }); }
  const at = (c: Col) => Math.min(...c.items.map((x) => xs.indexOf(x))); return cols.sort((a, b) => at(a) - at(b));
}
const gapOf = (dense: boolean) => (dense ? 5 : 7), width = (cs: Col[], dense: boolean) => cs.reduce((a, c) => a + c.w + gapOf(dense), gapOf(dense) + 2);

type Plan = { bands: Band[]; cards: number; base: number; roomH: number; dense: boolean; level: Map<string, number>; H: number };
type Card = { x: Study; topic: string[]; ask: string[] };
// what stands on a plate, and whether all of it fits on every plate; if not, the time stands above the plate
const said = (s: State, x: Study) => `${x.question?.kind === "fault" ? "fault, " : ""}${x.state === "run" ? "runs" : ""}${x.since ? `${x.state === "run" ? " " : ""}${span(s.now - x.since)}` : ""}`;
const plateW = (s: State, x: Study) => wide(x.code, 13, 700) + 26 + wide(said(s, x), 13);
const tight = (s: State, desk: Study[], cw: number) => desk.some((x) => plateW(s, x) > cw - 6);
const cardsOf = (s: State, xs: Study[], w: number, mode: number, most: number): Card[] => xs.map((x) => { const topic = mode && w > 84 ? wrap(x.short, w - 8, 14, 700) : [], ask = mode > 1 && w > 110 ? even(x.question?.text || "", w - 8, 13, 500) : []; return { x, topic, ask: ask.length <= most ? ask : [] }; });

function plan(s: State, W: number, H: number, B0: number, B1: number, desk: Study[], cw: number): Plan | null {
  const inner = B1 - B0, groups: Band[] = [];
  for (const lab of s.labs) { const names = lab.stages.map((g) => g.name), g = groups.find((b) => b.names.join("|") === names.join("|")), f: Floor = { lab, h: 0, rows: 1, name: wrap(lab.name, B0 - 16, 13, 700), busy: lab.studies.some(live), y: 0, cells: [] }; if (g) g.floors.push(f); else groups.push({ floors: [f], names, min: [], xs: [] }); }
  const floors = groups.flatMap((b) => b.floors), rank = (x: Study) => ["wait", "run", "rest", "done", "ended"].indexOf(x.state), all = floors.flatMap((f) => f.lab.studies.map((x) => ({ x, f }))).sort((a, b) => rank(a.x) - rank(b.x));
  const widths = (b: Band, level: Map<string, number>) => b.names.map((t, i) => Math.max(b.min[i], ...b.floors.map((f) => width(columns(f.lab.studies.filter((x) => x.stage === i), f.rows, (x) => level.get(x.id) || 0, f.words ?? f.h, dense), dense)))), sum = (xs: number[]) => xs.reduce((a, q) => a + q, 0);
  const must = (b: Band, i: number) => b.floors.some((f) => f.lab.studies.some((x) => x.stage === i && live(x)));
  let dense = false;
  // names: with air, close, and at last only where a study waits or runs
  const mins = [12, 8, 0].map((pad) => groups.map((b) => b.names.map((t, i) => (pad || must(b, i) ? wide(t, 12) + (pad || 8) : Math.min(30, wide(t, 12) + 8)))));
  const most = Math.max(0, ...desk.map((x) => (x.question ? wrap(x.question.text, cw - 8, 13).length : 0)));
  // from rich to plain: words in the owner's room, a high or a low cellar, high or low storeys
  const ways = [[2, 62, 84, 40], [2, 62, 70, 34], [2, 34, 70, 34], [1, 34, 66, 32], [0, 34, 58, 30], [0, 34, 28, 27]], tries: [number[], number[][]][] = [...ways.slice(0, 4).flatMap((q) => mins.slice(0, 2).map((m): [number[], number[][]] => [q, m])), ...ways.slice(4).flatMap((q) => mins.map((m): [number[], number[][]] => [q, m])), [[0, 0, 27, 27], mins[2]], [[0, 0, 27, 27, 1], mins[2]]];
  for (const [[cards, base, busyH, quietH, thick], min] of tries) { dense = !!thick; groups.forEach((b, i) => (b.min = [...min[i]])); const near = quietH < 32 ? 13 : 14;
    const cs = cardsOf(s, desk, cw, cards, 5), tall = Math.max(0, ...cs.map((c) => c.topic.length * 17 + (c.ask.length ? c.ask.length * 16 + 4 : 0))); if (cards > 1 && most && !cs.some((c) => c.ask.length)) continue;
    const lanes = Math.min(desk.length, 7), roomH = (tight(s, desk, cw) ? 62 : 52) + tall + 24 + 12 + lanes * LANE, fixed = 15 + roomH + groups.length * BAND + floors.length * SLAB + SLAB + (base ? base + SLAB : 0);
    const nameH = (f: Floor, sub: boolean) => f.name.length * near + (sub ? (team(f.lab) ? 28 : 14) : 0) + (near < 14 ? 1 : 3);
    for (const f of floors) { f.words = undefined; f.h = Math.max(f.busy ? busyH : quietH, nameH(f, base > 34)); f.rows = rowsOf(f.h); }
    let left = H - fixed - sum(floors.map((f) => f.h)); if (left < 0) continue; const level = new Map<string, number>(); let ok = true;
    // too many in a room: pile them, in the storey where that helps most
    const pile = (b: Band): boolean => { for (let k = 0; k < 40 && sum(widths(b, level)) > inner; k++) {
      const before = sum(widths(b, level)), gain = b.floors.flatMap((f) => [1, 2].map((more) => { const h = f.h, r = f.rows; f.rows = r + more; f.h = Math.max(h, f.rows * (BH + 3) + 5); const q = { f, h: f.h, rows: f.rows, cost: f.h - h, g: before - sum(widths(b, level)) }; f.h = h; f.rows = r; return q; })).filter((q) => q.cost <= left && q.rows < 7 && q.g > 0).sort((p, q) => p.cost / p.g - q.cost / q.g)[0];
      if (!gain) return false; left -= gain.cost; gain.f.rows = gain.rows; gain.f.h = gain.h; } return sum(widths(b, level)) <= inner; };
    for (const b of groups) ok = ok && pile(b);
    if (!ok) continue;
    // words beside the boxes, as long as the widths hold: first those of a study that waits or runs
    const say = (x: Study, f: Floor, want: number, push: boolean) => { const b = groups.find((g) => g.floors.includes(f))!, old = level.get(x.id) || 0, was = b.floors.map((q) => [q.h, q.rows]), l0 = left; if (old >= want || !label(x, want, roomOf(f.h))) return; level.set(x.id, want);
      if (sum(widths(b, level)) <= inner || (push && pile(b))) return; level.set(x.id, old); left = l0; b.floors.forEach((q, i) => ([q.h, q.rows] = was[i])); };
    for (const q of all) if (live(q.x)) say(q.x, q.f, 1, true);
    for (const b of groups) b.names.forEach((t, i) => { const old = b.min[i]; b.min[i] = Math.max(old, wide(t, 12) + 8); if (sum(widths(b, level)) > inner) b.min[i] = old; });
    for (const q of all) if (live(q.x)) say(q.x, q.f, 2, true); for (const want of [1, 2]) for (const q of all) if (!live(q.x)) say(q.x, q.f, want, false);
    for (const f of floors) f.words = f.h;
    // what is left of the height goes to the storeys at work, then to the others, then to the owner's room
    for (const [q, cap] of [[true, 112], [false, 52]] as const) { const fs = floors.filter((f) => f.busy === q && f.h < cap); if (fs.length) { const add = left / fs.length; for (const f of fs) { const a = Math.min(add, cap - f.h); f.h += a; left -= a; } } }
    for (const f of floors) f.rows = Math.max(f.rows, Math.min(rowsOf(f.h), f.rows + 1));
    // a higher storey has room for more words beside a box, but only if the rooms stay wide enough for their names
    for (const b of groups) for (const f of b.floors) { const old = f.words; f.words = f.h; if (sum(widths(b, level)) > inner) f.words = old; }
    const more = Math.min(left, floors.length ? 18 : 30);
    for (const b of groups) { const w = widths(b, level), free = (inner - sum(w)) / w.length; let x = B0; b.xs = [x, ...w.map((q) => (x += q + free))]; for (const f of b.floors) f.cells = b.names.map((_, i) => columns(f.lab.studies.filter((q) => q.stage === i), f.rows, (q) => level.get(q.id) || 0, f.words ?? f.h, dense)); }
    return { bands: groups, cards, base, roomH: roomH + more, dense, level, H: H - left + more };
  }
  return null;
}

function house(s: State, size: Size, W: number, H: number): { h: number; svg: string; marks: Mark[] } | null {
  const mid = W < 900, B0 = mid ? 102 : W > 1400 ? 150 : 112, out = Math.ceil(s.outside.length / 8), ow = Math.max(0, ...s.outside.map((x) => boxW(x))), B1 = W - (out ? Math.max(56, 8 + out * (ow + 4)) : 6), all = s.labs.flatMap((l) => l.studies), by = new Map(all.map((x) => [x.id, x])), head = headline(s);
  const desk = [...s.waiting, ...s.running].map((id) => by.get(id)!).filter(Boolean), V0 = 26, V1 = W - 92, cw = Math.min((V1 - V0) / Math.max(1, desk.length), W > 1400 ? 290 : 235), p = cw < 40 ? null : plan(s, W, H, B0, B1, desk, cw); if (!p) return null;
  const marks: Mark[] = [], RT = 15, RB = RT + p.roomH, TAB = RB - 12 - Math.min(desk.length, 7) * LANE - 24, vx = W / 2, vy = RT + p.roomH * 0.4, P = (x: number, y: number): [number, number] => [vx + (x - vx) * 0.955, vy + (y - vy) * 0.966];
  let bg = "", cut = "", words = "", wires = "", things = ""; const block: R[] = [], names: { i: number; s: string; x: number; w: number; y: number; l: number; r: number }[] = [], at = new Map<string, { x: number; y: number; ceil: number }>();
  // storeys
  let y = RB; p.bands.forEach((b, bi) => {
    if (bi) cut += rect(B0 - 4, y, B1 - B0 + 8, SLAB, "cut"); y += bi ? SLAB : 0; const by0 = y; bg += rect(B0, by0, B1 - B0, BAND, "band");
    b.names.forEach((t, i) => { const x = b.xs[i], w = b.xs[i + 1] - x, z = wide(t, 12); if (z + 7.5 <= w) { const tx = x + Math.min(6, (w - z) / 2 + 1); names.push({ i, s: t, x: tx, w: z, y: by0, l: x + 5, r: x + w - 4 }); } if (i) cut += rect(x - 0.5, by0 + 3, 1, BAND - 3, "cut"); }); y += BAND;
    b.floors.forEach((f, fi) => {
      if (fi) { cut += rect(B0 - 4, y, B1 - B0 + 8, SLAB, "cut"); y += SLAB; } f.y = y; const lit = f.busy || f.lab.busy, y1 = y + f.h;
      b.names.forEach((_, i) => {
        const x = b.xs[i], x1 = b.xs[i + 1], c = [[x, y], [x1, y], [x1, y1], [x, y1]], q = c.map((v) => P(v[0], v[1])), l = Math.max(q[0][0], x), r = Math.min(q[1][0], x1), fy = Math.min(q[2][1], y1), cx = (v: number[]) => [Math.max(x, Math.min(x1, v[0])), Math.min(y1, v[1])];
        bg += rect(x, y, x1 - x, f.h, lit ? "lit" : "idle") + poly([c[3], c[2], cx(q[2]), cx(q[3])], lit ? "floor" : "ifloor"); if (l > x + 0.3) bg += poly([[x, y], [l, y], [l, fy], [x, y1]], lit ? "side" : "iside"); if (r < x1 - 0.3) bg += poly([[x1, y], [r, y], [r, fy], [x1, y1]], lit ? "side" : "iside");
        const k = Math.min((r - l - 6) / 58, (fy - y - 9) / 42, 1.15), sign = SIGN[f.lab.stages[i].sign]; if (lit && !f.cells[i].length && sign && k > 0.45) bg += `<g transform="translate(${n((l + r) / 2)} ${n(fy)}) scale(${k.toFixed(2)})">${sign}</g>`;
        if (i) cut += rect(x - 1.25, y, 2.5, f.h * 0.36, "cut");
        let cxx = (x + x1 - width(f.cells[i], p.dense)) / 2 + gapOf(p.dense); for (const col of f.cells[i]) { let base = y1 - 3;
          for (const st of col.items) { const w = boxOf(st, p.dense), rise = col.label && live(st) ? f.h - BH - 16 : col.label && st.state === "rest" ? f.h - BH - 24 : 0, sum = st.rounds.reduce((a, q) => a + q, 0), spring = rise > 6 && sum ? Math.min(rise, 5 + Math.sqrt(sum) * 4.6) : 0, left = cxx + (col.label ? 0 : (col.w - w) / 2), d = box(st, left, base, w, spring, col.label);
            const m: Mark = { id: st.id, what: "study", x: left - (p.dense ? 2 : 3), y: d.lt - 3, w: (col.label ? col.w : w) + (p.dense ? 4 : 6), h: base - d.lt + 5 }; if (!col.label && col.items.length > 1) { m.x += 2; m.w -= 4; m.y += 2; m.h -= 4; } marks.push(m); things += `<g data-for="${st.id}" class="${cls(st)}">${d.svg}</g>`; block.push([m.x, m.y, m.x + m.w, m.y + m.h]); at.set(st.id, { x: left + w / 2, y: d.top, ceil: f.y }); base = d.top - 3; }
          cxx += col.w + gapOf(p.dense); } });
      const k = (q: string) => f.lab.studies.filter((x) => x.state === q).length, last = f.lab.stages[f.lab.stages.length - 1]?.name.toLowerCase() || "", now = [k("wait") ? `${k("wait")} ${k("wait") === 1 ? "waits" : "wait"}` : "", k("run") ? `${k("run")} working` : ""].filter(Boolean).join(", ") || (f.lab.busy ? "Seeks ideas" : k("done") ? `${k("done")} ${last}` : "Idle"), subs = [team(f.lab), now].filter((t) => t && wide(t, 12) <= B0 - 8), fit = subs.slice(0, Math.max(0, Math.floor((f.h - 2 - f.name.length * 14) / 14)));
      const near = f.h < f.name.length * 14 + 3 ? 13 : 14, ty = y + Math.max(near < 14 ? 10 : 11, Math.min(18, (f.h - f.name.length * 14 - fit.length * 14) / 2 + 11)); words += rect(0, ty - 12, B0 - 8, f.name.length * near + 3, `sign ${tone(s.labs, f.lab.name)}`); f.name.forEach((t, i) => (words += text(5, ty + i * near, t, { size: 13, weight: 700, cls: "onl" }))); fit.forEach((t, i) => (words += text(0, ty + (f.name.length + i) * 14 + 1, t, { size: 12, cls: "grey" }))); y = y1; });
  });
  if (!s.labs.length) { bg += rect(B0, y, B1 - B0, 64, "idle"); words += text(B0 + 16, y + 37, "No lab has moved in yet", { size: 14, weight: 600 }); y += 64; }
  cut += rect(B0 - 4, RB, 4, y - RB, "cut") + rect(B1, RB, 4, y - RB, "cut") + rect(0, y, W, 3, "cut") + rect(B0 - 4, y, B1 - B0 + 8, SLAB, "cut");
  // outside
  s.outside.forEach((x, i) => { const left = B1 + 8 + Math.floor(i / 8) * (ow + 4), base = y - 1 - (i % 8) * (BH + 4), d = box(x, left, base, boxW(x), 0, null); marks.push({ id: x.id, what: "study", x: left - 2, y: d.top - 2, w: boxW(x) + 4, h: BH + 4 }); things += `<g data-for="${x.id}" class="${cls(x)}">${d.svg}</g>`; }); if (out) words += text(B1 + 7, y - Math.min(8, s.outside.length) * (BH + 4) - 6, "Outside", { size: 12, cls: "grey" });
  y += SLAB;
  if (p.base) { cellar(s, B0, y, B1 - B0, p.base).forEach((c) => { bg += c.bg; words += c.svg; }); words += text(0, y + 17, "Shared by all", { size: 13, weight: 700 }); cut += rect(B0 - 4, y, 4, p.base, "cut") + rect(B1, y, 4, p.base, "cut") + rect(B0 - 10, y + p.base, B1 - B0 + 20, SLAB, "cut"); y += p.base + SLAB; }
  // the owner's room
  const teeth = Math.round(W / 58), tw = W / teeth, rc = [[4, RT + 4], [W - 4, RT + 4], [W - 4, RB], [4, RB]], rb = rc.map((q) => P(q[0], q[1])); let own = "";
  for (let i = 0; i < teeth; i++) own += path(`M${n(i * tw + 1)} ${RT + 1}L${n(i * tw + tw - 1.5)} 3V${RT + 1}z`, "roof");
  own += rect(0, RT, W, RB - RT + SLAB, "cut") + rect(4, RT + 4, W - 8, RB - RT - 4, "lit") + poly([rc[0], rb[0], rb[3], rc[3]], "side") + poly([rc[1], rb[1], rb[2], rc[2]], "side") + poly([rc[3], rc[2], rb[2], rb[3]], "floor");
  own += text(V0, RT + 27, `${head.waits}. ${head.runs}.`, { size: 17, weight: 700 }); const DR = V1 + 4, hw = wide(`${head.waits}. ${head.runs}.`, 17, 700), kw = keyW(s); if (V0 + hw + 30 + kw < W - 74) own += key(s, W - 74 - kw, RT + 26);
  own += poly([[14, TAB], [DR, TAB], [DR - 12, TAB - 5], [26, TAB - 5]], "floor") + rect(14, TAB, DR - 14, 24, "side") + rect(14, TAB, DR - 14, 2, "cut") + rect(17, TAB + 24, 3.5, RB - TAB - 24, "cut") + rect(DR - 7, TAB + 24, 3.5, RB - TAB - 24, "cut");
  own += chair(W - 48, RB - 3, 0.7) + lever(W - 40, RT + 14, s.stopped) + (s.stopped ? text(W - 44, RT + 64, "Stopped", { size: 12, weight: 700, anchor: "middle" }) : "");
  // plates on the desk, in the order of the questions; with many they follow the rooms below, so that few lines cross
  const plates = cw < 150 ? [...desk].sort((a, b) => at.get(a.id)!.x - at.get(b.id)!.x) : desk, cards = cardsOf(s, plates, cw, p.cards, 5), tall = Math.max(0, ...cards.map((c) => c.topic.length * 17 + (c.ask.length ? c.ask.length * 16 + 4 : 0))), small = tight(s, desk, cw), used: number[] = [], runs: { x: Study; ex: number; r: number; lane: number }[] = [];
  plates.forEach((x, i) => { const l = V0 + i * cw, c = cards[i], since = x.since ? short(s.now - x.since) : "", long = said(s, x), wc = wide(x.code, 13, 700); let t = "", pw = plateW(s, x), ty = TAB - (small ? 26 : 12) - tall + 11;
    if (!small) t += text(l + 10, TAB + 16.5, x.code, { weight: 700, cls: "on" }) + text(l + 16 + wc, TAB + 16.5, long, { cls: "on" }); else { pw = Math.min(cw - 4, 58); t += text(l + pw / 2, TAB + 16.5, x.code, { size: 12, weight: 700, anchor: "middle", cls: "on" }) + (since && wide(since, 12) <= cw - 2 ? text(l + pw / 2, TAB - 10, since, { size: 12, anchor: "middle" }) : ""); }
    c.topic.forEach((q) => { t += text(l, ty, q, { size: 14, weight: 700 }); ty += 17; }); ty += 2; c.ask.forEach((q) => { t += text(l, ty, q, { size: 13 }); ty += 16; });
    const y0 = c.topic.length || c.ask.length ? TAB - (small ? 26 : 12) - tall - 5 : small ? TAB - 22 : TAB - 1; marks.push({ id: x.id, what: x.state === "wait" ? "question" : "study", x: l - (small ? 2 : 4), y: y0, w: Math.max(pw, c.topic.length || c.ask.length ? cw - 10 : 0)+ (small ? 3 : 7), h: TAB + 25 - y0 });
    things += `<g data-for="${x.id}" class="${cls(x)}">${rect(l, TAB, pw, 24, "box")}${t}</g>`; runs.push({ x, ex: l + Math.min(14, pw / 2), r: 0, lane: 0 }); });
  // where each line goes up: near its study, through no box and no word, not beside another line
  // a name may step aside in its room, but no line runs through one
  const past = (b: (typeof names)[number]) => runs.filter((q) => q.r && at.get(q.x.id)!.ceil > b.y).map((q) => q.r);
  const beside = (b: (typeof names)[number], xs: number[]): number | null => { let best: number | null = null; for (const x of [b.x, b.l, b.r - b.w, ...xs.flatMap((v) => [v + 4, v - 4 - b.w])]) if (x >= b.l - 0.01 && x + b.w <= b.r + 0.01 && xs.every((v) => v <= x - 3.5 || v >= x + b.w + 3.5) && (best === null || Math.abs(x - b.x) < Math.abs(best - b.x))) best = x; return best; };
  const byLow = [...runs].sort((a, b) => at.get(b.x.id)!.ceil - at.get(a.x.id)!.ceil);
  for (const q of byLow) { const a = at.get(q.x.id)!; let best = 1e9, go = 0; const by = names.filter((b) => b.y < a.ceil).map((b) => { const xs = past(b); return { b, xs, ok: beside(b, xs) !== null }; }); for (let x = B0 + 7; x < B1 - 6; x++) { const d = Math.abs(x - a.x) + 0.15 * Math.abs(x - q.ex) + block.filter((b) => x > b[0] - 3 && x < b[2] + 3 && b[3] <= a.ceil + 1).length * 400 + by.reduce((c, { b, xs, ok }) => c + (x < b.l - 5 || x > b.r + 4 ? 0 : x < b.x - 3 || x > b.x + b.w + 3 ? (xs.length && ok && beside(b, [...xs, x]) === null ? 9000 : 0) : beside(b, [...xs, x]) === null ? 9000 : 40), 0) + used.filter((u) => Math.abs(u - x) < 7).length * 900 + runs.filter((o) => o !== q && Math.abs(o.ex - x) < 5).length * 60; if (d < best) { best = d; go = x; } } q.r = go; used.push(q.r); }
  const lanes = Math.min(desk.length, 7), lo = (q: (typeof runs)[number]) => Math.min(q.ex, q.r) - 6, hi = (q: (typeof runs)[number]) => Math.max(q.ex, q.r) + 6, order = [...runs].sort((a, b) => (a.r > a.ex ? 0 : 1) - (b.r > b.ex ? 0 : 1) || (a.r > a.ex ? b.ex - a.ex : a.ex - b.ex)), put: (typeof runs)[] = Array.from({ length: Math.max(1, lanes) }, () => []);
  for (const q of order) { const free = put.findIndex((l) => l.every((o) => hi(o) < lo(q) || hi(q) < lo(o))); q.lane = free >= 0 ? free : put.map((l, i) => [l.length, i]).sort((a, b) => a[0] - b[0])[0][1]; put[q.lane].push(q); }
  for (const b of names) words += text(beside(b, past(b)) ?? b.x, b.y + 14, b.s, { size: 12 });
  const inCeil = new Map<number, number>();
  for (const q of runs) { const a = at.get(q.x.id)!, k = inCeil.get(a.ceil) || 0, u = TAB + 24 + 7 + q.lane * LANE; inCeil.set(a.ceil, k + 1); const d = `M${n(a.x)} ${n(a.y)}V${n(a.ceil + 4 + (k % 2) * 4)}H${n(q.r)}V${n(u)}H${n(q.ex)}V${n(TAB + 24)}`; wires += `<g data-for="${q.x.id}" class="${cls(q.x)}">${path(d, "under")}${path(d, "wire")}</g>`; }
  return { h: y, marks, svg: `<g class="${works(s) ? "" : "off"}">${own}</g>${bg}${cut}${wires}${words}${things}` };
}

// tasks, runs, data sets, money and the runner; a low cellar says them in one line each
function cellar(s: State, x0: number, y: number, w: number, h: number): { bg: string; svg: string }[] {
  const b = y + h - 9, N = s.queue.ready + s.queue.held, high = h > 40, r = s.record, today = r.days[r.days.length - 1] || 0, top = Math.max(1, ...r.days);
  const rooms: { t: string; one: string; w: number; d: (x: number, w: number) => string }[] = [
    { t: "Tasks", one: `${s.queue.ready} can start, ${s.queue.held} on hold`, w: 150, d: (x, w) => { let g = ""; const c = Math.floor((w - 84) / 6); for (let i = 0; i < Math.min(N, c * 3); i++) g += rect(x + (i % c) * 6, b - 29 + Math.floor(i / c) * 10, 3.6, 7.5, i < s.queue.ready ? "inkf" : "hol"); const l = x + Math.min(N, c) * 6 + (N ? 6 : 0); return g + text(l, b - 17, `${s.queue.ready} can start`, { size: 12 }) + text(l, b - 2, `${s.queue.held} on hold`, { size: 12 }); } },
    { t: "Runs so far", one: plural(r.runs, "run"), w: 120, d: (x, w) => { let g = ""; const k = Math.min(Math.ceil(r.runs / 50), Math.floor(w / 2.4)); for (let i = 0; i < k; i++) g += rect(x + i * (w / Math.max(k, 24)), b - 12, 1.5, 13, "o2"); return g + text(x, b - 19, r.runs.toLocaleString("en-US"), { size: 12, weight: 700 }); } },
    ...(r.data === null ? [] : [{ t: "Data sets", one: plural(r.data, "data set"), w: 86, d: (x: number, w: number) => { let g = ""; const c = Math.max(3, Math.floor((w - 24) / 8)); for (let i = 0; i < Math.min(r.data!, c * 3); i++) g += rect(x + (i % c) * 8, b - 30 + Math.floor(i / c) * 11, 6, 9, "o2"); return g + text(x + Math.min(r.data!, c) * 8 + 4, b - 2, String(r.data), { size: 12, weight: 700 }); } }]),
    { t: "Money", one: `${money(today)} today, ${money(r.month)} this month`, w: 176, d: (x) => r.days.map((v, i) => rect(x + i * 9, b - Math.max(1.5, (v / top) * 30), 6.5, Math.max(1.5, (v / top) * 30), "o2")).join("") + text(x + 70, b - 17, `${money(today)} today`, { size: 12 }) + text(x + 70, b - 2, `${money(r.month)} this month`, { size: 12 }) },
    { t: "The runner", one: "", w: 110, d: (x, w) => wheel(x + w - 14, b - 14, 13, works(s)) + text(x, b - 2, s.stopped ? "Stopped" : works(s) ? "At work" : "Waits", { size: 12 }) }];
  const xs = high ? rooms : rooms.filter((q) => q.one), sum = xs.reduce((a, q) => a + (high ? q.w : wide(q.one, 12)), 0), pad = high ? 0 : 20, spare = w - sum - pad * xs.length; let x = x0;
  return xs.map((q, i) => { const cw = (high ? q.w : wide(q.one, 12)) + pad + spare / xs.length, l = x; x += cw; return { bg: rect(l, y, cw, h, "lit") + rect(l, y + h - 6, cw, 6, "floor") + (i ? rect(l - 1.25, y, 2.5, h, "cut") : ""), svg: high ? text(l + 10, y + 16, q.t, { size: 12, weight: 700 }) + q.d(l + 10, cw - 20) : text(l + 10, y + 18, q.one, { size: 12 }) }; });
}

const draw: Draw = (s, size) => {
  const h = headline(s), says = `${h.waits}. ${h.runs}.`; if (size.phone) return { ...phone(s, size), label: says };
  // a house for more than fits is drawn on a larger sheet and made smaller as a whole
  for (let k = 1; k < 6; k *= 1.12) { const d = house(s, size, size.w * k, size.h * k); if (!d) continue; const q = (v: number) => v / k; return { h: q(d.h), label: says, svg: k === 1 ? d.svg : `<g transform="scale(${(1 / k).toFixed(4)})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: q(m.x), y: q(m.y), w: q(m.w), h: q(m.h) })) }; }
  return { ...phone(s, size), label: says };
};
export default draw;
