# Safety of long runs

How a run survives a busy ledger, a full disk and a restart. The tests are in `tests/test_hardening.py` and in `tests/test_checkpoints.py` (tests 9 to 13).

## What protects a run

| Protection | Code | Test |
|---|---|---|
| Heartbeat retry on a busy ledger | `runner.heartbeat`, `_supervise` | `test_heartbeat_survives_a_lock_held_90_s`, `test_heartbeat_gives_up_before_the_lease_runs_out_and_a_waiting_worker_reaps` |
| Reproduce on disk, resumed, with a timeout from the recorded run time | `analysis.reproduce`, `repro_timeout`, `ckpt_seconds` | `test_9_reproduce_killed_after_one_unit_resumes_with_the_same_numbers`, `test_13_a_finished_reproduction_never_leaves_units_and_the_folder_follows_the_environment`, the confirm reproduce with Ctrl-C in `test_phase6` |
| Unit names unique across the processes of one run | `factoryplot._claim`, `FACTORY_CKPT_RUN` in `analysis.run` | `test_10_unit_names_are_unique_across_processes_of_one_run` |
| 16 GB total cap over all checkpoint folders | `analysis.cap_ckpt`, called by `runner.reap` | `test_11_total_cap_deletes_the_oldest_folder_not_in_use` |
| Disk floor of 25 GB before a task that writes large files | `runner.DISK_FLOOR`, `disk_low`, `disk_point`, `lease_next` | `test_disk_floor_holds_sandbox_and_fetch_tasks_with_one_owner_point`, `test_disk_floor_override_only_lowers_the_floor_for_a_test_state` |
| Backup while tasks run, with `results` and `signatures` | `backup.backup`, `backup.restore`, `oversight.backup_step` | `test_12_backup_keeps_results_and_signatures_and_a_restore_reproduces`, `test_backup_runs_while_another_connection_writes`, `test_backup_skips_vanished_and_transient_files`, `test_low_disk_backup_leaves_out_the_data_store_and_keeps_a_full_one`, `test_restore_keeps_what_the_backup_lacks_and_clears_old_pids` |
| `fetch_docs` skips dropped cards | `pack.dropped_cards`, `build_prompt`, `task_refusal` | `test_fetch_docs_skips_dropped_cards` |

## Disk floor

- **The value.** `runner.DISK_FLOOR` is 25 GB. `FACTORY_DISK_FLOOR` (bytes) may raise it. It may lower it only when the state is not the default `~/.local/share/factory`, so a value left in your shell never turns the floor off for the live factory. A value that is not a whole number stops `factory work` at its start. Each `work` call writes the floor in force in a `work_started` event, and `work_parallel` writes it in `worker_started`. `tests/run_suite.sh` sets 0, because the tests write little. A single test module on a disk with less free space needs `FACTORY_DISK_FLOOR=0` too.
- **Which tasks it holds.** The tasks that write large files: `run_script`, `run_rederive`, `simulate`, `fetch`, `fetch_docs` and `split`. Other tasks are leased as before. The floor is checked when a task is leased. A task that runs already is not stopped.
- **The owner point.** The floor raises a non-blocking point (`action: disk_floor`) on the project of the first task it holds. Only one is open at a time. After you answer it, the next lease below the floor raises a new one.

## Checkpoint folders

- **The total cap** is applied in `reap`, which runs at the start of every `factory work` and every 15 s while `work --wait` waits. It is not applied while a sandbox runs. The cap of 4 GB per folder applies during a run. Reproduce folders do not count toward the 16 GB. They are deleted after 14 days, like checkpoint folders.
- **What the cap never deletes.** A folder stays while any task of its project is running, held (hold, quarantine) or waiting (queued, ready), whatever its type, and while the tasks its run ids name are in such a state. After a failed check the fix round is queued while the sandbox task is `failed`, and the same key may run again, so the folder of a long run must stay. When everything over the cap is protected, a `ckpt_cap` event with `over: true` is written.
- **Unit name markers.** Each sandbox run with `/ckpt` gets a random `FACTORY_CKPT_RUN`, which every process of the run inherits. `factoryplot.unit` creates `/ckpt/.units/<run>/<name>` with `O_CREAT | O_EXCL`, so a second process of the same run that uses the name fails with "unit name used twice in one run". Before each run of a key the markers of earlier runs are deleted, together with half-written units, because markers count 4 KB each toward the folder's cap. A resume may use the names of the killed run again and reads their stored units. A fresh key starts with an empty folder. Without `/ckpt` (confirmatory runs, outside the factory) the check stays per process. The marker folder does not count as a unit in `ckpt_files_at_start`.
- **The key covers `factoryplot.py`.** When that file changes, the key changes, and older checkpoint folders are not resumed.
- **Wall seconds.** `ckpt_dir` lists each run in the folder's meta file, and `analysis.run` writes the run's wall seconds there every 10 s and at the end. A killed run counts up to about 10 s less than it ran. The meta file is written to a temporary file, synced and renamed. A meta file that does not parse (a power cut) is rebuilt with an empty run list, and the units stay. The result record has the sum as `ckpt_seconds`. An older result without it counts its own `seconds`.

