// The pen of the line drawings: flat pieces with a class for their line and one for their face (style.css has the paint).
// o outline, i inner edge, f fine line, h hair line; w white, g quiet grey, d deeper grey, k black, no face without one.
import { n } from "../kit.ts";
export type P = [number, number];
const at = (p: P) => `${n(p[0])} ${n(p[1])}`;
export const poly = (cls: string, ps: P[]) => `<path class="${cls}" d="M${ps.map(at).join("L")}Z"/>`;
export const line = (cls: string, ps: P[]) => `<path class="${cls}" d="M${ps.map(at).join("L")}"/>`;
export const lines = (cls: string, xs: [P, P][]) => (xs.length ? `<path class="${cls}" d="${xs.map(([a, b]) => `M${at(a)}L${at(b)}`).join("")}"/>` : "");
export const rect = (cls: string, x: number, y: number, w: number, h: number) => `<rect class="${cls}" x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}"/>`;
export const circle = (cls: string, x: number, y: number, r: number) => `<circle class="${cls}" cx="${n(x)}" cy="${n(y)}" r="${n(r)}"/>`;
export const oval = (cls: string, x: number, y: number, rx: number, ry: number) => `<ellipse class="${cls}" cx="${n(x)}" cy="${n(y)}" rx="${n(rx)}" ry="${n(ry)}"/>`;
export const path = (cls: string, d: string) => `<path class="${cls}" d="${d}"/>`;
