# Vegapunk

Vegapunk is a research factory. It runs research projects with Claude Code agents, one short run per task. A lab (for example Lab A or Lab B) writes question cards, reviews them and picks the ones worth doing. Each picked card becomes a project with its own git repo. A project goes through fixed stages: question, novelty, data, design, access, analysis, claims, verification, writing and paper review. Exploratory projects end as "reported". Confirmatory projects also need the owner's signature at stages 0, 3 and 10 and end as "released".

The runner, not the agents, keeps the state. Every task, run, record, decision and owner verdict is a row in one SQLite ledger. Agents have no shell. A guard checks every tool call against the run's write scope and read scope. Analysis scripts run in a bubblewrap sandbox with no network and only named mounts. The runner splits each dataset by unit in its own split task after the fetch. The full raw data stays in the read-only store, the confirmation part is never mounted for an agent and is mounted for the confirm run only after the owner signed the pre-registration.

Plans, reviews and decisions live in the studies repo (`~/work/studies/docs/factory/`). The build plan is `BUILD-PLAN-v2.1.md`, the current phase is `PHASE8-PLAN.md`, the living spec is `spec.html`.

## Install

Needs Linux with systemd, Python 3 (standard library only for the factory itself), git, `uv`, `bwrap`, `ssh-keygen` and Claude Code at the pinned version (`runner.CLAUDE_VERSION` in factory/core/runner.py). Node 26 for the control plane.

