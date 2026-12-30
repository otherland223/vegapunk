// Paths and settings of the control plane. Everything has an environment override for tests.
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { existsSync, readFileSync } from "node:fs";

export type Config = {
  name: string;           // which factory, when the page shows more than one
  state: string;          // factory state dir (ledger, runs, control journal)
  ledger: string;
  runs: string;
  control: string;        // STATE/control: request journal (0700)
  configDir: string;      // ~/.config/factory-cp (0700): token, config.json
  tokenFile: string;
  factoryBin: string;     // the factory CLI the server calls for every write
  pack: string;           // the team of this ledger, for a team without a command of its own (FACTORY_PACK). "": the command knows it
  spec: string;           // an HTML file of your own, served at /spec (none: the page says so)
  port: number;
  host: string;           // the one host name the server answers to (cookie scope)
  noLoginFrom: string[];  // peer addresses that skip the login. Empty by default.
  bind: string[];         // listen addresses; default loopback only. An address in a private network may be added
  langfuseProject: string;  // the id of the project in Langfuse and the web address of its server. Only with both does a page link there
  langfuseBase: string;
  interviews: string;     // the address under which a person reaches the page of an interview (`factory interview serve`). It stands in the private links
  autostart: boolean;      // a watcher outside this repo starts queued research by itself; only changes what the page says
  extra: { name: string; state: string; bin?: string; team?: string; interviews?: string }[];   // more factories on the same page, each with its own ledger and CLI
};

// the same server settings with the ledger, the runs and the CLI of another factory
export function other(cfg: Config, e: Config["extra"][number]): Config {
  return { ...cfg, name: e.name, state: e.state, ledger: join(e.state, "ledger.sqlite"), runs: join(e.state, "runs"), control: join(e.state, "control"), factoryBin: e.bin || cfg.factoryBin, pack: e.team || "", interviews: webAddress(e.interviews) || cfg.interviews, autostart: false, extra: [] };
}

// an address for links: http or https, without a name or password in it
function webAddress(s: unknown): string {
  try { const u = new URL(String(s ?? "")); return /^https?:$/.test(u.protocol) && !u.username && !u.password ? u.origin + u.pathname.replace(/\/+$/, "") : ""; } catch { return ""; }
}
// @relation(SF-MON-006, scope=range_start)
export function langfuse(cfg: Config, kind: "traces" | "sessions", id: string): string {
  return cfg.langfuseBase && cfg.langfuseProject ? `${cfg.langfuseBase}/project/${encodeURIComponent(cfg.langfuseProject)}/${kind}/${encodeURIComponent(id)}` : "";
}
// @relation(SF-MON-006, scope=range_end)

export function loadConfig(): Config {
  const env = process.env;
  const state = env.FACTORY_STATE || join(homedir(), ".local/share/factory");
  const configDir = env.FACTORY_CP_CONFIG || join(homedir(), ".config/factory-cp");
  let file: Record<string, any> = {};
  const cf = join(configDir, "config.json");
  if (existsSync(cf)) {
    try { file = JSON.parse(readFileSync(cf, "utf8")); } catch { file = {}; }
  }
  let extra: any = file.extra;
  if (env.FACTORY_CP_EXTRA !== undefined) { try { extra = JSON.parse(env.FACTORY_CP_EXTRA || "[]"); } catch { extra = []; } }
  else if (env.FACTORY_STATE) extra = [];   // another state than the default one: a test or a copy never sees the real second factory
  return {
    name: "main",
    pack: "",
    autostart: file.autostart === true,
    extra: (Array.isArray(extra) ? extra : []).filter((e: any) => /^[a-z]{1,20}$/.test(e?.name) && e.name !== "main" && typeof e.state === "string" && (typeof e.bin === "string" || (!e.bin && /^[a-z][a-z0-9_]*$/.test(e.team))) && (e.team === undefined || /^[a-z][a-z0-9_]*$/.test(e.team))),
    state,
    ledger: join(state, "ledger.sqlite"),
    runs: join(state, "runs"),
    control: join(state, "control"),
    configDir,
    tokenFile: join(configDir, "token"),
    factoryBin: env.FACTORY_BIN || file.factoryBin || join(dirname(fileURLToPath(import.meta.url)), "../../bin/factory"),
    spec: env.FACTORY_SPEC || file.spec || "",
    port: Number(env.FACTORY_CP_PORT || file.port || 7480),
    host: env.FACTORY_CP_HOST || file.host || "factory.localhost",
    noLoginFrom: (env.FACTORY_CP_NOLOGIN_FROM || file.noLoginFrom || "").split(",").map((x) => x.trim()).filter(Boolean),
    bind: (env.FACTORY_CP_BIND || file.bind || "127.0.0.1,::1").split(",").map((x) => x.trim()).filter(Boolean),
    interviews: webAddress(env.FACTORY_CP_INTERVIEWS ?? file.interviews) || "http://127.0.0.1:7475",
    langfuseProject: [env.FACTORY_CP_LANGFUSE_PROJECT ?? file.langfuseProject].find((x) => typeof x === "string" && /^[A-Za-z0-9_-]{1,100}$/.test(x)) || "",
    langfuseBase: webAddress(env.FACTORY_CP_LANGFUSE_URL ?? file.langfuseBase),
  };
}
