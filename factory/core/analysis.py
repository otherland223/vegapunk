"""Analysis path: scripts written by agents, run by the runner in bubblewrap.

The environment is a pinned venv built once from the lab definition's lock file and mounted read-only.
Data parts are mounted read-only at /data/<dataset id>. A script writes only to /out: results.json
with named numbers, tables and figures from the plotting helper. The runner copies /out into a
read-only result store, hashes every file and registers every number with the hashes of its script,
environment and inputs. `reproduce` runs the scripts again and compares the numbers.
Checkpoints: an exploratory run_script or run_rederive run also gets one writable folder at /ckpt, keyed by
task type, project, script, lock and inputs, so a run killed by a restart resumes from its finished units. /ckpt is
never a result: nothing of it reaches the result store, and it is deleted after a registered success.
"""
import csv
import fcntl
import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import db

ENV_ROOT = db.STATE / "env"
RESULTS_ROOT = db.STATE / "results"
HELPER_DIR = Path(__file__).resolve().parent / "sandbox_lib"
PYTHON_PIN = "3.14.8"   # the patch release of the analysis environment: confirmatory runs need exactly this
HARNESS = HELPER_DIR / "confirm_harness.py"
CKPT_ROOT = RESULTS_ROOT / "ckpt"
CKPT_CAP = 4 << 30           # total cap of one checkpoint folder (owner default 4 GB)
CKPT_TOTAL_CAP = 16 << 30    # cap over all checkpoint folders: the oldest folder not in use goes first
CKPT_KEEP_STATUS = ("running", "hold", "quarantine", "queued", "ready")   # a folder of such a task is never deleted by the cap
REPRO_ROOT = RESULTS_ROOT / "repro"   # one folder per (project, result run) for `factory reproduce`, resumed on the next call
CKPT_KEEP_S = 14 * 86400     # a folder left by a failed run is kept this long after its last run
CKPT_POLL_S = 2.0            # how often a running sandbox's checkpoint folder is measured
CKPT_OVER = -125             # return code of a run stopped because its checkpoint folder went over the cap
BOOT = ("import sys; sys.path.insert(0, '/factorylib'); import runpy; "
        "runpy.run_path('/job/script.py', run_name='__main__')")


class AnalysisError(Exception):
    """The script or its results failed a check. The task fails with class 'check'."""


class EnvError(subprocess.SubprocessError):
    """The pinned environment could not be built on this machine: no fault of a script, so the task fails as 'infra'.
    The text says what is missing and what to run."""


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


# ---------------- pinned environment ----------------

def lock_python(lock):
    """The Python an environment asks for in its first line ("# python: 3.12"), else the pinned one."""
    m = re.match(r"# python: (3\.\d+(\.\d+)?)\s*$", Path(lock).read_text().split("\n", 1)[0])
    return m.group(1) if m else PYTHON_PIN


def fits(version, pin):
    """Whether an interpreter's version is the one asked for: a full pin exactly, "3.12" any patch release of 3.12."""
    return version == pin or (pin.count(".") == 1 and str(version).startswith(pin + "."))


_UV_PY_DIR = None

PROBE = "import json, sys; print(json.dumps([sys.version.split()[0], sys.base_prefix, sys.version]))"


def uv_python_dir():
    """The folder of uv-managed interpreters (asked once)."""
    global _UV_PY_DIR
    if _UV_PY_DIR is None:
        if not shutil.which("uv"):
            raise EnvError("the analysis environment needs `uv`, and there is none on the PATH")
        _UV_PY_DIR = Path(subprocess.run(["uv", "--no-config", "python", "dir"], capture_output=True, text=True,
                                         check=True, timeout=30).stdout.strip()).resolve()
    return _UV_PY_DIR


def probe(venv):
    """(version, interpreter home, full build) of a venv's interpreter, or None when it does not answer."""
    try:
        r = subprocess.run([str(Path(venv) / "bin" / "python"), "-I", "-c", PROBE],
                           capture_output=True, text=True, timeout=30)
        v, home, build = json.loads(r.stdout)
        return (v, home, build) if r.returncode == 0 else None
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        return None


def read_ready(ok):
    """The record of a built environment, or {} when it is missing or unreadable (then it is rebuilt)."""
    try:
        info = json.loads(Path(ok).read_text())
    except (OSError, ValueError):
        return {}
    return info if isinstance(info, dict) else {}


def env_valid(info, pin=PYTHON_PIN):
    """Why a built environment can no longer be used, or "" when it can.

    The venv must run exactly the pinned Python (PYTHON_PIN, or what the lock file asks for) from a uv-managed interpreter home. A venv on the system Python changes
    version with every system update and still claims the old one (seen: 3.14.8 recorded, 3.14.10
    running), so such a venv is rebuilt on a uv-managed interpreter that no update changes.
    """
    home = info.get("python_home")
    if not home:
        return "no interpreter home recorded"
    if not fits(info.get("python"), pin):
        return f"built for {info.get('python')!r}, pinned {pin}"
    if not Path(home).resolve().is_relative_to(uv_python_dir()):
        return f"interpreter home {home} is not a uv-managed Python (under {uv_python_dir()})"
    got = probe(info.get("venv") or "/nonexistent")
    if not got or got[:2] != (info["python"], home):
        return f"interpreter of {info.get('venv')} reports {got and got[:2]!r}, pinned {pin} at {home}"
    return ""


def no_pin(pin):
    return f"pinned Python {pin} not available: run `uv python install {pin}`, then `factory env`"


