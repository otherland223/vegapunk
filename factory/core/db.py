"""Ledger: one SQLite file, written only by the runner and the owner CLI.

Every team uses the tables for projects, tasks, runs, records, edges, decisions,
events and owner verdicts. Some tables here serve only the research team:
datasets, dataset_names, data_access, numbers and holdout_locks. A team cannot
add tables of its own. What it has to say goes into `records`, as JSON.
"""
import fcntl
import json
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

DEFAULT_STATE = Path.home() / ".local/share/factory"
STATE = Path(os.environ.get("FACTORY_STATE", DEFAULT_STATE))
DB_PATH = STATE / "ledger.sqlite"


def in_test_process(main=None):
    """A test runner or a file in a tests folder is the program. An imported unittest alone does not count."""
    main = main or sys.modules.get("__main__")
    name = getattr(getattr(main, "__spec__", None), "name", None) or ""
    file = getattr(main, "__file__", None) or ""
    return name.split(".")[0] in ("unittest", "pytest", "tests") or bool(file) and (
        Path(file).name in ("pytest", "py.test") or Path(file).resolve().parent.name == "tests")


def below_test_process():
    """A program that started this one, at any distance, is a test runner or a test file. For children that were given an
    environment without the mark; a parent that has ended is not seen."""
    pid = os.getppid()
    for _ in range(64):
        try:
            argv = [os.fsdecode(a) for a in Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")]
            if "python" in os.path.basename(argv[0]) or os.path.basename(argv[0]) in ("pytest", "py.test"):
                k = 1
                while argv[k].startswith("-") and argv[k] not in ("-m", "-c"):   # the interpreter's own options
                    k += 2 if argv[k] in ("-W", "-X", "--check-hash-based-pycs") else 1
                name = argv[k + 1] if argv[k] == "-m" else argv[k]
                if argv[k] == "-m" and name.split(".")[0] in ("unittest", "pytest", "tests") or os.path.basename(name) in ("pytest", "py.test") or (
                        name.endswith(".py") and Path(os.readlink(f"/proc/{pid}/cwd"), name).resolve().parent.name == "tests"):
                    return True
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            return False
        if pid < 2:
            return False
    return False


TEST_MARK = "FACTORY_TEST_PROCESS"   # inherited by every child of a test process: it is held to the same rules, whatever program it is
TEST_STATE = "TEST_STATE"            # a file with this name marks a folder as the state of tests
FAKE_CLAUDE = b"factory-fake-claude"  # a fake `claude` holds this text in its first 4 kB
LIVE_TEST = "FACTORY_LIVE_TEST"      # set to 1 by hand: this test may start the real `claude`, which can cost money


def is_test(main=None):
    return bool(os.environ.get(TEST_MARK)) or in_test_process(main) or below_test_process()


def refuse_real_state(state, main=None):
    """The one gate in front of every state folder. A test opens only a folder marked as a test folder, itself or one above it.
    A new or empty folder gets the mark here; one that holds anything else is somebody's factory. The default folders never count.
    The incident behind it: a test module without its own FACTORY_STATE imported the factory first, so all later modules wrote
    into the real ledger and used the real `claude` that is kept there.
    @relation(SF-CORE-011, scope=function)
    """
    if not is_test(main):
        return
    s = Path(state).resolve()
    if s in {(DEFAULT_STATE.parent / n).resolve() for n in ("factory", "factory-sw")}:
        raise RuntimeError(f"a test process must not use the real state {state}: set FACTORY_STATE to a temporary folder before the first factory import")
    if any((d / TEST_STATE).is_file() for d in (s, *s.parents)):
        return
    if s.exists() and (not s.is_dir() or any(s.iterdir())):
        raise RuntimeError(f"a test process must not use the state {state}: it is not empty and has no {TEST_STATE} file, so it may be a real factory. "
                           "Set FACTORY_STATE to a new folder before the first factory import")
    s.mkdir(parents=True, exist_ok=True)
    (s / TEST_STATE).write_text("The state of tests. Never put a real factory here.\n")


def refuse_real_claude(binary, path=None):
    """A test starts only a fake `claude`, unless FACTORY_LIVE_TEST=1. `binary` is looked up on `path` like Popen does.
    @relation(SF-CORE-011, scope=function)
    """
    if not is_test() or os.environ.get(LIVE_TEST) == "1":
        return
    found = shutil.which(binary, path=path)
    if not found:
        return   # nothing can start
    with open(found, "rb") as f:
        if FAKE_CLAUDE in f.read(4096):
            return
    raise RuntimeError(f"a test process must not start the real claude {found}: put tests/fake_claude first on PATH. "
                       f"A test that needs a real model runs only with {LIVE_TEST}=1")


def _watch_starts(event, args):
    """Sees every program this test process starts, from the core, a pack or the test itself."""
    if event != "subprocess.Popen":
        return
    exe, argv, _cwd, env = args
    name = os.fsdecode(exe or (argv if isinstance(argv, (str, bytes, os.PathLike)) else argv[0]))
    if name == os.environ.get("FACTORY_CLAUDE_BIN") or "claude" in (os.path.basename(name), os.path.basename(os.path.realpath(name))) \
            or Path(os.path.realpath(name)).parts[-3:-1] == ("claude", "versions"):
        path = (env if env is not None else os.environ).get("PATH")
        refuse_real_claude(name, path)


refuse_real_state(STATE)
if is_test():
    os.environ[TEST_MARK] = "1"
    sys.addaudithook(_watch_starts)

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS projects(
  id TEXT PRIMARY KEY, pack TEXT NOT NULL, lab TEXT, title TEXT NOT NULL,
  stage TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
  mode TEXT NOT NULL DEFAULT 'exploratory', repo TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
  type TEXT NOT NULL, stage TEXT NOT NULL, input TEXT NOT NULL DEFAULT '{}',
  status TEXT NOT NULL DEFAULT 'queued', check_retries INTEGER NOT NULL DEFAULT 0,
  budget_retries INTEGER NOT NULL DEFAULT 0, lease_pid INTEGER, lease_pgid INTEGER,
  lease_deadline REAL, created REAL NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id), role TEXT NOT NULL,
  started REAL NOT NULL, ended REAL, outcome TEXT, failure_class TEXT,
  model TEXT, cost_usd REAL, tokens TEXT, turns INTEGER, session_id TEXT,
  subagent_max_depth INTEGER, denials TEXT, canary_ok INTEGER, branch TEXT,
  merged INTEGER DEFAULT 0, structured TEXT, reason TEXT, est_cost_usd REAL);
