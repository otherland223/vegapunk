// A yard in plan. The hulls lie parallel to the shore and move sideways on rails, stage by stage, from the shed to the water.
import { codeText, back, text, wide, wrap, type Lab, type Study } from "../kit.ts";
import { tool, type Eye } from "./eye.ts";
import { circle, line, lines, path, rect, type P } from "./pen.ts";
export const GAP = 5;
export type Kit = { tw: number; th: number; bow: number };   // the plate with the code, the bow in front of it
export type Spot = { s: Study; x: number; y: number; w: number; h: number };
type Step = { at: number; ss: Study[]; n: number; h: number; name: boolean; soft: boolean };
export type Plan = { steps: Step[]; h: number; shed: number; names: string[]; one: boolean; left: number; tools: boolean; per: number; pitch: number; lane: number; bare: boolean };

const open = (s: Study) => s.state === "wait" || s.state === "run", sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0), order = (s: Study) => (s.state === "wait" ? 2 : s.state === "run" ? 1 : 0);
export const live = (l: Lab) => l.studies.some(open);
export function note(l: Lab): string { const k = (q: string) => l.studies.filter((s) => s.state === q).length, r = k("run"), w = k("wait"); return [l.note, [r ? `${r} ${r === 1 ? "runs" : "run"}` : "", w ? `${w} ${w === 1 ? "waits" : "wait"}` : ""].filter(Boolean).join(", ") || (l.busy ? "looks for ideas" : "idle")].filter(Boolean).join(", "); }

// what a yard needs at a width; bare: a stage where nobody stands gives up its name
export function plan(lab: Lab, w: number, k: Kit, bare: boolean): Plan | null {
  const last = lab.stages.length - 1, asks = lab.studies.filter((s) => s.state === "wait").length, lane = asks ? asks * GAP + 6 : 5, sets = lab.stages.map((_, at) => lab.studies.filter((s) => s.stage === at).sort((a, b) => order(a) - order(b))), nameW = Math.max(0, ...lab.stages.map((g, i) => (bare && !sets[i].length ? 0 : wide(g.name, 12, i === last ? 700 : 500)))) + 10, len = k.tw + k.bow, tools = w - nameW - lane - 27 >= 2.2 * (len + 5), left = nameW + (tools ? 27 : 0), area = w - 11 - left - lane, per = Math.floor((area + 4) / (len + 4)); if (per < 1) return null;
  const names = wrap(lab.name, w - 22, 14, 700), one = names.length === 1 && wide(lab.name, 14, 700) + wide(note(lab), 12) + 34 <= w, shed = (names.length + (one ? 0 : 1)) * 14.5 + 8;
  const steps = sets.map((ss, at): Step => { const n = Math.ceil(ss.length / per), run = ss.some((s) => s.state === "run"); return { at, ss, n, h: ss.length ? n * (k.th + 2.5) + (run ? 5 : 1.5) : at === last ? 17 : bare ? 5 : 13.5, name: !bare || ss.length > 0 || at === last, soft: !ss.length }; });
  return { steps, h: shed + sum(steps.map((s) => s.h)) + 15, shed, names, one, left, tools, per, pitch: Math.min(len + 44, (area + 4) / per), lane, bare };
}

