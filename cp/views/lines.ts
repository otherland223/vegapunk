// What the two start views share (tracks and stages): how a project is named, its ring, its small plate, the name plate of a lab, the
// legend. They measure in units: a pen multiplies all by u, so a drawing with few projects gets larger without another plan.
import { back, codeText, codeWide, esc, n, text, wide, type Lab, type State, type Study, type Weight } from "./kit.ts";
import { costWord, kind, off, open, path, ranked, rect, stateWord, teams, type Team } from "./forms.ts";

export type Crew = Team & { key: string; open: Study[]; rest: Study[] };   // open: not finished and not ended, the most urgent first
export function crews(s: State): Crew[] {   // the labs with something that waits stand first, else in their order. Last what was made outside
  const all = teams(s).map((t, i): Crew => { const l: Lab = s.labs[i], xs = [...t.studies].sort(ranked(s)); return { ...t, key: l.key, open: xs.filter((x) => x.state !== "done" && x.state !== "ended"), rest: xs.filter((x) => x.state === "done" || x.state === "ended") }; });
  const waits = (c: Crew) => c.open.some((x) => x.state === "wait"), out: Crew = { key: "", name: "Made outside", note: "", tone: "", own: false, busy: false, stages: [], studies: s.outside, open: [], rest: s.outside };
  return [...all.filter(waits), ...all.filter((c) => !waits(c)), ...(s.outside.length ? [out] : [])];
}
export type Pen = ReturnType<typeof pen>;
export const pen = (u: number, dx = 0) => ({ u,
  t: (x: number, y: number, s: string, size = 13, weight: Weight = 500, cls = "", anchor: "start" | "middle" | "end" = "start") => text(dx + x * u, y * u, s, { size: size * u, weight, cls, anchor }),
  r: (x: number, y: number, w: number, h: number, c: string, more = "") => rect(dx + x * u, y * u, w * u, h * u, c, more),
  code: (x: number, y: number, s: Study, size: number, cls = "code") => codeText(dx + x * u, y * u, s, { size: size * u, weight: 700, cls }),
  h: (x: number, X: number, y: number, c: string) => path(`M${n(dx + x * u)} ${n(y * u)}H${n(dx + X * u)}`, c),
  v: (x: number, y: number, Y: number, c: string) => path(`M${n(dx + x * u)} ${n(y * u)}V${n(Y * u)}`, c),
  ring: (x: number, y: number, k: number, cls = "") => [6.3, 2.8].map((r) => `<circle cx="${n(dx + (x + 6.8) * u)}" cy="${n((y - 4.4) * u)}" r="${n(r * u)}" class="ring"/>`).join("") + text(dx + (x + 16) * u, y * u, String(k), { size: 13 * u, weight: 700, cls }),
  box: (x: number, y: number, w: number, h: number) => ({ x: dx + x * u, y: y * u, w: w * u, h: h * u }) });
export const ringWide = (x: Study) => (back(x) ? 16 + wide(String(back(x)), 13, 700) : 0);
// "1 waiting, 2 working". What ended early is drawn as a hatched plate and not counted here
export function counts(c: Crew): string[] {
  const k = (s: Study["state"]) => c.studies.filter((x) => x.state === s).length, w = k("wait"), r = k("run"); return [[w ? `${w} waiting` : "", r ? `${r} working` : ""].filter(Boolean).join(", ") || (c.busy ? "looks for new questions" : c.open.length || c.rest.length ? "idle" : "no project yet")];
}

// a small plate for a project without a row or a room of its own. full: its name, how it stands, its ring and cost. says: without ring and
// cost. name: code and name. code: with its ring, bare: the code alone.
export type Chip = "full" | "says" | "name" | "code" | "bare";
const chipWord = (x: Study, end: string, stage = "") => { const w = x.state === "rest" ? stage || stateWord(x) : stateWord(x); return w === end ? "" : w; };
const parts = (x: Study, how: Chip, end: string, stage?: string) => ({ name: how !== "code" && how !== "bare" ? x.short : "", word: how === "full" || how === "says" ? chipWord(x, end, stage) : "", ring: (how === "full" || how === "code") && back(x) > 0, cost: how === "full" ? costWord(x) : "" });
const HATCHED = 15;   // the hatched end of the plate of a project that ended early
export function chipWide(x: Study, how: Chip, end: string, stage?: string): number {
  const q = parts(x, how, end, stage); return codeWide(x, 13) + (q.name ? wide(q.name, 13) + 6 : 0) + (q.word ? wide(q.word, 13, 600) + 7 : 0) + (q.ring ? ringWide(x) + 7 : 0) + (q.cost ? wide(q.cost, 12) + 9 : 0) + (x.state === "run" ? 10 : 0) + (x.state === "ended" ? HATCHED : 0) + 13;
}
export function chip(p: Pen, x: Study, X: number, Y: number, w: number, h: number, how: Chip, end: string, id: string, stage?: string): string {
  const b = Y + h / 2 + 4.6, q = parts(x, how, end, stage); let xx = X + 6, o = p.r(X, Y, w, h, "card"); const end0 = x.state === "ended" ? HATCHED : 0;
  if (end0) o += p.r(X + w - end0, Y + 1, end0 - 1, h - 2, "plain", ` fill="url(#${id}hatch)"`);
  if (x.state === "run") { o += p.r(xx, b - 8, 7, 7, "now beats"); xx += 10; }
  o += p.code(xx, b, x, 13); xx += codeWide(x, 13) + 6; if (q.name) { o += p.t(xx, b, q.name, 13, 500, "topic"); xx += wide(q.name, 13) + 7; } if (q.word) { o += p.t(xx, b, q.word, 13, 600, "state"); xx += wide(q.word, 13, 600) + 6; }
  if (q.ring) o += p.ring(xx + 1, b, back(x), "state"); if (q.cost) o += p.t(X + w - 6 - end0, b, q.cost, 12, 500, "quiet", "end");
  return `<g data-for="${x.id}" class="room ${kind(x)}">${o}${stage ? `<title>${esc(`${x.title || x.short}, ${stage}`)}</title>` : ""}</g>`;
}

