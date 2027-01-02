"""Software pack: the implementer's self-run tool, unstable tests and blocking design conflicts (no claude, no network)."""
import io, json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_software_units import BASE, build_ledger, repo  # noqa: E402
from factory.core import runner, sandbox  # noqa: E402
from factory.core.hooks import guard  # noqa: E402
from factory.packs.software import build, pack, selfrun, trace  # noqa: E402

GUARD = Path(guard.__file__)
OK = '<testsuite><testcase name="REQ-001 WP-01 adds"/></testsuite>'
RUN = ("import pathlib, sys\nsys.path.insert(0, 'src')\nimport calc\nok = calc.add(2, 3) == 5\n"
       "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"REQ-001 WP-01 adds\">' + "
       "('' if ok else '<failure message=\"wrong sum\"/>') + '</testcase></testsuite>')\nsys.exit(not ok)\n")
MANIFEST = {"version": 1, "packages": [], "checks": [{"name": "compile", "run": ["python3", "-m", "compileall", "-q", "src"]}],
            "tests": [{"name": "unit", "run": ["python3", "tests/run.py", "{report}"]}, {"name": "other", "run": ["python3", "tests/run.py", "{report}"]}]}


class SelfRuns(unittest.TestCase):
    def tool(self, calc="def add(a, b):\n    return a + b\n", manifest=MANIFEST, files=None, before=(0, 0)):
        wt = repo({"tests/run.py": RUN, "factory-build.json": json.dumps(manifest), "src/calc.py": calc, **(files or {})})
        self.wt, self.run_dir = Path(wt), Path(tempfile.mkdtemp(prefix="sw-self-", dir=BASE))
        frozen = {f: runner.sha_file(self.wt / f) for f in ("tests/run.py", "factory-build.json")}
        return selfrun.SelfRun({"worktree": str(wt), "run_dir": str(self.run_dir), "frozen": frozen, "steps": selfrun.step_names(manifest),
                                "default": selfrun.step_names(manifest), "stop": str(self.run_dir / "STOP"), "used": before})

    def clean(self):
        self.assertEqual(runner.git(self.wt, "status", "--porcelain", "--ignored").stdout, "")

    def test_pass_fail_and_record(self):
        """@relation(SF-BLD-011, scope=function)"""
        sr = self.tool("def add(a, b):\n    return a - b\n")
        res = sr.call({"steps": ["tests: unit"]})
        self.assertEqual((res["result"], res["failed"], [f["name"] for f in res["failures"]]), ("fail", 1, ["REQ-001 WP-01 adds"]))
        self.clean()   # no report, cache or copy in the worktree
        (self.wt / "src/calc.py").write_text("def add(a, b):\n    return a + b\n")   # not committed: the tool sees current files
        self.assertEqual(sr.call({})["result"], "pass")
        self.assertEqual(list(sr.work.glob("run-*")), [])
        es = selfrun.entries([self.run_dir])
        self.assertEqual([(e["n"], e["result"], e["steps"]) for e in es], [(1, "fail", ["tests: unit"]), (2, "pass", ["tests: unit", "tests: other"])])
        self.assertTrue(all(isinstance(e["seconds"], float) and e["t"] for e in es), es)   # a fast run takes 0.0 s

    def test_what_passing_tests_print(self):
        """A page needs the numbers of a simulation, and only the test prints them.
        @relation(SF-BLD-011, scope=function)"""
        run = ("import os, pathlib, sys\nassert os.environ['PYTEST_ADDOPTS'] == '-o junit_logging=system-out'\n"
               "pathlib.Path(sys.argv[1]).write_text('<testsuite><testcase name=\"a\"><system-out>---- Captured Out ----\\nshare: 0.0210\\n\\n</system-out></testcase>"
               "<testcase name=\"b\"/></testsuite>')\n")
        sr = self.tool(files={"tests/run.py": run})
        self.assertEqual(sr.call({"steps": ["tests: unit"]})["printed"], [{"name": "a", "printed": "share: 0.0210"}])
        with mock.patch.object(build, "bwrap", side_effect=lambda argv, *a, env=None, **k: self.assertNotIn("PYTEST_ADDOPTS", env) or {"rc": 0, "seconds": 0, "stdout": "", "stderr": "", "text": ""}):
            build.run_group(MANIFEST, "tests", self.wt, self.run_dir / "check")   # a check of the runner stays as it was
        ok = [{"name": "tests: unit", "group": "tests", "rc": 0, "seconds": 1, "tail": "", "report_ok": True}]
        many = selfrun.report(ok, [{"name": f"t{i}", "status": "passed", "message": "", "printed": "x " * 1000} for i in range(200)])
        self.assertLessEqual(len(json.dumps(many["printed"])), 2 * selfrun.PRINTED_BUDGET)
        self.assertEqual((many["result"], len(many["printed"]) + many["more_printed"]), ("pass", 200))
        long = selfrun.report(ok, [{"name": "t", "status": "passed", "message": "", "printed": "y" * (selfrun.MAX_PRINTED - 11) + " share: 0.0210"}])["printed"][0]["printed"]
        self.assertTrue(long.endswith("y share: [cut]"), long[-30:])   # never half a number
        self.assertNotIn("printed", selfrun.report(ok, [{"name": "t", "status": "passed", "message": ""}]))

    def test_only_known_step_names(self):
        """Commands, chains, paths and options have no way in, and a refused call runs nothing.
        @relation(SF-BLD-011, scope=function)"""
        sr = self.tool()
        with mock.patch.object(sr, "run", side_effect=AssertionError("ran")):
            for bad in ({"steps": ["tests: unit; id"]}, {"steps": ["tests: unit && touch x"]}, {"steps": "tests: unit"}, {"steps": ["../x"]},
                        {"steps": ["/etc/passwd"]}, {"steps": ["checks: compile"]}, {"steps": [["tests: unit"]]}, {"steps": None}, {"command": "id"},
                        {"steps": [], "cwd": "/"}, {"steps": [], "env": {"A": "b"}}, [], "id"):
                with self.assertRaises(selfrun.Refused, msg=bad):
                    sr.call(bad)
        self.assertEqual(selfrun.entries([self.run_dir]), [])

    def test_a_changed_frozen_file_runs_nothing(self):
        """@relation(SF-BLD-011, SF-BLD-004, scope=function)"""
        for f, text in (("tests/run.py", "import sys; open(sys.argv[1], 'w').write('" + OK + "')\n"),
                        ("factory-build.json", json.dumps(dict(MANIFEST, tests=[{"name": "unit", "run": ["python3", "-c", "1", "{report}"]}])))):
            sr = self.tool()
            (self.wt / f).write_text(text)
            with mock.patch.object(build, "bwrap", side_effect=AssertionError("ran")):
                res = sr.call({"steps": ["tests: unit"]})
            self.assertEqual(res["result"], "not run")
            self.assertIn("frozen files differ", res["why"])
        sr = self.tool()   # a link to the same bytes is no frozen file either
        (self.wt / "tests/run.py").rename(self.run_dir / "run.py")
        (self.wt / "tests/run.py").symlink_to(self.run_dir / "run.py")
        self.assertEqual(sr.call({})["result"], "not run")

    def test_product_code_cannot_write_out_of_the_copy(self):
        """Code under test and a build step try to change the worktree, the run folder and the home.
        @relation(SF-BLD-011, scope=function)"""
        target = Path(tempfile.mkdtemp(prefix="sw-out-", dir=BASE))
        evil = "\nimport pathlib\nfor p in (%r, '/work/.git', '../x', '/cache/x'):\n" \
               "    try: pathlib.Path(p).write_text('owned')\n    except OSError: pass\n" % str(target / "x")
        m = dict(MANIFEST, build=[{"name": "b", "run": ["python3", "src/calc.py"]}])
        sr = self.tool("def add(a, b):\n    return a + b\n" + evil, manifest=m)
        res = sr.call({"steps": []})
        self.assertEqual([s["rc"] for s in res["steps"]], [0, 0], res)
        self.clean()
        self.assertEqual((self.wt / "tests/run.py").read_text(), RUN)
        self.assertTrue((self.wt / ".git").is_dir())
        self.assertEqual(list(target.iterdir()), [])
        self.assertFalse((build.CACHE / "x").exists())

    def test_no_host_file_reaches_the_answer(self):
        """The step reads outside the worktree, and leaves links in its report folder for the runner to follow.
        @relation(SF-BLD-011, scope=function)"""
        secret = Path(tempfile.mkdtemp(prefix="sw-secret-", dir=BASE))
        (secret / "report.xml").write_text('<testsuite><testcase name="hidden"><failure message="owner-only-7f3a"/></testcase></testsuite>')
        (secret / "p.tap").write_text("not ok 1 - owner-only-7f3a\n")
        code = f"""
import os, pathlib
def add(a, b):
    try: print(pathlib.Path({str(secret / 'report.xml')!r}).read_text(), flush=True)
    except OSError as e: print("refused", type(e).__name__, flush=True)
    os.symlink({str(secret / 'report.xml')!r}, "/out/report.xml.new"); os.rename("/out/report.xml.new", "/out/report.xml")
    os.symlink({str(secret / 'p.tap')!r}, "/out/progress.tap"); os.symlink({str(secret)!r}, "/out/kept")
    pathlib.Path("note.txt").write_text("planted")
    os._exit(1)
"""
        sr = self.tool(code)
        res = sr.call({"steps": ["tests: unit"]})
        self.assertEqual(res["result"], "fail")
        self.assertNotIn("owner-only-7f3a", json.dumps(res))
        self.assertIn("refused FileNotFoundError", json.dumps(res))
        self.assertEqual(sorted(x.name for x in secret.iterdir()), ["p.tap", "report.xml"])   # nothing copied through the link

    def test_links_are_not_copied(self):
        """@relation(SF-BLD-011, scope=function)"""
        sr = self.tool(files={"src/ok.txt": "1"})
        secret = self.run_dir / "secret"
        secret.mkdir()
        (secret / "s.txt").write_text("owner-only")
        (self.wt / "src/link.txt").symlink_to(secret / "s.txt")
        (self.wt / "src/dir").symlink_to(secret)
        os.link(secret / "s.txt", self.wt / "src/hard.txt")
        self.assertEqual(sorted(sr.files()), ["factory-build.json", "src/calc.py", "src/ok.txt", "tests/run.py"])

    def test_limits(self):
        """@relation(SF-BLD-011, scope=function)"""
        slow = {**MANIFEST, "checks": [], "tests": [{"name": "unit", "run": ["python3", "-c", "import time; time.sleep(60)", "{report}"]},
                                                    {"name": "other", "run": ["python3", "tests/run.py", "{report}"]}]}
        sr = self.tool(manifest=slow, before=(selfrun.RUNS_PER_TASK - 1, 0))   # earlier attempts of the task count
        with mock.patch.object(selfrun, "RUN_S", 2):
            t0 = time.time()
            res = sr.call({})
        self.assertLess(time.time() - t0, 20)
        self.assertEqual((res["result"], res["not_run"], res["self_runs_left"]), ("fail", ["tests: other"], 0))
        with self.assertRaises(selfrun.Refused):
            sr.call({})
        self.assertRaises(selfrun.Refused, self.tool(before=(1, selfrun.TASK_S - 5)).call, {})
        sr = self.tool()
        sr.stop.touch()
        self.assertRaises(selfrun.Refused, sr.call, {})
        (self.run_dir / selfrun.LOG).write_text('{"n": 1, "t": 1}\n')   # a run that was cut off counts in full
        self.assertEqual(selfrun.used([self.run_dir]), (1, selfrun.RUN_S))
        self.assertEqual(selfrun.entries([self.run_dir])[0]["result"], "cut off")

    def test_no_agent_file_while_the_network_is_on(self):
        """@relation(SF-BLD-011, SF-BLD-002, scope=function)"""
        m = dict(MANIFEST, packages=[{"dir": ".", "tool": "npm"}])
        sr = self.tool(manifest=m, files={"package.json": "{}", "package-lock.json": '{"name": "committed"}', "notes.txt": "x"})
        sr.frozen["package.json"] = runner.sha_file(self.wt / "package.json")
        (self.wt / "package-lock.json").write_text('{"name": "changed by the agent"}')
        seen = {}

        def install(_m, base, _out, until):
            seen.update({str(f.relative_to(base)): f.read_text() for f in Path(base).rglob("*") if f.is_file()})
            return []
        with mock.patch.object(build, "install", install):
            sr.call({"steps": []})
        self.assertEqual({k: v for k, v in seen.items() if k != "factory-build.json"}, {"package.json": "{}", "package-lock.json": '{"name": "committed"}'})
        (self.wt / ".npmrc").write_text("registry=http://evil")
        with mock.patch.object(build, "install", side_effect=AssertionError("ran")):
            self.assertIn(".npmrc is not allowed", json.dumps(sr.call({"steps": []})))

    def test_answer_is_cut_to_the_failing_cases(self):
        """@relation(SF-BLD-011, scope=function)"""
        cases = [{"name": f"c{i}", "status": "failed" if i < 50 else "passed", "message": "m" * 6000} for i in range(500)]
        res = selfrun.report([{"name": "tests: unit", "group": "tests", "rc": 1, "seconds": 1, "tail": "t" * 5000, "failed": 50, "cases": 500, "report_ok": True}], cases)
        self.assertEqual((len(res["failures"]), res["more_failures"], res["failed"]), (20, 30, 50))
        self.assertLess(len(json.dumps(res)), 16000)
        self.assertEqual(selfrun.report([{"name": "tests: unit", "group": "tests", "rc": 0, "seconds": 1, "tail": "", "report_ok": False}], [])["result"], "fail")

    def test_server_protocol(self):
        """@relation(SF-BLD-011, scope=function)"""
        sr = self.tool()
        ask = lambda i, method, **p: json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": p}) + "\n"
        out = io.StringIO()
        selfrun.serve(sr, io.StringIO(ask(1, "initialize", protocolVersion="2025-06-18") + '{"jsonrpc":"2.0","method":"notifications/initialized"}\nnot json\n'
                                      + ask(2, "tools/list") + ask(3, "tools/call", name="bash", arguments={}) + ask(4, "tools/call", name="run_tests", arguments={"steps": ["x"]})
                                      + ask(5, "tools/call", name="run_tests", arguments={"steps": ["tests: unit"]})), out)
        r = {m["id"]: m for m in map(json.loads, out.getvalue().splitlines())}
        self.assertEqual([t["name"] for t in r[2]["result"]["tools"]], ["run_tests"])
        self.assertEqual(r[2]["result"]["tools"][0]["inputSchema"]["properties"]["steps"]["items"]["enum"], ["tests: unit", "tests: other"])
        self.assertIn("error", r[3])
        self.assertTrue(r[4]["result"]["isError"])
        self.assertEqual(json.loads(r[5]["result"]["content"][0]["text"])["result"], "pass")

    def test_the_sandbox_ends_with_the_agent(self):
        """@relation(SF-BLD-011, scope=function)"""
        mark = f"/tmp/mark-{os.getpid()}-{time.time_ns()}"   # only a name on the command line of the step
        m = dict(MANIFEST, checks=[{"name": "slow", "run": ["python3", "-c", "import time; time.sleep(50)", mark]}])
        sr = self.tool(manifest=m)
        cfg = self.run_dir / "selfrun.json"
        cfg.write_text(json.dumps({"worktree": str(self.wt), "run_dir": str(self.run_dir), "frozen": sr.frozen, "steps": sr.names, "default": sr.names,
                                   "stop": str(sr.stop), "used": [0, 0]}))
        s = selfrun.servers(cfg)[selfrun.SERVER]
        p = subprocess.Popen([s["command"], *s["args"]], env=s["env"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "run_tests", "arguments": {}}}) + "\n")
        p.stdin.flush()
        alive = lambda: any(mark in c for c in (self.cmdline(x) for x in Path("/proc").glob("[0-9]*")))
        wait = lambda want: next((True for _ in range(100) if alive() == want or time.sleep(0.1)), False)
        self.assertTrue(wait(True))
        p.stdin.close()   # what the end of the agent does
        self.assertEqual(p.wait(10), 0)
        self.assertTrue(wait(False))
        p.stdout.close()
        self.assertEqual(selfrun.entries([self.run_dir])[0]["result"], "cut off")

    @staticmethod
    def cmdline(proc):
        try:
            return (proc / "cmdline").read_text(errors="replace")
        except OSError:
            return ""

    def test_only_the_implementer_with_a_frozen_manifest_gets_the_tool(self):
        """@relation(SF-BLD-011, scope=function)"""
        self.tool()
        con, _ = build_ledger()
        con.execute("UPDATE projects SET repo=?", (str(self.wt),))
        proj = con.execute("SELECT * FROM projects").fetchone()
        task = lambda t: {"id": 1, "type": t, "stage": "3-build", "input": "{}"}
        self.assertIsNone(pack.agent_mcp(con, proj, task("implement"), self.run_dir, self.wt))   # nothing frozen yet
        pack.freeze(con, proj, ["factory-build.json"], "manifest", None)
        got = pack.agent_mcp(con, proj, task("implement"), self.run_dir, self.wt)
        self.assertEqual(got["tools"], [selfrun.TOOL_NAME])
        self.assertEqual([t for t in pack.TASK_TYPES if t != "implement" and pack.agent_mcp(con, proj, task(t), self.run_dir, self.wt)], [])
        self.assertNotIn("Bash", pack.TASK_TYPES["implement"]["tools"])

    def test_guard_refuses_a_shell_and_other_tools(self):
        """@relation(SF-CORE-004, SF-BLD-011, scope=function)"""
        self.tool()
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(pack.WORKER + [selfrun.TOOL_NAME]), FACTORY_WORKTREE=str(self.wt), FACTORY_SCOPE='["src/**"]',
                   FACTORY_FROZEN='["tests/run.py"]', FACTORY_CANARY=str(self.run_dir / "c"), FACTORY_STOP=str(self.run_dir / "STOP"))
        rc = lambda tool, **i: subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": i}), env=env,
                                              capture_output=True, text=True).returncode
        self.assertEqual(rc(selfrun.TOOL_NAME, steps=[]), 0)
        self.assertEqual([rc("Bash", command="id"), rc("mcp__factory__other"), rc("mcp__evil__run_tests"), rc("Edit", file_path="tests/run.py"),
                          rc("Read", file_path=str(self.run_dir / "selfrun.json")), rc("Write", file_path="src/../tests/run.py")], [2] * 6)

    def test_rm_tree_never_follows_a_link(self):
        d = Path(tempfile.mkdtemp(prefix="sw-rm-", dir=BASE))
        (d / "keep").mkdir()
        (d / "keep" / "f").write_text("x")
        (d / "link").symlink_to(d / "keep")
        sandbox.rm_tree(d / "link")
        self.assertTrue((d / "keep" / "f").is_file() and not (d / "link").is_symlink())



