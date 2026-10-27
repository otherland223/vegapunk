# Confirmatory path: deviations from the Phase 6 plan

The build follows `docs/factory/PHASE6-PLAN.md` (in the studies repo). These are the places where it does something other than the plan says, and why. Review: `docs/review/factory-phase6/adjudication.md` (studies).

1. **Test key fingerprint.** No fixed test key is committed in `tests/fixtures/`: tests make a throwaway key each run. Rows signed in test mode carry `test_key=1` and are refused outside test mode. The test trust root is `STATE/test-owner/allowed_signers`, read only in test mode. The test marker is set only on a ledger with no project and no owner verdict yet.
2. **Who writes an amended script.** `analysis_script` is refused at confirmatory stage 5, so the owner commits the change to `main`. A critic task with input `{"amendment": true}` sees only the diff and the error class and sets `change_class`, then the owner signs the amendment. No amendment is signed before the primary attempt.
3. **Frozen-file check after a run.** It compares only the files the run changed, because the owner's amendment commit comes before its signature.
4. **Lab reads rule.** Nothing detects a "full-sample outcome statistic". Any read of the card's data by the lab or its projects, including a search over the whole tree, makes the stage 0 gate ask for a note in the stage 0 statement.
5. **Python 3.14.8.** The lock pinned only 3.14. `ensure_env` builds with 3.14.8, and simulation and confirmation runs refuse any other version. Existing environments are not rebuilt.
6. **Failed primary run.** The main result is the first passing secondary (it does not move with later amendments). The limits line then says the numbers come from an amended script written after reading the failed output, and with any `plan_change` the claims are labelled an exploratory deviation.
7. **Release record.** The stage 10 statement, split seeds, ratio, unit column, table hashes, the external timestamp reference (from the stage 10 note) and a check list go into `report/release.md`, written by the stage 11 `after` task. If the stage 10 statement no longer holds, the task fails and the `11-after` gate stays closed.
8. **Confirmation hashes appear early.** The report appendix prints every signed statement, and the stage 3 statement carries the confirmation table hashes, so they are in the report from stage 8. The seed only comes out after stage 10.
9. **`release_confirm(con, project, key)`** loads the pack from the project row.
10. **Labs and effective mode.** The "a card says confirmatory" rule applies to projects, not labs.
11. **Statement file format.** The signed file is the canonical JSON line plus a newline.
12. **Small additions.** The owner's compute budget (`sandbox_seconds`) is bound in the stage 3 statement and the simulation record. A failed `simulate` goes back to `analysis_script` as a fix round (before any data). A `fetch` or `fetch_docs` of a record under a holdout lock is refused. The guard also blocks reads of hard-linked files. An invalid-signature event is skipped on read-only connections.
13. **Runner bug fixed.** A "hold" from `on_check_failure` counted retries from a stale task row and retried instead of holding.
14. **Old tests changed.** Two tests set `FACTORY_ALLOW_DIRTY_TEST` (their card makes the project confirmatory), one signs with the test key instead of inserting an owner row by hand, and the Phase 5 stage 11 test now expects the after task to fail without a stage 10 statement.
15. **Test 26 data stages.** Stages 1 and 2 of the full path use fixture records for the dataset and split (no network).

Known residuals (see the threat model, 6.0, in the plan):
- The simulation catches honest mistakes only. Each simulated `analyse` call runs in its own sandbox laid out like the real run, and the runner counts the decisions outside, but a generator and analyser that collude through the data, or a script that acts differently on the real data, are caught only by the critic and the owner reading the code.
- A fake traceback lets a script on the confirmation part choose one builtin exception name (about 6 bits, once per held run).
- The `test_ledger` marker in `meta` is a mistake guard only: the builder can insert it with sqlite.
- A crash or kill after the mount row turns the primary into a failed run with no class. Deferred to Phase 8.
- Every confirmatory owner-gate check hashes the stored data parts again, which is slow for large datasets.
