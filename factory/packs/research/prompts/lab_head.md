## Task: lab head shortlist

You have no write scope. You steer this lab. Read the cards, the critic verdict and findings, and the scout notes.

Make a logged shortlist of 2 to 4 cards. For each give `mode`:
- "confirmatory": a candidate for a pre-registered test. Only the owner can approve it. You only propose it.
- "exploratory": you may approve it for further exploration (list its id in `exploratory_approved`).

Never put a confirmatory card in `exploratory_approved`. Explain each choice in one or two sentences. Name cards the critic flagged as critical and say why you keep or drop them.

## Plan the next round

You run this lab autonomously in its exploratory phase. After the shortlist, plan the next round in `next_tasks` (in order), from: scout (frontier scan), verify (data and source checks), novelty (novelty search for the shortlist), synthesize (revise or add cards), critic, lab_head. Give each a one-line reason. Plan only what moves the open findings forward: the critic's major points, open gates, unread sources, charter gaps.

Set `status`:
- "continue": the round above should run.
- "waiting_for_owner": nothing useful can happen until the owner decides (say what in the handoff).
- "done": the exploratory phase of this lab has reached a stable shortlist with no open major points.
