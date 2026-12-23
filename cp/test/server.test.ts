// Control plane steps 3 and 4 (D-019 pass criteria and the server adjudication): login, own host name, CSRF,
// read path, live updates without lost changes, inert agent text, the spec page without actions, writes through
// the CLI with request ids, second clicks, refusals in the journal, task buttons, stop during a view error,
// terminal-only refusals, the pilot. Run: node --test cp/test/server.test.ts (factory repo root). Fake claude, no cost.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { request as httpRequest } from "node:http";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const TMP = mkdtempSync(join(tmpdir(), "factory-cpweb-"));
const PORT = 17000 + Math.floor(Math.random() * 2000);
const HOST = `factory.localhost:${PORT}`;
const ORIGIN = `http://${HOST}`;
process.env.FACTORY_STATE = join(TMP, "state");
process.env.FACTORY_CP_CONFIG = join(TMP, "cpconf");
process.env.FACTORY_CP_PORT = String(PORT);
process.env.FACTORY_BIN = join(ROOT, "bin-factory");
process.env.FACTORY_SPEC = join(TMP, "spec.html");
process.env.PATH = `${join(ROOT, "tests", "fake_claude")}:${process.env.PATH}`;
writeFileSync(process.env.FACTORY_SPEC, `<title>Spec</title><meta http-equiv="refresh" content="0;url=http://evil.example">
<meta content="1>x;url=http://evil.example" http-equiv="refresh">
<p>Spec text</p><pre class="mermaid">flowchart TB
A --> B</pre><button data-action="stop">stop</button><script>alert(1)</script>`);

function py(code: string): string {
  return execFileSync("/usr/bin/python3", ["-c", `import sys, json, time; sys.path.insert(0, ${JSON.stringify(ROOT)})\n` + code],
                      { env: process.env, encoding: "utf8" });
}

const { start, newToken, staticPath } = await import("../server.ts");
const { loadConfig } = await import("../lib/config.ts");
const factory = await import("../lib/factory.ts");
const { WEB_TASK } = await import("../lib/pages.ts");
let srv: any;
let cookie = "";

function raw(method: string, path: string, headers: Record<string, string>, body = ""): Promise<{ status: number; body: string; headers: any }> {
  return new Promise((resolve, reject) => {
    const r = httpRequest({ host: "127.0.0.1", port: PORT, method, path, headers }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode!, body: b, headers: res.headers }));
    });
    r.on("error", reject); r.end(body);
  });
}
const H = () => ({ Cookie: cookie, Host: HOST });
const JSONH = { "Content-Type": "application/json", Origin: ORIGIN, "X-Factory-CP": "1" };
const post = (path: string, obj: unknown) => raw("POST", path, { ...H(), ...JSONH }, typeof obj === "string" ? obj : JSON.stringify(obj));
const act = async (action: string, args: Record<string, unknown> = {}, request: string = crypto.randomUUID()) =>
  JSON.parse((await post("/api/action", { action, args, request })).body);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
const journal = () => readFileSync(join(process.env.FACTORY_STATE!, "control", "requests.jsonl"), "utf8");

function addPoint(project: string, short: string, extra = ""): string {
  return py(`from factory.core import db\nc = db.connect()
c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
          (${JSON.stringify(project)}, "interaction_point", "0-question", json.dumps({"type": "decision", "short": ${JSON.stringify(short)},
           "question": "<form action=x><img src=x onerror=alert(1)>" ${extra}, "options": ["yes", "no"]}), "runner", time.time()))
print(c.execute("SELECT last_insert_rowid()").fetchone()[0])`).trim();
}

before(async () => {
  py(`from factory.core import db\nfrom factory import cli
c = db.connect()
cli.cmd_project(c, "w-proj", "Web <b>test</b> project", "labW", "0-question", "exploratory", "charter")
for st in ("failed", "quarantine", "queued", "ready", "hold", "done", "cancelled"):
    c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('w-proj','critic','0-question','{}',?,?)", (st, time.time()))`);
  addPoint("w-proj", "<script>alert(1)</script>");
  srv = start(loadConfig());
  await sleep(300);
});
after(async () => { await srv.close(); });

