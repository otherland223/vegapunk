// Kitchen, a plan from above: stoves are labs, plates are projects, and you stand at the pass. See README.md in this folder for the idea and for how it grows.
import { codeText, codeWide, codeHalf, codeOver, headline, longest, n, plural, studies, text, wide, wrap, type Draw, type Lab, type Mark, type State, type Study } from "../kit.ts";
import { again, card, cardAt, find, fit, head, LARGE, line, live, oval, part, path, range, rect, rounds, sum, title, type Card, type Less, type Part } from "./pen.ts";

// ---------- a plate: one slice for each stage, filled when the stage is done, half filled where the work is now ----------
const polar = (x: number, y: number, r: number, a: number) => `${n(x + r * Math.sin(a))} ${n(y - r * Math.cos(a))}`;
function slice(x: number, y: number, a: number, b: number, r: number, R: number, c: string): string { const big = b - a > Math.PI ? 1 : 0; return path(c, `M${polar(x, y, r, a)}L${polar(x, y, R, a)}A${n(R)} ${n(R)} 0 ${big} 1 ${polar(x, y, R, b)}L${polar(x, y, r, b)}A${n(r)} ${n(r)} 0 ${big} 0 ${polar(x, y, r, a)}Z`); }
const hub = (q: Study) => Math.max(14, codeHalf(q, 12) + (q.teams ? 1.5 : 3));
const pile = (q: Study, deep: number) => Math.min(rounds(q), 12, Math.floor(deep / 1.5 + 0.01));   // a plate more under it for each time it was sent back
function dish(q: Study, N: number, x: number, y: number, R: number, marks: Mark[], extra = "", deep = R * 0.28): string {
  const r = hub(q), O = Math.max(r + 3, R - 3.5), m = Math.max(1, N - 1), gap = Math.min(0.05, 1.2 / O), step = (Math.PI * 2) / m, all = q.state === "done" ? m : Math.min(q.stage, m), k = pile(q, deep); let g = extra;
  for (let i = k; i > 0; i--) g += oval("under", x + i * 1.5, y + i * 1.5, R); g += oval("dish", x, y, R);
  for (const i of range(m)) { const a = i * step + gap, b = m === 1 ? Math.PI * 2 - 0.02 : (i + 1) * step - gap; if (i < all) g += slice(x, y, a, b, r + 1, O, "full"); else { g += slice(x, y, a, b, r + 1, O, "slice"); if (i === all) g += slice(x, y, a, (a + b) / 2, r + 1, O, "full"); } }
  marks.push({ id: q.id, what: "study", x: x - R, y: y - R, w: R * 2, h: R * 2 }); return part(q, g + codeOver(x, y + 4.3, q, { size: 12, weight: q.state === "ended" ? 500 : 700, anchor: "middle", cls: "code-in" }));
}
const flames = (x: number, y: number, R: number) => { const m = Math.max(12, Math.round(R * 0.62)), a = (Math.PI * 2) / m; return `<g class="beats">${path("flame", range(m).map((i) => { const u = i * a, tip = R + (i % 2 ? 10 : 7); return `M${polar(x, y, R + 2.5, u - a * 0.42)}Q${polar(x, y, R + 4, u - a * 0.1)} ${polar(x, y, tip, u + a * 0.06)}Q${polar(x, y, R + 5, u + a * 0.34)} ${polar(x, y, R + 2.5, u + a * 0.42)}`; }).join(""))}</g>`; };
const burner = (x: number, y: number, R: number) => oval("burner", x, y, R * 0.72) + oval("burner", x, y, R * 0.3) + path("grate", range(4).map((i) => { const a = Math.PI / 4 + (i * Math.PI) / 2; return `M${polar(x, y, R * 0.42, a)}L${polar(x, y, R, a)}`; }).join(""));
function person(c: string, x: number, y: number, k: number, up: number): string {   // from above: shoulders, two arms that reach up, a head with a cap
  const X = (v: number) => n(x + v * k), Y = (v: number) => n(y + v * k), arm = (s: number) => path(c, `M${X(s * 17)} ${Y(1)}C${X(s * 21)} ${Y(-6)} ${X(s * 18)} ${Y(-up * 0.7)} ${X(s * 12)} ${Y(-up)}L${X(s * 7)} ${Y(-up + 1)}C${X(s * 12)} ${Y(-up * 0.6)} ${X(s * 13)} ${Y(-8)} ${X(s * 9)} ${Y(-5)}Z`);
  return arm(-1) + arm(1) + oval(c, x, y, 19 * k, 8.5 * k) + oval(c, x, y - 1 * k, 7.5 * k) + path(c, `M${X(-3)} ${Y(-3)}q${n(3 * k)} ${n(-3 * k)} ${n(6 * k)} 0M${X(-4)} ${Y(1)}q${n(4 * k)} ${n(-3 * k)} ${n(8 * k)} 0`);
}

