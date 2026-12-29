// The page of one lab. Its main picture stands under the name plate of the lab: one room for each stage, with who works there and the
// projects that are there now. Below the rooms stand the ways back and the rules that several rooms can share. What happens at a stage comes from the team's form (mechanics.ts), where a project stands from the ledger. A team without
// a form, or a stage that its form does not know, still has its room with the name of the stage. Every value is escaped here.
import { esc, plural } from "./html.ts";
import { cap, mechanics, type Form, type Station, type Who } from "./mechanics.ts";
import { STAGES, type Kind, type Model, type Proj } from "./model.ts";
import type { Way } from "./state.ts";

export type Stop = Station & { known: boolean };                       // known: its form says what happens here
export type Plan = { form: Form | null; kind: Kind; mode: string; lab: Stop | null; stops: Stop[]; end: string; place: (p: Proj) => number };   // place: the stop of a project, stops.length is the end
export const TEAM: Record<Kind, string> = { r: "research", e: "experiment", s: "software", d: "discovery" };
export const teamName = (n: string) => `${cap(n.replace(/[_-]+/g, " "))} team`;

const blank = (id: string, name: string, o: Partial<Stop> = {}): Stop => ({ id, name, work: [], checks: [], reviews: [], helpers: [], must: [], carried: false, gate: true, makes: [], files: [], takes: [], verdict: false, sign: "", asks: [], rounds: null, repairs: null, limit: null, backs: [], known: false, ...o });
// The experiment team has three steps, and each design of a project goes through the first two: first a small test, then the main study. All pages
// show the five places that come out of it (STAGES.e). Here each one gets the step it belongs to.
const TRIAL = ["review", "trials", "review", "trials", "export"];
export const twice = (f: Form) => ["review", "trials", "export"].every((id) => f.steps?.some((s) => s.id === id));
export const TWICE = "The team has three steps: Design review, Trials and Export. A project goes through the first two twice, first with a small test and then with the main study. The small test can be left out.";

const read = (f: Form, mode: string, names: Map<string, string>) => { try { return mechanics(f, mode, names); } catch { return null; } };   // a form with a wrong part: the page goes on with the names
export function planOf(m: Model, kind: Kind, w: Way, forms: Form[]): Plan {
  const pack = kind === "e" ? "experiment" : m.views.overview?.pack || TEAM[kind], form = forms.find((f) => f.name === pack && f.steps) || null, names = w.stages.slice(0, -1), end = w.stages[w.stages.length - 1].name;
  const mech = form ? read(form, w.mode, new Map(w.keys.map((k, i) => [k, names[i].name]))) : null, lab = mech?.lab ? { ...mech.lab, name: "The lab", known: true } : null;
  if (kind === "e" && mech && TRIAL.every((id) => mech.stations.some((s) => s.id === id))) return { form, kind, mode: w.mode, lab, end, place: (p) => (p.state === "done" ? TRIAL.length : p.at),
    stops: TRIAL.map((id, i) => ({ ...mech.stations.find((s) => s.id === id)!, name: STAGES.e[i].name, known: true, ...(i === 0 ? { sign: "approves a small test above the fixed limits" } : {}) })) };   // small_run_problems() in the pack: under them it starts without a signature
  const old = kind === "e" || (!!w.keys.length && pack === TEAM[kind]) ? STAGES[kind] : [];   // of the stages this program knows by itself: who has to agree
  const stops = names.map((n, i): Stop => { const s = mech?.stations.find((x) => x.id === w.keys[i]); return s ? { ...s, name: n.name, known: true } : blank(w.keys[i] || String(i), n.name, old[i]?.name === n.name ? { verdict: old[i].mark === "ok", sign: old[i].mark === "sign" ? "signs" : "" } : {}); });
  return { form, kind, mode: w.mode, lab, stops, end, place: (p) => (p.state === "done" ? stops.length : w.keys.length ? Math.max(0, w.keys.indexOf(p.stage)) : Math.min(p.at, stops.length - 1)) };
}