def _uv(what, *argv, timeout, **kw):
    """One uv command for the environment. A failure says what is wrong and what uv said, not only an exit code."""
    try:
        r = subprocess.run(["uv", "--no-config", *argv], capture_output=True, text=True, timeout=timeout, **kw)
    except FileNotFoundError:
        raise EnvError("the analysis environment needs `uv`, and there is none on the PATH")
    if r.returncode != 0:
        raise EnvError(f"{what} ({r.stderr.strip()[-600:]})")


def ensure_env(lock):
    """Build the venv for a lock file once (under a file lock), return its description.

    A built venv that fails env_valid is replaced by a new one in a new folder; the old folder is never changed
    under a running sandbox, and a failed build leaves the old record and folder as they were. `factory env`
    removes folders the record no longer names (prune_envs)."""
    lock = Path(lock)
    lsha = sha_file(lock)[:16]
    root = ENV_ROOT / lsha
    ok = root / "ready.json"
    pin = lock_python(lock)
    info = read_ready(ok)
    if info and not env_valid(info, pin):
        return info
    root.mkdir(parents=True, exist_ok=True)
    with open(root / ".lock", "w") as lf:
        fcntl.flock(lf, fcntl.LOCK_EX)
        info = read_ready(ok)
        if info and not env_valid(info, pin):
            return info
        venv = root / f"venv-{time.time_ns()}"
        try:
            # only-managed: never the system Python, whose version a system update changes under the venv;
            # --no-config: no uv.toml of the caller changes the build
            _uv(no_pin(pin), "venv", "-q", "--python-preference", "only-managed", "--python", pin, str(venv), timeout=600)
            _uv(f"the packages of {lock} do not install", "pip", "install", "-q", "--require-hashes", "-r", str(lock), timeout=1800,
                env=dict(os.environ, VIRTUAL_ENV=str(venv)))
            got = probe(venv)
            if not got:
                raise EnvError(f"the new venv {venv} does not answer")
            bw = subprocess.run(["bwrap", "--version"], capture_output=True, text=True).stdout.strip()
            new = {"lock_sha": lsha, "venv": str(venv), "python": got[0], "python_home": got[1],
                   "python_build": got[2], "bwrap": bw, "built": time.time()}
            why = env_valid(new, pin)
            if why:
                raise EnvError(f"analysis environment {venv}: {why}")
        except BaseException:
            shutil.rmtree(venv, ignore_errors=True)
            raise
        tmp = root / "ready.json.tmp"
        tmp.write_text(json.dumps(new))
        os.replace(tmp, ok)
        return new


def prune_envs(lock):
    """Remove the venv folders of a lock that its record does not name (owner command `factory env`, run when idle)."""
    root = ENV_ROOT / sha_file(Path(lock))[:16]
    keep = read_ready(root / "ready.json").get("venv")
    gone = []
    for d in sorted(root.glob("venv*")):
        if d.is_dir() and str(d) != keep:
            shutil.rmtree(d, ignore_errors=True)
            gone.append(d.name)
    return gone


# ---------------- one sandboxed script run ----------------

def user_processes():
    """Processes and threads of this user now (RLIMIT_NPROC counts all of them, not only the sandbox's)."""
    uid, n = os.getuid(), 0
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                if d.stat().st_uid == uid:
                    n += sum(1 for _ in (d / "task").iterdir())
            except OSError:
                pass
    return n


# ---------------- checkpoint folders ----------------

def ckpt_key(task_type, project, script_sha, lock_sha, inputs, budget):
    """The key of a checkpoint folder: a changed script, environment, input, helper library or sandbox budget (a script
    may size its units from FACTORY_SANDBOX_S) gets a new, empty folder, and the analyst's run and the critic's run
    never share one (the task type is part of the key)."""
    if task_type not in ("run_script", "run_rederive"):
        raise ValueError(f"no checkpoint folder for task type {task_type!r}")
    helper = sha_file(HELPER_DIR / "factoryplot.py")
    if any(str(k).endswith("/signals/") for k in (inputs or {})):   # only with recordings: other folders keep their key
        helper = [helper, sha_file(HELPER_DIR / "signals.py")]
    return sha_bytes(json.dumps([task_type, project, script_sha, lock_sha, inputs, int(budget), helper], sort_keys=True).encode())[:32]


def ckpt_dir(key, task_type=None, project=None, run=None):
    """The host folder bound at /ckpt for this key, made if needed. Its meta file sits next to it, out of the
    sandbox's reach, and records the last run that used it (the 14 day rule counts from there) and each run with its
    wall seconds (`run` writes them while the sandbox runs), so reproduce gets the time of all runs of the key."""
    root = CKPT_ROOT / key
    meta = root / "meta.json"
    if not meta.exists():   # a fresh key: no unit of any earlier run
        shutil.rmtree(root / "ckpt", ignore_errors=True)
    (root / "ckpt").mkdir(parents=True, exist_ok=True, mode=0o700)
    clear_stale(root / "ckpt")
    fresh = {"key": key, "task_type": task_type, "project": project, "created": time.time()}
    try:
        m = json.loads(meta.read_text()) if meta.exists() else fresh
        if not isinstance(m, dict):
            raise ValueError("meta is not an object")
    except (OSError, ValueError):   # cut by a power loss: rebuilt with no run list, the units stay
        m = dict(fresh, rebuilt=time.time())
    m["last_run"] = time.time()
    if run:
        m.setdefault("runs", []).append({"run": run, "seconds": 0.0})
    _write_meta(meta, m)
    return root / "ckpt"


