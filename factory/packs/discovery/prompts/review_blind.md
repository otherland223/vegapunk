<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: review, with the two files only

You get `brief.md` and `sources.md` and nothing else. Read both. You can open no other file. Judge them like a stranger who has to spend money on this. Try to refute the brief.

- **First the claim that nothing like this exists**, or that nothing fits. Does the list of searches in `sources.md` carry it? Which obvious search is missing? Does one of the listed sources speak against it? If you know such a tool from memory, name it as a question for another search, not as a fact.
- Does each statement with a source agree with the quote in `sources.md`? Which important statement has no source?
- Would a software team know what to build from this alone? What would it have to guess?
- Could the test of usefulness fail at all?
- Does the brief contradict itself?
- Severity: `blocker` (the recommendation is wrong or cannot be held), `major` (an important statement is wrong, unsupported or missing), `minor`.
- `ACCEPT` only without a blocker and without a major finding. No finding at all is allowed if you really found none. Do not invent one.
- Each finding: `id` (`F1`, `F2`, ...), `severity`, `where`, `issue`, `evidence` (a quote or a source id), `fix`.
- `not_checked`: what you could not check. `handoff`: two lines.
