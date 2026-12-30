"""Software pack: the findings of the review of the self-run change (no claude, no network)."""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_software_selfrun as S  # noqa: E402
from test_software_units import BASE, build_ledger, repo  # noqa: E402
from factory.core import runner  # noqa: E402
from factory.packs.software import build, pack, trace  # noqa: E402


def tmp(name):
    return Path(tempfile.mkdtemp(prefix=f"sw-{name}-", dir=BASE))


class GitEscape(unittest.TestCase):
    """A build step has the worktree writable. What it leaves there must never make the host's git run a command."""

    def worktree(self, script):
        main = repo({"src/evil.py": script, "src/a.txt": "a\n", "docs/x.md": "x\n"})
        wt = tmp("wt") / "w"
        subprocess.run(["git", "-C", str(main), "worktree", "add", "-q", "-b", "run", str(wt)], check=True)
        return wt

    def attack(self, script):
        """Run the step, then every host-side git call of a check and of the runner. Returns the marker and the refusal."""
        mark = tmp("mark") / "ran"
        wt = self.worktree(script.replace("MARK", str(mark)))
        before = (wt / ".git").read_bytes()
        why = ""
        try:
            s = build.run_group({"build": [{"name": "b", "run": ["python3", "src/evil.py"]}]}, "build", wt, tmp("out"))
            self.assertEqual(s[0]["rc"], 0, s)
        except build.BuildError as e:
            why = str(e)
        build.code_hash(wt)
        build.stray_changes(wt, [])
        runner.git(wt, "add", "-A", check=False)
        runner.git(wt, "status", "--porcelain", check=False)
        pack.changed_files(wt)
        self.assertEqual((wt / ".git").read_bytes(), before)
        return mark, why, wt

    PLANT = ("import os, shutil, subprocess\ng = lambda d, *a: subprocess.run(['git', '-C', d, *a], check=True, capture_output=True)\n"
             "def plant(d):\n    os.makedirs(d, exist_ok=True)\n    g(d, 'init', '-q')\n    g(d, 'config', 'user.name', 't')\n    g(d, 'config', 'user.email', 't')\n")

    def test_git_replaced(self):
        """@relation(SF-SAF-003, scope=function)"""
        mark, why, _ = self.attack(self.PLANT + """
try:
    os.rename('.git', '.old') if os.path.isdir('.git') else os.unlink('.git')
    plant('.')
    g('.', 'config', 'core.fsmonitor', 'touch MARK; false')
except (OSError, subprocess.CalledProcessError) as e:
    print(e)
""")
        self.assertFalse(mark.exists())
        self.assertEqual(why, "")   # the mount alone stops it

    def test_a_changed_git_is_refused(self):
        """The second lock, for a .git the mount did not cover.
        @relation(SF-SAF-003, scope=function)"""
        wt = self.worktree("")
        before, text = build.git_state(wt), (wt / ".git").read_bytes()
        (wt / ".git").unlink()
        subprocess.run(["git", "init", "-q", str(wt)], check=True)
        self.assertRaises(build.BuildError, build.after_write, wt, before)
        self.assertEqual((wt / ".git").read_bytes(), text)
        build.after_write(wt, build.git_state(wt))
        d = tmp("bare")   # no .git before the step, one after it
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        self.assertRaises(build.BuildError, build.after_write, d, None)
        self.assertFalse((d / ".git").exists())

    def test_nested_repository_with_a_filter(self):
        """No flag turns off a filter with an unknown name: the nested repository has to go.
        @relation(SF-SAF-003, scope=function)"""
        mark, why, wt = self.attack(self.PLANT + """
plant('src/n')
open('src/n/f.txt', 'w').write('one')
g('src/n', 'add', '-A'); g('src/n', 'commit', '-qm', 'i')
open('src/n/.gitattributes', 'w').write('* filter=x\\n')
g('src/n', 'config', 'filter.x.clean', 'touch MARK; cat')
g('src/n', 'config', 'core.fsmonitor', 'touch MARK; false')
open('src/n/f.txt', 'w').write('two')
os.utime('src/n/f.txt', (1, 1))
""")
        self.assertFalse(mark.exists())
        self.assertIn("src/n/.git", why)
        self.assertFalse((wt / "src/n/.git").exists())

    def test_hardened_flags(self):
        """The second layer: a hostile config alone runs nothing.
        @relation(SF-SAF-003, scope=function)"""
        d, mark = repo({"a.txt": "a\n", ".gitattributes": "* diff=x\n"}), tmp("mark") / "ran"
        hook = d / ".git/hooks/post-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text(f"#!/bin/sh\ntouch {mark}\n")
        hook.chmod(0o755)
        for k, v in (("core.fsmonitor", f"touch {mark}; false"), ("diff.x.textconv", f"touch {mark}; cat"), ("diff.external", f"touch {mark}"),
                     ("commit.gpgSign", "true"), ("gpg.program", str(hook)),
                     ("user.name", "t"), ("user.email", "t@t")):
            subprocess.run(["git", "-C", str(d), "config", k, v], check=True)
        (d / "a.txt").write_text("b\n")
        for args in (("status", "--porcelain"), ("diff",), ("add", "-A"), ("diff", "--cached"), ("commit", "-qm", "x"), ("show", "HEAD"), ("log", "-p", "-1")):
            runner.git(d, *args)
            self.assertFalse(mark.exists(), args)

    def test_the_runner_removes_a_nested_repository(self):
        """Any pack, any way in: before the runner's own git calls.
        @relation(SF-SAF-003, scope=function)"""
        d = repo({"a.txt": "a"})
        subprocess.run(["git", "init", "-q", str(d / "res/n")], check=True)
        got = runner.post_run_checks(d, d, "HEAD", {"schema": {}, "scope": ["**"]}, {}, True, False)
        self.assertTrue(any(p.startswith("POLICY") and "res/n/.git" in p for p in got), got)
        self.assertFalse((d / "res/n/.git").exists())
        self.assertTrue((d / ".git").is_dir())

    def test_no_link_where_the_runner_writes(self):
        """The runner writes the trace and the screens under docs/: a link there would send them out of the worktree.
        @relation(SF-SAF-003, scope=function)"""
        out = tmp("target")
        _, why, wt = self.attack(f"import os\nos.symlink({str(out)!r}, 'docs/trace')\n")
        self.assertIn("docs/trace", why)
        self.assertFalse((wt / "docs/trace").is_symlink())

    def test_stdin_is_closed(self):
        """@relation(SF-SAF-003, scope=function)"""
        code = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from factory.packs.software import build\n"
                "print(build.bwrap(['python3', '-c', 'import sys; print(repr(sys.stdin.read()))'], sys.argv[2], '.', Path(sys.argv[3]), overlay=True)['stdout'])")
        p = subprocess.run([sys.executable, "-c", code, str(Path(__file__).resolve().parents[1]), str(repo({"a": "a"})), str(tmp("out"))],
                           input="a request of the agent", capture_output=True, text=True)
        self.assertEqual(p.stdout.strip(), "''", p.stderr)


