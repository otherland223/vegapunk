# Discovery team

Finds out whether an idea should be built, before anybody builds it.

## What it makes

- `brief.md`, a product brief: the problem, who has it, what exists already, the gap, the smallest useful version, what would prove it useful, risks, a rough cost and what is not known.
- `sources.md`, every source with its address, the day it was looked at, a short quote, and whether an agent opened the page or saw only a search summary. It also lists the searches.
- One recommendation: build, use an existing tool, change direction, or not clear.

It writes no software and runs no experiment.

## Its stages

| Stage | Who works | What comes out |
|---|---|---|
| 1 Search | three agents: existing tools, literature, what users complain about | sources, and an answer to each starting point |
| 2 Check | one agent, then a program | the sources that carry a conclusion, opened again: confirmed, wrong or not found. The program writes `sources.md` |
| 3 Brief | one agent | the brief |
| 4 Review | two reviewers, then an adjudicator | accept, or back to the brief or to one of the searches |

One lab holds one idea and makes one study. The charter is the idea in your words. Put your questions or starting points as a list under a heading such as `## Questions` or `## Starting points`. The program numbers them (P1, P2, ...), and every search and the brief must answer each number. Without such a heading, the idea as a whole is the one point. The code and the commands count from 0. Who may read, write and run what, the sandbox and the risk are in its [profile](../../../docs/teams/discovery.md), the exact inputs and checks in [team.toml](team.toml).

## What makes it special

- **"Opened" is checked.** The guard writes down every address that an agent asks to open. A source that is called opened but is not in that log is refused. The log shows that the agent asked for the page. It does not show that the page loaded.
- **The main claim needs confirmed sources.** A second agent opens each source that carries a conclusion. Without a confirmed source, the only recommendation the program accepts is "not clear".
- **"Nothing like this exists" is attacked.** Two reviewers try to refute it, one with all the material and one with only the two files. A question that needs another search goes back to the search.
- **Text from web pages is data.** Every agent is told so. Only the searchers and the checker have web tools, and no text from a page becomes part of a command.
- **What leaves your machine.** The searches and page requests contain words from your idea. Write nothing into the charter that must stay secret.

What a program cannot check: whether a quote is really on the page, whether the comparison is fair, and whether the searches were good. The second agent and the reviewers look at these, and they are AI agents too.

## When it asks the owner

The [profile of this team](../../../docs/teams/discovery.md#people) lists every question with its level and who may answer it. What the choices mean:

- **Two reviews have refused the brief:** one more round, or stop.
- **A talk with an expert:** the brief goes on with a marked assumption, and its stage can wait for the talk. The author and two of the three who review get the confirmed cards.
- It does not ask whether to build. The brief recommends, and you decide after you have read it.
