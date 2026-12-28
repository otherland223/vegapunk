import { back, count, headline, longest, money, plural, span, studies, text, wide, wrap, type Draw, type Lab, type Mark, type Size, type State, type Study } from "../kit.ts";
import { circle, line, lines, oval, poly, rect, type P } from "./pen.ts";
import { DX, tool, WIDTH } from "./tools.ts";

const TH = 16, LIFE = 13;   // the edge of a floor with the stage names, and the place of a person
type Tag = { s: Study; x: number; w: number; h: number; row: number; pile: number; wire: number };
type Room = { from: number; w: number; name: string; at: number; tags: Tag[] };
type Floor = { lab: Lab; rooms: Room[]; w: number; rows: number; high: number; y: number; p: number; dy: number; wall: number };

const kind = (s: Study) => (s.state === "wait" ? "need" : s.state);
const live = (l: Lab) => l.studies.some((s) => s.state === "wait" || s.state === "run");
const note = (l: Lab, phone = false): string[] => { const k = (q: string) => l.studies.filter((s) => s.state === q).length, r = k("run"), w = k("wait"); return [...(l.note ? [l.note] : []), [r ? `${r} ${r === 1 ? "runs" : "run"}` : "", w ? `${w} ${w === 1 ? "waits" : "wait"}` : ""].filter(Boolean).join(", ") || (l.busy ? (phone ? "looks for ideas of its own" : "looks for ideas") : "idle")]; };
const waited = (s: State, x: Study, w = 999) => { const t = x.since ? span(s.now - x.since) : ""; return wide(t, 12, 600) > w ? t.replace(/ ([a-z])[a-z]+$/, " $1") : t; };   // "46 h" where "46 hours" has no room

// ---------- the widths of the rooms ----------
// Every stage keeps its place in the row. A room is as wide as its name or as the studies in it; when there is not enough space, a
// stage in which nobody stands becomes a narrow bay without its name.
function rooms(lab: Lab, from: number, to: number, w: number, rows: number, tag: number, fill: number): { rooms: Room[]; w: number } | null {
  const xs = lab.stages.slice(from, to).map((g, k) => { const ss = lab.studies.filter((s) => s.stage === from + k), size = (s: Study) => Math.max(tag, wide(s.code, 12.5, 700) + 9) + 4 + (s.state === "run" ? LIFE : 0), cols: number[] = []; ss.forEach((s, i) => { const c = Math.floor(i / rows); cols[c] = Math.max(cols[c] || 0, size(s)); }); return { g, ss, cols, need: cols.reduce((a, b) => a + b, 0) + (ss.length ? 6 : 0), name: wide(g.name, 12, from + k === lab.stages.length - 1 ? 700 : 500) + 9 }; });
  let ws = xs.map((x) => Math.max(x.need, x.name)), named = xs.map(() => true), sum = ws.reduce((a, b) => a + b, 0);
  if (sum > w) { named = xs.map((x) => x.ss.length > 0); ws = xs.map((x, i) => (named[i] ? Math.max(x.need, x.name) : 7)); sum = ws.reduce((a, b) => a + b, 0); if (sum > w) return null;
    for (const i of xs.map((_, i) => i).filter((i) => !named[i]).sort((a, b) => xs[a].name - xs[b].name)) if (sum - 7 + xs[i].name <= w) { sum += xs[i].name - 7; ws[i] = xs[i].name; named[i] = true; } }
  const full = Math.min(w, Math.max(sum * 1.5, w * fill)), more = (full - sum) / Math.max(1, named.filter(Boolean).length); let x = 0;
  const out = xs.map((q, i): Room => { const rw = ws[i] + (named[i] ? more : 0), r: Room = { from: x, w: rw, name: named[i] ? q.g.name : "", at: from + i, tags: [] }, free = rw - q.need, gap = Math.min(10, free / (q.cols.length + 1)); let c = x + (rw - q.cols.reduce((a, b) => a + b, 0) - gap * (q.cols.length - 1)) / 2;
    q.cols.forEach((cw, k) => { for (let row = 0; row < rows; row++) { const s = q.ss[k * rows + row]; if (!s) break; const life = s.state === "run" ? LIFE : 0, tw = Math.max(tag, wide(s.code, 12.5, 700) + 9); r.tags.push({ s, w: tw, h: 18, x: c + 2 + life + (cw - 4 - life - tw) / 2, row, pile: 0, wire: 0 }); } c += cw + gap; });
    x += rw; return r; });
  return { rooms: out, w: x };
}

