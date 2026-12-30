# Experiment team

Runs AI agents on the same tasks under different settings and turns the runs into a dataset.

## What it makes

- A dataset with one row per trial, a description and a list of file hashes.
- It does not judge what the numbers mean. The research team takes the dataset and does that.

## Its stages

| Stage | Who works | What comes out |
|---|---|---|
| Design review | critic, then the owner | an approved design |
| Trials | factory program, one agent under test for each trial | one graded record per trial |
| Export | factory program | the dataset |

The design comes from outside: a command writes it from the owner's file and makes the task set. A command also starts the trials and the export. In the ledger all three have one name, so no gate moves the project. Who may read, write and run what, the sandbox and the risk are in its [profile](../../../docs/teams/experiment.md), the exact inputs and checks in [team.toml](team.toml).

### Run your first trials

Nothing starts by itself. The trials use your Claude account or an API key and cost money.

1. Store the access for the agents under test. Put a token from `claude setup-token` into a file, and write `~/.config/factory-experiment/proxy.json`: `{"kind": "oauth", "file": "<path>"}`. For an API key the kind is `api_key`. The agents under test never see it.
2. Make a project and a design. `<v>` is the pinned version of Claude Code, of which you have [a frozen copy](../../../docs/INSTALL.md#pin-claude-code):

   ```sh
   factory experiment init my-trials
   factory experiment template example-pilot --pilot --version <v> --binary ~/.local/share/factory/claude/<v>/claude > example-pilot.json
   ```

3. The template asks whether more reasoning effort raises the pass rate. Change the question, the settings and the tasks, and name the task set in `register_row`, as a row of your list of allowed data. Then hand it in and start the review:

   ```sh
   factory experiment design my-trials example-pilot.json
   factory work --project my-trials
   ```

4. Read `designs/<id>/design.md` and the review. Approve it in your own terminal: `factory sign my-trials design design:<id>:<sha> approve`.
5. Start with one setting, look at the result and the price, then start the rest:

   ```sh
   factory experiment schedule my-trials example-pilot --cells <one setting>
   factory work --project my-trials --max 10
   factory experiment status my-trials example-pilot
   ```

6. For the full design, write a new one with the measured price (`cost_per_cell_usd`) and your spending limit (`stop.spend_usd`), and do 3 to 5 again. At the end run `factory experiment export my-trials <id>` and sign as `exports/<id>/HANDOFF.md` says.

With `--small`, `schedule` starts a reviewed pilot without your signature, if its spending limit is at most 20 USD and all such pilots of seven days stay within 60 USD.

## What makes it special

- **The design is frozen.** Settings, tasks, order and stop rules are fixed before the first trial. A change needs a new design. Every trial checks again that the approved design is the one that runs.
- **Each trial is alone.** The agent under test works in a closed box and cannot see the hidden tests, other trials or the factory. There is one known gap: the proxy checks the address and the model of a request, but not whether it asks for tools that run at the model provider. So an agent under test could reach the web that way.
- **Programs grade, not agents.** Hidden tests decide whether a task is solved.
- **It never stops because of results.** Only a spend limit or too many technical failures stop the trials.

## When it asks the owner

The [profile of this team](../../../docs/teams/experiment.md#people) lists every question with its level and who may answer it. What the choices mean:

- **The spend limit is reached:** set a new limit, or stop.
- **Too many trials fail for technical reasons:** go on after the cause is fixed, or stop.
- **A talk with an expert:** no new design starts before it is over, and then the critic reviews again.
