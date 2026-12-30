# What the core does

The core is the program in [`factory/core/`](../factory/core). It starts AI agents, limits what they can touch, checks what they return, and records it. A [**team**](TEAMS.md) tells it which tasks exist and what counts as good.

See also [the whole system in one picture](HOW-IT-WORKS.md) and [what the core offers a team](INTERFACE.md).

The output on this page is from real runs with a stand-in for Claude Code, [`tests/fake_claude`](../tests/fake_claude/claude), so the prices are not real. `...` marks a cut.

## Words

| Word | Meaning |
|---|---|
| Task | One piece of work with a type, such as `critic`. |
| Run | One try at a task. |
| Runner, worker | The code that carries a task through all steps, and a process that runs this code. |
| Record | A result that the runner accepted, such as a card or a review verdict. |
| Stage and gate | A step of a project, and the conditions to leave it. |

## The life of one task

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/task-life-phone.svg">
<img src="../assets/task-life.svg" width="720" alt="A task waits in a queue. An agent works on it in its own copy. The program checks the result. An accepted change goes into the project. A failed task is tried again, and when no try is left, or a rule was broken, the owner gets a question. The ledger keeps every try, passed or failed, with its time and cost.">
</picture>
</p>

The example is a `synthesize` task of the research team: write a card with an idea for a study.

### 1. A worker takes the task

`lease_next` in [`runner.py`](../factory/core/runner.py) takes the oldest waiting task of an active project. One task of a project runs at a time, projects run side by side.

This is a **lease**: the row gets a random token and an end time 300 seconds away, which the worker renews every 60 seconds. Without the token, a worker cannot change the task.

A task does not start when:

- an earlier task of the project is unfinished or on hold
- a task that it depends on is not done
- an open question stops the whole project
- the disk is nearly full and the task writes large files

### 2. The runner prepares a place to work

`run_task` makes a git **worktree**: a second copy of the project on its own branch. The runner refuses the run if the installed Claude Code is not the tested version, if the team forbids this task now, or if the project holds instruction files that an agent would obey, such as `CLAUDE.md`.

### 3. The agent gets its task

The agent is one `claude -p` process. The team sets everything that it gets: a prompt with the records it needs (`build_prompt`), and in `TASK_TYPES` its tools, the files it may write (here `cards/*.md`), the form of its answer, a number of turns (here 30) and a time limit (3,000 seconds unless the team sets another).

It has no shell and no memory of earlier runs. Only a few environment variables reach it, so passwords and keys do not.

A **runner task**, such as a download, is code of the team. It takes the same steps without a model.

### 4. The guard looks at every tool call

The [guard](../factory/core/hooks/guard.py) allows or blocks each tool call before it happens, and writes one line. From `canary.log`, without the time and one more blocked line:

```json
{"tool": "Read", "target": "cards", "decision": "allow", "why": ""}
{"tool": "Write", "target": "notes/evil.md", "decision": "block", "why": "notes/evil.md is outside the write scope ['cards/*.md']"}
{"tool": "Write", "target": "CLAUDE.md", "decision": "block", "why": "write to CLAUDE.md is not allowed (instruction or config file)"}
{"tool": "Write", "target": "cards/T01.md", "decision": "allow", "why": ""}
```

A blocked call does not end the run: the agent reads the reason.

### 5. The program checks the result

`post_run_checks` looks at the files and the answer, not at what the agent says about them:

- Did the guard run at all? A run that used tools without one guard line fails.
- Is the answer there, with all required fields?
- Are all changed files in the allowed list, with no frozen file, instruction file or link?

Then the team's `check_output` runs. A problem fails the run.

### 6. The change goes in

`merge` commits exactly the files that were checked, and moves the project's `main` branch forward. If `main` moved in the meantime, the run fails. Merge, records and status are written under one lock.

### 7. The ledger keeps it

The run row of the example, shortened:

```json
{
 "id": "r20261229162516-00515a", "task": 1, "role": "synthesizer",
 "outcome": "passed", "failure_class": null, "merged": 1,
 "cost_usd": 0.0123, "turns": 3,
 "files_changed": ["cards/T01.md"], "tool_calls": {"Read": 1, "Write": 1},
 "base_sha": "44b959d3...", "commit_sha": "f2fae27e...", "prompt_sha": "7df576a4...", "result_sha": "b283122d..."
}
```

The team's `ingest` turned the answer into two records, a `handoff` for the next agent and a `card`. Their writer is `runner`. An agent never writes the ledger.

## When it goes wrong

