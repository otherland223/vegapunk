// The parts of a tower: its front, the storey where work stands, the crane, the crown, the floors that were pulled down, and what stands in the street.
import { n, type Study } from "../kit.ts";
import { clamp, line, path, range, rect, ring } from "./base.ts";

// The front of k storeys from y down. Each lab has its own kind of windows, so its towers are known as one family
export function facade(st: number, x: number, y: number, w: number, h: number, k: number): string {
  let floors = "", win = ""; const pad = 4, W = w - pad * 2 - (w > 34 ? 3 : 0), X = x + pad, q = (a: number, b: number, c: number, d: number) => `M${n(a)} ${n(b)}h${n(c)}v${n(d)}h${n(-c)}Z`;
  for (const i of range(k)) { const t = y + i * h; if (i) floors += `M${n(x)} ${n(t)}h${n(w)}`; if (h < 6.5) continue; const wh = h * 0.52, wy = t + h * 0.26;
    if (st === 0) { const c = Math.max(3, Math.round(W / 9)), u = W / c; for (const j of range(c)) win += q(X + u * j + u * 0.22, wy, u * 0.56, wh); }
    else if (st === 1) { const c = Math.max(2, Math.round(W / 15)), u = W / c; for (const j of range(c)) { win += q(X + u * j + u * 0.14, wy, u * 0.72, wh); if (h > 11) win += `M${n(X + u * (j + 0.5))} ${n(wy)}v${n(wh)}`; } }
    else if (st === 2) { win += q(X, wy, W, wh * 0.8); const c = Math.max(3, Math.round(W / 8)); for (const j of range(c - 1)) win += `M${n(X + (W * (j + 1)) / c)} ${n(wy)}v${n(wh * 0.8)}`; }
    else if (st === 3) { const c = Math.max(3, Math.round(W / 10)), u = W / c, r = u * 0.28; for (const j of range(c)) { const a = X + u * j + u * 0.22; win += `M${n(a)} ${n(wy + wh)}V${n(wy + r * 0.8)}Q${n(a)} ${n(wy - r * 0.6)} ${n(a + r)} ${n(wy - r * 0.6)}Q${n(a + 2 * r)} ${n(wy - r * 0.6)} ${n(a + 2 * r)} ${n(wy + r * 0.8)}V${n(wy + wh)}Z`; } }
    else if (st === 4) { const c = Math.max(3, Math.round(W / 9)); for (const j of range(c + 1)) win += `M${n(X + (W * j) / c)} ${n(t + h * 0.12)}v${n(h * 0.76)}`; if (h > 11) win += `M${n(X)} ${n(t + h * 0.62)}h${n(W)}`; }
    else { const c = Math.max(2, Math.round(W / 12)), u = W / c; for (const j of range(c)) { win += q(X + u * j + u * 0.25, wy, u * 0.5, wh * 0.8); if (h > 10) win += `M${n(X + u * j + u * 0.12)} ${n(wy + wh * 0.8 + 2)}h${n(u * 0.76)}`; } } }
  return (win ? path("win", win) : "") + (floors ? path("floor", floors) : "");
}
export function frame(x: number, y: number, w: number, h: number): string {   // the storey where the work stands: columns and braces, no walls yet
  const c = Math.max(2, Math.round(w / 20)), u = w / c; return path("beam", `M${n(x - 3)} ${n(y)}h${n(w + 6)}M${n(x - 3)} ${n(y + 2.4)}h${n(w + 6)}${range(c + 1).map((i) => `M${n(x + u * i)} ${n(y)}v${n(h)}`).join("")}`) + (h > 8 ? path("brace", range(Math.max(1, Math.round(h / (u * 2.2)))).flatMap((j, _, a) => { const v = (h - 2.4) / a.length, t = y + 2.4 + v * j; return [j ? `M${n(x)} ${n(t)}h${n(w)}` : "", ...range(c).map((i) => `M${n(x + u * i)} ${n(t)}l${n(u)} ${n(v)}M${n(x + u * (i + 1))} ${n(t)}l${n(-u)} ${n(v)}`)]; }).join("")) : "");
}
export function crane(cx: number, y: number, span: number, h: number, s: Study, stopped: boolean, lo: number, hi: number): string {   // stands on the top beam
  const m = 2.3, t = y - h + 9, L = Math.max(lo, cx - span * 0.36), R = Math.min(hi, cx + span * 0.62), k = Math.max(2, Math.round((y - t) / 5)), u = (y - t) / k, hook = cx + (R - cx) * 0.72, run = s.state === "run" && !stopped, low = t + (y - t) * (s.state === "wait" ? 0.34 : 0.6);
  const lattice = range(k).map((i) => `M${n(cx - m)} ${n(y - u * i)}L${n(cx + m)} ${n(y - u * (i + 1))}M${n(cx + m)} ${n(y - u * i)}L${n(cx - m)} ${n(y - u * (i + 1))}`).join(""), a = `M${n(cx - m)} ${n(y)}V${n(t)}M${n(cx + m)} ${n(y)}V${n(t)}M${n(L)} ${n(t)}H${n(R)}M${n(cx - m)} ${n(t)}L${n(cx)} ${n(t - 8)}L${n(cx + m)} ${n(t)}M${n(cx)} ${n(t - 8)}L${n(L + 2)} ${n(t)}M${n(cx)} ${n(t - 8)}L${n(cx + (R - cx) * 0.8)} ${n(t)}M${n(cx + m)} ${n(t + 2.6)}H${n(R - 2)}L${n(R)} ${n(t)}`;
  return path("brace", lattice) + path("steel", a) + rect("weight", L, t, 5, 5) + (run ? path("rope flows", `M${n(hook)} ${n(t + 2.6)}V${n(low)}`) : line("rope", hook, t + 2.6, hook, low)) + rect("load", hook - 4, low, 8, 3) + (stopped && s.state === "run" ? path("bolt", `M${n(hook - 5)} ${n(low - 4)}l10 10M${n(hook + 5)} ${n(low - 4)}l-10 10`) : "");
}
export function crown(k: number, cx: number, y: number, w: number, st: number): string {   // 22 high. The same answer has the same crown
  w = Math.min(w, 62); const a = w * 0.34, P = (u: number, v: number) => `${n(cx + u)} ${n(y - v)}`; void st;
  if (k < 0) return path("crown", `M${P(-a, 0)}V${n(y - 7)}H${n(cx + a)}V${n(y)}M${P(0, 7)}V${n(y - 22)}`);
  const d = [
    `M${P(-w * 0.42, 0)}V${n(y - 6)}H${n(cx + w * 0.42)}V${n(y)}M${P(-w * 0.28, 6)}V${n(y - 12)}H${n(cx + w * 0.28)}V${n(y - 6)}M${P(-w * 0.13, 12)}V${n(y - 18)}H${n(cx + w * 0.13)}V${n(y - 12)}M${P(0, 18)}V${n(y - 22)}`,   // steps
    `M${P(-w * 0.42, 0)}V${n(y - 3)}H${n(cx + w * 0.42)}V${n(y)}M${P(-w * 0.36, 3)}Q${P(-w * 0.34, 18)} ${P(0, 18)}Q${P(w * 0.34, 18)} ${P(w * 0.36, 3)}M${P(-w * 0.16, 3)}Q${P(-w * 0.15, 17)} ${P(0, 18)}Q${P(w * 0.15, 17)} ${P(w * 0.16, 3)}M${P(0, 18)}V${n(y - 22)}`,   // a dome
    `M${P(-w * 0.36, 0)}L${P(0, 22)}L${P(w * 0.36, 0)}M${P(-w * 0.12, 0)}L${P(0, 22)}L${P(w * 0.12, 0)}`,   // a spire
    `M${P(-w * 0.36, 0)}C${P(-w * 0.52, 9)} ${P(-w * 0.1, 12)} ${P(0, 22)}C${P(w * 0.1, 12)} ${P(w * 0.52, 9)} ${P(w * 0.36, 0)}M${P(0, 22)}C${P(-w * 0.12, 9)} ${P(-w * 0.12, 5)} ${P(0, 0)}`,   // an onion
    `M${P(-w * 0.5, 0)}L${P(-w * 0.34, 13)}H${n(cx + w * 0.34)}L${P(w * 0.5, 0)}M${P(-w * 0.43, 6)}H${n(cx + w * 0.43)}M${P(-w * 0.08, 13)}V${n(y - 18)}H${n(cx + w * 0.08)}V${n(y - 13)}M${P(0, 18)}V${n(y - 22)}`,   // a mansard
    `M${P(-w * 0.4, 0)}V${n(y - 9)}M${P(-w * 0.2, 0)}V${n(y - 9)}M${P(0, 0)}V${n(y - 9)}M${P(w * 0.2, 0)}V${n(y - 9)}M${P(w * 0.4, 0)}V${n(y - 9)}M${P(-w * 0.46, 9)}H${n(cx + w * 0.46)}L${P(0, 18)}ZM${P(0, 18)}V${n(y - 22)}`][k % 6];   // a temple
  return path("crown", d);
}
export function ruin(x: number, y: number, w: number, g: number, h: number, k: number, roll: () => number): string {   // left as it was, with a broken edge
  const c = 5, top = range(c + 1).map((i) => `${n(x + (w * i) / c)} ${n(y + (i % 2 ? 0 : Math.min(h * 0.55, 9)) + roll() * 3)}`); return path("hull", `M${n(x)} ${n(g)}L${top.join("L")}L${n(x + w)} ${n(g)}Z`) + (k > 0 ? path("floor", range(k).map((i) => `M${n(x)} ${n(g - h * (i + 1))}h${n(w)}`).join("")) : "");
}
export const slabs = (cx: number, g: number, w: number, k: number, roll: () => number) => range(k).map((i) => rect("slab", cx - w / 2 + (roll() - 0.5) * 3, g - (i + 1) * 2.8, w, 2.2)).join("");
export function tree(x: number, g: number, h: number, roll: () => number): string {
  const r = clamp(h * 0.27, 4, 6.5), c = g - h + r; void roll; return path("tree", `M${n(x)} ${n(g)}V${n(c)}M${n(x)} ${n(c + r * 1.3)}l${n(r * 0.55)} ${n(-r * 0.7)}M${n(x)} ${n(c + r * 0.6)}l${n(-r * 0.5)} ${n(-r * 0.6)}`) + `<ellipse class="tree" cx="${n(x)}" cy="${n(c + r * 0.35)}" rx="${n(r)}" ry="${n(r * 1.4)}"/>`;
}
export const walker = (x: number, g: number, h: number) => ring("tree", x, g - h + 1.8, 1.8) + path("tree", `M${n(x)} ${n(g - h + 3.6)}V${n(g - h * 0.42)}L${n(x - 2.4)} ${n(g)}M${n(x)} ${n(g - h * 0.42)}L${n(x + 2.4)} ${n(g)}M${n(x - 2.4)} ${n(g - h * 0.5)}L${n(x)} ${n(g - h * 0.72)}L${n(x + 2.4)} ${n(g - h * 0.5)}`);
