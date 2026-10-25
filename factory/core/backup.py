"""State backup and restore: the ledger through SQLite's online backup, plus the
run store and the project repos. Worktrees are not kept (they are temporary)."""
import shutil
import sqlite3
import time
from pathlib import Path

from . import db

KEEP = ("runs", "projects", "control", "data")


def backup(con, out):
    out = Path(out) / time.strftime("factory-%Y%m%d-%H%M%S")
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
    finally:
        lock.execute("COMMIT")
        lock.close()
    db.event(con, "backup", None, path=str(out))
    return out


def _writable_then_retry(func, path, exc):
    import os
    os.chmod(os.path.dirname(path), 0o755)
    if os.path.isdir(path):
        os.chmod(path, 0o755)
    func(path)


def restore(src, state=None):
    """Replace the state with a backup. Needs the STOP file and no running task. End idle workers
    first: their open connections would keep writing to the old ledger."""
    src, state = Path(src), Path(state or db.STATE)
    if state == db.STATE and not (state / "STOP").exists():
        raise SystemExit("restore needs the STOP file: run `factory stop` and end the workers first")
    if not (src / "ledger.sqlite").exists():
        raise SystemExit(f"{src} is not a factory backup")
    con = sqlite3.connect(state / "ledger.sqlite") if (state / "ledger.sqlite").exists() else None
    if con and con.execute("SELECT COUNT(*) FROM tasks WHERE status='running'").fetchone()[0]:
        raise SystemExit("tasks are running: stop the workers first")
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
