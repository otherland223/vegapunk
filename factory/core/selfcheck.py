"""`factory selfcheck`: one consistency check of the factory on this machine.

Exit 0 only when every check passes. Each check prints one line: PASS, FAIL or SKIP with its detail.
The ledger is opened read only (mode=ro). Nothing here writes the ledger, the state folder or the spec.
With --quick, the suite and the service lines are skipped.

Some lines compare the factory with the owner's own records: a decision log, a data register, a build plan and a spec.
They live in a git repo of the owner, FACTORY_PLANNING. Without it these lines are skipped with that reason, and no
audit finding can be accepted. Single files can be moved with FACTORY_BUILD_PLAN, FACTORY_SPEC, FACTORY_DATA_REGISTER,
FACTORY_DECISIONS_MD and FACTORY_ACCEPTED_FINDINGS. Every line that reads a path prints it, marked "(override)" when
one of these moved it, so a PASS on a copy is visible.
"""
import hashlib
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
from pathlib import Path

from . import db

REPO = Path(__file__).resolve().parents[2]   # the factory repo
TMP_FLOOR = 4 << 30      # free bytes on /tmp
STATE_FLOOR = 25 << 30   # free bytes on the state disk (the same floor the worker uses)
UNIT_FILES = ("systemd/factory-oversight.service", "systemd/factory-oversight.timer", "systemd/factory-pilot.service",
              "cp/factory-cp.service")
SERVICES = ("factory-oversight.timer", "factory-cp.service", "factory-pilot.service")
# the repo copy of each service line's unit, and the units it starts (compared with the installed copies)
UNIT_SOURCES = {"factory-oversight.timer": ("systemd/factory-oversight.timer", "systemd/factory-oversight.service"),
                "factory-cp.service": ("cp/factory-cp.service",), "factory-pilot.service": ("systemd/factory-pilot.service",)}
PILOT_PATH = str(Path.home() / ".local/bin") + ":/usr/local/bin:/usr/bin:/bin"   # the PATH of the pilot unit
SUITE_TIMEOUT = 3600
PART_STATUS = ("built", "partial", "later")
PART_BLOCK = re.compile(r'<script\s+type="application/json"\s+id="factory-parts"\s*>(.*?)</script>', re.S)
PROVENANCE = "<!-- Provenance:"


def planning():
    """The owner's planning repo, or None when FACTORY_PLANNING is not set."""
    p = os.environ.get("FACTORY_PLANNING")
    return Path(p).expanduser() if p else None


def path_of(env, rel):
    """The file an environment variable names, else its place in the planning repo, else None."""
    if os.environ.get(env):
        return Path(os.environ[env]).expanduser()
    return planning() / rel if planning() else None


def build_plan():
    return path_of("FACTORY_BUILD_PLAN", "docs/factory/BUILD-PLAN-v2.1.md")


def spec():
    return path_of("FACTORY_SPEC", "docs/factory/spec.html")


def data_register():
    return path_of("FACTORY_DATA_REGISTER", "docs/DATA-REGISTER.md")


def decisions_md():
    return path_of("FACTORY_DECISIONS_MD", "docs/DECISIONS.md")


def accepted_path():
    return path_of("FACTORY_ACCEPTED_FINDINGS", "docs/accepted-findings.json")


def shown(path, *envs):
    """A path for a detail line, marked when an environment variable set it."""
    return f"{path} (override)" if any(os.environ.get(e) for e in envs) else str(path)


def unset(env):
    return f"no {env} and no FACTORY_PLANNING (docs/OPERATIONS.md)"


def ledger_shown():
    return shown(db.DB_PATH) if db.STATE == db.DEFAULT_STATE else f"{db.DB_PATH} (override)"


def md_section(md, did):
    """The text of section `## D-NNN` of the decision log, from its heading to the next heading of the same or a higher level."""
    m = re.search(rf"^(#+)\s*{re.escape(did)}\b.*$", md, re.M)
    if not m:
        return ""
    end = re.search(rf"^#{{1,{len(m.group(1))}}}\s", md[m.end():], re.M)
    return md[m.end():m.end() + end.start()] if end else md[m.end():]


