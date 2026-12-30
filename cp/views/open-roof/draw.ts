import { codeText, codeWide, back, count, headline, money, plural, span, studies, text, wide, wrap, type Draw, type Lab, type Mark, type Size, type State, type Study, type Weight } from "../kit.ts";
import { box, see, tool, under, type Eye } from "./eye.ts";
import { circle, line, lines, poly, rect, type P } from "./pen.ts";
import { lanes } from "./ways.ts";

const GAP = 5.5, WALL = 6;   // between two ways, and how thick a wall is
type Tag = { s: Study; life: boolean; x: number; y: number; w: number; h: number; z: number; out: number };   // x, y: middle of its top; out: where its way leaves
type Col = { at: number; x: number; w: number; tags: Study[]; cols: number };
type Room = { lab: Lab; x: number; y: number; w: number; h: number; up: boolean; tags: Tag[]; door: { x: number; w: number }; asks: Tag[]; svg: string; names: Box[] };
type Box = { x: number; y: number; X: number; Y: number };
type Way = { s: Study; ps: P[] };

const kind = (s: Study) => (s.state === "wait" ? "need" : s.state), open = (s: Study) => s.state === "wait" || s.state === "run";
const live = (l: Lab) => l.studies.some(open);
const note = (l: Lab): string => { const k = (q: string) => l.studies.filter((s) => s.state === q).length, r = k("run"), w = k("wait"); return [l.note, [r ? `${r} ${r === 1 ? "runs" : "run"}` : "", w ? `${w} ${w === 1 ? "waits" : "wait"}` : ""].filter(Boolean).join(", ") || (l.busy ? "looks for ideas" : "idle")].filter(Boolean).join(", "); };
const waited = (s: State, x: Study) => (x.since ? span(s.now - x.since) : ""), brief = (t: string) => t.replace(/ ([a-z])[a-z]+$/, " $1");
const tagW = (s: Study, min: number) => Math.max(min, codeWide(s, 12.5) + (min < 33 ? 5 : 9));   // below 33: a crowded row, everything stands closer
const hits = (a: Box, bs: Box[], by = 1) => bs.some((b) => a.x < b.X + by && b.x < a.X + by && a.y < b.Y + by && b.y < a.Y + by);
const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

