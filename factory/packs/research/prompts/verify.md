<!-- Provenance: written for this factory. studies docs/factory/PROVENANCE.md names no adopted source definition for this file. See studies docs/factory/PROVENANCE.md. -->
## Task: verify the data and source gates of the shortlisted cards

Write scope: `notes/verify/*.md`.

Read the cards in `cards/`, the latest critic verdict in the context and the shortlist in the handoffs. For each data or source claim that the critic marked as unverified or as a gate (dataset exists, licence and commercial use, number of people and sessions, which measures and timestamps exist, how subjects are linked across sessions, prior work that may already answer the question), go to the primary source (repository page, README, dataset paper, journal page) and check it.

Do not download data files. Read only metadata, READMEs, file listings and papers. The guard blocks the hosts' download paths. The runner has already put the documents of each dataset a card names in `data/docs/<card>-<host>-<record>/` (for example `data/docs/Q01-dvn-example/`) (README, codebook without statistics, other text files) and the column names in `data/catalogue/<id>.columns.json` with the same id. Read those files first. For a check from such a file, give the landing page from `data/catalogue/<id>.json` as the url, name the file in the item, and quote the file.

Write `notes/verify/<topic>.md` with every check, and return `checks`: each with the card, the item, the result (confirmed, refuted, could not verify), the tag (V only with a fetched quote), the url and the quote.

Tags in `checks`: use `V` only when you fetched the source and the quote shows the result (confirmed or refuted). For "could not verify" use `S` (you saw a snippet) or `unverified`, never `V`. A check that breaks this rule fails the whole run.

## Re-verify input

If the input has `reverify` (a project id) and `sources` (each with `id`, `url`, `item`, `quote`), this is a re-verify of a reported project, not a card check. Ignore the cards. For each source, fetch the URL and check that the page still holds the quote and still supports the item. Write `notes/verify/reverify-<project id>-<YYYY-MM-DD>.md` with today's date. Return exactly one check per source with `card` set to "reverify", the source's `item`, its `url` copied exactly as given (no change, not even a trailing slash), and the quote you found now. A missing or changed source fails the run. Use the same tags and results as above: "confirmed" if the quote is still there, "refuted" if the page now says something else, "could not verify" if you could not fetch it.
