// Demo of the control plane with an invented ledger: node cp/demo/demo.ts [--port=7499] [--live]
// It makes a temporary state folder, fills it (seed.py) and starts the server on its own port and its own host name,
// so the session cookie of a real control plane stays untouched. --live moves one project every eight seconds.
// The page can only read: the demo's factory command allows `view` and refuses everything else, so no agent ever starts.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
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
  FACTORY_BIN: bin, FACTORY_DEMO_BIN: join(ROOT, "bin-factory"), FACTORY_SPEC: join(dir, "none.html"), FACTORY_CP_DEMO: "1" });
writeFileSync(bin, `#!/bin/sh\n[ "$1" = view ] || { echo '{"status":"refused","why":"this is a demo: nothing can be changed"}'; exit 4; }\nexec "$FACTORY_DEMO_BIN" "$@"\n`, { mode: 0o700 });
const seed = (what: string) => execFileSync("/usr/bin/python3", [join(HERE, "seed.py"), what], { env: process.env, stdio: "inherit" });
seed("create");

const { start, newToken } = await import("../server.ts");
const { loadConfig } = await import("../lib/config.ts");
writeFileSync(join(state, "control", "words.json"), readFileSync(join(HERE, "words.json")));
const cfg = loadConfig(), srv = start(cfg);
console.log(`demo control plane (invented data) on http://${cfg.host}:${port}\nopen this link once: http://${cfg.host}:${port}/login#t=${newToken(cfg)}\nthen go to http://${cfg.host}:${port}/`);
const timer = process.argv.includes("--live") ? setInterval(() => seed("step"), 8000) : null;
for (const sig of ["SIGINT", "SIGTERM"] as const) process.on(sig, async () => { if (timer) clearInterval(timer); await srv.close(); rmSync(dir, { recursive: true, force: true }); process.exit(0); });