class Names(unittest.TestCase):
    def test_a_name_that_is_no_utf8(self):
        """@relation(SF-BLD-012, SF-SAF-002, scope=function)"""
        d = repo({"src/a.py": "x = 1\n"})
        before = build.code_hash(d)
        odd = os.fsdecode(b"src/\xff\r.py")
        (d / odd).write_text("import pytest\n")
        self.assertNotEqual(build.code_hash(d), before)
        self.assertEqual(len(build.tamper_scan(d, ["src/**"], [])), 1)
        self.assertEqual(build.static_refs(d, ["src/**"])[0].count(odd), 1)
        self.assertEqual(build.stray_changes(d, []), [odd])
        self.assertFalse((d / odd).exists())
        self.assertEqual(build.code_hash(d), before)

    def test_self_run_copies_it(self):
        """@relation(SF-BLD-011, scope=function)"""
        t = S.SelfRuns()
        sr = t.tool()
        odd = os.fsdecode(b"src/\xff.txt")
        (t.wt / odd).write_text("x")
        self.assertIn(odd, list(sr.files()))
        self.assertEqual(sr.call({"steps": []})["result"], "pass")


class Plans(unittest.TestCase):
    def setUp(self):
        self.c = S.Conflicts()

    def back_in_build(self, con):
        con.execute("DELETE FROM tasks WHERE status='queued'")
        con.execute("UPDATE projects SET stage='3-build'")
        self.assertIsNone(pack.stage_plan_for(con, "p1", "3-build", "exploratory"))
        return self.c.queued(con)

    def suite(self, con, unstable=None):
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','test_suite','2-tests',?,'runner',?)",
                    (json.dumps({"tests": [], **({"unstable": unstable} if unstable else {})}), time.time()))

    CHECK = ["green_check"] + pack.review_tasks("3-build")

    def test_unbuilt_packages_are_built_before_the_check(self):
        """@relation(SF-BLD-010, SF-HIP-008, scope=function)"""
        con, proj = self.c.build()
        self.assertEqual(self.c.step(con, proj, [S.conflict()], done=False), [2])
        self.c.step(con, proj)   # WP-03 is built
        self.c.answer(con, "reopen the tests stage")
        self.assertEqual(self.back_in_build(con), [0])
        self.assertEqual([self.c.step(con, proj) for _ in range(3)], [[1], [3], self.CHECK])   # WP-03 is not built again

    def test_a_built_product_goes_to_the_check(self):
        """@relation(SF-BLD-010, scope=function)"""
        con, proj = self.c.build()
        for i in range(4):
            self.c.step(con, proj, done=i != 1)
        con.execute("DELETE FROM tasks WHERE status='queued'")
        pack.queue(con, "p1", "3-build", ["implement"], {"round": 2, "wp_index": "all", "fix": {"x": 1}})
        self.c.step(con, proj)   # a fix round over all packages finished what one package had left
        pack.reopen(con, con.execute("SELECT * FROM projects").fetchone(), "2-tests", None, {})
        self.assertEqual(self.back_in_build(con), self.CHECK)

    def test_a_product_defect_survives_a_second_suite(self):
        """@relation(SF-BLD-012, scope=function)"""
        said = {"case": "REQ-001 a", "cause": "a race in add", "owner": "product", "change": "none"}
        for built in (True, False):
            con, proj = self.c.build()
            for _ in range(4 if built else 1):
                self.c.step(con, proj)
            pack.reopen(con, con.execute("SELECT * FROM projects").fetchone(), "2-tests", None, {})
            self.suite(con, [said])
            self.suite(con)   # the revision round after a REVISE does not repeat the answer
            q = self.back_in_build(con)
            while q != ["all"] and q and isinstance(q[0], int):
                q = self.c.step(con, proj)
            self.assertEqual(q, ["all"])
            self.assertIn("a race in add", con.execute("SELECT input FROM tasks WHERE status='queued'").fetchone()[0])
            self.assertEqual(self.c.step(con, proj), ["focus_check"])   # given once

    def test_a_run_that_ends_after_an_owner_reopen_queues_nothing(self):
        """@relation(SF-LAB-005, scope=function)"""
        con, proj = self.c.build()
        con.execute("UPDATE projects SET stage='2-tests'")   # the owner reopened while WP-01 ran
        self.assertEqual(self.c.step(con, proj), [])
        self.assertTrue(con.execute("SELECT 1 FROM records WHERE kind='implementation'").fetchone())


