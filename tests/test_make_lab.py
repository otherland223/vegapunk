"""A lab is made in one transaction: killed before each effect in turn, the command given again makes it whole."""
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


class MakeLab(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "charter.md").write_text("Build a small thing.\n")

    def lab(self, state, kill=0, **more):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_", "CLAUDE"))}
        env.update(HOME=str(self.tmp), FACTORY_PACK="software", FACTORY_STATE=str(self.tmp / state))
        a = {"title": "Lab T", "file": "charter.md", **more}
        return subprocess.run([sys.executable, "-W", "ignore", str(HERE / "kill_at.py"), str(kill), "lab", "labT", "--title", a["title"],
                               "--charter-file", str(self.tmp / a["file"])], env=env, capture_output=True, text=True, timeout=120)

    def held(self, state):
        con = sqlite3.connect(self.tmp / state / "ledger.sqlite")
        q = lambda sql: [tuple(r) for r in con.execute(sql)]
        out = {"rows": q("SELECT id, kind, lab, stage FROM projects"), "records": q("SELECT kind FROM records ORDER BY id"),
               "tasks": q("SELECT type FROM tasks ORDER BY id"), "decisions": q("SELECT verbatim FROM decisions"), "events": q("SELECT kind FROM events ORDER BY id")}
        con.close()
        return out

    def test_killed_at_each_effect(self):
        """@relation(SF-PRJ-002, scope=function)"""
        p = self.lab("whole")
        self.assertEqual(p.returncode, 0, p.stderr)
        n, whole = int(p.stdout.split()[-1]), self.held("whole")
        self.assertEqual((whole["rows"], whole["records"]), ([("labT", "lab", "labT", "lab")], [("charter",), ("hip_policy",)]))
        self.assertGreater(len(whole["tasks"]), 2)

        def one(i):
            s = f"s{i}"
            self.assertEqual(self.lab(s, i).returncode, -9, i)
            half = self.held(s) if (self.tmp / s / "ledger.sqlite").exists() else None
            again = self.lab(s)
            self.assertEqual(again.returncode, 0, (i, again.stderr))
            return half, self.held(s)
        with ThreadPoolExecutor(8) as ex:
            for i, (half, after) in enumerate(ex.map(one, range(1, n + 1)), 1):
                self.assertTrue(half is None or half["rows"] == half["records"] == half["tasks"] == half["decisions"] == [] or half == whole, (i, half))
                self.assertEqual(after, whole, i)

    def test_again_and_refused(self):
        """@relation(SF-PRJ-002, scope=function)"""
        self.assertEqual(self.lab("s").returncode, 0)
        whole = self.held("s")
        p = self.lab("s")
        self.assertEqual((p.returncode, "nothing changed" in p.stderr), (0, True), p.stderr)
        self.assertEqual(self.held("s"), whole)
        (self.tmp / "other.md").write_text("Something else.\n")
        for more in ({"file": "other.md"}, {"title": "Other"}):
            p = self.lab("s", **more)
            self.assertEqual((p.returncode, "was not made with this" in p.stderr), (1, True), p.stderr)
        self.assertEqual(self.held("s"), whole)

    def test_no_folder_that_the_ledger_does_not_know_is_removed(self):
        """@relation(SF-PRJ-002, scope=function)"""
        for name, git in (("notes", False), ("commit", True)):
            repo = self.tmp / name / "projects" / "labT"
            repo.mkdir(parents=True)
            (self.tmp / name / "TEST_STATE").write_text("")
            (repo / "README.md").write_text("my notes")
            if git:
                for a in (["init", "-q"], ["add", "-A"], ["-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x"]):
                    subprocess.run(["git", "-C", str(repo), *a], check=True)
                (repo / ".git/config").write_text("broken[")
            p = self.lab(name)
            self.assertEqual((p.returncode, "the ledger does not know it" in p.stderr), (1, True), p.stderr)
            self.assertEqual((repo / "README.md").read_text(), "my notes")

    def test_a_folder_with_work_stays(self):
        """@relation(SF-PRJ-002, scope=function)"""
        state = self.tmp / "s2"
        (state / "projects" / "labT").mkdir(parents=True)
        (state / "TEST_STATE").write_text("")
        (state / "projects" / "labT" / "work.txt").write_text("mine")
        p = self.lab("s2")
        self.assertEqual((p.returncode, "the ledger does not know it" in p.stderr), (1, True), p.stderr)
        self.assertEqual((state / "projects" / "labT" / "work.txt").read_text(), "mine")
        self.assertEqual(self.held("s2")["rows"], [])


if __name__ == "__main__":
    unittest.main()
