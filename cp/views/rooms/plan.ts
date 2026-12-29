// Where the rooms stand: which labs share a row, how wide and how high each room is. Only numbers and words, nothing is drawn here.
import { back, longest, money, tone, wide, wrap, type Lab, type State, type Study } from "../kit.ts";

export type House = { name: string; tone: string; own: boolean; busy: boolean; rooms: Room[] };   // own: false for what was made outside the factory
export type Room = { x: Study; stages: Lab["stages"]; code: string; cost: string; topic: string; state: string; stage: string };
export type Mode = { topic: number; stage: boolean; bar: boolean; ring: number; tight: number };   // topic: how many lines it may have. stage: also for what rests
// ring: how high the place for the rings is at least
// tight 0: the same facts stand at the same height in all rooms of a row. 1: each room by itself. 2: only the code, and the stage of what waits or works
export type Lines = { topic: number; state: number; stage: number; back: boolean };
export type Placed = { r: Room; x: number; w: number; h: number };
export type Block = { house: House; x: number; w: number; rooms: Placed[]; title: string[] };
export type Row = { blocks: Block[]; h: number; plate: number; f: Lines | null; text: number };
export type Plan = { rows: Row[]; mode: Mode; u: number };

export const PAD = 8, GAP = 24, apart = (m: Mode) => (m.tight ? GAP / 2 : GAP), MODES: Mode[] = [{ topic: 3, stage: true, bar: true, ring: 54, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 54, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 42, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 30, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 26, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 23, tight: 0 }, { topic: 3, stage: true, bar: true, ring: 18, tight: 0 }, { topic: 2, stage: true, bar: true, ring: 18, tight: 0 }, { topic: 2, stage: false, bar: true, ring: 18, tight: 0 }, { topic: 2, stage: false, bar: true, ring: 18, tight: 1 }, { topic: 2, stage: false, bar: true, ring: 18, tight: 2 }, { topic: 2, stage: false, bar: false, ring: 18, tight: 2 }, { topic: 0, stage: false, bar: true, ring: 18, tight: 1 }, { topic: 0, stage: false, bar: false, ring: 18, tight: 1 }, { topic: 0, stage: false, bar: false, ring: 18, tight: 2 }];
const ASKS = { decision: "Asks you", fault: "Fault", signature: "Signature", start: "Start?" }, RANK = ["wait", "run", "rest", "done", "ended"];
export const live = (x: Study) => x.state === "wait" || x.state === "run";
const word = (x: Study) => (x.state === "wait" ? ASKS[x.question?.kind || "decision"] : x.state === "run" ? "Working" : x.state === "done" ? x.answer || "Done" : x.state === "ended" ? (x.after ? "Replaced" : "Ended early") : "Idle");

// one house for each lab name: a lab that also runs experiments is one team
export function houses(s: State): House[] {
  const room = (l: Pick<Lab, "stages"> | null) => (x: Study): Room => ({ x, stages: l?.stages || [], code: x.code, cost: x.cost === null ? "$?" : money(x.cost).replace("under $1", "<$1"), topic: x.short, state: word(x), stage: l?.stages[x.stage]?.name || "" });
  const at = (x: Study) => (x.state === "wait" ? s.waiting.indexOf(x.id) - 1000 : 0), out = [...new Set(s.labs.map((l) => l.name))].map((name): House => { const ls = s.labs.filter((l) => l.name === name);
    return { name, tone: tone(s.labs, name), own: true, busy: ls.some((l) => l.busy), rooms: ls.flatMap((l) => l.studies.map(room(l))).sort((a, b) => at(a.x) - at(b.x) || RANK.indexOf(a.x.state) - RANK.indexOf(b.x.state) || (b.x.cost || 0) - (a.x.cost || 0)) }; });
  return s.outside.length ? [...out, { name: "Made outside", tone: "", own: false, busy: false, rooms: s.outside.map(room(null)) }] : out;
}