// ---------- a stove: how many burners in a row, how large, and the words under them ----------
type Cell = { q: Study | null; lines: { t: string; c: string; w: 500 | 600 | 700 }[] };
type Stove = { lab: Lab; cols: number; rows: number; R: number; fire: boolean; under: number; cells: Cell[]; mids: number[]; ch: number; w: number; h: number; name: string[]; topH: number };
function stove(lab: Lab, w: number, h: number, most: number): Stove | null {
  const name = wrap(title({ ...lab, done: 0 } as Less), w - 24, 14, 700), topH = name.length * 17 + 11, xs = [...lab.studies.filter((q) => q.state !== "done")].sort((a, b) => a.stage - b.stage), iw = w - 14, ih = h - topH - 9; let best: (Stove & { score: number }) | null = null;
  for (let cols = 1; cols <= 12; cols++) for (let rows = 1; rows <= 8; rows++) { const at = cols * rows; if (at < Math.max(1, xs.length) || (at > Math.max(4, xs.length + 2) || (at - xs.length >= cols && at > 4))) continue; const ch = ih / rows, least = range(at).map((i) => { const q = xs[i]; return Math.max(43, q && live(q) ? longest(lab.stages[q.stage].name.split(/\s+/), 12, 600) + 7 : 0); }), ws = range(at).map(() => iw / cols), xsAt = range(at).map(() => 0);
    // cells of one width, or in a narrow stove each as wide as its words need
    let fits = true; for (const k of range(rows)) { const own = range(cols).map((i) => k * cols + i), lack = iw - sum(own.map((i) => least[i])); if (lack < 0) fits = false; if (own.some((i) => least[i] > iw / cols)) own.forEach((i) => { ws[i] = least[i] + lack / cols; }); let u = 0; own.forEach((i) => { xsAt[i] = u + ws[i] / 2; u += ws[i]; }); } if (!fits) continue; const cw = Math.min(...ws);
    for (const topic of [true, false]) { let deep = 0, lost = 0, ok = true; const cells = range(at).map((i): Cell => { const q = xs[i] || null; if (!q) return { q, lines: [] }; const hot = live(q), said = [lab.stages[q.stage].name, again(q)].filter(Boolean).join(", "), stage = wrap(wide(said, 12, hot ? 600 : 500) <= ws[i] - 6 ? said : lab.stages[q.stage].name, ws[i] - 6, 12, hot ? 600 : 500), c = q.state === "wait" ? "red" : q.state === "run" ? "blue" : "soft"; let lines = stage.map((t) => ({ t, c: hot ? "" : c, w: (hot ? 600 : 500) as 500 | 600 }));
        if (longest(stage, 12, hot ? 600 : 500) > ws[i] - 5) { if (hot) ok = false; else { lines = []; lost++; } } if (topic && q.short) { const t = wrap(q.short, ws[i] - 6, 12, 600); if (t.length > 1 || longest(t, 12, 600) > ws[i] - 5) lost += 0.35; else lines = [{ t: t[0], c: hot ? c : "", w: 600 }, ...lines] as Cell["lines"]; } deep = Math.max(deep, lines.length); return { q, lines }; });
      if (!ok) continue; const fire = xs.some((q) => q.state === "run"), much = Math.max(0, ...xs.map((q) => (q.state === "wait" ? 0 : Math.min(12, rounds(q)) * 1.5))), size = (under: number) => Math.min((cw - 7 - under * 0.6) / 2 - (fire ? 4 : 0), (ch - deep * 13.5 - (fire ? 22 : 12) - under) / 2, most), under = [0.28, 0.16, 0.08].map((f) => Math.min(much, size(0) * f)).find((v) => size(v) >= Math.max(18, ...xs.map((q) => hub(q) + 4))) ?? 0, R = size(under); if (R < 18 || xs.some((q) => hub(q) + 4 > R)) continue; const score = Math.min(R, 40) + (R > 40 ? (R - 40) * 0.3 : 0) - lost * 7 + (topic ? 6 : 0) - (at - xs.length) * 0.8 + 4 * Math.min(at, Math.max(3, Math.floor(iw / 150))); if (!best || score > best.score) best = { lab, cols, rows, R, fire, under, cells, mids: xsAt, ch, w, h, name, topH, score }; } }
  return best;
}
function stoveAt(t: Stove, x: number, y: number, s: State, marks: Mark[], small = false): string {
  const { lab, w, h, R } = t; let g = rect("stove", x, y, w, h, 6) + rect("hob", x + 5, y + t.topH, w - 10, h - t.topH - 5, 4), top = ""; t.name.forEach((v, i) => { top += text(x + 12, y + 20 + i * 17, v, { size: 14, weight: 700 }); });
  const room = w - wide(t.name[0], 14, 700) - 34, ks = t.cells.length * 18 <= room ? t.cells : []; ks.forEach((c, i) => { const kx = x + w - 16 - (ks.length - 1 - i) * 18, ky = y + 15, on = c.q?.state === "run" && !s.stopped, k = oval("knob", kx, ky, 5.5) + line("knob-line", kx, ky, on ? kx + 5.5 : kx, on ? ky : ky - 5.5); g += on ? part(c.q!, k) : k; });
  t.cells.forEach((c, i) => { const r0 = Math.floor(i / t.cols) * t.cols, inRow = Math.max(...t.cells.slice(r0, r0 + t.cols).map((v) => v.lines.length)), cx = x + 7 + t.mids[i], cy = y + t.topH + 2 + Math.floor(i / t.cols) * t.ch + (t.ch - (inRow * 13.5) - (t.fire ? 6 : 1) - t.under) / 2, q = c.q;
    if (!q) { g += burner(cx, cy, R); return; }
    if (q.state === "wait") g += burner(cx, cy, R) + part(q, oval("gone", cx, cy, R) + rect("patch", cx - hub(q), cy - (q.teams ? 14 : 8), hub(q) * 2, q.teams ? 30 : 16) + codeOver(cx, cy + 4.3, q, { size: 12, weight: 700, anchor: "middle", cls: "red" }));
    else { g += path("grate", range(4).map((j) => { const a = Math.PI / 4 + (j * Math.PI) / 2; return `M${n(cx + (R - 1) * Math.sin(a))} ${n(cy - (R - 1) * Math.cos(a))}l${n(5 * Math.sin(a))} ${n(-5 * Math.cos(a))}`; }).join("")) + dish(q, lab.stages.length, cx, cy, R, marks, q.state === "run" && !s.stopped ? flames(cx, cy, R) : "", t.under + 0.1); }
    c.lines.forEach((l, j) => { top += text(cx, cy + R + (t.fire ? 21 : 15) + t.under + j * 13.5, l.t, { size: 12, weight: l.w, anchor: "middle", cls: l.c }); });
    if (q.state === "run" && !s.stopped && Math.floor(i / t.cols) === t.rows - 1) top += part(q, person("cook", cx, y + h + (small ? 8 : 12), small ? 0.62 : 1, 19)); });
  return g + top;
}
// the stoves in rows, each as wide as its plates need
function stoves(s: State, W: number, H: number, aisle: number): { at: Stove[][]; score: number } | null {
  const N = s.labs.length, need = s.labs.map((l) => Math.max(3.2, l.studies.filter((q) => q.state !== "done").length + 1)); let best: { at: Stove[][]; score: number } | null = null;
  for (let R = 1; R <= Math.min(4, N); R++) { const h = (H - (R - 1) * aisle) / R, cuts: number[][] = R === 1 ? [[N]] : []; if (R > 1) { const go = (a: number[], left: number) => { if (a.length === R - 1) { if (left > 0) cuts.push([...a, left]); return; } for (let k = 1; k < left; k++) go([...a, k], left - k); }; go([], N); }
    for (const c of cuts) { if (Math.max(...c) - Math.min(...c) > 2) continue; let i = 0, ok = true, least = 99, all = 0; const rows: Stove[][] = [];
      for (const k of c) { const part = need.slice(i, i + k), free = W - (k - 1) * 18, even = 0.45, row: Stove[] = []; for (const j of range(k)) { const w = free * (even / k + ((1 - even) * part[j]) / sum(part)), t = stove(s.labs[i + j], w, h, 46); if (!t) { ok = false; break; } row.push(t); least = Math.min(least, t.R); all += (t as Stove & { score: number }).score; } if (!ok) break; rows.push(row); i += k; }
      if (!ok) continue; const score = least + all / N; if (!best || score > best.score) best = { at: rows, score }; } }
  return best;
}

