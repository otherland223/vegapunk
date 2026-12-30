// The level of a question, from 1 to 4: how hard the choice is to undo. The factory sets it (hips.py) and `factory view points` gives it.
// Here it only gets its words and its small sign. A signature has no level: it is always the owner's.
import { esc } from "./html.ts";
import type { Card } from "./model.ts";

export const RISK = ["", "small, cheap to undo", "can be undone", "costly to undo", "cannot be undone"];
const int = (v: unknown) => (Number.isInteger(v) && Number(v) > 0 ? Number(v) : 0);
export const riskOf = (pt: any): number => { const n = int(pt?.importance ?? pt?.body?.importance); return n > 4 ? 4 : n; };   // 0: not known, a signature or an older factory
export const words = (n: number) => `Risk level ${n} of 4: ${RISK[n]}`;
// n -1: a signature. short: for a narrow list, where the four steps say "of 4"
export const SIGNED = -1;
export const sign = (n: number, short: boolean | "mini" = false): string => (short === "mini" ? mini(n) : n === SIGNED ? `<span class="lvl">Always yours: a signature</span>` : n ? `<span class="lvl"><i aria-hidden="true">${[1, 2, 3, 4].map((k) => `<b${k <= n ? ' class="on"' : ""}></b>`).join("")}</i>${short ? words(n).replace(" of 4", "") : words(n)}</span>` : "");
const steps = (n: number) => `<i aria-hidden="true">${[1, 2, 3, 4].map((k) => `<b${k <= n ? ' class="on"' : ""}></b>`).join("")}</i>`;
const mini = (n: number) => (n === SIGNED ? `<span class="lvl">Always yours</span>` : n ? `<span class="lvl">${steps(n)}<span aria-hidden="true">Level ${n}</span><span class="vh">Level ${n}: ${RISK[n]}. </span></span>` : "");   // for a narrow list. No level: no words, the row needs the room
export const levelOf = (c: Card): number => (c.design || c.point?.kind === "checkpoint" ? SIGNED : riskOf(c.point));

// why it has this level, where that is on record, and why it came to the owner
export function why(pt: any): string {
  const b = pt?.body || {}, n = riskOf(pt), given = int(b.importance_given), judge = pt?.judge_level, out: string[] = []; if (!n) return "";
  if (given && given < n) out.push(`${b.raised_by && b.raised_by !== "runner" ? "The agent that asks gave it" : "It came with"} risk level ${given}. The program raised it to ${n}, the lowest level for ${b.class ? `a question about ${String(b.class).replace(/_/g, " ")}` : "this kind of question"}.`);
  else if (b.importance_given === null) out.push(`No agent rated this question. ${n} is the program’s level for a question of this kind.`);
  if (b.panel === "queued") out.push("AI judges are at work on it. If you answer first, your answer counts.");
  else if (pt.owner_only) out.push("It always comes to you, whatever its level.");
  else if (judge === null) out.push("No AI judges work for this team, so every question comes to you.");
  else if (judge === 0) out.push("You set no level for AI judges here, so every question comes to you.");
  else if (judge && n > judge) out.push(`AI judges answer up to risk level ${judge} here. This one is above that line, so it is yours.`);
  else if (judge) out.push(`AI judges answer up to risk level ${judge} here, so they may answer it before you.`);
  return out.join(" ");
}
export const riskLine = (c: Card): string => { const s = sign(levelOf(c)), w = c.point ? why(c.point) : ""; return s ? `<div class="risk">${s}${w ? `<p>${esc(w)}</p>` : ""}</div>` : ""; };
