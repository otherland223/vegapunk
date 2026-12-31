# Teams

A team is a folder that says who works, in which stages, who checks, and when a human is asked. The [core](CORE.md) runs it. Four teams are included: [research](../factory/packs/research/README.md), [software](../factory/packs/software/README.md), [discovery](../factory/packs/discovery/README.md) and [experiments](../factory/packs/experiment/README.md). You can add your own.

The files and commands call a stage a *step*, and the code counts from 0, so `0-translate` is stage 1 on the web page.

## A team is a folder

`factory/packs/<name>/` holds:

| File | For | Form |
|---|---|---|
| `README.md` | people | four fixed headings, free text |
| `team.toml` | people and programs | fixed fields: stages, workers, checks, ways back, limits, questions |
| `prompts/*.md` | the agents | free |
| `pack.py` | the core | the functions the core calls |

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/team-inside-phone.svg">
<img src="../assets/team-inside.svg" width="720" alt="The folder of the software team plugs into the core with five parts. Stages: the core opens the next stage only when the results that its gate needs are recorded. Roles: the core starts one short run for each task, limited to the tools and files it is given. Prompts: the core gives them to the agent at the start of the run. Checks: the core runs them as programs, not agents, and records the result. Limits: the core stops a run that takes too long, and the code of the team counts the rounds.">
</picture>
</p>