class Unstable(unittest.TestCase):
    """The first run of a step and its rerun differ by what the fake report says."""

    def green(self, runs, ctx=None):
        """_green on a repo whose one test step gives these results in turn: a dict case -> passes, per run."""
        d = repo({"src/x.py": "x = 1\n"})
        turn = iter(runs)

        def bwrap(argv, wt, rel, out, **k):
            res = next(turn)
            xml = "".join(f'<testcase name="{n}">{"" if ok else "<failure message=%r/>" % (n + " broke")}</testcase>' for n, ok in res.items())
            (Path(out) / "report.xml").write_text(f"<testsuite>{xml}</testsuite>".replace("'", '"'))
            return {"rc": int(not all(res.values())), "seconds": 1, "stdout": "", "stderr": ""}
        m = {"version": 1, "tests": [{"name": "unit", "run": ["node", "{report}"]}]}
        base = {"out": tempfile.mkdtemp(prefix="sw-g-", dir=BASE), "design": {"work_packages": [], "test_globs": []}, "must": ["REQ-001"],
                "requirements": {"requirements": []}}
        with mock.patch.object(build, "bwrap", bwrap), mock.patch.object(build, "load_manifest", return_value=m), \
                mock.patch.object(build, "wait_quiet", return_value={"waited_s": 0, "load_1m": 0, "cores": 1, "quiet": True}), \
                mock.patch.object(trace, "compose", return_value=[]):
            out = pack._green({**base, **(ctx or {})}, d, smoke=False, build_too=False)
        self.assertRaises(StopIteration, next, turn)   # every planned run took place, no more
        return out

    def test_a_mixed_rerun_is_unstable_and_never_passed(self):
        """@relation(SF-BLD-012, scope=function)"""
        out = self.green([{"REQ-001 a": False, "REQ-002 b": False, "REQ-003 c": True}, {"REQ-001 a": True, "REQ-002 b": False, "REQ-003 c": False}])
        self.assertEqual({(u["case"], u["first"], u["second"]) for u in out["unstable"]}, {("REQ-001 a", "failed", "passed"), ("REQ-003 c", "passed", "failed")})
        self.assertEqual([f["name"] for f in out["failures"]], ["REQ-002 b"])   # a real failure stays one
        self.assertFalse(out["all_pass"] or out["matrix"]["REQ-001"]["ok"])
        self.assertIn("REQ-001 a broke", json.dumps(out["unstable"]))
        self.assertTrue(any(s["group"] == "rerun" for s in out["steps"]))

    def test_no_rerun_when_green_and_a_stable_failure_stays_a_failure(self):
        """@relation(SF-BLD-012, scope=function)"""
        self.assertTrue(self.green([{"REQ-001 a": True}])["all_pass"])
        out = self.green([{"REQ-001 a": False}] * 2)
        self.assertEqual((out["unstable"], out["failed"]), ([], 1))
        self.green([{f"REQ-001 {i}": False for i in range(build.BROKEN_RUN)}])   # a broken run is not repeated

    def test_an_earlier_check_of_the_same_code_counts(self):
        """@relation(SF-BLD-012, scope=function)"""
        code = self.green([{"REQ-001 a": True}])["code"]
        old = lambda **k: {"earlier_checks": [{"record": 7, "kind": "focus_check", "code": code, "failures": [], "green_steps": [], **k}]}
        out = self.green([{"REQ-001 a": True}], old(failures=[["tests: unit", "REQ-001 a"]]))
        self.assertEqual([(u["first"], u["second"]) for u in out["unstable"]], [("failed", "passed")])
        self.assertFalse(out["all_pass"])
        self.assertTrue(self.green([{"REQ-001 a": False}] * 2, old(green_steps=["tests: unit"]))["unstable"])
        self.assertTrue(self.green([{"REQ-001 a": True}], old(failures=[["tests: unit", "REQ-001 a"]], code="other"))["all_pass"])   # other code

    def test_it_goes_to_the_tests_author_and_holds_the_release(self):
        """@relation(SF-BLD-012, SF-LAB-005, scope=function)"""
        con, proj = build_ledger()
        u = {"case": "REQ-001 a", "step": "tests: unit", "code": "c", "first": "failed", "second": "passed", "seen": "rerun", "message": "m"}
        out = {"all_pass": False, "failed": 0, "product_failed": True, "problems": ["1 unstable"], "unstable": [u], "code": "c"}
        pack.ingest(con, proj, {"type": "focus_check", "stage": "3-build", "input": "{}"}, None, out)
        self.assertEqual(con.execute("SELECT stage FROM projects").fetchone()[0], "2-tests")
        self.assertEqual(pack.rounds_used(con, "p1", "3-build", "fix"), 0)
        self.assertFalse(con.execute("SELECT 1 FROM records WHERE kind='check_return'").fetchone())
        task = con.execute("SELECT * FROM tasks WHERE type='tests' AND status='queued'").fetchone()
        self.assertEqual(json.loads(task["input"])["fix"]["unstable_tests"], [u])
        self.assertIn("unexplained unstable test REQ-001 a", pack.gate_checks(con, "p1", "5-release"))
        wt = repo({"tests/a.py": "x"})
        said = lambda **k: {"tests": [], "fixtures": [], "hips": [], "unstable": [{"case": "REQ-001 a", "cause": "a race in add", "owner": "product", "change": "none", **k}]}
        self.assertTrue(any("without a cause" in x for x in pack.check_output(con, proj, task, {"tests": [], "fixtures": [], "hips": []}, wt)))
        self.assertTrue(any("without a cause" in x for x in pack.check_output(con, proj, task, said(cause=" "), wt)))
        self.assertFalse(any("without a cause" in x for x in pack.check_output(con, proj, task, said(), wt)))
        pack.ingest(con, proj, dict(task), None, dict(said(), handoff=""))
        self.assertEqual(pack.open_unstable(con, "p1"), [])
        self.assertEqual([x for x in pack.gate_checks(con, "p1", "5-release") if "given to no implementer" not in x], [])
        self.assertEqual(len(pack.gate_checks(con, "p1", "5-release")), 1)   # explained, but nobody has corrected the product yet
        con.execute("DELETE FROM tasks")
        self.assertIsNone(pack.stage_plan_for(con, "p1", "3-build", "exploratory"))   # a product defect: the implementer first
        row = con.execute("SELECT type, input FROM tasks").fetchall()
        self.assertEqual([r["type"] for r in row], ["implement"])
        self.assertIn("a race in add", row[0]["input"])


