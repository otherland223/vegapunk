// @relation(SF-INT-002, SF-INT-014, scope=file)
// The talks between a person who knows the subject and the AI interviewer (factory/core/interviews.py), as the owner sees them: the request
// with its three choices, the state of a talk, and the confirmed cards with their use. Everything is read from the ledger. The talk itself
// lies in a private store that this page never opens. Agents and experts wrote these texts, so each one goes through esc().
// A private link is made by a command, stands once in the answer to the click (static/app.js) and never in a page.
import { esc, longDay, num, plural } from "./html.ts";
import { beltOf, STAGES, type Model } from "./model.ts";
import { ago } from "./now.ts";

export type Topic = { id: string; question: string; decides: string; done_when: string; assumption: string; options: string[]; looked: { where: string; found: string }[] };
export type Talk = { record: number; project: string; stage: string; created: number; status: string; field: string; why: string; cost_if_wrong: string; topics: Topic[]; hold_stage: string | null; asked_by: string;
  who: string | null; role: string | null; minutes: number | null; language: string | null; sources: string[]; link_until: number | null; linked: boolean; approved?: number; begun?: number; confirmed?: number; closed?: number; closed_because: string | null; invited?: { ok: boolean | null; at: number; reminder: boolean }; end_note?: string; cards?: string[] };
export type Use = { stage: string; status: string; where: string; why: string; decision: number | null };
export type Said = { record: number; id: string; interview: number; created: number; topic: string; type: string; strength: string; statement: string; reason: string; holds_for: string; not_for: string; otherwise_when: string; basis: string; quotes: string[]; referral: string;
  role: string; expert: boolean; use: Use[]; withdrawn?: string; replaced?: string };

const parse = (s: unknown): any => { try { const v = JSON.parse(String(s ?? "null")); return v && typeof v === "object" ? v : {}; } catch { return {}; } };
const list = (v: unknown): any[] => (Array.isArray(v) ? v : []), str = (v: unknown) => (typeof v === "string" ? v.trim() : "");
export const OPEN = ["requested", "approved", "running"], GO_ON = "go on with the assumption";
export const isTalk = (body: any): boolean => String(body?.action || "").startsWith("interview:");
export const fromCard = (body: any): boolean => String(body?.action || "").startsWith("card_departure:");

function talk(r: any): Talk {   // the hash of the link stays here: a page only learns whether there is one
  const { link_sha, ...b } = parse(r.body);
  return { ...b, record: Number(r.id), project: String(r.project), stage: String(r.stage || ""), created: Number(r.created), status: str(b.status), field: str(b.field), why: str(b.why), cost_if_wrong: str(b.cost_if_wrong), linked: !!link_sha && Number(b.link_until) > Date.now() / 1000, sources: list(b.sources).map(String),
    topics: list(b.topics).map((t) => ({ id: str(t?.id), question: str(t?.question), decides: str(t?.decides), done_when: str(t?.done_when), assumption: str(t?.assumption), options: list(t?.options).map(String), looked: list(t?.looked).map((x) => ({ where: str(x?.where), found: str(x?.found) })) })) };
}
export const talks = (m: Model, project: string): Talk[] => m.all("SELECT id, project, stage, created, body FROM records WHERE project=? AND kind='interview' ORDER BY id DESC", project).map(talk);
export function talkOf(m: Model, body: any): Talk | null {
  const r = isTalk(body) ? m.one("SELECT id, project, stage, created, body FROM records WHERE id=? AND kind='interview'", Number(body.interview) || 0) : null; return r ? talk(r) : null;
}
// The program itself invites and tries again when the mail could not be sent. After a day nobody does that any more, and it is the owner's again
const sending = (t: Talk): boolean => t.status === "approved" && t.invited?.ok === false && Date.now() / 1000 - Number(t.invited.at) < 86400;
// It waits for the owner: to be decided, to be done by himself, or because the person has no link that works
export const yours = (t: Talk | null): boolean => !!t && (t.status === "requested" || (["approved", "running"].includes(t.status) && (t.who === "owner" || !t.linked) && !sending(t)));
export const under = (m: Model, project: string): Talk | undefined => talks(m, project).find((t) => OPEN.includes(t.status) && !yours(t));