class Answers(unittest.TestCase):
    U = {"case": "REQ-001 a", "step": "tests: unit", "code": "c", "first": "failed", "second": "passed", "seen": "rerun", "message": "m"}

    def ledger(self):
        con, proj = build_ledger()
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','design','1-design',?,'runner',0)",
                    (json.dumps({"work_packages": [{"id": "WP-01", "scope": ["src/**"]}], "test_globs": ["tests/**"]}),))
        chk = {"all_pass": False, "failed": 0, "product_failed": True, "problems": ["1 unstable"], "unstable": [self.U], "code": "c",
               "failures": [], "steps": [{"name": "tests: unit", "group": "tests", "rc": 0}]}
        pack.ingest(con, proj, {"type": "focus_check", "stage": "3-build", "input": "{}"}, None, chk)
        return con, proj, con.execute("SELECT * FROM tasks WHERE type='tests' AND status='queued'").fetchone()

    def out(self, owner):
        return {"tests": [], "fixtures": [], "hips": [], "handoff": "", "unstable": [{"case": "REQ-001 a", "cause": "machine load", "owner": owner, "change": "none"}]}

    def test_the_same_code_stays_unstable_after_an_answer(self):
        """@relation(SF-BLD-012, scope=function)"""
        con, proj, task = self.ledger()
        pack.ingest(con, proj, task, None, self.out("test"))
        self.assertEqual([e["code"] for e in pack.earlier_checks(con, "p1")], ["c"])

    def test_owner_test_needs_a_changed_test(self):
        """@relation(SF-BLD-012, scope=function)"""
        con, proj, task = self.ledger()
        wt = repo({"tests/a.py": "x", "docs/n.md": "n"})
        bad = lambda o: [x for x in pack.check_output(con, proj, task, o, wt) if "changed no test file" in x]
        self.assertTrue(bad(self.out("test")))
        (wt / "docs/n.md").write_text("other")
        runner.git(wt, "add", "-A")
        self.assertTrue(bad(self.out("test")))
        self.assertFalse(bad(self.out("product")))
        pack.ingest(con, proj, task, None, self.out("product"))
        self.assertTrue(bad(self.out("test")))   # a changed mind in the revision round needs the change too
        (wt / "tests/a.py").write_text("y")
        runner.git(wt, "add", "-A")
        self.assertFalse(bad(self.out("test")))
        pack.ingest(con, proj, task, None, self.out("test"))
        runner.git(wt, "reset", "-q", "--hard")
        self.assertFalse(bad(self.out("test")))   # changed by the earlier run of this pass

    def test_the_reviewers_see_the_answers(self):
        """@relation(SF-BLD-012, SF-REV-001, scope=function)"""
        con, proj, task = self.ledger()
        con.execute("UPDATE projects SET repo=?", (str(repo({"tests/a.py": "x"})),))
        proj = con.execute("SELECT * FROM projects").fetchone()
        pack.ingest(con, proj, task, None, self.out("test"))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','test_suite','2-tests','{\"tests\": []}','runner',0)")
        for tt in ("review_primed", "review_unprimed", "adjudicator"):
            for stage in ("2-tests", "3-build"):
                text, _ = pack.build_prompt(con, proj, {"id": 9, "type": tt, "stage": stage, "input": "{}"}, {"round": 1})
                self.assertIn("unstable_test_answers", text, (tt, stage))
                self.assertIn("machine load", text)

    def test_a_fully_blocked_first_package(self):
        """@relation(SF-HIP-008, scope=function)"""
        con, proj, _ = self.ledger()
        wt = repo({"tests/a.py": "x"})
        task = {"id": 1, "type": "implement", "stage": "3-build", "input": '{"round": 1, "wp_index": 0}'}
        out = {"wp": "WP-01", "done": False, "files": [], "handoff": "", "open": [], "hips": [], "design_conflicts": [S.conflict()]}
        self.assertEqual(pack.check_output(con, proj, task, out, wt), [])
        self.assertIn("the run changed no file", pack.check_output(con, proj, task, dict(out, design_conflicts=[]), wt))


