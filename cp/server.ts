// Factory control plane (D-019): a local web server for the owner. Node 26, no dependencies.
// Reads the ledger read-only, takes computed data from `factory view`, and changes state only by
// running allow-listed `factory` commands. Binds to loopback (more addresses only by config). Never signs a checkpoint.
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { DatabaseSync } from "node:sqlite";
import { randomBytes, timingSafeEqual } from "node:crypto";
import { existsSync, readFileSync, writeFileSync, mkdirSync, chmodSync, watch } from "node:fs";
import { join, dirname, extname, normalize } from "node:path";
import { fileURLToPath } from "node:url";
import { loadConfig, type Config } from "./lib/config.ts";
import { Pages } from "./lib/pages.ts";
import { layout, esc } from "./lib/html.ts";
import * as factory from "./lib/factory.ts";

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = join(HERE, "static");
const SESSION_IDLE_S = 12 * 3600;
const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; " +
            "connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'";
const TYPES: Record<string, string> = { ".js": "text/javascript", ".css": "text/css", ".txt": "text/plain", ".svg": "image/svg+xml" };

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

export function start(cfg: Config = loadConfig()) {
  const db = new DatabaseSync(cfg.ledger, { readOnly: true });
  const pages = new Pages(cfg, db);
  const sessions = new Map<string, number>();
  const clients = new Set<ServerResponse>();
  let version = -1;
  let lastEvent = 0;
  let refreshing = false;
  let dirty = false;
  let lastRefresh = 0;

  async function refresh() {
    // a change that arrives during a refresh or inside the one-second throttle is never lost: it marks the cache dirty
    if (refreshing || Date.now() - lastRefresh < 1000) { dirty = true; return; }
    refreshing = true;
    dirty = false;
    try {
      const [overview, points] = await Promise.all([factory.viewJson(cfg, ["overview"]), factory.viewJson(cfg, ["points"])]);
      if (overview.contract !== 1 || points.contract !== 1) throw new Error(`contract ${overview.contract} is not the supported 1`);
      pages.views = { overview, points };
      pages.viewError = "";
    } catch (e) {
      pages.viewError = (e as Error).message.slice(0, 300);
    } finally {
      refreshing = false;
      lastRefresh = Date.now();
      pages.lastRead = Date.now() / 1000;
    }
  }

  const catchUp = setInterval(async () => {   // catch up on a dirty cache, and keep retrying while the view reports an error
    if ((dirty || pages.viewError) && !refreshing && Date.now() - lastRefresh >= 1000) {
      const before = pages.viewError;
      await refresh();
      if (!pages.viewError || pages.viewError !== before) broadcast("ledger", { events: [], read: pages.lastRead });   // no tab flood while broken
    }
  }, 300);

  function broadcast(kind: string, data: unknown) {
    for (const c of clients) c.write(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`);
  }

  async function poll() {
    try {
      const v = (db.prepare("PRAGMA data_version").get() as any).data_version;
      const ev = (db.prepare("SELECT COALESCE(MAX(id), 0) AS m FROM events").get() as any).m;
      if (v !== version || ev !== lastEvent) {
        version = v;
        const fresh = db.prepare("SELECT id, kind, project FROM events WHERE id > ? ORDER BY id LIMIT 50").all(lastEvent);
        lastEvent = ev;
        await refresh();
        broadcast("ledger", { events: fresh, read: pages.lastRead });
      }
    } catch (e) {
      pages.viewError = `ledger read failed: ${(e as Error).message}`.slice(0, 300);
    }
  }
  const timer = setInterval(poll, 500);
  let specWatch: ReturnType<typeof watch> | null = null;
  if (existsSync(cfg.spec)) specWatch = watch(cfg.spec, () => broadcast("spec", {}));

  function cookie(req: IncomingMessage, name: string) {
    for (const part of (req.headers.cookie || "").split(";")) {
      const [k, ...v] = part.trim().split("=");
      if (k === name) return v.join("=");
    }
    return "";
  }

  function send(res: ServerResponse, code: number, body: string, type = "text/html; charset=utf-8", extra: Record<string, string> = {}) {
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
        return send(res, 200, layout("Log in", `<p id="msg">Logging in...</p><script src="/static/login.js"></script>`));
      if (path === "/static/login.js" || path === "/static/style.css") return serveStatic(res, path);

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
      const noLogin = cfg.noLoginFrom.includes(peer);   // owner's own other machine on the tailnet: no login (temporary)
      const sid = cookie(req, "cp_session");
      const seen = sessions.get(sid);
      if (!noLogin && (!sid || !seen || Date.now() / 1000 - seen > SESSION_IDLE_S)) {
        if (sid) sessions.delete(sid);
        return send(res, 401, layout("Log in", "<p>Not logged in. Run <code>factory-cp open</code> in a terminal.</p>"));
      }
      if (!noLogin) sessions.set(sid, Date.now() / 1000);

      if (path.startsWith("/static/")) return serveStatic(res, path);
      if (path === "/events") {
        res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store", "Content-Security-Policy": CSP });
        res.write(`event: hello\ndata: ${JSON.stringify({ read: pages.lastRead })}\n\n`);
        clients.add(res);
        req.on("close", () => clients.delete(res));
        return;
      }
      if (req.method === "POST" && path === "/api/action") {
        let b: any;
        try { b = JSON.parse(await readBody(req) || "{}"); } catch { b = null; }
        const refuse = (code: number, status: string, why: string) => {
          factory.journalRefusal(cfg, b, status, why);   // every refusal leaves a journal line too
          return send(res, code, JSON.stringify({ status, why }), "application/json");
        };
        if (!b || typeof b !== "object") return refuse(400, "refused", "the request body is not JSON");
        const request = String(b.request || "");
        if (b.action === "answer") {
          // a second click with the same request id is "already applied", even after the point left the open list
          const seen = request ? (db.prepare("SELECT id FROM decisions WHERE request=?").get(request) as any) : null;
          if (seen) return send(res, 200, JSON.stringify({ status: "already", code: 2, out: { decision: seen.id }, request }), "application/json");
          if (pages.viewError) return refuse(503, "refused", "read-only: " + pages.viewError);
          const p = (pages.views.points?.points || []).find((x: any) => String(x.record) === String(b.args?.record));
          if (!p) return refuse(409, "conflict", "this point is no longer open");
          const c = String(b.args?.choice || "");
          if (p.options.length && !p.options.includes(c) && !c.toLowerCase().startsWith("other"))
            return refuse(400, "refused", "not an option of this point");
        } else if (b.action !== "stop" && pages.viewError) {   // stop always works, also while the view is broken
          return refuse(503, "refused", "read-only: " + pages.viewError);
        }
        let r;
        try { r = await factory.run(cfg, String(b.action), b.args || {}, request); }
        catch (e) { return refuse(400, "refused", (e as Error).message); }
        lastRefresh = 0;
        poll();
        return send(res, 200, JSON.stringify(r), "application/json");
      }
      if (req.method !== "GET") return send(res, 405, "method not allowed", "text/plain");

      if (!pages.lastRead) await refresh();
      if (path === "/") return send(res, 200, pages.overview());
      if (path === "/frag/needs") return send(res, 200, pages.needs());
      if (path === "/frag/projects") return send(res, 200, pages.projects());
      if (path === "/frag/running") return send(res, 200, pages.running());
      if (path === "/frag/runs") return send(res, 200, pages.recentRuns());
      if (path === "/datasets") return send(res, 200, pages.datasets());
      if (path === "/spec") return send(res, 200, pages.spec());
      let m = path.match(/^\/project\/([A-Za-z0-9._-]{1,80})$/);
      if (m) { const h = pages.project(m[1]); return h ? send(res, 200, h) : send(res, 404, layout("Not found", "<p>No such project.</p>")); }
      m = path.match(/^\/frag\/project\/([A-Za-z0-9._-]{1,80})\/tasks$/);
      if (m) {
        const h = pages.project(m[1]);
        const part = h?.match(/<div data-frag="\/frag\/project\/[^"]+\/tasks">([\s\S]*?)<\/div><\/section>/);
        return send(res, 200, part ? part[1] : "");
      }
      m = path.match(/^\/run\/([A-Za-z0-9-]{1,40})$/);
      if (m) { const h = pages.run(m[1]); return h ? send(res, 200, h) : send(res, 404, layout("Not found", "<p>No such run.</p>")); }
      return send(res, 404, layout("Not found", `<p>Nothing at ${esc(path)}.</p>`));
    } catch (e) {
      return send(res, 500, `server error: ${esc((e as Error).message)}`, "text/plain");
    }
  });

  function serveStatic(res: ServerResponse, path: string) {
    const f = staticPath(path);
    if (!f || !existsSync(f)) return send(res, 404, "not found", "text/plain");
    return send(res, 200, readFileSync(f, "utf8"), TYPES[extname(f)] || "text/plain", { "Cache-Control": "max-age=60" });
  }

  // listen on cfg.bind: loopback by default (127.0.0.1 and ::1). Extra addresses (a tailnet address) only by config.
  const [first, ...rest] = cfg.bind.length ? cfg.bind : ["127.0.0.1"];
  server.listen(cfg.port, first);
  const extra = rest.map((addr) => {
    const s = createServer((req, res) => server.emit("request", req, res));
    s.on("error", () => undefined);   // a missing address (no IPv6, tailnet down) keeps the other listeners
    s.listen(cfg.port, addr);
    return s;
  });
  poll();
  return {
    server, sessions, pages,
    close: () => new Promise<void>((r) => { clearInterval(timer); clearInterval(catchUp); specWatch?.close(); for (const s of extra) s.close(); for (const c of clients) c.end(); server.close(() => r()); db.close(); }),
  };
}

if (import.meta.main) {   // also true when started through a symlinked path (~/work -> /srv/work)
  const cfg = loadConfig();
  start(cfg);
  console.log(`factory control plane on http://${cfg.host}:${cfg.port} (bound to 127.0.0.1 and ::1, state ${cfg.state})`);
}
