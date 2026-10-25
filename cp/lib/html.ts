// HTML rendering. Every value from the ledger or from agents goes through esc(). The only HTML taken as is
// comes from the lab definition's detail sections, which the Python pack builds with escaped values.

export function esc(v: unknown): string {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]!);
}

export function layout(title: string, body: string, active = ""): string {
  const nav = [["/", "Overview"], ["/datasets", "Data"], ["/spec", "Specification"]]
    .map(([h, t]) => `<a href="${h}"${active === h ? ' class="on"' : ""}>${t}</a>`).join("");
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(title)}</title><link rel="stylesheet" href="/static/style.css"></head>
<body><header class="bar"><span class="name">Factory control plane</span><nav>${nav}</nav><span class="sp"></span>
<span class="live" id="live">connecting</span></header><main>${body}</main>
<script src="/static/app.js"></script></body></html>`;
}

export function when(t: number | null | undefined): string {
  if (!t) return "";
  return new Date(t * 1000).toISOString().replace("T", " ").slice(0, 19);
}

export function money(v: number | null | undefined): string {
  return v === null || v === undefined ? "unknown" : `${v.toFixed(3)} USD`;
}

export function pill(cls: string, text: string): string {
  return `<span class="pill ${esc(cls)}">${esc(text)}</span>`;
}
