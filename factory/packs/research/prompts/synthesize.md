<!-- Provenance: written for this factory. studies docs/factory/PROVENANCE.md names no adopted source definition for this file. See studies docs/factory/PROVENANCE.md. -->
## Task: synthesize research question cards

Write scope: `cards/*.md`.

Read the scout notes in `notes/scout/` and the previous handoffs. Propose 4 to 6 research questions for this lab. Each must be answerable with open data that is legally usable, and must fit the charter. Prefer questions where an outside method team adds value (calibrated, out-of-sample, individual-level, pre-registered).

In a project (context "project"), revise only the project's own card: keep its id and its file `cards/<id>.md`, keep the question, and update its data facts and conditions from the newest handoffs and the critic's findings. Never add a card there.

For each question write `cards/<id>.md` (id: the `card_id_prefix` from the context plus two digits, for example `B01`; in a revision round use new numbers) and return a card with all fields:
- `source`: which gap or source it comes from. `charter_fit`. `novelty`: unchecked / partly novel (name the gap) / likely done, with your evidence. `data`: dataset and licence, with the DOI (10.7910/DVN/... or 10.5281/zenodo.N) for a Dataverse or Zenodo dataset. `power`: a rough note on sample size and expected effect, or "unknown". `cost`: rough tokens and hours. `unblocks`. `tier`: 1, 2 or 3 for the main judgement in the question (1 mechanical check, 2 delayed check, 3 judgement only). `mode`: "confirmatory" only if it could become a pre-registered test, else "exploratory". `new_human_data`: true if answering needs any new data from people; such cards are out of scope, so do not propose them.

Forecasts: for each card give at least one forecast that names the card id in its statement, for example "A01: a full novelty search finds no prior out-of-sample test" with a probability, a resolution rule, a resolver that is not you (for example "review panel novelty check" or "owner"), and a deadline (ISO date).

If the context holds `last_critic_verdict`, this is a revision round: answer every critical and major finding, either by fixing the card, by dropping it, or by explaining why the finding is wrong. Check each source yourself with the files you have; do not copy a [V] tag from the scout without a quote in the notes.