// ---------- the pass: plates that wait, each with its question, and you ----------
type Pass = { h: number; rows: number; per: number; iw: number; R: number; cards: Card[]; you: number; rich: number };
function passes(s: State, W: number): Pass[] {
  const xs = s.waiting.map((id) => find(s, id)), out: Pass[] = []; if (!xs.length) return [{ h: 82, rows: 0, per: 0, iw: 0, R: 0, cards: [], you: 120, rich: 9 }];
  for (const rows of [1, 2, 3, 4]) for (const fs of [15, 14, 13, 12, 0]) for (const R of [44, 38, 32, 26, 22, 20]) { const per = rows === 1 ? xs.length : Math.ceil(xs.length / rows / 2) * 2, slim = per > 4 || W < 900, you = slim ? 84 : 124, iw = (W - 24 - you) / Math.max(per, 2), cw = Math.min(iw - 2 * R - (slim ? 16 : 24), 290); if (cw < 58 || xs.some((q) => hub(q) + 5 > R)) continue; const cards = xs.map((q) => card(s, q, cw, fs || 12, fs > 0)); if (cards.some((c) => !c)) continue; const ch = Math.max(2 * R + 8, ...cards.map((c) => c!.h)), h = rows * ch + (rows - 1) * 8 + (slim ? 20 : 26); if (rows > Math.ceil(xs.length / 2)) continue;
    out.push({ h, rows, per, iw, R, cards: cards as Card[], you, rich: (fs ? 12 + fs * 0.8 : 0) + R * 0.25 - h * 0.05 - (fs ? Math.max(0, 150 - cw) * 0.12 : 0) }); }
  return out.filter((p) => !out.some((q) => q !== p && q.h <= p.h && q.rich >= p.rich && (q.h < p.h || q.rich > p.rich)));
}
function passAt(s: State, p: Pass, y: number, W: number, marks: Mark[]): string {
  const hot = s.waiting.length > 0, half = p.rows > 1 ? p.per / 2 : Math.ceil(p.per / 2), cx = hot && p.per > 1 ? 12 + half * p.iw + p.you / 2 : W / 2, xs = s.waiting.map((id) => find(s, id)); let g = rect("counter", 1, y, W - 2, p.h, 3) + line("edge", 1, y + 6, W - 1, y + 6) + line("edge", 1, y + p.h - 6, W - 1, y + p.h - 6);
  const k = p.you > 100 ? 1.35 : 1.05, py = y + Math.min(p.h / 2 + 4, p.h - 13 * k - 26); g += `${person(`boss${hot ? " hot" : ""}`, cx, py, k, 21)}${text(cx, py + 13 * k + 14, "You", { size: 16, weight: 700, anchor: "middle", cls: hot ? "red" : "" })}`;
  if (!hot) { const bell = (x: number) => oval("thing", x, y + p.h / 2, 12) + oval("thing", x, y + p.h / 2, 7) + oval("thing", x, y + p.h / 2, 2); g += bell(cx - p.you) + bell(cx + p.you) + text(cx - p.you - 28, y + p.h / 2 + 4.5, "No plate waits at the pass", { size: 13, cls: "soft", anchor: "end" }); return g; }
  const ch = (p.h - (p.you < 100 ? 20 : 26) - (p.rows - 1) * 8) / p.rows, rowOf = range(p.rows).map((r) => xs.slice(r * p.per, (r + 1) * p.per));
  rowOf.forEach((row, r) => { const left = Math.ceil(row.length / 2); row.forEach((q, i) => { const c = p.cards[r * p.per + i], w = 2 * p.R + 14 + c.w, side = i < left ? 0 : 1, j = side ? i - left : i, slot = p.iw, x0 = 12 + (side ? half * slot + p.you : 0) + j * slot + (slot - w) / 2, my = y + (p.you < 100 ? 10 : 13) + r * (ch + 8) + ch / 2, N = s.labs.find((l) => l.studies.includes(q))!.stages.length;
    g += dish(q, N, x0 + p.R, my, p.R, marks, "", 9) + cardAt(c, x0 + 2 * p.R + 14, my - c.h / 2, marks); }); });
  return g;
}

