// The way of one project: the name plate of its lab, one room for each stage, and the rounds of a stage as rows. What happened comes from
// visits() in story.ts, the stages and the roles from planOf() in lab.ts. Nothing is counted here that the ledger does not hold.
// A room is a link (?stage=), so it works without a script. static/way.js opens the rounds in place and draws the line to the card.
import { ASKS } from "../views/kit.ts";
import { check, rounds as asked, type Fact1 } from "./decide.ts";
import { dollars, dur, esc, longDay, num, plural, rounds, stamp } from "./html.ts";
import type { Plan } from "./lab.ts";
import type { Kind, Model, Proj } from "./model.ts";
import { ago, roleWord, spent } from "./now.ts";
import { lastTests } from "./rows.ts";
import { sumCost } from "./stats.ts";
import { cap, fold, full, gist, price, visits, who, type Entry, type Visit } from "./story.ts";

export type RoomState = "done" | "wait" | "work" | "rest" | "ended" | "again" | "out" | "later";
export type Room = { name: string; state: RoomState; v: Visit | null; back: number; time: number; role: string };
const SENT = /asked for changes$|^An automatic check sent it back$/, OK = / accepted it$/, NO = / rejected it$/, ON = /^(?:Accepted, on to |Finished, )/, ALONE = /^Went back|^The project was ended/;
const isBack = (e: Entry) => SENT.test(e.head);

export function roomsOf(m: Model, p: Proj, plan: Plan, now = Date.now() / 1000): Room[] {
  const got = new Map<number, Visit[]>(), last = plan.stops.length - 1, at = plan.place(p);
  for (const v of visits(m, p)) { const k = plan.stops.findIndex((s) => p.belt !== "e" && s.id === v.stage), n = k >= 0 ? k : Number.parseInt(v.stage), i = Math.max(0, Math.min(last, Number.isFinite(n) ? n : 0)); got.set(i, [...(got.get(i) || []), v]); }
  return plan.stops.map((s, i) => {
    const vs = got.get(i) || [], runs = vs.flatMap((v) => v.runs), time = vs.reduce((a, v) => a + (v.from && (v.to || v.open) ? (v.open ? now : v.to) - v.from : 0), 0), end = vs[vs.length - 1];
    // a stage that the project came back to is one room: its rounds of all times stand in one list
    const v: Visit | null = !end ? null : vs.length === 1 ? end : { ...end, from: vs[0].from, runs, entries: vs.flatMap((x) => x.entries).sort((a, b) => b.t - a.t), notes: vs.flatMap((x) => x.notes).sort((a, b) => a.created - b.created), same: vs.map((x) => x.same).filter(Boolean).pop() || "" };
    const past = i < (p.state === "done" ? p.passed ?? plan.stops.length : at), here = i === at && p.state !== "done";
    const state: RoomState = here ? ({ you: "wait", run: "work", stop: "ended", pause: "rest", done: "done" } as const)[p.state] : past ? (v ? "done" : "out") : v ? "again" : "later";
    return { name: s.name, state, v, time, back: v ? v.entries.filter(isBack).length : 0, role: (s.work.find((w) => w.kind === "agent") || s.reviews.find((w) => w.kind === "agent"))?.name.replace(/^.*$/, roleWord) || (s.work.length || s.checks.length ? "A program" : "") };
  });
}