// ---------- one floor ----------
const depth = (f: Floor, row: number) => (f.rows > 1 ? (row ? 0.86 : 0.05) * f.dy : 0.24 * f.dy);
const spot = (f: Floor, t: Tag, x0: number): P => { const d = depth(f, t.row); return [x0 + t.x + d * DX, f.y - d]; };   // left foot of a tag
function slab(f: Floor, x0: number): string {
  const y = f.y, a: P = [x0, y], b: P = [x0 + f.w, y], s = f.dy * DX, to = (p: P, k = 1): P => [p[0] + s * k, p[1] - f.dy * k], up = (p: P): P => [p[0], p[1] - f.wall], down = (p: P): P => [p[0], p[1] + TH], face = live(f.lab) ? "w" : "g", last = f.lab.stages.length - 1;
  let svg = poly("d i", [b, to(b), down(to(b)), down(b)]) + poly(`${face} o`, [a, b, to(b), to(a)]) + poly("w o", [a, b, down(b), down(a)]) + poly(`${face} i`, [to(a), to(b), up(to(b)), up(to(a))]) + line("cut", [up(to(a)), up(to(b))]);
  const floor: [P, P][] = [], edge: [P, P][] = [], u = Math.max(0.38, Math.min(1, (f.dy + f.wall) / 88 + 0.06));
  for (const r of f.rooms) {
    const p: P = [x0 + r.from, y];
    if (r.from > 0) { floor.push([p, to(p, 0.55)]); edge.push([p, down(p)]); const q = to(p, 0.55), e = to(p); svg += poly(`${face} f`, [q, e, up(e), up(q)]) + line("cut", [up(q), up(e)]); }
    if (r.name) svg += text(x0 + r.from + r.w / 2, y + 12.5, r.name, { size: 12, anchor: "middle", weight: r.at === last ? 700 : 500, cls: r.at === last ? "" : "soft" });
    const sign = f.lab.stages[r.at].sign, w = (WIDTH[sign] || 44) * u, d = 0.6;
    if (r.name && w < r.w - 4 && !r.tags.some((t) => t.row)) svg += tool(sign, { x: x0 + r.from + (r.w - w) / 2 + s * d - 5 * u, y: y - f.dy * d, u, f: face });
  }
  return svg + lines("h", floor) + lines("f", edge);
}
function person(cls: string, x: number, y: number, k = 1): string {   // stands with the feet at x, y
  return `<path class="${cls}" d="M${x - 3.6 * k} ${y}v${-9 * k}q0 ${-4 * k} ${3.6 * k} ${-4 * k}t${3.6 * k} ${4 * k}v${9 * k}Z"/>${circle("knob", x, y - 16.4 * k, 3 * k)}`;
}
function tagged(f: Floor, t: Tag, x0: number, marks: Mark[]): string {   // the pile of sheets, one for each time sent back, and the plate on it
  const [x, y] = spot(f, t, x0), n = back(t.s), h = t.pile, top = y - h, sd = 5; let svg = "";
  if (h > 1) { svg += poly("sheet", [[x + t.w, y], [x + t.w + sd, y - sd * 0.8], [x + t.w + sd, top - sd * 0.8], [x + t.w, top]]) + rect("sheet", x, top, t.w, h); const k = Math.min(n, Math.floor(h / 1.5)); svg += lines("edge", Array.from({ length: Math.max(0, k - 1) }, (_, i): [P, P] => [[x, y - ((i + 1) * h) / k], [x + t.w, y - ((i + 1) * h) / k]])); }
  if (t.s.state === "run") svg += person("man", x - LIFE / 2 - 1, y, Math.min(1, t.h / 18));
  marks.push({ id: t.s.id, what: "study", x: x, y: top - t.h, w: t.w, h: t.h });
  return `<g data-for="${t.s.id}" class="${kind(t.s)}">${svg}${rect("tag", x, top - t.h, t.w, t.h)}${text(x + t.w / 2, top - t.h / 2 + 4.5, t.s.code, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`;
}
function piles(f: Floor): void {   // as high as the floor has room, the same measure on the whole floor
  const ts = f.rooms.flatMap((r) => r.tags), most = Math.max(0, ...ts.map((t) => back(t.s))); if (!most) return;
  const top = f.p - 34, front = f.rows > 1 ? 0.81 * f.dy - 17 : top - 0.24 * f.dy, rear = top - 0.86 * f.dy, room = Math.max(0, f.rows > 1 ? Math.min(front, rear) : front);
  for (const t of ts) t.pile = Math.min(back(t.s) * Math.min(1.7, room / most), room);
}

