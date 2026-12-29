# Safety of long runs

How work survives a restart, a full disk and a busy ledger, and what a backup holds. The tests are in `tests/test_hardening.py` and `tests/test_checkpoints.py`.

## Checkpoints

A long analysis script of the research team can save finished parts and go on after a restart. The script calls `factoryplot.unit(name, compute)`: the part `name` is calculated once, saved, and read back the next time.

- **When it goes on.** Only when the script, its inputs, its packages and its time budget are the same as before. After any change it starts from the beginning.
- **When the saved parts are deleted.** After a success, after a timeout, and 14 days after the last run. After a timeout they go because an unchanged script must not get a new time budget on top of old work.
- **How often.** A task may go on after 20 restarts. After that, each further one counts as a failed try.
- **How much.** 4 GB for one script and 16 GB for all together. A script that goes over its 4 GB is stopped, and the run fails. The size is measured every 2 seconds, so a script can write more for a moment. When all together are too large, the oldest folder that no open task needs is deleted.
- **Agents cannot read them.** The guard refuses it.

**Signed runs have no checkpoints.** A run on the held-back data of a [confirmatory study](CONFIRMATORY.md) keeps nothing between runs, because a folder with parts of that data would need its own proof that nobody can read it. So a long signed run does not survive a restart. An agent run has no checkpoints either and starts again.

Writes outside `/out` and `/ckpt` are refused or lost when the script ends.

## Restart and crash

When a worker dies, the next pass of the factory finds its task and puts it back into the queue. After a reboot it stops no process by its old number, because that number may belong to another program now.

A worker renews its hold on a task every 60 seconds. When the ledger is busy, it tries again until shortly before the hold ends. Then it stops the agent, and the task is run again. Other writes to the ledger wait up to 30 seconds and are not tried again.

## Full disk

Tasks that write large files wait while less than 25 GB are free, and you get one question about it. Other tasks go on, and a task that runs already is not stopped. Each team names these tasks in `HEAVY_TASKS`.

`FACTORY_DISK_FLOOR` (in bytes) raises the 25 GB. It lowers them only for a state folder that is not the default one, for example in a test.

## Repeat a calculation

`factory reproduce <project>` runs the stored scripts again on the same data and compares each number. Whole numbers must be equal, others may differ by a relative 1e-9. Numbers marked as measurements, such as a run time, are shown and not compared. If the packages, Python or the data have changed, it says so and compares nothing. A repeat that was killed goes on where it stopped, except for a signed run.

This is stricter than the check of the [second calculation](../factory/packs/research/README.md#what-makes-it-special), which another agent writes. There the tolerance of the plan counts, and without one a relative 1e-6.

## Backup and restore

A [backup](OPERATIONS.md#backups) holds the ledger, the project repositories, the runs, the results, the signatures, the data and the list of GPU approvals that were used. It leaves out checkpoints and temporary folders. The ledger is copied first and in one step, so running tasks are not held up.

- **On a nearly full disk** the data is left out. The disk counts as nearly full when less than twice the size of the newest full backup is free. The newest full backup is never deleted.
- **A restore** needs `factory stop` first and no running task. It replaces only what the backup holds, so results or data that the backup lacks stay in place. It is refused when it would forget a run on held-back data, unless you pass `--past-confirm-mount` in your own terminal.

## Known gaps

- A run that started and was merged while a backup was made is in the repository and not in the ledger of that backup. Nothing checks for it.
- A repository is copied file by file, so a copy during a git write may be broken.
- Two `factory reproduce` calls on one project at once share a folder.
- The limit of 16 GB is not checked while a script runs, and no disk space is reserved for a running script.
- Deleted files that are still open do not count toward the 4 GB. A real limit would need root.
- Some temporary folders of the factory are under `/tmp`.
