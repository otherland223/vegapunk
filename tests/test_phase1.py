"""Phase 1 pass criteria (BUILD-PLAN-v2.1): lifecycle and core roles.

A fake run spawns a project from a card and advances it from stage 0 to 2 by itself.
A confirmatory card without an owner pick does not spawn.
Run: python3 -m unittest tests.test_phase1  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p1-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, gates, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402


class P1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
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

    def test_spawn_and_advance_0_to_2_by_itself(self):
        self.lab("labT-test")
        for ttype, sc in (("synthesize", "synth_ok"), ("critic", "critic_ok"), ("lab_head", "head_approve")):
            r = self.run_one("labT-test", ttype, sc)
            self.assertEqual(r["outcome"], "passed", r["reason"])
        os.environ["FAKE_ROLES"] = json.dumps({"critic": "critic_ok", "novelty_searcher": "novelty_ok"})
        runner.work(self.con, pack, 10, "labT-t01")
        p = self.proj("labT-t01")
        self.assertEqual((p["kind"], p["mode"], p["card"], p["stage"]), ("project", "exploratory", "T01", "2-data"))
        self.assertTrue((Path(p["repo"]) / "cards/T01.md").exists())
        adv = [json.loads(e["body"]) for e in self.con.execute("SELECT body FROM events WHERE project='labT-t01' AND kind='advanced'")]
        self.assertEqual([(a["frm"], a["to"]) for a in adv], [("0-question", "1-novelty"), ("1-novelty", "2-data")])
        types = [t["type"] for t in self.con.execute("SELECT type FROM tasks WHERE project='labT-t01' ORDER BY id")]
        self.assertEqual(types[:3], ["critic", "novelty", "critic"])
        self.assertEqual(types[3:6], ["data_plan", "fetch", "data_units"])   # the stage 2 plan (Phase 2) is queued
        self.assertTrue(self.con.execute("SELECT 1 FROM edges WHERE kind='spawned_from'").fetchone())
        lifecycle.tick(self.con, pack)   # a second tick spawns nothing new and does not advance again
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM projects WHERE lab='labT'").fetchone()[0], 2)
        self.assertEqual(self.proj("labT-t01")["stage"], "2-data")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM events WHERE project='labT-t01' AND kind='advanced'").fetchone()[0], 2)

    def test_active_cap_per_lab(self):
        old_cap = pack.MAX_ACTIVE_PER_LAB   # the cap rule is tested at 2, the live value is the owner's (D-048)
        pack.MAX_ACTIVE_PER_LAB = 2
        self.addCleanup(setattr, pack, "MAX_ACTIVE_PER_LAB", old_cap)
        self.lab("labC-test")
        r = self.run_one("labC-test", "synthesize", "synth_ok")
        now = time.time()
        for cid in ("T02", "T03"):
            self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                             ("labC-test", "card", "0-question", json.dumps({"id": cid, "question": "q", "mode": "exploratory"}), r["id"], "runner", now))
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         ("labC-test", "shortlist", "0-question", json.dumps({"shortlist": [], "exploratory_approved": ["T01", "T02", "T03"], "approval": "spawn"}),
                          r["id"], "runner", now))
        lifecycle.tick(self.con, pack)
        ids = [x[0] for x in self.con.execute("SELECT id FROM projects WHERE lab='labC' AND kind='project' ORDER BY id")]
        self.assertEqual(ids, ["labC-t01", "labC-t02"])

    def test_confirmatory_needs_ready_and_owner_pick(self):
        self.lab("labK-test")
        os.environ["FAKE_CARD_MODE"] = "confirmatory"
        self.run_one("labK-test", "synthesize", "synth_ok")
        self.run_one("labK-test", "lab_head", "head_unready")
        self.assertIsNone(pack.candidate_point(self.con, "labK-test", "T01"))     # in preparation: no owner point
        lifecycle.tick(self.con, pack)
        self.assertIsNone(self.proj("labK-t01"))
        self.run_one("labK-test", "lab_head", "head_ready")
        ip = pack.candidate_point(self.con, "labK-test", "T01")
        self.assertIsNotNone(ip)
        lifecycle.tick(self.con, pack)
        self.assertIsNone(self.proj("labK-t01"))                                  # not before the pick
        cli.main(["answer", str(ip["id"]), "pick: start a confirmatory project", "--writer", "test", "--source", "test"])
        lifecycle.tick(self.con, pack)
        p = self.proj("labK-t01")
        self.assertEqual((p["mode"], p["stage"]), ("confirmatory", "0-question"))
        g = gates.gate_status(self.con, pack, "labK-t01")
        self.assertTrue(any("owner" in m for m in g["missing"]))

    def test_cli_spawn_confirmatory_refused_in_agent(self):
        self.lab("labS-test")
        self.run_one("labS-test", "synthesize", "synth_ok")
        os.environ["FACTORY_RUN_ID"] = "x"
        try:
            with self.assertRaises(SystemExit):
                cli.main(["spawn", "labS-test", "T01", "--mode", "confirmatory", "--writer", "agent", "--reason", "r"])
        finally:
            os.environ.pop("FACTORY_RUN_ID")

    def _spawned(self, lid):
        self.lab(lid)
        for ttype, sc in (("synthesize", "synth_ok"), ("critic", "critic_ok"), ("lab_head", "head_approve")):
            self.run_one(lid, ttype, sc)
        lifecycle.tick(self.con, pack)
        pid = f"{lid.split('-')[0]}-t01"
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (pid,))   # drive the tasks by hand
        return pid

    def test_reject_goes_to_lab_head_and_drop(self):
        pid = self._spawned("labR-test")
        self.run_one(pid, "critic", "critic_reject")
        q = self.con.execute("SELECT input FROM tasks WHERE project=? AND type='lab_head' AND status='queued'", (pid,)).fetchone()
        self.assertEqual(json.loads(q["input"])["after"], "REJECT")
        os.environ["FAKE_SCENARIO"] = "head_drop"
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, pid)[0],)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(self.proj(pid)["status"], "dropped")

    def test_no_drop_after_stage_3(self):
        pid = self._spawned("labD-test")
        self.con.execute("UPDATE projects SET stage='5-analysis' WHERE id=?", (pid,))
        r = self.run_one(pid, "lab_head", "head_drop", json.dumps({"after": "REJECT"}))
        self.assertEqual(r["failure_class"], "policy")
        self.assertEqual(self.proj(pid)["status"], "active")

    def test_project_lab_head_plans_inside_allowed_set(self):
        pid = self._spawned("labP-test")
        self.run_one(pid, "lab_head", "head_project")
        planned = [t["type"] for t in self.con.execute("SELECT type FROM tasks WHERE project=? AND created_by LIKE 'lab_head run %' ORDER BY id", (pid,))]
        self.assertEqual(planned, ["scout", "critic", "lab_head"])

    def test_revise_loop_triggers_meta_audit_and_proposal(self):
        pid = self._spawned("labM-test")
        for _ in range(pack.LIMITS["exploratory"]["revise"]):   # D-044: exploratory REVISE limit
            self.run_one(pid, "critic", "critic_revise")
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='lab_head' AND status='queued'", (pid,))
        self.assertEqual(self.proj(pid)["status"], "waiting")
        t = self.con.execute("SELECT * FROM tasks WHERE project='meta' AND type='meta_audit' AND input LIKE ?", (f'%"project": "{pid}"%',)).fetchone()
        self.assertEqual(json.loads(t["input"])["event"], "revise_loop")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='meta' AND id!=?", (t["id"],))
        os.environ["FAKE_SCENARIO"] = "meta_ok"; os.environ["FAKE_LOOSENS"] = "1"
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, "meta")[0],)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertTrue(self.con.execute("SELECT 1 FROM records WHERE project='meta' AND kind='proposal'").fetchone())
        self.assertTrue(self.con.execute("SELECT 1 FROM records WHERE project='meta' AND kind='interaction_point'").fetchone())
        self.assertIn("no stages", gates.gate_status(self.con, pack, "meta")["missing"][0])
        prompt = (runner.RUNS_ROOT / r["id"] / "prompt.md").read_text()
        self.assertIn("role_definitions", prompt)

    def test_task_hold_triggers_meta_audit_once(self):
        pid = self._spawned("labH-test")
        for _ in range(3):
            self.run_one(pid, "critic", "missing")   # no structured output: check failure, retries, then hold
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='hold'", (pid,))
        for _ in range(3):
            self.run_one(pid, "critic", "missing")   # a second hold at the same stage
        n = self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='meta' AND type='meta_audit' AND input LIKE ?",
                             (f'%"project": "{pid}"%',)).fetchone()[0]
        self.assertEqual(n, 1)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM events WHERE project=? AND kind='task_hold'", (pid,)).fetchone()[0], 2)

    def test_zz_dashboard_renders_projects_and_meta(self):
        from factory.core import dashboard
        html = dashboard.build(self.con, pack, "./", True)
        self.assertIn(self.proj("labT-t01")["title"], html)
        self.assertIn("ready for you", "".join(x[1] for x in pack.detail_sections(self.con, self.proj("labK-test"))))
        pts = dashboard.owner_points(self.con, pack)
        self.assertTrue(any(p["project"] == "labK-t01" and p["kind"] == "checkpoint" for p in pts))   # owner signs stage 0

if __name__ == "__main__":
    unittest.main(verbosity=2)
