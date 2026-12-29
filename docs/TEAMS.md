# Lab teams: one standard form

Vegapunk has one core, and teams plug into it. [What the core does](CORE.md) is on its own page. A team is a folder that says who works, in which steps, who checks, and when a human is asked.

Four teams are included: [discovery](../factory/packs/discovery/README.md), [research](../factory/packs/research/README.md), [software](../factory/packs/software/README.md) and [experiment](../factory/packs/experiment/README.md). `factory teams` lists them with their steps. You can add your own.

A step is what the other pages call a stage. The code counts from 0, the web page from 1.

## A team is a folder

`factory/packs/<name>/` holds:

| File | For | Form |
|---|---|---|
| `README.md` | people | four fixed headings, free text |
| `team.toml` | people and programs | fixed fields: steps, workers, checks, ways back, limits, questions |
| `prompts/*.md` | the agents | free |
| `pack.py` | the core | the functions the core calls |

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/team-inside-phone.svg">
<img src="../assets/team-inside.svg" width="720" alt="The folder of the software team plugs into the core with five parts. Stages: the core opens the next stage only when the results that its gate needs are recorded. Roles: the core starts one short run for each task, limited to the tools and files it is given. Prompts: the core gives them to the agent at the start of the run. Checks: the core runs them as programs, not agents, and records the result. Limits: the core stops a run that takes too long, and the code of the team counts the rounds.">
</picture>
</p>

`factory teams check` reads these folders and names every problem in a sentence. With folder names it checks only those.

