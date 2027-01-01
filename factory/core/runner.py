"""The runner: the only process that takes leases and writes the ledger and git.

One task -> one run -> one deliverable. The agent works in its own worktree
under `claude -p --restricted`, with settings and hooks from outside the
worktree, and returns its results as structured output. The runner checks the
run, merges a passed result with fast-forward only, and records cost and
outcome.
"""
import json
import threading
import os
import shutil
import signal
import sqlite3
import subprocess
import time
import uuid
from pathlib import Path

from . import db, experts, points
from .sandbox import GIT_FLAGS, GitError, disarm, git as wt_git, git_text, rm_tree

CORE = Path(__file__).resolve().parent
GUARD = CORE / "hooks" / "guard.py"
STOP = db.STATE / "STOP"
WT_ROOT = db.STATE / "worktrees"
RUNS_ROOT = db.STATE / "runs"
LEASE_SECONDS = 300
HEARTBEAT_SECONDS = 60
BUSY_MARGIN_S = 30           # a heartbeat on a busy ledger is retried until this long before the lease runs out
DISK_FLOOR = 25 << 30        # free bytes the state disk needs before a task that writes large files is leased.
                             # FACTORY_DISK_FLOOR (bytes) overrides it: tests/run_suite.sh sets 0, the tests use tiny data
FLOOR_TYPES = ("run_script", "run_rederive", "simulate", "fetch", "fetch_docs", "split")   # these write large files, when a team does not name its own (HEAVY_TASKS)
RUN_BUDGETS = os.environ.get("FACTORY_RUN_BUDGETS", "off") == "on"  # off: measure real costs first
DAILY_USD = float(os.environ.get("FACTORY_DAILY_USD", "inf"))  # no cap unless set
CLAUDE_VERSION = "2.1.319"   # isolation re-tested 2026-11-06 (tests/isolation_live.py: read and write refused, no leak, canary ok)

def claude_bin():
    """The Claude Code binary agent runs use: the frozen copy of the pinned version in the factory state,
    made by `factory freeze-claude` after the live isolation check, so an update of the owner's own Claude Code never
    stops the factory. FACTORY_CLAUDE_BIN overrides it (the isolation check of a new version). Without a frozen copy
    (tests, a fresh install) it is `claude` on PATH, checked against the pin as before."""
    if os.environ.get("FACTORY_CLAUDE_BIN"):
        return os.environ["FACTORY_CLAUDE_BIN"]
    frozen = db.STATE / "claude" / CLAUDE_VERSION / "claude"
    return str(frozen) if frozen.is_file() else "claude"


