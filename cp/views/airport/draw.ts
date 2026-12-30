// Airport, seen from above. Every lab is a pier, every stage a gate, every study a plane, and you sit in the tower. See README.md in this folder.
import { back, esc, headline, longest, n, plural, studies, text, wide, wrap, type Draw, type Lab, type Mark, type Size, type State, type Study } from "../kit.ts";
import { age, bend, clamp, counts, kind, line, live, paper, path, person, poly, range, rect, ring, say, sheet, sheetFits, sum, tag, tagW, thick, tight, urgent, type Sheet, type Word } from "./base.ts";
import { drawn, more, waitMore, whole } from "./fold.ts";

const LH = 14, LANE = 3.6, BRIDGE = 7;
const long = (s: Study) => tagW(s) + 30;   // length of a plane

// ---------- a plane at its gate, with its nose at x. dir 1: the nose points to the left ----------
function plane(s: Study, x: number, y: number, dir: number, wing: number, phone: boolean, marks: Mark[]): string {
  const L = long(s), P = (u: number, v: number) => `${n(x + dir * u)} ${n(y + v)}`, a = 15 + (L - 55) * 0.4, e = 8 + wing, sw = 6 + wing * 0.62, h = phone ? 13 : 9; marks.push({ id: s.id, what: "study", x: dir > 0 ? x : x - L, y: y - h, w: L, h: h * 2 });
  const half = (q: number) => path("wing", `M${P(a, 7 * q)}L${P(a + sw, e * q)}H${n(x + dir * (a + sw + 4.5))}L${P(a + 17, 7 * q)}Z`) + path("wing", `M${P(L - 11, 3 * q)}L${P(L - 3.5, Math.min(11, e) * q)}H${n(x + dir * L)}L${P(L - 3, 2 * q)}Z`) + (wing > 8 ? path("jet", `M${P(a + sw * 0.42 - 3.5, (7.6 + wing * 0.42) * q)}h${dir * 6}`) : "");
  return `<g data-for="${s.id}" class="${kind(s)}">${bare(s) ? `<title>${esc(s.short.slice(1))}</title>` : ""}${half(-1)}${half(1)}${path("hull", `M${P(9, -7.5)}Q${P(1, -6.5)} ${P(0, 0)}Q${P(1, 6.5)} ${P(9, 7.5)}H${n(x + dir * (L - 19))}Q${P(L - 8, 6)} ${P(L, 1)}V${n(y - 1)}Q${P(L - 8, -6)} ${P(L - 19, -7.5)}Z`)}${text(x + dir * (8 + (L - 27) / 2), y + 4.3, tag(s), { size: 12, weight: s.state === "ended" ? 500 : 700, anchor: "middle" })}</g>`;
}
function up(s: Study, x: number, y: number, k: number): string {   // a plane on the runway, its nose up. y is the nose, k its size: 1 is 30 high
  const P = (u: number, v: number) => `${n(x + u * k)} ${n(y + v * k)}`;
  return path("wing", `M${P(-2.6, 10)}L${P(-15, 18)}V${n(y + 20.5 * k)}L${P(-2.6, 17)}ZM${P(2.6, 10)}L${P(15, 18)}V${n(y + 20.5 * k)}L${P(2.6, 17)}ZM${P(-1.6, 24)}L${P(-6, 27.5)}V${n(y + 29.5 * k)}L${P(0, 28)}L${P(6, 29.5)}V${n(y + 27.5 * k)}L${P(1.6, 24)}Z`) + path("hull", `M${P(0, 0)}Q${P(2.8, 2)} ${P(2.8, 7)}V${n(y + 20 * k)}L${P(0, 29)}L${P(-2.8, 20)}V${n(y + 7 * k)}Q${P(-2.8, 2)} ${P(0, 0)}Z`);
}
const loops = (k: number) => (k ? Math.min(13, 4 + Math.min(k, 7) * 1.3) : 0);   // half the width of the loops that a plane flew because it was sent back

