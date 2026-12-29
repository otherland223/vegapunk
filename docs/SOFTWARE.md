# Software factory

The software factory is the factory core with the software pack (`factory/packs/software`). It shares the
core with the research factory: ledger, runner, guard, worktrees, gates, lifecycle, digest, owner actions.
It runs on its own state folder, so the two ledgers never mix.

This page is the reference. For a guided tour with example files, see [the software lab, step by step](software-lab/README.md).

The command is `factory-sw` ([install](../README.md#install)). It is `factory` with `FACTORY_PACK=software` and
`FACTORY_STATE=~/.local/share/factory-sw`.

## Lab and projects

A lab gets a charter (the product brief) and a judge level: how important an open question (a HIP, human
interaction point) may be for the AI judges to answer it. Its lead writes product cards. Two reviewers
and an adjudicator review them. An accepted card becomes a project with its own git repo.

```
factory-sw lab labT --title "Lab T" --charter-file labs/example-charter.md --judge-level 2
factory-sw pilot
```

Operator note: workers keep the pack code they started with. After a change to the factory or pack code, restart
the pilot (`systemctl --user restart factory-sw-pilot` or stop and start `factory-sw pilot`); the reaper requeues
interrupted runs. Runner tasks always start a fresh process, so mixed versions fail with scope errors otherwise.

Supervisor (SF-OPS-001): `factory-sw supervise` runs every 5 minutes from a user timer. It reaps dead runs, starts
the pilot unit when a task can run, and pushes the owner about points only the owner can settle (at first sight,
then after 24 h, 72 h and 168 h) and about active projects with nothing to run. The channel is `FACTORY_PUSH_CMD`
(title and body are appended), else `notify-send`. Install once (the owner does this):

```
ln -s "$PWD/bin/factory-sw" ~/.local/bin/factory-sw
cp systemd/factory-sw-pilot.service systemd/factory-sw-supervise.{service,timer} systemd/factory-sw-cp.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now factory-sw-supervise.timer factory-sw-cp.service
```

The control plane of the software state (`factory-sw-cp`) serves
http://factory-sw.localhost:7470 on loopback, with its own login under `~/.config/factory-sw-cp`.

Keep a frozen copy of the pinned Claude Code for this factory with `factory-sw freeze-claude` ([Install](INSTALL.md#pin-claude-code)). An update of your own Claude Code then does not stop the runs.

## Stages

Each project runs six stages. Every stage has the same shape: the author writes the artefact, the runner
checks it, two reviewers review it (three in build, verify and release), and an adjudicator decides. In verify the
runner's check comes first, and the verifier reports from it. The numbers 0 to 5 are those of the code; the guided
tour counts from 1 to 6.

| Stage | Author | Runner check (deterministic) | Gate |
|---|---|---|---|
| 0 Requirements | requirements author (after the environment survey) | StrictDoc reads the document; it matches the record; ids, acceptance criteria, vague words; at least one MUST | `pass:req_check` + ACCEPT |
| 1 Design (one phase) | designer: design doc, build manifest, package manifests | every MUST traced or deferred with a scope HIP; every requirement in the verification plan with a fitting instrument; work-package scopes disjoint from each other and from the tests; manifest valid; dependencies install; licences | `pass:design_check` + ACCEPT, then the manifest is frozen |
| 2 Tests | test author: the red suite, before any code | every test-verified MUST and every work package cited in a test file; the suite runs and writes JUnit; every test has a fixed id and links (below); no skipped test; no MUST whose tests all pass before any code | `pass:red_check` + ACCEPT, then the tests are frozen |
| 3 Build | implementer, one run per work package, each with its own write scope | install, checks, build, tests, smoke start, screenshots: all green, test count not below the red suite, every test-verified MUST and every work package has passing tests | `pass:green_check` + ACCEPT |
| 4 Verify | verifier: matrix and residuals, from the runner's matrix | full green run plus the smoke start (service up on loopback, probe passes) | `pass:verify_check` + ACCEPT |
| 5 Release | release author: README, operations, changelog, service files | green run, smoke, README, operations and changelog present, every MUST verified in the trace, source archive with hash and with the trace of this check (it holds the verifier's verdicts) | `pass:release_check` + ACCEPT, then "reported" |

A failed check sends the round back to the author before any reviewer runs. A product defect found in verify or
release reopens the build stage, which owns it. Rounds per stage: 3 adjudicated rounds (2 revisions plus a terminal
round), and 3 check returns (6 in build). Then a round-limit HIP.
One stage gets at most 12 check returns in total, also after a reopen, unless the owner amends the project or a HIP
extends it. In build, a failure that survives 2 fix rounds raises a "stuck" HIP before the limit.

Build fix rounds are focused. After a failed check, only the implementer runs, then a `focus_check`: build,
static checks and the test steps that failed last time. It stops at the first step in which no case passed;
the steps it skipped keep their last failure count, so the churn guard sees no false gain. Only a clean focused
check queues the full `green_check`, and only a full check reaches the reviewers.

**Self-runs.** The implementer has one tool, `mcp__factory__run_tests` (`selfrun.py`), next to its file tools. It runs
the static checks, the build and the named test steps of the frozen manifest on a copy of the worktree, with the
runner's sandbox code. Its only argument is a list of step names. The network is on only for the dependency install,
where no file of an agent is present. Limits: 12 calls and 3000 s per task, 900 s per call. Each call is a `self_run`
event with the task, time and result. The runner's own check stays the only gate.

**Unstable tests.** A check reruns each test step that has a failing case once on the unchanged code. A case with a
pass and a failure on the same code hash (in the check and its rerun, or in two checks) is `unstable`: never counted as
passed. The project goes back to the tests stage with the evidence and no fix round is used. The tests author answers
each one with its cause (`unstable` in its result). The owner `test` needs a changed test file; the same code stays
unstable whatever the answer says; the reviewers see the answers. A product defect goes to the implementer before the
suite runs again. The release gate stays closed while one has no cause. A check with 40 or more failures is not rerun.
Every round over all packages has the open product defects in its context; one counts as given when such a round has finished,
and the build and the release wait for that.

**Design conflicts.** A conflict names its work package, an item, what it contradicts and the evidence. It is a
blocking HIP: the work package and those that depend on it wait, the others go on, and no check runs before the answer.
Options: tests, design, requirements or continue. The recommendation is the stage whose artefact the evidence cites
as wrong, the earliest one of several, and `continue` when no locator supports it. A decided conflict is not asked again.
After 3 questions in a build only the owner answers. A conflict closed without an answer (a reopen or an answer for another reason, a run
that ended late) stays in the context of every author until its work package is implemented again.
A build that resumes after the tests stage first builds the packages that were never finished, then runs the check.

**Saved working versions.** When the Build gate opens, the runner saves the product as a baseline (`baseline.py`): the git tag
`B1`, `B2` and so on, a source archive under `results/<project>/baselines/`, and a `baseline` record with the start command,
the code hash and the ids of the records in force. It does so only when the suite, the build and the service start passed on
one code hash, and the reviewers, the adjudicator and the main branch stand on exactly that hash. Otherwise an information
point says why, and the project goes on. A tag is never moved, and a build that adds nothing to the last baseline (same code,
requirements, design and list of what is set aside) is not saved again. The archive is written from the checked files, not by
`git archive`: a `.gitattributes` of the project could leave files out or change them. It is read back and must have the checked
code hash. Only `docs/context` is left out, because it describes the build machine. The release archive follows the same rule.

**The end of a hang.** A project may use 8 checks since its last baseline. Full checks count, and focused checks that failed.
No reopen, extension or owner direction restarts the count; only a baseline does, or the owner's answer to this question. The
owner may also set a money limit with `factory budget <project or lab> --usd N`; there is none by default. A run that started
and has no recorded cost counts with its budget, else its estimate; a run that never started counts nothing. The limit is read
when a round or a stage begins, so the work already queued may pass it. Checks from before 28 December 2026 do not count: an older
project has its 8 checks from then on. At a limit all work stops, judge panels too, and only the owner answers:

| Choice | Offered when | Effect |
|---|---|---|
| Set the named requirements aside and finish | the newest check fails only through tests of these requirements, and another requirement verified by test is left | the full check and its review run again, then verify and release |
| Return to the last baseline | there is one and the product changed since | its files as a new commit, its records written again, then verify; nothing is removed or rewritten. Conditions carried since then are out of force |
| One more budget, once | not used since the last baseline (money: since the limit was set) | the work goes on where it stopped |
| Stop the project | always | the project ends |

**Requirements set aside.** A failing test is excused only when every requirement it cites (in its `@test` line, in older
projects in its name) is set aside, it cites no work
package, and it was in the suite under that name when the owner decided. A crash, a missing report, a skipped test or fewer
cases than the frozen suite is never excused. A requirement whose text changes is in force again. The check, the trace, the
baseline, the verification matrix (`deferred`), `README.md` and the release's `known_limits` name each one; the runner
refuses a verification or a release that does not.

## Traceability (StrictDoc)

- **Lab projects:** the requirements are a StrictDoc document, `docs/sdoc/requirements.sdoc`, against the pack
  grammar (`factory/packs/software/sdoc/grammar.sgra`: REQUIREMENT, DESIGN_ELEMENT, TEST, VERIFICATION). The
  requirements author writes it; the runner validates it with StrictDoc and requires it to equal the structured
  record. From design on, every runner check composes the trace documents from the ledger (never an agent):
  `design-trace.sdoc` (components, decisions, work packages, deferrals to their requirements), `test-trace.sdoc`
  (each test with its result to the requirements and work packages it links to) and, in verify and release,
  `verification-trace.sdoc` (the runner's matrix; the release check adds the verifier's verdicts). The StrictDoc
  export runs in every full check, not in the focused check of a fix round; a parse error or a link
  to an unknown UID fails it. The HTML trace is kept with the run's results and with the release.
- **Test ids** (projects created since 28 December 2026, event `test_ids`): a comment line `@test TST-0042 REQ-014 WP-03`
  in the test file declares a test and holds its links. The test's name starts with the id (`TST-0042 rejects ...`, in
  Python `test_tst_0042_rejects_...`), and a repeated case adds its parameter (`TST-0042[no-key]`), because the name is
  all a JUnit report gives back. The StrictDoc UID is the id plus the parameter, so a new test changes no other id. The
  checks refuse a missing or duplicate id, a link in the name, two cases with one id and parameter, and a pytest
  parameter that is only a position. An id fault found in build goes to the tests stage. The red check also compares ids and
  links with the last suite the reviewers saw. An id that is gone, that now names another test or whose text is another, and
  a lost link go to the tests author and the reviewers (`test_id_changes`). This is a report and fails nothing.
- **Versions** (same projects): every check from design on writes a `versions` record: the content hash of each
  requirement, each design part, `docs/design.md` and each test, and on every link and result the version it saw. A
  test's version is `<its file>.<support files>`. Support is every file under the test globs that declares no test, so a
  changed fixture gives all tests a new version. The export shows the same in `VERSION` and `SEEN`. Nothing reads these
  hashes to decide: they never skip a test, a package or a review.
- **Older projects** keep the requirement ids in the test names and the numbers `TC-0001`, which are positions.
- **The factory itself:** `docs/requirements/software-factory.sdoc` holds the system requirements (SF-*).
  `@relation(SF-..., scope=function)` markers in the code and the tests link them; `strictdoc.toml` at the repository
  root enables source traceability. `tests/test_software_trace.py` fails when a requirement has no implementation
  relation, a test-verified one has no test relation, or a marker names an unknown UID.
  View: `strictdoc server .` or `strictdoc export --formats html . --output-dir /tmp/sf-trace`.

## Review

- **Primed reviewer:** reviews as the consumer. Sees the charter, the upstream artefacts, the check, the worktree.
- **Unprimed reviewer:** sees only the files under review and the check result (read scope enforced by the guard, no
  search). From design to verify, these files include the accepted requirements.
- **UX reviewer** (build, verify, release): judges the screenshots of the running product. An ACCEPT must name every
  contact sheet it opened.
- **Adjudicator:** sees the artefact, the check and all reviews of the round, not the charter. It upholds or dismisses every finding.
  The runner re-derives the verdict from what it upheld: any upheld blocker, major or false-green means REVISE.
- A reviewer ACCEPT with a blocker or major, or with no named instrument, fails the output check.
- An INCOMPLETE review is not a verdict: it is re-dispatched once, and the adjudicator waits.

## HIPs

A HIP is a decision memo: class, importance, question, evidence with locators, two or more options (one does
nothing), recommendation, default, what it blocks. The author continues with its recommendation as a
provisional choice. If the answer differs, the stage gets a new round that applies it.

The importance goes from 1 (local, cheap to reverse) to 4 (irreversible). The [table on the HIP page](HIPS.md#importance) has
all levels and the lowest level per class.

The **judge level** of the lab (0 to 4) decides who answers:
importance at or below the level goes to the **judge panel** (primed judge, unprimed judge, adjudicator, all on
the top model), above it to the owner. At level 4 the panel answers everything except the points that always go to the
owner (`owner_only` in `factory/core/hips.py`). Panel answers are decisions with writer `judge:panel`, listed in the
digest, reversible by the owner. Information points are acknowledged by policy. Runner points (held task,
round limit, idle stage) are HIPs too, with fixed options.

## Safeguards

[How it works](HOW-IT-WORKS.md#safeguards) lists them. These also hold for software:

- **Build commands cannot be weakened.** The manifest has a closed shape without free shell commands, and is frozen with the design.
- **The product must really start.** Build, verify and release each start the service and probe it.
- **Every run can be traced.** Each prompt file names its origin, and the ledger keeps the prompt hash of each run.
- **No shell for agents.** The implementer has one fixed tool that runs the frozen tests. Its own run never opens a gate.
- **No way out through git.** Git on a run's worktree has its own sandbox, without network, home folder or global settings. New objects are checked by their hash. A nested repository or a link under `docs/` is removed and refused.
- **No way out through output folders.** Each step gets a fresh `/out`. The runner's own files lie beside it, never inside.
- **Limits.** Output in memory is bounded, and a step stops when less than 5 GB of disk is free. After 8 checks since the last saved version, or at the money limit, you get one question.

## Files

- `factory/packs/software/pack.py`: stages, task types, prompts' context, checks, ingest, HIP answers
- `factory/packs/software/baseline.py`: saved working versions, the end of a hang, requirements set aside
- `factory/packs/software/build.py`: sandboxed install, checks, build, tests, smoke; JUnit; requirement matrix
- `factory/packs/software/selfrun.py`: the implementer's self-run tool (a local MCP server)
- `factory/packs/software/survey.py`: environment discovery (shapes, counts and key names, no values)
- `factory/packs/software/prompts/`: one prompt per role, plus `common.md`
- `factory/core/hips.py` and `factory/core/prompts/`: HIP importance, policy and the judge panel (core, any pack)
- `factory/packs/software/trace.py`, `factory/packs/software/sdoc/grammar.sgra`: StrictDoc trace of lab projects
- `docs/requirements/software-factory.sdoc`, `strictdoc.toml`: the factory's own system requirements and their trace
- `labs/example-charter.md`: an example charter
- `tests/test_software.py`, `tests/sw_driver.py`, `tests/fake_claude_sw/claude`: the lifecycle test;
  `tests/test_software_units.py`: unit checks; `tests/test_software_trace.py`: the system trace