export function said(m: Model, project: string): Said[] {   // the same reading as cards() in the core: all cards, each with its newest use at each stage
  const gone = new Map(m.all("SELECT body FROM records WHERE project=? AND kind='expert_card_withdrawn' ORDER BY id", project).map((r) => { const b = parse(r.body); return [Number(b.record), str(b.why)]; }));
  const by = new Map(m.all("SELECT e.dst, r.body FROM edges e JOIN records r ON r.id=e.src WHERE e.kind='supersedes' AND r.kind='expert_card' AND r.project=?", project).map((r) => [Number(r.dst), str(parse(r.body).id)]));
  const use = new Map<string, Map<string, Use>>();
  for (const r of m.all("SELECT body FROM records WHERE project=? AND kind='card_use' ORDER BY id", project)) { const b = parse(r.body), k = str(b.card); if (!use.has(k)) use.set(k, new Map()); use.get(k)!.set(str(b.stage), { stage: str(b.stage), status: str(b.status), where: str(b.where), why: str(b.why), decision: b.decision || null }); }
  return m.all("SELECT id, created, body FROM records WHERE project=? AND kind='expert_card' ORDER BY id", project).map((r) => { const b = parse(r.body), id = Number(r.id);
    return { ...b, record: id, created: Number(r.created), quotes: list(b.quotes).map(String), use: [...(use.get(str(b.id))?.values() || [])], ...(gone.has(id) ? { withdrawn: gone.get(id) } : {}), ...(by.has(id) ? { replaced: by.get(id) } : {}) }; });
}

// ---------- words ----------
export function stageOf(m: Model, key: unknown): string {   // "1-design" is Design
  const all = Object.values(m.views.overview?.stages || {}) as string[][], i = Math.max(-1, ...all.map((s) => s.indexOf(String(key)))), own = ["software", "research"].includes(String(m.views.overview?.pack || "research"));
  return (own && STAGES[beltOf(m)][i]?.name) || String(key || "").replace(/^\d+-/, "").replace(/[-_]/g, " ").replace(/^./, (c) => c.toUpperCase());
}
// the core names a stage by its key and calls its end a gate: the page says both in words
export const plainly = (m: Model, s: string): string => s.replace(/\b([Tt])he gate of (\d+-[a-z_-]+)/g, (_, t, k) => `${t}he end of ${stageOf(m, k)}`).replace(/\bat (\d+-[a-z_-]+)/g, (_, k) => `at ${stageOf(m, k)}`);
const LANG: Record<string, string> = { en: "English", de: "German" }, FIRM: Record<string, string> = { must: "Must be followed", should: "Advice", note: "Note" };
const TYPE: Record<string, string> = { decision: "Decision", warning: "Warning", open: "Open point", objection: "Objection", idea: "Idea" }, FROM: Record<string, string> = { experience: "own experience", practice: "common practice", opinion: "opinion", document: "from a document" };
const role = (t: Talk) => (t.who === "owner" ? "you" : t.role || "the expert"), cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1), dot = (s: string) => (!s || /[.?!…]$/.test(s) ? s : `${s}.`);
export function title(t: Talk): string {
  return t.status === "requested" ? `Wants to talk to an expert: ${t.field}` : t.who === "owner" ? `Your interview about ${t.field} is ${t.status === "running" ? "not finished" : "ready"}` : `The link for the interview about ${t.field} has ended`;
}
export function lead(t: Talk): string[] {
  if (t.status === "requested") return [dot(t.why), t.cost_if_wrong ? `If the answer is wrong: ${dot(t.cost_if_wrong)}` : ""].filter(Boolean);
  return [t.who === "owner" ? "You said that you answer the questions yourself. Everything you said so far is saved." : `${cap(role(t))} cannot get in any more, but nothing that was said is lost. A new link goes on where it stopped.`];
}
export const effects = (t: Talk): Record<string, string> => ({ [GO_ON]: `The interview is closed. The work keeps what it assumes${t.hold_stage ? ", and nothing waits any more" : ""}.` });

