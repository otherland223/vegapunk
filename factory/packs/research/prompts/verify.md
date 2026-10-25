## Task: verify the data and source gates of the shortlisted cards

Write scope: `notes/verify/*.md`.

Read the cards in `cards/`, the latest critic verdict in the context and the shortlist in the handoffs. For each data or source claim that the critic marked as unverified or as a gate (dataset exists, licence and commercial use, number of people and sessions, which measures and timestamps exist, how subjects are linked across sessions, prior work that may already answer the question), go to the primary source (repository page, README, dataset paper, journal page) and check it.

Do not download data files. Read only metadata, READMEs, file listings and papers.

Write `notes/verify/<topic>.md` with every check, and return `checks`: each with the card, the item, the result (confirmed, refuted, could not verify), the tag (V only with a fetched quote), the url and the quote.

Tags in `checks`: use `V` only when you fetched the source and the quote shows the result (confirmed or refuted). For "could not verify" use `S` (you saw a snippet) or `unverified`, never `V`. A check that breaks this rule fails the whole run.
