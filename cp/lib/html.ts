// HTML rendering. Every value from the ledger or from agents goes through esc(). The only HTML taken as is
// comes from the lab definition's detail sections, which the Python pack builds with escaped values.

export function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

const FAVICON = "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#20262D"/><rect x="3" y="18" width="26" height="8" rx="4" fill="#52606D"/><rect x="9" y="7" width="14" height="11" rx="2" fill="#8CCFE3"/></svg>`);

// bare: the login pages have no session yet, so they load no script and show no live state
export function layout(title: string, body: string, active = "", status = "", bare = false): string {
  const nav = [["/", "Home"], ["/results", "Results"]].map(([h, t]) => `<a href="${h}"${active === h ? ' aria-current="page"' : ""}>${t}</a>`).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}${title === "Vegapunk" ? "" : " · Vegapunk"}</title><link rel="icon" href="${FAVICON}"><link rel="stylesheet" href="/static/style.css"></head>
<body><a class="skip" href="#main">Skip to content</a><header><b>Vegapunk</b>${bare ? "" : `<nav aria-label="Pages">${nav}</nav><span class="m">${process.env.FACTORY_CP_DEMO === "1" ? "Demo data, all invented · " : ""}<span data-frag="/frag/status">${status}</span> · <span id="live" role="status">connecting</span></span>`}</header>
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

// ---------- plain words ----------
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
export function longDay(t: number): string { const d = new Date(t * 1000); return `${d.getDate()} ${MONTHS[d.getMonth()]}`; }
export function dollars(c: Cost | number): string {   // whole dollars for reading; a cost that is not fully known says so
  const v = typeof c === "number" ? c : c.known, more = typeof c === "number" ? "" : c.unknown ? " or more" : "";
  if (typeof c !== "number" && c.n && c.unknown + c.open === c.n) return "not known";
  return (v === 0 ? "$0" : v < 1 ? "under $1" : "$" + Math.round(v).toLocaleString("en-US")) + more;
}
const COUNT = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"];
export function count(n: number): string { return COUNT[n] || num(n); }