// ---------- the request ----------
export const facts = (m: Model, t: Talk) => [{ k: "Questions", v: num(t.topics.length), s: "" }, { k: "What waits", v: t.hold_stage ? `The end of ${stageOf(m, t.hold_stage)}` : "Nothing", s: "" }, { k: "What goes on", v: t.hold_stage ? "All other work" : "All work", s: "" }];
const known = (t: Topic) => t.looked.map((x) => `<li><b>${esc(x.where)}</b> ${esc(x.found)}</li>`).join("");
export function topics(t: Talk, page: boolean): string {
  const more = (x: Topic) => `${x.decides ? `<span>It decides: ${esc(x.decides)}</span>` : ""}${x.options.length ? `<span>The team sees: ${esc(x.options.join(", or "))}</span>` : ""}`;
  return page ? `<ul class="seen rows2 topics">${t.topics.map((x) => `<li><div><b>${esc(x.question)}</b>${more(x)}</div><div>${x.assumption ? `<p><b>Assumed until then:</b> ${esc(x.assumption)}</p>` : ""}${x.looked.length ? `<p><b>What the team already knows</b></p><ul>${known(x)}</ul>` : ""}</div></li>`).join("")}</ul>`
    : `<ul class="seen topics">${t.topics.map((x) => `<li><b>${esc(x.question)}</b>${x.assumption ? `<span>Assumed until then: ${esc(x.assumption)}</span>` : ""}</li>`).join("")}</ul>`;
}
// what the owner sets for the talk. The person is named by what they do: no name is needed
export function settings(t: Talk, key: string): string {
  const k = (n: string) => `data-key="${esc(key)}-${n}" data-set="${n}"`;
  return `<div class="set1"><label>Who is it? No name is needed<input class="fld" ${k("role")} maxlength="80" autocomplete="off" value="${esc(`Expert for ${t.field}`.slice(0, 80))}"></label><label>Minutes<input class="fld" type="number" min="5" max="240" step="5" ${k("minutes")} value="25"></label><label>Language<select ${k("language")}><option value="en">English</option><option value="de">German</option></select></label>${
    t.sources.length ? `<label>The person may read<select ${k("files")}><option value="named">${t.sources.length === 1 ? "The file" : `The ${num(t.sources.length)} files`} below</option><option value="none">No file</option></select></label>` : ""}</div>${t.sources.length ? `<p class="mut">The team would show: ${t.sources.map((s) => `<code>${esc(s)}</code>`).join(", ")}</p>` : ""}`;
}
export const rest = (t: Talk, key: string): string => { const done = t.topics.filter((x) => x.done_when), seen = t.topics.filter((x) => x.looked.length); return [["known", "What the team already knows", seen.map((x) => `<p>${esc(x.question)}</p><ul class="plain">${known(x)}</ul>`).join("")], ["done", "When a question counts as answered", done.length ? `<ul class="plain">${done.map((x) => `<li><b>${esc(x.question)}</b> ${esc(x.done_when)}</li>`).join("")}</ul>` : ""]].filter((x) => x[2]).map(([k, h, b]) => `<details data-key="${esc(key)}-${k}"><summary>${h}</summary>${b}</details>`).join(""); };
// what a private link is for: the words of the window that shows it once
export const about = (t: Talk, serve: string): string => ` data-field="${esc(t.field)}" data-role="${esc(t.who === "expert" ? t.role : "")}" data-minutes="${esc(t.minutes || "")}" data-serve="${esc(serve)}"`;

// ---------- the state of each talk, on the page of its project ----------
const when = (t: number | undefined) => (t ? ` ${ago(t)} ago` : "");
export function state(t: Talk, active: boolean): string {   // HTML
  const at = t.minutes ? `, ${num(t.minutes)} minutes, ${esc(LANG[t.language || ""] || t.language || "")}` : "", who = esc(cap(role(t)));
  if (t.status === "requested") return `<b>Asked</b>${when(t.created)}.${active ? " It waits for your decision." : ""}`;
  if (t.status === "approved") return t.who === "owner" ? `<b>Ready for you</b>${at}. You have not started.` : sending(t) ? `<b>Being invited:</b> ${who}${at}. The mail could not be sent yet. The program tries again.`
    : `<b>Invited${t.invited ? " by the team" : ""}</b>${when(t.approved)}: ${who}${at}. ${t.invited?.reminder ? "They got a reminder. " : ""}${t.linked ? `The link is valid until ${longDay(t.link_until!)}. Nobody has started yet.` : "The link has ended."}`;
  if (t.status === "running") return `<b>Running</b>, begun${when(t.begun)}: ${who}${at}.${t.linked || t.who === "owner" ? "" : " The link has ended."}`;
  if (t.status === "confirmed") return `<b>Finished</b> on ${longDay(t.confirmed || t.created)}: ${who}, ${plural(t.cards?.length || 0, "card")} confirmed.`;
  return `<b>Closed</b> on ${longDay(t.closed || t.created)}${t.closed_because === GO_ON ? ". The work goes on with what it assumes." : t.closed_because ? `: ${esc(dot(t.closed_because))}` : "."}${t.end_note ? ` The note with it, which the team does not get: “${esc(t.end_note)}”` : ""}`;   // the team never gets the note
}
export function row(t: Talk, active: boolean, fac: string, serve: string): string {
  const key = `talk-${t.record}`, b = (action: string, label: string, more = "") => `<button data-action="${action}" data-record="${t.record}"${about(t, serve)}${more}${fac}>${label}</button>`, on = active && ["approved", "running"].includes(t.status);
  return `<article class="talk1 tbox" data-key="${key}"><h3>${esc(cap(t.field))}</h3><p>${state(t, active)}</p>${on ? `<div class="opts">${b("look", "Look on")}${b("link", t.linked ? "Make a new link" : "Make a link", t.linked ? ` data-confirm="Make a new link? The one that is out now ends at once."` : "")}${b("end", "End the interview", ` data-why="End the interview? What was said brings no cards, and the work goes on with what it assumes. You can add a note for yourself. The team does not get it."`)}</div>
    <div class="opts"><input class="note" data-key="${key}-ask" maxlength="1000" aria-label="Your question for the interview about ${esc(t.field)}" placeholder="A question of your own. The person sees that it is from you">${b("ask", "Ask it")}</div>` : ""}
    <details data-key="${key}-q"><summary>${plural(t.topics.length, "question")}</summary><ul class="plain">${t.topics.map((x) => `<li>${esc(x.question)}</li>`).join("")}</ul></details></article>`;
}

