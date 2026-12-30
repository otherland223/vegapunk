# Profile of the experiment team

Made by `factory teams docs` from the settings that the factory runs with. Do not edit it. The form is the same for every team: [Teams](../TEAMS.md#the-profile).

## What for

Run AI agents on the same tasks under different settings, grade them by program, and export the results as a dataset.

- **Goes in:** design.
- **Comes out:** `exports/**`.

## The way

**Each task starts a new agent. It remembers nothing of the tasks before it and knows only the text of its task and the files it may read. No agent goes through all stages.**

| Stage | Agents | Programs | Reviewers | Can be added | Highest level |
|---|---|---|---|---|---|
| Design review | none | none | design review | none | 1 |
| Trials | none | trial | none | none | 4 |
| Export | none | export | none | none | 1 |

No stage has a gate: a command moves the work.

Work can go back:

- From Trials to the same stage: the spend limit is reached or too many trials fail for technical reasons: the trials stop until the owner says resume.

Limits:

- **Approval batch:** 50. Trials that one start from the control plane may queue.
- **Small run usd:** 20. The highest spend limit, in USD, of a small test run that starts without the owner's approval.
- **Small run week usd:** 60. The spend limits of all such small runs in 7 days, in USD.

## People

Nothing is decided because time passed. An open question stays open. This team has no AI judges.

| When | Stage | Level | Who may answer | Without an answer |
|---|---|---|---|---|
| You decide: approves the exact design. A small test run within fixed limits may start without it. | Design review | always yours | only you | What it holds stands still |
| The trials of a design have reached its spend limit. | Trials | 3 | only you | What it holds stands still |
| Too many trials of one setting failed for technical reasons. | Trials | 3 | only you | What it holds stands still |
| The agent design review lacks knowledge about the subject that no file answers. | Design review | no level | a person from your list. Nobody fits: you | It goes on with its assumption, or its stage waits when it asked for that |
| A task failed and is held: run it again, cancel it, or stop the project. | any stage | 3 | only you | What it holds stands still |
| The disk is too full to start work. | any stage | 3 | only you | Other work goes on |
| A team lacks knowledge and asks for a talk with a person: who talks, or go on with the assumption. | any stage | 3 | only you | Other work goes on |
| The work departs from what an expert said as a must: accept that, or follow the card. | any stage | 3 | only you | What it holds stands still |

## Rights

What a program holds:

- An agent has no shell. The guard checks each tool call against the tools and files of its role, and refuses the rest.
- An agent works in its own copy of the project. The change goes in only when every changed file is in its list. Frozen files, Claude settings and git settings are never in it.
- A web address of an agent must be public. The guard refuses addresses of this computer and of private networks.
- Code that agents wrote runs only in a sandbox, or on a machine that you agreed to rent.

What no program holds:

- An agent itself is not in a sandbox. It needs the network to reach the AI model, and the guard holds it.
- A program is code of the factory and runs with your user rights. Its changes to the project are checked like those of an agent. What it reads is not limited.
- Text on a web page can try to give orders. Agents are told that it is data. No program can make sure of it.
- The money of a run is a stop only when its lab has a money limit, or with FACTORY_RUN_BUDGETS=on. Without both, it is only a number for estimates. Time and turns always stop a run.

### Agents

All use the model `opus`. `*` stands for any name, `**` also for folders. A name in `<` and `>` is set for each task.

| Agent | Stage | Reads | Writes | Web | Starts | Time | Money | Level |
|---|---|---|---|---|---|---|---|---|
| design review | Design review | only designs/<design_id>/** | nothing | no | nothing | 40 minutes, 30 turns | 4 USD | 1 |

### Programs

| Program | Stage | Writes | Starts in a sandbox | Network | Time | Level |
|---|---|---|---|---|---|---|
| trial | Trials | nothing | the agent under test with a shell of its own, and after it the hidden tests on its solution | to the AI model only | set by the code for each run | 4 |
| export | Export | exports/** | nothing | no | 30 minutes | 1 |

The code shows that a program starts a sandbox or can reach the network, and `factory teams check` demands a word about it. What for, and whether agents wrote the code, is the word of the team's author.

## The sandbox

### grading.sandbox_cmd

In `factory/packs/experiment/grading.py`, for trial. No network.

| It sees | What it is | It may |
|---|---|---|
| `/usr` | the programs of this computer | read |
| `/tmp` | an empty folder that is gone at the end | write, then it vanishes |
| `/grade/src`, `/grade/harness.py` | the solution and the grading program. The expected answers stay outside | read |

Nothing else of this computer is there, also not your home folder.

### harness.sandbox_cmd

In `factory/packs/experiment/harness.py`, for trial. No network.

| It sees | What it is | It may |
|---|---|---|
| `/usr` | the programs of this computer | read |
| `/etc/ssl`, `/etc/ca-certificates` | settings that programs need: names of users, addresses, certificates, fonts | read |
| `/tmp` | an empty folder that is gone at the end | write, then it vanishes |
| `/home` | an empty folder | write, then it vanishes |
| `/opt/claude/claude` | Claude Code, the version that the design names | read |
| `/opt/factory/launch.py`, `/opt/factory/settings.json`, `/opt/factory/worker_guard.py` | the start program and the rules of the trial | read |
| `/run/factory` | the one way out: a socket to the program that counts the use of the model | write |
| `/work` | the task, and what the agent under test writes. Each trial has its own | write |

Nothing else of this computer is there, also not your home folder.

## Risk

**Highest level without you: 4 of 4** (cannot be undone), by trial.

- Code that an agent wrote runs with a way out of this computer, to the AI model only.
- What holds it: A program checks address and model and stops at the money limit. Gap: it does not see whether a request asks for web tools that run at the model provider.

| Fact | Who |
|---|---|
| Uses the web | nobody |
| Reads the project and uses the web | nobody |
| Runs code that agents wrote | trial |
| Runs it with a way out of this computer | trial |
| Programs with network | trial |
| Spends money besides the AI model | trial |

Levels, from these facts:

- **4:** It can send files of the project out, run code of agents with a way to the network, or spend money besides its own AI model. 1 of 3 workers.
- **3:** It reaches the web or another computer. 0 of 3 workers.
- **2:** It runs code that agents wrote, in a sandbox without network. 0 of 3 workers.
- **1:** None of this. It can only change its own copy of the project. 2 of 3 workers.

One number cannot describe a team. It is the level of the most serious single worker, not a measure of how likely harm is, and most workers are lower. So the facts and the level of each worker come first, and the team gets only the highest of them.
