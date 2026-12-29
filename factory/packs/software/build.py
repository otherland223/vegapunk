"""Build, test and smoke runs for the software pack, inside bubblewrap.

Agents have no shell. The runner reads the project's build manifest `factory-build.json` (written in the design
stage, frozen when design is accepted) and runs its steps in a sandbox: only /usr read-only, the worktree, a shared
package cache and one output folder. Dependency installs run with the network and with install scripts off.
No project code runs while the network is on: npm installs with scripts off, uv resolves and installs wheels
only, without building the project (--no-build, --no-install-project). Every other step runs with no network
(loopback only), with the package cache read-only, and each test step writes its report into its own folder.
Greenness is computed from JUnit reports, never taken from an agent. The implementer may start the same steps on a
copy of its worktree through one tool (selfrun.py); that result is help for its work, never a gate.
"""
import hashlib
import io
import itertools
import json
import os
import re
import shutil
import stat
import subprocess
import tarfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from ...core import db
from ...core.sandbox import disarm, fresh, git, git_z, rm_tree, room, run_capped, walk

MANIFEST = "factory-build.json"
CACHE = db.STATE / "cache"
TOOLS = {"npm", "node", "uv", "python3"}   # no npx: it asks the registry on every call; use node node_modules/.bin/<tool>
PKG_FILE = {"npm": "package.json", "uv": "pyproject.toml"}
REQ_RX = re.compile(r"(?i)(?<![a-z0-9])req[-_](\d{3})(?!\d)")   # REQ-014, REQ_014, test_req_014_... (Python names)


WP_RX = re.compile(r"(?i)(?<![a-z0-9])wp[-_](\d{2})(?!\d)")   # WP-03, WP_03, test_wp_03_... (component tests)


def wp_ids(text):
    """Work-package ids cited in a text, normalised to WP-nn."""
    return {f"WP-{d}" for d in WP_RX.findall(text or "")}


def wp_matrix(cases, wanted):
    """Work package -> component tests whose name cites it, and whether all of them passed.

    @relation(SF-BLD-009, scope=function)
    """
    out = {}
    for w in wanted:
        mine = [c for c in cases if w in case_wps(c)]
        out[w] = {"tests": len(mine), "passed": sum(c["status"] == "passed" for c in mine),
                  "failed": [c["name"] for c in mine if c["status"] in ("failed", "error")][:5],
                  "ok": bool(mine) and all(c["status"] == "passed" for c in mine)}
    return out


def req_ids(text):
    """Requirement ids cited in a text, normalised to REQ-nnn."""
    return {f"REQ-{d}" for d in REQ_RX.findall(text or "")}


def case_reqs(c):
    """The requirements a test case verifies: from its @test line (mark_cases), or, in projects without test ids, its name."""
    return c["reqs"] if "reqs" in c else req_ids(c["name"])


def case_wps(c):
    return c["wps"] if "wps" in c else wp_ids(c["name"])


SMOKE_PORT = 7799
BANNED_LICENCES = re.compile(r"\b(AGPL|SSPL|GPL-[23]|GPLv[23]|BUSL)\b", re.I)


class BuildError(Exception):
    pass


def load_manifest(wt):
    p = Path(wt) / MANIFEST
    if not p.is_file():
        raise BuildError(f"{MANIFEST} is missing")
    try:
        m = json.loads(p.read_text())
    except json.JSONDecodeError as e:
        raise BuildError(f"{MANIFEST} is not valid JSON: {e}")
    return m


def manifest_problems(m, wt):
    """Closed shape, allowed tools, relative dirs, package files present.

    @relation(SF-BLD-001, scope=function)
    """
    out = []
    if not isinstance(m, dict) or m.get("version") != 1:
        return ["manifest: version must be 1"]
    extra = set(m) - {"version", "packages", "checks", "tests", "build", "smoke", "screens"}
    if extra:
        out.append(f"manifest: unknown keys {sorted(extra)}")
    for p in m.get("packages", []):
        if p.get("tool") not in PKG_FILE:
            out.append(f"manifest: package tool {p.get('tool')!r} is not npm or uv")
            continue
        if not _safe_dir(p.get("dir", ".")):
            out.append(f"manifest: package dir {p.get('dir')!r} must be relative and inside the repo")
        elif not (Path(wt) / p.get("dir", ".") / PKG_FILE[p["tool"]]).is_file():
            out.append(f"manifest: {p.get('dir', '.')}/{PKG_FILE[p['tool']]} does not exist")
    if not m.get("tests"):
        out.append("manifest: no test step")
    for group in ("checks", "tests", "build"):
        for s in m.get(group, []):
            out += [f"manifest {group}.{s.get('name', '?')}: {x}" for x in step_problems(s, group)]
    sc = m.get("screens")
    if sc:
        if "start" not in sc or not sc.get("shots"):
            out.append("manifest screens: start and at least one shot are needed")
        else:
            out += [f"manifest screens.start: {x}" for x in step_problems(sc["start"], "smoke")]
            for sh in sc["shots"]:
                if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", str(sh.get("name", ""))):
                    out.append(f"manifest screens shot name {sh.get('name')!r}: lowercase letters, digits and dashes")
                out += [f"manifest screens.{sh.get('name')}: {x}" for x in step_problems(sh, "smoke")]
                if not (320 <= int(sh.get("width", 1440)) <= 3840 and 320 <= int(sh.get("height", 900)) <= 2400):
                    out.append(f"manifest screens.{sh.get('name')}: width and height out of range")
    sm = m.get("smoke")
    if sm:
        for k in ("start", "probe"):
            if k not in sm:
                out.append(f"manifest smoke: {k} missing")
            else:
                out += [f"manifest smoke.{k}: {x}" for x in step_problems(sm[k], "smoke")]
    return out


def _safe_dir(d):
    return isinstance(d, str) and not d.startswith("/") and ".." not in Path(d).parts


def step_problems(s, group=""):
    """@relation(SF-BLD-001, scope=function)"""
    p = []
    run = s.get("run")
    if not isinstance(run, list) or not run or not all(isinstance(a, str) for a in run):
        return ["run must be a list of strings"]
    if run[0] not in TOOLS:
        p.append(f"command {run[0]!r} is not one of {sorted(TOOLS)}")
    if run[0] == "npm" and (len(run) < 2 or run[1] not in ("run", "test")):
        p.append("npm steps may only be npm run <script> or npm test")
    if run[0] == "npm" and group in ("tests", "smoke"):   # package.json scripts are not frozen: tests call the runner directly
        p.append("test and smoke steps call node, uv or python3 directly, not npm scripts")
    if group == "tests" and not any("{report}" in a for a in run):
        p.append("a test step must write its JUnit report to {report}")
    if not _safe_dir(s.get("dir", ".")):
        p.append("dir must be relative and inside the repo")
    return p


def browser():
    """A headless Chromium for screenshots: FACTORY_BROWSER, else Playwright's headless shell in ~/.cache."""
    import glob
    c = os.environ.get("FACTORY_BROWSER") or next(iter(sorted(glob.glob(str(Path.home() / ".cache/ms-playwright/chromium_headless_shell-*/"
                                                                             "chrome-headless-shell-linux64/chrome-headless-shell")), reverse=True)), None)
    return c if c and Path(c).is_file() else None


KEEP_EXT = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".html", ".json", ".txt", ".log", ".xml", ".diff", ".md"}
KEEP_SKIP = {"node_modules", ".venv", "__pycache__", ".cache", ".git", "dist"}
KEEP_FILE_MB, KEEP_TOTAL_MB = 20, 300


