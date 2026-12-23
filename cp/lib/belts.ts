// The factory floor: labs grouped by type, one belt for each lab, one crate for each project. The same data goes to the
// flat SVG belts, to the small belts of a phone and to the 3D floor (static/floor3d.js). Pure functions, all text escaped.
import { esc } from "./html.ts";
import { STAGES, stageWord, TYPES, type Kind, type Model, type Proj, type State } from "./model.ts";

export type Lab = { name: string; sub: string; items: Proj[]; done: Proj[]; busy?: boolean };
export type Block = { kind: Kind; labs: Lab[] };

const X0 = 184, SPAN = 1000, ROW = 46;
const FILL: Record<State, [string, string, string]> = { you: ["#F0B65C", "none", "#20262D"], run: ["#8CCFE3", "none", "#20262D"], pause: ["#52606D", "none", "#E8ECEF"], stop: ["#20262D", "#7A8691", "#C3CBD3"], done: ["#E8ECEF", "none", "#20262D"] };
const ORDER: State[] = ["you", "run", "pause", "stop"];
export const STATE_WORD: Record<State, string> = { you: "needs you", run: "running", pause: "waiting", stop: "ended early", done: "finished" };

export function blocks(models: Model[], projects: Map<Model, Proj[]>): Block[] {
  const out: Block[] = (["r", "e", "s"] as Kind[]).map((kind) => ({ kind, labs: [] }));
  for (const m of models) {
    const ps = projects.get(m) || [], words = m.words.labs, soft = m.views.overview?.pack === "software";
    const labs = [...new Set(m.ledgerProjects().filter((p) => p.kind === "lab" && !["stopped", "dropped"].includes(p.status)).map((p) => p.lab as string))];
    const own = (lab: string) => m.running().some((r) => m.ledgerProjects().some((p) => p.id === r.project && p.kind === "lab" && p.lab === lab));   // the lab itself works, on ideas
    const add = (kind: Kind, lab: string, sub: string, mine: Proj[]) => out.find((b) => b.kind === kind)!.labs.push({ name: m.labName(lab), sub, busy: kind !== "e" && own(lab),
      items: mine.filter((p) => p.state !== "done").sort((a, b) => ORDER.indexOf(a.state) - ORDER.indexOf(b.state) || b.last - a.last), done: mine.filter((p) => p.state === "done").sort((a, b) => a.reported - b.reported) });
    for (const lab of [...labs, ...new Set(ps.filter((p) => p.belt !== "e" && !labs.includes(p.lab)).map((p) => p.lab))]) add(soft ? "s" : "r", lab, words[lab]?.sub || "", ps.filter((p) => p.belt !== "e" && p.lab === lab));
    for (const lab of new Set(ps.filter((p) => p.belt === "e").map((p) => p.lab))) add("e", lab, words[lab]?.tests || "", ps.filter((p) => p.belt === "e" && p.lab === lab));
  }
  return out;
}

function glyph(k: State, x: number, y: number, c: string): string {
  if (k === "pause") return `<path d="M${x - 3} ${y - 5}v10M${x + 3} ${y - 5}v10" stroke="${c}" stroke-width="2.6"/>`;
  if (k === "stop") return `<rect x="${x - 4.5}" y="${y - 4.5}" width="9" height="9" fill="${c}"/>`;
  if (k === "you") return `<path d="M${x} ${y - 6}v7" stroke="${c}" stroke-width="3"/><circle cx="${x}" cy="${y + 5}" r="1.9" fill="${c}"/>`;
  return k === "run" ? `<path d="M${x - 4} ${y - 6}l10 6-10 6z" fill="${c}"/>` : "";
}
const width = (p: Proj) => (p.count ? 80 + p.count.length * 8 : 64);
function crate(l: number, y: number, p: Proj): string {
  const [f, st, t] = FILL[p.state], w = width(p), say = `${p.code}: ${p.title}, ${STATE_WORD[p.state]}`;
  return `<a href="/project/${esc(p.id)}" aria-label="${esc(say)}"><rect x="${l}" y="${y - 14}" width="${w}" height="28" rx="4" fill="${f}" stroke="${st}"/><text class="mono" x="${l + 9}" y="${y + 5}" fill="${t}" font-weight="700"${p.code.length > 4 ? ` textLength="34"` : ""}>${esc(p.code)}</text>${
    p.count ? `<text x="${l + 44}" y="${y + 5}" font-size="14" fill="${t}">${esc(p.count)}</text>` : ""}${glyph(p.state, l + w - 13, y, t)}<title>${esc(say)}</title></a>`;
}

