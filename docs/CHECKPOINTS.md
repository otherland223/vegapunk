# Checkpointed sandbox runs

Plan: docs/factory/GPU-PLAN.md in studies, revised plan, items D-a and K1 to K5 (reasons in docs/review/factory-gpu-plan/adjudication.md, owner decision D-024). G0 and every GPU item are not built. Tests: `tests/test_checkpoints.py`, pass tests 1 to 8.

## What a script sees

- An exploratory run_script or run_rederive run gets one writable folder at `/ckpt` and `FACTORY_CKPT=/ckpt`. The host folder is `STATE/results/ckpt/<key>/ckpt`. The key is a hash of the task type, the project, the script sha, the lock sha, the input hashes, the sandbox budget and the sha of `factoryplot.py`.
- `factoryplot.unit(name, compute)` returns a finished unit from `/ckpt` or computes, stores and returns it. Numbers and lists go to JSON, numpy arrays to `.npy` without pickle. A unit is written to a hidden temporary file with a random name, synced and renamed. It returns the value as read back, so a fresh run and a resumed run get the same value. A unit name used twice in one run is an error, with and without `/ckpt`. The prompts say that a name covers one computation and that `compute` has no side effects.
- The folder is measured every 2 s while the script runs. Only visible files count: a file that is deleted but still open is not counted. Over 4 GB the sandbox is stopped. The run fails with exit -125 and the message "checkpoint folder /ckpt is over its cap". That is a script failure, so it goes to the normal fix round.

## What the runner does

- After a registered success (the ingest of the result or the re-derivation), the folder is deleted. After a timeout it is deleted too, so an unchanged script never gets a fresh budget on top of old units. After any other failure it stays, and the next run with the same key resumes from it. Before each run the runner deletes the hidden temporary files in the folder. `reap` deletes a folder when its last run is more than 14 days old.
- The guard refuses every agent read of `STATE/results/ckpt` (it is in the deny list, beside "outside the worktree").
- When a worker dies during an exploratory run_script or run_rederive, the next `reap` requeues the task without an infra retry, a check retry, a budget retry or a fix round. Before the rerun starts, `reap` waits up to 10 s until the old sandbox has stopped, then kills it. The run row says "reaped: resumes from its checkpoint folder". If a run of the task started before the current boot (`btime` in `/proc/stat`), `reap` sends no signal at all and does not wait: after a reboot the stored process group ids belong to other processes.
- `factory reproduce` gives each exploratory script a new empty `/ckpt` inside its temporary folder, and a confirm run none. Its timeout is the project's sandbox budget. It compares at relative 1e-9 (floor 1e-9), not at the D-024 default: it is the same script on the same inputs.
- `analysis.compare` uses the plan tolerance exactly as given when the plan has one for the number (0 included). Else it uses relative 1e-6 with an absolute floor of 1e-9. Each comparison row has `rule` ("plan" or "default rel 1e-06"). A re-derivation record has `comparison_rule`.

## Where the build differs from the plan

- **Confirmatory runs get no `/ckpt`.** This covers the simulation, the run on the confirmation part, the re-derivation on the confirmation part and their reproduction. There `factoryplot.unit` only computes. Reason: a folder that keeps state from the confirmation part across runs would need its own proof that no agent and no later run can reach it, and the one-look rule (`mount_role`) refuses a second confirm run anyway, so a resume could not use it. A reap in a confirmatory project still counts as an infra retry, as in Phase 6. A long confirmatory run therefore does not survive a restart yet.
- **Resumes are capped at 20 per task.** After that, a reap counts as an infra retry again (hold after 5). Reason: a script that crashes the worker every time must not loop forever.
- **The cap is measured, not enforced by the file system.** A script can write up to about 2 s of disk speed past 4 GB before it is stopped. The per-file limit of 1 GB applies as before. Deleted but open files are not counted. Reason: a real quota needs root or a loop device.
- **Each entry counts as at least 4 KB** toward the cap, so many empty files cannot get round it.
- **The key does not include the vocabulary file.** It is as the plan states. A changed vocabulary changes figure labels, not unit values.
- **A run record names its folder key** (`ckpt` in the result and re-derivation records) and how many entries the folder had at the start (`ckpt_files_at_start`). The plan did not ask for this. It shows a resume in the record, and it lets `ingest` delete the right folder.
- **The sandbox now runs under `Popen`** with a poll loop, not `subprocess.run`, so the cap can be checked while the script runs. The spy in `test_phase3.test_sandbox_limits_are_set` follows this.
- **The test double of claude** can write a given script (`FAKE_SCRIPT_FILE`) for the analyst and the critic.
- **Pass test 4.** "Writes outside /out and /ckpt are refused" is tested for `/data`, `/factorylib`, `/job/script.py` and `/usr`. A write to a new path in the sandbox root (for example `/job/x`) works, as before this build. It lands in bwrap's in-memory root and is lost when the run ends, so it never reaches the host.
- **Pass test 8** needs statsmodels. The test builds the real analysis lock offline from the local uv cache (`UV_OFFLINE=1`), in the test's own state folder. If the cache lacks a wheel, the test is skipped and says why.
- **Review round** (docs/review/factory-checkpoints/adjudication.md in studies, FIX NOW items 1 to 8) is applied. The owner defaults are taken: absolute floor 1e-9, and confirmatory runs get no `/ckpt`. The LATER items are not built: a total disk cap over all folders, a reproduce timeout from the recorded seconds, `/ckpt` for reproduce outside the RAM tmpfs, a free resume only when units grew, the wait inside the reap transaction, a read-only sandbox root, and a walk that stops at the cap.
- `tests/test_factory.py` `test_c11_crash_recovery` now gives its fake run rows a start time of now instead of 0. With 0 the run counts as from before this boot, and the reaper rightly sends no signal.
