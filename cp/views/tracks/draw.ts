// Tracks: each lab is a block with a bar in its colour, the names of its stages below it, and a row for each open project. A thick line
// goes as far as the work is done, and a small room at its end stands at the stage where the project is now.
import { codeWide, back, nameOf, tile, tilesWide, teamsSay, teamsWord, chip, chipWide, costWord, counts, crews, endings, esc, hatching, headline, inOrder, key, kind, nameplate, none, pen, ringWide, span, stateWord, wide, wrap, type Chip, type Crew, type Door, type Draw, type Mark, type Pen, type Size, type State, type Study } from "../kit.ts";

type Mode = { row: number; bar: number; names: number; gap: number; one: boolean };   // heights. one: what has no row of its own gets small: the finished ones stand beside the names of the stages, or share one lane with the older open ones
const MODES: Mode[] = [{ row: 30, bar: 25, names: 21, gap: 10, one: false }, { row: 28, bar: 24, names: 20, gap: 8, one: false }, { row: 26, bar: 23, names: 19, gap: 6, one: false }, { row: 25, bar: 23, names: 18, gap: 6, one: true }, { row: 24, bar: 22, names: 18, gap: 5, one: true }, { row: 23, bar: 21, names: 18, gap: 4, one: true }, { row: 22, bar: 21, names: 18, gap: 4, one: true }];
const MOST = 6, COST = 48, SAYS = ["The line shows the work that is done. The room at its end is the stage where the project stands now.", "The line is work that is done. The room at its end is the stage now.", "Line: work done. Room: the stage now."], NONE = "Each lab gets a block here, with a row for each project.";
const label = (s: State) => { const h = headline(s); return `The labs with the stages of their work, and a row for each project with a line up to its stage. ${h.waits}. ${h.runs}.`; };
const time = (s: State, x: Study) => (x.state === "wait" && x.since ? span(s.now - x.since) : "");
const roomWide = (x: Study, t: string) => wide(stateWord(x), 13, 700) + (t ? wide(t, 13) + 5 : 0) + (back(x) ? ringWide(x) + 8 : 0) + (x.state === "run" ? 12 : 0) + 15;
const quiet = (c: Crew) => !c.key || !c.open.some((x) => x.state === "wait" || x.state === "run") && !c.busy;   // nothing waits and nothing works: the lab is one bar
const titleOf = (c: Crew) => (c.note ? `${c.name}, ${c.note}` : c.name);