// ---------- words ----------
const KNOWN: Record<string, string> = { novelty: "novelty search", convergence: "weighing of the claims", access: "data access", req_check: "requirements check", test_suite: "tests", rederivation: "recalculation" };
const record = (k: string) => KNOWN[k] || k.replace(/_/g, " "), and = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`), uniq = <T,>(xs: T[]) => [...new Set(xs)];
// "signs the question" is "You sign the question": the form speaks of the owner, the page speaks to the owner
const verb = (v: string) => (/ies$/.test(v) ? v.replace(/ies$/, "y") : /(sh|ch|ss|x|o)es$/.test(v) ? v.slice(0, -2) : /[^s]s$/.test(v) ? v.slice(0, -1) : v);
export const you = (s: string) => s.replace(/\bthe owner is\b/g, "you are").replace(/\bthe owner has\b/g, "you have").replace(/\bthe owner (?!(?:is|has)\b)([a-z]+s)\b/g, (_, v) => `you ${verb(v)}`).replace(/\bthe owner's\b/g, "your").replace(/\bthe owner\b/g, "you");
const decides = (s: string) => { const t = s.replace(/^([a-z]+)\b/, (_, v) => verb(v)); return `You ${you(t)}`; };
const dot = (s: string) => { const t = s.trim(); return !t || /[.?!…]$/.test(t) ? t : `${t}.`; };
const judges = (s: Station) => s.asks.some((a) => a.judges);
const stuck = (s: Station) => s.asks.length > 0;   // may a question to the owner arise here?

// a long name may break inside a narrow column, with a hyphen: between two syllables as far as the letters show them. A browser does not do this for words with a capital
export const soft = (s: string) => s.replace(/[A-Za-z]{11,}/g, (w) => w.replace(/(?<=[a-z]{2}[aeiou])(?=[bcdfghklmnprstvz][aeiou][a-z]{1})|(?<=[aeiou][lmnr])(?=[bcdfgkmpstv][aeiou][a-z]{2})/g, "\u00ad"));
const icon = (k: string) => `<i class="ic ${k}" aria-hidden="true"></i>`;
const NONE = (t: string) => `<span class="mut">${t}</span>`;
function people(ws: Who[], most = 6): string {   // each name once, with its sign: round is an agent, square a program
  const by = new Map<string, { w: Who; n: Set<string> }>(); for (const w of ws) { const k = `${w.kind}|${w.name}`; (by.get(k) || by.set(k, { w, n: new Set() }).get(k)!).n.add(w.key); }
  const all = [...by.values()], cut = all.length > most ? all.slice(0, most - 1) : all;
  return `<ul>${cut.map(({ w }) => `<li>${icon(w.kind)}<span>${esc(soft(w.name))}${w.kind === "program" ? '<span class="vh"> (a program)</span>' : ""}</span></li>`).join("")}${cut.length < all.length ? `<li class="mut">and ${all.length - cut.length} more</li>` : ""}</ul>`;
}
const same = (ws: Who[]) => { const by = new Map<string, number>(); for (const w of ws) by.set(w.name, (by.get(w.name) || 0) + 1); return [...by].map(([n, k]) => `<li>${icon("review")}<span>${esc(soft(n))}${k > 1 ? ` ×${k}` : ""}</span></li>`).join(""); };

// one stage, lane by lane. The first lane stands inside the room, the others below it. The words of a lane stand in every column: on a narrow screen the columns are the rows
type Lane = { key: string; name: string; say: (s: Stop, p: Plan) => string };
export const LANES: Lane[] = [
  { key: "work", name: "Does the work", say: (s, p) => s.work.length ? people(s.work) : s.id === "lab" && s.helpers.length ? people(s.helpers.filter((w) => !s.reviews.includes(w))) : p.lab && s.makes.length && s.makes.every((k) => s.takes.includes(k)) ? NONE(`${esc(cap(and(s.makes.map(record))))} from the lab`) : NONE("Nothing new is made") },
  { key: "check", name: "A program checks", say: (s) => s.checks.length ? `<ul>${s.checks.map((c) => `<li>${icon("program")}<span>${esc(soft(c.name))}</span></li>`).join("")}</ul>${s.carried ? "<span>A miss goes on with a mark</span>" : "<span>Must pass</span>"}` : !s.gate ? NONE(s.id === "lab" ? "No gate" : "No gate, a command starts the next stage") : s.makes.length ? `${esc(cap(and(s.makes.map(record))))} there?` : NONE("Nothing") },
  { key: "review", name: "Other agents review", say: (s) => s.reviews.length ? `<ul>${same(s.reviews)}</ul>` : NONE("No review") },
  { key: "rounds", name: "Rounds", say: (s) => s.rounds !== null ? `Up to ${plural(s.rounds, "review")}` : s.repairs !== null ? `Up to ${plural(s.repairs, "repair")}` : s.limit !== null ? `Up to ${plural(s.limit, "round")}` : NONE("No number set") },
  { key: "you", name: "You are asked", say: (s) => `${s.sign ? `<b>${icon("you")}${esc(short(decides(s.sign)))}</b>` : ""}${stuck(s) ? `<span>${icon("maybe")}${s.sign ? "Also when" : "When"} it is stuck${judges(s) ? ". AI judges can answer some questions first" : ""}</span>` : s.sign ? "" : NONE("Not planned")}` },
];
const short = (s: string) => { const t = s.split(/[,;:]|\. /)[0]; return t.length > 60 ? `${t.slice(0, 60).replace(/\s+\S*$/, "")}…` : t; };

const STATE: Record<Proj["state"], [string, string]> = { you: ["need", "waits for you"], run: ["run", "working"], pause: ["", "idle"], stop: ["gone", "ended early"], done: ["", "finished"] }, RANK = ["you", "run", "pause", "done", "stop"];
export const stateWord = (p: Proj) => STATE[p.state][1];
export const ranked = (ps: Proj[]) => [...ps].sort((a, b) => RANK.indexOf(a.state) - RANK.indexOf(b.state) || b.last - a.last);
function chips(ps: Proj[], most: number): string {
  const all = ranked(ps), cut = all.length > most ? all.slice(0, most - 1) : all;
  return `${cut.map((p) => `<a class="pj ${STATE[p.state][0]}" href="/project/${esc(p.id)}" title="${esc(p.title)}"><b>${esc(p.code)}</b> <span>${esc(stateWord(p))}</span><small>${esc(p.words.short || (p.title.length > 40 ? `${p.title.slice(0, 40).replace(/\s+\S*$/, "")}…` : p.title))}</small></a>`).join("")}${cut.length < all.length ? `<a class="more" href="#projects">${all.length - cut.length} more</a>` : ""}`;
}

// where the work can be sent back to: one arrow for each stage that gets work back, from every stage that can send it
export const returns = (ss: Stop[]) => ss.map((t, to) => ({ to, name: t.name, from: ss.flatMap((s, i) => (s.backs.some((b) => b.to === t.id) ? [i] : [])) })).filter((r) => r.from.length);
export function chosen(p: Plan, want = ""): number | null {   // the stage whose rules stand open: only the one that was asked for. -1 is the lab
  if (want === "lab" && p.lab) return -1; if (/^\d{1,2}$/.test(want) && Number(want) < p.stops.length) return Number(want);
  return null;
}
export const size = (p: Plan) => { const n = p.stops.length + (p.lab ? 2 : 1); return n > 13 ? 3 : n > 9 ? 2 : 1; };   // how wide a screen it needs before its columns fit side by side (style.css)
const LEGEND = `<p class="lg"><span>${icon("agent")}AI agent</span><span>${icon("program")}Program</span><span>${icon("review")}Reviewer, an AI agent that did not do the work</span><span>${icon("you")}You decide here</span><span>${icon("maybe")}You are asked only when it is stuck</span></p>`;

// The ways back as lines with right angles, below the rooms: one level for each stage that gets work back, the nearest to the rooms for the last
// stage. A line leaves a room at its left third and enters one at its right third, so no line runs over another one. A dot is a joint.
function ways(p: Plan, first: number, n: number): string {
  const rs = returns(p.stops).reverse(), x = (i: number, q: number) => `--x:${(((i + first + q) / n) * 100).toFixed(2)}`, OUT = 0.3, IN = 0.7, deep = new Map(rs.flatMap((r, k) => r.from.map((f): [number, number] => [f, k])));   // deep: the lowest level of each stage that sends
  return `<div class="backs" aria-hidden="true" style="--k:${rs.length}">${rs.map((r, k) => { const last = Math.max(...r.from); return `<i class="up" style="${x(r.to, IN)};--y:${k}"></i><i class="along" style="${x(r.to, IN)};--w:${(((last + OUT - r.to - IN) / n) * 100).toFixed(2)};--y:${k}"></i>${r.from.filter((f) => f !== last || deep.get(f) !== k).map((f) => `<i class="joint" style="${x(f, OUT)};--y:${k}"></i>`).join("")}`; }).join("")}${[...deep].map(([f, k]) => `<i class="down" style="${x(f, OUT)};--y:${k}"></i>`).join("")}</div>`;
}
export function plan(p: Plan, ps: Proj[], g: number, busy = false, own = "", want = ""): string {   // own: what the lab itself asks, one line
  const on = chosen(p, want), first = p.lab ? 1 : 0, all = p.lab ? [p.lab, ...p.stops] : p.stops, n = all.length + 1, form = p.stops.some((s) => s.known), at = (i: number) => ps.filter((x) => p.place(x) === i);
  const lanes = form ? LANES : LANES.filter((l) => l.key === "review" || l.key === "you").filter((l) => p.stops.some((s) => (l.key === "you" ? s.sign : s.verdict))), back = returns(p.stops), under = lanes.filter((l) => l.key !== "work");
  // a value that neighbours share stands once, across their columns. On a narrow screen the usual value of a lane stands above the way, and only the exceptions at their stage
  const cell = (l: Lane, s: Stop) => (s.known || !form ? (form ? l.say(s, p) : l.key === "review" ? (s.verdict ? "AI reviewers must accept" : NONE("No review")) : s.sign ? `${icon("you")}You sign` : NONE("Not planned")) : NONE("Not described"));
  const rows = lanes.map((l) => { const xs = all.map((s) => cell(l, s)), n = (x: string) => xs.filter((y) => y === x).length, top = [...new Set(xs)].sort((x, y) => n(y) - n(x))[0], usual = l.key !== "work" && n(top) > 2 && n(top) * 2 > xs.length ? top : null;
    return { l, xs, usual, run: xs.map((x, i) => { if (l.key === "work" || xs[i - 1] === x) return 0; let k = 1; while (xs[i + k] === x) k++; return k; }) }; });
  const lane = (r: (typeof rows)[number], k: number) => { const x = r.xs[k], n = r.run[k], cls = `${r.l.key}${x === r.usual ? " usual" : ""}`; return r.l.key === "work" || n === 1 ? `<div class="ln ${cls}"><b>${r.l.name}</b><div>${x}</div></div>` : n ? `<div class="ln ${cls} span1" style="--r:${n}"><b>${r.l.name}</b><div>${x}</div></div>` : `<div class="ln ${cls} same"><b>${r.l.name}</b><div>${x}</div></div>`; };
  const col = (s: Stop, k: number) => { const i = k - first, id = i < 0 ? "lab" : String(i), here = i < 0 ? `${own ? `<span class="pj need"><b>The lab</b> <span>waits for you</span><small>${esc(own)}</small></span>` : ""}${busy ? `<span class="pj run"><b>The lab</b> <span>working</span><small>looks for work</small></span>` : ""}` : chips(at(i), 4);
    const to = uniq(s.backs.filter((b) => b.to).map((b) => b.toName));
    return `<li class="room${i < 0 ? " lab0" : ""}${i === on ? " on" : ""}" style="--c:${k + 2}" data-col="${g}.${id}"><h3><a href="?stage=${g}.${id}" data-stage="${g}.${id}" aria-expanded="${i === on}" aria-controls="s${g}-${id}">${i < 0 ? "" : `<i aria-hidden="true">${i + 1}</i>`}<span>${esc(s.name)}</span></a></h3>${
      rows.filter((r) => r.l.key === "work").map((r) => lane(r, k)).join("")}<div class="here">${here}</div>${back.length ? `<div class="bk">${to.length ? `<b>Can go back to</b><div>${esc(and(to))}</div>` : ""}</div>` : ""}${rows.filter((r) => r.l.key !== "work").map((r) => lane(r, k)).join("")}</li>`; };
  const done = at(p.stops.length), lines = 2 + (form ? 1 : 0) + (back.length ? 1 : 0) + under.length;
  return `<div class="plan n${size(p)}${form ? "" : " bare"}" style="--n:${n};--l:${lines}">
    <div class="names" aria-hidden="true"><b></b>${form ? `<b>Works here</b>` : ""}<b class="low">Projects now</b>${back.length ? `<b>Can go back to</b>` : ""}${under.map((l) => `<b>${l.name}</b>`).join("")}</div>
    ${rows.some((r) => r.usual) ? `<div class="all1"><p>At each stage, if nothing else stands there:</p><dl>${rows.filter((r) => r.usual).map((r) => `<div><dt>${r.l.name}</dt><dd>${r.usual}</dd></div>`).join("")}</dl></div>` : ""}<ol>${all.map(col).join("")}<li class="room end1" style="--c:${n + 1}"><h3><span class="fin">${esc(p.end)}</span></h3><div class="here">${chips(done, 5) || NONE("No project yet")}</div></li></ol>${back.length ? ways(p, first, n) : ""}</div>`;
}
export const KEY = (p: Plan) => (p.stops.some((s) => s.known) ? LEGEND : "");
export const HOW = (p: Plan) => p.stops.some((s) => s.known) ? `${p.stops.some((s) => s.gate) ? "" : `<p>${p.kind === "e" && twice(p.form!) ? `${TWICE} ` : ""}No gate of the core moves these projects. A command of the factory starts each stage, and the code of the team checks first what has to be there.</p>`}<p class="how">${p.stops.some((s) => s.gate) ? "When a check or a review says no, the stage is done again. " : ""}${returns(p.stops).length ? '<span class="wo">An arrow into a room shows from where work can also come back to it. </span>' : ""}Click a room for its rules.</p>`
  : `<p class="mut">Only the names of the stages are known here, because this page has no <code>team.toml</code> of this team${p.form ? " that fits its stages" : ""}. That file says who works, what is checked and when you are asked.</p>`;

export const SOURCE = (p: Plan) => (p.stops.some((s) => s.known) ? `<p class="mut src1">Drawn from <code>factory/packs/${esc(p.form!.name)}/team.toml</code>, which describes the team. The work itself runs from <code>pack.py</code> in the same folder.</p>` : "");

// ---------- the rules of one stage ----------
function person(w: Who, more = ""): string {
  const r = w.role, only = [r.read_limited ? "It may open only the files it is given." : "", r.writes?.length ? `It may write ${r.writes.slice(0, 4).map((x) => `<code>${esc(x)}</code>`).join(", ")}${r.writes.length > 4 ? ` and ${r.writes.length - 4} more` : ""}.` : r.write_limited ? "Each run gets its own list of files that it may write." : w.kind === "agent" ? "It writes no files." : ""].filter(Boolean).join(" ");
  return `<li>${icon(w.kind === "program" ? "program" : w.judge || more ? "review" : "agent")}<div><b>${esc(w.name)}</b>${w.task.toLowerCase() !== w.name.toLowerCase() ? ` <span class="mut">${esc(w.task.toLowerCase())}</span>` : ""}${r.once_per ? ` <span class="mut">once for each ${esc(r.once_per)}</span>` : ""}${r.about ? `<p>“${esc(r.about)}”</p>` : w.kind === "program" ? `<p>This is a program.</p>` : ""}<p class="mut">${only}</p></div></li>`;
}
export function sheet(p: Plan, s: Stop, i: number, g: number, on: boolean, link: string): string {
  const id = i < 0 ? "lab" : String(i), part = (h: string, body: string) => (body ? `<section><h4>${h}</h4>${body}</section>` : ""), li = (xs: string[]) => (xs.length ? `<ul class="rule">${xs.map((x) => `<li>${x}</li>`).join("")}</ul>` : "");
  const core = (p.form?.core || []).filter((q) => s.gate || !/\bgate\b/.test(q));   // a stage without a gate has no closed gate
  const may = s.helpers.filter((w) => !s.work.some((x) => x.key === w.key) && !s.reviews.some((x) => x.key === w.key));
  const need = [s.makes.length ? `On record: ${esc(and(s.makes.map(record)))}.` : "", ...s.checks.map((c) => (s.must.some((k) => c.role.records?.includes(k)) ? `The program check “${esc(c.name)}” passes.` : `The program check “${esc(c.name)}” has run. What does not match goes on with a mark.`)), s.verdict ? `${s.reviews.some((r) => r.role.as === "adjudicator") ? "The adjudicator" : "The critic"} says yes.` : "", s.sign ? `<b>${esc(dot(decides(s.sign)))}</b>` : ""].filter(Boolean);
  const back = s.backs.map((b) => `<b>${esc(b.to ? `Back to ${b.toName}` : i < 0 ? "Another round in the lab" : "Again at this stage")}</b>: ${esc(dot(you(b.when)))}${b.owner && b.to ? (b.by.length ? " You can send it back too." : " Only your answer does this.") : ""}${b.who.length ? ` Then again: ${esc(and(b.who.map((x) => x.toLowerCase())))}.` : ""}${b.limit ? ` <span class="mut">Limit ${b.limit.n}: ${esc(dot(you(b.limit.meaning)))}</span>` : ""}`);
  const body = !s.known ? `<p>${s.verdict ? "AI reviewers must accept before a project goes on. " : ""}${s.sign ? "You sign here. " : ""}The rules of this stage are not described in a <code>team.toml</code> that this page can read.</p><p><a href="${esc(link)}">How a team is described</a></p>` : `<div class="rules">${part("Who works, with the start of their instructions", s.work.length || s.reviews.length ? `<ul class="who">${s.work.map((w) => person(w)).join("")}${s.checks.map((w) => person(w)).join("")}${s.reviews.map((w) => person(w, "review")).join("")}</ul>` : "")}${may.length ? part(i < 0 ? "Who the lab can call" : "Who can be added", i < 0 ? `<ul class="who">${may.map((w) => person(w)).join("")}</ul>` : `<p>${esc(and(may.map((w) => w.name)))}.</p>`) : ""}</div><div class="rules">${part(s.gate ? "To go on, all of this" : i < 0 || i === p.stops.length - 1 ? "What it leaves" : "Before the next command starts", li(need))}${part("When it does not go on", li(back))}${part("When you are asked", li([...(s.sign ? [`Always: ${esc(dot(decides(s.sign)))}`] : []), ...s.asks.map((q) => `${esc(cap(dot(you(q.when))))}${q.judges ? ' <span class="mut">AI judges may answer this first.</span>' : ""}`)]) || "<p>This team plans no question to you here.</p>")}${core.length ? `<p class="mut">The core can ask here too. ${esc(core.map((q) => cap(dot(you(q)))).join(" "))}</p>` : ""}</div>`;
  return `<section class="sheet${on ? " on" : ""}" id="s${g}-${id}" data-sheet="${g}.${id}" aria-label="${esc(s.name)}"><h3>${i < 0 ? "Before a project: the lab" : `Stage ${i + 1} of ${p.stops.length}: ${esc(s.name)}`}</h3>${body}</section>`;
}
export function sheets(p: Plan, g: number, link: string, want = ""): string {
  const on = chosen(p, want); return `<div class="sheets" data-sheets="${g}"${on === null ? " hidden" : ""}>${[...(p.lab ? [p.lab] : []), ...p.stops].map((s, k) => { const i = k - (p.lab ? 1 : 0); return sheet(p, s, i, g, i === on, link); }).join("")}</div>`;
}
