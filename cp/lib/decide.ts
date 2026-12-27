// What stands behind a question for the owner: which kind it is, what caused it, what each answer does and costs.
// Everything comes from the ledger or from the rules in the factory's own code (named beside each rule). What neither says is said
// to be unknown. All values here are plain text; pages.ts escapes them.
import { dollars, num, plural } from "./html.ts";
import { stageWord, type Card, type Model, type Proj } from "./model.ts";
import { broke } from "./broke.ts";
import { taskWord } from "./now.ts";

export type Kind = "fault" | "decision" | "signature";
export type Fold = { key: string; title: string; text?: string; runs?: { id: string; t: number; why: string; exact: string }[] };
export type Case = { title: string; lead: string[]; full: boolean; effect: Record<string, string>; hint: string; folds: Fold[] };

const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };
const text = (v: unknown) => (typeof v === "string" ? v : "");

export function kindOf(c: Card): Kind {
  const a = String(c.point?.body?.action || "");
  if (c.design || c.point?.kind === "checkpoint") return "signature";
  return a.startsWith("spend_stop:") ? "decision" : a.startsWith("infra_stop:") || c.point?.kind === "conflict" || c.point?.body?.type === "conflict" ? "fault" : "decision";
}
const RANK: Record<Kind, number> = { fault: 0, decision: 1, signature: 2 };
export const byUrgency = (a: { kind: Kind; since: number }, b: { kind: Kind; since: number }) => Number(b.kind === "fault") - Number(a.kind === "fault") || (a.since || Infinity) - (b.since || Infinity) || 0;

// on the home page the newest question comes first: it is the one that has just stopped work
export const newest = <T extends { since: number }>(xs: T[]): T[] => [...xs].sort((a, b) => b.since - a.since);