CREATE TABLE IF NOT EXISTS records(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, kind TEXT NOT NULL, stage TEXT,
  body TEXT NOT NULL, run TEXT REFERENCES runs(id), created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS edges(
  src INTEGER NOT NULL, dst INTEGER NOT NULL, kind TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions(
  id INTEGER PRIMARY KEY, project TEXT, verbatim TEXT NOT NULL, scope TEXT,
  affects TEXT, still_holds INTEGER DEFAULT 1, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS forecasts(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, run TEXT REFERENCES runs(id),
  statement TEXT NOT NULL, probability REAL NOT NULL CHECK(probability>=0 AND probability<=1),
  resolution_rule TEXT NOT NULL, resolver TEXT NOT NULL, deadline TEXT NOT NULL,
  created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS forecast_resolutions(
  forecast INTEGER NOT NULL REFERENCES forecasts(id), outcome INTEGER NOT NULL,
  resolver TEXT NOT NULL, note TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS owner_verdicts(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, stage TEXT NOT NULL, item TEXT NOT NULL,
  verdict TEXT NOT NULL, reviewed INTEGER NOT NULL, note TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY, project TEXT, kind TEXT NOT NULL, body TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS frozen(
  project TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL, reason TEXT, writer TEXT, created REAL NOT NULL,
  PRIMARY KEY(project, path));
CREATE TRIGGER IF NOT EXISTS forecasts_no_update BEFORE UPDATE ON forecasts
  BEGIN SELECT RAISE(ABORT, 'forecasts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS forecasts_no_delete BEFORE DELETE ON forecasts
  BEGIN SELECT RAISE(ABORT, 'forecasts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS verdicts_no_update BEFORE UPDATE ON owner_verdicts
  BEGIN SELECT RAISE(ABORT, 'owner verdicts are append-only'); END;
CREATE TRIGGER IF NOT EXISTS verdicts_no_delete BEFORE DELETE ON owner_verdicts
  BEGIN SELECT RAISE(ABORT, 'owner verdicts are append-only'); END;
"""


def connect(path=None, readonly=False):
    """A ledger connection. readonly=True opens the file with mode=ro and runs no schema statement,
    for readers such as `factory view` and the control plane.
    @relation(SF-CORE-008, scope=function)
    """
    p = Path(path or DB_PATH)
    refuse_real_state(p.parent)
    if readonly:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=30, isolation_level=None)
        con.row_factory = sqlite3.Row
        return con
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p.parent / "schema.lock", "w") as lock:   # several first starts at once: one makes the tables
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _open(p)


def _open(p):
    con = sqlite3.connect(p, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(runs)")}
    for col in ("base_sha", "commit_sha", "code_sha", "prompt_sha", "context_records", "files_changed", "tooling", "tool_calls"):
        if col not in have:
            con.execute(f"ALTER TABLE runs ADD COLUMN {col} TEXT")
    for table, cols in (("tasks", (("child_pid", "INTEGER"), ("child_pgid", "INTEGER"), ("infra_retries", "INTEGER"),
                                   ("depends_on", "TEXT"), ("lease_token", "TEXT"), ("created_by", "TEXT"))),
                        ("runs", (("pending_sha", "TEXT"), ("result_sha", "TEXT"), ("partial_tokens", "TEXT"), ("input_sha", "TEXT"))),
                        ("projects", (("kind", "TEXT"), ("card", "TEXT"), ("retracted", "INTEGER"))),
                        ("records", (("writer", "TEXT"),)),
                        ("decisions", (("writer", "TEXT"), ("task", "INTEGER"), ("record", "INTEGER"),
                                       ("run", "TEXT"), ("source", "TEXT"), ("request", "TEXT"))),
                        # the signed statement behind an owner verdict
                        ("owner_verdicts", (("statement", "TEXT"), ("signature", "TEXT"), ("signer", "TEXT"), ("statement_sha", "TEXT"),
                                            ("test_key", "INTEGER"), ("trust_root", "TEXT"), ("key_type", "TEXT")))):
        have = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        for col, typ in cols:
            if col not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    con.executescript(INTEGRITY)
    numbers_value_nullable(con)
    have = {r[1] for r in con.execute("PRAGMA table_info(data_access)")}
    for col in ("script_sha", "task_type"):   # which script and task a confirm mount was for
        if col not in have:
            con.execute(f"ALTER TABLE data_access ADD COLUMN {col} TEXT")
    con.executescript(CONFIRM)
    if not con.execute("SELECT 1 FROM meta WHERE key='ledger_id'").fetchone():   # written once per ledger (a read when it exists)
        import secrets
        con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('ledger_id', ?)", (secrets.token_hex(16),))
    if not con.execute("SELECT 1 FROM meta WHERE key='paused_outcome_since'").fetchone():   # written once: older pauses are stored as failed
        con.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('paused_outcome_since', ?)", (repr(time.time()),))
    if "split_final_at" not in {r[1] for r in con.execute("PRAGMA table_info(datasets)")}:   # older ledgers
        con.execute("ALTER TABLE datasets ADD COLUMN split_final_at REAL")
    return con



NUMBER_COLS = "id, project, run, name, value, tolerance, script_sha, env_sha, inputs, created"


def numbers_value_nullable(con):
    """Ledgers from before the not estimable status: numbers.value was NOT NULL. SQLite cannot drop NOT NULL with ALTER,
    so the table is copied row by row (same ids, same values) into one with a nullable value, in one transaction, and
    the append-only triggers are made again. A NULL value is a planned number that the data cannot estimate."""
    def notnull():
        return any(r[1] == "value" and r[3] for r in con.execute("PRAGMA table_info(numbers)"))
    if not notnull():
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        if notnull():   # another process may have done it while this one waited for the lock
            con.execute("CREATE TABLE numbers_nullable(id INTEGER PRIMARY KEY, project TEXT NOT NULL, run TEXT NOT NULL, "
                        "name TEXT NOT NULL, value REAL, tolerance REAL, script_sha TEXT, env_sha TEXT, inputs TEXT, created REAL NOT NULL)")
            n = con.execute("SELECT COUNT(*) FROM numbers").fetchone()[0]
            con.execute(f"INSERT INTO numbers_nullable({NUMBER_COLS}) SELECT {NUMBER_COLS} FROM numbers")
            copied = con.execute("SELECT COUNT(*) FROM numbers_nullable").fetchone()[0]
            if copied != n:
                raise sqlite3.DatabaseError(f"numbers migration: copied {copied} of {n} rows, nothing changed")
            con.execute("DROP TABLE numbers")   # drops its triggers too: no row is updated or deleted
            con.execute("ALTER TABLE numbers_nullable RENAME TO numbers")
            con.execute("CREATE TRIGGER numbers_no_update BEFORE UPDATE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END")
            con.execute("CREATE TRIGGER numbers_no_delete BEFORE DELETE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END")
            event(con, "migration", None, name="numbers_value_nullable", rows=n)   # the ledger shows when it happened
        con.execute("COMMIT")
    except BaseException:
        if con.in_transaction:   # else the ROLLBACK error would hide the first one
            con.execute("ROLLBACK")
        raise


INTEGRITY = """
CREATE UNIQUE INDEX IF NOT EXISTS one_decision_per_request ON decisions(request) WHERE request IS NOT NULL;
CREATE TABLE IF NOT EXISTS remarks(
  id INTEGER PRIMARY KEY, page TEXT NOT NULL, anchor TEXT, quote TEXT, body TEXT NOT NULL, writer TEXT NOT NULL,
  request TEXT UNIQUE, status TEXT NOT NULL DEFAULT 'open', reply TEXT, created REAL NOT NULL, resolved REAL);
CREATE TRIGGER IF NOT EXISTS remarks_resolve_only BEFORE UPDATE ON remarks
  WHEN NEW.page IS NOT OLD.page OR NEW.anchor IS NOT OLD.anchor OR NEW.quote IS NOT OLD.quote OR NEW.body IS NOT OLD.body
    OR NEW.writer IS NOT OLD.writer OR NEW.request IS NOT OLD.request OR NEW.created IS NOT OLD.created OR NEW.id IS NOT OLD.id
  BEGIN SELECT RAISE(ABORT, 'a remark may change only its status, reply and resolve time'); END;
CREATE TRIGGER IF NOT EXISTS remarks_no_delete BEFORE DELETE ON remarks
  BEGIN SELECT RAISE(ABORT, 'remarks are append-only'); END;
CREATE TABLE IF NOT EXISTS datasets(
  key TEXT PRIMARY KEY, host TEXT, record TEXT, version TEXT, licence TEXT, release_date TEXT,
  fetched TEXT, path TEXT, files TEXT, split_public TEXT, split_private TEXT, unit_column TEXT,
  project TEXT, run TEXT, created REAL, split_final_at REAL);
CREATE TABLE IF NOT EXISTS numbers(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, run TEXT NOT NULL, name TEXT NOT NULL, value REAL, tolerance REAL,
  script_sha TEXT, env_sha TEXT, inputs TEXT, created REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS numbers_no_update BEFORE UPDATE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
CREATE TRIGGER IF NOT EXISTS numbers_no_delete BEFORE DELETE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
CREATE TABLE IF NOT EXISTS dataset_names(slug TEXT, key TEXT, project TEXT, run TEXT, created REAL, PRIMARY KEY (project, slug));
CREATE TABLE IF NOT EXISTS data_access(
  id INTEGER PRIMARY KEY, dataset TEXT, project TEXT, run TEXT, kind TEXT, part TEXT, path TEXT, created REAL);
CREATE TRIGGER IF NOT EXISTS data_access_append_only BEFORE UPDATE ON data_access
  BEGIN SELECT RAISE(ABORT, 'the data access log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS data_access_no_delete BEFORE DELETE ON data_access
  BEGIN SELECT RAISE(ABORT, 'the data access log is append-only'); END;
DROP INDEX IF EXISTS one_verdict_per_run;
CREATE UNIQUE INDEX IF NOT EXISTS one_runner_verdict_per_run ON records(run) WHERE kind='verdict' AND writer='runner';
DROP TRIGGER IF EXISTS records_no_update;
-- what the control page asks for each project: without these it reads every record again
CREATE INDEX IF NOT EXISTS records_of ON records(project, kind);
CREATE INDEX IF NOT EXISTS events_of ON events(project, kind);
CREATE INDEX IF NOT EXISTS runs_of ON runs(task);
CREATE INDEX IF NOT EXISTS tasks_of ON tasks(project, type);
CREATE INDEX IF NOT EXISTS decisions_of ON decisions(project);
DROP TRIGGER IF EXISTS records_body_only;
CREATE TRIGGER IF NOT EXISTS records_state_only BEFORE UPDATE ON records
  WHEN OLD.kind NOT IN ('interaction_point', 'interview') OR NEW.kind IS NOT OLD.kind OR NEW.writer IS NOT OLD.writer OR NEW.run IS NOT OLD.run
    OR NEW.stage IS NOT OLD.stage OR NEW.project IS NOT OLD.project OR NEW.created IS NOT OLD.created OR NEW.id IS NOT OLD.id
  BEGIN SELECT RAISE(ABORT, 'records are append-only (an interaction point and an interview may change only their body)'); END;
CREATE TRIGGER IF NOT EXISTS records_no_delete BEFORE DELETE ON records
  BEGIN SELECT RAISE(ABORT, 'records are append-only'); END;
CREATE TRIGGER IF NOT EXISTS runs_finished_frozen BEFORE UPDATE ON runs WHEN OLD.ended IS NOT NULL
  BEGIN SELECT RAISE(ABORT, 'a finished run cannot change'); END;
CREATE TRIGGER IF NOT EXISTS runs_no_delete BEFORE DELETE ON runs
  BEGIN SELECT RAISE(ABORT, 'runs are append-only'); END;
CREATE TRIGGER IF NOT EXISTS resolutions_no_update BEFORE UPDATE ON forecast_resolutions
  BEGIN SELECT RAISE(ABORT, 'forecast resolutions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS resolutions_no_delete BEFORE DELETE ON forecast_resolutions
  BEGIN SELECT RAISE(ABORT, 'forecast resolutions are append-only'); END;
"""


# Confirmatory integrity: ledger identity, freeze history, holdout locks, signed owner verdicts.
CONFIRM = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS meta_no_update BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT, 'ledger meta is written once'); END;
CREATE TRIGGER IF NOT EXISTS meta_no_delete BEFORE DELETE ON meta BEGIN SELECT RAISE(ABORT, 'ledger meta is written once'); END;
CREATE TABLE IF NOT EXISTS freezes(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, path TEXT NOT NULL, sha256 TEXT NOT NULL, "commit" TEXT, version INTEGER NOT NULL,
  statement_id INTEGER, reason TEXT, writer TEXT, decision INTEGER, created REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS freezes_no_update BEFORE UPDATE ON freezes BEGIN SELECT RAISE(ABORT, 'freezes are append-only'); END;
CREATE TRIGGER IF NOT EXISTS freezes_no_delete BEFORE DELETE ON freezes BEGIN SELECT RAISE(ABORT, 'freezes are append-only'); END;
CREATE TABLE IF NOT EXISTS holdout_locks(seed_key TEXT PRIMARY KEY, project TEXT NOT NULL, statement_id INTEGER, created REAL NOT NULL);
CREATE TRIGGER IF NOT EXISTS holdout_locks_no_update BEFORE UPDATE ON holdout_locks BEGIN SELECT RAISE(ABORT, 'a holdout lock is never moved'); END;
CREATE TRIGGER IF NOT EXISTS holdout_locks_no_delete BEFORE DELETE ON holdout_locks BEGIN SELECT RAISE(ABORT, 'a holdout lock is never released'); END;
CREATE UNIQUE INDEX IF NOT EXISTS one_row_per_signature ON owner_verdicts(signature) WHERE signature IS NOT NULL;
"""


def paused_sql(a="u"):
    """SQL condition on a runs row (alias `a`): a script that stopped at its time limit on purpose and went on later. A run
    started since the ledger knows the outcome 'paused' (meta paused_outcome_since) counts by its stored outcome only. Older
    pauses are stored as failed and are known by their pause event or, before there was one, by the script's own words."""
    return (f"COALESCE({a}.outcome='paused' OR {a}.outcome='failed' "
            f"AND {a}.started < COALESCE((SELECT CAST(value AS REAL) FROM meta WHERE key='paused_outcome_since'), 9e99) "
            f"AND ({a}.reason LIKE '%time budget%' AND {a}.reason NOT LIKE '%SCRIPT STOP%' "
            f"OR {a}.id IN (SELECT json_extract(body, '$.run') FROM events WHERE kind='script_pause')), 0)")


def outcome_sql(a="u"):
    """SQL value: the outcome of a runs row as readers count it, with the older pauses as 'paused'."""
    return f"CASE WHEN {paused_sql(a)} THEN 'paused' ELSE {a}.outcome END"


def event(con, kind, project=None, **body):
    con.execute("INSERT INTO events(project, kind, body, created) VALUES(?,?,?,?)",
                (project, kind, json.dumps(body), time.time()))


def j(row, key):
    v = row[key]
    return json.loads(v) if v else None


def seg_match(rel, pat):
    """Glob match by path segment: '*' and '?' never cross '/', '**' does."""
    import re
    rx, i = "", 0
    while i < len(pat):
        if pat.startswith("**", i):
            rx += ".*"
            i += 2
        elif pat[i] == "*":
            rx += "[^/]*"
            i += 1
        elif pat[i] == "?":
            rx += "[^/]"
            i += 1
        else:
            rx += re.escape(pat[i])
            i += 1
    return re.fullmatch(rx, rel) is not None
