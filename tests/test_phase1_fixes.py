"""Tests for the Phase 1 adjudication fixes (studies docs/review/factory-phase1/ADJUDICATION.md).

Run: python3 -m unittest tests.test_phase1_fixes  (from the repo root)
"""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p1f-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import db, gates, lifecycle, meta, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests import owner_testkit  # noqa: E402  (Phase 6: marks the fresh test ledger, signs with a throwaway key)


class Fixes1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_CARD_MODE", "FAKE_ROLES", "FAKE_LOOSENS", "FAKE_CARD_ID"):
            os.environ.pop(k, None)

    def lab(self, lid):
        cli.cmd_project(self.con, lid, lid, lid.split("-")[0], "0-question", "exploratory", "lab charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id=?", (lid,))

    def run_one(self, pid, ttype, scenario, inp="{}"):
        os.environ["FAKE_SCENARIO"] = scenario
        st = self.con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, st, inp, time.time()))
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def ready_lab(self, lid):
        """A lab whose newest shortlist approves T01 under the spawn meaning."""
        self.lab(lid)
        for ttype, sc in (("synthesize", "synth_ok"), ("critic", "critic_ok"), ("lab_head", "head_approve")):
            r = self.run_one(lid, ttype, sc)
            self.assertEqual(r["outcome"], "passed", r["reason"])

    def spawned(self, lid):
        self.ready_lab(lid)
        lifecycle.tick(self.con, pack)
        pid = f"{lid.split('-')[0]}-t01"
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (pid,))
        return pid

    # row 1
    def test_old_shortlist_spawns_nothing(self):
        self.lab("labO-test")
        r = self.run_one("labO-test", "synthesize", "synth_ok")
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         ("labO-test", "shortlist", "0-question", json.dumps({"shortlist": [], "exploratory_approved": ["T01"]}),
                          r["id"], "runner", time.time()))
        lifecycle.tick(self.con, pack)
        self.assertIsNone(self.proj("labO-t01"))
        self.run_one("labO-test", "lab_head", "head_approve")
        lifecycle.tick(self.con, pack)
        self.assertIsNotNone(self.proj("labO-t01"))

    # row 2
    def test_drop_only_after_reject(self):
        pid = self.spawned("labX-test")
        for inp in ("{}", json.dumps({"after": "REVISE"})):
            r = self.run_one(pid, "lab_head", "head_drop", inp)
            self.assertEqual(r["failure_class"], "policy", r["reason"])
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status IN ('quarantine','hold')", (pid,))
        self.assertEqual(self.proj(pid)["status"], "active")
        r = self.run_one(pid, "lab_head", "head_drop", json.dumps({"after": "REJECT"}))
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(self.proj(pid)["status"], "dropped")
        acts = [json.loads(r["body"]).get("action") for r in self.con.execute("SELECT body FROM records WHERE project=? AND kind='interaction_point'", (pid,))]
        self.assertIn("dropped", acts)

    # rows 3 and 4
    def test_cap_counts_paused_and_defers_once(self):
        old_cap = pack.MAX_ACTIVE_PER_LAB   # the cap rule is tested at 2, the live value is the owner's (D-048)
        pack.MAX_ACTIVE_PER_LAB = 2
        self.addCleanup(setattr, pack, "MAX_ACTIVE_PER_LAB", old_cap)
        self.lab("labQ-test")
        r = self.run_one("labQ-test", "synthesize", "synth_ok")
        now = time.time()
        for cid in ("T02", "T03"):
            self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                             ("labQ-test", "card", "0-question", json.dumps({"id": cid, "question": "q", "mode": "exploratory"}), r["id"], "runner", now))
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         ("labQ-test", "shortlist", "0-question", json.dumps({"shortlist": [], "exploratory_approved": ["T01", "T02", "T03"],
                                                                              "approval": "spawn"}), r["id"], "runner", now))
        lifecycle.tick(self.con, pack)
        self.con.execute("UPDATE projects SET status='paused' WHERE id='labQ-t01'")
        for _ in range(3):
            lifecycle.tick(self.con, pack)
        self.assertIsNone(self.proj("labQ-t03"))
        n = self.con.execute("SELECT COUNT(*) FROM events WHERE project='labQ-test' AND kind='spawn_deferred_cap'").fetchone()[0]
        self.assertEqual(n, 1)
        ev = json.loads(self.con.execute("SELECT body FROM events WHERE project='labQ-t01' AND kind='spawned'").fetchone()["body"])
        self.assertIn("shortlist_record", ev); self.assertIn("card_file_missing", ev)   # row 13
        self.assertFalse(ev["card_file_missing"])

    # row 5
    def test_owner_advance_queues_stage_plan(self):
        self.lab("labV-test")
        os.environ["FAKE_CARD_MODE"] = "confirmatory"
        self.run_one("labV-test", "synthesize", "synth_ok")
        lab = self.proj("labV-test")
        self.con.execute("BEGIN IMMEDIATE")
        lifecycle.spawn(self.con, pack, lab, "T01", "confirmatory", "test", writer="test")
        self.con.execute("COMMIT")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='labV-t01'")
        self.run_one("labV-t01", "critic", "critic_ok")
        # Phase 6: a confirmatory owner gate counts only a signed statement (test key)
        owner_testkit.sign(self.con, pack, "labV-t01", "0-question", "T01", "approve", "test")
        g = gates.advance(self.con, pack, "labV-t01")
        self.assertTrue(g["ok"], g)
        types = [t["type"] for t in self.con.execute("SELECT type FROM tasks WHERE project='labV-t01' AND status='queued' ORDER BY id")]
        self.assertEqual(types, ["novelty", "critic"])

    # row 6 and 17
    def test_idle_project_raises_one_point(self):
        pid = self.spawned("labI-test")
        self.run_one(pid, "critic", "critic_revise")
        os.environ["FAKE_SCENARIO"] = "head_ready"          # waiting_for_owner, and marks a candidate ready inside a project
        runner.work(self.con, pack, 1, pid)
        self.assertIsNone(pack.candidate_point(self.con, pid, "T01"))   # no pick point inside a project
        for _ in range(3):
            lifecycle.tick(self.con, pack)
        acts = [json.loads(r["body"]).get("action", "") for r in self.con.execute(
            "SELECT * FROM records WHERE project=? AND kind='interaction_point'", (pid,))]
        # the lab head waits for the owner: one wait point holds the project, so no idle point appears (review factory-phase4-fixes)
        self.assertEqual([a for a in acts if a.startswith(("idle:", "lab_head_wait"))], ["lab_head_wait"])
        pt = [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point'", (pid,))
              if json.loads(r["body"]).get("action") == "lab_head_wait"][0]
        cli.main(["answer", str(pt["id"]), "continue with the planned tasks", "--writer", "test", "--source", "test"])
        self.assertTrue(self.con.execute("SELECT 1 FROM tasks WHERE project=? AND type='lab_head' AND status='queued'", (pid,)).fetchone())

    # row 7
    def test_leftover_meta_repo_is_reused(self):
        meta.ensure_project(self.con)
        other = db.connect(TMP / "other-ledger.sqlite")   # a ledger without the meta row, the repo already exists
        meta.ensure_project(other)
        self.assertTrue(other.execute("SELECT 1 FROM projects WHERE id='meta'").fetchone())
        other.close()

    # row 8
    def test_held_meta_audit_does_not_block(self):
        meta.ensure_project(self.con)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='meta' AND status IN ('queued','ready')")
        now = time.time()
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('meta','meta_audit','audit','{}','hold',?)", (now,))
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('meta','meta_audit','audit','{}',?)", (now,))
        second = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        t = runner.lease_next(self.con, "meta")
        self.assertEqual(t["id"], second)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='meta' AND status IN ('running','hold')")

    # row 9
    def test_infra_hold_queues_no_audit(self):
        self.lab("labF-test")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('labF-test','critic','0-question','{}',?)", (time.time(),))
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        for _ in range(6):
            runner.settle_failure(self.con, self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), "infra", "crash")
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "hold")
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE project='meta' AND input LIKE '%labF-test%'").fetchone())

    # row 10
    def test_audit_finding_triggers_meta_audit(self):
        self.lab("labA2-test")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labA2-test','verdict','0-question','{}','runner',?)", (time.time(),))
        cli.main(["audit"])
        self.assertTrue(self.con.execute("SELECT 1 FROM tasks WHERE project='meta' AND input LIKE '%audit_finding%'").fetchone())

    # row 11
    def test_broken_lab_does_not_stop_others(self):
        pid = self.spawned("labG-test")
        self.run_one(pid, "critic", "critic_ok")          # the gate at stage 0 is open, nothing is queued
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))
        orig = pack.spawn_candidates
        pack.spawn_candidates = lambda con, lab: (_ for _ in ()).throw(RuntimeError("broken lab"))
        try:
            lifecycle.tick(self.con, pack)
        finally:
            pack.spawn_candidates = orig
        self.assertEqual(self.proj(pid)["stage"], "1-novelty")
        self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE kind='tick_error' AND body LIKE '%broken lab%'").fetchone())
        runner.STOP.write_text("stop\n")                 # under STOP the tick does nothing
        try:
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))
            lifecycle.tick(self.con, pack)
            self.assertEqual(self.proj(pid)["stage"], "1-novelty")
        finally:
            runner.STOP.unlink()

    # row 12
    def test_second_spawn_refused_repo_unchanged(self):
        pid = self.spawned("labJ-test")
        repo = Path(self.proj(pid)["repo"])
        head = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        with self.assertRaises(SystemExit):
            cli.main(["spawn", "labJ-test", "T01", "--writer", "test", "--reason", "again"])
        self.assertEqual(runner.git(repo, "rev-parse", "HEAD").stdout.strip(), head)

    # rows 15 and 16
    def test_card_ids_in_projects(self):
        pid = self.spawned("labY-test")
        os.environ["FAKE_CARD_ID"] = "T02"
        r = self.run_one(pid, "synthesize", "synth_ok")
        self.assertIn("adds no new card", r["reason"])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status IN ('queued','hold')", (pid,))
        self.lab("labW-test")
        os.environ["FAKE_CARD_ID"] = "t01"
        r = self.run_one("labW-test", "synthesize", "synth_ok")
        self.assertIn("must look like A01", r["reason"])

    # row 18
    def test_lab_head_after_verdict_is_labelled_critic(self):
        pid = self.spawned("labL-test")
        r = self.run_one(pid, "critic", "critic_revise")
        t = self.con.execute("SELECT created_by FROM tasks WHERE project=? AND type='lab_head' AND status='queued'", (pid,)).fetchone()
        self.assertEqual(t["created_by"], f"critic run {r['id']}")

    # row 26: two processes tick one ledger
    def test_two_processes_tick_once(self):
        self.ready_lab("labP2-test")
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from factory.core import db, lifecycle\nfrom factory.packs.research import pack\n"
                "c = db.connect()\nfor _ in range(20): lifecycle.tick(c, pack)\n") % str(ROOT)
        env = dict(os.environ, FACTORY_STATE=str(db.STATE))   # the state every test module shares
        ps = [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(2)]
        for p in ps:
            self.assertEqual(p.wait(timeout=120), 0)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM projects WHERE lab='labP2' AND kind='project'").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='labP2-t01'").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM events WHERE project='labP2-t01' AND kind='spawned'").fetchone()[0], 1)
        # the same two processes on a project whose gate is open: one advance, one stage plan
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='labP2-t01' AND status='queued'")
        os.environ["FAKE_SCENARIO"] = "critic_ok"
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('labP2-t01','critic','0-question','{}',?)", (time.time(),))
        r = runner.run_task(self.con, pack, runner.lease_next(self.con, "labP2-t01"))
        self.assertEqual(self.con.execute("SELECT outcome FROM runs WHERE id=?", (r,)).fetchone()[0], "passed")
        ps = [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(2)]
        for p in ps:
            self.assertEqual(p.wait(timeout=120), 0)
        self.assertEqual(self.proj("labP2-t01")["stage"], "1-novelty")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM events WHERE project='labP2-t01' AND kind='advanced'").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='labP2-t01' AND stage='1-novelty'").fetchone()[0], 2)

    def test_audit_trigger_only_on_changed_findings(self):
        self.lab("labU-test")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('labU-test','verdict','0-question','{}','runner',?)", (time.time(),))
        for _ in range(2):   # settle: an audit still waiting for the same kind defers the new one
            cli.main(["audit"])
            self.con.execute("UPDATE tasks SET status='done' WHERE project='meta' AND type='meta_audit' AND status='queued'")
        n1 = self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='meta' AND input LIKE '%audit_finding%'").fetchone()[0]
        cli.main(["audit"])
        n2 = self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='meta' AND input LIKE '%audit_finding%'").fetchone()[0]
        new = [json.loads(r[0]) for r in self.con.execute("SELECT input FROM tasks WHERE project='meta' AND input LIKE '%audit_finding%' ORDER BY id DESC LIMIT ?", (n2 - n1,))] if n2 > n1 else []
        self.assertEqual(n1, n2, [(x["stage"], x.get("findings", [])[:3]) for x in new])


if __name__ == "__main__":
    unittest.main(verbosity=2)
