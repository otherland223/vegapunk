// Base in the deep: a section through the sea, from your ship to the houses on the sea bed. See README.md in this folder for the idea and for how it grows.
// The houses are those of the view one-deck, with round domes and flat rooms.
import { headline, longest, money, n, plural, studies, text, wide, type Draw, type Lab, type Mark, type State, type Study } from "../kit.ts";
import { drawn, labOf, more, outside, waitMore, whole } from "./fold.ts";
import { bridge, bubbles, choose, clamp, FH, fish, furniture, FW, HEAD, kelp, lanes, line, live, options, oval, paper, person, place, range, rect, rings, route, rounds, sand, sheet, sheetRow, states, strip, sum, tagged, tagW, titles, wave, whale, type Form, type Option, type Sheet, type Tag } from "./parts.ts";

// ---------- one house: its stages from the ground up, floor by floor ----------
type Room = { i: number; x: number; w: number; o: Option };
type Floor = { y: number; h: number; duct: number; rooms: Room[] };   // y: upper edge from the ground up, as a distance below the top of the house
type House = { floors: Floor[]; score: number; crown: number };
const half = (a: number, b: number, y: number, k: number) => a * Math.max(0, 1 - Math.min(1, y / b) ** k) ** (1 / k);   // half the width of the vault at the height y
const waits = (l: Lab) => l.studies.filter((s) => s.state === "wait").length;
function build(lab: Lab, W: number, H: number, f: Form): House | null {
  const N = lab.stages.length, w = waits(lab), crown = f.low ? 7 : clamp(H * 0.1, 9, 22), lane = Math.min(4, (H < 150 ? 13 : 26) / Math.max(1, w)), base = H < 150 ? 3.6 : 5; let best: House | null = null;
  for (let F = 1; F <= Math.min(7, N); F++) { const clear = H - crown - F * base - w * lane; if (clear / F < f.tag + 7) break;
    // all floors alike, or in a small house one of them higher, for a room with many studies
    for (const one of f.low && F < 5 ? range(F + 1) : [F]) { const part = range(F).map((k) => (k === one ? 1.36 : 1)), hs = part.map((v) => (clear * v) / sum(part)), h = Math.min(...hs); if (h < f.tag + 7) continue; if (h > 118 && F < Math.min(7, N)) continue;
    const by = new Map<number, Option[][]>(); for (const v of new Set(hs)) by.set(v, range(N).map((i) => options(lab, i, v, f))); const widths = range(F).map((k) => 2 * half(W / 2 - 7, H, (sum(hs.slice(0, k + 1)) / clear) * (H - crown), f.bend)), all = sum(widths); let row: ({ score: number; cuts: number[]; picks: Option[][] } | null)[] = range(N + 1).map((k) => (k ? null : { score: 0, cuts: [], picks: [] }));
    for (let k = 0; k < F; k++) { const next: typeof row = range(N + 1).map(() => null); for (let a = k; a < N; a++) { const from = row[a]; if (!from) continue; for (let b = a + 1; b <= N - (F - 1 - k); b++) { if (k === F - 1 && b < N) continue; if (F > 1 && Math.abs(b - a - (N * widths[k]) / all) > 3.5) continue; const c = choose(by.get(hs[k])!.slice(a, b), widths[k]); if (!c) break; const score = from.score + c.score - Math.abs(b - a - (N * widths[k]) / all) * 9; if (!next[b] || score > next[b]!.score) next[b] = { score, cuts: [...from.cuts, b], picks: [...from.picks, c.pick] }; } } row = next; }
    const r = row[N]; if (!r) continue; const score = r.score / N + (h > 44 ? 12 : h > 38 ? 5 : 0) - Math.max(0, h - 66) * 0.6; if (best && score <= best.score) continue;
    let i = 0, bottom = H; const floors: Floor[] = r.picks.map((pick, k) => { const own = pick.map((_, j) => lab.studies.filter((s) => s.stage === i + j)), q = sum(own.map((x) => x.filter((s) => s.state === "wait").length)), duct = base + q * lane, slack = widths[k] - sum(pick.map((o) => o.w)), weight = own.map((x) => 1 + (x.length ? 0.4 : 0) + (x.some(live) ? 0.4 : 0)), all = sum(weight); let x = (W - widths[k]) / 2;
      const rooms = pick.map((o, j) => { const w = o.w + (slack * weight[j]) / all, room = { i: i + j, x, w, o }; x += w; return room; }); i += pick.length; bottom -= duct + hs[k]; return { y: bottom, h: hs[k], duct, rooms }; });
    best = { floors, score, crown }; } }
  return best;
}
// How high each row of houses is: every height is tried, and the free height goes where it lets most be read
const FROM = 56, crowd = (s: State) => studies(whole(s)).length > 90;   // in a crowd fewer heights are tried, so that the drawing stays quick
function share(s: State, at: Lab[][], W: number, cap: number, free: number, f: Form, known: Map<number, number[]>, keep: (m: Map<number, number[]>) => void): number[] | null {
  const UNIT = crowd(s) ? 14 : 4; if (!s.labs.length) return free < 60 ? null : [Math.min(cap, free)]; const most = Math.floor((Math.min(cap, free - (at.length - 1) * FROM) - FROM) / UNIT), units = Math.floor((free - at.length * FROM) / UNIT); if (most < 0 || units < 0) return null;
  const score = at.map((row, r) => { const v = known.get(r) || []; for (let j = v.length; j <= most; j++) { const all = row.map((l) => build(l, W, FROM + j * UNIT, f)); v.push(all.some((b) => !b) ? -1e9 : sum(all.map((b) => b!.score))); } known.set(r, v); return v; }); keep(known);
  let best: ({ v: number; hs: number[] } | null)[] = range(units + 1).map(() => ({ v: 0, hs: [] })); for (const v of score) best = range(units + 1).map((u) => { let b: { v: number; hs: number[] } | null = null; for (let j = 0; j <= Math.min(u, most); j++) { const q = best[u - j]; if (!q || v[j] < -1e8) continue; const x = q.v + v[j] - j * j * 0.02; if (!b || x > b.v) b = { v: x, hs: [...q.hs, FROM + j * UNIT] }; } return b; });
  const b = best[units]; if (!b) return null; let left = free - sum(b.hs); return b.hs.map((h, i) => { const add = Math.min(left / (b.hs.length - i), cap - h, 24); left -= add; return h + add; });
}
// The name in lines, so that the last one leaves room for what the lab does now. A name is never cut: when it fills the line, the states get the next one
function titled(l: Lab, w: number): string[] { const st = wide(states(labOf(l)).s, 12, 600) + 14, t = titles(l, w), last = (v: string[]) => wide(v[v.length - 1], 14, 700); if (last(t) + st <= w) return t; const u = titles(l, w - st); return u.length <= 2 && last(u) + st <= w ? u : [...t, ""]; }
type Way = { s: Study; x: number; y: number; lane: number };   // a line leaves the study downwards and goes in the floor to the left
type Site = { lab: Lab; x: number; y: number; w: number; h: number; house: House; title: string[]; air: number };   // air: free water above the dome
const arch = (x: number, y: number, w: number, h: number, by: number, k: number) => { const a = w / 2 - by, b = h - by, p = range(41).map((i) => { const t = (i / 40) * Math.PI, c = Math.cos(t), q = Math.sin(t); return [x + w / 2 - Math.sign(c) * a * Math.abs(c) ** (2 / k), y + h - b * Math.abs(q) ** (2 / k)]; }); return p; };
function house(t: Site, id: string, marks: Mark[], ways: Way[]): { back: string; top: string } {
  const { lab, x: hx, y: hy, w: W, h: H } = t, N = lab.stages.length, lit = lab.studies.some(live), out = arch(hx, hy, W, H, 0, form(t).bend), inn = arch(hx, hy, W, H, 5.5, form(t).bend); let back = `<path class="vault" d="M${out.map((p) => p.map(n).join(" ")).join("L")}Z"/><path class="shell" d="M${inn.map((p) => p.map(n).join(" ")).join("L")}"/>`, top = "";
  for (const [k, fl] of t.house.floors.entries()) {
    const y = hy + fl.y, y1 = y + fl.h, x0 = hx + fl.rooms[0].x, x1 = hx + fl.rooms[fl.rooms.length - 1].x + fl.rooms[fl.rooms.length - 1].w, floorTags: Tag[] = [];
    back += rect("slab", x0, y1, x1 - x0, fl.duct);
    for (const r of fl.rooms) {
      const x = hx + r.x, xs = lab.studies.filter((s) => s.stage === r.i), hot = xs.find((s) => s.state === "wait") || xs.find((s) => s.state === "run"), end = r.i === N - 1, tags = place(xs, r.o, x, y, r.w, fl.h, form(t)), names = r.o.aside || !r.o.name.length ? 0 : r.o.name.length * 13 + 3, strongName = hot || end ? 700 : 500, dx = 2, db = 2;
      back += rect(`room ${hot ? (hot.state === "wait" ? "asks" : "works") : ""}`, x, y, r.w, fl.h);
      // furniture stands beside the studies when there is room, or alone
      const a = tags.length ? Math.min(...tags.map((v) => v.x)) - x : r.w, b = tags.length ? r.w - (Math.max(...tags.map((v) => (v.label ? v.lx + wide(v.label, 12, 600) : v.x + v.w))) - x) : 0, ring = Math.max(0, ...tags.map((v) => (rounds(v.s) ? Math.min(rounds(v.s), 13) * 2.7 : 0))), side = Math.max(a, b) - (tags.length ? ring + 4 : 0), left = a >= b, high = fl.h - names - 6, kk = Math.min(1.3, (side - 9) / FW, high / FH);
      if ((!end || (!xs.length && lab.stages[r.i].sign !== "rest")) && kk >= 0.44 && !r.o.aside) back += furniture(lab.stages[r.i].sign, tags.length ? (left ? x + side / 2 : x + r.w - side / 2) : x + r.w / 2, y1 - db * 0.55, kk, (side - 8) / kk);
      else if (end && !xs.length && high > 18 && r.w - 2 * dx > wide("nothing yet", 12, 500) + 6) back += text(x + r.w / 2, y1 - db - 5, "nothing yet", { size: 12, anchor: "middle", cls: "soft" });
      tags.forEach((v, j) => { back += rings(v, tags, `${id}-${k}-${r.i}-${j}`, r.o.aside ? x + longest(r.o.name, 12, 700) + 8 : x + 1, y + names + 1, x + r.w - 1, y1); });
      const strong = hot || end; r.o.name.forEach((s, j) => { top += r.o.aside ? text(x + 5, r.o.name.length > 1 ? y + fl.h / 2 + 4 + (j - (r.o.name.length - 1) / 2) * 12.5 : y1 - 4 - form(t).tag / 2 + 4.3, s, { size: 12, weight: strong ? 700 : 500 }) : text(x + r.w / 2, y + 13.5 + j * 13, s, { size: 12, weight: strong ? 700 : 500, anchor: "middle" }); });
      for (const v of tags) { const free = v.s.state === "run" && !v.label && x + r.w - v.x - v.w > 14 && tags[tags.length - 1] === v && !rounds(v.s) && !r.o.aside; top += tagged(v, marks, free ? person(v.x + v.w + 7, y1 - 4) : ""); }
      floorTags.push(...tags.filter((v) => v.s.state === "wait")); back += line("wall", x, y, x, y1);
    }
    back += line("wall", x1, y, x1, y1) + line("wall", x0 - 1, y, x1 + 1, y) + line("wall", x0 - 1, y1, x1 + 1, y1);
    const col = new Map<number, number>(), at = floorTags.map((v) => { const c = col.get(v.x) || 0; col.set(v.x, c + 1); return { v, x: v.x + v.w / 2 + (c ? (c % 2 ? 1 : -1) * Math.ceil(c / 2) * 6 : 0) }; }).sort((a, b) => a.x - b.x), step = (fl.duct - 4) / Math.max(1, at.length);
    at.forEach((a, j) => ways.push({ s: a.v.s, x: a.x, y: a.v.y + a.v.h, lane: y1 + 2 + (j + 0.5) * step }));
  }
  back += rect("sill", hx - 4, hy + H, W + 8, 3.5) + rect("thing", hx + W / 2 - 10, hy - 5, 20, 6) + line("thin", hx + W / 2 - 5, hy - 8, hx + W / 2 + 5, hy - 8);
  const works = lab.studies.find((q) => q.state === "run"); if (works) top += bubbles(works.id, hx + W / 2, hy - 12, Math.min(t.air, 60));
  const st = states(labOf(lab)), last = t.title[t.title.length - 1]; t.title.forEach((s, j) => { if (s) top += text(hx, hy + H + 17 + j * 16, s, { size: 14, weight: 700 }); }); { const a = hx + wide(last, 14, 700) + 14, b = hx + W - (wide(last, 14, 700) + wide(st.s, 12, 600) + 12 <= W ? wide(st.s, 12, 600) + 14 : 4); const m = hx + W / 2, v = hy + H + 12 + (t.title.length - 1) * 16; back += a < m ? sand(a, m - 14, v) + sand(m + 14, b, v) : sand(a, b, v); } if (wide(last, 14, 700) + wide(st.s, 12, 600) + 12 <= W) top += text(hx + W, hy + H + 17 + (t.title.length - 1) * 16, st.s, { size: 12, weight: 600, anchor: "end", cls: st.c });
  return { back, top };
}
const forms = new WeakMap<House, Form>(), form = (t: Site) => forms.get(t.house)!;
const vacant = (x: number, y: number, w: number, h: number, bend: number) => `<path class="plot" d="M${arch(x, y, w, h, 0, bend).map((p) => p.map(n).join(" ")).join("L")}Z"/>` + (h > 120 ? [0.36, 0.68].map((k) => { const a = half(w / 2, h, h * k, bend); return line("plan", x + w / 2 - a, y + h - h * k, x + w / 2 + a, y + h - h * k); }).join("") : "") + text(x + w / 2, y + h * 0.5 + 4, "Room for a lab", { size: 12, weight: 600, anchor: "middle", cls: "soft" });
const earth = (x: number, y: number, w: number) => line("soil", x, y + 3.5, x + w, y + 3.5);   // the sea bed
function hut(s: State, right: number, floor: number, most: number, f: Form, marks: Mark[]): { svg: string; h: number; w: number } {   // finished work from outside of the labs
  if (!s.outside.length) return { svg: "", h: 0, w: 0 }; const words = s.outside.length < 3, lead = outside(s), name = wide(lead, 12) + 10, one = s.outside.map((q) => tagW(q) + (words && q.answer ? wide(q.answer, 12, 600) + 16 : 4)), per: number[][] = [[]]; let at = name; s.outside.forEach((_, i) => { if (at + one[i] > most && per[per.length - 1].length) { per.push([]); at = name; } per[per.length - 1].push(i); at += one[i]; });
  const w = name + Math.max(...per.map((r) => sum(r.map((i) => one[i])))), h = per.length * (f.tag + 4), x = right - w, y = floor - h; let g = text(x, y + f.tag / 2 + 4.3, lead, { size: 12, cls: "soft" });
  per.forEach((r, k) => { let u = x + name; for (const i of r) { const q = s.outside[i], tw = tagW(q); g += tagged({ s: q, x: u, y: y + k * (f.tag + 4), w: tw, h: f.tag, label: words ? q.answer : "", lx: u + tw + 6 }, marks); u += one[i]; } }); return { svg: g, h: h + 4, w };
}
// the ship: a deck, a hull with portholes, and the waterline that cuts it. Portholes leave room for the cables
function ship(W: number, y: number, h: number, cables: number[], holes = true, tall = false): string {
  const a = tall ? 19 : 12, b = W - (tall ? 6 : 12), m = Math.floor((b - a - 70) / 26); return `<path class="hull" d="M${a} ${n(y)}H${n(b)}L${n(b - (tall ? 7 : h * 0.8))} ${n(y + h)}H${n(a + (tall ? 5 : h * 0.5))}Z"/>` + line("thin", a + 2.5, y + 5, b - 4, y + 5) + (holes ? range(m).map((i) => a + 38 + i * 26).filter((x) => cables.every((c) => Math.abs(c - x) > 9)).map((x) => oval("hole", x, y + h * 0.5 + 1, 3.2)).join("") : "")
    + wave(0, W, y + h, 2.2, "water") + wave(8, a + 90, y + h + 6, 1.2, "ripple") + wave(W * 0.36, W * 0.36 + 120, y + h + 7, 1.2, "ripple") + wave(W - 150, W - 20, y + h + 6, 1.2, "ripple");
}
const lever = (s: State, x: number, floor: number) => rect("thing", x + 3, floor - 58, 14, 18) + line("thin", x + 10, floor - 40, x + 10, floor) + line("seat", x + 10, floor - 49, x + (s.stopped ? 24 : -4), floor - (s.stopped ? 38 : 62)) + oval("ball", x + (s.stopped ? 24 : -4), floor - (s.stopped ? 38 : 62), 3.8);