test("own host name only, and login", async () => {
  assert.equal((await raw("GET", "/", { Host: "evil.example:80" })).status, 421);
  assert.equal((await raw("GET", "/", { Host: `127.0.0.1:${PORT}` })).status, 421);   // the cookie scope is factory.localhost only
  assert.equal((await raw("GET", "/", { Host: `localhost:${PORT}` })).status, 421);
  assert.equal((await raw("GET", "/", { Host: HOST })).status, 401);
  const token = newToken(loadConfig());
  assert.equal((await raw("POST", "/login", { Host: HOST, ...JSONH }, JSON.stringify({ token: "0".repeat(48) }))).status, 401);
  assert.equal((await raw("POST", "/login", { Host: HOST, ...JSONH }, JSON.stringify({ token: "ä".repeat(48) }))).status, 401);   // no 500
  assert.equal((await raw("POST", "/login", { Host: HOST, ...JSONH }, "{not json")).status, 401);
  const ok = await raw("POST", "/login", { Host: HOST, ...JSONH }, JSON.stringify({ token }));
  assert.equal(ok.status, 200);
  cookie = String(ok.headers["set-cookie"]).split(";")[0];
  assert.match(String(ok.headers["set-cookie"]), /HttpOnly; SameSite=Strict/);
  assert.equal((await raw("POST", "/login", { Host: HOST, ...JSONH }, JSON.stringify({ token }))).status, 401);   // the token works once
});

test("pages render with a strict CSP and inert agent text", async () => {
  const pid = (await raw("GET", "/project/w-proj", H()));
  for (const r of [await raw("GET", "/", H()), pid, await raw("GET", "/frag/needs", H())]) {
    assert.equal(r.status, 200);
    assert.ok(!r.body.includes("<script>alert(1)</script>"));
    assert.ok(!r.body.includes("<form action=x>"));
    assert.ok(!r.body.includes("onerror=alert(1)>"));
  }
  assert.match((await raw("GET", "/", H())).headers["content-security-policy"], /script-src 'self'/);
  assert.match((await raw("GET", "/", H())).body, /Web &lt;b&gt;test&lt;\/b&gt; project/);
});

test("the floor needs a session and renders inert text under the same CSP", async () => {
  assert.equal((await raw("GET", "/frag/floor", { Host: HOST })).status, 401);
  for (const p of ["/floor", "/frag/floor"]) {
    const r = await raw("GET", p, H());
    assert.equal(r.status, 200);
    assert.match(r.headers["content-security-policy"], /script-src 'self';/);
    assert.ok(r.body.includes('href="/project/w-proj"') && !r.body.includes("<script>alert(1)</script>") && !r.body.includes("Demo data"));
  }
});

test("the spec page has its diagrams and no actions", async () => {
  const s = await raw("GET", "/spec", H());
  assert.equal(s.status, 200);
  assert.ok(s.body.includes("mermaid.min.js") && s.body.includes("spec-live.js") && s.body.includes('class="mermaid"'));
  assert.ok(!s.body.includes("/static/app.js"));
  assert.ok(!/http-equiv/i.test(s.body) && !s.body.includes("evil.example"));
  const live = readFileSync(join(ROOT, "cp", "static", "spec-live.js"), "utf8");
  assert.ok(!live.includes("data-action") && !live.includes("/api/"));
});

test("the IPv6 loopback listener answers too", async () => {
  const r = await new Promise<number>((resolve, reject) => {
    const q = httpRequest({ host: "::1", port: PORT, path: "/", headers: { Host: HOST } }, (res) => { res.resume(); resolve(res.statusCode!); });
    q.on("error", reject); q.end();
  });
  assert.equal(r, 401);   // reachable, and the session check still applies
});

test("static path check", () => {
  for (const p of ["/static/../server.ts", "/static/a/../../x", "/static/x\u0000.js", "/static//etc/passwd"]) assert.equal(staticPath(p), null, p);
  assert.ok(staticPath("/static/app.js"));
});

test("CSRF checks and bad bodies", async () => {
  assert.equal((await raw("POST", "/api/action", { ...H(), "Content-Type": "application/json", Origin: ORIGIN }, "{}")).status, 403);
  assert.equal((await raw("POST", "/api/action", { ...H(), "Content-Type": "application/json", Origin: "http://evil.example", "X-Factory-CP": "1" }, "{}")).status, 403);
  assert.equal((await raw("POST", "/api/action", { ...H(), "Content-Type": "application/x-www-form-urlencoded", Origin: ORIGIN, "X-Factory-CP": "1" }, "a=b")).status, 403);
  const bad = await post("/api/action", "{not json");
  assert.equal(bad.status, 400);
  assert.ok(journal().includes("the request body is not JSON"));
});

