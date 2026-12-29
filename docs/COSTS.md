# Costs

The ledger stores the cost that Claude Code reports at the end of each run, at list price in USD. With a subscription this is not the amount on your bill.

## What a project costs

| Team | Known totals |
|---|---|
| Research | The reports of six published studies in [Emerald Works](https://github.com/otherland223/emerald-works/tree/main/studies) give 39 to 159 USD for each study |
| Software | None. No real project has a known total |
| Experiments | None published for a data set. Each design has its own spending limit |

## Cost limits

**No limit is on until you set it.** Three things need one from the start: a trial of the experiment team, a handover to another team, and a project with several teams.

| Limit | How to set it | What happens when it is reached |
|---|---|---|
| For one day, all projects of a ledger | `FACTORY_DAILY_USD=20`, see below | No new task starts, and the pilot ends. Start it again the next day. The software team's supervisor does that by itself |
| For one lab with all its projects, any team | `--limit 100` when you make the lab with `factory lab`, later `factory lab-limit <lab> --usd 150` | A task that may cost more than what is left does not start, and each run ends at its budget. `factory pilot` and `factory questions` name the lab and the command that goes on |
| For one software project, or each project of a lab | `factory-sw budget <project or lab> --usd 50 --source terminal --writer owner:cli` | All work of the project stops, and [you are asked](SOFTWARE.md#when-a-project-hangs) |
| For one project with several teams | `--limit 100` in `factory-project new`, later `factory-project budget <project> --usd 150 --source terminal --writer owner:cli` | The same as for a lab, and [you are asked](PROJECTS.md#the-spending-limit) |
| For one design of the experiment team | `stop.spend_usd` in the design | No new trial starts, and you are asked for a new limit |
| For one run | `FACTORY_RUN_BUDGETS=on`, in the same places as the daily limit | Claude Code ends the run at the budget that its team has set for this kind of task |

For one research project there is only a limit for computing time: `factory budget <project> --sandbox-hours 2 --source terminal`. The limits for a [rented GPU](RENTED-GPU.md) are set in its own file.

**Set the daily limit in both places,** because the program that starts the runs reads it:

- **Timers, services and the web page:** write `FACTORY_DAILY_USD=20` into `~/.config/environment.d/factory.conf`. Then run `systemctl --user daemon-reload` and restart the factory services. `systemctl --user show-environment` must list it.
- **A terminal:** put `export FACTORY_DAILY_USD=20` into the start file of your shell, such as `~/.bashrc`, and open a new terminal.

What the limits do not do:

- Only the limits for one run, for a lab and for a project with several teams stop a run that has started. With the others, running work goes on to its end, so the sum can go over the limit.
- Claude Code checks the budget of a run between two steps, so a run can go slightly over it.
- Each ledger counts its day for itself. Research and software together can spend twice the daily limit.
- A run without a known cost counts with its budget or its estimate.

## Where the money went

Open **Money** in the menu of the [web page](../cp/README.md) and choose 7 days, 30 days or all.

The page starts with three sentences: the dearest lab, the share of checking and the share of repeated rounds. The last three parts are closed. Click a heading to open it.

| Part of the page | Shows |
|---|---|
| **What became of it** | The money from the whole, to each lab, to what came of it |
| **What it bought** | The cost of each finished project. The second average also has stopped projects and work outside projects in it |
| **Who spent it** | The cost by role, model and stage, and for making and checking |
| **Why it was expensive** | Repeated rounds, failed runs, tokens and the dearest runs |
| **Over time** | Days, weeks or months, and each run with no known cost by name |

The page of a lab or a project shows the same for its part, always over the whole time. In the terminal, `factory digest` shows the sums.

Each run with a known cost counts once, in the first group that fits:

1. **Failed runs:** the run failed, whoever did it. A planned pause is not a failure.
2. **Checking:** the role is a reviewer, critic, judge, adjudicator, auditor or checker.
3. **Work outside projects:** a lab looks for its next project, or the factory works on itself.
4. **Finished work:** the project has its result.
5. **Stopped projects:** the project was stopped or dropped before a result.
6. **Work in progress:** the project is still open.

- **A run without a known cost is in no sum here.** This happens when a run is cut off before it reports. The true total is then higher.
- A run counts at the time it started. Its group follows the state of its project now, so old money can move from "in progress" to "finished".
- Tokens are counts, not money, because the ledger has one price for a whole run.
- Your own time, the computer and its power are not counted. A rented GPU is.

## Open a run in Langfuse

If the runner [sends its summaries to Langfuse](OPERATIONS.md#what-leaves-the-machine), the page can link to them. Add the web address and the project id of Langfuse to `~/.config/factory-cp/config.json`:

```json
{"langfuseBase": "http://localhost:3000", "langfuseProject": "my-project-id"}
```

Each run page then links to its trace, and each project page to its session. The page itself never contacts Langfuse.
