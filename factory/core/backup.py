"""State backup and restore: the ledger through SQLite's online backup, plus the run store, the project repos, the
result store, the signature files, the packages between teams, the talks with experts and the list of rented machines (it says which approvals are used). Worktrees, checkpoint, reproduce and temporary folders are not kept."""
import fnmatch
import json
import shutil
import sqlite3
import time
from pathlib import Path

from . import db

ALSO = "experts.json"   # the list of the people whom a team may invite, written by hand
KEEP = ("runs", "projects", "control", "data", "results", "signatures", "remote", "packages", "interviews")
SKIP = {"results": ("ckpt", "repro", "tmp"), "remote": ("fake",)}   # sandbox state and scratch, never part of a result
STORE = "data/store"   # the data store: the copy that a backup on a low disk leaves out
PAGES = -1             # the whole ledger in one step: in WAL mode that holds a read snapshot only and blocks no writer,
                       # while a copy in steps restarts on every write of another connection
TRANSIENT = ("tmp_obj_*",)   # temporary git object files of a running task: never part of a backup


def _ignore(top, skip):
    """A copytree ignore that drops the named entries of the top folder, temporary git files, git lock files inside a
    .git folder only (a uv.lock or a deposit's .lock file is data), and .git/worktrees (run worktrees come and go)."""
    top = str(top)

    def ign(d, names):
        in_git = "/.git" in d.replace("\\", "/") or d.endswith(".git")
        return [n for n in names if (d == top and n in skip) or any(fnmatch.fnmatch(n, p) for p in TRANSIENT)
                or (in_git and (n.endswith(".lock") or (n == "worktrees" and d.endswith(".git"))))]
    return ign


def _vanished_only(err):
    """True when every error of a copytree is a file or folder that went away during the copy."""
    return all("No such file or directory" in str(e[-1]) for e in (err.args[0] if err.args and isinstance(err.args[0], list) else [err.args]))


def _copy(src, dst):
    """copy2 that skips a file which vanished after copytree listed it (a running task deletes its temporary files)."""
    try:
        return shutil.copy2(src, dst)
    except FileNotFoundError:
        return dst


def is_full(path):
    """True if a backup holds the data store (an old backup has no backup.json and holds everything)."""
    try:
        return not json.loads((Path(path) / "backup.json").read_text()).get("skipped")
    except (OSError, ValueError):
        return True


def backup(con, out, skip_store=False):
    """Copy the state into a new folder under out. The ledger goes first, through the online backup API in one step
    (a read snapshot, so running tasks keep writing). Files are copied after it: result
    folders and commits are only added, so the copy holds every one the ledger copy names. skip_store leaves the data
    store out (a low disk), and backup.json names what was left out, so a restore keeps the live data store."""
    final = Path(out) / time.strftime("factory-%Y%m%d-%H%M%S")
    if final.exists():
        raise FileExistsError(final)
    out = final.with_name(final.name + ".partial")   # renamed as the last step: a killed copy never looks complete
    out.mkdir(parents=True)
    try:
        dst = sqlite3.connect(out / "ledger.sqlite")
        con.backup(dst, pages=PAGES, sleep=0.01)
        dst.close()
        for d in KEEP:
            if (db.STATE / d).exists():
                skip = SKIP.get(d, ()) + (("store",) if d == "data" and skip_store else ())
                try:
                    shutil.copytree(db.STATE / d, out / d, symlinks=True, ignore=_ignore(db.STATE / d, skip), copy_function=_copy)
                except shutil.Error as e:
                    if not _vanished_only(e):
                        raise   # a real copy error; a folder that vanished during the copy (a finished run) is not one
        if (db.STATE / ALSO).exists():
            shutil.copy2(db.STATE / ALSO, out / ALSO)   # keeps its rights: only the owner reads it
        (out / "backup.json").write_text(json.dumps({"skipped": [STORE] if skip_store else [], "created": time.time()}))
    except BaseException:
        shutil.rmtree(out, onexc=_writable_then_retry)   # a failed backup leaves no partial copy that looks like one
        raise
    out.rename(final)
    db.event(con, "backup", None, path=str(final), skipped=[STORE] if skip_store else [])
    return final


def backups(out):
    """The backups in a directory, oldest first (the names carry the time)."""
    out = Path(out)
    return sorted(p for p in out.glob("factory-*") if p.is_dir() and not p.name.endswith(".partial")) if out.is_dir() else []


def prune(out, keep=7):
    """Keep the newest `keep` backups, and always the newest one that holds the data store (low-disk backups leave it
    out). The data store copy is read-only, so removal makes it writable first.
    A .partial folder older than a day is a backup that died mid-copy: it goes too."""
    gone = []
    import time as _t
    for p in Path(out).glob("factory-*.partial") if Path(out).is_dir() else []:
        if p.stat().st_mtime < _t.time() - 86400:
            shutil.rmtree(p, onexc=_writable_then_retry)
            gone.append(p.name)
    full = [p for p in backups(out) if is_full(p)]
    for p in backups(out)[:-keep] if keep else backups(out):
        if full and p == full[-1]:
            continue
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
    """Runs on the confirmation part recorded in a ledger (none in an old ledger that has no such table)."""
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
    db.refuse_real_state(state)
    if src.name.endswith(".partial"):
        raise SystemExit(f"{src} is a partial backup (its copy did not finish): not restored")
    if state == db.STATE and not (state / "STOP").exists():
        raise SystemExit("restore needs the STOP file: run `factory stop` and end the workers first")
    if not (src / "ledger.sqlite").exists():
        raise SystemExit(f"{src} is not a factory backup")
    try:
        skipped = json.loads((src / "backup.json").read_text()).get("skipped", [])
    except (OSError, ValueError):
        skipped = []   # an old backup without backup.json holds everything
    if STORE in skipped and not (state / STORE).is_dir():
        raise SystemExit(f"{src} has no data store (a low-disk backup) and {state / STORE} does not exist: restore a full backup")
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
    led = sqlite3.connect(state / "ledger.sqlite", isolation_level=None)
    try:   # a backup taken while tasks ran: their process ids belong to other processes now, the reaper must signal none
        cols = [c for c in ("lease_pid", "lease_pgid", "child_pid", "child_pgid")
                if c in {r[1] for r in led.execute("PRAGMA table_info(tasks)")}]   # an old ledger may lack the child columns
        if cols:
            led.execute(f"UPDATE tasks SET {', '.join(c + '=NULL' for c in cols)} WHERE status='running'")
    finally:
        led.close()
    if (src / ALSO).exists() and not (state / ALSO).exists():   # a list that is there is newer: somebody may have been taken off it
        shutil.copy2(src / ALSO, state / ALSO)
    for d in KEEP:
        if not (src / d).exists():
            continue   # not in the backup (an old one has no results or signatures): the live folder stays
        if d == "remote":   # which approvals were used: what is here now stays, so a restore never lets one pay for a second machine
            shutil.copytree(src / d, state / d, dirs_exist_ok=True, copy_function=lambda a, b: b if Path(b).exists() else shutil.copy2(a, b))
            continue
        keep = "store" if d == "data" and STORE in skipped else None   # not in the backup: the live data store stays
        if (state / d).exists():
            for p in (state / d).iterdir() if keep else [state / d]:
                if p.name != keep:
                    if p.is_dir() and not p.is_symlink():
                        shutil.rmtree(p, onexc=_writable_then_retry)   # the data store is read-only by design
                    else:
                        p.unlink()
        shutil.copytree(src / d, state / d, symlinks=True, dirs_exist_ok=bool(keep))
    return state
