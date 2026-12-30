# Run the research factory

How to run, stop, check and back up the factory that holds the research and the experiment team. Most of it holds for the software factory too, with `factory-sw` instead of `factory`. [Install](INSTALL.md) comes first. `STATE` is the state folder, `~/.local/share/factory`, unless you set `FACTORY_STATE`.

## Run, stop, resume, reboot

- **Run:** `systemctl --user start factory-pilot.service`, or `factory pilot` in a terminal. The pilot keeps one worker for each project running while work is queued. It ends by itself when no task can start, for example when everything waits for you. Start it again after you answered. A second pilot is refused (exit 4).
- **Stop:** `factory stop --reason "<why>"`. Running agents are blocked at their next tool call, and nothing is merged. This works for every pilot. If the pilot runs as a service, `systemctl --user stop factory-pilot.service` also ends its workers, and their tasks go back into the queue.
- **Resume:** `factory resume --reason "<why>"`, then start the pilot. Projects that the factory paused for a usage limit go on. A project that you paused yourself (`factory project <id> pause`) stays paused.
- **Reboot:** the pilot starts by itself when its service is enabled and [linger is on](INSTALL.md#services). Tasks that were running go back into the queue or are held for you, and [long scripts go on where they stopped](HARDENING.md#checkpoints). After a failure systemd starts the pilot again after 60 seconds, at most 5 times in an hour.
- **Status:** `factory status`, `factory digest`, or the [web page](../cp/README.md) at http://factory.localhost:7480.

## Daily oversight

`factory oversee` runs five steps: a backup, an audit of the ledger, a new check of old sources, the forecasts, and the digest. A timer starts it every day once you have [installed the services](INSTALL.md#services). Try it once and read the result:

```sh
systemctl --user start factory-oversight.service
journalctl --user -u factory-oversight.service -n 20
```

There is one line for each step, and `STATE/digest.md` is new. The digest says what waits for you, what ran, what it cost and what others decided. Exit code 1 means that a step failed, and the first section of the digest says which. Exit code 75 means that another run was still busy.

- **Sources** of a finished study are checked again after 180 days. When a source no longer supports its claim, you get a note, and the digest lists it until the next check. A project without a lab gets no such check: the digest lists it when it is due.
- **Forecasts** are closed only when a record in the ledger answers them. The others wait for you.

## Backups

The daily run keeps the newest 7 backups in `STATE/backups`. **They are on the same disk as the ledger, so a lost disk takes both. A copy to another disk is your job.**

| What | Command |
|---|---|
| Make a backup elsewhere | `factory backup --out <folder>` |
| Restore one, after `factory stop` and when no task runs | `factory restore <backup folder>` |

A backup may run while tasks run. On a nearly full disk it leaves out the data store. [What a backup holds and where it has gaps](HARDENING.md#backup-and-restore). Invitations sent after the backup are not in it: the program would send them again.

## Where things live

| What | Where |
|---|---|
| Ledger | `STATE/ledger.sqlite` |
| Project repositories | `STATE/projects/<id>` |
| Runs: prompt, output, result | `STATE/runs/<run id>` |
| Data, read only | `STATE/data/store/<key>` |
| Results and checkpoints | `STATE/results` |
| Signed statements | `STATE/signatures/<project>` |
| Digests | `STATE/digest.md`, older ones in `STATE/digests/` |
| Requests from the web page | `STATE/control/requests.jsonl` |

## Commands for the owner

`factory <command> --help` shows all options. [How to answer a question](HIPS.md#how-you-answer) has its own page, and so has [money](COSTS.md).

**Tasks and projects**

- `factory task <id> requeue`, `cancel` or `finish` changes one task.
- `factory project <id> pause`, `resume` or `stop` changes one project. `stop` ends it for good and keeps its records.
- `factory budget <project> --sandbox-hours <h>` sets how long one sandbox run of a project may take, 0.1 to 48 hours. In a signed study it is fixed after the design stage.
- `factory analysis-env <project> <name>` gives one exploratory project its own Python packages. Put a hashed `requirements.lock` with the first line `# python: 3.12` into a folder `<name>`, and name the folder above it in `FACTORY_ENVS`.
- `factory gpu request`, `status` and `clean` are for [one script on a rented GPU](RENTED-GPU.md).

**Only in your own terminal**

- `factory sign <project> <stage> <item> approve` (or `reject`, `veto`, `correct`) signs a checkpoint. It is refused in a Claude session, in an agent run and on the web page. There is one exception: the web page can approve and start a reviewed design of an exploratory experiment, at most 50 runs at a time, after you type the project id.
- `factory resolve <id> 0`, `1` or `void` closes a forecast, with `--source` for the place of the answer. `factory forecasts` lists those that are due.
- `factory spawn` and `factory lift-hold` belong to [signed studies](CONFIRMATORY.md).

The digest counts your actions, and separately those of other writers. Add `--minutes <n>` to `answer`, `sign`, `budget` or `resolve` to record your time. The factory never guesses it from the clock. The web page has no field for it yet. Where an action came from is what the program was told, so this count is a record and no proof.

## Interviews with experts

The private link of an [interview](INTERVIEWS.md) works while `factory interview serve` runs, and only then are experts from [your list](INTERVIEWS.md#your-list-of-experts) invited. `"interviews"` in the `config.json` of the web page is the address where the expert reaches it, by default `http://127.0.0.1:7475`. If something else on this computer uses that port, choose another one in both places. `~/.config/factory/owner.json` can hold a `name` and a `contact`, which the expert sees before the start.

## Data settings

- **Data hosts:** Dataverse, Zenodo, OpenNeuro, Figshare, OSF and Dryad. The runner checks licence, version and checksum.
- **Size limit:** 4 GB for one dataset, also after unpacking. To let one record pass, name a JSON file in `FACTORY_SIZE_EXCEPTIONS`: `{"figshare-<number>": {"size_cap": <bytes>, "drop_archive": true, "decision": "<your note>"}}`. `drop_archive` removes the archive after its content is verified.
- **Planned pause:** an analysis script may stop itself before the time limit. The run then counts as `paused`, not as failed, and a new task goes on from what is saved.

## What leaves the machine

- **To Anthropic.** Agents run in Claude Code. Their prompts and every file they read go to Anthropic under your account. That includes project files, data documents, column names and results.
- **To the web.** In the research team, the scout, the source checker and the novelty search send search requests and open web pages. In the discovery team, the three searchers and the checker do, with words from your idea. The runner fetches datasets from the data hosts, and builds install packages from the package registries.
- **To a GPU provider, only if you set one up and approve the job.** One script and the open data that the question names ([Rented GPU](RENTED-GPU.md)).
- **To your telemetry server, if you have one.** If the `env` part of `~/.claude/settings.json` sets `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, the runner sends a summary of each finished run there ([`langfuse_sync.py`](../factory/core/langfuse_sync.py)). It holds the project, lab, stage, task and role, the model, tokens and cost, the outcome with its reason, the names of changed files, the commits, and the numbers of records and decisions. It holds no prompt and no file content, but a reason may quote a check message. The agents get the telemetry settings of that file too, so Claude Code sends its own telemetry as you set it there.

## Check the installation

`factory selfcheck --quick` checks the ledger and its audit, the version of Claude Code, the analysis environment, the sandbox, the guard, the prompts and the free disk (4 GB on `/tmp`, 25 GB for the state). `factory selfcheck` also runs all tests, with a limit of one hour, and compares the installed services with those of the repository.

It only reads your ledger and state folder. Each line says PASS, FAIL or SKIP with the reason, and the exit code is 0 when no line fails.

### Your planning repo

This part is optional. If you keep a decision log and a list of allowed data in a git repository of your own, name it in `FACTORY_PLANNING`, and `selfcheck` compares the factory with them. Without it these lines are skipped, and no audit finding can be accepted.

| File in it | Variable for another place | What it is |
|---|---|---|
| `docs/DECISIONS.md` | `FACTORY_DECISIONS_MD` | one section `## D-001`, `## D-002` and so on for each decision |
| `docs/DATA-REGISTER.md` | `FACTORY_DATA_REGISTER` | a table with one row for each dataset that you may use, with its DOI or `zenodo <id>` |
| `docs/accepted-findings.json` | `FACTORY_ACCEPTED_FINDINGS` | `{"accepted": [{"hash": "...", "decision": "D-001", "finding": "..."}]}` |

To accept a finding of the audit, write a decision that names the hash from the FAIL line, add the line to `accepted-findings.json`, and commit both. A file that is changed and not committed fails. A row of the data register that starts a cell with banned, excluded or to verify, or that says do not fetch, fails too.

There are two more files, a build plan and a spec page (`FACTORY_BUILD_PLAN`, `FACTORY_SPEC`), for owners who keep a table of planned parts. [`selfcheck.py`](../factory/core/selfcheck.py) describes their form.

## Known limits

The threat model has three actors. **Agents** and the **scripts** they write are held by the factory: agents have no shell and a guard on every tool call, scripts run in a sandbox without network. The third is **a program with your user rights**, for example a Claude session with a shell. It can read and write every file, edit the ledger and change the code of the factory.

- Against that third actor only four things hold: your signature with a key that is never in ssh-agent, a list of signers that belongs to root on a machine without passwordless sudo, a time stamp from outside, and a repeat of the calculation by somebody else from the signed hashes. Gates, frozen files, the guard and the protection of the ledger stop mistakes only. The list of accepted findings does not hold against a same-user shell either.
- Such a program can insert a whole run that the gates and the audit accept. For exploratory work this is not detected. The audit lists rows written by `cli` and `operator:claude`.
- Signed studies have [more open gaps](CONFIRMATORY.md#the-hold), and so have [backups and long runs](HARDENING.md#known-gaps).
- Not built: a separate Unix user for the factory, a pause of the whole factory when the version of Claude Code does not fit, and temporary folders that are all outside `/tmp`.
