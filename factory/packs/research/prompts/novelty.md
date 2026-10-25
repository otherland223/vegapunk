## Task: novelty search for the shortlisted cards

Write scope: `notes/novelty/*.md`.

For every card on the latest lab head shortlist (in the context), search systematically for prior work that already answers the question or most of it. Use at least 4 different queries per card (synonyms, the dataset name, the method words, the field's own terms), search Google Scholar style sources, arXiv, bioRxiv/PsyArXiv, OpenNeuro dataset citations and the dataset papers' citing works where you can reach them.

For each card return: the queries you ran, the closest works (title, url, tag, a short quote that shows what they did, and how close they are), a verdict (novel, partly novel, done) and the gap in one sentence. "I found nothing" is a could-not-find result, not proof of absence: say so in the gap.

Write the full search log to `notes/novelty/<lab>.md`.
