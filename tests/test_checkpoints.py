"""Checkpointed sandbox runs (docs/CHECKPOINTS.md), tests 1 to 8 first.

1 kill and resume, 2 no stale state, 3 separation, 4 caps, 5 atomic units, 6 restart of the supervisor,
7 reproduce with an empty /ckpt and a timeout from the recorded run time, 8 the default comparison rule.
The sandbox venv is built from an empty lock (the unit scripts use the standard library only). Test 8 builds the
real analysis lock offline from the uv cache (UV_OFFLINE=1) for statsmodels, and is skipped if the cache lacks it.
Run: python3 -m unittest tests.test_checkpoints  (from the repo root)
"""
import json, math, os, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-ck-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import analysis, data, db, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)   # also for the runner-task subprocesses
pack.ANALYSIS_LOCK = EMPTY_LOCK
FULL = {"analysis_plan": "plan_ok", "critic": "critic_ok", "analysis_script": "script_ok", "critic_rederive": "rederive_ok",
        "interpret": "interpret_ok", "converge": "converge_ok"}

# 20 bootstrap units of a toy mean, each seeded from the plan seed and its index, each through factoryplot.unit
UNITS = """import os, random, sys, time
import factoryplot
rows = [l.split("\\t") for l in open("/data/toy/data.tab").read().splitlines()[1:]]
computed = []
def make(i):
    def compute():
        time.sleep({delay})
        computed.append(i)
        rng = random.Random(1000 + i)   # plan seed 1000, unit index i
        sample = [rng.choice(rows) for _ in range(len(rows))]
        return [sum(int(r[2]) for r in sample) / len(sample), rng.random()]
    return compute
vals = [factoryplot.unit(f"boot_{{i:02d}}", make(i)) for i in range({n})]
print("computed", len(computed), flush=True)
mean = sum(v[0] for v in vals) / {n} + sum(v[1] for v in vals) * 1e-3
factoryplot.results({{"mean_choice": mean, "n_persons": len({{r[0] for r in rows}})}})
"""


def units_script(delay=0.0, n=20):
    return UNITS.format(delay=delay, n=n)


def table(rng):
    return "pid\tage\tchoice\n" + "".join(f"p{i:03d}\t{20 + i % 40}\t{(i * 7) % 3 % 2}\n" for i in rng)


def make_split(con, pid, key, rows=range(0, 60), pilot=False):
    """A split dataset in the store and its runner records, as the data path leaves them (as in test_phase3). pilot: with the
    split's meta file, so a pilot view can be drawn from it."""
    root = data.store_dir(key)
    if not root.exists():
        for part, rng in (("explore", rows), ("confirm", range(60, 100))):
            d = root / "split" / part
            d.mkdir(parents=True)
            (d / "data.tab").write_text(table(rng))
        if pilot:
            (root / "split" / "meta.json").write_text(json.dumps({"unit_column": "pid", "private": {"seed": 7}, "public": {}}))
        (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": key, "files": []}))
        data.make_read_only(root)
    if con is None:
        return root
    con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "split", "2-data", "{}", "done", 0))
    tid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    rid = f"split-{pid}"
    con.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", (rid, tid, "runner", 0, "passed", 1))
    con.execute("INSERT OR IGNORE INTO datasets(key, host, record, version, licence, project, run, created) VALUES(?,?,?,?,?,?,?,?)",
                (key, "test", key, "1", "CC0-1.0", pid, rid, time.time()))
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                (pid, "split", "2-data", json.dumps({"id": "toy", "key": key, "unit_column": "pid", "units": 100}), rid, "runner", time.time()))
    return root


def unit_files(folder):
    return sorted(p.name for p in Path(folder).glob("boot_*.json")) if Path(folder).exists() else []


def folder_of(pid, kind):
    """The checkpoint folder of a project's run_script or run_rederive, found by its meta file."""
    for m in analysis.CKPT_ROOT.glob("*/meta.json") if analysis.CKPT_ROOT.exists() else []:
        try:
            b = json.loads(m.read_text())
        except ValueError:
            continue
        if b.get("project") == pid and b.get("task_type") == kind:
            return m.parent / "ckpt"
    return None


def kill_session(pid):
    try:
        os.killpg(pid, signal.SIGKILL)
    except OSError:
        pass


class Checkpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.env = analysis.ensure_env(EMPTY_LOCK)
        cls.mount = TMP / "mount-toy"
        cls.mount.mkdir()
        (cls.mount / "data.tab").write_text(table(range(0, 60)))

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_TASKS", "FAKE_VARIANT", "FAKE_SCRIPT_FILE"):
            os.environ.pop(k, None)

    def tearDown(self):   # the test double's settings must not reach the next test module
        for k in ("FAKE_TASKS", "FAKE_VARIANT", "FAKE_SCRIPT_FILE"):
            os.environ.pop(k, None)

    # ---------- helpers ----------
    def project(self, pid, pilot=False):
        cli.cmd_project(self.con, pid, pid, "labA", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        return make_split(self.con, pid, f"test-{pid}-v1", pilot=pilot)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def to_stage5(self, pid, script_text):
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        for _ in range(12):
            if self.proj(pid)["stage"] == "5-analysis":
                break
            runner.work(self.con, pack, 1, pid)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND stage='5-analysis' AND status='queued'", (pid,))
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")
        f = TMP / f"script-{pid}.py"
        f.write_text(script_text)
        os.environ["FAKE_SCRIPT_FILE"] = str(f)

    def queue(self, pid, ttype):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                         (pid, ttype, self.proj(pid)["stage"], "{}", time.time()))
        return self.con.execute("SELECT last_insert_rowid()").fetchone()[0]

    def one(self, pid, ttype):
        self.queue(pid, ttype)
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    def newest(self, pid, kind):
        r = self.con.execute("SELECT body FROM records WHERE project=? AND kind=? AND writer='runner' ORDER BY id DESC LIMIT 1",
                             (pid, kind)).fetchone()
        return json.loads(r["body"]) if r else None

    def numbers(self, pid):
        return {r["name"]: float(r["value"]).hex() for r in self.con.execute("SELECT name, value FROM numbers WHERE project=?", (pid,))}

    def sandbox(self, script_text, ckpt, name, **kw):
        s = TMP / f"{name}.py"
        s.write_text(script_text)
        return s, analysis.run(s, {"toy": self.mount}, TMP / f"out-{name}", self.env, timeout=120, ckpt=ckpt, **kw)

    def direct_run(self, wt, script_rel, text, key, ctx_extra=None, kind="run_script"):
        """pack._run, as the run_script runner task calls it, with its own run id."""
        (Path(wt) / script_rel).parent.mkdir(parents=True, exist_ok=True)
        (Path(wt) / script_rel).write_text(text)
        os.environ["FACTORY_RUN_ID"] = f"rck-{time.time_ns()}"
        try:
            ctx = {"project": "ck-direct", "grants": [{"id": "toy", "key": key, "part": "explore"}], "sandbox_seconds": 120, **(ctx_extra or {})}
            return pack._run(ctx, wt, script_rel, kind=kind)
        finally:
            os.environ.pop("FACTORY_RUN_ID", None)

    # ---------- 1 kill and resume ----------
    def test_1_kill_and_resume_gives_bitwise_equal_numbers(self):
        script = units_script(delay=0.25)
        full_ck = TMP / "ck1-full"; full_ck.mkdir()
        _, rep = self.sandbox(script, full_ck, "ck1-full")
        self.assertEqual(rep["returncode"], 0, rep["stderr"])
        self.assertIn("computed 20", rep["stdout"])
        full, _, _ = analysis.read_results(TMP / "out-ck1-full")
        # the same script, killed after about half of its units (the whole process tree, as a restart does)
        ck = TMP / "ck1-kill"; ck.mkdir()
        s = TMP / "ck1-kill.py"; s.write_text(script)
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r})\nfrom factory.core import analysis\n"
                f"analysis.run({str(s)!r}, {{'toy': {str(self.mount)!r}}}, {str(TMP / 'out-ck1-kill')!r}, {self.env!r}, timeout=120, "
                f"ckpt={str(ck)!r})")
        p = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, env=dict(os.environ, FACTORY_STATE=str(db.STATE)))
        t0 = time.time()
        while len(unit_files(ck)) < 10 and time.time() - t0 < 60:
            time.sleep(0.05)
        kill_session(p.pid)
        p.wait()
        time.sleep(0.5)   # bwrap and the sandbox die with their parent
        done = unit_files(ck)
        self.assertTrue(10 <= len(done) < 20, done)
        rep = analysis.run(s, {"toy": self.mount}, TMP / "out-ck1-kill", self.env, timeout=120, ckpt=ck)
        self.assertEqual(rep["returncode"], 0, rep["stderr"])
        self.assertEqual(rep["ckpt_files_at_start"], len(done))
        self.assertIn(f"computed {20 - len(done)}", rep["stdout"])   # the finished units were skipped
        again, _, _ = analysis.read_results(TMP / "out-ck1-kill")
        self.assertEqual({k: v["value"].hex() for k, v in again.items()}, {k: v["value"].hex() for k, v in full.items()})

    # ---------- 2 no stale state ----------
    def test_2_changed_script_lock_or_input_starts_empty(self):
        key1, key2 = "test-ck2a-v1", "test-ck2b-v1"
        make_split(None, None, key1)
        make_split(None, None, key2, rows=range(0, 59))   # another input
        wt = TMP / "wt-ck2"
        probe = ("import os, factoryplot\nprint('files at start', len(os.listdir('/ckpt')))\n"
                 "factoryplot.unit('u0', lambda: 1.5)\nfactoryplot.results({'x': 1, 'tag': %s})\n")
        a = self.direct_run(wt, "analysis/a.py", probe % 1, key1)
        self.assertEqual(a["ckpt_files_at_start"], 0)
        again = self.direct_run(wt, "analysis/a.py", probe % 1, key1)   # same key: the folder is found (no success was registered)
        self.assertEqual((again["ckpt"], again["ckpt_files_at_start"]), (a["ckpt"], 1))
        script = self.direct_run(wt, "analysis/a.py", probe % 2, key1)
        inputs = self.direct_run(wt, "analysis/a.py", probe % 1, key2)
        other = TMP / "other-ck2.lock"; other.write_text("# another environment\n")
        pack.ANALYSIS_LOCK = other
        try:
            lock = self.direct_run(wt, "analysis/a.py", probe % 1, key1)
        finally:
            pack.ANALYSIS_LOCK = EMPTY_LOCK
        for r in (script, inputs, lock):
            self.assertEqual(r["ckpt_files_at_start"], 0)
            self.assertIn("files at start 0", r["stdout_tail"])
        self.assertEqual(len({x["ckpt"] for x in (a, script, inputs, lock)}), 4)
        self.assertEqual(sorted(n for n in os.listdir(analysis.CKPT_ROOT / a["ckpt"] / "ckpt") if not n.startswith(".")),
                         ["u0.json"])   # untouched by the others (.units holds the unit name markers)

    # ---------- 3 separation ----------
    def test_3_analyst_and_critic_folders_differ_nothing_reaches_the_store_and_success_deletes(self):
        pid = "ck-sep"
        self.project(pid)
        self.to_stage5(pid, units_script() + "open('/ckpt/secret-state.json', 'w').write('{}')\n")
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive"):
            r = self.one(pid, t)
            self.assertEqual(r["outcome"], "passed", (t, r["reason"]))
        res, red = self.newest(pid, "result"), self.newest(pid, "rederivation")
        self.assertEqual(res["script_sha"], red["script_sha"])            # the very same script text
        self.assertNotEqual(res["ckpt"], red["ckpt"])                     # and still two folders
        self.assertEqual(res["ckpt"], analysis.ckpt_key("run_script", pid, res["script_sha"], res["env"]["lock_sha"], res["input_hashes"],
                                                         pack.sandbox_seconds(self.con, pid)))
        self.assertTrue(red["all_pass"], red["comparison"])
        self.assertEqual(red["comparison_rule"], analysis.COMPARISON_RULE)  # the record names the rule (D-a)
        for key in (res["ckpt"], red["ckpt"]):
            self.assertFalse((analysis.CKPT_ROOT / key).exists())        # gone after the registered success
        for b in (res, red):
            stored = [str(p.relative_to(b["store"])) for p in Path(b["store"]).rglob("*")]
            self.assertFalse([p for p in stored if "boot_" in p or "secret-state" in p or "ckpt" in p], stored)
            self.assertNotIn("boot_00.json", json.dumps(b["files"]))
        # an agent read of a checkpoint path is refused by the guard, for every read tool
        live = analysis.ckpt_dir(res["ckpt"], "run_script", pid)
        (live / "boot_00.json").write_text('{"value": 1}')
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read", "Glob", "Grep"]), FACTORY_WORKTREE=str(self.proj(pid)["repo"]), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g3.log"), FACTORY_DENY_PATHS=json.dumps(runner.deny_paths()))
        for tool, inp in (("Read", {"file_path": str(live / "boot_00.json")}), ("Glob", {"pattern": "*", "path": str(analysis.CKPT_ROOT)}),
                          ("Grep", {"pattern": "value", "path": str(live)}), ("Read", {"file_path": str(live.parent / "meta.json")})):
            p = subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                               capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 2, (tool, p.stderr))
            self.assertIn("denied path", p.stderr)
        analysis.drop_ckpt(res["ckpt"])

    # ---------- 4 caps ----------
    def test_4_ckpt_cap_fails_as_a_script_failure(self):
        key = "test-ck4-v1"
        make_split(None, None, key)
        wt = TMP / "wt-ck4"
        cap = analysis.CKPT_CAP
        analysis.CKPT_CAP = 1 << 20
        try:
            slow = "import time\nf = open('/ckpt/big', 'wb')\nfor _ in range(48):\n    f.write(b'x' * 65536); f.flush()\ntime.sleep(60)\n"
            t0 = time.time()
            with self.assertRaises(data.DataError) as e:
                self.direct_run(wt, "analysis/big.py", slow, key)
            self.assertLess(time.time() - t0, 30)                       # stopped while it ran, not at the 120 s budget
            self.assertIn("over its cap of 1048576 bytes", str(e.exception))
            self.assertIn(f"exit {analysis.CKPT_OVER}", str(e.exception))
            quick = "import factoryplot\nopen('/ckpt/big', 'wb').write(b'x' * (3 << 20))\nfactoryplot.results({'x': 1})\n"
            with self.assertRaises(data.DataError) as e:                 # written in the last moment, then exit 0
                self.direct_run(wt, "analysis/quick.py", quick, key)
            self.assertIn("over its cap", str(e.exception))
        finally:
            analysis.CKPT_CAP = cap
        # writes outside /out and /ckpt are still refused with /ckpt bound
        probe = ("import factoryplot\nok = {}\nfor p in ('/data/toy/x', '/factorylib/x', '/job/script.py', '/usr/x', '/ckpt/../out/../data/toy/y'):\n"
                 "    try:\n        open(p, 'w').write('x'); ok[p] = 1\n    except OSError:\n        ok[p] = 0\n"
                 "open('/ckpt/fine', 'w').write('x')\nfactoryplot.results({'n_ok': sum(ok.values())})\n")
        r = self.direct_run(wt, "analysis/probe.py", probe, key)
        self.assertEqual(r["numbers"]["n_ok"]["value"], 0.0)
        # and the existing nonet, outside and readconfirm cases (test_phase3) run with /ckpt bound: _run always binds it
        seen = {}
        real = analysis.run
        def spy(*a, **k):
            seen.update(k)
            return real(*a, **k)
        analysis.run = spy
        try:
            self.direct_run(wt, "analysis/probe.py", probe, key)
        finally:
            analysis.run = real
        self.assertTrue(seen.get("ckpt") and Path(seen["ckpt"]).is_dir())

    # ---------- 5 atomic units ----------
    def test_5_kill_during_a_unit_write_leaves_no_finished_unit(self):
        ck = analysis.ckpt_dir("5" * 32, "run_script", "ck-atomic")
        lib = str(analysis.HELPER_DIR)
        killed = ("import os, signal, sys; sys.path.insert(0, %r)\nimport factoryplot\n"
                  "os.replace = lambda a, b: os.kill(os.getpid(), signal.SIGKILL)   # dies after the write, before the rename\n"
                  "factoryplot.unit('u1', lambda: [1.0, 2.0, 3.0])\n") % lib
        p = subprocess.run([sys.executable, "-c", killed], env=dict(os.environ, FACTORY_CKPT=str(ck)), capture_output=True, text=True)
        self.assertEqual(p.returncode, -signal.SIGKILL, p.stderr)
        left = os.listdir(ck)
        self.assertEqual([f for f in left if not f.startswith(".tmp-u1.")], [], left)   # only a hidden temporary file
        (ck / ".tmp-u2.99").write_text('{"value": [7')                    # a half-written unit from another killed run
        again = ("import sys; sys.path.insert(0, %r)\nimport factoryplot\ncalls = []\n"
                 "v = factoryplot.unit('u1', lambda: calls.append(1) or [1.0, 2.0, 3.0])\n"
                 "w = factoryplot.unit('u2', lambda: calls.append(2) or 5)\nprint(calls, v, w)\n") % lib
        p = subprocess.run([sys.executable, "-c", again], env=dict(os.environ, FACTORY_CKPT=str(ck)), capture_output=True, text=True)
        self.assertEqual(p.stdout.strip(), "[1, 2] [1.0, 2.0, 3.0] 5", p.stderr)   # neither temporary file was read
        resumed = ("import sys; sys.path.insert(0, %r)\nimport factoryplot\n"
                   "print(factoryplot.unit('u1', lambda: [9.0]), factoryplot.unit('u2', lambda: 9))\n") % lib
        p = subprocess.run([sys.executable, "-c", resumed], env=dict(os.environ, FACTORY_CKPT=str(ck)), capture_output=True, text=True)
        self.assertEqual(p.stdout.strip(), "[1.0, 2.0, 3.0] 5", p.stderr)
        analysis.ckpt_dir("5" * 32)                                        # the runner, before the next run of the key
        self.assertEqual(sorted(os.listdir(ck)), ["u1.json", "u2.json"])  # the stale temporary files are gone
        analysis.drop_ckpt("5" * 32)

    def helper(self):
        """A fresh copy of factoryplot, as a new sandbox process has it."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("factoryplot_ck", analysis.HELPER_DIR / "factoryplot.py")
        fp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fp)
        return fp

    def test_5b_unit_values_numbers_arrays_lists_no_pickle(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy missing")
        fp = self.helper()
        ck = TMP / "ck5b"; ck.mkdir()
        os.environ["FACTORY_CKPT"] = str(ck)
        try:
            a = fp.unit("arr", lambda: numpy.arange(6, dtype=float).reshape(2, 3) / 7)
            self.assertTrue(numpy.array_equal(a, numpy.arange(6, dtype=float).reshape(2, 3) / 7))
            self.assertTrue(numpy.array_equal(self.helper().unit("arr", lambda: None), a))   # read back in a new process
            self.assertEqual(fp.unit("sc", lambda: numpy.float64(0.1) + 0.2), 0.30000000000000004)
            self.assertEqual(fp.unit("li", lambda: [numpy.int64(3), [0.5, 1e-300]]), [3, [0.5, 1e-300]])
            for i, bad in enumerate((lambda: {"a": 1}, lambda: "text", lambda: True, lambda: numpy.array([object()]), lambda: object())):
                with self.assertRaises(TypeError):
                    fp.unit(f"bad{i}", bad)
            with self.assertRaises(ValueError):
                fp.unit("../escape", lambda: 1)
            self.assertFalse([f for f in os.listdir(ck) if f.startswith("bad")])
            with open(ck / "arr.npy", "rb") as f:
                self.assertTrue(f.read(6) == b"\x93NUMPY")
        finally:
            os.environ.pop("FACTORY_CKPT", None)
        self.assertEqual(fp.unit("free", lambda: 4), 4)   # no /ckpt (a confirmatory run): it only computes
        self.assertFalse((ck / "free.json").exists())

    def test_5c_one_name_one_unit_and_other_temp_files_survive(self):
        ck = TMP / "ck5c"; ck.mkdir()
        (ck / ".tmp-a.b.x").write_text("{")                                # the temporary file of unit "a.b", not of "a"
        os.environ["FACTORY_CKPT"] = str(ck)
        try:
            fresh = self.helper()
            self.assertEqual(fresh.unit("a", lambda: 1.0), 1.0)
            self.assertTrue((ck / ".tmp-a.b.x").exists())
            with self.assertRaises(ValueError) as e:                       # fresh run: a second computation under one name
                fresh.unit("a", lambda: 2.0)
            self.assertIn("used twice in one run", str(e.exception))
            resumed = self.helper()
            self.assertEqual(resumed.unit("a", lambda: 3.0), 1.0)
            with self.assertRaises(ValueError):                            # resumed run: the same
                resumed.unit("a", lambda: 2.0)
        finally:
            os.environ.pop("FACTORY_CKPT", None)
        free = self.helper()                                               # and without /ckpt
        free.unit("m", lambda: 1)
        with self.assertRaises(ValueError):
            free.unit("m", lambda: 2)

    def test_5d_key_follows_budget_and_helper(self):
        args = ("run_script", "p", "s" * 64, "l" * 16, {"toy/data.tab": "h"})
        k = analysis.ckpt_key(*args, 1800)
        self.assertNotEqual(k, analysis.ckpt_key(*args, 3600))
        real = analysis.sha_file
        analysis.sha_file = lambda f: "other" if Path(f).name == "factoryplot.py" else real(f)
        try:
            self.assertNotEqual(k, analysis.ckpt_key(*args, 1800))
        finally:
            analysis.sha_file = real
        self.assertEqual(k, analysis.ckpt_key(*args, 1800))

    def test_5e_timeout_drops_the_folder(self):
        key = "test-ck5e-v1"
        make_split(None, None, key)
        wt = TMP / "wt-ck5e"
        slow = ("import os, sys\nprint('files at start', len(os.listdir('/ckpt')), file=sys.stderr, flush=True)\n"
                + units_script(delay=0.5))
        for _ in range(2):   # the second run of the same key starts empty: a timeout gives no resume with a fresh budget
            with self.assertRaises(data.DataError) as e:
                self.direct_run(wt, "analysis/slow.py", slow, key, {"sandbox_seconds": 3})
            self.assertIn("timeout after 3 s", str(e.exception))
            self.assertIn("files at start 0", str(e.exception))
            k = analysis.ckpt_key("run_script", "ck-direct", analysis.sha_file(wt / "analysis/slow.py"), self.env["lock_sha"],
                                  analysis.input_hashes({"toy": data.part_path(key, "explore")}), 3)
            self.assertFalse((analysis.CKPT_ROOT / k).exists())

    # ---------- 6 restart of the supervisor ----------
    def stop_during(self, pid, ttype):
        """Queue the task, start a worker, stop it (and the whole process tree) after about half of the units."""
        tid = self.queue(pid, ttype)
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r})\nfrom factory.cli import main\n"
                f"raise SystemExit(main(['work', '--project', {pid!r}, '--max', '1']))")
        w = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, env=dict(os.environ, FACTORY_STATE=str(db.STATE)),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        while time.time() - t0 < 90:
            f = folder_of(pid, ttype)
            if f is not None and len(unit_files(f)) >= 8:
                break
            time.sleep(0.05)
        child = self.con.execute("SELECT child_pgid FROM tasks WHERE id=?", (tid,)).fetchone()[0]
        kill_session(w.pid)
        if child:
            kill_session(child)
        w.wait()
        time.sleep(0.5)
        f = folder_of(pid, ttype)
        n = len(unit_files(f))
        self.assertTrue(8 <= n < 20, n)
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "running")
        return tid, f, n

    def test_6_restart_requeues_without_a_retry_and_resumes(self):
        ref, pid = "ck-ref", "ck-restart"
        self.project(ref)                       # the same data and script, never stopped
        self.to_stage5(ref, units_script(delay=0.3))
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(ref, t)["outcome"], "passed")
        self.project(pid)
        self.to_stage5(pid, units_script(delay=0.3))
        self.assertEqual(self.one(pid, "analysis_script")["outcome"], "passed")
        for ttype in ("run_script", "run_rederive"):
            if ttype == "run_rederive":
                self.assertEqual(self.one(pid, "critic_rederive")["outcome"], "passed")
            tid, folder, n = self.stop_during(pid, ttype)
            runner.work(self.con, pack, 1, pid)          # the next start: reap, requeue, rerun
            t = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            self.assertEqual((t["status"], t["infra_retries"], t["check_retries"], t["budget_retries"]), ("done", 0, 0, 0), t["note"])
            runs = self.con.execute("SELECT * FROM runs WHERE task=? ORDER BY started", (tid,)).fetchall()
            self.assertEqual([r["reason"] for r in runs], ["reaped: resumes from its checkpoint folder", None])
            self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE project=? AND created_by LIKE 'fix loop%'", (pid,)).fetchone())
            body = self.newest(pid, "result" if ttype == "run_script" else "rederivation")
            self.assertEqual(body["ckpt_files_at_start"], n)             # the rerun found its folder and resumed
            self.assertFalse(folder.parent.exists())                    # and the success deleted it
        self.assertEqual(self.numbers(pid), self.numbers(ref))           # bitwise the same registered numbers
        red = self.newest(pid, "rederivation")
        self.assertTrue(red["all_pass"], red["comparison"])

    def test_6b_resumes_are_bounded_and_a_confirmatory_reap_still_counts(self):
        pid = "ck-bound"
        self.project(pid)
        tid = self.queue(pid, "run_script")
        def reap_once():
            self.con.execute("UPDATE tasks SET status='running', lease_pid=999999999, lease_deadline=0 WHERE id=?", (tid,))
            self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (f"rb-{time.time_ns()}", tid, "runner", time.time()))
            runner.reap(self.con)
            return self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        for _ in range(runner.RESUME_LIMIT):
            self.assertEqual(reap_once()["infra_retries"], 0)
        self.assertEqual(reap_once()["infra_retries"], 1)               # past the limit a reap counts again
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id=?", (pid,))
        self.assertEqual(reap_once()["infra_retries"], 2)               # no resume rule in a confirmatory project
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    def test_6c_no_signal_to_process_groups_from_before_the_boot(self):
        pid = "ck-boot"
        self.project(pid)
        tid = self.queue(pid, "run_script")
        other = subprocess.Popen(["sleep", "300"], start_new_session=True)   # an unrelated group that reuses an old pgid
        try:
            boot = runner.boot_time()
            self.assertTrue(boot)
            self.con.execute("UPDATE tasks SET status='running', lease_pid=999999999, lease_deadline=0, child_pgid=?, lease_pgid=? WHERE id=?",
                             (other.pid, other.pid, tid))
            self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (f"rboot-{time.time_ns()}", tid, "runner", boot - 3600))
            t0 = time.time()
            runner.reap(self.con)
            self.assertLess(time.time() - t0, 5)                                 # no 10 s wait either
            self.assertIsNone(other.poll())                                      # still alive: no SIGTERM, no SIGKILL
            self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "queued")
        finally:
            other.kill()
            other.wait()
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    # ---------- 7 reproduce ----------
    def test_7_reproduce_runs_fresh_with_the_time_of_its_runs(self):
        pid = "ck-repro"
        self.project(pid)
        self.to_stage5(pid, units_script())
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        res = self.newest(pid, "result")
        stale = analysis.ckpt_dir(res["ckpt"], "run_script", pid)          # a stale folder with a wrong unit under the run's key
        (stale / "boot_00.json").write_text('{"value": [99.0, 0.5]}')
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "compute_budget", "5-analysis", json.dumps({"sandbox_seconds": 4321}), "owner", time.time()))
        seen = []
        real = analysis.run
        def spy(*a, **k):
            seen.append({"timeout": k.get("timeout"), "ckpt": k.get("ckpt"), "files": sorted(os.listdir(k["ckpt"])) if k.get("ckpt") else None})
            return real(*a, **k)
        analysis.run = spy
        import contextlib, io
        printed = io.StringIO()
        try:
            with contextlib.redirect_stdout(printed):
                rc = cli.main(["reproduce", pid])
        finally:
            analysis.run = real
        self.assertEqual(rc, 0, printed.getvalue())
        self.assertIn("all numbers reproduced", printed.getvalue())
        self.assertEqual(len(seen), 1)
        # the timeout is the wall time of the runs of the key times 1.5 plus 15 minutes, not the project budget
        self.assertGreaterEqual(res["ckpt_seconds"], res["seconds"])
        self.assertEqual((seen[0]["timeout"], seen[0]["files"]), (math.ceil(res["ckpt_seconds"] * 1.5 + 900), []))
        self.assertNotEqual(Path(seen[0]["ckpt"]).resolve(), stale.resolve())
        self.assertFalse(Path(seen[0]["ckpt"]).exists())                  # gone with the reproduction
        ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK, timeout=600)
        self.assertTrue(ok and all(r["match"] for r in rows), rows)
        self.assertTrue(rows and all(r["rule"] in ("default rel 1e-09", "default exact (counts)", "plan") for r in rows), rows)   # the looser default does not apply
        real_read = analysis.read_results
        def shifted(*a, **k):   # the same script again, one number off by 1e-7 relative
            nums, figs, files = real_read(*a, **k)
            nums["mean_choice"] = {"value": nums["mean_choice"]["value"] * (1 + 1e-7)}
            return nums, figs, files
        analysis.read_results = shifted
        try:
            ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK, timeout=600)
        finally:
            analysis.read_results = real_read
        self.assertFalse(ok)
        self.assertEqual({r["name"]: r["match"] for r in rows}, {"mean_choice": False, "n_persons": True})
        self.assertEqual(os.listdir(stale), ["boot_00.json"])             # reproduce never used or changed it
        analysis.drop_ckpt(res["ckpt"])

    # ---------- 8 comparison rule ----------
    def test_8_default_rule_matches_two_routes_and_still_catches_wrong_numbers(self):
        lock = pack.Path(pack.__file__).resolve().parent / "envs" / "analysis" / "requirements.lock"
        os.environ["UV_OFFLINE"] = "1"   # from the local uv cache only: no network
        try:
            env = analysis.ensure_env(lock)
        except Exception as e:
            self.skipTest(f"the analysis lock cannot be built offline here: {e}")
        finally:
            os.environ.pop("UV_OFFLINE", None)
        toy = TMP / "toy_logit.py"
        toy.write_text("""import json, numpy as np, statsmodels.api as sm
