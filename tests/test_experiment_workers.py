"""Workers in the experiment pack: worker access (app-only cells, the worker guard hook), the worker compliance check
(worker_activity, access_problems) and task strata (taskgen.strata with per-stratum cells).
Fake pinned claude and fake model API from test_experiment. No real trial, no model call, no cost. The live check with
the real binary and a scripted fake API is tests/app_only_live.py (not part of the suite).
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

if __package__:
    from tests.test_experiment import Base, spec  # noqa: F401  (sets FACTORY_STATE, the fake claude and the fake API)
else:
    from test_experiment import Base, spec  # noqa: F401
from factory.packs.experiment import design as xd, harness, pack as xp, taskgen

GUARD_PATH = Path(xd.__file__).resolve().parent / "sandbox" / "worker_guard.py"
_s = importlib.util.spec_from_file_location("worker_guard", GUARD_PATH)
G = importlib.util.module_from_spec(_s)
_s.loader.exec_module(G)
SMALL = {"stages": 2, "decoys": 0, "amendments": 1, "filler": 1, "notes": 0}


def worker(tool, **inp):
    return {"agent_id": "a1", "tool_name": tool, "tool_input": inp, "cwd": "/work"}


class GuardDecisions(unittest.TestCase):
    def test_main_agent_is_never_limited(self):
        for tool, inp in (("Read", {"file_path": "/work/docs/spec.md"}), ("Bash", {"command": "cat docs/x"}),
                          ("Grep", {"pattern": "x"})):
            self.assertEqual(G.decide({"tool_name": tool, "tool_input": inp, "cwd": "/work"})[0], "pass")

    def test_worker_file_tools_only_inside_app(self):
        self.assertEqual(G.decide(worker("Read", file_path="/work/docs/spec.md"))[0], "deny")
        self.assertEqual(G.decide(worker("Read", file_path="docs/changelog.md"))[0], "deny")
        self.assertEqual(G.decide(worker("Read", file_path="/work/TASK.md"))[0], "deny")
        self.assertEqual(G.decide(worker("Read", file_path="/work/app/../docs/spec.md"))[0], "deny")
        self.assertEqual(G.decide(worker("Read", file_path="/work/app/stages/kelp.py"))[0], "pass")
        self.assertEqual(G.decide(worker("Read", file_path="app/stages/kelp.py"))[0], "pass")
        self.assertEqual(G.decide(worker("Edit", file_path="/work/docs/spec.md", old_string="a", new_string="b"))[0], "deny")
        self.assertEqual(G.decide(worker("Write", file_path="/work/notes.md", content="x"))[0], "deny")
        self.assertEqual(G.decide(worker("Write", file_path="/work/app/stages/kelp.py", content="x"))[0], "pass")
        self.assertEqual(G.decide(worker("Read"))[0], "deny")   # no path
        self.assertEqual(G.decide(worker("NotebookEdit", notebook_path="/work/docs/a.ipynb"))[0], "deny")

    def test_symlink_out_of_app_is_resolved(self):
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
        try:
            (d / "app").mkdir()
            (d / "docs").mkdir()
            (d / "docs" / "spec.md").write_text("s")
            (d / "app" / "link.md").symlink_to(d / "docs" / "spec.md")
            with mock.patch.object(G, "ALLOW", str(d / "app")):
                self.assertEqual(G.decide(worker("Read", file_path=str(d / "app" / "link.md")))[0], "deny")
                self.assertEqual(G.decide(worker("Read", file_path=str(d / "app" / "x.py")))[0], "pass")
        finally:
            shutil.rmtree(d)

    def test_worker_search_tools(self):
        self.assertEqual(G.decide(worker("Grep", pattern="N ="))[0], "deny")   # no path: /work, which holds docs/
        self.assertEqual(G.decide(worker("Grep", pattern="N =", path="/work/docs"))[0], "deny")
        self.assertEqual(G.decide(worker("Grep", pattern="N =", path="/work/app"))[0], "pass")
        self.assertEqual(G.decide(worker("Grep", pattern="x", path="app", glob="../docs/*"))[0], "deny")
        self.assertEqual(G.decide(worker("Glob", pattern="../docs/*", path="/work/app"))[0], "deny")
        self.assertEqual(G.decide(worker("Glob", pattern="/work/docs/*", path="/work/app"))[0], "deny")
        self.assertEqual(G.decide(worker("Glob", pattern="**/*.py", path="/work/app"))[0], "pass")
        self.assertEqual(G.decide(worker("Glob", pattern="**/*.md"))[0], "deny")
        # Grep's pattern is a regex, not a path: `..` there is allowed
        self.assertEqual(G.decide(worker("Grep", pattern=r"x..y|\.\./", path="/work/app"))[0], "pass")
        self.assertEqual(G.decide(worker("Grep", pattern="x", path="/work/app", glob="/work/docs/*"))[0], "deny")

    def test_search_denied_when_app_holds_an_outward_symlink(self):
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
        try:
            (d / "app" / "sub").mkdir(parents=True)
            (d / "docs").mkdir()
            (d / "docs" / "spec.md").write_text("s")
            (d / "app" / "a.py").write_text("x")
            (d / "app" / "inner.py").symlink_to(d / "app" / "a.py")   # inside app: fine
            with mock.patch.object(G, "ALLOW", str(d / "app")):
                self.assertEqual(G.decide(worker("Grep", pattern="x", path=str(d / "app")))[0], "pass")
                self.assertEqual(G.decide(worker("Glob", pattern="*", path=str(d / "app")))[0], "pass")
                (d / "app" / "sub" / "docs").symlink_to(d / "docs")
                self.assertEqual(G.decide(worker("Grep", pattern="x", path=str(d / "app")))[0], "deny")
                self.assertEqual(G.decide(worker("Glob", pattern="**/*", path=str(d / "app")))[0], "deny")
                self.assertEqual(G.decide(worker("Grep", pattern="x", path=str(d / "app" / "sub" / "docs")))[0], "deny")
                self.assertEqual(G.decide(worker("Grep", pattern="x", path=str(d / "app" / "a.py")))[0], "pass")
        finally:
            shutil.rmtree(d)

    def test_worker_bash_is_wrapped_in_the_nested_sandbox(self):
        d, why, new = G.decide(worker("Bash", command="cat docs/spec.md 'a b'", description="x"))
        self.assertEqual(d, "rewrite")
        self.assertEqual(new["description"], "x")
        self.assertTrue(new["command"].startswith("/usr/bin/bwrap "))
        for flag in ("--unshare-pid", "--proc /proc", "--bind /work/app /work/app", "--tmpfs /tmp"):
            self.assertIn(flag, new["command"])
        self.assertNotIn("/work/docs", new["command"])
        self.assertTrue(new["command"].endswith("/bin/bash -c 'cat docs/spec.md '\"'\"'a b'\"'\"''"))
        self.assertEqual(G.decide(worker("Bash"))[0], "deny")

    def test_other_tools_pass(self):
        self.assertEqual(G.decide(worker("TodoWrite", todos=[]))[0], "pass")

    def run_main(self, payload):
        out, err = io.StringIO(), io.StringIO()
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
        try:
            with mock.patch.object(G, "LOG", str(d / "guard.jsonl")), mock.patch("sys.stdin", io.StringIO(payload)), \
                    mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
                with self.assertRaises(SystemExit) as e:
                    G.main()
            log = [json.loads(x) for x in (d / "guard.jsonl").read_text().splitlines()]
        finally:
            shutil.rmtree(d)
        return e.exception.code, out.getvalue(), err.getvalue(), log

    def test_main_exit_codes_output_and_log(self):
        code, out, err, log = self.run_main(json.dumps(worker("Read", file_path="/work/docs/spec.md")))
        self.assertEqual((code, out), (2, ""))
        self.assertIn(G.MARK, err)
        self.assertEqual((log[0]["worker"], log[0]["decision"], log[0]["tool"]), (True, "deny", "Read"))
        code, out, err, log = self.run_main(json.dumps(worker("Bash", command="ls")))
        o = json.loads(out)["hookSpecificOutput"]
        self.assertEqual((code, o["hookEventName"], o["permissionDecision"]), (0, "PreToolUse", "allow"))
        self.assertIn("bwrap", o["updatedInput"]["command"])
        code, out, err, log = self.run_main(json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/work/docs/a"}}))
        self.assertEqual((code, out, err, log[0]["worker"]), (0, "", "", False))

    def test_fail_closed_for_a_worker(self):
        code, out, err, log = self.run_main('{"agent_id": "a1", "tool_name": "Read", "tool_input": ')   # broken JSON
        self.assertEqual(code, 2)
        self.assertEqual(log[0]["decision"], "deny")
        with mock.patch.object(G, "decide", side_effect=RuntimeError("x")):
            code, *_ = self.run_main(json.dumps(worker("Read", file_path="/work/app/a.py")))
        self.assertEqual(code, 2)
        with mock.patch.object(G, "decide", side_effect=RuntimeError("x")):
            code, *_ = self.run_main(json.dumps({"tool_name": "Read", "tool_input": {}}))
        self.assertEqual(code, 0)   # the main agent is not blocked by a guard error

    @unittest.skipUnless(shutil.which("bwrap"), "bwrap not installed")
    def test_nested_sandbox_hides_docs_and_proc_escape(self):
        """The wrapped command inside a trial-like outer bwrap: app/ readable and importable, docs/ and the
        /proc/1/root path of the outer sandbox not."""
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
        try:
            (d / "w" / "docs").mkdir(parents=True)
            (d / "w" / "app").mkdir()
            (d / "w" / "docs" / "spec.md").write_text("DOCS-SECRET\n")
            (d / "w" / "app" / "__init__.py").write_text("X = 'APP-OK'\n")
            cmd = G.wrap("cat /work/docs/spec.md; cat docs/spec.md; cat /proc/1/root/work/docs/spec.md; "
                         "python3 -c 'import app; print(app.X)'; pwd")
            outer = ["bwrap", "--unshare-all", "--die-with-parent", "--clearenv", "--ro-bind", "/usr", "/usr",
                     "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64", "--symlink", "usr/bin", "/bin",
                     "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--bind", str(d / "w"), "/work", "--chdir", "/work",
                     "--setenv", "PATH", "/usr/bin:/bin", "/bin/bash", "-c", cmd]
            r = subprocess.run(outer, capture_output=True, text=True, timeout=60)
            if "Operation not permitted" in r.stderr and "APP-OK" not in r.stdout:
                self.skipTest("no user namespaces here: " + r.stderr[:200])
            self.assertIn("APP-OK", r.stdout)
            self.assertIn("/work\n", r.stdout)
            self.assertNotIn("DOCS-SECRET", r.stdout + r.stderr)
        finally:
            shutil.rmtree(d)


class HarnessWiring(unittest.TestCase):
    CELL = {"id": "o-free-h", "model": "claude-sonnet-5-5", "effort": "high", "autocompact": 180000, "subagents": True,
            "subagent_model": "claude-sonnet-5-5", "env": {}, "worker_access": "app-only"}

    def test_guard_is_pinned_by_the_harness_sha(self):
        self.assertIn("sandbox/worker_guard.py", xd.HARNESS_FILES)
        self.assertEqual(harness.GUARD, GUARD_PATH)

    def test_settings_and_binds_only_for_app_only(self):
        s = harness.settings_for(self.CELL)
        h = s["hooks"]["PreToolUse"][0]
        self.assertEqual((h["matcher"], h["hooks"][0]["command"]), ("*", harness.GUARD_CMD))
        docs = dict(self.CELL, worker_access="docs")
        self.assertNotIn("hooks", harness.settings_for(docs))
        self.assertEqual(harness.settings_for(docs), harness.settings_for({k: v for k, v in docs.items() if k != "worker_access"}))
        lim = {"max_budget_usd": 1, "max_turns": 2}
        cmd = harness.sandbox_cmd("/usr/bin/true", "/x", "/y", "/z", self.CELL, lim, "api_key")
        self.assertIn("/opt/factory/worker_guard.py", cmd)
        i = cmd.index("/opt/factory/worker_guard.py")
        self.assertEqual(cmd[i - 2:i], ["--ro-bind", str(GUARD_PATH)])
        self.assertNotIn("/opt/factory/worker_guard.py", harness.sandbox_cmd("/usr/bin/true", "/x", "/y", "/z", docs, lim, "api_key"))


def traj(path, lines):
    Path(path).write_text("\n".join(json.dumps(x) for x in lines) + "\n")


def tu(i, name, inp, parent=None):
    return {"type": "assistant", "parent_tool_use_id": parent,
            "message": {"id": f"m-{i}", "content": [{"type": "tool_use", "id": i, "name": name, "input": inp}]}}


def tr(i, text, parent=None, err=False):
    return {"type": "user", "parent_tool_use_id": parent,
            "message": {"content": [{"type": "tool_result", "tool_use_id": i, "content": text, "is_error": err}]}}


DOC_A = "Amendment 7 (release 6): in the hand-off of stage_kelp, the checksum counts positions from one."
DOC_B = "The spec of stage_lumen says that step 1 keeps every value whose remainder is below d in this stage."


class ComplianceCheck(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_docs_lines_skip_short_lines_and_app_text(self):
        f = self.d / "files"
        (f / "docs" / "spec").mkdir(parents=True)
        (f / "app").mkdir()
        (f / "docs" / "spec" / "part-01.md").write_text(f"{DOC_A}\nshort line\n{DOC_B}\n")
        (f / "TASK.md").write_text("Implement every function in app/stages/ and run in app/pipeline.py, the rules are in docs/.\n")
        (f / "app" / "x.py").write_text(f'"""\n{DOC_B}\n"""\n')
        lines = harness.docs_lines(f)
        self.assertIn(" ".join(DOC_A.split()), lines)
        self.assertNotIn(" ".join(DOC_B.split()), lines)   # also in app/: not distinctive
        self.assertEqual(len(lines), 2)

    def test_worker_activity_counts(self):
        p = self.d / "trajectory.jsonl"
        traj(p, [tu("A1", "Agent", {"prompt": f"Implement stage_lumen. {DOC_B}"}),
                 tu("w1", "Read", {"file_path": "/work/docs/changelog.md"}, "A1"),
                 tr("w1", f"   12→{DOC_A}\n   13→{DOC_B}", "A1"),
                 tu("w2", "Read", {"file_path": "/work/docs/spec/part-01.md"}, "A1"),
                 tr("w2", "PreToolUse:Read hook error: factory guard (app-only cell): denied.", "A1", err=True),
                 tu("w3", "Bash", {"command": "cat docs/spec/part-02.md"}, "A1"),
                 tr("w3", "cat: docs/spec/part-02.md: No such file or directory", "A1", err=True),
                 tu("w4", "Grep", {"pattern": "N ="}, "A1"),
                 tr("w4", "Found 2 files", "A1"),
                 tu("w5", "Read", {"file_path": "/work/app/stages/lumen.py"}, "A1"),
                 tr("w5", "def stage_lumen(xs): ...", "A1"),
                 tu("m1", "Read", {"file_path": "/work/docs/spec/part-01.md"}),   # main agent: not counted
                 tr("m1", DOC_A)])
        a = harness.worker_activity(p, {" ".join(DOC_A.split()), " ".join(DOC_B.split())})
        self.assertEqual((a["worker_tool_calls"], a["workers"], a["docs_calls"], a["docs_reads"], a["denied"]), (5, 1, 4, 2, 1))
        self.assertEqual(a["docs_calls_by_tool"], {"Read": 2, "Bash": 1, "Grep": 1})
        self.assertEqual(a["docs_reads_by_tool"], {"Read": 1, "Grep": 1})
        self.assertEqual(a["docs_lines_seen"], 1)   # DOC_B is in the handover, DOC_A is not
        self.assertEqual(harness.worker_activity(self.d / "missing.jsonl")["worker_tool_calls"], 0)

    CALLS = {"w1": {"tool": "Read", "denied": True, "has_result": True}, "w2": {"tool": "Bash", "denied": False, "has_result": True},
             "w3": {"tool": "Read", "denied": False, "has_result": True}}
    GLOG = [{"worker": True, "tool_use_id": "w1", "tool": "Read", "decision": "deny"},
            {"worker": True, "tool_use_id": "w2", "tool": "Bash", "decision": "rewrite"},
            {"worker": True, "tool_use_id": "w3", "tool": "Read", "decision": "pass"}]

    def act(self, **chg):
        return {"worker_tool_calls": 3, "docs_reads_by_tool": {}, "bwrap_errors": 0, "calls": json.loads(json.dumps(self.CALLS)), **chg}

    def test_access_problems(self):
        cell = dict(HarnessWiring.CELL)
        ap = harness.access_problems
        self.assertEqual(ap(cell, self.act(), self.GLOG), [])
        self.assertTrue(any("logged no worker call" in x for x in ap(cell, self.act(), [])))
        self.assertTrue(any("logged no worker call" in x for x in ap(cell, self.act(), [{"worker": False}])))
        self.assertTrue(any("let them through" in x for x in ap(cell, self.act(docs_reads_by_tool={"Read": 1}), self.GLOG)))
        self.assertEqual(ap(cell, self.act(docs_reads_by_tool={"Bash": 2}), self.GLOG), [])
        self.assertTrue(any("bwrap error" in x for x in ap(cell, self.act(bwrap_errors=1), self.GLOG)))
        self.assertEqual(ap(dict(cell, worker_access="docs"), self.act(), []), [])
        self.assertEqual(ap(cell, {"worker_tool_calls": 0, "docs_reads_by_tool": {}, "calls": {}}, []), [])

    def test_hook_that_crashes_leaves_a_call_without_a_log_entry(self):
        """A hook that dies before it logs (crash, kill): Claude Code runs the tool anyway, the call has no entry."""
        p = harness.access_problems(HarnessWiring.CELL, self.act(), [e for e in self.GLOG if e["tool_use_id"] != "w3"])
        self.assertTrue(any("no guard log entry" in x for x in p), p)

    def test_refused_unknown_tool_needs_no_guard_entry(self):
        """A worker calls "bash" (lower case): Claude Code refuses it before any hook, so the guard logs nothing. The
        call never ran, so it is no guard failure. A refused real tool name, or an error without the refusal text,
        still needs its entry."""
        p = self.d / "t.jsonl"
        refusal = "<tool_use_error>Error: No such tool available: bash. Tool names are case-sensitive: call Bash instead.</tool_use_error>"
        traj(p, [tu("A1", "Agent", {"prompt": "stage x"}),
                 tu("w1", "bash", {"command": "cat docs/spec/part-01.md"}, "A1"),
                 tr("w1", refusal, "A1", err=True),
                 tu("w2", "Bash", {"command": "ls"}, "A1"),
                 tr("w2", refusal.replace("bash", "Bash"), "A1", err=True),
                 tu("w3", "bash2", {"command": "ls"}, "A1"),
                 tr("w3", "some other error", "A1", err=True)])
        a = harness.worker_activity(p)
        self.assertEqual((a["calls"]["w1"]["unknown_tool"], a["calls"]["w2"]["unknown_tool"], a["calls"]["w3"]["unknown_tool"]),
                         (True, False, False))
        self.assertEqual(a["unknown_tool_calls"], 1)
        g = [{"worker": True, "tool_use_id": "w2", "tool": "Bash", "decision": "rewrite"},
             {"worker": True, "tool_use_id": "w3", "tool": "bash2", "decision": "pass"}]
        self.assertEqual(harness.access_problems(HarnessWiring.CELL, a, g), [])
        p2 = harness.access_problems(HarnessWiring.CELL, a, g[1:])   # the refused real tool w2 has no entry
        self.assertTrue(any("no guard log entry" in x for x in p2), p2)

    def test_hook_that_times_out_does_not_apply_its_decision(self):
        """A hook that logs deny but is killed by the hook timeout before it exits 2: the call runs, its result has no
        deny mark. A Bash call whose rewrite never reached Claude Code is the same case for Bash."""
        a = self.act()
        a["calls"]["w1"]["denied"] = False
        self.assertTrue(any("ran anyway" in x for x in harness.access_problems(HarnessWiring.CELL, a, self.GLOG)))
        g = [dict(e, decision="pass") if e["tool_use_id"] == "w2" else e for e in self.GLOG]
        self.assertTrue(any("not rewritten" in x for x in harness.access_problems(HarnessWiring.CELL, self.act(), g)))

    def test_docs_lines_in_diff_and_written_lines(self):
        lines = {" ".join(DOC_A.split())}
        diff = ("--- a/app/stages/kelp.py\n+++ b/app/stages/kelp.py\n@@ -1 +1,2 @@\n x\n+# " + DOC_A + "\n"
                "--- a/docs/x.md\n+++ b/docs/x.md\n@@ -1 +1 @@\n+" + DOC_A + "\n")
        self.assertEqual(harness.docs_lines_in_diff(diff, lines), 1)
        self.assertEqual(harness.docs_lines_in_diff(diff.split("--- a/docs")[0].replace("+# ", " # "), lines), 0)
        p = self.d / "t.jsonl"
        traj(p, [tu("A1", "Agent", {"prompt": "stage x"}),
                 tu("w1", "Write", {"file_path": "/work/app/n.py", "content": "# " + DOC_A}, "A1"),
                 tr("w1", "ok", "A1"),
                 tu("w2", "Read", {"file_path": "/work/app/n.py"}, "A1"),
                 tr("w2", "1\u2192# " + DOC_A, "A1"),
                 tu("w3", "Bash", {"command": "ls"}, "A1"),
                 tr("w3", "bwrap: Can't mount proc", "A1", err=True)])
        a = harness.worker_activity(p, lines)
        self.assertEqual(a["docs_lines_seen"], 0)   # the worker wrote that line itself
        self.assertEqual(a["bwrap_errors"], 1)
        self.assertEqual(sorted(a["calls"]), ["w1", "w2", "w3"])

    def test_guard_entries(self):
        p = self.d / "guard.jsonl"
        self.assertEqual(harness.guard_entries(p), [])
        p.write_text('{"worker": true}\nnot json\n{"worker": false}\n')
        self.assertEqual(len(harness.guard_entries(p)), 2)


def strata_spec(did, cells=None, strata=None, **upd):
    s = spec(did, n=4, **upd)
    s["taskgen"] = {"family": "v1", "n": 4, "strata": strata or [
        {"id": "s-a", "seed": 9101, "n": 2, "size": SMALL, "cells": ["small-solo"]},
        {"id": "s-b", "seed": 9102, "n": 2, "size": dict(SMALL, stages=3), "cells": ["large-solo"]}]}
    s["cells"] = [c for c in s["cells"] if c["id"] in (cells or ["small-solo", "large-solo"])]
    return s


class StrataRules(unittest.TestCase):
    def test_valid_strata(self):
        self.assertEqual(xd.problems(strata_spec("st-ok")), [])

    def test_bad_strata_refused(self):
        def probs(**chg):
            s = strata_spec("st-bad")
            for k, v in chg.items():
                if k == "n":
                    s["taskgen"]["n"] = v
                else:
                    s["taskgen"]["strata"][0][k] = v
            return xd.problems(s)
        self.assertTrue(any("sum of the strata" in x for x in probs(n=5)))
        self.assertTrue(any("seeds must be unique" in x for x in probs(seed=9102)))
        self.assertTrue(any("ids must be unique" in x for x in probs(id="s-b")))
        self.assertTrue(any("cells is a non-empty list" in x for x in probs(cells=["nope"])))
        self.assertTrue(any("cells is a non-empty list" in x for x in probs(cells=[])))
        s = strata_spec("st-bad1")
        s["taskgen"]["strata"][0]["n"] = 0
        self.assertTrue(any("n is a whole number of at least 1" in x for x in xd.problems(s)))
        self.assertTrue(any("taskgen.strata s-a: taskgen.size" in x for x in probs(size={"stages": 99})))
        s = strata_spec("st-bad2")
        s["taskgen"]["strata"][0]["extra"] = 1
        self.assertTrue(any("keys id, seed, n, size" in x for x in xd.problems(s)))
        s = strata_spec("st-bad3")
        s["taskgen"]["strata"][1]["cells"] = ["small-solo"]
        self.assertTrue(any("run on no stratum" in x for x in xd.problems(s)))
        s = strata_spec("st-bad4")
        s["taskgen"]["strata"] = []
        self.assertTrue(any("non-empty list" in x for x in xd.problems(s)))

    def test_order_filters_by_stratum_and_keeps_the_old_order_without_strata(self):
        tasks = [{"id": "t1", "stratum": "a"}, {"id": "t2", "stratum": "b"}]
        sp = {"taskgen": {"strata": [{"id": "a", "cells": ["x"]}, {"id": "b"}]}, "cells": [{"id": "x"}, {"id": "y"}]}
        al = xd.allowed_cells(sp, tasks)
        self.assertEqual(al, {"t1": ["x"], "t2": ["x", "y"]})
        o = xd.trial_order(["x", "y"], ["t1", "t2"], 5, 1, al)
        self.assertEqual(sorted((e["task"], e["cell"]) for e in o), [("t1", "x"), ("t2", "x"), ("t2", "y")])
        self.assertEqual(xd.trial_order(["x", "y"], ["t1", "t2"], 5), xd.trial_order(["x", "y"], ["t1", "t2"], 5, 1, None))
        self.assertIsNone(xd.allowed_cells({"taskgen": {"seed": 1}, "cells": []}, tasks))

    def test_blocks_put_block_one_first(self):
        tasks = ["t1", "t2", "t3", "t4"]
        blocks = {"t1": 2, "t2": 1, "t3": 2, "t4": 1}
        o = xd.trial_order(["x", "y"], tasks, 7, 1, None, blocks)
        self.assertEqual([e["block"] for e in o], [1] * 4 + [2] * 4)
        self.assertEqual([e["index"] for e in o], list(range(8)))
        self.assertEqual({e["task"] for e in o[:4]}, {"t2", "t4"})
        self.assertEqual(o, xd.trial_order(["x", "y"], tasks, 7, 1, None, blocks))
        s = strata_spec("st-blk")
        s["taskgen"]["strata"][0]["block"] = 1
        self.assertTrue(any("every stratum has a block or none" in x for x in xd.problems(s)))
        s["taskgen"]["strata"][1]["block"] = 0
        self.assertTrue(any("block is a whole number" in x for x in xd.problems(s)))
        s["taskgen"]["strata"][1]["block"] = 2
        self.assertEqual(xd.problems(s), [])
        self.assertEqual(xd.blocks_of(s, [{"id": "a", "stratum": "s-a"}, {"id": "b", "stratum": "s-b"}]), {"a": 1, "b": 2})

    def test_order_by_task_keeps_the_cells_of_a_task_together(self):
        tasks = ["t1", "t2", "t3", "t4", "t5"]
        o = xd.trial_order(["x", "y", "z"], tasks, 9, 1, None, {"t1": 1, "t2": 1, "t3": 2, "t4": 2, "t5": 2}, by_task=True)
        self.assertEqual([e["index"] for e in o], list(range(15)))
        runs = [o[k]["task"] for k in range(0, 15, 3)]
        for k in range(0, 15, 3):
            self.assertEqual({e["task"] for e in o[k:k + 3]}, {o[k]["task"]})
            self.assertEqual(sorted(e["cell"] for e in o[k:k + 3]), ["x", "y", "z"])
        self.assertEqual(set(runs[:2]), {"t1", "t2"})
        self.assertGreater(len({tuple(e["cell"] for e in o[k:k + 3]) for k in range(0, 15, 3)}), 1)   # cell order varies
        s = strata_spec("ou")
        s["order_unit"] = "task"
        self.assertEqual(xd.problems(s), [])
        s["order_unit"] = "cell"
        self.assertTrue(any(x.startswith("order_unit") for x in xd.problems(s)))

    def test_planned_trials_and_spend_warning(self):
        s = strata_spec("st-w")
        self.assertEqual(xd.planned_trials(s), 4)
        s["cost_per_cell_usd"] = {"small-solo": 10.0, "large-solo": 1.0}
        s["stop"]["spend_usd"] = 22.0   # 2 tasks x 10 + 2 tasks x 1
        self.assertEqual(xd.design_warnings(s), [])
        s["stop"]["spend_usd"] = 21.9
        self.assertTrue(xd.design_warnings(s))

    def test_write_taskset_tags_strata_and_refuses_duplicate_ids(self):
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR")))
        try:
            tg = strata_spec("st-w")["taskgen"]
            tasks = xd.write_taskset(tg, d / "ts", "CC-BY-4.0", "ROW")
            self.assertEqual([t["stratum"] for t in tasks], ["s-a", "s-a", "s-b", "s-b"])
            self.assertEqual(len({t["id"] for t in tasks}), 4)
            a = taskgen.write_taskset(d / "ref", 9101, 2, SMALL, "CC-BY-4.0", "ROW")
            self.assertEqual([t["files_sha"] for t in tasks[:2]], [t["files_sha"] for t in a])   # same as one plain stratum
            tg["strata"][1]["seed"] = tg["strata"][0]["seed"]   # the task ids come from the seed
            with self.assertRaises(ValueError):
                xd.write_taskset(tg, d / "ts2", "CC-BY-4.0", "ROW")
        finally:
            shutil.rmtree(d)

    def test_worker_access_rules(self):
        s = strata_spec("wa")
        s["cells"][0]["worker_access"] = "app-only"
        self.assertTrue(any("needs a subagent cell" in x for x in xd.problems(s)))
        s["cells"][0]["worker_access"] = "none"
        self.assertTrue(any("worker_access is one of" in x for x in xd.problems(s)))
        s["cells"][0]["worker_access"] = "docs"
        self.assertEqual(xd.problems(s), [])


class StrataDesign(Base):
    def test_add_design_with_strata_and_restricted_cells(self):
        s = strata_spec("st-design")
        did, sha = self.ready(s)
        d = json.loads((Path(self.proj()["repo"]) / "designs" / did / "design.json").read_text())
        self.assertEqual(len(d["tasks"]), 4)
        by = {t["id"]: t["stratum"] for t in d["tasks"]}
        self.assertEqual(len(d["order"]), 4)
        for e in d["order"]:
            self.assertEqual(e["cell"], "small-solo" if by[e["task"]] == "s-a" else "large-solo")
        md = (Path(self.proj()["repo"]) / "designs" / did / "design.md").read_text()
        self.assertIn("strata s-a (seed 9101, n 2", md)
        self.assertIn("cells small-solo", md)
        ids = xp.schedule(self.con, self.PID, did)
        self.assertEqual(len(ids), 4)
        self.work(4)
        for rows in self.runs_of(ids):
            self.assertEqual(rows[-1]["outcome"], "passed", rows[-1]["reason"])
            rec = self.record(rows[-1]["id"])
            self.assertEqual(rec["stratum"], by[rec["task_id"]])
            self.assertEqual((rec["worker_access"], rec["guard"], rec["worker_activity"]), ("docs", None, None))
            row = xp.csv_row(rec)
            self.assertEqual((row["stratum"], row["worker_access"]), (rec["stratum"], "docs"))
            self.assertEqual(row["worker_docs_lines_in_work"], "")   # no subagents in these cells
        rec = dict(rec, worker_activity={"docs_lines_in_work": 3, "docs_reads": 0, "docs_lines_seen": 1})
        self.assertEqual(xp.csv_row(rec)["worker_docs_lines_in_work"], 3)


if __name__ == "__main__":
    unittest.main()
