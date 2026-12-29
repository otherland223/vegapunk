# List of changes

What is new in each version, newest first. The numbers follow [Semantic Versioning](https://semver.org). Before 1.0.0 a change of the second number may break something.

## 0.1.0, 2026-12-29

The first version with a number. It has one factory core and three teams.

- **New: the factory core.** One SQLite ledger for tasks, runs, reviews, decisions and costs. Short agent runs with a guard on each tool call, git worktrees, write scopes and a bubblewrap sandbox. Gates that count only what the runner recorded.
- **New: the research team.** From a question to a checked report on open data, with a second calculation by another agent and a check that refuses results typed in digits. Confirmatory studies need the owner's signature.
  - Data from Dataverse, Zenodo, OpenNeuro, Figshare, OSF and Dryad, with a check of licence, version and checksum. Raw recordings of single persons can be read too.
  - A number that cannot be estimated is its own result, with a reason, and never a stand-in value.
  - A study can go back from the paper review to the analysis, or once to the design. A planned pause of a long script is neither a failure nor a pass.
  - Forecasts that the ledger itself answers are closed by the daily oversight. The others wait for you.
  - One exploratory project can have its own package environment (`factory analysis-env`).
- **New: teams have one standard form.** A team is a folder with `team.toml`, prompts and `pack.py`. The command line finds it, `factory teams` lists and checks all of them, and [a guide](docs/TEAMS.md) shows how to make your own.
  - Each team names its heavy tasks, and they wait while less than 25 GB of disk are free. A team without a lab head gets its own choices when it runs out of work.
- **New, off by default: one job on a rented GPU.** For a script of the research team, after your yes to machine, price and time. It is tested with a fake provider only and has never run on a real rented machine. [What it does and what is not proven](docs/RENTED-GPU.md).
- **New: the page Money.** It shows where the money went and what it bought, for the factory, one lab and one project. Every run counts once, and a run with no known cost is named. [How to read it and how to set a limit](docs/COSTS.md).
- **New: the software team.** From a product brief to a release, with frozen tests, reviews and a requirement trace in StrictDoc. It has passed its life cycle only in the tests, with a fake `claude`.
  - Every test has a fixed id that links it to requirements and work packages, and every check records which version it saw.
  - The implementer can run the frozen tests itself. Only the runner's own run opens a gate.
  - After each accepted build the product is saved as a version with a tag. When a project hangs, you can go back to it, set a requirement aside, give one more budget or stop.
  - Tests that pass and fail on the same code are named and explained, and never counted as passed.
  - Git runs in its own sandbox, without network and home folder.
- **New: the experiment team.** Controlled trials of Claude Code agents, exported as a dataset.
  - Task families, repeated runs, a separate system prompt for each setting, and limits on what a sub-agent may read.
  - A small pilot in an exploratory project needs no signature, with a spend stop.
- **New: questions with a level.** You set how important a question must be to reach you. In the software team, a panel of AI judges answers the rest. In the research and experiment teams, a question says what happened, what each answer does, and what is recommended.
  - No project stands still in silence: when nothing is queued and nothing is asked, the factory asks what to do. An ended project takes no answer.
  - A new spend limit has its own field: `factory answer … --ceiling <USD>`, or the box on the page.
- **New: the control plane.** A local web page that shows projects, runs, results and open questions, for one factory or for several on one page.
- **New: the overview.** One page with the factory as a drawing, the questions that wait, the way of the chosen project, the lab teams and the newest results.
- **New: views.** The overview holds a drawing of the whole factory, and each drawing is a folder that plugs in. Fourteen come with it.
- **New: a demo.** `node cp/demo/demo.ts` shows the control plane with invented projects. It needs only Node and Python.
- **New: tests cannot touch a real factory.** While a test runs, the core opens only a state folder marked for tests and starts only a fake `claude`. A test with the real one needs `FACTORY_LIVE_TEST=1`.
- **Records of your own are optional.** `factory selfcheck` can compare the factory with your decision log and data register, if you name their git repo in `FACTORY_PLANNING`.
