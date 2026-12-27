// Small figures as functions: a result on one line, runs as squares, the strength of evidence. They name no colour: style.css gives it.
import { esc } from "./html.ts";
import type { Figure } from "./words.ts";

const LEVEL = { weak: 1, moderate: 2, strong: 3 } as const;
export function strength(w?: string): string {   // three steps and the word
  const n = LEVEL[w as keyof typeof LEVEL];
  return n ? `<span class="ev1"><span class="str" aria-hidden="true">${[1, 2, 3].map((i) => `<i${i <= n ? ' class="on"' : ""}></i>`).join("")}</span>${esc(w![0].toUpperCase() + w!.slice(1))}</span>` : "Not rated";
}
export function squares(gs: { label: string; ok: number; n: number }[]): string {   // each square is one run, filled when the task was solved
  return gs.filter((g) => g.n).map((g) => `<div class="cell"><span>${esc(g.label)}</span><span class="dots${g.n < 9 ? " b" : ""}" aria-hidden="true">${'<i class="on"></i>'.repeat(g.ok)}${"<i></i>".repeat(g.n - g.ok)}</span><span class="n">${g.ok} of ${g.n}</span></div>`).join("");
}
const N = (v: unknown) => (Number.isFinite(Number(v)) ? Number(v) : 0);
export function figure(f?: Figure | null): string {   // a result on one line: where it lies, how sure it is, and what it is compared with
  if (!f || (f.type !== "ci" && f.type !== "step")) return "";
  const W = 440, X = (v: unknown) => Math.round(Math.max(0, Math.min(W, ((N(v) - N(f.min)) / (N(f.max) - N(f.min) || 1)) * W)) * 10) / 10, rx = X(f.ref), anc = rx < 60 ? "start" : rx > 380 ? "end" : "middle";
  const frame = (label: string, body: string) => `<svg class="figure" viewBox="0 0 ${W} 84" width="100%" role="img" aria-label="${esc(label)}"><path d="M0 40H${W}" class="ax"/><path d="M${rx} 20V58" class="ref"/><text x="${rx}" y="13" text-anchor="${anc}">${esc(f.refLabel)}</text>${body}<text x="0" y="78" class="soft">${esc(f.left)}</text><text x="${W}" y="78" text-anchor="end" class="soft">${esc(f.right)}</text></svg>`;
  if (f.type === "step") {
    const a = X(f.from), b = X(f.to), t = (x: number, s: string) => `<rect x="${x - 1.5}" y="28" width="3" height="24" class="pt"/><text x="${x}" y="22" text-anchor="middle">${esc(s)}</text>`;
    return frame(`${f.fromLabel}: ${N(f.from)}. ${f.toLabel}: ${N(f.to)}. ${f.refLabel} is at ${N(f.ref)}.`, `<path d="M${a} 40H${b - 9}" class="move"/><path d="M${b - 10} 34l9 6-9 6z" class="pt"/>${t(a, f.fromLabel)}${t(b, f.toLabel)}`);
  }
  let a = X(f.lo), b = X(f.hi);
  if (b - a < 6) [a, b] = [(a + b) / 2 - 3, (a + b) / 2 + 3];
  return frame(`From ${N(f.lo)} to ${N(f.hi)}. ${f.refLabel} is at ${N(f.ref)}.`, `<rect x="${a}" y="34" width="${Math.round((b - a) * 10) / 10}" height="12" class="ci"/>${f.pt === undefined ? "" : `<rect x="${X(f.pt) - 1.5}" y="28" width="3" height="24" class="pt"/>`}`);
}
