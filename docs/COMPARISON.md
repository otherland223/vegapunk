# Factory patterns: what Vegapunk covers and what it leaves out

A software factory here means a system in which AI agents do long work in fixed steps. We collected 51 patterns from published descriptions of such systems and checked Vegapunk against each one, in its code. State: December 2026, version 0.1.0.

1. [The result](#the-result)
2. The patterns: [take in work](#take-in-work) · [plan and split](#plan-and-split) · [run agents](#run-agents) · [isolate](#isolate) · [check](#check) · [ask a human](#ask-a-human) · [merge and release](#merge-and-release) · [watch and pay](#watch-and-pay) · [learn and scale](#learn-and-scale)
3. [What it leaves out on purpose](#what-it-leaves-out-on-purpose)
4. [What is missing, and what to use instead](#what-is-missing-and-what-to-use-instead)
5. [What is not proven](#what-is-not-proven)
6. [What is not on the list](#what-is-not-on-the-list)
7. [Factory or control room](#factory-or-control-room)
8. [How the list was made](#how-the-list-was-made)
9. [All sources, system by system](COMPARISON-SOURCES.md)

## The result

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/pattern-coverage-phone.svg">
<img src="../assets/pattern-coverage.svg" width="900" alt="51 patterns in nine groups: 20 covered, 17 partly, 2 left out on purpose and 12 missing. The group Check has the most covered ones, 6 of 10. The fewest are in Learn and scale, 0 of 6, and in Merge and release, 1 of 6.">
</picture>
</p>

Of 51 patterns, Vegapunk covers **20**, covers **17** partly, leaves out **2** on purpose, and **12** are missing. A count does not say how well a pattern works.

The strongest group is Check, with 6 of 10 covered. The weakest are Learn and scale, with 0 of 6, and Merge and release, with 1 of 6.

- **Covered:** built and tested in this repository.
- **Partly:** a part is built, or it works for one team only.
- **On purpose:** left out, and our documentation says why.
- **Missing:** not there, and we found no written reason.
- **Stand-in only:** tested with a program that plays the agent, never with real work. This holds for the whole software team, so we mark what rests on it alone. The research team has done real studies.

The last column names up to four systems. Others may have the pattern too. What we read about Factory is mostly about Missions, which Workstreams replace. Cursor is now named Grok Build.

## Take in work

| Pattern | Vegapunk | Described by |
|---|---|---|
| **1. Written goal.** Work starts from a text that says what is wanted. | **Covered.** You write a [charter](HOW-IT-WORKS.md#from-a-charter-to-a-result), a text with goal and limits. Used for real studies | StrongDM, Factory, Augment |
| **2. Trackers and chat.** Issues and messages become tasks, and an agent sorts them. | **Missing.** You start each lab, the home of one topic and its projects, in the terminal | Symphony, Stripe, Mastra Factory, OpenHands |
| **3. Schedule or event.** Work starts by itself, at a time or when something happens. | **Partly.** Each day, `sweep_step` in [oversight.py](../factory/core/oversight.py) queues checks of old sources in research. No outside event creates a task | Warp, Devin, GitHub, Cursor |
| **4. Agents propose work.** Agents suggest what to do next, not only how. | **Covered.** Agents write cards with ideas and review them. [`spawn_ready`](../factory/core/lifecycle.py) starts the accepted ones. Used for real studies | Symphony, Co-Scientist, AI Scientist-v2, EvoScientist |

[Sources for this group](COMPARISON-SOURCES.md#take-in-work)

## Plan and split

| Pattern | Vegapunk | Described by |
|---|---|---|
| **5. Planner and workers.** One agent splits the work, others do the parts. | **Covered.** In research the lab head plans. In software the design cuts the build into [work packages](SOFTWARE.md#stages) | Anthropic, Cursor, Factory, Gas City |
| **6. Path fixed in code.** A program sets the order of steps, not an agent. | **Covered.** Each team has fixed stages. A gate, a check by program ([`advance`](../factory/core/gates.py)), closes each one | Anthropic, Stripe, Mastra Factory, StrongDM |
| **7. Several tries, keep the best.** The same task runs more than once and one result wins. | **Missing.** Each task has one author at a time. Only ideas for studies compete | Anthropic, Co-Scientist, AI Scientist-v2 |

[Sources for this group](COMPARISON-SOURCES.md#plan-and-split)

## Run agents

| Pattern | Vegapunk | Described by |
|---|---|---|
| **8. Queue that survives a crash.** Tasks wait for each other, and lost ones start again. | **Covered.** A worker holds a task for 300 seconds and renews that. [`test_c11`](../tests/test_factory.py) lets three of these leases expire and finds each task in the queue again | Symphony, Gas City, OpenHands, StrongDM |
| **9. New agent for each task.** Each task gets an empty context and a written handover. | **Covered.** One task, one [run](CORE.md#the-life-of-one-task), then the agent ends. The ledger, one database of all tasks, runs and decisions, carries the handover | Anthropic, Factory, Cursor |
| **10. Many agents in one project.** Agents work at the same time on the same product. | **Left out on purpose.** One task at a time in each project, so that two agents never [write the same file](HOW-IT-WORKS.md#safeguards). Projects run side by side | Cursor, Gas Town, OpenHands, Stripe |
| **11. Choice of models.** Each role gets the model that fits, also from other vendors. | **Partly.** A team can name a Claude model for each kind of task (`model` in [runner.py](../factory/core/runner.py)). The included teams use one model for all. No other vendors yet | Gas City, Warp, OpenHands, StrongDM |
| **12. Teams that plug in.** Each kind of work has its own roles, steps and checks. | **Covered.** A team is a [folder](TEAMS.md). [`test_make`](../tests/test_teams.py) adds one and changes no core file. A few research parts [still sit in the core](CORE.md#where-the-line-is-not-clean-yet) | Gas City, Warp, Stripe, StrongDM |
| **13. Library of teams.** Teams or their parts are installed and updated as packages. | **Missing.** You copy a folder. There is no version and no update | Gas City, Warp, OpenHands, Tessl |
| **14. Time limit for a run.** An agent that takes too long is stopped. | **Covered.** Each kind of task has one. [`test_timeout`](../tests/test_e2e.py) lets a run go over it | GitHub, Symphony, OpenHands, StrongDM |
| **15. Project knowledge for agents.** The repository tells agents how it is built and what to respect. | **Partly.** Software agents read requirements, design and a survey of the computer in the repository. A file such as `AGENTS.md` is refused ([`protected`](../factory/core/runner.py)). **Stand-in only** | OpenAI, Stripe, Factory, Devin |

[Sources for this group](COMPARISON-SOURCES.md#run-agents)

## Isolate

| Pattern | Vegapunk | Described by |
|---|---|---|
| **16. Own copy of the files.** No agent works in the files of another. | **Covered.** Each run gets a [worktree](CORE.md#2-the-runner-prepares-a-place-to-work), a second working copy of the Git repository | Symphony, OpenHands, Stripe, Cursor |
| **17. Agent in a closed box.** The agent itself runs in a sandbox or a separate machine. | **Partly.** Builds, tests and scripts run in a [sandbox](CORE.md#the-parts). The agent does not, because it needs the network to reach the model. It has no shell | Stripe, Warp, Devin, GitHub |
| **18. Few rights, always checked.** A program allows or blocks each tool call. | **Covered.** The [guard](CORE.md#4-the-guard-looks-at-every-tool-call) checks tool, path and task. [`test_c10`](../tests/test_factory.py) tries forbidden writes | GitHub, Warp, Cursor, OpenHands |
| **19. Secrets and network closed.** Agents see no keys and reach only allowed addresses. | **Partly.** Agents get a short list of variables ([`ENV_ALLOW`](../factory/core/runner.py)), but their process holds the login of Claude. The sandbox has no network, except to install packages. Research agents can open the public web | GitHub, Stripe, Cursor, Warp |
| **20. Prepared work environments.** Tools and packages are ready before the agent starts. | **Partly.** Research has one [locked set of Python packages](INSTALL.md). Software installs its packages again for each build | Stripe, Devin, Warp, Mastra Factory |
| **21. Outside text is screened.** Text from outside is filtered or checked before an agent reads it. | **Missing.** Prompts say that such text is data, not orders. No program looks for planted orders | GitHub, Claude Code |

[Sources for this group](COMPARISON-SOURCES.md#isolate)

## Check

| Pattern | Vegapunk | Described by |
|---|---|---|
| **22. Programs decide first.** Tests, builds and linters must pass before anyone judges. | **Covered.** The runner [runs them itself](CORE.md#5-the-program-checks-the-result) and does not believe an agent's report | Stripe, OpenAI, OpenHands, Gas City |
| **23. Checks before the work.** What counts as done is fixed before the code is written. | **Covered.** In software one agent writes the tests, and the runner [freezes them](SOFTWARE.md#stages). **Stand-in only.** In research the [plan of the analysis](../factory/packs/research/README.md) comes before any result | Factory, Anthropic |
| **24. Tests hidden from the builder.** The builder cannot see how it will be judged. | **Partly.** [Experiments](../factory/packs/experiment/README.md) hide their graders. In software the builder can read and run all tests | StrongDM, Pulumi, BCG |
| **25. Separate reviewer.** Another agent judges the work. | **Covered.** [Most stages](CORE.md#reviews) have at least one | Anthropic, OpenHands, Factory, OpenAI |
| **26. Findings are checked too.** A second look sorts out wrong findings of a reviewer. | **Covered.** An [adjudicator](SOFTWARE.md#review), an agent that confirms or dismisses each finding, works in every software stage and at the end of a research study | Claude Code, Factory |
| **27. Reviewers are tested.** Somebody measures whether the reviewing agents are right. | **Partly.** [`scored.py`](../tests/seeded/scored.py) plants faults for two research roles. The faults are stated openly, and no score is published | The AI Scientist, Anthropic, Dash0 |
| **28. Repairs with a limit.** Failed work goes back, but not for ever. | **Covered.** [Rounds are counted](SOFTWARE.md#rounds). At the end you get a question | Stripe, Pulumi, OpenHands, Gas City |
| **29. Product used like a user.** An agent opens the running product and tries it. | **Partly.** The runner starts it and takes screenshots ([`screens`](../factory/packs/software/build.py)), which a reviewer reads. No agent clicks. **Stand-in only** | OpenAI, Anthropic, Factory, Cursor |
| **30. Copies of outside services.** Imitations of other companies' services, to test against. | **Missing.** Tests run without network, so the project must bring its own | StrongDM, Pulumi |
| **31. Claims linked to proof.** Each statement leads to the source or run behind it. | **Covered.** Numbers in a report come [from a recorded run](../factory/core/report.py), and typed digits fail. Software links requirements [to tests](SOFTWARE.md#traceability) | Kosmos, Anthropic, data-to-paper, BCG |

[Sources for this group](COMPARISON-SOURCES.md#check)

## Ask a human

| Pattern | Vegapunk | Described by |
|---|---|---|
| **32. Approval at set points.** A person approves the plan or the result. | **Partly.** You sign the plan of a [confirmatory study](CONFIRMATORY.md), whose question is fixed before the data is seen, and start experiments. Software asks only when a question is open | Warp, Cursor, Factory, Augment |
| **33. Help when stuck.** Agents stop and ask instead of guessing on. | **Covered.** Used-up rounds, broken rules and conflicts become [questions with choices](HIPS.md#when-a-question-arises). | Factory, Gas Town, OpenAI |
| **34. Risk decides who looks.** Small matters pass, large ones reach a person. | **Partly.** Each question has a [risk level](HIPS.md#risk-levels-who-may-decide-what). You set up to which level AI judges answer. At the start it is 0, so all come to you. Software only. **Stand-in only** | Dash0, Cursor, OpenHands, Gas Town |
| **35. Talk to a running agent.** You correct the course without starting again. | **Missing.** You can stop work or answer a question. A running agent hears nothing | Devin, Warp, Cursor, StrongDM |
| **36. Reach you where you are.** News and questions come by chat, mail or phone. | **Partly.** Software calls a command that you choose ([`push`](../factory/core/supervisor.py)). You cannot answer there. **Stand-in only** | Warp, Mastra Factory, Cursor, Gas Town |

**What Vegapunk adds: [interviews](INTERVIEWS.md).** We found no other factory that pauses a running project for a live interview with an expert and goes on only with the cards the expert confirmed (public sources, December 2026).

[Sources for this group](COMPARISON-SOURCES.md#ask-a-human)

## Merge and release

| Pattern | Vegapunk | Described by |
|---|---|---|
| **37. Pull request and your CI.** The result arrives where people already review code. | **Left out on purpose.** The factory [never pushes](HOW-IT-WORKS.md#safeguards), so that it does not act in the world | Stripe, Symphony, OpenHands, Warp |
| **38. One place that merges.** All changes go in at one point and are checked against the newest state. | **Covered.** Only the runner merges. [`test_c15`](../tests/test_factory.py) shows that it refuses if the main version has moved | Gas Town, OpenHands |
| **39. Merge without a human.** Work goes in although nobody has read it. | **Partly.** Yes, but only [into a local repository](CORE.md#6-the-change-goes-in). Nothing goes live | StrongDM, OpenHands, Dash0, OpenAI |
| **40. Return to a good state.** You can go back to the last version that worked. | **Partly.** Software saves each version that [passed every check](SOFTWARE.md#saved-versions). You can return to it when a project hangs. **Stand-in only** | Cursor, Claude Code, Anthropic |
| **41. Release in small steps.** A new version reaches few users first and can be taken back. | **Missing.** It brings nothing to users | LaunchDarkly, BCG |
| **42. Signals from production.** Errors in the live product become new tasks. | **Missing.** It runs no product, so no errors come back | Osmani, BCG, Devin, StackGen |

[Sources for this group](COMPARISON-SOURCES.md#merge-and-release)

## Watch and pay

| Pattern | Vegapunk | Described by |
|---|---|---|
| **43. Record and live view.** You can see each step, now and later. | **Covered.** [`trace.py`](../factory/core/trace.py) lists runs, calls and decisions, and a [web page](../cp/README.md) shows them, also with links to Langfuse | Gas City, Warp, Stripe, OpenHands |
| **44. Cost of each result.** You see what a run, a role and a finished result cost. | **Covered.** The page [Money](COSTS.md) shows the cost by lab, project, role, model and stage, and what became of it | Warp, Dash0, OpenHands, GitHub |
| **45. Limit on money.** Work stops when a sum is spent. | **Partly.** Built and tested, but most are [off until you set them](COSTS.md#cost-limits). An experiment, a handover and a project with several teams need one from the start | GitHub, Devin, Warp, Cursor |

[Sources for this group](COMPARISON-SOURCES.md#watch-and-pay)

## Learn and scale

| Pattern | Vegapunk | Described by |
|---|---|---|
| **46. Memory across projects.** What one project teaches is there for the next. | **Partly.** In research the lab head reads earlier results and your answers ([`owner_decisions`](../factory/packs/research/pack.py)). Software has nothing like it | EvoScientist, Devin, OpenHands, GitHub |
| **47. Factory improves itself.** Failures lead to changes of prompts and rules. | **Partly.** Failures start an audit ([`trigger`](../factory/core/meta.py)) that writes proposals. Research only, and we have no record of one that was applied | Warp, EvoScientist, BCG, Gas City |
| **48. Regular clean-up.** Agents remove waste and old text at set times. | **Missing.** Programs delete old backups and worktrees. No agent cleans the product | OpenAI, GitHub, Osmani |
| **49. Compare with a simpler setup.** The setup is measured against another one on the same tasks. | **Missing.** We have not measured that the factory beats one agent with good tests | Anthropic, Warp, GitHub |
| **50. Many machines.** Agents run in a cloud or on several computers. | **Missing.** [One Linux computer](INSTALL.md#what-you-need). Research can rent a [GPU for one script](RENTED-GPU.md), but no real machine was ever rented | Stripe, Cursor, Warp, OpenHands |
| **51. Many people, with rights.** A team shares the factory, and roles limit who may do what. | **Missing.** [One owner](../SECURITY.md), no accounts | Warp, Cursor, Devin |

[Sources for this group](COMPARISON-SOURCES.md#learn-and-scale)

## What it leaves out on purpose

- **Many agents in one project (10).** The price is time: a large project takes longer. If you need it: Gas City or Claude Code workflows.
- **Pull request and your CI (37).** You decide what leaves your computer. If you need it: push the finished repository yourself, or use OpenHands, Symphony or Warp.

## What is missing, and what to use instead

| Pattern | If you need it |
|---|---|
| Trackers and chat (2) | Mastra Factory, Symphony or OpenHands |
| Several tries, keep the best (7) | AI Scientist-v2 for experiments |
| Library of teams (13) | Gas City packs, or the registry of Tessl |
| Outside text is screened (21) | GitHub Agentic Workflows |
| Copies of outside services (30) | Let the project build them |
| Talk to a running agent (35) | Devin, Warp, or Claude Code itself |
| Release in small steps (41) | Your own release process, or a service such as LaunchDarkly |
| Signals from production (42) | Devin, or StackGen for operations |
| Regular clean-up (48) | GitHub Agentic Workflows |
| Compare with a simpler setup (49) | Try one agent with good tests first |
| Many machines (50) | Cursor, Warp or OpenHands |
| Many people, with rights (51) | Warp or Cursor |

Our documents say that Vegapunk is for one owner on one Linux machine. That is a scope, not a reason, so the last two count as missing.

## What is not proven

- **No comparison with a simpler setup.** Anthropic [published one](https://www.anthropic.com/research/harness-design-long-running-apps) for its own process: one agent took 20 minutes and 9 dollars, and the main feature was broken. The full process took 6 hours and 200 dollars, and worked.
- **The software team has built no real product.**
- **The second calculation has passed no study in full.** A second script repeats each analysis. Six of the seven [published studies](https://github.com/otherland223/emerald-works/tree/main/studies) had one. In each, some numbers differed or were not computed again, and the study says which.
- **No confirmatory study is finished.**
- **The guard holds agents only.** It does not stop a [program with your user rights](OPERATIONS.md#known-limits).

## What is not on the list

These parts of Vegapunk are not patterns by our rule, because we did not find two independent factories that describe them:

- **Locked tests.** The runner fails any change to a frozen test. Anthropic [tells its agents](https://www.anthropic.com/research/effective-harnesses-for-long-running-agents) not to edit tests, which is a rule in a prompt, not a lock. Factory writes tests first, and we found no statement that they are locked.
- **A second calculation.** Another agent writes its own analysis, and a program compares the numbers.
- **Overruling an AI judge later.** You can replace an answer that AI judges gave. We found none in the systems we read.
- **Plans signed with a key**, before held-back data opens. Similar work exists [in research](COMPARISON-SOURCES.md#related-work-on-research).

One core with plug-in teams is not new. Gas City has it, needs no Python for a new team, and has a registry.

## Factory or control room

[Dash0 AI SDLC](https://www.dash0.com/ai-sdlc), [formerly Darkplane](https://www.dash0.com/blog/beyond-observability), calls itself the control room for your AI software factory (read on 29 December 2026). It stands above your coding agents and does not replace them: it shows their cost by team, model and repository, links incidents to the change behind them, and its AutoMerge scores each pull request and can approve or merge it. Vegapunk decides how agents work. Dash0 reads Claude Code, which Vegapunk starts, but we have not tried them together. [LaunchDarkly](https://launchdarkly.com/blog/what-is-an-ai-software-factory/) stands at the release in the same way, and [StackGen](https://stackgen.com/) at operations.

## How the list was made

1. On 29 December 2026 we opened more than 100 pages: vendor documentation, engineering posts, open source repositories, pattern guides and papers.
2. A pattern counts when at least two independent sources describe or use it. Several pages of one company count as one.
3. We wrote the list from these pages. Then we looked for each pattern in our code and tests, not in our documentation.

**Where it can be wrong**

- AI agents of this project wrote and reviewed the list and the verdicts, and knew Vegapunk before they began. The people behind the other systems have not checked it.
- Most sources describe their own product. We ran none of them.
- We read English pages only, and most are about software. For papers we read mostly the summaries.
- We chose where one pattern ends and the next begins, and another cut gives other numbers.
- Patterns 24 and 30 are weak: Pulumi names StrongDM and BCG as examples, so the sources are not fully independent.

Something wrong or out of date? [Open an issue](https://github.com/otherland223/vegapunk/issues).
