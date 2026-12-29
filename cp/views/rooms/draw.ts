// Rooms: a name plate for each lab, a room for each project, and halls with a door to each room that waits. README.md has the idea.
import { back, headline, n, plural, text, wide, wrap, type Draw, type Mark, type Size, type State, type Study } from "../kit.ts";
import { apart, highOf, houses, inner, linesOf, MODES, PAD, plan, says, type Block, type House, type Lines, type Mode, type Placed, type Room } from "./plan.ts";

const rect = (x: number, y: number, w: number, h: number, c: string, more = "") => `<rect x="${n(x)}" y="${n(y)}" width="${n(w)}" height="${n(h)}" class="${c}"${more}/>`;
const path = (d: string, c: string) => `<path d="${d}" class="${c}"/>`;
type Door = { id: string; x: number; y: number; lane: number };

// one ring for each time the work was sent back, around their number. "" when they do not fit
function rings(k: number, x: number, y: number, w: number, h: number, u: number): string {
  const r0 = (k > 9 ? 10 : 7.5) * u, most = Math.min(h, w) / 2 - 2, step = Math.min(6 * u, (most - r0) / k); if (step < 1.85 || k < 2) return "";
  const wider = Math.min(w / 2 - 2, 1.5 * (r0 + k * step)) - (r0 + k * step), cx = x + w / 2, cy = y + h / 2; let o = "";
  for (let i = 1; i <= k; i++) { const r = r0 + i * step, q = r + Math.max(0, wider) * (i / k); o += `<rect x="${n(cx - q)}" y="${n(cy - r)}" width="${n(2 * q)}" height="${n(2 * r)}" rx="${n(r * 0.8)}" class="ring"/>`; }
  return o + text(cx, cy + 4.6 * u, String(k), { size: 13 * u, weight: 700, anchor: "middle", cls: "count" });
}
const kind = (x: Study) => ({ wait: "need", run: "run", rest: "", done: "", ended: "over" })[x.state];
// one room. up: its door is at its lower edge, so its words stand there. f: how many lines each fact has in this row
// the same as half rings that rise from the far wall, for rooms without the height for whole ones
function halves(k: number, x: number, wall: number, w: number, free: number, up: boolean, u: number): string {
  const r0 = 10 * u, step = Math.min(4 * u, (Math.min(free, w / 2) - r0) / k), c = x + w / 2, s = up ? 1 : -1; if (step < 1.8) return ""; let o = "";
  for (let i = 1; i <= k; i++) { const r = r0 + i * step, e = r * 0.8; o += path(`M${n(c - r)} ${n(wall)}v${n(s * (r - e))}q0 ${n(s * e)} ${n(e)} ${n(s * e)}h${n(2 * (r - e))}q${n(e)} 0 ${n(e)} ${n(-s * e)}V${n(wall)}`, "ring"); }
  return o + text(c, up ? wall + 12 * u : wall - 4 * u, String(k), { size: 13 * u, weight: 700, anchor: "middle", cls: "count" });
}
function room(p: Placed, x: number, y: number, up: boolean, all: Lines | null, mode: Mode, u: number, own: boolean, size: Size): string {
  const { w, h } = p, r = says(p.r, mode), k = back(r.x), gap = PAD * u, max = inner(w, u), f = all || linesOf(p.r, max, mode, u), high = highOf({ ...f, back: false }, mode, u) - (mode.tight ? 1 : 6) * u, ty = up ? y + h - high - 6 * u : y + 2 * u, over = r.x.state === "ended";
  let o = rect(x, y, w, h, `wall${own ? "" : " outside"}`), yy = ty + 19 * u; if (over) o += rect(x + 1.5, y + 1.5, w - 3, h - 3, "plain", ` fill="url(#${size.id}hatch)"`) + rect(x + 1.5, Math.max(y + 1.5, up ? ty : 0), w - 3, Math.min(high + 2 * u, h - 3), "clear");
  o += text(x + gap, yy, r.code, { size: 15 * u, weight: 700, cls: "code" }) + (r.cost ? text(x + w - gap, yy, r.cost, { size: 12 * u, anchor: "end", cls: "quiet" }) : ""); yy += 1 * u;
  if (f.topic) wrap(r.topic, max, 13 * u).slice(0, f.topic).forEach((t, i) => (o += text(x + gap, yy + (i + 1) * 15 * u, t, { size: 13 * u, cls: "topic" }))); yy += f.topic * 15 * u + (f.topic && f.state ? 3 * u : 0);
  wrap(r.state, max, 13 * u, 700).forEach((t, i) => (o += text(x + gap, yy + (i + 1) * 15 * u, t, { size: 13 * u, weight: 700, cls: "state" }))); yy += f.state * 15 * u;
  if (mode.bar) { const parts = r.stages.length - 1, bw = Math.min(max, 96 * u) / Math.max(1, parts); for (let i = 0; i < parts; i++) { const now = i === r.x.stage, c = bw - (parts > 1 ? 2 : 0); o += rect(x + gap + i * bw, yy + 6 * u, c, 5 * u, i < r.x.stage ? "past" : "next") + (now ? rect(x + gap + i * bw, yy + 6 * u, c / 2, 5 * u, `here${r.x.state === "run" ? " beats" : ""}`) : ""); } yy += 13 * u; }
  wrap(r.stage, max, 12 * u, mode.tight ? 700 : 500).slice(0, f.stage).forEach((t, i) => (o += text(x + gap, yy + (i + 1) * 14 * u, t, { size: 12 * u, weight: mode.tight ? 700 : 500, cls: mode.tight ? "state" : "quiet" })));
  if (k && h - high > 20 * u && wide(`${k}× back`, 12 * u) <= max) {   // the rings take the free place beside the words or on their far side, whichever is larger
    const free = h - high - 8 * u, top = up ? y + 4 * u : ty + high, words = Math.max(mode.bar ? Math.min(max, 96 * u) : 0, ...wrap(r.topic, max, 13 * u).map((t) => wide(t, 13 * u)), ...wrap(r.state, max, 13 * u, 700).map((t) => wide(t, 13 * u, 700)), ...wrap(r.stage, max, 12 * u).map((t) => wide(t, 12 * u))) + gap, side = max - words, low = ty + 26 * u, tall = y + h - low - 10 * u, far = Math.min(side, tall) > Math.min(max, free);
    const stageW = Math.max(0, ...wrap(r.stage, max, 12 * u).map((t) => wide(t, 12 * u))) + 4 * u;
    const ring = !own || over ? "" : mode.ring < 40 ? halves(k, x + 2, up ? y + 1.5 : y + h - 1.5, w - 4, h - high - 5 * u, up, u) || (up ? "" : halves(k, x + gap + stageW, y + h - 1.5, w - 2 - gap - stageW, h - high - 5 * u + f.stage * 14 * u, up, u)) : (far ? rings(k, x + gap + words, low, side, tall, u) : rings(k, x + gap, top, max, free, u)) || halves(k, x + 2, up ? y + 1.5 : y + h - 1.5, w - 4, h - high - 5 * u, up, u); o += ring || (over ? rect(x + gap - 4 * u, (up ? y + 17 * u : ty + high + 11 * u) - 11 * u, wide(`${k}× back`, 12 * u) + 8 * u, 15 * u, "clear") : "") + text(x + gap, up ? y + 17 * u : ty + high + 11 * u, `${k}× back`, { size: 12 * u, cls: "quiet" }); }
  const d = up ? y + h - 6 : y; if (r.x.state === "wait") o += rect(x + w / 2 - 18 * u, d, 36 * u, 6, "door"); if (r.x.state === "run") o += path(`M${n(x + 6)} ${n(up ? y + h - 4 : y + 4)}H${n(x + w - 6)}`, "work flows");
  return `<g data-for="${r.x.id}" class="room ${kind(r.x)}">${o}</g>`;
}
function plate(b: { house: House; x: number; w: number; title: string[] }, x: number, y: number, h: number, u: number): string {
  const xs = b.house.rooms.map((r) => r.x), w = xs.filter((q) => q.state === "wait").length, run = xs.filter((q) => q.state === "run").length, room = b.w - 2 * PAD * u - wide(b.title[b.title.length - 1] || "", 15 * u, 700) - 16 * u;
  const say = [w ? `${w} ${w === 1 ? "waits" : "wait"} for you` : "", w ? `${w} ${w === 1 ? "waits" : "wait"}` : "", run ? `${run} working` : "", !w && !run ? (b.house.busy ? "seeks ideas" : b.house.own && xs.length ? "idle" : "") : ""].find((t) => t && wide(t, 13 * u) <= room) || "", base = y + h / 2 + 5 * u - ((b.title.length - 1) * 17 * u) / 2;
  return `<g class="lab ${b.house.tone}">${rect(x, y, b.w, h, b.house.own ? "plate" : "plate out")}${b.title.map((t, i) => text(x + PAD * u, base + i * 17 * u, t, { size: 15 * u, weight: 700, cls: b.house.own ? "name" : "" })).join("")}${say ? text(x + b.w - PAD * u, base + (b.title.length - 1) * 17 * u, say, { size: 13 * u, anchor: "end", cls: b.house.own ? "name" : "" }) : ""}</g>`;
}
// what the signs mean. Only what stands in the picture is explained
function legend(s: State, x0: number, y: number, W: number, u: number, sized: boolean, id: string, halt = false): { svg: string; h: number } {
  const all = houses(s).flatMap((h) => h.rooms.map((r) => r.x)); if (!all.length) return { svg: "", h: 0 };
  const items: [string, (x: number, y: number) => string, boolean][] = [
    ["the larger the area, the more it cost", (x, y) => rect(x + 1, y - 5 * u, 7 * u, 6 * u, "key") + rect(x + 11 * u, y - 11 * u, 12 * u, 12 * u, "key"), sized],
    ["a ring: sent back once", (x, y) => [3, 6, 9].map((r) => `<rect x="${n(x + (11 - r * 1.1) * u)}" y="${n(y - (4 + r * 0.8) * u)}" width="${n(r * 2.2 * u)}" height="${n(r * 1.6 * u)}" rx="${n(r * 0.7 * u)}" class="ring"/>`).join(""), sized && all.some(back)],
    ["a filled part: stage done", (x, y) => rect(x, y - 7 * u, 10 * u, 5 * u, "past") + rect(x + 12 * u, y - 7 * u, 10 * u, 5 * u, "next"), true],
    ["waits for you", (x, y) => `<g class="need">${rect(x, y - 11 * u, 22 * u, 13 * u, "key wall")}${rect(x + 4 * u, y - 4 * u, 14 * u, 6 * u, "door")}</g>`, all.some((q) => q.state === "wait")],
    ["works now", (x, y) => rect(x, y - 11 * u, 22 * u, 13 * u, "key") + path(`M${n(x + 3)} ${n(y - 2)}H${n(x + 22 * u - 3)}`, "work"), all.some((q) => q.state === "run")],
    [all.some((q) => q.state === "ended" && q.after) ? "ended early or replaced" : "ended early", (x, y) => rect(x, y - 11 * u, 22 * u, 13 * u, "key") + rect(x + 1, y - 10 * u, 20 * u, 11 * u, "plain", ` fill="url(#${id}hatch)"`), all.some((q) => q.state === "ended")]];
  let x = x0, yy = y + 13 * u, o = halt ? off(x0, yy, u) : text(x0, yy, W > 400 ? "A name plate is a lab, a team of AI agents. A room is one of its projects." : "A plate is a lab. A room is one of its projects.", { size: 13 * u, weight: 600 }); yy += 22 * u;
  for (const [t, sign, on] of items) { if (!on) continue; const w = 30 * u + wide(t, 12 * u); if (x + w > x0 + W) { x = x0; yy += 20 * u; } o += sign(x, yy) + text(x + 29 * u, yy, t, { size: 12 * u, cls: "quiet" }); x += w + 22 * u; }
  return { svg: o, h: yy - y + 6 * u };
}
const hatch = (id: string) => `<defs><pattern id="${id}hatch" width="7" height="7" patternUnits="userSpaceOnUse"><path d="M-1 8L8 -1M-1 1L1 -1M6 8L8 6" class="hatch"/></pattern></defs>`;
const label = (s: State) => { const h = headline(s); return `A plan of the factory: ${plural(new Set(s.labs.map((l) => l.name)).size, "lab")}, with a room for each project. ${h.waits}. ${h.runs}.`; };
const none = (size: Size, s: State) => ({ h: 120, label: label(s), svg: rect(2, 2, size.w - 4, 116, "empty") + text(24, 54, "No lab yet", { size: 18, weight: 700 }) + text(24, 80, size.phone ? "Each lab gets a name plate here." : "Each lab gets a name plate here, and each project a room.", { size: 13, cls: "quiet" }) + (s.stopped ? text(24, 104, "The factory is stopped.", { size: 13, weight: 700 }) : ""), marks: [] });
const off = (x: number, y: number, u: number) => rect(x, y - 12 * u, 12 * u, 12 * u, "halt") + text(x + 20 * u, y - 1 * u, "The factory is stopped. No new run starts.", { size: 14 * u, weight: 700 });

