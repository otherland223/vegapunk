// Control plane steps 3 and 4 (pass criteria and review fixes): login, own host name, CSRF,
// read path, live updates without lost changes, inert agent text, the spec page without actions, writes through
// the CLI with request ids, second clicks, refusals in the journal, task buttons, stop during a view error,
// terminal-only refusals, the pilot. Run: node --test cp/test/server.test.ts (factory repo root). Fake claude, no cost.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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
process.env.FACTORY_TEST_PROCESS = "1";   // the core refuses a real state folder and a real claude
process.env.FACTORY_CP_CONFIG = join(TMP, "cpconf");
process.env.FACTORY_CP_PORT = String(PORT);
process.env.FACTORY_BIN = join(ROOT, "bin", "factory");
process.env.FACTORY_SPEC = join(TMP, "spec.html");
process.env.FACTORY_CP_VIEWS = join(ROOT, "cp", "test");   // the example views, a good one and a bad one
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

// agent: false: a connection kept open is closed by the server while a long command blocks this process
function raw(method: string, path: string, headers: Record<string, string>, body = ""): Promise<{ status: number; body: string; headers: any }> {
  return new Promise((resolve, reject) => {
    const r = httpRequest({ agent: false, host: "127.0.0.1", port: PORT, method, path, headers }, (res) => {
      let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => resolve({ status: res.statusCode!, body: b, headers: res.headers }));
    });
    r.on("error", reject); r.end(body);
  });
}
const H = () => ({ Cookie: cookie, Host: HOST });
const JSONH = { "Content-Type": "application/json", Origin: ORIGIN, "X-Factory-CP": "1" };
const post = (path: string, obj: unknown) => raw("POST", path, { ...H(), ...JSONH }, typeof obj === "string" ? obj : JSON.stringify(obj));
const act = async (action: string, args: Record<string, unknown> = {}, request: string = crypto.randomUUID()) =>
  JSON.parse((await post("/api/action", { action, args, request, shown: { study: args.project } })).body);
// an answer as the page sends it: the study and the text of the question that were on the page
const sees = (record: string) => JSON.parse(py(`from factory.core import db, owner_actions\nr = db.connect().execute("SELECT project, body FROM records WHERE id=${record}").fetchone()\nprint(json.dumps({"study": r["project"], "sha": owner_actions.body_sha(r["body"])}))`));
const answer = async (record: string, choice: string, request: string = crypto.randomUUID(), other: any = {}) => {
  const s = { ...sees(record), ...other }, r = await post("/api/action", { action: "answer", args: { record, choice, body_sha: s.sha }, shown: { study: s.study }, request });
  return { code: r.status, ...JSON.parse(r.body) };
};
const answers = (record: string) => Number(py(`from factory.core import db\nprint(db.connect().execute("SELECT COUNT(*) FROM decisions WHERE record=${record}").fetchone()[0])`));
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));
// wait for a condition, never for a time: on a busy computer everything takes longer. Two minutes only end a test that hangs.
async function when(ok: () => unknown, what: string) { for (const end = Date.now() + 120000; Date.now() < end; await sleep(50)) if (await ok()) return; assert.fail("never: " + what); }
const shows = (text: string) => when(async () => (await raw("GET", "/frag/side/w-proj", H())).body.includes(text), text);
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
  await when(() => srv.server.listening && srv.pages.main.lastGood, "the first reading");
});
after(async () => { await srv.close(); });
process.on("exit", () => rmSync(TMP, { recursive: true, force: true, maxRetries: 3 }));   // 340 MB each time: 34 of them once filled the disk