def harvest(upper, dest):
    """Copy the report-like files a test step wrote (images, logs, JSON, HTML) from its overlay upper layer to `dest`:
    evidence for the fix round. Dependency and build folders are skipped; size-capped per file and in total."""
    import shutil
    total, kept = 0, 0
    for f in sorted(Path(upper).rglob("*")):
        rel = f.relative_to(upper)
        if not f.is_file() or f.is_symlink() or f.suffix.lower() not in KEEP_EXT or KEEP_SKIP & set(rel.parts):
            continue
        n = f.stat().st_size
        if n > KEEP_FILE_MB << 20 or total + n > KEEP_TOTAL_MB << 20:
            continue
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f, dest / rel)
        total, kept = total + n, kept + 1
    return kept


IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")


def pair_diffs(root):
    """For each kept folder holding two sub-folders with the same image names (two runs of one capture), write
    pair-diff.json next to them: per differing pair the changed pixel count, the box of the change and the largest
    channel change. Byte-equal pairs are counted, not listed. Needs Pillow; without it nothing is written."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return 0
    n = 0
    for d in [root, *sorted(x for x in Path(root).rglob("*") if x.is_dir())]:
        subs = sorted(x for x in d.iterdir() if x.is_dir())
        if len(subs) != 2:
            continue
        a, b = subs
        names = sorted({f.name for f in a.iterdir() if f.suffix.lower() in IMG_EXT} & {f.name for f in b.iterdir()})
        if not names:
            continue
        pairs, same = [], 0
        for name in names:
            fa, fb = a / name, b / name
            if fa.read_bytes() == fb.read_bytes():
                same += 1
                continue
            x, y = (Image.open(f, formats=("PNG", "JPEG", "WEBP")).convert("RGBA") for f in (fa, fb))   # by name Pillow would also start Ghostscript
            if x.size != y.size:
                pairs.append({"file": name, "size": [list(x.size), list(y.size)]})
                continue
            diff = ImageChops.difference(x, y)
            top = max(mx for _mn, mx in diff.getextrema())
            r, g, bl, al = diff.split()   # a pixel changed when any channel changed (alpha included)
            mask = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(bl, al)).point(lambda v: 255 if v else 0)
            pairs.append({"file": name, "pixels_changed": mask.histogram()[255], "box": list(mask.getbbox() or []),
                          "max_channel_change": top, "decoded_equal": top == 0})
        (d / "pair-diff.json").write_text(json.dumps({"a": a.name, "b": b.name, "byte_equal": same, "differing": len(pairs),
                                                      "pairs": sorted(pairs, key=lambda q: -q.get("pixels_changed", 0))}, indent=1))
        n += 1
    return n


def plain(f, max_mb=200):
    """True for a regular file of a sane size. The sandbox owns its output folder: a link it leaves there would make the
    runner read a host file, a pipe would hang it."""
    try:
        s = os.lstat(f)
    except OSError:
        return False
    return stat.S_ISREG(s.st_mode) and s.st_size <= max_mb << 20


def git_state(wt):
    """What makes the worktree's own .git act: its kind and identity, and for a folder its config, hooks and attributes."""
    g = Path(wt) / ".git"
    try:
        s = os.lstat(g)
    except OSError:
        return None
    parts = [g] if stat.S_ISREG(s.st_mode) else [g / "config", g / "config.worktree", g / "info" / "attributes", *sorted((g / "hooks").glob("*"))]
    return s.st_mode, s.st_ino, [(str(f), f.read_bytes()) for f in parts if plain(f)]


def after_write(wt, before):
    """After a step that had the worktree writable, before any host-side git call or write of the runner there: refuse
    the step's work if it touched .git, left a repository, or put a link where the runner writes (docs/).

    @relation(SF-SAF-003, scope=function)
    """
    bad = disarm(wt, no_links=("docs",))
    if git_state(wt) != before:   # the read-only mount prevents it for a .git that exists: this is the second lock
        g = Path(wt) / ".git"
        if os.path.lexists(g):
            os.rename(g, Path(wt).resolve().parent / f".refused-git-{Path(wt).name}-{time.time_ns()}")
        if before and stat.S_ISREG(before[0]):
            g.write_bytes(before[2][0][1])
        bad.append(".git")
    if bad:
        raise BuildError(f"a step with the worktree writable left a git repository, or a link under docs/ (removed): {bad[:5]}")


def bwrap(argv, wt, rel_dir, out_dir, network=False, env=None, timeout=900, mem_mb=8192, overlay=False, browser_dir=None, keep=None, job=None):
    """overlay=True: the step sees the worktree through a throw-away overlay (checks, tests, smoke): its writes vanish,
    except, with `keep` (a folder), the report-like files the step wrote, which are copied there (see harvest).
    `out_dir` is emptied and becomes /out: it belongs to this step alone, and the host never writes there again. `job`: a
    folder with the runner's own files for the step, read-only at /job.

    The worktree's .git is read-only in every step: git on the host obeys what it says.

    @relation(SF-BLD-001, SF-BLD-002, SF-SAF-003, scope=function)
    """
    git_before = None if overlay else git_state(wt)
    CACHE.mkdir(parents=True, exist_ok=True)
    if full := room(str(wt), str(out_dir)):
        raise BuildError(full)
    fresh(out_dir)
    if overlay:   # on the disk, not in memory: a step that writes without end meets the free-space limit
        layer = Path(out_dir).resolve().parent / f".layer-{Path(out_dir).name}"
        rm_tree(layer)
        upper, owork = layer / "upper", layer / "work"
        upper.mkdir(parents=True)
        owork.mkdir()
    cmd = ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--symlink", "usr/bin", "/bin", "--symlink", "usr/bin", "/sbin", "--proc", "/proc", "--dev", "/dev", "--size", str(8 << 30), "--tmpfs", "/tmp",
           "--ro-bind", "/etc/passwd", "/etc/passwd", "--ro-bind", "/etc/group", "/etc/group",
           "--unshare-all", "--die-with-parent", "--new-session",
           *(["--overlay-src", str(Path(wt).resolve()), "--overlay", str(upper), str(owork), "/work"]
             if overlay else ["--bind", str(Path(wt).resolve()), "/work"]),
           *(["--ro-bind", str(Path(wt).resolve() / ".git"), "/work/.git"] if (Path(wt) / ".git").exists() else []),
           "--bind" if network else "--ro-bind", str(CACHE.resolve()), "/cache",
           "--bind", str(out_dir.resolve()), "/out", *(["--ro-bind", str(Path(job).resolve()), "/job"] if job else []), "--chdir", str(Path("/work") / rel_dir)]
    if browser_dir:   # read-only browser and fonts, a shared-memory tmpfs: Chromium needs both
        cmd += ["--ro-bind", str(browser_dir), "/opt/browser", "--tmpfs", "/dev/shm"]
        if Path("/etc/fonts").exists():
            cmd += ["--ro-bind", "/etc/fonts", "/etc/fonts"]
    if network:
        cmd += ["--share-net"]
        for f in ("/etc/resolv.conf", "/etc/hosts", "/etc/ssl", "/etc/ca-certificates", "/etc/nsswitch.conf"):
            if Path(f).exists():
                cmd += ["--ro-bind", str(Path(f).resolve()), f]
    base_env = {"HOME": "/tmp/home", "PATH": "/usr/bin", "LANG": "C.UTF-8", "TMPDIR": "/tmp", "CI": "1",
                "npm_config_cache": "/cache/npm", "npm_config_update_notifier": "false", "npm_config_fund": "false",
                "npm_config_audit": "false", "UV_CACHE_DIR": "/cache/uv", "UV_PYTHON": "/usr/bin/python3",
                "UV_PYTHON_DOWNLOADS": "never", "UV_LINK_MODE": "copy", "NODE_ENV": "test", "NO_COLOR": "1",
                **({} if network else {"UV_OFFLINE": "1", "UV_NO_SYNC": "1", "UV_CACHE_DIR": "/tmp/uvc", "npm_config_offline": "true"})}
    base_env.update(env or {})
    cmd += ["--clearenv"]
    for k, v in base_env.items():
        cmd += ["--setenv", k, v]
    # V8 reserves far more address space than it uses, so node and npm get a process limit but no --as limit
    cmd += ["/usr/bin/prlimit", "--nproc=1024", f"--fsize={4 << 30}"] + ([] if argv[0] in ("node", "npm") or browser_dir else [f"--as={mem_mb * 1024 * 1024}"]) + ["--"]
    cmd += argv
    t0 = time.time()
    rc, so, se, why = run_capped(cmd, timeout, 24000, disks=[str(wt), str(out_dir)])
    so, se = so.decode(errors="replace")[-6000:], se.decode(errors="replace")[-6000:]
    r = {"rc": -9 if why else rc, "seconds": round(time.time() - t0, 1), "stdout": so, "stderr": f"{se}\n{why}".strip() if why else se}
    if not overlay:
        try:
            after_write(wt, git_before)
        except OSError as e:
            raise BuildError(f"a step left files in the worktree that cannot be read: {str(e)[:300]}") from e
    else:
        try:
            for _ in walk(upper):   # open every folder the step closed
                pass
            if keep:
                fresh(keep)
                r["kept"] = harvest(upper, Path(keep))
            if r.get("kept"):
                try:
                    pair_diffs(Path(keep))
                except Exception as e:   # a report is help, never a check failure
                    (Path(keep) / "pair-diff.error").write_text(f"{type(e).__name__}: {e}")
        except OSError as e:
            raise BuildError(f"a step left files that cannot be read: {str(e)[:300]}") from e
        finally:
            rm_tree(layer)
    return r