// ---------- a room ----------
// Its columns are the stages. A stage in which studies stand gets the width they need, the others share what is left.
const LIFE = 22, needs = (ss: readonly Study[], rows: number, min: number, life: boolean) => (ss.length ? Math.ceil(ss.length / rows) * (Math.max(...ss.map((s) => tagW(s, min))) + (min < 33 ? 2 : 4)) + (min < 33 ? 0 : 2) + (life && ss.some((s) => s.state === "run") ? LIFE : 0) : min < 33 ? 5 : 7);
const least = (lab: Lab, rows: number, min: number, life = false) => sum(lab.stages.map((_, i) => needs(lab.studies.filter((s) => s.stage === i), rows, min, life)));
function columns(lab: Lab, x: number, w: number, rows: number, min: number, life: boolean): Col[] {
  const order = (s: Study) => (s.state === "wait" ? 2 : s.state === "run" ? 1 : 0), cs = lab.stages.map((g, at) => { const tags = lab.studies.filter((s) => s.stage === at).sort((a, b) => order(a) - order(b)); return { at, tags, cols: Math.ceil(tags.length / rows), need: needs(tags, rows, min, life), like: wide(g.name, 12) * 0.62 }; });
  const spare = w - sum(cs.map((c) => c.need)), want = cs.map((c) => Math.max(0, c.like - c.need)), all = sum(want), k = all ? Math.max(0, Math.min(1, spare / all)) : 0, rest = Math.max(0, spare - all * k) / cs.length; let c0 = x;
  return cs.map((c, i) => { const cw = c.need + want[i] * k + rest, o = { at: c.at, x: c0, w: cw, tags: c.tags, cols: c.cols }; c0 += cw; return o; });
}
// how deep the parts of a room are, from the outer wall to the door
function parts(p: Plan, lab: Lab, y: number, h: number, up: boolean, w: number, asks: number) {
  const outer = up ? y : y + h, foot = see(p.eye, [0, outer])[1], face = Math.max(0, up ? foot - outer : outer - foot), onWall = face >= 15.5, big = onWall && face > 19 ? 15 : 13.5, nt = note(lab), nw = wide(lab.name, big, 700), whole = nw + 10 + wide(nt, 12) <= w, names = nw > w ? wrap(lab.name, w, 13, 700) : [lab.name], strip = names.length + (whole ? 0 : 1), flat = onWall && strip === 1, d = flat ? 0 : (onWall ? 0 : 3) + strip * 15;
  const lane = asks ? Math.min(asks, 4) * GAP + 5 : 4, free = h - face - d - lane, most_ = Math.max(1, ...lab.stages.map((_, i) => lab.studies.filter((s) => s.stage === i).length)), lay = (bench: boolean) => { const deep = bench ? Math.max(13, Math.min(27, free * 0.15)) : 0, lines_ = free > 100 ? 3 : 2, zone0 = d + (bench ? 8 : 2) + deep + lines_ * 13 + 3, zone1 = d + free - 2; return { deep, lines: lines_, bench: d + 4, zone0, zone1, most: Math.max(1, Math.floor((zone1 - zone0 + 2) / (p.tagH + 2))) }; };
  let l = lay(true); if (least(lab, Math.min(l.most, most_), p.tag) > w || (l.most < 2 && most_ > 1)) l = lay(false);
  return { ...l, face, foot, flat, outer, big, nt, nw, whole, names, strip, most_ };
}
type Plan = { eye: Eye; tag: number; tagH: number };
function faces(e: Eye, x: number, y: number, w: number, h: number, f: string): string {   // the inner side of the four walls, as far as the eye sees them
  const a: P[] = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]], b = a.map((p) => see(e, p)); let svg = "";
  if (y < e.y) svg += poly(`${f} i`, [a[0], a[1], b[1], b[0]]); if (y + h > e.y) svg += poly(`${f} i`, [a[3], a[2], b[2], b[3]]); if (x < e.x) svg += poly(`${f} i`, [a[0], a[3], b[3], b[0]]); if (x + w > e.x) svg += poly(`${f} i`, [a[1], a[2], b[2], b[1]]);
  return svg;
}
function furnish(r: Room, p: Plan): { x0: number; x1: number; from: number; to: number } {   // floor, bench, stage names; then the studies get their places
  const { lab, up } = r, e = p.eye, f = live(lab) ? "w" : "g", a = see(e, [r.x, r.y]), b = see(e, [r.x + r.w, r.y + r.h]);
  const x0 = Math.max(r.x, a[0]) + 4, x1 = Math.min(r.x + r.w, b[0]) - 4, outer = up ? r.y : r.y + r.h, foot = up ? Math.max(r.y, a[1]) : Math.min(r.y + r.h, b[1]), dir = up ? 1 : -1, Y = (d: number) => foot + dir * d;
  let svg = rect(f, r.x, r.y, r.w, r.h) + faces(e, r.x, r.y, r.w, r.h, f);
  // the name: lettered on the outer wall when it is high enough, else on the floor in front of it
  const q = parts(p, lab, r.y, r.h, up, x1 - x0, r.asks.length), { names, whole, nt, nw, big, deep, bench, zone0, zone1, most, most_ } = q, texts: { x: number; y: number; s: string; o: Parameters<typeof text>[3] }[] = [], first = q.flat ? (outer + foot) / 2 + 5 : up ? foot + 14 : foot - 5 - (q.strip - 1) * 15;
  names.forEach((t, i) => texts.push({ x: x0 + 2, y: first + i * 15, s: t, o: { size: names.length > 1 ? 13 : big, weight: 700 } })); texts.push(whole ? { x: x0 + 10 + nw, y: first, s: nt, o: { size: 12, cls: "soft" } } : { x: x0 + 2, y: first + names.length * 15, s: nt, o: { size: 12, cls: "soft" } });
  // stages: as many rows of studies as the columns need, then the names above them
  let rows = 1; while (rows < most && least(lab, rows, p.tag) > (x1 - x0) * (rows < 3 ? 0.74 : 0.95)) rows++;
  rows = Math.max(rows, Math.min(most_, most, 4)); const life = least(lab, rows, p.tag, true) <= x1 - x0;
  const cs = columns(lab, x0, x1 - x0, rows, p.tag, life), used: Box[] = [], last = lab.stages.length - 1, said: number[] = [];
  if (deep) svg += box(e, { x: x0, y: up ? Y(bench) : Y(bench + deep), w: x1 - x0, h: deep }, 0.12, 0, { top: `${f} f`, side: "d f", edge: "f" });
  for (const c of [...cs].sort((q, w) => Number(w.tags.some(open)) - Number(q.tags.some(open)) || Number(w.tags.length > 0) - Number(q.tags.length > 0) || q.at - w.at)) { const s = lab.stages[c.at].name, wt: Weight = c.at === last ? 700 : 500, w = wide(s, 12, wt), mid = c.x + c.w / 2, x = Math.max(x0 + w / 2, Math.min(x1 - w / 2, mid)); const order = Array.from({ length: q.lines }, (_, i) => (i + (c.at % 2)) % q.lines);
    for (const i of order) { const y = up ? Y(bench + deep + (deep ? 14 : 8) + i * 13) : Y(bench + deep + (deep ? 5 : -1) + i * 13), bx = { x: x - w / 2 - 3, X: x + w / 2 + 3, y: y - 9, Y: y + 2 }; if (hits(bx, used, 0)) continue; used.push(bx); said.push(c.at); texts.push({ x, y, s, o: { size: 12, weight: wt, anchor: "middle", cls: c.at === last ? "" : "soft" } }); break; } }
  svg += lines("h", cs.slice(1).map((c): [P, P] => [[c.x, Y(zone0 - 1)], [c.x, up ? r.y + r.h : r.y]]));
  for (const c of cs) { const u = Math.min(deep / 20, (c.w - 2) / 28); if (deep && u > 0.42 && said.includes(c.at)) { const wide_ = c.w > 84 && !c.tags.length ? [-0.2, 0.2] : [0]; for (const v of wide_) svg += tool(e, lab.stages[c.at].sign, c.x + c.w / 2 + v * c.w, Y(bench + deep / 2), Math.min(1.15, u), f); } }
  // the studies: those that wait stand nearest to the door
  // with room to spare, each one that waits or runs has a row for itself, so that its topic fits beside it
  const big_ = Math.max(1, ...lab.studies.map(back)), stack = Math.max(1, ...cs.map((c) => Math.min(rows, c.tags.length))), slots = Math.max(stack, Math.floor((zone1 - zone0) / (p.tagH + 12))), busy = new Set<number>(), off = new Map<number, number>(); let deepest = stack;
  for (const c of cs.filter((v) => v.tags.some(open) && v.cols === 1)) { const n = c.tags.length, mine = (o: number) => c.tags.map((t, i) => (open(t) ? o + i : -1)).filter((v) => v >= 0), bad = (o: number) => mine(o).filter((v) => busy.has(v)).length; let o = 0; for (let v = 1; v + n <= slots; v++) if (bad(v) < bad(o)) o = v; off.set(c.at, o); mine(o).forEach((v) => busy.add(v)); deepest = Math.max(deepest, o + n); }
  const pitch = Math.min(p.tagH + (deepest < 4 ? 28 : 17), (zone1 - zone0) / deepest);
  for (const c of cs) c.tags.forEach((s, i) => { const col = Math.floor(i / rows), row = i - col * rows + (off.get(c.at) || 0), w = tagW(s, p.tag), man = life && s.state === "run", spread = Math.min((c.w - (life && c.tags.some((t) => t.state === "run") ? LIFE : 0)) / c.cols, w + 14), cx = c.x + c.w / 2 + (col - (c.cols - 1) / 2) * spread + (man ? LIFE / 2 : 0), dd = zone0 + p.tagH / 2 + row * pitch + (deepest === 1 ? Math.min(12, (zone1 - zone0 - p.tagH) / 3) : 0);
    r.tags.push({ s, life: man, x: cx, y: Y(dd), w, h: p.tagH, z: 0.1 + (back(s) ? 0.12 + (0.62 * back(s)) / Math.max(12, big_) : 0), out: cx }); });
  for (const t of r.tags.filter((q) => q.s.state === "wait")) { const same = r.tags.filter((q) => q.s.state === "wait" && Math.abs(q.x - t.x) < 14); if (same.length > 1) t.out = t.x + (same.indexOf(t) - (same.length - 1) / 2) * GAP * 1.4; }
  r.names = used; r.svg = svg + texts.map((t) => text(t.x, t.y, t.s, t.o)).join("");
  return { x0, x1, from: Y(zone0), to: Y(zone1) };
}
function person(x: number, y: number, dir: number): string {   // from above: at a stool, both arms on the study
  return lines("arm", [[[x + 2, y - 6], [x + 11, y - 4]], [[x + 2, y + 6], [x + 11, y + 4]]]) + rect("w f", x - 13, y - 6, 6, 12) + `<ellipse class="man" cx="${x.toFixed(1)}" cy="${(y).toFixed(1)}" rx="5" ry="${dir}"/>` + circle("knob", x, y, 3.8);
}
function put(r: Room, p: Plan, marks: Mark[]): string {
  const far = (t: Tag) => Math.hypot(t.x - p.eye.x, t.y - p.eye.y);
  return [...r.tags].sort((a, b) => far(b) - far(a)).map((t) => { const x = t.x - t.w / 2, y = t.y - t.h / 2; marks.push({ id: t.s.id, what: "study", x, y, w: t.w, h: t.h });
    return `<g data-for="${t.s.id}" class="${kind(t.s)}">${box(p.eye, { x, y, w: t.w, h: t.h }, t.z, 0, { top: "tag", side: "sheet", edge: "edge" }, Math.min(back(t.s) + 1, 14))}${t.life ? person(x - 11, t.y, 8.5) : ""}${codeText(t.x, t.y + 4.5, t.s, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`; }).join("");
}
function words(eye: Eye, r: Room, zone: { x0: number; x1: number }, taken: Box[]): string {   // beside a study, where there is room: its topic and how often it came back, or its answer
  let svg = ""; const shift = (t: Tag): P => { const a = see(eye, under(eye, [t.x, t.y], t.z)); return [a[0] - t.x, a[1] - t.y]; }, mine: Box[] = r.tags.map((t) => { const [dx, dy] = shift(t); return { x: t.x - t.w / 2 - (t.life ? 26 : 2) + Math.min(0, dx), X: t.x + t.w / 2 + 2 + Math.max(0, dx), y: t.y - t.h / 2 - 2 + Math.min(0, dy), Y: t.y + t.h / 2 + 2 + Math.max(0, dy) }; }).concat(r.names), rank = (s: Study) => ["wait", "run", "done", "rest", "ended"].indexOf(s.state);
  for (const t of [...r.tags].sort((a, b) => rank(a.s) - rank(b.s))) { const n = back(t.s), o = open(t.s), b = n ? `back ${n}×` : "", ways: [string, string][] = o ? [[t.s.short, b], ["", b], ["", n ? `${n}×` : ""]] : t.s.state === "done" ? [[t.s.answer, ""], ["", b]] : [["", b]];
    out: for (const [strong, quiet] of ways) { if (!strong && !quiet) continue; const a = strong ? wide(strong, 12, o ? 600 : 500) : 0, w = a + (strong && quiet ? 5 : 0) + (quiet ? wide(quiet, 12) : 0);
      for (const [x, y] of [[t.x + t.w / 2 + 8 + Math.max(0, shift(t)[0]), t.y + 4], [t.x - t.w / 2 - 8 - w - (t.life ? 20 : 0) + Math.min(0, shift(t)[0]), t.y + 4], [Math.max(zone.x0, Math.min(zone.x1 - w, t.x - w / 2)), t.y + t.h / 2 + 15 + Math.max(0, shift(t)[1])]] as P[]) { const q = { x: x - 1.5, X: x + w + 1.5, y: y - 10, Y: y + 3 }; if (q.x < zone.x0 || q.X > zone.x1 || q.y < r.y + 4 || q.Y > r.y + r.h - 4 || hits(q, taken) || hits(q, mine)) continue;
        mine.push(q); svg += `<g data-for="${t.s.id}" class="${kind(t.s)}">${strong ? text(x, y, strong, { size: 12, weight: o ? 600 : 500, cls: o ? "red" : "" }) : ""}${quiet ? text(x + w - wide(quiet, 12), y, quiet, { size: 12, cls: "soft" }) : ""}</g>`; break out; } } }
  return svg;
}
function gate(r: Room, doorW: number): void {   // the door stands where the ways are
  const m = r.asks.length, w = Math.max(doorW, m * GAP + 10), mean = m ? sum(r.asks.map((t) => t.out)) / m : r.x + r.w / 2; r.door = { w, x: Math.max(r.x + 12 + w / 2, Math.min(r.x + r.w - 12 - w / 2, mean)) };
}
function wall(x0: number, x1: number, y: number, gaps: { x: number; w: number }[]): string {   // seen from above it is a black bar
  let svg = "", c = x0; for (const g of [...gaps].sort((a, b) => a.x - b.x)) { svg += rect("k", c, y - WALL / 2, Math.max(0, g.x - g.w / 2 - c), WALL); c = g.x + g.w / 2; } return svg + rect("k", c, y - WALL / 2, Math.max(0, x1 - c), WALL);
}
const leaf = (d: { x: number; w: number }, y: number, dir: number) => { const w = Math.min(d.w, 26), x = d.x - d.w / 2; return line("i", [[x, y], [x, y + dir * w * 0.7]]) + `<path class="f" d="M${x.toFixed(1)} ${(y + dir * w * 0.7).toFixed(1)}Q${(x + w * 0.75).toFixed(1)} ${(y + dir * w * 0.7).toFixed(1)} ${(x + w).toFixed(1)} ${y.toFixed(1)}"/>`; };
const way = (w: Way) => `<g data-for="${w.s.id}" class="need">${line("back", w.ps)}${line("wire", w.ps)}</g>`;
const boxes = (ws: Way[]): Box[] => ws.flatMap((w) => w.ps.slice(1).map((p, i) => { const q = w.ps[i]; return { x: Math.min(p[0], q[0]) - 3, X: Math.max(p[0], q[0]) + 3, y: Math.min(p[1], q[1]) - 3, Y: Math.max(p[1], q[1]) + 3 }; }));

