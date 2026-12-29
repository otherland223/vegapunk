# Factory patterns: what Vegapunk covers and what it leaves out

A software factory here means a system in which AI agents do long work in fixed steps. We collected 45 patterns from published descriptions of such systems and checked Vegapunk against each one, in its code. State: December 2026, version 0.1.0.

1. [The result](#the-result)
2. The patterns: [take in work](#take-in-work) · [plan and split](#plan-and-split) · [run agents](#run-agents) · [isolate](#isolate) · [check](#check) · [ask a human](#ask-a-human) · [merge and release](#merge-and-release) · [watch and pay](#watch-and-pay) · [learn and scale](#learn-and-scale)
3. [What it leaves out on purpose](#what-it-leaves-out-on-purpose)
4. [What is missing](#what-is-missing)
5. [What is not proven](#what-is-not-proven)
6. [What is not on the list](#what-is-not-on-the-list)
7. [Factory or control room](#factory-or-control-room)
8. [How the list was made](#how-the-list-was-made)
9. [All sources, system by system](COMPARISON-SOURCES.md)

## The result

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/pattern-coverage-phone.svg">
<img src="../assets/pattern-coverage.svg" width="900" alt="All 45 patterns in nine groups. 17 are covered, 14 partly, 3 left out on purpose and 11 missing. Most covered ones are in the groups Check, Run agents, Plan and split, and Isolate. Most missing ones are in the group Learn and scale.">
</picture>
</p>

Of 45 patterns, Vegapunk covers **17**, covers **14** partly, leaves out **3** on purpose, and **11** are missing. A count is not a quality: it does not say how well a pattern works or whether you need it.

Vegapunk is strongest at checking and weakest at everything around the agents: where work comes from, how it goes live, and what the factory learns.

- **Covered:** built and tested in this repository.
- **Partly:** a part is built, or it works for one team only.
- **On purpose:** left out, and our documentation says why.
- **Missing:** not there, and we found no written reason.
- **Stand-in only:** tested with a program that plays the agent, never with real work. This holds for the whole software team, so we mark the rows that rest on it alone. The research team has done real studies.

The last column names systems that describe the pattern. A system that is not named may have it too: we only say what we read.

## Take in work

| Pattern | Vegapunk | Described by |
|---|---|---|
| **1. Written goal.** Work starts from a text that says what is wanted. | **Covered.** You write a [charter](HOW-IT-WORKS.md#from-a-charter-to-a-result). The research team has used it for real studies | StrongDM, Factory, Augment |
| **2. Trackers and chat.** Issues and messages become tasks, and an agent sorts them. | **Missing.** You start each lab in the terminal | Symphony, Stripe, OpenHands, Warp, Devin, GitHub |
| **3. Schedule or event.** Work starts by itself, at a time or when something happens. | **Partly.** A [timer](../factory/core/supervisor.py) starts waiting software tasks. No outside event can create one | Warp, Devin, GitHub, Cursor, OpenHands |
| **4. Agents propose work.** Agents suggest what to do next, not only how. | **Covered.** A lab writes cards, reviews them and starts [the accepted ones](../factory/core/lifecycle.py). Used for real studies | Symphony, Co-Scientist, AI Scientist-v2, EvoScientist |

[Sources for this group](COMPARISON-SOURCES.md#take-in-work)

## Plan and split

| Pattern | Vegapunk | Described by |
|---|---|---|
| **5. Planner and workers.** One agent splits the work, others do the parts. | **Covered.** In research the lab head plans. In software the design cuts the build into [work packages](../factory/packs/software/build.py) | Anthropic, Cursor, Factory, Gas City, Devin |
| **6. Path fixed in code.** A program sets the order of steps, not an agent. | **Covered.** Each team has fixed stages, and a [gate](../factory/core/gates.py) closes each one | Anthropic, Stripe, Warp, StrongDM, Gas City |
| **7. Several tries, keep the best.** The same task runs more than once and one result wins. | **Missing.** Each task has one author at a time. Only ideas for studies compete | Anthropic, Co-Scientist, AI Scientist-v2 |

[Sources for this group](COMPARISON-SOURCES.md#plan-and-split)

## Run agents

| Pattern | Vegapunk | Described by |
|---|---|---|
| **8. Queue that survives a crash.** Tasks wait for each other, and lost ones start again. | **Covered.** Tasks are [leased from the ledger](../factory/core/runner.py). A [test](../tests/test_factory.py) loses three workers and finds each task in the queue again | Symphony, Gas City, OpenHands, StrongDM |
| **9. New agent for each task.** Each task gets an empty context and a written handover. | **Covered.** One task, one [run](CORE.md#the-life-of-one-task), then the agent ends. The ledger carries the handover | Anthropic, Factory, Cursor |
| **10. Many agents in one project.** Agents work at the same time on the same product. | **Left out on purpose.** One task at a time in each project, so that two agents never [write the same file](HOW-IT-WORKS.md#safeguards). Projects run side by side | Cursor, Gas Town, OpenHands, Stripe, Claude Code |
| **11. Choice of models.** Each role gets the model that fits, also from other vendors. | **Missing.** Every role runs on Claude, by default on [one model](../factory/core/runner.py). A team can name another Claude model for a role, but no included team does | Gas City, Warp, OpenHands, StrongDM, Cursor |
| **12. Teams that plug in.** Each kind of work has its own roles, steps and checks. | **Covered.** A team is a [folder](TEAMS.md). A [test](../tests/test_teams.py) adds one and changes no core file. A few research parts [still sit in the core](CORE.md#where-the-line-is-not-clean-yet) | Gas City, Warp, Stripe, StrongDM, BCG |
| **13. Library of teams.** Teams or their parts are installed and updated as packages. | **Missing.** You copy a folder. There is no version and no update | Gas City, Warp, OpenHands, Cursor, Claude Code |

<!--
BEING BUILT, not in main. Switch when work/projects and work/discovery are merged. Row 12 then reads:
| **12. Teams that plug in.** Each kind of work has its own roles, steps and checks. | **Covered.** A team is a [folder](TEAMS.md). A [test](../tests/test_teams.py) adds one and changes no core file. In a project, one team can hand its result to the next, for example Discovery to Software, with you in between | Gas City, Warp, Stripe, StrongDM, BCG |
The Discovery team finds out whether an idea should be built. The state of the row does not change.
-->

[Sources for this group](COMPARISON-SOURCES.md#run-agents)

## Isolate

| Pattern | Vegapunk | Described by |
|---|---|---|
| **14. Own copy of the files.** No agent works in the files of another. | **Covered.** Each run gets its own [git worktree](../factory/core/runner.py) | Symphony, OpenHands, Stripe, Cursor, OpenAI |
| **15. Agent in a closed box.** The agent itself runs in a sandbox or a separate machine. | **Partly.** Builds, tests and scripts run in a [sandbox](CORE.md#sandbox). The agent does not. It has no shell, and the guard checks its calls | Stripe, Warp, Devin, GitHub, Cursor |
| **16. Few rights, always checked.** A program allows or blocks each tool call. | **Covered.** The [guard](CORE.md#guard) checks tool, path and task. Tests cover [blocked writes](../tests/test_factory.py) | GitHub, Warp, Cursor, OpenHands, Claude Code |
| **17. Secrets and network closed.** Agents see no keys and reach only allowed addresses. | **Partly.** Agents get a [short list of variables](../factory/core/runner.py), and code in the sandbox has no network. Research agents can open the public web | GitHub, Stripe, Cursor, Warp, Pulumi |

[Sources for this group](COMPARISON-SOURCES.md#isolate)

## Check

| Pattern | Vegapunk | Described by |
|---|---|---|
| **18. Programs decide first.** Tests, builds and linters must pass before anyone judges. | **Covered.** The runner [runs them itself](CORE.md#5-the-program-checks-the-result) and does not believe an agent's report | Stripe, OpenAI, OpenHands, Gas City, Anthropic |
| **19. Checks before the work.** What counts as done is fixed before the code is written. | **Covered.** One agent writes the tests, and the runner [freezes them](SOFTWARE.md#stages). **Stand-in only** | Factory, Anthropic |
| **20. Tests hidden from the builder.** The builder cannot see how it will be judged. | **Partly.** [Experiments](OPERATIONS.md#experiment-pack) hide their graders. In software the builder can read and run all tests | StrongDM, Pulumi, BCG |
| **21. Separate reviewer.** Another agent judges the work. | **Covered.** [Most stages](CORE.md#reviews) have at least one. In software an adjudicator also judges the findings | Anthropic, OpenHands, Factory, OpenAI, Devin |
| **22. Reviewers are tested.** Somebody measures whether the reviewing agents are right. | **Partly.** A [test with planted faults](../tests/seeded/scored.py) exists for two research roles. No score is published | The AI Scientist, Anthropic, Dash0 |
| **23. Repairs with a limit.** Failed work goes back, but not for ever. | **Covered.** [Rounds are counted](SOFTWARE.md#stages). At the end you get a question | Stripe, Pulumi, OpenHands, Gas City, GitHub |
| **24. Product used like a user.** An agent opens the running product and tries it. | **Partly.** The runner starts it, probes it and takes [screenshots](../factory/packs/software/build.py), which a reviewer reads. No agent clicks. **Stand-in only** | OpenAI, Anthropic, Factory, Cursor, OpenHands |
| **25. Copies of outside services.** Imitations of other companies' services, to test against. | **Missing.** Tests run without network, so the project must bring its own | StrongDM, Pulumi |
| **26. Claims linked to proof.** Each statement leads to the source or run behind it. | **Covered.** Numbers in a report come [from a recorded run](../factory/core/report.py), and typed digits fail. Software links requirements to tests | Kosmos, Anthropic, data-to-paper, BCG |

[Sources for this group](COMPARISON-SOURCES.md#check)

## Ask a human

| Pattern | Vegapunk | Described by |
|---|---|---|
| **27. Approval at set points.** A person approves the plan or the result. | **Partly.** You sign plans of [confirmatory studies](CONFIRMATORY.md) and start experiments. Software asks only when a question is open | Warp, Cursor, Factory, Augment, Stripe, BCG |
| **28. Help when stuck.** Agents stop and ask instead of guessing on. | **Covered.** Used-up rounds, broken rules and conflicts become [questions with choices](HIPS.md#when-a-question-arises) | Factory, Gas Town, OpenAI |
| **29. Risk decides who looks.** Small matters pass, large ones reach a person. | **Partly.** Each question has a level, and you set [up to which level AI judges answer](HIPS.md#who-answers-the-judge-level). Software only. **Stand-in only** | Dash0, Cursor, OpenHands, Gas Town |
| **30. Talk to a running agent.** You correct the course without starting again. | **Missing.** You can stop work or answer a question. A running agent hears nothing | Devin, Warp, freephdlabor, Gas Town |
| **31. Reach you where you are.** News and questions come by chat, mail or phone. | **Partly.** Software can call [a command that you choose](../factory/core/supervisor.py). You cannot answer there | Stripe, Warp, Cursor, Gas Town, EvoScientist |

<!--
BEING BUILT, not in main. Switch when work/risk is merged. The state stays "partly", because only software uses the judges. Row 29 then reads:
| **29. Risk decides who looks.** Small matters pass, large ones reach a person. | **Partly.** Each question has a named risk level that the web page shows, and you set up to which level AI judges answer. Software only. **Stand-in only** | Dash0, Cursor, OpenHands, Gas Town |
-->

[Sources for this group](COMPARISON-SOURCES.md#ask-a-human)

## Merge and release

| Pattern | Vegapunk | Described by |
|---|---|---|
| **32. Pull request and your CI.** The result arrives where people already review code. | **Left out on purpose.** The factory [never pushes](OPERATIONS.md). It ends with a tested version in a local repository | Stripe, Symphony, OpenHands, Warp, Devin, GitHub |
| **33. One place that merges.** Changes go in one by one and are checked against the newest state. | **Covered.** Only the runner merges, and [refuses](../tests/test_factory.py) if the main version has moved | Gas Town, OpenHands, Cursor |
| **34. Merge without a human.** Work goes in although nobody has read it. | **Partly.** Yes, but only [into a local repository](CORE.md#6-the-change-goes-in). Nothing goes live | StrongDM, OpenHands, Dash0, OpenAI |
| **35. Release in small steps.** A new version reaches few users first and can be taken back. | **Left out on purpose.** The factory [does not act in the world](HOW-IT-WORKS.md#safeguards). A project can return to a saved version | LaunchDarkly, BCG |
| **36. Signals from production.** Errors in the live product become new tasks. | **Missing.** Nothing is deployed, so nothing comes back | Osmani, BCG, Devin, StackGen |

[Sources for this group](COMPARISON-SOURCES.md#merge-and-release)

## Watch and pay

| Pattern | Vegapunk | Described by |
|---|---|---|
| **37. Record and live view.** You can see each step, now and later. | **Covered.** Runs, tool calls and decisions are [recorded](../factory/core/trace.py) and shown on a [web page](../cp/README.md) | Gas City, Warp, Stripe, OpenHands, Anthropic |
| **38. Cost of each result.** You see what a run, a role and a finished result cost. | **Partly.** Each [run](CORE.md#costs-and-limits), day and project has its cost. There is no view by role or by result | Warp, Dash0, OpenHands, GitHub, Claude Code |
| **39. Limit on money.** Work stops when a sum is spent. | **Partly.** Built and tested, but [off by default](OPERATIONS.md#cost-limits), because the project wants to measure real costs first | GitHub, Devin, Warp, Cursor, Claude Code |

<!--
BEING BUILT, not in main. Switch when work/money is merged. Rows 37 and 38 then read:
| **37. Record and live view.** You can see each step, now and later. | **Covered.** Runs, tool calls and decisions are [recorded](../factory/core/trace.py) and shown on a [web page](../cp/README.md). Each run can link to its trace in Langfuse, if you use it | Gas City, Warp, Stripe, OpenHands, Anthropic |
| **38. Cost of each result.** You see what a run, a role and a finished result cost. | **Covered.** The page Money (link to docs/COSTS.md) shows the cost by lab, project, role, model and stage, and what became of it | Warp, Dash0, OpenHands, GitHub, Claude Code |
Row 38 changes from "partly" to "covered". Then also change: the text under "The result" to 18 covered and 13 partly, and in assets/pattern-coverage.svg and assets/pattern-coverage-phone.svg the cell 38 (class p to c, sign #sp to #sc), the two totals and the description.
Row 39 when work/projects is merged: add "A project with several teams has one soft limit". It stays "partly".
-->

[Sources for this group](COMPARISON-SOURCES.md#watch-and-pay)

## Learn and scale

| Pattern | Vegapunk | Described by |
|---|---|---|
| **40. Memory across projects.** What one project teaches is there for the next. | **Partly.** In research the lab head reads earlier results and [your answers](../factory/packs/research/pack.py). Software has nothing like it | EvoScientist, Devin, OpenHands, GitHub, StrongDM |
| **41. Factory improves itself.** Failures lead to changes of prompts and rules. | **Partly.** Failures start an [audit](../factory/core/meta.py) that writes proposals. Research only, and we have no record of one that was applied | Warp, EvoScientist, BCG, Gas City |
| **42. Regular clean-up.** Agents remove waste and old text at set times. | **Missing.** No such task exists | OpenAI, GitHub, Osmani |
| **43. Compare with something simpler.** The setup is measured against another one on the same tasks. | **Missing.** We have not measured that the factory beats one agent with good tests | Anthropic, Warp, GitHub |
| **44. Many machines.** Agents run in a cloud or on several computers. | **Missing.** [One Linux computer](INSTALL.md#what-you-need) | Stripe, Cursor, Warp, OpenHands, Gas City |
| **45. Many people, with rights.** A team shares the factory, and roles limit who may do what. | **Missing.** [One owner](../SECURITY.md), no accounts | Warp, Cursor, Devin |

[Sources for this group](COMPARISON-SOURCES.md#learn-and-scale)

## What it leaves out on purpose

| Pattern | Reason | If you need it |
|---|---|---|
| Many agents in one project (10) | Two agents could change the same file. The price is time: a large project takes longer | Gas City or Claude Code workflows |
| Pull request and your CI (32) | The factory does not act in the world. You decide what leaves your computer | Push the finished repository yourself, or use OpenHands, Symphony or Warp |
| Release in small steps (35) | The same reason: it deploys nothing | Your own release process, or a service such as LaunchDarkly |

Two gaps inside other rows also have a written reason. The agent itself is not in a sandbox, because it [needs the network to reach the model](CORE.md#sandbox). There is no spending limit by default, because real costs should be measured first.

## What is missing

| Pattern | What this means for you | If you need it |
|---|---|---|
| Trackers and chat (2) | You write the goal into a file yourself and start the lab | Symphony, or OpenHands for GitHub issues |
| Several tries, keep the best (7) | A weak first attempt is repaired, not replaced | AI Scientist-v2 for experiments |
| Choice of models (11) | Author and reviewer can share the same blind spots | Gas City, OpenHands or Warp |
| Library of teams (13) | A copied team gets no updates | Gas City packs |
| Copies of outside services (25) | Software that talks to other services is tested only as far as the project brings its own | Let the project build them |
| Talk to a running agent (30) | You stop a wrong run, or wait for its end | Devin, Warp, or Claude Code itself |
| Signals from production (36) | An error in the live product reaches the factory only through you | Devin, or StackGen for operations |
| Regular clean-up (42) | Waste in the code stays until you order its removal | GitHub Agentic Workflows |
| Compare with something simpler (43) | Nobody knows yet whether the extra steps pay off | Try one agent with good tests first |
| Many machines (44) | One computer limits how much runs at once | Cursor, Warp or OpenHands |
| Many people, with rights (45) | A team cannot share one factory safely | Warp or Cursor |

Our documents say that Vegapunk is an early version for one owner on one Linux machine. That is its present scope, not a reason, so the last two count as missing.

## What is not proven

- **No comparison with a simpler setup.** Anthropic [published one](https://www.anthropic.com/research/harness-design-long-running-apps) for its own process: one agent took 20 minutes and 9 dollars, and the main feature was broken. The full process took 6 hours and 200 dollars, and it worked. Later models made some of the parts unnecessary.
- **The software team has built no real product.**
- **The second calculation has passed no study in full.** Another agent repeats each analysis. In all six [published studies](https://github.com/otherland223/emerald-works), some numbers differed or were not computed again. Each study says which.
- **No confirmatory study is finished.** The signed plan is built, but nobody has used it to the end.
- **The reviewer test is easy.** Its planted faults are stated openly, and no score is published.
- **The guard holds agents only.** It does not stop a [program with your user rights](OPERATIONS.md#known-limits).

## What is not on the list

These parts of Vegapunk are not patterns by our rule, because we did not find two independent factories that describe them:

- **Locked tests.** The agent that writes the code cannot change the tests. Factory also writes tests first. We found no statement that they are locked.
- **A second calculation.** Another agent writes its own analysis, and a program compares the numbers. Clinical trials have long done this with people.
- **Overruling an AI judge later.** You can replace an answer that AI judges gave. We found none in the systems we read.
- **Plans signed with a key**, before held-back data opens. Similar work exists [in research](COMPARISON-SOURCES.md#related-work-on-research).

One core with plug-in teams is not new. Gas City has it, needs no Python for a new team, and has a registry.

## Factory or control room

Some products stand above the agents and do not replace them. [Dash0 AI SDLC](https://www.dash0.com/docs/dash0/ai-sdlc/overview), formerly Darkplane, calls itself a control room for a software factory (read on 29 December 2026). It reads what your coding agents and pull requests report. It shows cost by team, model and repository, and links incidents to the change behind them. Its AutoMerge scores each pull request from 0 to 100 and can approve or merge it. The coding agents stay your own.

So it answers another question. Vegapunk decides how agents work. Dash0 shows many teams what their agents cost and what became of the changes. That touches patterns 36 and 38, where Vegapunk is weak. Dash0 reads Claude Code, which Vegapunk starts, but we have not tried them together.

[LaunchDarkly](https://launchdarkly.com/blog/what-is-an-ai-software-factory/) stands at the release, and [StackGen](https://stackgen.com/) at operations.

## How the list was made

1. On 29 December 2026 we opened more than 100 pages: vendor documentation, engineering posts, open source repositories, pattern guides and papers.
2. A pattern counts when at least two independent sources describe or use it. Several pages of one company count as one.
3. We wrote the list from these pages. Then we looked for each pattern in our code and tests, not in our documentation.

**Where it can be wrong**

- AI agents of this project wrote the list and the verdicts, and knew Vegapunk before they began. The people behind the other systems have not checked it.
- Most sources describe their own product. We ran none of them.
- We read English pages only, and most are about software. Patterns of research systems are fewer, and for papers we read mostly the summaries.
- We chose where one pattern ends and the next begins. Another cut gives other numbers.
- Patterns 20 and 25 are weak: Pulumi names StrongDM as its model, so the sources are not fully independent.

Something wrong or out of date? [Open an issue](https://github.com/otherland223/vegapunk/issues).