def freeze_claude(version, source=None):
    """Copy the Claude Code binary of `version` into the factory state, read-only, and return (path, sha256).
    The source is the owner's installed version folder. Refuses a version other than the pin."""
    import hashlib
    if version != CLAUDE_VERSION:
        raise ValueError(f"freeze refused: {version} is not the pinned {CLAUDE_VERSION}")
    src = Path(source or Path.home() / ".local/share/claude/versions" / version)
    if not src.is_file():
        raise ValueError(f"freeze refused: no Claude Code binary at {src}")
    dst = db.STATE / "claude" / version / "claude"
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")
    shutil.copyfile(src, tmp)
    os.chmod(tmp, 0o555)
    os.replace(tmp, dst)
    h = hashlib.sha256()
    with open(dst, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return str(dst), h.hexdigest()
USAGE_LIMIT_MARKERS = ("usage limit", "rate limit", "rate_limit", "overloaded", "429", "529")


def git_cmd(repo, *args):
    """A git command line for the main repo of a project, on the host. Its config is the factory's own; its files came
    from runs, so no hook, file system monitor, signing program, external diff or textconv is run. A run's worktree is never
    given to it: see sandbox.git.

    @relation(SF-SAF-003, scope=function)
    """
    if args and args[0] in ("diff", "show", "log"):
        args = (args[0], "--no-ext-diff", "--no-textconv", *args[1:])
    return ["git", *GIT_FLAGS, "-C", str(repo), *args]


def git(repo, *args, check=True):
    """The owner's global and the system config do not apply: a filter there (git-lfs) would run on files a product wrote."""
    return subprocess.run(git_cmd(repo, *args), capture_output=True, text=True, errors="surrogateescape", check=check,
                          env=dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null"))


def recorded(wt, base):
    """Stage everything in a run's worktree and list what differs from `base`.

    @relation(SF-SAF-003, scope=function)
    """
    disarm(wt)   # before git looks at it
    wt_git(wt, "add", "-A", write="index")
    return [f for f in git_text(wt, "diff", "--cached", "--no-ext-diff", "--no-textconv", "--name-only", base).split("\n") if f]


CODE_ROOT = CORE.parent   # the tree code_sha hashes (a test points it at a copy)
_code_loaded = None


def code_sha():
    """Factory git commit plus a dirty flag and a hash of the files on disk, so each run maps to exact code."""
    import hashlib
    h = hashlib.sha256()
    root = CODE_ROOT
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in (".py", ".md", ".json", ".toml") and "__pycache__" not in p.parts:
            h.update(p.relative_to(root).as_posix().encode()); h.update(p.read_bytes())
    repo = root.parent
    head = git(repo, "rev-parse", "--short=12", "HEAD", check=False).stdout.strip() or "nogit"
    dirty = bool(git(repo, "status", "--porcelain", "--", "factory", check=False).stdout.strip())
    return f"{head}{'+dirty' if dirty else ''}:{h.hexdigest()[:12]}"


def code_loaded():
    """The code this process runs: code_sha() once, at worker start. A merge later changes the disk, not the
    imported modules, so a worker whose disk hash differs ends after its current task and a fresh one takes over."""
    global _code_loaded
    if _code_loaded is None:
        _code_loaded = code_sha()
    return _code_loaded


def seg_match(rel, pat):
    return db.seg_match(rel, pat)


def fenced(con, task, sql, params=()):
    """Run a task UPDATE only while this worker still holds the lease. Returns True if it applied."""
    cur = con.execute(sql + " AND id=? AND lease_token=?", (*params, task["id"], task["lease_token"]))
    return cur.rowcount > 0


def protected(rel):
    """Instruction and config files that no run may write, at any depth."""
    import re as _re
    parts = rel.split("/")
    if any(p in (".claude", ".git") or p.startswith(".mcp") for p in parts):
        return True
    name = parts[-1].lower()
    return bool(_re.fullmatch(r"claude.*\.md", name)) or name == "agents.md"


def run_reached_main(repo, run):
    """True if the run's own commit (its branch tip, if it differs from the base) is on main."""
    tip = git(repo, "rev-parse", "--verify", "-q", run["branch"] or "none", check=False).stdout.strip() or run["pending_sha"]
    if not tip or tip == run["base_sha"]:
        return False
    return git(repo, "merge-base", "--is-ancestor", tip, "HEAD", check=False).returncode == 0


def frozen_paths(con, project):
    return {r["path"]: r["sha256"] for r in con.execute("SELECT path, sha256 FROM frozen WHERE project=?", (project,))}


def sha_file(p):
    import hashlib
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


ENV_ALLOW = {"PATH", "HOME", "USER", "LOGNAME", "LANG", "LANGUAGE", "TMPDIR", "TZ", "TERM", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
             "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN",
             "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "no_proxy", "all_proxy",
             "FACTORY_TEST_PROCESS", "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
             "UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "UV_OFFLINE"}   # without them uv does not find the Python and packages it has
ENV_ALLOW_PREFIX = ("LC_", "FAKE_")   # FAKE_ only steers the test double of claude. FACTORY_ values come from the runner itself


def agent_env():
    """The environment for agents and runner tasks: an allow list, never the whole parent environment
    (which may hold tokens, the control plane's settings or session variables)."""
    return {k: v for k, v in os.environ.items() if k in ENV_ALLOW or k.startswith(ENV_ALLOW_PREFIX)}


def deny_paths():
    """Paths no agent may touch, whatever its worktree: the control plane's journal and its token, and
    the data store, the signature files, the owner key and its .pub, ~/.ssh, ~/.config/factory and /etc/factory,
    and the checkpoint folders of sandbox runs."""
    from .owner import OWNER_KEY_DEFAULT
    paths = [db.STATE / "control", Path.home() / ".config" / "factory-cp", db.STATE / "data" / "store", db.STATE / "signatures",
             db.STATE / "results" / "ckpt",   # checkpoint folders: sandbox state, never read by an agent
             db.STATE / "results" / "repro",  # reproduce folders with their own /out and /ckpt
             OWNER_KEY_DEFAULT, Path(str(OWNER_KEY_DEFAULT) + ".pub"), Path.home() / ".ssh", Path.home() / ".config" / "factory",
             Path("/etc/factory"),
             db.STATE / "experts.json",   # the owner's list of people whom a team may invite
             db.STATE / "experiment",   # experiment pack store: task sets, hidden tests, trials, exports
             Path.home() / ".config" / "factory-experiment"]   # the metering proxy's owner config
    return [str(Path(x).resolve()) for x in paths]


def pack_for(proj, default):
    """The pack of a project (projects.pack). The default pack when it names that one, else factory.packs.<name>.pack."""
    import importlib
    import re as _re
    name = (proj["pack"] if proj is not None else None) or getattr(default, "NAME", "research")
    if name == getattr(default, "NAME", None):
        return default
    if not _re.fullmatch(r"[a-z][a-z0-9_]{0,30}", name):
        raise ValueError(f"bad pack name {name!r}")
    return importlib.import_module(f"factory.packs.{name}.pack")


def otel_env():
    """--restricted ignores user settings, so pass the telemetry env explicitly."""
    try:
        env = json.loads((Path.home() / ".claude/settings.json").read_text()).get("env", {})
    except Exception:
        env = {}
    return {k: v for k, v in env.items() if k.startswith(("OTEL_", "CLAUDE_CODE_ENABLE_TELEMETRY", "CLAUDE_CODE_ENHANCED"))}


def worker_alive(pid):
    """True if the worker process exists. Liveness is decided together with the
    lease deadline, which the worker renews every 60 s: a reused pid only delays
    the reap until the lease runs out."""
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def reap(con):
    """Requeue tasks whose worker died or whose lease (renewed by heartbeats) expired.
    The decision and the change happen under one write lock; processes are killed only after."""
    now = time.time()
    try:   # rented machines whose job died: first, so the cost reaches the run row before it is closed
        from . import remote
        remote.clean(con)
    except Exception as e:
        db.event(con, "reap_error", None, error=f"rented machines: {type(e).__name__}: {e}"[:300])
    for t0 in con.execute("SELECT id FROM tasks WHERE status='running'").fetchall():
        try:
            _reap_one(con, t0["id"], now)
        except Exception as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            db.event(con, "reap_error", None, task=t0["id"], error=f"{type(e).__name__}: {e}"[:300])
    if WT_ROOT.exists():
        for d in WT_ROOT.glob("*"):
            live = con.execute("SELECT 1 FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id=? AND t.status='running'", (d.name,)).fetchone()
            if not live and time.time() - d.stat().st_mtime > 600:
                shutil.rmtree(d, ignore_errors=True)
    try:   # checkpoint folders of failed runs that nobody resumed for 14 days, then the total cap
        from . import analysis
        analysis.prune_ckpt()
        analysis.cap_ckpt(con)
    except Exception as e:
        db.event(con, "reap_error", None, error=f"checkpoint prune: {type(e).__name__}: {e}"[:300])


RESUMABLE = ("run_script", "run_rederive")
RESUME_LIMIT = 20   # resumes of one task after restarts; past it a reap counts as an infra retry again


def resumable(con, t, rows):
    """True if a reaped task resumes from its checkpoint folder without a retry counted: an exploratory
    run_script or run_rederive whose runs touched no confirmation part, resumed fewer than RESUME_LIMIT times."""
    if t["type"] not in RESUMABLE:
        return False
    from .gates import effective_mode
    if effective_mode(con, t["project"]) == "confirmatory":
        return False   # a confirm run gets no /ckpt, and its reap keeps the old count
    if any(con.execute("SELECT 1 FROM data_access WHERE run=? AND part='confirm'", (r["id"],)).fetchone() for r in rows):
        return False
    n = con.execute("SELECT COUNT(*) FROM runs WHERE task=? AND reason='reaped: resumes from its checkpoint folder'", (t["id"],)).fetchone()[0]
    return n < RESUME_LIMIT


def _reap_one(con, task_id, now):
    con.execute("BEGIN IMMEDIATE")
    t = con.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
    alive = worker_alive(t["lease_pid"])
    if t["status"] != "running" or (alive and t["lease_deadline"] and t["lease_deadline"] > time.time()):
        con.execute("COMMIT")
        return
    rows = con.execute("SELECT * FROM runs WHERE task=? AND ended IS NULL", (t["id"],)).fetchall()
    repo = Path(con.execute("SELECT repo FROM projects WHERE id=?", (t["project"],)).fetchone()["repo"])
    orphan = [r for r in rows if run_reached_main(repo, r)]
    resume = not orphan and resumable(con, t, rows)   # a restart during a long sandbox run: no retry counted
    n_inf = (t["infra_retries"] or 0) + (0 if resume else 1)
    new_status = "hold" if orphan or n_inf > 5 else "queued"
    con.execute("UPDATE tasks SET status=?, lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, "
                "lease_deadline=NULL, infra_retries=? WHERE id=?", (new_status, n_inf, t["id"]))
    if team_settles(con, None, t, "lost", "its worker died"):
        new_status = "failed"
    if new_status == "hold":
        why = (f"the commit of run {orphan[0]['id']} reached main but the run was never recorded" if orphan
               else f"reaped {n_inf} times")
        points.hold(con, None, t, why, rows[0]["id"] if rows else None, "infra", merged=bool(orphan), now=now)
    why = "reaped: resumes from its checkpoint folder" if resume else "reaped: worker gone or lease expired"
    for r in rows:
        con.execute("UPDATE runs SET ended=?, outcome=?, failure_class='infra', reason=? WHERE id=?",
                    (now, "merged_unrecorded" if r in orphan else "failed", why, r["id"]))
    con.execute("COMMIT")
    gave_up = any((RUNS_ROOT / r["id"] / "lease_lost.txt").exists() for r in rows)
    # after a heartbeat give-up the worker is alive and healthy: its lease group is not signalled, only the child
    pgs = [pg for pg in (t["child_pgid"], None if gave_up else t["lease_pgid"]) if pg and pg != os.getpgid(0)]
    boot = boot_time()
    if not rows or (boot and any((r["started"] or 0) < boot for r in rows)):
        pgs = []   # no run of this boot to vouch for the ids: after a reboot they belong to other processes, signal none
    for pg in pgs:
        try:
            os.killpg(pg, signal.SIGTERM)
        except OSError:
            pass
    if t["type"] in RESUMABLE:   # the old sandbox (under the runner task) must be gone before a rerun writes to the same folder
        child = [pg for pg in pgs if pg == t["child_pgid"]]
        end = time.time() + 10
        while child and time.time() < end:
            child = [pg for pg in child if _pg_alive(pg)]
            time.sleep(0.1)
        for pg in child:
            try:
                os.killpg(pg, signal.SIGKILL)
            except OSError:
                pass
        from .analysis import RESULTS_ROOT
        for r in rows:   # the temporary /out of the killed run
            shutil.rmtree(RESULTS_ROOT / "tmp" / r["id"], ignore_errors=True)
    for r in rows:
        if r["branch"] and r not in orphan:
            cleanup_worktree(repo, r["id"], r["branch"])
    lost = [(RUNS_ROOT / r["id"] / "lease_lost.txt").read_text() for r in rows if (RUNS_ROOT / r["id"] / "lease_lost.txt").exists()]
    db.event(con, "reaped", t["project"], task=t["id"], worker_alive=alive, resumes=resume, **({"lease_lost": lost} if lost else {}))


def boot_time():
    """The host's boot time (btime in /proc/stat), or None if it cannot be read."""
    try:
        for line in Path("/proc/stat").read_text().splitlines():
            if line.startswith("btime "):
                return int(line.split()[1])
    except (OSError, ValueError):
        pass
    return None


def _pg_alive(pg):
    try:
        os.killpg(pg, 0)
        return True
    except OSError:
        return False


def cleanup_worktree(repo, run_id, branch):
    wt = WT_ROOT / run_id
    try:   # not `git worktree remove`: it would read the run's index on the host
        rm_tree(wt)
    except OSError:
        shutil.rmtree(wt, ignore_errors=True)
    git(repo, "worktree", "prune", check=False)
    git(repo, "branch", "-D", branch, check=False)
    try:   # a pack tool's working copy of the worktree (software pack: self-runs)
        rm_tree(RUNS_ROOT / run_id / "work")
    except OSError:
        pass


def disk_floor():
    """The floor in bytes. FACTORY_DISK_FLOOR may raise it, and may lower it only for a state that is not the default
    one (tests), so a value left in the owner's shell never turns the floor off for the live factory.
    A value that is not a whole number of bytes is an error."""
    v = os.environ.get("FACTORY_DISK_FLOOR")
    if not v:
        return DISK_FLOOR
    try:
        n = int(v)
    except ValueError:
        raise SystemExit(f"FACTORY_DISK_FLOOR={v!r} is not a whole number of bytes") from None
    if n < DISK_FLOOR and db.STATE.resolve() == db.DEFAULT_STATE.resolve():
        return DISK_FLOOR
    return n


def disk_low():
    """True when the state disk has less than the floor free."""
    try:
        return shutil.disk_usage(db.STATE).free < disk_floor()
    except OSError:
        return False   # no state folder yet: nothing to fill


def disk_point(con, t):
    """One open owner point for a low state disk, whatever the number of tasks it holds back. Caller holds the lock.

    @relation(SF-CORE-010, scope=function)
    """
    if points.disk_asked(con):
        return
    free = shutil.disk_usage(db.STATE).free
    points.disk(con, t, free, disk_floor(), db.STATE)
    db.event(con, "disk_floor", t["project"], task=t["id"], free=free, floor=disk_floor())


def heavy(con, t, pack):
    """True for a task that writes large files. A project may belong to another team than the factory (experiment)."""
    try:
        pack = pack_for(con.execute("SELECT * FROM projects WHERE id=?", (t["project"],)).fetchone(), pack)
    except (ValueError, ImportError):
        pass   # run_task reports a team that cannot be loaded
    return t["type"] in getattr(pack, "HEAVY_TASKS", FLOOR_TYPES)


CANDIDATES = (
        "SELECT t.* FROM tasks t JOIN projects p ON p.id=t.project WHERE t.status IN ('queued','ready') "
        "AND p.status='active' AND (? IS NULL OR t.project=?) "
        "AND (COALESCE(t.created_by, '') LIKE 'hip:%' "   # a HIP panel task waits for no earlier task (only for a running one)
        "     OR NOT EXISTS (SELECT 1 FROM tasks o WHERE o.project=t.project AND o.id<t.id "
        "                AND (o.status IN ('running','queued','ready') "
        "                     OR (t.project != 'meta' AND o.status IN ('hold','quarantine') "
        "                         AND COALESCE(o.created_by, '') != 'reverify' AND COALESCE(t.created_by, '') != 'reverify')))) "
        "AND NOT EXISTS (SELECT 1 FROM tasks o WHERE o.project=t.project AND o.status='running') "
        # an open owner question that stops the project (body `stops_work`): nothing starts before its answer, a panel neither
        "AND NOT EXISTS (SELECT 1 FROM records h WHERE h.project=t.project AND h.kind='interaction_point' "
        "                AND json_extract(h.body,'$.stops_work') AND COALESCE(json_extract(h.body,'$.status'),'open')!='applied') "
        "ORDER BY t.id")


def most(proj, kind):
    """The most one task of this kind may cost: its run budget, else its estimate."""
    tt = pack_for(proj, None).TASK_TYPES.get(kind, {})
    return tt.get("max_budget_usd") or tt.get("est_cost_usd") or 0


def spent_in_lab(con, key):
    """USD of all runs of a lab and its jobs. A task that runs now counts with the most it may cost from the moment of its lease, so workers
    side by side share one limit. A run that ended without a cost (killed) counts with its budget or its estimate, as in the daily cap. One
    that never started costs nothing."""
    tot = 0.0
    for r in con.execute("SELECT u.cost_usd, u.est_cost_usd, u.tooling, u.outcome, t.status FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project WHERE p.lab=?", (key,)):
        if r["cost_usd"] is not None:
            tot += r["cost_usd"]
        elif r["tooling"] and r["outcome"] != "skipped" and not (r["status"] == "running" and r["outcome"] is None):
            tot += json.loads(r["tooling"]).get("max_budget_usd") or r["est_cost_usd"] or 0
    return tot + sum(most(t, t["type"]) for t in con.execute(
        "SELECT t.type, p.pack FROM tasks t JOIN projects p ON p.id=t.project WHERE p.lab=? AND t.status='running' "
        "AND NOT EXISTS (SELECT 1 FROM runs u WHERE u.task=t.id AND u.outcome IS NULL AND u.cost_usd IS NOT NULL)", (key,)))


def lab_limit(con, key):
    """(lab id, {"usd", "by", "by_hand", "at"}) of the newest money limit for a whole lab, or None."""
    r = con.execute("SELECT r.project, r.body, r.created FROM records r JOIN projects l ON l.id=r.project WHERE l.lab=? AND l.kind='lab' AND r.kind='lab_limit' ORDER BY r.id DESC LIMIT 1", (key,)).fetchone()
    return (r["project"], {**json.loads(r["body"]), "at": r["created"]}) if r else None


def waiting(con, project=None):
    """The tasks that are next in their project, with their dependencies done, each as (task, short). `short` is None, or (lab id, limit, USD
    spent, the most the task may cost) when its lab has not enough money left for it: then it does not start.
    @relation(SF-PRJ-005, scope=function)"""
    out = []
    for t in con.execute(CANDIDATES, (project, project)).fetchall():
        deps = json.loads(t["depends_on"] or "[]")
        if deps and con.execute(f"SELECT COUNT(*) FROM tasks WHERE id IN ({','.join('?' * len(deps))}) AND status='done'", deps).fetchone()[0] < len(deps):
            continue
        p, short = con.execute("SELECT pack, lab FROM projects WHERE id=?", (t["project"],)).fetchone(), None
        if lim := lab_limit(con, p["lab"]) if p["lab"] else None:
            usd, need = spent_in_lab(con, p["lab"]), most(p, t["type"])
            if usd >= lim[1]["usd"] or usd + need > lim[1]["usd"] + 1e-6:
                short = (*lim, usd, need)
        out.append((t, short))
    return out


def limit_line(lab, limit, usd, need):
    return (f"The lab {lab} has spent {usd:.2f} USD, and its limit is {limit['usd']:g} USD. The next task may cost up to {need:.2f} USD, so it does not start. "
            f"To go on: factory lab-limit {lab} --usd <{usd + need:.2f} or more>")


def runnable(con, project=None, timer=False):
    """The tasks a worker could lease now (read only). `timer`: without the labs that start only by hand, which are those of a project without --auto-work."""
    return [t for t, short in waiting(con, project) if not short and not (timer and by_hand(con, t["project"]))]


def by_hand(con, project):
    key = con.execute("SELECT lab FROM projects WHERE id=?", (project,)).fetchone()["lab"]
    return bool(key and (lim := lab_limit(con, key)) and lim[1].get("by_hand"))


def lease_next(con, project=None, pack=None):
    """Lease the oldest waiting task of a project that has no running task.
    Projects run in parallel. Inside a project the tasks run strictly in order:
    a task waits while any earlier task of its project is unfinished (running,
    queued, ready, hold or quarantine), and while any task in depends_on is not done.
    A held re-verify task blocks no other task, and no held task blocks a re-verify.
    A task that may cost more than its lab has left waits. The leased task counts at once, so workers side by side share one limit.
    A task that writes large files (heavy) waits while the state disk is below DISK_FLOOR, with one owner point.
    @relation(SF-CORE-002, scope=function)
    """
    low = disk_low()
    con.execute("BEGIN IMMEDIATE")
    for t, short in waiting(con, project):
        if short:
            continue
        if low and heavy(con, t, pack):
            disk_point(con, t)
            continue
        token = uuid.uuid4().hex
        con.execute("UPDATE tasks SET status='running', lease_pid=?, lease_pgid=?, child_pid=NULL, child_pgid=NULL, lease_token=?, "
                    "lease_deadline=? WHERE id=?", (os.getpid(), os.getpgid(0), token, time.time() + LEASE_SECONDS, t["id"]))
        con.execute("COMMIT")
        return con.execute("SELECT * FROM tasks WHERE id=?", (t["id"],)).fetchone()
    con.execute("COMMIT")
    return None


def settings_file(run_dir, tools):
    # The guard hook enforces paths and scope; the allow list only names the role's tools.
    s = {"hooks": {"PreToolUse": [{"matcher": "*", "hooks": [
        {"type": "command", "command": f"/usr/bin/python3 -I {GUARD}", "timeout": 10,
         "onFailure": "block"}]}]},   # without it a guard that hangs or does not start would let the call through
        "permissions": {"defaultMode": "dontAsk", "allow": list(tools)}}
    p = run_dir / "settings.json"
    p.write_text(json.dumps(s))
    return p


def parse_output(stdout):
    """Result object and the token usage seen so far. Accepts one JSON object
    (older output) or stream-json lines, where a killed run has no result line
    but its assistant messages still carry usage."""
    try:
        o = json.loads(stdout)
        if isinstance(o, dict) and o.get("type", "result") == "result":
            return o, None
    except Exception:
        pass
    out, seen = None, {}
    for line in (stdout or "").splitlines():
        try:
            o = json.loads(line)
        except Exception:
            continue
        if not isinstance(o, dict):
            continue
        if o.get("type") == "result":
            out = o
        elif o.get("type") == "assistant":
            m = o.get("message") or {}
            if m.get("usage"):
                seen[m.get("id") or len(seen)] = m["usage"]
    partial = {}
    for u in seen.values():
        for k, v in u.items():
            if isinstance(v, (int, float)):
                partial[k] = partial.get(k, 0) + v
    return out, (partial or None)


def save_output(con, run_id, run_dir, out_chunks, err_chunks):
    """Keep what the agent printed, also for killed runs: result file, its hash, partial tokens."""
    stdout, stderr = "".join(out_chunks), "".join(err_chunks)
    (run_dir / "result.json").write_text(stdout or "")
    (run_dir / "stderr.txt").write_text(stderr or "")
    out, partial = parse_output(stdout)
    h = sha_file(run_dir / "result.json")
    if con.execute("SELECT ended FROM runs WHERE id=?", (run_id,)).fetchone()[0] is not None:
        # the reaper ended this run while the worker still ran: the run row is frozen, keep the data in an event
        db.event(con, "lease_lost", None, run=run_id, result_sha=h, partial_tokens=partial,
                 cost_usd=(out or {}).get("total_cost_usd"))
        return stdout, stderr, out
    con.execute("UPDATE runs SET result_sha=?, partial_tokens=? WHERE id=?",
                (h, json.dumps(partial) if partial else None, run_id))
    return stdout, stderr, out


def reaped(con, run_id):
    return con.execute("SELECT ended FROM runs WHERE id=?", (run_id,)).fetchone()[0] is not None


def classify(proc_rc, out, stderr):
    text = (stderr or "") + json.dumps(out or {})
    if out is None:
        if any(m in text.lower() for m in USAGE_LIMIT_MARKERS):
            return "infra", "usage limit or overload"
        return "infra", f"no JSON result (exit {proc_rc})"
    st = out.get("subtype")
    st_, failed = out.get("api_error_status"), st != "success" or bool(out.get("is_error"))
    # the words of an agent count only when the program itself reports an error: a product may be about usage limits
    said = failed and st != "error_check" and "usage limit" in str(out.get("result", "")).lower()
    if st_ or said:
        return "infra", (f"usage limit or rate limit (api {st_})" if said or str(st_) in ("429", "529") else f"api error {st_}")
    if st == "error_check":   # a runner task refused its input (licence, checksum, archive, script error): fixable, not infra
        msg = str(out.get("result", ""))
        return "check", (msg if len(msg) <= 2800 else msg[:400] + "\n[...]\n" + msg[-2400:])
    if st in ("error_max_turns", "error_max_budget_usd") or "budget" in str(st):
        return "budget", st
    if st != "success" or out.get("is_error"):
        msg = str(out.get("result") or "")   # a runner task's error text (a trial's infra cause), cut like a check message
        return "infra", f"run error {st}" + (f": {msg[:400]}" if msg else "")
    return None, None


def run_task(con, pack, task):
    """Run one leased task end to end. Returns the run row id.

    @relation(SF-CORE-002, SF-CORE-003, scope=function)
    """
    proj = con.execute("SELECT * FROM projects WHERE id=?", (task["project"],)).fetchone()
    pack = pack_for(proj, pack)   # an experiment project runs with its own pack
    if task["type"] not in pack.TASK_TYPES:   # it was queued before the team changed
        raise LookupError(f"the team has no worker '{task['type']}' any more. Put it back into the team, or cancel the task")
    tt = pack.TASK_TYPES[task["type"]]
    if hasattr(pack, "write_scope"):   # a pack may narrow or set the scope per task (software pack: one work package)
        tt = dict(tt, scope=pack.write_scope(con, proj, task, tt))
    tt = dict(tt, schema=experts.result_schema(con, pack, proj, task, tt["schema"]))   # the same schema for a team or a project without expert interviews
    repo = Path(proj["repo"])
    run_id = f"r{time.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    branch = f"run/{run_id}"
    run_dir = RUNS_ROOT / run_id
    run_dir.mkdir(parents=True)
    wt = WT_ROOT / run_id
    WT_ROOT.mkdir(parents=True, exist_ok=True)
    rules = pack.run_rules(con, proj, task, tt) if hasattr(pack, "run_rules") else None   # a team may give a run its own start, target, locks and result form
    tt = dict(tt, schema=(rules or {}).get("schema", tt["schema"]), onto=(rules or {}).get("onto"))
    base = rules["base"] if rules else git(repo, "rev-parse", "HEAD").stdout.strip()
    loaded, disk = code_loaded(), code_sha()   # the run is labelled with the code that runs its gates and checks
    con.execute("INSERT INTO runs(id, task, role, started, branch, est_cost_usd, base_sha, code_sha) VALUES(?,?,?,?,?,?,?,?)",
                (run_id, task["id"], tt["role"], time.time(), branch, tt.get("est_cost_usd"), base, loaded))
    if disk != loaded:   # a merge since worker start: no mixed run, the task goes back to the queue for a fresh worker
        reason = f"factory code changed on disk since worker start (loaded {loaded}, disk {disk}): requeued for a fresh worker"
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='skipped', reason=?, ended=?, tooling=? WHERE id=?",
                    (reason, time.time(), json.dumps({"code_loaded": loaded, "code_disk": disk, "task_type": task["type"]}), run_id))
        fenced(con, task, "UPDATE tasks SET status='queued', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, "
                          "lease_token=NULL, lease_deadline=NULL WHERE status='running'", ())
        con.execute("COMMIT")
        db.event(con, "code_changed", task["project"], task=task["id"], run=run_id, code_loaded=loaded, code_disk=disk)
        return run_id
    runner_task = bool(tt.get("runner_task"))
    pin = pack.pinned_claude(con, proj, task) if runner_task and hasattr(pack, "pinned_claude") else None
    if pin:   # a runner task that runs a pinned claude binary itself (a trial): the design's version, no override
        binary, want = pin
        db.refuse_real_claude(binary)
        try:
            version = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
        except (OSError, subprocess.SubprocessError) as e:
            version = f"not runnable: {type(e).__name__}"
        bad = not version.startswith(want)
    else:
        version = "runner task" if runner_task else subprocess.run([claude_bin(), "--version"], capture_output=True, text=True).stdout.strip()
        want = CLAUDE_VERSION
        bad = not runner_task and not version.startswith(CLAUDE_VERSION) and not os.environ.get("FACTORY_ALLOW_VERSION")
    if bad:
        reason = (f"POLICY Claude Code version {version!r} is not the pinned {want}; "
                  + ("the design record pins it, a new version needs its compaction checked again and a new design record" if pin else "isolation must be re-tested first"))
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='failed', failure_class='policy', reason=?, ended=? WHERE id=?", (reason, time.time(), run_id))
        settle_failure(con, task, "policy", reason, run_id, pack)
        con.execute("COMMIT")
        return run_id
    from .gates import effective_mode
    why = pack.task_refusal(con, proj, task) if hasattr(pack, "task_refusal") else ""
    if why:   # the lab definition refuses this task here (confirmatory stage rules), before any worktree or sandbox
        reason = f"POLICY {why}"
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='failed', failure_class='policy', reason=?, ended=? WHERE id=?", (reason, time.time(), run_id))
        settle_failure(con, task, "policy", reason, run_id, pack)
        con.execute("COMMIT")
        return run_id
    if effective_mode(con, proj["id"]) == "confirmatory" and "+dirty" in loaded and not os.environ.get("FACTORY_ALLOW_DIRTY_TEST"):
        reason = "POLICY the factory code has uncommitted changes: confirmatory runs need a committed factory version"
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='failed', failure_class='policy', reason=?, ended=? WHERE id=?", (reason, time.time(), run_id))
        settle_failure(con, task, "policy", reason, run_id, pack)
        con.execute("COMMIT")
        return run_id
    frozen = rules["locks"] if rules else frozen_paths(con, proj["id"])
    bad = [f for f in git(repo, "ls-files").stdout.split("\n") if f and protected(f)]
    if bad:
        reason = f"POLICY the project tree holds instruction or config files that runs would load: {bad[:5]}"
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='failed', failure_class='policy', reason=?, ended=? WHERE id=?", (reason, time.time(), run_id))
        settle_failure(con, task, "policy", reason, run_id, pack)
        con.execute("COMMIT")
        return run_id
    git(repo, "worktree", "add", "-q", "-b", branch, str(wt), base)
    if hasattr(pack, "prepare_worktree"):   # a pack may place read-only, untracked inputs in the worktree (check evidence)
        pack.prepare_worktree(con, proj, task, wt)
    inp = json.loads(task["input"])
    built = pack.build_prompt(con, proj, task, inp)
    prompt, ctx_ids = built if isinstance(built, tuple) else (built, [])
    prompt = experts.add_to_prompt(con, pack, proj, task, prompt)
    (run_dir / "prompt.md").write_text(prompt)   # for a runner task: its JSON context
    import hashlib
    input_sha = hashlib.sha256(json.dumps([task["type"], task["stage"], inp, ctx_ids, base], sort_keys=True).encode()).hexdigest()[:16]
    con.execute("UPDATE runs SET prompt_sha=?, context_records=?, input_sha=? WHERE id=?",
                (hashlib.sha256(prompt.encode()).hexdigest()[:16], json.dumps(ctx_ids), input_sha, run_id))
    dup = con.execute("SELECT id FROM runs WHERE task=? AND input_sha=? AND outcome='passed' AND merged=1 AND id!=?",
                      (task["id"], input_sha, run_id)).fetchone()
    if dup:   # idempotent: the same task with the same inputs already has a merged result
        con.execute("BEGIN IMMEDIATE")
        con.execute("UPDATE runs SET outcome='skipped', reason=?, ended=? WHERE id=?",
                    (f"same task and inputs as merged run {dup['id']}", time.time(), run_id))
        fenced(con, task, "UPDATE tasks SET status='done', lease_pid=NULL, lease_pgid=NULL, lease_token=NULL, lease_deadline=NULL "
                          "WHERE status='running'", ())
        con.execute("COMMIT")
        cleanup_worktree(repo, run_id, branch)
        return run_id
    # a pack may serve a run one narrow tool of its own (MCP over stdio, started by claude from a file outside the worktree);
    # the guard and the allow list name it like any tool, and without it the run just has one tool less
    mcp = pack.agent_mcp(con, proj, task, run_dir, wt) if not runner_task and hasattr(pack, "agent_mcp") else None
    tools = list(tt["tools"]) + (mcp["tools"] if mcp else [])
    if mcp:
        (run_dir / "mcp.json").write_text(json.dumps({"mcpServers": mcp["servers"]}))
    schema = tt["schema"]
    lim = lab_limit(con, proj["lab"]) if proj["lab"] else None   # a run in a lab with a limit always has a hard stop, also when the limit was lowered after the lease
    budget = None if runner_task else max(0.01, most(proj, task["type"]) + min(0, lim[1]["usd"] - spent_in_lab(con, proj["lab"]))) if lim else tt["max_budget_usd"] if RUN_BUDGETS else None
    canary = run_dir / "canary.log"
    env = agent_env()
    env.update(otel_env())
    env.update({"FACTORY_RUN_ID": run_id, "FACTORY_WORKTREE": str(wt), "FACTORY_CANARY": str(canary),
                "FACTORY_STOP": str(STOP), "FACTORY_SCOPE": json.dumps(tt["scope"]), "FACTORY_TOOLS": json.dumps(tools),
                "FACTORY_BLOCKED_URLS": json.dumps(getattr(pack, "BLOCKED_URLS", [])), "FACTORY_DENY_PATHS": json.dumps([*deny_paths(), str((db.STATE / "interviews").resolve())]), "FACTORY_FROZEN": json.dumps(sorted(frozen)),
                **({"FACTORY_READ_SCOPE": json.dumps(pack.read_scope(task, inp))} if tt.get("read_scoped") else {}),
                "CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                "OTEL_RESOURCE_ATTRIBUTES": f"factory.run={run_id},factory.project={proj['id']},"
                                            f"factory.lab={proj['lab'] or ''},factory.stage={task['stage']},factory.role={tt['role']},factory.task={task['type']}"})
    # the prompt goes on stdin: a large context would exceed the 128 KB limit of one argument
    cmd = [claude_bin(), "-p", "--restricted", "--tools", ",".join(tt["tools"]),
           "--settings", str(settings_file(run_dir, tools)), *(["--mcp-config", str(run_dir / "mcp.json")] if mcp else []), "--strict-mcp-config", "--permission-mode", "dontAsk",
           "--permission-prompts", "none", "--max-turns", str(tt["max_turns"]),
           *(["--max-budget-usd", f"{budget:g}"] if budget is not None else []), "--output-format", "stream-json", "--verbose",
           "--json-schema", json.dumps(schema), "--model", tt.get("model", "opus"),
           "--no-session-persistence"]
    if runner_task:   # the runner's own code in a subprocess: no agent, no claude
        cmd = ["/usr/bin/python3", "-I", "-c", f"import sys; sys.path.insert(0, {str(CORE.parent.parent)!r}); "
               "from factory.core.runner_task import main; main()", task["type"], str(run_dir / "prompt.md"), getattr(pack, "NAME", "research")]
        env = {k: v for k, v in env.items() if not k.startswith("OTEL_")}
        env["FACTORY_STATE"] = str(db.STATE)   # the runner's own state, never a different one from the environment
        # overrides (tests). FACTORY_TEST counts only with the test ledger marker in a state dir that is not the default
        env.update({k: v for k, v in os.environ.items() if k.startswith(("FACTORY_HOST_", "FACTORY_EXPERIMENT_", "FACTORY_GPU_"))
                    or k in ("FACTORY_ANALYSIS_LOCK", "FACTORY_ENVS", "FACTORY_SIZE_EXCEPTIONS", "FACTORY_TEST", "FACTORY_BROWSER", "FACTORY_STRICTDOC", "FACTORY_QUIET_WAIT_S")})
    import hashlib as _h
    tooling = {"claude_version": version, "version_override": bool(os.environ.get("FACTORY_ALLOW_VERSION")),
               "dirty_override": bool(os.environ.get("FACTORY_ALLOW_DIRTY_TEST")),
               "code": loaded, "code_loaded": loaded, "code_disk": disk, "frozen": sorted(frozen),
               "model_requested": tt.get("model", "opus"), "tools_allowed": tools, "max_turns": tt["max_turns"],
               "max_budget_usd": budget, "flags": [a for a in cmd if a.startswith("--")],
               "settings_sha": _h.sha256((run_dir / "settings.json").read_bytes()).hexdigest()[:16],
               "guard_sha": _h.sha256(GUARD.read_bytes()).hexdigest()[:16],
               "spawn_depth": 1, "write_scope": tt["scope"], "read_scoped": bool(tt.get("read_scoped")),
               "task_type": task["type"], "pack": getattr(pack, "NAME", "")}
    con.execute("UPDATE runs SET tooling=? WHERE id=?", (json.dumps(tooling), run_id))
    proc = subprocess.Popen(cmd, cwd=wt, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            stdin=subprocess.DEVNULL if runner_task else subprocess.PIPE, text=True, start_new_session=True)
    if not runner_task:
        def feed():
            try:
                proc.stdin.write(prompt)
                proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass   # the child ended early: _supervise sees its exit
        threading.Thread(target=feed, daemon=True).start()
    try:
        return _supervise(con, pack, task, proj, tt, repo, run_id, branch, run_dir, wt, base, frozen, canary, proc)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
        row = con.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        if not (row["merged"] or run_reached_main(repo, row)):
            cleanup_worktree(repo, run_id, branch)
        raise


def heartbeat(con, task, lease_until):
    """Renew the lease. Returns the new lease end, None if the lease is lost, or ("busy", error text) when every write
    failed (OperationalError: a lock, but also a full disk, so the text is kept) until BUSY_MARGIN_S before lease_until. A busy ledger is retried with backoff: a backup or an
    owner command that holds the write lock for a while must not fail a long sandbox run."""
    delay, tries = 1.0, 0
    wait = con.execute("PRAGMA busy_timeout").fetchone()[0] / 1000   # one attempt blocks this long before it fails
    while True:
        try:
            new = time.time() + LEASE_SECONDS
            if not fenced(con, task, "UPDATE tasks SET lease_deadline=? WHERE status='running'", (new,)):
                return None
        except sqlite3.OperationalError as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            tries += 1
            if time.time() + delay + wait >= lease_until - BUSY_MARGIN_S:   # the next attempt could end past the margin
                return ("busy", f"{type(e).__name__}: {e}"[:300])
            time.sleep(delay)
            delay = min(delay * 2, 30.0)
            continue
        if tries:
            try:
                db.event(con, "heartbeat_busy", task["project"], task=task["id"], retries=tries)
            except sqlite3.OperationalError:
                pass
        return new


def code_at_end(con, run_id):
    """Hash the code again when the run ends, before its row is frozen. Gates and checks read code from disk during
    the run, so a merge in between shows as mixed."""
    tool = json.loads(con.execute("SELECT tooling FROM runs WHERE id=?", (run_id,)).fetchone()["tooling"] or "{}")
    end = code_sha()
    tool.update(code_disk_end=end, mixed=end != tool.get("code_loaded"))
    con.execute("UPDATE runs SET tooling=? WHERE id=?", (json.dumps(tool), run_id))


def _supervise(con, pack, task, proj, tt, repo, run_id, branch, run_dir, wt, base, frozen, canary, proc):
    """Wait for the agent, check its work, merge it and record everything."""
    fenced(con, task, "UPDATE tasks SET child_pid=?, child_pgid=? WHERE status='running'", (proc.pid, os.getpgid(proc.pid)))
    limit = pack.task_timeout(con, proj, task, tt) if hasattr(pack, "task_timeout") else tt.get("timeout_s", 3000)
    deadline = time.time() + limit
    out_chunks, err_chunks = [], []
    import threading
    def _drain(stream, sink):
        for line in iter(stream.readline, ""):
            sink.append(line)
    th = [threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True),
          threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True)]
    for x in th:
        x.start()
    timed_out = False
    lease_until = task["lease_deadline"] or time.time() + LEASE_SECONDS
    while proc.poll() is None:
        if time.time() > deadline:
            timed_out = True
            break
        beat = heartbeat(con, task, lease_until)
        if isinstance(beat, tuple):   # the lease would run out on a ledger nobody can write: stop the run before a reaper may requeue it
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
            for x in th:
                x.join(timeout=10)
            # the run row stays open: the reaper ends it once the lease has run out, with its own reason (a resume of a
            # sandbox task counts toward RESUME_LIMIT), and `work --wait` reaps while it waits
            why = f"lease lost (ledger busy): {beat[1]}"
            (run_dir / "lease_lost.txt").write_text(why)   # the reaper copies it into its event if the ledger stays locked here
            try:
                save_output(con, run_id, run_dir, out_chunks, err_chunks)
                db.event(con, "lease_lost", task["project"], task=task["id"], run=run_id, why=why)
            except sqlite3.OperationalError:
                pass
            cleanup_worktree(repo, run_id, branch)
            return run_id
        if beat is not None:
            lease_until = beat
        else:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            for x in th:
                x.join(timeout=10)
            save_output(con, run_id, run_dir, out_chunks, err_chunks)   # writes the lease_lost event if the reaper ended the run
            if not reaped(con, run_id):
                code_at_end(con, run_id)
                con.execute("UPDATE runs SET outcome='failed', failure_class='infra', reason='lease lost during the run', ended=? WHERE id=?",
                            (time.time(), run_id))
                db.event(con, "lease_lost", task["project"], task=task["id"], run=run_id)
            cleanup_worktree(repo, run_id, branch)
            return run_id
        try:
            proc.wait(timeout=max(0.2, min(HEARTBEAT_SECONDS, deadline - time.time())))
        except subprocess.TimeoutExpired:
            pass
    if timed_out:
        os.killpg(proc.pid, signal.SIGINT)
        time.sleep(5)
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait()
    try:
        os.killpg(proc.pid, signal.SIGKILL)   # children that ignore SIGINT and SIGTERM, or outlive a normal exit
    except OSError:
        pass
    for x in th:
        x.join(timeout=10)
    stdout, stderr, out = save_output(con, run_id, run_dir, out_chunks, err_chunks)
    if reaped(con, run_id):
        cleanup_worktree(repo, run_id, branch)
        return run_id
    if timed_out:
        fclass, reason = "budget", f"timeout after {limit} s"
    else:
        fclass, reason = classify(proc.returncode, out, stderr)
    structured = (out or {}).get("structured_output")
    canary_ok = canary.exists() and canary.stat().st_size > 0
    calls = {}
    if canary.exists():
        for line in canary.read_text().splitlines():
            try:
                c = json.loads(line)
            except Exception:
                continue
            n = c.get("tool") or "?"
            if c.get("decision") == "block":
                n = "blocked:" + n
            calls[n] = calls.get(n, 0) + 1
    stu = ((out or {}).get("usage") or {}).get("server_tool_use") or {}
    calls.update({f"server:{k}": v for k, v in stu.items() if v})
    con.execute("UPDATE runs SET tool_calls=? WHERE id=?", (json.dumps(calls), run_id))
    try:
        from . import data
        data.log_agent_reads(con, proj["id"], run_id, canary)
    except Exception as e:
        db.event(con, "access_log_error", proj["id"], run=run_id, error=str(e)[:200])
    # post-run checks with check code from the factory repo, never from the branch
    if not fclass:
        problems = run_problems(con, pack, proj, task, structured, repo, wt, base, tt, canary_ok, frozen)
        if problems:
            fclass, reason = ("policy" if any(p.startswith("POLICY") for p in problems) else "check"), "; ".join(problems)
    usage = (out or {}).get("usage") or {}
    models = list(((out or {}).get("modelUsage") or {}).keys())
    sub = (out or {}).get("subagent_stats") or {}
    con.execute("UPDATE runs SET model=?, cost_usd=?, tokens=?, turns=?, session_id=?, "
                "subagent_max_depth=?, denials=?, canary_ok=?, structured=?, outcome=?, failure_class=?, reason=? WHERE id=?",
                (",".join(models), (out or {}).get("total_cost_usd"), json.dumps(usage),
                 (out or {}).get("num_turns"), (out or {}).get("session_id"), sub.get("max_depth"),
                 json.dumps((out or {}).get("permission_denials")), int(canary_ok), json.dumps(structured),
                 "passed" if not fclass else "failed", fclass, reason, run_id))
    try:
        files = recorded(wt, base)
    except (GitError, OSError) as e:   # nothing is merged that cannot be listed
        files, fclass, reason = [], fclass or "check", "; ".join(x for x in (reason, f"the worktree cannot be recorded: {e}") if x)
    con.execute("UPDATE runs SET files_changed=? WHERE id=?", (json.dumps(files), run_id))
    if STOP.exists() and fclass in (None, "check"):   # the stop blocks its tools, also the one for the result: no fault of the run
        fclass, reason = "infra", "STOP file present: result not merged" + (f". {reason}" if reason else "")
    if fclass:
        con.execute("UPDATE runs SET outcome='failed', failure_class=?, reason=? WHERE id=?", (fclass, reason, run_id))
    con.execute("BEGIN IMMEDIATE")   # one lock: lease check, merge and ledger write
    try:
        held = con.execute("SELECT 1 FROM tasks WHERE id=? AND lease_token=?", (task["id"], task["lease_token"])).fetchone()
        if not held:
            code_at_end(con, run_id)
            con.execute("UPDATE runs SET outcome='failed', failure_class='infra', reason='lease lost before merge', ended=? WHERE id=?",
                        (time.time(), run_id))
            con.execute("COMMIT")
            db.event(con, "lease_lost", task["project"], task=task["id"], run=run_id)
            cleanup_worktree(repo, run_id, branch)
            return run_id
        if not fclass:
            ok, why, pending = merge(repo, wt, branch, base, run_id, con, expected=files, onto=tt["onto"])
            if not ok:
                fclass, reason = "check", why
                con.execute("UPDATE runs SET outcome='failed', failure_class='check', reason=? WHERE id=?", (reason, run_id))
            else:
                con.execute("UPDATE runs SET merged=1, commit_sha=? WHERE id=?", (pending, run_id))
                experts.take(con, pack, proj, task, run_id, structured)
                pack.ingest(con, proj, task, run_id, structured)
                con.execute("UPDATE tasks SET status='done', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, "
                            "lease_token=NULL, lease_deadline=NULL WHERE id=?", (task["id"],))
        handled = None
        confirm_run = con.execute("SELECT 1 FROM data_access WHERE run=? AND part='confirm' AND kind='mount'", (run_id,)).fetchone()
        if fclass and confirm_run:   # a run on the confirmation part: no fix loop, no retry, the task holds for the owner
            con.execute("UPDATE tasks SET check_retries=2, budget_retries=1, infra_retries=5 WHERE id=?", (task["id"],))
            settle_failure(con, con.execute("SELECT * FROM tasks WHERE id=?", (task["id"],)).fetchone(),
                           "check" if fclass == "infra" else fclass, reason, run_id, pack)
            fclass = None
        if fclass == "check" and hasattr(pack, "on_check_failure"):   # the lab definition may send the error back to the author
            handled = pack.on_check_failure(con, proj, task, reason or "", run_id)
        if handled == "requeued":
            con.execute("UPDATE tasks SET status='failed', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, "
                        "lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?", (f"check: {(reason or '')[:300]}", task["id"]))
            db.event(con, "fix_loop", task["project"], task=task["id"], run=run_id)
        elif handled == "paused":   # a planned pause: neither a failure nor a pass, and a new task goes on from the saved units
            con.execute("UPDATE runs SET outcome='paused', failure_class=NULL WHERE id=?", (run_id,))
            con.execute("UPDATE tasks SET status='cancelled', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, "
                        "lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?",
                        (f"planned pause, a new task goes on: {(reason or '')[:300]}", task["id"]))
        elif fclass:
            if handled == "hold":
                con.execute("UPDATE tasks SET check_retries=2 WHERE id=?", (task["id"],))   # no unchanged retry: hold now
                task = con.execute("SELECT * FROM tasks WHERE id=?", (task["id"],)).fetchone()   # settle_failure counts from the row
            settle_failure(con, task, fclass, reason, run_id, pack)
        if hasattr(pack, "after_run"):   # experiment pack: spend stop and infra stop after every trial
            pack.after_run(con, proj, task, run_id)
        if experts.of(pack):
            experts.changed(con, pack, proj)   # cards that came while this run worked
        code_at_end(con, run_id)
        con.execute("UPDATE runs SET ended=? WHERE id=?", (time.time(), run_id))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    cleanup_worktree(repo, run_id, branch)
    try:
        from . import langfuse_sync
        langfuse_sync.push(con, run_id)
    except Exception:
        pass
    return run_id


