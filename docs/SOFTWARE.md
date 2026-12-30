# Software factory

The rules of the software team in detail. For a first look read [its page](../factory/packs/software/README.md), and for a tour with example files [the software lab, stage by stage](software-lab/README.md). [Install](INSTALL.md) covers the setup.

The command is `factory-sw`: the same program as `factory`, with the software team and a state folder of its own (`~/.local/share/factory-sw`). So its ledger never mixes with that of the research team.

## Lab and projects

You give a lab a charter, which is the product brief, and a [judge level](HIPS.md#who-answers-the-judge-level). Its lead writes product cards, and an accepted card becomes a project. A lab works on one project at a time.

```sh
factory-sw lab labT --title "Lab T" --charter-file labs/example-charter.md --judge-level 2
factory-sw pilot
```

After a change to the code of the factory, restart the pilot. Work that was running goes back into the queue.

The **supervisor** (`factory-sw supervise`) runs every five minutes from a timer. It cleans up after dead workers, starts the pilot when work can run, and [reminds you of open questions](HIPS.md#what-waits-and-what-your-answer-does) and of projects in which nothing moves.

## Stages

The stages count from 1 to 6 here and on the web page, and from 0 to 5 in the code (`0-requirements` to `5-release`).

| Stage | What opens the next one |
|---|---|
| [1 Requirements](software-lab/requirements.md) | The document is complete and testable |
| [2 Design](software-lab/design.md) | Every MUST is covered. The build file is then frozen |
| [3 Tests](software-lab/tests.md) | The tests run and fail for lack of code. They are then frozen |
| [4 Build](software-lab/build.md) | The whole suite passes and the product starts |
| [5 Verify](software-lab/verify.md) | Every MUST is verified |
| [6 Release](software-lab/release.md) | Everything passes again, documents and archive exist |

Each also needs an ACCEPT of the adjudicator. The linked pages list every check.

### Stages, gates and repairs

A project that started after 30 December 2026 never goes back to an earlier stage. An error in a finished part gets a **repair** beside the work: a report, a decision, a new version and a review of the difference. Only what depends on this part waits. After three failed tries you decide. [Stages, gates and repairs](software-lab/repairs.md) has the rules, and the command that switches an older project. The next section, contradictions and hangs below are for older projects.

### Rounds

- A stage has 3 rounds of review. A failed program check goes back to the author before any reviewer runs, up to 3 times in a pass through the stage, in the build 6 times. Over all rounds a stage gets 12 such returns. Then there is a question.
- In the build, a failure that is still there after 2 repairs raises a question earlier.
- After a failed check in the build, only the failed tests run again. When they pass, the full check runs, and then the reviewers.
- A defect that is found in verify or release goes back to the build.

### The implementer can run the tests

One tool runs the static checks, the build and the frozen tests on a copy of the work, in the sandbox. It takes only the names of test groups. The limits are 12 calls and 3,000 seconds for each task, 900 seconds for each call. The result opens no gate.

### Tests that pass and fail on the same code

A failing test runs once more on the unchanged code. If it passes then, it is *unstable* and never counts as passed. The project goes back to the tests stage without using up a round, and the test author must name the cause. A wrong test must be changed. A defect of the product goes to the implementer. The release stays closed while an unstable test has no cause. A check with 40 or more failures is not repeated.

### When design and tests contradict each other

The implementer reports the conflict with its evidence, and you get a question: change the tests, the design or the requirements, or go on. The work package and those that depend on it wait, the others go on. The recommendation is the stage whose file the evidence shows to be wrong, and "go on" when the evidence shows none. From the fourth such question in one build on, only you answer.

## Saved versions

When the build is accepted, the factory saves the product: a git tag (`B1`, `B2` and so on), an archive of the source and a record of how to start it. It does so only when the tests, the build, the start and the reviews all belong to exactly the same code. Otherwise a note says why, and the project goes on. A tag is never moved, and a build that changes nothing is not saved again.

The archive is made from the files that were checked, because `git archive` can leave out files. Only `docs/context` is missing in it: it describes the build machine. The archive of the release is made in the same way.

## When a project hangs

A project may use 8 checks since its last saved version. Failed short checks count too. Only a new saved version or your answer starts the count again. You can also set a [money limit](COSTS.md#cost-limits), and there is none by default. At either limit all work of the project stops, and only you can answer:

| Choice | When you can choose it | What it does |
|---|---|---|
| Set requirements aside and finish | The check fails only because of tests of these requirements, and another tested requirement is left | Full check and review again, then verify and release |
| Return to the last saved version | There is one, and the product has changed since | Its files come back as a new commit, then verify. Nothing is removed from the history |
| One more budget | Once for each saved version, or once for each money limit that you set | The work goes on where it stopped |
| Stop the project | Always | The project ends |

The money limit is checked when a round or a stage begins, so work that is queued already may go over it.

**A requirement that is set aside** excuses only its own failing tests, and only those that existed when you decided. A crash, a missing report or a skipped test is never excused. The README and the known limits of the release must name it, or the factory refuses the release. When its text changes, it counts again.

## Traceability

The requirements are a [StrictDoc](https://strictdoc.readthedocs.io) document that the requirements author writes. The program writes the other documents of the trace: design, tests and verification. So an agent cannot write a test result. [Follow one requirement](software-lab/trace.md) shows them all.

- **Fixed test ids.** A comment line `@test TST-0042 REQ-014 WP-03` in a test file gives a test its id and says what it proves. The name of the test starts with the id, in Python `test_tst_0042_...`. A repeated case adds its parameter: `TST-0042[no-key]`. The check refuses missing and double ids. When an id disappears or names another test, the author and the reviewers are told, and nothing fails.
- **Versions.** Each check records which version of each requirement, design part and test it saw. This is a record only. It never skips a test or a review.
- **Older projects,** from before 28 December 2026, have the requirement in the name of the test instead.
- **The factory itself** has its requirements in [`software-factory.sdoc`](requirements/software-factory.sdoc), with links to the code and the tests ([published](https://otherland223.github.io/vegapunk/requirements/)).

## Review

- **Primed reviewer:** knows the charter and the earlier results, and judges as the one who will use the work.
- **Unprimed reviewer:** can open only the files under review and the result of the check. From design to verify these include the requirements.
- **UX reviewer** (build, verify and release): judges the screenshots of the running product. An ACCEPT must name each overview sheet that it opened.
- **Adjudicator:** sees the work, the check and all reviews of the round, but not the charter. It confirms or dismisses each finding.

The program calculates the verdict from the confirmed findings: one that is serious means REVISE, whatever the adjudicator writes. An ACCEPT with a serious finding, or one that names nothing it used for the check, is refused. A review that is incomplete runs once more.

## HIPs

When an author has a question, it goes on with its own recommendation until the answer comes. If the answer is different, the affected work is done again. [Questions to you](HIPS.md) has all causes, the levels of importance, and which questions always come to you.

## Safeguards

[How it works](HOW-IT-WORKS.md#safeguards) lists those of every team. These also hold for software:

- **Build commands cannot be weakened.** The build file has fixed fields without free shell commands, and is frozen with the design.
- **The product must really start.** Build, verify and release each start the service and ask it something, or run the declared commands of a [command-line product](software-lab/design.md#a-command-line-product) and compare what comes out. A Python package runs from its installed wheel, without the source tree.
- **No project code with network.** During an install npm scripts are off, and packages come only from an index. Refused are an `.npmrc`, workspaces, dependencies by git, path or web address (a wheel is allowed), and Python metadata that needs code of the project.
- **Licences.** The licences of the installed npm and Python packages are compared with a list of banned ones.
- **No way out through git.** Git on the work of an agent has its own sandbox, without network, home folder or global settings. A repository inside the repository and a link under `docs/` are refused.
- **No way out through output folders.** Each part of the check gets a fresh output folder, and the runner's own files lie outside of it.
- **Limits.** The size of the output is limited, and a check stops when less than 5 GB of disk are free.

## Known gaps

- A MUST that only you can demonstrate [has no clean way through yet](software-lab/verify.md#when-it-goes-back).
- The implementer can read the tests, so they are frozen but not hidden.
- No program follows the install steps of the release. That is left to the reviewers.
- A Python package may only have wheels as dependencies, and one project builds at most one package. Its wheel is not signed or published.
