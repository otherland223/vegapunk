# How it works

Vegapunk is one core and the teams that plug into it. The core runs the work and keeps the record. A team says what the work is.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/architecture-phone.svg">
<img src="../assets/architecture.svg" width="900" alt="The whole system. You are at the top: a charter goes in through the terminal, and questions come to the web page and the terminal, where you can answer in both. Experts whom a team invites give interviews on a web page. In the middle stands one core that asks people for decisions and interviews, with runner, guard, checks and merge, which all write to the ledger. Discovery, research, software and experiment teams plug into the core from the left with the same connector, and a fifth place is open for your own team. On the right the core gives tasks to agents, runs code in a sandbox and merges into project repositories. Outside your machine are the Claude model, the web for discovery and research agents, and an optional trace export.">
</picture>
</p>

Red concerns you. Green is where agents work. Dashed parts are optional. [What each part of the core does](CORE.md).

## From a charter to a result

1. You write a **charter** in the terminal: a short text that says what a lab is for. A lab is one team at work on one field.
2. The lab writes **cards**. Each card is an idea for a study or a program. Others review them.
3. An accepted card becomes a **project** with its own git repository: one study or one program.
4. The project goes through the **stages** of its team. For software these are requirements, design, tests, build, verify and release.
5. At the end you get a report or a program. Nothing is published.

When the agents cannot go on, or a decision is yours, you get a [question with choices](HIPS.md). In the software team, AI judges may answer those with a low [risk level](HIPS.md#risk-levels-who-may-decide-what). When knowledge is missing, a team invites [an expert](INTERVIEWS.md).

## The loop of a stage

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/stage-loop-phone.svg">
<img src="../assets/stage-loop.svg" width="720" alt="An agent works. The program runs the checks. Other agents review the work. Work that is accepted goes to the next stage. Failed or revised work starts a new round while rounds are left. When none is left, the owner gets a question.">
</picture>
</p>

Most stages follow this loop. The team sets the checks, the reviewers and the number of rounds. Some stages differ: in the software team's verify stage the check comes first, and the research team has no reviewer for data access and writing.

## An example from a real study

In [a study on predicting how happy people say they are](https://github.com/otherland223/emerald-works/blob/main/studies/b22-new-id-mood-prediction/SUMMARY.md), a second agent wrote its own analysis from the same plan. It got 0.6180 for the main number, and the first script had 0.6228. They had read one rule of the plan differently: which play counts as the first of a person. Two AI agents settled the rule from the plan, and the main number became 0.6180 before the report. The conclusion stayed the same. 63 of 512 key numbers still differ, and the study says so.

## What the core gives and what a team brings

| The core gives every team | A team brings |
|---|---|
| The queue, the ledger, and new tries after a failure | Its stages, and what each one needs |
| Agents in short runs, each in its own copy of the project | Its roles, with a prompt for each |
| A guard on every tool call, and a sandbox for code | The files and tools that each role may use |
| Gates that count only recorded results | The checks behind each gate |
| [Questions to you (HIPs)](HIPS.md), and your answers carried out | The situations in which it asks |
| [Interviews with experts](INTERVIEWS.md) | Who may ask, and who reads the answers |
| Costs, digest, backup and the web page | Its limits for rounds, and its own tools |

[Each part in detail](INTERFACE.md), [the exact contract](CORE.md#what-the-core-asks-from-a-team), and [where the line is not clean yet](CORE.md#where-the-line-is-not-clean-yet).

Four teams are included: research, software, discovery and experiments. Research and experiments share one ledger, software and discovery have one each. A [project](PROJECTS.md) can go through several teams: the core locks the result of one, asks you, and gives it to the next. This has run in the tests only.

## What runs where

- **An agent** is one short run of Claude Code for one task. It works in its own *git worktree*, a separate copy of the project files.
- **Code that agents wrote** runs in the *sandbox*, a closed box made with bubblewrap. Its network is off, except while a software build installs its packages.
- **Tasks without an agent**, such as a build, a test run or a download, are code that the runner starts.
- **Trials** of the experiment team are different: the agent under test runs inside the sandbox and reaches the model through a [proxy that counts its use](../factory/packs/experiment/proxy.py).
- **The pilot** (`factory pilot`) starts one worker for each project with waiting tasks. For the software team a supervisor looks every five minutes and restarts work that stopped. For the research ledger a [daily job](OPERATIONS.md#daily-oversight) makes a backup, checks the ledger and writes a report.
- **Outside your machine** are the Claude model, the web for three research roles and four discovery roles, and a trace server if you set one. [All that leaves the machine](OPERATIONS.md#what-leaves-the-machine).

## Safeguards

| What could go wrong | What stops it |
|---|---|
| An agent runs a command that it should not | Worker agents have no shell. The guard checks every tool call. Agents that are the subject of an experiment get a shell, inside the sandbox only. |
| Two agents write the same file | Inside a project, one task runs at a time. In a software project, the work packages also have separate files. |
| Tests are bent to fit the code | In a software project the tests are written first and then frozen. The runner fails any change to a frozen file. |
| "It works" without proof | Results come from tools: test reports, the build, a start of the real service, screenshots. |
| Code escapes its box | Builds, tests and analyses run in a sandbox without your home folder. The network is off except for installs. |
| A loop never ends | Rounds are counted. When they are used up, a question is raised. |
| A reviewer waves things through | In the software team, an ACCEPT with an open blocker, or one that names no check, is refused. |
| The factory acts in the world | It never pushes or publishes, and installs nothing on your system. Agents do use Claude Code, and research agents use the web: [what leaves the machine](OPERATIONS.md#what-leaves-the-machine). |
| A report states a number that no analysis gave | The writer puts in markers, and the program fills in the numbers. A typed digit fails the report. Number words are not checked. |
| A signed study is changed after the fact | You sign the plan with your key, and the held-back data opens after that. A new factory refuses these studies until you run `factory lift-hold` ([what is still open](CONFIRMATORY.md#the-hold)). |

These safeguards hold agents. They do not hold a program with your user rights ([what is not protected](../SECURITY.md#what-it-does-not-protect-against)).
