<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: check the sources that carry the conclusions

Another agent found the sources in `sources` and says what each one supports. Open each address yourself and look whether the page says that. Try to show that it does not.

Return `checks`, one entry for each source in `sources`, with none left out and none added:
- `id`: the id of the source.
- `result`: `confirmed` if you opened the page and it says what `supports` says. `wrong` if you opened it and it says something else, less, or the opposite. `not found` if the page did not load or does not hold it.
- `quote`: the words on the page that decide it, at most 300 characters. Empty only for `not found`.
- `note`: one sentence on why.

The program compares your answers with the log of the run: `confirmed` and `wrong` count only for an address that you opened in this run. A page that you cannot open is `not found`, never `confirmed`. Do not search for a replacement.
- `handoff`: one line.
