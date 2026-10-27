"""State backup and restore: the ledger through SQLite's online backup, plus the
run store and the project repos. Worktrees are not kept (they are temporary)."""
import shutil
import sqlite3
import time
from pathlib import Path

from . import db

KEEP = ("runs", "projects", "control", "data")


def backup(con, out):
    final = Path(out) / time.strftime("factory-%Y%m%d-%H%M%S")
    if final.exists():
        raise FileExistsError(final)
    out = final.with_name(final.name + ".partial")   # renamed as the last step: a killed copy never looks complete
    out.mkdir(parents=True)
    lock = sqlite3.connect(db.DB_PATH if con is None else con.execute("PRAGMA database_list").fetchone()[2],
                           timeout=60, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")   # a second connection holds the write lock: no merge or ledger write meanwhile
    try:
        dst = sqlite3.connect(out / "ledger.sqlite")
        con.backup(dst)
        dst.close()
        for d in KEEP:
            if (db.STATE / d).exists():
                shutil.copytree(db.STATE / d, out / d, symlinks=True)
    except BaseException:
        shutil.rmtree(out, onexc=_writable_then_retry)   # a failed backup leaves no partial copy that looks like one
        raise
    finally:
        lock.execute("COMMIT")
        lock.close()
    out.rename(final)
    db.event(con, "backup", None, path=str(final))
    return final


def backups(out):
    """The backups in a directory, oldest first (the names carry the time)."""
    out = Path(out)
    return sorted(p for p in out.glob("factory-*") if p.is_dir() and not p.name.endswith(".partial")) if out.is_dir() else []


def prune(out, keep=7):
    """Keep the newest `keep` backups. The data store copy is read-only, so removal makes it writable first.
    A .partial folder older than a day is a backup that died mid-copy: it goes too."""
    gone = []
    import time as _t
    for p in Path(out).glob("factory-*.partial") if Path(out).is_dir() else []:
        if p.stat().st_mtime < _t.time() - 86400:
            shutil.rmtree(p, onexc=_writable_then_retry)
            gone.append(p.name)
    for p in backups(out)[:-keep] if keep else backups(out):
        shutil.rmtree(p, onexc=_writable_then_retry)
        gone.append(p.name)
    return gone


def _writable_then_retry(func, path, exc):
    import os
    os.chmod(os.path.dirname(path), 0o755)
    if os.path.isdir(path):
        os.chmod(path, 0o755)
    func(path)


def confirm_mounts(con):
    """Runs on the confirmation part recorded in a ledger (none in a ledger from before Phase 6)."""
    try:
        return {r[0] for r in con.execute("SELECT run FROM data_access WHERE part='confirm' AND kind='mount'")}
    except sqlite3.OperationalError:
        return set()


def restore(src, state=None, past_confirm_mount=False):
    """Replace the state with a backup. Needs the STOP file and no running task. End idle workers
    first: their open connections would keep writing to the old ledger. A restore that would forget a
    run on the confirmation part (its primary mark and mount log) is refused unless the owner passes
    past_confirm_mount: a guard against mistakes, not a security claim."""
    src, state = Path(src), Path(state or db.STATE)
    if src.name.endswith(".partial"):
        raise SystemExit(f"{src} is a partial backup (its copy did not finish): not restored")
    if state == db.STATE and not (state / "STOP").exists():
        raise SystemExit("restore needs the STOP file: run `factory stop` and end the workers first")
    if not (src / "ledger.sqlite").exists():
        raise SystemExit(f"{src} is not a factory backup")
    con = sqlite3.connect(state / "ledger.sqlite") if (state / "ledger.sqlite").exists() else None
    if con and con.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]:
        raise SystemExit("tasks are running: stop the workers first")
    if con and not past_confirm_mount:
        old = sqlite3.connect(f"file:{src / 'ledger.sqlite'}?mode=ro", uri=True)
        lost = confirm_mounts(con) - confirm_mounts(old)
        old.close()
        if lost:
            con.close()
            raise SystemExit(f"restore refused: the current ledger has runs on the confirmation part the backup lacks {sorted(lost)[:5]} "
                             "(pass --past-confirm-mount from your own terminal if you mean it)")
    if con:
        con.close()
    state.mkdir(parents=True, exist_ok=True)
    for f in ("ledger.sqlite", "ledger.sqlite-wal", "ledger.sqlite-shm"):
        (state / f).unlink(missing_ok=True)
    shutil.copy2(src / "ledger.sqlite", state / "ledger.sqlite")
    for d in KEEP:
        if (state / d).exists():
            shutil.rmtree(state / d, onexc=_writable_then_retry)   # the data store is read-only by design
        if (src / d).exists():
            shutil.copytree(src / d, state / d, symlinks=True)
    return state