def accepted_dirty(path):
    """Why the accepted file is not the committed one of the planning repo, or "" when it is. A file elsewhere fails."""
    root = planning()
    try:
        rel = path.resolve().relative_to(root.resolve()) if root else None
    except ValueError:
        rel = None
    if rel is None:
        return f"{path} lies outside the planning repo {root}: only its committed copy counts"
    if subprocess.run(["git", "-C", str(root), "ls-files", "--error-unmatch", "--", str(rel)], capture_output=True).returncode != 0:
        return f"{rel} is not tracked"
    if subprocess.run(["git", "-C", str(root), "diff", "--quiet", "HEAD", "--", str(rel)], capture_output=True).returncode != 0:
        return f"{rel} differs from the committed copy"
    return ""


def finding_hash(kind, msg):
    """The hash of one audit finding, as accepted-findings.json names it."""
    return hashlib.sha256(f"{kind}\t{msg}".encode()).hexdigest()[:16]


def open_ledger():
    """The live ledger, read only. None when it does not exist (mode=ro never creates it)."""
    if not db.DB_PATH.exists():
        return None
    con = db.connect(readonly=True)
    con.execute("SELECT 1 FROM projects LIMIT 1")
    return con


# ---------------- the checks: each returns (ok, detail), ok None when it does not apply ----------------

def check_ledger_audit(con):
    """Every audit finding needs a line in the committed accepted-findings.json of the planning repo whose decision is a
    D-NNN section of the decision log (heading to next heading) that names the finding's hash. This holds against
    agents, which cannot write either file. A same-user shell can write both (docs/OPERATIONS.md, Known limits)."""
    if con is None:
        return False, f"no ledger at {ledger_shown()}"
    from . import audit
    findings, _ = audit.run(con)
    ap = accepted_path()
    where = f"ledger {ledger_shown()}, accepted {shown(ap, 'FACTORY_ACCEPTED_FINDINGS') if ap else 'none: ' + unset('FACTORY_ACCEPTED_FINDINGS')}"
    try:
        acc = json.loads(ap.read_text()) if ap and ap.exists() else {"accepted": []}
        rows = acc["accepted"] if isinstance(acc, dict) else acc
    except (ValueError, KeyError, TypeError) as e:
        return False, f"{ap.name} is not readable: {e} ({where})"
    log = decisions_md()
    md = log.read_text() if log and log.exists() else ""
    bad, ok = [], {}
    dirty = accepted_dirty(ap) if ap and ap.exists() else ""
    if dirty:
        bad.append(dirty)
    for x in rows:
        h, d = str(x.get("hash", "")), x.get("decision")
        if not re.fullmatch(r"[0-9a-f]{16}", h):
            bad.append(f"accepted line without a valid hash: {x}")
            continue
        known = isinstance(d, str) and bool(re.fullmatch(r"D-\d{3}", d)) and h in md_section(md, d)
        if not known:
            bad.append(f"accepted finding {h} names decision {d!r}, which is no D-NNN section of the decision log naming that hash")
        else:
            ok[h] = d
    open_ = [f"{finding_hash(k, m)} {k}: {m}" for k, m in findings if finding_hash(k, m) not in ok]
    if bad or open_:
        return False, "; ".join(bad + open_) + f" ({where})"
    return True, (f"{len(findings)} findings, all accepted" if findings else "no findings") + f" ({where})"


def check_claude_version():
    """The `claude` the pilot unit finds (its PATH, ~/.local/bin first) reports exactly the pinned version.

    @relation(SF-CORE-003, scope=function)
    """
    from .runner import CLAUDE_VERSION, claude_bin
    frozen = claude_bin()   # the frozen copy agent runs use, if it exists
    exe = frozen if frozen != "claude" else shutil.which("claude", path=PILOT_PATH)
    if not exe:
        return False, f"no `claude` on the pilot PATH {PILOT_PATH}"
    try:
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        return False, f"`{exe} --version` failed: {e}"
    v = r.stdout.strip()
    ok = r.returncode == 0 and (v.split() or [""])[0] == CLAUDE_VERSION
    return ok, f"{exe}: {v!r} (exit {r.returncode}), pinned {CLAUDE_VERSION}"