// The name plate of a lab, with a small arrow because a click shows the lab. says: what waits and works stands at the right, or with below under the name
export function nameplate(p: Pen, c: Crew, x: number, y: number, w: number, h: number, size: number, title: string[], says = true, below = false): string {
  const cls = c.own ? "name" : "", left = x + 10, i = title.length - 1, end = left + wide(title[i] || "", size, 700), y0 = y + h / 2 + size * 0.35 - (i * (size + 1)) / 2 - (below && c.key ? 8 : 0), yy = y0 + i * (size + 1), ax = p.box(end + 8, yy - size * 0.36, 0, 0);
  const say = !says || !c.key ? "" : below ? counts(c).find((q) => wide(q, 12) <= w - 20) || "" : counts(c).find((q) => wide(q, 13) <= x + w - 10 - end - 34) || "", arrow = c.key ? path(`M${n(ax.x)} ${n(ax.y - 4 * p.u)}L${n(ax.x + 4 * p.u)} ${n(ax.y)}L${n(ax.x)} ${n(ax.y + 4 * p.u)}`, "arrow") : "";
  return `<g class="lab ${c.tone}">${p.r(x, y, w, h, `plate${c.own ? "" : " quietly"}`)}${title.map((t, k) => p.t(left, y0 + k * (size + 1), t, size, 700, cls)).join("")}${arrow}${say ? (below ? p.t(left, yy + 17, say, 12, 500, cls) : p.t(x + w - 10, yy, say, 13, 600, cls, "end")) : ""}</g>`;
}

type Item = [string, (p: Pen, x: number, y: number) => string, boolean];
export function key(s: State, p: Pen, title: string[], x0: number, y: number, W: number, id: string, dashes = false, folded = false): { svg: string; h: number } {   // one sentence and the signs that stand in the picture. dashes: work is shown by a line of dashes, not by a square. folded: what ended early stands only as a number
  const xs = [...s.labs.flatMap((l) => l.studies), ...s.outside], first = title.find((t) => wide(t, 13, 600) <= W) || title[title.length - 1]; let o = "", yy = y + 12, x = x0;
  if (s.stopped) { o += off(p.box(x0, 0, 0, 0).x, yy * p.u, p.u); yy += 20; }
  const items: Item[] = [["sent back", (q, a, b) => q.ring(a, b, 2, "state"), xs.some((q) => back(q) > 0)], ["works now", (q, a, b) => (dashes ? q.r(a, b - 10, 22, 12, "card") + q.h(a + 3, a + 20, b - 1.5, "work short") : q.r(a + 8, b - 9, 8, 8, "now")), xs.some((q) => q.state === "run")], ["ended early", (q, a, b) => q.r(a, b - 10, 22, 12, "card") + q.r(a + 1, b - 9, 20, 10, "plain", ` fill="url(#${id}hatch)"`), !folded && xs.some((q) => q.state === "ended")]];
  o += p.t(x, yy, first, 13, 600); x += wide(first, 13, 600) + 22;
  for (const [t, draw, on] of items) { if (!on) continue; const w = 30 + wide(t, 12); if (x + w > x0 + W) { x = x0; yy += 18; } o += draw(p, x, yy) + p.t(x + 29, yy, t, 12, 500, "quiet"); x += w + 18; }
  return { svg: o, h: yy - y + 6 };
}
// what is finished, ended early or replaced, each behind its own word and number, so that a number never says less than what one sees. short: where the room is narrow
export function endings(xs: Study[], end: string, short = false): [title: string, xs: Study[]][] {
  const is = (q: (x: Study) => boolean) => xs.filter(q), say = (t: string, q: Study[]): [string, Study[]][] => (q.length ? [[short ? t : `${t}, ${q.length}`, q]] : []);
  return [...say(end, is((x) => x.state !== "ended")), ...say(short ? "Ended" : "Ended early", is((x) => x.state === "ended" && !x.after)), ...say("Replaced", is((x) => x.state === "ended" && !!x.after))];
}
export const isOpen = open;
