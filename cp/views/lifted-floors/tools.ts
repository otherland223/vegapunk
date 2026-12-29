// What stands in a room, by the sign of its stage. Drawn from the front with the depth going up to the right.
import type { Sign } from "../kit.ts";
import { circle, line, lines, path, poly, rect, type P } from "./pen.ts";

export const DX = 1.19;   // sideways for each step of depth
export type Bench = { x: number; y: number; u: number; f: string };   // front left corner on the floor, scale, face
export const WIDTH: Partial<Record<Sign, number>> = { screen: 70, rest: 66, table: 58, racks: 54, crane: 50 };
export function box(cls: string, x: number, y: number, w: number, depth: number, h: number): string {
  const a: P = [x, y], b: P = [x + w, y], s = depth * DX, up = (p: P, k = h): P => [p[0], p[1] - k], to = (p: P): P => [p[0] + s, p[1] - depth];
  return poly("d f", [b, to(b), up(to(b)), up(b)]) + poly(`${cls} f`, [up(a), up(b), up(to(b)), up(to(a))]) + rect(`${cls} f`, x, y - h, w, h);
}
export function tool(sign: Sign, { x, y, u, f }: Bench): string {
  const k = (v: number) => v * u, b = (dx: number, w: number, dep: number, h: number, up = 0, back = 0) => box(f, x + k(dx) + k(back) * DX, y - k(back) - k(up), k(w), k(dep), k(h)), X = (v: number) => x + k(v), Y = (v: number) => y - k(v);
  const legs = (w: number, h: number) => lines("f", [[[X(2), Y(0)], [X(2), Y(h)]], [[X(w - 2), Y(0)], [X(w - 2), Y(h)]]]);
  const table = (w = 42) => b(0, w, 14, 3, 9) + legs(w, 9);
  switch (sign) {
    case "desk": return b(0, 40, 15, 11) + b(7, 12, 7, 1, 11, 3) + line("i", [[X(36), Y(15)], [X(36), Y(29)], [X(28), Y(32)]]) + poly(`${f} f`, [[X(24), Y(27)], [X(33), Y(30)], [X(30), Y(35)], [X(25), Y(33)]]);
    case "shelf": { const e: [P, P][] = []; for (const r of [0, 1, 2]) { e.push([[X(0), Y(1 + r * 10)], [X(42), Y(1 + r * 10)]]); for (let q = 0; q < 11; q++) e.push([[X(2.5 + q * 3.7), Y(1 + r * 10)], [X(2.5 + q * 3.7), Y(r * 10 + ((q * 7 + r) % 3 ? 9 : 7))]]); } return b(0, 42, 8, 31) + lines("f", e); }
    case "cabinets": return b(0, 40, 11, 25) + [0, 1, 2].map((r) => rect(`${f} f`, X(3), Y(9 + r * 7.6), k(34), k(6)) + line("i", [[X(17), Y(6 + r * 7.6)], [X(23), Y(6 + r * 7.6)]])).join("");
    case "board": return lines("i", [[[X(5), Y(0)], [X(9), Y(12)]], [[X(35), Y(0)], [X(38), Y(12)]]]) + poly(`${f} f`, [[X(0), Y(9)], [X(41), Y(9)], [X(51), Y(33)], [X(10), Y(33)]]) + lines("f", [[[X(4), Y(18)], [X(45), Y(18)]], [[X(15), Y(9)], [X(25), Y(33)]], [[X(8), Y(13)], [X(12), Y(13)]]]);
    case "door": return rect(`${f} i`, X(8), Y(34), k(26), k(34)) + rect(`${f} f`, X(11), Y(31), k(20), k(31)) + circle("i", X(28), Y(15), Math.max(1, k(1.6))) + rect(`${f} f`, X(38), Y(22), k(6), k(9));
    case "open door": return rect("d i", X(8), Y(34), k(26), k(34)) + poly(`${f} i`, [[X(8), Y(0)], [X(-4), Y(-5)], [X(-4), Y(29)], [X(8), Y(34)]]) + circle("i", X(-1), Y(12), Math.max(1, k(1.4))) + line("f", [[X(16), Y(8)], [X(28), Y(8)], [X(24), Y(11)]]);
    case "screen": return b(0, 68, 14, 11) + [8, 37].map((q) => b(q, 24, 3, 16, 12, 6) + line("i", [[X(q + 10), Y(21)], [X(q + 15), Y(26)], [X(q + 19), Y(23)], [X(q + 27), Y(31)]])).join("");
    case "cards": return rect(`${f} f`, X(0), Y(38), k(42), k(25)) + [0, 1, 2, 3, 4, 5].map((q) => rect(`${f} f`, X(4 + (q % 3) * 12.5), Y(35 - Math.floor(q / 3) * 11), k(9), k(8))).join("");
    case "scales": return lines("i", [[[X(21), Y(0)], [X(21), Y(31)]], [[X(4), Y(27)], [X(38), Y(27)]], [[X(13), Y(0)], [X(29), Y(0)]]]) + [4, 38].map((q) => path(`${f} f`, `M${X(q - 7)} ${Y(12)}q${k(7)} ${k(7)} ${k(14)} 0ZM${X(q)} ${Y(27)}L${X(q - 7)} ${Y(12)}M${X(q)} ${Y(27)}L${X(q + 7)} ${Y(12)}`)).join("");
    case "typewriter": return b(0, 40, 15, 11) + b(9, 20, 8, 6, 11, 3) + b(15, 11, 1, 9, 17, 8);
    case "table": return table(56) + b(8, 11, 8, 1, 12, 3) + b(30, 11, 8, 1, 12, 3) + [10, 36].map((q) => rect(`${f} f`, X(q), Y(5), k(9), k(3)) + lines("f", [[[X(q + 2), Y(2)], [X(q + 1), Y(-3)]], [[X(q + 7), Y(2)], [X(q + 8), Y(-3)]]])).join("");
    case "flask": return table() + path(`${f} i`, `M${X(17)} ${Y(33)}h${k(6)}M${X(18)} ${Y(33)}v${k(7)}l${k(-7)} ${k(12)}h${k(18)}l${k(-7)} ${k(-12)}v${k(-7)}`) + line("f", [[X(14), Y(19)], [X(26), Y(19)]]) + circle(`${f} f`, X(36), Y(17), k(4));
    case "racks": return [0, 18, 36].map((q) => b(q, 14, 10, 34) + [0, 1, 2, 3, 4].map((r) => rect(`${f} f`, X(q + 2), Y(8 + r * 6.4), k(10), k(4.6))).join("")).join("");
    case "paper": return table() + [0, 1, 2, 3, 4].map((r) => b(12, 18, 9, 1.6, 12 + r * 1.8, 2)).join("");
    case "tubes": return table() + rect(`${f} f`, X(8), Y(20), k(30), k(4)) + [0, 1, 2, 3, 4].map((q) => path(`${f} f`, `M${X(10 + q * 5.6)} ${Y(29)}v${k(12)}q${k(1.8)} ${k(3)} ${k(3.6)} 0v${k(-12)}Z`)).join("");
    case "crane": return lines("i", [[[X(10), Y(0)], [X(10), Y(38)]], [[X(15), Y(0)], [X(15), Y(38)]], [[X(2), Y(38)], [X(48), Y(38)]], [[X(15), Y(33)], [X(48), Y(33)]], [[X(4), Y(0)], [X(21), Y(0)]]]) + lines("f", [0, 1, 2, 3, 4].flatMap((r): [P, P][] => [[[X(10), Y(r * 7)], [X(15), Y(r * 7 + 7)]], [[X(17 + r * 6), Y(33)], [X(20 + r * 6), Y(38)]]]).concat([[[X(40), Y(33)], [X(40), Y(19)]]])) + rect(`${f} f`, X(34), Y(19), k(12), k(8));
    case "rest": return b(0, 64, 9, 28) + lines("f", [[[X(0), Y(14)], [X(64), Y(14)]], ...[0, 1, 2, 3, 4, 5, 6].map((q): [P, P] => [[X(5 + q * 8), Y(14)], [X(5 + q * 8), Y(23 - (q % 3))]])]);
    default: return table() + b(10, 13, 9, 7, 12, 2);
  }
}