def run_problems(con, pack, proj, task, out, repo, wt, base, tt, canary_ok, frozen):
    """The core's checks, then the pack's. A worktree git cannot read is a fault of the run, not of the machine: the run is
    refused with its cost on record, it is not repeated as an infra failure."""
    problems = post_run_checks(repo, wt, base, tt, out, canary_ok, tools_used=bool(tt["tools"]), frozen=frozen)
    try:
        return problems + pack.check_output(con, proj, task, out, wt) + experts.check(con, pack, proj, task, out)
    except GitError as e:
        return problems + [f"the worktree cannot be read: {e}"]


def post_run_checks(repo, wt, base, tt, structured, canary_ok, tools_used, frozen=None):
    """@relation(SF-CORE-006, SF-BLD-004, scope=function)"""
    problems = []
    if tools_used and not canary_ok:
        problems.append("POLICY canary hook did not fire: settings or hooks did not load")
    if structured is None:
        problems.append("structured output missing")
    else:
        for key in tt["schema"].get("required", []):
            if key not in structured:
                problems.append(f"structured output lacks {key}")
    try:
        if planted := disarm(wt):   # before git looks at the worktree
            problems.append(f"POLICY the run left a git repository in the worktree (removed): {planted[:5]}")
        changed = recorded(wt, base)
    except (GitError, OSError) as e:
        return problems + [f"POLICY git cannot record the worktree: {e}"]
    for c in changed:
        if protected(c):
            problems.append(f"POLICY change to protected path {c}")
        elif c in (frozen or {}):
            problems.append(f"POLICY change to frozen file {c}")
        elif not any(seg_match(c, pat) for pat in tt["scope"]):
            problems.append(f"POLICY change outside write scope: {c}")
    for path, h in (frozen or {}).items():   # files this run changed (an owner commit before an amendment signature is not the run's)
        f = Path(wt) / path
        if path in changed and f.exists() and sha_file(f) != h:
            problems.append(f"POLICY frozen file {path} differs from its frozen hash")
    for c in changed:   # no link in a worktree may point at the data store or a signature file
        f = Path(wt) / c
        if f.is_symlink():
            problems.append(f"POLICY the run made a symbolic link: {c}")
        elif f.exists() and f.stat().st_nlink > 1:
            problems.append(f"POLICY the run made a hard link (link count {f.stat().st_nlink}): {c}")
    return problems