// ---------- the wires ----------
// Each wire falls straight from its study. Two wires never share a line: every plate offers several places, the free one is taken.
function hang(fs: Floor[], x0: number): { t: Tag; f: Floor; x: number }[] {
  const all = fs.flatMap((f) => f.rooms.flatMap((r) => r.tags.filter((t) => t.s.state === "wait").map((t) => ({ t, f, x: 0 })))), used: number[] = [];
  for (const q of [...all].reverse()) { const [x] = spot(q.f, q.t, x0), below = fs.slice(fs.indexOf(q.f) + 1).flatMap((f) => f.rooms.flatMap((r) => r.tags.map((t) => { const l = t.s.state === "run" ? LIFE : 0; return [spot(f, t, x0)[0] - l, t.w + l]; }))); let best = -1e9;
    for (let k = 0; k <= 8; k++) { const c = x + 4 + ((q.t.w - 8) * k) / 8, near = Math.min(30, ...used.map((v) => Math.abs(v - c))), hit = below.filter(([a, w]) => c > a - 3 && c < a + w + 3).length, v = Math.min(near, 9) * 6 + near * 0.4 - hit * 9 - Math.abs(k - 4) * 0.3; if (v > best) { best = v; q.x = c; } }
    used.push(q.x); }
  return all.sort((a, b) => a.x - b.x);
}
const wire = (id: string, ps: P[], more = "") => `<g data-for="${id}" class="need">${line("back", ps)}${line("wire", ps)}${more}</g>`;