## Reproduce

- **When the folder stays.** Its key is a hash of the project, the result run, the lock sha, the Python version and the input hashes now, so units from another environment are never read back. It is deleted after every run that finished (exit 0, match or not), after a timeout and after going over the cap, so a later call never replays old units or gets a fresh budget on top of them. It stays only after a kill or a failed run, so the next call resumes. A result with no numbers counts as matched.
- **Confirm runs** get no `/ckpt`. A leftover folder is deleted before the call, and the folder is deleted after it, also after Ctrl-C or an exception. `results/repro` is on the agent deny list.
- **The script** comes from `RESULTS_ROOT/<run>` when that folder exists, else from the path in the record. A restore into another state folder keeps the record's old absolute path, so the path alone is not enough. The script hash is checked in both cases.

## Heartbeat on a busy ledger

Each attempt blocks for the connection's busy timeout (30 s), and that time counts against the margin of 30 s before the lease ends. The wait between attempts is 1, 2, 4 up to 30 s. Any `OperationalError` is retried, and its text is kept, so a full disk is not reported as "busy". A retry that succeeds writes a `heartbeat_busy` event.

When the heartbeat gives up, it kills the child process group, writes the text to `runs/<run>/lease_lost.txt` and, if the ledger allows it, a `lease_lost` event. The run row stays open. The reaper then ends it with its own reason, so a resumable task counts toward `RESUME_LIMIT`, and copies the text into its `reaped` event. A `work --wait` worker reaps every 15 s while it waits, and also waits while its own task is still `running`, so a pilot worker requeues and reruns the task itself. If the ledger is locked while it waits, it tries again after 15 s. Without `--wait` the error is raised.

Other ledger writes of the run path are not retried. They wait the busy timeout of 30 s.

## Backup and restore

- **Order.** The ledger is copied first, in one step (`pages=-1`). In WAL mode that is a read snapshot: it blocks no writer, and a write by another connection does not restart it. A copy in steps restarts on every such write and may never end on a busy ledger. The files are copied after it with no lock held. A file that vanishes during the copy is skipped, and git lock files (`*.lock`) and temporary objects (`tmp_obj_*`) are never copied.
- **Commits newer than the ledger copy.** A repo may hold one. If its run was running in the ledger copy, the reaper holds that task after a restore. A run that started and merged during the copy is in the repo but not in the ledger copy, and nothing checks for it.
- **Low disk.** The disk counts as low when free space is below twice the size of the newest backup that holds the data store. A low backup leaves out only the data store copy, and `backup.json` names it. `prune` keeps the newest 7 and always the newest full backup.
- **Restore** replaces a kept folder only when the backup has it, so an old backup without `results` or `signatures` leaves the live ones in place. It keeps the live data store when the backup has none, and refuses such a backup when the state has no data store. In the restored ledger the process ids of running tasks are cleared, so the reaper signals no process of this boot. A backup without `backup.json` is taken as full. When `results` is replaced, the state's checkpoint, reproduce and temporary folders go too.

## Dropped cards

Cards have no status of their own. A card counts as dropped when a project of the same lab made from it has the status `dropped`. The same rule applies to the holdout-lock check of `fetch_docs` in `task_refusal`.

## Known gaps

- Two `factory reproduce` calls on one project at once share a folder.
- A repo is copied file by file, so a copy during a git write may be broken.
- A merge during a backup copy is not noticed.
- The total cap has no lock, and no disk is reserved for a running sandbox task.
- Only the heartbeat retries ledger writes.
- Some temporary paths of the factory are under /tmp.
