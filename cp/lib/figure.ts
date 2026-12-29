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
// a result on one line: where it lies, its confidence interval (the thick bar), and what it is compared with (the upright line)
export function figure(f?: Figure | null): string {
  if (!f || (f.type !== "ci" && f.type !== "step")) return "";
  const pos = (v: unknown) => Math.round(Math.max(0, Math.min(100, ((N(v) - N(f.min)) / (N(f.max) - N(f.min) || 1)) * 100)) * 10) / 10, ref = pos(f.ref), high = f.type === "step" || ref > 60;   // a line far to the right gets its label one row higher, and so does a figure with two labels of its own
  const num = (v: unknown) => `${N(f.min) < 0 && N(f.ref) === 0 && N(v) > 0 ? "+" : ""}${Math.abs(N(v)) < 0.1 || Number.isInteger(N(v)) ? N(v) : N(v).toFixed(2)}`.replace("-", "−");
  const mark = (v: unknown, say = num(v), to = "") => { const x = pos(v), side = to || (!high && Math.abs(x - ref) < 14 ? (x < ref ? "l" : "r") : x > 88 ? "l" : x < 12 ? "r" : "m"); return `<i style="left:${x}%"></i><b class="${side}" style="${side === "r" && x > 88 ? "right:0" : `left:${x}%`}">${esc(say)}</b>`; };
  const value = f.type === "step" ? f.to : (f.pt ?? (N(f.lo) + N(f.hi)) / 2), left = high ? ref > 40 : pos(value) > ref;
  let m = `<i class="ref${high ? " high" : ""}" style="left:${ref}%"></i><span class="${left ? "l" : "r"}${high ? " high" : ""}" style="left:${ref}%">${esc(f.refLabel)}</span>`;
  if (f.type === "ci") { m += `<i class="rg" style="left:${pos(f.lo)}%;width:${Math.round((pos(f.hi) - pos(f.lo)) * 10) / 10}%"></i>${f.pt === undefined ? "" : mark(f.pt)}`; }
  else m += `<i class="way2" style="left:${Math.min(pos(f.from), pos(f.to))}%;width:${Math.abs(pos(f.to) - pos(f.from))}%"></i>${mark(f.from, f.fromLabel, N(f.from) > N(f.to) ? "r" : "l")}${mark(f.to, f.toLabel, N(f.from) > N(f.to) ? "l" : "r")}`;
  const label = f.type === "step" ? `${f.fromLabel}: ${N(f.from)}. ${f.toLabel}: ${N(f.to)}. ${f.refLabel} is at ${N(f.ref)}.` : `From ${N(f.lo)} to ${N(f.hi)}. ${f.refLabel} is at ${N(f.ref)}.`;
  return `<div class="scale" role="img" aria-label="${esc(label)}"><div class="plot">${m}</div><p class="ends"><span>${esc(f.left)}</span>${f.type === "ci" ? `<span class="rng">${num(f.lo)} to ${num(f.hi)}</span>` : ""}<span>${esc(f.right)}</span></p></div>`;
}
