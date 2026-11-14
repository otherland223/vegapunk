"""D-048: the owner stops one project, and the exploratory cap per lab is 8.

Run: python3 -m unittest tests.test_project_stop  (from the repo root)
"""
import os, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-stop-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import db, owner_actions  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402


class ProjectStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def mk(self, pid, status="active"):
        cli.cmd_project(self.con, pid, pid, "labC", "5-analysis", "exploratory", "charter")
        self.con.execute("UPDATE projects SET status=? WHERE id=?", (status, pid))

    def task(self, pid, status):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created, status) VALUES(?,?,?,?,?,?,?)",
                         (pid, "critic", "5-analysis", "{}", "test", time.time(), status))
        return self.con.execute("SELECT last_insert_rowid()").fetchone()[0]

    def test_cap_is_eight(self):
        self.assertEqual(pack.MAX_ACTIVE_PER_LAB, 8)

    def test_stop_active_and_paused_cancels_open_tasks(self):
        for pid, st in (("s-act", "active"), ("s-pau", "paused")):
            self.mk(pid, st)
            q, h, d = self.task(pid, "queued"), self.task(pid, "hold"), self.task(pid, "done")
            r = owner_actions.project_status(self.con, pid, "stop", "not estimable", "owner:cli", "test")
            self.assertEqual(r["status"], owner_actions.APPLIED)
            self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id=?", (pid,)).fetchone()[0], "stopped")
            stat = dict(self.con.execute("SELECT id, status FROM tasks WHERE id IN (?,?,?)", (q, h, d)).fetchall())
            self.assertEqual((stat[q], stat[h], stat[d]), ("cancelled", "cancelled", "done"))
            self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE kind='project_stopped' AND project=?", (pid,)).fetchone())
            self.assertTrue(self.con.execute("SELECT 1 FROM decisions WHERE affects=? AND verbatim LIKE ?", (f"project {pid}", "%-> stopped%")).fetchone())

    def test_stop_refused_when_running_or_finished(self):
        self.mk("s-run")
        self.task("s-run", "running")
        r = owner_actions.project_status(self.con, "s-run", "stop", "x", "owner:cli", "test")
        self.assertEqual(r["status"], owner_actions.REFUSED)
        self.mk("s-done", "reported")
        r = owner_actions.project_status(self.con, "s-done", "stop", "x", "owner:cli", "test")
        self.assertEqual(r["status"], owner_actions.REFUSED)

    def test_pause_resume_unchanged(self):
        self.mk("s-pr")
        self.assertEqual(owner_actions.project_status(self.con, "s-pr", "pause", "x", "w", "t")["status"], owner_actions.APPLIED)
        self.assertEqual(owner_actions.project_status(self.con, "s-pr", "pause", "x", "w", "t")["status"], owner_actions.REFUSED)
        self.assertEqual(owner_actions.project_status(self.con, "s-pr", "resume", "x", "w", "t")["status"], owner_actions.APPLIED)


if __name__ == "__main__":
    unittest.main()
