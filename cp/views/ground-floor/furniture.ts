// Furniture seen from above, drawn with exact lines. A stage says by its sign what it is about; a sign that is not known gets a plain table.
import { n, type Sign } from "../kit.ts";

export const FW = 60, FH = 28;   // the space that one piece needs at scale 1
export function furniture(sign: Sign, cx: number, cy: number, k: number, wide: number): string {   // wide: the free width at scale 1
  const X = (v: number) => n(cx + v * k), Y = (v: number) => n(cy + (v - FH / 2) * k);
  const R = (x: number, y: number, w: number, h: number, c = "") => `<rect${c ? ` class="${c}"` : ""} x="${X(x)}" y="${Y(y)}" width="${n(w * k)}" height="${n(h * k)}"/>`;
  const O = (x: number, y: number, r: number, c = "") => `<circle${c ? ` class="${c}"` : ""} cx="${X(x)}" cy="${Y(y)}" r="${n(r * k)}"/>`, L = (...p: number[]) => `<path d="M${p.map((v, i) => (i % 2 ? Y(v) : X(v))).join(" ")}"/>`;
  const each = (m: number, f: (i: number) => string) => Array.from({ length: m }, (_, i) => f(i)).join(""), seat = (x: number, y: number) => O(x, y, 3.2), row = (w: number, most: number) => Math.max(1, Math.min(most, Math.floor(wide / w))), mid = (i: number, m: number, w: number) => (i - (m - 1) / 2) * w;
  const g: Record<string, () => string> = {
    desk: () => R(-20, 3, 40, 14) + R(-6, 6, 11, 8) + L(9, 7, 15, 7) + L(9, 10, 15, 10) + seat(0, 22) + seat(-26, 10),
    shelf: () => [0, 15].map((y) => R(-29, y + 1, 58, 9) + each(13, (i) => L(-29 + (i + 1) * 4.15, y + 1, -29 + (i + 1) * 4.15, y + 10))).join(""),
    cabinets: () => [7, 21].map((y) => { const m = row(15, 8); return each(m, (i) => O(mid(i, m, 15), y, 5.7) + O(mid(i, m, 15), y, 2)); }).join(""),
    board: () => `<path d="M${X(-25)} ${Y(4)}L${X(22)} ${Y(1)}L${X(24)} ${Y(16)}L${X(-23)} ${Y(19)}Z"/>` + L(-19, 8, 17, 5.7) + L(-10, 3.5, -8.5, 17.5) + `<path d="M${X(3)} ${Y(14)}a${n(7 * k)} ${n(7 * k)} 0 0 1 ${n(12 * k)} ${n(-3 * k)}"/>` + seat(0, 24),
    door: () => R(-22, 2, 44, 22, "deep") + O(-2, 13, 8) + L(-10, 13, -5, 13) + L(1, 13, 6, 13) + L(-2, 5, -2, 10) + L(-2, 16, -2, 21) + O(-2, 13, 2.6) + L(15, 6, 15, 20),
    screen: () => { const m = row(24, 10); return each(m, (i) => { const x = mid(i, m, 24); return R(x - 11, 2, 22, 12) + R(x - 7, 3.6, 14, 3.4, "deep") + R(x - 6, 8.8, 12, 2.6) + seat(x, 20); }); },
    cards: () => R(-30, 0, 60, 4, "deep") + each(5, (i) => R(-28 + i * 11.6, 6, 8.5, 6)) + R(-16, 18, 32, 8),
    scales: () => [-18, 18].map((x) => R(x - 13, 3, 26, 12) + R(x - 5, 5.5, 10, 7) + seat(x, 21)).join("") + L(0, 0, 0, 27),
    typewriter: () => R(-25, 3, 50, 13) + R(-18, 5.5, 8, 8) + R(-6, 5, 14, 9, "deep") + L(-4, 8, 6, 8) + L(-4, 11, 6, 11) + O(18, 9.5, 3.4) + seat(1, 22),
    table: () => O(0, 14, 9.5) + [0.3, 1.35, 2.4, 3.45, 4.5, 5.55].map((t) => seat(15 * Math.cos(t), 14 + 11.5 * Math.sin(t) * 0.95)).join(""),
    flask: () => { const m = row(24, 8); return R(-m * 12, 4, m * 24, 13) + each(m, (i) => { const x = mid(i, m, 24); return O(x - 5, 10.5, 3.6) + O(x + 5, 10.5, 2.3) + O(x - 5, 10.5, 1.2) + seat(x, 23); }); },
    racks: () => { const m = row(17, 14); return [1, 16].map((y) => each(m, (i) => R(mid(i, m, 17) - 7, y, 14, 11) + L(mid(i, m, 17) - 7, y + 3.6, mid(i, m, 17) + 7, y + 3.6) + L(mid(i, m, 17) - 7, y + 7.2, mid(i, m, 17) + 7, y + 7.2))).join(""); },
    paper: () => R(-26, 4, 52, 14) + each(4, (i) => R(-23 + i * 12, 6, 8, 10) + L(-21.5 + i * 12, 9, -16.5 + i * 12, 9) + L(-21.5 + i * 12, 12, -16.5 + i * 12, 12)) + seat(0, 23),
    tubes: () => [3, 17].map((y) => R(-24, y, 48, 9) + each(7, (i) => O(-19.5 + i * 6.5, y + 4.5, 2.1))).join(""),
    crane: () => R(-28, 1, 56, 3) + R(-28, 24, 56, 3) + R(-7, 2, 6, 24, "deep") + L(-4, 14, 14, 14) + R(9, 9, 11, 10) + L(9, 9, 20, 19) + L(20, 9, 9, 19),
    "open door": () => `<path d="M${X(-12)} ${Y(26)}V${Y(3)}A${n(23 * k)} ${n(23 * k)} 0 0 1 ${X(11)} ${Y(26)}"/>` + L(-24, 26, -12, 26) + L(11, 26, 24, 26) + L(19, 6, 19, 18) + L(16, 9.5, 19, 6, 22, 9.5),
    "": () => R(-15, 6, 30, 15) + seat(-8, 2) + seat(8, 2) + seat(-8, 25) + seat(8, 25) };
  return (g[sign] || g[""])();
}
