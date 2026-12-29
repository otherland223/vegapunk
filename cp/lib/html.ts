// HTML rendering. Every value from the ledger or from agents goes through esc(). The only HTML taken as is
// comes from the lab definition's detail sections, which the Python pack builds with escaped values.

export function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

const FAVICON = "data:image/svg+xml," + encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#f1f2ef"/><path d="M16 5l12 6-12 6-12-6z" fill="#e8482d"/><path d="M4 12l12 6v9L4 21z" fill="#a4220d"/><path d="M28 12l-12 6v9l12-6z" fill="#cf2e14"/></svg>`);

// the sign of Vegapunk: one core, and the teams that plug into it (assets/vegapunk-icon.svg without its ground)
export const LOGO = `<svg class="logo" viewBox="76 68 370 372" aria-hidden="true"><path class="core" d="M216 72C300 72 352 222 352 300C352 380 292 436 216 436C140 436 80 380 80 300C80 222 132 72 216 72Z"/><g class="pods"><rect x="246" y="126" width="196" height="80" rx="40"/><rect x="246" y="216" width="196" height="80" rx="40"/><rect x="246" y="306" width="196" height="80" rx="40"/></g></svg>`;
// bare: the login pages have no session yet, so they load no script of the app and show no live state
export function layout(title: string, body: string, active = "", status = "", bare = false, read = 0): string {   // read: when the factory was last read, so that the page notices a change between its making and its first live signal
  const nav = [["/", "Overview"], ["/studies", "Projects"], ["/results", "Results"], ["/money", "Money"], ["/teams", "Teams"]].map(([h, t]) => `<a href="${h}"${active === h ? ' aria-current="page"' : ""}>${t}</a>`).join("");
  return `<!doctype html><html lang="en" data-theme="dark"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}${title === "Vegapunk" ? "" : " · Vegapunk"}</title><link rel="icon" href="${FAVICON}"><script src="/static/theme.js"></script><link rel="preload" href="/static/fonts/bricolage-grotesque-wght.woff2" as="font" type="font/woff2" crossorigin><link rel="stylesheet" href="/static/tokens.css"><link rel="stylesheet" href="/static/draw.css"><link rel="stylesheet" href="/static/style.css">${bare ? "" : `<link rel="stylesheet" href="/views.css">`}</head>
<body data-read="${read}"><a class="skip" href="#main">Skip to content</a>${body.includes('id="asks"') ? '<a class="skip" href="#asks">Skip to the questions</a>' : ""}<div class="page"><header class="mast">${active === "/" ? "" : `<a class="name" href="/">${LOGO}Vegapunk</a>`}${bare ? "" : `<nav aria-label="Pages">${nav}</nav>${process.env.FACTORY_CP_DEMO === "1" ? `<span class="mut">Demo, all invented</span>` : ""}<span id="live" role="status"></span><span class="bar" data-frag="/frag/status">${status}</span>`}</header>
<main id="main">${body}</main><div class="end"></div></div><div id="toast" role="status" aria-live="polite"></div>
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

// a time that has passed, in one rounded unit: "28 minutes", "5 hours", "3 days". static/app.js counts on in the same words
export function span(s: number): string {
  s = Math.max(0, s); const one = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
  return s < 60 ? one(Math.floor(s), "second") : s < 3570 ? one(Math.round(s / 60), "minute") : s < 84600 ? one(Math.round(s / 3600), "hour") : one(Math.round(s / 86400), "day");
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
// how often reviewers or checks sent work back, for lists and small rooms: the ring sign and the number. "" when it never was
export function rounds(n: number): string {
  return n > 0 ? `<span class="rnd"><svg viewBox="0 0 16 16" aria-hidden="true"><rect x="1" y="1" width="14" height="14" rx="4.5"/><rect x="5" y="5" width="6" height="6" rx="2"/></svg><b aria-hidden="true">${num(n)}</b><span class="vh">sent back ${n === 1 ? "once" : `${num(n)} times`}</span></span>` : "";
}