// ---------- your room ----------
function card(s: State, x: Study, bx: number, by: number, w: number, h: number, q: string[], short: boolean, marks: Mark[]): string {
  marks.push({ id: x.id, what: "question", x: bx, y: by, w, h }); const t = short ? brief(waited(s, x)) : waited(s, x), one = q.length > 0 || h < 38, c = one ? bx + 13 : bx + w / 2 + 2, n = Math.min(4, Math.ceil(back(x) / 4)); let below = ""; for (let i = n; i > 0; i--) below += rect("sheet", bx + i * 1.3, by + i * 1.3, w, h);
  return `<g data-for="${x.id}" class="need">${below}${rect("paper w i", bx, by, w, h)}${rect("flag", bx, by, 5, h)}${codeText(c, by + (one ? 20 : 18), x, { size: 14, weight: 700, cls: "red", anchor: one ? "start" : "middle" })}${t ? text(one ? bx + w - 8 : c, by + (one ? 20 : 34), t, { size: 12, weight: 600, cls: "red", anchor: one ? "end" : "middle" }) : ""}${q.map((l, i) => text(bx + 13, by + 38 + i * 16, l, { size: 13, weight: 600 })).join("")}</g>`;
}
function you(s: State, x: number, y: number): string {
  const c = s.waiting.length ? "asked" : ""; return `<g class="${c}">${text(x, y - 18, "You", { size: 17, weight: 700, anchor: "middle", cls: "name" })}${rect("w i", x - 16, y + 7, 32, 11)}${rect("w i", x - 20, y - 6, 5, 20)}${rect("w i", x + 15, y - 6, 5, 20)}<ellipse class="you" cx="${x}" cy="${y + 1}" rx="15" ry="7.5"/>${circle("head", x, y, 6)}</g>`;
}
function wheel(s: State, x: number, y: number, r: number): string {
  const n = r > 18 ? 24 : 12, ray = (a: number, q: number): P => [x + Math.cos(a) * q, y + Math.sin(a) * q], all = Array.from({ length: n }, (_, i) => (i * 2 * Math.PI) / n), on = s.running.length > 0 && !s.stopped;
  return `<g class="${on ? "turns" : ""}">${circle("w o", x, y, r)}${circle("f", x, y, r * 0.86)}${lines("f", all.map((a): [P, P] => [ray(a, r * 0.3), ray(a, r * 0.86)]))}${lines("i", all.map((a): [P, P] => [ray(a, r), ray(a, r * 1.1)]))}${circle("w i", x, y, r * 0.3)}${circle("k", x, y, r * 0.09)}</g>`;
}
function ends(s: State, x: number, y: number, w: number, h: number, right: boolean): string {   // the runner on the left, the record on the right
  const all = right ? [["The record", 700], [plural(s.record.runs, "run"), 500], [s.record.data === null ? "" : plural(s.record.data, "data set"), 500], [`${money(s.record.month)} this month`, 500]] : [["The runner", 700], [s.stopped ? "is stopped" : "starts all work", 500], [`${s.queue.ready.toLocaleString("en-US")} can start`, 500], [`${s.queue.held.toLocaleString("en-US")} held`, 500]];
  const ls = (all as [string, Weight][]).filter(([t, b]) => t && wide(t, 12, b) <= w - 14), side = w > 190, tall = h >= ls.length * 15 + 50, n = tall || side ? ls.length : Math.min(ls.length, Math.floor((h - 8) / 14.5)), th = n * 15, r = Math.min(side ? h / 2 - 12 : (h - th - 18) / 2, side ? 44 : w / 2 - 14, 40);
  let svg = rect("g", x, y, w, h); if (s.stopped && !right) svg += lines("strike", Array.from({ length: Math.ceil((w + h) / 12) }, (_, i): [P, P] => { const c = i * 12; return [[x + Math.max(0, c - h), y + Math.min(h, c)], [x + Math.min(w, c), y + Math.max(0, c - w)]]; }));
  const ty = side ? y + (h - th) / 2 + 11 : y + h - th + 6, tx = side ? x + 2 * r + 30 : x + w / 2; if ((side || tall) && r > 12) { if (!right) svg += wheel(s, side ? x + r + 14 : x + w / 2, side ? y + h / 2 : y + r + 8, r); else { const k = side ? 4 : 5, bw = side ? (2 * r) / k - 4 : Math.min(15, (w - 20) / k - 3), bh = 2 * r, x0 = side ? x + 14 : x + w / 2 - (k * (bw + 3)) / 2, y0 = side ? y + h / 2 - r : y + 8; for (let i = 0; i < k; i++) { svg += rect("w i", x0 + i * (bw + 3), y0, bw, bh) + lines("f", Array.from({ length: Math.floor(bh / 3.4) - 1 }, (_, q): [P, P] => [[x0 + i * (bw + 3) + 1.5, y0 + 3.4 + q * 3.4 + ((q * 7 + i) % 3) * 0.5], [x0 + i * (bw + 3) + bw - 1.5, y0 + 3.4 + q * 3.4 + ((q * 7 + i) % 3) * 0.5]])); } } }
  const base = side || tall ? ty : y + (h - n * 14.5) / 2 + 11; ls.slice(0, n).forEach(([t, b], i) => { if (s.stopped && !right) svg += rect("g", (side ? tx : tx - wide(t, 12, b) / 2) - 3, base + i * 15 - 11, wide(t, 12, b) + 6, 15); svg += text(tx, base + i * (side || tall ? 15 : 14.5), t, { size: 12, weight: b, anchor: side ? "start" : "middle", cls: b === 700 ? "" : "soft" }); });
  return svg;
}
function title(s: State, w: number): { svg: string; w: number } {
  const h = headline(s), a = wide(h.waits, 19, 700), b = wide(h.runs, 14, 700), all = s.labs.flatMap((l) => l.studies), c = all.length ? `${count(all.filter((x) => x.state === "done").length)} of ${all.length} finished` : "", far = c && a + b + 32 + wide(c, 14) < w;
  return { w: far ? a + b + 30 + wide(c, 14) : a + b + 16, svg: text(0, 18, h.waits, { size: 19, weight: 700 }) + text(a + 16, 18, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" }) + (far ? text(a + b + 30, 18, c, { size: 14, cls: "soft" }) : "") };
}
function outside(ss: readonly Study[], x: number, y: number, min: number, h: number, marks: Mark[]): string {
  let c = x; return ss.map((o) => { const w = tagW(o, min); marks.push({ id: o.id, what: "study", x: c, y, w, h }); const g = `<g data-for="${o.id}" class="${o.state}">${rect("tag", c, y, w, h)}${codeText(c + w / 2, y + h / 2 + 4.5, o, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`; c += w + 6; return g; }).join("");
}

// ---------- the sheet ----------
function sheet(s: State, w: number, h: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], svg: string[] = [], L = s.labs.length, per = L <= 9 ? 3 : L <= 16 ? 4 : 5, R = Math.max(1, Math.ceil(L / per)), above = Math.max(1, Math.floor(R / 2)), waits = s.waiting.length, ttl = title(s, w), ow = sum(s.outside.map((o) => tagW(o, 33) + 6));
  const beside = ttl.w + 78 + ow <= w, orow: Study[][] = []; if (!beside) { let c = 1e9; for (const o of s.outside) { if (c + tagW(o, 33) + 6 > w - 60) { orow.push([]); c = 0; } orow[orow.length - 1].push(o); c += tagW(o, 33) + 6; } }
  const head = 31 + orow.length * 24; svg.push(ttl.svg); if (ow) { if (beside) svg.push(text(w - ow - 2, 17, "Outside", { size: 12, anchor: "end", cls: "soft" }), outside(s.outside, w - ow + 6, 3, 33, 18, marks)); else orow.forEach((r, i) => svg.push(i ? "" : text(0, 44, "Outside", { size: 12, cls: "soft" }), outside(r, 56, 30 + i * 24, 33, 18, marks))); }
  // rows of rooms; the ones next to your room open on it, the others on a corridor with passages between the rooms
  const base = Math.floor(L / R), more = L % R; let k = 0; const rowLabs = Array.from({ length: L ? R : 0 }, (_, i) => { const n = base + (i < more ? 1 : 0), ls = s.labs.slice(k, k + n); k += n; return ls; }), far = (i: number) => i < above - 1 || i > above, up = (i: number) => i < above;
  // your room: cards at both sides of you, the runner and the record at the ends
  const youW = 66, endMin = waits > 6 ? 90 : 122, gap = waits > 8 ? 5 : 9, bw = waits ? Math.max(40, Math.min(196, (w - youW - 2 * endMin - 22) / Math.max(2, waits + (waits > 1 ? waits % 2 : 1)) - gap)) : 0, map = new Map(studies(s).map((x) => [x.id, x])), ask = s.waiting.map((id) => wrap(map.get(id)?.question?.text || "", bw - 21, 13, 600)), tall = Math.max(0, ...ask.map((q) => q.length)), talk = tall > 0 && bw > 112 && tall <= (R < 3 || h > 600 ? 5 : 4) && ask.every((q) => q.every((l) => wide(l, 13, 600) <= bw - 18)), bh = !waits ? 74 : talk ? 32 + tall * 16 : 42, short = s.waiting.some((id) => wide(waited(s, map.get(id)!), 12, 600) > bw - 9);
  let crowded = false, laneU = waits ? 2 : 0, laneD = waits && R > 1 ? 2 : 0, corr = R > 2 ? 2 : 0, best: { svg: string; marks: Mark[]; h: number } | null = null;
  for (let pass = 0; pass < 5; pass++) {
    const ms: Mark[] = [], out: string[] = [], tu = 13 + laneU * GAP, td = 13 + laneD * GAP, hall = tu + bh + td, corrs = R - (R > 1 ? 2 : 1), corH = corrs > 0 ? 12 + corr * GAP : 0, RH = L ? Math.min(275, (h - head - WALL - 2 - hall - corrs * corH) / R) : 0, H = head + WALL / 2 + RH * R + hall + corrs * corH;
    const eye: Eye = { x: w / 2, y: (head + H) / 2 + 2, k: 0.942 }, plan: Plan = { eye, tag: crowded ? 32 : 33, tagH: RH < 150 ? 16.5 : 18 }, X0 = WALL / 2, X1 = w - WALL / 2, ys: number[] = []; let y = head + WALL / 2, hallY = 0; rowLabs.forEach((_, i) => { ys.push(y); y += RH; if (i === above - 1) { hallY = y; y += hall; } else if (i < R - 1) y += corH; }); if (!L) { hallY = y; y += hall; }
    // rooms with their width: the same for all of a row, unless one needs more
    const farAsks = (j: number) => sum(rowLabs.filter((_, i) => far(i) && up(i) === up(j)).flat().map((l) => l.studies.filter((q) => q.state === "wait").length)), rooms: Room[][] = rowLabs.map((ls, i) => { const pass_ = !far(i) && ((i === above - 1 && above > 1) || (i === above && R - above > 1)), gapW = pass_ ? Math.max(18, farAsks(i) * GAP + 10) : WALL - 1, full = X1 - X0 - gapW * (ls.length - 1), side = (j: number) => (j === 0 ? 34 : 9) + (j === ls.length - 1 ? 34 : 9), need = ls.map((l, j) => { const iw = full / ls.length - side(j), q = parts(plan, l, ys[i], RH, up(i), iw, l.studies.filter((v) => v.state === "wait").length); return least(l, Math.min(q.most, Math.max(q.most_, 1)), plan.tag) + side(j); }); if (sum(need) > full && plan.tag > 32) crowded = true; let ws = ls.map(() => full / ls.length);
      for (let t = 0; t < 4; t++) { const lack = sum(need.map((n, j) => Math.max(0, n - ws[j]))), rich = sum(need.map((n, j) => Math.max(0, ws[j] - n))); if (lack < 0.5 || !rich) break; ws = ws.map((v, j) => (v < need[j] ? need[j] : v - ((v - need[j]) * Math.min(lack, rich)) / rich)); }
      let x = X0; return ls.map((lab, j) => { const r: Room = { lab, x, y: ys[i], w: ws[j], h: RH, up: up(i), tags: [], door: { x: 0, w: 0 }, asks: [], svg: "", names: [] }; x += ws[j] + gapW; r.asks = lab.studies.filter((q) => q.state === "wait").map((q) => ({ s: q, x: 0, y: 0, w: 0, h: 0, z: 0, out: 0, life: false })); return r; }); });
    const zones = rooms.map((rs) => rs.map((r) => { const z = furnish(r, plan); r.asks = r.tags.filter((t) => t.s.state === "wait").sort((a, b) => a.out - b.out); gate(r, RH > 200 ? 30 : 22); return z; }));
    // ways: out of the door, for the far rooms along the corridor and through a passage, then to the card
    const ways: { s: Study; ps: P[]; x: number; up: boolean }[] = []; let corNeed = 0;
    rooms.forEach((rs, i) => { const dir = up(i) ? 1 : -1; const outs: { s: Study; x: number; ps: P[] }[] = []; for (const r of rs) { const m = r.asks.length, slots = r.asks.map((t, q) => ({ x: t.out, to: r.door.x + (q - (m - 1) / 2) * GAP })), ln = lanes(slots, GAP - 1), deep = Math.max(0, ...ln), edge = dir > 0 ? r.y + r.h : r.y; r.asks.forEach((t, q) => { const ly = edge - dir * (6 + (deep - ln[q]) * GAP); outs.push({ s: t.s, x: slots[q].to, ps: Math.abs(slots[q].to - t.out) < 0.6 ? [[t.out, t.y + dir * 4]] : [[t.out, t.y + dir * 4], [t.out, ly], [slots[q].to, ly]] }); }); }
      if (far(i) && outs.length) { const near = rooms[i + dir], ps = near.length > 1 ? near.slice(1).map((r, j) => (near[j].x + near[j].w + r.x) / 2) : [near[0].x + near[0].w + 8], pick = outs.map((o) => ps.reduce((a, b) => (Math.abs(b - o.x) < Math.abs(a - o.x) ? b : a))), to = outs.map((o, q) => { const same = pick.map((v, z) => (v === pick[q] ? z : -1)).filter((z) => z >= 0); return pick[q] + (same.indexOf(q) - (same.length - 1) / 2) * GAP; }), ln = lanes(outs.map((o, q) => ({ x: o.x, to: to[q] })), GAP - 1); corNeed = Math.max(corNeed, ...ln.map((v) => v + 1)); const edge = dir > 0 ? rooms[i][0].y + RH : rooms[i][0].y; outs.forEach((o, q) => { const ly = edge + dir * (8 + ln[q] * GAP); if (Math.abs(to[q] - o.x) > 0.6) o.ps.push([o.x, ly], [to[q], ly]); o.x = to[q]; }); }
      outs.forEach((o) => { ways.push({ s: o.s, ps: o.ps, x: o.x, up: up(i) }); }); });
    ways.sort((a, b) => a.x - b.x);
    // cards in the order in which the ways arrive
    const nl = waits === 1 ? (ways[0]?.x > w / 2 ? 0 : 1) : Math.ceil(waits / 2), nr = waits - nl, cw = bw + gap, cx = (i: number) => (i < nl ? w / 2 - youW / 2 - (nl - i) * cw : w / 2 + youW / 2 + gap + (i - nl) * cw), cy = hallY + tu; let nu = 0, nd = 0;
    for (const u of [true, false]) { const g = ways.map((q, i) => ({ q, i })).filter((z) => z.q.up === u); if (!g.length) continue; const xs = g.map(({ q, i }) => ({ x: q.x, to: Math.max(cx(i) + 12, Math.min(cx(i) + bw - 10, q.x)) })), ln = lanes(xs, GAP - 1), deep = Math.max(...ln) + 1; if (u) nu = deep; else nd = deep; g.forEach(({ q }, z) => { const ly = u ? hallY + 9 + ln[z] * GAP : hallY + hall - 9 - ln[z] * GAP, end = u ? cy : cy + bh; if (Math.abs(xs[z].to - xs[z].x) > 0.6) q.ps.push([xs[z].x, ly], [xs[z].to, ly]); q.ps.push([xs[z].to, end]); }); }
    // draw: floors first, then what stands on them, the cut of the walls last
    out.push(rect("w", X0, head, X1 - X0, y - head)); const f0 = see(eye, [X0, hallY]), f1 = see(eye, [X1, hallY + hall]); out.push(lines("h", Array.from({ length: Math.floor((f1[0] - f0[0]) / 46) }, (_, i): [P, P] => [[f0[0] + (i + 1) * 46, hallY], [f0[0] + (i + 1) * 46, hallY + hall]])), lines("h", [0.33, 0.66].map((q): [P, P] => [[X0, hallY + hall * q], [X1, hallY + hall * q]])), faces(eye, X0, hallY, X1 - X0, hall, "w"));
    out.push(...rooms.flat().map((r) => r.svg));
    // your desks, the ends
    const dw = 168, eL = Math.min(w / 2 - youW / 2 - (nl ? nl * cw : dw) - 12, 250), eR = Math.min(w / 2 - youW / 2 - (nr ? nr * cw + gap : dw) - 12, 250), top = Math.max(cy - 7, hallY + 5), low = Math.min(cy + bh + 9, hallY + hall - 5);
    const desk = (x0: number, x1: number) => out.push(box(eye, { x: x0, y: cy - 6, w: x1 - x0, h: bh + 12 }, 0.3, 0, { top: "w i", side: "d i", edge: "f" }));
    const eh = low - top, ey = top; if (eL >= 74) out.push(ends(s, X0 + 3, ey, eL, eh, false), line("cut", [[X0, ey - 1], [X0 + eL + 3, ey - 1], [X0 + eL + 3, ey + eh * 0.24]]), line("cut", [[X0 + eL + 3, ey + eh * 0.76], [X0 + eL + 3, ey + eh + 1], [X0, ey + eh + 1]])); if (eR >= 74) out.push(ends(s, X1 - 3 - eR, ey, eR, eh, true), line("cut", [[X1, ey - 1], [X1 - eR - 3, ey - 1], [X1 - eR - 3, ey + eh * 0.24]]), line("cut", [[X1 - eR - 3, ey + eh * 0.76], [X1 - eR - 3, ey + eh + 1], [X1, ey + eh + 1]]));
    if (waits && !nl) desk(w / 2 - youW / 2 - dw, w / 2 - youW / 2); if (waits && !nr) desk(w / 2 + youW / 2, w / 2 + youW / 2 + dw);
    if (nl) desk(cx(0) - 6, cx(nl - 1) + bw + 6); if (nr) desk(cx(nl) - 6, cx(waits - 1) + bw + 6);
    if (!waits) { for (const q of [-1, 1]) { const x0 = q < 0 ? w / 2 - youW / 2 - dw : w / 2 + youW / 2; desk(x0, x0 + dw); } out.push(text(w / 2 - youW / 2 - dw / 2, cy + bh / 2 + 5, L ? "Your desk is clear" : "There is no lab yet", { size: 14, weight: 700, anchor: "middle" }), rect("w i", w / 2 + youW / 2 + 22, cy + 8, 52, bh - 16), lines("h", Array.from({ length: 7 }, (_, i): [P, P] => [[w / 2 + youW / 2 + 29, cy + 17 + i * 6.5], [w / 2 + youW / 2 + (i % 3 ? 67 : 58), cy + 17 + i * 6.5]])), circle("w i", w / 2 + youW / 2 + 128, cy + 24, 11), circle("f", w / 2 + youW / 2 + 128, cy + 24, 7.5), line("o", [[w / 2 + youW / 2 + 86, cy + 20], [w / 2 + youW / 2 + 92, cy + 56]])); }
    out.push(you(s, w / 2, cy + bh / 2 + 7), ...ways.map(way));
    rooms.forEach((rs, i) => rs.forEach((r, j) => { const own = boxes(ways); out.push(put(r, plan, ms)); out.push(words(eye, r, zones[i][j], own)); }));
    // walls and doors
    rooms.forEach((rs, i) => { rs.forEach((r, j) => { const inner = r.up ? r.y + r.h : r.y; if (!r.asks.length) out.push(leaf(r.door, inner, r.up ? 1 : -1)); out.push(wall(r.x - WALL / 2, r.x + r.w + WALL / 2, inner, [r.door]), wall(r.x - WALL / 2, r.x + r.w + WALL / 2, r.up ? r.y : r.y + r.h, [])); for (const x of [r.x, r.x + r.w]) out.push(rect("k", x - WALL / 2 + (j && x === r.x && rooms[i][j - 1].x + rooms[i][j - 1].w > r.x - WALL ? -0.5 : 0), r.y - WALL / 2, WALL, r.h + WALL)); }); });
    out.push(rect("k", X0 - WALL / 2, head, WALL, y - head), rect("k", X1 - WALL / 2, head, WALL, y - head)); if (R === 1 || !L) out.push(wall(0, w, hallY + hall, [])); if (!L) out.push(wall(0, w, hallY, []));
    ways.forEach((q, i) => out.push(card(s, q.s, cx(i), cy, bw, bh, talk ? wrap(q.s.question!.text, bw - 21, 13, 600) : [], short, ms)));
    best = { svg: svg.join("") + out.join(""), marks: [...marks, ...ms], h: y + WALL / 2 + 1 }; const same = nu === laneU && nd === laneD && corNeed === corr && (!crowded || plan.tag < 33); laneU = Math.max(pass > 2 ? laneU : 0, nu); laneD = Math.max(pass > 2 ? laneD : 0, nd); corr = Math.max(pass > 2 ? corr : 0, corNeed); if (same) break;
  }
  return best!;
}

// ---------- a phone: room after room, each question at its own door ----------
function strip(s: State, w: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], svg: string[] = [], h = headline(s); svg.push(text(0, 20, h.waits, { size: 19, weight: 700 }), text(0, 41, h.runs, { size: 14, weight: 700, cls: !s.stopped && s.running.length ? "runs" : "" })); let y = 58;
  for (const lab of s.labs) {
    const m = lab.studies.filter((q) => q.state === "wait").length, inner = w - 2 * WALL - 8, most = Math.max(1, ...lab.stages.map((_, i) => lab.studies.filter((q) => q.stage === i).length)); let rows = 1; while (rows < most && least(lab, rows, 38) > inner * 0.93) rows++; rows = Math.max(rows, Math.min(most, 3));
    const named = Math.ceil(wide(lab.name, 13.5, 700) / inner) + (wide(lab.name, 13.5, 700) + wide(note(lab), 12) + 8 > inner - 8 ? 1 : 0), rh = 12 + named * 15 + 24 + 39 + rows * 31 + m * GAP + 14, eye: Eye = { x: w / 2, y: y + rh * 0.72, k: 0.93 }, r: Room = { lab, x: WALL / 2, y, w: w - WALL, h: rh, up: true, tags: [], door: { x: 0, w: 0 }, asks: Array.from({ length: m }, () => ({}) as Tag), svg: "", names: [] }, plan: Plan = { eye, tag: 38, tagH: 24 }, z = furnish(r, plan);
    r.asks = r.tags.filter((t) => t.s.state === "wait").sort((a, b) => a.out - b.out); gate(r, 26); if (m) r.door.x = Math.min(r.door.x, w - 40); const edge = y + rh, bx = 14 + m * 8, bw = w - bx - 7, ways: Way[] = [], cards: string[] = []; let by = edge + 16 + m * 6;
    const slots = r.asks.map((t, q) => ({ x: t.out, to: r.door.x + (q - (m - 1) / 2) * GAP })), ln = lanes(slots, GAP - 1), deep = Math.max(0, ...ln);
    [...r.asks].reverse().forEach((t, k) => { const i = m - 1 - k, ls = wrap(t.s.question!.text, bw - 21, 13, 600), bh = 30 + ls.length * 16, ly = edge - 6 - (deep - ln[i]) * GAP, l = 6 + i * 8, oy = edge + 9 + i * 6; ways.push({ s: t.s, ps: [[t.out, t.y + 4], [t.out, ly], [slots[i].to, ly], [slots[i].to, oy], [l, oy], [l, by + 15], [bx, by + 15]] }); cards.push(card(s, t.s, bx, by, bw, bh, ls, false, marks)); by += bh + 11; });
    svg.push(r.svg, ...ways.map(way), put(r, plan, marks), words(eye, r, z, boxes(ways)), m ? "" : leaf(r.door, edge, 1), wall(0, w, y, []), wall(0, w, edge, [r.door]), rect("k", 0, y, WALL, rh), rect("k", w - WALL, y, WALL, rh), ...cards); y = m ? by + 14 : edge + 30;
  }
  if (!s.labs.length) { svg.push(rect("g", WALL / 2, y, w - WALL, 84), text(w / 2, y + 47, "There is no lab yet", { size: 14, anchor: "middle", cls: "soft" }), wall(0, w, y, []), wall(0, w, y + 84, [{ x: w / 2, w: 30 }]), rect("k", 0, y, WALL, 84), rect("k", w - WALL, y, WALL, 84)); y += 104; }
  if (s.outside.length) { svg.push(text(0, y + 6, "Outside the factory", { size: 14, weight: 700 })); const per = Math.max(1, Math.floor(w / 56)); for (let i = 0; i < s.outside.length; i += per) { svg.push(outside(s.outside.slice(i, i + per), 1, y + 16, 40, 24, marks)); y += 34; } y += 20; }
  const half = (w - 10) / 2; for (const q of [false, true]) { const x = q ? half + 10 : 0; svg.push(ends(s, x + 2, y, half - 4, 140, q), rect("cut", x + 2, y, half - 4, 140)); } y += 142;
  return { h: y + 2, svg: svg.join(""), marks };
}

const draw: Draw = (s: State, size: Size) => {
  const h = headline(s), label = `${h.waits}. ${h.runs}. The factory from above with its roof off: each lab is one room, your room is in the middle.`;
  if (size.phone) return { ...strip(s, size.w), label };
  const k = size.w > 1200 ? 1.3 : 1, d = sheet(s, size.w / k, size.h / k);
  return { h: d.h * k, label, svg: k === 1 ? d.svg : `<g transform="scale(${k})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) };
};
export default draw;
