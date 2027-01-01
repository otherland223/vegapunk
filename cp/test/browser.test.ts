// What only a browser shows: a late answer never puts another study's question under the marked one, buttons are locked while an
// answer is on its way, a stop asks first, a start needs the typed name, notes and focus are kept. A real Chromium without a window,
// driven over its own protocol, against a throwaway factory. Skipped where no Chromium is found, but not on a CI machine; FACTORY_CHROME names one.
// CP_TRIES=60 node --test cp/test/browser.test.ts tries the late answer sixty times.
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawn, type ChildProcess } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", ".."), TMP = mkdtempSync(join(tmpdir(), "factory-cpbrowser-")), PORT = 19000 + Math.floor(Math.random() * 2000), BASE = `http://factory.localhost:${PORT}`;
const ms = join(homedir(), ".cache", "ms-playwright"), found = existsSync(ms) ? readdirSync(ms).filter((d) => /^chromium-\d+$/.test(d)).flatMap((d) => ["chrome-linux64", "chrome-linux"].map((x) => join(ms, d, x, "chrome"))) : [];
const CHROME = [process.env.FACTORY_CHROME || "", ...found, "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => p && existsSync(p)), skip = CHROME || process.env.CI ? false : "no Chromium here";
Object.assign(process.env, { FACTORY_TEST_PROCESS: "1", FACTORY_STATE: join(TMP, "state"), FACTORY_CP_CONFIG: join(TMP, "conf"), FACTORY_CP_PORT: String(PORT), FACTORY_BIN: join(ROOT, "bin", "factory"), FACTORY_SPEC: join(TMP, "none.html") });
const sleep = (n: number) => new Promise((r) => setTimeout(r, n));
const py = (code: string) => execFileSync("/usr/bin/python3", ["-c", `import sys, json, time; sys.path.insert(0, ${JSON.stringify(ROOT)})\nfrom factory.core import db\nfrom factory import cli\nc = db.connect()\n` + code], { env: process.env, encoding: "utf8" }).trim();
const ask = (project: string, options = ["yes", "no"], more = "") => Number(py(`print(c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)", ("${project}", "interaction_point", "0-question", json.dumps({"type": "decision", "blocking": True, "short": "Question of ${project}", "question": "Question of ${project}?", "options": json.loads('${JSON.stringify(options)}')${more}}), "runner", time.time())).lastrowid)`));
const verdicts = (record: number) => JSON.parse(py(`print(json.dumps([r[0] for r in c.execute("SELECT verbatim FROM decisions WHERE record=${record}")]))`)) as string[];

let srv: any, chrome: ChildProcess, ws: WebSocket, serial = 0, dialogs: { type: string; message: string }[] = [], reply: { accept: boolean; promptText?: string } = { accept: true };
const waiting = new Map<number, (x: any) => void>();
const send = (method: string, params: any = {}): Promise<any> => new Promise((ok) => { const id = ++serial, limit = setTimeout(() => { waiting.delete(id); ok({ exceptionDetails: { text: `the browser gave no answer to ${method}` } }); }, 120000); waiting.set(id, (x) => { clearTimeout(limit); ok(x); }); ws.send(JSON.stringify({ id, method, params })); });
async function run(js: string): Promise<any> { const r = await send("Runtime.evaluate", { expression: `(async () => { ${js} })()`, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; }
async function until(js: string, what = js) { for (const end = Date.now() + 120000; Date.now() < end; ) { if (await run(`return !!(${js})`).catch(() => false)) return; await sleep(50); } assert.fail("never: " + what); }
async function open(path: string) { await send("Page.navigate", { url: BASE + path }); await until(`location.href === ${JSON.stringify(BASE + path)} && document.readyState === "complete" && document.querySelector("#live.ok")`, path); }

before(async () => {
  if (skip) return;
  py(`for p in ("t-one", "t-two", "t-three"):\n    cli.cmd_project(c, p, p, "labT", "0-question", "exploratory", "charter")\nc.execute("UPDATE tasks SET status='cancelled'")`);
  const { start } = await import("../server.ts"), { loadConfig } = await import("../lib/config.ts");
  srv = start(loadConfig()); srv.sessions.set("c".repeat(64), Date.now() / 1000);
  chrome = spawn(CHROME!, ["--headless=new", "--no-sandbox", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${join(TMP, "chrome")}`, "--window-size=1440,1000", "about:blank"], { stdio: "ignore" });
  const f = join(TMP, "chrome", "DevToolsActivePort"); for (const end = Date.now() + 120000; Date.now() < end && !(existsSync(f) && readFileSync(f, "utf8").includes("\n")); ) await sleep(50);
  const port = readFileSync(f, "utf8").split("\n")[0], tab = async () => ((await (await fetch(`http://127.0.0.1:${port}/json`)).json()) as any[]).find((t) => t.type === "page"); let page: any;
  for (const end = Date.now() + 120000; Date.now() < end && !(page = await tab().catch(() => null)); ) await sleep(50);
  ws = new WebSocket(page.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r));
  ws.onmessage = (e) => { const d = JSON.parse(String(e.data)); if (d.id) { waiting.get(d.id)?.(d.result ?? { exceptionDetails: { text: d.error?.message } }); waiting.delete(d.id); } else if (d.method === "Page.javascriptDialogOpening") { dialogs.push(d.params); send("Page.handleJavaScriptDialog", reply); } };
  await send("Page.enable"); await send("Runtime.enable");
  await send("Network.setCookie", { name: "cp_session", value: "c".repeat(64), url: BASE });
  // slow answers on purpose: hold[url part] = milliseconds; every request stands in `asked`
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `window.slow = {}; window.asked = []; window.came = []; window.fake = null; const real = window.fetch.bind(window);
    window.fetch = async (u, o) => { const url = String(u), wait = Object.entries(window.slow).find(([k]) => url.includes(k)); window.asked.push({ url, body: o && o.body }); if (window.fake && url === "/api/action") return window.fake(o);
      const r = await real(u, o), t = await r.text(); if (wait) await new Promise((k) => setTimeout(k, wait[1])); setTimeout(() => window.came.push(url), 60); return new Response(t, { status: r.status }); };` });
});
after(async () => { ws?.close(); if (chrome) { const gone = new Promise((r) => chrome.once("exit", r)); chrome.kill("SIGKILL"); await gone; } await srv?.close(); });
process.on("exit", () => rmSync(TMP, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }));

const SIDE = `document.querySelector("[data-side-body]")`, pick = (id: string) => `[...document.querySelectorAll('a[data-study="${id}"]')].find((a) => a.getClientRects().length).dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, detail: 1 }));`, shows = (id: string) => `${SIDE}.querySelector('[data-of="${id}"]') && !${SIDE}.inert`;

test("a late answer of an old request never shows another study's question", { skip }, async () => {
  ask("t-one"); ask("t-two"); await open("/"); await until(`document.querySelector('a[data-study="t-two"]') && document.querySelector('a[data-study="t-one"]')`);
  const tries = Number(process.env.CP_TRIES || 4); let wrong = 0, live = 0, late = 0;
  for (let i = 0; i < tries; i++) {
    const [a, b] = i % 2 ? ["t-one", "t-two"] : ["t-two", "t-one"];
    await run(`window.slow = {}; if (document.querySelector("[data-side]").dataset.id !== "${a}") { ${pick(a)} }`);   // a second click on the chosen one would take the choice back
    await until(shows(a), `${a} shown`);
    // the refresh asks for study a and gets a slow answer; meanwhile study b is chosen
    const r = await run(`window.slow = { "/frag/side/${a}": 350, "/frag/side/${b}": ${i % 3 * 200} }; window.came = []; return window.asked.length;`);
    py(`c.execute("INSERT INTO events(project, kind, body, created) VALUES('t-three', 'note', ?, ?)", (json.dumps({"n": ${i}}), time.time()))`);
    await until(`window.asked.slice(${r}).some((x) => x.url.includes("/frag/side/${a}"))`, "the refresh asks"); late++;
    const seen = await run(`${pick(b)} let wrong = 0, live = 0; const both = () => window.came.some((u) => u.includes("/frag/side/${a}")) && window.came.some((u) => u.includes("/frag/side/${b}")), end = performance.now() + 60000;   // until both answers have come and were used or thrown away
      while (!both() && performance.now() < end) { const of = ${SIDE}.querySelector("[data-of]"), open = !${SIDE}.inert && ${SIDE}.querySelector("button[data-action]:not(:disabled)"); if (of && of.dataset.of !== "${b}" && open) live++; await new Promise((k) => setTimeout(k, 15)); }
      const of = ${SIDE}.querySelector("[data-of]"); if (!of || of.dataset.of !== "${b}" || document.querySelector("a[data-study].sel").dataset.study !== "${b}") wrong++; return { wrong, live };`);
    wrong += seen.wrong; live += seen.live ? 1 : 0;
  }
  if (tries > 4) console.log(`${tries} tries, ${late} with a late answer: ${wrong} ended on the wrong question, ${live} had live buttons of the wrong one`);
  assert.deepEqual([wrong, live], [0, 0]);
});

test("while an answer is on its way no button can be pressed; then the next question has the focus and the old one is gone", { skip }, async () => {
  const more = ask("t-one", ["yes", "no"], `, "action": "second"`); await open("/?study=t-one"); await until(`${SIDE}.querySelector('[data-record="${more}"]') && ${shows("t-one")}`, "both questions");
  // the record is read in the same moment as the press: a late reading may still change which question stands first
  const first = Number(await run(`window.slow = { "/api/action": 700 }; const b = ${SIDE}.querySelector("button[data-choice=yes]"); b.focus(); b.click(); b.click(); return b.dataset.record;`));
  assert.equal(await run(`return [...${SIDE}.querySelectorAll(".point button[data-action]")].every((b) => b.disabled)`), true);
  await until(`document.querySelector("#toast").textContent.startsWith("Saved")`);
  await until(`!${SIDE}.querySelector('[data-record="${first}"]')`, "the old question is gone"); await until(`document.activeElement !== document.body`, "something has the focus");
  assert.equal(await run(`return window.asked.filter((x) => x.url === "/api/action").length`), 1);
  const body = JSON.parse(await run(`return window.asked.find((x) => x.url === "/api/action").body`)); assert.equal(body.shown.study, "t-one"); assert.match(body.args.body_sha, /^[0-9a-f]{64}$/);
  assert.equal(verdicts(first).length, 1);
  assert.equal(await run(`return document.activeElement !== document.body && !!document.activeElement.closest("[data-side]")`), true, "the focus stays beside the question");
  await run(`${SIDE}.querySelector(".ask[tabindex]").focus()`); const again = ask("t-one", ["yes", "no"], `, "action": "third"`); await until(`document.querySelector('[data-side-body] [data-record="${again}"]')`, "the side has changed");
  assert.equal(await run(`return !!document.activeElement.closest("[data-side]")`), true, "and it stays there when the side is drawn again");
});

test("the old question is gone in the first moment that says Saved", { skip }, async () => {
  const rec = ask("t-three"); await open("/?study=t-three"); await until(`${SIDE}.querySelector('[data-record="${rec}"]')`);
  const old = `${SIDE}.querySelector('[data-record="${rec}"]')`, toast = `document.querySelector("#toast")`;
  await run(`window.slow = {}; window.moment = null; new MutationObserver(() => { if (window.moment === null && ${toast}.textContent.startsWith("Saved")) window.moment = !!${old}; }).observe(${toast}, { childList: true, characterData: true, subtree: true }); ${old}.click();`);
  await until(`window.moment !== null`, "Saved"); assert.equal(await run(`return window.moment`), false);
});

test("a change between the making of the page and its first live signal is not missed", { skip }, async () => {
  await open("/studies");
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `document.addEventListener("DOMContentLoaded", () => { if (location.hash === "#old") document.body.dataset.read = "1"; });` });
  await open("/?study=t-three#old"); await until(`window.asked.some((x) => x.url.includes("/frag/side/t-three"))`, "the page asks again");
});

