[Overview](README.md) · [Rules in detail](../SOFTWARE.md)

# Stages, gates and repairs

**The question of this page: a programmer finds an error in the design. In which stage is the project then?**

It is still in Build. "Build: 5 of 12 packages finished, 3 wait. 1 repair: what WP-01 offers, with the designer." This holds for projects that started after 30 December 2026. Older ones go back to an earlier stage, as the end of each stage page says.

## Parts

A project has five kinds of parts. Each is a file or a piece of one, and depends on others.

| Part | Where it stands | Depends on |
|---|---|---|
| Requirement | `docs/sdoc/requirements.sdoc` | nothing |
| Offer: what a package gives to the others | `docs/offers/WP-01.md` | its requirements |
| Check plan | `factory-build.json` and the settings of the tools | nothing |
| Test | one test file, for one package or for whole requirements | its requirements and offers |
| Package | the code in its folders | its offer, its tests and the offers that it uses |

The proof of a part names its version and the versions of all it depends on. When something below it changes, it is **in doubt**: its tests run again, or a reviewer looks again and gets the difference of what it depends on. Only when that fails, somebody works on it. The reviewer decides first and not the author, because the author would judge its own work, and the reviewer has to agree in any case.

A requirement, an offer or a test that its author **removes** counts until a review agrees. The reviewer gets the difference and says whether less is verified or required than before.

## Stages and gates

Requirements, Design, Tests, Build, Verify and Release. A stage is done when its **gate** is passed. A gate is a list of conditions, and all must pass: a program says yes, or a review accepts. The [profile](../teams/software.md#the-way) lists them for each stage, with the brief that tells the reviewers what to look for. To add a reviewer, change the gate in `team.toml`: [Teams](../TEAMS.md#the-fields-of-teamtoml). No gate of this team waits for a person.

- **A part is finished** when the conditions that concern it passed for exactly this version.
- **The gate is passed** when all parts of its stage are finished. Build, Verify and Release also check the product as a whole.
- **A repair** sends one part through its conditions again. All others stay finished.
- **A small finding never fails a review.** It is a note that goes on.

A stage that is done never opens again. The one exception is your choice "design again as a whole".

## From an error to its repair

1. **Report.** An agent or a check names the part, gives evidence and says how heavy the error is. The project goes on.
   - **Blocking:** the product would be wrong, or the next stage could not build or test it. Only this can become a repair.
   - **Small:** all else. It becomes a note to later authors and reviewers. So a review that accepts ends the work on its parts.
2. **Decision.** If a check shows where the error is, or an adjudicator confirmed it, the repair starts at once. Else the AI judges decide. This is a question of [risk level](../HIPS.md#risk-levels-who-may-decide-what) 2: with your line below 2, you decide. The author never decides.
   - **Errors in requirements** that are reported together go to one panel. It gets your charter, your changes and your answers. Your words always win, the newest first, and a judge has to quote them. A program checks the quote.
   - **You are asked** only when a repair would go against your words or change what you asked for, or when the judges cannot agree.
3. **Repair.** The author of this part repairs it. The files of all other papers and tests are locked. The program checks, then reviewers judge the difference. A requirement or an offer has two reviewers and an adjudicator. Several requirements in one repair are written and reviewed together.
4. **What depends on it** waits. Afterwards it is in doubt and proves itself again.

If the author needs to change one more part, it asks, and the judges decide.

An answer that differs from what the work assumed becomes a repair or new work in the same way. A condition of the judges is a note. A change that you want is a repair too (`factory-sw amend`). A change that names `REQ-012` is a repair of that requirement.

## Limits

| What happens | Then |
|---|---|
| A try fails, or its worker dies | The next try starts from the work of the last one, with the reasons. What fails in the check of the program never reaches the main branch. Requirements, offers and tests reach it after that check and before their review, and nothing is built on them before the review has passed |
| A programmer fails because of an error in a test or an offer, and reports it | When the error is confirmed, this try does not count |
| Somebody cancels a task | The work it belongs to counts as a failed try and starts again |
| Three tries fail, or a part needs its third repair | You choose: three more tries, set its requirements aside, design again as a whole, or stop. All else goes on |
| The requirements are larger than the limit | Their author cuts them, once for this charter. If they are still over it, they pass this condition, and the first review after the cut gets the numbers and judges the size |
| Judges have agreed to three repairs in one of the first three stages | Later reports wait until the next stage begins, and hold nothing |
| Eight checks of the whole product fail one after the other, or the money limit is reached | Everything stops, and you choose: go on or stop |
| Nothing can start and nobody was asked | The program reports its own error |

Only you answer these questions. A requirement that you set aside counts again when you change it.

Work of agents that is running already is finished also at the money limit.

## What the reviewers see

The first real review of a part covers all of it. A try that failed in the check of the program was no review. Later reviews get the difference and the findings of the last one. Small findings that stop nothing go on to the next authors and reviewers as conditions.

## A project from before

```sh
factory-sw switch labT-s01 --writer owner:cli
```

This works while the project is in Requirements and none of its tasks runs. A change that waits in the queue is kept, and so are the small findings of the last review. With your line at 2 or higher, open questions about errors in requirements go to the judges. This needs no command, also for a project that was switched before. The existing requirements then get one full review.

## Not there yet

- One task runs at a time in a project. The rules allow more.
- The tests of a package run with the real code of the packages it uses. So packages are built in the order in which they use each other.
- There is no choice to go back to a saved version.
- The web page shows only the sentence, not a picture of the parts.

The rules are in [`state.py`](../../factory/packs/software/state.py), and [`flow.py`](../../factory/packs/software/flow.py) starts the work.

---

[Overview](README.md) · [Rules in detail](../SOFTWARE.md)