// one card for each study: the first question is asked, the others of the same study wait folded behind it
export type Group = { main: Card; also: Card[]; kind: Kind; since: number };
export function group(m: Model, cards: Card[]): Group[] {
  const by = new Map<string, Card[]>();
  for (const c of cards) by.set(c.project, [...(by.get(c.project) || []), c]);
  return [...by.values()].map((cs) => {
    const [main, ...also] = [...cs].sort((a, b) => RANK[kindOf(a)] - RANK[kindOf(b)] || Number(!!b.words) - Number(!!a.words) || b.created - a.created);
    const ts = cs.map((c) => since(m, c)).filter(Boolean);
    return { main, also, kind: kindOf(main), since: ts.length ? Math.min(...ts) : 0 };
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

// ---------- reviews that asked for changes, since the study came to this stage or was last accepted there ----------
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

// ---------- the case ----------
const STOPS = "Ends the study without a result. All records stay.";
const NO_PRICE = "Nobody has estimated what this costs.";
function listed(m: Model, c: Card): Fold[] {
  const b = c.point.body, rs = m.all("SELECT u.id, u.started, u.reason, u.failure_class FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type='trial' AND json_valid(t.input) AND json_extract(t.input,'$.design_id')=? AND json_extract(t.input,'$.cell_id')=? AND u.outcome='failed' AND u.failure_class='infra' ORDER BY u.started DESC LIMIT 20", c.project, b.design_id || "", b.cell || "");
  return rs.length ? [{ key: "runs", title: "", runs: rs.map((r) => ({ id: r.id, t: r.started, why: broke(r), exact: text(r.reason) })) }] : [];
}

export function explain(m: Model, p: Proj | undefined, c: Card): Case {
  const pt = c.point, b = pt.body || {}, action = String(b.action || ""), code = p?.code || c.project, q = String(pt.question || ""), opts: string[] = pt.options || [];
  const raw = String(pt.short || "").replace(String(p?.view?.title || "\u0000"), "").replace(/^[\s:]+/, "") || q, at = p ? stageWord(p.belt, p.at) : "";
  const out: Case = { title: raw, lead: [], full: false, effect: {}, hint: "", folds: [] }, set = (re: RegExp, s: string) => { for (const o of opts) if (re.test(o)) out.effect[o] = s; };
  const whole = () => { if (q) out.folds.push({ key: "q", title: "The question as the factory wrote it", text: q }); };
  if (action.startsWith("revise_limit:") && p) {
    const rs = rounds(m, p), last = rs[rs.length - 1], n = opts.map((o) => o.match(/^allow (\d+)/)?.[1]).find(Boolean), part = samePart(rs), said = clean(last?.finding?.issue), k = check(m, p.id);
    out.title = n ? `Give ${code} ${n} more review rounds at ${at}, or stop it?` : `How should ${code} go on at ${at}?`;
    if (rs.length) out.lead.push(`The AI reviewer asked for changes ${rs.length === 1 ? "once" : `${num(rs.length)} times`} at this stage.${part ? ` The main objection was about the same part each time: ${part}.` : ""}`);
    if (last) out.lead.push(said ? `Last objection: “${said}”` : last.finding ? "The last objection is technical. It is below in full." : "The ledger holds no text of the last objection.");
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
    out.lead.push(!k ? "The ledger does not say what the second calculation gave." : k.state !== "unchecked" ? `The analysis says ${k.value === null ? "nothing" : figureText(k.value)}, the second calculation ${figureText(k.second!)}.${k.state === "mixed" ? " An earlier second calculation gave another value." : ""}` : "The second calculation gave no value for it, so nothing was compared. The factory calls this “differs”.");
    set(/^carry/, "The study goes on. The report marks the number, and no claim may rest on it."); set(/^stop/, STOPS); whole();
  } else if (action.startsWith("infra_stop:")) {
    const seen = m.all("SELECT body FROM records WHERE project=? AND kind='interaction_point' AND json_valid(body) AND json_extract(body,'$.action')=? AND json_extract(body,'$.answer')='resume'", c.project, action).length;
    const wait = m.all("SELECT u.cost_usd FROM tasks t JOIN runs u ON u.task=t.id WHERE t.project=? AND t.type='trial' AND u.outcome='passed' AND u.cost_usd IS NOT NULL AND json_valid(t.input) AND json_extract(t.input,'$.design_id')=?", c.project, b.design_id || ""), left = p?.design?.id === b.design_id ? p?.design?.open || 0 : 0;
    const mean = wait.length ? wait.reduce((a, r) => a + r.cost_usd, 0) / wait.length : 0, runs = listed(m, c), rate = q.match(/in (\d+) trial runs \((\d+)%, stop above (\d+)%\)/);
    out.title = `Test runs of ${code} failed for technical reasons. Go on?`;
    out.lead.push(rate ? `${num(Number(b.infra_failures) || 0)} of ${rate[1]} runs in one group failed. The study pauses above ${rate[3]}%.` : `${plural(Number(b.infra_failures) || 0, "run")} in one group failed.`);
    out.lead.push(`${seen ? `You resumed it ${seen === 1 ? "once" : `${num(seen)} times`} before, and it failed again. ` : ""}The ledger does not say whether the cause is fixed.`);
    out.folds.push(...runs);
    set(/^resume/, `${left ? `The ${plural(left, "waiting run")} go on` : "The study goes on"}, without a check that the cause is gone. ${left && mean ? `About ${dollars(left * mean)}, guessed from ${plural(wait.length, "past run")}.` : NO_PRICE}`);
    set(/^stop/, `Cancels ${left ? `the ${plural(left, "waiting run")}` : "the waiting runs"} of this plan. Finished results stay.`); whole();
  } else if (action.startsWith("spend_stop:")) {
    out.title = `${code} has reached its spending limit. Raise it?`;
    const x = q.match(/has spent ([\d.]+) USD, at or over its ceiling of ([\d.]+) USD/); if (x) out.lead.push(`It has spent $${x[1]} of $${x[2]}.`);
    out.hint = "To go on, write the new limit in the note, for example: ceiling 30";
    set(/^resume/, "The study goes on up to the new limit. It needs that limit in the note."); set(/^stop/, "Cancels the waiting runs of this plan. Finished results stay."); whole();
  } else if (action === "lab_head_wait") {
    const plan: string[] = Array.isArray(b.planned_tasks) ? b.planned_tasks.filter((x: unknown) => typeof x === "string") : [];
    out.title = `The lab head of ${code} asks how to go on${at ? ` at ${at}` : ""}`; out.full = true; out.lead = [q];
    set(/^continue/, `${plan.length ? `Queues: ${plan.map(taskWord).join(", ")}.` : "The lab head plans the next step again and reads your note."} ${NO_PRICE}`);
    set(/^send back to design/i, `One change of the plan with your note, then analysis again. ${NO_PRICE}`);
    set(/^stop/, "Nothing more is planned. The study stays where it is, and nothing is deleted.");
    const go = opts.find((o) => o.startsWith("continue"));
    out.hint = go ? `The text can name more choices than the buttons. To pick one, write it in the note and press “${cap(go)}”.` : "";
  } else if (action === "round_limit") {
    out.lead.push(q); set(/^allow/, `The work goes on. ${NO_PRICE}`); set(/^stop the project/, STOPS); set(/^stop here/, "Nothing more is queued. The study stays where it is."); out.full = true;
  } else if (/^Task \d+ \(/.test(q)) {
    const w = q.match(/^Task \d+ \((\w+)\) is (?:on )?(\w+): ([^]*)$/);
    out.title = `${code} is stuck: ${w ? taskWord(w[1]) : "a task"}`; out.lead.push(w ? broke({ reason: w[3], failure_class: "" }) : ""); whole();
  } else {
    out.lead.push(q === raw ? "" : q); out.full = true;
    set(/^stop the project/, STOPS);
  }
  for (const o of opts) out.effect[o] ??= "";
  const same = opts.find((o) => o === b.recommendation) ? "" : opts.find((o) => o === pt.default && /^stop/.test(o));
  if (same && action) out.effect[same] = `${out.effect[same]} This is the factory’s fixed default for every question of this kind, not a judgement of this case.`.trim();
  out.lead = out.lead.filter(Boolean);
  return out;
}
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
