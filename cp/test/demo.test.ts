// The demo as a visitor meets it: one command, no login, marked on every page, every page of every study opens, and nothing can be changed.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { get, request } from "node:http";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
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
  assert.ok(body.includes("Demo, all invented") && body.includes("Five wait for you") && body.includes("Five run"));
});
test("the demo runs on the Python it finds, for the invented data and for each page", () => {
  const calls = readFileSync(join(other, "calls"), "utf8"); assert.match(calls, /seed\.py create/); assert.match(calls, /-I -c .* view /);
});
test("every study, its report and every view of the demo open, are marked as a demo and hold no broken value", async () => {
  const ids = [...new Set([...(await ask("/studies")).body.matchAll(/href="\/project\/([a-z0-9-]+)"/g)].map((m) => m[1]))]; assert.ok(ids.length >= 22, `${ids.length} studies`);
  for (const p of ["/studies", "/results", "/results?view=list", "/views", ...ids.map((x) => `/project/${x}`)]) { const { code, body } = await ask(p); assert.equal(code, 200, p); assert.ok(body.includes("Demo, all invented"), p); assert.ok(!/undefined|NaN|\[object/.test(body), p); }
  const one = (await ask("/project/moss-03")).body; for (const w of ["Demo report", "/chart/moss-03/growth.png", "11 of 11", "no difference"]) assert.ok(one.includes(w), w);
  assert.equal((await ask("/chart/moss-03/growth.png")).code, 200);
  const tide = (await ask("/project/work-02")).body; for (const w of ["Work packages", "Built, a test fails", "24 of 26", "reopen the tests stage"]) assert.ok(tide.includes(w), w);
});
test("nothing in the demo can be changed", async () => {
  for (const p of ["/api/action", "/login"]) for (const m of ["POST", "PUT", "DELETE"]) { const { code, body } = await ask(p, m); assert.equal(code, 403, `${m} ${p}`); assert.match(body, /this is a demo/); }
});