def clear_stale(folder):
    """Before a run of a key (no run of it is alive then): half-written units and the unit name markers of earlier
    runs go. A resume uses the names again, and old markers would count toward the folder's cap."""
    for f in Path(folder).glob(".tmp-*"):
        f.unlink(missing_ok=True)
    shutil.rmtree(Path(folder) / ".units", ignore_errors=True)


def _write_meta(meta, m):
    tmp = meta.with_name(meta.name + ".tmp")
    with open(tmp, "w") as f:
        f.write(json.dumps(m))
        f.flush()
        os.fsync(f.fileno())   # a power cut leaves the old file or the new one, never an empty one
    os.replace(tmp, meta)


def ckpt_seconds(key):
    """Wall seconds of all runs that used this key's folder (killed, resumed and the last one), or None."""
    try:
        runs = json.loads((CKPT_ROOT / key / "meta.json").read_text()).get("runs")
    except (OSError, ValueError):
        return None
    return round(sum(float(r.get("seconds") or 0) for r in runs), 2) if runs else None


def _account(meta, seconds):
    """Write the wall seconds of the current run (the newest entry ckpt_dir made) into the folder's meta file."""
    try:
        m = json.loads(Path(meta).read_text())
        if m.get("runs"):
            m["runs"][-1]["seconds"] = round(seconds, 2)
            _write_meta(Path(meta), m)
    except (OSError, ValueError):
        pass   # accounting only: a missing meta file never fails a run


def drop_ckpt(key):
    """Delete a checkpoint folder (after a registered success)."""
    if key and len(key) == 32 and all(c in "0123456789abcdef" for c in key):
        shutil.rmtree(CKPT_ROOT / key, ignore_errors=True)


def prune_ckpt(now=None):
    """Delete checkpoint folders whose last run is older than CKPT_KEEP_S (a failed run that nobody resumed), and
    reproduce folders older than that (a killed reproduction nobody repeated)."""
    now = now or time.time()
    gone = []
    for d in REPRO_ROOT.iterdir() if REPRO_ROOT.exists() else []:
        if now - d.stat().st_mtime > CKPT_KEEP_S:
            shutil.rmtree(d, ignore_errors=True)
            gone.append(f"repro/{d.name}")
    if not CKPT_ROOT.exists():
        return gone
    for d in CKPT_ROOT.iterdir():
        try:
            last = json.loads((d / "meta.json").read_text()).get("last_run") or d.stat().st_mtime
        except (OSError, ValueError):
            last = d.stat().st_mtime
        if now - last > CKPT_KEEP_S:
            shutil.rmtree(d, ignore_errors=True)
            gone.append(d.name)
    return gone


def cap_ckpt(con, cap=None):
    """Keep all checkpoint folders together under CKPT_TOTAL_CAP: delete the oldest folders (by last run) first, and
    never a folder whose runs belong to a running, held or waiting task, nor one of a project that has any task
    in such a state (a fix round after a failed check reruns the same key). Returns the deleted keys."""
    cap = CKPT_TOTAL_CAP if cap is None else int(cap)
    if not CKPT_ROOT.exists():
        return []
    folders = []
    for d in CKPT_ROOT.iterdir():
        try:
            m = json.loads((d / "meta.json").read_text())
        except (OSError, ValueError):
            m = {}
        folders.append((m.get("last_run") or d.stat().st_mtime, d, m))
    sizes = {d: ckpt_usage(d) for _, d, _ in folders}
    total = sum(sizes.values())
    keep = "(" + ",".join("?" * len(CKPT_KEEP_STATUS)) + ")"
    gone = []
    for _, d, m in sorted(folders, key=lambda x: x[0]):
        if total <= cap:
            break
        runs = [r["run"] for r in m.get("runs") or [] if r.get("run")]
        marks = ",".join("?" * len(runs))
        busy = runs and con.execute(f"SELECT 1 FROM runs u JOIN tasks t ON t.id=u.task WHERE u.id IN ({marks}) "
                                    f"AND t.status IN {keep}", (*runs, *CKPT_KEEP_STATUS)).fetchone()
        projects = {m.get("project")} | ({r[0] for r in con.execute(f"SELECT DISTINCT t.project FROM runs u JOIN tasks t ON t.id=u.task "
                                                                       f"WHERE u.id IN ({marks})", runs)} if runs else set())
        projects.discard(None)
        busy = busy or any(con.execute(f"SELECT 1 FROM tasks WHERE project=? AND status IN {keep}", (pr, *CKPT_KEEP_STATUS)).fetchone()
                           for pr in projects)
        if busy:
            continue
        shutil.rmtree(d, ignore_errors=True)
        total -= sizes[d]
        gone.append(d.name)
    last = con.execute("SELECT created FROM events WHERE kind='ckpt_cap' AND body LIKE '%\"deleted\": []%' "
                       "AND body LIKE '%\"over\": true%' ORDER BY id DESC LIMIT 1").fetchone()   # the last "nothing deletable" event
    if gone or (total > cap and (not last or last["created"] < time.time() - 3600)):   # over=True at most once an hour
        db.event(con, "ckpt_cap", None, deleted=gone, cap=cap, total_after=total, over=total > cap)
    return gone


