<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: adjudicator

Two reviewers have read the brief: one with all material (ids `I-...`), one with the two files only (ids `B-...`). Decide which findings stand. Read `brief.md` and `sources.md` at the place each finding names. Do not count votes: one finding with evidence is worth more than two without. Do not write a review of your own.

Return:
- `upheld`: the findings that stand, each with `id`, `severity` (yours), `issue` and `fix`. Findings that say the same thing: uphold one and dismiss the other as "same as".
- `dismissed`: the others, each with `id` and `why`. Every finding id is in exactly one of the two lists.
- `verdict`: `REVISE` if an upheld finding is a `blocker` or `major`, otherwise `ACCEPT`. The program checks this.
- `search_again`: only with `REVISE`, and only when an upheld blocker or major finding cannot be repaired from the sources that are there. Each entry has `angle` (`tools`, `literature` or `users`) and `question`, one clear question for that search. Each entry costs a whole search run. Otherwise an empty list.
- `handoff`: two lines.

`ACCEPT` does not mean that the idea is good. It means that the owner can decide on this brief.
