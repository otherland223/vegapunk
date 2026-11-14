"""Grading of one trial (E3, pass 7): no agent grades.

The runner copies an allowlist of regular files from the trial's /work into a separate root (no link is followed,
no path outside /work is read). Each hidden test is a list of calls with expected values, kept in the experiment
store as `cases.json`. Per test, a bwrap sandbox (no network, read-only solution, fresh /tmp, no hidden file mounted)
gets only the calls' inputs on stdin, calls the solution's functions with `python3 -I` and a timeout, and prints the
return values as JSON. The host compares them with the expected values, which never enter the sandbox. So a value
that only claims to be equal (an object whose __eq__ is always true), a forged result line or code that walks the
stack in the sandbox cannot make a test pass: the sandbox holds nothing that says what the right answer is.
"""
import fnmatch
import json
import os
import secrets
import shutil
import stat
import subprocess
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parent / "sandbox" / "grade.py"
CASES = "cases.json"
BANNED = {"conftest.py", "sitecustomize.py", "usercustomize.py", "pytest.ini", "setup.cfg", "tox.ini", "pyproject.toml"}
MAX_FILE = 1 << 20
MAX_OUT = 16 << 20   # bytes of sandbox output read back (the sandbox's file size limit is the same)
TEST_TIMEOUT = 60
PREFIX = "FACTORY-GRADE"


def match(parts, pat):
    """Segment by segment glob match. A `**` segment matches zero or more segments."""
    if not pat:
        return not parts
    if pat[0] == "**":
        return any(match(parts[i:], pat[1:]) for i in range(len(parts) + 1))
    return bool(parts) and fnmatch.fnmatchcase(parts[0], pat[0]) and match(parts[1:], pat[1:])


def allowed(rel, patterns):
    """True if rel matches a pattern, and is no banned or stdlib-shadowing file."""
    parts = rel.split("/")
    name = parts[-1]
    if name in BANNED or name.endswith(".pth") or not name.endswith(".py") or any(p.startswith(".") for p in parts):
        return False
    if len(parts) == 1 and name[:-3] in sys.stdlib_module_names:
        return False
    return any(match(parts, pat.split("/")) for pat in patterns)


def _inside(root, full):
    return os.path.realpath(full).startswith(root + os.sep)


def regular_files(root):
    """{relative path: lstat} of the regular files under root. No symlink is followed (file or folder), and a path whose
    real path leaves root is skipped, so a link the agent planted cannot make the host read outside /work."""
    root = os.path.realpath(root)
    out = {}
    for d, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [x for x in dirs if not os.path.islink(os.path.join(d, x))]
        for f in files:
            full = os.path.join(d, f)
            try:
                st = os.lstat(full)
            except OSError:
                continue
            if stat.S_ISREG(st.st_mode) and _inside(root, full):
                out[os.path.relpath(full, root).replace(os.sep, "/")] = st
    return out


def read_regular(root, rel, limit=MAX_FILE):
    """The bytes of root/rel if it is a regular file inside root and no larger than limit, else None. Opened with
    O_NOFOLLOW and checked again after the open, so a link swapped in after the walk is not followed."""
    root = os.path.realpath(root)
    full = os.path.join(root, rel)
    if not _inside(root, full):
        return None
    try:
        fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > limit:
            return None
        return f.read(limit + 1)[:limit]


def copy_allowlisted(work, dest, patterns):
    """Copy regular files (no links, nothing outside work) that match the allowlist. Returns the copied relative paths."""
    dest = Path(dest)
    out = []
    for rel, st in sorted(regular_files(work).items()):
        if not allowed(rel, patterns) or st.st_size > MAX_FILE:
            continue
        b = read_regular(work, rel)
        if b is None:
            continue
        q = dest / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(b)
        out.append(rel)
    return out


def load_cases(hidden):
    """The hidden tests: [{name, calls: [{module, fn, args, expected}]}], read on the host only."""
    return json.loads((Path(hidden) / CASES).read_text())["tests"]


def canon(v):
    """Canonical JSON text of a value: true and 1 differ, a list subclass is only its items."""
    return json.dumps(v, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sandbox_cmd(src, mem_mb=2048):
    """The grading sandbox: the copied solution and the harness, nothing of the hidden tests."""
    return ["bwrap", "--ro-bind", "/usr", "/usr", "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
            "--symlink", "usr/bin", "/bin", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--setenv", "HOME", "/tmp",
            "--ro-bind", str(Path(src).resolve()), "/grade/src", "--ro-bind", str(HARNESS), "/grade/harness.py", "--chdir", "/tmp",
            "/usr/bin/prlimit", f"--as={mem_mb << 20}", f"--fsize={MAX_OUT}", "--",
            "/usr/bin/python3", "-I", "/grade/harness.py"]


def payload(nonce, calls):
    """What the sandbox gets on stdin: the nonce and the inputs, never an expected value."""
    return json.dumps({"nonce": nonce, "calls": [{"module": c["module"], "fn": c["fn"], "args": c["args"]} for c in calls]})


def parse_output(text, nonce, n):
    """The n results of one sandbox run, or None unless there is exactly one well-formed result line."""
    lines = [x for x in text.splitlines() if x.startswith(f"{PREFIX} {nonce} ")]
    if len(lines) != 1:
        return None
    try:
        vals = json.loads(lines[0][len(PREFIX) + len(nonce) + 2:])
    except ValueError:
        return None
    return vals if isinstance(vals, list) and len(vals) == n else None


def run_test(src, test, root, timeout):
    """Run one hidden test: only the inputs go into the sandbox, the comparison runs here."""
    nonce = secrets.token_hex(16)
    calls = test["calls"]
    out_file = Path(root) / f"out-{nonce}.txt"
    try:
        with open(out_file, "wb") as fo:
            rc = subprocess.run(sandbox_cmd(src), input=payload(nonce, calls).encode() + b"\n", stdout=fo,
                                stderr=subprocess.DEVNULL, timeout=timeout).returncode
    except subprocess.TimeoutExpired:
        rc = "timeout"
    with open(out_file, "rb") as f:
        f.seek(max(0, out_file.stat().st_size - MAX_OUT))
        text = f.read(MAX_OUT).decode("utf-8", "replace")
    out_file.unlink()
    vals = None if rc == "timeout" else parse_output(text, nonce, len(calls))
    ok = vals is not None and all(isinstance(v, dict) and v.get("ok") is True and "value" in v
                                  and canon(v["value"]) == canon(c["expected"]) for v, c in zip(vals, calls))
    return {"test": test["name"], "passed": ok, "rc": rc}


def grade(work, hidden, root, patterns, timeout=TEST_TIMEOUT):
    """Grade the files in work against the hidden tests. root: a fresh host folder for this grading.
    Returns {copied, tests: [{test, passed, rc}], passed, total, share, all_pass}."""
    root = Path(root)
    shutil.rmtree(root, ignore_errors=True)
    src = root / "src"
    src.mkdir(parents=True)
    copied = copy_allowlisted(work, src, patterns)
    results = [run_test(src, t, root, timeout) for t in load_cases(hidden)]
    n = len(results)
    k = sum(r["passed"] for r in results)
    shutil.rmtree(root, ignore_errors=True)
    return {"copied": copied, "tests": results, "passed": k, "total": n, "share": (k / n) if n else 0.0,
            "all_pass": int(n > 0 and k == n)}