// The columns belong to a list of stages, not to a lab, so a stage stands at the same place in all labs that have it. The names stand on
// one line. When there are too many, only the stage of an open project and the one after it have their names, the others their numbers.
type Cols = { at: number[]; names: (c: Crew) => { t: string; full: boolean }[] };
function columns(s: State, cs: { c: Crew; act: Study[] }[], left: number, W: number): Cols {
  const all = cs[0].c.stages.slice(0, -1).map((g) => g.name), room = W - left - COST, on = (act: Study[], i: number) => act.some((x) => x.stage === i || x.stage === i - 1); let w = all.map((t) => wide(t, 13, 700) + 12), few = false;
  if (w.reduce((a, b) => a + b, 0) > room) { few = true; w = all.map((t, i) => Math.max(26, ...cs.map((q) => (on(q.act, i) ? wide(t, 13, 700) + 12 : 0)))); }
  const need = all.map((_, i) => Math.max(0, ...cs.flatMap((q) => q.act.filter((x) => x.stage === i).map((x) => roomWide(x, time(s, x)) + 6)))); for (let i = all.length - 1, sum = 0; i >= 0; i--) { sum += w[i]; if (need[i] > sum) { w[i] += need[i] - sum; sum = need[i]; } }
  const sum = w.reduce((a, b) => a + b, 0), k = sum > room ? room / sum : 1, more = sum < room ? (room - sum) / (w.length || 1) : 0; let x = left; const at = w.map((v) => { const a = x; x += v * k + more; return a; });
  return { at, names: (c) => all.map((t, i) => { const act = cs.find((q) => q.c === c)?.act || [], full = !few || on(act, i); return { t: full ? t : String(i + 1), full }; }) };
}
type Lane = { how: Chip; lines: { x: Study | null; t: string; at: number; w: number }[][] };   // x: a project, or null where the title of a group stands
type Group = [title: string, xs: Study[]];
function lay(c: Crew, gs: Group[], how: Chip, from: number, to: number, end: string): Lane {   // small plates beside each other, each group behind its title
  const lines: Lane["lines"] = [[]]; let at = from;
  for (const [t, xs] of gs) xs.forEach((x, i) => { const w = Math.max(24, chipWide(x, how, end, c.stages[x.stage]?.name)), tw = !i && t ? wide(t, 13, 600) + 12 : 0, air = !i && t && at > from ? 12 : 0; if (at > from && at + air + tw + w > to) { lines.push([]); at = from; } else at += air; if (tw) { lines[lines.length - 1].push({ x: null, t, at, w: tw - 12 }); at += tw; } lines[lines.length - 1].push({ x, t: "", at, w }); at += w + 6; });
  return { how, lines };
}
const one = (l: Lane, to: number) => l.lines.length === 1 && l.lines[0].every((z) => z.at + z.w <= to);
const WAYS: Chip[] = ["full", "says", "name", "code", "bare"];
function lane(c: Crew, gs: Group[], from: number, to: number, end: string, crowd: boolean): Lane {   // with all they can say when that needs one line, else always with their names
  const ways = WAYS.map((h) => lay(c, gs, h, from, to, end)); return ways.find((l, i) => one(l, to) && (crowd || i < 3)) || ways[crowd ? 4 : 2];
}
type Block = { c: Crew; act: Study[]; top: Lane | null; lanes: Lane[]; fold: boolean; names: number; h: number };   // top: the finished ones at the left of the names of the stages
const live = (x: Study) => x.state === "wait" || x.state === "run";
function block(c: Crew, tracks: number, m: Mode, W: number, left: number): Block {
  const end = c.stages[c.stages.length - 1]?.name || "", closed: Group[] = endings(c.rest, end), brief: Group[] = endings(c.rest, end, true);   // what ended early stands hatched behind the finished ones
  if (quiet(c)) { const from = Math.max(left, wide(titleOf(c), 14, 700) + 60), l = lane(c, [["", [...c.open, ...c.rest]]], from, W - (c.key ? Math.max(...counts(c).map((t) => wide(t, 12))) + 22 : 8), end, m.one); return { c, act: [], top: null, lanes: [l], fold: true, names: 0, h: Math.max(28, l.lines.length * (m.row - 1) + 4) }; }
  const act = c.open.slice(0, tracks), old = c.open.slice(tracks), also: Group[] = old.length ? [[`${act.length ? "Also open" : "Open"}, ${old.length}`, old]] : [], t = m.one && act.length && closed.length ? ([[closed, "name"], [closed, "bare"], [brief, "bare"]] as [Group[], Chip][]).map(([g, h]) => lay(c, g, h, 10, left - 8, end)).find((l) => one(l, left - 8)) : null, gs = [...also, ...(t ? [] : closed)];
  const lanes = m.one ? (gs.length ? [lane(c, gs, 10, W - 8, end, true)] : []) : [also, closed].filter((g) => g.length).map((g) => lane(c, g, 10, W - 8, end, false)), names = act.length ? (t ? Math.max(20, m.names) : m.names) : 0;
  return { c, act, top: t || null, lanes, fold: false, names, h: m.bar + names + act.length * m.row + lanes.reduce((a, f) => a + f.lines.length * m.row, 0) + 2 };
}
function plan(cs: Crew[], W: number, H: number, left: number): { m: Mode; bs: Block[] } | null {
  const last = MODES[MODES.length - 1], high = (bs: Block[], m: Mode) => bs.reduce((a, b) => a + b.h + m.gap, -m.gap), k = cs.map((c) => Math.max(Math.min(MOST, c.open.length), c.open.filter(live).length));
  for (const m of MODES) { const bs = cs.map((c, i) => block(c, k[i], m, W, left)); if (high(bs, m) <= H) return { m, bs }; }
  // the oldest rows become small plates, what waits or works last
  for (const bs = cs.map((c, i) => block(c, k[i], last, W, left)); ; ) { if (high(bs, last) <= H) return { m: last, bs }; let at = -1; const cost = (i: number) => (!bs[i].fold && k[i] ? (live(cs[i].open[k[i] - 1]) ? 0 : 100) + k[i] : -1); k.forEach((_, i) => { if (cost(i) > 0 && (at < 0 || cost(i) > cost(at))) at = i; }); if (at < 0) return null; k[at]--; bs[at] = block(cs[at], k[at], last, W, left); }
}
// more than one team: the line starts with a piece for each team that is done, before the first stage of the present one, and ends with an open piece for each later one
const EDGE = 16, legs = (x: Study, at: "past" | "later") => (x.teams || []).filter((l) => l.state === at), ahead = (x: Study) => (legs(x, "past").length ? tilesWide(legs(x, "past"), EDGE) + 8 : 0), after = (x: Study) => (legs(x, "later").length ? tilesWide(legs(x, "later"), EDGE) + 8 : 0);
const room1 = (x: Study, code: number, name: string) => code + wide(name, 13, 500) + ahead(x) + (x.teams ? wide(teamsWord(x), 12) + 12 : 0) + 24, team = (p: Pen, l: Parameters<typeof tile>[0], X: number, mid: number) => { const b = p.box(X, mid - EDGE / 2, EDGE, EDGE); return tile(l, b.x, b.y, b.w); };
// one project: its name at the left, its line, solid because that work is done (only the last piece before the room of a working one moves), and the room that says how it stands in the column of its stage
function track(s: State, p: Pen, x: Study, y: number, m: Mode, at: number[], left: number, W: number, code: number): string {
  const mid = y + m.row / 2, b = mid + 4.6, most = W - COST - left - 4, t = roomWide(x, time(s, x)) <= most ? time(s, x) : "", w = roomWide(x, t), X = Math.min((at[x.stage] ?? left) + 3, W - COST - after(x) - w), high = Math.min(20, m.row - 8), from = left + 4 - ahead(x), name = nameOf(x, left - code - 14 - ahead(x)), note = teamsWord(x); let o = p.r(2.5, y + 1.5, W - 5, m.row - 3, "lane1") + p.t(10, b, x.code, 13, 700, "code") + p.t(10 + code, b, name, 13, 500, "topic") + (note && 10 + code + wide(name, 13) + 10 + wide(note, 12) < from - 6 ? p.t(from - 8, b, note, 12, 500, "quiet", "end") : "");
  if (x.stage || ahead(x)) { const live = x.state === "run" && x.stage > 0, cut = live ? Math.max(left + 4, X - 26) : X; o += p.h(from, cut, mid, "lane") + (live ? p.h(cut + 5, X, mid, "lane going flows") : ""); } o += p.r(X, mid - high / 2, w, high, "card"); let xx = X + 7;
  if (x.state === "run") { o += p.r(xx, b - 8, 7, 7, "now beats"); xx += 12; } o += p.t(xx, b, stateWord(x), 13, 700, "state"); xx += wide(stateWord(x), 13, 700) + 5; if (t) { o += p.t(xx, b, t, 13); xx += wide(t, 13) + 5; } if (back(x)) o += p.ring(xx + 3, b, back(x), "state");
  if (x.teams) o += `<g>${legs(x, "past").map((l, i) => team(p, l, from + i * (EDGE + 2), mid)).join("")}${legs(x, "later").map((l, i) => team(p, l, W - COST - after(x) + 6 + i * (EDGE + 2), mid)).join("")}<title>${esc(teamsSay(x))}</title></g>`;
  return `<g data-for="${x.id}" class="room track ${kind(x)}">${o}${p.t(W - 10, b, costWord(x), 12, 500, "quiet", "end")}</g>`;
}
const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s, NONE, label(s)); if (size.phone) return phone(s, size);
  const cs = crews(s), few = cs.reduce((a, c) => a + c.studies.length, 0), us = size.name === "large" ? [1.7, 1.5, 1.3, 1.15, 1] : few < 9 ? [1.25, 1.12, 1] : [1], M = 2, xs = cs.filter((c) => !quiet(c)).flatMap((c) => c.open), code = Math.max(...xs.map((x) => wide(x.code, 13, 700)), 20) + 9; let u = 1, got: ReturnType<typeof plan> = null, W = 0, left = 0, low = 0;
  for (const v of us) { u = v; W = (size.w - 2 * M) / u; left = Math.min(W * 0.3, Math.max(...xs.map((x) => room1(x, code, x.short)), 144)); const long = Math.min(W * 0.4, Math.max(...xs.map((x) => room1(x, code, nameOf(x, Infinity))), left)), names = Math.max(0, ...cs.filter((c) => !quiet(c)).map((c) => c.stages.slice(0, -1).reduce((a, g) => a + wide(g.name, 13, 700) + 12, 0))); const beside = Math.min(W * 0.34, Math.max(0, ...cs.filter((c) => !quiet(c) && c.rest.length).map((c) => { const l = lay(c, endings(c.rest, c.stages[c.stages.length - 1]?.name || "", true), "bare", 10, W).lines[0].at(-1)!; return l.at + l.w + 9; }))); if (names <= W - long - COST - 20) left = long; if (beside > left && names <= W - beside - COST) left = beside;   // whole titles, and the finished ones beside the names of the stages, when these keep their room
    low = key(s, pen(u, M), SAYS, 0, 0, W, size.id).h + 2; got = plan(cs, W, (size.h - 2 * M) / u - low, left); if (got && !got.m.one) break; }
  if (!got) return { h: 40, label: label(s), svg: "", marks: [] };
  const { m, bs } = got, p = pen(u, M), marks: Mark[] = [], doors: Door[] = [], id = size.id, same = (c: Crew) => c.stages.map((g) => g.name).join("|"), cols = new Map<string, Cols>(); for (const b of bs) if (!b.fold && !cols.has(same(b.c))) cols.set(same(b.c), columns(s, bs.filter((q) => !q.fold && same(q.c) === same(b.c)), left, W));
  let y = M / u, o = hatching(id) + key(s, p, SAYS, 0, y, W, id).svg; y += low;
  for (const b of bs) { const y0 = y, end = b.c.stages[b.c.stages.length - 1]?.name || "", bar = b.fold ? b.h : m.bar; let g = p.r(0, y, W, b.h, "bed"), front = "", old = "";
    const small = (q: Block, f: Lane, Y: number, row: number, air: number): number => { for (const l of f.lines) { for (const z of l) { if (!z.x) { old += p.t(z.at, Y + row / 2 + 4.6, z.t, 13, 600); continue; } const box = { id: z.x.id, ...p.box(z.at, Y + air - 1, z.w, row - 2 * air + 2) }; old += chip(p, z.x, z.at, Y + air, z.w, row - 2 * air, f.how, end, id, q.c.stages[z.x.stage]?.name); marks.push({ ...box, what: "study" }); if (z.x.state === "wait") { marks.push({ ...box, what: "question" }); doors.push({ id: z.x.id, x: box.x, y: box.y + box.h / 2, lane: box.y + box.h / 2 }); } } Y += row; } return Y; };
    if (b.act.length) { const { at, names } = cols.get(same(b.c))!, ns = names(b.c); y += bar; g += p.r(0, y, W, b.names, "hall"); if (b.top) small(b, b.top, y, b.names, 1); ns.forEach((q, i) => { const on = b.act.some((x) => x.stage === i); g += `<g>${p.t(at[i] + 4, y + Math.min(b.names / 2 + 4.6, b.names - 6), q.t, q.full ? 13 : 12, on ? 700 : 500, on ? "" : "quiet")}<title>${esc(b.c.stages[i].name)}</title></g>`; if (i) g += p.v(at[i], y + b.names, y + b.names + b.act.length * m.row, "thin"); }); y += b.names;
      for (const x of b.act) { g += p.h(0, W, y, "thin"); front += track(s, p, x, y, m, at, left, W, code); const box = { id: x.id, ...p.box(3, y + 0.5, W - 6, m.row) }; marks.push({ ...box, what: "study" }); if (x.state === "wait") { marks.push({ ...box, what: "question" }); doors.push({ id: x.id, x: box.x, y: box.y + box.h / 2, lane: box.y + box.h / 2 }); } y += m.row; } } else y += b.fold ? Math.max(0, (b.h - b.lanes[0].lines.length * (m.row - 1)) / 2) : bar;
    for (const f of b.lanes) { const row = b.fold ? m.row - 1 : m.row; if (!b.fold) g += p.r(1.5, y, W - 3, f.lines.length * row, "shelf") + p.h(0, W, y, "rule"); y = small(b, f, y, row, row > 22 ? 3 : 2); }
    y = y0 + b.h; const wideBar = b.fold ? b.lanes[0].lines[0][0].at - 8 : W, says = counts(b.c), say = b.fold && b.c.key ? p.t(W - 10, y0 + b.h / 2 + 4.4, says[0], 12, 500, "quiet", "end") : "";
    o += `<g${b.c.key ? ` data-for="lab:${b.c.key}"` : ""} class="block">${g}${front}<g class="old">${old}</g>${say}${p.r(0, y0, W, b.h, "frame")}${nameplate(p, b.c, 0, y0, wideBar, bar, b.fold ? 14 : 15, [titleOf(b.c)], !b.fold)}</g>`; if (b.c.key) marks.push({ id: `lab:${b.c.key}`, what: "lab", ...p.box(0, y0, wideBar, bar) }); y += m.gap; }
  return { h: (y - m.gap) * u + M, label: label(s), svg: o, marks: inOrder(s, marks), doors };
};
// a phone: each project has its name, and below it a bar with one part for each stage
function phone(s: State, size: Size): ReturnType<Draw> {
  const M = 2, W = size.w - 2 * M, p = pen(1, M), marks: Mark[] = [], id = size.id, l = key(s, p, ["The bar shows how many of its stages are done."], 0, M, W, id, false, true); let y = M + l.h + 4, o = hatching(id) + l.svg;
  for (const c of crews(s)) { const y0 = y, title = wrap(titleOf(c), W - 40, 15, 700), head = title.length * 16 + 28 - (c.key ? 0 : 17), end = c.stages[c.stages.length - 1]?.name || ""; let g = "", front = ""; y += head;
    for (const x of c.open) { const k = Math.max(1, c.stages.length - 1), stage = c.stages[x.stage]?.name || "", b = y + 18, t = time(s, x), says = roomWide(x, t), three = wide(stage, 12) + 118 + says > W - 14, h = three ? 66 : 48; let q = p.code(9, b, x, 14) + p.t(17 + codeWide(x, 14), b, nameOf(x, W - 26 - codeWide(x, 14) - 8 - wide(costWord(x), 12) - 10), 13, 500, "topic") + p.t(W - 9, b, costWord(x), 12, 500, "quiet", "end");
      for (let i = 0; i < k; i++) q += p.r(9 + (i * 96) / k, b + 13, 96 / k - 2, 6, i < x.stage ? "past" : "next") + (i === x.stage ? p.r(9 + (i * 96) / k, b + 13, (96 / k - 2) / 2, 6, "here") : ""); q += p.t(113, b + 20, stage, 12, 500, "quiet"); const yy = three ? b + 39 : b + 20; let xx = three ? 9 : W - says + 6;
      if (x.state === "run") { q += p.r(xx, yy - 8, 7, 7, "now beats"); xx += 12; } q += p.t(xx, yy, stateWord(x), 13, 700, "state"); xx += wide(stateWord(x), 13, 700) + 5; if (t) { q += p.t(xx, yy, t, 13); xx += wide(t, 13) + 5; } if (back(x)) q += p.ring(xx + 3, yy, back(x), "state");
      front += `<g data-for="${x.id}" class="room ${kind(x)}">${p.r(1.5, y + 0.5, W - 3, h - 1, "ground")}${q}</g>`; g += p.h(0, W, y, "thin"); const box = { id: x.id, x: M + 2, y: y + 1, w: W - 4, h: h - 2 }; marks.push({ ...box, what: "study" }); if (x.state === "wait") marks.push({ ...box, what: "question" }); y += h; }
    if (c.rest.length) { if (c.key) { g += p.h(0, W, y, "rule") + p.t(9, y + 19, endings(c.rest, end).map(([t], i) => (i ? t[0].toLowerCase() + t.slice(1) : t)).join("; "), 13, 600); y += 27; } else y += 5; const lines: { x: Study; at: number; w: number }[][] = [[]], how = (x: Study): Chip => (["full", "says", "name"] as Chip[]).find((q) => chipWide(x, q, end) <= W - 18) || "code"; let at = 0; for (const x of c.rest) { const w = chipWide(x, how(x), end); if (at && at + w > W - 18) { lines.push([]); at = 0; } lines[lines.length - 1].push({ x, at, w }); at += w + 6; }
      for (const l of lines) { for (const q of l) { front += chip(p, q.x, 9 + q.at, y, q.w, 26, how(q.x), end, id); marks.push({ id: q.x.id, what: "study", x: M + 9 + q.at, y, w: q.w, h: 26 }); } y += 31; } y += 3; }
    o += `<g${c.key ? ` data-for="lab:${c.key}"` : ""} class="block">${p.r(0, y0, W, y - y0, "bed")}${g}${front}${p.r(0, y0, W, y - y0, "frame")}${nameplate(p, c, 0, y0, W, head, 15, title, true, true)}</g>`; if (c.key) marks.push({ id: `lab:${c.key}`, what: "lab", x: M, y: y0, w: W, h: head }); y += 12; }
  return { h: y - 10 + M, label: label(s), svg: o, marks: inOrder(s, marks) };
}
export default draw;
