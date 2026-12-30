# Projects

A **project** is something you want to reach: a goal, one spending limit, and a plan of one or more [teams](TEAMS.md) in order. The work of one team in it is a **job**.

<p align="center">
<picture>
<source media="(max-width: 600px)" srcset="../assets/project-path-phone.svg">
<img src="../assets/project-path.svg" width="900" alt="One project has a goal, one spending limit and a plan. The Discovery team works first: does it exist already, and what is the smallest useful version? Its result is locked. Then you decide: go on, or stop. If you go on, the Software team builds and releases it. A dashed card says: later, measure it. Below stands the plain case: one team.">
</picture>
</p>

**State today.** The path runs from the goal to the release in a test, with a program in place of Claude. No real project has gone through it yet.

## One team

This is the plain case. Give a [research](OPERATIONS.md) or [software](SOFTWARE.md) lab its charter and it works on it. You need nothing else from this page. `factory-project new` also takes a single team. Then there is no question in between.

## Two teams

[Discovery](../factory/packs/discovery/README.md) finds out whether a thing is worth building. [Software](SOFTWARE.md) builds it. Link the command once, from the folder of the repository: `ln -s "$PWD/bin/factory-project" ~/.local/bin/`.

The output below comes from the test run. Its costs are invented, and long paths are cut.

```
$ factory-project new words --goal-file goal.md --teams discovery,software --title "Word counter" --limit 50
applied {'project': 'words', 'teams': ['discovery', 'software'], 'limit': 50.0}

$ factory-project run --work
words: step 1, the discovery team starts in lab wordss1, up to 50.00 USD
words: the discovery team did 9 runs
words: the discovery team is done. Question 4 waits for you

$ factory-project answer 4 build --note "Only for the terminal." --writer owner:cli
words: step 2, the software team starts in lab wordss2, up to 49.92 USD
applied {'decision': 1, 'effect': 'the software team is next'}

$ factory-project run --work
words: the software team did 4 runs
words: the software team did 35 runs
words: finished. 0.40 USD spent. The result: .../software/projects/wordss2-s01
```

`run` goes one step forward, and `--work` also starts agents, which costs money. `systemd/factory-projects.timer` looks every five minutes and tells you what waits. For a project that you made with `--auto-work` it also starts the agents, and so does a plain `run`. For any other project paid work starts only by hand: with `run --work`, or with the team's own `pilot` or `work`. The timers of the teams skip it. `status` shows where each project stands. `questions` lists the open questions of all projects and teams, each with the command that answers it.

On the [web page](../cp/README.md#more-than-one-factory) a project is one row, in the lab of the team that works on it now and with the stages of that team. With more than one team, small tiles say which are done, which works and which come later. Its own page has its teams, the locked results, the costs and all questions.

## What is handed over

The core packs the main record of the finished job and the files that its team names. From Discovery these are the brief and the list of sources. It writes down the SHA-256 hash of each file, and the hash of that list goes into the ledger. The next team starts only if every hash still fits. After the last team nothing is packed: the result is in the repository of its job.

## What you decide in between

| Answer | What happens |
|---|---|
| `build` | The next team gets the package, your goal and your note |
| `change direction` | The same team works again in a new lab. Your note says the new direction. Possible two times for each team |
| `stop` | The project ends. All files and records stay |

You are also asked when a team ends without a result, when the money does not cover the next task, and when a step cannot go on, for example after an error. The questions of a job itself stay questions of its team.

`factory-project stop` holds all projects and the labs that work for them. A run that has started ends first. Only you can let them go on, with `resume`. Ctrl-C ends only the command `run --work`: agents that have started work on. Use `stop` to hold them.

## The spending limit

One limit covers all teams. Each team gets what the others have left of it. A task starts only when the most it may cost still fits, and Claude Code ends a run at that amount. It checks between two steps, so a run can go slightly over. While a task runs, `status` and the web page count it with this amount, so the sum they show can fall when it ends.

Because of this you are asked before the limit is used up. One task of the software team may cost up to 25 USD, so with a limit of 30 USD the question comes early. It names the sum that the next task needs. Answer with a higher limit: `factory-project answer <id> resume --ceiling 80 --writer owner:cli`.

You can change the limit at any time, also to a lower one: `factory-project budget <project> --usd 40 --source terminal --writer owner:cli`. A lower limit that you give one lab with `lab-limit` stays until you change the limit of the project.

## What it cannot do yet

- Teams work one after the other, never at the same time.
- There is no way back to an earlier team. You would start a new project.
- Discovery and then Software is the only order that fits today. Research can work alone in a project, but gives nothing to a next team. Experiments cannot be a step.
- Nothing backs up the ledger of the projects by itself. `factory-project backup --out <file>` does it when you call it.
- It has never run with real agents, so nobody knows what a project costs or how good the handover is.