**The factory runs from `pack.py`.** `team.toml` describes the same team. `tests/test_teams.py` compares most of the two, but some fields only for their form: see [what the tests compare](#what-the-tests-compare). The core does not read the steps from `team.toml` yet, so a change there alone changes nothing in the work.

## Make your own team

These steps start from the example below. One test runs steps 1 to 4 as they stand here, with a fake `claude`, and proves that no file of the core changes. Another test does steps 1, 2, 5 and 6.

1. Copy the example. The folder name is the team's name: small letters, digits and `_`.

   ```bash
   cp -r docs/examples/translation factory/packs/translation
   ```

2. Check it. There is no list to edit: the command line finds the folder.

   ```bash
   factory teams check
   ```

3. Give the team its own state folder and make a lab. The state folder holds the projects and the ledger, the database that records everything. The charter is your order to the team.

   ```bash
   export FACTORY_PACK=translation FACTORY_STATE=~/.local/share/factory-translation
   printf 'Translate into French.\n---\nOne.\n\nTwo.\n' > charter.md
   factory lab texts --title "Texts" --charter-file charter.md
   ```

4. Start the work. This starts real agents and costs money. `factory status` shows every task, and `factory answer` answers a question.

   ```bash
   factory pilot
   ```

   The result is in `projects/texts-t1/translation.md` in the state folder.

5. Now make it yours. Rename the folder, and `name` in `team.toml` and `NAME` in `pack.py` with it. Change `team.toml` first: the steps, then the workers, then the ways back. Then write one prompt for each agent, and change `pack.py` until it does what `team.toml` says. Run `factory teams check` after each change.

   In your terminal, set `FACTORY_PACK` to the new name and `FACTORY_STATE` to a new folder. A state folder belongs to one team. With the old name every command except `factory teams` stops.
6. Run the test. It finds your team and compares its steps, gates, workers and questions with the code.

   ```bash
   python3 -m unittest tests/test_teams.py
   ```

   It looks for the records that a step `takes` in `build_prompt`. If another function reads them, add its name to `READS` in the test.

`HOOKS` in `factory/core/teams.py` lists everything the core may ask of `pack.py`, one line each. Most of it is optional.

What a new team does not get by itself:

- **A service.** The systemd units are written for the research and software teams. Start `factory pilot` yourself, or copy a unit.
- **AI judges for its questions.** Without the function `sweep` in `pack.py`, every question goes to the owner.
- **A stop at a full disk.** While the disk is nearly full, the core holds the workers that `HEAVY_TASKS` in `pack.py` names. Without it, it holds only workers with the names of the research team's.
- **Its own look.** The web page was made for the included teams. We have not tested it with another one.

## The fields of team.toml

The file is [TOML](https://toml.io). `factory teams --json` gives all teams as JSON: each `team.toml` as it stands, the gates that follow from it, and its problems.

**Team**

| Field | Meaning |
|---|---|
| `name`, `purpose` | the folder's name, and one sentence |
| `modes` | `exploratory` (look for something), `confirmatory` (test a prediction fixed before) or both |
| `ends` | for each mode how a project ends: `reported` or `released` |
| `starts_with` | records that are there before the first step |
| `shared_prompt` | a text every agent of the team gets first |

**A step** (`[[steps]]`, in order). `[lab]` has the same fields without `id`, `label`, `stage` and modes. It describes the lab that hands out the projects. A team whose steps have gates needs it, because a project starts from a card of a lab.

| Field | Meaning |
|---|---|
| `id`, `label` | `0-name`, `1-name` and so on, and the short name on the pages |
| `work` | who works, in this order, with the workers that check |
| `may_add` | who may be added by a lab head or a small round |
| `takes` | records that come in |
| `makes`, `files` | records and files that must come out |
| `checks` | program checks that must pass |
| `carried_checks` | checks whose misses go on, each with a mark |
| `verdict` | the verdict a critic or adjudicator must give |
| `judged` | records the verdict must be newer than |
| `owner` | what the owner decides here. Without the field the step needs no signature |
| `hands_over` | records later steps may take |
| `limits` | this step's own number for a limit |
| `code` | functions in `pack.py` with special rules for this step |
| `modes` | only in these modes |
| `[steps.mode.<mode>]` | fields that are different in one mode |
| `stage` | only for a team without gates: the stage all steps share. Then commands and the named code move the work, and the team works inside the factory of another team |

**A way back** (`[[back]]`)

| Field | Meaning |
|---|---|
| `from` | the steps it starts in, or `lab` |
| `to` | an earlier step. Without it: a small round in the same step |
| `by` | the workers whose result starts it, or `owner` |
| `when` | the reason, for people |
| `work` | who works again. Without it: the whole step |
| `limit` | the limit it counts against |
| `modes`, `code` | only in these modes, and the function that does it |

**A question to a human** (`[[questions]]`). The signature of a step stands in the step, under `owner`.

| Field | Meaning |
|---|---|
| `id` | the `action` of the question in the ledger, up to the colon. A question without an `action` has the name of its asker |
| `when` | the reason, for people |
| `from` | the steps it comes from, or `lab`. Without it: any step |
| `judges` | `true`: a panel of AI judges may answer, up to the importance the owner has set for the lab. In some cases, for example the second time, the code still asks the owner. Without the field: always the owner |
| `modes`, `code` | only in these modes, and the function that asks |

The core asks some questions for every team, so no `team.toml` lists them: a task that failed and is held (`task_hold`), a project with nothing to do and a closed gate (`idle`), a disk that is too full (`disk_floor`), a lab that has used its money limit (`lab_limit`), and the rental of a GPU machine that you asked for (`gpu_rent`, research team only).

**A worker** (`[roles.<name>]`)

| Field | Meaning |
|---|---|
| `as` | the role name in the ledger. The core counts a verdict only from `critic` and `adjudicator` |
| `prompt` or `program` | an agent's prompt file, or a function in `pack.py` |
| `reviews` | `true`: this agent judges the work of others and gives a verdict |
| `tools`, `writes` | an agent's tools, and the files the worker may write |
| `records` | the records it leaves. Every worker also leaves a short handover text |
| `read_limited` | it may open only the files `read_scope` in `pack.py` names |
| `write_limited` | `write_scope` in `pack.py` sets its files for each run |
| `once_per` | it runs once for each of these, for example each work package |
| `outside` | it works in no step. The text says who calls it |

**A limit** (`[limits.<name>]`): `meaning`, and one `value` or a number for each mode.

**What goes to another team** (`[package]`). Only a team that works with others in one [project](PROJECTS.md) needs it.

| Field | Meaning |
|---|---|
| `takes` | the kinds of package it can start from. Without it: only a goal in words |
| `gives` | the kind of package it makes. Without it: no team can follow |
| `record` | with `gives`: the record whose newest accepted content goes along |
| `files` | with `gives`: the files that go along. The first is the main text |

A kind is a name that both teams use, for example `product_brief`. The core compares only the name.

There are no conditions in the file. A rule that needs one is a function in `pack.py`, and the file only names it. Turns, time, cost limits and result forms of a worker stay in `TASK_TYPES` in `pack.py`.

## Example: a translation team

Two steps, one program check, one reviewer, one way back, one small round and one question. The whole team is in [docs/examples/translation](examples/translation/README.md), with [pack.py](examples/translation/pack.py). This is its `team.toml`:

```toml
name = "translation"
purpose = "Translate one text without losing or adding anything."
modes = ["exploratory"]
ends = { exploratory = "reported" }
starts_with = ["charter", "card"]

[limits.rounds]
meaning = "translations of one text. Then the owner is asked"
value = 3

[lab]                                 # code alone: it turns the charter into one card, and the card becomes the project
takes = ["charter"]
code = ["on_lab_created", "spawn_candidates"]

[[steps]]
id = "0-translate"
label = "Translate"
work = ["translate", "compare"]
takes = ["card"]
makes = ["translation"]
files = ["translation.md"]
checks = ["comparison"]
hands_over = ["translation"]

[[steps]]
id = "1-review"
label = "Review"
work = ["review"]
takes = ["card", "translation"]
verdict = "ACCEPT"

[[back]]
from = ["0-translate"]
by = ["compare"]
when = "a paragraph is missing"
limit = "rounds"
code = "again"

[[back]]
from = ["1-review"]
to = "0-translate"
by = ["review"]
when = "the critic says REVISE"
limit = "rounds"
code = "again"

[[questions]]
id = "rounds_used"
when = "three translations were not good enough"
code = "again"

[roles.translate]
as = "translator"
prompt = "prompts/translate.md"
tools = ["Read", "Write"]
writes = ["translation.md"]
records = ["translation"]

[roles.compare]
as = "runner"
program = "compare_task"
records = ["comparison"]

[roles.review]
as = "critic"
reviews = true
prompt = "prompts/review.md"
tools = ["Read"]
records = ["verdict"]
```

## What does not fit well

- **Experiment** has no gates in the code. Its three steps share one stage, so `stage` says that commands and named code move the work. The checker cannot prove their order.
- **Experiment** starts with a design that a command writes, so no worker of the team makes it (`starts_with`).
- **Research** lets a lab head choose the next work. The file lists who may be added (`may_add`), not when.
- **Research** leaves some misses as marks and goes on. Only `carried_checks` with a function in `pack.py` says this.
- **Software** decides from a failed check which step owns the defect. The ways back list the possible targets. The choice is code.
- **Software** freezes accepted files, and opens them again on a return. The file names only the function. The judges that answer questions belong to the core, so they are no workers of the team.
- **Parallel or repeated parts** (work packages, trials): `once_per` names the part. Queuing the parts is code.
- **A project that has ended** cannot be opened again: a way back starts in a step, not in an end.
- **Verdicts and ends** use the core's fixed words: `critic`, `adjudicator`, `reported`, `released`, and the two modes.
- **Commands** such as `factory adopt` or `factory experiment` belong to one team and stand in `factory/cli.py`. A new command needs an edit there.

## What the tests compare

For every team in `factory/packs` a test compares with the code: steps, order, gates, workers, tools, files, who gives a verdict, and which questions exist and who may answer them. For the included teams tests also compare the records of each worker and the numbers of the limits. They run the ways back that move a project or repair failed work, except the two in the software team that follow the owner's answer to a project that hangs. The texts (`purpose`, `meaning`, `when`, `owner`, `once_per`, `outside`), the choice of `hands_over` and `files`, and the `from` and `modes` of a question are checked only for form. For `takes`, a test checks only that the team's code reads such a record.
