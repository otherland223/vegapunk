// How a study gets on at its stage: how often reviewers sent it back since it came to this stage, and since when it
// waits or runs. Only what the ledger says; a time that is not there stays 0.
import type { Card, Model, Proj } from "./model.ts";

export type Pace = { rounds: number; since: number };

export function pace(m: Model, ps: Proj[], cards: Card[]): Map<string, Pace> {
  // a panel gives several verdicts in one round: only the role that decides counts
  const back = m.db.prepare(`SELECT COUNT(*) AS n FROM records WHERE project=? AND kind='verdict' AND stage=? AND json_valid(body) AND json_extract(body,'$.verdict')='REVISE'
    AND json_extract(body,'$.role') IN ('critic','adjudicator') AND created>=(SELECT COALESCE(MAX(created), 0) FROM events WHERE project=? AND kind='advanced' AND json_valid(body) AND json_extract(body,'$.to')=?)`);
  const plan = m.db.prepare(`SELECT COUNT(*) AS n FROM records WHERE project=? AND kind='design_review' AND json_valid(body) AND json_extract(body,'$.verdict')='REVISE' AND json_extract(body,'$.design_id')=?`);
  const ok = m.db.prepare(`SELECT MAX(created) AS t FROM records WHERE project=? AND kind='design_review' AND json_valid(body) AND json_extract(body,'$.verdict')='ACCEPT' AND json_extract(body,'$.design_id')=?`);
  const run = m.db.prepare("SELECT MAX(u.started) AS t FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND u.ended IS NULL");
  return new Map(ps.map((p) => {
    const rounds = p.state === "done" ? 0 : Number((p.belt === "e" ? ((p.at === 0 || p.at === 2) && p.design && p.design.pilot === (p.at === 0) ? plan.get(p.id, p.design.id) : null) : back.get(p.id, p.stage, p.id, p.stage) as any)?.n || 0);
    const asked = cards.filter((c) => c.project === p.id).map((c) => c.created || Number((c.design && ok.get(p.id, c.design.id) as any)?.t || 0)).filter(Boolean);
    const since = p.state === "you" ? (asked.length ? Math.min(...asked) : 0) : p.state === "run" ? Number((run.get(p.id) as any)?.t || 0) : p.state === "done" ? p.reported : p.last;
    return [p.id, { rounds, since }];
  }));
}