const draw: Draw = (s, size) => {
  if (!s.labs.length && !s.outside.length) return none(size, s);
  if (size.phone) return phone(s, size);
  const M = 2, W = size.w - 2 * M, room1 = (u: number) => { const hall = (k: number, tight: number) => (tight ? Math.max(24, k * 6 + 14) : Math.max(40, k * (k > 6 ? 6 : 8) + 18)) * u, key = legend(s, M, 0, W, u, true, size.id).h + 12 * u;
    // the word that all is stopped stands above the rooms, and in the place of the first line of the legend when every row is needed
    let head = s.stopped ? 26 * u : 0, p = plan(s, W, size.h - key - head - 2 * M, u, hall); if (head && !p.rows.length) p = plan(s, W, size.h - key - (head = 0) - 2 * M, u, hall); return { u, p, head, hall }; };
  // few projects get larger words
  const few = houses(s).reduce((a, h) => a + h.rooms.length, 0), all = size.name === "large" ? [1.5, 1.2, 1] : few < 9 ? [1.4, 1.2, 1] : few < 17 ? [1.2, 1.1, 1] : [1], pick = all.map((u) => ({ u, go: () => room1(u) })); let got = pick[0].go(); for (const q of pick.slice(1)) if (!got.p.rows.length || got.p.mode.topic < 2) got = q.go();
  const { u, p, head, hall } = got, gap = (k: number) => (k > 6 ? 6 : 8) * u;
  const between = apart(p.mode), marks: Mark[] = [], doors: Door[] = []; let y = M + head, halls = "", things = "", plates = "";
  for (let i = 0; i < p.rows.length; i += 2) {
    const a = p.rows[i], b = p.rows[i + 1], wait = [a, b].map((r) => (r ? r.blocks.flatMap((q) => q.rooms).filter((q) => q.r.x.state === "wait") : [])), k = wait[0].length + wait[1].length, H = b || k ? hall(k, p.mode.tight) : 0, y1 = y + a.h, y2 = y1 + a.plate, y3 = y2 + H, y4 = y3 + (b?.plate || 0);
    if (H) halls += rect(M, y2, W, H, "hall");
    for (const [row, up, base] of [[a, true, y1], [b, false, y4]] as const) if (row) for (const q of row.blocks as Block[]) { plates += plate(q, M + q.x, up ? y1 : y3, row.plate, u);
      for (const z of q.rooms) { const x = M + z.x, top = up ? base - z.h : base; things += room(z, x, top, up, row.f, p.mode, u, q.house.own, size); const box = { id: z.r.x.id, x, y: top, w: z.w, h: z.h }; marks.push({ ...box, what: "study" }); if (z.r.x.state === "wait") marks.push({ ...box, what: "question" }); } }
    // lanes for the lines from the questions: the nearer door takes the lane nearer to its wall, so no line crosses another one in the hall
    const step = p.mode.tight ? 6 * u : gap(k), first = y2 + (H - (k - 1) * step) / 2; [...wait[0]].sort((q, z) => q.x - z.x).forEach((q, j) => doors.push({ id: q.r.x.id, x: M + q.x + q.w / 2, y: y2 + 6, lane: first + j * step })); [...wait[1]].sort((q, z) => q.x - z.x).forEach((q, j) => doors.push({ id: q.r.x.id, x: M + q.x + q.w / 2, y: y3 - 6, lane: first + (k - 1 - j) * step }));
    y = y4 + (b?.h || 0) + between;
  }
  y -= between; const l = legend(s, M, y + 12 * u, W, u, true, size.id, s.stopped && !head), order = new Map(s.waiting.map((id, i) => [id, i]));
  const stubs = `<g class="need">${doors.map((d) => rect(d.x - 10 * u, d.y - 6, 20 * u, 12, "door")).join("")}</g>`;
  marks.sort((q, z) => (order.get(q.id) ?? 999) - (order.get(z.id) ?? 999));
  return { h: y + 12 * u + l.h + M, label: label(s), svg: hatch(size.id) + halls + things + plates + (doors.length ? stubs : "") + (head ? off(M, M + 15 * u, u) : "") + l.svg, marks, doors };
};