test("a stop asks first, a typed name must be right, a note goes with the preset one, and a refusal has its reason", { skip }, async () => {
  const rec = ask("t-two", ["go on", "stop the project"], `, "action": "other"`); await open("/project/t-two"); await until(`document.querySelector('[data-record="${rec}"]')`);
  dialogs = []; reply = { accept: false }; await run(`document.querySelector('[data-record="${rec}"][data-choice="stop the project"]').click()`);
  assert.equal(dialogs.length, 1); assert.equal(dialogs[0].type, "confirm"); assert.equal(await run(`return window.asked.filter((x) => x.url === "/api/action").length`), 0); assert.deepEqual(verdicts(rec), []);
  // the other three need questions of the software lab: the same script, on a card made here
  await run(`window.sent = []; window.say = { status: "refused", out: { why: "the ceiling is below the spend" } }; window.fake = async (o) => { window.sent.push(JSON.parse(o.body)); return new Response(JSON.stringify(window.say)); };
    document.querySelector("#main").insertAdjacentHTML("beforeend", '<article class="point" id="made" data-of="s-one"><input class="note"><button data-action="answer" data-record="1" data-choice="resume" data-sha="a" data-note="as planned">R</button><input class="money" type="number" value="30"><button id="pay" data-ceiling data-action="answer" data-record="1" data-choice="resume" data-sha="a">P</button><button data-action="start" data-project="s-one" data-item="x" data-type="Type s-one">S</button></article>');`);
  const press = async (action: string, note = "", at = `[data-action=${action}]`) => { await run(`document.querySelector("#made input.note").value = ${JSON.stringify(note)}; document.querySelector('#made ${at}').click();`); await until(`!document.querySelector("#made button").disabled`); await sleep(50); return run(`return [window.sent.at(-1), window.sent.length, document.querySelector("#toast").textContent]`); };
  // the note of a choice and the owner's own both go out; an amount goes only through its field, and is shown once more
  let [last, n, said] = await press("answer", "the runs look sound"); assert.equal(last.args.note, "as planned. the runs look sound"); assert.match(said, /Not accepted: the ceiling is below the spend/); assert.equal(n, 1);
  dialogs = []; reply = { accept: true }; const money = (v: string) => run(`document.querySelector("#made input.money").value = ${JSON.stringify(v)}`);
  [last, n] = await press("answer", "looks sound", "#pay"); assert.equal(n, 2); assert.equal(last.args.ceiling, "30"); assert.equal(last.args.note, "looks sound"); assert.match(dialogs[0].message, /sets the ceiling to \$30\./);
  await money("45"); [last, n] = await press("answer", "", "#pay"); assert.equal(n, 3); assert.equal(last.args.ceiling, "45"); assert.match(dialogs[1].message, /sets the ceiling to \$45\./);
  for (const note of ["raise it to 45", "ceiling $45", "ceiling of 45", "no ceiling 2 weeks", "Ceiling 45"]) { [, n, said] = await press("answer", note, "#pay"); assert.equal(n, 3, note); assert.match(said, /in the field for the new ceiling/); }
  for (const v of ["", "0", "-3"]) { await money(v); [, n, said] = await press("answer", "", "#pay"); assert.equal(n, 3, v); assert.match(said, /Write the new ceiling in its field/); }
  assert.equal(dialogs.length, 2); await money("45"); reply = { accept: false }; [, n] = await press("answer", "", "#pay"); assert.equal(n, 3, "not confirmed, not sent"); dialogs = [dialogs[0]];
  await run(`window.say = { status: "error", out: null }`); [, , said] = await press("answer"); assert.match(said, /gave no reason/);
  reply = { accept: true, promptText: "s-two" }; [, n, said] = await press("start"); assert.equal(n, 4); assert.match(said, /Not started/);
  reply = { accept: true, promptText: "S-one " }; [last, n] = await press("start"); assert.equal(n, 5); assert.equal(last.args.typed, "S-one"); assert.equal(last.shown.study, "s-one"); assert.equal(dialogs.length, 3);
});

