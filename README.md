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

Every team of AI agents needs the same things: a queue, safe places to work, checks, a record, and a way to ask you. In Vegapunk the **core** gives them to every team. A **team** is a folder that says who works, in which stages, and what is checked.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/core-and-teams-phone.svg">
<img src="assets/core-and-teams.svg" width="900" alt="One solid core with five sockets. Four team modules of the same shape are plugged in and included today: discovery, research, software and experiments. A fifth module, your team, is ready for the open socket. You define its stages, roles, prompts, checks and limits. The core runs agents, guards them, requires checks, asks you, records everything and counts costs, the same for every team.">
</picture>
</p>

It runs on your own Linux machine. Every agent is a run of [Claude Code](https://code.claude.com/docs/en/overview). [Other harnesses and models are planned](#roadmap).

You give a team a short text, the *charter*. A web page shows what waits for you and at which stage each project stands.

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-overview-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-overview-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-overview-dark.png">
<img src="assets/page-overview-light.png" width="900" alt="The start page of the demo. On the left, seven questions wait for the owner, sorted by risk level. The first is open: a security lab wants to talk to an expert about key storage, and the owner can invite one, answer it alone or go on without. On the right, six labs in six colours. Each project is a line that ends in the stage where it stands, with its state and its cost.">
</picture>
</p>
<p align="center"><sub>From the demo. All projects are invented.</sub></p>

Counts, states and costs come from the database. Results and some questions are the words of the agents.

## Try the demo

It needs [Node](https://nodejs.org) 24.8 or later and Python 3.12 or later. No agent starts and nothing costs money.

```sh
git clone https://github.com/otherland223/vegapunk.git && cd vegapunk
node cp/demo/demo.ts        # then open http://demo.localhost:7499
```

A *lab* is one team at work on one field or product. All projects are invented, and answers are not saved. If the port is in use, add `--port=8000`.

## Included teams

- [**Research**](factory/packs/research/README.md): from a question to a checked report on open data.<br>
  *State:* seven exploratory studies are published in [Emerald Works](https://github.com/otherland223/emerald-works), one of them ran outside its stages. No study with a plan signed in advance is finished.
- [**Software**](factory/packs/software/README.md): from a product brief to a tested release.<br>
  *State:* runs from start to end in the tests, with a fake `claude`. No real product is released yet.
- [**Discovery**](factory/packs/discovery/README.md): from an idea to a brief that says whether to build it.<br>
  *State:* runs from start to end in the tests, with a fake `claude`. No real study is published yet.
- [**Experiments**](factory/packs/experiment/README.md): from a design for a trial with AI agents to a graded data set.<br>
  *State:* pilots have run. No data set is exported yet. It works inside the research factory, and commands start its stages.

A *project* can go through several teams: discovery writes the brief, you decide, software builds. So far [only in tests](docs/PROJECTS.md).

The page of a lab shows who does what, what is checked, and when you are asked:

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-plan-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-plan-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-plan-dark.png">
<img src="assets/page-plan-light.png" width="900" alt="The plan of a software lab with its six stages, from requirements to release. A booking page stands at build and waits for the owner. Below stand who works at each stage, which program check must pass and to which earlier stages the work can go back. Two projects are released, one ended early at design.">
</picture>
</p>

[Follow one requirement through the software team](docs/software-lab/trace.md), from the brief to the release.

## What the core does

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/people-phone.svg">
<img src="assets/people.svg" width="900" alt="A plan of a building. On the left are the teams, which work alone. In the middle stands the core as a thick wall. On the right are the people. The wall has two openings. The first is a counter for a decision: a question with choices, answered with one click. The owner sets a line on the risk from 1 to 4. AI judges may answer up to it, for the software team only. The second is a room for an interview: an AI interviewer that knows the project talks with an expert whom the team invited from the owner's list, or with the owner. Only confirmed cards go back to the team: decisions with reasons, warnings, open points. The work that needs the answer waits, other work goes on.">
</picture>
</p>

- **Runs agents.** Each task gets a new agent, a copy of the project and a list of files that it may write.
- **Guards them.** Code that agents write runs in a sandbox. The agent itself has no shell, and a guard checks each of its tool calls.
- **Requires checks.** In research, software and discovery a stage ends when its checks have passed. The program runs them, so an agent cannot just say that the tests pass.
- **Asks people.** You get a question with choices. When knowledge is missing, the team [invites an expert](#a-team-can-invite-an-expert) by itself.
- **Records everything** in one database, the *ledger*: tasks, runs, reviews, decisions and costs. After a crash the work goes on from there. If you use [Langfuse](https://langfuse.com), each run [can also go there](docs/OPERATIONS.md#what-leaves-the-machine), with its tokens and costs.

It pushes and publishes nothing. But what its agents read goes to Anthropic, and research and discovery agents search the web.

## Risk levels: what agents may decide alone

A question to you is called a HIP (human interaction point). Each has a risk level. In the software team, AI judges may answer up to a line that you set. At the start you answer everything.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="assets/risk-levels-phone.svg">
<img src="assets/risk-levels.svg" width="860" alt="Four risk levels, each with an example. 4, cannot be undone: delete data, spend money. 3, costly to undo: who may read private data. 2, can be undone: a default port. 1, small: how to read one sentence. The owner sets a line, here at 2, and decides above it. AI judges answer at and below it, in the software team only. A security question that an agent rated 1 is raised to 3 by the program. The owner can overrule the judges. With no line, the owner answers everything.">
</picture>
</p>

The program raises a level that is too low for the kind of question, and never lowers one. **How often judges and owner agree is not measured, and no hit rate of the AI reviewers is published yet.** [The rules, the proof and the limits](docs/HIPS.md#risk-levels-who-may-decide-what).

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-question-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-question-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-question-dark.png">
<img src="assets/page-question-light.png" width="760" alt="A question of the demo, about a booking page for a microscope. 63 of 65 tests pass. Two still fail: two researchers can book the same hour in the same second, and the second one is not told. The risk level is 3 of 4, costly to undo. One more round of repairs is recommended.">
</picture>
</p>

## A team can invite an expert

For knowledge that stands in no document, the team invites a person from a list that you made once. An AI interviewer that knows the project asks in the browser. Work that needs the answer waits, the rest goes on.

This is part of the core. Any team can use it with [two lines](docs/INTERFACE.md#interviews-with-experts).

<p align="center">
<picture>
<source media="(max-width: 600px) and (prefers-color-scheme: dark)" srcset="assets/page-interview-phone-dark.png">
<source media="(max-width: 600px)" srcset="assets/page-interview-phone-light.png">
<source media="(prefers-color-scheme: dark)" srcset="assets/page-interview-dark.png">
<img src="assets/page-interview-light.png" width="900" alt="The interview page with an invented talk about a crypto module. On the left the talk: the expert has answered two questions, and the open question asks what they would change in a table. On the right the design file of the team, with that table marked. Below the question is the field for the answer, with buttons such as I do not know and Wrong question.">
</picture>
</p>
<p align="center"><sub>An invented talk about a crypto module.</sub></p>

Only what the expert confirms reaches the team. We found [no other factory](docs/COMPARISON.md#ask-a-human) that does this. **No project has used it with a human expert yet.** [How interviews work](docs/INTERVIEWS.md).

## Your own team

Copy the example folder, and the command line finds it. The core does not change, and a test proves that.

```sh
cp -r docs/examples/translation factory/packs/translation
bin/factory teams check
```

`pack.py` holds the stages, roles, checks and limits, `prompts/` what each agent is told, and `team.toml` describes the team for people and the web page. [Make your own team](docs/TEAMS.md).

## Compared with others

| | Vegapunk | Gas City | Claude Code alone |
|---|---|---|---|
| Comes ready for | research, software, partly experiments | software | software, web research |
| Your own team | a folder with Python and prompts | a folder without code | agent files and scripts |
| Agents at once in one project | one | 20 to 30 (Gas Town) | 16 by default |
| A program checks each tool call | yes | not stated | optional |
| Tests locked before the code | yes, software | not stated | not stated |
| Another agent reviews | yes, most stages | yes | optional |
| Models from several vendors | no, planned | yes | no |
| Several machines or cloud | no | yes | yes, cloud |
| Opens pull requests | no | yes | yes |

None of the eight compared systems documents both a full research team and a full software team on one core. **Whether Vegapunk works better than one agent with good tests is not measured.** [51 factory patterns: 20 covered, 17 partly, 14 not](docs/COMPARISON.md).

## Install

> [!IMPORTANT]
> This is an early version for one owner on one Linux machine. Commands and files will change. Runs use your Claude account, and **there is no spending limit until you set one.**

- **What a run costs:** the reports of six published studies give 39 to 159 USD for each, at list price. No real software project has a known total.
- **Set a limit first.** After `export FACTORY_DAILY_USD=20`, this terminal starts no new task once a day has cost 20 USD. [Limits for services, labs and projects](docs/COSTS.md#cost-limits).

It needs Linux with systemd, Python, Node, bubblewrap and Claude Code. [Install it](docs/INSTALL.md), then [start a first software lab](docs/INSTALL.md#first-steps-with-a-software-lab).

## Roadmap

Planned, without dates. None of it exists today.

- **Any harness, any model.** Planned is a plug for harnesses: a role names its harness and its model. OpenCode is the first candidate, for reviewers that only read, so author and reviewer can come from different makers.
- **A first real project over two teams:** discovery, then software.
- **Does it hold later?** A check some weeks after each release.
- **Judges against the owner.** How often do they agree?
- **One well prepared agent on the same task,** to see if a factory pays off.
- **Parallel teams and a way back between teams.**

## Docs

[How it works](docs/HOW-IT-WORKS.md) · [The core](docs/CORE.md) · [Questions to you](docs/HIPS.md) · [Interviews](docs/INTERVIEWS.md) · [Costs](docs/COSTS.md) · [Teams](docs/TEAMS.md) · [Install](docs/INSTALL.md) · **[All pages](docs/README.md)**

## How it was made

One person set the goals, made the decisions and tested. AI agents (Claude Code) wrote the code, the requirements and this page.

Licence: [MIT](LICENSE). The control plane brings a copy of Mermaid with [its own MIT licence](cp/static/vendor/MERMAID-LICENSE.txt) and the font [Bricolage Grotesque](cp/static/fonts/bricolage-grotesque-OFL.txt), Open Font License.