// ---------- the rounds of a stage ----------
type Line = { n: number; t: number; head: string; text: string; said: string[]; folds: [string, string][]; runs: Map<string, string>; cls: string };
const NAMES: [RegExp, string][] = [[/^The AI reviewer/, "Review"], [/^Second calculation/, "Second calculation"], [/^The analysis gave/, "Analysis"], [/^Analysis plan|^Plan (?:written|changed)/, "Plan"], [/automatic check|^Tests: /, "Check"], [/failed or paused/, "Failed run"], [/^You /, "The question"], [/^Data |in the data/, "Data"], [/ written$/, "The work"], [/^Is it new/, "Search"]];
const dot = (s: string) => (!s || /[.?!…]$/.test(s) ? s : `${s}.`);
export function lines(v: Visit, open: boolean): Line[] {   // oldest first. A round ends with the word of a reviewer or of a check
  const out: Line[] = [], judged = v.entries.some((e) => isBack(e) || OK.test(e.head) || NO.test(e.head)); let box: Entry[] = [], n = 0;
  const line = (e: Entry, head: string, text: string, cls = ""): Line => ({ n: 0, t: e.t, head, text, said: [], folds: [], runs: new Map(), cls });
  const add = (l: Line, e: Entry, main: boolean) => {
    if (!main) l.said.push([dot(e.head), dot(e.text || "")].filter(Boolean).join(" "));
    const count = (e.full?.match(/^\d+\. \w+: /gm) || []).length, bare = (e.full || "").replace(/^\d+\. \w+: /, "").trim();
    if (bare && bare !== e.text?.trim() && !(e.full || "").startsWith(`${dot(e.text || "")}\n`) ) l.folds.push([count > 1 ? plural(count, "remark") : main ? "Read all of it" : `${e.head}, in full`, e.full!]);
    if (e.run && !l.runs.has(e.run)) l.runs.set(e.run, NAMES.find(([re]) => re.test(e.head))?.[1] || "The run");
  };
  const close = (e: Entry, l: Line) => { for (const x of box) add(l, x, false); add(l, e, true); box = []; out.push(l); return l; };
  for (const e of [...v.entries].reverse()) {
    const prev = out[out.length - 1];
    if (e.mark === "gap" || e.mark === "owner" || ALONE.test(e.head)) { const l = line(e, e.head, e.text || "", e.mark === "gap" ? "quiet" : "own"); add(l, e, true); out.push(l); }
    else if (isBack(e) || OK.test(e.head) || NO.test(e.head)) close(e, { ...line(e, isBack(e) ? (/^An auto/.test(e.head) ? "An automatic check sent it back" : /^The AI reviewer/.test(e.head) ? "Asked for changes" : e.head) : OK.test(e.head) ? "Accepted" : "Rejected", e.text || ""), n: ++n });
    else if (ON.test(e.head)) {
      const next = e.head.replace(/^Accepted, on/, "On").replace(/^Finished, t/, "T"), took = [...out].reverse().find((l) => l.n);
      if (took?.head === "Accepted" && took === prev) { for (const x of box) add(took, x, false); box = []; took.text = [took.text, next].filter(Boolean).map(dot).join(" "); }
      else close(e, { ...line(e, "Done", next), n: judged ? ++n : 0 });
    } else box.push(e);
  }
  if (box.length) { const e = box[box.length - 1], rest = box.slice(0, -1), l = { ...line(e, e.head, e.text || ""), n: judged && open ? ++n : 0 }; box = rest; close(e, l); }
  return out;
}
const SHOWN = 10;
function table(ls: Line[], key: string, soft: boolean): string {
  const row = (l: Line, i: number) => `<tr class="${l.cls}"><td>${l.n || ""}</td><td>${l.cls === "quiet" ? "" : stamp(l.t)}</td><td><b>${esc(dot(l.head))}</b>${l.text ? ` ${esc(l.text)}` : ""}${l.said.length ? `<small>${esc(l.said.join(" "))}</small>` : ""}${l.folds.map(([t, x], k) => fold(`${key}-${ls.length - i}-${k}`, t, full(x))).join("")}</td><td>${[...l.runs].reverse().map(([id, name]) => `<a href="/run/${esc(id)}">${esc(name)}</a>`).join(" ") || (l.n ? `<span class="mut">no run named</span>` : "")}</td></tr>`;
  return `<table class="rnds"><thead><tr><th>Round</th><th>When</th><th>${soft ? "What the check said" : "What the review said"}</th><th>Open the run</th></tr></thead><tbody>${ls.map(row).join("")}</tbody></table>`;
}
export function stage(r: Room, i: number, on: boolean): string {
  const v = r.v; if (!v) return "";
  const ls = lines(v, v.open).reverse(), c = sumCost(v.runs), bad = v.runs.filter((x) => x.outcome === "failed" && !x.paused).length, rest = v.runs.filter((x) => x.paused).length, last = v.notes[v.notes.length - 1], key = `v${i}`, soft = v.entries.some((e) => /^An automatic check/.test(e.head)), judged = v.entries.some((e) => isBack(e) || OK.test(e.head));
  return `<section class="stg" data-stage="${i}" id="stage-${i}"${on ? "" : " hidden"}><header><h2>${esc(r.name)}</h2><p><b>${r.back ? `Sent back ${r.back === 1 ? "once" : `${num(r.back)} times`}` : judged ? "Never sent back" : v.open ? "No review yet" : "No review here"}</b></p><p>${v.from ? longDay(v.from) : "Start not known"}${v.open ? " until now" : v.to && longDay(v.to) !== longDay(v.from) ? ` to ${longDay(v.to)}` : ""}${r.time ? `, ${dur(r.time)}` : ""}</p><p>${c.n ? `${plural(c.n, "run")}, ${esc(price(c))}` : "No runs"}${bad ? `, ${bad} failed` : ""}${rest ? `, ${plural(rest, "planned pause")}` : ""}</p>${c.unknown && c.unknown < c.n ? `<p>${plural(c.unknown, "run")} without a known cost</p>` : ""}</header><div>${
    last ? `<p class="lastn"><span class="mut">${v.open ? "Latest" : "Last"} note of ${esc(who(last.body.role))}:</span> ${esc(gist(last.body.text, 320))}</p>` : ""}${v.same ? `<p class="lastn">Every review objected to the same part: ${esc(v.same)}.</p>` : ""}${
    ls.length ? table(ls.slice(0, SHOWN), key, soft) : `<p class="mut">Nothing else is noted yet.</p>`}${ls.length > SHOWN ? fold(`${key}-more`, `${plural(ls.length - SHOWN, "earlier row")}`, table(ls.slice(SHOWN), `${key}-m`, soft)) : ""}${
    v.notes.length > 1 ? fold(`${key}-notes`, `${v.notes.length === 2 ? "Both" : `All ${num(v.notes.length)}`} notes of the agents`, `<ul class="plain">${[...v.notes].reverse().map((n) => `<li><span class="mut">${stamp(n.created)}</span> <b>${esc(cap(who(n.body.role)))}:</b> ${esc(gist(n.body.text))}${n.run ? ` <a href="/run/${esc(n.run)}">Read all of it</a>` : ""}</li>`).join("")}</ul>`) : ""}</div></section>`;
}