// ---------- one pier: how much room its gates need ----------
type Label = { words: { t: string; b: boolean }[]; r: number };
type Row = { l: Study | null; r: Study | null };
type Gate = { i: number; rows: Row[]; high: number[]; h: number };
type Mode = { level: number; lines: number; one: boolean; base: number };   // lines: for the name of a stage under its plane and for a topic; one: planes on one side only
type Plan = { mode: Mode; lab: Lab; w: number; pw: number; named: boolean; level: number; gates: Gate[]; need: number; at: number; far: [number, number]; name: string[]; note: string; head: number };   // at: left wall of the pier; far: where the lanes start on each side
// A project of several teams has no code: its plane carries the first letters of its name, and the name stands under it
const coded = (s: State): State => ({ ...s, labs: s.labs.map((l) => ({ ...l, studies: l.studies.map((v) => (v.code ? v : { ...v, code: (v.short || v.title).split(/\s+/).filter(Boolean).slice(0, 3).map((w) => w[0].toUpperCase()).join(""), short: `\u200b${v.short || v.title}` })) })) });
const bare = (s: Study | null) => !!s && s.short.startsWith("\u200b");
function label(s: Study, { level, lines }: Mode): Label | null {   // 3: all topics, 2: topics of what waits or works, 1: only how often it came back, 0: nothing
  const hot = live(s); if (!level || (level < 3 && !hot && !back(s))) return null; const top = (level > 2 || (level > 1 && hot)) && s.short && !bare(s) ? tight(s.short, lines, hot ? 13 : 12, hot ? 700 : 500) : [], words = [...top.map((t) => ({ t, b: true })), ...(back(s) ? [{ t: `${back(s)}× back`, b: false }] : [])];
  return words.length ? { words, r: loops(back(s)) } : null;
}
const labelW = (s: Study, v: Label | null) => (v ? 7 + (v.r ? v.r * 2 + 4 : 0) + Math.max(...v.words.map((q) => wide(q.t, q.b && live(s) ? 13 : 12, q.b && live(s) ? 700 : 500))) : 0);
const under = (lab: Lab, g: Row, named: boolean, m: Mode): string[] => (bare(g.r || g.l) ? tight((g.r || g.l)!.short.slice(1), 2) : []).concat(named || !(g.l && live(g.l)) && !(g.r && live(g.r)) ? [] : tight(lab.stages[(g.r || g.l)!.stage].name, Math.min(2, m.lines)));
function plan(lab: Lab, w: number, room: number, named: boolean, phone: boolean): Plan | null {   // the richest one that fits
  for (const level of [3, 2, 1, 0]) for (const base of phone ? [30] : level ? [27] : [27, 22]) for (const lines of [1, 2]) for (const one of [false, true]) { const p = attempt(lab, w, room, { level, lines, one, base }, named, phone); if (p) return p; } return null;
}
function attempt(lab: Lab, w: number, room: number, mode: Mode, named: boolean, phone: boolean): Plan | null {
  const N = Math.max(1, lab.stages.length - 1), pw = named ? longest(lab.stages.slice(0, N).map((g) => g.name), 12, 600) + 14 : 21, { base } = mode, gates: Gate[] = [], body = [0, 0], tail = [0, 0], calls = [0, 0]; if (pw > w - 60) return null;
  for (const i of range(N)) { const xs = lab.studies.filter((s) => s.stage === i).sort(urgent), rows: Row[] = [], alone = mode.one || xs.some(bare); for (let j = 0; j < xs.length; j += alone ? 1 : 2) { const [a, b] = [xs[j], (!alone && xs[j + 1]) || null]; rows.push(b || mode.one || live(a) ? { r: a, l: b } : { l: a, r: null }); }
    const high = rows.map((q) => { const v = [q.l, q.r].map((s) => (s ? label(s, mode) : null)), u = under(lab, q, named, mode); [q.l, q.r].forEach((s, k) => { if (!s) return; body[k] = Math.max(body[k], long(s), longest(u, 12)); tail[k] = Math.max(tail[k], labelW(s, v[k])); if (s.state === "wait") calls[k]++; }); return Math.max(base + u.length * 13 + (u.length ? 2 : 0), ...v.map((t) => (t ? Math.max(t.words.length * LH, t.r * 2) + 3 : 0))); });
    gates.push({ i, rows, high, h: rows.length ? sum(high) : named ? 15 : 9 }); }
  const side = [0, 1].map((k) => (body[k] ? BRIDGE + body[k] + (calls[k] ? 6 + (calls[k] - 1) * LANE : 0) + tail[k] : 5)), slack = w - pw - side[0] - side[1]; if (slack < (mode.level ? 7 : 1)) return null;
  const at = clamp(phone ? 128 - pw / 2 : side[0] + slack * 0.35, side[0], w - pw - side[1]), name = wrap(lab.name, w - 14, 14, 700), note = [lab.note, lab.busy ? "looks for ideas" : "", lab.studies.length || lab.note ? "" : "no study"].filter(Boolean).join(", "), head = name.length * 16 + (note ? 15 : 0) + 6; if (longest(name, 14, 700) > w - 12) return null;
  const need = sum(gates.map((g) => g.h)) + 26 + head; return need > room ? null : { mode, lab, w, pw, named, level: mode.level, gates, need, at, far: [body[0], body[1]], name, note, head };
}
type Call = { s: Study; x: number; root: number; k: number };   // a line that leaves the pier at x towards the terminal
function pier(p: Plan, x: number, root: number, dir: number, room: number, phone: boolean, marks: Mark[], calls: Call[], s: State): string {   // from the terminal at root away in the direction dir
  const { lab } = p, L = x + p.at, R = L + p.pw, free = room - p.need, gap = Math.min(phone ? 5 : 40, free / (p.gates.length + 0.5)), len = room - p.head - (phone ? 0 : 4), end = root + dir * len, cap = p.pw / 2 > 14 ? 9 : 11, top = Math.min(root, end), low = Math.max(root, end); let g = "", front = "", d = root + dir * (12 + gap * 0.25);
  g += path("pier", dir < 0 ? `M${n(L)} ${n(root)}V${n(top + cap)}Q${n(L)} ${n(top)} ${n(L + cap)} ${n(top)}H${n(R - cap)}Q${n(R)} ${n(top)} ${n(R)} ${n(top + cap)}V${n(root)}` : `M${n(L)} ${n(root)}V${n(low - cap)}Q${n(L)} ${n(low)} ${n(L + cap)} ${n(low)}H${n(R - cap)}Q${n(R)} ${n(low)} ${n(R)} ${n(low - cap)}V${n(root)}`);
  const mine: { s: Study; y: number; k: number }[] = [], park: { v: Study; x: number; y: number; k: number; most: number }[] = [];
  for (const q of p.gates) { const xs = q.rows.flatMap((r) => [r.r, r.l]).filter((v): v is Study => !!v), hot = xs.find(live), h = q.h + gap, y0 = dir > 0 ? d : d - h, mid = y0 + h / 2; if (q.i) g += line("joint", L + 3, d, R - 3, d);
    if (p.named) front += text((L + R) / 2, mid + 4.2, lab.stages[q.i].name, { size: 12, weight: hot ? 600 : 500, anchor: "middle", cls: hot ? "" : "soft" }); else if (q.h > 13 || gap > 5) front += text((L + R) / 2, mid + 4.2, String(q.i + 1), { size: 12, anchor: "middle", weight: hot ? 600 : 500, cls: hot ? "" : "soft" });
    if (!q.rows.length) g += line("bridge", L - 4, mid, L, mid) + line("bridge", R, mid, R + 4, mid);
    let y = y0 + gap / 2; q.rows.forEach((r, j) => { const u = under(lab, r, p.named, p.mode), hh = q.high[j], air = hh - u.length * 13 - (u.length ? 2 : 0), cy = y + air / 2;
      [r.l, r.r].forEach((v, k) => { if (!v) { g += k ? line("bridge", R, cy, R + 4, cy) : line("bridge", L - 4, cy, L, cy); return; } const out = k ? 1 : -1, wall = k ? R : L, nose = wall + out * BRIDGE; g += rect("arm", Math.min(wall, nose), cy - 2.5, BRIDGE, 5); park.push({ v, x: nose, y: cy, k, most: u.length ? air / 2 - 8.5 : 20 }); if (v.state === "wait") mine.push({ s: v, y: cy, k });
        const t = label(v, p.mode), hotK = p.gates.flatMap((e) => e.rows).filter((e) => (k ? e.r : e.l)?.state === "wait").length; if (!t) return; let tx = nose + out * (p.far[k] + (hotK ? 6 + (hotK - 1) * LANE : 0) + 7);
        if (t.r) { const m = Math.min(back(v), 7), c = kind(v); g += `<g data-for="${v.id}" class="${c}">${range(m).map((e) => { const rr = ((e + 1) / m) * (t.r - 3) + 3; return ring("loop", tx + out * rr, cy, rr); }).join("")}</g>`; tx += out * (t.r * 2 + 4); }
        front += t.words.map((e, i) => say({ x: tx, y: cy + 4.4 + (i - (t.words.length - 1) / 2) * LH, t: e.t, end: !k, size: e.b && live(v) ? 13 : 12, weight: e.b && live(v) ? 700 : 500, cls: e.b && live(v) ? (v.state === "wait" ? "red" : "blue") : live(v) ? "" : "soft" })).join(""); });
      if (u.length) { const k = r.r ? 1 : 0; front += u.map((t, i) => say({ x: k ? R + BRIDGE : L - BRIDGE, y: cy + air / 2 + 11 + i * 13, t, end: !k, weight: 600 })).join(""); } y += hh; });
    d += dir * h; }
  for (const v of park) { const near = Math.min(99, ...park.filter((q) => q !== v && q.k === v.k).map((q) => Math.abs(q.y - v.y))), out = Math.min(Math.abs(v.y - root), Math.abs(v.y - end) + p.head * 0.4) - 11; front = plane(v.v, v.x, v.y, v.k ? 1 : -1, clamp(Math.min(v.most, near / 2 - 9, out), 3.5, 19), phone, marks) + front; }
  for (const k of [0, 1]) mine.filter((v) => v.k === k).sort((a, b) => Math.abs(a.y - root) - Math.abs(b.y - root)).forEach((v, j) => { const out = k ? 1 : -1, nose = (k ? R : L) + out * BRIDGE, lx = nose + out * (p.far[k] + 6 + j * LANE); front += `<g data-for="${v.s.id}" class="need">${bend("call", [[nose + out * long(v.s), v.y], [lx, v.y], [lx, root]], 4, ` stroke-width="${thick(s, v.s)}"`)}</g>`; calls.push({ s: v.s, x: lx, root, k: dir }); });
  // the sign at the far end; on a phone it hangs in the terminal
  if (!phone) { const cx = (L + R) / 2, half = Math.max(longest(p.name, 14, 700), wide(p.note, 12)) / 2, mx = clamp(cx, x + half + 7, x + p.w - half - 7), y1 = dir < 0 ? end - p.head + 14 : end + 17; p.name.forEach((t, i) => { front += text(mx, y1 + i * 16, t, { size: 14, weight: 700, anchor: "middle" }); }); if (p.note) front += text(mx, y1 + p.name.length * 16 - 1, p.note, { size: 12, anchor: "middle", cls: "soft" }); }
  return g + front;
}
const ghost = (x: number, w: number, root: number, dir: number, len: number, words: boolean) => { const a = x + w / 2 - 34, y = root + dir * len; return path("ghost", `M${n(a)} ${n(root)}V${n(y - dir * 9)}Q${n(a)} ${n(y)} ${n(a + 9)} ${n(y)}H${n(a + 59)}Q${n(a + 68)} ${n(y)} ${n(a + 68)} ${n(y - dir * 9)}V${n(root)}`) + (words ? ["Room", "for a lab"].map((t, i) => text(x + w / 2, root + dir * len * 0.5 + i * 15 - 3, t, { size: 12, anchor: "middle", cls: "soft" })).join("") : ""); };

