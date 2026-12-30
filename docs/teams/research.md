# Profile of the research team

Made by `factory teams docs` from the settings that the factory runs with. Do not edit it. The form is the same for every team: [Teams](../TEAMS.md#the-profile).

## What for

Answer one question with open data and write a report in which every number and source can be traced.

- **Goes in:** charter.
- **Comes out:** `analysis/report.md`, `report/report.md`, `report/release.md`.
- **Ends as:** reported (exploratory), released (confirmatory).

## The way

**Each task starts a new agent. It remembers nothing of the tasks before it and knows only the text of its task and the files it may read. No agent goes through all stages.**

| Stage | Agents | Programs | Reviewers | Can be added | Highest level |
|---|---|---|---|---|---|
| The lab | none | none | none | scout, fetch docs, verify, synthesize, critic, novelty, lab head | 4 |
| Question | none | none | critic | synthesize, verify, scout, lab head | 4 |
| Novelty | novelty | none | critic | verify, scout, synthesize, lab head | 4 |
| Data | data plan, data units, memorisation | fetch, split | critic | verify, synthesize, lab head | 4 |
| Design | analysis plan, analysis script | simulate | critic | verify, lab head | 4 |
| Access | none | access | none | lab head | 1 |
| Analysis | analysis script, critic rederive | run script, run rederive | critic | explore scan, lab head | 2 |
| Claims | interpret | none | critic | lab head | 1 |
| Verify | converge | none | critic | lab head | 1 |
| Write | write report | build report | none | lab head | 1 |
| Review | none | none | panel primed, panel unprimed, adjudicator | lab head | 1 |
| Release (only confirmatory) | none | none | none | none | 1 |
| After (only confirmatory) | none | after | none | none | 1 |

A stage is done when its gate is passed. All conditions must pass:

| Stage | Condition | About each | Passes when | If not |
|---|---|---|---|---|
| The lab | person: owner | the work of the stage | Picks the cards for confirmatory projects. The lab head approves the exploratory ones. | A new round, or a question. |
| Question | review: critic | the work of the stage | The verdict is ACCEPT. Only exploratory. | A new round, or a question. |
| Question | person: owner | the work of the stage | Signs the question. Only confirmatory. | A new round, or a question. |
| Novelty | review: critic | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Data | review: critic | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Design | review: critic | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Design | program: simulation | the work of the stage | It says yes. Only confirmatory. | A new round, or a question. |
| Design | person: owner | the work of the stage | Signs the plan, the scripts and the held-back data, before any result exists. Only confirmatory. | A new round, or a question. |
| Analysis | program: rederivation | the work of the stage | It has run. A miss goes on with a mark. Only exploratory. | A new round, or a question. |
| Analysis | review: critic rederive, critic decides | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Analysis | program: rederivation | the work of the stage | It says yes. Only confirmatory. | A new round, or a question. |
| Claims | review: critic | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Verify | review: critic | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Review | review: panel primed, panel unprimed, adjudicator decides | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |
| Release | person: owner | the work of the stage | Signs the release. | A new round, or a question. |

Work can go back:

- From The lab, Question, Novelty, Data, Design, Access, Analysis, Claims, Verify, Write, Review to the same stage: the lab head wants more work, from the list of this step. Limit: lab head rounds.
- From Question, Novelty, Data, Design, Analysis, Claims, Verify to the same stage: the critic says REVISE or REJECT: the lab head plans another round, or drops the project. Limit: revise.
- From Data to the same stage: the planned data cannot be fetched. Limit: fix rounds.
- From Data to the same stage: the data cannot be read or split as described. Limit: fix rounds.
- From Design to the same stage: the simulation of the plan fails. Limit: fix rounds.
- From Analysis to the same stage: the analysis script fails. Limit: fix rounds.
- From Analysis to the same stage: the second implementation fails. Limit: fix rounds.
- From Analysis to Design: the plan itself must change, or the data cannot give its main number.
- From Write to the same stage: the draft breaks a rule of the report. Limit: fix rounds.
- From Review to Write: the paper review says REVISE. Limit: revise.
- From Review to Analysis: the paper review needs new numbers.

Limits:

- **Fix rounds:** 4 exploratory, 2 confirmatory. New attempts for the author of failed work, for each entry into a step. Then the work is held and the owner is asked.
- **Revise:** 6 exploratory, 2 confirmatory. REVISE verdicts in one step since the last ACCEPT. Then the owner is asked.
- **Lab head rounds:** 15 exploratory, 5 confirmatory. Rounds the lab head may plan in one lab or project. Then the owner is asked.
- **Projects at once:** 8. Open exploratory projects of one lab.

## People

Nothing is decided because time passed. An open question stays open. This team has no AI judges.

| When | Stage | Level | Who may answer | Without an answer |
|---|---|---|---|---|
| You decide: picks the cards for confirmatory projects. The lab head approves the exploratory ones. | The lab | always yours | only you | What it holds stands still |
| You decide in a confirmatory project: signs the question. | Question | always yours | only you | What it holds stands still |
| You decide in a confirmatory project: signs the plan, the scripts and the held-back data, before any result exists. | Design | always yours | only you | What it holds stands still |
| You decide in a confirmatory project: signs the release. | Release | always yours | only you | What it holds stands still |
| The lab head marks a card as ready for a confirmatory project. | The lab | 2 | only you | Other work goes on |
| The lab head needs a decision it may not take itself. | any stage | 2 | only you | Other work goes on |
| The lab head has used its rounds. | any stage | 2 | only you | Other work goes on |
| The critic or the paper review said REVISE too often in one step. | any stage | 2 | only you | What it holds stands still |
| The data cannot give the main number of the plan. | Analysis | 2 | only you | What it holds stands still |
| The main number differs between the two scripts. | Analysis | 2 | only you | What it holds stands still |
| The held-back data could not be opened, because a signature or a file does not fit. | Access | 3 | only you | What it holds stands still |
| The second script does not give the same numbers on the held-back data. | Analysis | 3 | only you | What it holds stands still |
| The audit of the factory's own rules proposes to loosen a check. | any stage | 2 | only you | Other work goes on |
| The agent analysis plan lacks knowledge about the subject that no file answers. | Design | no level | a person from your list. Nobody fits: you | It goes on with its assumption, or its stage waits when it asked for that |
| A task failed and is held: run it again, cancel it, or stop the project. | any stage | 3 | only you | What it holds stands still |
| A project has nothing to do and its gate is closed. | any stage | 2 | only you | Other work goes on |
| The disk is too full to start work. | any stage | 3 | only you | Other work goes on |
| A team lacks knowledge and asks for a talk with a person: who talks, or go on with the assumption. | any stage | 3 | only you | Other work goes on |
| The work departs from what an expert said as a must: accept that, or follow the card. | any stage | 3 | only you | What it holds stands still |
| The owner asked for a job on a rented GPU machine: price, time and data need a yes (research team, off by default). | any stage | 4 | only you | Other work goes on |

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

All use the model `opus`. `*` stands for any name, `**` also for folders. A name in `<` and `>` is set for each task. A list of 14 patterns keeps their web tool away from downloads of data.

| Agent | Stage | Reads | Writes | Web | Starts | Time | Money | Level |
|---|---|---|---|---|---|---|---|---|
| scout | The lab, Question, Novelty | all files of the project | notes/scout/*.md | searches and opens pages | nothing | 50 minutes, 45 turns | 8 USD | 4 |
| verify | The lab, Question, Novelty, Data, Design | all files of the project | notes/verify/*.md | searches and opens pages | nothing | 50 minutes, 45 turns | 8 USD | 4 |
| synthesize | The lab, Question, Novelty, Data | all files of the project | cards/*.md | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| critic | The lab, Question, Novelty, Data, Design, Analysis, Claims, Verify | all files of the project | nothing | no | nothing | 50 minutes, 25 turns | 4 USD | 1 |
| novelty | The lab, Novelty | all files of the project | notes/novelty/*.md | searches and opens pages | nothing | 60 minutes, 60 turns | 10 USD | 4 |
| lab head | The lab, Question, Novelty, Data, Design, Access, Analysis, Claims, Verify, Write, Review | all files of the project | nothing | no | nothing | 50 minutes, 15 turns | 3 USD | 1 |
| data plan | Data | all files of the project | data/plans/*.md | no | nothing | 40 minutes, 30 turns | 5 USD | 1 |
| data units | Data | all files of the project | data/plans/*.md | no | nothing | 50 minutes, 25 turns | 4 USD | 1 |
| memorisation | Data | no file, only the text of its task | nothing | no | nothing | 50 minutes, 6 turns | 2 USD | 1 |
| analysis plan | Design | only README.md, cards/**, notes/**, docs/**, data/**, analysis/** | analysis/plan.md, analysis/vocabulary.csv | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| analysis script | Design, Analysis | only README.md, cards/**, notes/**, docs/**, data/**, analysis/** | analysis/*.py, analysis/vocabulary.csv | no | nothing | 50 minutes, 70 turns | 10 USD | 1 |
| critic rederive | Analysis | only analysis/plan.md, data/docs/**, data/catalogue/*.columns.json, data/catalogue/*.facts.json, reviews/<id>/rederive.py | reviews/*/rederive.py | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| explore scan | Analysis | all files of the project | analysis/explore/*.py, analysis/vocabulary.csv | no | nothing | 50 minutes, 40 turns | 6 USD | 1 |
| interpret | Claims | all files of the project | analysis/claims/*.md | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| converge | Verify | all files of the project | analysis/claims/*.md | no | nothing | 50 minutes, 25 turns | 4 USD | 1 |
| write report | Write | all files of the project | analysis/report.md | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| panel primed | Review | all files of the project | nothing | no | nothing | 50 minutes, 30 turns | 6 USD | 1 |
| panel unprimed | Review | only the text under review | nothing | no | nothing | 50 minutes, 20 turns | 5 USD | 1 |
| adjudicator | Review | only the text under review | nothing | no | nothing | 50 minutes, 20 turns | 5 USD | 1 |
| amend | Called by hand to change a document. | all files of the project | docs/*.md | no | nothing | 50 minutes, 40 turns | 8 USD | 1 |
| synthesize line | Called by hand in a lab: what several reported projects say together. | all files of the project | lines/*.md | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| meta audit | Called by the factory after repeated trouble: proposes changes to its rules. | all files of the project | proposals/*.md | no | nothing | 50 minutes, 25 turns | 4 USD | 1 |

### Programs

| Program | Stage | Writes | Starts in a sandbox | Network | Time | Level |
|---|---|---|---|---|---|---|
| fetch docs | The lab | data/docs/**, data/catalogue/* | a reader of the factory, on the files that were downloaded | to fetch the documents of a dataset, from a fixed list of archives and from addresses that you listed | 4 hours | 3 |
| fetch | Data | data/docs/**, data/catalogue/* | a reader of the factory, on the files that were downloaded | to fetch the datasets of the plan, from a fixed list of archives | 4 hours | 3 |
| split | Data | data/docs/**, data/catalogue/* | a reader of the factory, with the settings that an agent wrote | no: it only looks up the names of the archives in the code that also downloads | 4 hours | 1 |
| simulate | Design | nothing | the scripts of an agent, on invented data | no | set by the code for each run | 2 |
| access | Access | data/catalogue/* | nothing | no | 60 minutes | 1 |
| run script | Analysis | nothing | the script of an agent, on data that is there to be read only | no | set by the code for each run | 2 |
| run rederive | Analysis | nothing | the script of an agent, on data that is there to be read only | no | set by the code for each run | 2 |
| build report | Write | report/* | nothing | no | 10 minutes | 1 |
| after | After | report/release.md | nothing | no | 10 minutes | 1 |
| gpu script | The owner asks for it with `factory gpu request`. | nothing | only in tests, where it stands in for the rented machine | to send one script and its data to a rented machine and to fetch the results | set by the code for each run | 4, after your yes |

The code shows that a program starts a sandbox or can reach the network, and `factory teams check` demands a word about it. What for, and whether agents wrote the code, is the word of the team's author.

## The sandbox

### analysis.run

In `factory/core/analysis.py`, for fetch docs, fetch, split, simulate, run script, gpu script, run rederive. No network.

| It sees | What it is | It may |
|---|---|---|
| `/usr` | the programs of this computer | read |
| `/tmp` | an empty folder that is gone at the end | write, then it vanishes |
| `<venv>` | the fixed Python packages | read |
| `<python_home>` | Python | read |
| `/factorylib` | helpers of the factory for plots and saved parts | read |
| `/job/script.py`, `/job/vocabulary.csv` | the script or the instructions of this step | read |
| `/out` | the results of this step | write |
| `/ckpt` | saved parts of a long script | write |
| `<dst>` | single files that this run needs, such as the program that runs a signed study | read |
| `/data/<name>` | the part of the data that this run may see | read |

Nothing else of this computer is there, also not your home folder.

The Python packages come from a fixed list with checksums. When they are missing, the program first installs them, outside the sandbox and with the network.

## Risk

**Highest level without you: 4 of 4** (cannot be undone), by scout, verify, novelty.

- It reads the files of the project and also uses the web. What it has read can go out in an address or in search words.
- What holds it: Only its instructions. The guard sees the address, but does not look for words of the project in it.

Only after your yes: gpu script, level 4. Code that an agent wrote runs with a way out of this computer, to send one script and its data to a rented machine and to fetch the results.

| Fact | Who |
|---|---|
| Uses the web | scout, verify, novelty |
| Reads the project and uses the web | scout, verify, novelty |
| Runs code that agents wrote | simulate, run script, run rederive |
| Runs it with a way out of this computer | nobody |
| Programs with network | fetch docs, fetch |
| Spends money besides the AI model | nobody |

Levels, from these facts:

- **4:** It can send files of the project out, run code of agents with a way to the network, or spend money besides its own AI model. 3 of 31 workers.
- **3:** It reaches the web or another computer. 2 of 31 workers.
- **2:** It runs code that agents wrote, in a sandbox without network. 3 of 31 workers.
- **1:** None of this. It can only change its own copy of the project. 23 of 31 workers.

One number cannot describe a team. It is the level of the most serious single worker, not a measure of how likely harm is, and most workers are lower. So the facts and the level of each worker come first, and the team gets only the highest of them.