def ckpt_usage(folder):
    """Bytes a checkpoint folder holds: each entry counts with its size, its allocated blocks or 4 KB, whichever is
    largest, so neither sparse files nor many empty files get round the cap."""
    total = 0
    for root, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            try:
                st = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            total += max(st.st_size, st.st_blocks * 512, 4096)
    return total


def run(script, mounts, out_dir, env_info, vocabulary=None, timeout=1800, mem_mb=8192, extra=None, logs_to=None,
        ckpt=None, ckpt_cap=None, meta=None, fsize=1 << 30, tmp_bytes=1 << 30):
    """Run one script. mounts: {name: host dir} mounted read-only at /data/<name>. Returns the run report.
    extra: {sandbox path: host file} more read-only files (the confirm harness under /job, the analyst's checking files under /data/analyst_out). logs_to: a directory
    that keeps the full stdout and stderr (confirm runs: for the owner only). ckpt: a host folder bound writable at
    /ckpt (FACTORY_CKPT=/ckpt), measured every CKPT_POLL_S: over ckpt_cap bytes the run is stopped and fails.
    FACTORY_CKPT_RUN names this sandbox run for the unit name markers of factoryplot (one name, one unit, across all
    processes of the run). meta: the folder's meta file, which gets this run's wall seconds while it runs.
    Limits: memory, 512 more processes than the user has now, fsize bytes per written file and tmp_bytes of /tmp
    (1 GB each by default, a reader's convert gets 4 GB and 2 GB), output to files."""
    out_dir = Path(out_dir)
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    logs = out_dir.parent / (out_dir.name + ".logs")
    shutil.rmtree(logs, ignore_errors=True)
    logs.mkdir(parents=True)
    venv = env_info["venv"]
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--size", str(int(tmp_bytes)), "--tmpfs", "/tmp",
           "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
           "--setenv", "HOME", "/tmp", "--setenv", "MPLBACKEND", "Agg", "--setenv", "MPLCONFIGDIR", "/tmp/mpl",
           "--setenv", "FACTORY_SANDBOX_S", str(int(timeout)),   # the script plans its work against this wall budget
           "--ro-bind", venv, venv, "--ro-bind", env_info["python_home"], env_info["python_home"],
           "--ro-bind", str(HELPER_DIR), "/factorylib",
           "--ro-bind", str(Path(script).resolve()), "/job/script.py", "--bind", str(out_dir.resolve()), "/out", "--chdir", "/job"]
    if vocabulary and Path(vocabulary).exists():
        cmd += ["--ro-bind", str(Path(vocabulary).resolve()), "/job/vocabulary.csv"]
    cap = CKPT_CAP if ckpt_cap is None else int(ckpt_cap)
    if ckpt is not None:   # the only writable place besides /out; the file size limit below applies here too
        ckpt = Path(ckpt).resolve()
        import secrets
        cmd += ["--bind", str(ckpt), "/ckpt", "--setenv", "FACTORY_CKPT", "/ckpt", "--setenv", "FACTORY_CKPT_RUN", secrets.token_hex(8)]
    for dst, src in sorted((extra or {}).items()):
        cmd += ["--ro-bind", str(Path(src).resolve()), dst]
    for name, host in sorted(mounts.items()):
        cmd += ["--ro-bind", str(Path(host).resolve()), f"/data/{name}"]
    cmd += ["/usr/bin/prlimit", f"--as={mem_mb * 1024 * 1024}", f"--nproc={user_processes() + 512}", f"--fsize={int(fsize)}",
            "--", f"{venv}/bin/python", "-I", "-c", BOOT]
    t0 = time.time()
    at_start = sum(1 for p in ckpt.iterdir() if not p.name.startswith(".")) if ckpt is not None else None   # units, not markers
    over = timed_out = False
    accounted = t0
    with open(logs / "stdout.txt", "wb") as fo, open(logs / "stderr.txt", "wb") as fe:
        proc = subprocess.Popen(cmd, stdout=fo, stderr=fe, stdin=subprocess.DEVNULL)
        try:
            while True:
                try:
                    rc = proc.wait(timeout=max(0.05, min(CKPT_POLL_S if ckpt is not None else timeout, t0 + timeout - time.time())))
                    break
                except subprocess.TimeoutExpired:
                    pass
                if meta and time.time() - accounted >= 10:   # a killed run keeps the seconds it had until about 10 s before
                    accounted = time.time()
                    _account(meta, accounted - t0)
                if ckpt is not None and ckpt_usage(ckpt) > cap:
                    over = True
                elif time.time() < t0 + timeout:
                    continue
                proc.kill()   # bwrap dies, and with it the sandbox (--die-with-parent)
                proc.wait()
                rc = CKPT_OVER if over else -9
                timed_out = not over   # set here, not read from the exit code: an outside kill is not a timeout
                break
        except BaseException:
            proc.kill()
            proc.wait()
            raise
    if ckpt is not None and rc != CKPT_OVER and ckpt_usage(ckpt) > cap:   # written in the last moments of the run
        over, rc = True, CKPT_OVER
    recordings = sorted((p.name for h in mounts.values() if (Path(h) / "signals").is_dir() for p in (Path(h) / "signals").iterdir()), key=len, reverse=True)

    def tail(f, n=20000):
        with open(f, "rb") as h:
            h.seek(max(0, os.path.getsize(f) - n))
            text = h.read().decode("utf-8", "replace")
        for r in recordings:   # a name of a recording holds a person id
            text = text.replace(r, "<recording>")
        return text
    se = tail(logs / "stderr.txt") + (f"\ntimeout after {timeout} s" if timed_out else "")
    if over:
        se += f"\ncheckpoint folder /ckpt is over its cap of {cap} bytes: the run was stopped (write less state per unit)"
    rep = {"returncode": rc, "stdout": tail(logs / "stdout.txt"), "stderr": se, "seconds": round(time.time() - t0, 2)}
    if meta:
        _account(meta, rep["seconds"])
    if ckpt is not None:
        rep["ckpt_files_at_start"] = at_start
    rep["timed_out"] = timed_out
    if logs_to:
        Path(logs_to).mkdir(parents=True, exist_ok=True)
        for f in ("stdout.txt", "stderr.txt"):
            shutil.copyfile(logs / f, Path(logs_to) / f)
    shutil.rmtree(logs, ignore_errors=True)
    return rep


