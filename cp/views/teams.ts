// The mark of a project on which more than one team works: a small tile for each team, behind the code of the project. A team that is done has
// its colour and its sign, the present one an edge of ink, a later one is open. kit.ts gives it to the views, static/draw.css paints it.
import { esc, n, text, type Study, type Type, type Weight } from "./kit.ts";
import { wide } from "../lib/type.ts";

export type TeamKind = "r" | "e" | "s" | "d";
export type Leg = { name: string; kind: TeamKind | ""; state: "past" | "now" | "later"; cost: number | null };   // kind "": a team without a sign of its own
export const TEAM_SIGNS: Record<TeamKind, string> = { r: '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l6 6"/>', e: '<path d="M8 3h8M10 3v6L4.500 20h15L14 9V3M7.500 15h9"/>', s: '<path d="M8 6l-5 6 5 6M16 6l5 6-5 6"/>', d: '<circle cx="12" cy="12" r="9"/><path d="M16 8l-2.500 5.500L8 16l2.500-5.500z"/>' };
export const TEAM_TONES: Record<TeamKind | "", string> = { d: "laba", r: "labb", s: "labc", e: "labd", "": "" };   // the colours of the teams in docs/IDENTITY.md, only for this small tile, which always has the sign
const SAYS = { past: "done", now: "works on it now", later: "comes later" };
export const teamsWord = (x: Pick<Study, "teams">) => (x.teams ? `${x.teams.length} teams` : "");
export const teamsSay = (x: Pick<Study, "teams">) => (x.teams ? `${teamsWord(x)}: ${x.teams.map((l) => `${l.name} ${SAYS[l.state]}`).join(", ")}` : "");
export const tile = (l: Leg, x: number, y: number, a: number) => `<g class="team${l.state} ${TEAM_TONES[l.kind]}"><rect x="${n(x)}" y="${n(y)}" width="${n(a)}" height="${n(a)}"/>${l.kind ? `<g class="teamsign" transform="translate(${n(x + a * 0.14)} ${n(y + a * 0.14)}) scale(${(a * 0.03).toFixed(3)})">${TEAM_SIGNS[l.kind]}</g>` : ""}</g>`;
// tiles in a row: a is the edge of one
export const tilesWide = (ls: Leg[], a: number) => (ls.length ? ls.length * (a + 2) - 2 : 0);
export const tiles = (ls: Leg[], x: number, y: number, a: number) => ls.map((l, i) => tile(l, x + i * (a + 2), y, a)).join("");
// the code of a project with its tiles, in place of text(x, y, study.code, ...): every view that uses these two shows the teams
const edge = (size: number) => size + 1, gap = (size: number) => size * 0.4;
const marksWide = (x: Study, a: number) => (x.tight ? a : tilesWide(x.teams || [], a));
const marks = (x: Study, X: number, Y: number, a: number) => (x.tight ? `<g class="teamnow"><rect x="${n(X)}" y="${n(Y)}" width="${n(a)}" height="${n(a)}"/>${text(X + a / 2, Y + a / 2 + 4.2, String(x.teams!.length), { size: 12, weight: 700, anchor: "middle" })}</g>` : tiles(x.teams!, X, Y, a));
export const codeWide = (x: Study, size: number, weight: Weight = 700) => wide(x.code, size, weight) + (x.teams ? (x.tight ? 3 : gap(size)) + marksWide(x, edge(size)) : 0);
export function codeText(X: number, Y: number, x: Study, o: Type = {}): string {
  if (!x.teams) return text(X, Y, x.code, o); const size = o.size || 13, all = codeWide(x, size, o.weight), left = X - (o.anchor === "middle" ? all / 2 : o.anchor === "end" ? all : 0), a = edge(size);
  return text(left, Y, x.code, { ...o, anchor: "start" }) + `<g>${marks(x, left + all - marksWide(x, a), Y - size * 0.36 - a / 2, a)}<title>${esc(teamsSay(x))}</title></g>`;
}
// the same where the code stands in a round thing: the tiles go below it
export const codeHalf = (x: Study, size: number, weight: Weight = 700) => (x.teams ? Math.hypot(Math.max(wide(x.code, size, weight), marksWide(x, size)) / 2, size * 0.8) : wide(x.code, size, weight) / 2);   // half as wide as the thing must be
export const codeOver = (X: number, Y: number, x: Study, o: Type = {}): string => { const size = o.size || 13; return x.teams ? text(X, Y - size * 0.45, x.code, { ...o, anchor: "middle" }) + `<g>${marks(x, X - marksWide(x, size) / 2, Y - size * 0.15, size)}<title>${esc(teamsSay(x))}</title></g>` : text(X, Y, x.code, { ...o, anchor: "middle" }); };
// what a project is called where there is room: its whole title when its topic is only the beginning of it
export const nameOf = (x: Study, max: number, size = 13, weight: Weight = 500) => (x.short && x.title.startsWith(x.short) && wide(x.title, size, weight) <= max ? x.title : x.short);
