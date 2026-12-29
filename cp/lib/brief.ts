// What the card of one study says before the decision: what the study is about, where it stands, and the way it came.
// The plain words come from words.json. Without them the question on the study's own ledger card stands in, never cut.
import { dur, esc, longDay, plural, rounds } from "./html.ts";
import { STAGES, type Model, type Proj } from "./model.ts";
import { taskWord } from "./now.ts";
import type { Pace } from "./pace.ts";

export type Step = { name: string; back: number; at: "past" | "now" | "next" };
export type Brief = { title: string; ask: string; about: { h: string; t: string } | null; answer: string; stage: string; doing: string; steps: Step[]; moved: string };

const text = (v: unknown) => (typeof v === "string" ? v.trim() : "");

function asked(m: Model, p: Proj): string {   // the whole question; the ledger's title of a study is cut at 80 characters
  const r = m.one("SELECT json_extract(body,'$.question') AS q FROM records WHERE project=? AND kind='card' AND json_valid(body) ORDER BY id DESC LIMIT 1", p.id);
  return text(r?.q);
}
export function sentBack(m: Model, p: Proj): Map<number, number> {   // place of a stage in the list of the factory -> how often a reviewer or an automatic check sent the project back there, by the same rule as its own page (story.ts)
  const keys: string[] = m.views.overview?.stages?.[p.mode] || [], back = new Map<number, number>();
  if (p.belt === "e") { const main = new Set(m.all("SELECT json_extract(body,'$.id') AS id FROM records WHERE project=? AND kind='design' AND json_valid(body) AND json_extract(body,'$.pilot')=0", p.id).map((r) => r.id));
    for (const r of m.all("SELECT json_extract(body,'$.design_id') AS id, COUNT(*) AS n FROM records WHERE project=? AND kind='design_review' AND json_valid(body) AND json_extract(body,'$.verdict')='REVISE' GROUP BY 1", p.id)) { const i = main.has(r.id) ? 2 : 0; back.set(i, (back.get(i) || 0) + Number(r.n)); } }
  else for (const r of m.all("SELECT stage, COUNT(*) AS n FROM records WHERE project=? AND json_valid(body) AND (kind='check_return' OR kind='verdict' AND json_extract(body,'$.verdict')='REVISE' AND COALESCE(NULLIF(json_extract(body,'$.role'),''),'critic') IN ('critic','reviewer','adjudicator')) GROUP BY stage", p.id)) back.set(keys.indexOf(r.stage), Number(r.n));
  return back;
}
export function steps(m: Model, p: Proj): Step[] {
  const all = STAGES[p.belt], done = p.state === "done", back = sentBack(m, p);
  return all.map((s, i) => ({ name: s.name, back: back.get(i) || 0, at: i < (done ? p.passed ?? all.length : p.at) ? "past" : i === p.at && !done ? "now" : "next" }));
}
function moved(m: Model, p: Proj): string {   // an answer of the owner can send a study back to an earlier stage
  const keys: string[] = p.belt === "e" ? [] : m.views.overview?.stages?.[p.mode] || [], name = (k: unknown) => STAGES[p.belt][keys.indexOf(String(k))]?.name;
  const rs = m.all("SELECT created, json_extract(body,'$.frm') AS a, json_extract(body,'$.to') AS b FROM events WHERE project=? AND kind='advanced' AND json_valid(body) AND json_extract(body,'$.by') LIKE 'owner answer%' ORDER BY created", p.id).filter((r) => name(r.a) && name(r.b) && keys.indexOf(r.b) < keys.indexOf(r.a)), r = rs[rs.length - 1];
  return r ? `${rs.length === 1 ? "Your answer sent it back" : `Your answers sent it back ${rs.length} times, last`} from ${name(r.a)} to ${name(r.b)} on ${longDay(r.created)}.` : "";
}
function doing(m: Model, p: Proj, f: Pace | undefined, state: string, now: number): string {   // HTML
  const t = f?.since ? dur(now - f.since) : "", next = m.one("SELECT type FROM tasks WHERE project=? AND status IN ('queued','ready') ORDER BY id LIMIT 1", p.id)?.type, said = p.fresh && p.words.state;
  if (p.state === "done") return `<b>Finished${p.reported ? ` on ${longDay(p.reported)}` : ""}.</b>`;
  if (p.state === "you") return `<b>Waits for your answer${t ? ` for ${t}` : ""}.</b>`;
  if (p.state === "run") { const r = m.running().filter((x) => x.project === p.id); return `<b>Runs now: ${esc([...new Set(r.map((x) => taskWord(String(x.type))))].join(", ") || "a task")}</b>${t ? `, for ${t}` : ""}.${next ? ` Next in line: ${esc(taskWord(next))}.` : ""}`; }
  if (said || p.state === "stop" || String(p.status).startsWith("paused")) return state;
  if (!next) return `<b>Waits. No task is in line.</b>${p.count ? ` ${esc(p.count.replace("/", " of "))} runs done.` : ""}${p.last ? ` Last run ${longDay(p.last)}.` : " No run yet."}`;
  return `<b>Waits for its next task: ${esc(taskWord(next))}.</b>${p.last ? ` Last run ${longDay(p.last)}.` : " No run yet."}`;
}

