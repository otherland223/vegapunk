"""A test process can never open a real ledger or start the real claude. No model call, no network."""
import os, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("FACTORY_STATE", tempfile.mkdtemp(prefix="guard-state-"))
REAL = Path.home() / ".local/share"


class StateGuard(unittest.TestCase):
    def run_code(self, args, state=None):
        env = {k: v for k, v in os.environ.items() if k not in ("FACTORY_STATE", "FACTORY_TEST_PROCESS")}
        if state:
            env["FACTORY_STATE"] = str(state)
        return subprocess.run([sys.executable, *args], cwd=REPO, env=env, capture_output=True, text=True, timeout=60)

    def orphan(self, args, cwd=REPO, env=None):
        """Run a program that has no test process among its ancestors, as the live factory runs. (exit code, stdout, stderr)"""
        d = Path(tempfile.mkdtemp(prefix="guard-"))
        env = {k: v for k, v in {**os.environ, **(env or {})}.items() if k not in ("FACTORY_STATE", "FACTORY_TEST_PROCESS")}
        code = '( while [ -d /proc/$$ ]; do sleep 0.02; done; "$@" > "$D/out" 2> "$D/err"; echo $? > "$D/rc.new"; mv "$D/rc.new" "$D/rc" ) > /dev/null 2>&1 &'
        subprocess.run(["sh", "-c", code, "sh", sys.executable, *args], cwd=cwd, env=dict(env, D=str(d)), timeout=60)
        end = time.time() + 60
        while not (d / "rc").exists() and time.time() < end:
            time.sleep(0.05)
        return int((d / "rc").read_text()), (d / "out").read_text().strip(), (d / "err").read_text()

    def probe(self, folder="tests"):
        d = Path(tempfile.mkdtemp(prefix="guard-")) / folder
        d.mkdir()
        (d / "test_probe.py").write_text(f"import sys, unittest\nsys.path.insert(0, {str(REPO)!r})\nfrom factory.core import db\n"
                                         "class T(unittest.TestCase):\n    def test_a(self): print('STATE', db.STATE)\n"
                                         "if __name__ == '__main__': unittest.main()\n")
        return d

    def test_test_runner_is_refused_without_a_state(self):
        d = self.probe()
        for args in (["-m", "unittest", "discover", "-s", str(d)], [str(d / "test_probe.py")]):
            r = self.run_code(args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn("must not use the real state", r.stderr)

    def test_both_real_folders_are_refused_when_named(self):
        d = self.probe()
        for s in (REAL / "factory", REAL / "factory-sw", REAL / "x" / ".." / "factory"):
            r = self.run_code(["-m", "unittest", "discover", "-s", str(d)], s)
            self.assertIn("must not use the real state", r.stderr, s)

    def test_a_temporary_state_works(self):
        t = tempfile.mkdtemp(prefix="guard-state-")
        r = self.run_code(["-m", "unittest", "discover", "-s", str(self.probe())], t)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"STATE {t}", r.stdout)

    def test_the_real_program_is_not_refused(self):
        r = self.orphan(["-c", "import unittest, unittest.mock; from factory.core import db; print(db.STATE)"])   # imports, opens nothing
        self.assertEqual(r[:2], (0, str(REAL / "factory")), r[2])
        r = self.orphan(["-m", "factory.cli", "--help"])
        self.assertEqual(r[0], 0, r[2])

    def test_a_child_with_an_empty_environment_is_refused_too(self):
        for env in ({}, {"PATH": "/usr/bin"}):
            r = subprocess.run([sys.executable, "-c", "from factory.core import db; print('OPEN', db.STATE)"], cwd=REPO, env=env, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("must not use the real state", r.stderr)

    def test_the_kinds_of_parents(self):
        child = "import subprocess, sys; print(subprocess.run([sys.executable, '-c', 'from factory.core import db'], env={}, capture_output=True).returncode)"
        d = Path(tempfile.mkdtemp(prefix="guard-")) / "tests"
        d.mkdir()
        (d / "x.py").write_text(child)
        (d.parent / "live.py").write_text(child)
        for args, refused in (([str(d / "x.py")], 1), (["-u", "-W", "ignore", "-X", "utf8", str(d / "x.py")], 1), ([str(d.parent / "live.py")], 0), (["-c", child], 0)):
            r = self.orphan(args)
            self.assertEqual(r[:2], (0, str(refused)), (args, r[2]))

    def test_a_named_real_ledger_is_not_opened_by_a_test(self):
        from factory.core import db
        for ro in (True, False):   # refused before the file is touched
            with mock.patch.object(db.sqlite3, "connect", side_effect=AssertionError("opened")), self.assertRaisesRegex(RuntimeError, "must not use the real state"):
                db.connect(REAL / "factory" / "ledger.sqlite", readonly=ro)

    def test_a_child_of_a_test_process_is_refused_too(self):
        """The child is an ordinary program; only its parent is a test."""
        d = Path(tempfile.mkdtemp(prefix="guard-")) / "tests"
        d.mkdir()
        child = [sys.executable, "-c", "from factory.core import db; print('OPEN', db.STATE)"]
        (d / "test_probe.py").write_text(f"import os, subprocess, sys, unittest\nsys.path.insert(0, {str(REPO)!r})\nfrom factory.core import db, runner\n"
                                         "from factory.packs.software import selfrun\nclass T(unittest.TestCase):\n    def test_a(self):\n"
                                         "        own = {k: v for k, v in os.environ.items() if k != 'FACTORY_STATE'}\n"
                                         "        tool = dict(selfrun.servers('x')[selfrun.SERVER]['env']); tool.pop('FACTORY_STATE')\n"
                                         "        for env in (own, runner.agent_env(), tool):\n"
                                         f"            r = subprocess.run({child!r}, cwd={str(REPO)!r}, env=env, capture_output=True, text=True)\n"
                                         "            print('CHILD', r.returncode, 'OPEN' in r.stdout, 'must not use' in r.stderr)\n")
        r = self.run_code(["-m", "unittest", "discover", "-s", str(d)], tempfile.mkdtemp(prefix="guard-state-"))
        self.assertEqual(r.stdout.split("\n")[:3], ["CHILD 1 False True"] * 3, r.stderr)

    def test_code_run_from_a_folder_below_tests_is_no_test(self):
        d = Path(tempfile.mkdtemp(prefix="guard-")) / "tests" / "sub"
        d.mkdir(parents=True)
        r = self.orphan(["-c", "from factory.core import db; print(db.STATE)"], cwd=d, env={"PYTHONPATH": str(REPO)})   # imports, opens nothing
        self.assertEqual(r[:2], (0, str(REAL / "factory")), r[2])

    def test_every_test_module_can_be_imported_first(self):
        """The incident: one module without its own state, imported first, decided the state of all others."""
        mods = sorted(f.stem for f in (REPO / "tests").glob("test_*.py"))
        with ThreadPoolExecutor(6) as ex:
            runs = list(ex.map(lambda m: self.run_code(["-W", "ignore", "-m", "unittest", f"tests.{m}", "-k", "no_test_has_this_name"]), mods))
        for m, r in zip(mods, runs):
            with self.subTest(m):
                self.assertNotIn("must not use the real state", r.stderr)
                self.assertIn("Ran 0 tests", r.stderr)

    # ---------------- only marked folders, only a fake claude ----------------

    def home(self):
        """A throwaway home with a factory in use: a ledger and a kept `claude` that only writes down that it was called."""
        h = Path(tempfile.mkdtemp(prefix="guard-home-"))
        st = h / ".local/share/factory"
        kept = st / "claude" / "2.1.319" / "claude"
        kept.parent.mkdir(parents=True)
        kept.write_text(f"#!/bin/sh\necho \"$*\" >> {h}/CALLED\necho '2.1.319 (Claude Code)'\n")
        kept.chmod(0o755)
        (h / "bin").mkdir()
        (h / "bin/claude").symlink_to(kept)
        (st / "ledger.sqlite").write_bytes(b"")
        return h, st

    def in_home(self, h, args, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        return subprocess.run([sys.executable, "-W", "ignore", *args], cwd=REPO, capture_output=True, text=True, timeout=120,
                              env={**base, "HOME": str(h), "PATH": f"{h}/bin:{os.environ['PATH']}", **env})

    def untouched(self, h, st):
        self.assertFalse((h / "CALLED").exists(), "the kept claude was called")
        self.assertEqual(sorted(p.name for p in st.iterdir()), ["claude", "ledger.sqlite"])
        self.assertEqual((st / "ledger.sqlite").stat().st_size, 0)

    def test_the_incident(self):
        """@relation(SF-CORE-011, scope=function)
        A module without its own state imports the factory, then the tests of test_phase0 run in the same process."""
        h, st = self.home()
        d = h / "tests"
        d.mkdir()
        (d / "test_a_first.py").write_text(f"import sys\nsys.path.insert(0, {str(REPO)!r})\nfrom factory.core import db\n")
        (d / "test_b_phase0.py").write_text("from tests.test_phase0 import *\n")
        copy = d / "test_a_first.py"
        for args in (["-m", "unittest", "discover", "-s", str(d)], [str(copy)]):
            r = self.in_home(h, args)
            self.assertNotEqual(r.returncode, 0, args)
            self.assertIn("must not use the real state", r.stderr)
            self.untouched(h, st)

    def test_the_three_ways_to_run_leave_the_home_alone(self):
        """@relation(SF-CORE-011, scope=function)"""
        for args in (["-m", "unittest", "tests.test_frozenbin", "tests.test_phase0", "-k", "FrozenBin", "-k", "forge"],
                     ["tests/test_frozenbin.py"], ["tests/parts.py", "--module", "test_frozenbin"]):
            h, st = self.home()
            r = self.in_home(h, args)
            self.assertEqual(r.returncode, 0, (args, r.stdout[-800:], r.stderr[-800:]))
            self.untouched(h, st)

    def test_a_folder_in_use_without_the_mark_is_refused(self):
        """@relation(SF-CORE-011, scope=function)"""
        from factory.core import backup, db
        d = Path(tempfile.mkdtemp(prefix="guard-", dir=self.unmarked()))
        (d / "ledger.sqlite").write_bytes(b"")
        for act in (lambda: db.connect(d / "ledger.sqlite"), lambda: db.connect(d / "ledger.sqlite", readonly=True), lambda: backup.restore(d, d)):
            with self.assertRaisesRegex(RuntimeError, "has no TEST_STATE file"):
                act()
        self.assertEqual([p.name for p in d.iterdir()], ["ledger.sqlite"])
        r = self.run_code(["-m", "unittest", "discover", "-s", str(self.probe())], d)
        self.assertIn("has no TEST_STATE file", r.stderr)
        (d / db.TEST_STATE).touch()
        db.connect(d / "ledger.sqlite").close()
        new = d.parent / (d.name + "-new")   # a new folder gets the mark
        db.connect(new / "ledger.sqlite").close()
        self.assertTrue((new / db.TEST_STATE).is_file())

    def unmarked(self):
        """The folder for temporary files, unless the whole of it is a marked state."""
        t = Path(tempfile.gettempdir()).resolve()
        self.assertFalse(any((p / "TEST_STATE").exists() for p in (t, *t.parents)), "the temporary folder is inside a test state")
        return t

    def test_only_a_fake_claude_starts(self):
        """@relation(SF-CORE-011, scope=function)"""
        from factory.core import db
        h, _ = self.home()
        kept = h / ".local/share/factory/claude/2.1.319/claude"
        versions = h / ".local/share/claude/versions"   # where the installer puts it: the file is named after the version
        versions.mkdir(parents=True)
        (versions / "2.1.319").write_bytes(kept.read_bytes())
        (versions / "2.1.319").chmod(0o755)
        path = dict(os.environ, PATH=f"{h}/bin:/usr/bin:/bin")
        for cmd, env in (([str(kept), "-p"], None), (["claude", "-p"], path), ([str(h / "bin/claude")], None), ([str(versions / "2.1.319")], None)):
            with self.subTest(cmd), self.assertRaisesRegex(RuntimeError, "must not start the real claude .*FACTORY_LIVE_TEST=1"):
                subprocess.run(cmd, env=env, capture_output=True)
        with self.assertRaisesRegex(RuntimeError, "must not start the real claude"):
            db.refuse_real_claude(str(versions / "2.1.319"))
        self.assertFalse((h / "CALLED").exists())
        for fake in ("fake_claude", "fake_claude_discovery", "fake_claude_sw", "fake_trial"):
            self.assertIn("Claude Code", subprocess.run([str(REPO / "tests" / fake / "claude"), "--version"], capture_output=True, text=True).stdout)

    def test_a_live_test_needs_the_setting(self):
        """@relation(SF-CORE-011, scope=function)
        The setting opens the real claude, never a real state folder."""
        h, st = self.home()
        with mock.patch.dict(os.environ, {"FACTORY_LIVE_TEST": "1"}):
            subprocess.run([str(st / "claude/2.1.319/claude"), "live"], capture_output=True, check=True)
        self.assertEqual((h / "CALLED").read_text(), "live\n")
        (h / "CALLED").unlink()
        r = self.in_home(h, ["tests/isolation_live.py"], FACTORY_LIVE_TEST="1")
        self.assertIn("must not use the real state", r.stderr)
        self.untouched(h, st)

    def test_the_real_program_starts_the_real_claude(self):
        h, st = self.home()
        r = self.orphan(["-c", "import subprocess; from factory.core import db; db.connect().close(); subprocess.run(['claude', 'real'], check=True)"],
                        env={"HOME": str(h), "PATH": f"{h}/bin:/usr/bin:/bin"})
        self.assertEqual(r[0], 0, r[2])
        self.assertEqual((h / "CALLED").read_text(), "real\n")
        self.assertFalse((st / "TEST_STATE").exists())


if __name__ == "__main__":
    unittest.main()