// ---------- your floor ----------
function board(s: State, x: Study, bx: number, by: number, w: number, h: number, q: string[], marks: Mark[]): string {
  marks.push({ id: x.id, what: "question", x: bx, y: by, w, h }); const tight = s.waiting.some((id) => { const z = studies(s).find((v) => v.id === id); return z && wide(waited(s, z), 12, 600) > w - 3; }), t = waited(s, x, tight ? 0 : 999), one = s.waiting.every((id) => { const q = studies(s).find((z) => z.id === id); return !q || wide(q.code, 14, 700) + wide(waited(s, q), 12, 600) + 26 <= w; });
  return `<g data-for="${x.id}" class="need">${poly("d i", [[bx, by], [bx + 5, by - 5], [bx + w + 5, by - 5], [bx + w + 5, by + h - 5], [bx + w, by + h], [bx + w, by]])}${rect("paper w i", bx, by, w, h)}${rect("flag", bx, by, w, 4)}${text(bx + (one ? 9 : w / 2), by + 20, x.code, { size: 14, weight: 700, cls: "red", anchor: one ? "start" : "middle" })}${t ? text(one ? bx + w - 9 : bx + w / 2, by + (one ? 20 : 35), t, { size: 12, weight: 600, cls: "red", anchor: one ? "end" : "middle" }) : ""}${q.map((l, i) => text(bx + 9, by + 38 + i * 16, l, { size: 13, weight: 600 })).join("")}</g>`;
}
function facts(s: State): string[] {
  return [s.stopped ? "Stopped: nothing new starts" : "One runner starts all work", `${plural(s.queue.ready, "task")} can start, ${s.queue.held.toLocaleString("en-US")} held`, `${plural(s.record.runs, "run")} on record`, ...(s.record.data === null ? [] : [plural(s.record.data, "data set")]), `${money(s.record.month)} this month`];
}
function band(s: State, x: number, y: number, w: number): string {   // the black edge under everything: what all labs share
  let c = x + 12, svg = rect("k", x, y, w, 22);
  facts(s).forEach((t, i) => { const k = wide(t, 12, i ? 500 : 700); if (c + k > x + w - 8) return; svg += text(c, y + 14.5, t, { size: 12, weight: i ? 500 : 700, cls: "light" }); c += k + 22; });
  if (s.stopped) svg += lines("hatch", Array.from({ length: Math.max(0, Math.floor((x + w - c - 14) / 9)) }, (_, i): [P, P] => [[c + i * 9, y + 18], [c + 12 + i * 9, y + 4]]));
  return svg;
}
function you(s: State, x: number, y: number): string {   // at a desk, seen from behind
  return `<g class="${s.waiting.length ? "asked" : ""}">${poly("d i", [[x + 62, y - 14], [x + 76, y - 26], [x + 76, y - 42], [x + 62, y - 30]])}${poly("w i", [[x, y - 30], [x + 62, y - 30], [x + 76, y - 42], [x + 14, y - 42]])}${rect("w i", x, y - 30, 62, 16)}${rect("w i", x + 32, y - 58, 24, 15)}${line("i", [[x + 44, y - 43], [x + 44, y - 38]])}<path class="you" d="M${x + 15} ${y - 10}v-19q0 -8 12 -8t12 8v19Z"/>${circle("head", x + 27, y - 44, 7)}${rect("w i", x + 13, y - 24, 28, 16)}${lines("i", [[[x + 27, y - 8], [x + 27, y - 2]], [[x + 17, y - 1], [x + 37, y - 1]]])}</g>`;
}
function outside(s: State, x: number, y: number, tag: number, marks: Mark[]): { svg: string; w: number } {   // made by hand: they stand on the ground beside the building
  let c = x, svg = ""; for (const o of s.outside) { const w = Math.max(tag, wide(o.code, 12.5, 700) + 9), h = tag > 34 ? 24 : 18; marks.push({ id: o.id, what: "study", x: c, y: y - h, w, h }); svg += `<g data-for="${o.id}" class="${o.state}">${rect("tag", c, y - h, w, h)}${text(c + w / 2, y - h / 2 + 4.5, o.code, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`; c += w + 6; }
  return { svg, w: c - x };
}
function title(s: State, w: number): { svg: string; w: number } {
  const h = headline(s), a = wide(h.waits, 19, 700), b = wide(h.runs, 14, 700), done = s.labs.flatMap((l) => l.studies).filter((x) => x.state === "done").length, all = s.labs.reduce((k, l) => k + l.studies.length, 0), c = all ? `${count(done)} of ${all} finished` : "";
  const far = c && a + b + 32 + wide(c, 14) < w ? a + b + 30 + wide(c, 14) : a + b + 16;
  return { w: far, svg: text(0, 18, h.waits, { size: 19, weight: 700 }) + text(a + 16, 18, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" }) + (far > a + b + 16 ? text(a + b + 30, 18, c, { size: 14, cls: "soft" }) : "") };
}

// ---------- the sheet ----------
function sheet(s: State, w: number, h: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], left = 126, waits = s.waiting.length, L = s.labs.length;
  // your floor: how much room the questions get
  const outs = s.outside.map((o) => Math.max(33, wide(o.code, 12.5, 700) + 9) + 6), owide = outs.reduce((a, b) => a + b, 0), ttl = title(s, w), rows: Study[][] = []; let c = w;
  if (owide && ttl.w + 78 + owide <= w) rows.push([...s.outside]); else if (owide) { rows.push([]); c = 0; s.outside.forEach((o, i) => { if (c + outs[i] > w - 60) { rows.push([]); c = 0; } rows[rows.length - 1].push(o); c += outs[i]; }); }
  const beside = rows.length > 0 && c === w, head = 26 + (beside ? 0 : rows.length * 24), sep = waits > 8 ? 7 : 11, bx0 = waits > 8 ? 139 : 148, bw = waits ? Math.min(250, (w - bx0 - 26 - (waits - 1) * sep) / waits) : 0, all = new Map(s.labs.flatMap((l) => l.studies).map((x) => [x.id, x]));
  const ask = s.waiting.map((id) => wrap(all.get(id)?.question?.text || "", bw - 18, 13, 600)), tall = Math.max(0, ...ask.map((q) => q.length)), room = (h - head - 100) / Math.max(1, L), text_ = tall > 0 && bw > 118 && longest(ask.flat(), 13, 600) <= bw - 18 && tall <= (room > 74 ? 5 : 3), slim = waits > 0 && bw < 96, bh = waits ? (text_ ? 33 + tall * 16 : slim ? 41 : 29) : 0;
  const deskH = Math.max(66, bh + 16), fan = waits ? 30 : 16, foot = deskH + 22, room_ = h - head - foot - fan - 2;
  const make = (rows: number, lab: Lab) => { for (const fill of [0.72]) { const ff = (dy: number) => rooms(lab, 0, lab.stages.length, w - left - dy * DX - 2, rows, 33, fill); const r = ff(46); if (r) return r; } return null; };
  const fs: Floor[] = s.labs.map((lab) => { const one = make(1, lab), two = make(2, lab), named = (q: typeof one) => (q ? q.rooms.filter((r) => r.name).length : -1), pickTwo = !one || (two && named(two) > named(one)), r = (pickTwo ? two : one) || make(3, lab) || { rooms: [], w: w - left - 60 }; const most = Math.max(0, ...lab.studies.map(back)); return { lab, rooms: r.rooms, w: r.w, rows: pickTwo ? 2 : 1, high: (live(lab) ? 1 : 0.86) + (pickTwo ? 0.12 : Math.min(0.22, most / 100)), y: 0, p: 0, dy: 0, wall: 0 }; });
  // every floor first gets what its plates need, the rest is shared out
  const least = (f: Floor) => (f.rows > 1 ? 53 : 38), sum = fs.reduce((a, f) => a + f.high, 0), spare = room_ - fs.reduce((a, f) => a + least(f), 0); let y = head;
  for (const f of fs) { f.p = Math.min(118, least(f) + (spare * f.high) / sum); const free = f.p - TH - Math.max(3, f.p * 0.07); f.dy = Math.min(46, f.rows > 1 ? Math.max(free * 0.76, Math.min(free - 3, 21)) : free * 0.76); f.wall = Math.min(28, free - f.dy); y += f.p; f.y = y - TH; piles(f); }
  const hung = hang(fs, left), svg: string[] = [ttl.svg];
  fs.forEach((f, i) => {
    svg.push(slab(f, left));
    for (const q of hung) { const j = fs.indexOf(q.f), d = depth(q.f, q.t.row); if (j >= i) continue; const over = (g: Floor) => q.x - d * DX > left && q.x - d * DX < left + g.w; let k = i - 1; while (k > j && !over(fs[k])) k--; const from = fs[k].y + TH + (q.x > left + fs[k].w ? -(q.x - left - fs[k].w) / DX : 0);
      if (over(f)) svg.push(wire(q.t.s.id, [[q.x, from], [q.x, f.y - Math.min(d, f.dy * 0.9)]], oval("hole", q.x, f.y - Math.min(d, f.dy * 0.9), 4.4, 1.9))); }
    svg.push(...f.rooms.flatMap((r) => [...r.tags].sort((a, b) => b.row - a.row).map((t) => tagged(f, t, left, marks))));
    const nm = wrap(f.lab.name, left - 4, 13, 700), nt = note(f.lab), fit = (f.p - 2) / (nm.length + nt.length), k = fit < 15 && wide(nt.join(", "), 12) < left - 4 ? [nt.join(", ")] : fit < 13 ? nt.slice(-1) : nt, gap = Math.max(13, Math.min(15, (f.p - 2) / (nm.length + k.length))), y0 = f.y + TH - 3 - (nm.length + k.length - 1) * gap;
    svg.push(nm.map((t, q) => text(0, y0 + q * gap, t, { weight: 700 })).join("") + k.map((t, q) => text(0, y0 + (nm.length + q) * gap, t, { size: 12, cls: "soft" })).join(""));
  });
  rows.forEach((r, i) => { const ww = r.reduce((a, o) => a + Math.max(33, wide(o.code, 12.5, 700) + 9) + 6, 0) - 6, y0 = beside ? 20 : 26 + i * 24 + 18, x0 = beside ? w - ww : 60; if (!i) svg.push(text(x0 - 8, y0 - 4.5, "Outside", { size: 12, anchor: "end", cls: "soft" })); svg.push(outside({ ...s, outside: r }, x0, y0, 33, marks).svg); });
  if (!L) { y = head + 118; svg.push(poly("h", [[left, y - 16], [w - 60, y - 16], [w - 2, y - 64], [left + 58, y - 64]]) + text(left + (w - left) / 2 - 10, y - 36, "There is no lab yet", { size: 14, anchor: "middle", cls: "soft" })); }
  // your floor and the boards on it
  const Y = y + fan + deskH, dy = deskH - 4, sx = dy * DX, W = w - sx - 2, a: P = [0, Y], b: P = [W, Y];
  svg.push(poly("k", [b, [W + sx, Y - dy], [W + sx, Y - dy + 22], [W, Y + 22]]) + poly("w o", [a, b, [W + sx, Y - dy], [sx, Y - dy]]) + lines("h", [...Array.from({ length: Math.floor(W / 48) }, (_, i): [P, P] => [[(i + 1) * 48, Y], [(i + 1) * 48 + sx, Y - dy]]), ...[0.34, 0.68].map((k): [P, P] => [[sx * k, Y - dy * k], [W + sx * k, Y - dy * k]])]));
  svg.push(band(s, 0, Y, W), `<g class="${waits ? "asked" : ""}">${text(22, Y - 8, "You", { size: 17, weight: 700, cls: "name" })}</g>`, you(s, 62, Y - 2));
  if (waits) { const space = w - 26 - bx0, step = Math.min(bw + sep, (space + sep) / waits), by = Y - bh - 7, low = Math.max(...fs.map((f) => f.y)) + TH;
    // boards stand under their wires as far as there is room
    const xs = hung.map((q, i) => Math.max(bx0 + i * step, q.x - bw / 2)); for (let i = xs.length - 1, r = bx0 + space - bw; i >= 0; i--, r = xs[i + 1] - step) xs[i] = Math.min(xs[i], r); for (let i = 1; i < xs.length; i++) xs[i] = Math.max(xs[i], xs[i - 1] + step);
    hung.forEach((q, i) => { let k = fs.length - 1; const d = depth(q.f, q.t.row), over = (g: Floor) => q.x - d * DX > left && q.x - d * DX < left + g.w; while (k > fs.indexOf(q.f) && !over(fs[k])) k--; const to = Math.max(xs[i] + 8, Math.min(xs[i] + bw - 8, q.x)); svg.push(wire(q.t.s.id, [[q.x, fs[k].y + TH], [q.x, low + 5], [to, by - 7], [to, by]])); });
    hung.forEach((q, i) => svg.push(board(s, q.t.s, xs[i], by, bw, bh, text_ ? wrap(q.t.s.question!.text, bw - 18, 13, 600) : [], marks))); }
  else svg.push(text(Math.min(W / 2 + sx / 2, W - 120), Y - dy / 2 + 5, L ? "Nothing waits on your floor" : "Your floor", { size: 15, weight: 700, anchor: "middle" }));
  return { h: Y + 24, svg: svg.join(""), marks };
}

// ---------- a phone: floor after floor, each question under its own floor ----------
function strip(s: State, w: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], svg: string[] = [], h = headline(s), dy = 30, x1 = w - dy * DX - 3; let y = 20;
  svg.push(text(0, y, h.waits, { size: 19, weight: 700 })); y += 21; svg.push(text(0, y, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" })); y += 12;
  for (const lab of s.labs) {
    const nm = wrap(lab.name, w, 14, 700); y += 24; svg.push(nm.map((t, i) => text(0, y + i * 17, t, { size: 14, weight: 700 })).join("")); y += (nm.length - 1) * 17 + 16; svg.push(text(0, y, note(lab, true).join(", "), { size: 12, cls: "soft" }));
    // as many stages on one floor as fit, the rest on the next one
    const parts: Floor[] = []; let from = 0;
    while (from < lab.stages.length) { let to = lab.stages.length, r = null as ReturnType<typeof rooms>, rows = 1; for (; to > from; to--) { r = rooms(lab, from, to, x1, 1, 38, 1); if (r) break; } if (!r) { to = from + 1; const g = lab.studies.filter((q) => q.stage === from); rows = Math.ceil(g.length / Math.max(1, Math.floor(x1 / 58))); r = rooms({ ...lab, stages: lab.stages.map((q, i) => (i === from ? { ...q, name: wide(q.name, 12) > x1 - 10 ? "" : q.name } : q)) }, from, to, x1, rows, 38, 1); if (!r) break; } parts.push({ lab, rooms: r.rooms, w: r.w, rows: Math.min(2, rows), high: 1, y: 0, p: 0, dy, wall: 13 }); from = to; }
    for (const f of parts) { const ts = f.rooms.flatMap((r) => r.tags), most = Math.max(0, ...ts.map((t) => back(t.s))), lift = Math.min(26, most * 1.4); for (const t of ts) { t.h = 24; t.pile = most ? (back(t.s) * lift) / most : 0; } y += Math.max(dy + 20, 38 + lift); f.y = y; svg.push(slab(f, 0)); svg.push(...ts.map((t) => tagged(f, t, 0, marks))); y += TH;
      const q = ts.filter((t) => t.s.state === "wait").map((t) => ({ t, x: spot(f, t, 0)[0] + t.w / 2 })).sort((a, b) => a.x - b.x), m = q.length; if (!m) { y += 6; continue; }
      const lane = 9, x0 = 6 + m * lane, bw = w - x0 - 6; let by = y + 14 + m * 6; const top = y;
      [...q].reverse().forEach((o, r) => { const i = m - 1 - r, ls = wrap(o.t.s.question!.text, bw - 18, 13, 600), bh = 30 + ls.length * 16, l = 4 + i * lane, ly = top + 6 + i * 6; svg.push(wire(o.t.s.id, [[o.x, top], [o.x, ly], [l, ly], [l, by + 15], [x0, by + 15]]), board(s, o.t.s, x0, by, bw, bh, ls, marks)); by += bh + 13; }); y = by; }
  }
  if (!s.labs.length) { y += 74; svg.push(poly("h", [[0, y], [x1, y], [x1 + 58, y - 48], [58, y - 48]]), text(w / 2, y - 19, "There is no lab yet", { size: 14, anchor: "middle", cls: "soft" })); }
  if (s.outside.length) { y += 26; svg.push(text(0, y, "Outside the factory", { size: 14, weight: 700 })); const per = Math.max(1, Math.floor(w / 52)); for (let i = 0; i < s.outside.length; i += per) { y += 34; svg.push(outside({ ...s, outside: s.outside.slice(i, i + per) }, 0, y, 40, marks).svg); } }
  y += 26; const fs = facts(s); svg.push(rect("k", 0, y, w, fs.length * 18 + 14), fs.map((t, i) => text(12, y + 21 + i * 18, t, { size: 12.5, weight: i ? 500 : 700, cls: "light" })).join("")); y += fs.length * 18 + 14;
  if (s.stopped) svg.push(lines("hatch", Array.from({ length: 5 }, (_, i): [P, P] => [[w - 62 + i * 9, y - 6], [w - 50 + i * 9, y - 18]])));
  return { h: y + 2, svg: svg.join(""), marks };
}

const draw: Draw = (s: State, size: Size) => {
  const h = headline(s), label = `${h.waits}. ${h.runs}. Each lab is one floor of the building, lifted off the next.`;
  if (size.phone) return { ...strip(s, size.w), label };
  const k = size.w > 1200 ? 1.34 : 1, d = sheet(s, size.w / k, size.h / k);
  return { h: d.h * k, label, svg: k === 1 ? d.svg : `<g transform="scale(${k})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) };
};
export default draw;