def run_harness(main_py, mounts, out_dir, env_info, config, simulate_py=None, vocabulary=None, logs_to=None, timeout=1800):
    """Run the factory's confirm harness: config["mode"] "real" runs analyse('/data') of main_py on the mounts, "generate"
    runs generate() of simulate_py (and has no main.py). The config file is the same for every real-mode call."""
    out_dir = Path(out_dir)
    cfg = out_dir.parent / (out_dir.name + ".harness.json")
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps(config))
    extra = {"/job/harness.json": cfg}
    if main_py:
        extra["/job/main.py"] = main_py
    if simulate_py:
        extra["/job/simulate.py"] = simulate_py
    try:
        return run(HARNESS, mounts, out_dir, env_info, vocabulary=vocabulary, timeout=timeout, extra=extra, logs_to=logs_to)
    finally:
        cfg.unlink(missing_ok=True)


def harness_call(main_py, tables, env_info, vocabulary=None, timeout=1800, logs_to=None):
    """One real-mode harness run of analyse('/data'). tables: {dataset id: {file name: host path}}, copied into a fresh
    directory with a random name and mounted at /data/<dataset id>. The real run on the confirmation part and every
    simulated dataset go through here, so the sandbox looks the same to the script in both. Returns
    (report, out dir, data dir); the caller removes both dirs."""
    import secrets
    base = RESULTS_ROOT / "tmp"
    data, out = base / secrets.token_hex(8), base / secrets.token_hex(8)
    for ds, files in tables.items():
        (data / ds).mkdir(parents=True)
        for name, src in files.items():
            shutil.copyfile(src, data / ds / name)
    rep = run_harness(main_py, {ds: data / ds for ds in tables}, out, env_info, {"mode": "real"}, vocabulary=vocabulary,
                      logs_to=logs_to, timeout=timeout)
    return rep, out, data


# Library errors a confirm run may name to agents. Anything else is "other error": the class name and the exit code
# of a script on the confirmation part are a channel for its values, so only fixed names leave it.
LIBRARY_ERRORS = {"numpy.linalg.LinAlgError", "numpy.exceptions.AxisError", "pandas.errors.ParserError", "pandas.errors.EmptyDataError",
                  "pandas.errors.IntCastingNaNError", "statsmodels.tools.sm_exceptions.PerfectSeparationError",
                  "scipy.linalg.LinAlgError", "patsy.PatsyError"}


def error_class(stderr):
    """The exception class of the last traceback in stderr, if it is a builtin exception or a listed library error.
    Read only from the line after a 'Traceback (most recent call last):' block, nothing of its message."""
    import builtins
    lines = (stderr or "").splitlines()
    starts = [i for i, l in enumerate(lines) if l.startswith("Traceback (most recent call last):")]
    if not starts:
        return "other error"
    for l in lines[starts[-1] + 1:]:
        if l and not l[0].isspace():   # the first unindented line after the frames is the exception line
            name = l.split(":", 1)[0].strip()
            b = getattr(builtins, name, None)
            if isinstance(b, type) and issubclass(b, BaseException) or name in LIBRARY_ERRORS:
                return name
            return "other error"
    return "other error"


def exit_word(rc):
    """The exit code as agents may see it: 'zero', 'nonzero' or 'timeout'."""
    return "timeout" if rc == -9 else ("zero" if rc == 0 else "nonzero")


MAX_OUT_FILES, MAX_OUT_BYTES = 2000, 500 * 1024 * 1024


def check_out_tree(out_dir, max_files=None, max_bytes=None):
    """/out may hold only regular files and directories, within the caps (per call: a reader's convert has larger
    ones). Links, FIFOs, devices and sockets fail."""
    max_files = MAX_OUT_FILES if max_files is None else max_files
    max_bytes = MAX_OUT_BYTES if max_bytes is None else max_bytes
    import stat
    n = total = 0
    for root, dirs, files in os.walk(out_dir, followlinks=False):
        for name in dirs + files:
            p = os.path.join(root, name)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                raise AnalysisError(f"/out holds a link: {os.path.relpath(p, out_dir)}")
            if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                raise AnalysisError(f"/out holds a file that is not a regular file: {os.path.relpath(p, out_dir)}")
            if stat.S_ISREG(st.st_mode):
                n += 1
                total += st.st_size
    if n > max_files or total > max_bytes:
        raise AnalysisError(f"/out is too large: {n} files, {total} bytes (caps {max_files} files, {max_bytes} bytes)")


NAME = __import__("re").compile(r"[A-Za-z0-9_.]{1,120}")