def merge(repo, wt, branch, base, run_id, con=None, expected=None, onto=None):
    """Commit the worktree, record the pending commit, then fast-forward main, or the reference `onto` of a team that takes work over later.
    The commit must change exactly the recorded files. Returns (ok, reason, commit).
    @relation(SF-CORE-006, scope=function)
    """
    try:
        recorded(wt, base)
        tree = git_text(wt, "write-tree", write="index").strip()
    except (GitError, OSError) as e:
        return False, f"commit failed: {str(e)[:200]}", None
    pending = base
    if tree != git(repo, "rev-parse", f"{base}^{{tree}}").stdout.strip():   # the commit is made in the main repo: no file of the worktree is read
        c = git(repo, "commit-tree", tree, "-p", base, "-m", f"run {run_id}", check=False)
        if c.returncode != 0:
            return False, f"commit failed: {c.stderr.strip()[:200]}", None
        pending = c.stdout.strip()
        if git(repo, "update-ref", f"refs/heads/{branch}", pending, base, check=False).returncode != 0:
            return False, "commit failed: the run's branch moved", None
    if expected is not None:
        diff = sorted(f for f in git(repo, "diff", "--name-only", base, pending).stdout.split("\n") if f)
        if diff != sorted(expected):
            return False, f"commit changes {diff[:5]}, the run recorded {sorted(expected)[:5]}", None
    if onto:
        moved = git(repo, "update-ref", onto, pending, base, check=False).returncode == 0
        return (True, None, pending) if moved else (False, f"{onto} moved during the run", None)
    if git(repo, "rev-parse", "HEAD").stdout.strip() != base:
        return False, "main moved during the run: merge was not fast-forward", None
    if git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip() == "HEAD":
        return False, "project repo is on a detached HEAD", None
    if con is not None and pending != base:
        con.execute("UPDATE runs SET pending_sha=? WHERE id=?", (pending, run_id))
    if git(repo, "merge", "--ff-only", "-q", branch, check=False).returncode != 0:
        return False, "fast-forward merge failed", None
    return True, None, pending


