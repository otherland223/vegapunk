// The open questions as a plain list: the view of Home that needs no picture. It takes the same order as everything else (front.ts).
import { ASKS } from "../views/kit.ts";
import { esc } from "./html.ts";
import type { Front, Live } from "./front.ts";
import { ago } from "./now.ts";
import { sign } from "./risk.ts";
import { atIdeas } from "./studies.ts";

const link = (s: Live, c: string, body: string) => `<a class="${c} ${s.need ? "need" : "run"}" href="${esc(s.href)}" data-study="${esc(s.id)}" data-code="${esc(s.key)}">${body}</a>`;
export function questions(d: Front): string {
  const ideas = atIdeas(d); if (!d.live.length) return ideas || `<p class="none">Nothing runs and nothing waits for you.</p>`;
  return `<ol class="qs${d.live.length > 6 ? " many" : ""}">${d.live.map((s) => `<li>${link(s, "row", `<b>${esc(s.code)}</b><strong>${esc(s.title)}</strong><em>${s.need ? (s.since ? ago(s.since) : "") : "running"}</em><small>${s.type === "fault" ? `${ASKS.fault}. ` : ""}${esc(s.need ? s.ask : s.stage)}${sign(s.level)}</small>`)}</li>`).join("")}</ol>${ideas}`;
}