def read_results(out_dir, vocabulary=None):
    """Check /out and its results.json and figures. Returns (numbers, figures, files with hashes).
    A tolerance written by the script is ignored: tolerances come from the plan."""
    try:
        return _read_results(Path(out_dir), vocabulary)
    except AnalysisError:
        raise
    except (ValueError, TypeError, KeyError, AttributeError, OSError, csv.Error) as e:   # every parse problem is a check failure
        raise AnalysisError(f"results cannot be read: {type(e).__name__}: {e}")


def _read_results(out_dir, vocabulary):
    check_out_tree(out_dir)
    rf = out_dir / "results.json"
    if not rf.exists():
        raise AnalysisError("the script wrote no /out/results.json")
    fd = os.open(rf, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd) as f:
        try:
            res = json.loads(f.read())
        except json.JSONDecodeError as e:
            raise AnalysisError(f"results.json is not JSON: {e}")
    numbers = {}
    for name, v in (res.get("numbers") or {}).items():
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise AnalysisError(f"number name {name!r} must be ASCII letters, digits, _ and .")
        if isinstance(v, dict) and "value" not in v:
            raise AnalysisError(f"number {name} has no value")
        val = v.get("value") if isinstance(v, dict) else v
        flagged = isinstance(v, dict) and v.get("not_estimable") is True
        if val is None or (isinstance(val, float) and math.isnan(val)):   # not estimable: null, or NaN from an older script
            numbers[name] = {"value": None, "not_estimable": True}
        elif flagged:
            raise AnalysisError(f"number {name} is flagged not estimable but has the value {val!r}")
        elif not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(val):
            raise AnalysisError(f"number {name} is not a finite number and not 'not estimable' (NaN or None): {val!r}")
        else:
            numbers[name] = {"value": float(val)}
        if isinstance(v, dict) and v.get("measurement") is True:   # a timing: reproduce reports it and does not compare it
            numbers[name]["measurement"] = True
    if not numbers:
        raise AnalysisError("results.json names no number")
    vocab = set()
    if vocabulary and Path(vocabulary).exists():
        # a quoted label may hold a comma, for example "corr(F+, F-)"
        rows = csv.reader(io.StringIO(Path(vocabulary).read_text(encoding="utf-8-sig")))
        next(rows, None)   # the header row
        vocab = {r[0].strip() for r in rows if r and r[0].strip()}
    figures = []
    fdir = out_dir / "figures"
    pngs = {p.stem for p in fdir.glob("*.png")} if fdir.exists() else set()
    metas = {p.stem for p in fdir.glob("*.json")} if fdir.exists() else set()
    if pngs - metas:
        raise AnalysisError(f"figures without the helper's facts (use factoryplot.figure): {sorted(pngs - metas)[:5]}")
    for stem in sorted(metas):
        m = json.loads((fdir / f"{stem}.json").read_text())
        unknown = [l for l in m.get("labels", []) if l not in vocab]
        if unknown:
            raise AnalysisError(f"figure {stem}: labels not in the vocabulary file: {unknown[:5]}")
        ref = m.get("n_inferential")
        if not isinstance(ref, str) or ref not in numbers:
            raise AnalysisError(f"figure {stem}: n_inferential must name a number in results.json, got {ref!r}")
        if numbers[ref]["value"] is None:
            raise AnalysisError(f"figure {stem}: the inferential n {ref} is not estimable: n_inferential must name a finite number")
        if numbers[ref]["value"] != m.get("n_plotted"):
            raise AnalysisError(f"figure {stem}: plotted n {m.get('n_plotted')} differs from the inferential n {numbers[ref]['value']} ({ref})")
        figures.append(m)
    files = {str(p.relative_to(out_dir)): sha_file(p) for p in sorted(out_dir.rglob("*")) if p.is_file()}
    return numbers, figures, files


def store(run_id, out_dir, script, vocabulary=None):
    """Copy the outputs, the script and the vocabulary file into the read-only result store."""
    dst = RESULTS_ROOT / run_id
    if dst.exists():
        raise AnalysisError(f"result store {dst} exists already")
    check_out_tree(out_dir)
    shutil.copytree(out_dir, dst / "out", symlinks=True)
    shutil.copyfile(script, dst / "script.py")   # for a confirm run: the signed analysis/main.py the harness ran
    if vocabulary and Path(vocabulary).exists():
        shutil.copyfile(vocabulary, dst / "vocabulary.csv")
    from .data import make_read_only
    make_read_only(dst)
    return dst


DEFAULT_REL = 1e-6   # the default for a number with no plan tolerance, was 1e-9
ABS_FLOOR = 1e-9     # the old floor: numbers smaller than this in size count as zero
REPRODUCE_REL = 1e-9  # a reproduction is the same script on the same inputs, so the looser default does not apply
COMPARISON_RULE = ("plan tolerance if the plan gives one, else whole-number counts exactly and other numbers "
                   "within relative 1e-6 with an absolute floor of 1e-9")


def shown(v):
    """A number as a comparison or report text shows it: None is a number the data cannot estimate."""
    return "not estimable" if v is None else repr(v)