// ---------- the cards ----------
function used(m: Model, c: Said, u: Use): string {
  const at = esc(stageOf(m, u.stage));
  if (u.status === "follows") return `<p><b>Followed in ${at}</b>${u.where ? `: ${esc(u.where)}` : ""}</p>`;
  if (u.status === "departs") return `<p><b>Not followed in ${at}</b>${u.why ? `: ${esc(u.why)}` : ""}${u.decision ? ` <span class="mut">You accepted that.</span>` : c.strength === "must" && !c.withdrawn && !c.replaced ? " It waits for your decision." : ""}</p>`;
  return `<p><b>Does not apply to ${at}</b>${u.why ? `: ${esc(u.why)}` : ""}</p>`;
}
function card(m: Model, c: Said, active: boolean, fac: string): string {
  const key = `said-${c.record}`, over = c.withdrawn !== undefined || !!c.replaced, more = ([["Because", c.reason], ["Holds for", c.holds_for], ["Not for", c.not_for], ["Decide otherwise when", c.otherwise_when], ["Ask", c.referral]] as [string, string][]).filter(([, x]) => str(x));
  return `<tr id="card-${esc(c.id)}"><td>${esc(c.id)}</td><td>${c.type === "open" ? "Open point" : FIRM[c.strength] || esc(c.strength)}</td><td><b>${esc(c.statement)}</b><small>${c.type === "open" ? "" : `${TYPE[c.type] || esc(c.type)}. `}${esc(cap(c.expert ? c.role : "you"))}${c.expert ? "" : ", no expert was asked"}${c.basis ? `, ${esc(FROM[c.basis] || c.basis)}` : ""}, ${longDay(c.created)}.</small>${
    more.length || c.quotes.length ? `<details data-key="${key}-all"><summary>Reason, limits and own words</summary>${more.map(([h, x]) => `<p><b>${h}:</b> ${esc(x)}</p>`).join("")}${c.quotes.length ? `<p><b>${c.expert ? "The words of the expert" : "Your words"}:</b> ${c.quotes.map((q) => `“${esc(q)}”`).join(" ")}</p>` : ""}</details>` : ""}${
    over ? "" : `<details class="tbox" data-key="${key}-off"><summary>Withdraw this card</summary><p>The team must stop using it. What was already built with it stays.</p><div class="opts"><input class="note" data-key="${key}-why" maxlength="1000" aria-label="Why you withdraw ${esc(c.id)}" placeholder="Why? It goes into the record"><button data-action="withdraw" data-record="${c.record}"${fac}>Withdraw it</button></div></details>`}</td><td>${
    c.replaced ? `<p><b>Replaced by ${esc(c.replaced)}</b></p>` : c.withdrawn !== undefined ? `<p><b>Withdrawn</b>${c.withdrawn ? `: ${esc(c.withdrawn)}` : ""}</p>` : ""}${c.use.map((u) => used(m, c, u)).join("") || (over ? "" : `<p class="mut">Not used yet</p>`)}</td></tr>`;
}
const table = (rows: string[]) => `<table class="rnds cards1"><thead><tr><th>Card</th><th>How firm</th><th>What was said</th><th>What the team did with it</th></tr></thead><tbody>${rows.join("")}</tbody></table>`;
// both parts together. "" for a project without a talk
export function section(m: Model, project: string, active: boolean, fac: string, serve: string): string {
  const ts = talks(m, project); if (!ts.length) return "";
  const cs = said(m, project), hold = cs.filter((c) => c.withdrawn === undefined && !c.replaced), gone = cs.filter((c) => !hold.includes(c));
  const byTalk = hold.length ? table(hold.map((c) => card(m, c, active, fac))) : "";
  return `<section class="band" id="interviews" data-of="${esc(project)}"><h2>Interviews</h2><div>${ts.map((t) => row(t, active, fac, serve)).join("")}${cs.length ? `<h3>Confirmed cards</h3>${byTalk || `<p class="mut">No card holds any more.</p>`}${gone.length ? `<details data-key="cards-gone"><summary>${plural(gone.length, "card holds", "cards hold")} no more</summary>${table(gone.map((c) => card(m, c, active, fac)))}</details>` : ""}` : ""}</div></section>`;
}
