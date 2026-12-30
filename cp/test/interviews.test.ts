// @relation(SF-INT-002, SF-INT-014, scope=file)
// The talks with an expert, from the request to the withdrawn card: against a throwaway factory with its real command, and in a real browser.
// The private link must stay in the one answer that made it. Every text of a team or an expert must stay text.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync, type ChildProcess } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", ".."), TMP = mkdtempSync(join(tmpdir(), "factory-cptalks-")), PORT = 21000 + Math.floor(Math.random() * 2000), BASE = `http://factory.localhost:${PORT}`, STATE = join(TMP, "state");
const ms = join(homedir(), ".cache", "ms-playwright"), found = existsSync(ms) ? readdirSync(ms).filter((d) => /^chromium-\d+$/.test(d)).flatMap((d) => ["chrome-linux64", "chrome-linux"].map((x) => join(ms, d, x, "chrome"))) : [];
const CHROME = [process.env.FACTORY_CHROME || "", ...found, "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && existsSync(p)), skip = CHROME || process.env.CI ? false : "no Chromium here";
Object.assign(process.env, { FACTORY_TEST_PROCESS: "1", FACTORY_STATE: STATE, FACTORY_CP_CONFIG: join(TMP, "conf"), FACTORY_CP_PORT: String(PORT), FACTORY_BIN: join(ROOT, "bin", "factory-sw"), FACTORY_SPEC: join(TMP, "none.html"), FACTORY_CP_INTERVIEWS: "https://talk.example" });
for (const k of ["FACTORY_RUN_ID", "FACTORY_CHANNEL"]) delete process.env[k];
const { CLAUDECODE: _, ...ENV } = process.env;   // the throwaway factory has an owner of its own
const py = (code: string) => execFileSync("/usr/bin/python3", ["-c", `import sys, json, time; sys.path.insert(0, ${JSON.stringify(ROOT)})\nfrom unittest import mock\nfrom factory.core import db, interviews as iv\nc = db.connect()\nproj = lambda p: c.execute("SELECT * FROM projects WHERE id=?", (p,)).fetchone()\n` + code], { env: ENV, encoding: "utf8" }).trim();
const sleep = (n: number) => new Promise((r) => setTimeout(r, n)), EVIL = `<img src=x onerror="window.hit=1"><script>window.hit=1</script>`;
async function when(ok: () => unknown, what: string) { for (const end = Date.now() + 120000; Date.now() < end; await sleep(50)) if (await ok()) return; assert.fail("never: " + what); }

// a project with one request. field and all texts come from an agent, so they hold markup
function project(id: string, field = "TLS", evil = ""): number {
  const repo = join(TMP, id); mkdirSync(join(repo, "docs"), { recursive: true });
  execFileSync("sh", ["-c", `cd "${repo}" && echo spec > docs/a.md && git init -q -b main && git config user.name t && git config user.email t@t && git add -A && git commit -qm init`]);
  return Number(py(`c.execute("INSERT INTO projects(id, pack, lab, title, stage, status, mode, repo, created) VALUES(?,?,?,?,?,?,?,?,?)", ("${id}", "software", "${id.replace(/\W/g, "")}", "Project ${id}", "1-design", "active", "exploratory", ${JSON.stringify(repo)}, time.time()))
e = ${JSON.stringify(evil)}
iv.switch_on(c, "${id}", "runner")
t = {"question": "Which version?" + e, "decides": "The settings" + e, "done_when": "One is named" + e, "assumption": "1.2 is enough" + e, "options": ["only 1.3" + e, "1.2 too"], "looked": [{"where": "RFC 9325" + e, "found": "both are allowed" + e}, {"where": "The brief", "found": "nothing"}]}
print(iv.request(c, proj("${id}"), None, None, "designer", {"field": ${JSON.stringify(field)}, "why": "The team does not know it" + e, "cost_if_wrong": "A new device" + e, "hold_stage": "1-design", "sources": ["docs/a.md"], "topics": [t]}))`));
}
const cards = (rid: number, evil = "") => py(`e = ${JSON.stringify(evil)}
with mock.patch.object(iv, "_told", return_value=""):
    if iv.get(c, ${rid})["status"] == "requested": assert iv.approve(c, ${rid}, "expert", "TLS engineer" + e[:40], 25, "en", [], "owner:test", "test")["status"] == "applied"
    iv.begin(c, ${rid}); k = dict(topic="T1", type="decision", strength="should", statement="Offer 1.3 only" + e, reason="Both ends are new" + e, holds_for="new devices" + e, not_for="", otherwise_when="", basis="experience", quotes=["Only 1.3" + e], referral="")
    iv.confirm(c, ${rid}, [k, dict(k, statement="Check the clock", strength="note")], "0" * 64, "TLS engineer")
    p = proj(iv.get(c, ${rid})["project"]); iv.use(c, p, "1-design", None, [{"card": "EC-01", "status": "follows", "where": "part 2" + e, "why": ""}, {"card": "EC-02", "status": "departs", "where": "", "why": "It has a battery" + e}])`);
const status = (rid: number) => JSON.parse(py(`b = iv.get(c, ${rid}); print(json.dumps({k: b[k] for k in ("status", "who", "role", "minutes", "language", "sources", "closed_because")}))`));

let srv: any, chrome: ChildProcess, ws: WebSocket, serial = 0, dialogs: string[] = [], reply: any = { accept: true }; const printed: string[] = [], waiting = new Map<number, (x: any) => void>();
for (const k of ["log", "error", "warn"] as const) { const real = console[k]; console[k] = (...a: any[]) => { printed.push(a.map(String).join(" ")); real(...a); }; }
const HEAD = { Cookie: `cp_session=${"c".repeat(64)}`, Host: `factory.localhost:${PORT}` };
async function web(path: string, body?: unknown) {
  const { request } = await import("node:http");
  return new Promise<{ status: number; body: string; headers: any }>((ok, no) => { const r = request({ agent: false, host: "127.0.0.1", port: PORT, path, method: body ? "POST" : "GET", headers: { ...HEAD, ...(body ? { "Content-Type": "application/json", Origin: BASE, "X-Factory-CP": "1" } : {}) } }, (x) => { let b = ""; x.on("data", (d) => (b += d)); x.on("end", () => ok({ status: x.statusCode!, body: b, headers: x.headers })); }); r.on("error", no); r.end(body ? JSON.stringify(body) : undefined); });
}
const act = async (action: string, study: string, args: any) => { const r = await web("/api/action", { action, args, shown: { study }, request: crypto.randomUUID() }); return { code: r.status, cache: r.headers["cache-control"], ...JSON.parse(r.body) }; };
const EXPERT = { who: "expert", role: "TLS engineer", minutes: "30", language: "de", files: "named" };
const send = (method: string, params: any = {}): Promise<any> => new Promise((ok) => { const id = ++serial; waiting.set(id, ok); ws.send(JSON.stringify({ id, method, params })); });
async function run(js: string): Promise<any> { const r = await send("Runtime.evaluate", { expression: `(async () => { ${js} })()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; }
const until = (js: string) => when(() => run(`return !!(${js})`).catch(() => false), js);
async function open(path: string) { await send("Page.navigate", { url: BASE + path }); await until(`location.href === ${JSON.stringify(BASE + path)} && document.readyState === "complete" && document.querySelector("#live.ok")`); }
// each file of the state folder, the ledger and its log included
function everywhere(dir = STATE): string[] { return readdirSync(dir, { withFileTypes: true }).flatMap((f) => f.isDirectory() ? everywhere(join(dir, f.name)) : f.isFile() ? [join(dir, f.name)] : []); }
function nowhere(token: string) { assert.match(token, /^[\w-]{40,}$/); const fs = [...everywhere(), ...(existsSync(join(TMP, "conf")) ? everywhere(join(TMP, "conf")) : [])]; assert.ok(fs.some((f) => f.endsWith("requests.jsonl")));
  // read by another process: SQLite loses its locks when the process that has the ledger open closes a file handle of it
  const r = spawnSync("grep", ["-rlaF", "--", token, ...fs], { encoding: "utf8" }); assert.equal(r.stdout, "", "the private link stands in a file"); assert.equal(r.status, 1); assert.ok(!printed.join("\n").includes(token), "the private link stands in the output of the server"); }

before(async () => {
  py("pass"); const { start } = await import("../server.ts"), { loadConfig } = await import("../lib/config.ts");
  srv = start(loadConfig()); srv.sessions.set("c".repeat(64), Date.now() / 1000); await when(() => srv.server.listening && srv.pages.main.lastGood, "the first reading");
  if (skip) return;
  chrome = spawn(CHROME!, ["--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${join(TMP, "chrome")}`, "--window-size=1440,1000", "about:blank"], { stdio: "ignore" });
  const f = join(TMP, "chrome", "DevToolsActivePort"); await when(() => existsSync(f) && readFileSync(f, "utf8").includes("\n"), "the browser");
  let page: any; await when(async () => (page = ((await (await fetch(`http://127.0.0.1:${readFileSync(f, "utf8").split("\n")[0]}/json`)).json()) as any[]).find((t) => t.type === "page")), "a tab");
  ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const d = JSON.parse(String(e.data)); if (d.id) { waiting.get(d.id)?.(d.result ?? { exceptionDetails: { text: d.error?.message } }); waiting.delete(d.id); } else if (d.method === "Page.javascriptDialogOpening") { dialogs.push(d.params.message); send("Page.handleJavaScriptDialog", reply); } };
  await send("Page.enable"); await send("Runtime.enable"); await send("Network.setCookie", { name: "cp_session", value: "c".repeat(64), url: BASE });
});
after(async () => { ws?.close(); if (chrome) { const gone = new Promise((r) => chrome.once("exit", r)); chrome.kill("SIGKILL"); await gone; } await srv?.close(); });
process.on("exit", () => rmSync(TMP, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }));

