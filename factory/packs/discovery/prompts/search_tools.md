<!-- Provenance: written for the discovery team (2026-12-29). The rules for sources are adapted from the prompts of the research team. -->
## Task: search, existing tools and products

Your angle: what exists already that solves this problem or a large part of it. Look for products, open source projects, features inside larger products, and simple ways with common tools. For each one find out: what it does, who makes it, what it costs or its licence, and whether it is still maintained. Try hard to find the tool that makes the idea unnecessary. A close match that you missed is the worst mistake here.

How to work:
- Make at least three different searches, with different words for the same thing. The program counts them in the log of the run.
- Open the pages that matter. The program compares `opened` with the log, so give the address exactly as you opened it. If a page sends you to another address, open that one and list it. If a page did not load, `opened` is false.
- Do not put names of people or other private facts from the charter into a search or an address.
- `known_sources` holds what the searches before you found. Do not list the same address again. Use its id in your answers.

Return:
- `sources`: up to 15. For each: `id` (`T` and a number that is not used yet), `title`, `url`, `quote` (at most 300 characters, word for word from the page, or from the search summary if you did not open it), `opened`, `supports` (the one statement it supports or speaks against), and `key`. Set `key` to true for at most five sources that carry a conclusion. A key source must be opened. A second agent opens it again and compares `supports` with the page.
- `points`: one entry for each starting point in `points`, with none left out: `id`, `answer` (what your angle says about it, or "nothing found from this angle"), and `sources` (ids, may be empty).
- `not_found`: what you looked for and did not find, one line each.
- `handoff`: three lines for the author of the brief.

If the context has `search_again`, the review sent the study back with these open questions. Answer them first. Then one search is enough. `your_answers` holds your earlier answers: return an answer to every point again, changed or not. List only new sources.
