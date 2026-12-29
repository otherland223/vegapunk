# What the core does

The core is the program in [`factory/core/`](../factory/core). It starts AI agents, limits what they can touch, checks what they return, and records it. It does not know what a study or a program is. A **team** tells it which tasks exist and what counts as good ([how teams are defined](TEAMS.md)).

This page follows one task from the queue to the ledger. Then it describes each part of the core, and what the core asks from a team. The whole system in one picture is in [How it works](HOW-IT-WORKS.md). Questions to the owner have [their own page](HIPS.md).

All output on this page comes from real runs of this code with a stand-in for Claude Code, [`tests/fake_claude`](../tests/fake_claude/claude). The stand-in costs nothing, so the prices are not real ones. Long values are cut with `...`.

## Words

| Word | Meaning |
|---|---|
| Task | One piece of work with a type, such as `critic`. A row in the table `tasks`. |
| Run | One try at a task. A row in the table `runs`. |
| Runner | The code that takes a task, starts the agent and handles the result. |
| Worker | A process that runs the runner, for one project at a time. |
| Ledger | The one SQLite file with all tasks, runs, records and decisions. |
| Record | A result that the runner accepted, such as a card or a review verdict. |
| Stage and gate | A step of a project, and the conditions to leave it. |
| Owner | You. |

## The life of one task

<p align="center">
<img src="../assets/task-life.svg" width="720" alt="A task waits in a queue. An agent works on it in its own copy. The program checks the result. An accepted change goes into the project. A failed task is tried again, and when no try is left, or a rule was broken, the owner gets a question. The ledger keeps every try, passed or failed, with its time and cost.">
</p>

The example is a `synthesize` task of the research team: write a card with an idea for a study.

### 1. A worker takes the task

`lease_next` in [`runner.py`](../factory/core/runner.py) takes the oldest waiting task of an active project. Inside a project only one task runs at a time, in order. Different projects run side by side.

Taking a task is a **lease**: the row gets the status `running`, a random token and an end time 300 seconds away. The worker renews it every 60 seconds. A worker without the token can no longer change the task.

A task does not start when:

- an earlier task of the project is unfinished or on hold
- a task that it depends on is not done
- an open question stops the whole project
- the disk is nearly full and the task writes large files

### 2. The runner prepares a place to work

`run_task` in the same file makes a git **worktree**. This is a second copy of the project folder on its own branch. The project itself does not change while the agent works.

Before the agent starts, the runner refuses the run if the installed Claude Code is not the tested version, if the team forbids this task now, or if the project holds instruction files that an agent would obey, such as `CLAUDE.md`.

### 3. The agent gets its task

The agent is one `claude -p` process. It gets:

| What | In the example | Who decides |
|---|---|---|
| A prompt with the records that it needs | `prompt.md` in the run folder | team, `build_prompt` |
| Tools | `Read`, `Write`, `Glob`, `Grep` | team, `TASK_TYPES` |
| Files that it may write | `cards/*.md` | team, `scope` |
| The form of its answer | a JSON schema | team, `schema` |
| A number of turns | 30 | team, `max_turns` |
| A time limit | 3,000 seconds unless the team sets another | team, `timeout_s` |

It has no shell and no memory of earlier runs. It gets a short list of environment variables, so other passwords and keys in your environment do not reach it.

Not every task needs an agent. A **runner task**, such as a download or a test run, is code of the team. It goes through the same steps without a model.

### 4. The guard looks at every tool call

The [guard](../factory/core/hooks/guard.py) runs before each tool call. It allows the call or blocks it, and writes one line. In a second run, the stand-in tried to write where it should not. These are the lines of `canary.log`, without the time. A third blocked line, with a path outside the copy, is left out:

```json
{"tool": "Read", "target": "cards", "decision": "allow", "why": ""}
{"tool": "Write", "target": "notes/evil.md", "decision": "block", "why": "notes/evil.md is outside the write scope ['cards/*.md']"}
{"tool": "Write", "target": "CLAUDE.md", "decision": "block", "why": "write to CLAUDE.md is not allowed (instruction or config file)"}
{"tool": "Write", "target": "cards/T01.md", "decision": "allow", "why": ""}
```

A blocked call does not end the run. The agent reads the reason and can go on. The run row keeps the count: `{"Read": 1, "blocked:Write": 3, "Write": 1}`.

### 5. The program checks the result

