// Vegapunk control plane: a local web server for the owner. Node 24.8 or later, no dependencies.
// Reads the ledger read-only, takes computed data from `factory view`, and changes state only by
// running allow-listed `factory` commands. Binds to loopback (more addresses only by config). The one approval it
// can give is the start of an exploratory main study (`factory start-design`), other signatures need a terminal.
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { DatabaseSync } from "node:sqlite";
import { randomBytes, randomUUID, timingSafeEqual } from "node:crypto";
import { existsSync, readFileSync, writeFileSync, mkdirSync, chmodSync, watch } from "node:fs";
import { join, dirname, extname, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { loadConfig, other, type Config } from "./lib/config.ts";
import { forms } from "./lib/mechanics.ts";
import { Model } from "./lib/model.ts";
import { Pages } from "./lib/pages.ts";
import { isSeveral } from "./lib/several.ts";
import { layout, esc } from "./lib/html.ts";
import { styles } from "./lib/catalog.ts";
import { chartFile } from "./lib/study.ts";
import * as factory from "./lib/factory.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = join(HERE, "static");
const SESSION_IDLE_S = 12 * 3600;
const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
            "connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'";
const OPEN = new Set(["login.js", "theme.js", "tokens.css", "draw.css", "style.css", "fonts/bricolage-grotesque-wght.woff2"].map((f) => `/static/${f}`));   // what the login page needs, served without a session
const TYPES: Record<string, string> = { ".js": "text/javascript", ".css": "text/css", ".txt": "text/plain", ".svg": "image/svg+xml", ".woff2": "font/woff2" };

export function staticPath(path: string): string | null {
  const rel = normalize(path.replace(/^\/static\//, ""));
  if (rel.startsWith("..") || rel.includes("\0") || rel.startsWith("/")) return null;
  const f = join(STATIC, rel);
  return f.startsWith(STATIC + "/") ? f : null;
}

export function newToken(cfg: Config): string {
  mkdirSync(cfg.configDir, { recursive: true, mode: 0o700 });
  chmodSync(cfg.configDir, 0o700);
  const t = randomBytes(24).toString("hex");
  writeFileSync(cfg.tokenFile, t, { mode: 0o600 });
  return t;
}

const TALK = new Set(["approve", "link", "look", "ask", "end", "withdraw"]);
type Source = { m: Model; version: number; lastEvent: number; refreshing: boolean; dirty: boolean; lastRefresh: number; teamsAt: number };

export function start(cfg: Config = loadConfig()) {
  // the first factory must be there; another one that cannot be opened is left out and never stops the page
  const sources: Source[] = [];
  for (const c of [cfg, ...cfg.extra.map((e) => other(cfg, e))]) {
    try { sources.push({ m: new Model(c, new DatabaseSync(c.ledger, { readOnly: true })), version: -1, lastEvent: 0, refreshing: false, dirty: false, lastRefresh: 0, teamsAt: 0 }); }
    catch (e) { if (c === cfg) throw e; console.error(`factory ${c.name} left out: ${(e as Error).message}`); }
  }
  const pages = new Pages(sources.map((s) => s.m));
  const sessions = new Map<string, number>();
  const clients = new Set<ServerResponse>();

  // The team folders change seldom: read at the start and then every ten minutes. A factory that does not know this view is no error, the pages then name the stages alone.
  const asked = new Map<string, ReturnType<typeof factory.viewJson>>();   // factories with the same program have the same teams: one question at a time for all of them
  async function readTeams(s: Source) {
    if (s.teamsAt && Date.now() - s.teamsAt < 600_000) return;
    s.teamsAt = Date.now();
    try { const bin = s.m.cfg.factoryBin, v = await (asked.get(bin) || asked.set(bin, factory.viewJson(s.m.cfg, ["teams"]).finally(() => asked.delete(bin))).get(bin)!); if (v.contract === 1) s.m.forms = forms(v); } catch { /* it keeps what it knew */ }
  }
  async function refresh(s: Source) {
    // a change that arrives during a refresh or inside the one-second throttle is never lost: it marks the cache dirty
    if (s.refreshing || Date.now() - s.lastRefresh < 1000) { s.dirty = true; return; }
    s.refreshing = true;
    s.dirty = false;
    try {
      const [overview, points] = await Promise.all([factory.viewJson(s.m.cfg, ["overview"]), factory.viewJson(s.m.cfg, ["points"]), readTeams(s)]);
      if (overview.contract !== 1 || points.contract !== 1) throw new Error(`contract ${overview.contract} is not the supported 1`);
      s.m.views = { overview, points };
      s.m.viewError = "";
      s.m.lastGood = Date.now() / 1000;
    } catch (e) {
      s.m.viewError = (e as Error).message.slice(0, 300);
    } finally {
      s.refreshing = false;
      s.lastRefresh = Date.now();
      s.m.lastRead = Date.now() / 1000;
    }
  }
  const read = () => Math.max(...sources.map((s) => s.m.lastRead));

  const catchUp = setInterval(() => sources.forEach(async (s) => {   // catch up on a dirty cache, and keep retrying while the view reports an error
    if ((s.dirty || s.m.viewError || (isSeveral(s.m) && Date.now() - s.lastRefresh > 60_000)) && !s.refreshing && Date.now() - s.lastRefresh >= 1000) {
      const before = s.m.viewError;
      await refresh(s);
      if (!s.m.viewError || s.m.viewError !== before) broadcast("ledger", { events: [], read: read() });   // no tab flood while broken
    }
  }), 300);

  function broadcast(kind: string, data: unknown) {
    for (const c of clients) c.write(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`);
  }

  async function poll(s: Source) {
    try {
      const v = (s.m.one("PRAGMA data_version") as any).data_version, ev = s.m.one("SELECT COALESCE(MAX(id), 0) AS m FROM events").m;
      if (v !== s.version || ev !== s.lastEvent) {
        s.version = v;
        const fresh = s.m.all("SELECT id, kind, project FROM events WHERE id > ? ORDER BY id LIMIT 50", s.lastEvent);
        s.lastEvent = ev;
        await refresh(s);
        if (!isSeveral(s.m)) for (const x of sources) if (isSeveral(x.m)) x.dirty = true;   // the states and the costs of a project come from the ledgers of its teams
        broadcast("ledger", { events: fresh, read: read() });
      }
    } catch (e) {
      s.m.viewError = `ledger read failed: ${(e as Error).message}`.slice(0, 300);
    }
  }
  const timer = setInterval(() => sources.forEach(poll), 500);
  let specWatch: ReturnType<typeof watch> | null = null;
  if (existsSync(cfg.spec)) specWatch = watch(cfg.spec, () => broadcast("spec", {}));

  // the page that follows an action shows its effect: read the factory again before the owner is told "Saved", but do not hold the answer up for long
  async function reread(s: Source) {
    const fresh = (async () => { while (s.refreshing) await new Promise((r) => setTimeout(r, 20)); s.lastRefresh = 0; await refresh(s); broadcast("ledger", { events: [], read: read() }); })().catch(() => {});
    await Promise.race([fresh, new Promise((r) => setTimeout(r, 5000))]);
  }
  // one owner action on one factory: check it against what is open now, then let the CLI decide
  async function act(s: Source, b: any, request: string): Promise<{ code: number; body: any }> {
    const { m } = s, refuse = (code: number, status: string, why: string) => {
      factory.journalRefusal(m.cfg, b, status, why);   // every refusal leaves a journal line too
      return { code, body: { status, why } };
    };
    let repeats: number[] = [];
    if (b.action === "answer") {
      // a second click with the same request id is "already applied", even after the point left the open list
      const seen = request ? m.one("SELECT id FROM decisions WHERE request=?", request) : null;
      if (seen) return { code: 200, body: { status: "already", code: 2, out: { decision: seen.id }, request } };
      if (m.viewError) return refuse(503, "refused", "read-only: " + m.viewError);
      const p = (m.views.points?.points || []).find((x: any) => String(x.record) === String(b.args?.record));
      if (!p) return refuse(409, "conflict", "this point is no longer open");
      // the owner answers what the page shows: the study chosen there and the text of the question there must be the ones of this record
      if (typeof b.args?.body_sha !== "string" || !b.args.body_sha || typeof b.shown?.study !== "string") return refuse(400, "refused", "the page did not say which question it showed. Load it again");
      if (b.shown.study !== p.project) return refuse(409, "conflict", "the page showed another study than the one of this answer");
      if (b.args.body_sha !== p.body_sha) return refuse(409, "conflict", "the text of the question is not the one that the page showed");
      const c = String(b.args?.choice || "");
      if (p.options.length && !p.options.includes(c) && !c.toLowerCase().startsWith("other"))
        return refuse(400, "refused", "not an option of this point");
      repeats = m.cards().find((x) => x.point?.record === p.record)?.repeats || [];
    } else if (b.action === "later" || b.action === "back") {
      const item = String(b.args?.item || "");
      if (!/^design:[A-Za-z0-9._-]{1,80}:[0-9a-f]{64}$/.test(item)) return refuse(400, "refused", "nothing to put off");
      try { factory.putOff(m.cfg, item, b.action === "later", request); } catch (e) { return refuse(400, "refused", (e as Error).message); }
      broadcast("ledger", { events: [], read: read() });
      return { code: 200, body: { status: "applied", code: 0, out: null, request } };
    } else if (TALK.has(b.action)) {   // an interview or a card: of this ledger, and of the project that the page showed
      if (m.viewError) return refuse(503, "refused", "read-only: " + m.viewError);
      const r = m.one("SELECT project FROM records WHERE id=? AND kind=?", Number(b.args?.record) || 0, b.action === "withdraw" ? "expert_card" : "interview");
      if (!r) return refuse(409, "conflict", b.action === "withdraw" ? "there is no such card" : "there is no such interview");
      if (b.shown?.study !== r.project) return refuse(409, "conflict", "the page showed another project");
      if (b.action === "withdraw" && !String(b.args?.reason || "").trim()) return refuse(400, "refused", "say why you withdraw it");
    } else if (b.action !== "stop" && m.viewError) {   // stop always works, also while the view is broken
      return refuse(503, "refused", "read-only: " + m.viewError);
    }
    if (b.action === "start" && b.shown?.study !== b.args?.project) return refuse(409, "conflict", "the page showed another study than the one to start");
    let r: factory.Result;
    try { r = await factory.run(m.cfg, String(b.action), b.args || {}, request); }
    catch (e) { return refuse(400, "refused", (e as Error).message); }
    // the factory saves an answer that it cannot act on and says so in the effect: that is no success for the owner
    const effect = String(r.out?.effect || "");
    if (r.status === "applied" && !effect.startsWith("REFUSED")) {
      for (const n of repeats) await factory.run(m.cfg, "answer", { record: n, choice: `other: the same question, answered as record ${b.args.record}` }, randomUUID());
    }
    // a started study runs at once, alone: the other waiting work of the factory stays where it is
    if (b.action === "start" && r.status === "applied") {
      const p = await factory.run(m.cfg, "pilot", { project: b.args.project }, randomUUID());
      r.out = { ...r.out, running: p.status === "applied", busy: p.code === 4, why: p.status === "applied" ? "" : p.out?.why };
    }
    if (b.action === "answer" && ["applied", "already"].includes(r.status)) for (const n of [Number(b.args.record), ...(r.status === "applied" && !effect.startsWith("REFUSED") ? repeats : [])]) m.answered.add(n);
    await reread(s);
    return { code: 200, body: effect.startsWith("REFUSED") ? { ...r, status: "no effect" } : r };
  }

  function cookie(req: IncomingMessage, name: string) {
    for (const part of (req.headers.cookie || "").split(";")) {
      const [k, ...v] = part.trim().split("=");
      if (k === name) return v.join("=");
    }
    return "";
  }

  function send(res: ServerResponse, code: number, body: string | Buffer, type = "text/html; charset=utf-8", extra: Record<string, string> = {}) {
    res.writeHead(code, { "Content-Type": type, "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                          "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", ...extra });
    res.end(body);
  }

  function readBody(req: IncomingMessage): Promise<string> {
    return new Promise((resolve, reject) => {
      let b = "";
      req.on("data", (c) => { b += c; if (b.length > 64_000) { reject(new Error("body too large")); req.destroy(); } });
      req.on("end", () => resolve(b));
    });
  }

  const server = createServer(async (req, res) => {
    try {
      const host = req.headers.host || "";
      // one host name of its own: the browser keeps this cookie away from other local ports (Langfuse, agents' servers)
      if (host !== `${cfg.host}:${cfg.port}`) return send(res, 421, "wrong host", "text/plain");   // also stops DNS rebinding
      const url = new URL(req.url || "/", `http://${host}`);
      const path = url.pathname;

      if (path === "/login" && req.method === "GET")
        return send(res, 200, layout("Log in", `<p id="msg">Logging in...</p><script src="/static/login.js"></script>`, "", "", true));
      if (OPEN.has(path)) return serveStatic(res, path);

      if (process.env.FACTORY_CP_DEMO === "1" && req.method !== "GET" && req.method !== "HEAD") {   // the demo has nothing to change, so it takes nothing
        try { await readBody(req); } catch { return; }   // read to its end first: else the connection can break before the answer arrives
        return send(res, 403, JSON.stringify({ status: "demo", why: "this is a demo, so nothing changes" }), "application/json");
      }
      if (req.method === "POST") {   // CSRF: JSON only, own origin, custom header
        if (!(req.headers["content-type"] || "").startsWith("application/json") || req.headers.origin !== `http://${host}`
            || req.headers["x-factory-cp"] !== "1")
          return send(res, 403, JSON.stringify({ status: "refused", why: "request check failed" }), "application/json");
      }
      if (path === "/login" && req.method === "POST") {
        let token: unknown;
        try { token = JSON.parse(await readBody(req) || "{}").token; } catch { token = null; }
        if (typeof token !== "string" || !/^[0-9a-f]{48}$/.test(token)) return send(res, 401, JSON.stringify({ status: "refused" }), "application/json");
        const want = existsSync(cfg.tokenFile) ? readFileSync(cfg.tokenFile, "utf8").trim() : "";
        const ok = want && typeof token === "string" && token.length === want.length && timingSafeEqual(Buffer.from(token), Buffer.from(want));
        if (!ok) return send(res, 401, JSON.stringify({ status: "refused" }), "application/json");
        newToken(cfg);   // single use: the link in the browser history is dead now
        const sid = randomBytes(32).toString("hex");
        sessions.set(sid, Date.now() / 1000);
        return send(res, 200, JSON.stringify({ status: "ok" }), "application/json",
                    { "Set-Cookie": `cp_session=${sid}; Path=/; HttpOnly; SameSite=Strict; Max-Age=${SESSION_IDLE_S}` });
      }

      const peer = (req.socket.remoteAddress || "").replace(/^::ffff:/, "");
      const noLogin = cfg.noLoginFrom.includes(peer);   // addresses that the settings let in without a login
      const sid = cookie(req, "cp_session");
      const seen = sessions.get(sid);
      if (!noLogin && (!sid || !seen || Date.now() / 1000 - seen > SESSION_IDLE_S)) {
        if (sid) sessions.delete(sid);
        return send(res, 401, layout("Log in", "<p>Not logged in. Run <code>factory-cp open</code> in a terminal.</p>", "", "", true));
      }
      if (!noLogin) sessions.set(sid, Date.now() / 1000);

      if (path.startsWith("/static/")) return serveStatic(res, path);
      if (path === "/events") {
        res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", "Content-Security-Policy": CSP });
        res.write(`event: hello\ndata: ${JSON.stringify({ read: read() })}\n\n`);
        clients.add(res);
        req.on("close", () => clients.delete(res));
        return;
      }
      if (req.method === "POST" && path === "/api/action") {
        let b: any;
        try { b = JSON.parse(await readBody(req) || "{}"); } catch { b = null; }
        const refuse = (code: number, status: string, why: string) => {
          factory.journalRefusal(cfg, b, status, why);
          return send(res, code, JSON.stringify({ status, why }), "application/json");
        };
        if (!b || typeof b !== "object") return refuse(400, "refused", "the request body is not JSON");
        const request = String(b.request || "");
        // stop and resume without a name mean every factory on the page; everything else goes to exactly one
        const all = (b.action === "stop" || b.action === "resume") && !b.factory;
        const to = all ? sources.filter((x) => b.action === "stop" || x.m.stopped() || sources.length === 1) : sources.filter((x) => (b.factory ? x.m.cfg.name === String(b.factory) : sources.length === 1));   // record numbers repeat between ledgers: never guess
        if (!to.length) return refuse(400, "refused", all ? "the factory is not stopped" : "the action names no factory on this page");
        const done = await Promise.all(to.map((x) => act(x, b, request)));
        const worst = done.find((d) => d.code !== 200) || done.find((d) => d.body.status !== "applied") || done[0];
        return send(res, worst.code, JSON.stringify(worst.body), "application/json");
      }
      if (req.method !== "GET") return send(res, 405, "method not allowed", "text/plain");

      await Promise.all(sources.filter((x) => !x.m.lastRead).map(refresh));
      for (let i = 0; i < 200 && sources.some((x) => !x.m.lastRead); i++) await new Promise((r) => setTimeout(r, 50));   // the first read runs already: a page before its end would be empty
      const name = (s: string) => { try { return decodeURIComponent(s); } catch { return ""; } };
      const q = (k: string) => (url.searchParams.get(k) || "").slice(0, 80);
      if (path === "/") return send(res, 200, pages.overview(q("view"), q("study"), cookie(req, "cp_view"), cookie(req, "cp_tabs"), q("lab")));
      if (path === "/studies") return send(res, 200, pages.studies(q("view"), q("study")));
      if (path === "/results") return send(res, 200, pages.results(q("view"), q("study")));
      if (path === "/money") return send(res, 200, pages.money(q("days")));
      if (path === "/teams") return send(res, 200, pages.teams());
      if (path === "/views") return send(res, 200, pages.catalog(cookie(req, "cp_view"), cookie(req, "cp_tabs")));
      if (path === "/views.css") return send(res, 200, styles(), "text/css", { "Cache-Control": "max-age=60" });
      if (path === "/notes") return send(res, 200, pages.notes());
      if (path === "/factory.svg") {   // the picture carries its font inside, so this one answer may read a font from data:
        const h = pages.picture(url.searchParams.get("theme") === "dark", q("view") || cookie(req, "cp_view"));
        return h ? send(res, 200, h, "image/svg+xml", { "Content-Security-Policy": `${CSP}; font-src 'self' data:`, "Content-Disposition": 'inline; filename="factory.svg"' }) : send(res, 404, "no lab to draw", "text/plain");
      }
      if (path === "/floor" || path === "/datasets") return send(res, 302, "", "text/plain", { Location: "/" });   // pages that are gone
      if (path === "/spec") return send(res, 200, pages.spec());
      let m = path.match(/^\/frag\/side\/((?:level:|lab:)?[A-Za-z0-9._%-]{1,120})$/);
      if (m) { const h = pages.side(m[1] === "none" ? "" : name(m[1])); return h === null ? send(res, 404, "") : send(res, 200, h); }
      m = path.match(/^\/lab\/([^/?#]{1,120})$/);
      if (m) { const h = pages.lab(name(m[1]), q("in"), q("stage")); return h ? send(res, 200, h) : send(res, 404, pages.page("Not found", "<h1>No such lab.</h1>")); }
      m = path.match(/^\/frag\/lab\/([^/?#]{1,120})\/([a-z]{1,20})$/);
      if (m) { const h = pages.labFragment(name(m[1]), q("in"), m[2]); return h === null ? send(res, 404, "") : send(res, 200, h); }
      m = path.match(/^\/project\/([A-Za-z0-9._-]{1,80})$/);
      const own = m && pages.labOfProject(m[1]); if (own) return send(res, 302, "", "text/plain", { Location: own });   // the page of the lab itself
      if (m) { const h = pages.project(m[1], q("stage")); return h ? send(res, 200, h) : send(res, 404, pages.page("Not found", "<h1>No such project.</h1>")); }
      m = path.match(/^\/project\/([A-Za-z0-9._-]{1,80})\/file\/([^?#]{1,600})$/);
      if (m) { let f = ""; try { f = decodeURIComponent(m[2]); } catch { /* not a name */ } const h = f && pages.file(m[1], f); return h ? send(res, 200, h) : send(res, 404, pages.page("Not found", "<h1>No such file.</h1>")); }
      m = path.match(/^\/frag\/project\/([A-Za-z0-9._-]{1,80})\/([a-z]{1,20})$/);
      if (m) { const h = pages.projectFragment(m[1], m[2]); return h === null ? send(res, 404, "") : send(res, 200, h); }
      m = path.match(/^\/report\/([A-Za-z0-9._-]{1,80})$/);
      if (m) return send(res, 302, "", "text/plain", { Location: `/project/${m[1]}#report` });   // the report is part of the study page now
      m = path.match(/^\/study\/([a-z0-9-]{1,40})$/);
      if (m) { const h = pages.other(m[1]); return h ? send(res, 200, h) : send(res, 404, pages.page("Not found", "<h1>No such study.</h1>")); }
      m = path.match(/^\/chart\/([A-Za-z0-9._-]{1,80})\/([A-Za-z0-9._-]{1,90})$/);
      if (m) { const o = pages.where(m[1]), b = o && chartFile(o, m[1], m[2]); return b ? send(res, 200, b, "image/png", { "Cache-Control": "private, max-age=300" }) : send(res, 404, "not found", "text/plain"); }
      m = path.match(/^\/frag\/view\/([a-z][a-z0-9-]{0,30})$/);
      if (m) { const h = pages.drawn(m[1]); return h === null ? send(res, 404, "") : send(res, 200, h); }
      m = path.match(/^\/frag\/([a-z]{1,20})$/);
      if (m) { const h = pages.fragment(m[1], cookie(req, "cp_view"), cookie(req, "cp_tabs")); return h === null ? send(res, 404, "") : send(res, 200, h); }
      m = path.match(/^\/run\/([A-Za-z0-9-]{1,40})$/);
      if (m) { const h = pages.run(m[1]); return h ? send(res, 200, h) : send(res, 404, pages.page("Not found", "<h1>No such run.</h1>")); }
      return send(res, 404, pages.page("Not found", `<p>Nothing at ${esc(path)}.</p>`));
    } catch (e) {
      return send(res, 500, `server error: ${esc((e as Error).message)}`, "text/plain");
    }
  });

  function serveStatic(res: ServerResponse, path: string) {
    const f = staticPath(path);
    if (!f || !existsSync(f)) return send(res, 404, "not found", "text/plain");
    return send(res, 200, readFileSync(f), TYPES[extname(f)] || "text/plain", { "Cache-Control": "max-age=60" });
  }

  // listen on cfg.bind: loopback by default (127.0.0.1 and ::1). Extra addresses (an address in a private network) only by config.
  const [first, ...rest] = cfg.bind.length ? cfg.bind : ["127.0.0.1"];
  server.listen(cfg.port, first);
  const extra = rest.map((addr) => {
    const s = createServer((req, res) => server.emit("request", req, res));
    s.on("error", () => undefined);   // a missing address (no IPv6, network down) keeps the other listeners
    s.listen(cfg.port, addr);
    return s;
  });
  sources.forEach(poll);
  return {
    server, sessions, pages,
    close: () => new Promise<void>((r) => { clearInterval(timer); clearInterval(catchUp); specWatch?.close(); for (const s of extra) s.close(); for (const c of clients) c.end(); server.close(() => r()); for (const x of sources) x.m.db.close(); }),
  };
}

if (import.meta.main) {   // also true when started through a symlinked path
  const cfg = loadConfig();
  start(cfg);
  console.log(`factory control plane on http://${cfg.host}:${cfg.port} (bound to 127.0.0.1 and ::1, state ${cfg.state})`);
}