def check_analysis_env(pack):
    from . import analysis
    lock = Path(pack.ANALYSIS_LOCK)
    if not lock.is_file():
        return False, f"no lock file {lock}"
    root = analysis.ENV_ROOT / analysis.sha_file(lock)[:16]
    info = analysis.read_ready(root / "ready.json")
    if not info:
        return False, f"env {root} for {shown(lock, 'FACTORY_ANALYSIS_LOCK')} is missing (run `factory env`)"
    pin = analysis.lock_python(lock)
    why = analysis.env_valid(info, pin)
    return not why, f"env {root} for {shown(lock, 'FACTORY_ANALYSIS_LOCK')}" + (f": {why} (run `factory env`; {analysis.no_pin(pin)} if it fails)" if why else "")


def check_sandbox(pack):
    """A small script really runs in the analysis sandbox: an environment can be built and still not start there."""
    import tempfile
    from . import analysis
    root = analysis.ENV_ROOT / analysis.sha_file(Path(pack.ANALYSIS_LOCK))[:16]
    info = analysis.read_ready(root / "ready.json")
    if not info.get("python_home"):
        return False, "no analysis environment (run `factory env`)"
    with tempfile.TemporaryDirectory(prefix="factory-selfcheck-") as d:
        script = Path(d) / "hello.py"
        script.write_text("import sys, numpy\nopen('/out/hello.txt', 'w').write(sys.version.split()[0])\n")
        rep = analysis.run(script, {}, Path(d) / "out", info, timeout=60)
        f = Path(d) / "out" / "hello.txt"
        if rep["returncode"] != 0 or not f.is_file():
            return False, f"a script does not run in the sandbox (exit {rep['returncode']}): {rep['stderr'][-300:].strip()}"
        return True, f"a script ran in the sandbox with Python {f.read_text()}"


def check_guard_and_units():
    from .runner import GUARD
    miss = [u for u in UNIT_FILES if not (REPO / u).is_file()]
    try:
        compile(GUARD.read_text(), str(GUARD), "exec")
    except (OSError, SyntaxError) as e:
        miss.append(f"guard {GUARD}: {e}")
    return not miss, ("missing: " + ", ".join(miss)) if miss else f"guard and {len(UNIT_FILES)} unit files present"


def appendix_parts(text):
    """Appendix A of the build plan: {id: (name, target)} from its table."""
    sec = text.split("## Appendix A", 1)
    if len(sec) < 2:
        return None
    out = {}
    for line in sec[1].split("\n## ", 1)[0].splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"[A-Z]\d+", cells[0]):
            out[cells[0]] = (cells[1], cells[3])
    return out


def spec_parts(html):
    """The spec's JSON part block: a list of {id, name, status, commit}, or {"parts": [...]}. None when absent."""
    m = PART_BLOCK.search(html)
    if not m:
        return None
    d = json.loads(m.group(1))
    return d["parts"] if isinstance(d, dict) else d


def has_main(repo):
    return subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", "refs/heads/main"], capture_output=True).returncode == 0


def on_main(commit, repo):
    """The commit is an ancestor of `main` in the factory repo (a commit of another repo does not count)."""
    if not re.fullmatch(r"[0-9a-f]{7,40}", str(commit or "")):
        return False
    return subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", commit, "main"], capture_output=True).returncode == 0


BANNER = re.compile(r'<div class="banner">(.*?)</div>', re.S)
COUNTS = re.compile(r"(\d+) built, (\d+) partial, (\d+) (?:not built|later)")