test("a question shows what it holds up, what each choice does, the recommendation and what happens without an answer", async () => {
  const { Pages } = await import("../lib/pages.ts");
  const draw = (pt: any): string => (Pages.prototype as any).plainPoint.call({ fac: () => "", direction: () => "", mute: (_m: any, h: string) => h, ceiling: (Pages.prototype as any).ceiling, advice: (Pages.prototype as any).advice }, {}, { live: true, record: 1, short: "s", question: "q", ...pt }, "", "k");
  const now = draw({ options: ["go", "stop"], default: "stop", blocks: "Stage 5", effects: { go: "It runs <b>", stop: "It ends" }, recommendation: "go", reason: "It is cheap.", if_nothing: "It waits." });
  for (const s of ["Holds up: Stage 5", "<dt>go</dt><dd>It runs &lt;b&gt;</dd>", "Recommendation: <b>go</b>. It is cheap.", "If you do nothing: It waits."]) assert.ok(now.includes(s), s);
  assert.match(now, /data-choice="go"[^>]*class="go"/); assert.ok(!now.includes("would choose"));
  assert.ok(draw({ options: ["go", "stop"], blocks: "x", recommendation: "", reason: "Only you know.", if_nothing: "y" }).includes("No recommendation. Only you know."));
  assert.ok(draw({ options: ["go", "stop"], default: "stop" }).includes("The factory would choose: stop"));   // an older question
});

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
  for (const r of [await raw("GET", "/", H()), pid, await raw("GET", "/frag/questions", H())]) {
    assert.equal(r.status, 200);
    assert.ok(!r.body.includes("<script>alert(1)</script>"));
    assert.ok(!r.body.includes("<form action=x>"));
    assert.ok(!r.body.includes("onerror=alert(1)>"));
  }
  assert.match((await raw("GET", "/", H())).headers["content-security-policy"], /script-src 'self'/);
  assert.match(pid.body, /Web &lt;b&gt;test&lt;\/b&gt; project/);
});

