// A study in full: what it is about, how it got here stage by stage, and what it stands on. Read from the ledger and from
// the study's own folder, read only. Agents wrote most of these texts, so each one is escaped here or by markdown().
import { existsSync, lstatSync, readdirSync, readFileSync, realpathSync } from "node:fs";
import { join, sep } from "node:path";
import { broke } from "./broke.ts";
import { CHECKED, check, figureText, samePart, type Round } from "./decide.ts";
import { type Cost, dur, esc, longDay, num, plural, rounds, stamp } from "./html.ts";
import { markdown } from "./markdown.ts";
import { short, STAGES, type Model, type Proj } from "./model.ts";
import { roleWord, spent } from "./now.ts";
import { PAUSED, sumCost } from "./stats.ts";
import { points } from "./study.ts";

type Rec = { id: number; kind: string; stage: string; run: string | null; created: number; writer: string; body: any };
const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };
const str = (v: unknown) => (typeof v === "string" ? v.trim() : ""), list = (v: unknown): any[] => (Array.isArray(v) ? v : []);
export const price = (c: Cost) => (c.n && c.unknown + c.open === c.n ? (c.unknown ? "cost not known" : "cost not known yet") : spent(c));
const DAY = 86400, isOwner = (w: unknown) => /^owner(?:$|[:, ])/i.test(String(w ?? ""));   // the rule of is_owner() in the factory
export const fold = (key: string, title: string, body: string) => `<details data-key="${esc(key)}"><summary>${esc(title)}</summary>${body}</details>`;
export const full = (t: string) => `<p class="pre s">${esc(t.length > 4000 ? `${t.slice(0, 4000)}\n[cut here, the run has all of it]` : t)}</p>`;

// one or two sentences of a longer text, without the marks of Markdown; whole sentences first, then a cut between words
const HARD = /`|\b\w+_\w+|\.(?:py|md|json|csv|ts|tsx)\b|\br\d{14}|\w+\/\w+\/|[{}<>=]|\b(?:REVISE|ACCEPT)\b/;
export function gist(s: unknown, max = 260): string {
  const t = str(s).replace(/^#+ .*$/gm, " ").replace(/\*\*/g, "").replace(/^\s*(?:[-*]|\d+\.)\s+/gm, "").replace(/\s*\(D-\d{3}\)|\s*\bD-\d{3}\b/g, "").replace(/\s+/g, " ").replace(/^[\s:,]+/, "").trim(), all = t.split(/(?<=[.!?])\s+(?=[A-Z“"(])/);
  const good = (x: string) => x.length > 24 && x.length <= max && !HARD.test(x), alone = all.slice(0, 8).findIndex((x, k) => good(x) && (!k || !/^(?:So|It|This|That|These|Those|They|Also|Only|But|And|Then|Both)\b/.test(x)));   // a sentence that leans on the one before says little alone
  const i = alone >= 0 ? alone : all.findIndex(good);
  if (i < 0 || i > 7) return short(t.replace(/`/g, ""), max);
  const next = all[i + 1];
  return next && !HARD.test(next) && all[i].length + next.length < max ? `${all[i]} ${next}` : all[i];
}

// why a project was ended, as somebody wrote it down: in one or two sentences, and whole
export function endOf(m: Model, id: string): { t: number; why: string; full: string } | null {
  const e = m.one("SELECT body, created FROM events WHERE project=? AND kind='project_stopped' ORDER BY id DESC LIMIT 1", id), why = e && parse(e.body).reason; return e ? { t: Number(e.created), why: gist(why), full: str(why) } : null;
}