def check_parts():
    bp, sp = build_plan(), spec()
    if bp is None or sp is None:
        return None, unset("FACTORY_BUILD_PLAN and FACTORY_SPEC")
    where = f"appendix {shown(bp, 'FACTORY_BUILD_PLAN')}, spec {shown(sp, 'FACTORY_SPEC')}"
    if not bp.is_file() or not sp.is_file():
        return False, f"missing {bp if not bp.is_file() else sp} ({where})"
    app = appendix_parts(bp.read_text())
    if not app:
        return False, f"no appendix A table in {bp.name} ({where})"
    html = sp.read_text()
    try:
        parts = spec_parts(html)
    except (ValueError, KeyError, TypeError) as e:
        return False, f"the JSON part block of {sp.name} is not readable: {e} ({where})"
    if parts is None:
        return False, f'{sp.name} has no JSON part block (<script type="application/json" id="factory-parts">) ({where})'
    got = {str(p.get("id")): p for p in parts}
    p_ = []
    if len(got) != len(parts):
        ids = [str(p.get("id")) for p in parts]
        p_.append(f"duplicate part ids in the spec: {sorted({i for i in ids if ids.count(i) > 1})}")
    if set(got) != set(app):
        p_.append(f"ids differ: only in appendix A {sorted(set(app) - set(got))}, only in the spec {sorted(set(got) - set(app))}")
    main = has_main(REPO)
    if not main:
        p_.append(f"no branch main in {REPO}")
    for pid in sorted(set(got) & set(app)):
        p, (name, target) = got[pid], app[pid]
        t = target.strip().lower()
        if p.get("name") != name:
            p_.append(f"{pid}: name {p.get('name')!r} in the spec, {name!r} in appendix A")
        if p.get("status") not in PART_STATUS:
            p_.append(f"{pid}: status {p.get('status')!r} is not one of {PART_STATUS}")
        if t == "later" and p.get("status") != "later":
            p_.append(f"{pid}: appendix A says later as a whole, the spec says {p.get('status')}")
        if "later" not in t and p.get("status") == "later":
            p_.append(f"{pid}: appendix A target {target!r} has no later part, the spec says later")
        if main and p.get("status") == "built" and not on_main(p.get("commit"), REPO):
            p_.append(f"{pid}: built, but commit {p.get('commit')!r} is not on main of {REPO}")
    b = BANNER.search(html)
    m = COUNTS.search(b.group(1)) if b else None
    if not m:
        p_.append('the banner (<div class="banner">) gives no "N built, N partial, N later" count')
    else:
        n = [sum(1 for p in parts if p.get("status") == s) for s in PART_STATUS]
        if [int(x) for x in m.groups()] != n:
            p_.append(f"the banner says {m.group(0)}, the part block counts {n[0]} built, {n[1]} partial, {n[2]} later")
    return not p_, ("; ".join(p_) if p_ else f"{len(app)} parts agree") + f" ({where})"


def check_prompts(pack):
    root = Path(pack.PROMPTS)
    files = sorted(root.glob("*.md"))
    miss = [f.name for f in files if not f.read_text().lstrip().startswith(PROVENANCE)]
    return bool(files) and not miss, (("no provenance header: " + ", ".join(miss)) if miss else f"{len(files)} prompt files") + f" ({root})"


def check_experiment_pack():
    """The experiment pack imports, its prompts carry provenance, its harness files compile."""
    import importlib
    x = importlib.import_module("factory.packs.experiment.pack")
    from factory.packs.experiment import design
    ok, detail = check_prompts(x)
    root = Path(x.__file__).resolve().parent
    bad = []
    for rel in design.HARNESS_FILES:
        try:
            compile((root / rel).read_text(), rel, "exec")
        except (OSError, SyntaxError) as e:
            bad.append(f"{rel}: {e}")
    if set(x.RUNNER_TASKS) - set(x.TASK_TYPES) or not shutil.which("bwrap"):
        bad.append("runner tasks without a task type, or no bwrap")
    return ok and not bad, (detail if ok else detail) + ("; " + "; ".join(bad) if bad else f"; harness sha {design.harness_sha()[:12]}")


def dois(con):
    """(dataset key, DOI or record) for every dataset in the data store."""
    from .data import norm_record
    out = []
    for r in con.execute("SELECT key, host, record FROM datasets ORDER BY key"):
        rec = norm_record(r["host"], r["record"] or "")
        if r["host"] == "zenodo" and rec.isdigit():
            rec = f"10.5281/zenodo.{rec}"
        out.append((r["key"], rec))
    return out


REGISTER_BLOCKED = re.compile(r"^(banned|excluded|to verify|do not fetch)\b")   # a status word at the start of a cell
EDGE = r"[\w./:-]"


def cells(line):
    return [re.sub(r"[*`_]", "", c).strip().lower() for c in line.strip().strip("|").split("|")]


