// One eye high above the middle of the plan. z = 1 is the cut of the walls and lies on the page as it is; z = 0 is the floor, a little smaller.
import type { Sign } from "../kit.ts";
import { circle, lines, poly, type P } from "./pen.ts";
export type Eye = { x: number; y: number; k: number };
const scale = (e: Eye, z: number) => 1 / (1 / e.k - z * (1 / e.k - 1));
export const see = (e: Eye, p: P, z = 0): P => { const k = scale(e, z); return [e.x + (p[0] - e.x) * k, e.y + (p[1] - e.y) * k]; };
export const under = (e: Eye, p: P, z = 0): P => { const k = scale(e, z); return [e.x + (p[0] - e.x) / k, e.y + (p[1] - e.y) / k]; };   // the place below a point of the page
const corners = (x: number, y: number, w: number, h: number): P[] => [[x, y], [x + w, y], [x + w, y + h], [x, y + h]];

// a box, given by its top as it lies on the page; n = sheets in the pile
export function box(e: Eye, top: { x: number; y: number; w: number; h: number }, z1: number, z0: number, cls: { top: string; side: string; edge: string }, n = 0): string {
  const at = (p: P, z: number) => see(e, under(e, p, z1), z), c = corners(top.x, top.y, top.w, top.h), low = c.map((p) => at(p, z0)); let svg = "";
  const face = (a: number, b: number) => { svg += poly(cls.side, [c[a], c[b], low[b], low[a]]); if (n > 1) svg += lines(cls.edge, Array.from({ length: n - 1 }, (_, i): [P, P] => { const t = (i + 1) / n, m = (p: P, q: P): P => [p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t]; return [m(c[a], low[a]), m(c[b], low[b])]; })); };
  if (top.x > e.x) face(0, 3); if (top.x + top.w < e.x) face(1, 2); if (top.y > e.y) face(0, 1); if (top.y + top.h < e.y) face(3, 2);
  return svg + `<rect class="${cls.top}" x="${top.x.toFixed(1)}" y="${top.y.toFixed(1)}" width="${top.w.toFixed(1)}" height="${top.h.toFixed(1)}"/>`;
}

// what stands on the bench of a stage, from above, by its sign: x, y is the middle on the page, u the scale
export function tool(e: Eye, sign: Sign, x: number, y: number, u: number, f: string): string {
  const b = (dx: number, dy: number, w: number, h: number, z1: number, z0 = 0.12) => box(e, { x: x + dx * u, y: y + dy * u, w: w * u, h: h * u }, z1, z0, { top: `${f} f`, side: "d f", edge: "f" }), L = (cls: string, a: number[][]) => lines(cls, a.map(([p, q, r, s]): [P, P] => [[x + p * u, y + q * u], [x + r * u, y + s * u]])), C = (cls: string, dx: number, dy: number, r: number) => circle(cls, x + dx * u, y + dy * u, r * u), R = (k: number) => Array.from({ length: k }, (_, i) => i);
  switch (sign) {
    case "desk": return b(-11, -5, 15, 12, 0.16) + L("f", [[-8, -1, 1, -1], [-8, 2, 1, 2], [-8, 5, -2, 5]]) + L("i", [[10, -7, 5, -3]]) + C(`${f} i`, 4, -2, 3.6);
    case "shelf": return R(7).map((r) => b(-13 + r * 3.8, -8, 3, 15, 0.22 + 0.05 * ((r * 5) % 3))).join("");
    case "cabinets": return R(3).map((r) => b(-12, -8 + r * 6, 24, 5, 0.3) + L("i", [[-3, -5.5 + r * 6, 3, -5.5 + r * 6]])).join("");
    case "board": return b(-13, -8, 26, 17, 0.26) + L("f", [[-13, 0, 13, 0], [-3, -8, -3, 9], [-10, -5, -5, -5]]) + L("i", [[4, -6, 4, 6], [4, 6, 11, 6]]);
    case "door": return b(-10, -8, 20, 17, 0.36) + C(`${f} f`, 0, 0, 5) + L("i", [[-3.5, -3.5, 3.5, 3.5], [3.5, -3.5, -3.5, 3.5]]);
    case "open door": return L("i", [[-10, 8, 10, 8]]) + b(-10, -8, 3, 16, 0.36) + `<path class="f" d="M${x - 7 * u} ${y - 8 * u}Q${x + 9 * u} ${y - 8 * u} ${x + 9 * u} ${y + 8 * u}"/>`;
    case "screen": return b(-14, -8, 12, 4, 0.34) + b(1, -8, 12, 4, 0.34) + b(-12, 1, 23, 6, 0.16) + L("f", [[-12, 4, 11, 4], [-6, 1, -6, 7], [0, 1, 0, 7], [6, 1, 6, 7]]);
    case "cards": return R(6).map((r) => b(-13 + (r % 3) * 9, -8 + Math.floor(r / 3) * 9, 7.4, 7, 0.15)).join("");
    case "scales": return b(-1.5, -8, 3, 16, 0.3) + L("i", [[-9, 0, 9, 0]]) + C(`${f} i`, -9, 0, 5) + C(`${f} i`, 9, 0, 5) + C("f", -9, 0, 2.6) + C("f", 9, 0, 2.6);
    case "typewriter": return b(-11, -2, 22, 10, 0.24) + b(-7, -8, 14, 7, 0.3) + L("f", [[-9, 1.5, 9, 1.5], [-9, 4.5, 9, 4.5]]);
    case "table": return b(-13, -6, 26, 12, 0.2) + b(-10, -4, 7, 8, 0.23, 0.2) + b(3, -4, 7, 8, 0.23, 0.2) + L("f", [[-8, -1, -5, -1], [5, -1, 8, -1], [-8, 2, -5, 2], [5, 2, 8, 2]]);
    case "flask": return C(`${f} i`, -5, 1, 7) + C(`${f} i`, -5, 1, 2.4) + C(`${f} f`, 8, -3, 3.6) + C(`${f} f`, 8, 5, 2.4);
    case "racks": return R(3).map((r) => b(-14 + r * 10, -8, 7.5, 17, 0.4) + L("f", R(4).map((q) => [-13 + r * 10, -5 + q * 3.6, -8 + r * 10, -5 + q * 3.6]))).join("");
    case "paper": return b(-9, -7, 17, 14, 0.3) + L("f", [[-6, -3, 5, -3], [-6, 0, 5, 0], [-6, 3, 1, 3]]);
    case "tubes": return b(-13, -4, 26, 9, 0.18) + R(5).map((r) => C(`${f} i`, -10 + r * 5, 0.5, 1.9)).join("");
    case "crane": return b(-14, -2, 28, 4, 0.4) + L("f", R(6).map((r) => [-13 + r * 5, r % 2 ? 2 : -2, -8 + r * 5, r % 2 ? -2 : 2])) + b(-10, -7, 6, 14, 0.3) + b(5, 3, 7, 6, 0.2);
    case "rest": return R(3).map((r) => b(-13, -8 + r * 6, 26, 4.6, 0.2 + 0.07 * r) + L("f", R(6).map((q) => [-10 + q * 4, -7 + r * 6, -10 + q * 4, -4 + r * 6]))).join("");
    default: return b(-11, -5, 22, 12, 0.2) + b(-5, -2, 8, 6, 0.28, 0.2);
  }
}