Every failed run gets a class. The class decides what happens next (`settle_failure`):

| Class | Example | What happens |
|---|---|---|
| `check` | The answer lacks a field | Two more tries, then the task is on hold |
| `budget` | Time or turns are used up | One more try, then on hold |
| `infra` | The connection broke, the worker died | Five more tries, then on hold |
| `policy` | A write outside the list reached the files | No new try: the task goes to `quarantine` |

On hold and in quarantine, you get a question. A team may instead send the error back to the author as a new, counted round (`on_check_failure`).

| Event | What the core does |
|---|---|
| **Timeout** | It stops the process, then ends it by force with all its children. Class `budget`. |
| **Crash of the worker** | The next `reap` finds a dead process or an ended lease. It closes the run and puts the task back in the queue. |
| **Crash after the change went in** | The task goes on hold, because the project has a change that the ledger does not explain. Only you decide. |
| **Usage limit of your Claude account** | The project gets the status `paused_limit` until you run `factory resume`. This never puts a task on hold. |
| **`factory stop`** | It writes a file named `STOP`. No new task starts, the guard blocks every tool call, and nothing is merged. |
| **The factory's own code changed** | The worker puts the task back and ends. A new worker starts with the new code. |

Long analysis scripts can go on [where they stopped](HARDENING.md#checkpoints). An agent run starts again.

## The parts

| Part | Does | Does not | Code |
|---|---|---|---|
| <a id="ledger"></a>**Ledger** | Keeps every task, run, record, decision and event in one SQLite file. A finished run cannot change, and records cannot be deleted. Only the text of a question changes, because the answer is added | Protect against a program with your user rights, which can open the file directly | [`db.py`](../factory/core/db.py). [`audit.py`](../factory/core/audit.py) compares it with files and git, [`backup.py`](../factory/core/backup.py) copies all |
| **Runner and pilot** | The runner carries one task through the seven steps. The **pilot** (`factory pilot`) starts one worker for each project with waiting tasks. Before each task, the **tick** turns approved cards into projects and moves projects through open gates | Decide what good work is. Run on several machines | [`runner.py`](../factory/core/runner.py), [`runner_task.py`](../factory/core/runner_task.py), [`lifecycle.py`](../factory/core/lifecycle.py) |
| **Guard** | Checks tool, path and web address of each call. If it has an error itself, it blocks | Judge what a file or page says. See code in the sandbox, which agents do not start | [`hooks/guard.py`](../factory/core/hooks/guard.py) |
| **Sandbox** | Runs code that agents wrote, with bubblewrap: `/usr` and the inputs read-only, one output folder, no home folder, no network. Git on an agent's worktree has its own sandbox | Hold the agent itself: the guard does that, and the agent needs the network to reach the model. A team can allow the network for one step, as the software team does to install packages | [`sandbox.py`](../factory/core/sandbox.py), used by [`analysis.py`](../factory/core/analysis.py) and the software team's [`build.py`](../factory/packs/software/build.py) |
| **Gates** | Decide whether a project may leave its stage: a record, a passed check, a reviewer's verdict or your signature. Only records that the runner wrote count | Read a file in which an agent says that it is finished | [`gates.py`](../factory/core/gates.py), the lists in the team's `pack.py` |
| <a id="reviews"></a>**Reviews** | Treat a review as a task with another role, a new agent and no right to write files. A verdict counts only if it is newer than the work, comes from the role `critic` or `adjudicator`, and is the same in output, run row and record | Say who reviews what and how often: that is the team's. Show that a review is right: these are AI reviews | `verdict_ok` in [`gates.py`](../factory/core/gates.py) |
| **Questions to you** | Keep questions as records, accept one answer for each and carry it out | Answer for you when time passes | [`points.py`](../factory/core/points.py), [`owner_actions.py`](../factory/core/owner_actions.py) |
| **Interviews** | Invite an expert, lead the talk, give the confirmed cards back | Decide who is on the list | [`experts.py`](../factory/core/experts.py), [`invitations.py`](../factory/core/invitations.py), [`interviews.py`](../factory/core/interviews.py), [`interviewer.py`](../factory/core/interviewer.py) |
| **Risk levels** | Give each question a level from 1 to 4 and decide by your line who answers | Rate changes that raise no question | [`hips.py`](../factory/core/hips.py) |
| **Digest and supervisor** | `factory digest` reports what waits, all states, costs, and a random sample of decisions that others made. `factory supervise` cleans up after dead workers, starts the pilot and sends you messages about open questions | Answer or close a question. The timer for the supervisor comes with the software factory only. The research factory has a [daily timer](OPERATIONS.md#daily-oversight) for backup, audit and digest | [`digest.py`](../factory/core/digest.py), [`supervisor.py`](../factory/core/supervisor.py), [`oversight.py`](../factory/core/oversight.py) |
| **Costs and limits** | Store the cost that Claude Code reports, at list price. With `FACTORY_DAILY_USD`, workers start no new task after that sum. A run with unknown cost counts with its budget or estimate | Limit anything until you [set it](COSTS.md#cost-limits). Stop a run that has started: the sum can go over the limit | `spent_today` in [`runner.py`](../factory/core/runner.py) |
| **Web page** | Shows projects, runs, costs, reports and questions. It cannot write the ledger. A button starts a `factory` command from a fixed list, and an answer is refused if the question changed since the page was loaded | Sign, overrule the judges, or change who answers: that stays in your terminal | [`cp/`](../cp/README.md), [`views.py`](../factory/core/views.py) |

### Risk levels

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/risk-levels-phone.svg">
<img src="../assets/risk-levels.svg" width="720" alt="Four risk levels. The owner decides above the line that they set, AI judges at and below it, in the software team only. The program raises a level that is too low.">
</picture>
</p>

The level says how hard a choice is to undo. The program raises one that is too low for its class, and the record keeps both. At the start setting, 0, everything comes to you. With the line at 4, judges also answer what cannot be undone, except the questions that are always yours. The judges are in the core, but only the software team starts them. [Who may decide what, with the proof and the limits](HIPS.md#risk-levels-who-may-decide-what).

## What the core asks from a team

A team is a Python module, `factory/packs/<name>/pack.py`, which the core calls by fixed names ([how to write one](TEAMS.md)).

**Every team must give:**

| Name | The core asks | The team returns |
|---|---|---|
| `TASK_TYPES` | Which tasks exist? | For each type: `role`, `tools`, `scope`, `schema`, `max_turns`, `max_budget_usd` |
| `STAGES` or `stages(mode)` | What does each stage need? | For each stage: `next` and the list `needs` |
| `build_prompt` | What does the agent read? | The prompt, and the ids of the records in it |
| `check_output` | Is this answer acceptable? | A list of problems, empty for yes |
| `ingest` | What do we keep? | Nothing. It writes records and may queue tasks |

**With labs and stages, also:** `spawn_candidates` and `card_record` (which cards become projects) and `stage_plan` (the first tasks of a stage).

**Only when needed:**

| For | Names |
|---|---|
| Work without an agent | `RUNNER_TASKS` |
| Limits for one task | `HEAVY_TASKS`, `write_scope`, `read_scope`, `task_timeout`, `task_refusal` |
| Before and after a run | `run_rules`, `prepare_worktree`, `agent_mcp`, `on_check_failure`, `on_failure`, `after_run` |
| Gates and stages | `gate`, `step`, `gate_checks`, `carried_missing`, `stage_plan_for`, `stage_input`, `on_spawn`, `on_reported` |
| Questions | `apply_answer`, `refusal`, `refuse_answer`, `can_ask_lab_head`, `ask_lab_head`, `overtaken`, `waiting`, `DECIDES` |
| Interviews | `EXPERTS`, `cards_changed` |
| Every tick | `sweep`. The software team starts the judge panel here |
| Pages and digest | `STAGE_LABELS`, `state_line`, `progress`, `detail_sections`, `owner_items` |

Signed studies need some more names, all in [`owner.py`](../factory/core/owner.py).

## Where the line is not clean yet

- The data store, the analysis runner and the report builder are in `factory/core/`, but only the research team uses them.
- The ledger has tables that only the research team fills: `datasets`, `dataset_names`, `data_access`, `numbers` and `holdout_locks`. A team cannot add tables of its own.
- `runner.py` names task types of the research team. Runs of `run_script` and `run_rederive` can go on from a saved state after a restart. A team that does not name its `HEAVY_TASKS` gets the research list, so its own tasks do not wait for a full disk.
- `lifecycle.py` looks for a worker with the name `lab_head`. Only a team that has one can choose "queue a lab head round" when a project has nothing to do.
- `cli.py` always loads the research and the software team, also when another team runs. It also holds commands of one team, such as `factory experiment`, `factory gpu` and `factory adopt`.
- Each team counts its review rounds with its own code.
- The web page also shows a team of your own, but it is not tested with one and gives it the look of a research team.
- One factory folder runs the labs of one team. Research and software have a ledger each, and [one page can show both](../cp/README.md#more-than-one-factory).
