"""Self-runs: the implementer's one tool to run the frozen tests, the static checks and the build itself.

A small MCP server over stdio, started by the agent's Claude Code from a config file the runner wrote outside the
worktree. It has one tool, `run_tests`, whose only argument is a list of test step names of the frozen build manifest.
There is no command, path or option to pass, so there is nothing to chain or to escape from. Without the server (a bad
config, a crash) the tool is gone and the run goes on as before: a mistake here takes the tool away, it opens nothing.

What a call does: it checks that every frozen file still has its frozen hash, copies the worktree's files into a fresh
folder in the run's own folder, and runs the steps there with the runner's sandbox code (build.py). Nothing the steps
write comes back into the worktree. The network is on only while the dependencies install, and then only frozen
manifests and lock files are present, no file an agent wrote.

The result is help for the implementer. The runner's own check stays the only gate. Each call is one line pair in
`selfruns.jsonl` in the run's folder, which the runner copies into the ledger when the run ends.
"""
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from ...core import db
from ...core.sandbox import git, git_z, rm_tree, room
from . import build

SERVER, TOOL = "factory", "run_tests"
TOOL_NAME = f"mcp__{SERVER}__{TOOL}"   # Claude Code's name for it: the allow list and the guard use this one
RUNS_PER_TASK = 12    # self-runs of one task, over all its attempts
RUN_S = 900           # one self-run, install included
TASK_S = 3000         # all self-runs of one task (the implement task's own time limit is longer by this)
MIN_S = 30            # with less time left a run is refused
LOG = "selfruns.jsonl"
MAX_FAILURES, MESSAGE_BUDGET, TAIL = 20, 12000, 1500
MAX_PRINTED, PRINTED_BUDGET = 400, 8000   # characters of what passing tests print: of one test, of all
LOCK_OF = {"npm": "package-lock.json", "uv": "uv.lock"}


def entries(run_dirs):
    """The self-runs in the log files of these run folders: one dict each, a cut-off run with result 'cut off'."""
    out = []
    for d in run_dirs:
        f, mine = Path(d) / LOG, {}
        for line in f.read_text().splitlines() if f.is_file() else []:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            mine[e["n"]] = {"result": "cut off", **mine.get(e["n"], {}), **e}
        out += mine.values()
    return out


def used(run_dirs):
    """(runs, seconds) a task has used. A run that was cut off counts with its full time."""
    es = entries(run_dirs)
    return len(es), sum(e.get("seconds", RUN_S) for e in es)


def step_names(m):
    return [f"tests: {s.get('name', i)}" for i, s in enumerate(m.get("tests", []))]


def servers(cfg_file):
    """The MCP server entry: the factory's own code under the system Python, isolated from the worktree and the environment."""
    root = str(Path(__file__).resolve().parents[3])
    env = {"FACTORY_STATE": str(db.STATE), "HOME": str(Path.home()), "PATH": "/usr/local/bin:/usr/bin:/bin",   # bwrap may be a newer one in /usr/local
           **{k: os.environ[k] for k in ("FACTORY_BROWSER", db.TEST_MARK) if k in os.environ}}
    return {SERVER: {"type": "stdio", "command": "/usr/bin/python3", "alwaysLoad": True, "timeout": (RUN_S + 180) * 1000, "env": env,
                     "args": ["-I", "-c", f"import sys; sys.path.insert(0, {root!r}); from factory.packs.software.selfrun import main; main()",
                              str(cfg_file)]}}


class Refused(Exception):
    pass


