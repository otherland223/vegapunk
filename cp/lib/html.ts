// HTML rendering. Every value from the ledger or from agents goes through esc(). The only HTML taken as is
// comes from the lab definition's detail sections, which the Python pack builds with escaped values.
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const CP = join(dirname(fileURLToPath(import.meta.url)), "..");

export function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

// ---------- brand and glyphs (from assets/vegapunk-icon.svg) ----------
const CORE = "M216 72 C300 72 352 222 352 300 C352 380 292 436 216 436 C140 436 80 380 80 300 C80 222 132 72 216 72 Z";
const PODS = [["#14d07a", 122], ["#5b8cff", 214], ["#ffb02e", 306]] as const;
export const BRAND = `<svg class="brandmark" viewBox="60 52 416 404" aria-hidden="true"><path d="${CORE}" fill="#f4f7fb"/><g stroke="#0d1b4a" stroke-width="16">${
  PODS.map(([c, y]) => `<rect x="246" y="${y}" width="210" height="84" rx="42" fill="${c}"/>`).join("")}</g></svg>`;
const FAVICON = "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112" fill="#0d1b4a"/><path d="${CORE}" fill="#f4f7fb"/><g stroke="#0d1b4a" stroke-width="16">${
  PODS.map(([c, y]) => `<rect x="246" y="${y}" width="210" height="84" rx="42" fill="${c}"/>`).join("")}</g></svg>`);

const GLYPHS: Record<string, string> = {
  check: `<path d="M3 8.5 6.5 12 13 4.5"/>`,
  cross: `<path d="M4 4 12 12M12 4 4 12"/>`,
  back: `<path d="M6.5 3.5 3 7l3.5 3.5M3.5 7H10a3 3 0 0 1 0 6H8"/>`,
  you: `<path d="M8 1.8 14.2 8 8 14.2 1.8 8z" fill="currentColor"/>`,
  dot: `<circle cx="8" cy="8" r="4.5" fill="currentColor"/>`,
  ring: `<circle cx="8" cy="8" r="4.8" stroke-dasharray="3 2.4"/>`,
  open: `<circle cx="8" cy="8" r="4.8"/>`,
  pause: `<path d="M5.5 4v8M10.5 4v8"/>`,
  stop: `<rect x="4" y="4" width="8" height="8" rx="1.5" fill="currentColor"/>`,
  next: `<path d="M6 3.5 10.5 8 6 12.5"/>`,
  lock: `<rect x="3.5" y="7" width="9" height="6.5" rx="1.5"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/>`,
};
export function icon(name: string): string {
  return `<svg class="g" viewBox="0 0 16 16" aria-hidden="true">${GLYPHS[name] || GLYPHS.dot}</svg>`;
}

// a definition that shows on hover and on keyboard focus
export function def(text: string, label = "Definition"): string {
  return `<button type="button" class="def" data-tip="${esc(text)}" aria-label="${esc(`${label}: ${text}`)}">?</button>`;
}

export function chip(cls: string, glyph: string, text: string, tip = ""): string {
  return `<span class="chip ${esc(cls)}"${tip ? ` data-tip="${esc(tip)}"` : ""}>${icon(glyph)}${esc(text)}</span>`;
}

// the floor (one belt per lab team) is a separate module: the shell uses it only when it is installed
export function floorAssets(): { page: boolean; js: boolean } {
  return { page: existsSync(join(CP, "lib", "floor.ts")), js: existsSync(join(CP, "static", "floor.js")) };
}

// bare: the login pages have no session yet, so they load no script and show no live state
export function layout(title: string, body: string, active = "", status = "", bare = false): string {
  const nav = [["/", "Overview"], [floorAssets().page ? "/floor" : "/#floor", "Floor"], ["/datasets", "Data"], ["/spec", "Specification"]]
    .map(([h, t]) => `<a href="${h}"${active === h ? ' class="on" aria-current="page"' : ""}>${t}</a>`).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}</title><link rel="icon" href="${FAVICON}"><link rel="stylesheet" href="/static/style.css"><link rel="stylesheet" href="/static/floor.css"><link rel="stylesheet" href="/static/dim.css"></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="bar deep"><a class="name" href="/">${BRAND}<span>Vegapunk</span></a>${process.env.FACTORY_CP_DEMO === "1" ? chip("human", "open", "Demo data") : ""}<nav aria-label="Pages">${nav}</nav><span class="sp"></span>
${status ? `<div class="status" data-frag="/frag/status">${status}</div>` : ""}${bare ? "" : `<span class="live" id="live" role="status">connecting</span>`}</header>
<main id="main">${body}</main><div id="toast" role="status" aria-live="polite"></div>
${bare ? "" : `<script src="/static/app.js"></script>`}</body></html>`;
}

// ---------- values ----------
export function when(t: number | null | undefined): string {   // UTC, for the raw tables
  if (!t) return "";
  return new Date(t * 1000).toISOString().replace("T", " ").slice(0, 19);
}

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function day(t: number): string {
  const d = new Date(t * 1000);
  return `${d.getDate()} ${MON[d.getMonth()]}`;
}
export function clock(t: number): string {
  const d = new Date(t * 1000);
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
export function stamp(t: number | null | undefined): string {   // local time, UTC on hover
  if (!t) return "";
  return `<time datetime="${new Date(t * 1000).toISOString()}" title="${when(t)} UTC">${day(t)} ${clock(t)}</time>`;
}

export function dur(s: number | null | undefined): string {
  if (s === null || s === undefined || !Number.isFinite(s)) return "unknown";
  s = Math.max(0, s);
  if (s < 60) return `${Math.round(s)}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}m`;
  return s < 10 * 86400 ? `${(s / 86400).toFixed(1)} d` : `${Math.round(s / 86400)} d`;
}

export function money(v: number | null | undefined): string {
  return v === null || v === undefined ? "unknown" : `${v.toFixed(3)} USD`;
}
export function usd(v: number | null | undefined): string {   // compact form for tiles and charts
  if (v === null || v === undefined || !Number.isFinite(v)) return "unknown";
  if (v >= 100) return "$" + Math.round(v).toLocaleString("en-US");
  if (v > 0 && v < 0.1) return "$" + v.toFixed(3);
  return "$" + v.toFixed(2);
}
// a sum over runs: the known part, how many finished runs have no known cost, and how many are still open
export type Cost = { known: number; unknown: number; open: number; n: number };
export function costText(c: Cost): string {
  if (c.n && c.unknown === c.n) return "unknown";
  if (c.n && c.unknown + c.open === c.n) return c.unknown ? "unknown" : "not known yet";
  return usd(c.known) + (c.unknown ? ` + ${c.unknown} unknown` : "");
}
export function num(v: number): string { return v.toLocaleString("en-US"); }
export function plural(n: number, one: string, many = one + "s"): string { return `${num(n)} ${n === 1 ? one : many}`; }

export function pill(cls: string, text: string): string {
  return `<span class="pill ${esc(cls)}">${esc(text)}</span>`;
}
