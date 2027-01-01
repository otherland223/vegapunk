// The page of one lab. Its main picture stands under the name plate of the lab: one room for each stage, in order, and in it the projects that
// are there now. What is no stage stands outside of that row: the lab itself above it, finished and ended projects below it. Then come who works
// at each stage and what a program checks. A rule that most stages share is one sentence that names the exceptions. What happens at a stage
// comes from the team's form (mechanics.ts), where a project stands from the ledger. A team without a form, or a stage that its form does not
// know, still has its room with the name of the stage. Every value is escaped here.
import { esc, plural } from "./html.ts";
import { cap, mechanics, type Form, type Station, type Who } from "./mechanics.ts";
import { replacedBy, STAGES, type Kind, type Model, type Proj } from "./model.ts";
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
const KNOWN: Record<string, string> = { novelty: "novelty search", convergence: "assessment of the claims", card: "question card", access: "data access", req_check: "requirements check", test_suite: "tests", rederivation: "recalculation" };
const record = (k: string) => KNOWN[k] || k.replace(/_/g, " "), and = (xs: string[]) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}`), uniq = <T,>(xs: T[]) => [...new Set(xs)];
// "signs the question" is "You sign the question": the form speaks of the owner, the page speaks to the owner
const verb = (v: string) => (/ies$/.test(v) ? v.replace(/ies$/, "y") : /(sh|ch|ss|x|o)es$/.test(v) ? v.slice(0, -2) : /[^s]s$/.test(v) ? v.slice(0, -1) : v);
export const you = (s: string) => s.replace(/\bthe owner is\b/g, "you are").replace(/\bthe owner has\b/g, "you have").replace(/\bthe owner (?!(?:is|has)\b)([a-z]+s)\b/g, (_, v) => `you ${verb(v)}`).replace(/\bthe owner's\b/g, "your").replace(/\bthe owner\b/g, "you");
const decides = (s: string) => { const t = s.replace(/^([a-z]+)\b/, (_, v) => verb(v)); return `You ${you(t)}`; };
const dot = (s: string) => { const t = s.trim(); return !t || /[.?!…]$/.test(t) ? t : `${t}.`; };
const judges = (s: Station) => s.asks.some((a) => a.judges);
const stuck = (s: Station) => s.asks.length > 0;   // may a question to the owner arise here?

// no word breaks inside a room: the longest word sets how narrow a column gets (style.css). Only a word that no column could hold may break
export const whole = (s: string) => esc(s).replace(/[^\s<>]{19,}/g, (w) => `<span class="long">${w}</span>`);
const icon = (k: string) => `<i class="ic ${k}" aria-hidden="true"></i>`;
const NONE = (t: string) => `<span class="mut">${t}</span>`;
function people(ws: Who[], most = 6): string {   // each name once, with its sign: round is an agent, square a program
  const by = new Map<string, { w: Who; n: Set<string> }>(); for (const w of ws) { const k = `${w.kind}|${w.name}`; (by.get(k) || by.set(k, { w, n: new Set() }).get(k)!).n.add(w.key); }
  const all = [...by.values()], cut = all.length > most ? all.slice(0, most - 1) : all;
  return `<ul>${cut.map(({ w }) => `<li>${icon(w.kind)}<span>${whole(w.name)}${w.kind === "program" ? '<span class="vh"> (a program)</span>' : ""}</span></li>`).join("")}${cut.length < all.length ? `<li class="mut">and ${all.length - cut.length} more</li>` : ""}</ul>`;
}
const names = (ws: Who[]) => { const by = new Map<string, number>(); for (const w of ws) by.set(w.name, (by.get(w.name) || 0) + 1); return [...by]; };
const onRecord = (s: Stop) => { const xs = uniq(s.makes.map((k) => `the ${record(k)}`)); return `${cap(and(xs))} ${xs.length > 1 ? "are" : "is"} on record`; };

// one stage, lane by lane. say: the words in the column of a stage. line: the same as a part of a sentence, for a value that most stages share, none: it says that there is nothing
type Line = { v: string; none?: boolean };
type Lane = { key: string; name: string; say: (s: Stop, p: Plan) => string; line: (s: Stop, p: Plan) => Line };
const MISS = "What does not match goes on, but it stays marked as not confirmed";
export const LANES: Lane[] = [
  { key: "work", name: "Works here", say: (s, p) => s.work.length ? people(s.work) : s.id === "lab" && s.helpers.length ? people(s.helpers.filter((w) => !s.reviews.includes(w)), 9) : p.lab && s.makes.length && s.makes.every((k) => s.takes.includes(k)) ? NONE(`The lab wrote the ${esc(and(s.makes.map(record)))}`) : NONE("Nothing new is made"), line: () => ({ v: "" }) },
  { key: "check", name: "A program checks", say: (s) => s.checks.length ? `<ul>${s.checks.map((c) => `<li>${icon("program")}<span>${whole(c.name)}</span></li>`).join("")}</ul><span>${s.carried ? MISS : "Must pass"}</span>` : !s.gate ? NONE("Nothing. A command starts the next stage") : s.makes.length ? esc(onRecord(s)) : NONE("Nothing"),
    line: (s) => s.checks.length ? { v: `${esc(and(s.checks.map((c) => c.name)))}, ${s.carried ? "a miss stays marked" : "must pass"}` } : !s.gate ? { v: "No program check", none: true } : s.makes.length ? { v: esc(onRecord(s)) } : { v: "No program check", none: true } },
  { key: "review", name: "Other agents review", say: (s) => s.reviews.length ? `<ul>${names(s.reviews).map(([n, k]) => `<li>${icon("review")}<span>${whole(n)}${k > 1 ? ` ×${k}` : ""}</span></li>`).join("")}</ul>` : NONE("No review"),
    line: (s) => s.reviews.length ? { v: esc(and(names(s.reviews).map(([n, k]) => (k > 1 ? `${k} × ${n}` : n)))) } : { v: "No review", none: true } },
  { key: "rounds", name: "Rounds", say: (s) => cap(tries(s)) || NONE("No number set"), line: (s) => (tries(s) ? { v: cap(tries(s)) } : { v: "No number set", none: true }) },
  { key: "you", name: "You are asked", say: (s) => `${s.sign ? `<b>${icon("you")}${esc(short(decides(s.sign)))}</b>` : ""}${stuck(s) ? `<span>${icon("maybe")}${s.sign ? "Also when" : "When"} it is stuck${judges(s) ? ". AI judges can answer some questions first" : ""}</span>` : s.sign ? "" : NONE("Not planned")}`,
    line: (s) => s.sign ? { v: `<b>${icon("you")}${esc(short(decides(s.sign)))}</b>${stuck(s) ? ", also when it is stuck" : ""}` } : stuck(s) ? { v: `When it is stuck${judges(s) ? " (AI judges can answer some questions first)" : ""}` } : { v: "Not planned", none: true } },
];
const tries = (s: Stop) => (s.rounds !== null ? `up to ${plural(s.rounds, "review")}` : s.repairs !== null ? `up to ${plural(s.repairs, "repair")}` : s.limit !== null ? `up to ${plural(s.limit, "round")}` : "");
// "Critic, at every stage except Data access and Writing (no review) and Review (Adjudicator)"
const low = (v: string) => v.replace(/^(<b>(?:<i[^>]*><\/i>)?)?(No |Nothing|Not |Up to |When |You |The )/, (_, a, b) => `${a || ""}${b[0].toLowerCase()}${b.slice(1)}`);
function sentence(usual: Line, xs: { name: string; line: Line }[]): string {
  const by = new Map<string, string[]>(); for (const x of xs) if (x.line.v !== usual.v) by.set(x.line.v, [...(by.get(x.line.v) || []), x.name]);
  const but = [...by].map(([v, ns]) => `${ns.map((n) => `<em>${esc(n)}</em>`).join(ns.length > 2 ? ", " : " and ").replace(/, (?=<em>[^<]*<\/em>$)/, " and ")} (${low(v)})`);
  return `${usual.v}${usual.none && !but.length ? " " : ", "}${usual.none ? (but.length ? "except at " : "at any stage") : `at every stage${but.length ? " except " : ""}`}${but.length > 1 ? `${but.slice(0, -1).join(", ")} and ${but[but.length - 1]}` : but[0] || ""}.`;
}
const short = (s: string) => { const t = s.split(/[,;:]|\. /)[0]; return t.length > 60 ? `${t.slice(0, 60).replace(/\s+\S*$/, "")}…` : t; };

const STATE: Record<Proj["state"], [string, string]> = { you: ["need", "waits for you"], run: ["run", "working"], pause: ["", "idle"], stop: ["gone", "ended early"], done: ["", "finished"] }, RANK = ["you", "run", "pause", "done", "stop"];
export const stateWord = (p: Proj) => (p.state === "stop" && replacedBy(p) ? "replaced" : STATE[p.state][1]);
export const ranked = (ps: Proj[]) => [...ps].sort((a, b) => RANK.indexOf(a.state) - RANK.indexOf(b.state) || b.last - a.last);
const brief = (p: Proj) => p.words.short || (p.title.length > 40 ? `${p.title.slice(0, 40).replace(/\s+\S*$/, "")}…` : p.title);
// a project as a small room, as on the overview. bar: how many stages there are and which one it is at
function chips(ps: Proj[], most: number, bar?: [number, number], note: (p: Proj) => string = stateWord): string {
  const all = ranked(ps), cut = all.length > most ? all.slice(0, most - 1) : all;
  return `${cut.map((p) => `<a class="pj ${STATE[p.state][0]}" href="/project/${esc(p.id)}" title="${esc(p.title)}"><b>${esc(p.code)}</b> <small>${whole(brief(p))}</small> ${note(p) ? `<span>${esc(cap(note(p)))}</span>` : ""}${bar ? `<i class="far" aria-hidden="true">${Array.from({ length: bar[0] }, (_, i) => `<i${i < bar[1] ? ' class="past"' : i === bar[1] ? ' class="now"' : ""}></i>`).join("")}</i>` : ""}</a>`).join("")}${cut.length < all.length ? `<a class="more" href="#projects">${all.length - cut.length} more</a>` : ""}`;
}

// where the work can be sent back to: one arrow for each stage that gets work back, from every stage that can send it
export const returns = (ss: Stop[]) => ss.map((t, to) => ({ to, name: t.name, from: ss.flatMap((s, i) => (s.backs.some((b) => b.to === t.id) ? [i] : [])) })).filter((r) => r.from.length);
export function chosen(p: Plan, want = ""): number | null {   // the stage whose rules stand open: only the one that was asked for. -1 is the lab
  if (want === "lab" && p.lab) return -1; if (/^\d{1,2}$/.test(want) && Number(want) < p.stops.length) return Number(want);
  return null;
}
const ROW = 10;   // more stages than this stand in two or more rows, so that every name stays whole and readable
export const perRow = (n: number) => (n > ROW ? Math.ceil(n / Math.ceil(n / 8)) : n);
export const size = (p: Plan) => (perRow(p.stops.length) > 8 ? 2 : 1);   // how wide a screen it needs before its columns fit side by side (style.css)
const LEGEND = `<p class="lg"><span>${icon("agent")}AI agent</span><span>${icon("program")}Program</span><span>${icon("review")}Reviewer, an AI agent that did not do the work</span><span>${icon("you")}You decide here</span><span>${icon("maybe")}You are asked only when it is stuck</span></p>`;

// The ways back as lines with right angles, below the rooms: one level for each stage that gets work back, the nearest to the rooms for the last
// stage. A line leaves a room at its left third and enters one at its right third, so no line runs over another one. A dot is a joint. Each
// column draws its own part, because the columns differ in width.
function ways(p: Plan, i: number): string {
  const rs = returns(p.stops).reverse(), deep = (f: number) => rs.reduce((a, r, k) => (r.from.includes(f) ? k : a), -1);   // deep: the lowest level of a stage that sends
  const y = (k: number, cls: string) => `<i class="${cls}" style="--y:${k}"></i>`, own = deep(i);
  return `${rs.map((r, k) => { const last = Math.max(...r.from); return `${r.to === i ? y(k, "up") : ""}${i < r.to || i > last ? "" : y(k, `along${i === r.to ? " first" : i === last ? " last" : ""}`)}${r.from.includes(i) && (i !== last || own !== k) ? y(k, "joint") : ""}`; }).join("")}${own < 0 ? "" : y(own, "down")}`;
}
export function plan(p: Plan, ps: Proj[], g: number, busy = false, own = "", want = ""): string {   // own: what the lab itself asks, one line
  const on = chosen(p, want), all = p.stops, form = all.some((s) => s.known), at = (i: number) => ps.filter((x) => p.place(x) === i && x.state !== "stop"), back = returns(all), per = perRow(all.length), many = per < all.length;
  const lanes = form ? LANES : LANES.filter((l) => l.key === "review" || l.key === "you").filter((l) => all.some((s) => (l.key === "you" ? s.sign : s.verdict)));
  const bare = (l: Lane, s: Stop): Line => (form ? { v: "Not described", none: true } : l.key === "review" ? (s.verdict ? { v: "AI reviewers must accept" } : { v: "No review", none: true }) : s.sign ? { v: `${icon("you")}You sign` } : { v: "Not planned", none: true });
  const line = (l: Lane, s: Stop) => (s.known ? l.line(s, p) : bare(l, s)), cell = (l: Lane, s: Stop) => { if (s.known) return l.say(s, p); const b = bare(l, s); return b.none ? NONE(b.v) : b.v; };
  // a rule that most stages share is one sentence below the rooms, with its exceptions by name. The others keep a row
  const rows = lanes.map((l) => { const xs = all.map((s) => line(l, s)), n = (v: string) => xs.filter((x) => x.v === v).length, top = [...xs].sort((x, y) => n(y.v) - n(x.v))[0]; return { l, usual: l.key !== "work" && n(top.v) > 1 && n(top.v) * 2 >= xs.length ? sentence(top, all.map((s, i) => ({ name: s.name, line: xs[i] }))) : "" }; });
  const kept = rows.filter((r) => !r.usual).map((r) => r.l), said = rows.filter((r) => r.usual);
  const head = (id: string, name: string, open: boolean, n = 0) => `<h3><a href="?stage=${g}.${id}#s${g}-${id}" data-stage="${g}.${id}" aria-expanded="${open}" aria-controls="s${g}-${id}">${n ? `<i aria-hidden="true">${n}</i>` : ""}<span>${whole(name)}</span></a></h3>`;
  const col = (s: Stop, i: number) => { const here = at(i), to = uniq(s.backs.filter((b) => b.to).map((b) => b.toName)), tell = to.length ? `<b>Can go back to</b><div>${many ? "To " : ""}${esc(and(to))}</div>` : "";
    return `<li class="room${here.length ? " full" : ""}${i === on ? " on" : ""}" style="--c:${(i % per) + 2}" data-col="${g}.${i}">${head(String(i), s.name, i === on, i + 1)}<div class="here">${chips(here, 4, [all.length, i])}</div><div class="bk">${tell}${many ? "" : ways(p, i)}</div>${kept.map((l, k) => `<div class="ln ${l.key}" style="--r:${k + 5}"><b>${l.name}</b><div>${cell(l, s)}</div></div>`).join("")}</li>`; };
  const band = (from: number) => { const xs = all.slice(from, from + per), wide = Array.from({ length: per }, (_, k) => `minmax(min-content,${at(from + k).length && xs[k] ? 1.5 : 1}fr)`).join(" "), names = many ? `Stages ${from + 1} to ${from + xs.length}` : plural(all.length, "stage");
    return `<div class="belt${many ? " many" : back.length ? "" : " flat"}" style="--cols:${wide};--l:${kept.length + 4};--k:${many ? 0 : back.length}"><div class="names" aria-hidden="true"><b class="top">${names}</b><b class="now">Projects now</b>${back.length && (!many || xs.some((s) => s.backs.some((b) => b.to))) ? `<b class="bk">Can go back</b>` : ""}${kept.map((l, k) => `<b style="--r:${k + 5}">${l.name}</b>`).join("")}</div><ol start="${from + 1}">${xs.map((s, k) => col(s, from + k)).join("")}</ol></div>`; };
  const lab = p.lab, done = ps.filter((x) => x.state !== "stop" && p.place(x) === all.length), gone = ps.filter((x) => x.state === "stop"), where = (x: Proj) => all[p.place(x)]?.name;
  const strip = lab ? `<div class="room lab0${on === -1 ? " on" : ""}" data-col="${g}.lab">${head("lab", "The lab", on === -1)}<div class="what"><p class="mut">Before stage 1</p>${LANES[0].say(lab, p)}<p class="ln you">${LANES[4].say(lab, p)}</p>${tries(lab) ? `<p class="mut">${cap(tries(lab))}</p>` : ""}</div><div class="here">${own ? `<span class="pj need"><b>The lab</b> <small>${esc(own)}</small> <span>Waits for you</span></span>` : ""}${busy ? `<span class="pj run"><b>The lab</b> <small>looks for work</small> <span>Working</span></span>` : ""}</div></div>` : "";
  return `<div class="plan n${size(p)}${form ? "" : " bare"}">${strip}${Array.from({ length: Math.ceil(all.length / per) }, (_, k) => band(k * per)).join("")}
    <div class="ends2"><div class="room end1"><h3>${esc(p.end)}</h3><div class="here">${chips(done, 6, undefined, () => "") || NONE("No project yet")}</div></div>${gone.length ? `<div class="room end1 gone1"><h3>${gone.every((x) => replacedBy(x)) ? "Replaced" : gone.some((x) => replacedBy(x)) ? "Ended early or replaced" : "Ended early"}</h3><div class="here">${chips(gone, 4, undefined, (x) => (where(x) ? `At ${where(x)}` : stateWord(x)))}</div></div>` : ""}</div>${
    said.length ? `<dl class="all1">${said.map((r) => `<div class="${r.l.key}"><dt>${r.l.name}</dt><dd>${r.usual}</dd></div>`).join("")}</dl>` : ""}</div>`;
}
export const KEY = (p: Plan) => (p.stops.some((s) => s.known) ? LEGEND : "");
export const HOW = (p: Plan) => p.stops.some((s) => s.known) ? `${p.stops.some((s) => s.gate) ? "" : `<p>${p.kind === "e" && twice(p.form!) ? `${TWICE} ` : ""}No gate of the core moves these projects. A gate is the check at the end of a stage. Here a command of the factory starts each stage, and the code of the team checks first what has to be there.</p>`}<p class="how">${p.stops.some((s) => s.gate) ? "A project goes on only when the checks and reviews of its stage pass. When one says no, the stage is done again. " : ""}${returns(p.stops).length && size(p) && perRow(p.stops.length) === p.stops.length ? '<span class="wo">An arrow into a room shows from where work can also come back to it. </span>' : ""}Click the name of a stage for its rules.</p>`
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
  const need = [s.makes.length ? `${esc(onRecord(s))}.` : "", ...s.checks.map((c) => (s.must.some((k) => c.role.records?.includes(k)) ? `The program check “${esc(c.name)}” passes.` : `The program check “${esc(c.name)}” has run. ${MISS}.`)), s.verdict ? `${s.reviews.some((r) => r.role.as === "adjudicator") ? "The adjudicator" : "The critic"} says yes.` : "", s.sign ? `<b>${esc(dot(decides(s.sign)))}</b>` : ""].filter(Boolean);
  const more = [s.reviews.length || i < 0 ? "" : "No other agent reviews this stage.", tries(s) ? `${cap(tries(s))}.` : ""].filter(Boolean).join(" ");
  const back = s.backs.map((b) => `<b>${esc(b.to ? `Back to ${b.toName}` : i < 0 ? "Another round in the lab" : "Again at this stage")}</b>: ${esc(dot(you(b.when)))}${b.owner && b.to ? (b.by.length ? " You can send it back too." : " Only your answer does this.") : ""}${b.who.length ? ` Then again: ${esc(and(b.who.map((x) => x.toLowerCase())))}.` : ""}${b.limit ? ` <span class="mut">Limit ${b.limit.n}: ${esc(dot(you(b.limit.meaning)))}</span>` : ""}`);
  const body = !s.known ? `<p>${s.verdict ? "AI reviewers must accept before a project goes on. " : ""}${s.sign ? "You sign here. " : ""}The rules of this stage are not described in a <code>team.toml</code> that this page can read.</p><p><a href="${esc(link)}">How a team is described</a></p>` : `<div class="rules">${part("Who works, with the start of their instructions", s.work.length || s.reviews.length ? `<ul class="who">${s.work.map((w) => person(w)).join("")}${s.checks.map((w) => person(w)).join("")}${s.reviews.map((w) => person(w, "review")).join("")}</ul>` : "")}${may.length ? part(i < 0 ? "Who the lab can call" : "Who can be added", i < 0 ? `<ul class="who">${may.map((w) => person(w)).join("")}</ul>` : `<p>${esc(and(may.map((w) => w.name)))}.</p>`) : ""}</div><div class="rules">${part(s.gate ? "To go on, all of this" : i < 0 || i === p.stops.length - 1 ? "What it leaves" : "Before the next command starts", li(need))}${part("When it does not go on", `${li(back)}${more ? `<p class="mut">${more}</p>` : ""}`)}${part("When you are asked", li([...(s.sign ? [`Always: ${esc(dot(decides(s.sign)))}`] : []), ...s.asks.map((q) => `${esc(cap(dot(you(q.when))))}${q.judges ? ' <span class="mut">AI judges may answer this first.</span>' : ""}`)]) || "<p>This team plans no question to you here.</p>")}${core.length ? `<p class="mut">The core can ask here too. ${esc(core.map((q) => cap(dot(you(q)))).join(" "))}</p>` : ""}</div>`;
  return `<section class="sheet${on ? " on" : ""}" id="s${g}-${id}" data-sheet="${g}.${id}" aria-label="${esc(s.name)}"><h3>${i < 0 ? "Before a project: the lab" : `Stage ${i + 1} of ${p.stops.length}: ${esc(s.name)}`}</h3>${body}</section>`;
}
export function sheets(p: Plan, g: number, link: string, want = ""): string {
  const on = chosen(p, want); return `<div class="sheets" data-sheets="${g}"${on === null ? " hidden" : ""}>${[...(p.lab ? [p.lab] : []), ...p.stops].map((s, k) => { const i = k - (p.lab ? 1 : 0); return sheet(p, s, i, g, i === on, link); }).join("")}</div>`;
}