1. Clone or check out the repo at `~/work/factory`. The wrapper `bin-factory` runs `factory.cli` with `python3 -I`. Link it once: `ln -s ~/work/factory/bin-factory ~/.local/bin/factory`.
2. Build the analysis environment for the pinned lock: `factory env`. It builds `STATE/env/<lock hash>/venv` with Python 3.14.8 and the hashed lock in `factory/packs/research/envs/analysis/requirements.lock`.
3. The Claude Code auto-updater stays on for this account (owner decision D-027). The pilot unit sets `DISABLE_AUTOUPDATER=1` for its own runs. After an update, every agent run fails with class `policy` until the pin moves. The pin moves only after the live isolation check (`tests/isolation_live.py`, PHASE4-LOG item 18). A run under another version fails with class `policy`.
4. Install the user units (the build installs nothing, these steps are yours):
   ```
   cp ~/work/factory/systemd/factory-oversight.service ~/work/factory/systemd/factory-oversight.timer \
      ~/work/factory/systemd/factory-pilot.service ~/work/factory/cp/factory-cp.service ~/.config/systemd/user/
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
- **Planned pause:** a script that stops at the time limit on purpose (`factoryplot.stop("pause", ...)`) gets the outcome `paused`, not `failed`, and a new task goes on from its saved units. Older pauses stay `failed` in the ledger. Counts recognise them (`db.paused_sql`).
- **Status:** `factory status`, `factory view overview`, `factory digest`, the control plane at http://factory.localhost:7480 (`cp/README.md`).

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
| Accepted audit findings | `accepted-findings.json` in this repo |

The backups are on the same disk as the ledger. A copy to another disk is your job.

## Owner commands

Each owner action is counted in the digest with its channel (CLI, control plane, relay from a Claude session or the chat). An action counts for the owner only when its writer is an owner writer (`owner:cli`, `owner:web`, "owner, relayed by claude ..."). The same command by any other writer (the builder, an operator, the pilot unit) is counted as an operator action in its own column. Give `--minutes <n>` on `answer`, `sign`, `budget` and `resolve` if you want the time you spent counted too. `--minutes` is refused for a writer that is not an owner writer. The digest shows minutes stated and actions per week. It never derives minutes from timestamps.

| Command | What it does |
|---|---|
| `factory answer <point id> "<choice>" --writer owner:cli --source "<where>" [--note ...] [--minutes n]` | Answers an interaction point. The choice must be one of its options or start with "other". Since 28 December 2026 each question says what happened, what it holds up, what each choice does, a recommendation or why there is none, and what happens if you do nothing (`core/points.py`). Older questions keep their old form. |
| `factory sign <project> <stage> <item> approve\|reject\|veto\|correct [--note ...] [--minutes n]` | Owner checkpoint. Only in your own terminal (needs a tty, refused in a Claude session, an agent run and the control plane). One exception: the control plane can approve and start a reviewed main design of an exploratory experiment (`factory start-design`), at most 50 runs at a time, after you type the project id. In a confirmatory project it signs a statement with your owner key. |
| `factory budget <project> --sandbox-hours h --source "<where>" [--minutes n]` | Compute budget for one sandbox run of a project (0.1 to 48 h). Fixed after stage 3 in a confirmatory project. |
| `factory resolve <forecast id> 0\|1\|void --source "<where>" [--correct "<reason>"] [--minutes n]` | Resolves a forecast. Only in your own terminal. |
| `factory forecasts [--json] [--apply]` | Lists the forecasts that a ledger record answers without judgement (`core/forecast_rules.py`: only "the next critic verdict on this card"), and the due ones that need you. Reads only. `--apply` writes the first list with the writer `runner:forecast-rules`, only in your own terminal; the daily oversight does the same. A wrong one: `factory resolve <id> ... --correct "<reason>"`. |
| `factory stop --reason ...` and `factory resume --reason ...` | See above. |
| `factory task <id> requeue\|cancel\|finish --reason ... --writer ...` and `factory project <id> pause\|resume ...` | Task and project status. |
| `factory spawn <lab> <card> --mode confirmatory --writer ... --reason ...` | Starts a confirmatory project from a card. Only in your own shell. |

## Owner steps

From Phase 6 (confirmatory integrity, studies `docs/factory/PHASE6-PLAN.md`, "Owner steps"). Without them, real confirmatory gates do not open, and tests use a test key.

- O1 Key: `ssh-keygen -t ed25519-sk -O verify-required -C factory-owner -f ~/.ssh/factory_owner` (hardware key), else `ssh-keygen -t ed25519 -C factory-owner -f ~/.ssh/factory_owner` with a strong passphrase. Never `ssh-add` it. `factory keysetup` prints these commands.
- O2 Root-owned trust root: `/etc/factory/allowed_signers` with your public key, mode 0644.
- O3 Config: `key = ~/.ssh/factory_owner` in `~/.config/factory/owner.conf`.
- O4 No passwordless sudo for your user: `sudo -n true` must fail.
- O5 Publish the key fingerprint outside this machine.
- O6 External timestamp (OpenTimestamps or OSF) of each stage 3 statement hash. Give the reference in the stage 10 note.
- O7 Confirmation store out of the builder's reach (separate Unix user or encryption) before Study 1 is released.

From Phase 7 (oversight, `docs/OVERSIGHT.md`): install and enable the timer, `loginctl enable-linger`, one smoke run, and a backup copy to another disk.

From Phase 8: clear /tmp and free disk until the floors hold (8.0), keep the auto-updater rules of install step 3, install the pilot unit (install step 4), answer the questions "before the pilots".

## Disk floors

- The worker leases no sandbox or fetch task while the state disk has less than 25 GB free (D-028), and raises one owner point (`runner.DISK_FLOOR`, 8.1). `FACTORY_DISK_FLOOR` may raise it, and lower it only for a test state.
- `factory selfcheck` fails below 4 GB free on /tmp and below 25 GB free on the state disk.
- `tests/run_suite.sh` keeps test folders under `~/.cache/factory-test-tmp`, not in the RAM-backed /tmp, and removes them.

## Cost limits

Costs are measured, not capped (owner decision 2026-10-25). Per-run budgets are off (`FACTORY_RUN_BUDGETS=off`). A daily cap would go into the three unit files (`factory-pilot.service`, `factory-oversight.service`, `factory-cp.service`) as `Environment=FACTORY_DAILY_USD=<usd>`. The pilot unit has the line as a comment. A ledger record for the cap comes when you first set one.

## factory selfcheck

`factory selfcheck` exits 0 only when every line is PASS. It opens the ledger read only (mode=ro) and writes nothing to the ledger, the state folder, the spec or the repo. The full run (without `--quick`) starts `tests/run_suite.sh`, which writes its test folders under `~/.cache/factory-test-tmp` and removes them. Every line that reads a path prints it, marked "(override)" when an environment variable moved it.

- ledger and audit: the ledger opens and `factory audit` has no finding outside `accepted-findings.json`. Each line there has the finding hash (printed on the FAIL line), the decision that accepts it and the finding text. The decision must be a `D-NNN` section of studies `docs/DECISIONS.md` (heading to next heading) that names the hash. A ledger decision does not count. A new line needs that section first. The file must be the committed copy in this repo: a changed working copy, or a file elsewhere (`FACTORY_ACCEPTED_FINDINGS`), fails. This holds against agents, which can write neither file. It does not hold against a same-user shell, which can write both (threat model 6.0).
- claude code version: the `claude` found on the pilot unit's PATH (`~/.local/bin` first) exits 0 and reports exactly the pinned version.
- analysis env: the environment for the current lock exists (`factory env`).
- guard and unit files: the guard compiles, and the four unit files are in the repo.
- spec parts: appendix A of studies `docs/factory/BUILD-PLAN-v2.1.md` equals the JSON part block of `docs/factory/spec.html` (`<script type="application/json" id="factory-parts">`, a list of `id`, `name`, `status` built, partial or later, `commit`), ids are unique, a part whose target has no "later" is not marked later, each "built" part names a commit on `main` of this repo (one line "no branch main" while the repo has none, until 8.5), and the count "N built, N partial, N later" in the spec's banner (`<div class="banner">`) agrees. A banner without that count fails.
- prompt provenance: every prompt file starts with a `<!-- Provenance: ... -->` header.
- data register: every dataset in the data store has a row in studies `docs/DATA-REGISTER.md` (a table line whose dataset cell names the DOI, or "zenodo <id>" for a Zenodo record, with nothing of an identifier before or after it). A row with a cell that starts with banned, excluded or to verify, or that says do not fetch, fails, and so does an empty record.
- disk floors: 4 GB on /tmp, 25 GB on the state disk (D-028).
- zero-byte files: no tracked file under `tests/` or `factory/` is empty.
- suite: `tests/run_suite.sh` with no arguments passes within an hour. It runs with its own fresh `FACTORY_STATE` and its floor of 250 tests: selfcheck drops a `FACTORY_MIN_TESTS` from the caller's environment. The line prints "Ran N tests".
- service lines: `factory-oversight.timer` and `factory-cp.service` are enabled and active. `factory-pilot.service` is enabled and either running or ended cleanly (inactive with Result=success, since the pilot ends by itself when no work can start). Failed, auto-restart and disabled fail. An idle pilot line says "never ran" or "ended 4 (second pilot)" when that is how it stands. The installed copies in `~/.config/systemd/user` must equal the repo copies (the timer line also compares `factory-oversight.service`).

`factory selfcheck --quick` skips the suite and the service lines. Paths outside this repo come from `FACTORY_STUDIES` (default `~/work/studies`) or `FACTORY_BUILD_PLAN`, `FACTORY_SPEC`, `FACTORY_DATA_REGISTER`, `FACTORY_DECISIONS_MD`, `FACTORY_ACCEPTED_FINDINGS`.

## Definition of done

From BUILD-PLAN-v2.1 with the pass rules of PHASE8-PLAN (P1 to P7). Each rule ends as "met", "met with recorded deviations (decision ids)" or "not met". The verdicts are given in PHASE4-LOG and here after the final panel (8.5). Until then the status column says what exists.

| DoD | Check (test or command) | Status on work/v1 at the 8.5 panel (2026-11-01) |
|---|---|---|
| 1 Lifecycle | `tests/test_lifecycle.py`: `test_full_lifecycle` (exploratory card to stage 9 and "reported" with no owner input, a confirmatory project held at stages 0, 3 and 10 until the owner signs, a relabelled confirmatory card that neither spawns nor advances) | test passes |
| 2 Roles | `test_role_table` in `tests/test_lifecycle.py` (each role of the role table has a task type with schema, tools, write scope, a step check and a passing fake run), and the selfcheck line "prompt provenance" | test passes, all 23 prompt files have a header |
| 3 Spec coverage | `factory selfcheck` line "spec parts", plus the 10-statement sample of the 8.5 panel | the part block agrees with appendix A, the line fails until the repo has a `main` branch (8.5) |
| 4 Confirmatory blockers | impl-2 item 7 (gate integrity): `test_forged_column_or_record_leaves_gate_closed`, `test_update_structured_on_finished_run_is_refused`, `test_verdict_from_other_stage_or_before_input_does_not_count`, `test_c1_forged_verdicts_do_not_count`. Item 8 (owner key): `test_owner_checkpoint_needs_signature`, `test_01_to_06_forged_rows_leave_the_gate_closed`. Item 9 (code state): `test_dirty_factory_tree_refused_for_confirmatory`, `test_amend_must_change_the_named_file`, `test_merge_refuses_diff_that_differs_from_record`, `test_11_freeze_history`. Item 10 (mode from the card): `test_relabelled_confirmatory_card_does_not_advance`, `test_m1_card_stays_confirmatory`, `test_hung_child_is_killed_and_partial_tokens_kept`, `test_daily_spend_cap`. Item 11 (real guard in the harness): `test_scope_violation_blocked_by_real_guard`, `test_stop_mid_run_blocks_tools_and_merge`, `test_failed_commit_does_not_merge`. impl-3 item 6: `test_per_stage_freshness`. impl-3 item 7: `test_lost_lease_keeps_result_file`, `test_no_change_crash_does_not_hold`, `test_git_error_in_reap_rolls_back`, `test_requeue_resets_counters`. Gate forgery (at least 10): tests 1 to 12 of `tests/test_phase6.py`, from `test_01_to_06_forged_rows_leave_the_gate_closed` to `test_12_adopt_rules`. Outcome reads (at least 10, with a new download and WebFetch): `test_ten_agent_read_attempts_on_confirmation_part_fail`, `test_15_web_download_and_new_fetch_refused` | tests pass, the count of attempts is checked by the 8.5 panel |
| 5 Traceability | `factory trace example-2` exits 0 on its report. Untraced numbers fail the build: `test_typed_number_fails_the_build`, `test_rules`. Run trace: `test_success_is_fully_traced` | tests pass. `factory trace` prints the trace and always exits 0, so P5 is reported on the report-build check and its tests (recorded deviation). The example-2 report waits for 8.2 |
| 6 Tests | `factory selfcheck` (full) exits 0 on `prototype-v1` on this machine | not yet: see the selfcheck result in the 8.3 report |
| 7 Real run | example-2 "reported" with a Phase 5 report, `factory reproduce example-2` exits 0 with every registry row matching at 1e-9, cost per role and total and owner inputs in the report. Label "reached with recorded deviations" (decisions 17, 22, 28, 34, D-022, D-023, ca583fb, wall clock over 8 h, lab rounds over 5) | stage 5 passed (344 numbers), critic re-derivation running. Reproduce runs after the tag (D-034) |

## Known limits

The threat model is in studies `docs/factory/PHASE6-PLAN.md`, section 6.0. In short: there are three actors. Agents (no Bash, guard on every tool call, reads confined to the worktree) and sandbox scripts (bwrap, no network, no home, named mounts only) are held by the factory. The builder, a Claude session with a shell under the same Unix user, can read and write every file, edit the ledger with sqlite, set any environment variable and change the factory code.

- Against the builder, only the owner signature (key never in ssh-agent), a root-owned trust root with no passwordless sudo, the external timestamp and a third-party re-run from signed hashes hold. The gate code, the user-owned trust root, frozen files, the guard deny list, the ledger triggers, the primary mark, the holdout lock and the mount log stop mistakes only.
- The confirmation store is readable by the operator account until owner step O7. Study 1 waits for it.
- Residuals of Phase 6: the simulation catches honest mistakes only (a generator and analyser that collude through the data, or a script that acts differently on the real data, are caught only by the critic and the owner reading the code). A script on the confirmation part can leak about 6 bits once per held run through its error class. The test ledger marker is a mistake guard only. A crash after the confirm mount turns the primary into a failed run with no class (before Study 1). The holdout lock is keyed on host plus record, so the same data under another record id is not detected.
- An operator with a shell can insert a whole run that the gate and the audit accept. For exploratory work this is accepted and not detected (appendix A, F1). The audit lists rows written by `cli` and `operator:claude`.
- The channel of an owner action is what the environment and the writer say. The same-user builder can set both, so the count is a record, not a proof (Phase 7 row 26 rest, LATER).
- Not built, with their home in PHASE8-PLAN "Not in Phase 8": the separate Unix user, a factory-wide pause on a version mismatch, every temp path off /tmp, a daily cap as a ledger record, the control plane FIX LATER rows, the build plan Deferred table.
- The minutes field in the control plane is deferred (decision D-026, home: control plane steps 5 and 6). Control plane answers are counted with their channel, without minutes.

## Experiment pack (Lab C trials, version 1)

Plan: studies `docs/factory/EXPERIMENT-PACK-PLAN.md`, owner decisions D-030. The pack runs own `claude -p` trials for example question and exports them as a dataset. It never starts a trial by itself: every step below is yours.

1. Proxy credential (outside the builder's sight): a file with the secret, and `~/.config/factory-experiment/proxy.json` with `{"kind": "oauth", "file": "<path>"}` (a long-lived token from `claude setup-token`, Max) or `{"kind": "api_key", "file": "<path>"}`. The proxy reads it into memory and writes it nowhere. The sandbox only holds a placeholder.
2. `factory experiment init labc-trials`, then `factory experiment template c1-pilot --pilot --binary ~/.local/share/factory/claude/<v>/claude --version <v> > c1-pilot.json` (the binary is the frozen copy that `factory freeze-claude <v>` makes, D-045, and the version must be the runner pin). Set `register_row` (add the row for the factory taskgen v1 task set to DATA-REGISTER first) and check the cells.
3. `factory experiment design labc-trials c1-pilot.json`: task set, design record, freeze, critic review queued. Run the pilot unit or `factory work --project labc-trials`.
4. Read `designs/<id>/design.md` and the review, then `factory sign labc-trials design design:<id>:<sha> approve` in your own terminal.
5. Pilot (E5): `factory experiment schedule labc-trials c1-pilot --cells <one cell>` (3 trials, first check: does the proxy work with Max OAuth?), `factory experiment status labc-trials c1-pilot` to reprice, then schedule the rest. Pass 4 (compaction on the pinned version) is checked on these trials.
6. Full design: a new spec with the measured `cost_per_cell_usd` and your `stop.spend_usd`, steps 3 to 4 again, `schedule`, later `factory experiment export labc-trials <id>`, then sign the manifest as `exports/<id>/HANDOFF.md` says.

Stops: spend over `stop.spend_usd` or infrastructure failures above 10 % in a cell pause the project with one point. Answer `resume` (for spend with `--ceiling <USD>`) or `stop`.