class SelfRun:
    """@relation(SF-BLD-011, scope=function)"""

    def __init__(self, cfg):
        self.wt, self.run_dir = Path(cfg["worktree"]).resolve(), Path(cfg["run_dir"])
        self.frozen, self.names, self.default = cfg["frozen"], cfg["steps"], cfg["default"]
        self.stop, self.before = Path(cfg["stop"]), cfg["used"]   # used: runs and seconds of earlier attempts of the task
        self.work = self.run_dir / "work"

    def left(self):
        n, s = used([self.run_dir])
        return RUNS_PER_TASK - self.before[0] - n, TASK_S - self.before[1] - s

    def schema(self):
        return {"type": "object", "additionalProperties": False, "properties": {"steps": {
            "type": "array", "items": {"type": "string", "enum": self.names}, "uniqueItems": True,
            "description": "Test steps to run after the static checks and the build. Left out: " + (
                "the steps that failed in the last check" if self.default != self.names else "every step")
            + ". An empty list: static checks and build only."}}}

    def check(self, args):
        """The step names of a call. Anything that is not exactly a known step name is refused."""
        if not isinstance(args, dict) or set(args) - {"steps"}:
            raise Refused("the only argument is steps")
        steps = args.get("steps", self.default)
        if not isinstance(steps, list) or any(not isinstance(s, str) or s not in self.names for s in steps):
            raise Refused(f"steps must be a list of these names: {self.names}")
        return steps

    def log(self, **e):
        with (self.run_dir / LOG).open("a") as f:
            f.write(json.dumps(e) + "\n")

    def call(self, args):
        steps = self.check(args)
        if self.stop.exists():
            raise Refused("factory STOP file present")
        runs, secs = self.left()
        if runs < 1 or secs < MIN_S:
            raise Refused("the self-runs of this task are used up: finish the work, the runner checks it")
        n, t0 = RUNS_PER_TASK - runs + 1, time.time()
        self.log(n=n, t=t0, steps=steps)
        try:
            res = self.run(steps, n, t0 + min(RUN_S, secs))
        except Exception as e:   # whatever it is, the run gets its end line: one without it counts with its full time
            res = {"result": "not run", "why": f"{type(e).__name__}: {e}"[:600]}
        try:
            for d in self.work.glob("run-*"):
                rm_tree(d)
        except OSError as e:   # the next run does not use it; the runner removes the run folder
            res = dict(res, cleanup=str(e)[:200])
        took = round(time.time() - t0, 1)
        self.log(n=n, seconds=took, result=res["result"], **{k: res[k] for k in ("why", "code", "cases", "failed") if k in res})
        return {**res, "self_run": n, "self_runs_left": runs - 1, "seconds": took,
                "note": "Help for your work, not a gate: the runner's own check decides. /work is your worktree's root."}

    # ---- the copy -------------------------------------------------------------------------------------------------

    def files(self):
        """The worktree's own files (tracked or new, nothing ignored). Links are left out: a link could name a file outside."""
        for f in git_z(self.wt, "ls-files", "--cached", "--others", "--exclude-standard"):
            p = self.wt / f
            if build.plain(p) and p.lstat().st_nlink == 1 and p.resolve() == p:
                yield f

    def verify_frozen(self, root):
        bad = [f for f, h in self.frozen.items()
               if not build.plain(root / f) or hashlib.sha256((root / f).read_bytes()).hexdigest() != h]
        if bad:
            raise Refused(f"frozen files differ from their frozen state: {bad[:5]}")

    def base(self, m, until):
        """The installed dependencies, made once per run of the agent from the frozen manifests and the committed locks:
        no file an agent wrote is there while the network is on."""
        base, ok = self.work / "base", self.work / "base.ok"
        if ok.exists():
            return base
        rm_tree(base)
        base.mkdir(parents=True)
        from .pack import MANIFEST_GLOBS
        want = [f for f in self.frozen if any(db.seg_match(f, g) for g in MANIFEST_GLOBS)]
        for f in want:
            (base / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.wt / f, base / f)
        for p in m.get("packages", []):   # locks are not frozen, so they come from the commit, not from the worktree
            f = (Path(p.get("dir", ".")) / LOCK_OF[p["tool"]]).as_posix()
            g = git(self.wt, "show", "--no-textconv", f"HEAD:{f}", check=False)
            if g.returncode == 0:
                (base / f).write_bytes(g.stdout)
        for s in build.install(m, base, self.work / "run-install", until=until):
            if s["rc"] != 0:
                raise build.BuildError(f"{s['name']} failed: {s['tail'][-400:]}")
        ok.touch()
        return base

    def run(self, steps, n, until):
        if full := room(str(self.run_dir)):
            raise Refused(full)
        self.verify_frozen(self.wt)
        m = build.load_manifest(self.wt)
        if probs := build.manifest_problems(m, self.wt):
            raise build.BuildError("; ".join(probs))
        base, stage, out = self.base(m, until), self.work / f"run-{n}" / "tree", self.work / f"run-{n}" / "out"
        stage.parent.mkdir(parents=True)
        subprocess.run(["cp", "-a", "--reflink=auto", str(base), str(stage)], check=True, capture_output=True)
        code = build.code_hash(self.wt)
        for f in self.files():
            (stage / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(self.wt / f, stage / f, follow_symlinks=False)
        (stage / ".git").write_text("gitdir: /none\n")   # read-only and useless in the sandbox, as in the runner's check
        self.verify_frozen(stage)   # what runs is what was frozen
        done = [s for group in ("checks", "build") for s in build.run_group(m, group, stage, out, until=until)]
        self.verify_frozen(stage)   # a build step can write the copy
        if steps:
            done += build.run_group(m, "tests", stage, out, only=steps, until=until, printed=True)
        return dict(report(done, build.junit(out)), code=code)


def report(steps, cases):
    """What the implementer gets: the failing cases, what passing tests print (a measured number for a page), and the output of a failing step only where no case explains it."""
    bad = [c for c in cases if c["status"] in ("failed", "error")]
    skipped = sum(c["status"] == "skipped" for c in cases)
    per = max(300, min(3000, MESSAGE_BUDGET // max(1, min(len(bad), MAX_FAILURES))))
    not_run = [s["name"] for s in steps if s["rc"] is None]
    rows = []
    for s in steps:
        row = {k: s[k] for k in ("name", "rc", "seconds", "cases", "failed") if k in s}
        if s["rc"] not in (0, None) and not s.get("failed"):
            row["output"] = s["tail"][-TAIL:]
        if s["group"] == "tests" and s["rc"] is not None and not s.get("report_ok"):
            row["problem"] = "no JUnit report"
        rows.append(row)
    printed, room_left = [], PRINTED_BUDGET
    said = [c for c in cases if c.get("printed")]
    each = max(80, min(MAX_PRINTED, PRINTED_BUDGET // max(1, len(said))))
    for c in said:
        text = c["printed"]
        if len(text) > each:   # at a space or line end: half a number would look like a whole one
            text = re.sub(r"\S*\Z", "", text[:each + 1]).rstrip() + " [cut]"
        room_left -= len(text) + len(c["name"][:300])
        if room_left < 0:
            break
        printed.append({"name": c["name"][:300], "printed": text})
    red = bool(bad or skipped) or any(s["rc"] not in (0, None) for s in steps) or any("problem" in r for r in rows)
    return {"result": "fail" if red else "incomplete" if not_run else "pass", "steps": rows, "cases": len(cases), "failed": len(bad),
            "skipped": skipped, "failures": [{"name": c["name"][:300], "message": c["message"][:per]} for c in bad[:MAX_FAILURES]],
            **({"printed": printed} if printed else {}), **({"more_printed": len(said) - len(printed)} if len(said) > len(printed) else {}),
            **({"more_failures": len(bad) - MAX_FAILURES} if len(bad) > MAX_FAILURES else {}), **({"not_run": not_run} if not_run else {})}


# ---- the server -----------------------------------------------------------------------------------------------------


def serve(sr, stdin, stdout):
    """JSON-RPC lines on stdio. Calls run one after another; the end of stdin (the agent is gone) ends the process, and
    with it a sandbox that still runs."""
    lock, calls = threading.Lock(), queue.Queue()

    def send(rid, **body):
        with lock:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, **body}) + "\n")
            stdout.flush()

    def read():
        try:
            for line in stdin:
                try:
                    q = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(q, dict) or q.get("id") is None:
                    continue   # a notification
                rid, method, par = q["id"], q.get("method"), q.get("params") or {}
                if method == "initialize":
                    send(rid, result={"protocolVersion": par.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                                      "serverInfo": {"name": SERVER, "version": "1"}})
                elif method == "ping":
                    send(rid, result={})
                elif method == "tools/list":
                    send(rid, result={"tools": [{"name": TOOL, "inputSchema": sr.schema(), "description":
                         "Run the frozen tests on your current files in the factory's sandbox: static checks, build, then the named test "
                         f"steps. No network. At most {RUN_S} s per call and {RUNS_PER_TASK} calls per task. Returns the failing cases and what passing tests print."}]})
                elif method == "tools/call" and par.get("name") == TOOL:
                    calls.put((rid, par.get("arguments") or {}))
                else:
                    send(rid, error={"code": -32601, "message": f"unknown method or tool: {method}"})
        finally:
            calls.put(None)
            if stdin is sys.stdin:
                os._exit(0)

    threading.Thread(target=read, daemon=True).start()
    while (c := calls.get()) is not None:
        try:
            res, err = sr.call(c[1]), False
        except Exception as e:   # refused or broken: an error result, never a pass
            res, err = {"result": "refused", "why": f"{e}"[:600]}, True
        send(c[0], result={"content": [{"type": "text", "text": json.dumps(res, indent=1, ensure_ascii=False)}], "isError": err})


def main():
    serve(SelfRun(json.loads(Path(sys.argv[1]).read_text())), sys.stdin, sys.stdout)