def install(m, wt, out_dir, timeout=900, until=None):
    """Dependency install with the network, install scripts off. Creates the lockfile if there is none. `timeout` is per
    command, `until` one deadline for all of them.

    @relation(SF-BLD-002, scope=function)
    """
    steps, n = [], itertools.count()

    def step(argv, d):
        left = timeout if until is None else min(timeout, int(until - time.time()))
        if left < 1:
            return {"rc": -9, "seconds": 0, "stdout": "", "stderr": "not run: no time left for the install"}
        return bwrap(argv, wt, d, Path(out_dir) / f"install-{next(n)}", network=True, timeout=left)
    for p in m.get("packages", []):
        d = p.get("dir", ".")
        if p["tool"] == "npm":
            lock = (Path(wt) / d / "package-lock.json").is_file()
            argv = ["npm", "ci" if lock else "install", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"]
        else:
            argv = ["uv", "lock", "--no-build"]
        r = step(argv, d)
        if p["tool"] == "npm" and lock and r["rc"] != 0 and "in sync" in (r["stdout"] + r["stderr"]):
            # the manifest gained a dependency the lock does not have: refresh the lock (scripts still off)
            r = step(["npm", "install", "--ignore-scripts", "--no-audit", "--no-fund", "--prefer-offline"], d)
        if p["tool"] == "uv" and r["rc"] == 0:
            r = step(["uv", "sync", "--no-build", "--no-install-project", "--frozen"], d)
        steps.append({"name": f"install {d} ({p['tool']})", "group": "install", **_short(r)})
    return steps


def _short(r):
    tail = (r["stdout"][-1500:] + "\n" + r["stderr"][-2500:]).strip()
    return {"rc": r["rc"], "seconds": r["seconds"], "tail": tail}


def fill(argv, **kw):
    return [a.replace("{report}", kw.get("report", "")).replace("{port}", str(kw.get("port", SMOKE_PORT))) for a in argv]


RERUN_S = 7200       # all reruns of one check: the task limits in pack.py hold a check and this
REPORT_MB = 20       # a larger test report is not read: parsing takes many times its size in memory
BROKEN_RUN = 40      # a check with this many failures (the list is full) is a broken run: it says nothing about one case
MAX_STEP_S = 3600   # a large browser suite takes 25-30 min; the limit must not sit on its normal duration


def step_failed(step_out):
    """Failing cases of one test step (from its own folder): (failed, total)."""
    cases = junit_dir(Path(step_out))
    return sum(c["status"] in ("failed", "error") for c in cases), len(cases)


def run_group(m, group, wt, out_dir, only=None, stop_dead=False, until=None):
    """`only`: the step names to run (a focused fix-round check); None runs every step. `stop_dead`: stop after a test
    step in which no case passed (a broken harness or service fails every later step the same way). `until`: a time after
    which no step starts or goes on (a self-run). Each step gets its own output folder: a check or build step cannot plant a test report, and the runner
    reads a test report only from the folder of the step that wrote it, only if it was written during that step.
    @relation(SF-BLD-003, scope=function)
    """
    steps = []
    for i, s in enumerate(m.get(group, [])):
        if only is not None and f"{group}: {s.get('name', i)}" not in only:
            continue
        left = MAX_STEP_S if until is None else int(until - time.time())
        if left < 1:
            steps.append({"name": f"{group}: {s.get('name', i)}", "group": group, "rc": None, "seconds": 0, "tail": "not run: no time left"})
            continue
        step_out = fresh(Path(out_dir) / f"{group}-{i}")
        kept = Path(out_dir) / "kept" / f"{group}-{i}"   # beside the step's folder, not in it
        t0 = time.time()
        b = browser()
        envs = {k: str(v) for k, v in (s.get("env") or {}).items()}
        if b and group == "tests":   # UI tests (playwright-core) use the runner's headless browser; nothing is downloaded
            envs.setdefault("FACTORY_BROWSER", "/opt/browser/chrome-headless-shell")
        argv = fill(s["run"], report="/out/report.xml")
        if group == "tests" and argv[0] == "node" and "--test" in argv:   # a streaming progress log: a hang names its test
            argv = argv[:1] + ["--test-reporter=tap", "--test-reporter-destination=/out/progress.tap"] + argv[1:]
        r = bwrap(argv, wt, s.get("dir", "."), step_out,
                  env=envs, timeout=min(int(s.get("timeout_s", MAX_STEP_S)), MAX_STEP_S, left),
                  overlay=group != "build",   # only build output (dist/, ignored) stays for the smoke start
                  browser_dir=Path(b).parent if (b and group == "tests") else None,
                  keep=kept if group == "tests" else None)
        rep = step_out / "report.xml"
        st = {"name": f"{group}: {s.get('name', i)}", "group": group, **_short(r)}
        prog = step_out / "progress.tap"
        if r["rc"] != 0 and plain(prog):   # where the run stood when it ended (the newest tests, a hang last)
            lines = [l for l in prog.read_text(errors="replace").splitlines() if l.strip().startswith(("ok", "not ok", "# Subtest"))]
            st["tail"] = (st["tail"] + "\nprogress (last tests):\n" + "\n".join(lines[-25:]))[-5000:]
        if group == "tests":
            st["report"] = str(rep)
            st["report_ok"] = plain(rep, REPORT_MB) and rep.stat().st_mtime >= t0 - 1
            st["failed"], st["cases"] = step_failed(step_out)
            if r.get("kept"):
                st["kept"] = str(kept)   # files the step wrote (screens, reports): evidence for the fix round
        steps.append(st)
        if stop_dead and group == "tests" and r["rc"] != 0 and st["failed"] >= st["cases"]:
            break
    return steps


TAP_RX = re.compile(r"^(ok|not ok) \d+ - (.*?)(?:\s+#\s*(SKIP|TODO).*)?$")


def tap_cases(path):
    """Top-level results from a TAP progress log: the partial result of a step that ended without its report."""
    out = []
    for line in Path(path).read_text(errors="replace").splitlines():
        m = TAP_RX.match(line)
        if m:
            st = "skipped" if m.group(3) else ("passed" if m.group(1) == "ok" else "failed")
            out.append({"name": m.group(2).strip(), "status": st, "message": "" if st != "failed" else "(from the progress log)",
                        "seconds": 0.0, "partial": True})
    return out


def junit(out_dir):
    """Per-test results from the report of each test step (tests-<i>/report.xml); for a step that ended without its
    report (killed at its time limit), the partial results of its progress log.

    @relation(SF-BLD-003, scope=function)
    """
    cases = []
    for d in sorted(Path(out_dir).glob("tests-*")):
        cases += [dict(c, step=d.name) for c in junit_dir(d)]
    return cases


def junit_dir(d):
    """The cases of one step folder: its JUnit report, or the progress log of a step killed before writing it."""
    f, prog = d / "report.xml", d / "progress.tap"
    root = None
    if plain(f, 1 << 20) and not plain(f, REPORT_MB):
        return [{"name": f"(report {d.name}/report.xml is larger than {REPORT_MB} MB: not read)", "status": "error", "message": ""}]
    if plain(f):
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError as e:   # a reporter killed mid-run leaves a truncated file
            if not plain(prog):
                return [{"name": f"(report {d.name}/report.xml does not parse: {e})", "status": "error", "message": ""}]
    if root is None:
        return tap_cases(prog) if plain(prog) else []
    cases = []
    for tc in root.iter("testcase"):
        name = " ".join(x for x in (tc.get("classname"), tc.get("name")) if x)
        try:
            secs = float(tc.get("time") or 0)
        except ValueError:
            secs = 0.0
        st, msg = "passed", ""
        for child in tc:
            if child.tag in ("failure", "error"):
                st, msg = ("failed" if child.tag == "failure" else "error"), (child.get("message") or child.text or "")[:6000]
                break
            if child.tag == "skipped":
                st = "skipped"
        cases.append({"name": name, "title": tc.get("name") or "", "status": st, "message": msg, "seconds": round(secs, 2)})
    return cases


def code_hash(wt, skip=()):
    """One hash over the worktree's files (paths and content; ignored files and the globs in `skip` left out): two test
    runs with the same hash ran on the same code and the same suite.

    @relation(SF-BLD-012, scope=function)
    """
    return tree_hash(wt, [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard")
                          if not any(db.seg_match(f, g) for g in skip)])


def tree_hash(wt, files):
    """One hash over the paths and contents of these files of the worktree."""
    h = hashlib.sha256()
    for f in sorted(set(files)):
        p = Path(wt) / f
        if p.is_symlink():
            h.update(os.fsencode(f"{f}\0link {os.readlink(p)}\0"))
        elif p.is_file():
            h.update(os.fsencode(f"{f}\0{hashlib.sha256(p.read_bytes()).hexdigest()}\0"))
    return h.hexdigest()[:16]


def commit_files(repo, commit, only=None):
    """path -> (git mode, content) of a commit, read from the project's own repository without a checkout and without its
    attributes. `only`: globs."""
    from ...core.runner import git_cmd
    env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
    run = lambda *a, **k: subprocess.run(git_cmd(repo, *a), capture_output=True, check=True, env=env, **k).stdout
    meta, at, out = {}, 0, {}
    for e in run("ls-tree", "-r", "-z", "--full-tree", commit).split(b"\0"):
        m, _, path = e.partition(b"\t")
        path = os.fsdecode(path)
        if path and m.split()[1] == b"blob" and (only is None or any(db.seg_match(path, g) for g in only)):
            meta[path] = m.split()
    data = run("cat-file", "--batch", input=b"".join(x[2] + b"\n" for x in meta.values()))
    for f, x in meta.items():
        end = data.index(b"\n", at)
        n = int(data[at:end].split()[2])
        out[f], at = (x[0].decode(), data[end + 1:end + 1 + n]), end + n + 2
    return out


def worktree_files(wt, only=None):
    """The same for a worktree: the files code_hash reads. A file below a link is left out: it lies outside the worktree."""
    wt, out = Path(wt).resolve(), {}
    for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard"):
        p = wt / f
        if not f or only is not None and not any(db.seg_match(f, g) for g in only) or p.parent.resolve() != p.parent:
            continue
        if p.is_symlink():
            out[f] = "120000", os.fsencode(os.readlink(p))
        elif p.is_file():
            out[f] = "100755" if p.stat().st_mode & 0o100 else "100644", p.read_bytes()
    return out


def files_hash(files, skip=()):
    """The code_hash of such files."""
    h = hashlib.sha256()
    for f, (mode, blob) in sorted(files.items()):
        if not any(db.seg_match(f, g) for g in skip):
            h.update(os.fsencode(f + "\0") + (b"link " + blob if mode == "120000" else hashlib.sha256(blob).hexdigest().encode()) + b"\0")
    return h.hexdigest()[:16]


def commit_hash(repo, commit, skip=()):
    """@relation(SF-BLD-013, scope=function)"""
    return files_hash(commit_files(repo, commit), skip)


NOT_ARCHIVED = ["docs/context/**"]   # the environment survey describes the build machine


def write_archive(to, files, code, skip=()):
    """A source archive of exactly these files, without NOT_ARCHIVED. It is not made by `git archive`, which obeys the project's
    .gitattributes: they can leave files out and change others. Then it is read back: with the files left out on purpose it
    must have the checked code hash.

    @relation(SF-BLD-013, scope=function)"""
    kept = {f: x for f, x in files.items() if not any(db.seg_match(f, g) for g in NOT_ARCHIVED)}
    with tarfile.open(to, "w:gz", format=tarfile.PAX_FORMAT) as t:
        for f, (mode, blob) in sorted(kept.items()):
            i = tarfile.TarInfo(f)
            i.mtime, i.mode = int(time.time()), 0o755 if mode == "100755" else 0o644
            if mode == "120000":
                i.type, i.linkname = tarfile.SYMTYPE, os.fsdecode(blob)
            else:
                i.size = len(blob)
            t.addfile(i, io.BytesIO(blob) if i.isreg() else None)
    back = {f: x for f, x in files.items() if f not in kept}
    with tarfile.open(to) as t:
        for i in t:
            back[i.name] = ("120000", os.fsencode(i.linkname)) if i.issym() else ("100644", t.extractfile(i).read())
    if (got := files_hash(back, skip)) != code:
        raise BuildError(f"the source archive holds other files than the check saw (code hash {got}, checked {code})")


def outcomes(cases):
    """(step folder, case name) -> passed or failed, over every case of that name; other results are left out."""
    seen = {}
    for c in cases:
        seen.setdefault((c.get("step"), c["name"]), []).append(c["status"])
    return {k: "failed" if {"failed", "error"} & set(v) else "passed" for k, v in seen.items()
            if {"failed", "error"} & set(v) or set(v) == {"passed"}}


def rerun_failed(m, wt, out_dir, steps, cases):
    """Run each test step with a failing case once more on the unchanged code. Returns its steps and cases. A step that
    ran out of time, and a run with BROKEN_RUN or more failures, is not repeated: that is no unstable case.

    @relation(SF-BLD-012, scope=function)
    """
    n = sum(c["status"] in ("failed", "error") for c in cases)
    names = [s["name"] for s in steps if s["group"] == "tests" and s["rc"] not in (-9, None) and s.get("failed")]
    if not names or n >= BROKEN_RUN:
        return [], []
    out = Path(out_dir) / "rerun"
    again = run_group(m, "tests", wt, out, only=names, until=time.time() + RERUN_S)
    return [dict(s, group="rerun", name=s["name"].replace("tests:", "rerun:", 1)) for s in again], junit(out)


def smoke(m, wt, out_dir):
    """Start the service and run the probe in one sandbox (one network namespace, loopback only).

    @relation(SF-BLD-007, scope=function)
    """
    sm = m.get("smoke")
    if not sm:
        return {"name": "smoke", "group": "smoke", "rc": None, "seconds": 0, "tail": "no smoke step in the manifest"}
    job = fresh(Path(out_dir) / "smoke-job")   # the driver and its plan: the service can read them, not change them
    (job / "smoke_driver.py").write_text(SMOKE_DRIVER)
    spec = {"start": {"dir": sm["start"].get("dir", "."), "run": fill(sm["start"]["run"]), "env": sm["start"].get("env") or {}},
            "probe": {"dir": sm["probe"].get("dir", "."), "run": fill(sm["probe"]["run"]), "env": sm["probe"].get("env") or {}},
            "port": SMOKE_PORT, "ready_timeout_s": min(int(sm.get("ready_timeout_s", 30)), 90)}
    (job / "smoke.json").write_text(json.dumps(spec))
    r = bwrap(["/usr/bin/python3", "-I", "/job/smoke_driver.py", "/job/smoke.json"], wt, ".", Path(out_dir) / "smoke", timeout=180, overlay=True, job=job)
    return {"name": "smoke", "group": "smoke", **_short(r)}


def screens(m, wt, out_dir):
    """Start the service and take the manifest's screenshots with a headless browser, in one sandbox (loopback only).
    Each shot's command prints the URL to open (for example an authenticated deep link) on its last stdout line.
    A shot is taken only when its screen is showing: when the shot (or the screens template, `{name}` filled in) names a
    `ready` CSS selector, or the command prints a line `ready: <selector>` before the URL, the driver waits for that
    element and fails the shot if it never appears; without one it waits until the page stops changing. Two shots with
    different names and byte-identical images fail too: one of them shows the wrong screen.

    @relation(SF-BLD-008, scope=function)
    """
    sc = m.get("screens")
    if not sc:
        return {"name": "screens", "group": "screens", "rc": None, "seconds": 0, "tail": "no screens in the manifest", "files": []}
    b = browser()
    if not b:
        return {"name": "screens", "group": "screens", "rc": 1, "seconds": 0, "tail": "no headless browser on the runner machine", "files": []}
    own, job = Path(out_dir) / "screens", fresh(Path(out_dir) / "screens-job")
    (job / "screens_driver.py").write_text(SCREENS_DRIVER)
    spec = {"start": {"dir": sc["start"].get("dir", "."), "run": fill(sc["start"]["run"]), "env": sc["start"].get("env") or {}},
            "shots": [{"name": x["name"], "dir": x.get("dir", "."), "run": fill(x["run"]), "env": x.get("env") or {},
                       "width": int(x.get("width", 1440)), "height": int(x.get("height", 900)),
                       "wait_ms": min(int(x.get("wait_ms", 4000)), 20000),
                       "ready": x.get("ready") or (sc.get("ready") or "").replace("{name}", x["name"]) or None,
                       "ready_timeout_ms": min(int(x.get("ready_timeout_ms", sc.get("ready_timeout_ms", 15000))), 60000)}
                      for x in sc["shots"][:MAX_SHOTS]],
            "port": SMOKE_PORT, "ready_timeout_s": min(int(sc.get("ready_timeout_s", 30)), 90)}
    n = len(spec["shots"])
    limit = min(3600, 180 + 20 * n)
    spec["budget_s"] = max(limit * 0.7, limit - 300)   # the driver stops taking shots before the sandbox is killed, so its lines survive
    (job / "screens.json").write_text(json.dumps(spec))
    r = bwrap(["/usr/bin/python3", "-u", "-I", "/job/screens_driver.py", "/job/screens.json"], wt, ".", own,
              timeout=limit, overlay=True, browser_dir=Path(b).parent, job=job)

    odd = []

    def pngs(d, names):   # only what the driver writes: product code runs beside it. A link in place of the folder would show pictures of the host
        have = [] if d.is_symlink() else sorted(d.glob("*.png"))
        ok = [p for p in have if p.stem in names and plain(p, MAX_SHOT_MB) and p.stat().st_size > 0]
        odd.extend(p.name for p in have if p not in ok)
        return [str(p) for p in ok]
    files = pngs(own / "screens", {x["name"] for x in spec["shots"]})
    sheets = pngs(own / "sheets", {f"sheet-{k + 1:02d}" for k in range((n + 8) // 9)})
    res = {"name": "screens", "group": "screens", "files": files, "sheets": sheets, **_short(r)}
    if len(sc["shots"]) > MAX_SHOTS:   # a note, not a failure: the frozen manifest cannot be changed by the implementer
        res["note"] = f"the manifest declares {len(sc['shots'])} shots; the first {MAX_SHOTS} were taken"
    gone = sorted({x["name"] for x in spec["shots"]} - {Path(f).stem for f in files}) if r["rc"] == 0 else []   # else the driver names them
    res["problems"] = [*([f"{len(odd)} pictures not taken over (not declared, empty or over {MAX_SHOT_MB} MB): {odd[:5]}"] if odd else []),
                       *([f"declared screenshots without a usable picture: {gone[:20]}"] if gone else [])]
    return res


MAX_SHOTS = 160
MAX_SHOT_MB = 30


SCREENS_DRIVER = r'''
import json, os, socket, subprocess, sys, time
spec = json.load(open(sys.argv[1]))
os.mkdir("/out/screens")
def env(e):
    x = dict(os.environ); x.update({k: str(v).replace("{port}", str(spec["port"])) for k, v in e.items()}); return x
st = spec["start"]
srv = subprocess.Popen(st["run"], cwd=os.path.join("/work", st["dir"]), env=env(st["env"]), stdout=open("/out/screens-server.log", "w"), stderr=subprocess.STDOUT)
t0 = time.time(); up = False
while time.time() - t0 < spec["ready_timeout_s"]:
    if srv.poll() is not None: break
    try:
        socket.create_connection(("127.0.0.1", spec["port"]), timeout=1).close(); up = True; break
    except OSError: time.sleep(0.3)
if not up:
    srv.kill(); print("server did not listen"); print(open("/out/screens-server.log").read()[-2000:]); sys.exit(3)
import base64, hashlib, select
DEADLINE = time.time() + spec.get("budget_s", 1e9)   # past it the remaining shots fail fast, so every line is printed
class CDP:
    """The browser over --remote-debugging-pipe (fd 3 in, fd 4 out, NUL-separated JSON): no driver library needed."""
    def __init__(self):
        r1, w1 = os.pipe(); r2, w2 = os.pipe()
        def pre():
            os.dup2(r1, 3); os.dup2(w2, 4)
        self.p = subprocess.Popen(["/opt/browser/chrome-headless-shell", "--no-sandbox", "--headless", "--disable-gpu", "--hide-scrollbars",
                                   "--remote-debugging-pipe", "about:blank"], pass_fds=(3, 4), preexec_fn=pre,
                                  stdout=subprocess.DEVNULL, stderr=(log := open("/out/screens-browser.log", "a")))
        log.close()   # the child keeps its own copy
        os.close(r1); os.close(w2); self.w, self.r, self.n, self.buf = w1, r2, 0, b""
    def send(self, method, params=None, sid=None, timeout=30):
        self.n += 1; i = self.n; m = {"id": i, "method": method, "params": params or {}}
        if sid: m["sessionId"] = sid
        os.write(self.w, json.dumps(m).encode() + b"\0")
        end = time.time() + timeout
        while time.time() < end:
            while b"\0" not in self.buf:
                if not select.select([self.r], [], [], max(0.0, end - time.time()))[0]:
                    raise TimeoutError(method)
                c = os.read(self.r, 1 << 20)
                if not c: raise RuntimeError("the browser closed")
                self.buf += c
            raw, self.buf = self.buf.split(b"\0", 1); msg = json.loads(raw)
            if msg.get("id") == i:
                if "error" in msg: raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})
        raise TimeoutError(method)
    def js(self, sid, expr, timeout=30):
        r = self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True}, sid, timeout)
        return r.get("result", {}).get("value")
    def close(self):
        try: self.send("Browser.close", timeout=5)
        except Exception: pass
        try: self.p.wait(5)
        except Exception:
            self.p.kill()
            try: self.p.wait(5)
            except Exception: pass
        for fd in (self.w, self.r):
            try: os.close(fd)
            except OSError: pass
QUIET = """new Promise(res => { let last = Date.now(); const o = new MutationObserver(() => { last = Date.now(); });
  o.observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  const t0 = Date.now(); (function poll() { if (document.readyState === 'complete' && Date.now() - last > 500 || Date.now() - t0 > %d)
  { o.disconnect(); res(true); } else setTimeout(poll, 100); })(); })"""
SETTLE = "document.fonts.ready.then(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true)))))"
def shoot(cdp, sh, url, ready):
    t = cdp.send("Target.createTarget", {"url": "about:blank"})["targetId"]
    try:
        sid = cdp.send("Target.attachToTarget", {"targetId": t, "flatten": True})["sessionId"]
        cdp.send("Emulation.setDeviceMetricsOverride", {"width": sh["width"], "height": sh["height"], "deviceScaleFactor": 1, "mobile": False}, sid)
        cdp.send("Page.navigate", {"url": url}, sid)
        if ready:
            t0, sel = time.time(), json.dumps(ready)
            while True:
                try:
                    if cdp.js(sid, f"!!document.querySelector({sel})", timeout=10):
                        break
                except RuntimeError as e:   # the page navigated (a client redirect) while the check ran: poll again
                    if "browser closed" in str(e):
                        raise
                if time.time() > DEADLINE:
                    return "not taken, the screens step ran out of time"
                if time.time() - t0 > sh["ready_timeout_ms"] / 1000:
                    return f"the ready selector {ready} did not appear within {sh['ready_timeout_ms']} ms (the screen never showed)"
                time.sleep(0.1)
        else:
            cdp.js(sid, QUIET % sh["wait_ms"], timeout=sh["wait_ms"] / 1000 + 30)
        cdp.js(sid, SETTLE)
        png = base64.b64decode(cdp.send("Page.captureScreenshot", {"format": "png"}, sid, 60)["data"])
        open(f"/out/screens/{sh['name']}.png", "wb").write(png)
        return None
    finally:
        try: cdp.send("Target.closeTarget", {"targetId": t}, timeout=10)
        except Exception: pass
bad = 0
cdp = CDP()
for sh in spec["shots"]:
    if time.time() > DEADLINE:
        print(f"shot {sh['name']}: not taken, the screens step ran out of time"); bad += 1; continue
    try:
        p = subprocess.run(sh["run"], cwd=os.path.join("/work", sh["dir"]), env=env(sh["env"]), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print(f"shot {sh['name']}: its command did not finish within 60 s"); bad += 1; continue
    lines = [l.strip() for l in p.stdout.splitlines() if l.strip()]
    url = lines[-1] if lines else ""
    ready = sh.get("ready") or next((l[6:].strip() for l in reversed(lines[:-1]) if l.startswith("ready:")), None)
    if p.returncode != 0 or not url.startswith("http://127.0.0.1"):
        print(f"shot {sh['name']}: the command gave no loopback URL (exit {p.returncode}): {p.stderr[-300:]}"); bad += 1; continue
    if time.time() > DEADLINE:
        print(f"shot {sh['name']}: not taken, the screens step ran out of time"); bad += 1; continue
    try:
        err = shoot(cdp, sh, url, ready)
    except Exception as e:
        err = f"the browser failed: {type(e).__name__}: {str(e)[:300]}"
        cdp.close(); cdp = CDP()
    if err:
        print(f"shot {sh['name']}: {err}"); bad += 1
    else:
        print(f"shot {sh['name']}: ok" + (f" (ready {ready})" if ready else " (page settled)"))
cdp.close()
seen = {}
for f in sorted(os.listdir("/out/screens")):
    if f.endswith(".png"):
        seen.setdefault(hashlib.sha256(open(f"/out/screens/{f}", "rb").read()).hexdigest(), []).append(f[:-4])
for names in seen.values():
    if len(names) > 1:
        print(f"shots {', '.join(names)}: byte-identical images under different names (one of them shows the wrong screen)"); bad += 1
srv.terminate()
try: srv.wait(5)
except Exception: srv.kill()
# contact sheets: 3x3 labelled thumbnails per sheet, so a reviewer sees every screen at once
import html as _h
os.makedirs("/out/sheets", exist_ok=True)
shots = sorted(f for f in os.listdir("/out/screens") if f.endswith(".png"))
for k in range(0, len(shots), 9):
    cells = "".join(f"<figure><img src='file:///out/screens/{f}'><figcaption>{_h.escape(f)}</figcaption></figure>" for f in shots[k:k + 9])
    page = ("<html><head><style>body{margin:0;background:#777;font:14px sans-serif}main{display:grid;grid-template-columns:repeat(3,1fr);"
            "gap:10px;padding:10px}figure{margin:0;background:#fff}img{width:100%;display:block}figcaption{padding:4px 6px}</style></head>"
            f"<body><main>{cells}</main></body></html>")
    hp = f"/out/sheets/sheet-{k // 9 + 1:02d}.html"
    open(hp, "w").write(page)
    subprocess.run(["/opt/browser/chrome-headless-shell", "--no-sandbox", "--headless", "--disable-gpu", "--hide-scrollbars",
                    "--allow-file-access-from-files", "--window-size=1800,1250", "--virtual-time-budget=3000",
                    f"--screenshot=/out/sheets/sheet-{k // 9 + 1:02d}.png", "file://" + hp], capture_output=True, timeout=90)
sys.exit(1 if bad else 0)
'''


SMOKE_DRIVER = r'''
import json, os, socket, subprocess, sys, time
spec = json.load(open(sys.argv[1]))
def env(e):
    x = dict(os.environ); x.update({k: str(v).replace("{port}", str(spec["port"])) for k, v in e.items()}); return x
st = spec["start"]
srv = subprocess.Popen(st["run"], cwd=os.path.join("/work", st["dir"]), env=env(st["env"]), stdout=open("/out/smoke-server.log", "w"), stderr=subprocess.STDOUT)
t0 = time.time(); up = False
while time.time() - t0 < spec["ready_timeout_s"]:
    if srv.poll() is not None: break
    try:
        socket.create_connection(("127.0.0.1", spec["port"]), timeout=1).close(); up = True; break
    except OSError: time.sleep(0.3)
if not up:
    srv.kill(); print("server did not listen on port", spec["port"], "exit", srv.poll()); print(open("/out/smoke-server.log").read()[-3000:]); sys.exit(3)
pr = spec["probe"]
p = subprocess.run(pr["run"], cwd=os.path.join("/work", pr["dir"]), env=env(pr["env"]), capture_output=True, text=True, timeout=120)
print(p.stdout[-3000:]); print(p.stderr[-3000:], file=sys.stderr)
srv.terminate()
try: srv.wait(5)
except Exception: srv.kill()
sys.exit(p.returncode)
'''


def req_matrix(cases, wanted):
    """Requirement -> tests whose name cites it, and whether all of them passed.

    @relation(SF-BLD-003, scope=function)
    """
    out = {}
    for rid in wanted:
        mine = [c for c in cases if rid in case_reqs(c)]
        out[rid] = {"tests": len(mine), "passed": sum(c["status"] == "passed" for c in mine),
                    "failed": [c["name"] for c in mine if c["status"] in ("failed", "error")][:5],
                    "skipped": sum(c["status"] == "skipped" for c in mine),
                    "ok": bool(mine) and all(c["status"] == "passed" for c in mine)}   # a skipped test verifies nothing
    return out


def static_wp_refs(wt, files):
    refs = {}
    for f in files:
        try:
            for w in wp_ids((Path(wt) / f).read_text(errors="replace")):
                refs.setdefault(w, []).append(f)
        except OSError:
            pass
    return refs


def static_refs(wt, globs):
    """REQ ids cited in the test files (by path glob), from the files, not from the author's report."""
    from ...core.db import seg_match
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard")
             if f and any(seg_match(f, g) for g in globs)]
    refs = {}
    for f in files:
        try:
            for rid in req_ids((Path(wt) / f).read_text(errors="replace")):
                refs.setdefault(rid, []).append(f)
        except OSError:
            pass
    return files, refs


def licences(wt, m):
    """Licence of every installed npm package (from node_modules), flagged when it is on the banned list."""
    seen, banned = {}, []
    for p in m.get("packages", []):
        if p["tool"] != "npm":
            continue
        nm = Path(wt) / p.get("dir", ".") / "node_modules"
        for pj in list(nm.glob("*/package.json")) + list(nm.glob("@*/*/package.json")):
            try:
                d = json.loads(pj.read_text())
            except Exception:
                continue
            lic = d.get("license") if isinstance(d.get("license"), str) else json.dumps(d.get("license"))
            seen[d.get("name", pj.parent.name)] = lic
            if lic and BANNED_LICENCES.search(lic):
                banned.append(f"{d.get('name')}: {lic}")
    return seen, banned


def summary(steps):
    return [{k: s[k] for k in ("name", "group", "rc", "seconds", "tail", "failed", "cases", "kept", "excused") if k in s} for s in steps]


QUIET_WAIT_S = int(os.environ.get("FACTORY_QUIET_WAIT_S", "120"))   # tests of the factory set 0


def wait_quiet(max_s=QUIET_WAIT_S):
    """Timing-sensitive tests (render and latency budgets) are meaningless on a saturated machine: wait until the
    1-minute load is under 3/4 of the cores, at most max_s. Returns the load seen and how long it waited."""
    cores = os.cpu_count() or 1
    t0 = time.time()
    while True:
        load = os.getloadavg()[0]
        if load < 0.75 * cores or time.time() - t0 >= max_s:
            return {"load_1m": round(load, 1), "cores": cores, "waited_s": round(time.time() - t0), "quiet": load < 0.75 * cores}
        time.sleep(30)


def full_run(wt, out_dir, with_smoke=False, with_build=False, only_tests=None, stop_dead=False):
    """Install, checks, (build), tests, (smoke). Returns steps, test cases and the manifest.
    `only_tests`: run only these test steps (a focused check); None runs them all."""
    m = load_manifest(wt)
    probs = manifest_problems(m, wt)
    if probs:
        raise BuildError("; ".join(probs))
    steps = install(m, wt, out_dir)
    if any(s["rc"] != 0 for s in steps):
        return m, steps, []
    steps += run_group(m, "checks", wt, out_dir)
    if with_build:
        steps += run_group(m, "build", wt, out_dir)
    q = wait_quiet()
    steps.append({"name": "machine load before tests", "group": "env", "rc": 0, "seconds": q["waited_s"],
                  "tail": f"1-min load {q['load_1m']} on {q['cores']} cores after waiting {q['waited_s']} s"
                          + ("" if q["quiet"] else ": still busy, timing budgets in the tests may fail for this reason")})
    steps += run_group(m, "tests", wt, out_dir, only=only_tests, stop_dead=stop_dead)
    cases = junit(out_dir)
    if with_smoke:
        steps.append(smoke(m, wt, out_dir))
    return m, steps, cases


# Product code that reaches into the test harness or the report folder (a frozen test can be made to pass by
# patching assert inside the product). Scanned in the work-package scopes, never in the test globs.
TAMPER_RX = re.compile(r"""(['"](node:)?(test|assert(/strict)?)['"]|\bimport\s+(pytest|unittest|_pytest)\b|\bfrom\s+(pytest|unittest|_pytest)\b|"""
                       r"""['"]/out(/|['"])|junit|report\.xml|--test-reporter|getBuiltinModule|createRequire)""")
TAMPER_FILES = re.compile(r"(^|/)(conftest\.py|sitecustomize\.py|usercustomize\.py|[^/]*\.pth|pytest\.ini|\.pytest\.ini|tox\.ini|setup\.cfg)$")


def tamper_scan(wt, scopes, test_globs):
    """@relation(SF-BLD-006, scope=function)"""
    from ...core.db import seg_match
    hits = []
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard") if f]
    for f in files:
        if not any(seg_match(f, g) for g in scopes) or any(seg_match(f, g) for g in test_globs):
            continue
        if TAMPER_FILES.search(f):
            hits.append(f"{f}: interpreter or test-runner hook file in product code")
            continue
        if not f.endswith((".ts", ".tsx", ".js", ".mjs", ".cjs", ".py", ".mts", ".cts")):
            continue
        try:
            for n, line in enumerate((Path(wt) / f).read_text(errors="replace").splitlines(), 1):
                if TAMPER_RX.search(line):
                    hits.append(f"{f}:{n}: {line.strip()[:120]}")
        except OSError:
            pass
    return hits


TEST_FILE_RX = re.compile(r"(\.(test|spec)\.[cm]?[jt]sx?$|[-_]test\.[cm]?[jt]sx?$|(^|/)test-[^/]*\.[cm]?[jt]sx?$|(^|/)test_[^/]*\.py$|_test\.py$"
                          r"|(^|/)tests?/(?!.*(fixture|helper|conftest))[^/]*\.[cm]?[jt]sx?$)")
COMMENT_RX = re.compile(r"^\s*(//|#|\*|/\*)")
TEST_DECL_RX = re.compile(r"(^|[^\w.])(test|it)\s*\(\s*[`'\"]|^\s*(async\s+)?def\s+test_\w*\s*\(", re.M)
SKIP_RX = re.compile(r"\b(test|it|describe)\.(skip|todo)\b|\{\s*(skip|todo)\s*:\s*(true|[\x22\x27])|pytest\.mark\.(skip|xfail)(?![a-z])|@unittest\.skip")


def declared_tests(wt, files):
    """Test declarations in the frozen test files (a floor for the number of cases a green run must report),
    and declarations that skip.
    @relation(SF-BLD-003, scope=function)
    """
    n, skips = 0, []
    for f in files:
        if not TEST_FILE_RX.search(f):   # fixtures, helpers and conftest declare no test cases
            continue
        try:
            t = "\n".join(l for l in (Path(wt) / f).read_text(errors="replace").splitlines() if not COMMENT_RX.match(l))
        except OSError:
            continue
        n += len(TEST_DECL_RX.findall(t))
        skips += [f"{f}: {m.group(0)}" for m in SKIP_RX.finditer(t)]
    return n, skips


# ---- fixed test ids (projects with pack.test_ids) ---------------------------------------------------------------------
# A line `@test TST-0042 REQ-014 WP-03` in a comment of the test file declares the id and holds its links. The test's name
# carries the id, because the name is all a JUnit report of any test runner gives back: `TST-0042 rejects ...`, or
# `test_tst_0042_rejects_...` in Python. A repeated case adds its parameter: `TST-0042[no-key] ...`, pytest's own `[no-key]`.

MARK_RX = re.compile(r"^\s*(?://|#|\*|/\*+)\s*@test\s+TST-(\d{4})\b(.*)$")
TID_RX = re.compile(r"(?i)(?<![a-z0-9])tst[-_](\d{4})(?!\d)(?:\[([^\]]*)\])?")
DECL_NAME_RX = re.compile(r"(?:^|[^\w.])(?:test|it)\s*\(\s*([`'\"])(.*?)\1|^\s*(?:async\s+)?def\s+(test_\w*)\s*\(([^)]*)", re.M)


def test_marks(wt, globs):
    """The tests the files under the test globs declare, and what is wrong with the declarations: (marks, problems).
    A mark: id -> file, reqs, wps, args (of a Python test) and version, `<hash of its file>.<hash of the support files>`:
    support is every file under the globs that declares no test, so a changed fixture gives every test a new version.

    @relation(SF-TRC-005, scope=function)
    """
    files = [f for f in git_z(wt, "ls-files", "--cached", "--others", "--exclude-standard") if f and any(db.seg_match(f, g) for g in globs)]
    marks, named, p, bare, linked, own = {}, {}, [], [], [], set()
    for f in files:
        try:
            lines = (Path(wt) / f).read_text(errors="replace").splitlines()
        except OSError:
            continue
        here = {}
        for m in filter(None, map(MARK_RX.match, lines)):
            tid = f"TST-{m.group(1)}"
            if tid in marks or tid in here:
                p.append(f"{tid} has more than one @test line ({(marks.get(tid) or here[tid])['file']}, {f})")
                continue
            here[tid] = {"file": f, "reqs": req_ids(m.group(2)), "wps": wp_ids(m.group(2)), "args": set()}
            if not (here[tid]["reqs"] or here[tid]["wps"]):
                p.append(f"{tid} ({f}): its @test line names no requirement and no work package")
        code = "\n".join(l for l in lines if not COMMENT_RX.match(l))
        for m in DECL_NAME_RX.finditer(code) if TEST_FILE_RX.search(f) else ():
            name = m.group(2) if m.group(3) is None else m.group(3)
            if req_ids(name) or wp_ids(name):
                linked.append(f"{f}: {name[:80]}")
            t = TID_RX.search(name)
            if not t:
                bare.append(f"{f}: {name[:80]}")
                continue
            tid = f"TST-{t.group(1)}"
            named.setdefault(tid, []).append(f)
            if tid in here:
                here[tid]["args"] = {a.split(":")[0].split("=")[0].strip() for a in (m.group(4) or "").split(",")}
        used = {f"TST-{d}" for d, _ in TID_RX.findall(code)}
        if lost := sorted(set(here) - used):
            p.append(f"@test lines in {f} without a test of that id in the file: {lost[:10]}")
        if loose := sorted({t for t, fs in named.items() if f in fs} - set(here)):
            p.append(f"tests in {f} without their @test line in the file: {loose[:10]}")
        own |= {f} if here else set()
        marks.update(here)
    p += [f"{t} names {len(fs)} tests ({', '.join(sorted(set(fs)))})" for t, fs in sorted(named.items()) if len(fs) > 1]
    p += [f"{len(bare)} tests have no id in their name: {bare[:8]}"] if bare else []
    p += [f"{len(linked)} test names hold a requirement or work package id, which belongs in the @test line: {linked[:8]}"] if linked else []
    support = tree_hash(wt, [f for f in files if f not in own])[:8]
    for m in marks.values():
        m["version"] = f"{tree_hash(wt, [m['file']])[:8]}.{support}"
    return marks, [f"test ids: {x}" for x in p]


def mark_cases(cases, marks, files):
    """Give each reported case its id, parameter and links. Returns what is wrong: a case without a declared id, two cases
    of one step with the same id and parameter, a pytest parameter that is only a position. The entry of a file that could
    not be loaded (the red suite) is no test, and a partial log names groups too: neither is judged.

    @relation(SF-TRC-005, scope=function)
    """
    def is_file(title):
        t = title.replace("/", ".")
        return any(x == t or x.endswith("." + t) or t.endswith("." + x) for x in names)
    names = {x.replace("/", ".") for f in files for x in (f, f.rsplit(".", 1)[0])}
    none, twice, place, seen = [], [], [], set()
    for c in cases:
        title = c.get("title", c["name"])
        t = TID_RX.search(title)
        tid = f"TST-{t.group(1)}" if t else None
        mark = marks.get(tid)
        c.update(id=tid if mark else None, param="", reqs=mark["reqs"] if mark else set(), wps=mark["wps"] if mark else set())
        if not mark:
            if not (c.get("partial") or title and is_file(title) or c["name"].startswith("(report ")):
                none.append(c["name"][:120])
            continue
        c["param"] = title[title.index("[") + 1:-1] if title.startswith("test_") and title.endswith("]") else t.group(2) or ""
        key = (c.get("step"), tid, c["param"])
        if key in seen:
            twice.append(f"{tid}[{c['param']}]")
        seen.add(key)
        if any((n := re.fullmatch(r"(\w*?)\d+", x)) and n.group(1) in mark["args"] - {""} for x in c["param"].split("-")):
            place.append(f"{tid}[{c['param']}]")
    return ([f"test ids: {len(none)} reported cases have no declared id: {none[:8]}"] if none else []) + (
        [f"test ids: repeated cases without a parameter of their own: {sorted(set(twice))[:8]}"] if twice else []) + (
        [f"test ids: pytest parameters that are only a position (give each its own name with `ids`): {place[:8]}"] if place else [])


def suite_tests(files):
    """id -> its links and its text (the words from its @test line to the next one, without the id) in these test files."""
    out = {}
    for f, (mode, blob) in sorted(files.items()):
        tid = None
        for line in blob.decode(errors="replace").splitlines() if mode != "120000" else ():
            if m := MARK_RX.match(line):
                tid = f"TST-{m.group(1)}"
                tid = None if tid in out else tid   # named twice: test_marks reports it
                if tid:
                    out[tid] = {"links": req_ids(m.group(2)) | wp_ids(m.group(2)), "text": []}
            elif tid:
                out[tid]["text"] += re.findall(r"\w+|[^\w\s]", TID_RX.sub("", line))
    return out


SAME_TEST = 0.5   # share of common words. A test changed between two suites of one project kept 0.72 or more; of two different tests 95 % share less than 0.5


def id_changes(old, new):
    """Test ids that no longer mean what they meant in the earlier suite, and links that got lost. A report, no fault: a test
    may change for good reasons.

    @relation(SF-TRC-005, scope=function)"""
    out, words = [], lambda t: {w for w in t if len(w) > 2}
    where = {}
    for t, x in old.items():
        where.setdefault(tuple(x["text"]), t)
    for t, x in sorted(old.items()):
        if t not in new:
            out.append(f"{t} is gone")
            continue
        n = new[t]
        if n["text"] != x["text"]:
            a, b, from_ = words(x["text"]), words(n["text"]), where.get(tuple(n["text"]))
            if from_:
                out.append(f"{t} now names the test that was {from_}")
            elif len(a & b) < SAME_TEST * min(len(a), len(b)):
                out.append(f"{t} has another text: hardly a word of the earlier test is left")
        if lost := sorted(x["links"] - n["links"]):
            out.append(f"{t} lost its link to {', '.join(lost)}" + ("" if n["links"] & x["links"] else ": no earlier link is left"))
    return out


def stray_changes(wt, keep_globs):
    """Worktree changes a runner step made outside the paths it may write (locks): undone, and reported as a
    check problem (a bounded fix round), not left for the merge to refuse.
    @relation(SF-SAF-002, scope=function)
    """
    from ...core.db import seg_match
    stray = []
    for line in git_z(wt, "status", "--porcelain", "--untracked-files=all", "--no-renames"):
        path = line[3:]
        if path and not any(seg_match(path, g) for g in keep_globs):
            stray.append(path)
    for path in stray:
        if git(wt, "ls-files", "--error-unmatch", "--", path, check=False).returncode == 0:
            git(wt, "checkout", "--", path, write="tree", check=False)
        else:
            try:
                (Path(wt) / path).unlink()
            except OSError:
                pass
    return stray