rng = np.random.default_rng(7)
n = 400
X = np.column_stack([np.ones(n), rng.normal(size=(n, 2))])
y = (rng.random(n) < 1 / (1 + np.exp(-(X @ [0.3, 1.0, -0.7])))).astype(float)
lib = sm.Logit(y, X).fit(disp=0).params
b = np.zeros(3)   # a hand-written Newton fit, stopped when no step is larger than 1e-4
for _ in range(100):
    p = 1 / (1 + np.exp(-X @ b))
    step = np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X, X.T @ (y - p))
    b = b + step
    if np.abs(step).max() < 1e-4:
        break
print(json.dumps({"lib": [float(v) for v in lib], "newton": [float(v) for v in b]}))
""")
        p = subprocess.run([env["venv"] + "/bin/python", "-I", str(toy)], capture_output=True, text=True, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr)
        fits = json.loads(p.stdout)
        claimed = {f"b{i}": {"value": v} for i, v in enumerate(fits["lib"])}
        derived = {f"b{i}": {"value": v} for i, v in enumerate(fits["newton"])}
        self.assertNotEqual(claimed, derived)
        rows = analysis.compare(claimed, derived)
        self.assertTrue(all(r["match"] for r in rows), rows)                       # matches under D-a
        self.assertEqual({r["rule"] for r in rows}, {"default rel 1e-06"})         # and each row names the rule
        old = analysis.compare(claimed, derived, rel=1e-9)
        self.assertFalse(any(r["match"] for r in old), old)                        # the old 1e-9 fails: the rule is needed
        off = {**derived, "b1": {"value": claimed["b1"]["value"] * (1 + 1e-4)}}
        bad = {r["name"]: r["match"] for r in analysis.compare(claimed, off)}
        self.assertEqual(bad, {"b0": True, "b1": False, "b2": True})               # 1e-4 relative off still fails
        planned = analysis.compare(claimed, off, {"b1": 1.0})                       # a larger plan tolerance still wins
        self.assertEqual([r["rule"] for r in planned if r["name"] == "b1"], ["plan"])
        self.assertTrue("1e-6" in analysis.COMPARISON_RULE and "plan tolerance" in analysis.COMPARISON_RULE)
        # small numbers are compared relative, down to the absolute floor of 1e-9
        def match(c, d, tol=None):
            return analysis.compare({"x": {"value": c}}, {"x": {"value": d}}, {"x": tol} if tol is not None else {})[0]["match"]
        for c, d in ((0.0, 5e-7), (0.005, 0.005 * (1 + 1e-4)), (1e-5, 1e-5 * (1 + 1e-4)), (4e-8, 9e-7), (4e-7, -4e-7)):
            self.assertFalse(match(c, d), (c, d))
        self.assertTrue(match(0.0, 5e-10))
        self.assertTrue(match(0.005, 0.005 * (1 + 5e-7)))
        # a plan tolerance is used as given, also when smaller than the default, and 0 is a tolerance
        self.assertFalse(match(1e6, 1e6 + 0.5, 1e-9))
        self.assertTrue(match(3.0, 3.0, 0))
        self.assertFalse(match(3.0, 3.0 + 1e-12, 0))
        self.assertEqual(analysis.compare({"x": {"value": 3.0}}, {"x": {"value": 3.0}}, {"x": 0})[0]["rule"], "plan")
        self.assertIn("absolute floor of 1e-9", analysis.COMPARISON_RULE)


    # ---------- 9 to 13 run-path hardening ----------
    def result_run(self, pid):
        return self.con.execute("SELECT run FROM records WHERE project=? AND kind='result' AND writer='runner' ORDER BY id DESC LIMIT 1",
                                (pid,)).fetchone()[0]

    def test_9_reproduce_killed_after_one_unit_resumes_with_the_same_numbers(self):
        pid = "ck-r9"
        self.project(pid)
        self.to_stage5(pid, units_script(delay=0.3))
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        run = self.result_run(pid)
        res = self.newest(pid, "result")
        folder = analysis.REPRO_ROOT / analysis.repro_key(pid, run, self.env, res["input_hashes"])
        self.assertTrue(str(folder).startswith(str(db.STATE / "results" / "repro")))   # on disk under the state, not in /tmp
        code = (f"import sys; sys.path.insert(0, {str(ROOT)!r})\nfrom factory.core import analysis, db\n"
                f"analysis.reproduce(db.connect(), {pid!r}, {str(EMPTY_LOCK)!r})")
        p = subprocess.Popen([sys.executable, "-c", code], start_new_session=True, env=dict(os.environ, FACTORY_STATE=str(db.STATE)))
        t0 = time.time()
        while not unit_files(folder / "ckpt") and time.time() - t0 < 60:
            time.sleep(0.02)
        kill_session(p.pid)   # a restart during the reproduction: the whole process tree goes
        p.wait()
        time.sleep(0.5)
        done = unit_files(folder / "ckpt")
        self.assertTrue(1 <= len(done) < 20, done)
        seen = []
        real = analysis.run
        def spy(*a, **k):
            seen.append(real(*a, **k))
            return seen[-1]
        analysis.run = spy
        try:
            ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK)
        finally:
            analysis.run = real
        self.assertTrue(ok and all(r["match"] for r in rows), rows)
        self.assertEqual(seen[0]["ckpt_files_at_start"], len(done))          # resumed from the killed call's units
        self.assertIn(f"computed {20 - len(done)}", seen[0]["stdout"])
        registered = {r["name"]: float(r["value"]).hex() for r in self.con.execute("SELECT name, value FROM numbers WHERE run=?", (run,))}
        self.assertEqual({r["name"]: float(r["derived"]).hex() for r in rows}, registered)   # bitwise the same numbers
        self.assertFalse(folder.exists())                                    # deleted after the full match

    def test_10_unit_names_are_unique_across_processes_of_one_run(self):
        child = ("import sys; sys.path.insert(0, '/factorylib'); import factoryplot; "
                 "print('child', factoryplot.unit('shared', lambda: 7.5), flush=True)")
        script = ("import subprocess, sys, factoryplot\n"
                  f"outs = [subprocess.run([sys.executable, '-I', '-c', {child!r}], capture_output=True, text=True) for _ in range(2)]\n"
                  "print('rc', [o.returncode for o in outs], 'twice', 'used twice' in outs[1].stderr, flush=True)\n"
                  "print('values', [o.stdout.strip() for o in outs], flush=True)\n"
                  "factoryplot.results({'x': 1})\n")
        key = "a" * 32
        analysis.drop_ckpt(key)
        ck = analysis.ckpt_dir(key, "run_script", "ck-u10", run="r10a")
        _, rep = self.sandbox(script, ck, "ck10", meta=ck.parent / "meta.json")
        self.assertEqual(rep["returncode"], 0, rep["stderr"])
        self.assertIn("rc [0, 1] twice True", rep["stdout"])                 # the second child process is refused
        self.assertIn("values ['child 7.5', '']", rep["stdout"])
        # a resume of the same key: the markers of the first run are cleared, the name is accepted once again, the unit is read back
        ck = analysis.ckpt_dir(key, "run_script", "ck-u10", run="r10b")
        _, rep = self.sandbox(script, ck, "ck10", meta=ck.parent / "meta.json")
        self.assertIn("rc [0, 1] twice True", rep["stdout"])
        self.assertIn("values ['child 7.5', '']", rep["stdout"])
        self.assertEqual(rep["ckpt_files_at_start"], 1)                       # the unit, not the marker folder
        self.assertEqual(len(os.listdir(ck / ".units")), 1)                   # only this run's markers: old ones never fill the cap
        meta = json.loads((ck.parent / "meta.json").read_text())
        self.assertEqual([r["run"] for r in meta["runs"]], ["r10a", "r10b"])
        self.assertTrue(all(r["seconds"] > 0 for r in meta["runs"]))          # the wall time of each run, for reproduce
        self.assertAlmostEqual(analysis.ckpt_seconds(key), sum(r["seconds"] for r in meta["runs"]), places=1)
        # a meta file cut by a power loss: rebuilt, and the next run resumes with the units (never a fresh key)
        (ck.parent / "meta.json").write_text("")
        ck = analysis.ckpt_dir(key, "run_script", "ck-u10", run="r10p")
        self.assertIn("shared.json", os.listdir(ck))
        self.assertEqual([r["run"] for r in json.loads((ck.parent / "meta.json").read_text())["runs"]], ["r10p"])
        _, rep = self.sandbox(script, ck, "ck10", meta=ck.parent / "meta.json")
        self.assertEqual(rep["ckpt_files_at_start"], 1)
        self.assertFalse(list(ck.parent.glob("meta.json.tmp")))
        # a fresh key starts without units and markers, even where an old folder without its meta file was left
        (ck.parent / "meta.json").unlink()
        ck = analysis.ckpt_dir(key, "run_script", "ck-u10", run="r10c")
        self.assertEqual(os.listdir(ck), [])
        analysis.drop_ckpt(key)

    def test_11_total_cap_deletes_the_oldest_folder_not_in_use(self):
        now = time.time()
        def folder(key, age_days, project, status, with_runs=True):
            pid = f"ck-cap-{project}"
            cli.cmd_project(self.con, pid, pid, "labA", "5-analysis", "exploratory", "charter")
            if status:
                self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)",
                                 (pid, "run_script", "5-analysis", "{}", status, now))
                tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
                self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (f"r-{key[:6]}", tid, "runner", now))
            ck = analysis.ckpt_dir(key, "run_script", pid, run=f"r-{key[:6]}" if with_runs else None)
            (ck / "u.json").write_bytes(b"0" * 100000)
            m = json.loads((ck.parent / "meta.json").read_text())
            m["last_run"] = now - age_days * 86400   # older than any folder of this suite, younger than the 14 day rule
            (ck.parent / "meta.json").write_text(json.dumps(m))
            return ck.parent
        a = folder("c1" * 16, 13.0, "a", "done")          # oldest, its task is done, its project waits for nothing: goes first
        f = folder("c6" * 16, 12.95, "f", "failed")       # its run's task failed a check, the author's fix round is queued: kept
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)",
                         ("ck-cap-f", "analysis_script", "5-analysis", "{}", "queued", now))
        b = folder("c2" * 16, 12.9, "b", "running")       # in use: never deleted
        c = folder("c3" * 16, 12.8, "c", "hold")          # held: never deleted
        d = folder("c4" * 16, 12.7, "d", "failed")        # not in use, newer than a
        e = folder("c5" * 16, 12.6, "e", None, with_runs=False)   # no run ids, but a task of its project waits
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)",
                         ("ck-cap-e", "critic", "5-analysis", "{}", "queued", now))
        total = sum(analysis.ckpt_usage(x) for x in analysis.CKPT_ROOT.iterdir())
        self.assertEqual(analysis.CKPT_TOTAL_CAP, 16 << 30)
        size_a, size_d = analysis.ckpt_usage(a), analysis.ckpt_usage(d)
        gone = analysis.cap_ckpt(self.con, cap=total - size_a)
        self.assertEqual(gone, [a.name])
        gone = analysis.cap_ckpt(self.con, cap=total - size_a - size_d)
        self.assertEqual(gone, [d.name])                                     # then d: f, b, c and e are protected
        for x in (f, b, c, e):
            self.assertTrue(x.exists(), x)
        n = self.con.execute("SELECT COUNT(*) FROM events WHERE kind='ckpt_cap'").fetchone()[0]
        gone = analysis.cap_ckpt(self.con, cap=1)                            # only protected folders are left of this test
        self.assertFalse({f.name, b.name, c.name, e.name} & set(gone))
        ev = json.loads(self.con.execute("SELECT body FROM events WHERE kind='ckpt_cap' ORDER BY id DESC LIMIT 1").fetchone()[0])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM events WHERE kind='ckpt_cap'").fetchone()[0], n + 1)
        self.assertTrue(ev["over"])                                          # over the cap with nothing deletable is recorded
        for x in (f, b, c, e):
            self.assertTrue(x.exists(), x)
        from unittest import mock
        with mock.patch.object(analysis, "cap_ckpt") as cap:                # the reaper applies the cap on every pass
            runner.reap(self.con)
        cap.assert_called_once()
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project LIKE 'ck-cap-%'")
        for x in (f, b, c, e):
            analysis.drop_ckpt(x.name)

    def test_12_backup_keeps_results_and_signatures_and_a_restore_reproduces(self):
        from factory.core import backup
        pid = "ck-bak"
        self.project(pid)
        self.to_stage5(pid, units_script())
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        run = self.result_run(pid)
        (db.STATE / "signatures").mkdir(parents=True, exist_ok=True)
        (db.STATE / "signatures" / "s12.sig").write_text("signature")
        for d in ("ckpt", "repro", "tmp"):
            (analysis.RESULTS_ROOT / d / "x12").mkdir(parents=True, exist_ok=True)
            (analysis.RESULTS_ROOT / d / "x12" / "f").write_text("scratch")
        bk = backup.backup(self.con, TMP / "bk12")
        self.assertTrue((bk / "results" / run / "script.py").is_file())
        self.assertEqual((bk / "signatures" / "s12.sig").read_text(), "signature")
        for d in ("ckpt", "repro", "tmp"):
            self.assertFalse((bk / "results" / d).exists(), d)
        st = backup.restore(bk, TMP / "restored12")
        away = analysis.RESULTS_ROOT / (run + ".away")
        (analysis.RESULTS_ROOT / run).rename(away)   # the live result is gone: only the restored copy can be read
        try:
            p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r})\nfrom factory.cli import main\n"
                            f"raise SystemExit(main(['reproduce', {pid!r}]))"],
                               env=dict(os.environ, FACTORY_STATE=str(st), FACTORY_ANALYSIS_LOCK=str(EMPTY_LOCK), UV_OFFLINE="1"),
                               capture_output=True, text=True, timeout=600)
        finally:
            away.rename(analysis.RESULTS_ROOT / run)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr[-800:])
        self.assertIn("all numbers reproduced", p.stdout)
        self.assertTrue((st / "results" / run / "script.py").is_file())
        for d in ("ckpt", "repro", "tmp"):
            import shutil
            shutil.rmtree(analysis.RESULTS_ROOT / d / "x12", ignore_errors=True)

    def test_13_a_finished_reproduction_never_leaves_units_and_the_folder_follows_the_environment(self):
        pid = "ck-r13"
        self.project(pid)
        self.to_stage5(pid, units_script())
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        run, res = self.result_run(pid), self.newest(pid, "result")
        seen = []
        real_run, real_read = analysis.run, analysis.read_results
        def spy(*a, **k):
            seen.append(real_run(*a, **k))
            return seen[-1]
        def shifted(*a, **k):   # a finished run whose numbers differ
            nums, figs, files = real_read(*a, **k)
            nums["mean_choice"] = {"value": nums["mean_choice"]["value"] + 1}
            return nums, figs, files
        analysis.run, analysis.read_results = spy, shifted
        try:
            ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK)
            self.assertFalse(ok)
            self.assertFalse((analysis.REPRO_ROOT / analysis.repro_key(pid, run, self.env, res["input_hashes"])).exists())   # gone
            analysis.read_results = real_read
            ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK)
        finally:
            analysis.run, analysis.read_results = real_run, real_read
        self.assertTrue(ok, rows)
        self.assertEqual(seen[1]["ckpt_files_at_start"], 0)                  # a full fresh run, no unit of the mismatch
        other = dict(self.env, lock_sha="0" * 16)
        self.assertNotEqual(analysis.repro_key(pid, run, self.env, res["input_hashes"]),
                            analysis.repro_key(pid, run, other, res["input_hashes"]))
        self.assertNotEqual(analysis.repro_key(pid, run, self.env, res["input_hashes"]),
                            analysis.repro_key(pid, run, dict(self.env, python="3.0.0"), res["input_hashes"]))
        self.assertNotEqual(analysis.repro_key(pid, run, self.env, res["input_hashes"]),
                            analysis.repro_key(pid, run, self.env, {"toy/data.tab": "x"}))
        # a killed reproduction that nobody repeats is pruned after 14 days, like a checkpoint folder
        old = analysis.REPRO_ROOT / ("e" * 32)
        old.mkdir(parents=True)
        os.utime(old, (time.time() - 15 * 86400,) * 2)
        self.assertIn(f"repro/{old.name}", analysis.prune_ckpt())
        self.assertFalse(old.exists())




    # ---------- 14 to 16 reproduce: pilot mounts, changed inputs, measurements ----------
    def cli_out(self, *argv):
        import contextlib, io
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            try:
                rc = cli.main(list(argv))
            except SystemExit as e:
                rc = e.code
        return rc, printed.getvalue()

    def test_14_a_pilot_run_reproduces_with_its_pilot_view_and_an_old_record_takes_the_grant(self):
        pid = "ck-pilot"
        root = self.project(pid, pilot=True)
        os.environ["FACTORY_PILOT_UNITS"] = "25"
        try:
            self.to_stage5(pid, units_script())
        finally:
            os.environ.pop("FACTORY_PILOT_UNITS")
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        res = self.newest(pid, "result")
        self.assertEqual([m["pilot_units"] for m in res["mounts"]], [25])             # the result keeps the pilot
        self.assertEqual(self.numbers(pid)["n_persons"], float(25).hex())
        self.assertNotEqual(res["input_hashes"], {"toy/data.tab": analysis.sha_file(root / "split/explore/data.tab")})
        rc, out = self.cli_out("reproduce", pid)
        self.assertEqual(rc, 0, out)
        self.assertIn("all numbers reproduced", out)
        self.assertNotIn("note", out)
        # a result record from before the fix: its mounts have no pilot_units, the run's access grant gives them
        row = self.con.execute("SELECT * FROM records WHERE project=? AND kind='result' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        old = dict(res, mounts=[{k: v for k, v in m.items() if k != "pilot_units"} for m in res["mounts"]])
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "result", row["stage"], json.dumps(old), row["run"], "runner", time.time()))
        acc = self.con.execute("SELECT id FROM records WHERE project=? AND kind='access' AND writer='runner'", (pid,)).fetchone()["id"]
        rc, out = self.cli_out("reproduce", pid)
        self.assertEqual(rc, 0, out)
        self.assertIn(f"note {row['run']} note:pilot_units:toy: pilot_units 25 taken from access record {acc}", out)
        self.assertEqual(out.count("note "), 1)
        # changed inputs are no reproduction, no number is compared and the script does not run
        real_hashes, real_run, seen = analysis.input_hashes, analysis.run, []
        analysis.input_hashes = lambda mounts: {"toy/data.tab": "0" * 64}
        analysis.run = lambda *a, **k: seen.append(a)
        try:
            ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK, timeout=600)
            rc, out = self.cli_out("reproduce", pid)
        finally:
            analysis.input_hashes, analysis.run = real_hashes, real_run
        self.assertFalse(ok)
        self.assertEqual(seen, [])
        self.assertEqual([r["name"] for r in rows if not r.get("note")], ["environment:inputs", "*"] * 2)
        self.assertTrue(all("claimed" not in r for r in rows), rows)
        self.assertIn("not a reproduction: inputs differ, no number compared", rows[1]["why"])
        self.assertEqual(rc, 1)
        self.assertIn("NOT reproduced", out)

    def test_15_reproduce_ignores_plan_tolerances(self):
        pid = "ck-tol"
        self.project(pid)
        self.to_stage5(pid, units_script())
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        plan = pack.newest_runner(self.con, pid, "plan")
        body = json.loads(plan["body"])
        body["numbers"] = [dict(n, tolerance=0.5) if n["name"] == "mean_choice" else n for n in body["numbers"]]
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "plan", plan["stage"], json.dumps(body), "runner", time.time()))
        self.assertEqual(pack.plan_tolerances(pack.newest_runner(self.con, pid, "plan")), {"mean_choice": 0.5})
        real_read = analysis.read_results
        def drifted(*a, **k):   # 1e-6 relative: inside the plan tolerance of 0.5, outside 1e-9
            nums, figs, files = real_read(*a, **k)
            nums["mean_choice"] = {"value": nums["mean_choice"]["value"] * (1 + 1e-6)}
            return nums, figs, files
        analysis.read_results = drifted
        try:
            rc, out = self.cli_out("reproduce", pid)
        finally:
            analysis.read_results = real_read
        self.assertEqual(rc, 1, out)
        self.assertIn("DIFF", out)
        self.assertIn("mean_choice", [l.split()[2].rstrip(":") for l in out.splitlines() if l.startswith("DIFF")])
        rows = analysis.compare({"x": {"value": 0.0}}, {"x": {"value": 5e-10}}, {}, rel=analysis.REPRODUCE_REL)
        self.assertTrue(rows[0]["match"])                                   # the absolute floor near zero
        self.assertFalse(analysis.compare({"x": {"value": 0.0}}, {"x": {"value": 2e-9}}, {}, rel=analysis.REPRODUCE_REL)[0]["match"])

    def test_16_a_flagged_measurement_is_exempt_and_an_unflagged_one_is_not(self):
        pid = "ck-meas"
        self.project(pid)
        timed = units_script().replace(
            'factoryplot.results({"mean_choice": mean, "n_persons": len({r[0] for r in rows})})',
            'import time as _t\nfactoryplot.results({"mean_choice": mean, "n_persons": len({r[0] for r in rows}), '
            '"timing_cpu_s": 1 + _t.time_ns() % 10**9 * 1e-9, "timing_wall_s": 1 + _t.time_ns() % 10**9 * 1e-9}, measurements=["timing_cpu_s"])')
        self.assertNotEqual(timed, units_script())
        self.to_stage5(pid, timed)
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed")
        res = self.newest(pid, "result")
        self.assertEqual({n: v.get("measurement", False) for n, v in res["numbers"].items()},
                         {"mean_choice": False, "n_persons": False, "timing_cpu_s": True, "timing_wall_s": False})
        ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK, timeout=600)
        by = {r["name"]: r for r in rows}
        self.assertFalse(ok)
        self.assertEqual((by["timing_cpu_s"]["match"], by["timing_cpu_s"]["rule"]), (True, "measurement (not compared)"))
        self.assertNotEqual(by["timing_cpu_s"]["claimed"], by["timing_cpu_s"]["derived"])   # reported, both values
        self.assertFalse(by["timing_wall_s"]["match"])                      # no name rule: unflagged is compared
        self.assertTrue(by["mean_choice"]["match"] and by["n_persons"]["match"])
        # an older registry: the builder records the unflagged timing, with a decision row
        def meas(*names, writer="builder", env=None):
            old = {k: os.environ.get(k) for k in (env or {})}
            os.environ.update(env or {})
            try:
                return self.cli_out("measurements", pid, *names, "--reason", "CPU time of the run", "--writer", writer)
            finally:
                for k, v in old.items():
                    os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        self.assertIn("key numbers of the plan are always compared", meas("mean_choice")[0])
        self.assertIn("not registered", meas("timing_typo")[0])
        self.assertIn("not for an agent run", meas("timing_wall_s", env={"FACTORY_RUN_ID": "x"})[0])
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id=?", (pid,))
        self.assertIn("confirmatory project compares every number", meas("timing_wall_s")[0])
        self.con.execute("UPDATE projects SET mode='exploratory' WHERE id=?", (pid,))
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project=? AND kind='reproduce_measurements'", (pid,)).fetchone())
        self.assertEqual(meas("timing_wall_s")[0], 0)
        rec = self.con.execute("SELECT * FROM records WHERE project=? AND kind='reproduce_measurements'", (pid,)).fetchone()
        self.assertEqual((rec["writer"], json.loads(rec["body"])), ("runner", {"names": ["timing_wall_s"], "basis": "CPU time of the run"}))
        d = self.con.execute("SELECT * FROM decisions WHERE project=? AND scope='reproduce_measurements'", (pid,)).fetchall()
        self.assertEqual([(x["writer"], x["record"], x["affects"]) for x in d], [("builder", rec["id"], "timing_wall_s")])
        rc, out = self.cli_out("reproduce", pid)
        self.assertEqual(rc, 0, out)
        self.assertEqual(out.count("(measurement, not compared)"), 2)
        # in a confirmatory project no flag exempts a number, so the timings are compared and fail
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id=?", (pid,))
        ok, rows = analysis.reproduce(self.con, pid, EMPTY_LOCK, timeout=600)
        self.con.execute("UPDATE projects SET mode='exploratory' WHERE id=?", (pid,))
        by = {r["name"]: r for r in rows}
        self.assertFalse(ok)
        self.assertNotEqual(by["timing_cpu_s"].get("rule"), "measurement (not compared)")

    def test_17_a_key_number_cannot_be_a_measurement(self):
        wt = TMP / "wt-17"; wt.mkdir()
        key = "test-ck-direct-v1"
        make_split(None, None, key)
        text = units_script().replace('len({r[0] for r in rows})})', 'len({r[0] for r in rows})}, measurements=["mean_choice"])')
        (wt / "analysis").mkdir()
        (wt / "analysis/main.py").write_text(text)
        os.environ["FACTORY_RUN_ID"] = f"rck-{time.time_ns()}"
        try:
            with self.assertRaises(data.DataError) as cm:
                pack._run({"project": "ck-direct", "grants": [{"id": "toy", "key": key, "part": "explore"}], "sandbox_seconds": 120,
                           "primary": None},
                          wt, "analysis/main.py", required=["mean_choice"])
        finally:
            os.environ.pop("FACTORY_RUN_ID", None)
        self.assertIn("as measurements: a key number is always compared", str(cm.exception))


class CountsMatchExactly(unittest.TestCase):
    def test_whole_number_counts_need_an_exact_match(self):
        from factory.core import analysis
        c = {"n": {"value": 1000000}, "beta": {"value": 0.42}}
        rows = {r["name"]: r for r in analysis.compare(c, {"n": {"value": 1000001}, "beta": {"value": 0.42 + 1e-8}})}
        self.assertFalse(rows["n"]["match"]); self.assertEqual(rows["n"]["rule"], "default exact (counts)")
        self.assertTrue(rows["beta"]["match"])
        self.assertTrue(analysis.compare({"n": {"value": 812}}, {"n": {"value": 812.0}})[0]["match"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
