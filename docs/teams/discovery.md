# Profile of the discovery team

Made by `factory teams docs` from the settings that the factory runs with. Do not edit it. The form is the same for every team: [Teams](../TEAMS.md#the-profile).

## What for

Find out whether an idea should be built at all, and write it down as a product brief.

- **Goes in:** charter, card.
- **Comes out:** `brief.md`, `sources.md`, as a product brief for another team.
- **Ends as:** reported (exploratory).

## The way

**Each task starts a new agent. It remembers nothing of the tasks before it and knows only the text of its task and the files it may read. No agent goes through all stages.**

| Stage | Agents | Programs | Reviewers | Can be added | Highest level |
|---|---|---|---|---|---|
| The lab | none | none | none | none | 1 |
| Search | search tools, search literature, search users | none | none | none | 3 |
| Check | check sources | list sources | none | none | 3 |
| Brief | brief | none | none | none | 1 |
| Review | none | none | review informed, review blind, adjudicator | none | 1 |

A stage is done when its gate is passed. All conditions must pass:

| Stage | Condition | About each | Passes when | If not |
|---|---|---|---|---|
| Review | review: review informed, review blind, adjudicator decides | the work of the stage | The verdict is ACCEPT. | A new round, or a question. |

Work can go back:

- From Review to Brief: the adjudicator says REVISE and the sources are enough to repair it, or the owner allows one more round. Limit: review rounds.
- From Review to Search: the adjudicator says REVISE and names a question that needs another search: only the searches it names run again. Limit: review rounds.

Limits:

- **Review rounds:** 2. Reviews of the brief that may end with REVISE. Then the owner is asked. Each yes of the owner allows one more.
- **Key sources:** 5. Sources of one search run that may carry a conclusion. A second agent opens each of them again.
- **Searches:** 3. Different web searches that one search run must make at least. A repeated run for an open question needs one.

## People

Nothing is decided because time passed. An open question stays open. This team has no AI judges.

| When | Stage | Level | Who may answer | Without an answer |
|---|---|---|---|---|
| The reviews have refused the brief twice. | Review | 2 | only you | What it holds stands still |
| The agent brief lacks knowledge about the subject that no file answers. | Brief | no level | a person from your list. Nobody fits: you | It goes on with its assumption, or its stage waits when it asked for that |
| A task failed and is held: run it again, cancel it, or stop the project. | any stage | 3 | only you | What it holds stands still |
| A project has nothing to do and its gate is closed. | any stage | 2 | only you | Other work goes on |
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
| search tools | Search | no file, only the text of its task | nothing | searches and opens pages | nothing | 50 minutes, 45 turns | 8 USD | 3 |
| search literature | Search | no file, only the text of its task | nothing | searches and opens pages | nothing | 50 minutes, 45 turns | 8 USD | 3 |
| search users | Search | no file, only the text of its task | nothing | searches and opens pages | nothing | 50 minutes, 45 turns | 8 USD | 3 |
| check sources | Check | no file, only the text of its task | nothing | opens pages, no search | nothing | 50 minutes, 45 turns | 8 USD | 3 |
| brief | Brief | all files of the project | brief.md | no | nothing | 50 minutes, 30 turns | 5 USD | 1 |
| review informed | Review | all files of the project | nothing | no | nothing | 50 minutes, 30 turns | 6 USD | 1 |
| review blind | Review | only brief.md, sources.md | nothing | no | nothing | 50 minutes, 20 turns | 5 USD | 1 |
| adjudicator | Review | only brief.md, sources.md | nothing | no | nothing | 50 minutes, 20 turns | 5 USD | 1 |

### Programs

| Program | Stage | Writes | Starts in a sandbox | Network | Time | Level |
|---|---|---|---|---|---|---|
| list sources | Check | sources.md | nothing | to ask each address in the list of sources whether it still answers | 15 minutes | 3 |

The code shows that a program starts a sandbox or can reach the network, and `factory teams check` demands a word about it. What for, and whether agents wrote the code, is the word of the team's author.

## The sandbox

No program of this team starts a sandbox: none runs code that agents wrote.

## Risk

**Highest level without you: 3 of 4** (costly to undo), by search tools, search literature, search users, check sources, list sources.

- It uses the web. Words of its task can go out, and text from strangers comes in.
- It reaches the network to ask each address in the list of sources whether it still answers.
- What holds it: It has no tool for files, so only the text of its task can go out.
- What holds it: The addresses come from the searchers. Addresses of this computer and of private networks are refused.

| Fact | Who |
|---|---|
| Uses the web | search tools, search literature, search users, check sources |
| Reads the project and uses the web | nobody |
| Runs code that agents wrote | nobody |
| Runs it with a way out of this computer | nobody |
| Programs with network | list sources |
| Spends money besides the AI model | nobody |

Levels, from these facts:

- **4:** It can send files of the project out, run code of agents with a way to the network, or spend money besides its own AI model. 0 of 9 workers.
- **3:** It reaches the web or another computer. 5 of 9 workers.
- **2:** It runs code that agents wrote, in a sandbox without network. 0 of 9 workers.
- **1:** None of this. It can only change its own copy of the project. 4 of 9 workers.

One number cannot describe a team. It is the level of the most serious single worker, not a measure of how likely harm is, and most workers are lower. So the facts and the level of each worker come first, and the team gets only the highest of them.
