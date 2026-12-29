# Questions to you

Sometimes the agents cannot go on, or a decision is not theirs. Then the factory asks you. We call such a question a **HIP**, a human interaction point. It is a record in the [ledger](CORE.md#ledger) that says what happened and gives choices. Most also say what each choice does.

<p align="center">
<img src="../assets/question-life.svg" width="720" alt="A question starts in the work and waits for the owner. The work that it holds stands still and goes on when the answer becomes new tasks. Other projects go on all the time.">
</p>

Three rules hold for every question:

- **No time limit.** A question waits until it is answered. Nothing is decided because time passed.
- **One answer.** The first answer counts. A second one is refused.
- **The program acts on it.** Your choice changes tasks and projects directly. No agent has to understand it first.

The records on this page come from real runs of this code with a stand-in for Claude Code. Long values are shortened.

## When a question arises

The program raises most questions, when a counter reaches its limit. Agents raise the others.

**Every team**

| Cause | What you decide |
|---|---|
| A task failed too often, or broke a rule | Run it again, cancel it, or stop the project. In a research lab also: let the lab head plan another way |
| The disk is nearly full | Free space, or cancel the waiting task |
| A stage has nothing left to do and its gate is closed | Plan more work, or stop the project |

**Research team**

| Cause | What you decide |
|---|---|
| Reviewers asked for revision 6 times at one stage (2 times in a signed study) | More rounds, or stop. After the paper review also: back to the analysis |
| The lab head planned 15 rounds (5 in a signed study) | More rounds, or stop |
| The lab head has a question of its own | One of its 2 to 4 choices. Each is tied to a plan |
| The main number differs from the blind second calculation | Go on with a visible mark, or stop |
| The main number cannot be calculated from the data | Change the plan, or stop |
| A card fits a signed study | Whether to start it |
| A signed study ends, or its result differs in the repeat | Release, pause or stop |
| The factory's own auditor proposes to loosen a check | Yes or no |

**Software team**

| Cause | What you decide |
|---|---|
| An author or reviewer has a question, such as a default port | One of its choices |
| The review rounds or repair rounds of a stage are used up | More rounds, go on with open findings, or stop |
| The same failure comes back after two repairs | One more try, reopen an earlier stage, or stop |
| Design, requirements and frozen tests contradict each other | Which of them is right |
| A review is incomplete twice | Run it again, or stop |
| The export of the requirements fails for a technical reason | Run the check again, or stop |
| Eight checks without a saved version, or your money limit is reached | Set requirements aside, go back, one more budget, or stop |

**Experiments team**

| Cause | What you decide |
|---|---|
| The spending limit of a design is reached | A new limit, or stop |
| Trials fail for technical reasons | Go on, or stop |

Some records only inform you, for example that a project was dropped. They have the one choice "noted".

## What a question contains

| Field | Meaning |
|---|---|
| `short`, `question` | The question in a few words, and in full |
| `happened` or `evidence` | What led to it, with places to look |
| `options` | The choices |
| `effects` | What each choice does. Research and core questions have it |
| `recommendation`, `reason` | A proposal and why. It may be empty: then the program has no basis for one |
| `if_nothing` or `do_nothing_option` | What happens while you do not answer, or the choice that changes nothing |
| `blocking`, `blocks` | Whether work waits, and which |
| `class`, `importance` | The kind of decision, and its weight. Used by the software team |
| `action` | The cause, for the program |

Some software questions also have a field `default`. The program does not apply it by itself.

## Importance

The author of a question sets its importance from 1 to 4. The runner raises it to the lowest value for its class and never lowers it. A security question marked 1 becomes 3.

| Importance | Meaning | At least this for the classes |
|:-:|---|---|
| 1 | Small and local, cheap to undo | interpretation, information |
| 2 | One part or one stage, can be undone | scope, plan, design, verification, targets, dispute |
| 3 | Scope, acceptance or release, costly to undo | external, release, compliance, security, conflict |
| 4 | Cannot be undone: data loss, money, security, effects outside | none, the author sets it |

## Who answers: the judge level

<p align="center">
<img src="../assets/who-answers.svg" width="720" alt="The owner sets a level in a software lab. Questions above the level come to the owner. AI judges answer the ones at or below it: two advise, a third decides. Some questions come to the owner at any level, and the owner can overrule the judges.">
</p>

**In research and experiments, every question comes to you.** Only the software team has AI judges so far.

A software lab has a **judge level** from 0 to 4. The panel of judges answers questions with an importance at or below it. The picture shows level 2. Level 0 is the default: you answer everything.

The panel has three agents:

1. One judge knows the charter and your earlier decisions.
2. One judge sees only the question and its evidence.
3. The adjudicator reads both and decides. It must pick one of the choices.

From level 1, the program confirms questions that only inform. No judge runs for them.

### Always yours

These come to you at every level:

- a task whose change already reached `main` without a full record
- a full disk
- a question without choices
- a software project that hangs, or reached your money limit
- a limit reached again although more rounds were already allowed, or on a stage that is not getting better
- a fourth contradiction between design, requirements and tests in one stage
- a review that is incomplete again, after one more try was allowed
- a failed export of the requirements
- a stage that stands still again after the same question
- a question on which the panel failed, or chose something that the program had to refuse

### Never decided by an agent

- the judge level
- a signature on a study
- overruling the judges
- a new spending limit
- the start of a signed study
- the release of the hold on signed studies
- a looser check
- a new direction for a project

The program refuses an owner's name as the writer inside an agent run. This holds agents of the factory. It does not hold another program with your user rights.

## How you answer

**On the web page.** Open the project that is marked "Needs you", read the question and press a choice. You can add a note. In a software project you can also give a new direction in your own words, and choose the stage from which the work starts again.

**In the terminal.**

| What | Command |
|---|---|
| Answer | `factory answer <record> "<choice>" --writer owner:cli` |
| Answer with a note | add `--note "..."` |
| Record your time for the digest | add `--minutes 5` |
| New limit for an experiment | `factory answer <record> resume --ceiling 50 --writer owner:cli` |

For a software lab, write `factory-sw` instead of `factory`.

Some answers work only in the terminal: signatures, overruling, the judge level, and running a task again when its change is already on `main`.

You may answer `"other: ..."` with your own text. The factory records it. If it cannot read a clear choice from it, a research project asks the same question again.

## What happens to the work meanwhile

| Question | What waits | What goes on |
|---|---|---|
| Task on hold | The later tasks of this project | Other projects |
| Research: rounds used up, or lab head asks | The whole project | Other projects |
| Software: an author's question that does not block | Nothing. The author goes on with its own recommendation | Everything |
| Software: an author's question that blocks | The gate of the stage stays closed | Tasks already in the queue |
| Software: a contradiction in the build | The work packages that it touches | The other work packages |
| Software: the project hangs | Everything in this project. Queued tasks are cancelled | Other projects |
| Experiment: spending limit | The trials of this project | Other projects |
| Disk nearly full | Tasks that write large files | All other tasks |

## What your answer changes

The program checks first whether the choice is possible now. If not, it refuses it and the question stays open. Then it writes your decision, closes the question and carries out the choice in one step.

| Choice | Effect |
|---|---|
| Run the task again | The task goes back into the queue, with its tries counted from zero |
| Let the lab head plan another way | The task is cancelled and the lab head gets a task with your answer |
| More rounds | The project is active again with a higher limit |
| Reopen an earlier stage | The project goes back. Later stages are done again |
| A different answer than the author assumed | A new round with your answer as a finding that must be repaired |
| Stop the project | Waiting tasks do not start any more. All records stay |

## What is recorded

- **The question** gets the answer, your note, the number of the decision and the writer.
- **A decision** is a new row with the exact words, the writer, the time and where it came from. You write as `owner:cli` or `owner:web`. The judges write as `judge:panel` and the program as `policy:auto`. A panel answer never counts as yours.
- **An event** holds the effect.
- **The two advising judges** each leave a record with choice, reasons and confidence.

## Overrule the judges

```
factory-sw overrule <record> "<choice>" --writer owner:cli
```

This works for answers of the panel and of the program. The first answer stays in the record. Your own answer cannot be overruled. To change your mind, give the project a new direction or start a new task.

## Set the level

| What | Command |
|---|---|
| For a new lab | `factory-sw lab <lab> --judge-level 2 ...` |
| For one project | `factory-sw hip-policy <project> --judge-level 3 --writer owner:cli --reason "..."` |

The level of a project beats the level of its lab. The newest setting counts, and each change is a decision row.

## Reminders

In the software factory, the supervisor sends a message when a question first waits for you, and again after 24, 72 and 168 hours. It uses the command in `FACTORY_PUSH_CMD`, or a desktop message. A real one:

```
factory: demo-t02 waits for you (25 h)
HIP 5: Task 1 (critic) is on hold. Answer: factory answer 5 "<option>"
```

The research factory has the same command, `factory supervise`, but no timer for it. There, questions are on the web page and in the daily digest. The digest marks those older than 7 days.

## Example one: a study that does not pass its review

**1. The cause.** Project `demo-t01` is at the design stage. The critic answers `REVISE` for the sixth time. The runner counts, sets the project to `waiting` and writes the question.

**2. The question**, record 18:

```json
{
 "action": "revise_limit:3-design",
 "short": "T01: do people repeat choices?: 6 REVISE verdicts at 3-design",
 "happened": "The reviewers asked for revision 6 times at stage 3-design. The project waits. Serious findings per review in this series: 1, 1, 1, 1, 1, 1.",
 "blocks": "All work of project demo-t01.",
 "options": ["allow 6 more rounds", "stop the project"],
 "effects": {
  "allow 6 more rounds": "The project goes on. After 6 more verdicts of revise at this stage you are asked again.",
  "stop the project": "The project ends here. All records stay."},
 "recommendation": "",
 "reason": "The number of serious findings has not fallen over these rounds. The program cannot tell whether the work or the reviews are at fault: read the last review.",
 "if_nothing": "The project waits. Nothing is lost."
}
```

**3. Meanwhile.** No task of `demo-t01` starts. Other projects go on.

**4. The answer.** You read the last review and decide that the work is worth more rounds:

```
$ factory answer 18 "allow 6 more rounds" --writer owner:cli --source terminal
applied {'decision': 1, 'effect': 'project active again, 6 more REVISE rounds'}
```

**5. The record.** The question now also holds:

```json
{"status": "applied", "answer": "allow 6 more rounds", "note": "", "decision": 1, "writer": "owner:cli"}
```

And decision 1 says:

```json
{"id": 1, "scope": "interaction point", "affects": "record 18", "writer": "owner:cli", "source": "terminal",
 "verbatim": "T01: do people repeat choices?: 6 REVISE verdicts at 3-design: allow 6 more rounds"}
```

**6. The effect.** The project is active, and the lab head's waiting task can start. A second answer changes nothing:

```
$ factory answer 18 "stop the project" --writer owner:cli
already {'decision': 1, 'why': 'this point is already answered'}
```

## Example two: a default port in a software project

**1. The cause.** Project `labT-s01` is at the requirements stage. Its lab has judge level 2. The author finds no port in the brief and asks.

**2. The question**, record 12:

```json
{
 "class": "design", "importance": 2, "raised_by": "req_author", "action": "hip",
 "short": "port default",
 "question": "Which default port?",
 "evidence": [{"locator": "docs/requirements.md:1", "note": "no port given"}],
 "options": ["7690", "8080", "leave unset"],
 "do_nothing_option": "leave unset",
 "recommendation": "7690", "assumed": "7690",
 "blocking": false
}
```

**3. Meanwhile.** The question does not block. The author wrote the requirements with 7690, and the check and the reviews go on.

**4. The judges.** Importance 2 is not above level 2, so the panel gets three tasks:

```json
{"kind": "hip_panel_queued", "record": 12, "importance": 2, "level": 2, "tasks": [11, 12, 13]}
```

Both judges choose 7690, and so does the adjudicator:

```json
{"status": "applied", "answer": "7690", "answered_by": "judge:panel", "decision": 2,
 "panel_confidence": "high", "panel_dissent": "", "note": "both agree"}
```

The author had assumed the same, so nothing has to change.

**5. You see it differently.**

```
$ factory-sw overrule 12 8080 --writer owner:cli --source terminal
applied {'decision': 3, 'effect': 'requeued'}
```

**6. The record** keeps both answers:

```json
{"answer": "8080", "answered_by": "owner:cli", "decision": 3,
 "overruled": {"answer": "7690", "by": "judge:panel", "decision": 2}}
```

**7. The effect.** The requirements stage gets round 2. The author's new task has your answer as a finding:

```json
{"round": 2, "review": [{"id": "HIP-12", "severity": "major",
  "issue": "HIP answered differently from the assumption: 8080",
  "fix": "apply the decision: 8080"}]}
```

After that, the check and the reviews run again.

## Known gaps

- **An answer can come too late.** In a software project, some choices are checked only after your answer is written, for example when the project has moved to another stage. The effect then begins with `REFUSED`, nothing changes, and the question is closed all the same. The web page then says that the answer had no effect.
- **Research has no timer for reminders** and no judges.
- **Planned, not built:** the HIP interviewer ([requirements](requirements/hip-interviewer.sdoc)). It lets you discuss a question in the browser, and pass named questions to an expert.