// ---------- what it is about ----------
const plainText = (t: string) => t.replace(/[*_`#>|]/g, "").replace(/\s+/g, " ").trim();
// said: a text that stands on the same page, the report. What it says already is left out here. row: over the full width, below the report
export function about(m: Model, p: Proj, see: (id: string) => string, said = "", row = false): string {
  const w = p.words, known = plainText(said), fresh = (xs: NonNullable<typeof w.about>) => xs.filter((x) => !(x.t && !x.l?.length && !x.see?.length && known.includes(plainText(x.t)))), list1 = (xs: any[]) => (xs.length ? points({ points: xs }, see, "h3") : "");
  const has = !!w.about?.length, old1 = !has && !!w.points?.length && (p.fresh || p.state === "done"), own = has ? list1(fresh(w.about!)) : "", old = old1 ? list1(fresh(w.points!)) : "";
  const card = parse(m.one("SELECT body FROM records WHERE project=? AND kind='card' ORDER BY id DESC LIMIT 1", p.id)?.body), ch = m.one("SELECT body FROM records WHERE project=? AND kind='charter' ORDER BY id DESC LIMIT 1", p.id), charter = str(parse(ch?.body).text);
  const rows = ([["The question", card.question], ["What it is", card.summary], ["What is new", card.novelty], ["The data", card.data], ["How much it can show", card.power], ["What it helps", card.unblocks], ["Why this lab", card.charter_fit], ["Planned work", card.cost],
    ["Goals", card.goals], ["Not a goal", card.non_goals], ["Rules", card.constraints]] as [string, unknown][]).map(([h, v]) => ({ h, ...(Array.isArray(v) ? { l: v.filter((x) => typeof x === "string") } : { t: str(v) }) })).filter((x: any) => x.t || x.l?.length);
  const words = list1(rows), purpose = charter ? fold("charter", "The purpose of its lab, in full", `<div class="md s">${markdown(charter.slice(0, 20000))}</div>`) : "";
  const lab = words ? (has || old1 ? fold("card", "The same in the lab’s own words", words + purpose) : `<p class="mut">In the lab’s own words.</p>${words}${purpose}`) : purpose;
  return `<section class="${row ? "band" : "abt"}" id="about"><h2${row ? "" : ' class="vh"'}>What it is about</h2><div>${own || old}${lab || (own || old ? "" : `<p class="mut">Nothing was written down about it.</p>`)}</div></section>`;
}

// ---------- progress ----------
export type Entry = { t: number; mark: "back" | "ok" | "owner" | "fault" | "gap" | "note"; head: string; text?: string; full?: string; run?: string };
export type Visit = { name: string; stage: string; from: number; to: number; open: boolean; runs: any[]; entries: Entry[]; notes: Rec[]; same: string };

function stages(m: Model, p: Proj, runs: any[]): Visit[] {
  const at = (key: string) => { const i = (m.views.overview?.stages?.[p.mode] || []).indexOf(key), n = STAGES[p.belt]; return n[i < 0 ? Number.parseInt(key) : i]?.name || (key ? key.replace(/^\d+-/, "").replace(/-/g, " ") : "Before the first stage"); };
  const out: Visit[] = [], open = (stage: string, from: number) => out.push({ name: at(stage), stage, from, to: 0, open: true, runs: [], entries: [], notes: [], same: "" });
  const born = Number(m.one("SELECT created FROM projects WHERE id=?", p.id)?.created || 0);
  for (const e of m.all("SELECT kind, body, created FROM events WHERE project=? AND kind IN ('advanced','reopened') ORDER BY id", p.id)) {
    const b = parse(e.body), last = out[out.length - 1];
    if (!last) open(str(b.frm) || str(b.to), born || e.created);
    const was = out[out.length - 1]; was.to = e.created; was.open = false;
    const k = (s: string) => Number.parseInt(s), back = k(str(b.to)) < k(str(b.frm)), who = isOwner(b.by) || b.owner === true ? "by your answer" : /^adjudicator/.test(str(b.by)) ? "by the review" : "";
    was.entries.push(back ? { t: e.created, mark: "back", head: `Went back to ${at(str(b.to))}${who ? `, ${who}` : ""}`, text: b.owner_note ? gist(b.owner_note) : "", full: str(b.owner_note), run: str(b.by).match(/r\d{14}-[0-9a-f]{6}/)?.[0] || str(b.run) } : { t: e.created, mark: "ok", head: str(b.to) === "reported" ? (p.belt === "d" ? "Finished, the brief is ready" : "Finished, the report is out") : `Accepted, on to ${at(str(b.to))}` });
    if (/^\d/.test(str(b.to))) open(str(b.to), e.created);
  }
  if (!out.length) open(p.stage, Math.min(born || Infinity, runs[0]?.started ?? Infinity) === Infinity ? 0 : Math.min(born || Infinity, runs[0]?.started ?? Infinity));
  return out;
}
// An experiment has no stages in the ledger: each version of its plan goes through a review and its runs, first as a small test, then as the main study.
// Here they become the five places of STAGES.e. The key of such a part is its number in that list.
function designs(m: Model, p: Proj): { vs: Visit[]; small: Map<string, boolean> } {
  const small = new Map<string, boolean>(), by = new Map<string, Visit>(), first = m.one("SELECT created FROM projects WHERE id=?", p.id)?.created || 0;
  const plans = m.all("SELECT body, created FROM records WHERE project=? AND kind='design' ORDER BY id", p.id).map((r) => ({ b: parse(r.body), t: Number(r.created) })).filter((x) => str(x.b.id));
  for (const { b, t } of plans) {
    const again = small.has(str(b.id)); small.set(str(b.id), b.pilot !== false); const k = b.pilot !== false ? "0" : "2", v = by.get(k) || { name: STAGES.e[Number(k)].name, stage: k, from: t || first, to: 0, open: false, runs: [], entries: [], notes: [], same: "" };
    v.entries.push({ t, mark: "note", head: `${again ? "Plan changed" : "Plan written"}, ${plural(Number(b.trials) || 0, "test run")}` }); by.set(k, v);
  }
  return { vs: [...by.values()], small };
}

function entry(m: Model, r: Rec, p: Proj): Entry | null {   // what a record says that somebody who follows the study wants to know
  const b = r.body, e = (mark: Entry["mark"], head: string, text = "", more = ""): Entry => ({ t: r.created, mark, head, text, full: more, run: r.run || "" });
  const objection = (fs: any[], who: string, body: string): Entry => { const f = fs.find((x) => /critical|blocker/.test(str(x?.severity))) || fs.find((x) => str(x?.severity) === "major") || fs[0];
    return e("back", `${who} asked for changes`, f ? gist(f.issue) : gist(body), fs.length ? fs.map((x, i) => `${i + 1}. ${str(x?.severity)}: ${str(x?.issue)}${str(x?.fix) ? `\n   Proposed fix: ${str(x.fix)}` : ""}`).join("\n\n") : body); };
  if (r.kind === "verdict" || r.kind === "design_review") {
    if (b.role && !["critic", "reviewer", "adjudicator"].includes(b.role)) return null;
    const fs = list(b.findings).length ? list(b.findings) : list(b.upheld);
    if (b.verdict === "REVISE") return objection(fs, "The AI reviewer", str(b.body_md));
    return b.verdict === "ACCEPT" ? e("ok", "The AI reviewer accepted it", fs.length ? `${plural(fs.length, "smaller remark")}. The first: ${gist(fs[0]?.issue, 200)}` : "", fs.map((x) => str(x?.issue)).join("\n\n")) : b.verdict ? e("fault", "The AI reviewer rejected it", gist(b.body_md), str(b.body_md)) : null;
  }
  if (r.kind === "check_return") {
    // a focus check runs only a part of the tests, so its total is not the one of the project
    const said = list(b.problems).map((x) => (b.check === "focus_check" ? String(x).replace(/^(\d+) of \d+ test cases fail$/, (_, n) => (n === "1" ? "One test still fails" : `${n} tests still fail`)) : String(x)));
    const all = said.join("\n\n"), fails = [...new Set([...all.matchAll(/^FAILED \S+?::(?:test_)?(\w+)/gm)].map((x) => x[1].replace(/_/g, " ")))];   // pytest names each failed test on its own line
    return e("back", "An automatic check sent it back", fails.length ? `${plural(fails.length, "test")} failed, for example: ${short(fails[0], 140)}.` : gist(said[0]), all);
  }
  if (r.kind === "green_check" || r.kind === "red_check") return typeof b.cases !== "number" && !Array.isArray(b.cases) ? null : r.kind === "red_check" ? null : e(b.all_pass ? "ok" : "fault", `Tests: ${num(Number(b.cases) - Number(b.failed || 0))} of ${num(Number(b.cases))} passed`);
  if (r.kind === "export") return e("note", `Results exported as a data set${Number(b.n_trials) ? `, ${plural(Number(b.n_trials), "test run")}` : ""}`);
  if (r.kind === "novelty") { const x = list(b.results).find((q) => q?.card === p.code) || list(b.results)[0]; return x ? e("note", `Is it new? ${str(x.verdict).replace(/^./, (c: string) => c.toUpperCase())}`, gist(x.gap), str(x.gap)) : null; }
  if (r.kind === "dataset") return e("note", `Data loaded: ${str(b.id) || str(b.key)}`, [str(b.version) && `version ${b.version}`, str(b.licence) && `licence ${b.licence}`].filter(Boolean).join(", "));
  if (r.kind === "split") return Number(b.units) ? e("note", `${num(Number(b.units))} ${people(b.unit_column, Number(b.units))} in the data${b.id ? ` ${str(b.id)}` : ""}`) : null;
  if (r.kind === "plan") return e("note", "Analysis plan written");
  if (r.kind === "result") { const n = Object.keys(b.numbers || {}).length; return n ? e("note", `The analysis gave ${plural(n, "number")}`) : null; }
  if (r.kind === "rederivation") { const c = list(b.comparison), ok = c.filter((x) => x?.match === true).length; return c.length ? e(ok === c.length ? "ok" : "fault", `Second calculation: ${num(ok)} of ${num(c.length)} numbers matched`) : null; }
  if (r.kind === "test_suite" || r.kind === "requirements" || r.kind === "design" && p.belt === "s") return e("note", { test_suite: "Tests written", requirements: "Requirements written", design: "Design written" }[r.kind as "design"]!, gist(b.handoff), str(b.handoff));
  return null;
}
const people = (unit: unknown, n: number) => (/^(?:participant|subject|person|sub|user)(?:_?id)?$/i.test(str(unit)) ? (n === 1 ? "person" : "people") : `units (${str(unit) || "unnamed"})`);

export function visits(m: Model, p: Proj): Visit[] {
  const runs = m.all(`SELECT u.id, u.role, u.started, u.ended, u.outcome, u.reason, u.failure_class, u.cost_usd, ${PAUSED} AS paused, t.stage, t.type, t.input FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started`, p.id), exp = p.belt === "e";
  const recs: Rec[] = m.all("SELECT id, kind, stage, run, created, writer, body FROM records WHERE project=? AND kind!='trial' AND kind!='hip_judgement' ORDER BY id", p.id).map((r) => ({ ...r, body: parse(r.body) }));
  const plan = exp ? designs(m, p) : null, vs = plan ? plan.vs : stages(m, p, runs);
  if (!vs.length) return vs;
  const place = (typ: string, design: string, t: number): string => {   // the place of a run or a record of an experiment
    const main = plan!.small.get(design) === false, k = typ === "export" ? "4" : typ === "trial" ? (main ? "3" : "1") : main ? "2" : "0";
    if (!vs.some((v) => v.stage === k)) { vs.push({ name: STAGES.e[Number(k)].name, stage: k, from: t, to: 0, open: false, runs: [], entries: [], notes: [], same: "" }); vs.sort((a, b) => Number(a.stage) - Number(b.stage)); }
    return k; };
  const home = (stage: string, t: number): Visit => (exp ? vs.find((v) => v.stage === stage) : undefined) || [...vs].reverse().find((v) => (exp || v.stage === stage) && v.from <= t + 2) || [...vs].reverse().find((v) => v.from <= t + 2) || vs[0];
  for (const r of runs) home(exp ? place(String(r.type), str(parse(r.input).design_id), r.started) : r.stage, r.started).runs.push(r);
  for (const r of recs) {
    if (exp && r.kind === "design") continue;
    const v = home(exp ? (str(r.body.design_id) ? place(r.kind === "export" ? "export" : "", str(r.body.design_id), r.created) : "") : r.stage, r.created);
    if (r.kind === "handoff" && str(r.body.text)) { if (r.body.role !== "access") v.notes.push(r); continue; }
    const e = entry(m, r, p); if (e) v.entries.push(e);
  }
  // the owner's decisions: an answer stands with its question and the time it waited; plain operations are counted
  const ask = new Map(recs.filter((r) => r.kind === "interaction_point").map((r) => [Number(r.body.decision) || -r.id, r])), ops = new Map<Visit, any[]>();
  for (const d of m.all("SELECT * FROM decisions WHERE project=? ORDER BY id", p.id)) {
    if (!isOwner(d.writer) || !d.created) continue;
    const v = home("", d.created), q = (d.record && recs.find((r) => r.id === d.record && r.kind !== "interview" && r.kind !== "expert_card")) || ask.get(d.id), said = str(d.verbatim), note = str(q?.body.note), ans = str(q?.body.answer) || said;
    if (!q && /^task \d+ \S+ -> /.test(said)) { ops.set(v, [...(ops.get(v) || []), d]); continue; }
    v.entries.push({ t: d.created, mark: "owner", head: q ? `You answered: ${short(ans, 120)}` : `You decided: ${short(said.replace(/^project \S+ /, ""), 160)}`,
      text: q ? `${(gist(note, 220) || gist(q.body.question, 220)).replace(/([^.?!…])$/, "$1.")}${d.created - q.created > 3600 ? ` It had waited ${dur(d.created - q.created)}.` : ""}` : "", full: q ? `Question\n${str(q.body.question)}\n\nAnswer\n${ans}${note ? `\n\nNote\n${note}` : ""}` : said, run: q?.run || "" });
  }
  for (const [v, ds] of ops) v.entries.push({ t: ds[ds.length - 1].created, mark: "owner", head: `${plural(ds.length, "task was", "tasks were")} cancelled or queued again for you`, text: gist(str(ds[ds.length - 1].verbatim).replace(/^.*?-> \w+: /, "")), full: ds.map((d) => str(d.verbatim)).join("\n") });
  const from = (r: Rec) => ({ run: r.run || "", created: r.created, finding: list(r.body.findings).find((x) => str(x?.severity) === "major") || list(r.body.findings)[0] || null, findings: [], handoff: "" }) as Round;
  for (const v of vs) {
    if (exp) { v.to = Math.max(v.from, ...v.runs.map((r) => r.ended || r.started)); v.open = Number(v.stage) === p.at && p.state !== "done" && p.state !== "stop"; const ok = v.runs.filter((r) => r.type === "trial" && r.outcome === "passed"); if (ok.length) v.entries.push({ t: ok[ok.length - 1].ended || ok[ok.length - 1].started, mark: "note", head: `${plural(ok.length, "test run")} finished` }); }
    if (v.open && ["done", "stop"].includes(p.state)) { v.open = false; v.to = Math.max(v.from, p.last, Number(m.one("SELECT MAX(created) AS t FROM events WHERE project=? AND kind='project_stopped'", p.id)?.t || 0)); }
    const bad = v.runs.filter((r) => r.paused || r.outcome === "failed"), why = new Map<string, number>();
    for (const r of bad) why.set(broke(r), (why.get(broke(r)) || 0) + 1);
    if (bad.length) v.entries.push({ t: bad[bad.length - 1].started, mark: "fault", head: `${plural(bad.length, "run")} failed or paused, ${price(sumCost(bad))}`, text: [...why].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([w, n]) => `${n}×: ${w}`).join(" "), run: bad[bad.length - 1].id });
    v.same = samePart(recs.filter((r) => r.kind === "verdict" && r.body.verdict === "REVISE" && home(r.stage, r.created) === v).map(from));
  }
  const now = Date.now() / 1000, ends = runs.map((r) => r.ended || (r.outcome ? r.started : now));
  let last = 0;
  runs.forEach((r, i) => { if (i && r.started - last > DAY) home("", last).entries.push({ t: r.started, mark: "gap", head: `Nothing ran for ${dur(r.started - last)}` }); last = Math.max(last, ends[i]); });
  if (last && now - last > DAY && !["done", "stop"].includes(p.state)) vs[vs.length - 1].entries.push({ t: now, mark: "gap", head: `Nothing has run for ${dur(now - last)}` });
  const end = p.state === "stop" && endOf(m, p.id);
  if (end) vs[vs.length - 1].entries.push({ t: end.t, mark: "fault", head: "The project was ended", text: end.why, full: end.full });
  for (const v of vs) v.entries.sort((a, b) => b.t - a.t);
  return vs;
}

const ROLE: Record<string, string> = { primed: "the reviewer who knows the project", unprimed: "the reviewer who sees only the report", reviewer_primed: "the reviewer who knows the project", reviewer_unprimed: "the reviewer who sees only the report", convergence: "the second calculation", critic: "the reviewer", adjudicator: "the agent who decides over the reviews", lab_head: "the lead of the lab" };
export const who = (r: unknown) => ROLE[str(r)] || `the ${roleWord(r).replace(/^[A-Z](?![A-Z])/, (c) => c.toLowerCase()) || "agent"}`, cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

// what the newest brief of the discovery team says: its recommendation and the sentence that carries it
export function brief1(m: Model, id: string): { choice: string; claim: string } {
  const b = parse(m.one("SELECT body FROM records WHERE project=? AND kind='brief' AND writer='runner' ORDER BY id DESC LIMIT 1", id)?.body); return { choice: cap(str(b.recommendation)), claim: str(b.main_claim) };
}

// ---------- files of the study ----------
const TEXT = /^[A-Za-z0-9_][A-Za-z0-9_. -]{0,120}\.(?:md|txt|py|json|sdoc)$/, DIR = /^[A-Za-z0-9_][A-Za-z0-9_.-]{0,80}$/, MAX = 1_000_000;   // no tables: they can hold data of people
export type Doc = { path: string; size: number };
export function docs(m: Model, id: string): Doc[] {   // plain files only, no hidden name, no link out of the folder
  const root = join(m.cfg.state, "projects", id), out: Doc[] = [];
  const walk = (dir: string, rel: string, depth: number) => {
    let names: string[] = []; try { names = readdirSync(dir).sort(); } catch { return; }
    for (const n of names) {
      if (out.length >= 300) return;
      const s = lstatSync(join(dir, n), { throwIfNoEntry: false });
      if (s?.isDirectory() && DIR.test(n) && n !== "node_modules" && depth < 6) walk(join(dir, n), `${rel}${n}/`, depth + 1);
      else if (s?.isFile() && TEXT.test(n) && s.size <= MAX) out.push({ path: rel + n, size: s.size });
    }
  };
  if (DIR.test(id) && existsSync(root) && lstatSync(root).isDirectory()) walk(root, "", 0);
  return out;
}
export function doc(m: Model, id: string, rel: string): string | null {   // only what the list above offers
  if (!docs(m, id).some((d) => d.path === rel)) return null;
  const root = join(m.cfg.state, "projects", id), f = join(root, rel);
  try { return realpathSync(f).startsWith(realpathSync(root) + sep) ? readFileSync(f, "utf8") : null; } catch { return null; }
}
export const docBody = (rel: string, src: string) => (rel.endsWith(".md") ? `<div class="md">${markdown(src)}</div>` : `<pre class="whole">${esc(src)}</pre>`);
const FOLDER: Record<string, string> = { cards: "The question card", analysis: "Plan and scripts", report: "Report", notes: "Notes", reviews: "Reviews", data: "About the data", designs: "Test plans", docs: "Documents" };
const kb = (n: number) => (n < 1000 ? `${n} B` : n < 1e6 ? `${Math.round(n / 1000)} KB` : n < 1e9 ? `${Math.round(n / 1e6)} MB` : `${(n / 1e9).toFixed(1)} GB`);

// ---------- context ----------
function dataTable(m: Model, p: Proj): string {
  const by = new Map<string, any>(), split = new Map<string, any>();
  for (const r of m.all("SELECT kind, body FROM records WHERE project=? AND kind IN ('dataset','split','access') ORDER BY id", p.id)) {
    const b = parse(r.body);
    if (r.kind === "dataset" && b.key) by.set(b.key, b); else if (r.kind === "split" && b.key) split.set(b.key, b);
    else if (r.kind === "access") for (const g of list(b.grants)) if (g?.key && !by.has(g.key)) { const o = parse(m.one("SELECT body FROM records WHERE kind='dataset' AND json_valid(body) AND json_extract(body,'$.key')=? ORDER BY id DESC LIMIT 1", g.key)?.body); by.set(g.key, { id: g.id, ...o, key: g.key }); }
  }
  if (!by.size) return "";
  return `<h3>Data used</h3><div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr><th>Name</th><th>Units</th><th>Licence</th><th>Size</th><th>Loaded</th></tr></thead><tbody>${[...by.values()].map((b) => { const s = split.get(b.key), files = list(b.files), size = files.reduce((a, f) => a + (Number(f?.size) || 0), 0), url = str(b.landing);
    return `<tr><td>${/^https:\/\/[^\s"'<>]+$/.test(url) ? `<a href="${esc(url)}" rel="noreferrer noopener" target="_blank">${esc(b.id || b.key)}</a>` : esc(b.id || b.key)}${b.version ? ` <span class="mut">version ${esc(b.version)}</span>` : ""}</td><td>${s?.units ? `${num(Number(s.units))} ${esc(people(s.unit_column, Number(s.units)))}` : "not recorded"}</td><td>${esc(b.licence || "not recorded")}</td><td>${files.length ? `${plural(files.length, "file")}, ${size ? kb(size) : "size not recorded"}` : "not recorded"}</td><td>${esc(str(b.fetched).slice(0, 10) || "not recorded")}</td></tr>`; }).join("")}</tbody></table></div>`;
}
function planText(m: Model, p: Proj): string {
  const b = parse(m.one("SELECT body FROM records WHERE project=? AND kind='plan' AND writer='runner' ORDER BY id DESC LIMIT 1", p.id)?.body), hs = list(b.hypotheses);
  if (!hs.length) return "";
  const row = (h: string, t: unknown) => { const s = typeof t === "string" ? t : list(t).map((x) => (typeof x === "string" ? x : str(x?.test) || JSON.stringify(x))).join("\n\n"); return s ? `<li><b>${h}</b> ${esc(gist(s))}</li>` : ""; };
  return `<h3>The plan in short</h3><p class="mut">In the lab’s own words.</p><ul class="plain">${hs.slice(0, 6).map((h) => `<li><b>${esc(h?.id)}</b> ${esc(gist(h?.text, 320))}</li>`).join("")}${row("Compared with chance by", b.null_model)}${row("What would refute it:", b.falsification)}</ul>${
    fold("plan-full", "The plan in full", full([...hs.map((h) => `${h?.id}: ${str(h?.text)}`), str(b.null_model), typeof b.falsification === "string" ? b.falsification : JSON.stringify(b.falsification ?? "", null, 1), list(b.robustness).map(String).join("\n")].filter(Boolean).join("\n\n")))}`;
}
function packages(m: Model, p: Proj): string {   // software: its work packages, the tests of each, and what was sent back
  const wps = list(parse(m.one("SELECT body FROM records WHERE project=? AND kind='design' ORDER BY id DESC LIMIT 1", p.id)?.body).work_packages), g = m.one("SELECT body, created FROM records WHERE project=? AND kind='green_check' ORDER BY id DESC LIMIT 1", p.id), t = parse(g?.body), done = new Map<string, any>();
  for (const r of m.all("SELECT body FROM records WHERE project=? AND kind='implementation' ORDER BY id", p.id)) { const b = parse(r.body); done.set(str(b.wp), b); }
  const back = m.all("SELECT stage, COUNT(*) AS n FROM records WHERE project=? AND kind='check_return' GROUP BY stage ORDER BY stage", p.id), stage = (s: string) => STAGES.s[Number.parseInt(s)]?.name || s;
  if (!wps.length) return "";
  return `<h3>Work packages</h3>${g ? `<p class="mut">Tests as of the last full check on ${longDay(g.created)}: ${num(Number(t.cases) - Number(t.failed || 0))} of ${num(Number(t.cases))} passed.</p>` : ""}<div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr><th>Package</th><th>What</th><th>State</th><th>Tests</th><th>Needs</th></tr></thead><tbody>${wps.map((w) => { const b = done.get(str(w?.id)), x = t.wp_matrix?.[w?.id];
    return `<tr><td>${esc(w?.id)}</td><td>${esc(w?.title)}</td><td>${!b ? "Not built" : x && !x.ok ? `<b>Built, a test fails</b>` : x ? "Built, its tests pass" : b.done ? "Built" : "Built in part"}</td><td>${x ? `${num(Number(x.passed))} of ${num(Number(x.tests))}` : "none"}</td><td>${esc(list(w?.depends).join(", "))}</td></tr>`; }).join("")}</tbody></table></div>${back.length ? `<p>Sent back by automatic checks: ${back.map((r) => `${esc(stage(r.stage))} ${rounds(Number(r.n))}`).join(", ")}</p>` : ""}`;
}
function testPlan(m: Model, p: Proj): string {
  const d = p.design && DIR.test(p.design.id) ? doc(m, p.id, `designs/${p.design.id}/design.json`) : null, b = parse(d); if (!d) return "";
  const cells = list(b.cells).map((c) => str(c?.id)).filter(Boolean), c = b.primary_contrast && typeof b.primary_contrast === "object" ? Object.values(b.primary_contrast).map(String).join(" ") : str(b.primary_contrast);
  return `<h3>The current plan in short</h3><ul class="plain"><li><b>Runs</b> ${plural(p.design!.trials, "test run")}, ${num(p.design!.done)} done.</li>${cells.length ? `<li><b>Settings compared</b> ${esc(cells.join(", "))}</li>` : ""}${c ? `<li><b>Main comparison</b> ${esc(gist(c, 320))}</li>` : ""}${b.stop?.spend_usd ? `<li><b>Spending limit</b> $${esc(b.stop.spend_usd)}</li>` : ""}${b.licence ? `<li><b>Licence of the tasks</b> ${esc(b.licence)}</li>` : ""}</ul>`;
}
// which studies its card names, and whose cards name it. Only codes of studies that exist count.
export function related(all: { m: Model; projects: Proj[] }[], p: Proj): { helps: string[]; names: string[]; named: string[] } {
  const code = new Map(all.flatMap((v) => v.projects).map((q) => [q.code, q.id])), text = (b: any, skip = "") => Object.entries(b).filter(([k, x]) => k !== "id" && k !== skip && typeof x === "string").map(([, x]) => x).join(" ");
  const ids = (t: string, self: string) => [...new Set([...t.matchAll(/\b[A-Z]{1,2}\d{1,3}\b/g)].map((x) => code.get(x[0])).filter((x): x is string => !!x && x !== self))];
  const card = (m: Model, id: string) => parse(m.one("SELECT body FROM records WHERE project=? AND kind='card' ORDER BY id DESC LIMIT 1", id)?.body), v = all.find((x) => x.projects.some((q) => q.id === p.id))!, own = card(v.m, p.id);
  const helps = ids(str(own.unblocks), p.id), names = ids(text(own, "unblocks"), p.id).filter((x) => !helps.includes(x));
  return { helps, names, named: all.flatMap((x) => x.projects.filter((q) => q.id !== p.id && ids(text(card(x.m, q.id)), q.id).includes(p.id)).map((q) => q.id)).filter((x) => !helps.includes(x) && !names.includes(x)) };
}
// the foot of the page: the main number, related projects, files and records. mid: what stands between it and the part above (the costs)
export function context(m: Model, p: Proj, all: { m: Model; projects: Proj[] }[], see: (id: string) => string, mid = "", records = ""): string {
  const r = related(all, p), files = docs(m, p.id), groups = new Map<string, Doc[]>(), rel = (h: string, ids: string[]) => (ids.length ? `<li><span class="mut">${h}</span><br>${ids.map(see).join("<br>")}</li>` : "");
  for (const f of files) { const k = f.path.includes("/") ? f.path.split("/")[0] : ""; groups.set(k, [...(groups.get(k) || []), f]); }
  const links = rel("It should help", r.helps) + rel("Its card names", r.names) + rel("Named in the cards of", r.named), href = (f: Doc) => `/project/${esc(p.id)}/file/${f.path.split("/").map(encodeURIComponent).join("/")}`, last = (f: Doc) => esc(f.path.replace(/^[^/]+\//, ""));
  const file = (f: Doc) => `<li><a href="${href(f)}">${last(f)}</a> <span class="mut">${kb(f.size)}</span></li>`, sets = [...groups].filter(([k]) => k || p.belt === "d");   // the files of a discovery job lie beside each other, without folders
  const set = ([k, fs]: [string, Doc[]]) => { const name = FOLDER[k] || k; return !k ? fs.map(file).join("") : fs.length === 1 ? `<li><a href="${href(fs[0])}">${esc(name)}</a> <span class="mut">${last(fs[0])}, ${kb(fs[0].size)}</span></li>` : `<li>${fold(`files-${k}`, `${name}, ${plural(fs.length, "file")}`, `<ul class="plain">${fs.map(file).join("")}</ul>`)}</li>`; };
  const body = p.belt === "s" ? packages(m, p) : p.belt === "e" ? testPlan(m, p) : dataTable(m, p) + planText(m, p), main = p.state === "done" ? "" : mainNumber(m, p);
  return `${body ? `<section class="band" id="context"><h2>What it stands on</h2><div>${body}</div></section>` : ""}${mid}<section class="foot4${main ? "" : " three"}"${body ? "" : ' id="context"'}>${main}<div><h2>Related projects</h2>${links ? `<ul class="plain">${links}</ul>` : `<p class="mut">None named</p>`}</div><div><h2>Files</h2>${sets.length ? `<ul class="plain">${sets.map(set).join("")}</ul>` : `<p class="mut">None yet</p>`}</div>${records ? `<div><h2>Records</h2>${records}</div>` : ""}</section>`;
}
function mainNumber(m: Model, p: Proj): string {   // what the project has to show so far. A finished one says it beside its answer
  const big = (v: string, name: string, more: string) => `<div><h2>Main number</h2>${v ? `<p class="bign">${v}</p>` : ""}<p>${name}</p>${more ? `<p class="mut">${more}</p>` : ""}</div>`;
  const none = (more: string) => big("", p.state === "stop" ? "None" : "None yet", p.state === "stop" ? "The project ended before it had one." : more);
  if (p.belt === "s") { const g = m.one("SELECT created, json_extract(body,'$.cases') AS n, json_extract(body,'$.failed') AS bad FROM records WHERE project=? AND kind IN ('green_check','verify_check','release_check') AND json_valid(body) AND json_extract(body,'$.cases')>0 ORDER BY id DESC LIMIT 1", p.id); return g ? big(`${num(Number(g.n) - Number(g.bad || 0))} of ${num(Number(g.n))}`, "tests pass", `In the last full check, ${longDay(g.created)}.`) : none("It comes with the first full check of the tests."); }
  if (p.belt === "e") return p.count ? big(esc(p.count.replace("/", " of ")), "test runs done", "") : none("It comes with the test runs.");
  if (p.belt === "d") return big("", "None", "The recommendation comes with the brief.");
  const k = check(m, p.id); return k ? big(k.value === null ? "No value" : figureText(k.value), esc(k.name.replace(/_/g, " ")), `${CHECKED[k.state]}.${k.n ? ` In the latest check, ${num(k.ok)} of ${num(k.n)} numbers matched.` : ""}`) : none("It comes with the analysis.");
}