test("an answer writes one decision, a second click says already", async () => {
  const rec = py(`from factory.core import db\nprint(db.connect().execute("SELECT id FROM records WHERE project='w-proj' AND kind='interaction_point' ORDER BY id LIMIT 1").fetchone()[0])`).trim();
  const request = crypto.randomUUID();
  const bad = await post("/api/action", { action: "answer", args: { record: rec, choice: "maybe" }, request: crypto.randomUUID() });
  assert.equal(bad.status, 400);
  assert.equal((await act("answer", { record: rec, choice: "yes" }, request)).status, "applied");
  await sleep(1500);
  assert.equal((await act("answer", { record: rec, choice: "yes" }, request)).status, "already");
  const rows = JSON.parse(py(`from factory.core import db\nprint(json.dumps([dict(r) for r in db.connect().execute("SELECT writer, source, request FROM decisions WHERE record=${rec}")]))`));
  assert.deepEqual(rows, [{ writer: "owner:web", source: "control-plane", request }]);
  assert.ok(journal().includes(request));
  const audit = py(`from factory.core import db, audit\nprint(json.dumps([k for k, m in audit.run(db.connect())[0] if k in ("journal", "web-terminal-only", "answer")]))`);
  assert.equal(audit.trim(), "[]");
});

test("two points written close together both appear", async () => {
  addPoint("w-proj", "first-fresh");
  await sleep(300);
  addPoint("w-proj", "second-fresh");
  let body = "";
  for (let i = 0; i < 40 && !body.includes("second-fresh"); i++) { await sleep(100); body = (await raw("GET", "/frag/needs", H())).body; }
  assert.ok(body.includes("first-fresh") && body.includes("second-fresh"), "a change was lost by the refresh throttle");
});

test("task buttons match the web rules and each offered button applies", async () => {
  const page = (await raw("GET", "/project/w-proj", H())).body;
  const tasks = JSON.parse(py(`from factory.core import db\nprint(json.dumps([dict(r) for r in db.connect().execute("SELECT id, status FROM tasks WHERE project='w-proj'")]))`));
  for (const t of tasks) {
    for (const action of ["requeue", "cancel"] as const) {
      const shown = page.includes(`data-action="${action}" data-task="${t.id}"`);
      assert.equal(shown, (WEB_TASK as any)[action].includes(t.status), `${action} on ${t.status}`);
    }
  }
  const failed = tasks.find((t: any) => t.status === "failed");
  assert.equal((await act("requeue", { task: failed.id, reason: "r" })).status, "applied");
  const held = tasks.find((t: any) => t.status === "hold");
  assert.equal((await act("cancel", { task: held.id, reason: "r" })).status, "applied");
});

test("remarks from the web", async () => {
  assert.equal((await act("remark", { page: "spec", anchor: "#build", quote: "q", body: "make it --writer=evil bigger" })).status, "applied");
  const r = JSON.parse(py(`from factory.core import db\nprint(json.dumps(dict(db.connect().execute("SELECT body, writer FROM remarks ORDER BY id DESC LIMIT 1").fetchone())))`));
  assert.deepEqual(r, { body: "make it --writer=evil bigger", writer: "owner:web" });
});

test("terminal-only actions are refused and journaled", async () => {
  for (const action of ["sign", "freeze", "spawn", "restore", "advance", "decide", "enqueue", "finish"]) {
    const r = await post("/api/action", { action, args: {}, request: crypto.randomUUID() });
    assert.equal(r.status, 400, action);
  }
  assert.ok(journal().includes('"action":"sign"'));
  assert.equal((await post("/api/action", { action: "stop", args: {}, request: "1; rm -rf /" })).status, 400);
});

test("stop works while the view is broken, other writes wait", async () => {
  srv.pages.viewError = "simulated view failure";
  const s = await act("stop", { reason: "view broken" });
  assert.equal(s.status, "applied");
  srv.pages.viewError = "simulated view failure";   // the server retries the view, so set the error again
  const p = await post("/api/action", { action: "pause", args: { project: "w-proj", reason: "r" }, request: crypto.randomUUID() });
  assert.equal(p.status, 503);
  srv.pages.viewError = "";
  assert.equal((await act("resume", { reason: "ok" })).status, "applied");
  py(`from factory.core import db\ndb.connect().execute("UPDATE projects SET status='active' WHERE id='w-proj'")`);
});

