// The demo as a visitor meets it: one command, no login, marked on every page, every page of every study opens, and nothing can be changed.
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { get, request } from "node:http";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { DatabaseSync } from "node:sqlite";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { START } from "../lib/catalog.ts";

const dir = mkdtempSync(join(tmpdir(), "demo-test-")), port = await new Promise<number>((ok) => { const s = createServer().listen(0, "127.0.0.1", () => { const p = (s.address() as { port: number }).port; s.close(() => ok(p)); }); });
// a Python that is not at a fixed place: it writes down each call and passes it on
const other = mkdtempSync(join(tmpdir(), "demo-python-")), python = join(other, "python"); writeFileSync(python, `#!/bin/sh\necho "$*" >> "${other}/calls"\nexec python3 "$@"\n`, { mode: 0o700 });
const child = spawn(process.execPath, [join(import.meta.dirname, "..", "demo", "demo.ts"), `--port=${port}`], { env: { ...process.env, TMPDIR: dir, FACTORY_PYTHON: python }, stdio: ["ignore", "pipe", "inherit"] });
const BODY = JSON.stringify({ action: "stop" }); let out = ""; child.stdout.on("data", (c) => (out += c));
const ask = (path: string, method = "GET"): Promise<{ code: number; body: string }> => new Promise((ok, no) => {
  const r = (method === "GET" ? get : request)({ agent: false, host: "127.0.0.1", port, path, method, headers: { Host: `demo.localhost:${port}`, Origin: `http://demo.localhost:${port}`, "Content-Type": "application/json", "X-Factory-CP": "1", ...(method === "GET" ? {} : { "Content-Length": BODY.length }) } }, (x) => { let b = ""; x.on("data", (c) => (b += c)); x.on("end", () => ok({ code: x.statusCode!, body: b })); });
  r.on("error", no); if (method !== "GET") r.end(BODY);
});
before(async () => { for (const end = Date.now() + 240000; Date.now() < end && !out.includes("The demo runs") && child.exitCode === null; ) await sleep(100);   // until it says so or has ended, however busy the computer is
  assert.match(out, /The demo runs/); });
after(async () => { child.kill(); if (child.exitCode === null) await new Promise((r) => child.once("exit", r)); assert.deepEqual(readdirSync(dir), [], "the demo removes its folder when it stops"); for (const d of [dir, other]) rmSync(d, { recursive: true, force: true }); });

