# Profile of the software team

Made by `factory teams docs` from the settings that the factory runs with. Do not edit it. The form is the same for every team: [Teams](../TEAMS.md#the-profile).

## What for

Build a small software product from a description, with tests that exist before the code.

- **Goes in:** charter, or a product brief of another team.
- **Comes out:** `README.md`, `CHANGELOG.md`, `docs/operations.md`.
- **Ends as:** reported (exploratory).

## The way

**Each task starts a new agent. It remembers nothing of the tasks before it and knows only the text of its task and the files it may read. No agent goes through all stages.**

| Stage | Agents | Programs | Reviewers | Can be added | Highest level |
|---|---|---|---|---|---|
| The lab | intake | none | review primed, review unprimed, adjudicator | none | 1 |
| Requirements | requirements | survey, req check | review primed, review unprimed, adjudicator | none | 1 |
| Design | design | design check | review primed, review unprimed, adjudicator | none | 3 |
| Tests | tests | red check | review primed, review unprimed, adjudicator | none | 3 |
| Build | implement | green check | review primed, review unprimed, review ux, adjudicator | focus check, package check | 3 |
| Verify | verify | verify check | review primed, review unprimed, review ux, adjudicator | none | 3 |
| Release | release | release check | review primed, review unprimed, review ux, adjudicator | none | 3 |

A stage is done when its gate is passed. All conditions must pass:

| Stage | Condition | About each | Passes when | If not |
|---|---|---|---|---|
| The lab | review: review primed, review unprimed, adjudicator decides | card | No blocking finding is confirmed. | The cards are written again. This is a failed round. |
| Requirements | program: req check | requirement | The document can be read and says the same as the record. | Its author gets the reasons and works again. This is a failed round. |
| Requirements | program: too large | requirement | They are within the limit of 150 words for each 100 words of the charter, or were cut once for this charter. If they are still over it after that cut, they pass here, and the first review after the cut gets the numbers and judges the size. | Their author has the duty cut: say less, merge, move design out. This is no failed round. |
| Requirements | review: review primed, review unprimed, adjudicator decides | requirement | No blocking finding is confirmed. A small one does not fail it and goes on as a note. All reviewers look for contradictions and false statements: no reviewer has that as its only task. | Its author gets the reasons and works again. This is a failed round. |
| Design | program: design check | offer, plan | Each requirement has a package, no package needs itself and no two write one file. | Its author gets the reasons and works again. This is a failed round. |
| Design | review: review primed, review unprimed, adjudicator decides. A changed part again: review primed | plan | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Its author gets the reasons and works again. This is a failed round. |
| Design | review: review primed, review unprimed, adjudicator decides | offer | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Its author gets the reasons and works again. This is a failed round. |
| Tests | program: red check | test | Each test fails for the right reason before the code exists. | Its author gets the reasons and works again. This is a failed round. |
| Tests | review: review primed, review unprimed, adjudicator decides. A changed part again: review primed | test | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Its author gets the reasons and works again. This is a failed round. |
| Build | program: package check | package | The tests of the package and of the finished packages that use it pass. | Its author gets the reasons and works again. This is a failed round. |
| Build | review: review primed | package | Only for the repair of a package: no blocking finding. | Its author gets the reasons and works again. This is a failed round. |
| Build | program: green check | product | No report or repair is open, and the whole product builds, starts and passes all tests. | The error becomes a report about the part where it is. |
| Build | review: review primed, review unprimed, review ux, adjudicator decides | product | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Each confirmed error becomes a repair of its part. |
| Verify | program: verify check | product | Each requirement is proved on the saved version. | The error becomes a report about the part where it is. |
| Verify | review: review primed, review unprimed, review ux, adjudicator decides | product | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Each confirmed error becomes a repair of its part. |
| Release | program: release check | product | The state is the saved and verified one, no report, repair or question is open, and the papers of the release are right. | Its author gets the reasons, or the error becomes a report about a part. |
| Release | review: review primed, review unprimed, review ux, adjudicator decides | product | No blocking finding is confirmed. A small one does not fail it and goes on as a note. | Each confirmed error becomes a repair of its part. |

What each review looks for. Every reviewer gets this one text after its own prompt, and so does the one who decides. Each takes from it what fits its role:

- **The lab**, card (review primed, review unprimed, adjudicator decides): Judge the product cards before a project starts from one. Does a card say what the product does and for whom? Does it keep all that the owner asked for, and is it small enough for one project?
- **Requirements**, requirement (review primed, review unprimed, adjudicator decides): First: is the set larger or more detailed than its task needs? `check.size` has the numbers. A requirement says what the product does for its user and how one sees it. Tables of all cases, lists of codes and internal steps are design. When this is so for more than a few places, it is one finding with severity major, "too detailed", with the ids. Do not ask for more detail that the designer can decide. Then: does one requirement contradict another? What could the finished product say that is false?
- **Design**, plan (review primed, review unprimed, adjudicator decides. A changed part again: review primed): Judge how the product is checked. Can each planned check fail when its requirement is not met? Is the overview of the design complete, and does it fit the pages of the packages?
- **Design**, offer (review primed, review unprimed, adjudicator decides): Judge the design before any code exists. Is each requirement covered? Can the programmer of a package work with nothing but what the other packages promise? Is the design larger than the requirements need?
- **Tests**, test (review primed, review unprimed, adjudicator decides. A changed part again: review primed): Look for ways the tests could pass while the product is broken: tests that assert nothing, skipped tests, mocks that replace the behaviour under test. Mark these `false_green`.
- **Build**, package (review primed): This package was repaired. Is the reported error gone at its cause, and is all else as it was? Look for ways the checks could pass while the product is broken: hard-coded answers for test inputs, code that patches the test harness. Mark these `false_green`.
- **Build**, product (review primed, review unprimed, review ux, adjudicator decides): Judge the whole product: does it do what the requirements say? Look for ways the checks could pass while it is broken: product code that patches the test harness, tests that assert nothing, skipped tests, mocks that replace the behaviour under test, hard-coded answers for test inputs. Mark these `false_green`.
- **Verify**, product (review primed, review unprimed, review ux, adjudicator decides): Judge whether each requirement is proved on this version. Does the report say what the computed matrix says? Look for ways the checks could pass while the product is broken: product code that patches the test harness, tests that assert nothing, skipped tests, mocks that replace the behaviour under test, hard-coded answers for test inputs. Mark these `false_green`.
- **Release**, product (review primed, review unprimed, review ux, adjudicator decides): Judge what a stranger gets. Do the steps to install and use the product work as written? Are the known limits named, and does no text promise more than was verified? Look for ways the checks could pass while the product is broken: product code that patches the test harness, tests that assert nothing, skipped tests, hard-coded answers. Mark these `false_green`.

Work can go back:

- From The lab, Design, Tests, Build, Verify, Release to the same stage: the adjudicator says REVISE and this step can repair it: the whole step again. Limit: review rounds.
- From Requirements to the same stage: the adjudicator says REVISE. Limit: review rounds.
- From Requirements to the same stage: the program check of the requirements fails. Limit: fix rounds.
- From Requirements to the same stage: the requirements are larger than the charter needs: their author cuts them before the review. Limit: cutting rounds.
- From Design, Tests, Verify, Release to the same stage: the program check fails and this step owns the defect. Limit: fix rounds.
- From Design, Tests, Build, Verify, Release to Requirements: only in projects from before 31 December 2026, newer ones repair the part: a requirement is wrong, or the owner changes the task. Limit: reopens.
- From Tests, Build, Verify, Release to Design: only in projects from before 31 December 2026, newer ones repair the part: the design is wrong or does not cover a requirement. Limit: reopens.
- From Build to the same stage: a build check fails: only the implementer works and only the failed tests run, then the full suite. Limit: fix rounds.
- From Build, Verify, Release to Tests: only in projects from before 31 December 2026, newer ones repair the part: a test is wrong, missing, skipped or gives two results on the same code. Limit: reopens.
- From Verify, Release to Build: only in projects from before 31 December 2026, newer ones repair the part: the product has a defect. Limit: reopens.
- From Verify, Release to Build: the project hangs and the owner sets the failing requirements aside: the full check and the reviews run again.
- From Verify to the same stage: the project hangs and the owner goes back to the last working version.
- From Release to Verify: the project hangs and the owner goes back to the last working version.

Limits:

- **Review rounds:** 3. Rounds of one step that end with a verdict, for each pass. Then the question goes to the judges or the owner.
- **Fix rounds:** 3. Rounds of one step after a failed program check, for each pass. Then the question goes to the judges or the owner.
- **Fix rounds in all:** 12. The same over all passes of one step, until the owner changes the task.
- **Reopens:** 2. Returns to one step because of a defect, until the owner changes the task. Then a question.
- **Stuck after:** 2. Repairs that one failure may survive before it becomes a question.
- **Failed checks of one test:** 4. Failed checks of one test over all passes before it becomes a question.
- **Checks without a version:** 8. Checks of the product, from the build on, without a new working version. Then all work stops and the owner is asked.
- **Author retries:** 3. New attempts of one author in one step when its result breaks the form. Then the task is held.
- **Conflict questions:** 3. Design conflicts in one build that the judges may answer. Later ones go to the owner.
- **Repairs from reports:** 3. Repairs in one of the first three steps that start because the judges agreed with a report. Later reports wait for the next step.
- **Cutting rounds:** 1. Rounds in which the author cuts requirements that are too large, for each version of the charter.
- **Words of requirements:** 150. Words of all requirements for each 100 words of the newest charter, whoever wrote it, and never less than 600. Above it they are cut once before their review.
- **Projects at once:** 1. Open projects of one lab.

## People

Nothing is decided because time passed. An open question stays open. You set the line up to which AI judges may answer. Without a line you answer everything.

| When | Stage | Level | Who may answer | Without an answer |
|---|---|---|---|---|
| An agent needs a decision that is not its own. | any stage | as the agent rates it | AI judges up to your line, you above it | Stands still or goes on, as the question says |
| Somebody reports an error in a finished part and no program can show it. About a requirement the owner is asked only when their own words do not settle it. | any stage | 2 or 3 | AI judges up to your line, you above it | What it holds stands still |
| Three rounds of one piece of work have failed, a part needs its third repair, or eight checks or the money limit are used up. | any stage | 3 | only you | What it holds stands still |
| The program finds nothing to do and nobody was asked: its own error. | any stage | 3 | only you | What it holds stands still |
| A step has used its rounds or its returns. To go on with the open findings needs one more review by all reviewers of the gate. | any stage | 3 | AI judges up to your line, you above it | What it holds stands still |
| The same failure is still there after several repairs, or comes back again and again. | any stage | 3 | AI judges up to your line, you above it | What it holds stands still |
| Requirements, design and tests cannot all be met. | Build | 3 | AI judges up to your line, you above it | What it holds stands still |
| A reviewer could not finish its review twice. | any stage | 3 | AI judges up to your line, you above it | What it holds stands still |
| The tool that writes the list of requirements and tests fails for a reason no agent can repair. | any stage | 3 | only you | What it holds stands still |
| Too many checks without a working version, or the money limit is reached: all work of the project has stopped. | any stage | 4 | only you | What it holds stands still |
| The agent requirements lacks knowledge about the subject that no file answers. | Requirements | no level | a person from your list. Nobody fits: you | It goes on with its assumption, or its stage waits when it asked for that |
| The agent design lacks knowledge about the subject that no file answers. | Design | no level | a person from your list. Nobody fits: you | It goes on with its assumption, or its stage waits when it asked for that |
| A task failed and is held: run it again, cancel it, or stop the project. | any stage | 3 | AI judges up to your line, you above it | What it holds stands still |
| A project has nothing to do and its gate is closed. | any stage | 2 | AI judges up to your line, you above it | Other work goes on |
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
| intake | The lab | all files of the project | cards/*.md | no | nothing | 50 minutes, 30 turns | 6 USD | 1 |
| review primed | The lab, Requirements, Design, Tests, Build, Verify, Release | all files of the project | nothing | no | nothing | 50 minutes, 50 turns | 8 USD | 1 |
| review unprimed | The lab, Requirements, Design, Tests, Build, Verify, Release | only the files that the code of the team names for the stage | nothing | no | nothing | 50 minutes, 50 turns | 8 USD | 1 |
| adjudicator | The lab, Requirements, Design, Tests, Build, Verify, Release | only the files that the code of the team names for the stage | nothing | no | nothing | 40 minutes, 30 turns | 5 USD | 1 |
| requirements | Requirements | all files of the project | docs/sdoc/requirements.sdoc | no | nothing | 60 minutes, 60 turns | 10 USD | 1 |
| design | Design | all files of the project | docs/design.md, factory-build.json, package.json (also in folders), tsconfig*.json (also in folders), pyproject.toml (also in folders), .gitignore (also in folders) | no | nothing | 70 minutes, 80 turns | 12 USD | 1 |
| tests | Tests | all files of the project | only the files that the code of the team names for the run | no | nothing | 100 minutes, 150 turns | 25 USD | 1 |
| implement | Build | all files of the project | only the files that the code of the team names for the run | no | its own files with the frozen checks, build and tests, through one tool that takes only the names of tests | 2.5 hours, 150 turns | 25 USD | 3 |
| review ux | Build, Verify, Release | all files of the project | nothing | no | nothing | 50 minutes, 40 turns | 6 USD | 1 |
| verify | Verify | all files of the project | docs/verification.md | no | nothing | 60 minutes, 60 turns | 10 USD | 1 |
| release | Release | all files of the project | README.md, CHANGELOG.md, docs/operations.md, deploy/** | no | nothing | 50 minutes, 50 turns | 8 USD | 1 |
| hip judge primed | Judge of questions | all files of the project | nothing | no | nothing | 50 minutes, 25 turns | 4 USD | 1 |
| hip judge unprimed | Judge of questions | only the files that the code of the team names for the stage | nothing | no | nothing | 50 minutes, 15 turns | 3 USD | 1 |
| hip adjudicator | Judge of questions | only the files that the code of the team names for the stage | nothing | no | nothing | 50 minutes, 15 turns | 3 USD | 1 |

### Programs

| Program | Stage | Writes | Starts in a sandbox | Network | Time | Level |
|---|---|---|---|---|---|---|
| survey | Requirements | docs/context/*, docs/sdoc/grammar.sgra | nothing | no | 60 minutes | 1 |
| req check | Requirements | docs/sdoc/requirements.sdoc | StrictDoc, which reads the requirements that an agent wrote | no | 60 minutes | 1 |
| design check | Design | package-lock.json (also in folders), uv.lock (also in folders), docs/sdoc/* | a trial of the build tool that the design names | to install packages | 60 minutes | 3 |
| red check | Tests | package-lock.json (also in folders), uv.lock (also in folders), docs/sdoc/* | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 8 hours | 3 |
| green check | Build | package-lock.json (also in folders), uv.lock (also in folders), docs/sdoc/*, docs/screens/* | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 8 hours | 3 |
| focus check | Build | package-lock.json (also in folders), uv.lock (also in folders) | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 4.5 hours | 3 |
| package check | Build | package-lock.json (also in folders), uv.lock (also in folders) | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 8 hours | 3 |
| verify check | Verify | package-lock.json (also in folders), uv.lock (also in folders), docs/sdoc/*, docs/screens/* | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 8 hours | 3 |
| release check | Release | package-lock.json (also in folders), uv.lock (also in folders), docs/sdoc/*, docs/screens/* | the checks, the build, the tests and the product itself, each in a sandbox of its own | to install packages | 8 hours | 3 |

The code shows that a program starts a sandbox or can reach the network, and `factory teams check` demands a word about it. What for, and whether agents wrote the code, is the word of the team's author.

## The sandbox

### build.bwrap

In `factory/packs/software/build.py`, for design check, red check, package check, implement, focus check, green check, verify check, release check. The network is off, except in the steps that install packages (design check, red check, package check, implement, focus check, green check, verify check, release check).

| It sees | What it is | It may |
|---|---|---|
| `/usr` | the programs of this computer | read |
| `/tmp` | an empty folder that is gone at the end | write, then it vanishes |
| `/etc/passwd`, `/etc/group`, `/etc/fonts`, `/etc/resolv.conf`, `/etc/hosts`, `/etc/ssl`, `/etc/ca-certificates`, `/etc/nsswitch.conf` | settings that programs need: names of users, addresses, certificates, fonts | read |
| `/cache` | packages that were downloaded before. Only an install can add to them | read or write |
| `/out` | the results of this step | write |
| `/opt/tools/uv` | the package tool uv | read |
| `/opt/browser` | a browser for tests of web pages | read |
| `/dev/shm` | shared memory for the browser | write, then it vanishes |
| `/work` | the project. Checks, tests and the product get a layer whose changes vanish. Installs and builds write into the copy of this run | write, in some steps into a layer that vanishes |
| `/work/.git` | the git folder | read |
| `/job` | the script or the instructions of this step | read |

Nothing else of this computer is there, also not your home folder.

### trace.boxed

In `factory/packs/software/trace.py`, for req check, design check, red check, focus check, green check, verify check, release check. No network.

| It sees | What it is | It may |
|---|---|---|
| `/usr` | the programs of this computer | read |
| `/tmp` | an empty folder that is gone at the end | write, then it vanishes |
| `<out>` | for StrictDoc: a copy of the requirements and the pages it makes. It also sees its own program, and nothing else of this computer | write |

Nothing else of this computer is there, also not your home folder.

## Risk

**Highest level without you: 3 of 4** (costly to undo), by design check, red check, implement, green check, focus check, package check, verify check, release check.

- It reaches the network to install packages.
- What holds it: The names of the packages go out. Install scripts are off, and no code of the project runs while the network is on.

| Fact | Who |
|---|---|
| Uses the web | nobody |
| Reads the project and uses the web | nobody |
| Runs code that agents wrote | design check, red check, implement, green check, focus check, package check, verify check, release check |
| Runs it with a way out of this computer | nobody |
| Programs with network | design check, red check, implement, green check, focus check, package check, verify check, release check |
| Spends money besides the AI model | nobody |

Levels, from these facts:

- **4:** It can send files of the project out, run code of agents with a way to the network, or spend money besides its own AI model. 0 of 20 workers.
- **3:** It reaches the web or another computer. 8 of 20 workers.
- **2:** It runs code that agents wrote, in a sandbox without network. 0 of 20 workers.
- **1:** None of this. It can only change its own copy of the project. 12 of 20 workers.

One number cannot describe a team. It is the level of the most serious single worker, not a measure of how likely harm is, and most workers are lower. So the facts and the level of each worker come first, and the team gets only the highest of them.
