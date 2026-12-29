# Daily oversight: setup (owner)

`factory oversee` runs backup, audit, re-verify sweep, forecasts and digest once. The forecasts step resolves the forecasts that a critic verdict in the ledger answers without judgement (`factory forecasts` shows them first). The user timer runs it daily. You install the timer yourself:

1. The unit runs whatever is checked out in your clone. Install the units from the folder of the repo: `cp systemd/factory-oversight.service systemd/factory-oversight.timer ~/.config/systemd/user/` and then `systemctl --user daemon-reload`.
2. Enable the timer: `systemctl --user enable --now factory-oversight.timer`. Check it with `systemctl --user list-timers`.
3. Let the timer run while you are logged out: `loginctl enable-linger $USER`.
4. Smoke run once: `systemctl --user start factory-oversight.service`, then read the events: `sqlite3 -readonly ~/.local/share/factory/ledger.sqlite "SELECT datetime(created, 'unixepoch', 'localtime'), body FROM events WHERE kind='oversee_step' ORDER BY id DESC LIMIT 5"`. There is one event per step, and `STATE/digest.md` is new. `journalctl --user -u factory-oversight.service -n 20` shows the same lines.
5. The unit sets `FACTORY_STATE=%h/.local/share/factory` and calls `~/.local/bin/factory` (the link from the install step). If you move either, edit the unit.

Backups go to `STATE/backups`, the newest 7 are kept. A backup also runs while tasks run, and it keeps `results` (without `ckpt`, `repro`, `tmp`) and `signatures`. On a low disk it leaves out the data store copy only (see [Safety of long runs](HARDENING.md#backup-and-restore)). That folder is on the same disk as the ledger, so it does not protect against a lost disk. A copy to another disk is your job.

Exit codes: 0 all steps ran, 1 a step failed (the digest's first section says which), 75 another oversee run holds the lock.

## How the steps work

**Runs**

- `factory dashboard` shows the line "last oversee". The digest and the dashboard show the newest run only.
- When another run holds the lock, a run writes an `oversee_busy` event.
- Backups are copied under a `.partial` name first.

**Checking sources again**

- The date of the next check comes from the newest `after` record if there is one, else from the report record. Exploratory projects never reach stage 11, so they have only the report record. For an `after` record the first date is its `reverify_by`.
- A check covers every input source by exact URL.
- When a source could not be verified, it is tried once more. The next 180 days count from that retry. A check that ended without a result also moves the date by 180 days, and the digest lists it.
- A held check blocks no lab task, and no held task blocks a check.
- A due project with no lab (adopted) gets no task. The digest lists it.
- The digest lists each project's newest result per URL. A refuted source stays listed until the next check of that project. Each refuted source has its own point.
- The reversal check of a new line synthesis works per premise.

**Forecasts**

- `resolve` refuses a Claude session and checks the whole question.
- A question's deadline is its earliest valid one. Forecasts written after it are not scored.
- A resolution keeps its source and correction reason as JSON in the `note` column. The outcome `void` is stored as text. Each resolution writes a `forecast_resolved` event.

**Digest**

- A point is stale because of a newer point with the same action only if it has an action. Hold points of the runner have none.
- A point without a question shows its short text.
- The digest files keep the time in their name.