type Want = { m: number; c: number };   // the least width and the cost of a room
export const inner = (w: number, u: number) => w - 2 * PAD * u;
// the words of a room in this mode
export function says(r: Room, mode: Mode): Room { const on = live(r.x); return { ...r, cost: mode.tight === 2 ? "" : r.cost, topic: mode.topic ? r.topic : "", state: mode.tight === 2 || (mode.tight && on && !mode.topic) ? "" : mode.tight && r.x.state === "done" && wide(r.state, 13, 700) > 60 ? "Done" : r.state, stage: mode.stage || on ? r.stage : "" }; }
const words = (r: Room, mode: Mode, u: number) => { const q = says(r, mode); return Math.max(longest(q.state.split(" "), 13 * u, 700), longest(q.topic.split(" "), 13 * u), longest(q.stage.split(" "), 12 * u, mode.tight ? 700 : 500)); };
const least1 = (r: Room, mode: Mode, u: number) => Math.ceil(Math.max(wide(r.code, 15 * u, 700) + (mode.tight === 2 ? 0 : wide(r.cost, 12 * u) + 8 * u), words(r, mode, u), (mode.tight === 2 ? 24 : 40) * u) + 2 * PAD * u + 2);
// wide enough that no word is lost: the topic keeps to its lines, state and stage to two
const need = (r: Room, mode: Mode, u: number) => { const q = says(r, mode); let m = least1(r, mode, u); for (let i = 0; i < 60; i++, m += 4 * u) { const w = inner(m, u); if (lines(q.topic, w, 13 * u, 500) <= mode.topic && lines(q.state, w, 13 * u, 700) <= 2 && lines(q.stage, w, 12 * u, mode.tight ? 700 : 500) <= (mode.tight ? 3 : 2)) break; } return m; };
const lines = (t: string, w: number, size: number, weight: 500 | 700) => wrap(t, w, size, weight).length;
export const linesOf = (r: Room, w: number, mode: Mode, u: number): Lines => { const q = says(r, mode); return { topic: lines(q.topic, w, 13 * u, 500), state: lines(q.state, w, 13 * u, 700), stage: lines(q.stage, w, 12 * u, mode.tight ? 700 : 500), back: !mode.tight && back(r.x) > 0 }; };
export const highOf = (f: Lines, mode: Mode, u: number) => (24 + (f.topic && f.state ? 3 : 0) + (f.topic + f.state) * 15 + (mode.bar ? 13 : 0) + f.stage * 14 + (f.back ? mode.ring : 0) + (mode.tight ? 5 : 10)) * u;

function parts(h: House, mode: Mode, u: number, max: number): { house: House; want: Want[] }[] {   // a house that is wider than a row goes on in the next one
  const want = h.rooms.map((r) => ({ m: need(r, mode, u), c: r.x.cost || 0 })), title = Math.max(longest(h.name.split(" "), 15 * u, 700) + 2 * PAD * u + 2, (mode.tight ? 40 : 88) * u), sum = want.reduce((a, x) => a + x.m, 0);
  if (sum < title) { if (!want.length) return [{ house: h, want: [{ m: title, c: 0 }] }]; want.forEach((x) => (x.m *= title / sum)); return [{ house: h, want }]; }
  const k = Math.ceil(sum / max), out: { house: House; want: Want[] }[] = [], each = Math.ceil(want.length / k); for (let i = 0; i < want.length; i += each) out.push({ house: { ...h, rooms: h.rooms.slice(i, i + each) }, want: want.slice(i, i + each) });
  return out;
}
const joined = (ps: ReturnType<typeof parts>) => ps.reduce((out: ReturnType<typeof parts>, p) => { const q = out[out.length - 1]; if (q && q.house.name === p.house.name) out[out.length - 1] = { house: { ...q.house, rooms: [...q.house.rooms, ...p.house.rooms] }, want: [...q.want, ...p.want] }; else out.push(p); return out; }, []);
const cuts = (n: number, k: number): number[][] => (k === 1 ? [[n]] : Array.from({ length: n - k + 1 }, (_, i) => cuts(n - i - 1, k - 1).map((c) => [i + 1, ...c])).flat());
const least = (xs: Want[], k: number, room: number, floor: number, top: number): number => {   // the lowest row in which rooms of this scale fit side by side
  const fits = (b: number) => xs.reduce((a, x) => a + Math.max(x.m, (k * x.c) / b), 0) <= room; if (fits(floor)) return floor; if (!fits(top)) return Infinity;
  let lo = floor, hi = top; for (let i = 0; i < 11; i++) { const m = (lo + hi) / 2; if (fits(m)) hi = m; else lo = m; } return hi;
};