test("the commands of the page: only checked values, and nothing that reads as an option", async () => {
  const { argvFor } = await import("../lib/factory.ts"), id = crypto.randomUUID(), of = (a: string, x: any) => argvFor(a, x, id, "https://talk.example");
  const yes = of("approve", { record: "7", ...EXPERT }); for (const s of ["interview", "--who=expert", "--role=TLS engineer", "--time=30", "--language=de", "--base=https://talk.example", "--writer=owner:web", `--request=${id}`]) assert.ok(yes.includes(s), s);
  assert.deepEqual(yes.slice(-3), ["--", "approve", "7"]); assert.ok(!yes.includes("--no-files")); assert.ok(of("approve", { record: "7", ...EXPERT, files: "none" }).includes("--no-files"));
  assert.deepEqual(of("end", { record: "7", reason: "--x" }).slice(-4), ["--reason=--x", "--", "close", "7"]);
  for (const bad of [{ record: "x" }, { record: "7; ls" }, { who: "all" }, { role: " " }, { minutes: "1e3" }, { language: "deutsch" }, { files: "/etc" }]) assert.throws(() => of("approve", { record: "7", ...EXPERT, ...bad }), undefined, JSON.stringify(bad));
});

test("the request says what is missing, why, what the team knows and assumes, what waits and what goes on, with three choices", async () => {
  const rid = project("ask-a"); let h = ""; await when(async () => (h = (await web("/project/ask-a")).body).includes("Wants to talk to an expert: TLS"), "the request");
  for (const s of ["The team does not know it", "A new device", "Which version?", "1.2 is enough", "RFC 9325", "both are allowed", "The end of Design", "All other work", "docs/a.md", "Invite an expert", "Take it myself", "Go on without", "Stop the project instead"]) assert.ok(h.includes(s), s);
  const text = h.replace(/<(script|style)[\s\S]*?<\/\1>|<[^>]*>/g, " "); assert.ok(!/\b(gate|ledger)\b/i.test(text), text.match(/.{40}\b(gate|ledger)\b.{40}/i)?.[0]);
  assert.match((await web("/")).body, /data-study="ask-a"/); assert.equal((await act("end", "ask-a", { record: String(rid), reason: "not needed" })).status, "applied"); assert.equal(status(rid).status, "closed");
});

