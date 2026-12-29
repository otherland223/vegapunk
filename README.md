<div align="center">

<img src="assets/vegapunk-icon.svg" width="120" alt="Vegapunk icon: a white egg, the core, with three team pods plugged into it">

# Vegapunk

**AI agents do the work. Code and other agents check it. You decide when they are stuck.**

[![Tests](../../actions/workflows/tests.yml/badge.svg)](../../actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/otherland223/vegapunk)](../../releases)
[![Requirements](https://img.shields.io/badge/requirements-StrictDoc-blue)](https://otherland223.github.io/vegapunk/requirements/)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

</div>

Give an AI agent a long job and it will tell you that it is done. Whether that is true, you have to find out yourself.

Vegapunk is a small factory for such jobs on your own Linux machine. It cuts the work into short tasks and gives each one to a fresh agent. No agent may declare its own work finished: a program runs the checks, and at most stages another agent reviews. When they cannot agree, you get a short question with choices.

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/page-overview-dark.png">
<img src="assets/page-overview-light.png" width="900" alt="The overview page of the demo. A house in cross-section has one floor for each lab and one room for each stage. Lines lead from ten projects to the desk of the owner. Beside it are the five questions that wait, and the chosen one: give the project Moss in the dark four more rounds, or stop it.">
</picture>
</p>
<p align="center"><sub>The web page of the factory with the data of the demo. All projects in it are invented.</sub></p>

**What it has caught.** In [one published study](https://github.com/otherland223/emerald-works/blob/main/studies/b22-new-id-mood-prediction/SUMMARY.md), about predicting how happy people say they are, a second agent wrote its own analysis from the same plan and got 0.6180 for the main number. The first script had 0.6228. They had read one rule of the plan differently: which play counts as the first of a person. Two AI agents settled the rule from the plan, and the main number became 0.6180 before the report. The change is small and the conclusion stayed the same. 63 of 512 key numbers still differ, and the study says so.

**What it has made so far.** Six of the exploratory studies in [Emerald Works](https://github.com/otherland223/emerald-works), each with its open limits. (The seventh study there ran outside the factory.) The software team has not released a real project yet.

## Try the demo

It needs [Node](https://nodejs.org) 24.8 or later and Python 3.12 or later. No agent starts and nothing costs money.

```sh
git clone https://github.com/otherland223/vegapunk.git && cd vegapunk
node cp/demo/demo.ts        # then open http://demo.localhost:7499
```

You see the page above with 22 invented projects in five labs. Click a project, read a question, open a finished one. Your answers are not saved. Ctrl+C stops the demo and removes its data. If the port is in use, add `--port=8000` and open that one.

## The idea

- **Short tasks.** A new agent for each task, with a list of files that it may write.
- **Checks in code.** An agent cannot say "the tests pass". The program runs them and reads the result.
- **Review by other agents.** They can send work back. These are AI reviews, not peer review.
- **Limits.** Rounds are counted. When they are used up, you are asked.
- **A record of everything.** Tasks, runs, reviews, decisions and costs stand in one database, the *ledger*. A crash loses at most the tasks that were running.
- **No publishing.** The factory pushes and publishes nothing. But its agents use Claude Code, so what they read goes to Anthropic, and research agents search the web.

None of this depends on the kind of work. So there is one **core**, and **teams** plug into it:

<p align="center">
<img src="assets/core-and-labs.svg" width="900" alt="The core holds the ledger, the program that starts agents, the guard and sandbox, the checks, and the questions to the owner. The research, software and experiment teams plug into it, and a new team can plug in the same way.">
</p>

| Team | Makes | State |
|---|---|---|
| **Research** | Studies on open data, from the question to a checked report | Exploratory studies are finished and published. No confirmatory study (plan signed before the held-back data opens) is finished |
| **Software** | A program from a product brief: requirements, design, tests, build, check, release | Passes its whole life cycle in the tests with a fake `claude`. [One requirement followed to the release](docs/software-lab/trace.md) |
| **Experiments** | Controlled trials with AI agents, graded by hidden tests | Pilots have run. No data set has been exported |

A *lab* is one team at work on one field or product. You write its short charter, and it proposes projects. [What the core gives, what a team brings, and where the line is not clean yet](docs/HOW-IT-WORKS.md#what-the-core-gives-and-what-a-team-brings).

## What you do

You write the charter, and you answer questions. In the research and experiment teams each one says what happened, what every choice does, and what happens if you do nothing:

<p align="center">
<picture>
<source media="(prefers-color-scheme: dark)" srcset="assets/page-question-dark.png">
<img src="assets/page-question-light.png" width="460" alt="A question of the demo. Four reviews in a row asked for changes at the analysis. The choices are: allow four more rounds, which is recommended and costs about 4 dollars a round, or stop the project, which keeps all records. If you do nothing, the study waits.">
</picture>
</p>

We call such a question a HIP, a human interaction point. In a software lab you set how important a question must be to reach you, and a panel of AI judges answers the others. You can overrule every answer. [How questions reach you](docs/HIPS.md).

[The page itself](cp/README.md) has no dependencies and shows every project, run, cost and report. Its drawing can be changed too: 14 come with it, and [a new one is a folder with one file](cp/views/README.md).

## How it works

<p align="center">
<img src="assets/how-it-works.svg" width="900" alt="A lab writes cards. A review accepts some. Each accepted card becomes a project with its own git repo. Its stages write to the ledger. An open question becomes a HIP. In software labs a judge panel answers the less important ones, and the owner answers the rest. The answer goes back to the stages.">
</p>

[The rules, and what stops which fault](docs/HOW-IT-WORKS.md). For software, [eleven AI roles](docs/software-lab/README.md#the-team) build one product, and none of them checks its own work.

## Compared with other agent factories

Most of this is the usual pattern: small tasks, isolated agents, checks in code, a separate reviewer, a person at the gate. The research team combines four more parts:

- **A second calculation.** Another agent writes its own analysis without seeing the first results. In exploratory studies its script may use some intermediate files of the first one.
- **Numbers that can be traced.** A result typed in digits fails the build.
- **Signed plans.** In a confirmatory study, held-back data opens only after you sign the plan.
- **A test for the reviewers.** Texts with planted faults can measure hits and false alarms. No score is published yet.

None of these ideas is new. Clinical trials calculate twice, and other research agents trace numbers or fix plans first. What is offered here is the combination, in code that you can read. We have not measured that it gives better results than one agent with good tests.

[The full comparison](docs/COMPARISON.md): nine sources (fourteen pages), building block by building block, related work, and what is not proven.

## Install

> [!IMPORTANT]
> This is an early version for one owner on one Linux machine, not a product. Expect sharp edges, and changes in commands and files. Real runs use your Claude account. **There is no spending limit until you [set one](docs/OPERATIONS.md#cost-limits).**

You need Linux with systemd user units. On Ubuntu 24.04, first the system packages and Node:

```sh
sudo apt update && sudo apt install -y git curl python3 openssh-client poppler-utils
curl -fsSL https://deb.nodesource.com/setup_24.x | sudo -E bash - && sudo apt install -y nodejs
```

Then the repository (skip the first line if you are in its folder), a newer bubblewrap for the sandbox, uv, and Claude Code in the version that the factory was tested with:

```sh
git clone https://github.com/otherland223/vegapunk.git && cd vegapunk
docs/ubuntu/bubblewrap.sh
curl -LsSf https://astral.sh/uv/install.sh | sh
curl -fsSL https://claude.ai/install.sh | bash -s "$(sed -n 's/^CLAUDE_VERSION = "\([0-9.]*\)".*/\1/p' factory/core/runner.py)"
mkdir -p ~/.local/bin && ln -s "$PWD/bin/factory" "$PWD/bin/factory-sw" "$PWD/cp/factory-cp" ~/.local/bin/
```

Open a new terminal, so that `~/.local/bin` is on your `PATH`. Start `claude` once to log in. Then:

```sh
factory --version
factory env                # research team: builds the analysis environment (about 350 MB on disk)
factory selfcheck --quick  # says what is missing
```

Claude Code updates itself, and the factory refuses a version that it was not tested with. [Keep the tested version](docs/INSTALL.md) before you start real work. The same page has other systems, the services and what the software team needs in addition.

## First steps with a software lab

The software team also needs StrictDoc and a headless Chromium ([two commands](docs/INSTALL.md#for-the-software-team)). The third line below starts real agents:

```sh
factory-sw lab labT --title "Lab T" --charter-file labs/example-charter.md --judge-level 2
factory-sw view points      # the questions that wait for you
factory-sw pilot            # works until everything is done or waits for you
factory-sw answer RECORD "OPTION" --writer owner:cli --source terminal   # both stand in the list of questions
cat "$(factory-sw digest)"  # what happened, what it cost, what was decided for you
```

The [example charter](labs/example-charter.md) asks for Tool Shelf, the small service of the [walk through](docs/software-lab/README.md).

## Docs

**Start here:** [How it works](docs/HOW-IT-WORKS.md) · [Questions to you](docs/HIPS.md) · [Install](docs/INSTALL.md) · [The software lab, step by step](docs/software-lab/README.md) · [The web page](cp/README.md) · [Comparison](docs/COMPARISON.md)

**Reference:** [Running the research factory](docs/OPERATIONS.md) · [Software factory](docs/SOFTWARE.md) · [Confirmatory studies](docs/CONFIRMATORY.md) · [Safety of long runs](docs/HARDENING.md) · [Checkpoints](docs/CHECKPOINTS.md) · [Daily oversight](docs/OVERSIGHT.md) · [Views](cp/views/README.md) · [Development](docs/DEVELOPMENT.md) · [Requirements](https://otherland223.github.io/vegapunk/requirements/) · [Changes](CHANGELOG.md) · [Security](SECURITY.md)

## How it was made

One person, the PI, set the goals, made the decisions and tested. AI agents (Claude Code) wrote the code, the requirements and this page. Before publication, AI reviewers read it in seven rounds. They found, among other things, that this page said "nothing leaves the machine", which was false, and that a very slow name server could get a web request past the guard. Both are repaired.

Licence: [MIT](LICENSE). The control plane brings a copy of Mermaid with [its own MIT licence](cp/static/vendor/MERMAID-LICENSE.txt) and the font Space Grotesk under the [Open Font License](cp/static/fonts/space-grotesk-OFL.txt).