**The factory runs from `pack.py`.** One thing it reads from `team.toml`: the reviewers of a gate that names them. For the rest [a test compares the two](DEVELOPMENT.md#what-the-test-of-the-teams-compares), but not every field.

## The profile

Every team has a profile of the same form: [discovery](teams/discovery.md), [research](teams/research.md), [software](teams/software.md), [experiment](teams/experiment.md). It holds the way, people, rights, sandbox and risk.

`factory teams show <team>` makes it from the settings the factory runs with. `factory teams check` follows the code of each program. It fails when a program starts a sandbox or can reach the network and `team.toml` says nothing about it.

**The risk level**, 1 to 4, follows from facts: who is on the web, runs code of agents, sends files out or spends money. Each profile states the rule. A team gets the highest level that one worker reaches without you, with its name.

## Make your own team

This starts from the [example below](#example-a-translation-team).

1. Copy the example. The folder name is the team's name: small letters, digits and `_`.

   ```bash
   cp -r docs/examples/translation factory/packs/translation
   ```

2. Check it.

   ```bash
   factory teams check
   ```

3. Give the team its own state folder and make a lab. The charter is your order to the team.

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

5. Now make it yours. Rename the folder, and `name` in `team.toml` and `NAME` in `pack.py` with it. Change `team.toml` first: the stages, then the workers, then the ways back. Then write one prompt for each agent, and change `pack.py` until it does what `team.toml` says. Run `factory teams check` after each change.

   In your terminal, set `FACTORY_PACK` to the new name and `FACTORY_STATE` to a new folder. A state folder belongs to one team. With the old name every command except `factory teams` stops.

6. Run the test. It finds your team and compares its stages, gates, workers and questions with the code.

   ```bash
   python3 -m unittest tests/test_teams.py
   ```

   It looks for the records that a stage `takes` in `build_prompt`. If another function reads them, add its name to `READS` in the test.

`HOOKS` in `factory/core/teams.py` lists everything the core may ask of `pack.py`, one line each. Most of it is optional.

What a new team does not get by itself:

- **A service.** Start `factory pilot` yourself, or copy a systemd unit of the research or software team.
- **AI judges for its questions.** Without the function `sweep` in `pack.py`, every question goes to the owner.
- **A stop at a full disk.** The core then holds only the workers in `HEAVY_TASKS` of `pack.py`.
- **Its own look.** The web page was tested only with the included teams.

## The fields of team.toml

The file is [TOML](https://toml.io). `factory teams --json` gives all teams as JSON: each `team.toml`, its gates and its problems.

**Team**

| Field | Meaning |
|---|---|
| `name`, `purpose` | the folder's name, and one sentence |
| `modes` | `exploratory` (look for something), `confirmatory` (test a prediction fixed before) or both |
| `ends` | for each mode how a project ends: `reported` or `released` |
| `starts_with` | records that are there before the first stage |
| `shared_prompt` | a text every agent of the team gets first |
| `[sandbox]` | for a team with its own sandbox: what each place inside is, for example `"/work" = "the project"` |

**A stage** (`[[steps]]`, in order). `[lab]` has the same fields without `id`, `label`, `stage` and modes. It describes the lab that hands out the projects. A team whose stages have gates needs it, because a project starts from a card of a lab.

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
| `owner` | what the owner decides here. Without the field the stage needs no signature |
| `hands_over` | records later stages may take |
| `limits` | this stage's own number for a limit |
| `code` | functions in `pack.py` with special rules for this stage |
| `modes`, `[steps.mode.<mode>]` | only in these, and what differs |
| `[[steps.gate]]` | the conditions of the `gate`. Without it they follow from the fields above |

**A condition of a gate:** `kind` with `run` (a program), `agents` (a review), or `who` (a person). `of`: its parts. `passes`, `fails`: when, and what then. A review has one `brief` that tells all its reviewers what to look for. `decides` names who decides. Without it all must accept. `later`: who reviews a changed part again.

To add a reviewer, put its name into `agents`. A new one also needs an entry under `[roles]` and a prompt file. The gate puts its reviewers into `work`.
| `stage` | only for a team without gates: the one name under which the ledger keeps all of them. Then commands and the named code move the work, and the team works inside the factory of another team |

**A way back** (`[[back]]`)

| Field | Meaning |
|---|---|
| `from` | the stages it starts in, or `lab` |
| `to` | an earlier stage. Without it: a small round in the same stage |
| `by` | the workers whose result starts it, or `owner` |
| `when` | the reason, for people |
| `work` | who works again. Without it: the whole stage |
| `limit` | the limit it counts against |
| `modes`, `code` | only in these modes, and the function that does it |

**A question to a human** (`[[questions]]`). A signature is not listed here. It stands in its stage, under `owner`.

| Field | Meaning |
|---|---|
| `id` | the `action` of the question in the ledger, up to the colon. A question without an `action` has the name of its asker |
| `when` | the reason, for people |
| `from` | the stages it comes from, or `lab`. Without it: any stage |
| `judges` | `true`: a panel of AI judges may answer, up to the importance the owner has set for the lab. In some cases the code still asks the owner. Without the field: always the owner |
| `modes`, `code` | only in these modes, and the function that asks |

The core asks some questions for every team, so no `team.toml` lists them: a task that failed and is held (`task_hold`), a project with nothing to do and a closed gate (`idle`), a disk that is too full (`disk_floor`), a talk with a person who knows more about the subject (`interview`), work that departs from what that person said as a must (`card_departure`), and the rental of a GPU machine that you asked for (`gpu_rent`, research team only).

**A package** (`[package]`), only for a team that works with others in one [project](PROJECTS.md). A kind is a name that both teams use, for example `product_brief`. The core compares only the kind. What such a text must hold is a matter of the team that writes it.

| Field | Meaning |
|---|---|
| `takes` | the kinds of package it can start from. Without it: only a goal in words |
| `gives` | the kind of package it makes. Without it: no team can follow this one |
| `record` | with `gives`: the record whose newest accepted content goes along |
| `files` | with `gives`: the files that go along, from the project's `main`. The first is the main text |

**A worker** (`[roles.<name>]`)

| Field | Meaning |
|---|---|
| `as` | the role name in the ledger. The core counts a verdict only from `critic` and `adjudicator` |
| `prompt` or `program` | an agent's prompt file, or a function in `pack.py` |
| `reviews` | `true`: this agent judges the work of others and gives a verdict |
| `sees` | what a reviewer gets, each from a function `see_<name>` in `pack.py`. Then `turns`, `minutes`, `usd` and `usd_usual` stand here too, and `beyond_reading` if it may write or use the web: why |
| `tools`, `writes` | an agent's tools, and the files the worker may write |
| `records` | the records it leaves. Every worker also leaves a short handover text |
| `expert` | `asks` or `reads`: its part in [talks with experts](#ask-an-expert) |
| `read_limited` | it may open only the files `read_scope` in `pack.py` names |
| `write_limited` | `write_scope` in `pack.py` sets its files for each run |
| `once_per` | it runs once for each of these, for example each work package |
| `outside` | it works in no stage. The text says who calls it |
| `sandbox` | what it runs in a sandbox |
| `agent_code` | agents wrote that code: `closed` runs without network, `online` has a way out |
| `online` | it reaches the network: first what for, then what goes out and what holds it |
| `offline` | why it never uses the way to the network that the check finds |
| `after_yes` | the question you must answer before it starts |

**A limit** (`[limits.<name>]`): `meaning`, and one `value` or a number for each mode.

There are no conditions in the file. A rule that needs one is a function in `pack.py`, and the file only names it. Other limits and result forms of a worker stay in `TASK_TYPES`.

## Ask an expert

A team can ask a person who knows the subject for [an interview](INTERVIEWS.md). The core invites somebody from [the owner's list](INTERVIEWS.md#your-list-of-experts). The team says in `pack.py` who asks and who reads, and the core does the rest. For the translation team:

```python
EXPERTS = {"asks": {"translate": "0-translate"},   # worker: the stage in which it may ask
           "reads": ["review"]}                    # the other workers that get the answers
```

In `team.toml` the same workers get `expert = "asks"` or `expert = "reads"`. `factory teams check` compares the two.

The core then adds the rules for asking to the prompt, takes the request, and gives the confirmed cards to these workers. The one who asks must also answer each card: it follows the card, departs from it, or says why it belongs elsewhere. A reader that gives a verdict is told to check these answers. The gate stays closed while a `must` card has no answer.

How to choose:

- **Who asks:** the worker whose decision is costly to change later, in the stage where it decides.
- **Who reads:** everyone who builds on that decision or judges it. Leave out a blind reviewer, and a worker whose words leave the machine.
- **Its result** must have room for a card. Checks of sources must accept its id, such as `EC-01`.

**Cards that come late.** If the stage that asked is still ahead, or its worker is still waiting to run, that worker gets the cards. Otherwise the project goes back to that stage for one more round, once for each talk. When it has ended, you get a note. A team that needs another way defines `cards_changed`. A team without gates must, and holds its work itself.

Only new projects ask.

## Example: a translation team

It is in [docs/examples/translation](examples/translation/README.md), with its [team.toml](examples/translation/team.toml) and [pack.py](examples/translation/pack.py). This part describes the second stage, a small round and the way back:

```toml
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
```

## What does not fit well

- **Experiment** has no gates in the code, so the checker cannot prove the order of its stages. 
- **Research** lets a lab head choose the next work. The file lists who may be added (`may_add`), not when.
- **Software** decides from a failed check which stage owns the defect. The choice is code.
- **Software** freezes accepted files, and opens them again on a return. The file names only the function.
- **A project that has ended** cannot be opened again: a way back starts in a stage, not in an end.
- **Verdicts and ends** use the core's fixed words: `critic`, `adjudicator`, `reported`, `released`, and the two modes.
- **Commands** such as `factory adopt` or `factory experiment` belong to one team and stand in `factory/cli.py`. A new command needs an edit there.