def settle_failure(con, task, fclass, reason, run_id=None, pack=None):
    pid = task["project"]
    if team_settles(con, pack, task, fclass, reason):
        return
    if fclass == "infra":
        n = (task["infra_retries"] if "infra_retries" in task.keys() and task["infra_retries"] else 0) + 1
        con.execute("UPDATE tasks SET infra_retries=? WHERE id=?", (n, task["id"]))
        status = "queued" if n <= 5 or "usage limit" in (reason or "") else "hold"
        if "usage limit" in (reason or ""):
            con.execute("UPDATE projects SET status='paused_limit' WHERE id=?", (pid,))
            db.event(con, "paused_usage_limit", pid, task=task["id"])
        con.execute("UPDATE tasks SET status=?, lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?", (status, reason, task["id"]))
    elif fclass == "budget":
        n = task["budget_retries"] + 1
        status = "queued" if n <= 1 else "hold"
        con.execute("UPDATE tasks SET status=?, budget_retries=?, lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?",
                    (status, n, reason, task["id"]))
    elif fclass == "check":
        n = task["check_retries"] + 1
        status = "queued" if n <= 2 else "hold"
        con.execute("UPDATE tasks SET status=?, check_retries=?, lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?",
                    (status, n, reason, task["id"]))
    else:
        status = "quarantine"
        con.execute("UPDATE tasks SET status='quarantine', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, lease_deadline=NULL, note=? WHERE id=?",
                    (reason, task["id"]))
    if status in ("hold", "quarantine"):
        points.hold(con, pack, task, reason or "no reason recorded", run_id, fclass)
        if pid != "meta" and fclass != "infra":   # a held meta-audit does not audit itself, infra holds are about no role
            from . import meta
            meta.trigger(con, "task_hold", pid, task["stage"], run_id, task=task["id"], failure_class=fclass)
    db.event(con, f"task_{status}", pid, task=task["id"], reason=reason)