// a phone: one lab below the other, rooms of one size
function phone(s: State, size: Size): ReturnType<Draw> {
  const W = size.w - 4, M = 2, marks: Mark[] = []; let y = M, o = hatch(size.id); if (s.stopped) { o += off(M, y + 15, 1); y += 28; }
  for (const h of houses(s)) {
    const title = wrap(h.name, W - 2 * PAD, 15, 700), high = title.length * 17 + 12; o += plate({ house: h, x: 0, w: W, title }, M, y, high, 1); y += high;
    const words = (r: Room) => [...r.topic.split(" "), ...r.stage.split(" "), ...r.state.split(" ")], fit = (c: number) => h.rooms.every((r) => words(r).every((t) => wide(t, 13, 700) <= W / c - 2 * PAD - 2)), c = Math.max(1, Math.min(h.rooms.length, fit(3) ? 3 : 2)), w = W / c;
    for (let i = 0; i < h.rooms.length; i += c) { const rs = h.rooms.slice(i, i + c), most = (f: (r: Room) => string, z: number, b: 500 | 700) => Math.max(...rs.map((r) => wrap(f(r), w - 2 * PAD, z, b).length)), f = { topic: most((r) => r.topic, 13, 500), state: most((r) => r.state, 13, 700), stage: most((r) => r.stage, 12, 500), back: rs.some((r) => back(r.x) > 0) };
      const t = highOf(f, MODES[0], 1) + (!f.back && rs.some((r) => r.x.state === "ended") ? 10 : 0); rs.forEach((r, j) => { const p = { r, x: j * w, w, h: t }; o += room(p, M + p.x, y, false, f, MODES[0], 1, h.own, size); const box = { id: r.x.id, x: M + p.x, y, w, h: t }; marks.push({ ...box, what: "study" }); if (r.x.state === "wait") marks.push({ ...box, what: "question" }); }); y += t; }
    if (!h.rooms.length) { o += rect(M, y, W, 40, "empty") + text(M + PAD, y + 25, "No project yet", { size: 13, cls: "quiet" }); y += 40; } y += 16;
  }
  const l = legend(s, M, y, W, 1, false, size.id), order = new Map(s.waiting.map((id, i) => [id, i])); marks.sort((q, z) => (order.get(q.id) ?? 999) - (order.get(z.id) ?? 999)); return { h: y + l.h + M, label: label(s), svg: o + l.svg, marks };
}
export default draw;
