# Costs

Agents cost money each time they run. The ledger stores the cost that Claude Code reports at the end of a run, at list price in USD. With a subscription this is not the amount on your bill.

## Read the money page

Open **Money** in the menu of the [web page](../cp/README.md). You can choose 7 days, 30 days or all.

1. **What became of it** shows the money from left to right: from the whole, to each lab, to what came of it.
2. **What it bought** gives the cost of each finished project. The second average also has stopped projects and work outside projects in it.
3. **Who spent it** splits the cost by role, model and stage, and into making and checking.
4. **Why it was expensive** shows repeated rounds, failed runs, tokens and the dearest runs.
5. **Over time** shows days, weeks or months.
6. **Runs with no known cost** names each one.

The page of a lab and the page of a project show the same for that part, always over the whole time.

## What counts

Each run with a known cost counts once, in the first group that fits:

1. **Failed runs:** the run failed, whoever did it. A planned pause is not a failure.
2. **Checking:** the role is a reviewer, critic, judge, adjudicator, auditor or checker.
3. **Work outside projects:** a lab looks for its next project, or the factory works on itself.
4. **Finished work:** the project has its result.
5. **Stopped projects:** the project was stopped or dropped before a result.
6. **Work in progress:** the project is still open.

- A run without a known cost is in no sum. This happens when a run is cut off before it reports. The true total is then higher.
- A run counts at the time it started. Its group follows the state of its project now, so old money can move from "in progress" to "finished".
- Tokens are shown as counts, not as money, because the ledger has one price for a whole run.
- Your own time, the computer and its power are not counted. A [rented GPU](RENTED-GPU.md) is.

## Set a limit for one day

There is no limit until you set one. `FACTORY_DAILY_USD` is read by the program that starts the runs, so it must be set in both places:

- **For runs started by a timer, a service or the web page:** write `FACTORY_DAILY_USD=20` into `~/.config/environment.d/factory.conf`. Then run `systemctl --user daemon-reload` and restart the factory services. `systemctl --user show-environment` must list it.
- **For runs started in a terminal:** put `export FACTORY_DAILY_USD=20` into the start file of your shell, for example `~/.bashrc`, and open a new terminal.

When the runs since midnight have reached the sum, no new task starts. Runs already at work go on to their end, so the day can cost more than the limit. A run without a known cost counts with its own budget, or else with the estimate for its kind of task. Each ledger counts for itself: with a second ledger for the software team, both together can reach twice the limit.

## Set a limit for one project

- **Software team:** `factory-sw budget <project> --usd 50 --source "my limit"`. With the id of a lab it holds for each project of that lab. The team stops and asks you when the limit is reached.
- **Experiment team:** each design names its own spend stop. At that sum the experiment pauses and asks you for a new limit.
- **Research team:** it has no limit in USD for one project. `factory budget <project> --sandbox-hours 2 --source "my limit"` limits computing time, not money.

## Open a run in Langfuse

This is optional. If the runner [sends its summaries to Langfuse](OPERATIONS.md#what-leaves-the-machine), the page can link to them. Add the web address and the project id of Langfuse to `~/.config/factory-cp/config.json`:

```json
{"langfuseBase": "http://localhost:3000", "langfuseProject": "my-project-id"}
```

Each run page then links to its trace, and each project page to its session. Without both values there is no link. The page itself never contacts Langfuse.