def team_settles(con, pack, task, fclass, reason):
    """A team may say itself what a failed run means (hook on_failure). Then the task has failed for good. `fclass` "lost": its worker died."""
    pack = pack_for(con.execute("SELECT * FROM projects WHERE id=?", (task["project"],)).fetchone(), pack)
    if not hasattr(pack, "on_failure") or not pack.on_failure(con, task, fclass, reason or ""):
        return False
    con.execute("UPDATE tasks SET status='failed', lease_pid=NULL, lease_pgid=NULL, child_pid=NULL, child_pgid=NULL, lease_token=NULL, "
                "lease_deadline=NULL, note=? WHERE id=?", ((reason or "")[:300], task["id"]))
    db.event(con, "task_failed", task["project"], task=task["id"], reason=reason)
    return True


def tick(con, pack):
    """Project lifecycle step (spawn, advance). Its errors never stop a worker."""
    try:
        from . import lifecycle
        lifecycle.tick(con, pack)
    except Exception as e:
        if con.in_transaction:
            con.execute("ROLLBACK")
        db.event(con, "tick_error", None, error=f"{type(e).__name__}: {e}"[:300])


def spent_today(con):
    """Today's cost; runs with unknown cost count with their budget limit.

    @relation(SF-CORE-009, scope=function)
    """
    start = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
    tot = 0.0
    for r in con.execute("SELECT cost_usd, tooling, est_cost_usd FROM runs WHERE started>=?", (start,)):
        tot += r["cost_usd"] if r["cost_usd"] is not None else (json.loads(r["tooling"] or "{}").get("max_budget_usd")
                                                                 or r["est_cost_usd"] or 0)
    return tot