test("a fake run appears on the page within 2 s", async () => {
  py(`from factory.core import db\nc = db.connect()\nc.execute("UPDATE tasks SET status='cancelled' WHERE project='w-proj' AND status IN ('queued','ready','failed','hold','quarantine')")
c.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('w-proj','critic','0-question','{}',?)", (time.time(),))`);
  spawn(join(ROOT, "bin-factory"), ["work", "--max", "1", "--project", "w-proj"], { env: { ...process.env, FAKE_SCENARIO: "critic_ok" }, stdio: "ignore" });
  let seen = false;
  for (let i = 0; i < 80 && !seen; i++) {
    const runId = py(`from factory.core import db\nr = db.connect().execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='w-proj' ORDER BY u.started DESC LIMIT 1").fetchone()\nprint(r[0] if r else "")`).trim();
    if (runId) {
      const t1 = Date.now();
      while (Date.now() - t1 < 2000 && !seen) {
        seen = (await raw("GET", "/frag/runs", H())).body.includes(runId);
        if (!seen) await sleep(100);
      }
      break;
    }
    await sleep(250);
  }
  assert.ok(seen, "the run did not appear within 2 s of being written");
  // the run page shows agent-written tool targets as inert text
  const runId = py(`from factory.core import db\nprint(db.connect().execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='w-proj' ORDER BY u.started DESC LIMIT 1").fetchone()[0])`).trim();
  const canary = join(process.env.FACTORY_STATE!, "runs", runId, "canary.log");
  writeFileSync(canary, readFileSync(canary, "utf8") + JSON.stringify({ tool: "Read", target: "<script>alert(2)</script>", decision: "allow" }) + "\n");
  const page = (await raw("GET", `/run/${runId}`, H())).body;
  assert.ok(!page.includes("<script>alert(2)</script>") && page.includes("&lt;script&gt;alert(2)"));
});

test("pilot: a second one is refused, a broken binary is an error and the server lives", async () => {
  const holder = spawn("/usr/bin/python3", ["-c", `import fcntl, time; f = open(${JSON.stringify(join(process.env.FACTORY_STATE!, "pilot.lock"))}, "w"); fcntl.flock(f, fcntl.LOCK_EX); time.sleep(8)`], { stdio: "ignore" });
  await sleep(400);
  assert.equal((await act("pilot")).status, "refused");
  holder.kill();
  const broken = { ...loadConfig(), factoryBin: join(TMP, "no-such-factory") };
  const r = await factory.run(broken, "pilot", {}, crypto.randomUUID());
  assert.equal(r.status, "error");
  assert.equal((await raw("GET", "/", H())).status, 200);
});

test("a web-started pilot runs a queued task with the fake claude", async () => {
  py(`from factory.core import db\nc = db.connect()\nc.execute("UPDATE projects SET status='active' WHERE id='w-proj'")
c.execute("UPDATE tasks SET status='cancelled' WHERE project='w-proj' AND status IN ('queued','ready','failed','hold','quarantine')")
c.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('w-proj','critic','0-question','{}',?)", (time.time(),))`);
  process.env.FAKE_SCENARIO = "critic_ok";
  const r = await act("pilot");
  delete process.env.FAKE_SCENARIO;
  assert.ok(["applied"].includes(r.status) || (r.status === "applied"), JSON.stringify(r));
  let st = "";
  for (let i = 0; i < 120 && st !== "done"; i++) {
    await sleep(250);
    st = py(`from factory.core import db\nprint(db.connect().execute("SELECT status FROM tasks WHERE project='w-proj' ORDER BY id DESC LIMIT 1").fetchone()[0])`).trim();
  }
  const log = readFileSync(join(process.env.FACTORY_STATE!, "control", "pilot.log"), "utf8");
  assert.equal(st, "done", "pilot log:\n" + log.slice(-1500));
});

test("the server starts through a symlinked path", async () => {
  const { symlinkSync } = await import("node:fs");
  const link = join(TMP, "cp-link");
  symlinkSync(join(ROOT, "cp"), link);
  const port = PORT + 1;
  const child = spawn(process.execPath, [join(link, "server.ts")], { env: { ...process.env, FACTORY_CP_PORT: String(port) }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "";
  child.stdout.on("data", (c) => (out += c));
  for (let i = 0; i < 40 && !out.includes("control plane on"); i++) await sleep(100);
  child.kill();
  assert.match(out, /control plane on http:\/\/factory\.localhost/);
});

test("the page script uses nothing that plain http on the tailnet lacks", async () => {
  // crypto.randomUUID, crypto.subtle and navigator.clipboard exist only on https and localhost
  const { readFileSync: read } = await import("node:fs");
  for (const f of ["app.js", "floor.js"]) {
    const code = read(new URL(`../static/${f}`, import.meta.url), "utf8").replace(/\/\/.*$/gm, "");
    assert.ok(!/randomUUID|crypto\.subtle|navigator\.clipboard/.test(code), f);
  }
});