// ---------- the tower, and the runway with what is finished ----------
function tower(x: number, y: number, r: number, s: State): string {
  const hot = s.waiting.length > 0, oct = (q: number) => range(8).map((i): [number, number] => { const a = ((i + 0.5) * Math.PI) / 4; return [x + q * Math.cos(a), y + q * Math.sin(a)]; }), a = oct(r), b = oct(r * 0.82), c = oct(r * 0.7);
  return `<g class="tower${hot ? " hot" : ""}">${poly("base", oct(r + 5))}${poly("glass", a)}${poly("pane", b)}${range(8).map((i) => line("pane", b[i][0], b[i][1], c[i][0], c[i][1])).join("")}${poly("floor", c)}${person(x, y + r * 0.14, r * 0.68)}${text(x, y + r * 0.14 + 16, "You", { size: r > 38 ? 17 : 14, weight: 700, anchor: "middle", cls: hot ? "red" : "" })}</g>`;
}
function runway(s: State, x: number, W: number, y0: number, y1: number, strip: number, marks: Mark[], phone: boolean): string {
  const done = [...studies(s).filter((v) => v.state === "done")].sort((a, b) => b.last - a.last), all = studies(whole(s)).filter((v) => v.state === "done").length, cx = x + strip / 2, foot = y1 - 34, out = new Set(s.outside.map((v) => v.id)), rest = all > done.length ? wrap(more(all - done.length), W - x - strip - 13, 12) : []; let g = line("edge", x, y0, x, y1) + line("edge", x + strip, y0, x + strip, y1) + line("lamp", x + 4, y0, x + 4, y1) + line("lamp", x + strip - 4, y0, x + strip - 4, y1) + range(Math.floor((strip - 16) / 8)).map((i) => rect("key", x + 9 + i * ((strip - 18) / Math.floor((strip - 16) / 8)), foot + 6, 4, 22)).join("");
  g += text(x + strip + 12, foot + 14, "Taken off:", { size: 13, weight: 700 }) + text(x + strip + 12, foot + 29, all ? `${all} finished` : "none yet", { size: 12, cls: "soft" }) + rest.map((t, i) => text(x + strip + 12, y0 + 11 + i * 13, t, { size: 12, cls: "soft" })).join("");
  const top = y0 + 8 + rest.length * 12, pitch = Math.min(phone ? 40 : 92, (foot - 6 - top) / Math.max(1, done.length)), two = pitch < 24, step = two ? (foot - 6 - top) / Math.ceil(done.length / 2) : pitch, k = clamp((step - 4) / 30, 0.72, Math.min(1.35, (strip - 13) / 30)), used = step * (two ? Math.ceil(done.length / 2) : done.length), off = foot - 4 - used; if (two && step < 23) throw new Error("no room on this runway");
  done.forEach((v, i) => { const col = two ? i % 2 : 0, q = two ? Math.floor(i / 2) : i, y = off + (Math.ceil(done.length / (two ? 2 : 1)) - 1 - q) * step + (step - 30 * k) / 2, m = y + 15 * k, px = two ? x + strip * (col ? 0.72 : 0.28) : cx, tx = x + strip + 12, room = W - tx, c = tagW(v);
    marks.push({ id: v.id, what: "study", x: two ? tx - 4 + col * 46 : cx - 15 * k, y: m - Math.max(phone ? 12 : 9, Math.min(15 * k, step / 2 - 1)), w: two ? 44 : W - cx + 15 * k - 1, h: 2 * Math.max(phone ? 12 : 9, Math.min(15 * k, step / 2 - 1)) });
    let words = text(two ? tx + col * 46 : tx, m + 4.3, tag(v), { size: 12, weight: 700 }); if (!two) { const said = [v.answer, out.has(v.id) ? "(outside of the labs)" : ""].filter(Boolean), one = said.join(" "); if (one && c + 6 + wide(one, 12) <= room) words = text(tx, m + 4.3, tag(v), { size: 12, weight: 700 }) + text(tx + c + 6, m + 4.3, one, { size: 12 }); else if (one) for (const w of [said, [v.answer]]) { const ls = w.filter(Boolean).flatMap((t) => wrap(t, room, 12)); if ((ls.length + 1) * 13 <= step - 2 && longest(ls, 12) <= room) { const a = m + 4.3 - ls.length * 6.5; words = text(tx, a, tag(v), { size: 12, weight: 700 }) + ls.map((t, j) => text(tx, a + 13 * (j + 1), t, { size: 12 })).join(""); break; } const ln = wrap(v.answer, room - c - 6, 12); if (ln.length * 12.5 <= step - 1 && longest(ln, 12) <= room - c - 6) { words = text(tx, m + 4.3, tag(v), { size: 12, weight: 700 }) + ln.map((t, j) => text(tx + c + 6, m + 4.3 + (j - (ln.length - 1) / 2) * 12.5, t, { size: 12 })).join(""); break; } } }
    g += `<g data-for="${v.id}" class="done">${up(v, px, y, k)}${words}</g>`; });
  // the dashes in the middle, where no plane stands
  for (let y = off - (s.stopped ? 70 : 14); y > y0 + 4; y -= 26) g += line("dash", cx, y, cx, y - 13); if (s.stopped) { const m = done.length && off - y0 < 60 ? foot + 17 : Math.max(y0 + 34, off - 34), r = m > foot ? 15 : Math.min(24, strip / 2 - 6); g += path("shut", `M${n(cx - r)} ${n(m - r)}L${n(cx + r)} ${n(m + r)}M${n(cx + r)} ${n(m - r)}L${n(cx - r)} ${n(m + r)}`); }
  return g;
}
// the tasks: small carts, a filled one can start
function carts(s: State, x: number, y: number, w: number, h: number): string {
  const all = s.queue.ready + s.queue.held; if (!all || h < 30) return ""; const per = Math.floor(w / 12), rows = Math.min(Math.floor((h - 20) / 13), Math.ceil(all / per)), shown = Math.min(all, per * rows); let g = wrap(counts(s).queue, w, 12).slice(0, 2).map((t, i) => text(x, y + 11 + i * 14, t, { size: 12, cls: "soft" })).join(""); const y0 = y + 4 + wrap(counts(s).queue, w, 12).length * 14; if (y0 + rows * 13 > y + h) return g;
  for (const i of range(shown)) { const X = x + (i % per) * 12, Y = y0 + Math.floor(i / per) * 13; g += rect(`cart${i < s.queue.ready ? " go" : ""}`, X, Y, 9, 6) + ring("wheel", X + 2, Y + 8, 1.2) + ring("wheel", X + 7, Y + 8, 1.2); } return g;
}

