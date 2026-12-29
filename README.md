<div align="center">

<img src="assets/vegapunk-icon.svg" width="120" alt="Vegapunk icon: a white egg, the core, with three team pods plugged into it">

# Vegapunk

**A modular factory for AI agent teams.**<br>
One core runs the work, the checks and your questions.<br>
Plug in a lab team for research, software or experiments, or build your own.

[![Tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/otherland223/vegapunk)](../../releases)
[![Requirements](https://img.shields.io/badge/requirements-StrictDoc-blue)](https://otherland223.github.io/vegapunk/requirements/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

</div>

Every team of AI agents needs the same things: a queue, safe places to work, checks, a record, a way to ask you. Vegapunk puts them in one **core**. A **team** is a folder that plugs into it and says who works, in which steps, and what has to be checked. Research, software and experiments are included.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/core-and-teams-phone.svg">
<img src="assets/core-and-teams.svg" width="900" alt="One solid core with four sockets. Three team modules of the same shape are plugged in and included today: research, software and experiments. A fourth module, your team, is ready for the open socket. You define its stages, roles, prompts, checks and limits. The core runs agents, guards them, requires checks, asks you, records everything and counts costs, the same for every team.">
</picture>
</p>

It runs on your own Linux machine with [Claude Code](https://code.claude.com/docs/en/overview). You give a team a short charter. A web page draws the factory as a house and shows what waits for you: each floor is a lab, each room is a stage, and the desk at the top is yours.

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-house-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-house-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-house-dark.png">
<img src="assets/page-house-light.png" width="820" alt="The house of the demo: a drawing of the whole factory. Each of five labs has a floor, and each stage of the work is a room. Projects stand in the room of their stage. Lines lead from ten projects to the desk of the owner at the top: five wait for an answer, five are being worked on.">
</picture>
</p>
<p align="center"><sub>From the demo. All projects are invented.</sub></p>

Program code makes this page from the ledger, the factory's database. No AI writes the counts, states and costs. Results, and some questions, are the words of the agents, and the page shows them as they are.

## Try the demo

It needs [Node](https://nodejs.org) 24.8 or later and Python 3.12 or later. No agent starts and nothing costs money.

```sh
git clone https://github.com/otherland223/vegapunk.git && cd vegapunk
node cp/demo/demo.ts        # then open http://demo.localhost:7499
```

You see 22 invented projects in five labs. A *lab* is one team at work on one field or product. Click a project, read a question, open a finished one. Your answers are not saved. Ctrl+C stops the demo and removes its data. If the port is in use, add `--port=8000` and open that one.

## Included teams

| Team | From | To | State today |
|---|---|---|---|
| [**Research**](factory/packs/research/README.md) | a question | a checked report on open data | Six studies are published in [Emerald Works](https://github.com/otherland223/emerald-works), all exploratory. No study with a plan signed in advance is finished |
| [**Software**](factory/packs/software/README.md) | a product brief | a tested release | Passes its whole life cycle in the tests, with a fake `claude`. No real product is released yet |
| [**Experiments**](factory/packs/experiment/README.md) | a design for a trial with AI agents | a graded data set | Pilots have run. No data set is exported yet. It works inside the research factory, and commands start its steps |

One real result, from [a study of the research team](https://github.com/otherland223/emerald-works/blob/main/studies/c39-agent-message-counts/SUMMARY.md): do AI agents of different vendors write different numbers of messages? On 24 benchmark problems, claude-sonnet-4 and o3 stayed within a factor of 1.5 of each other, averaged over two prompts. For a third model the two prompts did not agree. The study calls its own evidence weak.

The page of a lab shows how its team works: who does what, what is checked, and when you are asked.

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-plan-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-plan-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-plan-dark.png">
<img src="assets/page-plan-light.png" width="900" alt="The plan of a software lab. Its six stages stand side by side, from requirements to release. Each column says who works, which program check must pass, which other agents review, how many rounds there are and when the owner is asked. Four projects stand at their stage: one waits for the owner, two are released and one ended early. Arrows show to which earlier stages work can go back.">
</picture>
</p>

`bin/factory teams` lists the teams and their steps in the terminal. [Follow one requirement through the software team](docs/software-lab/trace.md), from the brief to the release.

## Risk levels: what agents may decide alone

Every question of an agent has a risk level. You set the line up to which AI judges may answer.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/risk-levels-phone.svg">
<img src="assets/risk-levels.svg" width="860" alt="Four risk levels, each with an example. 4, cannot be undone: delete data, spend money. 3, costly to undo: who may read private data. 2, can be undone: a default port. 1, small: how to read one sentence. The owner sets a line, here at 2, and decides above it. AI judges answer at and below it, in the software team only. A security question that an agent rated 1 is raised to 3 by the program. The owner can overrule the judges. With no line, the owner answers everything.">
</picture>
</p>

The program raises a level that is too low for the kind of question, and never lowers one. The record keeps both levels and every answer. With the line at 4, judges also answer what cannot be undone, except the questions that are always yours. Nobody has measured yet how often judges and owner agree. [The rules, the proof and the limits](docs/HIPS.md#risk-levels-who-may-decide-what).

## Your own team

A team is one folder. Copy the example, and the command line finds it. No file of the core changes, and a test proves that.

```sh
cp -r docs/examples/translation factory/packs/translation
bin/factory teams check
```

| In the folder | Says |
|---|---|
| `pack.py` | the steps, roles, checks and limits that the core runs, in Python |
| `prompts/` | what each agent is told |
| `team.toml` | the same team, described for people and for the web page |

For the included teams, tests compare the description with the code. [Make your own team, step by step](docs/TEAMS.md).

## What the core does

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/architecture-phone.svg">
<img src="assets/architecture.svg" width="900" alt="The whole system. You are at the top: a charter goes in through the terminal, and questions come to the web page and the terminal, where you can answer in both. In the middle stands one core with questions, runner, guard, checks and merge, which all write to the ledger. Research, software and experiment teams plug into the core from the left with the same connector, and a fourth place is open for your own team. On the right the core gives tasks to agents, runs code in a sandbox and merges into project repositories. Outside your machine are the Claude model, the web for research agents, and an optional trace export.">
</picture>
</p>

- **Runs agents.** A new agent for each task, with its own copy of the project and a list of files that it may write.
- **Guards them.** Every tool call is checked before it happens. Code runs in a sandbox.
- **Requires checks.** A step ends when its checks have passed. The program runs them and reads the result, so an agent cannot just say that the tests pass.
- **Asks you.** When a decision is yours or the rounds are used up, you get a question with choices.
- **Records everything.** Tasks, runs, reviews, decisions and costs stand in one database, the *ledger*. After a crash the work goes on from there.

It pushes and publishes nothing. But its agents use Claude Code, so what they read goes to Anthropic, and research agents search the web.

[The core in detail](docs/CORE.md) follows one task from the queue to the ledger. [Architecture](docs/ARCHITECTURE.md) explains the picture. A few research parts still live in the core folder, and [this list](docs/CORE.md#where-the-line-is-not-clean-yet) names them.

## When you are asked

A question to you is called a HIP (human interaction point). It says what happened, what you can choose, and, if the program has a basis for it, what it recommends.

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-question-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-question-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-question-dark.png">
<img src="assets/page-question-light.png" width="760" alt="A question of the demo, about a booking page for a sports club. Two tests still fail after two repairs: two members can book the same court in the same second, and the second one is not told. The answers are: one more round of repairs, which is recommended, go back to the tests, go back to the design, or stop the project. Each says what it does.">
</picture>
</p>

[Questions to you (HIPs)](docs/HIPS.md): every cause, what waits meanwhile, what an answer changes, and a complete example.

## Compared with other agent factories

| | Vegapunk | Gas City | EvoScientist | Claude Code alone |
|---|---|---|---|---|
| Comes ready for | research, software, partly experiments | software | research | software, web research |
| Your own team | yes, a folder with Python and prompts | yes, a folder without code | partly, skill files | yes, agent files and scripts |
| Agents at once in one project | one | 20 to 30 (Gas Town) | several, number not stated | 16 by default |
| A program checks each tool call | yes | not stated | partly, shell commands | optional |
| Tests locked before the code | yes, software | not stated | not stated | not stated |
| Another agent reviews | yes, most stages | yes | optional | optional |
| AI answers smaller questions | yes, software, you set the level | yes (Gas Town) | not stated | tool calls only |
| Several machines or cloud | no | yes | no | yes, cloud |
| Models from several vendors | no | yes | yes | no |
| Opens pull requests | no | yes | not stated | yes |

A core with plug-in teams is not new (Gas City has it), and neither are agents for research (EvoScientist). In the eight systems we compared, we did not find one core with a full team for research and one for software, or tests that are locked before the code is written. Vegapunk is small in scale, and we have not measured that it works better than one agent with good tests.

[All 51 features, eight other systems, with sources](docs/COMPARISON.md) (December 2026).

## Install

> [!IMPORTANT]
> This is an early version for one owner on one Linux machine, not a product. Expect changes in commands and files. Real runs use your Claude account. **There is no spending limit until you [set one](docs/OPERATIONS.md#cost-limits).**

It needs Linux with systemd, Python, Node, bubblewrap and Claude Code. [Install it step by step](docs/INSTALL.md), then [start your first software lab](docs/INSTALL.md#first-steps-with-a-software-lab).

## Docs

**Start here:** [How it works](docs/HOW-IT-WORKS.md) · [Architecture](docs/ARCHITECTURE.md) · [The core](docs/CORE.md) · [Teams](docs/TEAMS.md) · [Questions to you (HIPs)](docs/HIPS.md) · [Install](docs/INSTALL.md) · [The web page](cp/README.md) · [Comparison](docs/COMPARISON.md)

**Reference:** [Rented GPU and hosting](docs/RENTED-GPU.md) · [Running the research factory](docs/OPERATIONS.md) · [Software factory](docs/SOFTWARE.md) · [Confirmatory studies](docs/CONFIRMATORY.md) · [Safety of long runs](docs/HARDENING.md) · [Checkpoints](docs/CHECKPOINTS.md) · [Daily oversight](docs/OVERSIGHT.md) · [Views](cp/views/README.md) · [Development](docs/DEVELOPMENT.md) · [Requirements](https://otherland223.github.io/vegapunk/requirements/) · [Changes](CHANGELOG.md) · [Security](SECURITY.md)

## How it was made

One person set the goals, made the decisions and tested. AI agents (Claude Code) wrote the code, the requirements and this page.

Licence: [MIT](LICENSE). The control plane brings a copy of Mermaid with [its own MIT licence](cp/static/vendor/MERMAID-LICENSE.txt) and the font Bricolage Grotesque under the [Open Font License](cp/static/fonts/bricolage-grotesque-OFL.txt), and the project page uses Space Grotesk under [the same licence](cp/static/fonts/space-grotesk-OFL.txt).
