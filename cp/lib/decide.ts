// What stands behind a question for the owner: which kind it is, what caused it, what each answer does and costs.
// Everything comes from the ledger or from the rules in the factory's own code (named beside each rule). What neither says is said
// to be unknown. All values here are plain text; pages.ts escapes them.
import { dollars, num, plural } from "./html.ts";
import { sentBack } from "./brief.ts";
import { stageWord, type Card, type Model, type Proj } from "./model.ts";
import { checkSay } from "./mechanics.ts";
import { broke } from "./broke.ts";
import { taskWord } from "./now.ts";
import * as I from "./interviews.ts";

export type Kind = "fault" | "decision" | "signature";
export type Fact1 = { k: string; v: string; s?: string };   // one number of a question: its name, its value, a small word after it
export type Fold = { key: string; title: string; text?: string; runs?: { id: string; t: number; why: string; exact: string }[] };
export type Case = { title: string; lead: string[]; full: boolean; effect: Record<string, string>; hint: string; folds: Fold[];
  best: string; reason: string; nothing: string; price: string; facts: { what: string; got: string }[] };   // price: what is known about the cost of going on, said once for all choices. What the question itself recommends, why, and what happens without an answer; "" where it says nothing

const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };
const list = (v: unknown): any[] => (Array.isArray(v) ? v.filter((x) => x && typeof x === "object") : []);
const text = (v: unknown) => (typeof v === "string" ? v : "");

export function kindOf(c: Card): Kind {
  const a = String(c.point?.body?.action || "");
  if (c.design || c.point?.kind === "checkpoint") return "signature";
  return a.startsWith("spend_stop:") ? "decision" : a.startsWith("infra_stop:") || c.point?.kind === "conflict" || c.point?.body?.type === "conflict" ? "fault" : "decision";
}
const RANK: Record<Kind, number> = { fault: 0, decision: 1, signature: 2 };
export const byUrgency = (a: { kind: Kind; since: number }, b: { kind: Kind; since: number }) => Number(b.kind === "fault") - Number(a.kind === "fault") || (a.since || Infinity) - (b.since || Infinity) || 0;

// one card for each study: the first question is asked, the others of the same study wait folded behind it
export type Group = { main: Card; also: Card[]; kind: Kind; since: number };
export function group(m: Model, cards: Card[]): Group[] {
  const by = new Map<string, Card[]>();
  for (const c of cards) by.set(c.project, [...(by.get(c.project) || []), c]);
  return [...by.values()].map((cs) => {
    const [main, ...also] = [...cs].sort((a, b) => RANK[kindOf(a)] - RANK[kindOf(b)] || Number(!!b.words) - Number(!!a.words) || b.created - a.created);
    return { main, also, kind: kindOf(main), since: since(m, main) };   // each question is timed from its own start
  }).sort(byUrgency);
}
export function since(m: Model, c: Card): number {
  if (c.created || !c.design) return c.created;
  return Number(m.one("SELECT MAX(created) AS t FROM records WHERE project=? AND kind='design_review' AND json_valid(body) AND json_extract(body,'$.verdict')='ACCEPT' AND json_extract(body,'$.design_id')=? AND json_extract(body,'$.design_sha')=?", c.project, c.design.id, c.design.sha)?.t || 0);
}