// ---------- served: a tray for each lab with its finished plates ----------
type Tray = { name: string; xs: Study[]; N: number; w: number };
function trays(s: State, W: number, R: number, words: boolean): { rows: Tray[][]; h: number } | null {
  const all = s.labs.map((l) => ({ name: title({ ...l, open: 0 } as Less), xs: l.studies.filter((q) => q.state === "done"), N: l.stages.length })).filter((t) => t.xs.length), one = (q: Study) => 2 * R + 8 + (words && q.answer ? wide(q.answer, 12, 600) + 12 : 0), rows: Tray[][] = [[]]; let at = 0; if (all.flatMap((t) => t.xs).some((q) => hub(q) + 3 > R)) return null;
  for (const t of all) { const w = Math.max(sum(t.xs.map(one)) + 8, wide(t.name, 12, 600) + 6); if (w > W) return null; if (at + w > W) { rows.push([]); at = 0; } rows[rows.length - 1].push({ ...t, w }); at += w + 14; }
  return { rows, h: all.length ? rows.length * (2 * R + 36) - 4 : 0 };
}
// many finished plates: small and without slices, because all their slices are full, each row with the name of its lab
const flat = (q: Study) => Math.max(37, codeWide(q, 12) + 12);
type Shelf = { name: string; xs: Study[]; w: number };
function shelves(s: State, W: number): { rows: Shelf[][]; h: number } {
  const rows: Shelf[][] = [[]]; let at = 0; for (const l of s.labs) { const xs = l.studies.filter((q) => q.state === "done"); if (!xs.length) continue; const w = wide(title({ ...l, open: 0 } as Less), 12, 600) + 14 + sum(xs.map((q) => flat(q) + 3)); if (at + w > W && at) { rows.push([]); at = 0; } rows[rows.length - 1].push({ name: title({ ...l, open: 0 } as Less), xs, w }); at += w + 14; } return { rows, h: rows.length * 27 + 6 };
}
function shelvesAt(t: { rows: Shelf[][]; h: number }, y: number, W: number, marks: Mark[]): string {
  let g = rect("tray", 1, y, W - 2, t.h, 4); t.rows.forEach((row, r) => { const more = (W - 20 - sum(row.map((v) => v.w)) - (row.length - 1) * 14) / Math.max(1, row.length), cy = y + 3 + r * 27 + 13.5; let x = 11; if (r) g += line("edge", 1, y + 3 + r * 27, W - 1, y + 3 + r * 27); for (const v of row) { g += text(x, cy + 4.3, v.name, { size: 12, weight: 600 }); let u = x + wide(v.name, 12, 600) + 9; for (const q of v.xs) { marks.push({ id: q.id, what: "study", x: u, y: cy - 10, w: flat(q), h: 20 }); g += part(q, oval("dish", u + flat(q) / 2, cy, flat(q) / 2, 10.5) + codeText(u + flat(q) / 2, cy + 4.3, q, { size: 12, weight: 700, anchor: "middle", cls: "code-in" })); u += flat(q) + 3; } x += v.w + 14 + more; } }); return g;
}
function traysAt(t: { rows: Tray[][] }, y: number, W: number, R: number, words: boolean, marks: Mark[]): string {
  let g = ""; t.rows.forEach((row, r) => { const used = sum(row.map((v) => v.w)) + (row.length - 1) * 14, more = (W - 2 - used) / row.length; let x = 1; const y0 = y + r * (2 * R + 36); for (const v of row) { const w = v.w + more; g += text(x + 2, y0 + 12, v.name, { size: 12, weight: 600 }) + rect("tray", x, y0 + 18, w, 2 * R + 12, 6) + rect("edge", x + 3, y0 + 21, w - 6, 2 * R + 6, 4); const free = (w - 8 - sum(v.xs.map((q) => 2 * R + 8 + (words && q.answer ? wide(q.answer, 12, 600) + 12 : 0)))) / v.xs.length; let u = x + 8 + free / 2; for (const q of v.xs) { g += dish(q, v.N, u + R, y0 + 24 + R, R, marks, "", 0); u += 2 * R + 8; if (words && q.answer) { g += text(u - 2, y0 + 28.3 + R, q.answer, { size: 12, weight: 600 }); u += wide(q.answer, 12, 600) + 12; } u += free; } x += w + 14; } }); return g;
}
const tiles = (x: number, y: number, X: number, Y: number, g: number) => path("tiles", range((X - x) / g + 1).map((i) => `M${n(x + i * g)} ${n(y)}V${n(Y)}`).join("") + range((Y - y) / g + 1).map((i) => `M${n(x)} ${n(y + i * g)}H${n(X)}`).join(""));

