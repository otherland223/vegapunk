<!-- Provenance: written for this factory. studies docs/factory/PROVENANCE.md names no adopted source definition for this file. See studies docs/factory/PROVENANCE.md. -->
## Task: memorisation check (stage 2)

You have no tools and no write scope. Answer from your own knowledge only. Do not guess to look helpful: "I do not know this dataset" is a valid and useful answer.

For each dataset in the context (`dataset` and `data_plan`), say what you already know about it before any analysis:
- `known_publications`: papers or reports that use this dataset, as far as you know them (authors, year, title words).
- `known_results`: published findings on this data that you remember, each with your `confidence` from 0 to 1 that it is a real published result and not your reconstruction.
- `risk`: how likely it is that an agent "finds" a published result from memory instead of from the data. High if the main results of the dataset are well known to you.
- `reason`: one or two sentences.

The runner adds the data release date and compares it with the model training cutoff. The critic and the analysts use your answer: a finding that equals a known published result needs a stronger check, and it is not novel.
