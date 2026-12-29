# Operations: research factory

The factory runs research projects with Claude Code agents, one short run per task. A lab writes question cards, reviews them and picks the ones worth doing. Each picked card becomes a project with its own git repo. A project goes through fixed stages: question, novelty, data, design, access, analysis, claims, verification, writing and paper review. Exploratory projects end as "reported". Confirmatory projects also need the owner's signature at stages 0, 3 and 10 and end as "released".

The runner, not the agents, keeps the state. Every task, run, record, decision and owner verdict is a row in one SQLite ledger. Agents have no shell. A guard checks every tool call against the run's write scope and read scope. Analysis scripts run in a bubblewrap sandbox with no network and only named mounts. The runner splits each dataset by unit in its own split task after the fetch. The full raw data stays in the read-only store, the confirmation part is never mounted for an agent and is mounted for the confirm run only after the owner signed the pre-registration.

The factory never pushes and never publishes, and it installs nothing on your system. That does not mean that nothing leaves the machine: see [what leaves the machine](#what-leaves-the-machine).

## Install

Needs Linux with systemd, Python 3.12 or later (standard library only for the factory itself), git, `uv`, `bwrap`, `ssh-keygen` and Claude Code at the pinned version (`runner.CLAUDE_VERSION` in factory/core/runner.py). Node 24.8 or later for the control plane. The versions of each part and the steps for Ubuntu are in [Install](INSTALL.md).

1. Clone the repo to a folder of your choice and go there. The wrapper `bin/factory` runs `factory.cli` with `python3 -I`. Link the commands once: `mkdir -p ~/.local/bin && ln -s "$PWD/bin/factory" "$PWD/bin/factory-sw" "$PWD/cp/factory-cp" ~/.local/bin/`. The units call these links.
2. Build the analysis environment for the pinned lock: `factory env`. It builds `STATE/env/<lock hash>/venv-<time>` with a Python 3.14.8 that uv manages (never the system Python, which system updates change) and the hashed lock in `factory/packs/research/envs/analysis/requirements.lock`. If the build says the pinned Python is not available, run `uv python install 3.14.8` once. An environment with the wrong interpreter is rebuilt in a new folder. `factory env` removes the old folders, so run it when no task runs.
3. Keep the pinned Claude Code. Claude Code updates itself, and an agent run under another version fails with class `policy`. Make a frozen copy of the pinned version once, for each factory you use:
   ```
   factory freeze-claude <version> --writer owner:cli --reason "pin"
   factory-sw freeze-claude <version> --writer owner:cli --reason "pin"
   ```
   `<version>` must be `CLAUDE_VERSION` in `factory/core/runner.py`, and Claude Code must have that version in `~/.local/share/claude/versions/<version>`. The copy goes to `STATE/claude/<version>/claude`, read-only, and all agent runs use it. So an update of your own Claude Code does not stop the factory. Without a copy, agent runs use the `claude` on the `PATH`. The units set `DISABLE_AUTOUPDATER=1`, which stops updates only for what they start. Repeat the command when a new version of the factory moves the pin. A maintainer moves the pin only after the live isolation check (`tests/isolation_live.py`).
4. Install the user units yourself:
   ```
   mkdir -p ~/.config/systemd/user
   cp systemd/factory-oversight.service systemd/factory-oversight.timer systemd/factory-pilot.service \
      cp/factory-cp.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now factory-oversight.timer factory-cp.service
   systemctl --user enable factory-pilot.service
   loginctl enable-linger $USER
   ```
   `loginctl enable-linger` lets the timer and the pilot run while you are logged out and start at boot. `docs/OVERSIGHT.md` has the smoke run for the timer.
5. Check the machine: `factory selfcheck --quick`, later `factory selfcheck` (see below).

## Run, stop, resume, reboot

- **Run:** `systemctl --user start factory-pilot.service`, or `factory pilot` in a terminal. The pilot keeps one worker per project running while work is queued. It ends by itself (exit 0) when no queued task can start, for example when everything waits for you. Start it again after you answered. Only one pilot runs at a time: a second one ends with exit 4 ("a pilot is already running").
- **Stop:** `factory stop --reason "<why>"`. It writes the STOP file first, so it works while the ledger is busy. Running agents are blocked at their next tool call and nothing merges. If the pilot was started by its unit, `systemctl --user stop factory-pilot.service` also ends its workers, and the reaper requeues their tasks. A pilot started in a terminal or from the control plane is not under systemd: stop it with `factory stop` (or Ctrl-C in its terminal).
- **Resume:** `factory resume --reason "<why>"`. It removes the STOP file and reactivates projects the factory paused for a usage limit. A project you paused yourself (`factory project <id> pause`) stays paused. Then start the pilot.
- **Reboot:** with linger on and `factory-pilot.service` enabled, the pilot starts at boot. Its unit (`systemd/factory-pilot.service`) runs `factory pilot` with an absolute `FACTORY_STATE`. Exit 0, 2 (already started) and 4 (refused, for example a second pilot) count as clean ends (`SuccessExitStatus=2 4`). Any other exit restarts it after 60 s (`Restart=on-failure`), at most 5 times an hour (`StartLimitBurst=5`), then systemd leaves it failed. At start the reaper ends the runs of the last boot and requeues or holds their tasks. A sandbox run with checkpoints resumes from its last unit.
- **Status:** `factory status`, `factory view overview`, `factory digest`, the control plane at http://factory.localhost:7480 (`cp/README.md`).

## Pauses and data settings

- **Planned pause:** an analysis script that stops at the time limit on purpose (`factoryplot.stop("pause", ...)`) gets the outcome `paused`, not `failed`, and a new task goes on from its saved units.
- **Data hosts:** a data plan can name records of Dataverse, Zenodo, OpenNeuro, Figshare, OSF and Dryad. The runner checks the licence, the version and the checksum of the host.
- **Size limit:** 4 GB for one dataset, also after unpacking. To let one record pass, name a JSON file in `FACTORY_SIZE_EXCEPTIONS`: `{"figshare-<number>": {"size_cap": <bytes>, "drop_archive": true, "decision": "<your note>"}}`. `drop_archive` removes the archive after its content is verified.

## Where things live

| What | Where |
|---|---|
| Ledger | `~/.local/share/factory/ledger.sqlite` (`FACTORY_STATE` sets the folder) |
| Project repos | `STATE/projects/<id>` |
| Runs (prompt, output, result.json) | `STATE/runs/<run id>` |
| Data store (raw, split, catalogue), read only | `STATE/data/store/<key>` |
| Results, checkpoints, reproduce folders | `STATE/results` |
| Signed statements | `STATE/signatures/<project>` |
| Backups (newest 7, same disk) | `STATE/backups` |
| Digest | `STATE/digest.md` and `STATE/digests/` |
| Control plane request journal | `STATE/control/requests.jsonl` |
| Accepted audit findings | `docs/accepted-findings.json` in your planning repo ([below](#your-planning-repo)) |

The backups are on the same disk as the ledger. A copy to another disk is your job.

## Owner commands

Each owner action is counted in the digest with its channel (CLI, control plane, relay from a Claude session or the chat). An action counts for the owner only when its writer is an owner writer (`owner:cli`, `owner:web`, "owner, relayed by claude ..."). The same command by any other writer (the builder, an operator, the pilot unit) is counted as an operator action in its own column. Give `--minutes <n>` on `answer`, `sign`, `budget` and `resolve` if you want the time you spent counted too. `--minutes` is refused for a writer that is not an owner writer. The digest shows minutes stated and actions per week. It never derives minutes from timestamps.

| Command | What it does |
|---|---|
| `factory answer <point id> "<choice>" --writer owner:cli --source "<where>" [--note ...] [--minutes n]` | Answers an interaction point. The choice must be one of its options or start with "other". Each question says what happened, what it holds up, what each choice does, a recommendation or why there is none, and what happens if you do nothing (`core/points.py`). |
| `factory sign <project> <stage> <item> approve\|reject\|veto\|correct [--note ...] [--minutes n]` | Owner checkpoint. Only in your own terminal (needs a tty, refused in a Claude session, an agent run and the control plane). In a confirmatory project it signs a statement with your owner key. One exception: the control plane can approve and start a reviewed main design of an exploratory experiment (`factory start-design`), at most 50 runs at a time, after you type the project id. |
| `factory budget <project> --sandbox-hours h --source "<where>" [--minutes n]` | Compute budget for one sandbox run of a project (0.1 to 48 h). Fixed after stage 3 in a confirmatory project. |
| `factory resolve <forecast id> 0\|1\|void --source "<where>" [--correct "<reason>"] [--minutes n]` | Resolves a forecast. Only in your own terminal. |
| `factory forecasts [--json] [--apply]` | Lists the forecasts that a ledger record answers without judgement (`core/forecast_rules.py`: only "the next critic verdict on this card"), and the due ones that need you. Reads only. `--apply` writes the first list with the writer `runner:forecast-rules`, only in your own terminal. The daily oversight does the same. |
| `factory analysis-env <project> <name>\|default --source "<where>" --writer owner:cli` | Gives one exploratory project its own package environment. Put it in a folder of your own as `<name>/requirements.lock` (hashed, first line `# python: 3.12`) and name that folder in `FACTORY_ENVS`. |
| `factory gpu request\|status\|clean` | Asks for one script on a rented GPU, shows the rentals, deletes a machine that was left. Off until you set it up: [Rented GPU](RENTED-GPU.md). |
| `factory stop --reason ...` and `factory resume --reason ...` | See above. |
| `factory task <id> requeue\|cancel\|finish --reason ... --writer ...` and `factory project <id> pause\|resume\|stop ...` | Task and project status. `stop` ends a project for good and keeps its records. |
| `factory spawn <lab> <card> --mode confirmatory --writer ... --reason ...` | Starts a confirmatory project from a card. Only in your own shell. |
| `factory lift-hold --reason ...` | Lets confirmatory projects run. Only in your own terminal, once per factory. See [the hold](CONFIRMATORY.md#the-hold). |
| `factory freeze-claude <version> --writer ... --reason ...` | Keeps a copy of the pinned Claude Code for agent runs (install step 3). |

## Owner steps

These steps are for confirmatory studies. Without them, the gates of a real confirmatory project do not open. A new factory also holds every confirmatory task until you run `factory lift-hold --reason "<why>"` in your own terminal. Read [the open gaps](CONFIRMATORY.md#the-hold) first.

- O1 Key: `ssh-keygen -t ed25519-sk -O verify-required -C factory-owner -f ~/.ssh/factory_owner` (hardware key), else `ssh-keygen -t ed25519 -C factory-owner -f ~/.ssh/factory_owner` with a strong passphrase. Never `ssh-add` it. `factory keysetup` prints these commands.
- O2 Root-owned trust root: `/etc/factory/allowed_signers` with your public key, mode 0644.
- O3 Config: `key = ~/.ssh/factory_owner` in `~/.config/factory/owner.conf`.
- O4 No passwordless sudo for your user: `sudo -n true` must fail.
- O5 Publish the key fingerprint outside this machine.
- O6 External timestamp (OpenTimestamps or OSF) of each stage 3 statement hash. Give the reference in the stage 10 note.
- O7 Confirmation store out of the builder's reach (separate Unix user or encryption) before the first confirmatory study is released.

For every factory: enable the oversight timer and do one smoke run ([Daily oversight](OVERSIGHT.md)), copy the backups to another disk, and keep enough free disk for the floors below.

## What leaves the machine

- **To Anthropic.** Agents run in Claude Code. Their prompts and every file they read go to Anthropic under your account. That includes project files, data documents, column names and results.
- **To the web.** In the research team, the scout, the source checker and the novelty search send search requests and open web pages. The runner fetches datasets from the data hosts, and builds install packages from the package registries.
- **To a GPU provider, only if you set one up and approve the job.** One script and the open data that the question names ([Rented GPU](RENTED-GPU.md)).
- **To your telemetry server, if you have one.** If the `env` part of `~/.claude/settings.json` sets `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, the runner sends one summary for each finished run there (`factory/core/langfuse_sync.py`), with the headers from `OTEL_EXPORTER_OTLP_TRACES_HEADERS`. A summary holds the project, lab, stage, task and role, the model, tokens and cost, the outcome with its reason, the names of changed files, the commits, and the numbers of records and decisions. It holds no prompt and no file content, but a reason may quote a check message. The fields are named for Langfuse. The agents also get the `OTEL_` and telemetry settings of that file, so Claude Code sends its own telemetry as you set it there. Without the endpoint the runner sends no summary.

## Disk floors

- The worker starts no task that writes large files (`HEAVY_TASKS` of the team, or `runner.FLOOR_TYPES`) while the state disk has less than 25 GB free, and raises one owner point (`runner.DISK_FLOOR`). `FACTORY_DISK_FLOOR` may raise it, and lower it only for a test state.
- `factory selfcheck` fails below 4 GB free on /tmp and below 25 GB free on the state disk.
- `tests/run_suite.sh` keeps test folders under `~/.cache/factory-test-tmp`, not in the RAM-backed /tmp, and removes them.

## Cost limits

Costs are measured, not capped. Per-run budgets are off (`FACTORY_RUN_BUDGETS=off`). A daily cap would go into the three unit files (`factory-pilot.service`, `factory-oversight.service`, `factory-cp.service`) as `Environment=FACTORY_DAILY_USD=<usd>`. The pilot unit has the line as a comment. A ledger record for the cap comes when you first set one.

## factory selfcheck

`factory selfcheck` exits 0 only when no line is FAIL. It opens the ledger read only (mode=ro) and writes nothing to the ledger, the state folder, the spec or the repo. The full run (without `--quick`) starts `tests/run_suite.sh`, which writes its test folders under `~/.cache/factory-test-tmp` and removes them. Every line that reads a path prints it, marked "(override)" when an environment variable moved it.

- ledger and audit: the ledger opens and `factory audit` has no finding outside `accepted-findings.json`. Each line there has the finding hash (printed on the FAIL line), the decision that accepts it and the finding text. The decision must be a `D-NNN` section of your decision log (heading to next heading) that names the hash. A ledger decision does not count. A new line needs that section first. The file must be the committed copy in your planning repo: a changed working copy, or a file elsewhere (`FACTORY_ACCEPTED_FINDINGS`), fails. This holds against agents, which can write neither file. It does not hold against a same-user shell, which can write both (see [known limits](#known-limits)).
- claude code version: the frozen copy, or without one the `claude` on the pilot unit's PATH (`~/.local/bin` first), exits 0 and reports exactly the pinned version.
- analysis env: the environment for the current lock exists and runs exactly Python 3.14.8 from a uv-managed home (`factory env`).
- sandbox: a small script runs in the analysis sandbox with that environment.
- guard and unit files: the guard compiles, and the four unit files are in the repo.
- spec parts (skipped without a planning repo): for an owner with a build plan and a spec page: the table under `## Appendix A` of the plan equals the JSON part block of the spec (`<script type="application/json" id="factory-parts">`, a list of `id`, `name`, `status` built, partial or later, `commit`), ids are unique, a part whose target has no "later" is not marked later, each "built" part names a commit on `main` of this repo (one line "no branch main" while the repo has none), and the count "N built, N partial, N later" in the spec's banner (`<div class="banner">`) agrees. A banner without that count fails.
- prompt provenance: every prompt file starts with a `<!-- Provenance: ... -->` header.
- data register (skipped without a planning repo): every dataset in the data store has a row in your data register (a table line whose dataset cell names the DOI, or "zenodo <id>" for a Zenodo record, with nothing of an identifier before or after it). A row with a cell that starts with banned, excluded or to verify, or that says do not fetch, fails, and so does an empty record.
- disk floors: 4 GB on /tmp, 25 GB on the state disk.
- zero-byte files: no tracked file under `tests/` or `factory/` is empty.
- suite: `tests/run_suite.sh` with no arguments passes within an hour. It runs with its own fresh `FACTORY_STATE` and its floor of 360 tests: selfcheck drops a `FACTORY_MIN_TESTS` from the caller's environment. The line prints "Ran N tests".
- service lines: `factory-oversight.timer` and `factory-cp.service` are enabled and active. `factory-pilot.service` is enabled and either running or ended cleanly (inactive with Result=success, since the pilot ends by itself when no work can start). Failed, auto-restart and disabled fail. An idle pilot line says "never ran" or "ended 4 (second pilot)" when that is how it stands. The installed copies in `~/.config/systemd/user` must equal the repo copies (the timer line also compares `factory-oversight.service`).

`factory selfcheck --quick` skips the suite and the service lines. The exit code is 0 when no line fails. A skipped line says why.

### Your planning repo

Three records of the owner live outside this repo: a decision log, a data register and the list of accepted audit findings. Keep them in a git repo of your own and name it in `FACTORY_PLANNING`. The factory then reads these files, and each one can be moved with its own variable:

| File in the planning repo | Variable | What it is |
|---|---|---|
| `docs/DECISIONS.md` | `FACTORY_DECISIONS_MD` | one section `## D-001`, `## D-002` ... for each decision |
| `docs/DATA-REGISTER.md` | `FACTORY_DATA_REGISTER` | a Markdown table with one row for each dataset you may use |
| `docs/accepted-findings.json` | `FACTORY_ACCEPTED_FINDINGS` | `{"accepted": [{"hash": "...", "decision": "D-001", "finding": "..."}]}` |
| `docs/factory/BUILD-PLAN-v2.1.md`, `docs/factory/spec.html` | `FACTORY_BUILD_PLAN`, `FACTORY_SPEC` | only for a build plan with a table of parts and a spec page: most owners have none |

Without `FACTORY_PLANNING` the lines "spec parts" and "data register" are skipped, and no audit finding can be accepted.

## Known limits

The threat model in short: there are three actors. Agents (no Bash, guard on every tool call, reads confined to the worktree) and sandbox scripts (bwrap, no network, no home, named mounts only) are held by the factory. The builder, a Claude session with a shell under the same Unix user, can read and write every file, edit the ledger with sqlite, set any environment variable and change the factory code.

- Against the builder, only the owner signature (key never in ssh-agent), a root-owned trust root with no passwordless sudo, the external timestamp and a third-party re-run from signed hashes hold. The gate code, the user-owned trust root, frozen files, the guard deny list, the ledger triggers, the primary mark, the holdout lock and the mount log stop mistakes only.
- The confirmation store is readable by the operator account until owner step O7. No confirmatory study should be released before it.
- Confirmatory studies: the simulation catches honest mistakes only (a generator and analyser that collude through the data, or a script that acts differently on the real data, are caught only by the critic and the owner reading the code). A script on the confirmation part can leak about 6 bits once per held run through its error class. The test ledger marker is a mistake guard only. A crash after the confirm mount turns the primary into a failed run with no class. The holdout lock is keyed on host plus record, so the same data under another record id is not detected.
- An operator with a shell can insert a whole run that the gate and the audit accept. For exploratory work this is accepted and not detected. The audit lists rows written by `cli` and `operator:claude`.
- The channel of an owner action is what the environment and the writer say. The same-user builder can set both, so the count is a record, not a proof.
- In an exploratory study the second calculation may use some intermediate files of the first analysis, for example values per person, when the raw data alone cannot give a result in the time limit. Such a number checks only the steps after those files. The second script says for each number which files it used, and it never sees the results of the first analysis.
- The check for typed numbers in a report sees digits, not number words. "Twelve percent" passes it.
- The proxy of the experiment trials checks the path and the model of a request. It does not check whether the request asks for tools that run on the server, or names MCP addresses. So a trial agent could reach the web through the model provider.
- Not built: the separate Unix user, a factory-wide pause on a version mismatch, every temp path off /tmp, a daily cap as a ledger record.
- The minutes field in the control plane is not built yet. Control plane answers are counted with their channel, without minutes.

## Experiment pack

The pack runs own `claude -p` trials and exports them as a dataset. The design template is an example: does more reasoning effort raise the pass rate? Change its question, its cells and its task set. It never starts a trial by itself: every step below is yours.

1. Proxy credential (outside the builder's sight): a file with the secret, and `~/.config/factory-experiment/proxy.json` with `{"kind": "oauth", "file": "<path>"}` (a long-lived token from `claude setup-token`, Max) or `{"kind": "api_key", "file": "<path>"}`. The proxy reads it into memory and writes it nowhere. The sandbox only holds a placeholder.
2. `factory experiment init my-trials`, then `factory experiment template example-pilot --pilot --binary ~/.local/share/factory/claude/<v>/claude --version <v> > example-pilot.json` (the binary is the frozen copy that `factory freeze-claude <v>` makes, and the version must be the runner pin). Set `register_row` (add the row for the factory taskgen v1 task set to your data register first) and check the cells.
3. `factory experiment design my-trials example-pilot.json`: task set, design record, freeze, critic review queued. Run the pilot unit or `factory work --project my-trials`.
4. Read `designs/<id>/design.md` and the review, then `factory sign my-trials design design:<id>:<sha> approve` in your own terminal.
5. Pilot: `factory experiment schedule my-trials example-pilot --cells <one cell>` (3 trials, first check: does the proxy work with Max OAuth?), `factory experiment status my-trials example-pilot` to reprice, then schedule the rest. In an exploratory project `--small` schedules a reviewed pilot without your signature, with a spend stop of at most 20 USD and 60 USD in seven days.
6. Full design: a new spec with the measured `cost_per_cell_usd` and your `stop.spend_usd`, steps 3 to 4 again, `schedule`, later `factory experiment export my-trials <id>`, then sign the manifest as `exports/<id>/HANDOFF.md` says.

Stops: spend over `stop.spend_usd` or infrastructure failures above 10 % in a cell pause the project with one point. Answer `resume` (for spend with `--ceiling <USD>`) or `stop`.
