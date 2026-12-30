# What the core offers a team

A team writes down what its work is. Everything on this page it gets from the core, the same for every team. When you design a team, go through this page and decide for each part how your team uses it.

| The core offers | Who starts it | What the team writes | What reaches you |
|---|---|---|---|
| [Agents](#agents) | the core, for each waiting task | the role, prompt, tools, files, form of the answer and limits | nothing |
| [Programs](#programs) | the core, like an agent | a function that builds, tests or fetches | nothing |
| [Checks and gates](#checks-and-gates) | the core, after each run and at the end of a stage | the checks, and what each stage needs | a question when no try is left |
| [Reviews](#checks-and-gates) | the core, as a task | who reviews what, and how often | nothing |
| [Decisions](#decisions) | an agent or a check of the team | the situations in which it asks, and what each answer does | a question with choices |
| [Interviews with experts](#interviews-with-experts) | an agent of the team | two lines: who may ask, who reads the answers | a message, or a question when nobody on your list fits |
| [Handover to another team](#handover) | the core, when a team is done | which kind of result it takes and gives | a question between two teams |
| [Costs and limits](#costs-and-records) | the core, always | a limit for each kind of task | the page Money |
| [Records](#costs-and-records) | the core, always | which results it keeps | the web page, the digest |

The names in `pack.py` and `team.toml` are in [Your own team](TEAMS.md). How each part works inside is in [The core](CORE.md).

## Agents

A task gets a new agent with its own copy of the project. The core starts it, stops it when its time is over, and tries again after a failure. A guard checks each tool call against the tools and files that the team named. The agent has no shell.

**Decide:** which roles there are, and the smallest set of files each one needs.

## Programs

Work that needs no judgement is no work for an agent. A build, a test run or a download is a function of the team. The core runs it as a task, with the same record. Code that agents wrote goes into the sandbox.

**Decide:** what a program can do instead of an agent.

## Checks and gates

The core reads the files and the answer, never what an agent says about them. Then it runs the checks of the team. A stage ends when all that it needs is in the record: a passed check, a verdict of a reviewer who did not do the work, or your signature.

**Decide:** how a program can see that the work of a stage is good. If it cannot, who reviews it.

## Decisions

For a choice that is not the team's to make, the core shows you a question with choices and carries out your answer. Each question has a [risk level](HIPS.md#risk-levels-who-may-decide-what). AI judges can answer the lower ones, so far only in the software team.

**Decide:** what the team may settle alone, what it must ask, and what happens after each answer.

## Interviews with experts

For knowledge that stands in no document, the team invites a person who has it. An agent writes what it needs to know and why. The core picks somebody from [your list of experts](INTERVIEWS.md#your-list-of-experts), sends the invitation, and reminds them once. It asks the next person when nobody answers. An AI interviewer leads the talk, and only what the expert confirmed comes back, as cards.

You make the list once for each factory. Without it, each request comes to you as a question.

```python
EXPERTS = {"asks": {"translate": "0-translate"},   # worker: the stage in which it may ask
           "reads": ["review"]}                    # the other workers that get the answers
```

The core does the rest: the rules for asking, the cards in the prompts, and a gate that stays closed while a card that must be followed has no answer. [Ask an expert](TEAMS.md#ask-an-expert).

**Decide:** which worker makes the choice that is costly to change later, and who builds on it.

## Handover

A [project](PROJECTS.md) can go through several teams. The core locks the result of one team, asks you, and gives it to the next.

**Decide:** what your team can start from, and what it leaves for others.

## Costs and records

Each run, try, verdict, answer and price goes into the ledger. No agent can write there. The web page, the digest and the backup need nothing from the team.

**Decide:** the limit for each kind of task, and the short names of your stages for the web page.

## What each included team uses

| | Research | Software | Discovery | Experiments |
|---|---|---|---|---|
| Agents, programs, records, costs | yes | yes | yes | yes |
| Checks that end a stage | yes | yes | yes | no |
| Decisions by you | yes | yes | yes | yes |
| Lower decisions by AI judges | no | yes | no | no |
| Invites experts by itself | for the plan | for requirements and design | for the brief | for the design |
| Works with other teams in a project | no | takes a brief | gives a brief | no |