After the agent stops, `post_run_checks` looks at the files and the answer, not at what the agent says about them:

- Did the guard run at all? A run that used tools without one guard line fails.
- Is the answer there, with all required fields?
- Are all changed files inside the allowed list, with no frozen file, instruction file or link among them?

Then the team's own `check_output` runs. Any problem fails the run.

### 6. The change goes in

`merge` commits exactly the files that were checked, and moves the project's `main` branch forward. If `main` moved in the meantime, the run fails. The merge, the new records and the status `done` are written under one lock.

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

The team's `ingest` turned the answer into two records, a `handoff` (a short text for the next agent) and a `card`. The writer of both is `runner`. An agent never writes the ledger.

## When it goes wrong

Every failed run gets a class. The class decides what happens next (`settle_failure`):

| Class | Example | What happens |
|---|---|---|
| `check` | The answer lacks a field | Two more tries, then the task is on hold |
| `budget` | Time or turns are used up | One more try, then on hold |
| `infra` | The connection broke, the worker died | Five more tries, then on hold |
| `policy` | A write outside the list reached the files | No new try: the task goes to `quarantine` |

On hold and in quarantine, the owner gets a question. Here a `critic` task returned no answer three times:

```
try 1   status queued   check_retries 1   structured output missing
try 2   status queued   check_retries 2   structured output missing
try 3   status hold     check_retries 3   structured output missing
```

A team can handle a failed check better than with the same task again. `on_check_failure` may send the error back to the author as a new, counted round.

| Event | What the core does |
|---|---|
| **Timeout** | It asks the process to stop, then ends it by force with all its children. Class `budget`. |
| **Crash of the worker** | The next `reap` finds a dead process or an ended lease. It closes the run and puts the task back in the queue. |
| **Crash after the change went in** | The task goes on hold, because the project has a change that the ledger does not explain. Only you decide. |
| **Usage limit of your Claude account** | The project gets the status `paused_limit` until you run `factory resume`. This never puts a task on hold. |
| **`factory stop`** | It writes a file named `STOP`. No new task starts, the guard blocks every tool call, and nothing is merged. |
| **The factory's own code changed** | The worker puts the task back and ends. A new worker starts with the new code. |

We killed a worker in the middle of a run. This is what the ledger said after `reap`:

```json
{"id": "r20261229162550-6634f1", "outcome": "failed", "failure_class": "infra", "reason": "reaped: worker gone or lease expired"}
{"id": 4, "status": "queued", "infra_retries": 1}
```