def compare(claimed, derived, tolerances=None, rel=DEFAULT_REL):
    """Compare numbers by name. A number the plan gives a tolerance for (absolute, set before data, 0 included) is
    compared with exactly that tolerance. Any other number with relative rel and an absolute floor of ABS_FLOOR.
    Tolerances written by a script are never used. Each row names its rule: "plan" or "default rel <rel>".
    A not estimable number (value None) matches only a not estimable number, with the rule "not estimable"."""
    rows = []
    tolerances = tolerances or {}
    for name, c in sorted(claimed.items()):
        d = derived.get(name)
        if d is None:
            rows.append({"name": name, "claimed": c["value"], "derived": None, "match": False, "why": "not derived"})
            continue
        if c["value"] is None or d["value"] is None:   # not estimable: equal only to not estimable
            ok = c["value"] is None and d["value"] is None
            rows.append({"name": name, "claimed": c["value"], "derived": d["value"], "match": ok, "rule": "not estimable",
                         "why": "both not estimable" if ok else f"{shown(c['value'])} vs {shown(d['value'])}"})
            continue
        planned = tolerances.get(name) is not None
        counts = all(float(x).is_integer() and abs(x) >= 1 for x in (c["value"], d["value"]))
        tol = float(tolerances[name]) if planned else (0.0 if counts else max(rel * abs(c["value"]), ABS_FLOOR))   # counts match exactly
        ok = abs(c["value"] - d["value"]) <= tol
        rows.append({"name": name, "claimed": c["value"], "derived": d["value"], "tolerance": tol, "match": ok,
                     "rule": "plan" if planned else ("default exact (counts)" if counts else f"default rel {rel:g}")})
    return rows


def input_hashes(mounts):
    """sha256 of every file mounted for a run, by mount and relative path. The folder of raw recordings is one entry:
    its file names hold person ids, and these hashes stand in records."""
    out = {}
    for name, host in sorted(mounts.items()):
        rec = Path(host) / "signals"
        if rec.is_dir():
            out[f"{name}/signals/"] = sha_bytes(json.dumps({p.name: sha_file(p) for p in sorted(rec.iterdir())}).encode())
        for p in sorted(Path(host).rglob("*")):
            if p.is_file() and p.parent != rec:
                out[f"{name}/{p.relative_to(host)}"] = sha_file(p)
    return out


REPRO_SLACK = 1.5      # reproduce timeout: the wall seconds of all runs of the checkpoint key times this,
REPRO_EXTRA_S = 900    # plus this


def repro_key(project, run, env, inputs):
    """The reproduce folder of one result run in this environment: a changed lock, python or input gets another folder,
    so units computed in another environment are never read back."""
    return sha_bytes(json.dumps([project, run, env["lock_sha"], env["python"], inputs], sort_keys=True).encode())[:32]


def repro_timeout(body):
    """The timeout of one reproduction: the wall seconds of all runs that shared the result's checkpoint key (a resumed
    result counts its killed runs too), times 1.5, plus 15 minutes. A result without that sum counts its own seconds."""
    total = body.get("ckpt_seconds")
    if total is None:
        total = body.get("seconds") or 0
    return int(math.ceil(float(total) * REPRO_SLACK + REPRO_EXTRA_S))


def measurement_names(con, project):
    """The numbers of a project that `factory measurements` recorded as measurements (a timing, not a computation on
    the data): for a registry from before the results helper had the `measurement` flag. Reproduce reports them and
    does not compare them."""
    names = set()
    for r in con.execute("SELECT body FROM records WHERE project=? AND kind='reproduce_measurements' AND writer='runner'", (project,)):
        names |= set(json.loads(r["body"]).get("names") or [])
    return names


def grant_pilot_units(con, project, run, record_id, mount):
    """The pilot_units of the access grant that a result run used, for a result record from before its mounts kept
    the field: the access record in the run's context records, else the newest access record before the result."""
    ctx = con.execute("SELECT context_records FROM runs WHERE id=?", (run,)).fetchone()
    ids = [int(x) for x in json.loads(ctx["context_records"] or "[]")] if ctx and ctx["context_records"] else []
    acc = None
    if ids:
        acc = con.execute(f"SELECT id, body FROM records WHERE project=? AND kind='access' AND writer='runner' AND id IN ({','.join('?' * len(ids))}) "
                          "ORDER BY id DESC LIMIT 1", (project, *ids)).fetchone()
    if acc is None:
        acc = con.execute("SELECT id, body FROM records WHERE project=? AND kind='access' AND writer='runner' AND id<? ORDER BY id DESC LIMIT 1",
                          (project, record_id)).fetchone()
    if acc is None:
        return None, None
    for g in json.loads(acc["body"]).get("grants") or []:
        if g.get("id") == mount["id"] and g.get("key") == mount["key"]:
            return g.get("pilot_units"), acc["id"]
    return None, acc["id"]


