"""Daily oversight (Phase 7.1): `factory oversee`, started by the user timer factory-oversight.timer.

Steps in order: backup, audit, re-verify sweep, forecasts, digest. Each step writes one `oversee_step` event
(step, outcome ok, skipped or failed, reason). A failing step does not stop the later ones. The only
tasks this queues are the audit's meta-audits and the re-verify tasks. Nothing runs until the owner
starts a worker.
"""
import fcntl
import os
import shutil
import time
from pathlib import Path

from . import backup, db

KEEP_BACKUPS = 7
BUSY = 75


def _size(path):
    return sum(f.stat().st_size for f in Path(path).rglob("*") if f.is_file() and not f.is_symlink())


def backup_step(con):
    """Also while tasks run (8.1): the ledger is copied in steps and no lock is held between them. On a low disk the
    copy of the data store is left out, the ledger, results, signatures and repos are still kept."""
    out = db.STATE / "backups"
    out.mkdir(exist_ok=True)
    old = backup.backups(out)
    full = [p for p in old if backup.is_full(p)]   # measured against a backup with the store, never a smaller store-less one
    low = bool(full) and shutil.disk_usage(out).free < 2 * _size(full[-1])
    path = backup.backup(con, out, skip_store=low)
    gone = backup.prune(out, KEEP_BACKUPS)
    return "ok", f"{path.name}" + (", data store skipped (low disk)" if low else "") + (f", pruned {len(gone)}" if gone else "")


def audit_step(con):
    from . import audit
    findings, _ = audit.run(con)
    audit.trigger_meta(con, findings)   # deduplicated by findings hash, as `factory audit` does
    return "ok", f"{len(findings)} findings"


def sweep_step(con, pack, now):
    if not hasattr(pack, "reverify_sweep"):
        return "skipped", "the pack has no re-verify sweep"
    return "ok", f"{pack.reverify_sweep(con, now)} re-verify tasks queued"


def forecast_step(con):
    from . import forecast_rules, gates
    if gates.in_agent() or os.environ.get("CLAUDECODE"):   # as `resolve`: never from an agent run or a Claude session
        return "skipped", "forecasts are not resolved from an agent run or a Claude session"
    return "ok", f"{len(forecast_rules.resolve_all(con))} forecasts resolved from ledger records"


def digest_step(con, pack, now):
    from . import digest
    return "ok", str(digest.write(con, pack, now))


def oversee(pack):
    """Run the steps once under a lock. Returns the exit code: 0, 1 if a step failed, 75 if another run holds the lock."""
    if not db.DB_PATH.exists():
        raise SystemExit(f"no ledger at {db.DB_PATH}: oversee refuses and creates nothing (check FACTORY_STATE)")
    lock = open(db.STATE / "oversee.lock", "w")
    con = db.connect()
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        db.event(con, "oversee_busy", None, pid=os.getpid())
        print("busy: another oversee run holds the lock")
        return BUSY
    failed, run = False, time.time()   # the run id: every step event of this run carries it
    for name, fn in (("backup", lambda: backup_step(con)), ("audit", lambda: audit_step(con)),
                     ("reverify", lambda: sweep_step(con, pack, time.time())), ("forecasts", lambda: forecast_step(con)),
                     ("digest", lambda: digest_step(con, pack, time.time()))):
        try:
            outcome, reason = fn()
        except Exception as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            outcome, reason = "failed", f"{type(e).__name__}: {e}"[:300]
        failed = failed or outcome == "failed"
        db.event(con, "oversee_step", None, step=name, outcome=outcome, reason=reason, run=run)
        print(f"{name}: {outcome} ({reason})")
    lock.close()
    return 1 if failed else 0