// ---------- the rooms ----------
export function rings(n: number, wide = false, step = 7): string {   // one ring for each time the work was sent back
  if (!n) return ""; const k = Math.min(n, 12), p = Math.min(step, (wide ? 84 : 56) / (2 * k)), s = Math.round(k * p * 2 + 6), f = (x: number) => String(Math.round(x * 10) / 10);
  return `<svg class="rings" width="${s}" height="${s}" viewBox="0 0 ${s} ${s}" aria-hidden="true">${Array.from({ length: k }, (_, i) => { return `<circle cx="${f(s / 2)}" cy="${f(s / 2)}" r="${f((s - 4) / 2 - (k - 1 - i) * p)}"/>`; }).join("")}</svg>`;
}
const bar = (px: number) => `<svg class="cbar" width="${Math.round(px)}" height="6" aria-hidden="true"><rect width="100%" height="6"/></svg>`;
export const SIGNS: Record<Kind, string> = { r: '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l6 6"/>', e: '<path d="M8 3h8M10 3v6L4.500 20h15L14 9V3M7.500 15h9"/>', s: '<path d="M8 6l-5 6 5 6M16 6l5 6-5 6"/>', d: '<circle cx="12" cy="12" r="9"/><path d="M16 8l-2.500 5.500L8 16l2.500-5.500z"/>' };
export const signOf = (k: Kind) => `<svg class="sgn" viewBox="0 0 24 24" aria-hidden="true">${SIGNS[k]}</svg>`;
const back = (n: number) => `${num(n)}× back`;
export type Plate = { tone: string; kind: Kind; lab: string /* HTML */; note: string };

