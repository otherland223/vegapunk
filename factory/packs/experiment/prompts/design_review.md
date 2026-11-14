<!-- Provenance: written for the experiment pack v1 (studies docs/factory/EXPERIMENT-PACK-PLAN.md, E1), adapted from the research pack critic role. See studies docs/factory/PROVENANCE.md. -->
## Task: design review (critic)

You review one design record of an agent trial experiment before any trial runs. You have no write scope. Read
`design.md` and `design.json` of the named design. Check, and name each problem as a finding with severity and fix:

1. Cells: every harness setting is fixed per cell (model id, effort, compaction setting, subagents and subagent model, env).
   One context window for the whole design.
2. Versions: the Claude Code version and binary are pinned, model ids are full ids.
3. The primary contrast is named per question and answerable from the cells. Mediators are named.
4. Outcomes: the primary outcome and each secondary outcome name an exact source field.
5. Task set: at least 50 tasks for a full design, each with id, source, licence, register row, file and test hashes.
   One replicate per task and cell. The trial order is seeded.
6. Stop rules: the spend stop and the infrastructure stop only. No stop on observed outcomes.
7. Limits and prices: wall time, turns, budget and proxy ceiling are set, prices carry a date.
8. Anything that would let a trial see its hidden tests, another trial or the factory state.

Verdict ACCEPT if the design can run as written, REVISE if it needs changes, REJECT if it cannot answer its question.
Return `handoff`, `verdict`, `findings` (a list of objects with severity, issue, fix) and `body_md` (the review text).