test("the demo opens without a login on the default start page and tabs, with questions, runs and results", async () => {
  const { code, body } = await ask("/"); assert.equal(code, 200);
  for (const id of [START.first, ...START.tabs]) assert.ok(body.includes(`view=${id}`) || body.includes(`data-view="${id}"`), id);
  assert.ok(body.includes("Demo, all invented") && body.includes("Seven wait for you") && body.includes("Six run"));
});
test("the demo runs on the Python it finds, for the invented data and for each page", () => {
  const calls = readFileSync(join(other, "calls"), "utf8"); assert.match(calls, /seed\.py create/); assert.match(calls, /-I -c .* view /);
});
test("every study, its report and every view of the demo open, are marked as a demo and hold no broken value", async () => {
  const ids = [...new Set([...(await ask("/studies")).body.matchAll(/href="\/project\/([a-z0-9-]+)"/g)].map((m) => m[1]))]; assert.ok(ids.length >= 27, `${ids.length} studies`);
  for (const p of ["/studies", "/results", "/results?view=list", "/views", ...ids.map((x) => `/project/${x}`)]) { const { code, body } = await ask(p); assert.equal(code, 200, p); assert.ok(body.includes("Demo, all invented"), p); assert.ok(!/undefined|NaN|\[object/.test(body), p); }
  const one = (await ask("/project/genomics-01")).body; for (const w of ["Demo report", "/chart/genomics-01/activity.png", "11 of 11", "no difference"]) assert.ok(one.includes(w), w);
  assert.equal((await ask("/chart/genomics-01/activity.png")).code, 200);
  const booking = (await ask("/project/web-02")).body; for (const w of ["Work packages", "Built, a test fails", "24 of 26", "reopen the tests stage", "Which stage owns them"]) assert.ok(booking.includes(w), w);
});
test("each lab says in its name and in one sentence what it does, and names are short enough for the drawings", async () => {
  const { body } = await ask("/"); for (const w of ["Climate Lab", "Genomics Lab", "AI Agents Lab", "Web Apps Lab", "Developer Tools Lab", "Security Lab", "Builds small web apps for research groups."]) assert.ok(body.includes(w), w);
  const text = readFileSync(join(import.meta.dirname, "..", "demo", "studies.py"), "utf8");
  for (const [, short] of text.matchAll(/ short="([^"]+)", (?:stage|ago)=/g)) assert.ok(short.length <= 20, `${short}: the drawings have room for 20 characters`);
});
test("no lab of the demo has more open projects than its team allows, today or on any day before", () => {
  const limits = JSON.parse(execFileSync("python3", ["-c", "import json; from factory.packs.research import pack as r; from factory.packs.software import pack as s; print(json.dumps({'research': getattr(r, 'MAX_ACTIVE_PER_LAB', 1), 'software': getattr(s, 'MAX_ACTIVE_PER_LAB', 1)}))"], { cwd: join(import.meta.dirname, "..", ".."), env: { ...process.env, FACTORY_STATE: other }, encoding: "utf8" }));
  const box = join(dir, readdirSync(dir).find((x) => x.startsWith("vegapunk-demo-"))!), found: string[] = []; let n = 0;
  for (const s of ["state", "software", "discovery"]) { const db = new DatabaseSync(join(box, s, "ledger.sqlite"), { readOnly: true });
    // counted as in factory/core/lifecycle.py. The experiments are started by a command and have no limit of this kind
    const ps = db.prepare(`SELECT p.id, p.pack, p.lab, p.created, p.status IN ('dropped','stopped','reported') AS ended, MAX((SELECT COALESCE(MAX(u.ended), 0) FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=p.id), (SELECT COALESCE(MAX(created), 0) FROM events WHERE project=p.id)) AS last FROM projects p WHERE p.kind='project' OR p.kind IS NULL`).all() as any[]; db.close(); n += ps.length;
    for (const p of ps) { const open = ps.filter((q) => q.lab === p.lab && q.created <= p.created && (!q.ended || q.last > p.created)), now = ps.filter((q) => q.lab === p.lab && !q.ended); for (const xs of [open, now]) if (xs.length > (limits[p.pack] || 1)) found.push(`${xs.map((q) => q.id)} are open together, the limit is ${limits[p.pack]}`); } }
  assert.equal(n, 22); assert.equal(limits.software, 1); assert.deepEqual(found, []);
});
const plain = (h: string) => h.replace(/<(script|style)[\s\S]*?<\/\1>|<[^>]*>/g, " ").replace(/&[a-z#0-9]+;/g, " ").replace(/\s+/g, " ");
test("the pages of the demo do not contradict each other: how long a project waits, how often it was sent back, how many tests it has", async () => {
  const list = (await ask("/studies")).body, HOURS: Record<string, number> = { minute: 1 / 60, hour: 1, day: 24 }, hours = (s: string) => { const m = s.match(/(\d+) (minute|hour|day)s?/)!; return Number(m[1]) * HOURS[m[2]]; };
  const waiting = [...list.matchAll(/<a class="row need" href="(\/project\/[a-z0-9-]+)"[\s\S]*?<em>([^<]*)<\/em><\/a>/g)]; assert.ok(waiting.length >= 5, `${waiting.length} wait`);
  for (const [, url, em] of waiting) { const h = (await ask(url)).body, t = plain(h.split('class="stand"')[1].split("</p>")[0]);
    const [, wait, last = "99 days"] = t.match(/for (\d+ \w+)\s*\. (?:The last run ended (.+?) ago|No team works)/) || assert.fail(`${url}: ${t}`); assert.equal(wait.trim(), em, `${url}: the list and the page name one time`);
    assert.ok(hours(wait) <= hours(last) + 1, `${url} waits ${wait}, but a run ended only ${last} ago`); }
  const web = (await ask("/project/web-02")).body, room = web.split('data-room="3"')[1].split("</a>")[0], back = Number(plain(room).match(/(\d+)× back/)![1]), text = plain(web);
  assert.equal(back, 3); assert.match(text, /Checks sent the work back 3 times/); assert.ok(!/after \d+ repairs/.test(text));
  assert.match(text, /63 of 65 tests pass/); assert.ok(!text.includes("2 of 26"), "a check of a part of the tests names no other total");
});
test("the start page says the same as the pages behind it: how many wait, what a lab has cost, how many results there are", async () => {
  const home = (await ask("/")).body, map = home.split('<svg class="wide"')[1].split("</svg>")[0], words = plain(home), n = Number(words.match(/(\d+) wait for you/)![1]);
  assert.equal(n, new Set([...home.split('class="asks')[1].split("</ol>")[0].matchAll(/data-study="([^"]+)"/g)].map((m) => m[1])).size, "the list"); assert.equal(n, [...map.matchAll(/class="[^"]*room[^"]* need"/g)].length, "the rooms that wait in the picture");
  assert.equal(n, [...map.matchAll(/>(\d+) waiting/g)].reduce((a, m) => a + Number(m[1]), 0), "the bars of the labs"); assert.ok(!/href="[^"]*\?lab="/.test(home));
  const money = (await ask("/money")).body, slugs = [...home.matchAll(/data-lab-of="([^"]+)" title="([^"]+)"/g)]; assert.ok(slugs.length >= 5);
  const large = slugs.filter(([, , name]) => money.includes(`<title>${name}:`)); assert.ok(large.length >= 5, "the others stand together as smaller labs");
  for (const [, slug, name] of large) { const pane = plain((await ask(`/frag/side/lab:${encodeURIComponent(slug)}`)).body), sum = Number(pane.match(/Together (?:\d+% of all money )?\$([\d,]+)/)![1].replace(",", "")), all = Number(plain(money.slice(money.indexOf(`<title>${name}:`))).match(/\$([\d,.]+)/)![1].replace(",", ""));
    assert.ok(Math.abs(sum - all) <= 0.5, `${name}: ${sum} beside the picture, ${all} on /money`); const parts = [...pane.split("Cost by project")[1].split("Together")[0].matchAll(/\$(\d+)/g)].reduce((a, m) => a + Number(m[1]), 0); assert.ok(Math.abs(parts - sum) <= 4, `${name}: its parts make ${parts}, the sum is ${sum}`); }
  const results = (await ask("/results")).body, shown = new Set([...results.matchAll(/data-study="([a-z]+-\d+)"/g)].map((m) => m[1])), done = [...map.matchAll(/data-for="([a-z]+-\d+)" class="[^"]*room[^"]*done"/g)].map((m) => m[1]); assert.ok(done.length >= 8); for (const id of done) assert.ok(shown.has(id), `${id} is finished in the picture and stands under the results`);
});
test("no page of the demo shows a path of this computer, or says twice that nobody knows a price", async () => {
  const ids = [...new Set([...(await ask("/studies")).body.matchAll(/href="(\/project\/[a-z0-9-]+)"/g)].map((m) => m[1]))], runs = new Set<string>();
  for (const p of ["/", "/studies", "/results", "/money", "/teams", ...ids]) { const { body } = await ask(p); assert.ok(!/\/home\/|vegapunk-demo-/.test(body), p); for (const m of body.matchAll(/href="(\/run\/[^"]+)"/g)) runs.add(m[1]); assert.ok(!body.includes("does not say what these choices do"), p);
    for (const card of body.split("<article").slice(1)) assert.ok(card.split("</article>")[0].split("Nobody has estimated").length <= 2, `${p}: once in a card`); }
  for (const p of [...runs].slice(0, 40)) assert.ok(!/\/home\/|vegapunk-demo-/.test((await ask(p)).body), p);
});
test("a project without an answer has no strength of evidence on any page", async () => {
  for (const p of ["/project/climate-04", "/results"]) { const { body } = await ask(p); assert.ok(body.includes("No answer"), p); } const t = plain((await ask("/project/climate-04")).body);
  assert.match(t, /Evidence No answer/); assert.match(t, /Second calculation: 5 of 6 numbers matched, the main number not/); assert.ok(!/Evidence Weak/.test(t));
});
test("nothing in the demo can be changed", async () => {
  for (const p of ["/api/action", "/login"]) for (const m of ["POST", "PUT", "DELETE"]) { const { code, body } = await ask(p, m); assert.equal(code, 403, `${m} ${p}`); assert.match(body, /this is a demo/); }
});
test("the crypto module shows a request that waits and the cards of a finished talk with their use, all of it invented and nothing to send", async () => {
  const { code, body } = await ask("/project/sec-01"), text = plain(body); assert.equal(code, 200);
  for (const w of ["Wants to talk to an expert: key storage in small devices", "Assumed until then", "Invite an expert", "Take it myself", "Go on without", "Finished", "TLS engineer", "EC-04", "Must be followed", "Followed in Design", "Not followed in Design", "Does not apply to Requirements", "Not used yet"]) assert.ok(text.includes(w), w);
  assert.ok(!/\/i\/#|link_sha/.test(body)); assert.equal((await ask("/api/action", "POST")).code, 403);
});