function kitchen(s: Part, W: number, H: number, notes: string[]): { svg: string; marks: Mark[] } | null {
  const marks: Mark[] = [], hd = head(s, W, false, notes, marks), close = s.labs.length > 6 || studies(s).length > 36, aisle = close ? 24 : 34, y0 = hd.h + 6; const known = new Map<number, { at: Stove[][]; score: number } | null>(), layout = (free: number) => { const f = Math.floor(free / 6) * 6; if (!known.has(f)) known.set(f, stoves(s, W - 28, f, aisle)); return known.get(f)!; }; let best: { score: number; p: Pass; t: { rows: Tray[][]; h: number }; R: number; words: boolean; st: { at: Stove[][]; score: number } | null } | null = null;
  for (const p of passes(s, W)) for (const [R, words] of [[27, true], [23, true], [20, true], [23, false], [0, false]] as [number, boolean][]) { const t = R ? trays(s, W, R, words) : { rows: [], h: shelves(s, W).h }; if (!t) continue; const free = H - y0 - aisle - p.h - (t.h ? t.h + 12 : 4) - 14; if (free < 110) continue; const st = s.labs.length ? layout(free) : null; if (s.labs.length && !st) continue; const score = (st ? st.score : 0) + p.rich * 1.4 + (words ? 8 : 0) + R * 0.2; if (!best || score > best.score) best = { score, p, t, R, words, st }; }
  if (!best) return null; const { p, t, R, words, st } = best, passY = H - p.h - (t.h ? t.h + 12 : 4), floor = passY; let g = hd.svg + tiles(1, y0, W - 1, floor, (W - 2) / Math.round(W / 26));
  if (st) { let y = y0 + 14; for (const row of st.at) { let x = 14; for (const v of row) { g += stoveAt(v, x, y, s, marks, close); x += v.w + 18; } y += row[0].h + aisle; } }
  else for (const i of range(3)) { const w = (W - 64) / 3, x = 14 + i * (w + 18), h = floor - y0 - 14 - aisle; g += rect("stove", x, y0 + 14, w, h, 6) + rect("plan", x + 6, y0 + 20, w - 12, h - 12, 4); const r = Math.min(w / 5.5, h / 7); for (const [a, b] of [[0.28, 0.27], [0.72, 0.27], [0.28, 0.73], [0.72, 0.73]]) g += burner(x + w * a, y0 + 14 + h * b, r); g += text(x + w / 2, y0 + 14 + h / 2 + 4, "Room for a lab", { size: 12, weight: 600, anchor: "middle", cls: "soft" }); }
  if (s.stopped) g += line("off", 1, floor - 8, W - 1, floor - 8);
  return { svg: g + passAt(s, p, passY, W, marks) + (R ? traysAt(t, passY + p.h + 10, W, R, words, marks) : shelvesAt(shelves(s, W), passY + p.h + 10, W, marks)), marks };
}
function phone(s: Part, W: number, notes: string[]): { svg: string; marks: Mark[]; h: number } | null {
  const marks: Mark[] = [], hd = head(s, W, true, notes, marks); let g = hd.svg, y = hd.h + 8; const xs = s.waiting.map((id) => find(s, id)), hot = xs.length > 0, R = 28, cs = xs.map((q) => card(s, q, W - 2 * R - 30, 14, true) || card(s, q, W - 2 * R - 30, 12, true)!), h = 66 + sum(cs.map((c) => Math.max(c.h, 2 * R + 4) + 10));
  g += rect("counter", 1, y, W - 2, h, 3) + line("edge", 1, y + 5, W - 1, y + 5) + person(`boss${hot ? " hot" : ""}`, W / 2 - 22, y + 38, 1.1, 21) + text(W / 2 + 10, y + 42, "You", { size: 16, weight: 700, cls: hot ? "red" : "" }); let u = y + 62; xs.forEach((q, i) => { const c = cs[i], k = Math.max(c.h, 2 * R + 4); g += dish(q, s.labs.find((l) => l.studies.includes(q))!.stages.length, 10 + R, u + k / 2, R, marks) + cardAt(c, 2 * R + 20, u + (k - c.h) / 2, marks); u += k + 10; }); y += h + (s.stopped ? 10 : 6); if (s.stopped) g += line("off", 1, y - 4, W - 1, y - 4); const y0 = y; let k = ""; y += 14;
  for (const l of s.labs) { let t: Stove | null = null; for (let q = 120; q < 1200 && (!t || t.R < 26); q += 12) t = stove(l, W - 16, q, 34) || t; if (!t) return null; k += stoveAt(t!, 8, y, s, marks); y += t!.h + 34; }
  if (!s.labs.length) { k += rect("stove", 8, y, W - 16, 130, 6) + burner(W * 0.25, y + 65, 36) + burner(W * 0.75, y + 65, 36) + text(W / 2, y + 69, "Room for a lab", { size: 12, weight: 600, anchor: "middle", cls: "soft" }); y += 148; }
  g += tiles(1, y0, W - 1, y - 6, (W - 2) / 13) + k; y += 4; for (const l of s.labs) { const one = { ...s, labs: [l] }; let words = true, t = trays(one, W, R, true); if (!t || t.rows[0].some((v) => v.w > W - 2)) { words = false; t = trays(one, W, R, false); } if (!t) { const all = l.studies.filter((q) => q.state === "done"); for (let i = 0; i < all.length; i += 4) { const part = trays({ ...s, labs: [{ ...l, studies: all.slice(i, i + 4) }] }, W, R, false)!; g += traysAt(part, y, W, R, false, marks); y += part.h + 8; } continue; } if (t.h) { g += traysAt(t, y, W, R, words, marks); y += t.h + 8; } }
  return { svg: g, marks, h: y };
}

const draw: Draw = (s, size) => {
  const h = headline(s), label = `A kitchen seen from above. ${h.waits}. ${h.runs}. ${plural(s.labs.length, "stove")}, ${plural(studies(s).length, "study", "studies")}.`, notes = studies(s).length ? ["A slice for each stage", ...(studies(s).some((q) => rounds(q)) ? ["Plates below: times sent back"] : [])] : [];
  if (size.phone) return { ...fit(s, (v) => phone(v, size.w, notes), true), label };
  const k = size.name === "large" ? LARGE : 1, d = fit(s, (v) => kitchen(v, size.w / k, size.h / k, notes)); if (k === 1) return { ...d, h: size.h, label };
  return { h: size.h, label, svg: `<g transform="scale(${n(k)})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) };
};
export default draw;
