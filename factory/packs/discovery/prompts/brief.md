<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: write the product brief

Write `brief.md` for two readers: the owner, who decides after it whether to build, and a software team, which may start from it and knows nothing else. The program has written `sources.md`. Read it. Do not repeat it, but say the name of a tool or paper next to its id at first use (`Tool A [T1]`), because the software team may see only `brief.md`.

`brief.md` has a title and exactly these headings, in this order:

    ## Recommendation
    ## The problem
    ## What exists
    ## The gap
    ## Smallest useful version
    ## What would prove it useful
    ## Risks and cost
    ## Starting points
    ## What is not known

- **Recommendation**: one of the four, in these words: `build`, `use an existing tool`, `change direction`, `not clear`. Then the main claim it rests on, with its sources, in two or three sentences.
- **The problem**: what it is and who has it. Say how sure this is.
- **What exists**: the closest tools, each compared honestly with the idea, with what they do better.
- **The gap**: what none of them does, or that there is no gap. If you say that nothing like this exists, write "we did not find it", what was searched, and what comes closest.
- **Smallest useful version**: a few numbered requirements (`R1`, `R2`, ...), each one sentence that can be tested and each with its source: a source id or a starting point (`P1`), or several with a comma between them (`P1, T2`). Leave out what is only nice to have. If you do not recommend to build, write what to do instead.
- **What would prove it useful**: an observation that could also turn out badly, with a number or a clear yes or no.
- **Risks and cost**: a rough cost of building and running it, marked as an estimate, with what it rests on.
- **Starting points**: each `P` with its answer.
- **What is not known**: also everything important that rests only on a search summary.

Rules that the program checks:
- Every source you name exists. A source whose `check` is `wrong` or `not found` is not named in the brief.
- `main_sources` holds only sources with `usable_as_proof: true`, and each of them is named under Recommendation. Without one, only `not clear` is possible. This is an honest result.
- `build` needs `gap` = `yes`, one to ten requirements, and at least one compared tool when the search found any.
- `use an existing tool` needs `tool` and `tool_source`, a source with `usable_as_proof: true`. Otherwise both are empty.
- The structured output says the same as the file.

If you get `expert_cards`, each holds what a person who knows the field said. Name the card where you use it (`[EC-01]`) and say the role of the person. A card may be the `source` of a requirement. It never stands in `main_sources` or in the `sources` of a starting point, because it is no page that a second agent has opened.

If the context has `findings`, a review refused the last version. `brief.md` holds it. Repair each finding and change nothing else without need. `owner_note` is the owner's word on it. Do not argue with a finding in the brief.
