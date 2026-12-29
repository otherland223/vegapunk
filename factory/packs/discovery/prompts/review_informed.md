<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: review, with all material

You know everything: the charter, all sources with their checks, what the searches found and did not find, and the brief. Read `brief.md` and `sources.md`. Try to refute the brief.

- **First the claim that nothing like this exists**, or that nothing fits. Look into the found sources for a tool that the brief leaves out or makes smaller than it is. Look at the list of searches: which obvious words, product names or places were not searched? If you know such a tool from memory, name it as a question for another search, not as a fact.
- Does the recommendation follow from the sources, or from the wish to build? The other way round too: is a real gap talked away?
- Does each source say what the brief takes from it? Is a summary from a search used like a page that was opened?
- Is each starting point answered, or only touched? Is a hard limit of the owner broken?
- Can each requirement be tested, and does its source ask for it? Is something in it that nobody asked for?
- `earlier_findings` are the findings that sent the last version back. Look first whether each is repaired.
- Severity: `blocker` (the recommendation is wrong or cannot be held), `major` (an important statement is wrong, unsupported or missing), `minor`.
- `ACCEPT` only without a blocker and without a major finding. No finding at all is allowed if you really found none. Do not invent one.
- Each finding: `id` (`F1`, `F2`, ...), `severity`, `where`, `issue`, `evidence` (a quote or a source id), `fix`.
- `not_checked`: what you could not check. `handoff`: two lines.