function belt(y: number, kind: Kind, moving: [number, number][], x0 = 176, x1 = 1192, h = 36): string {
  const t = y - h / 2, r = h / 2, zones = moving.map(([m, w]) => [m - w / 2, m + w / 2]), free = (x: number) => !zones.some(([a, b]) => a <= x && x <= b);
  const xs = (from: number, to: number, step = 20) => Array.from({ length: Math.max(0, Math.ceil((to - from) / step)) }, (_, i) => from + i * step);
  const dots = (list: number[]) => list.flatMap((x) => [-9, 0, 9].map((d) => `<circle cx="${x}" cy="${y + d}" r="2.6" fill="#20262D"/>`)).join("");
  let o = `<rect x="${x0}" y="${t}" width="${x1 - x0}" height="${h}" rx="${r}" fill="#333D47"/>`;
  if (kind === "r") o += `<path d="${xs(x0 + 34, x1 - 26).filter(free).map((x) => `M${x} ${t}v${h}`).join("")}" stroke="#20262D" stroke-width="2"/>`;
  else if (kind === "s") o += `<path d="M${x0 + 30} ${y}H${x1 - 30}${xs(x0 + 44, x1 - 40, 40).map((x) => `M${x} ${t}v${h / 2}M${x + 20} ${y}v${h / 2}`).join("")}" stroke="#20262D" stroke-width="2"/>`;
  else o += dots(xs(x0 + 40, x1 - 34).filter(free));
  for (const [a, b] of zones) o += `<svg x="${a}" y="${t}" width="${b - a}" height="${h}" viewBox="${a} ${t} ${b - a} ${h}"><rect x="${a}" y="${t}" width="${b - a}" height="${h}" fill="#3B5560"/><g class="mv">${
    kind === "e" ? dots(xs(a - 10, b + 20)) : `<path d="${xs(a - 20, b + 20).map((x) => `M${x} ${t}v${h}`).join("")}" stroke="#20262D" stroke-width="2"/>`}</g></svg>`;
  o += `<rect x="${x0}" y="${t}" width="${x1 - x0}" height="${h}" rx="${r}" fill="none" stroke="#5A6672" stroke-width="2"/>`;
  for (const c of [x0 + r, x1 - r]) o += `<circle cx="${c}" cy="${y}" r="${h * 0.19}" fill="#20262D" stroke="#8A96A1" stroke-width="2"/>`;
  return o;
}

const plusBox = (x: number, y: number, n: number, names: string) => `<g><rect x="${x}" y="${y - 14}" width="30" height="28" rx="4" fill="#20262D" stroke="#7A8691"/><text class="mono" x="${x + 15}" y="${y + 5}" text-anchor="middle" fill="#C3CBD3">+${n}</text><title>${esc(names)}</title></g>`;

function row(y: number, kind: Kind, lab: Lab): string {
  const n = STAGES[kind].length, pitch = SPAN / n, at = new Map<number, Proj[]>();
  for (const p of lab.items) at.set(p.at, [...(at.get(p.at) || []), p]);
  const moving = lab.items.filter((p) => p.state === "run").map((p) => [X0 + pitch * (p.at + 0.5), Math.min(200, pitch)] as [number, number]).filter((m, i, a) => a.findIndex((q) => q[0] === m[0]) === i);
  let o = `<path d="M7 ${y}h9" stroke="#69747F" stroke-width="2"/><text x="22" y="${y + (lab.sub ? -2 : 5)}" fill="#E8ECEF" font-size="15" font-weight="600"${lab.name.length > 19 ? ` textLength="146" lengthAdjust="spacingAndGlyphs"` : ""}>${esc(lab.name)}</text>${
    lab.sub ? `<text x="22" y="${y + 14}" fill="#A9B3BD" font-size="13">${esc(lab.sub)}</text>` : ""}` + belt(y, kind, moving);
  for (const [s, ps] of at) {
    let k = ps.length;
    const need = (m: number) => ps.slice(0, m).reduce((a, p) => a + width(p) + 5, -5) + (m < ps.length ? 35 : 0);
    while (k > 1 && need(k) > pitch) k--;
    let x = X0 + pitch * (s + 0.5) - need(k) / 2 + (s === 0 && need(k) > pitch - 20 && !at.has(1) ? 14 : 0);
    for (const p of ps.slice(0, k)) { o += crate(Math.round(x), y, p); x += width(p) + 5; }
    if (k < ps.length) o += plusBox(Math.round(x), y, ps.length - k, ps.slice(k).map((p) => `${p.code}: ${p.title}, ${STATE_WORD[p.state]}`).join("\n"));
  }
  const show = lab.done.length > 4 ? lab.done.slice(-3) : lab.done;
  show.forEach((p, i) => { const x = 1208 + i * 35; o += `<a href="/project/${esc(p.id)}" aria-label="${esc(`${p.code}: ${p.title}, finished`)}"><rect x="${x}" y="${y - 14}" width="31" height="28" rx="4" fill="#E8ECEF"/><text x="${x + 15.5}" y="${y + 4.5}" text-anchor="middle" font-size="13" fill="#20262D" font-weight="700"${p.code.length > 3 ? ` textLength="27" lengthAdjust="spacingAndGlyphs"` : ""}>${esc(p.code)}</text><title>${esc(`${p.code}: ${p.title}`)}</title></a>`; });
  if (lab.done.length > show.length) o += plusBox(1208 + 105, y, lab.done.length - show.length, lab.done.slice(0, -3).map((p) => `${p.code}: ${p.title}`).join("\n"));
  if (!lab.done.length) o += `<text x="1208" y="${y + 5}" font-size="13" fill="#A9B3BD">${lab.items.length ? "none yet" : "not started"}</text>`;
  return o;
}

