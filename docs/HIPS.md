# Questions to you (HIPs)

When the agents cannot go on, or a decision is not theirs, the factory asks you. Such a question is a **HIP (human interaction point)**: a record in the [ledger](CORE.md#the-parts) that says what happened and gives choices.

- **No time limit.** Nothing is decided because time passed.
- **One answer.** A second one is refused.
- **The program acts on it,** without an agent in between.

When a team lacks knowledge, it invites an expert to [an interview](INTERVIEWS.md).

## Risk levels: who may decide what

<a id="importance"></a><a id="who-answers-the-judge-level"></a>
<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/risk-levels-phone.svg">
<img src="../assets/risk-levels.svg" width="820" alt="Four risk levels, from 1, small, to 4, cannot be undone. The owner sets a line, here at 2. The owner decides above it. AI judges answer at and below it, in the software team only. The program raises a security question that an agent rated 1 to level 3. The owner can overrule the judges.">
</picture>
</p>

**What may the agents decide alone?** Their own work inside a task. AI judges answer a question only if its level is at or below the line that you set, and only in the software team. In all other teams every question comes to you.

| Level | Meaning | At least this for the classes | Who answers with the line at 2 |
|:-:|---|---|---|
| 1 | Small and local, cheap to undo | interpretation, information | AI judges |
| 2 | One part or one stage, can be undone | scope, plan, design, verification, targets, dispute | AI judges |
| 3 | Scope, acceptance or release, costly to undo | external, release, compliance, security, conflict | You |
| 4 | Cannot be undone: data loss, money, security, effects outside | none, the author sets it | You |

**What may they not decide?**

- *Never an agent or a judge:* the line, overruling the judges, a signature on a study, the start of a signed study, the release of its hold, a new spending limit, a looser check, a new direction for a project.
- *Always yours, at any line:*
  - a task whose change reached `main` without a full record
  - a full disk
  - a question without choices
  - a software project that hangs
  - a money limit that is reached
  - how a project with several teams goes on after each team
  - a limit reached again after more rounds were allowed, or on a stage that does not get better
  - a fourth contradiction between design, requirements and tests in one stage
  - a review that is incomplete again after one more try
  - a failed export of the requirements
  - a stage that stands still again after the same question
  - a question on which the judges failed, or chose something that the program refused

**Who sets the line?** You, from 0 to 4, for a lab or for one project. The project's own line wins, the newest one counts, and each change is a decision in the ledger. The start setting is 0: you answer everything.

> [!WARNING]
> With the line at 4, the judges also answer questions that cannot be undone. Only what the two lists above name still comes to you.

```
factory-sw lab <lab> --judge-level 2 ...
factory-sw hip-policy <project> --judge-level 3 --writer owner:cli --reason "..."
```

**What if an agent rates its own risk too low?** The program raises the level to the lowest one for the class of the question. It never lowers a level. A security question rated 1 becomes 3. The record keeps both.

**How do the judges decide?** One knows the charter and your earlier decisions. One sees only the question and its evidence. A third reads both and must pick one of the choices. From line 1, the program confirms questions that only inform, without a judge. You can overrule judges and program later:

```
factory-sw overrule <record> "<choice>" --writer owner:cli
```

Both answers stay in the record. Your own answer cannot be overruled: give the project a new direction instead. The two advising judges each leave a record with choice, reasons and confidence.

**What is the proof?**

| Rule | Code | Test |
|---|---|---|
| Too low a level is raised | `importance` in [`hips.py`](../factory/core/hips.py) | `test_importance_floor` in [`test_software_units.py`](../tests/test_software_units.py) |
| Both levels are kept, and a raised question passes no judge below its new level | `rate`, `sweep` | `test_both_levels_are_kept` |
| No agent sets the line | `set_policy` | `test_the_line_is_not_set_by_an_agent` |
| Some questions are always yours | `owner_only` | `test_owner_only` |
| Judges answer up to the line, under their own name | `sweep`, `ingest` | [`test_software.py`](../tests/test_software.py), a whole project at line 4 with a fake `claude` |
| Only you overrule, and both answers stay | `overrule` | `test_overrule` |

**What it does not do**

- The agent also picks the class. A question in the wrong class gets the wrong lowest level, and no program notices.
- No class forces level 4. Only the author gives it.
- Only questions have a level. A change that raises no question is not rated. Checks, reviews and the guard hold it.
- The four levels are words, not a calculated risk score.
- Nobody has measured how often judges and owner agree. All judges are the same AI model, so they can share a mistake.
- An owner's name is refused inside an agent run. This does not hold another program with your user rights.

## When a question arises

| Team | Cause | What you decide |
|---|---|---|
| Every team | A task failed too often, or broke a rule | Run it again, cancel it, or stop. In a research lab also: let the lab head plan another way |
| | The disk is nearly full | Free space, or cancel the waiting task |
| | A stage has nothing left to do and its gate is closed | Plan more work, or stop |
| | The money limit of the lab is reached | A new limit, or stop the lab |
| Several teams | A team has finished its part | Go on, change direction, or stop |
| | A team cannot go on, or the money limit is reached | Look again or give a new limit, change direction, or stop |
| Discovery | Two reviews refused the brief | One more round, or stop |
| Research | Reviewers asked for revision 6 times at one stage (2 in a signed study) | More rounds, or stop. After the paper review also: back to the analysis |
| | The lab head planned 15 rounds (5 in a signed study) | More rounds, or stop |
| | The lab head has a question of its own | One of its 2 to 4 choices, each tied to a plan |
| | The main number differs from the blind second calculation | Go on with a visible mark, or stop |
| | The main number cannot be calculated from the data | Change the plan, or stop |
| | A card fits a signed study | Whether to start it |
| | A signed study ends, or its result differs in the repeat | Release, pause or stop |
| | The factory's own auditor proposes to loosen a check | Yes or no |
| Software | An author or reviewer has a question | One of its choices |
| | Review or repair rounds of a stage are used up | More rounds, go on with open findings, or stop |
| | The same failure comes back after two repairs | One more try, reopen an earlier stage, or stop |
| | Design, requirements and frozen tests contradict each other | Which of them is right |
| | A review is incomplete twice | Run it again, or stop |
| | The export of the requirements fails for a technical reason | Run the check again, or stop |
| | Eight checks without a saved version, or your money limit is reached | Set requirements aside, go back, one more budget, or stop |
| | It lacks knowledge about its subject | When nobody on [your list](INTERVIEWS.md#your-list-of-experts) fits: invite an expert, answer it yourself, or go on without |
| Experiments | The spending limit of a design is reached | A new limit, or stop |
| | Trials fail for technical reasons | Go on, or stop |

Some records only inform you: their one choice is "noted".

## How you answer

A question says what happened, the choices, what waits, and what happens if you do nothing. Research and core questions also say what each choice does. The recommendation may be empty. A software question may have a `default`, which the program never applies by itself.

**On the web page.** Open the project marked "Needs you" and press a choice. You can add a note. In a software project you can also give a new direction in your own words, and choose the stage from which the work starts again.

**In the terminal.** `factory answer <record> "<choice>" --writer owner:cli`, for a software lab `factory-sw`, for a project with several teams `factory-project`. Add `--note "..."`, `--minutes 5` (your time, for the digest) or, for a money limit outside the software team, `--ceiling 50` (the new limit).

Signatures, overruling, the line, and running a task again whose change is already on `main` work only in the terminal.

You may answer `"other: ..."` in your own words. If a research project cannot read a clear choice from it, it asks again.

## What waits, and what your answer does

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/question-life-phone.svg">
<img src="../assets/question-life.svg" width="680" alt="A question starts in the work and waits for the owner. The work that it holds stands still and goes on when the answer becomes new tasks. Other projects go on all the time.">
</picture>
</p>

| Question | What waits | What goes on |
|---|---|---|
| Task on hold | The later tasks of this project | Other projects |
| Research: rounds used up, or lab head asks | The whole project | Other projects |
| Software: a question that does not block | Nothing. The author goes on with its own recommendation | Everything |
| Software: a question that blocks | The gate of the stage | Tasks already in the queue |
| Software: a contradiction in the build | The work packages that it touches | The other work packages |
| Software: the project hangs | Everything in it. Queued tasks are cancelled | Other projects |
| Experiment: spending limit | The trials of this project | Other projects |
| Disk nearly full | Tasks that write large files | All other tasks |

The program first checks whether the choice is possible now. If not, the question stays open. Then it writes your decision and carries it out. "Stop" keeps all records. An answer that differs from what the author assumed starts a new round, with your answer as a finding that must be repaired.

The decision has the exact words, the time and the writer: `owner:cli` or `owner:web` for you, `judge:panel` for the judges, `policy:auto` for the program.

**Reminders.** In the software factory, you get a message when a question first waits, and after 24, 72 and 168 hours, through `FACTORY_PUSH_CMD` or on the desktop. The research factory has no timer for it: the daily digest marks questions older than 7 days.

## Example: a default port

From a run with a stand-in for Claude Code, shortened. The line is 2. The brief names no port, so the author asks, record 12:

```json
{"class": "design", "importance": 2, "raised_by": "req_author", "question": "Which default port?",
 "evidence": [{"locator": "docs/requirements.md:1", "note": "no port given"}],
 "options": ["7690", "8080", "leave unset"], "recommendation": "7690", "assumed": "7690", "blocking": false}
```

The author goes on with 7690. The judges get the question, and all three choose 7690:

```json
{"status": "applied", "answer": "7690", "answered_by": "judge:panel", "panel_confidence": "high", "panel_dissent": ""}
```

You decide otherwise:

```
$ factory-sw overrule 12 8080 --writer owner:cli --source terminal
applied {'decision': 3, 'effect': 'requeued'}
```

The author gets a new round with your answer:

```json
{"answer": "8080", "answered_by": "owner:cli", "overruled": {"answer": "7690", "by": "judge:panel", "decision": 2}}
{"round": 2, "review": [{"id": "HIP-12", "severity": "major", "fix": "apply the decision: 8080"}]}
```

## Known gaps

- **An answer can come too late.** In a software project some choices are checked only after your answer is written, for example when the project moved to another stage. The effect then begins with `REFUSED`, nothing changes, and the question is closed all the same. The web page says that the answer had no effect.
