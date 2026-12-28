# Daily oversight: setup (owner)

`factory oversee` runs backup, audit, re-verify sweep, forecasts and digest once. The forecasts step resolves the forecasts that a critic verdict in the ledger answers without judgement (`factory forecasts` shows them first). The user timer runs it daily. The build installs nothing. These steps are yours.

1. Do this only after Phase 7 is merged into ~/work/factory: the unit runs whatever is checked out there. Install the units: `cp ~/work/factory/systemd/factory-oversight.service ~/work/factory/systemd/factory-oversight.timer ~/.config/systemd/user/` and then `systemctl --user daemon-reload`.
2. Enable the timer: `systemctl --user enable --now factory-oversight.timer`. Check it with `systemctl --user list-timers`.
3. Let the timer run while you are logged out: `loginctl enable-linger $USER`.
4. Smoke run once: `systemctl --user start factory-oversight.service`, then read the events: `sqlite3 -readonly ~/.local/share/factory/ledger.sqlite "SELECT datetime(created, 'unixepoch', 'localtime'), body FROM events WHERE kind='oversee_step' ORDER BY id DESC LIMIT 5"`. There is one event per step, and `STATE/digest.md` is new. `journalctl --user -u factory-oversight.service -n 20` shows the same lines.
5. The unit sets `FACTORY_STATE=/home/owner/.local/share/factory` and calls `/home/owner/work/factory/bin-factory`. If you move either, edit the unit.

Backups go to `STATE/backups`, the newest 7 are kept. Since Phase 8 (8.1) a backup also runs while tasks run, and it keeps `results` (without `ckpt`, `repro`, `tmp`) and `signatures`. On a low disk it leaves out the data store copy only (see HARDENING.md). That folder is on the same disk as the ledger, so it does not protect against a lost disk. A copy to another disk is your job.

Exit codes: 0 all steps ran, 1 a step failed (the digest's first section says which), 75 another oversee run holds the lock.

## Where the build differs from the plan

Plan: docs/factory/PHASE7-PLAN.md in studies. These are the deviations, with the reason.

- The "last oversee" line is in the Python dashboard (`factory dashboard`), not in the control plane page. It was simpler there.
- There is no venv. The unit calls the repo wrapper `bin-factory`, which ~/.local/bin/factory also points to.
- The busy event is named `oversee_busy`, like the other event kinds.
- Re-verify dates come from the newest `after` record if there is one, else from the report record. This is the same as by mode, because exploratory projects never reach stage 11. For an `after` record the first date is its `reverify_by`.
- After a "could not verify" retry, the next 180 days count from the retry, so the cycle moves by a day or two.
- A due project with no lab (adopted) gets no task. The digest lists it.
- The digest lists each project's newest result per URL. A refuted source stays listed until the next re-verify of that project.
- A point is stale by "a newer point with the same action" only if it has an action. Runner hold points have none.
- A resolution keeps its source and correction reason as JSON in the `note` column. The outcome `void` is stored as text.
- `digest.write` takes an optional state folder, so a test can run it on its own ledger.
- Small additions: a `forecast_resolved` event per resolution, and a digest point without a question shows its short text.
- Changes from the review (docs/review/factory-phase7/adjudication.md in studies):
  - A held re-verify blocks no lab task and no held task blocks it.
  - A re-verify must check every input source by exact URL.
  - A re-verify task that ended without a result moves the date by 180 days and is listed.
  - Each refuted source has its own point action.
  - The reversal check works per premise.
  - `resolve` refuses a Claude session and checks the whole question.
  - A question's deadline is its earliest valid one and late rows are not scored.
  - Digest files keep the time.
  - Backups are copied under a `.partial` name first.
  - The digest and the dashboard show the newest oversee run only.