test("the private link comes back once and stands in no journal, no log, no page and no file", async () => {
  const rid = project("link-a"), r = await act("approve", "link-a", { record: String(rid), ...EXPERT }); assert.equal(r.status, "applied", JSON.stringify(r)); assert.match(r.cache, /no-store/);
  assert.match(r.out.link, /^https:\/\/talk\.example\/i\/#[\w-]{40,}$/); assert.ok(Math.abs(r.out.until - Date.now() / 1000 - 14 * 86400) < 120);
  assert.deepEqual(status(rid), { status: "approved", who: "expert", role: "TLS engineer", minutes: 30, language: "de", sources: ["docs/a.md"], closed_because: null });
  const again = await act("link", "link-a", { record: String(rid) }), look = await act("look", "link-a", { record: String(rid) }); assert.equal(again.status, "applied"); assert.equal(look.status, "applied"); assert.notEqual(again.out.link, r.out.link);
  // somebody pastes the link into a reason: the reason stays, but not the link
  const pasted = await act("end", "link-a", { record: String(rid), reason: `wrong person had ${r.out.link}` }); assert.equal(pasted.status, "applied");
  await when(async () => (await web("/project/link-a")).body.includes("<b>Closed</b>"), "the closed state");
  const journal = readFileSync(join(STATE, "control", "requests.jsonl"), "utf8"); assert.ok(journal.includes("(private link)")); assert.ok(journal.includes('"approve"'));
  for (const x of [r, again, look]) { const token = x.out.link.split("#")[1]; assert.ok(!journal.includes(token)); for (const p of ["/", "/project/link-a", "/frag/project/link-a/talks", "/log", "/notes"]) assert.ok(!(await web(p)).body.includes(token), p); }
  for (const x of [r, again, look]) nowhere(x.out.link.split("#")[1]);
  assert.ok(!(await web("/project/link-a")).body.includes("link_sha"));
});

test("an action needs the project it was shown on, a card needs a reason, and a talk that is over takes nothing", async () => {
  const rid = project("own-a"); project("own-b");
  assert.equal((await act("approve", "own-b", { record: String(rid), ...EXPERT })).code, 409); assert.equal((await act("approve", "own-a", { record: "999999", ...EXPERT })).code, 409); assert.equal(status(rid).status, "requested");
  assert.equal((await act("look", "own-a", { record: String(rid) })).status, "refused", "nobody was invited yet"); assert.equal((await act("ask", "own-a", { record: String(rid), text: "x" })).status, "refused");
  assert.equal((await act("approve", "own-a", { record: String(rid), ...EXPERT, role: "" })).status, "refused"); cards(rid);
  const card = Number(py(`print(iv.cards(c, "own-a")[0]["record"])`)); assert.equal((await act("withdraw", "own-a", { record: String(card), reason: " " })).code, 400); assert.equal((await act("withdraw", "own-b", { record: String(card), reason: "x" })).code, 409);
  assert.equal((await act("withdraw", "own-a", { record: String(card), reason: "The device changed" })).status, "applied");
  await when(async () => /<b>Withdrawn<\/b>: The device changed/.test((await web("/project/own-a")).body), "the withdrawn card");
});

test("the page reads the cards and their use as the core does", async () => {
  const rid = project("same-a"); cards(rid); const { said, talks } = await import("../lib/interviews.ts"); await when(() => said(srv.pages.main, "same-a").length === 2, "the cards");
  const core = JSON.parse(py(`print(json.dumps(iv.cards(c, "same-a", all=True)))`)), pick = (x: any) => ({ id: x.id, record: x.record, statement: x.statement, strength: x.strength, use: x.use.map((u: any) => [u.stage, u.status, u.where, u.why]) });
  assert.deepEqual(said(srv.pages.main, "same-a").map(pick), core.map(pick)); assert.ok(!("link_sha" in talks(srv.pages.main, "same-a")[0]));
});

test("an invitation of the team itself is told as one, and a mail that is tried again is no question to the owner", async () => {
  const { state, yours } = await import("../lib/interviews.ts"), at = Date.now() / 1000, talk = (invited: any, linked: boolean): any => ({ status: "approved", who: "expert", role: "TLS engineer", minutes: 25, language: "en", approved: at - 60, linked, link_until: at + 9e5, invited });
  assert.match(state(talk({ ok: true, at, reminder: true }, true), true), /Invited by the team<.*They got a reminder\./); assert.equal(yours(talk({ ok: true, at, reminder: false }, true)), false);
  assert.match(state(talk({ ok: false, at, reminder: false }, false), true), /Being invited:<.*tries again/); assert.equal(yours(talk({ ok: false, at, reminder: false }, false)), false);
  assert.equal(yours(talk({ ok: false, at: at - 90000, reminder: false }, false)), true, "nobody tries any more"); assert.equal(yours(talk({ ok: true, at, reminder: true }, false)), true, "the link has ended"); assert.ok(!state(talk(undefined, true), true).includes("by the team"));
});

test("every text of a team or an expert stays text", { skip }, async () => {
  const rid = project("evil-a", "<b>TLS</b>", EVIL); await when(async () => (await web("/project/evil-a")).body.includes("Which version?"), "the request");
  await open("/project/evil-a"); assert.equal(await run(`return window.hit || document.querySelectorAll('img[src="x"], main b b').length`), 0);
  cards(rid, EVIL); await when(async () => (await web("/project/evil-a")).body.includes("EC-02"), "the cards"); const h = (await web("/project/evil-a")).body; assert.ok(!h.includes("<img src=x")); assert.ok(h.includes("&lt;img src=x"));
  await open("/project/evil-a"); await run(`document.querySelectorAll("details").forEach((d) => (d.open = true))`); assert.equal(await run(`return window.hit || 0`), 0); assert.ok(await run(`return document.querySelector("#interviews").textContent.includes("<img src=x")`));
});

test("in the browser: invite an expert, the link stands in one window and is gone with it", { skip }, async () => {
  const rid = project("inv-a"); await when(async () => (await web("/project/inv-a")).body.includes("Invite an expert"), "the request"); await open("/project/inv-a");
  await run(`document.querySelector("[data-set=role]").value = ""; document.querySelector("button[data-who=expert]").click()`); await until(`document.querySelector("#toast").textContent.includes("who the expert is")`); assert.equal(status(rid).status, "requested");
  await run(`const i = document.querySelector("[data-set=role]"); i.value = 'TLS "engineer"'; i.dispatchEvent(new Event("input", { bubbles: true })); document.querySelector("button[data-who=expert]").click()`); await until(`document.querySelector("dialog.lnk[open]")`);
  const link = await run(`return document.querySelector("dialog.lnk input").value`), box = await run(`return document.querySelector("dialog.lnk").textContent + document.querySelector("dialog.lnk textarea").value`), token = link.split("#")[1];
  assert.match(link, /^https:\/\/talk\.example\/i\/#/); for (const s of ['TLS "engineer"', "Valid until", "about 25 minutes", link, "factory-sw interview serve"]) assert.ok(box.includes(s), s);
  await until(`document.querySelector("#interviews")?.textContent.includes("Invited")`); assert.ok(await run(`return !!document.querySelector("dialog.lnk[open]")`), "a refresh of the page leaves the window");
  await run(`[...document.querySelectorAll("dialog.lnk button")].at(-1).click()`); await until(`!document.querySelector("dialog.lnk")`);
  assert.equal(await run(`return document.documentElement.outerHTML.includes("${token}") || location.href.includes("${token}") || JSON.stringify([{ ...localStorage }, { ...sessionStorage }, history.state]).includes("${token}")`), false); nowhere(token); assert.equal(status(rid).role, 'TLS "engineer"');
  await until(`!document.querySelector(".point:not(.still)")`);   // it does not wait for the owner while an expert is invited
  assert.match(await run(`return document.querySelector(".stand").textContent`), /invitation to an interview about TLS/);
  // look on, a question of the owner, and the end
  await run(`document.querySelector("button[data-action=look]").click()`); await until(`document.querySelector("dialog.lnk[open] a[target=_blank]")`); assert.match(await run(`const a = document.querySelector("dialog.lnk a"); return a.rel + a.href`), /noopener noreferrer.*talk\.example/); await run(`document.querySelector("dialog.lnk").close()`);
  await run(`document.querySelector("button[data-action=ask]").click()`); await until(`document.querySelector("#toast").textContent.includes("Write your question")`);
  await run(`document.querySelector(".talk1 input.note").value = "What about old servers?"; document.querySelector("button[data-action=ask]").click()`); await until(`document.querySelector("#toast").textContent.includes("asked next")`); assert.ok(everywhere(join(STATE, "interviews", String(rid))).some((f) => readFileSync(f).includes("What about old servers?")));
  reply = { accept: true, promptText: "Nobody answered" }; await run(`document.querySelector("button[data-action=end]").click()`); await until(`document.querySelector("#interviews").textContent.includes("Closed")`); assert.match(await run(`return document.querySelector("#interviews").textContent`), /the team does not get: “Nobody answered”/); reply = { accept: true };
});

test("in the browser: take it myself, go on without, and withdraw a card", { skip }, async () => {
  const mine = project("mine-a"), none = project("none-a"), done = project("done-a"); cards(done);
  for (const [p, w] of [["mine-a", "Take it myself"], ["none-a", "Go on without"], ["done-a", "EC-02"]]) await when(async () => (await web(`/project/${p}`)).body.includes(w), `${p}: ${w}`);
  await open("/project/mine-a"); await run(`document.querySelector("button[data-who=owner]").click()`); await until(`document.querySelector("dialog.lnk[open] a.go")`); assert.equal(status(mine).who, "owner"); nowhere(await run(`return document.querySelector("dialog.lnk input").value.split("#")[1]`));
  await run(`document.querySelector("dialog.lnk").close()`); await until(`document.querySelector(".point")?.textContent.includes("Open my interview")`);   // it still waits for the owner
  await open("/project/none-a"); await run(`document.querySelector('button[data-choice="go on with the assumption"]').click()`); await until(`document.querySelector("#interviews").textContent.includes("goes on with what it assumes")`); assert.equal(status(none).status, "closed");
  await open("/project/done-a"); const off = `document.querySelector("#card-EC-02 button[data-action=withdraw]")`;
  await run(`${off}.closest("details").open = true; ${off}.click()`); await until(`document.querySelector("#toast").textContent.includes("Write the reason")`); assert.equal(JSON.parse(py(`print(len(iv.cards(c, "done-a")))`)), 2);
  await run(`${off}.closest(".tbox").querySelector("input").value = "It was a misunderstanding"; ${off}.click()`); await until(`document.querySelector("#interviews").textContent.includes("1 card holds no more")`); assert.equal(JSON.parse(py(`print(len(iv.cards(c, "done-a")))`)), 1);
});
