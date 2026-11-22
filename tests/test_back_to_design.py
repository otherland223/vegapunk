"""Send back to design (Z12): on a lab head wait point at stage 5 of an exploratory project the owner may send the
project back to stage 3 for one plan amendment round (analysis_plan, then critic) with the owner's note. The normal
gates then move it through stages 4 and 5 again, and the old analysis runs never open stage 5 on their own. Only an
owner writer may do it, a confirmatory project refuses it, and checkpoint folders stay. The lab head sees the newest
script result (the explore scan of Z12) in an exploratory project.

Run: python3 -m unittest tests.test_back_to_design  (from the repo root)
"""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-b3-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
from factory.core import analysis, db, gates, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests.test_phase3 import make_split, FULL  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK
NOTE = "Owner: option (a). Amend the plan: an identifiability rule set by simulation and robust noise moments."


class BackToDesign(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def points(self, pid, action):
        return [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' ORDER BY id", (pid,))
                if json.loads(r["body"]).get("action") == action]

    def queued(self, pid):
        return self.con.execute("SELECT * FROM tasks WHERE project=? AND status='queued' ORDER BY created, id", (pid,)).fetchall()

    def run_until(self, pid, done, n=40):
        for _ in range(n):
            if done():
                return
            runner.work(self.con, pack, 1, pid)

    def ctx(self, text):
        return json.loads(text.split("## Context (from the ledger)\n```json\n", 1)[1].rsplit("\n```", 1)[0])

    def capture(self):
        seen, real = {}, pack.build_prompt

        def wrap(con, proj, task, inp):
            text, ids = real(con, proj, task, inp)
            if "## Context (from the ledger)" in text and not pack.TASK_TYPES.get(task["type"], {}).get("runner_task"):
                seen.setdefault((task["type"], task["stage"]), []).append(self.ctx(text))
            return text, ids
        return seen, mock.patch.object(pack, "build_prompt", wrap)

    def waiting_at_5(self, pid, mode="exploratory"):
        """A project that ran stages 3 to 5 (a stage 5 critic REVISE), then a lab head round that waits for the owner."""
        cli.cmd_project(self.con, pid, pid, "labB3", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        make_split(self.con, pid, f"test-{pid}-v1")
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        self.run_until(pid, lambda: self.proj(pid)["stage"] == "5-analysis")
        os.environ["FAKE_TASKS"] = json.dumps({**FULL, "critic": "critic_revise"})
        self.run_until(pid, lambda: any(json.loads(r["body"]).get("verdict") == "REVISE" for r in pack.records(self.con, pid, "verdict")
                                        if r["stage"] == "5-analysis"))
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))
        if mode != "exploratory":
            self.con.execute("UPDATE projects SET mode=? WHERE id=?", (mode, pid))
        proj = self.proj(pid)
        pack.plan_next(self.con, proj, {"id": 0, "type": "lab_head", "stage": "5-analysis"}, None,
                       {"handoff": "The plan needs an amendment.", "status": "waiting_for_owner", "owner_question": "Send B back to stage 3?",
                        "next_tasks": []})
        self.assertEqual((self.proj(pid)["stage"], self.proj(pid)["status"]), ("5-analysis", "waiting"))
        return self.points(pid, "lab_head_wait")[-1]

    def answer(self, ip, choice, note=NOTE, writer="owner, relayed by claude from the chat"):
        cli.main(["answer", str(ip["id"]), choice, "--note", note, "--writer", writer, "--source", "chat test"])
        return json.loads(self.con.execute("SELECT body FROM events WHERE kind='answer_applied' ORDER BY id DESC LIMIT 1").fetchone()[0])["effect"]

    def test_send_back_runs_an_amendment_round_then_stages_4_and_5_again(self):
        pid = "b3-full"
        ip = self.waiting_at_5(pid)
        self.assertIn(pack.BACK_TO_DESIGN, json.loads(ip["body"])["options"])
        old_main = pack.main_result(self.con, pid)
        old_plan = pack.newest_runner(self.con, pid, "plan")
        self.assertEqual(pack.revise_state(self.con, pid, "5-analysis")[0], 1)
        ck = analysis.ckpt_key("run_script", pid, "s" * 64, "l", {}, 60)   # a kept checkpoint folder of an earlier run
        folder = analysis.ckpt_dir(ck, "run_script", pid, run="r-old")
        (folder / "unit.json").write_text("1")

        effect = self.answer(ip, pack.BACK_TO_DESIGN)
        self.assertIn("sent back to 3-design", effect)
        p = self.proj(pid)
        self.assertEqual((p["stage"], p["status"]), ("3-design", "active"))
        ev = json.loads(self.con.execute("SELECT body FROM events WHERE project=? AND kind='advanced' ORDER BY id DESC LIMIT 1",
                                         (pid,)).fetchone()[0])
        dec = json.loads(ip["body"]) | json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (ip["id"],)).fetchone()[0])
        self.assertEqual((ev["frm"], ev["to"], ev["by"], ev["point"], ev["decision"], ev["owner_note"]),
                         ("5-analysis", "3-design", f"owner answer record {ip['id']}", ip["id"], dec["decision"], NOTE))
        d = self.con.execute("SELECT writer FROM decisions WHERE id=?", (dec["decision"],)).fetchone()
        self.assertEqual(d["writer"], "owner, relayed by claude from the chat")
        q = self.queued(pid)
        self.assertEqual([(t["type"], t["stage"]) for t in q], [("analysis_plan", "3-design"), ("critic", "3-design")])
        for t in q:
            amend = json.loads(t["input"])["design_amendment"]
            self.assertEqual((amend["owner_note"], amend["point"]), (NOTE, ip["id"]))
        self.assertFalse(gates.gate_status(self.con, pack, pid)["ok"])     # stage 3 is closed on the old plan and verdict
        self.assertEqual(pack.revise_state(self.con, pid, "5-analysis")[0], 0)   # the stage 5 REVISE count starts again
        self.assertTrue((folder / "unit.json").exists())                     # checkpoints are not touched
        self.assertEqual(pack.design_reentry_point(self.con, pid), ip["id"])
        self.assertIsNone(pack.send_back_event(self.con, pid))               # not a D-047 send back

        repo = Path(self.proj(pid)["repo"])   # the fake plan author writes "# Plan" again: make that a change on main
        (repo / "analysis" / "plan.md").write_text("# Plan before the amendment\n")
        runner.git(repo, "commit", "-qam", "test: plan text before the amendment")
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        seen, patch = self.capture()
        with patch:
            self.run_until(pid, lambda: self.proj(pid)["stage"] == "5-analysis")
            self.assertEqual(self.proj(pid)["stage"], "5-analysis")
            g = gates.gate_status(self.con, pack, pid)
            self.assertFalse(g["ok"])                                        # the old result, re-derivation and verdict do not count
            self.assertTrue(any("record 'result'" in m for m in g["missing"]), g["missing"])
            self.run_until(pid, lambda: self.proj(pid)["stage"] == "6-claims")
        self.assertEqual(self.proj(pid)["stage"], "6-claims")
        # the owner's words reach the plan author and the stage 3 critic
        for tt in ("analysis_plan", "critic"):
            amend = seen[(tt, "3-design")][-1]["input"]["design_amendment"]
            self.assertEqual(amend["owner_note"], NOTE)
            self.assertIn("Amendment after stage 5", amend["rule"])
        lh = self.ctx(pack.build_prompt(self.con, self.proj(pid), {"id": 0, "type": "lab_head", "stage": "6-claims"}, {})[0])
        self.assertTrue(any(o["decision"] == dec["decision"] and o.get("note") == NOTE for o in lh["owner_decisions"]))
        back = gates.stage_entered(self.con, pid, "3-design")
        moves = [(json.loads(e["body"])["frm"], json.loads(e["body"])["to"]) for e in self.con.execute(
            "SELECT body FROM events WHERE project=? AND kind='advanced' AND created>=? ORDER BY id", (pid, back))]
        self.assertEqual(moves, [("5-analysis", "3-design"), ("3-design", "4-access"), ("4-access", "5-analysis"), ("5-analysis", "6-claims")])
        new_main = pack.main_result(self.con, pid)
        self.assertNotEqual(new_main["run"], old_main["run"])
        self.assertNotEqual(pack.newest_runner(self.con, pid, "plan")["id"], old_plan["id"])
        enter5 = gates.stage_entered(self.con, pid, "5-analysis")
        for kind in ("plan", "access", "result", "rederivation"):
            self.assertGreaterEqual(pack.newest_runner(self.con, pid, kind)["created"], back, kind)
        self.assertGreaterEqual(new_main["created"], enter5)
        red = pack.newest_runner(self.con, pid, "rederivation")
        self.assertEqual(json.loads(red["body"])["result_run"], new_main["run"])
        self.assertTrue(any("amended after stage 5 output" in x for x in pack.report_context(self.con, self.proj(pid))["limitations"]))

    def test_refusals(self):
        # a builder answer is no owner decision: nothing moves, the point is raised again
        ip = self.waiting_at_5("b3-builder")
        effect = self.answer(ip, pack.BACK_TO_DESIGN, writer="builder:for-owner")
        self.assertIn("only the owner", effect)
        self.assertEqual(self.proj("b3-builder")["stage"], "5-analysis")
        self.assertEqual(len(self.points("b3-builder", "lab_head_wait")), 2)
        # an empty note: the agents would get no owner text
        effect = self.answer(self.points("b3-builder", "lab_head_wait")[-1], pack.BACK_TO_DESIGN, note="")
        self.assertIn("--note", effect)
        self.assertEqual(self.proj("b3-builder")["stage"], "5-analysis")
        # an open hold blocks the move
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('b3-builder','run_script','5-analysis','{}','hold',0)")
        effect = self.answer(self.points("b3-builder", "lab_head_wait")[-1], pack.BACK_TO_DESIGN)
        self.assertIn("open tasks", effect)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='b3-builder' AND status='hold'")
        # an older point (made before this option existed) takes it as "other: ..."
        ip = self.points("b3-builder", "lab_head_wait")[-1]
        b = json.loads(ip["body"])
        b["options"] = ["continue with the planned tasks", "stop the lab loop"]
        self.con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), ip["id"]))
        self.assertIn("sent back to 3-design", self.answer(ip, "other: send back to design for one plan amendment"))
        self.assertEqual(self.proj("b3-builder")["stage"], "3-design")
        # a confirmatory project refuses it and gets no such option
        ip = self.waiting_at_5("b3-conf", mode="confirmatory")
        self.assertNotIn(pack.BACK_TO_DESIGN, json.loads(ip["body"])["options"])
        self.assertIn("confirmatory", self.answer(ip, "other: send back to design"))
        self.assertEqual(self.proj("b3-conf")["stage"], "5-analysis")

    def test_lab_head_sees_the_newest_result(self):
        """Point 2737: the lab head reads the numbers of the explore scan it planned (exploratory only)."""
        pid = "b3-scan"
        cli.cmd_project(self.con, pid, pid, "labB3", "5-analysis", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        body = {"script": "analysis/explore/scan.py", "source": "explore", "numbers": {"scan.check.pop_gamma": {"value": 0.7}},
                "figures": [{"name": "scan_hist", "kind": "hist", "labels": ["x"], "n_plotted": 3}], "store": "/secret/store"}
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "result", "5-analysis", json.dumps(body), None, "runner", 1.0))
        task = {"id": 0, "type": "lab_head", "stage": "5-analysis"}
        ctx = self.ctx(pack.build_prompt(self.con, self.proj(pid), task, {})[0])
        self.assertIn("run", ctx["latest_result"])
        self.assertEqual(ctx["latest_result"]["numbers"]["scan.check.pop_gamma"]["value"], 0.7)
        self.assertEqual(ctx["latest_result"]["figures"][0]["name"], "scan_hist")
        self.assertNotIn("store", ctx["latest_result"])
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id=?", (pid,))
        self.assertNotIn("latest_result", self.ctx(pack.build_prompt(self.con, self.proj(pid), task, {})[0]))


if __name__ == "__main__":
    unittest.main()
