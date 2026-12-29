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
  assert.ok(body.includes("Demo, all invented") && body.includes("Six wait for you") && body.includes("Six run"));
});
test("the demo runs on the Python it finds, for the invented data and for each page", () => {
  const calls = readFileSync(join(other, "calls"), "utf8"); assert.match(calls, /seed\.py create/); assert.match(calls, /-I -c .* view /);
});
test("every study, its report and every view of the demo open, are marked as a demo and hold no broken value", async () => {
  const ids = [...new Set([...(await ask("/studies")).body.matchAll(/href="\/project\/([a-z0-9-]+)"/g)].map((m) => m[1]))]; assert.ok(ids.length >= 27, `${ids.length} studies`);
  for (const p of ["/studies", "/results", "/results?view=list", "/views", ...ids.map((x) => `/project/${x}`)]) { const { code, body } = await ask(p); assert.equal(code, 200, p); assert.ok(body.includes("Demo, all invented"), p); assert.ok(!/undefined|NaN|\[object/.test(body), p); }
  const one = (await ask("/project/transport-01")).body; for (const w of ["Demo report", "/chart/transport-01/delay.png", "11 of 11", "no difference"]) assert.ok(one.includes(w), w);
  assert.equal((await ask("/chart/transport-01/delay.png")).code, 200);
  const booking = (await ask("/project/web-02")).body; for (const w of ["Work packages", "Built, a test fails", "24 of 26", "reopen the tests stage", "Which stage owns them"]) assert.ok(booking.includes(w), w);
});
test("each lab says in its name and in one sentence what it does, and names are short enough for the drawings", async () => {
  const { body } = await ask("/"); for (const w of ["City Research Lab", "Transport Research Lab", "AI Agents Lab", "Web Apps Lab", "Developer Tools Lab", "Builds small web apps for clubs and shops."]) assert.ok(body.includes(w), w);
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
  assert.equal(n, 21); assert.equal(limits.software, 1); assert.deepEqual(found, []);
});
test("nothing in the demo can be changed", async () => {
  for (const p of ["/api/action", "/login"]) for (const m of ["POST", "PUT", "DELETE"]) { const { code, body } = await ask(p, m); assert.equal(code, 403, `${m} ${p}`); assert.match(body, /this is a demo/); }
});