def register_line(text, doi):
    """The table line whose dataset cell (the first) names the DOI (or "zenodo <id>"), with a boundary before and after
    the identifier. None if none."""
    alt = re.sub(r"^10\.5281/zenodo\.", "zenodo ", doi)
    pats = [re.compile(rf"(?<!{EDGE})" + re.escape(x.lower()) + rf"(?!{EDGE})") for x in {doi, alt}]
    for line in text.splitlines():
        if line.startswith("|") and any(p.search(cells(line)[0]) for p in pats):
            return line
    return None


def register_block(line):
    """The status word that blocks a row: a cell that starts with banned, excluded or to verify, or says do not fetch."""
    for c in cells(line)[1:]:
        m = REGISTER_BLOCKED.search(c)
        if m:
            return m.group(1)
        if "do not fetch" in c:
            return "do not fetch"
    return ""


def check_dois(con):
    if con is None:
        return False, f"no ledger at {ledger_shown()}"
    reg = data_register()
    if reg is None:
        return None, unset("FACTORY_DATA_REGISTER")
    where = f"register {shown(reg, 'FACTORY_DATA_REGISTER')}"
    if not reg.is_file():
        return False, f"no data register at {where}"
    text = reg.read_text()
    bad = []
    for key, d in dois(con):
        line = register_line(text, d) if d.strip() else None
        if not d.strip():
            bad.append(f"{key} has an empty record")
        elif line is None:
            bad.append(f"{key} ({d}) has no row")
        elif register_block(line):
            bad.append(f"{key} ({d}): its row says {register_block(line)}")
    return not bad, ("; ".join(bad) if bad else f"{len(dois(con))} datasets registered") + f" ({where})"


def check_disk():
    st = db.STATE if db.STATE.exists() else db.STATE.parent
    t, s = shutil.disk_usage("/tmp").free, shutil.disk_usage(st).free
    gb = lambda b: f"{b / (1 << 30):.1f} GB"
    p = []
    if t < TMP_FLOOR:
        p.append(f"/tmp has {gb(t)} free, the floor is {gb(TMP_FLOOR)}")
    if s < STATE_FLOOR:
        p.append(f"the state disk has {gb(s)} free, the floor is {gb(STATE_FLOOR)}")
    where = f"state {st}" + ("" if db.STATE == db.DEFAULT_STATE else " (override)")
    return not p, ("; ".join(p) if p else f"/tmp {gb(t)} free, state disk {gb(s)} free") + f" ({where})"


def check_zero_bytes():
    r = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z", "--", "tests", "factory"], capture_output=True, text=True)
    if r.returncode != 0:
        return False, f"git ls-files failed: {r.stderr.strip()}"
    empty = [f for f in r.stdout.split("\0") if f and (REPO / f).is_file() and not (REPO / f).is_symlink()
             and (REPO / f).stat().st_size == 0]
    return not empty, ("zero-byte tracked files: " + ", ".join(empty)) if empty else "no zero-byte tracked file"


def suite_cmd():
    return ["sh", str(REPO / "tests" / "run_suite.sh")]


def suite_base():
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "factory-test-tmp"


