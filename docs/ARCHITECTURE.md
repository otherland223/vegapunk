# Architecture

One core runs the work. Teams plug into it. You stand at the top, and the ledger keeps the record.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/architecture-phone.svg">
<img src="../assets/architecture.svg" width="900" alt="The whole system. You are at the top: a charter goes in through the terminal, and questions come to the web page and the terminal, where you can answer in both. In the middle stands one core with questions, runner, guard, checks and merge, which all write to the ledger. Discovery, research, software and experiment teams plug into the core from the left with the same connector, and a fifth place is open for your own team. On the right the core gives tasks to agents, runs code in a sandbox and merges into project repositories. Outside your machine are the Claude model, the web for discovery and research agents, and an optional trace export.">
</picture>
</p>

Red is what concerns you. Green is where agents work. Dashed parts are there only if you add them.

## From top to bottom

**You.** You write a charter: a short text that says what a lab, one team at work on one field or product, is for. Later you answer questions. A question that needs a person is a *HIP*, a [human interaction point](HIPS.md).

**Terminal and web page.** The terminal command is `factory` ([`cli.py`](../factory/cli.py)), or `factory-sw` for the software team. The [web page](../cp/README.md) opens the ledger read-only. To change something, it runs a `factory` command from a [fixed list](../cp/lib/factory.ts). You can answer questions in both places, but a lab and its charter are made in the terminal.

**The core.** It knows how to run work, not what the work is about.

| Part | What it does | Code |
|---|---|---|
| Questions | Stores each question with its options and applies the answer. A panel of AI judges may answer less important ones, if you allow it. Only the software team uses the panel so far | [`points.py`](../factory/core/points.py), [`hips.py`](../factory/core/hips.py) |
| Runner | Takes the next task from the ledger, starts one agent for it, reads the result and records it | [`runner.py`](../factory/core/runner.py) |
| Guard | Sees each tool call of an agent before it happens, and blocks it outside the files and tools of the task | [`guard.py`](../factory/core/hooks/guard.py) |
| Checks | Test each result in code. A gate opens the next stage only when the needed records are in the ledger | [`gates.py`](../factory/core/gates.py), [`sandbox.py`](../factory/core/sandbox.py) |
| Merge | Puts the files of a passed run into the project repository, fast-forward only | `merge` in [`runner.py`](../factory/core/runner.py) |
| Ledger | One SQLite file with all tasks, runs, records, decisions and costs | [`db.py`](../factory/core/db.py) |

**The teams.** A team is a folder with its stages, roles, prompts, checks and limits. The runner calls every team through the same functions, for example `build_prompt`, `check_output` and `ingest`. Three are included: [research](../factory/packs/research/pack.py), [software](../factory/packs/software/pack.py) and [experiments](../factory/packs/experiment/pack.py). How to [add your own](TEAMS.md#make-your-own-team).

**Doing the work.** An agent is one short run of Claude Code. It works in its own *git worktree*, a separate copy of the project files, and stops after one task. Code that agents wrote runs in the *sandbox*, a closed box made with bubblewrap. Its network is off, except while a software build installs its packages. Each project has its own git repository.

**Outside your machine.** Agents send their prompts and the files they read to Anthropic. Three research roles also search the web. If you set a trace server, the runner sends it a summary of each run ([`langfuse_sync.py`](../factory/core/langfuse_sync.py)). [All that leaves the machine](OPERATIONS.md#what-leaves-the-machine).

## How a task runs

[The core in detail](CORE.md#the-life-of-one-task) follows one task from the queue to the ledger. Some tasks need no agent, such as a build, a test run or a download. The runner starts its own code for them, with the same record at the end ([`runner_task.py`](../factory/core/runner_task.py)).

## What the picture leaves out

- **What keeps it running.** The *pilot* (`factory pilot`) starts one worker for each project with waiting tasks. For the software team, a [supervisor](../factory/core/supervisor.py) looks every five minutes, restarts work that stopped and tells you about open questions. For the research ledger, a [daily job](../factory/core/oversight.py) makes a backup, audits the ledger and writes a [digest](../factory/core/digest.py). They are [systemd units](../systemd).
- **Two ledgers.** Software keeps its own state folder and ledger. Research and experiments share one. Each has the same form, and one web page can show both.
- **Downloads by the runner.** Datasets and packages are fetched by the runner's code, not by agents ([`data.py`](../factory/core/data.py)).
- **Trials.** In the experiment team, the agent under test runs inside the sandbox and reaches the model through a [proxy that counts its use](../factory/packs/experiment/proxy.py).
- **Direct sandbox use.** The software agent that writes the code has one tool that runs the frozen tests in the sandbox ([`selfrun.py`](../factory/packs/software/selfrun.py)). Only the runner's own run counts.
- **Parts in the wrong place.** The [data store](../factory/core/data.py), the [analysis runner](../factory/core/analysis.py) and the [report builder](../factory/core/report.py) are in the core folder, but only research uses them. [More on this](CORE.md#where-the-line-is-not-clean-yet).