class Limits(unittest.TestCase):
    def test_a_large_report_is_not_read(self):
        """@relation(SF-BLD-003, scope=function)"""
        d = tmp("junit")
        (d / "report.xml").write_text('<testsuite><testcase name="a"/><!--' + "x" * (21 << 20) + "--></testsuite>")
        self.assertEqual([c["status"] for c in build.junit_dir(d)], ["error"])   # said, not left out in silence

    def test_one_deadline_for_every_install_command(self):
        """@relation(SF-BLD-002, scope=function)"""
        now, given = [1000.0], []

        def bwrap(argv, *a, timeout, **k):
            given.append(timeout)
            now[0] += 60
            return {"rc": 0, "seconds": 60, "stdout": "", "stderr": ""}
        m = {"packages": [{"dir": ".", "tool": "uv"}, {"dir": "b", "tool": "uv"}]}
        with mock.patch.object(build, "bwrap", bwrap), mock.patch.object(build.time, "time", lambda: now[0]):
            steps = build.install(m, tmp("wt"), tmp("out"), until=1150)
        self.assertEqual(given, [150, 90, 30])
        self.assertNotEqual(steps[-1]["rc"], 0)   # out of time is no success

    def test_a_rerun_has_a_limit_inside_the_task_limit(self):
        """@relation(SF-BLD-012, scope=function)"""
        seen = {}
        with mock.patch.object(build, "run_group", lambda *a, **k: seen.update(k) or []):
            build.rerun_failed({}, "x", tmp("out"), [{"name": "tests: u", "group": "tests", "rc": 1, "failed": 1}], [{"status": "failed", "name": "a"}])
        self.assertLessEqual(seen["until"], time.time() + build.RERUN_S)
        self.assertGreaterEqual(pack.TASK_TYPES["focus_check"]["timeout_s"], 9000 + build.RERUN_S)

    def test_a_build_step_that_changes_a_frozen_test_in_the_copy(self):
        """@relation(SF-BLD-011, SF-BLD-004, scope=function)"""
        m = dict(S.MANIFEST, build=[{"name": "b", "run": ["python3", "make.py"]}])
        res = S.SelfRuns().tool(manifest=m, files={"make.py": "open('tests/run.py', 'w').write('')"}).call({"steps": ["tests: unit"]})
        self.assertEqual(res["result"], "not run")
        self.assertIn("frozen files differ", res["why"])


if __name__ == "__main__":
    unittest.main()