def check_suite(cmd=None, timeout=None):
    """The suite without arguments, so the floor in run_suite.sh applies: FACTORY_MIN_TESTS from the caller is dropped.
    run_suite.sh gives the suite its own fresh FACTORY_STATE. It fails without a "Ran N tests" line. A suite that runs
    past the timeout fails: its whole process group is killed and its run folder (run-<time>-<pid>) removed."""
    env = dict(os.environ)
    for k in ("FACTORY_MIN_TESTS", "FACTORY_CHANNEL"):
        env.pop(k, None)
    limit = timeout or SUITE_TIMEOUT
    p = subprocess.Popen(cmd or suite_cmd(), cwd=REPO, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.communicate()
        for f in suite_base().glob(f"run-*-{p.pid}*"):   # the folder and the log of this suite run only
            subprocess.run(["chmod", "-R", "u+w", str(f)], capture_output=True)
            shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink(missing_ok=True)
        return False, f"the suite ran longer than {limit} s: killed its process group"
    text = err + out
    ran = re.findall(r"^Ran \d+ tests?", text, re.M)
    tail = [l for l in text.splitlines() if l.strip()][-2:]
    return p.returncode == 0 and bool(ran), " | ".join(([ran[-1]] if ran else ["no 'Ran N tests' line"]) + tail)


def unit_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"


def unit_show(unit):
    """UnitFileState, ActiveState, SubState and Result of a user unit."""
    keys = ("UnitFileState", "ActiveState", "SubState", "Result", "ExecMainStartTimestamp", "ExecMainStatus")
    out = subprocess.run(["systemctl", "--user", "show", "-p", ",".join(keys), unit], capture_output=True, text=True).stdout
    d = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    return {k: d.get(k, "") or "unknown" for k in keys}


def installed_differs(unit):
    """The unit files of a service line whose installed copy is missing or differs from the repo copy."""
    out = []
    for rel in UNIT_SOURCES.get(unit, ()):
        inst = unit_dir() / Path(rel).name
        if not inst.is_file():
            out.append(f"{inst.name} not installed")
        elif inst.read_bytes() != (REPO / rel).read_bytes():
            out.append(f"installed copy differs: {inst}")
    return out


def check_service(unit):
    """Enabled and active. The pilot also passes when it ended cleanly (inactive, Result=success): it ends by itself when
    no work can start. Failed, auto-restart and disabled fail. The installed copies must equal the repo copies."""
    st = unit_show(unit)
    enabled = st["UnitFileState"] == "enabled"
    if unit == "factory-pilot.service":
        state_ok = st["SubState"] != "auto-restart" and (st["ActiveState"] == "active" or
                                                         (st["ActiveState"] == "inactive" and st["Result"] == "success"))
    else:
        state_ok = st["ActiveState"] == "active"
    diff = installed_differs(unit)
    shown_keys = ("UnitFileState", "ActiveState", "SubState", "Result")
    detail = ", ".join(f"{k}={st.get(k, 'unknown')}" for k in shown_keys)
    if unit == "factory-pilot.service" and st["ActiveState"] == "inactive":   # idle is fine, but say how it ended
        if st.get("ExecMainStartTimestamp", "unknown") in ("", "unknown", "n/a", "0"):
            detail += "; never ran"
        elif st.get("ExecMainStatus") == "4":
            detail += "; ended 4 (second pilot)"
        elif st.get("ExecMainStatus") == "2":
            detail += "; ended 2 (already started)"
    detail += ("; " + "; ".join(diff) if diff else "")
    return enabled and state_ok and not diff, detail


def checks(pack, quick=False):
    """[(name, fn or None)]: None marks a check that --quick skips."""
    holder = {}

    def ledger():
        try:
            holder["con"] = open_ledger()
        except sqlite3.Error as e:
            holder["con"] = None
            return False, f"the ledger does not open: {e}"
        return check_ledger_audit(holder["con"])
    L = [("ledger and audit", ledger),
         ("claude code version", check_claude_version),
         ("analysis env", lambda: check_analysis_env(pack)),
         ("sandbox", lambda: check_sandbox(pack)),
         ("guard and unit files", check_guard_and_units),
         ("spec parts", check_parts),
         ("prompt provenance", lambda: check_prompts(pack)),
         ("experiment pack", check_experiment_pack),
         ("data register", lambda: check_dois(holder.get("con"))),
         ("disk floors", check_disk),
         ("zero-byte files", check_zero_bytes),
         ("suite", None if quick else check_suite)]
    L += [(f"service {u}", None if quick else (lambda u=u: check_service(u))) for u in SERVICES]
    return L


def run(pack, quick=False):
    """[(name, status, detail)] with status PASS, FAIL or SKIP. A check that raises fails with its error."""
    out = []
    for name, fn in checks(pack, quick):
        if fn is None:
            out.append((name, "SKIP", "--quick"))
            continue
        try:
            ok, detail = fn()
        except Exception as e:   # a broken check is a failed check, never a pass
            ok, detail = False, f"{type(e).__name__}: {e}"
        out.append((name, "SKIP" if ok is None else "PASS" if ok else "FAIL", detail))
    return out


def main(pack, quick=False):
    rows = run(pack, quick)
    for name, status, detail in rows:
        print(f"{status} {name}: {detail}")
    bad = [n for n, s, _ in rows if s == "FAIL"]
    print(f"selfcheck{' --quick' if quick else ''}: " + (f"{len(bad)} failed ({', '.join(bad)})" if bad else "all passed"))
    sys.stdout.flush()
    return 1 if bad else 0
