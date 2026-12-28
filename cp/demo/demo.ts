// The site with invented studies, for a visitor without a factory: node cp/demo/demo.ts [--port=7499] [--live]
// It makes a temporary state folder, fills it (seed.py, studies.py) and starts the server on its own port and its own host name,
// so a real control plane and its cookies stay untouched. No login: it listens on this computer only. --live moves one study every eight seconds.
// The page can only read: the server refuses every change (FACTORY_CP_DEMO), and the demo's factory command knows only `view`, so no agent ever starts.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = join(HERE, "..", "..");
const port = Number(process.argv.find((a) => a.startsWith("--port="))?.slice(7) || 7499);
if (!Number.isInteger(port) || port < 1024 || port > 65535 || port === 7480) throw new Error("give a free port other than 7480");

const dir = mkdtempSync(join(tmpdir(), "vegapunk-demo-")), state = join(dir, "state"), bin = join(dir, "factory-view-only");
mkdirSync(join(state, "control"), { recursive: true });
writeFileSync(join(state, "DEMO"), "invented data\n");
for (const k of Object.keys(process.env)) if (k.startsWith("FACTORY_")) delete process.env[k];
Object.assign(process.env, { FACTORY_STATE: state, FACTORY_CP_CONFIG: join(dir, "config"), FACTORY_CP_PORT: String(port), FACTORY_CP_HOST: "demo.localhost",
  FACTORY_BIN: bin, FACTORY_DEMO_BIN: join(ROOT, "bin-factory"), FACTORY_SPEC: join(dir, "none.html"), FACTORY_CP_DEMO: "1", FACTORY_CP_BIND: "127.0.0.1,::1", FACTORY_CP_NOLOGIN_FROM: "127.0.0.1,::1" });
writeFileSync(bin, `#!/bin/sh\n[ "$1" = view ] || { echo '{"status":"refused","why":"this is a demo: nothing can be changed"}'; exit 4; }\nexec "$FACTORY_DEMO_BIN" "$@"\n`, { mode: 0o700 });
const seed = (what: string) => execFileSync("/usr/bin/python3", [join(HERE, "seed.py"), what], { env: process.env, stdio: "inherit" });
seed("create");

const { start } = await import("../server.ts");
const { loadConfig } = await import("../lib/config.ts");
const cfg = loadConfig(), srv = start(cfg);
await new Promise<void>((ok) => srv.server.listening ? ok() : srv.server.once("listening", ok).once("error", (e: Error) => { rmSync(dir, { recursive: true, force: true }); console.error(`The demo cannot start on port ${port}: ${e.message}. Another one: --port=8000`); process.exit(1); }));
console.log(`The demo runs. Every study in it is invented. Open http://${cfg.host}:${port}/ and stop it with Ctrl+C.`);
const timer = process.argv.includes("--live") ? setInterval(() => seed("step"), 8000) : null;
for (const sig of ["SIGINT", "SIGTERM"] as const) process.on(sig, async () => { if (timer) clearInterval(timer); await srv.close(); rmSync(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }); process.exit(0); });