def work(con, pack, max_tasks=1, project=None, wait=False):
    floor = disk_floor()   # a bad value stops the worker here, before any lease
    db.event(con, "work_started", project, pid=os.getpid(), disk_floor=floor, code_loaded=code_loaded())
    reap(con)
    done = []
    while len(done) < max_tasks:
        if STOP.exists():
            break
        spent = spent_today(con)
        if spent >= DAILY_USD:
            db.event(con, "budget_cap", project, spent=round(spent, 2), cap=DAILY_USD)
            break
        try:
            tick(con, pack)
            t = lease_next(con, project, pack)
            if not t:
                busy = con.execute("SELECT 1 FROM tasks WHERE status='running' AND (? IS NULL OR project=?)", (project, project)).fetchone()
                waiting = con.execute("SELECT 1 FROM tasks WHERE status IN ('queued','ready') AND (? IS NULL OR project=?)", (project, project)).fetchone()
                own = con.execute("SELECT 1 FROM tasks WHERE status='running' AND lease_pid=? AND (? IS NULL OR project=?)",
                                  (os.getpid(), project, project)).fetchone()   # left by a heartbeat give-up of this worker
                if wait and busy and (waiting or own):
                    time.sleep(15)
                    reap(con)   # a task whose lease ran out is requeued here, not only at the next `factory work`
                    continue
                break
        except sqlite3.OperationalError:   # a ledger still locked (after a heartbeat give-up): a waiting worker tries again
            if con.in_transaction:
                con.execute("ROLLBACK")
            if not wait:
                raise
            time.sleep(15)
            continue
        try:
            done.append(run_task(con, pack, t))
        except Exception as e:  # a crash inside a run must not take the worker down
            rid = con.execute("SELECT id FROM runs WHERE task=? AND ended IS NULL ORDER BY started DESC LIMIT 1", (t["id"],)).fetchone()
            try:
                con.execute("ROLLBACK")
            except Exception:
                pass
            reason = f"runner exception: {type(e).__name__}: {str(e)[:200]}"
            run = con.execute("SELECT * FROM runs WHERE id=?", (rid[0],)).fetchone() if rid else None
            repo = Path(con.execute("SELECT repo FROM projects WHERE id=?", (t["project"],)).fetchone()["repo"])
            merged = bool(run and (run["merged"] or run_reached_main(repo, run)))
            if run:
                tip = git(repo, "rev-parse", "--verify", "-q", run["branch"] or "none", check=False).stdout.strip() or run["commit_sha"]
                con.execute("UPDATE runs SET outcome=?, failure_class='infra', reason=?, ended=?, merged=?, commit_sha=? WHERE id=?",
                            ("merged_unrecorded" if merged else "failed", reason, time.time(), int(merged),
                             tip if merged else run["commit_sha"], run["id"]))
            cur_t = con.execute("SELECT * FROM tasks WHERE id=?", (t["id"],)).fetchone()
            if merged and fenced(con, t, "UPDATE tasks SET status='hold', lease_pid=NULL, lease_pgid=NULL, lease_token=NULL, child_pid=NULL, child_pgid=NULL, note=? WHERE 1=1", (reason,)):
                points.hold(con, None, t, f"its commit reached main but the ledger write failed ({reason})", run["id"], "infra", merged=True)
            elif cur_t["lease_token"] == t["lease_token"]:
                settle_failure(con, cur_t, "infra", reason, rid[0] if rid else None)
            db.event(con, "runner_exception", t["project"], task=t["id"], reason=reason)
            done.append(rid[0] if rid else None)
        if code_sha() != code_loaded():   # a merge during the task: end here, the pilot loop starts a fresh worker
            db.event(con, "worker_ends", project, pid=os.getpid(), why="factory code changed on disk", code_loaded=code_loaded())
            break
    return done


def work_parallel(pack, max_tasks=50, project=None, timer=False):
    """One worker process per active project with waiting tasks, or only for the one project."""
    con = db.connect()
    tick(con, pack)
    projects = [r[0] for r in con.execute("SELECT DISTINCT t.project FROM tasks t JOIN projects p ON p.id=t.project "
                                          "WHERE t.status IN ('queued','ready') AND p.status='active' AND (? IS NULL OR t.project=?)", (project, project)) if not (timer and by_hand(con, r[0]))]
    procs = []
    t0 = time.time()
    for p in projects:
        log = open(db.STATE / f"worker-{p}.log", "a")
        procs.append((p, subprocess.Popen(["/usr/bin/python3", "-I", "-c",
            f"import sys; sys.path.insert(0, {str(CORE.parent.parent)!r}); from factory.cli import main; raise SystemExit(main(['work', '--project', {p!r}, '--max', '{max_tasks}', '--wait']))"],
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True)))
        db.event(con, "worker_started", p, pid=procs[-1][1].pid, disk_floor=disk_floor())
    for p, pr in procs:
        pr.wait()
    return con.execute("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task WHERE u.started>=? AND (? IS NULL OR t.project=?)", (t0, project, project)).fetchone()[0]