export function way(m: Model, p: Proj, rooms: Room[], o: Plate & { since: number; fault: boolean; open: number; href: string }): string {
  const cur = rooms.findIndex((r) => ["wait", "work", "rest", "ended"].includes(r.state)), costs = rooms.map((r) => (r.v ? sumCost(r.v.runs) : null)), top = Math.max(1, ...costs.map((c) => c?.known || 0)), k = Math.min(3.3, 100 / top), unit = [1000, 500, 200, 100, 50, 20, 10, 5, 2, 1].find((u) => u * k <= 50) || 1;
  const one = (r: Room, i: number) => {
    const c = costs[i], since = o.since ? `, ${ago(o.since)}` : "", b = `<b>${esc(r.name)}</b>`;
    if (!r.v && ["later", "out"].includes(r.state)) return `<li class="rm ${r.state}">${b}<span class="f">${r.state === "out" ? "left out" : "not begun"}</span>${r.state === "later" && r.role ? `<span class="t">${esc(r.role)}</span>` : ""}</li>`;
    const word = r.state === "wait" ? `<strong>${o.fault ? ASKS.fault : "Waits for you"}${since}</strong>` : r.state === "work" ? `<strong>Working${since}</strong>` : r.state === "rest" ? `<strong>${p.status.startsWith("paused") ? "Paused" : "Rests here"}</strong>` : r.state === "ended" ? "<strong>Ended here</strong>" : `${r.time ? esc(dur(r.time)) : "time not known"}${r.state === "again" ? ", comes again" : ""}`;
    const inner = `${b}<span class="f">${c?.n ? `<em>${esc(cap(price(c)))}</em> ${plural(c.n, "run")}` : "no run yet"}</span><span class="t">${word}</span>${r.back ? `<span class="r">${rings(r.back, r.state === "wait")}<small>${back(r.back)}</small></span>` : ""}${c?.known ? bar(Math.max(2, c.known * k)) : ""}`;
    return `<li class="rm ${r.state}"${i === cur ? ' aria-current="step"' : ""}>${r.v ? `<a href="${esc(o.href)}?stage=${i + 1}#stage-${i}" data-room="${i}" aria-expanded="${i === o.open}" aria-controls="stage-${i}">${inner}</a>` : `<div>${inner}</div>`}</li>`; };
  const sum = rooms.reduce((a, r) => a + r.back, 0), done = rooms.filter((r) => r.state === "done").length, has = (...s: RoomState[]) => rooms.some((r) => s.includes(r.state)), middle = cur < 0 ? 1 : (rooms.slice(0, cur).reduce((a, r) => a + (r.state === "later" ? 0.76 : 1), 0) + 1) / (rooms.length + 0.6);
  const facts = [p.state === "done" ? (!rooms[rooms.length - 1].v ? `All runs done, no ${rooms[rooms.length - 1].name.toLowerCase()} yet` : `All ${rooms.length} stages`) : `Stage ${cur + 1} of ${rooms.length}`, cap(spent(p.cost)), `${plural(p.runs, "run")}, ${num(p.failed)} failed`, sum ? "" : "never sent back"].filter(Boolean).map(esc); if (sum) facts.push(rounds(sum));
  return `<section class="wayp" id="progress" aria-label="The way of the project"><header class="npl ${o.tone}">${signOf(o.kind)}<h2>${o.lab}</h2><p><span class="mini" aria-hidden="true">${rooms.map((r, i) => `<i class="${r.state === "done" ? "d" : r.state === "out" ? "o" : i === cur ? "c" : ""}"></i>`).join("")}</span>${facts.map((x) => `<span>${x}</span>`).join("")}</p></header>
    <ol class="rms${rooms.length > 7 ? " many" : ""}">${rooms.map(one).join("")}</ol><p class="keyl${middle < 0.53 ? " east" : ""}">${sum ? `<span>${rings(2, false, 4)}one ring: sent back once</span>` : ""}<span>${bar(unit * k)}cost, this long is $${num(unit)}</span>${has("later") ? `<span><i class="dsh"></i>not begun</span>` : ""}${has("ended") ? `<span><i class="hch"></i>ended early</span>` : ""}<span>Click a room to open its rounds</span></p></section>`;
}