def reproduce(con, project, lock, timeout=None):
    """Run every registered analysis script of a project again from its stored copy, on the same data parts (the same
    pilot view included), and compare each number with the registry, and the environment and input hashes with the
    run record. A changed lock, python or input is no reproduction: it is reported and no number is compared. Every
    number is compared at REPRODUCE_REL with the absolute floor ABS_FLOOR (counts exactly), never with a plan
    tolerance: those are for a second implementation, a reproduction is the same script on the same inputs. A number
    flagged as a measurement (factoryplot.results(measurements=...), or `factory measurements` for an older registry)
    is reported and not compared.
    Each result run gets one folder on disk, REPRO_ROOT/<key of project, run, lock, python and inputs>, with `out` and
    `ckpt`: a reproduction that is killed (a restart, Ctrl-C) resumes from its finished units on the next call. The
    folder is deleted after every run that finished (match or not), timed out or went over the cap. It never uses the run's own checkpoint folder. A confirm run gets no /ckpt.
    timeout: None gives each result repro_timeout(), a number overrides it for all (tests). Returns (all_match, rows)."""
    from .data import part_path
    env = ensure_env(lock)
    rows, ok = [], True
    recorded = measurement_names(con, project)
    for r in con.execute("SELECT id, run, body FROM records WHERE project=? AND kind='result' AND writer='runner' ORDER BY id", (project,)):
        b = json.loads(r["body"])
        stored = RESULTS_ROOT / r["run"] if (RESULTS_ROOT / r["run"]).is_dir() else Path(b["store"])   # a restore into another state
        script = stored / "script.py"
        if sha_file(script) != b["script_sha"]:
            rows.append({"run": r["run"], "name": "*", "match": False, "why": "stored script differs from its hash"})
            ok = False
            continue
        notes = []
        try:   # a confirm mount goes through release_confirm again, logged as a reproduction
            mounts = {}
            for m in b["mounts"]:
                pilot = m.get("pilot_units")
                if "pilot_units" not in m and m["part"] == "explore":   # a record from before its mounts kept the field
                    pilot, acc = grant_pilot_units(con, project, r["run"], r["id"], m)
                    if pilot:
                        notes.append({"run": r["run"], "name": f"note:pilot_units:{m['id']}", "match": True, "note": True,
                                      "why": f"pilot_units {pilot} taken from access record {acc}: the result record does not keep it"})
                mounts[m["id"]] = str(part_path(m["key"], m["part"], m.get("withhold") or [], pilot_units=pilot, con=con, project=project))
        except Exception as e:
            rows.append({"run": r["run"], "name": "*", "match": False, "why": f"no mount: {e}"})
            ok = False
            continue
        confirm = any(m["part"] == "confirm" for m in b["mounts"])
        if confirm:   # logged apart: a reproduction of a signed script is not a new look at the confirmation part
            from .data import log_access
            for m in b["mounts"]:
                if m["part"] == "confirm":
                    log_access(con, m["key"], project, f"reproduce:{r['run']}", "reproduce_mount", "confirm", m["key"], b["script_sha"], "reproduce")
        mine = list(notes)
        now_inputs = input_hashes(mounts)
        changed = [what for what, then, now in (("lock", b["env"].get("lock_sha"), env["lock_sha"]), ("python", b["env"].get("python"), env["python"]),
                                                ("inputs", b.get("input_hashes"), now_inputs)) if then != now]
        if changed:   # another environment or other data: the numbers would say nothing about a reproduction
            rows += mine + [{"run": r["run"], "name": f"environment:{what}", "match": False, "why": f"{what} changed since the run"} for what in changed]
            rows.append({"run": r["run"], "name": "*", "match": False,
                         "why": f"not a reproduction: {', '.join(changed)} differ, no number compared"})
            ok = False
            continue
        vocab = stored / "vocabulary.csv"
        folder = REPRO_ROOT / repro_key(project, r["run"], env, now_inputs)
        limit = repro_timeout(b) if timeout is None else timeout
        if confirm:   # nothing to resume: a leftover folder goes first, and nothing of this call stays on disk
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        finished = False
        try:
            if b.get("harness"):   # a confirm run: the same harness and entry point again
                rep = run_harness(script, mounts, folder / "out", env, {"mode": "real"}, vocabulary=vocab if vocab.exists() else None,
                                  timeout=limit)
            else:
                ck = None
                if not confirm:   # kept only while a reproduction is unfinished, so a killed one resumes (no confirm /ckpt)
                    ck = folder / "ckpt"
                    ck.mkdir(mode=0o700, exist_ok=True)
                    clear_stale(ck)
                rep = run(script, mounts, folder / "out", env, vocabulary=vocab if vocab.exists() else None, timeout=limit, ckpt=ck)
            # a finished run, a timeout (no fresh budget on old units) or over the cap: the folder goes after it
            finished = rep["returncode"] == 0 or bool(rep.get("timed_out")) or rep["returncode"] == CKPT_OVER
            if rep["returncode"] != 0:   # a confirm run: the error class only, never its output
                why = (f"exit {exit_word(rep['returncode'])}: {error_class(rep['stderr'])}" if confirm
                       else f"exit {rep['returncode']}: {rep['stderr'][-300:]}")
                rows += mine + [{"run": r["run"], "name": "*", "match": False, "why": why}]
                ok = False
                continue
            again, _, _ = read_results(folder / "out", vocab if vocab.exists() else None)
        finally:
            if confirm or finished:
                shutil.rmtree(folder, ignore_errors=True)
        registered = {x["name"]: {"value": x["value"]} for x in con.execute("SELECT name, value FROM numbers WHERE run=?", (r["run"],))}
        from .gates import effective_mode   # a confirmatory project compares every number: no script flag exempts one
        measured = set() if effective_mode(con, project) == "confirmatory" else \
            recorded | {n for n, v in (b.get("numbers") or {}).items() if isinstance(v, dict) and v.get("measurement") is True}
        for name in sorted(set(registered) & measured):   # reported, never compared: a timing differs on every run
            d = again.get(name)
            mine.append({"run": r["run"], "name": name, "claimed": registered[name]["value"], "derived": d["value"] if d else None,
                         "match": True, "rule": "measurement (not compared)"})
        for row in compare({k: v for k, v in registered.items() if k not in measured}, again, {}, rel=REPRODUCE_REL):
            row["run"] = r["run"]
            mine.append(row)
        rows += mine
        ok = ok and all(x["match"] for x in mine)   # a result with no numbers counts as matched
    return ok and bool(rows), rows