test("a lab can be chosen on the start page: by click and key, in the address, and a second click, Escape, Close and Back take the choice back", { skip }, async () => {
  py(`cli.cmd_project(c, "u-one", "u-one", "labU", "0-question", "exploratory", "charter")\nc.execute("UPDATE tasks SET status='cancelled'")`); ask("t-one"); for (const end = Date.now() + 60000; ; await sleep(200)) { await open("/"); if (await run(`return !!document.querySelector(".pick") && !!document.querySelector(".asks a")`)) break; assert.ok(Date.now() < end, "the row of labs"); }   // with one lab alone there is nothing to choose
  const lab = await run(`return [...document.querySelectorAll(".pick a[data-lab-of], a[data-lab-of]")].map((a) => a.dataset.labOf).find(Boolean)`), id = `lab:${lab}`; assert.ok(lab);
  const now = () => run(`return [document.querySelector("[data-side]").dataset.id, location.search, document.querySelector("[data-side]").hasAttribute("data-first-shown")]`), first = (await now())[0], chosen = `document.querySelector("[data-side]").dataset.id === ${JSON.stringify(id)} && !${SIDE}.inert`, none = `document.querySelector("[data-side]").dataset.id === ${JSON.stringify(first)} && !${SIDE}.inert && document.querySelector("[data-side]").hasAttribute("data-first-shown")`;
  const button = `[...document.querySelectorAll("a[data-lab-of]")].find((a) => a.dataset.labOf === ${JSON.stringify(lab)})`, press = `${button}.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }))`, address = `?lab=${encodeURIComponent(lab)}`;
  assert.notEqual(first, id); await run(press); await until(chosen, "the lab is shown"); assert.deepEqual(await now(), [id, address, false]); assert.equal(await run(`return ${button}.getAttribute("aria-current")`), "true"); assert.match(await run(`return ${SIDE}.textContent`), /Cost by project|Together|Open the lab/);
  await run(press); await until(none, "a second click"); assert.equal((await now())[1], "");
  await run(press); await until(chosen); await run(`document.querySelector("[data-side] [data-shut]").click()`); await until(none, "Close");
  await run(press); await until(chosen); await run(`${button}.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`); await until(none, "Escape");
  await run(press); await until(chosen); await run("history.back()"); await until(none, "Back"); await run("history.forward()"); await until(chosen, "Forward");
  await open(`/${address}`); await until(chosen, "the address"); assert.equal((await now())[2], false);
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await open("/"); await run(press); await until(`${chosen} && document.querySelector("[data-side]").getAttribute("role") === "dialog"`, "a sheet on a phone");
  await run(`document.querySelector("[data-side] [data-shut]").click()`); await until(`!document.querySelector("[data-side]").hasAttribute("role")`, "the sheet is closed"); await send("Emulation.clearDeviceMetricsOverride");
});
test("the strip above the picture follows the pointer after a moment and the focus at once, goes back to the choice, and never changes its height", { skip }, async () => {
  await open("/"); const shown = `[...document.querySelectorAll("#facts>[data-facts]")].filter((x) => !x.hidden).map((x) => x.dataset.facts).join()`, mark = (id: string) => `[...document.querySelectorAll('.draw a[data-study="${id}"][aria-label]')].find((a) => a.getClientRects().length)`, high = () => run(`return [document.querySelector("#facts").offsetHeight, document.querySelector(".draw").getBoundingClientRect().top + scrollY]`);
  const over = async (x: number, y: number) => send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y }), to = async (id: string) => { const [x, y] = await run(`const a = ${mark(id)}; a.scrollIntoView({ block: "center" }); const r = a.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]`); await over(x, y); };
  const before = await high(), asked = await run(`return window.asked.length`); assert.equal(await run(`return ${shown}`), "", "nothing is chosen: the whole factory"); await to("t-two"); await until(`${shown} === "t-two"`, "the pointer rests on it"); assert.deepEqual(await high(), before); assert.ok(!(await run(`return window.asked.slice(${asked}).some((x) => x.url.includes("/frag/side/"))`)), "a look asks for nothing");
  await over(5, 5); await until(`${shown} === ""`, "the pointer left");
  await run(`${mark("t-one")}.focus()`); assert.deepEqual(await run(`return [${shown}, document.activeElement.getAttribute("aria-describedby")]`), ["t-one", "facts"], "at once"); await run(`document.activeElement.blur()`); assert.equal(await run(`return ${shown}`), "");
  await run(pick("t-two")); await until(shows("t-two")); assert.equal(await run(`return ${shown}`), "t-two", "the choice stays"); await to("t-one"); await until(`${shown} === "t-one"`); await over(5, 5); await until(`${shown} === "t-two"`, "back to the choice"); assert.deepEqual(await high(), before);
  // a scroll brings another project under the pointer, which did not move. The first small move inside it is enough
  await run(`document.body.style.paddingBlock = "900px"`); await to("t-one"); await until(`${shown} === "t-one"`); const [x, y] = await run(`const r = ${mark("t-one")}.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]`);
  await run(`const r = ${mark("t-two")}.getBoundingClientRect(); scrollBy(0, r.top + r.height / 2 - ${y})`); await until(`${mark("t-two")} === document.elementFromPoint(${x}, ${y})?.closest("a")`, "the other one is under the pointer"); await sleep(300); await over(x + 2, y); await until(`${shown} === "t-two"`, "the strip follows"); await run(`document.body.style.paddingBlock = ""`);
  // one long word: the code stays
  await run(`const e = document.querySelector('#facts [data-facts="t-two"] .fa [data-keep]'); e.dataset.full = "T02 Grundwasserneubildungsratenschaetzungsverfahrensvergleichsstudie"; dispatchEvent(new Event("resize"))`); assert.match(await run(`return document.querySelector('#facts [data-facts="t-two"] .fa [data-keep]').textContent`), /^T02 Grund.*…$/);
});
test("the rules of a stage open under the row of projects and on the screen, and Back, Escape and the keys work", { skip }, async () => {
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); await open("/lab/labT");
  const on = () => run(`const b = document.querySelector("[data-sheets]"), r = b.getBoundingClientRect(); return [b.hidden, b.querySelector(".sheet.on")?.dataset.sheet || "", new URLSearchParams(location.search).get("stage") || "", r.top < innerHeight - 100 && r.top >= 0, document.querySelectorAll('a[data-stage][aria-expanded="true"]').length]`), click = (n: string) => run(`document.querySelector('a[data-stage="0.${n}"]').click()`);
  assert.deepEqual((await on()).slice(0, 3), [true, "", ""]); await click("2"); assert.deepEqual(await on(), [false, "0.2", "0.2", true, 1]); assert.ok(await run(`return !!document.querySelector("[data-sheets]").closest(".belt")`), "inside the plan, under the row");
  await click("4"); assert.deepEqual(await on(), [false, "0.4", "0.4", true, 1]);
  await run("history.back()"); await until(`location.search.includes("0.2") && document.querySelector('.sheet.on')?.dataset.sheet === "0.2"`); await run("history.back()"); await until(`!location.search && document.querySelector("[data-sheets]").hidden`); await run("history.forward()"); await until(`document.querySelector('.sheet.on')?.dataset.sheet === "0.2"`);
  await run(`const a = document.querySelector('a[data-stage="0.2"]'); a.focus(); a.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true, cancelable: true }))`); assert.equal(await run("return document.activeElement.dataset.stage"), "0.3");
  await run(`document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`); assert.deepEqual((await on()).slice(0, 3), [true, "", ""]); assert.equal(await run("return document.activeElement.dataset.stage"), "0.2", "the focus goes to the stage that was open");
});
test("the page follows the light or dark setting of the system until the reader chooses, before anything is painted", { skip }, async () => {
  const script = await send("Page.addScriptToEvaluateOnNewDocument", { source: `new MutationObserver((_, o) => { if (document.body) { window.firstTheme = document.documentElement.dataset.theme || "light"; o.disconnect(); } }).observe(document, { childList: true, subtree: true })` });
  const system = (value: string) => send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value }] }), now = () => run(`return [window.firstTheme, document.documentElement.dataset.theme || "light", localStorage.getItem("theme")]`);
  await run(`localStorage.removeItem("theme")`); await system("light"); await open("/studies"); assert.deepEqual(await now(), ["light", "light", null]); await system("dark"); await open("/teams"); assert.deepEqual(await now(), ["dark", "dark", null]);
  await system("light"); await until(`!document.documentElement.dataset.theme`, "the page follows a change of the system at once"); await run(`document.querySelector("[data-theme-switch]").click()`); assert.deepEqual((await now()).slice(1), ["dark", "dark"]); await open("/studies"); assert.deepEqual(await now(), ["dark", "dark", "dark"], "the choice of the reader wins");
  await run(`localStorage.removeItem("theme")`); await send("Page.removeScriptToEvaluateOnNewDocument", script); await send("Emulation.setEmulatedMedia", { features: [] });
});
test("a draft belongs to one question of one factory", async () => {
  const { Pages } = await import("../lib/pages.ts"), { DatabaseSync } = await import("node:sqlite");
  const key = (name: string) => { const m: any = { cfg: { name }, db: new DatabaseSync(":memory:"), one: () => undefined, all: () => [], points: () => [], labName: () => "Lab", words: {}, solved: () => ({ ok: 0, n: 0 }) }, pg = Object.create(Pages.prototype);
    for (const [k, value] of Object.entries({ main: m, fac: () => "", direction: () => "" })) Object.defineProperty(pg, k, { value });
    const h: string = pg.card({ m, projects: [{ id: "p", code: "P", state: "you", at: 0, belt: "r", stage: "2-data", status: "active", title: "P", words: {}, cost: { n: 0, known: 0, unknown: 0, open: 0 }, runs: 0, stages: [] }], asks: [] }, { key: "point:7", project: "p", point: { record: 7, body_sha: "a", kind: "decision", question: "Which?", short: "Which?", options: ["yes"], body: { options: ["yes"] } }, repeats: [], created: 1 });
    return h.match(/<input class="note"[^>]*data-key="([^"]+)"|data-key="([^"]+)"[^>]*class="note"/)?.slice(1).find(Boolean); };
  assert.ok(key("main")); assert.notEqual(key("main"), key("second"));
});