// what the signs mean, as much of it as there is room for
const facts = (s: State): string[] => { const xs = studies(whole(s)), rest = waitMore(s), done = xs.filter((x) => x.state === "done").length, gone = xs.filter((x) => x.state === "ended").length; return xs.length ? [more(rest, rest === 1 ? " that waits" : " that wait"), `${done} of ${xs.length} finished${gone ? `, ${gone} ended early (dashed)` : ""}`, xs.some((x) => rounds(x) > 0) ? "Rings: times sent back" : ""].filter(Boolean) : []; };
const legend = (s: State, x: number, to: number) => { const f = facts(s), t = [f.join(". "), f[0] || ""].find((v) => v && x + wide(v, 13) <= to); return t ? text(x, 18, t, { size: 13, cls: "soft" }) : ""; };

// ---------- the whole section ----------
function section(s: State, W: number, H: number, id: string): { svg: string; marks: Mark[]; h: number } {
  const N = s.labs.length, f: Form = { tag: 16, gap: 2.4, bend: N > 6 ? 3 : 2.25, low: H < 620 && N > 6 }, hot = s.waiting.length, tight = !!f.low, h = headline(whole(s)), grid = new Map<number, Map<number, number[]>>(); let best: { score: number; go: () => { svg: string; marks: Mark[]; h: number } } | null = null;
  for (let cols = N === 4 ? 2 : 3; cols <= Math.max(3, Math.min(6, N)); cols++) { const rows = Math.max(1, Math.ceil(N / cols)); if (rows > 4 || cols > Math.max(N, 3)) continue;
    const per = range(cols).map((c) => sum(s.labs.filter((_, i) => i % cols === c).map(waits))), LS = Math.min(4.2, 44 / Math.max(1, ...per)), HU = tight ? 22 : 32, ch = per.map((k, c) => (c ? 13 : 7) + k * LS), HW = Math.min((W - 10 - sum(ch)) / cols, 470), left = (W - 6 - sum(ch) - HW * cols) / 2, title = s.labs.map((l) => titled(l, HW)), lab = Math.max(1, ...title.map((t) => t.length)) * 16 + (tight ? 6 : 16);
    for (const deck of tight ? (hot > 12 ? [92, 80] : [92, 80, 68]) : hot && hot < 8 ? [128, 112, 98] : [104, 92, 76]) { const marks: Mark[] = [], most = deck - 26, hutTry = hut(s, W - 4, 0, W * 0.6, f, []), ground = tight && hutTry.h < 38, top = ground ? 12 : Math.max(30, hutTry.h) + 9;
      const bus = 6 + Math.min(40, Math.ceil(hot * 0.55) * (tight ? 3 : 4)), foot = (tight ? 8 : 12) + 27, free = H - top - deck - HU - 9 - bus - foot - 6 - rows * (lab + 5), cap = Math.min(HW * 0.92, 330), at = range(rows).map((r) => s.labs.slice(r * cols, (r + 1) * cols)), plan = share(s, at, HW, cap, free, f, grid.get(cols) || new Map<number, number[]>(), (m) => grid.set(cols, m)); if (!plan) continue; const hs = plan; const Y = hs.map((_, r) => sum(hs.slice(0, r)) + r * (lab + 5));
      const yk = tight ? Math.min(0.62, (deck - 44) / 62) : Math.min(1, (deck - 18) / 84), yw = tight ? Math.max(wide(h.waits, 15, 700), 118) : 136 * yk, shelf = 0, lv = hot < 9 && deck > 84 ? 46 : 14, x0 = 4 + 20 + lv, x1 = W - 4 - 20 - shelf - 12, ux = hot ? clamp((x0 + x1) / 2 - yw / 2, x0, x1) : W / 2 - yw / 2; const areas: [number, number][] = [[x0, ux - (tight ? 8 : 12)], [ux + yw + 8, x1]]; if (hot && sheetRow(s, s.waiting.map((v) => ({ s: studies(s).find((x) => x.id === v)!, x: W / 2 })), areas, most).h > deck - 19) continue;
      const houses = s.labs.map((l, i) => { const b = build(l, HW, hs[Math.floor(i / cols)], f); if (b) forms.set(b, f); return b; }); if (houses.some((b) => !b)) continue; const over = Math.max(0, free - sum(hs)), score = -Math.max(0, over - 40) * 0.3 + (N ? sum(houses.map((b) => b!.score)) / N : 0) + deck * (hot > 3 && hot < 8 ? 0.22 : 0.12) - (cols * rows - N) * 7 + Math.min(HW, 300) * 0.02 - Math.max(0, 0.72 - sum(hs) / rows / HW) * 60; if (best && score <= best.score) continue;
      best = { score, go: () => { const used = tight || !hot ? deck : clamp(Math.max(100, sheetRow(s, s.waiting.map((v) => ({ s: studies(s).find((x) => x.id === v)!, x: W / 2 })), areas, most).h + 20), 0, deck), spare = deck - used; let back = "", front = ""; const ways: (Way & { c: number; site: number })[] = [], y0 = top + used, deep = Math.min(over + spare, 110), first = y0 + HU + 9 + bus + 5 + deep, X = range(cols).map((c) => left + sum(ch.slice(0, c + 1)) + HW * c + 2), bottom = first + sum(hs) + rows * (lab + 5);
        for (let r = 0; r < rows; r++) back += earth(3, first + Y[r] + hs[r], W - 6);
        range(rows * cols).forEach((i) => { const c = i % cols, x = X[c], HH = hs[Math.floor(i / cols)], y = first + Y[Math.floor(i / cols)]; if (i >= N) { back += vacant(x, y, HW, HH, f.bend); return; } const own: Way[] = [], g = house({ lab: s.labs[i], x, y, w: HW, h: HH, house: houses[i]!, title: title[i], air: i < cols ? 18 + deep * 0.8 : tight ? 0 : 9 }, `${id}h${i}`, marks, own); back += g.back; front += g.top; own.forEach((w) => ways.push({ ...w, c, site: i })); });
        // in the gap beside a house the lowest line goes farthest from it
        const from = range(cols).flatMap((c) => ways.filter((w) => w.c === c).sort((a, b) => b.lane - a.lane).map((w, j, all) => ({ ...w, up: X[c] - 6 - (all.length - 1 - j) * LS })));
        const row = sheetRow(s, from.map((w) => ({ s: w.s, x: w.up })), areas, most);
        back += ship(W, y0, HU, row.to) + (lv > 20 ? lever(s, 36, y0) : "") + (tight ? bridge(ux + yw / 2, y0, hot > 0, yk, "") + text(ux, top + 23, h.waits, { size: 15, weight: 700, cls: hot ? "red" : "" }) + text(ux, top + 40, h.runs, { size: 12, weight: 600, cls: s.running.length && !s.stopped ? "blue" : "soft" }) + (waitMore(s) ? text(ux, top + 55, more(waitMore(s)), { size: 12, weight: 600, cls: "red" }) : "") : bridge(ux + yw / 2, y0, hot > 0, yk));
        const flat = row.sheets.every((q) => !q.y), sy = y0 - 5 - row.h;
        const a = from.map((w) => w.up), { lane, most: k } = lanes(a, row.to), step = Math.min(4.2, (bus - 4) / Math.max(1, k)); let cables = "", rims = "";
        from.forEach((w, i) => { const q = row.sheets[i], yb = y0 + HU + 12 + lane[i] * step; q.y = flat ? y0 - 5 - q.h : q.y + sy; cables += route(s, w.s, [w.x, w.y, w.x, w.lane, w.up, w.lane, w.up, yb, row.to[i], yb, row.to[i], q.y + q.h - 1]); rims += `<g data-for="${w.s.id}" class="need">${oval("rim", row.to[i], y0 + 2.5, 4, 2.5)}</g>`; });
        // open water: kelp where no cable runs, fish, and a whale when the sea is deep enough
        const busy = [...row.to, ...from.map((w) => w.up)].sort((p, q) => p - q); for (let r = 0; r < rows; r++) for (const c of range(cols + 1)) { const px = c === cols ? W - 9 : X[c] - ch[c] / 2 - 1; if (!c || c === cols || per[c]) continue; back += kelp(px, first + Y[r] + hs[r] + 3, Math.min(54, hs[r] * 0.4), c + r); }
        const sea = [y0 + HU + 12 + bus, first - 18]; if (sea[1] - sea[0] > 34) { const air = s.labs.flatMap((l, i) => (i < cols && l.studies.some((q) => q.state === "run") ? [X[i] + HW / 2 - 8, X[i] + HW / 2 + 8] : [])), stops = [6, ...busy, ...air, W - 6].sort((p, q) => p - q); let gap: [number, number] = [0, 0]; for (let i = 1; i < stops.length; i++) if (stops[i] - stops[i - 1] > gap[1] - gap[0]) gap = [stops[i - 1], stops[i]]; const mid = (sea[0] + sea[1]) / 2, room = gap[1] - gap[0]; if (sea[1] - sea[0] > 78 && room > 260) back += whale(gap[0] + room * 0.38, mid - 4, Math.min(1, (sea[1] - sea[0]) / 110)) + fish(gap[0] + room * 0.76, mid + 4); else if (room > 110) back += fish(gap[0] + room / 2 - 24, mid); }
        front += row.sheets.map((q) => paper(q, s, marks)).join(""); const hh = ground ? hut(s, W - 4, bottom + 26, W * 0.6, f, marks) : hut(s, W - 12, 22, W * 0.6, f, marks), st = strip(s, 4, bottom + 2, W - 8 - (ground && hh.w ? hh.w + 8 : 0), true);
        front += hh.svg + st.svg + (tight ? "" : text(12, 18, h.waits, { size: 20, weight: 700, cls: hot ? "red" : "" }) + text(wide(h.waits, 20, 700) + 28, 18, h.runs, { size: 20, weight: 700, cls: s.running.length && !s.stopped ? "blue" : "" }) + legend(s, wide(h.waits, 20, 700) + wide(h.runs, 20, 700) + 44, W - hut(s, W, 0, W * 0.6, f, []).w - 36)); return { svg: back + rims + cables + front, marks, h: bottom + 2 + st.h + 2 }; } }; } }
  return best ? best.go() : { svg: "", marks: [], h: 0 };
}
// ---------- a phone: the same section, one house under the other, all lines in one shaft on the left ----------
function shaft(s: State, W: number, id: string): { svg: string; marks: Mark[]; h: number } {
  const f: Form = { tag: 24, gap: 4, bend: 2.25 }, marks: Mark[] = [], ways: Way[] = [], h = headline(whole(s)), hx = 22, HW = W - hx - 4; let back = "", front = text(0, 18, h.waits, { size: 20, weight: 700, cls: s.waiting.length ? "red" : "" }) + text(0, 42, h.runs, { size: 20, weight: 700, cls: s.running.length && !s.stopped ? "blue" : "" }) + facts(s).map((t, i) => text(0, 61 + i * 16, t, { size: 12, cls: "soft" })).join("");
  const hh = hut(s, W - 6, 0, W - 40, f, []), top = 54 + facts(s).length * 17 + (hh.h ? hh.h + 4 : 0) + 8, asked = s.waiting.map((v) => studies(s).find((x) => x.id === v)!).filter(Boolean), sheets: Sheet[] = []; let y = top + 98; for (const q of asked) { const p = [14, 13, 12].map((fs) => sheet(s, q, W - 56, fs, true)).find(Boolean) || sheet(s, q, W - 56, 12, false)!; p.x = 32; p.y = y; p.h = Math.max(26, p.h); sheets.push(p); y += p.h + 8; }
  const y0 = y + (asked.length ? 8 : 34), yd = top + 90; back += ship(W, yd, y0 - yd, [], !asked.length, true) + bridge(W / 2, yd, asked.length > 0, 0.95) + lever(s, 40, yd); if (hh.h) front += hut(s, wide(outside(s), 12) + 10 + sum(s.outside.map((q) => tagW(q) + (s.outside.length < 3 && q.answer ? wide(q.answer, 12, 600) + 16 : 4))), top - 8, W - 40, f, marks).svg;
  y = y0 + 44;
  s.labs.forEach((l, i) => { const t = titled(l, HW); let b: House | null = null, H = 190; for (let q = 190; q < 900; q += 10) { const v = build(l, HW, q, f); if (v && (!b || v.score > b.score + 1.5)) { b = v; H = q; } if (q > 260 && b) break; } forms.set(b!, f); back += earth(hx - 2, y + H, HW + 4); const g = house({ lab: l, x: hx, y, w: HW, h: H, house: b!, title: t, air: 24 }, `${id}h${i}`, marks, ways); back += g.back; front += g.top; y += H + t.length * 16 + 36; });
  if (!s.labs.length) { back += vacant(hx, y, HW, 150, f.bend) + earth(hx - 2, y + 150, HW + 4); y += 164; } const st = strip(s, hx, y, W - 2 - hx, true); back += st.svg; y += st.h + 4;
  const tx = 11, runs = ways.map((w) => { const q = sheets.find((p) => p.s.id === w.s.id)!, g = route(s, w.s, [w.x, w.y, w.x, w.lane, tx, w.lane, tx, q.y + HEAD / 2, q.x, q.y + HEAD / 2]), a = g.indexOf("<path"), b = g.indexOf("<path", a + 1); return [`${g.slice(0, b)}</g>`, g.slice(0, a) + g.slice(b)]; });
  return { svg: back + runs.map((r) => r[0]).join("") + runs.map((r) => r[1]).join("") + front + sheets.map((q) => paper(q, s, marks)).join(""), marks, h: y };
}

const draw: Draw = (s0, size) => {
  const h = headline(s0), label = `A section through the sea, with a base on its bed. ${h.waits}. ${h.runs}. ${plural(s0.labs.length, "lab")}, ${plural(studies(s0).length, "study", "studies")}.`;
  return drawn(s0, size, (s) => { if (size.phone) return { ...shaft(s, size.w, size.id), label };
    // the picture to keep is the same section, larger. When it does not fit, the section is laid out on more ground, but never so small that words get hard to read
    for (let k = Math.max(1, size.w / 1180); k > 0.999; k = k > 1 ? Math.max(1, k * (crowd(s) ? 0.85 : 0.96)) : 0) { const d = section(s, size.w / k, size.h / k, size.id); if (!d.h) continue; if (k === 1) return { ...d, label };
      return { h: Math.min(size.h, d.h * k), label, svg: `<g transform="scale(${k})">${d.svg}</g>`, marks: d.marks.map((m) => ({ ...m, x: m.x * k, y: m.y * k, w: m.w * k, h: m.h * k })) }; }
    throw new Error("no room for this factory"); });
};
export default draw;