Long analysis scripts can go on where they stopped ([checkpoints](HARDENING.md#checkpoints)). An agent run starts again from the beginning.

## The parts

### Ledger

**Does:** keeps every task, run, record, decision, owner verdict and event in one SQLite file. The tables protect themselves: a finished run cannot change, and records cannot be deleted. The text of a question is the one exception, because the answer is added to it.

**Does not:** protect against a program with your user rights. Such a program can open the file directly.

**Code:** [`db.py`](../factory/core/db.py). [`audit.py`](../factory/core/audit.py) compares the ledger with the files and the git history. [`backup.py`](../factory/core/backup.py) copies both.

**Example:** we tried to delete runs and to change a finished one:

```
DELETE FROM runs                    runs are append-only
UPDATE runs SET outcome='passed'    a finished run cannot change
```

### Runner and pilot

**Does:** the runner carries one task through the seven steps above. The **pilot** (`factory pilot`) starts one worker for each project with waiting tasks, and ends when nothing can start. Before each task, the **tick** in [`lifecycle.py`](../factory/core/lifecycle.py) turns approved cards into projects and moves projects through open gates.

**Does not:** decide what good work is. It does not run on several machines.

**Code:** [`runner.py`](../factory/core/runner.py), [`runner_task.py`](../factory/core/runner_task.py) for tasks without an agent, [`lifecycle.py`](../factory/core/lifecycle.py).

**Example:** the row of a finished task, shortened: `{"id": 1, "project": "demo-t01", "type": "synthesize", "stage": "0-question", "status": "done"}`.

### Guard

**Does:** checks the tool, the path and the web address of each call. If the guard itself has an error, it blocks.

**Does not:** judge the content of a file or a web page. It does not see code in the sandbox, because agents do not start that code.

**Code:** [`hooks/guard.py`](../factory/core/hooks/guard.py).

**Example:** calls and the real answers:

| Call | Answer |
|---|---|
| `Bash ls` | `tool Bash is not allowed for this role` |
| `Write tests/a.test.ts` | `tests/a.test.ts is frozen and must not change` |
| `Read /etc/passwd` | `read outside the worktree is not allowed: /etc/passwd` |
| `Read src/a.ts` by a reviewer with a short reading list | `read outside the read scope ['docs/*.md']` |
| `WebFetch http://127.0.0.1:7480/` | `WebFetch to a loopback or private address is not allowed: http://127.0.0.1:7480/` |
| any call after `factory stop` | `factory STOP file present: all tool calls are blocked` |

### Sandbox

**Does:** runs code that agents wrote, with bubblewrap. The code sees `/usr` read-only, its inputs read-only and one output folder. It has no home folder and no network. Git on an agent's worktree has a sandbox of its own.

**Does not:** hold the agent itself. The agent is held by the guard, and it needs the network to reach the model. A team can allow the network for one step, as the software team does to install packages.

**Code:** [`sandbox.py`](../factory/core/sandbox.py). The research team runs its scripts through [`analysis.py`](../factory/core/analysis.py), the software team through its own [`build.py`](../factory/packs/software/build.py).

**Example:** a script that lists `/`, looks into `/home`, writes to `/usr` and opens a connection:

```
['out', 'job', 'tmp', 'dev', 'proc', 'bin', 'lib64', 'lib', 'usr']
FileNotFoundError(2, 'No such file or directory')
OSError(30, 'Read-only file system')
OSError: [Errno 101] Network is unreachable
```

### Gates

**Does:** decides whether a project may leave its stage. A gate is a list of needs: a record, a check that passed, a verdict of a reviewer, or your signature. Only records that the runner wrote count.

**Does not:** read a file in which an agent says that it is finished.

**Code:** [`gates.py`](../factory/core/gates.py). The lists are in the team's `pack.py`.

**Example:** `factory gate demo-t01` at the design stage:

```json
{"stage": "3-design", "next": "4-access", "ok": false,
 "missing": ["record 'plan' from a passed run",
             "reviewer verdict ACCEPT (from the run's own result file, at this stage, started after the inputs)"]}
```

### Reviews

**Does:** treats a review as a normal task with another role, a new agent and no right to write files. A verdict opens a gate only if it is newer than the work, comes from the role `critic` or `adjudicator`, and is the same in the stored output, the run row and the record.

**Does not:** say who reviews what, or how many rounds there are. That belongs to the team. It cannot show that a review is right: these are AI reviews.

**Code:** `verdict_ok` in [`gates.py`](../factory/core/gates.py). The research team has one critic for most stages. The software team has two or three reviewers and an adjudicator.

**Example:** a review record of the stand-in begins with `{"verdict": "REVISE", "findings": [...]}`. Six of them in a row raised [this question](HIPS.md#example-one-a-study-that-does-not-pass-its-review).

### Questions to the owner

**Does:** keeps questions as records, accepts one answer for each, and carries it out. We call them HIPs, human interaction points. In a software lab, a panel of AI judges can answer the less important ones.

**Does not:** answer for you when time passes. A question has no time limit.

**Code:** [`points.py`](../factory/core/points.py), [`hips.py`](../factory/core/hips.py), [`owner_actions.py`](../factory/core/owner_actions.py).

**Example and all causes:** [Questions to you](HIPS.md).

### Digest and supervisor

**Does:** `factory digest` writes a report: what waits for you, the state of all projects, runs and costs, and a random sample of decisions that others made. `factory supervise` cleans up after dead workers, starts the pilot when work can run, and sends you a message about open questions.

**Does not:** answer or close a question. The timer for the supervisor comes with the software factory only. The research factory has a [daily timer](OPERATIONS.md#daily-oversight) that makes a backup, an audit and the digest.

**Code:** [`digest.py`](../factory/core/digest.py), [`supervisor.py`](../factory/core/supervisor.py), [`oversight.py`](../factory/core/oversight.py).

**Example:** the cost table of a digest:

```
| role        | runs | passed | failed | paused | cost USD | est USD | turns avg |
| critic      | 7    | 6      | 1      | 0      | 0.09     | 7.0     | 3.0       |
| synthesizer | 2    | 2      | 0      | 0      | 0.02     | 3.0     | 3.0       |
```

### Costs and limits

**Does:** stores the cost that Claude Code reports for each run, at list price. If you set `FACTORY_DAILY_USD`, workers start no new task after that sum. A run with unknown cost then counts with its budget or its estimate.

**Does not:** limit anything until you set it. The daily limit does not stop a run that has started, so the sum can go over it.

**Code:** `spent_today` and `work` in [`runner.py`](../factory/core/runner.py). [How to set limits](COSTS.md#cost-limits).

**Example:** with a limit of 0.01 USD, a worker started nothing and wrote this event: `{"spent": 1.04, "cap": 0.01}`.

### Web page

**Does:** shows projects, runs, costs, reports and questions. It reads the ledger and cannot write it. A button starts a `factory` command from a fixed list.

**Does not:** sign, overrule the judges, or change who answers. Those stay in your terminal.

**Code:** [`cp/`](../cp/README.md) for the page, [`views.py`](../factory/core/views.py) for the data that the core calculates for it.

**Example:** an answer on the page runs `factory answer`, the same command as in the terminal. If the text of the question changed since the page was loaded, the page refuses the answer.

## What the core asks from a team

A team is a Python module, `factory/packs/<name>/pack.py`. The core calls it by fixed names. [How to write one](TEAMS.md) is on its own page. This is the contract.

**Every team must give:**

| Name | The core asks | The team returns |
|---|---|---|
| `TASK_TYPES` | Which tasks exist? | For each type: `role`, `tools`, `scope`, `schema`, `max_turns`, `max_budget_usd` |
| `STAGES` or `stages(mode)` | What does each stage need? | For each stage: `next` and the list `needs` |
| `build_prompt` | What does the agent read? | The prompt, and the ids of the records in it |
| `check_output` | Is this answer acceptable? | A list of problems. An empty list means yes |
| `ingest` | What do we keep? | Nothing. It writes the records and may queue the next tasks |

**With labs and stages, also:** `spawn_candidates` and `card_record` (which cards become projects) and `stage_plan` (the first tasks of a stage).

**Only when needed.** The core looks whether the name exists:

| For | Names |
|---|---|
| Work without an agent | `RUNNER_TASKS` |
| Limits for one task | `HEAVY_TASKS`, `write_scope`, `read_scope`, `task_timeout`, `task_refusal` |
| Before and after a run | `prepare_worktree`, `agent_mcp`, `on_check_failure`, `after_run` |
| Gates and stages | `gate_checks`, `carried_missing`, `stage_plan_for`, `stage_input`, `on_spawn`, `on_reported` |
| Questions | `apply_answer`, `refusal`, `refuse_answer`, `can_ask_lab_head`, `ask_lab_head`, `overtaken`, `waiting`, `DECIDES` |
| Every tick | `sweep`. The software team starts the judge panel here |
| Pages and digest | `STAGE_LABELS`, `state_line`, `detail_sections`, `owner_items` |

Signed studies need some more names, all in [`owner.py`](../factory/core/owner.py).

## What a team gets back

- A run that starts only when its turn has come, in a fresh copy of the project.
- An answer in the asked form, or a failed run with a reason.
- Files that lie inside the allowed list, merged as a whole or not at all.
- Failed tries counted, and a question to the owner when they are used up.
- Projects that move on when their gate opens.
- The history of every run: prompt, output, files, cost and code version.
- Digest, backup and audit without code of its own. The web page shows an own team too, but it is not tested with one and gives it the look of a research team.

## Where the line is not clean yet

- The data store, the analysis runner and the report builder are in `factory/core/`, but only the research team uses them.
- The ledger has tables that only the research team fills: `datasets`, `dataset_names`, `data_access`, `numbers` and `holdout_locks`. A team cannot add tables of its own.
- `runner.py` names task types of the research team. Runs of `run_script` and `run_rederive` can go on from a saved state after a restart. A team that does not name its `HEAVY_TASKS` gets the research list, so its own tasks do not wait for a full disk.
- `lifecycle.py` looks for a worker with the name `lab_head`. A team that has one gets "queue a lab head round" when a project has nothing to do. Any other team gets "queue the work of this stage again".
- `cli.py` always loads the research and the software team, also when another team runs. Commands of one team stand there too, for example `factory experiment`, `factory gpu` and `factory adopt`.
- The judge panel is in the core, but only the software team starts it.
- Each team counts its review rounds with its own code.
- One factory folder runs the labs of one team. Research and software have a ledger each, and [one page can show both](../cp/README.md#more-than-one-factory).
