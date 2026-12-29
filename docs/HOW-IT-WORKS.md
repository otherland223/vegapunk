# How it works

The short version and the first figures are in the [README](../README.md#how-it-works). This page has the parts, the rules and the safeguards.

## What happens without you, and what comes to you

You write a short charter for a lab. The lab proposes project cards, reviews them and starts the good ones. Each project then goes through its team's stages until it is done. Open questions, such as a scope cut or a design dispute, become **HIPs** (human interaction points): short decision memos with options. In a software lab you set how important a question must be to reach you, and a panel of AI judges answers most of the others. In the research team, a lab head agent plans the next step, and the HIPs go to you. Each decision is recorded and listed in the digest, and you can overrule any of them.

## Why it works

We do not want one agent to carry a whole project and to judge its own work. So the work is cut up:

- **Short runs, one task each.** An agent gets one task, a fixed set of files it may write and a closed output schema. Then it stops.
- **State in a ledger, not in a chat.** Every task, run, record, review and decision is a row in one SQLite ledger. The runner owns the state. Agents only propose.
- **Gates in code.** Tests, checks and builds run in a sandbox, and the runner reads the results. An agent can never say "the tests pass": the JUnit file says it.
- **Reviews by other agents.** In the software team, a primed reviewer knows the whole project, and an unprimed one gets only the files needed to judge the work. From the build on, a third one looks at the screens. An adjudicator rules on each finding. In the research team, one critic reviews most stages, a second script recalculates the results without seeing the first script or its results (in exploratory studies it may use some of its [intermediate files](OPERATIONS.md#known-limits)), and the final report gets two reviewers and an adjudicator. The access and writing stages have no reviewer. These are AI reviews, not peer review.
- **The human decides what matters, and nothing else.** Each HIP has an importance from 1 to 4. In software labs, the judge panel answers the small ones. The owner gets the rest.

## The loop of a stage

Most stages run this loop. In the verify stage of the software team, the check comes first:

<p align="center">
<img src="../assets/stage-loop.svg" width="900" alt="The stage loop: an author agent writes inside its write scope. A deterministic runner check in the sandbox sends failures back as a fix round. On a pass, one critic reviews, or two reviewers and an adjudicator. REVISE starts a new round, ACCEPT opens the gate. When the rounds run out, the runner raises a HIP.">
</p>

A loop has a fixed number of rounds. When they run out, the runner raises a HIP instead of trying forever.

## Safeguards

| What could go wrong | What stops it |
|---|---|
| An agent runs a command it should not | Worker agents have no shell. A guard checks every tool call against the run's read and write scope. (Trial subjects in the experiment pack get a shell, inside the sandbox only.) |
| Two agents write the same file | Write scopes are disjoint, checked at design time and again after each run. |
| Tests are bent to fit the code | Tests are written and frozen before any code. The runner fails any change to a frozen file. In a software build the implementer can run them, but only the runner's own run counts. |
| "It works" without proof | Results come from tools: JUnit, the build, a smoke start of the real service, screenshots of named screens. |
| Code escapes its box | Builds, tests and analyses run in bubblewrap. `/usr` is read-only, there is no home, and the network is off except for installs. |
| A loop never ends | Rounds are limited. In a software build, the same failure in three checks raises a "stuck" HIP, and after eight checks without a saved version you are asked how to go on. |
| A reviewer waves things through | An ACCEPT with an open blocker, or with no named check, fails the review's own output check. |
| The factory acts in the world | The factory never pushes or publishes, and installs nothing on your system. What happens with a result is your decision. Agents do use Claude Code and research agents use the web: see [what leaves the machine](OPERATIONS.md#what-leaves-the-machine). |
| A report states a number that no analysis gave | The writer puts in markers, and the runner fills in the numbers. A typed digit fails the report. Number words are not checked. |
| Confirmatory results are tuned after the fact | A pre-registration signed with the owner's key, a holdout the agents never see, and a 1e-9 re-run of every number. A new factory holds these studies until you run `factory lift-hold` ([what is still open](CONFIRMATORY.md#the-hold)). |

## What the core gives and what a team brings

| The core gives every team | A team brings |
|---|---|
| One ledger, with task leasing, retries and the reaper | Its stages, in order, with the gate of each |
| Short agent runs with a guard on every tool call | Its roles: authors and reviewers |
| Worktrees, write scopes, frozen files, merges | One prompt per role and an output schema per task |
| The bubblewrap sandbox | The deterministic checks behind each gate (tests, builds, numbers) |
| Gates: only checks and verdicts recorded by the runner count | Its review rounds and limits, and which earlier stage owns a problem |
| [HIPs](HIPS.md) (questions to a judge panel or the owner), judge levels, owner answers | Its own tools: data readers, build manifest, trial harness |
| Digest, costs, supervisor, control plane | |

## One set of rules for every team

A coding agent can also work alone. Here, the software team works under the same rules as every other team:

- **Same ledger.** Each task, run, review and decision of a software project is recorded in the same form as in a study.
- **Same gates.** Code decides when a stage opens, from recorded results. For software: files, a passing check and an accepted review.
- **Same decisions for you.** Questions arrive in one form, with options and a recommendation. One setting per lab decides which ones the AI judges may answer.
- **One control plane.** All labs and projects appear on one page. Software and research keep separate state folders, and one page can show both (`extra` in the [settings](../cp/README.md#more-than-one-factory)).

## Add a team

A team is a new folder `factory/packs/<name>/` with `pack.py` and `prompts/`, plus an import and an entry in `PACKS` in `factory/cli.py`. The core stays as it is.

## Where the line is not clean yet

The data store, the analysis runner and the report builder live in `factory/core/`, but only the research team uses them. The judge panel is part of the core, but only the software team uses it so far. Each team still has its own version of the review rounds.