// ---------- the whole field ----------
function head(s: State, W: number): { svg: string; h: number; x: number } {
  const h = headline(whole(s)), need = s.waiting.length > 0, run = s.running.length > 0 && !s.stopped, w1 = wide(h.waits, 20, 700), w2 = wide(h.runs, 20, 700), one = w1 + w2 + 16 <= W, { said } = counts(s); let svg = text(0, 18, h.waits, { size: 20, weight: 700, cls: need ? "red" : "" }) + text(one ? w1 + 16 : 0, one ? 18 : 42, h.runs, { size: 20, weight: 700, cls: run ? "blue" : "" }), x = one ? w1 + w2 + 32 : W, y = one ? 18 : 42; const more = [said, `${said}. Loops: times sent back`].filter((t) => said && x + wide(t, 13) < W - 4).pop(); if (more) svg += text(x, 18, more, { size: 13, cls: "soft" }); else if (said) { y += 19; svg += wrap(`${said}. Loops: times sent back`, W, 12).map((t, i) => text(0, (y += i ? 15 : 0), t, { size: 12, cls: "soft" })).join(""); } return { svg, h: y + 6, x };
}
function field(s: State, W: number, H: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], N = s.labs.length, all = new Map(studies(s).map((v) => [v.id, v])), asks = s.waiting.map((i) => all.get(i)!), done = [...all.values()].filter((v) => v.state === "done"), roomy = W > 1100, strip = roomy ? 66 : 46, rw = strip + (roomy ? 118 : W > 900 ? 92 : N > 6 ? 72 : 84), F = W - rw - (roomy ? 14 : 8), hd = head(s, F), y0 = hd.h + 4, cols = Math.max(2, Math.ceil(N / 2)), left = Math.ceil((cols - (cols % 2)) / 2);
  const th = 16 + Math.max(2, asks.length) * LANE, half = (H - y0 - th - 16) / 2; let best: { score: number; tw: number; w: number; plans: Plan[]; sheets: Sheet[]; full: boolean } | null = null;
  for (const tw of [250, 220, 190, 175, 162, 150, 140, 118, 104]) { const w = (F - tw - 4) / cols; if (w < 90) continue; let sheets: Sheet[] | null = null, full = false; const holds = (q: Sheet[]) => { let a = 0, b = waitMore(s) ? 16 : 0; for (const v of q) if (a + v.h + 9 < half - 52 && a <= b + 60) a += v.h + 9; else b += v.h + 9; return b < half - 52; };
    for (const fs of [14, 13, 12]) if (!sheets && tw > 140) { const q = asks.map((v) => sheet(v, tw - 12, fs, true)); if (q.every(Boolean) && holds(q as Sheet[])) { sheets = q as Sheet[]; full = true; } } sheets ||= asks.map((v) => sheet(v, tw - 14, 12, false)!); if (!holds(sheets) || !asks.every((v) => sheetFits(s, v, tw - (full ? 12 : 14)))) continue;
    for (const named of [true, false]) { const plans = s.labs.map((l) => plan(l, w, half - 12, named, false)); if (plans.some((p) => !p)) continue; const score = (N ? sum(plans.map((p) => p!.level * 3 - p!.mode.lines * 0.5)) / N : 0) + (named ? 10 : 0) + (full && asks.length ? 4 : 0) - (asks.length ? 0 : tw * 0.03) + tw * 0.004; if (!best || score > best.score) best = { score, tw, w, plans: plans as Plan[], sheets, full }; } }
  if (!best) throw new Error("no room for this factory"); const { tw, w, plans, sheets } = best, ty = y0 + half + 8 + th / 2, a = ty - th / 2, b = ty + th / 2, tx = 2 + left * w + tw / 2, X = (c: number) => 2 + c * w + (c >= left ? tw : 0), calls: Call[] = [], r = Math.min(50, tw / 2 - 12); let g = "", front = "";
  // taxiways between the piers, all on their way to the runway
  const rx = W - rw; for (const c of range(cols + 1)) for (const x of c === left ? [2 + c * w, 2 + c * w + tw] : [c < left ? 2 + c * w : 2 + c * w + tw]) { g += bend("taxi", [[x, a - 8], [x, y0], [rx, y0]], 14) + bend("taxi", [[x, b + 8], [x, H - 3], [rx, H - 3]], 14); }
  g += path("wall", `M2 ${n(a)}L${n(F - 2)} ${n(a)}V${n(b)}H2Z`) + line("walk", 10, ty, F - 10, ty);
  plans.forEach((p, i) => { const top = i < cols, c = top ? i : i - cols; front += pier(p, X(c), top ? a : b, top ? -1 : 1, half - 10, false, marks, calls, s); });
  for (const i of range(cols * 2 - N)) { const j = N + i, c = j % cols; front += ghost(X(c), w, j < cols ? a : b, j < cols ? -1 : 1, half * 0.72, true); }
  // the lines: each has its lane in the terminal, the nearest one outside, so that none crosses another
  for (const dir of [-1, 1]) for (const sd of [-1, 1]) calls.filter((q) => q.k === dir && Math.sign(q.x - tx) === sd).sort((q, v) => Math.abs(q.x - tx) - Math.abs(v.x - tx)).forEach((q, j) => { const y = dir < 0 ? a + 5 + j * LANE : b - 5 - j * LANE; front += `<g data-for="${q.s.id}" class="need">${bend("call", [[q.x, q.root], [q.x, y], [tx, y]], 4, ` stroke-width="${thick(s, q.s)}"`)}</g>`; });
  // above and below the tower: what the planes ask, and the tasks
  const lim = half - 52; let up1 = 0, dn = 0; const above: Sheet[] = []; const sx = tx - sheets.map((q) => q.w).reduce((v, q) => Math.max(v, q), 0) / 2; for (const q of sheets) { q.x = sx; if (up1 + q.h + 9 < lim && up1 <= dn + 60) { above.push(q); up1 += q.h + 9; } else { q.y = b + 46 + dn; dn += q.h + 9; } } let y = a - 46 - up1 + 9; for (const q of above) { q.y = y; y += q.h + 9; }
  if (above.length) front += path("stem need", `M${n(tx)} ${n(ty)}V${n(above[above.length - 1].y + above[above.length - 1].h)}`); if (dn) front += path("stem need", `M${n(tx)} ${n(ty)}V${n(b + 46)}`);
  front += tower(tx, ty, r, s) + sheets.map((q) => paper(q, s, marks)).join(""); const cw = Math.min(tw - 24, 190), rest = waitMore(s), cy = b + 46 + dn + (dn ? 14 : 4) + (rest ? 14 : 0); if (rest) front += text(tx, cy - 13, more(rest), { size: 12, weight: 600, anchor: "middle", cls: "red" }); front += carts(s, tx - cw / 2, cy, cw, H - 14 - cy);
  if (!asks.length) front += wrap(N ? "No plane calls the tower." : "The first lab builds its pier here.", tw - 24, 13).map((t, i, v) => text(tx, a - 50 - (v.length - 1 - i) * 16, t, { size: 13, anchor: "middle", cls: "soft" })).join("");
  return { h: H, marks, svg: hd.svg + g + front + runway(s, rx, W, 0, H, strip, marks, false) };
}
function phone(s: State, W: number): { h: number; svg: string; marks: Mark[] } {
  const marks: Mark[] = [], hd = head(s, W), all = new Map(studies(s).map((v) => [v.id, v])), asks = s.waiting.map((i) => all.get(i)!), X0 = 14, r = 44, tx = X0 + r + 6; let y = hd.h + 12, g = "", front = ""; const sheets = new Map<string, Sheet>(); const ty = y + r + 4;
  g += tower(tx, ty, r, s); const say2 = asks.length ? `${plural(whole(s).waiting.length, "plane")} ${whole(s).waiting.length === 1 ? "calls" : "call"} the tower.` : s.labs.length ? "No plane calls the tower." : "The first lab builds its pier here."; g += text(tx + r + 18, ty - 18, say2, { size: 13, weight: 600 }) + carts(s, tx + r + 18, ty - 8, W - tx - r - 20, 74); y = ty + r + 22;
  for (const v of asks) { const q = [14, 13, 12].map((z) => sheet(v, W - X0 - 4, z, true)).find(Boolean) || sheet(v, W - X0 - 4, 12, false)!; q.x = X0 + 2; q.y = y; q.h = Math.max(q.h, 26); sheets.set(v.id, q); front += paper(q, s, marks); y += q.h + 9; }
  if (waitMore(s)) { front += text(X0 + 2, y + 8, more(waitMore(s)), { size: 12, weight: 600, cls: "red" }); y += 16; }
  y += 6; for (const l of s.labs) { let p: Plan | null = null; for (const named of [true, false]) p ||= plan(l, W - X0 - 2, 1e5, named, true); if (!p) throw new Error("no room for this lab"); const calls: Call[] = [], bh = p.name.length * 16 + (p.note ? 15 : 0) + 15, root = y + bh, room = p.need - p.head + p.gates.length * 4 + p.head; g += rect("wall", X0, y, W - X0 - 2, bh); front += p.name.map((t, i) => text(X0 + 10, y + 17 + i * 16, t, { size: 14, weight: 700 })).join("") + (p.note ? text(X0 + 10, y + 16 + p.name.length * 16, p.note, { size: 12, cls: "soft" }) : "") + pier(p, X0, root, 1, room, true, marks, calls, s);
    calls.forEach((q) => { const at = sheets.get(q.s.id)!; front += `<g data-for="${q.s.id}" class="need">${bend("call", [[q.x, root], [q.x, root - 4], [5, root - 4], [5, at.y + 10], [at.x, at.y + 10]], 4, ` stroke-width="${thick(s, q.s)}"`)}</g>`; }); y = root + room - p.head + 22; }
  if (!s.labs.length) { g += rect("wall", X0, y, W - X0 - 2, 20) + ghost(X0, W - X0, y + 20, 1, 130, true); y += 170; }
  const m = [...all.values()].filter((v) => v.state === "done").length, h = Math.max(120, m * 40 + 54); g += runway(s, X0 + 20, W, y, y + h, 62, marks, true); y += h + 4;
  return { h: y, marks, svg: hd.svg + g + front };
}
const draw: Draw = (s0: State, z: Size) => {
  const h = headline(s0), label = `An airport from above. ${h.waits}. ${h.runs}. ${plural(s0.labs.length, "lab")}, ${plural(studies(s0).length, "study", "studies")}.`, k = z.name === "large" ? 1.25 : 1;
  return drawn(coded(s0), z, (s) => { if (z.phone) return { ...phone(s, z.w), label }; const d = field(s, z.w / k, z.h / k); if (k === 1) return { ...d, label };
    return { h: d.h * k, label, svg: `<g transform="scale(${k})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) }; }, true);
};
export default draw;