// ---------- what a question is about, in numbers of the ledger ----------
export function proof(m: Model, p: Proj | undefined, c: { point: any | null; design: any | null }): Fact1[] {
  if (!p) return []; const d = c.design, b = c.point?.body || {}, action = String(b.action || ""), k = p.belt === "r" ? check(m, p.id) : null;
  if (d) return [{ k: "Runs in the plan", v: num(d.trials) }, ...(d.done ? [{ k: "Done", v: num(d.done) }] : []), { k: "Cost so far", v: spent(p.cost) }];
  if (action.startsWith("revise_limit:")) {
    const rs = asked(m, p), first = rs[0], last = rs[rs.length - 1], grave = (r: typeof first) => r.findings.filter((f) => ["critical", "major", "blocker"].includes(String(f?.severity))).length, out: Fact1[] = [], step = (a: number, z: number) => (a === z ? num(z) : `${num(a)} → ${num(z)}`); if (!last) return [];
    const ms = m.all("SELECT body FROM records WHERE project=? AND kind='rederivation' AND created>=(SELECT COALESCE(MAX(created), 0) FROM events WHERE project=? AND kind='advanced') AND json_valid(body) ORDER BY id", p.id, p.id).map((r) => JSON.parse(r.body).comparison).filter((x) => Array.isArray(x) && x.length).map((x: any[]) => ({ ok: x.filter((q) => q?.match === true).length, n: x.length }));
    if (ms.length) out.push({ k: "Numbers that match", v: step(ms[0].ok, ms[ms.length - 1].ok), s: `of ${num(ms[ms.length - 1].n)}` });
    out.push({ k: "Serious objections", v: step(grave(first), grave(last)) });
    if (rs.length > 1) { const r = m.one("SELECT SUM(u.cost_usd) AS usd, SUM(u.cost_usd IS NULL) AS blind FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.stage=? AND u.started>? AND u.started<=?", p.id, p.stage, first.created, last.created); if (r.usd !== null && !r.blind) out.push({ k: "Cost of a round", v: `about ${dollars(r.usd / (rs.length - 1))}` }); }
    return out;
  }
  if (action.startsWith("carried_primary:") && k) return [{ k: "The analysis says", v: k.value === null ? "no value" : num(k.value) }, { k: "Second calculation", v: k.second === null ? "no value" : num(k.second) }, { k: "Numbers that match", v: num(k.ok), s: `of ${num(k.n)}` }];
  if (action.startsWith("infra_stop:")) return [{ k: "Failed runs", v: num(Number(b.infra_failures) || 0) }, { k: "Runs that wait", v: num(p.design?.open || 0) }];
  if (action === "stuck") { const t = lastTests(m, p.id); return [...(t ? [{ k: "Tests that pass", v: num(t.passed), s: `of ${num(t.n)}` }] : []), ...(Array.isArray(b.failures) ? [{ k: "The same failures", v: num(b.failures.length) }] : [])]; }
  return [];
}

// what a closed gate still needs (gate_status in the factory's gates.py), in plain words. What is not known here stays as it is
const REC: Record<string, string> = { dataset: "the data set", split: "the split of the data", test_suite: "the tests", rederivation: "the second calculation", novelty: "the search for older work", convergence: "the weighing of the claims", card: "the question card" };
export function needs(xs: string[], kind: Kind): string[] {
  return xs.map((s) => { const r = s.match(/^record '(\w+)' from a passed run/)?.[1];
    return r ? `${REC[r] || `the ${r.replace(/_/g, " ")}`}, on record from a passed run` : /^reviewer verdict ACCEPT/.test(s) ? "a reviewer who accepts it" : /^a passing green_check/.test(s) ? (kind === "s" ? "a check in which every test passes" : "a check in which every key number matches") : /^a passing red_check/.test(s) ? "a check of the new tests before the program is built" : /^open blocking HIP record/.test(s) ? "your answer to the open question" : /^the owner's answer .*mismatched primary number/.test(s) ? "your answer about a main number that did not match" : /^the interview about /.test(s) ? s.replace(/ \(\w+, record \d+\)$/, "").replace(/^the interview (.*) is not over$/, "the end of the interview $1") : /^the work departs from the must card /.test(s) ? `your answer about card ${s.match(/EC-\d+/)?.[0] || ""}` : /^owner verdict/.test(s) ? "your signature" : s; });
}