export function brief(m: Model, p: Proj, f: Pace | undefined, state: string, now = Date.now() / 1000): Brief {
  const w = p.words, full = asked(m, p), first = Array.isArray(w.about) ? w.about[0] : null, about = text(first?.t) ? { h: text(first?.h), t: text(first?.t) } : null;
  const title = w.title || (full.startsWith(p.title.replace(/…$/, "").trim()) ? full : p.title), ask = text(w.ask) || (about ? "" : full), valid = p.belt === "e" ? p.fresh : !!w.report && w.report === m.reportSha(p.id);
  const all = STAGES[p.belt], since = p.belt === "e" ? 0 : Number(m.one("SELECT MAX(created) AS t FROM events WHERE project=? AND kind='advanced'", p.id)?.t || 0);
  return { title, ask: ask === title ? "" : ask, about, answer: p.state === "done" && valid ? text(w.answer) : "", steps: steps(m, p), moved: moved(m, p), doing: doing(m, p, f, state, now),
    stage: p.state === "done" ? (p.passed ?? all.length) < all.length ? "All runs are done, no export yet" : `All ${all.length} stages passed` : `${all[p.at].name}, stage ${p.at + 1} of ${all.length}${since && p.state !== "stop" ? `, since ${longDay(since)}` : ""}` };
}

// the way of a project: a line with a stop for each stage. What is behind is solid, what is ahead is dotted, and the large stop is where it stands
export function route(ss: Step[], tone: string, says: string /* HTML */): string {
  const at = ss.findIndex((s) => s.at === "now"), end = at < 0 ? ss.length - 1 : at, place = (i: number) => ((i + 0.5) / ss.length) * 100;
  return `<div class="route ${tone}"><p class="here" style="--x:${place(end).toFixed(1)}"><b>${esc(ss[end].name)}</b> ${says}</p><ol style="--n:${ss.length}">${ss.map((s, i) => `<li class="${s.at}"${s.at === "now" ? ' aria-current="step"' : ""} title="${esc(s.name)}${s.back ? `: sent back ${plural(s.back, "time")}` : ""}"><i></i><span class="vh">${esc(s.name)}, ${s.at === "past" ? "passed" : s.at === "now" ? "now" : "not yet"}</span>${s.back ? `<small>${rounds(s.back)}</small>` : ""}</li>`).join("")}</ol><p class="ends1" aria-hidden="true"><span>${esc(ss[0].name)}</span><span>${esc(ss[ss.length - 1].name)}</span></p></div>`;
}
// the stages as one line: full = passed, outlined = now, and a number where reviewers sent it back
export function line(ss: Step[]): string {
  const n = ss.reduce((a, s) => a + s.back, 0);
  return `<ol class="way">${ss.map((s) => `<li class="${s.at}"${s.at === "now" ? ' aria-current="step"' : ""} title="${esc(s.name)}${s.back ? `: sent back ${plural(s.back, "time")}` : ""}"><span class="vh">${esc(s.name)}, ${s.at === "past" ? "passed" : s.at === "now" ? "now" : "not yet"}${s.back ? `, sent back ${plural(s.back, "time")}` : ""}</span>${s.back ? `<b aria-hidden="true">${s.back}</b>` : ""}</li>`).join("")}</ol>
    <p class="mut s">${n ? `Sent back by AI reviewers: ${ss.filter((s) => s.back).map((s) => `<span class="nb">${esc(s.name)} ${rounds(s.back)}</span>`).join(", ")}` : "Never sent back by AI reviewers."}</p>`;
}
