# Costs

Every run is stored with the cost that Claude Code reports for it, at list price. `factory digest` shows the sums.

## Cost limits

**No limit is on until you set it.** The one exception are the trials of the experiment team, which never start without a spending limit.

| Limit | How to set it | What happens when it is reached |
|---|---|---|
| For one day, all projects of a factory | `FACTORY_DAILY_USD=<usd>` in the environment of the workers | No new task starts, and the pilot ends. Start it again the next day. The software team's supervisor does that by itself |
| For one software project, or each project of a lab | `factory-sw budget <project or lab> --usd <usd> --source terminal --writer owner:cli` | All work of the project stops, and [you are asked](SOFTWARE.md#when-a-project-hangs) |
| For one design of the experiment team | `stop.spend_usd` in the design | No new trial starts, and you are asked for a new limit |
| For one run | `FACTORY_RUN_BUDGETS=on` in the environment of the workers | Claude Code ends the run at the budget that its team has set for this kind of task |

**The daily limit** belongs in each service that starts workers: `factory-pilot.service`, and `factory-cp.service` because the web page can start the pilot too. For the software team these are `factory-sw-pilot.service` and `factory-sw-cp.service`. Add the line `Environment=FACTORY_DAILY_USD=20`. The research and the software factory count separately, because each has its own ledger.

No daily or project limit stops a run that has started, so the sum can go over it. A run without a known cost counts with its budget or its estimate.

The limits for a [rented GPU](RENTED-GPU.md) are set in its own file.