export function hull(x: number, y: number, w: number, h: number, bow: number, done: boolean, cls: string): string {   // from above, the bow on the right; planked when finished, open ribs before
  const X = x + w, n = x + w - bow, c = y + h / 2, body = `M${n} ${y}H${x + 4}Q${x} ${y} ${x} ${y + 4}V${y + h - 4}Q${x} ${y + h} ${x + 4} ${y + h}H${n}Z`.replace(/\d+\.\d+/g, (v) => Number(v).toFixed(1)), front = `M${n.toFixed(1)} ${y.toFixed(1)}Q${(X - 3).toFixed(1)} ${(y + 1).toFixed(1)} ${X.toFixed(1)} ${c.toFixed(1)}Q${(X - 3).toFixed(1)} ${(y + h - 1).toFixed(1)} ${n.toFixed(1)} ${(y + h).toFixed(1)}Z`;
  return path(`bow${done ? " shut" : ""}`, front) + (done ? circle("i w", n + bow * 0.38, c, 2.1) : lines("rib", [0.22, 0.46, 0.7].map((t): [P, P] => { const q = h * (0.5 - 0.42 * t * t); return [[n + bow * t, c - q], [n + bow * t, c + q]]; }))) + path(cls, body) + (w - bow > 44 ? rect("cabin", x + 4, c - 4.5, 6, 9) : "");
}
export type Drawn = { svg: string; ships: string; spots: Spot[]; exits: { s: Study; ps: P[]; x: number }[] };
export function build(lab: Lab, q: Plan, X: number, Y: number, w: number, h: number, up: boolean, k: Kit, eye: Eye, kind: (s: Study) => string): Drawn {
  const f = live(lab) ? "w" : "g", last = lab.stages.length - 1, dir = up ? 1 : -1, at = (d: number) => (up ? Y + d : Y + h - d), top = (d: number, hh: number) => (up ? Y + d : Y + h - d - hh), spots: Spot[] = [], exits: Drawn["exits"] = [];
  // what is over goes to the steps, the ones with hulls first
  const over = Math.max(0, h - q.h), room = q.steps.map((s) => (s.ss.length ? s.n * 13 : q.bare ? 0 : 11)), share = Math.min(1, over / Math.max(1, sum(room))), hs = q.steps.map((s, i) => s.h + room[i] * share), rest = over - sum(room) * share, shed = q.shed + Math.min(26, rest * 0.5); let d = shed + 5, svg = "", ships = "";
  const quay = d + sum(hs.slice(0, last)) + 3, x0 = X + q.left + 7, x1 = X + w - 4 - q.lane;
  // ground, rails, shed
  svg += rect(`${f} o`, X, top(0, quay), w, quay); const rails: [P, P][] = [], ties: [P, P][] = []; const nr = Math.max(1, Math.floor((x1 - x0) / 52)); for (let i = 0; i < nr; i++) { const rx = x0 + ((i + 0.5) * (x1 - x0)) / nr; rails.push([[rx - 9, at(shed)], [rx - 9, at(quay + 9)]], [[rx + 9, at(shed)], [rx + 9, at(quay + 9)]]); for (let v = shed + 6; v < quay + 6; v += 7) ties.push([[rx - 12, at(v)], [rx + 12, at(v)]]); } svg += lines("h", ties) + lines("f", rails);
  const sy = top(3, shed - 3); svg += rect("w i", X + 4, sy, w - 8, shed - 3); const roof: [P, P][] = []; for (let v = X + 10; v < X + w - 5; v += 6) roof.push([[v, sy], [v, sy + 3.5]], [[v, sy + shed - 6.5], [v, sy + shed - 3]]); svg += lines("f", roof); const doors: [P, P][] = rails.filter((_, i) => i % 2 === 0).map(([a]) => [[a[0] - 4, at(shed)], [a[0] + 22, at(shed)]]); svg += lines("cut", doors);
  const lh = 14.5, block = (q.names.length + (q.one ? 0 : 1)) * lh, t0 = sy + (shed - 3 - block) / 2 + 11.5; q.names.forEach((t, i) => (svg += text(X + 12, t0 + i * lh, t, { size: 14, weight: 700 }))); svg += q.one ? text(X + w - 12, t0, note(lab), { size: 12, anchor: "end", cls: "soft" }) : text(X + 12, t0 + q.names.length * lh, note(lab), { size: 12, cls: "soft" });
  if (q.tools) svg += rect(`${f} f`, X + 4, top(shed + 3, quay - shed - 7), 24, quay - shed - 7);
  // the steps
  const len = k.tw + k.bow, waits: { s: Study; y: number; x: number }[] = [];
  q.steps.forEach((s, i) => { const wet = i === last; if (wet) d = quay + 5; const hh = hs[i], y = top(d, hh), c = y + hh / 2, n = X + 4 + q.left - 6; if (i > 0 && !wet) svg += line("h2", [[X + (q.tools ? 28 : 4), at(d)], [x0 - 2, at(d)]]);
    if (s.name) svg += text(n, c + 4.2, lab.stages[i].name, { size: 12, anchor: "end", weight: wet ? 700 : 500, cls: wet ? "" : "soft" }); if (q.tools && !wet && hh > 9) svg += tool(eye, lab.stages[i].sign, X + 16, c, Math.min(0.78, (hh - 1) / 20), f);
    const rows = s.n, rh = (hh - (s.ss.some((v) => v.state === "run") ? 3 : 0)) / Math.max(1, rows);
    s.ss.forEach((v, j) => { const r = Math.floor(j / q.per), inRow = Math.min(q.per, s.ss.length - r * q.per), col = j - r * q.per, rr = up ? r : rows - 1 - r, pw = Math.min(q.pitch, (x1 - x0 + 4) / Math.max(1, inRow)), x = x0 + col * pw + (pw - 4 - len > 26 ? 2 : 0), yy = y + (hh - rh * rows) / 2 + rr * rh + (rh - k.th) / 2, nb = back(v), free = pw - len - 6;
      const plates = nb && free > 7 ? Math.min(nb, Math.floor((free > 26 ? free - 24 : free - 2) / 2)) : 0, px = x + len + 4; let g = ""; if (wet) g += lines("moor", [[[x + 5, up ? yy : yy + k.th], [x + 1, at(quay)]], [[x + len - k.bow - 4, up ? yy : yy + k.th], [x + len - k.bow, at(quay)]]]);
      g += hull(x, yy, len, k.th, k.bow, v.stage === last, "tag"); if (v.state === "run") { const a = x - 4.5, b = x + len - k.bow * 0.5; g += `<g class="crane">${rect("beam", a, yy - 3.5, 4, k.th + 7)}${rect("beam", b, yy - 3.5, 4, k.th + 7)}${lines("gird", [[[a, yy - 2.5], [b + 4, yy - 2.5]], [[a, yy + k.th + 2.5], [b + 4, yy + k.th + 2.5]]])}</g>`; }
      if (plates > 0) g += lines("plate", Array.from({ length: plates }, (_, z): [P, P] => [[px + z * 2, yy + 3], [px + z * 2, yy + k.th - 3]])); if (nb && free > 26) { const t = `${nb}×`; if (plates * 2 + wide(t, 12) + 4 < free) g += (wet ? "" : rect(f, px + plates * 2, yy + k.th / 2 - 6, wide(t, 12) + 4, 12)) + text(px + plates * 2 + 2, yy + k.th / 2 + 4.3, t, { size: 12, cls: "soft" }); }
      const words = v.stage === last && !nb ? v.answer : ""; if (words && wide(words, 12) + 6 < pw - len) g += text(px + 1, yy + k.th / 2 + 4.3, words, { size: 12 }); else if (open(v) && col === inRow - 1 && v.short) { const x2 = px + (nb ? plates * 2 + wide(`${nb}×`, 12) + 8 : 0); if (x2 + wide(v.short, 12, 600) < x1) g += rect(f, x2 - 3, yy + k.th / 2 - 7, wide(v.short, 12, 600) + 6, 14) + text(x2, yy + k.th / 2 + 4.3, v.short, { size: 12, weight: 600, cls: "red" }); }
      ships += `<g data-for="${v.id}" class="${kind(v)}">${g}${codeText(x + k.tw / 2 + (k.tw > 44 ? 5 : 1), yy + k.th / 2 + 4.4, v, { size: 12.5, weight: 700, anchor: "middle", cls: "code" })}</g>`; spots.push({ s: v, x, y: yy, w: len, h: k.th }); if (v.state === "wait") waits.push({ s: v, x: x + len - 2, y: yy + k.th / 2 }); }); d += hh; });
  // the shore: a wall with bollards
  svg += line("cut", [[X, at(quay)], [X + w, at(quay)]]) + line("f", [[X, at(quay + 3)], [X + w, at(quay + 3)]]); for (let v = X + 14; v < X + w - 6; v += 26) svg += circle("k", v, at(quay - 3), 1.6);
  // ways: along the step to the edge of the yard, then over the shore. The one from farthest inland keeps outside
  waits.sort((a, b) => (a.y - b.y) * dir || a.x - b.x); const used = new Map<string, number>(); waits.forEach((v, i) => { const key = v.y.toFixed(0), m = waits.filter((z) => z.y.toFixed(0) === key).length, c = used.get(key) || 0; used.set(key, c + 1); const y = v.y + (m > 1 ? dir * (c - (m - 1) / 2) * 5 : 0), x = X + w - 6 - i * GAP; exits.unshift({ s: v.s, x, ps: [[v.x, y], [x, y]] }); });
  return { svg, ships, spots, exits };
}