// W and H: the place there is. hall: how high a hall is with so many doors. u: the size of the words
export function plan(s: State, W: number, H: number, u: number, hall: (doors: number, tight: number) => number): Plan {
  const hs = houses(s); if (!hs.length) return { rows: [], mode: MODES[0], u };
  // a lab goes on in a second row when that saves the words, or when it is alone and the other side of the hall is free
  for (const mode of MODES) for (const share of hs.length === 1 && hs[0].rooms.length > 5 ? [0.51] : [1, 0.5, 0.34]) {
    const ps = hs.flatMap((h) => parts(h, mode, u, W * share)); if (share < 1 && ps.length > (mode.tight ? 14 : 9)) continue; let best: { k: number; rows: Row[] } | null = null;
    for (let R = 1; R <= Math.min(ps.length, mode.tight ? 7 : 4); R++) for (const cut of cuts(ps.length, R)) {
      let i = 0; const groups = cut.map((n) => joined(ps.slice(i, (i += n)))), avail = groups.map((g) => W - apart(mode) * (g.length - 1)), sums = groups.map((g) => g.flatMap((p) => p.want));
      if (sums.some((xs, j) => xs.reduce((a, x) => a + x.m, 0) > avail[j] + 0.5)) continue;
      const doors = groups.map((g) => g.flatMap((p) => p.house.rooms).filter((r) => r.x.state === "wait").length); let halls = 0; for (let j = 0; j < R; j += 2) halls += j + 1 < R || doors[j] ? hall(doors[j] + (doors[j + 1] || 0), mode.tight) : 0; halls += (Math.ceil(R / 2) - 1) * apart(mode);
      // the words are first measured as if the free width were shared out evenly, and when that does not hold, at the least width
      for (const hope of mode.tight ? [false] : [true, false]) {
      const frames = groups.map((g, j) => frame(g, sums[j].map((q) => q.m * (hope ? Math.max(1, avail[j] / sums[j].reduce((a, x) => a + x.m, 0)) : 1)), mode, u)), free = H - halls - frames.reduce((a, f) => a + f.plate, 0), floor = frames.map((f) => f.text); if (floor.reduce((a, x) => a + x, 0) > free) continue;
      const most = Math.max(1, ...ps.flatMap((p) => p.want.map((x) => x.c))); let lo = 0, hi = (92000 * u * u) / most;
      for (let q = 0; q < 13; q++) { const k = q ? (lo + hi) / 2 : hi; if (sums.reduce((a, xs, j) => a + least(xs, k, avail[j], floor[j], free), 0) <= free) { lo = k; if (!q) break; } else hi = k; }
      // a room is not much higher than wide, so that a few cheap projects do not become towers
      const setw = sums.map((xs, j) => { const b = least(xs, lo, avail[j], floor[j], free), ws = xs.map((q) => Math.max(q.m, (lo * q.c) / b)), grow = Math.max(1, Math.min(avail[j] / ws.reduce((a, w) => a + w, 0), (440 * u) / Math.max(...ws))); return ws.map((w) => w * grow); });
      sums.forEach((xs, j) => xs.forEach((q, z) => { const w = setw[j][z], most1 = Math.max(1.7 * floor[j], 2.2 * w); if ((lo * q.c) / w > most1) lo = (most1 * w) / q.c; }));
      const real = groups.map((g, j) => frame(g, setw[j], mode, u)); if (hope && real.some((q, j) => q.text > floor[j] + 0.5 || q.plate > frames[j].plate + 0.5)) continue;
      const even = lo * (1 - 0.02 * R); if (best && even <= best.k) break;
      best = { k: even, rows: groups.map((g, j) => { let x = 0; const ws = setw[j]; let n = 0;
        const blocks = g.map((p): Block => { const x0 = x, rooms = p.want.map((q, z): Placed => { const w = ws[n++], y = { r: p.house.rooms[z], x, w, h: Math.max(floor[j], (lo * q.c) / w) }; x += w; return y; }), w = x - x0; x += apart(mode); return { house: p.house, x: x0, w, rooms: p.house.rooms.length ? rooms : [], title: wrap(p.house.name, w - 2 * PAD * u, 15 * u, 700) }; });
        return { ...real[j], blocks, h: Math.max(floor[j], ...blocks.flatMap((q) => q.rooms.map((r) => r.h))) }; }) }; break; }
    }
    if (best) return { rows: best.rows, mode, u }
  }
  return { rows: [], mode: MODES[0], u };
}
// how high the words of a row are. When it is not tight the same facts stand at the same height in all of its rooms
function frame(g: { house: House; want: Want[] }[], ws: number[], mode: Mode, u: number): Omit<Row, "blocks" | "h"> {
  let i = 0; const wide1 = g.map((p) => p.want.reduce((a) => a + ws[i++], 0)); i = 0;
  const fs = g.flatMap((p) => (p.house.rooms.length ? p.house.rooms.map((r) => linesOf(r, inner(ws[i++], u), mode, u)) : (i++, []))), most = (k: "topic" | "state" | "stage") => Math.max(0, ...fs.map((f) => f[k])), f = { topic: most("topic"), state: most("state"), stage: most("stage"), back: fs.some((q) => q.back) };
  return { f: mode.tight ? null : f, plate: Math.max(...g.map((p, j) => lines(p.house.name, wide1[j] - 2 * PAD * u, 15 * u, 700))) * 17 * u + (mode.tight ? 8 : 12) * u, text: (!mode.tight && !f.back && g.some((p) => p.house.rooms.some((r) => r.x.state === "ended")) ? 10 * u : 0) + (mode.tight ? Math.max(30 * u, ...fs.map((q) => highOf(q, mode, u))) : highOf(f, mode, u)) };
}