const ICON: Record<Kind, string> = {
  r: '<path d="M3 1h7l4 4v10H3zM6 8h5M6 11h5" fill="none" stroke="#20262D" stroke-width="1.8"/>',
  e: '<path d="M6 1h5M7 1v5L2.5 14.5h12L10 6V1M5 11h7" fill="none" stroke="#20262D" stroke-width="1.8" stroke-linejoin="round"/>',
  s: '<path d="M5 4L1 8l4 4M12 4l4 4-4 4" fill="none" stroke="#20262D" stroke-width="2"/>' };
function plate(y: number, k: Kind, end: number | null): string {   // the module of one lab type; the rail below it holds the labs
  const on = end !== null, t = TYPES[k];
  return `${on ? `<path d="M7 ${y + 28}V${end}" stroke="#69747F" stroke-width="2"/>` : ""}<path d="M4 ${y}H150l12 14-12 14H4a4 4 0 0 1-4-4V${y + 4}a4 4 0 0 1 4-4z" ${on ? 'fill="#C3CBD3"' : 'fill="none" stroke="#69747F" stroke-width="1.5" stroke-dasharray="5 4"'}/>${
    on ? `<g transform="translate(10 ${y + 6})">${ICON[k]}</g>` : ""}<text x="${on ? 34 : 14}" y="${y + 19}" font-size="14" font-weight="700" fill="${on ? "#20262D" : "#A9B3BD"}">${t.name}</text><text x="176" y="${y + 19}" font-size="14" fill="${on ? "#E8ECEF" : "#A9B3BD"}">${t.text}</text>${
    on ? "" : `<text x="1344" y="${y + 19}" text-anchor="end" font-size="13" fill="#A9B3BD">No lab slotted in here</text>`}`;
}
function stageHead(x: number, y: number, t: string, mark: string): string {
  const w = t.length * 6.7, off = mark ? 8 : 0, m = x - off + w / 2 + 10;
  return `<text x="${x - off}" y="${y}" text-anchor="middle" font-size="13" fill="#A9B3BD">${t}</text>${mark === "ok" ? `<path d="M${m - 4} ${y - 4}l3 3 6-7" fill="none" stroke="#C3CBD3" stroke-width="1.8"/>` : mark === "sign" ? `<path d="M${m - 3} ${y}l1-4 7-7 3 3-7 7z" fill="#F0B65C"/>` : ""}`;
}

export function flat(bs: Block[]): string {
  let e = 0, o = "";
  for (const b of bs) {
    const n = b.labs.length, end = e + 73 + ROW * (n - 1);
    if (!n) { o += plate(e, b.kind, null); e += 44; continue; }
    o += plate(e, b.kind, end) + `<text x="1208" y="${e + 47}" font-size="13" fill="#A9B3BD">${TYPES[b.kind].end}</text>`;
    STAGES[b.kind].forEach((s, i) => { o += stageHead(Math.round(X0 + (SPAN / STAGES[b.kind].length) * (i + 0.5)), e + 47, s.name, s.mark); });
    b.labs.forEach((l, i) => { o += row(e + 73 + ROW * i, b.kind, l); });
    e = end + 33;
  }
  return `<svg class="belts" viewBox="0 0 1344 ${e - 12}" width="100%" role="group" aria-label="Where every project stands. Labs are grouped by type.">${o}</svg>`;
}

// the phone: marks only, the sentence below names them
export function mini(kind: Kind, items: Proj[]): string {
  const n = STAGES[kind].length, p = 318 / n, at = new Map<number, State[]>();
  for (const i of items) at.set(i.at, [...(at.get(i.at) || []), i.state]);
  const moving = [...at].filter(([, ks]) => ks.includes("run")).map(([s]) => [16 + p * (s + 0.5), Math.min(60, p + 8)] as [number, number]);
  return `<svg viewBox="0 0 350 34" width="100%" aria-hidden="true">${belt(17, kind, moving, 1, 349, 32)}${[...at].map(([s, ks]) => {
    const k = ORDER.find((q) => ks.includes(q)) || "pause", [f, st, t] = FILL[k], x = 16 + p * (s + 0.5);
    return `<rect x="${x - 12}" y="5" width="24" height="24" rx="4" fill="${f}" stroke="${st}"/>${glyph(k, x - (k === "run" ? 1 : 0), 17, t)}`; }).join("")}</svg>`;
}

