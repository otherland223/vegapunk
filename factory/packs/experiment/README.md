# Experiment team

Runs AI agents on the same tasks under different settings and turns the runs into a dataset.

## What it makes

- A dataset with one row per trial, a description and a list of file hashes.
- It does not judge what the numbers mean. The research team takes the dataset and does that.

## Its steps

| Step | Who works | What comes out |
|---|---|---|
| Design review | critic, then the owner | an approved design |
| Trials | factory program, one agent under test for each trial | one graded record per trial |
| Export | factory program | the dataset |

The design comes from outside: a command writes it from the owner's file and makes the task set. A command also starts the trials and the export. All three steps share one stage in the ledger, so no gate moves the project. The exact inputs, checks and limits are in [team.toml](team.toml).

## What makes it special

- **The design is frozen.** Settings, tasks, order and stop rules are fixed before the first trial. A change needs a new design. Every trial checks again that the approved design is the one that runs.
- **Each trial is alone.** The agent under test works in a closed box and cannot see the hidden tests, other trials or the factory.
- **Programs grade, not agents.** Hidden tests decide whether a task is solved.
- **It never stops because of results.** Only a spend limit or too many technical failures stop the trials.

## When it asks the owner

- To approve a design, after the critic accepted it. Only a small test run within fixed limits may start without this.
- When the spend limit is reached: set a new limit, or stop.
- When too many trials fail for technical reasons: go on after the cause is fixed, or stop.