test("the drawing and its picture need a session, and the picture has no title and no link", async () => {
  for (const p of ["/frag/view/plain-view", "/factory.svg", "/views", "/views.css", "/frag/views", "/frag/shot/plain-view", "/frag/side/w-proj", "/studies", "/static/app.js", "/static/pick.js"]) assert.equal((await raw("GET", p, { Host: HOST })).status, 401);
  const r = await raw("GET", "/frag/view/plain-view", H()), x = await raw("GET", "/factory.svg?view=plain-view", H()), c = await raw("GET", "/frag/side/w-proj", H());
  assert.ok(r.status === 200 && r.body.includes('class="view-plain-view"'));
  assert.match(x.headers["content-type"], /image\/svg\+xml/); assert.ok(x.body.includes('width="2400" height="1350"') && !/<a |Web &lt;b/.test(x.body));
  assert.match(c.body, /Web &lt;b&gt;test&lt;\/b&gt; project/);
  for (const p of ["/frag/side/level:nope", "/frag/side/..%2f", "/frag/cell/r/none/0", "/frag/floor3d", "/frag/iso", "/frag/view/nope", "/frag/view/constructor", "/frag/wheel", "/static/wheel.css", "/static/iso.js", "/static/looks.js"]) assert.equal((await raw("GET", p, H())).status, 404, p);
  assert.ok(x.headers["content-security-policy"]!.includes("font-src 'self' data:") && x.body.includes("url(data:font/woff2;base64,") && !x.body.includes("/static/")); assert.ok(!String(r.headers["content-security-policy"]).includes("font-src"));
  const night = (await raw("GET", "/factory.svg?theme=dark&view=plain-view", H())).body; assert.ok(night.includes('data-theme="dark"') && !x.body.includes('data-theme="dark"'));
  for (const p of ["tokens.css", "draw.css", "style.css", "theme.js"]) assert.equal((await raw("GET", `/static/${p}`, { Host: HOST })).status, 200, p);   // the login page needs them
  const font = await raw("GET", "/static/fonts/bricolage-grotesque-wght.woff2", { Host: HOST }); assert.equal(font.headers["content-type"], "font/woff2");
  const other = (path: string, c: string) => raw("GET", path, { ...H(), Cookie: `${H().Cookie || ""}; ${c}` }), kept = await other("/", "cp_view=plain-view; cp_tabs=plain-view.bad-view"), odd = await other("/", "cp_view=%3Cscript%3E; cp_tabs=%3Cscript%3E");
  assert.match(kept.body, /data-first="plain-view"/); assert.match(kept.body, /Bad example is left out/); assert.ok(!/data-v="bad-view"/.test(kept.body) && kept.body.includes('data-v="questions"')); assert.ok(odd.status === 200 && !odd.body.includes("cript%3E"), "a choice that is no view falls back");
  const cat = (await other("/views", "cp_view=plain-view")).body; assert.match(cat, /data-use="plain-view" aria-pressed="true"/); assert.ok(cat.includes('data-shot="/frag/shot/plain-view"') && !cat.includes("<svg viewBox") && /Left out[^]*Bad example/.test(cat), "the page draws no preview itself and names what is left out");
  assert.match((await raw("GET", "/frag/shot/plain-view", H())).body, /<svg viewBox/); assert.match((await raw("GET", "/frag/shot/bad-view", H())).body, /Left out/); assert.equal((await raw("GET", "/frag/shot/nope", H())).status, 404); assert.match((await raw("GET", "/views.css", H())).body, /^\.view-/m);
  const home = (await raw("GET", "/", H())).body;
  assert.ok(home.includes('href="/project/w-proj"') && !/<script(?! src="\/static\/| type="application\/json")/.test(home));
  for (const p of ["/floor", "/datasets"]) assert.equal((await raw("GET", p, H())).headers.location, "/");
  for (const p of ["/studies", "/results", "/notes"]) assert.equal((await raw("GET", p, H())).status, 200);
  assert.equal((await raw("GET", "/report/w-proj", H())).headers.location, "/project/w-proj#report");   // the report moved to the study page
  for (const p of ["/study/none", "/study/__proto__", "/chart/w-proj/x.png", "/chart/w-proj/..%2f..%2fledger.sqlite", "/chart/none/x.png"]) assert.equal((await raw("GET", p, H())).status, 404);
  assert.equal((await raw("GET", "/chart/w-proj/x.png", { Host: HOST })).status, 401);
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
  const from = Date.now(); assert.equal((await answer(rec, "yes", request)).status, "applied"); const took = Date.now() - from;
  assert.ok(!(await raw("GET", "/frag/side/w-proj", H())).body.includes(`data-record="${rec}"`), "the answered question is gone from the first page after the answer");
  if (took < 5000) assert.ok(!srv.pages.main.views.points.points.some((p: any) => String(p.record) === rec), "and the factory was read again before the owner was told so");   // the server waits 5 s for that reading, no longer
  assert.equal((await answer(rec, "yes", request)).status, "already");
  const rows = JSON.parse(py(`from factory.core import db\nprint(json.dumps([dict(r) for r in db.connect().execute("SELECT writer, source, request FROM decisions WHERE record=${rec}")]))`));
  assert.deepEqual(rows, [{ writer: "owner:web", source: "control-plane", request }]);
  assert.ok(journal().includes(request));
  const audit = py(`from factory.core import db, audit\nprint(json.dumps([k for k, m in audit.run(db.connect())[0] if k in ("journal", "web-terminal-only", "answer")]))`);
  assert.equal(audit.trim(), "[]");
});

test("an answer counts only for the study and the text that the page showed", async () => {
  const rec = addPoint("w-proj", "which text");
  await shows("which text");
  for (const [other, status, why] of [[{ sha: "" }, "refused", /did not say/], [{ sha: undefined }, "refused", /did not say/], [{ study: undefined }, "refused", /did not say/], [{ sha: "0".repeat(64) }, "conflict", /text of the question/], [{ study: "a-proj" }, "conflict", /another study/]] as [any, string, RegExp][]) {
    const r = await answer(rec, "yes", crypto.randomUUID(), other);
    assert.equal(r.status, status, JSON.stringify(other)); assert.match(r.why, why);
  }
  assert.equal(answers(rec), 0);
  assert.equal((await answer(rec, "yes")).status, "applied"); assert.equal(answers(rec), 1);
});

test("an answered question is hidden also while an older reading still lists it", async () => {
  const rec = addPoint("w-proj", "answered but listed"), m = srv.pages.main, side = async () => (await raw("GET", "/frag/side/w-proj", H())).body;
  await shows("answered but listed");
  const before = m.views; assert.equal((await answer(rec, "yes")).status, "applied"); const after = m.views;
  try { m.views = before; assert.ok(before.points.points.some((p: any) => String(p.record) === rec)); assert.ok(!(await side()).includes(`data-record="${rec}"`)); } finally { m.views = after; }
});

test("a start counts only for the study that the page showed", async () => {
  const args = { project: "w-proj", item: `design:x-main:${"a".repeat(64)}`, typed: "w-proj" };
  for (const shown of [{ study: "another" }, {}, undefined]) { const r = await post("/api/action", { action: "start", args, shown, request: crypto.randomUUID() }); assert.equal(r.status, 409); assert.match(JSON.parse(r.body).why, /another study than the one to start/); }
  assert.match((await act("start", args)).out.why, /no active experiment/, "the right study reaches the factory");
});

test("a ceiling reaches the factory as an amount of its own", async () => {
  const id = crypto.randomUUID(), argv = (ceiling: unknown) => factory.argvFor("answer", { record: "1", choice: "resume", note: "n", ceiling }, id);
  assert.ok(argv("45").includes("--ceiling=45") && argv("45.50").includes("--ceiling=45.50")); assert.ok(!argv(undefined).join(" ").includes("--ceiling"));
  for (const bad of ["45 --note=x", "-5", "1e9", "nan", "$45", "4,5"]) assert.throws(() => argv(bad), /amount in dollars/);
  const rec = addPoint("w-proj", "no money here"); await shows("no money here");
  const s = sees(rec), r = JSON.parse((await post("/api/action", { action: "answer", args: { record: rec, choice: "yes", body_sha: s.sha, ceiling: "45" }, shown: { study: s.study }, request: id })).body);
  assert.equal(r.status, "refused"); assert.match(r.out.why, /only with 'resume'/); assert.equal(answers(rec), 0);
});

test("a command that breaks still says why", async () => {
  const bin = join(TMP, "breaks"); writeFileSync(bin, "#!/bin/sh\necho Traceback >&2\necho 'ValueError: the ceiling is below the spend' >&2\nexit 1\n", { mode: 0o755 });
  assert.equal((await factory.run({ ...loadConfig(), factoryBin: bin }, "requeue", { task: "1" }, crypto.randomUUID())).out.why, "ValueError: the ceiling is below the spend");
  writeFileSync(bin, "#!/bin/sh\nexit 4\n", { mode: 0o755 });
  assert.match((await factory.run({ ...loadConfig(), factoryBin: bin }, "requeue", { task: "1" }, crypto.randomUUID())).out.why, /gave no reason/);
});

test("a factory that cannot be read: not known, the last state with its time, no answer", async () => {
  addPoint("w-proj", "still asked");
  await shows("still asked");
  const m = srv.pages.main, bin = m.cfg.factoryBin, broken = join(TMP, "breaks"); writeFileSync(broken, "#!/bin/sh\necho gone >&2\nexit 1\n", { mode: 0o755 });
  const before = m.cards().length; m.cfg.factoryBin = broken; addPoint("w-proj", "never read");
  try {
    await when(() => m.viewError, "the view breaks");
    assert.ok(m.viewError); assert.equal(m.cards().length, before, "no question vanishes");
    const page = (await raw("GET", "/?study=w-proj", H())).body, side = (await raw("GET", "/frag/side/w-proj", H())).body, status = (await raw("GET", "/frag/status", H())).body;
    assert.match(page, /is not known\.<\/b> It cannot be read now\. What stands here is its last known state, from [^.]+\d/);
    assert.match(status, /State not known\. Last read .+ ago/); assert.ok(!/needs? you/.test(status));
    assert.ok(side.includes("still asked"));
    for (const p of ["/", "/studies", "/notes", "/project/w-proj", "/frag/side/w-proj"]) assert.deepEqual([...(await raw("GET", p, H())).body.matchAll(/data-action="(\w+)"/g)].map((x) => x[1]).filter((a) => a !== "stop"), [], p);
  } finally { m.cfg.factoryBin = bin; }
  await when(() => !m.viewError, "the view is back");
  assert.match((await raw("GET", "/frag/side/w-proj", H())).body, /data-action="answer"/);
});

test("two points written close together both appear", async () => {
  addPoint("w-proj", "first-fresh");
  await sleep(300);
  addPoint("w-proj", "second-fresh");
  let body = "";
  await when(async () => (body = (await raw("GET", "/frag/side/w-proj", H())).body).includes("second-fresh"), "second-fresh");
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
  srv.pages.main.viewError = "simulated view failure";
  const s = await act("stop", { reason: "view broken" });
  assert.equal(s.status, "applied");
  srv.pages.main.viewError = "simulated view failure";   // the server retries the view, so set the error again
  const p = await post("/api/action", { action: "pause", args: { project: "w-proj", reason: "r" }, request: crypto.randomUUID() });
  assert.equal(p.status, 503);
  srv.pages.main.viewError = "";
  assert.equal((await act("resume", { reason: "ok" })).status, "applied");
  py(`from factory.core import db\ndb.connect().execute("UPDATE projects SET status='active' WHERE id='w-proj'")`);
});

test("a fake run appears on the page without a reload of the server", async () => {
  py(`from factory.core import db\nc = db.connect()\nc.execute("UPDATE tasks SET status='cancelled' WHERE project='w-proj' AND status IN ('queued','ready','failed','hold','quarantine')")
c.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('w-proj','critic','0-question','{}',?)", (time.time(),))`);
  spawn(join(ROOT, "bin", "factory"), ["work", "--max", "1", "--project", "w-proj"], { env: { ...process.env, FAKE_SCENARIO: "critic_ok" }, stdio: "ignore" });
  let id = ""; const written = () => (id = py(`from factory.core import db\nr = db.connect().execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='w-proj' ORDER BY u.started DESC LIMIT 1").fetchone()\nprint(r[0] if r else "")`).trim());
  await when(written, "the run starts"); await when(async () => (await raw("GET", "/frag/project/w-proj/more", H())).body.includes(id), "the run on the page");
  // the run page shows agent-written tool targets as inert text
  const runId = py(`from factory.core import db\nprint(db.connect().execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='w-proj' ORDER BY u.started DESC LIMIT 1").fetchone()[0])`).trim();
  const canary = join(process.env.FACTORY_STATE!, "runs", runId, "canary.log");
  await when(() => existsSync(canary), "the first tool call");   // the page can show the run before its first tool call
  writeFileSync(canary, readFileSync(canary, "utf8") + JSON.stringify({ tool: "Read", target: "<script>alert(2)</script>", decision: "allow" }) + "\n");
  const page = (await raw("GET", `/run/${runId}`, H())).body;
  assert.ok(!page.includes("<script>alert(2)</script>") && page.includes("&lt;script&gt;alert(2)"));
});

test("without settings the command is the one of this repository, and no specification is no error", () => {
  const keep = { bin: process.env.FACTORY_BIN, spec: process.env.FACTORY_SPEC };
  delete process.env.FACTORY_BIN;
  delete process.env.FACTORY_SPEC;
  const c = loadConfig();
  Object.assign(process.env, { FACTORY_BIN: keep.bin, FACTORY_SPEC: keep.spec });
  assert.equal(c.factoryBin, join(ROOT, "bin", "factory"));
  assert.equal(c.spec, "");
  const before = srv.pages.main.cfg.spec;
  srv.pages.main.cfg.spec = "";
  assert.match(srv.pages.spec(), /No specification is set/);
  srv.pages.main.cfg.spec = before;
});

test("pilot: a second one is refused, a broken binary is an error and the server lives", async () => {
  const holder = spawn("/usr/bin/python3", ["-c", `import fcntl, time; f = open(${JSON.stringify(join(process.env.FACTORY_STATE!, "pilot.lock"))}, "w"); fcntl.flock(f, fcntl.LOCK_EX); print("held", flush=True); time.sleep(60)`], { stdio: ["ignore", "pipe", "ignore"] });
  await new Promise((r) => holder.stdout!.once("data", r));
  assert.equal((await act("pilot")).status, "refused");
  // a busy computer: the command needs longer than any fixed time before it is refused
  const slow = join(TMP, "slow"); writeFileSync(slow, `#!/bin/sh\nsleep 5\nexec "${process.env.FACTORY_BIN}" "$@"\n`, { mode: 0o755 });
  assert.equal((await factory.run({ ...loadConfig(), factoryBin: slow }, "pilot", {}, crypto.randomUUID())).status, "refused");
  holder.kill();
  const broken = { ...loadConfig(), factoryBin: join(TMP, "no-such-factory") };
  const r = await factory.run(broken, "pilot", {}, crypto.randomUUID());
  assert.equal(r.status, "error");
  assert.equal((await raw("GET", "/", H())).status, 200);
});

test("starting a main study: the plan and the typed name reach the factory as values, never as options", async () => {
  const item = `design:x-main:${"a".repeat(64)}`, id = crypto.randomUUID();
  const argv = factory.argvFor("start", { project: "x", item, typed: "--force" }, id);
  assert.deepEqual(argv.slice(-4), ["--", "x", "x-main", "a".repeat(64)]);
  assert.ok(argv.includes("--confirm=--force") && argv.includes("--limit=50"));
  assert.deepEqual(factory.argvFor("pilot", { project: "x" }, id).at(-1), "--project=x");
  for (const bad of [{ project: "../x", item }, { project: "x", item: "design:x:1" }, { project: "x" }]) assert.throws(() => factory.argvFor("start", bad, id));
  assert.throws(() => factory.argvFor("pilot", { project: "-x y" }, id));
  assert.throws(() => factory.argvFor("sign", { project: "x" }, id), /not allowed/);
  const r = await act("start", { project: "w-proj", item, typed: "w-proj" });
  assert.equal(r.status, "refused");
  assert.match(r.out.why, /no active experiment/);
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
  const lives = () => { try { process.kill(r.out.pid, 0); return true; } catch { return false; } };   // it first builds the analysis environment, which takes minutes on a busy computer
  for (let last = false; st !== "done" && !last; ) {
    last = !lives(); await sleep(250);
    st = py(`from factory.core import db\nprint(db.connect().execute("SELECT status FROM tasks WHERE project='w-proj' ORDER BY id DESC LIMIT 1").fetchone()[0])`).trim();
  }
  const log = readFileSync(join(process.env.FACTORY_STATE!, "control", "pilot.log"), "utf8");
  assert.equal(st, "done", "pilot log:\n" + log.slice(-1500));
});

test("a second factory: its own ledger, its own answers, stop reaches both", async () => {
  const st2 = join(TMP, "state2"), { DatabaseSync } = await import("node:sqlite");
  const py2 = (code: string) => execFileSync("/usr/bin/python3", ["-c", `import sys, json, time; sys.path.insert(0, ${JSON.stringify(ROOT)})\n` + code], { env: { ...process.env, FACTORY_STATE: st2 }, encoding: "utf8" });
  py2(`from factory.core import db\nfrom factory import cli\nc = db.connect()\ncli.cmd_project(c, "z-proj", "Second", "labZ", "0-question", "exploratory", "charter")
for i in range(3):
    c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('z-proj','interaction_point','0-question',?,'runner',?)",
              (json.dumps({"action": "round_limit", "blocking": True, "stage": "0-question", "short": "same", "question": "Same?", "options": ["yes", "no"]}), time.time()))`);
  const cfg = { ...loadConfig(), port: PORT + 3, extra: [{ name: "second", state: st2, bin: process.env.FACTORY_BIN! }, { name: "gone", state: join(TMP, "nowhere"), bin: "/x" }] };
  const two: any = start(cfg);
  try {
    await when(() => two.pages.models.every((m: any) => m.lastRead), "both are read");
    assert.deepEqual(two.pages.models.map((m: any) => m.cfg.name), ["main", "second"]);
    const h = { Cookie: `cp_session=${"b".repeat(64)}`, Host: `factory.localhost:${PORT + 3}`, "Content-Type": "application/json", Origin: `http://factory.localhost:${PORT + 3}`, "X-Factory-CP": "1" };
    two.sessions.set("b".repeat(64), Date.now() / 1000);
    const send = (body: any): Promise<any> => new Promise((ok) => { const r = httpRequest({ agent: false, host: "127.0.0.1", port: PORT + 3, method: "POST", path: "/api/action", headers: h }, (res) => { let b = ""; res.on("data", (c) => (b += c)); res.on("end", () => ok(JSON.parse(b))); }); r.end(JSON.stringify({ request: crypto.randomUUID(), ...body })); });
    const db = new DatabaseSync(join(st2, "ledger.sqlite"), { readOnly: true }), ids = (db.prepare("SELECT id FROM records WHERE kind='interaction_point' ORDER BY id").all() as any[]).map((r) => r.id);
    assert.deepEqual(two.pages.models[1].cards().map((c: any) => [c.point.record, c.repeats]), [[ids[2], []]], "one card, and the research pack would ask again for each closed copy");
    two.pages.models[1].views.overview.pack = "software";   // this pack closes a copy without an effect
    const card = two.pages.models[1].cards()[0];
    assert.equal(card.point.record, ids[2]);
    assert.deepEqual([...card.repeats].sort(), [ids[0], ids[1]], "three copies of one question are one card");
    assert.equal((await send({ action: "answer", args: { record: ids[2], choice: "yes" } })).status, "refused", "record numbers repeat between ledgers, so it must say which one");
    assert.equal((await send({ action: "answer", args: { record: ids[2], choice: "yes" }, factory: "nobody" })).status, "refused");
    const seen2 = { sha: card.point.body_sha, study: "z-proj" }, ask2 = { action: "answer", args: { record: ids[2], choice: "yes", body_sha: seen2.sha }, shown: { study: seen2.study }, factory: "second" };
    const main0 = py(`from factory.core import db\nprint(db.connect().execute("SELECT COUNT(*) FROM decisions").fetchone()[0])`);
    assert.equal((await send(ask2)).status, "applied");
    const bodies = (db.prepare("SELECT body FROM records WHERE kind='interaction_point' ORDER BY id").all() as any[]).map((r) => JSON.parse(r.body)).slice(0, 3);
    assert.deepEqual(bodies.map((b) => b.status), ["applied", "applied", "applied"]);
    assert.match(bodies[0].answer, /^other: the same question/);
    assert.equal(py(`from factory.core import db\nprint(db.connect().execute("SELECT COUNT(*) FROM decisions").fetchone()[0])`), main0, "nothing was written to the first ledger");
    assert.equal((await send({ action: "stop", args: { reason: "both" } })).status, "applied");
    const { existsSync } = await import("node:fs");
    assert.ok(existsSync(join(st2, "STOP")) && existsSync(join(process.env.FACTORY_STATE!, "STOP")));
    assert.equal((await send({ action: "resume", args: { reason: "both" } })).status, "applied");
    assert.ok(!existsSync(join(st2, "STOP")) && !existsSync(join(process.env.FACTORY_STATE!, "STOP")));
    const item = `design:x-main:${"a".repeat(64)}`;
    assert.equal((await send({ action: "later", args: { item }, factory: "second" })).status, "applied");
    assert.ok(two.pages.models[1].later()[item]);
    assert.equal((await send({ action: "back", args: { item }, factory: "second" })).status, "applied");
    assert.deepEqual(two.pages.models[1].later(), {});
    assert.equal((await send({ action: "later", args: { item: "../../x" } })).status, "refused");
    db.close();
  } finally { await two.close(); }
});

test("the server starts through a symlinked path", async () => {
  const { symlinkSync } = await import("node:fs");
  const link = join(TMP, "cp-link");
  symlinkSync(join(ROOT, "cp"), link);
  const port = PORT + 1;
  const child = spawn(process.execPath, [join(link, "server.ts")], { env: { ...process.env, FACTORY_CP_PORT: String(port) }, stdio: ["ignore", "pipe", "pipe"] });
  let out = "";
  child.stdout.on("data", (c) => (out += c));
  await when(() => out.includes("control plane on"), "the server starts");   // it starts in under a second, but not on a busy computer
  child.kill();
  assert.match(out, /control plane on http:\/\/factory\.localhost/);
});

test("the page script uses nothing that plain http in a private network lacks", async () => {
  // crypto.randomUUID, crypto.subtle and navigator.clipboard exist only on https and localhost
  const { readFileSync: read } = await import("node:fs");
  for (const f of ["app.js", "pick.js", "theme.js"]) {
    const code = read(new URL(`../static/${f}`, import.meta.url), "utf8").replace(/\/\/.*$/gm, "");
    assert.ok(!/randomUUID|crypto\.subtle|navigator\.clipboard/.test(code), f);
  }
});