const list = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`);
export function sentence(kind: Kind, lab: Lab): string {
  const by = (s: State) => lab.items.filter((p) => p.state === s), stage = (p: Proj) => stageWord(kind, p.at), out: string[] = [];
  for (const p of by("you")) out.push(`${p.code} waits for you${p.count ? ` at ${p.count.replace("/", " of ")}` : ` at ${stage(p)}`}.`);
  for (const p of by("run")) out.push(`${p.code} runs${p.count ? `, ${p.count.replace("/", " of ")}` : ` at ${stage(p)}`}.`);
  if (by("pause").length) out.push(`${list(by("pause").map((p) => p.code))} waiting.`);
  if (by("stop").length) out.push(`${list(by("stop").map((p) => p.code))} ended early.`);
  if (lab.done.length) out.push(`${list(lab.done.map((p) => p.code))} finished.`);
  return out.join(" ") || "No project started yet.";
}
export function phone(bs: Block[]): string {
  return `<section class="ph"><h2>Where things stand</h2>${bs.filter((b) => b.labs.length).map((b) => `<div class="ty"><b>${TYPES[b.kind].name}</b><p>${TYPES[b.kind].text}</p></div>${
    b.labs.map((l) => `<div class="l"><b>${esc(l.name)}${b.kind === "e" && l.sub ? `, ${esc(l.sub[0].toLowerCase() + l.sub.slice(1))}` : ""}</b>${mini(b.kind, l.items)}<p>${esc(sentence(b.kind, l))}</p></div>`).join("")}`).join("")}</section>`;
}

export function legend(bs: Block[]): string {
  const has = new Set(bs.flatMap((b) => b.labs.flatMap((l) => l.items.map((p) => p.state))));
  return `<p class="leg">${ORDER.filter((k) => has.has(k)).map((k) => `<span><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="1" width="22" height="22" rx="4" fill="${FILL[k][0]}" stroke="${FILL[k][1]}"/>${glyph(k, k === "run" ? 11 : 12, 12, FILL[k][2])}</svg>${STATE_WORD[k]}</span>`).join("")}<span><svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M2 7l3.5 4L12 3" fill="none" stroke="#C3CBD3" stroke-width="1.8"/></svg>AI reviewers must accept</span><span><svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><path d="M1 13l1-4 7-7 3 3-7 7z" fill="#F0B65C"/></svg>you sign</span></p>`;
}

// the scene for the 3D floor; floor3d.js draws text on a canvas, so nothing here is ever read as HTML
export function scene(bs: Block[]): unknown {
  const item = (p: Proj) => ({ id: p.code, pid: p.id, name: p.title, state: p.state, stage: p.at, count: p.count });
  return bs.filter((b) => b.labs.length).map((b) => ({ kind: b.kind, name: TYPES[b.kind].name, end: TYPES[b.kind].end, stages: STAGES[b.kind],
    labs: b.labs.map((l) => ({ name: l.name, short: l.name.replace(/ Lab$/, ""), busy: !!l.busy, items: l.items.map(item), done: l.done.slice(-4).map(item), reports: l.done.length })) }));
}
export function floor3d(bs: Block[]): string {
  const b = (a: string, t: string) => `<button type="button" ${a}>${t}</button>`;
  return `<div id="floor3d" hidden><canvas tabindex="0" data-m="move" role="img" aria-label="The factory floor in 3D. Arrow keys move it, Shift and arrow keys turn it, plus and minus zoom, 0 resets. The flat view shows the same as text."></canvas>
    <div class="bar3"><span class="grp3">${b('data-mode="move" aria-pressed="true"', "Move")}${b('data-mode="turn" aria-pressed="false"', "Turn")}</span><span class="grp3">${b('data-view="corner"', "Corner")}${b('data-view="front"', "Front")}${b('data-view="top"', "Top")}</span><span class="grp3">${b('data-zoom="0.8" aria-label="Zoom out"', "−")}${b('data-zoom="1.25" aria-label="Zoom in"', "+")}${b("data-full", "Full screen")}</span></div>
    <p class="hint">Drag to move. Right-drag or Shift-drag to turn and tilt. Click, then scroll to zoom. Click a crate to open it.</p><div class="tip3" hidden></div></div>
    <script type="application/json" id="floor3d-data">${JSON.stringify(scene(bs)).replace(/</g, "\\u003c")}</script><script src="/static/floor3d.js" defer></script>`;
}