// ---------- readable sentences out of agents' text ----------
const CODE = /`|\b\w+_\w+|\.(?:py|md|json|csv)\b|\br\d{14}|\b[A-Z]{1,4}-\d+|\d+:\d+|[{}<>=]/;
export function clean(s: unknown): string {   // the first sentence without names of files, variables and records, or nothing
  const t = text(s).replace(/\s*\([^()]*\)/g, "").replace(/\*\*/g, "").replace(/\s+/g, " ").trim();
  for (const x of t.split(/(?<=[.!?])\s+/).slice(0, 3)) if (x.length > 12 && x.length <= 240 && /[.!?]$/.test(x) && !CODE.test(x)) return x;
  return "";
}

// ---------- reviews that asked for changes, since the project came to this stage or was last accepted there ----------
export type Round = { run: string; created: number; finding: any; findings: any[]; handoff: string };
export function rounds(m: Model, p: Pick<Proj, "id" | "stage">): Round[] {
  const from = m.one("SELECT COALESCE(MAX(created), 0) AS t FROM events WHERE project=? AND kind='advanced' AND json_valid(body) AND json_extract(body,'$.to')=?", p.id, p.stage).t;
  const all = m.all("SELECT run, created, body FROM records WHERE project=? AND kind='verdict' AND stage=? AND created>=? AND json_valid(body) ORDER BY id", p.id, p.stage, from).map((r) => ({ ...r, body: parse(r.body) }))
    .filter((r) => ["critic", "adjudicator", undefined].includes(r.body.role));
  const cut = all.map((r) => r.body.verdict).lastIndexOf("ACCEPT");
  return all.slice(cut + 1).filter((r) => r.body.verdict === "REVISE").map((r) => {
    const own = r.run ? parse(m.one("SELECT structured FROM runs WHERE id=?", r.run)?.structured) : {}, list = Array.isArray(own.findings) ? own.findings : Array.isArray(r.body.findings) ? r.body.findings : [];
    const level = (f: any) => ["critical", "major", "minor"].indexOf(String(f?.severity)), sorted = list.filter((f: any) => f && typeof f === "object").sort((a: any, b: any) => (level(a) + 9) % 9 - (level(b) + 9) % 9);
    return { run: String(r.run || ""), created: r.created, finding: sorted[0] || null, findings: sorted, handoff: text(own.handoff) };
  });
}
const PART: Record<string, string> = { rederivation: "the second calculation that checks the numbers", plan: "the plan", claims: "the claims", report: "the report", data: "the data" };
export function samePart(rs: Round[]): string {   // the part that every first objection names, when it is one and the same
  const ws = rs.map((r) => (text(r.finding?.card).match(/^[A-Za-z][A-Za-z-]+/) || [""])[0].toLowerCase());
  return ws.length > 1 && ws[0] && ws.every((w) => w === ws[0]) ? PART[ws[0]] || `“${ws[0]}”` : "";
}
function roundCost(m: Model, p: Proj, rs: Round[]): string {   // from the first to the last rejection: what one more round has cost here
  if (rs.length < 2) return "";
  const r = m.one("SELECT SUM(u.cost_usd) AS usd, SUM(u.cost_usd IS NULL) AS blind FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.stage=? AND u.started>? AND u.started<=?", p.id, p.stage, rs[0].created, rs[rs.length - 1].created);
  return r.usd === null || r.blind ? "" : `The last ${plural(rs.length - 1, "round")} cost ${dollars(r.usd / (rs.length - 1))} each. Nobody has estimated the next ones.`;
}

const req = (s: string) => s.replace(/^REQ-0*(\d+)[:\s]+/gm, "Requirement $1: ");   // a reader does not know the short form
function lastRound(m: Model, p: Proj): number | null {   // the runs between the last two times that the work was sent back at this stage; null when a cost is missing
  const ts = m.all("SELECT created FROM records WHERE project=? AND stage=? AND json_valid(body) AND (kind='check_return' OR kind='verdict' AND json_extract(body,'$.verdict')='REVISE') ORDER BY id DESC LIMIT 2", p.id, p.stage).map((r) => Number(r.created)); if (!ts.length) return null;
  const from = ts[1] ?? Number(m.one("SELECT MAX(created) AS t FROM events WHERE project=? AND kind='advanced'", p.id)?.t || 0), r = m.one("SELECT SUM(u.cost_usd) AS usd, SUM(u.cost_usd IS NULL) AS blind FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.stage=? AND u.started>? AND u.started<=?", p.id, p.stage, from, ts[0]);
  return r.usd === null || r.blind ? null : Number(r.usd);
}

// ---------- the main number and its second calculation ----------
export type Check = { name: string; value: number | null; second: number | null; state: "matched" | "differed" | "mixed" | "unchecked"; n: number; ok: number };
// The same reading as main_tags() in the research pack: only checks of the present main result count, and a number that differed once is
// never shown as simply matched. One thing is told apart that the ledger calls "mismatch" too: a second calculation that gave no value has compared nothing.
export function check(m: Model, id: string, run = m.mainRun(id)): Check | null {
  const plan = m.one("SELECT id, body FROM records WHERE project=? AND kind='plan' AND writer='runner' ORDER BY id DESC LIMIT 1", id), res = run && m.one("SELECT body FROM records WHERE project=? AND kind='result' AND run=? ORDER BY id DESC LIMIT 1", id, run);
  if (!plan || !res) return null;
  const named = m.all("SELECT body FROM records WHERE project=? AND kind='plan_primary' AND writer='runner' ORDER BY id DESC", id).map((r) => parse(r.body)).find((b) => b.plan === plan.id);
  const name = text(parse(plan.body).primary) || text(named?.primary), v = parse(res.body).numbers?.[name]?.value;
  if (!name) return null;
  const out: Check = { name, value: typeof v === "number" ? v : null, second: null, state: "unchecked", n: 0, ok: 0 };
  for (const r of m.all("SELECT body FROM records WHERE project=? AND kind='rederivation' AND writer='runner' ORDER BY id", id)) {
    const b = parse(r.body), rows = Array.isArray(b.comparison) ? b.comparison : [];
    if (b.result_run !== run || !rows.length) continue;
    out.n = rows.length; out.ok = rows.filter((x: any) => x?.match === true).length;
    const x = rows.find((q: any) => q?.name === name);
    if (!x || x.derived === null || x.derived === undefined) continue;
    const met = x.match === true, before = out.state;
    out.second = Number(x.derived); out.state = met ? (before === "unchecked" || before === "matched" ? "matched" : "mixed") : "differed";
  }
  return out;
}
export const figureText = (v: number) => (Number.isInteger(v) ? num(v) : String(Number(v.toPrecision(3)))).replace("-", "−");
export const CHECKED = { matched: "Matched by a second calculation", differed: "A second calculation gave another value", mixed: "A second calculation gave another value first, a later one matched", unchecked: "Not checked by a second calculation" };

export const secondLook = (k: Check) => (!k.n ? CHECKED[k.state] : `Second calculation: ${num(k.ok)} of ${num(k.n)} numbers matched${{ matched: "", mixed: ", the main number only at a later try", differed: ", the main number not", unchecked: ", the main number not" }[k.state]}`);
// choices whose own words say nothing to a reader. The answer that is sent stays the one of the ledger
export const PLAIN: Record<string, string> = { "carry it as a tag": "Go on, and mark the number as not confirmed" };

// ---------- the case ----------
const STOPS = "Ends the project without a result. All records stay.";
// what a closed gate still needs (gate_status in the factory's gates.py), in plain words; "" for what is not known here
function lacks(s: string, numbers: boolean): string {
  if (/^reviewer verdict ACCEPT/.test(s)) return "the approval of the AI reviewer"; const c = checkSay(s, numbers); if (c) return c.split(":")[0];
  if (/^the owner's answer .*mismatched primary number/.test(s)) return "your answer about a main number that did not match"; if (/^open blocking HIP record/.test(s)) return "your answer to another open question";
  return "";
}
const NO_PRICE = "Nobody has estimated what this costs.";
function listed(m: Model, c: Card): Fold[] {
  const b = c.point.body, rs = m.all("SELECT u.id, u.started, u.reason, u.failure_class FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type='trial' AND json_valid(t.input) AND json_extract(t.input,'$.design_id')=? AND json_extract(t.input,'$.cell_id')=? AND u.outcome='failed' AND u.failure_class='infra' ORDER BY u.started DESC LIMIT 20", c.project, b.design_id || "", b.cell || "");
  return rs.length ? [{ key: "runs", title: "", runs: rs.map((r) => ({ id: r.id, t: r.started, why: broke(r), exact: text(r.reason) })) }] : [];
}

export function explain(m: Model, p: Proj | undefined, c: Card): Case {
  const pt = c.point, b = pt.body || {}, action = String(b.action || ""), code = p?.code || c.project, q = String(pt.question || ""), opts: string[] = pt.options || [];
  const raw = String(pt.short || "").replace(String(p?.view?.title || "\u0000"), "").replace(/^[\s:]+/, "") || q, at = p ? stageWord(p.belt, p.at) : "";
  const out: Case = { title: raw, lead: [], full: false, effect: {}, hint: "", folds: [], best: opts.includes(b.recommendation) ? b.recommendation : "", reason: text(b.reason), nothing: text(b.if_nothing), price: "", facts: [] }, set = (re: RegExp, s: string) => { for (const o of opts) if (re.test(o)) out.effect[o] = s; };
  const talk = I.talkOf(m, b); if (talk) return { ...out, title: I.title(talk), lead: I.lead(talk), effect: I.effects(talk), best: "", reason: "", nothing: talk.status === "requested" ? `${talk.hold_stage ? `The work goes on, but ${I.stageOf(m, talk.hold_stage)} cannot end.` : "The work goes on with what it assumes."} This question stays open.` : "" };
  const whole = () => { if (q) out.folds.push({ key: "q", title: "The question as the factory wrote it", text: q }); };
  if (action.startsWith("revise_limit:") && p) {
    const rs = rounds(m, p), last = rs[rs.length - 1], n = opts.map((o) => o.match(/^allow (\d+)/)?.[1]).find(Boolean), part = samePart(rs), said = clean(last?.finding?.issue), k = check(m, p.id);
    out.title = n ? `Give ${code} ${n} more review rounds at ${at}, or stop it?` : `How should ${code} go on at ${at}?`;
    if (rs.length) out.lead.push(`The AI reviewer asked for changes ${rs.length === 1 ? "once" : `${num(rs.length)} times`} at this stage.${part ? ` The main objection was about the same part each time: ${part}.` : ""}`);
    if (last) out.lead.push(said ? `Last objection: “${said}”` : last.finding ? "The last objection is technical. It is below in full." : "The records hold no text of the last objection.");
    if (part === PART.rederivation && k?.n) out.lead.push(`The latest try confirmed ${num(k.ok)} of ${num(k.n)} numbers.${k.state === "unchecked" ? " The main number has not been checked." : ""}`);
    const f = last?.finding;
    if (f) out.folds.push({ key: "fix", title: text(f.fix) ? "The objection in full, and the fix the reviewer proposes" : "The objection in full", text: `${text(f.issue)}${text(f.fix) ? `\n\nProposed fix\n${text(f.fix)}` : ""}` });
    if (last?.handoff) out.folds.push({ key: "said", title: "The reviewer’s summary", text: last.handoff });
    set(/^allow /, `The work goes on at ${at}. ${roundCost(m, p, rs) || NO_PRICE}`);
    set(/^send back to analysis/i, `One analysis round with the review’s objections, then the later stages again. ${NO_PRICE}`);
    set(/^stop/, STOPS); whole();
  } else if (action.startsWith("carried_primary:") && p) {
    const k = check(m, p.id, action.slice(16)), none = k && k.state === "unchecked";
    out.title = none ? `The main number of ${code} was never checked. Go on without that?` : `The main number of ${code} did not pass its second calculation. Go on?`;
    out.lead.push(!k ? "The records do not say what the second calculation gave." : k.state !== "unchecked" ? `The analysis says ${k.value === null ? "nothing" : figureText(k.value)}, the second calculation ${figureText(k.second!)}.${k.state === "mixed" ? " An earlier second calculation gave another value." : ""}` : "The second calculation gave no value for it, so nothing was compared. The factory calls this “differs”.");
    set(/^carry/, "The project goes on. The report marks the number, and no claim may rest on it."); set(/^stop/, STOPS); whole();
  } else if (action.startsWith("infra_stop:")) {
    const seen = m.all("SELECT body FROM records WHERE project=? AND kind='interaction_point' AND json_valid(body) AND json_extract(body,'$.action')=? AND json_extract(body,'$.answer')='resume'", c.project, action).length;
    const wait = m.all("SELECT u.cost_usd FROM tasks t JOIN runs u ON u.task=t.id WHERE t.project=? AND t.type='trial' AND u.outcome='passed' AND u.cost_usd IS NOT NULL AND json_valid(t.input) AND json_extract(t.input,'$.design_id')=?", c.project, b.design_id || ""), left = p?.design?.id === b.design_id ? p?.design?.open || 0 : 0;
    const mean = wait.length ? wait.reduce((a, r) => a + r.cost_usd, 0) / wait.length : 0, runs = listed(m, c), rate = q.match(/in (\d+) trial runs \((\d+)%, stop above (\d+)%\)/);
    out.title = `Test runs of ${code} failed for technical reasons. Go on?`;
    out.lead.push(rate ? `${num(Number(b.infra_failures) || 0)} of ${rate[1]} runs in one group failed. The project pauses above ${rate[3]}%.` : `${plural(Number(b.infra_failures) || 0, "run")} in one group failed.`);
    out.lead.push(`${seen ? `You resumed it ${seen === 1 ? "once" : `${num(seen)} times`} before, and it failed again. ` : ""}The records do not say whether the cause is fixed.`);
    out.folds.push(...runs);
    set(/^resume/, `${left ? `The ${plural(left, "waiting run")} go on` : "The project goes on"}, without a check that the cause is gone. ${left && mean ? `About ${dollars(left * mean)}, guessed from ${plural(wait.length, "past run")}.` : NO_PRICE}`);
    set(/^stop/, `Cancels ${left ? `the ${plural(left, "waiting run")}` : "the waiting runs"} of this plan. Finished results stay.`); whole();
  } else if (action.startsWith("spend_stop:")) {
    out.title = `${code} has reached its spending limit. Raise it?`;
    const x = q.match(/has spent ([\d.]+) USD, at or over its ceiling of ([\d.]+) USD/); if (x) out.lead.push(`It has spent $${x[1]} of $${x[2]}.`);
    set(/^resume/, "The project goes on until it has spent the new ceiling. Then you are asked again."); set(/^stop/, "Cancels the waiting runs of this plan. Finished results stay."); whole();
  } else if (action === "lab_head_wait") {
    const plan: string[] = Array.isArray(b.planned_tasks) ? b.planned_tasks.filter((x: unknown) => typeof x === "string") : [];
    out.title = `The lab head of ${code} asks how to go on${at ? ` at ${at}` : ""}`; out.full = true; out.lead = [q];
    set(/^continue/, `${plan.length ? `Queues: ${plan.map(taskWord).join(", ")}.` : "The lab head plans the next step again and reads your note."} ${NO_PRICE}`);
    set(/^send back to design/i, `One change of the plan with your note, then analysis again. ${NO_PRICE}`);
    set(/^stop/, "Nothing more is planned. The project stays where it is, and nothing is deleted.");
    const go = opts.find((o) => o.startsWith("continue"));
    out.hint = go ? `The text can name more choices than the buttons. To pick one, write it in the note and press “${cap(go)}”.` : "";
  } else if (action.startsWith("idle:")) {   // lifecycle.py: the work of the stage is done, its gate is closed and nothing is queued
    const parts = (text(b.happened) || q).match(/^The gate is closed \(([^]*)\) and no task is queued\./)?.[1].split("; ") || [], known = [...new Set(parts.map((x) => lacks(x, p?.belt !== "s")).filter(Boolean))], more = parts.some((x) => !lacks(x, true));
    out.title = `${code} has run out of work${at ? ` at ${at}` : ""}. Plan more, or stop it?`;
    out.lead.push(`${known.length ? `To pass this stage it still needs ${known.join(" and ")}${more ? ", and more that is listed below" : ""}.` : "It has not passed this stage yet."} No task is planned to get there.`);
    set(/^queue a lab head round/, `The lab head looks at what is still needed and plans the next tasks. ${NO_PRICE}`); set(/^queue the work of this stage/, `The agents do the work of this stage again. ${NO_PRICE}`); set(/^stop/, STOPS); whole();
  } else if (action === "round_limit" && /\bround limit reached \(\d+ lab head rounds?\)/.test(raw)) {   // the research pack: the lab head has planned as many rounds as it may
    const used = raw.match(/\((\d+) lab head/)![1], plan: string[] = (Array.isArray(b.planned_tasks) ? b.planned_tasks : []).filter((x: unknown) => typeof x === "string"), more = opts.map((o) => o.match(/^allow (\d+)/)?.[1]).find(Boolean), steps = [...new Set(plan.map(taskWord))];
    out.title = `${code} has used all ${used} rounds of work. Allow more?`;
    out.lead.push(`${/owner allowed/.test(text(b.happened)) ? "You allowed the next round, but the limit is reached." : "The lab head wants to go on."}${steps.length ? ` The next round has ${plural(steps.length, "step")}: ${steps.join("; ")}.` : ""}`);
    set(/^allow/, `The next round runs now.${more ? ` After ${more} more rounds you are asked again.` : ""} ${NO_PRICE}`); set(/^stop the project/, STOPS); set(/^stop here/, "The next round does not run, and you are then asked whether to plan another one or to end the project. All records stay."); whole();
  } else if (action === "round_limit") {
    out.lead.push(q); set(/^allow/, `The work goes on. ${NO_PRICE}`); set(/^stop the project/, STOPS); set(/^stop here/, "Nothing more is queued. The project stays where it is."); out.full = true;
  } else if (/^Task \d+ \(/.test(q)) {
    const w = q.match(/^Task \d+ \((\w+)\) is (?:on )?(\w+): ([^]*)$/);
    out.title = `${code} is stuck: ${w ? taskWord(w[1]) : "a task"}`; out.lead.push(w ? broke({ reason: w[3], failure_class: "" }) : ""); whole();
  } else if (action === "stuck" && Array.isArray(b.failures) && b.failures.length) {   // stuck_point() of the software pack: the same checks fail after several repairs
    const n = b.failures.length, backs = p ? sentBack(m, p).get(p.at) || 0 : 0, tries = raw.match(/survived (\d+) fix rounds/)?.[1], evidence = list(b.evidence).map((e) => text(e?.note)).join("\n").split("\n"), what = n === 1 ? "The same failure is" : `The same ${num(n)} failures are`;
    out.title = `${code}: ${what[0].toLowerCase()}${what.slice(1)} still there. Who should fix ${n === 1 ? "it" : "them"}?`;
    out.lead.push(`${backs ? `${what} still there. Checks sent the work back ${backs === 1 ? "once" : `${num(backs)} times`}` : `${what} back ${tries ? `after ${plural(Number(tries), "repair")}` : "again and again"}`} at ${at}. Either the program is wrong, or a test is, or the design cannot meet ${n === 1 ? "it" : "them"}.`);
    out.facts = b.failures.slice(0, 5).map((f: unknown) => ({ what: req(text(f)), got: (evidence.find((l) => l.startsWith(`${text(f)}: `)) || "").slice(text(f).length + 2) }));
    set(/^one more fix round/, `The agent that builds the program gets this list and tries once more. ${NO_PRICE}`); set(/^reopen the tests stage/, `The work goes back to Tests, then through the later stages again. ${NO_PRICE}`);
    set(/^reopen the design stage/, `The work goes back to Design, then through the later stages again. ${NO_PRICE}`); set(/^stop the project/, STOPS); whole();
  } else {
    out.lead.push(q === raw ? "" : q); out.full = true;
    set(/^stop the project/, STOPS);
  }
  const proof = list(b.evidence).filter((e) => text(e?.note).trim());   // what the asker saw, in its own words
  if (proof.length) out.folds.push({ key: "seen", title: "What this question is based on", text: proof.map((e) => `${req(text(e.note).trim())}${text(e.locator) ? `\nFrom: ${text(e.locator).replace(/^ledger records [\w/]+ at \d+-(\w+) \(newest (\d+)\)$/, "the last $2 checks at $1")}` : ""}`).join("\n\n") });
  // a question that carries its own explanation (core/points.py in the factory) speaks for itself; an older one is explained from the rules above
  const own = b.effects && typeof b.effects === "object" ? b.effects : {}, happened = text(b.happened);
  if (happened && (action.startsWith("idle:") || out.title.endsWith("rounds of work. Allow more?"))) { if (text(b.blocks)) out.lead.push(`Waiting for your answer: ${text(b.blocks)}`); } else if (happened) { const rest = q.startsWith(happened) ? q.slice(happened.length).trim() : ""; out.title = rest || out.title; out.lead = [happened, text(b.blocks) && `Waiting for your answer: ${text(b.blocks)}`]; out.full = false; out.folds = out.folds.filter((x) => x.key !== "q"); }
  if (opts.includes("change direction")) out.hint = "“Change direction” needs a note that says the new direction.";   // refuse_answer() in factory/core/missions.py
  if (action.startsWith("handover:")) {   // finish_turn() in the same file. The page shows the result itself, so its place on the disk is of no use here
    out.lead = [happened.replace(/ Read its result: .*$/, ""), out.best ? "" : out.reason]; if (!out.best) out.reason = "";
  }
  for (const o of opts) out.effect[o] = (action.startsWith("spend_stop:") && /^resume/.test(o) ? "" : text(own[o])) || out.effect[o] || "";   // an older spending question still says "write it in the note": the field took its place
  // the same words about the price below each choice say nothing: once for all, with the cost of the last round where the records have it
  for (const o of opts) if (out.effect[o].includes(NO_PRICE)) { out.price = NO_PRICE; out.effect[o] = out.effect[o].replace(NO_PRICE, "").trim(); }
  if (out.price && p) { const v = lastRound(m, p); if (v !== null) out.price = `The last round cost ${dollars(v)}. Nobody has estimated the next one.`; }
  out.lead = out.lead.filter(Boolean);
  if (I.fromCard(b)) { const w = (s: string) => I.plainly(m, s); out.lead = out.lead.map(w); out.nothing = w(out.nothing); for (const o of opts) out.effect[o] = w(out.effect[o]); }
  return out;
}
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
