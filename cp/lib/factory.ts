// The only way the control plane changes anything: allow-listed `factory` commands, run without a shell,
// with FACTORY_CHANNEL=web, one at a time, each logged before and after in STATE/control/requests.jsonl.
import { execFile, spawn } from "node:child_process";
import { appendFileSync, fstatSync, mkdirSync, chmodSync, openSync, closeSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Config } from "./config.ts";

export type Result = { status: string; code: number; out: any; request: string };

const EXIT: Record<number, string> = { 0: "applied", 2: "already", 3: "conflict", 4: "refused", 75: "busy" };
const ID = /^[A-Za-z0-9._-]{1,80}$/;
const INT = /^[0-9]{1,12}$/;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

// the same allow list as runner.py ENV_ALLOW: the pilot started from here runs agents with it
const ENV_ALLOW = ["PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TMPDIR", "TZ", "TERM", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
  "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY",
  "http_proxy", "https_proxy", "no_proxy", "all_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
  "UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "UV_OFFLINE"];

function childEnv(cfg: Config): NodeJS.ProcessEnv {
  // the CLI gets what it needs, plus the web channel mark that makes terminal-only commands refuse
  const env: NodeJS.ProcessEnv = {};
  for (const k of ENV_ALLOW) if (process.env[k]) env[k] = process.env[k];
  for (const [k, v] of Object.entries(process.env))
    if (k.startsWith("LC_") || k.startsWith("FAKE_") || k.startsWith("FACTORY_") || k.startsWith("OTEL_") || k.startsWith("CLAUDE_CODE_ENABLE")) env[k] = v;
  env.FACTORY_CHANNEL = "web";
  env.FACTORY_STATE = env.FACTORY_PROJECT_STATE = cfg.state;   // factory-project takes its folder from the second name
  if (cfg.pack) env.FACTORY_PACK = cfg.pack;
  return env;
}

export function viewJson(cfg: Config, args: string[]): Promise<any> {
  return new Promise((resolve, reject) => {
    execFile(cfg.factoryBin, ["view", ...args, "--json"], { env: childEnv(cfg), timeout: 45000, maxBuffer: 32 << 20 },
      (err, stdout, stderr) => {
        if (err) return reject(new Error(`factory view ${args.join(" ")} failed: ${String(stderr).slice(-400)}`));
        try {
          const v = JSON.parse(stdout);
          if (v && v.error) return reject(new Error(String(v.error)));
          resolve(v);
        } catch (e) { reject(e); }
      });
  });
}

// A private link opens an interview, so it is written nowhere. It comes back from the command and goes to the browser. One that somebody pastes into a reason or a question is taken out
const SECRET = /(\/i\/?#)[\w-]{16,}/g;
function text(v: unknown, max = 2000): string {
  const s = String(v ?? "").replace(SECRET, "$1(private link)").slice(0, max);
  if (/[\u0000]/.test(s)) throw new Error("text with a null byte");
  return s;
}

// action -> argv. Values go in --opt=value form and positionals after "--", so text never becomes an option.
export function argvFor(action: string, a: Record<string, unknown>, request: string, base = "http://127.0.0.1:7475"): string[] {   // base: where a person reaches an interview
  if (!UUID.test(request)) throw new Error("request id must be a UUID");
  const tail = ["--writer=owner:web", "--source=control-plane", `--request=${request}`, "--json"];
  switch (action) {
    case "answer": {
      if (!INT.test(String(a.record))) throw new Error("bad record id");
      const choice = text(a.choice, 300);
      if (!choice || choice.startsWith("-")) throw new Error("bad choice");
      const sha = String(a.body_sha || "");
      if (sha && !/^[0-9a-f]{64}$/.test(sha)) throw new Error("bad body sha");
      const ceiling = String(a.ceiling ?? "");   // an amount comes from its own field, never from the note
      if (ceiling && !/^\d{1,6}(\.\d{1,2})?$/.test(ceiling)) throw new Error("the ceiling must be an amount in dollars, for example 45");
      return ["answer", ...tail, `--note=${text(a.note)}`, ...(ceiling ? [`--ceiling=${ceiling}`] : []), ...(sha ? [`--expect-body-sha=${sha}`] : []), "--", String(a.record), choice];
    }
    case "requeue": case "cancel":
      if (!INT.test(String(a.task))) throw new Error("bad task id");
      return ["task", ...tail, `--reason=${text(a.reason) || "none given"}`, "--", String(a.task), action];
    case "stop": case "resume":
      return [action, ...tail, `--reason=${text(a.reason) || "none given"}`];
    case "pause": case "unpause":
      if (!ID.test(String(a.project))) throw new Error("bad project id");
      return ["project", ...tail, `--reason=${text(a.reason) || "none given"}`, "--", String(a.project), action === "pause" ? "pause" : "resume"];
    case "remark":
      return ["remark", ...tail, `--page=${text(a.page, 200)}`, `--anchor=${text(a.anchor, 500)}`, `--quote=${text(a.quote, 1000)}`,
              `--body=${text(a.body, 4000)}`, "--", "add"];
    case "pilot":
      if (a.project !== undefined && !ID.test(String(a.project))) throw new Error("bad project id");
      return ["pilot", "--writer=owner:web", "--source=control-plane", `--request=${request}`, ...(a.project !== undefined ? [`--project=${a.project}`] : [])];
    case "start": {   // a main study: the factory records the approval and queues its next runs in one step
      const m = /^design:([A-Za-z0-9._-]{1,80}):([0-9a-f]{64})$/.exec(String(a.item));
      if (!ID.test(String(a.project)) || !m) throw new Error("bad plan");
      return ["start-design", ...tail, "--limit=50", `--confirm=${text(a.typed, 80)}`, "--", String(a.project), m[1], m[2]];
    }
    // the interviews with experts (core/interviews.py). approve, link and look answer with a private link
    case "approve": case "link": case "look": case "ask": case "end": case "withdraw": {
      if (!INT.test(String(a.record))) throw new Error("bad record id");
      const own = action === "approve" ? approval(a) : action === "ask" ? [`--text=${text(a.text, 1000)}`] : action === "end" || action === "withdraw" ? [`--reason=${text(a.reason, 1000)}`] : [];
      return ["interview", ...tail, ...own, ...(["approve", "link", "look"].includes(action) ? [`--base=${base}`] : []), "--", action === "end" ? "close" : action, String(a.record)];
    }
    default:
      throw new Error(`action ${action} is not allowed from the web`);
  }
}

function approval(a: Record<string, unknown>): string[] {
  const who = String(a.who), role = text(a.role, 200).trim();
  if (who !== "owner" && who !== "expert") throw new Error("say who talks");
  if (who === "expert" && !role) throw new Error("say who the expert is, for example TLS engineer");
  if (!/^\d{1,3}$/.test(String(a.minutes)) || !/^[a-z]{2}$/.test(String(a.language)) || !["named", "none"].includes(String(a.files ?? "named"))) throw new Error("the minutes, the language or the files are not valid");
  return [`--who=${who}`, `--role=${who === "expert" ? role : ""}`, `--time=${a.minutes}`, `--language=${a.language}`, ...(a.files === "none" ? ["--no-files"] : [])];
}

function journal(cfg: Config, entry: Record<string, unknown>) {
  mkdirSync(cfg.control, { recursive: true, mode: 0o700 });
  chmodSync(cfg.control, 0o700);
  appendFileSync(join(cfg.control, "requests.jsonl"), JSON.stringify({ t: Date.now() / 1000, ...entry }).replace(SECRET, "$1(private link)") + "\n", { mode: 0o600 });
}

// "Not now" on a card that the factory itself never asked: only this page remembers it, the ledger does not change
export function putOff(cfg: Config, item: string, on: boolean, request: string) {
  if (!UUID.test(request)) throw new Error("request id must be a UUID");
  const f = join(cfg.control, "later.json");
  let now: Record<string, number> = {};
  try { now = JSON.parse(readFileSync(f, "utf8")) || {}; } catch { /* nothing put off yet */ }
  if (on) now[item] = Date.now() / 1000; else delete now[item];
  journal(cfg, { request, action: on ? "later" : "back", item, phase: "result", status: "applied" });
  writeFileSync(f, JSON.stringify(now), { mode: 0o600 });
}

let queue: Promise<unknown> = Promise.resolve();   // one write at a time

export function journalRefusal(cfg: Config, body: any, status: string, why: string) {
  journal(cfg, { request: String(body?.request || ""), action: String(body?.action || ""), phase: "refused_by_server", status, why });
}

export function run(cfg: Config, action: string, args: Record<string, unknown>, request: string): Promise<Result> {
  const argv = argvFor(action, args, request, cfg.interviews);
  if (action === "stop") return runNow(cfg, action, argv, request);   // stop never waits behind other writes
  const job = queue.then(() => runNow(cfg, action, argv, request));
  queue = job.catch(() => undefined);
  return job;
}

async function runNow(cfg: Config, action: string, argv: string[], request: string): Promise<Result> {
  journal(cfg, { request, action, argv: ["factory", ...argv], phase: "accepted" });
  if (action === "pilot") return startPilot(cfg, argv, request);
  for (let attempt = 0; attempt < 4; attempt++) {
    const res = await new Promise<Result>((resolve) => {
      execFile(cfg.factoryBin, argv, { env: childEnv(cfg), timeout: 45000, maxBuffer: 4 << 20 }, (err, stdout, stderr) => {
        const code = err ? (typeof (err as any).code === "number" ? (err as any).code : 1) : 0;
        let out: any = null;
        try { out = JSON.parse(String(stdout).trim().split("\n").pop() || "null"); } catch { out = { raw: String(stdout).slice(-500) }; }
        // trust an exit code only with a JSON line that says the same: a usage error must never read as "already"
        const said = out && typeof out === "object" ? out.status : undefined;
        const status = said && EXIT[code] === said ? said : "error";
        // never a refusal without its reason: a command that broke says it on its last line
        if (status !== "applied" && !out?.why) out = { ...(out && typeof out === "object" ? out : {}), why: String(stderr).trim().split("\n").pop()!.slice(0, 300) || (status === "already" ? "" : `the command ended with code ${code} and gave no reason`) };
        resolve({ status, code, out, request });
      });
    });
    if (res.code !== 75 || attempt === 3) {
      journal(cfg, { request, action, phase: "result", code: res.code, status: res.status });
      return res;
    }
    await new Promise((r) => setTimeout(r, 1000));
  }
  throw new Error("unreachable");
}

function startPilot(cfg: Config, argv: string[], request: string): Promise<Result> {
  // the pilot runs long: start it detached, and report when it says that it has started, or how it ended
  return new Promise((resolve) => {
    // output goes to a file, never a pipe: the pilot must survive a restart of the control plane
    mkdirSync(cfg.control, { recursive: true, mode: 0o700 });
    const log = openSync(join(cfg.control, "pilot.log"), "a", 0o600), from = fstatSync(log).size;
    const child = spawn(cfg.factoryBin, argv, { env: childEnv(cfg), detached: true, stdio: ["ignore", log, log] });
    closeSync(log);   // the child has its own copy of the file descriptor
    let done = false;
    child.on("error", (e) => {
      if (done) return;
      done = true;
      journal(cfg, { request, action: "pilot", phase: "result", code: -1, status: "error", why: e.message });
      resolve({ status: "error", code: -1, out: { why: `the pilot could not start: ${e.message}` }, request });
    });
    child.on("exit", (code) => {
      if (done) return;
      done = true;
      const c = code ?? 1;
      journal(cfg, { request, action: "pilot", phase: "result", code: c, status: EXIT[c] || "error" });
      resolve({ status: EXIT[c] || "error", code: c, out: { why: c === 4 ? "a pilot is already running" : "the pilot ended at once" }, request });
    });
    // it prints its result once it holds the lock (cli.py). On a busy computer that takes a while, so no fixed time says "it runs". After a minute a process that still lives counts as started.
    const file = join(cfg.control, "pilot.log"), latest = Date.now() + 60000, said = () => { try { return /^\{"status": "applied"/m.test(readFileSync(file).subarray(from).toString("utf8")); } catch { return false; } };
    const timer = setInterval(() => {
      if (done) return clearInterval(timer);
      if (!said() && Date.now() < latest) return;
      done = true; clearInterval(timer);
      child.unref();
      journal(cfg, { request, action: "pilot", phase: "result", code: 0, status: "applied", pid: child.pid });
      resolve({ status: "applied", code: 0, out: { pid: child.pid }, request });
    }, 100);
  });
}