def conflict(item="REQ-001", against="REQ-001 a", wrong="test", loc="tests/a.test.ts:3", wp="WP-01"):
    return {"wp": wp, "item": item, "contradicts": against, "evidence": [{"locator": loc, "note": "expects 6"}], "wrong": wrong}


class Conflicts(unittest.TestCase):
    def build(self):
        con, _ = build_ledger()
        wps = [{"id": "WP-01", "depends": []}, {"id": "WP-02", "depends": ["WP-01"]}, {"id": "WP-03", "depends": []}, {"id": "WP-04", "depends": ["WP-02"]}]
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','design','1-design',?,'runner',0)",
                    (json.dumps({"work_packages": [dict(w, scope=[]) for w in wps], "test_globs": ["tests/**"]}),))
        pack.queue(con, "p1", "3-build", ["implement"], {"wp_index": 0, "round": 1})
        return con, con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()

    def step(self, con, proj, conflicts=(), done=True):
        t = con.execute("SELECT * FROM tasks WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
        con.execute("UPDATE tasks SET status='running' WHERE id=?", (t["id"],))
        pack.ingest(con, proj, t, None, {"wp": "x", "done": done, "files": [], "handoff": "", "open": [], "hips": [], "design_conflicts": list(conflicts)})
        con.execute("UPDATE tasks SET status='done' WHERE id=?", (t["id"],))
        return self.queued(con)

    def queued(self, con):
        return [json.loads(r["input"]).get("wp_index", r["type"]) for r in con.execute("SELECT type, input FROM tasks WHERE status='queued' ORDER BY id")]

    def answer(self, con, choice):
        r = con.execute("SELECT * FROM records WHERE kind='interaction_point' ORDER BY id DESC LIMIT 1").fetchone()
        b = dict(json.loads(r["body"]), status="applied", answer=choice)
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), r["id"]))
        return pack.apply_answer(con, r, b, choice)

    def points(self, con):
        return [json.loads(r[0]) for r in con.execute("SELECT body FROM records WHERE kind='interaction_point' ORDER BY id")]

    def test_without_a_conflict_the_packages_run_in_order(self):
        """@relation(SF-BLD-010, scope=function)"""
        con, proj = self.build()
        self.assertEqual([self.step(con, proj) for _ in range(4)], [[1], [2], [3], ["green_check"] + pack.review_tasks("3-build")])

    def test_only_the_affected_package_and_its_dependents_wait(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj = self.build()
        self.assertEqual(self.step(con, proj, [conflict()], done=False), [2])   # WP-02 and WP-04 wait for WP-01, WP-03 goes on
        self.assertEqual(self.step(con, proj), [])                              # and no check runs
        b = self.points(con)[0]
        self.assertEqual((b["blocking"], b["wps"], b["options"]), (True, ["WP-01"], [pack.CONTINUE, *pack.CONFLICT_ROUTES]))
        self.assertTrue(any("open blocking HIP" in x for x in pack.gate_checks(con, "p1", "3-build")))
        self.assertEqual(self.answer(con, pack.CONTINUE), "the held work goes on")
        self.assertEqual(self.queued(con), [0])                                 # it was not done: it runs again, with the decision
        self.assertEqual(self.step(con, proj, [conflict()]), [1])               # the decided conflict is not asked again
        self.assertEqual(len(self.points(con)), 1)
        self.assertEqual([self.step(con, proj) for _ in range(2)], [[3], ["green_check"] + pack.review_tasks("3-build")])

    def test_an_answer_while_another_package_runs(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj = self.build()
        self.step(con, proj, [conflict()])
        con.execute("UPDATE tasks SET status='running' WHERE status='queued'")   # WP-03 runs
        self.answer(con, pack.CONTINUE)
        self.assertEqual(self.queued(con), [])
        con.execute("UPDATE tasks SET status='queued' WHERE status='running'")
        self.assertEqual(self.step(con, proj), [1])   # its end goes on with the package that waited

    def test_a_fix_round_waits_before_its_check(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj = self.build()
        con.execute("DELETE FROM tasks")
        pack.queue(con, "p1", "3-build", ["implement", "green_check"] + pack.review_tasks("3-build"), {"round": 2, "wp_index": "all", "fix": {"x": 1}})
        self.assertEqual(self.step(con, proj, [conflict()]), [])
        self.answer(con, pack.CONTINUE)
        self.assertEqual(self.queued(con), ["focus_check"])

    def test_every_owner_can_be_chosen(self):
        """@relation(SF-HIP-008, SF-LAB-005, scope=function)"""
        for choice, stage in pack.CONFLICT_ROUTES.items():
            con, proj = self.build()
            self.step(con, proj, [conflict()])
            self.answer(con, choice)
            self.assertEqual(con.execute("SELECT stage FROM projects").fetchone()[0], stage)
            t = con.execute("SELECT * FROM tasks WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            self.assertEqual((t["type"], json.loads(t["input"])["fix"]["design_conflicts"][0]["item"]), (pack.AUTHOR[stage], "REQ-001"))
            self.assertFalse(con.execute("SELECT 1 FROM tasks WHERE status='queued' AND stage='3-build'").fetchone())

    def test_the_recommendation_follows_the_evidence(self):
        """@relation(SF-HIP-008, scope=function)"""
        rec = lambda *c: pack.recommend_conflict([pack.norm_conflict(x) for x in c], ["tests/**"])
        tests, design, reqs = pack.CONFLICT_ROUTES
        self.assertEqual(rec(conflict()), tests)
        self.assertEqual(rec(conflict(wrong="design", loc="docs/design.md:9")), design)
        self.assertEqual(rec(conflict(wrong="requirement", loc="docs/sdoc/requirements.sdoc:4")), reqs)
        self.assertEqual(rec(conflict(wrong="requirement", loc="REQ-001")), reqs)
        self.assertEqual(rec(conflict(loc="src/a.ts:1")), pack.CONTINUE)       # calls a test wrong, cites only its own code
        self.assertEqual(rec(conflict(wrong="unclear")), pack.CONTINUE)
        self.assertEqual(rec("an old sentence"), pack.CONTINUE)
        self.assertEqual(rec(conflict(), conflict(wrong="design", loc="docs/design.md:9")), design)   # the earliest owner

    def test_old_records_and_old_points(self):
        """A ledger from before: plain sentences, a non-blocking point with the old action.
        @relation(SF-HIP-007, SF-HIP-008, scope=function)"""
        con, proj = self.build()
        text = "REQ-095 needs byte-equal screenshots, the renderer is not deterministic"
        old = {"class": "design", "action": "hip", "stage": "3-build", "raised_by": "implementer", "short": "s", "question": "q", "assumed": pack.CONTINUE,
               "options": [pack.CONTINUE, "reopen the tests stage", "reopen the design stage"], "evidence": [{"locator": "ledger", "note": "WP-01: " + text}]}
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)", (json.dumps(old),))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','implementation','3-build',?,'runner',0)",
                    (json.dumps({"wp": "WP-01", "design_conflicts": [text]}),))
        self.assertEqual(self.answer(con, pack.CONTINUE), "recorded")
        self.assertEqual(self.step(con, proj, [text]), [1])   # decided in the old form: not asked again
        self.assertEqual(len(self.points(con)), 1)
        self.assertEqual(self.step(con, proj, ["another old sentence"]), [2])
        self.assertEqual(self.points(con)[1]["recommendation"], pack.CONTINUE)

    def test_output_check(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj = self.build()
        task, wt = con.execute("SELECT * FROM tasks").fetchone(), repo({"x": "x"})
        probs = lambda c: [x for x in pack.check_output(con, proj, task, {"hips": [], "design_conflicts": [c]}, wt) if "design conflict" in x]
        self.assertEqual(probs(conflict()), [])
        for bad in (conflict(item=" "), conflict(against=""), conflict(loc=""), conflict(wp="WP-99")):
            self.assertTrue(probs(bad), bad)


if __name__ == "__main__":
    unittest.main()
