// Paths and settings of the control plane (D-019). Everything has an environment override for tests.
import { homedir } from "node:os";
import { join } from "node:path";
import { existsSync, readFileSync } from "node:fs";

export type Config = {
  state: string;          // factory state dir (ledger, runs, control journal)
  ledger: string;
  runs: string;
  control: string;        // STATE/control: request journal (0700)
  configDir: string;      // ~/.config/factory-cp (0700): token, config.json
  tokenFile: string;
  factoryBin: string;     // the factory CLI the server calls for every write
  spec: string;           // spec.html served at /spec
  port: number;
  host: string;           // the one host name the server answers to (cookie scope)
  noLoginFrom: string[];  // peer addresses that skip the login (owner, 2026-11-17, temporary). Empty by default.
  bind: string[];         // listen addresses; default loopback only. A tailnet address may be added (owner, 2026-11-17)
  langfuseProject: string;
  langfuseBase: string;
};

export function loadConfig(): Config {
  const env = process.env;
  const state = env.FACTORY_STATE || join(homedir(), ".local/share/factory");
  const configDir = env.FACTORY_CP_CONFIG || join(homedir(), ".config/factory-cp");
  let file: Record<string, string> = {};
  const cf = join(configDir, "config.json");
  if (existsSync(cf)) {
    try { file = JSON.parse(readFileSync(cf, "utf8")); } catch { file = {}; }
  }
  return {
    state,
    ledger: join(state, "ledger.sqlite"),
    runs: join(state, "runs"),
    control: join(state, "control"),
    configDir,
    tokenFile: join(configDir, "token"),
    factoryBin: env.FACTORY_BIN || file.factoryBin || join(homedir(), "work/factory/bin-factory"),
    spec: env.FACTORY_SPEC || file.spec || "/srv/work/studies/docs/factory/spec.html",
    port: Number(env.FACTORY_CP_PORT || file.port || 7480),
    host: env.FACTORY_CP_HOST || file.host || "factory.localhost",
    noLoginFrom: (env.FACTORY_CP_NOLOGIN_FROM || file.noLoginFrom || "").split(",").map((x) => x.trim()).filter(Boolean),
    bind: (env.FACTORY_CP_BIND || file.bind || "127.0.0.1,::1").split(",").map((x) => x.trim()).filter(Boolean),
    langfuseProject: file.langfuseProject || "",
    langfuseBase: file.langfuseBase || "http://127.0.0.1:3000",
  };
}
