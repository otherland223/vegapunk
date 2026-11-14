"""Send back to analysis: at the paper review REVISE limit of an exploratory project the owner may send the project back
to stage 5. One analysis round gets the review findings, then stages 6 to 9 run again. A re-entered stage counts only
records made after its newest entry, so the records of the earlier pass never open its gate. The REVISE count of the
paper review starts again. A confirmatory project refuses the answer.

Run: python3 -m unittest tests.test_back_to_analysis  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-b5-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
from factory.core import db, gates, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests.test_phase3 import make_split, FULL  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK
ALL = {**FULL, "write_report": "report_ok", "panel_primed": "critic_ok", "panel_unprimed": "critic_ok", "adjudicator": "critic_ok",
       "synthesize_line": "line_ok"}
LATER = ("5-analysis", "6-claims", "7-verification", "8-writing", "9-paper-review")


class BackToAnalysis(unittest.TestCase):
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

    def to_review_limit(self, pid):
        """An exploratory project that ran stages 3 to 9 and waits at the paper review REVISE limit (2 in these tests)."""
        cli.cmd_project(self.con, pid, pid, "labB5", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        make_split(self.con, pid, f"test-{pid}-v1")
        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        for _ in range(30):
            if self.proj(pid)["stage"] == "8-writing":
                break
            runner.work(self.con, pack, 1, pid)
        os.environ["FAKE_TASKS"] = json.dumps({**ALL, "adjudicator": "adj_revise"})
        for _ in range(16):
            if self.proj(pid)["status"] == "waiting":
                break
            runner.work(self.con, pack, 1, pid)
        self.assertEqual((self.proj(pid)["status"], self.proj(pid)["stage"]), ("waiting", "9-paper-review"))
        return self.points(pid, "revise_limit:9-paper-review")[-1]

    def answer(self, ip, choice):
        cli.main(["answer", str(ip["id"]), choice, "--writer", "test"])

    def snapshot(self, pid, skip):
        return {r["id"]: (r["kind"], r["stage"], r["body"], r["created"])
                for r in self.con.execute("SELECT * FROM records WHERE project=? AND id<>?", (pid, skip))}

    def capture(self):
        """Record every agent prompt the runner builds, by task type, as (prompt, parsed context)."""
        seen, real = {}, pack.build_prompt

        def wrap(con, proj, task, inp):
            text, ids = real(con, proj, task, inp)
            if "## Context (from the ledger)" in text:
                ctx = json.loads(text.split("## Context (from the ledger)\n```json\n", 1)[1].rsplit("\n```", 1)[0])
                seen.setdefault(task["type"], []).append((text, ctx, task["created_by"]))
            return text, ids
        return seen, mock.patch.object(pack, "build_prompt", wrap)

    def run_until(self, pid, done, n=40):
        for _ in range(n):
            if done():
                return
            runner.work(self.con, pack, 1, pid)

    @mock.patch.dict(pack.LIMITS["exploratory"], revise=2)
    def test_send_back_runs_stages_5_to_9_again_on_new_records(self):
        pid = "b5-full"
        ip = self.to_review_limit(pid)
        self.assertIn(pack.BACK_TO_ANALYSIS, json.loads(ip["body"])["options"])
        old_main = pack.main_result(self.con, pid)
        old_red_script = pack.newest_runner(self.con, pid, "rederive_script")
        before = self.snapshot(pid, ip["id"])
        self.assertEqual(pack.revise_state(self.con, pid, "9-paper-review")[0], 2)
        self.answer(ip, pack.BACK_TO_ANALYSIS)

        p = self.proj(pid)
        self.assertEqual((p["stage"], p["status"]), ("5-analysis", "active"))
        ev = json.loads(self.con.execute("SELECT body FROM events WHERE project=? AND kind='advanced' ORDER BY id DESC LIMIT 1",
                                         (pid,)).fetchone()[0])
        self.assertEqual((ev["frm"], ev["to"], ev["by"], ev["point"], ev["main_run"]),
                         ("9-paper-review", "5-analysis", f"owner answer record {ip['id']}", ip["id"], old_main["run"]))
        self.assertTrue(ev["findings"])
        self.assertTrue(all(set(f) == {"severity", "issue", "fix"} for f in ev["findings"]))   # M4: no evidence field
        queued = self.con.execute("SELECT type, stage, input FROM tasks WHERE project=? AND status='queued' ORDER BY created", (pid,)).fetchall()
        self.assertEqual([t["type"] for t in queued], ["analysis_script", "run_script", "run_rederive", "critic"])   # M2
        self.assertEqual({t["stage"] for t in queued}, {"5-analysis"})
        inp = json.loads(queued[0]["input"])
        self.assertEqual(inp["review_findings"][0]["issue"], "the summary overstates")
        self.assertEqual(inp["previous_script"], "analysis/main.py")
        self.assertEqual(pack.revise_state(self.con, pid, "9-paper-review"), (0, 2))   # the REVISE count starts again
        back = gates.stage_entered(self.con, pid, "5-analysis")
        self.assertGreater(back, 0)
        self.assertFalse(gates.gate_status(self.con, pack, pid)["ok"])                 # stage 5 is closed on the old records

        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        seen, patch = self.capture()
        with patch:
            self.run_until(pid, lambda: self.proj(pid)["status"] == "reported")
        self.assertEqual(self.proj(pid)["status"], "reported")
        moves = [(json.loads(e["body"])["frm"], json.loads(e["body"])["to"]) for e in self.con.execute(
            "SELECT body FROM events WHERE project=? AND kind='advanced' AND created>? ORDER BY id", (pid, back))]
        self.assertEqual(moves, list(zip(LATER, LATER[1:] + ("reported",))))
        new_main = pack.main_result(self.con, pid)
        self.assertNotEqual(new_main["run"], old_main["run"])                          # the newest main result wins
        self.assertIn("flow_n_rows_read", json.loads(new_main["body"])["numbers"])      # the number the review asked for
        for kind in ("result", "rederivation", "claim", "convergence", "report"):
            newest = pack.newest_runner(self.con, pid, kind)
            self.assertGreaterEqual(newest["created"], back, kind)
        # M2: the old blind script ran against the new run, no new critic_rederive
        red = pack.newest_runner(self.con, pid, "rederivation")
        self.assertEqual(json.loads(red["body"])["result_run"], new_main["run"])
        self.assertEqual(json.loads(red["body"])["script"], json.loads(old_red_script["body"])["script"])
        self.assertEqual(pack.newest_runner(self.con, pid, "rederive_script")["id"], old_red_script["id"])
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE project=? AND type='critic_rederive' AND created>=?",
                                          (pid, back)).fetchone())
        claims = pack.records(self.con, pid, "claim")
        new_claims = [r for r in claims if r["run"] == claims[-1]["run"]]
        self.assertTrue(all(r["created"] >= back for r in new_claims))
        self.assertTrue(any(r["created"] < back for r in claims))                      # the old claims stay in the ledger
        self.assertEqual(set(pack.current_claims(self.con, pid)), {json.loads(r["body"])["id"] for r in new_claims})
        # M4: the analyst sees no reviewer text, no claims, no convergence
        text, ctx, _ = seen["analysis_script"][0]
        self.assertNotIn('"evidence"', text)
        for k in ("claims", "claim", "convergence"):
            self.assertNotIn(k, ctx)
        self.assertTrue({h.get("role") for h in ctx["previous_handoffs"]} <= set(pack.ANALYST_HANDOFF_ROLES), ctx["previous_handoffs"])
        self.assertEqual(ctx["back_from_paper_review"]["point"], ip["id"])
        # M5: the later tasks of the pass see the findings and the added numbers
        for tt in ("interpret", "converge", "write_report"):
            b = seen[tt][-1][1]["back_from_paper_review"]
            self.assertEqual(b["findings"], ev["findings"], tt)
            self.assertEqual(b["added_numbers"], ["flow_n_rows_read"], tt)
        self.assertTrue(any("back_from_paper_review" in c for _, c, _ in seen["critic"]))   # the stage 5 critic
        # M6: the report context labels the added numbers post hoc
        rc = pack.report_context(self.con, self.proj(pid))
        self.assertEqual(rc["added_after_review"], ["flow_n_rows_read"])
        self.assertIn(f"Numbers added after the paper review (send back, point {ip['id']}), not in the plan and not re-derived: "
                      "flow_n_rows_read", rc["limitations"])
        after = self.snapshot(pid, ip["id"])
        self.assertEqual({k: after[k] for k in before}, before)   # append only: no old record changed or deleted

    @mock.patch.dict(pack.LIMITS["exploratory"], revise=2)
    def test_m1_a_changed_key_number_fails_the_run_and_gets_a_fix_round(self):
        pid = "b5-keep"
        ip = self.to_review_limit(pid)
        old = json.loads(pack.main_result(self.con, pid)["body"])["numbers"]
        self.answer(ip, pack.BACK_TO_ANALYSIS)
        back = gates.stage_entered(self.con, pid, "5-analysis")
        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        os.environ["FAKE_BACK"] = "shift_once"   # the first script of the pass moves mean_choice, its fix round does not
        seen, patch = self.capture()
        with patch:
            self.run_until(pid, lambda: self.proj(pid)["stage"] != "5-analysis")
        fix = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND created_by LIKE 'fix loop %' AND created>=? ORDER BY id",
                               (pid, back)).fetchall()
        self.assertEqual([t["type"] for t in fix], ["analysis_script", "run_script", "run_rederive", "critic"])   # M2 tail
        self.assertIn(pack.KEY_CHANGED, json.loads(fix[0]["input"])["error"])
        self.assertIn("mean_choice", json.loads(fix[0]["input"])["error"])
        new = [json.loads(r["body"])["numbers"] for r in pack.records(self.con, pid, "result") if r["created"] >= back]
        self.assertEqual(len(new), 1)                                                   # the failed run left no result
        self.assertEqual(new[0]["mean_choice"], old["mean_choice"])
        self.assertIn("flow_n_rows_read", new[0])                                       # adding a number passes
        fix_prompts = [c for _, c, by in seen["analysis_script"] if by.startswith("fix loop")]
        self.assertTrue(fix_prompts and all("back_from_paper_review" in c for c in fix_prompts))   # M5: fix rounds see the findings
        self.assertEqual(self.proj(pid)["stage"], "6-claims")

    @mock.patch.dict(pack.LIMITS["exploratory"], revise=2)
    def test_m10_a_failed_write_report_after_9_to_8_keeps_stage_8_closed(self):
        pid = "b5-w8"
        cli.cmd_project(self.con, pid, pid, "labB5", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        make_split(self.con, pid, f"test-{pid}-v1")
        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        self.run_until(pid, lambda: self.proj(pid)["stage"] == "9-paper-review")
        os.environ["FAKE_TASKS"] = json.dumps({**ALL, "adjudicator": "adj_revise"})
        self.run_until(pid, lambda: self.proj(pid)["stage"] == "8-writing", 6)
        self.assertEqual(self.proj(pid)["stage"], "8-writing")
        self.con.execute("UPDATE tasks SET status='failed' WHERE project=? AND status='queued'", (pid,))   # write_report failed
        entered = gates.stage_entered(self.con, pid, "8-writing")
        self.assertGreater(entered, 0)
        for _ in range(2):
            lifecycle.step(self.con, pack, pid)
        self.assertEqual(self.proj(pid)["stage"], "8-writing")                  # the old report no longer opens stage 8
        self.assertEqual(len([r for r in self.points(pid, "idle:8-writing") if r["created"] >= entered]), 1)

    @mock.patch.dict(pack.LIMITS["exploratory"], revise=2)
    def test_stale_records_keep_stage_5_closed_and_the_owner_is_asked(self):
        pid = "b5-stale"
        ip = self.to_review_limit(pid)
        self.answer(ip, f"other: {pack.BACK_TO_ANALYSIS}")   # a typed choice works too (old points have no such option)
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))   # the round failed
        g = gates.gate_status(self.con, pack, pid)
        self.assertFalse(g["ok"])
        self.assertTrue(any("record 'result'" in m for m in g["missing"]), g["missing"])
        lifecycle.step(self.con, pack, pid)
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")                 # no instant pass on the old records
        self.assertTrue(self.points(pid, "idle:5-analysis"))                    # the idle point is raised again for this entry

    def waiting_project(self, pid, mode, stage="9-paper-review"):
        cli.cmd_project(self.con, pid, pid, "labB5", stage, mode, "charter")
        self.con.execute("UPDATE projects SET kind='project', status='waiting' WHERE id=?", (pid,))
        return self.proj(pid)

    def test_confirmatory_refuses_and_asks_again(self):
        pid = "b5-conf"
        proj = self.waiting_project(pid, "confirmatory")
        now = time.time()
        for _ in range(pack.LIMITS["confirmatory"]["revise"]):
            self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                             (pid, "verdict", "9-paper-review", json.dumps({"verdict": "REVISE", "findings": []}), "runner", now))
        pack.revise_limit(self.con, proj, {"stage": "9-paper-review"}, None)
        ip = self.points(pid, "revise_limit:9-paper-review")[-1]
        self.assertNotIn(pack.BACK_TO_ANALYSIS, json.loads(ip["body"])["options"])   # not offered in a confirmatory project
        self.answer(ip, f"other: {pack.BACK_TO_ANALYSIS}")
        p = self.proj(pid)
        self.assertEqual((p["stage"], p["status"]), ("9-paper-review", "waiting"))
        self.assertEqual(len(self.points(pid, "revise_limit:9-paper-review")), 2)   # asked again
        ev = self.con.execute("SELECT body FROM events WHERE project=? AND kind='answer_applied' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        self.assertIn("refused: a confirmatory project", json.loads(ev[0])["effect"])

    def test_only_the_paper_review_limit_sends_back(self):
        pid = "b5-other"
        self.waiting_project(pid, "exploratory", "6-claims")
        rid = self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                               (pid, "interaction_point", "6-claims", json.dumps({
                                   "action": "revise_limit:6-claims", "question": "q", "options": ["allow 6 more rounds", "stop the project"]}),
                                "runner", time.time())).lastrowid
        cli.main(["answer", str(rid), f"other: {pack.BACK_TO_ANALYSIS}", "--writer", "test"])
        self.assertEqual((self.proj(pid)["stage"], self.proj(pid)["status"]), ("6-claims", "waiting"))
        self.assertEqual(len(self.points(pid, "revise_limit:6-claims")), 2)

    def test_a_first_entry_is_not_scoped(self):
        pid = "b5-first"
        self.waiting_project(pid, "exploratory", "5-analysis")
        self.assertEqual(gates.stage_entered(self.con, pid, "5-analysis"), 0.0)
        db.event(self.con, "advanced", pid, frm="4-access", to="5-analysis", by="test")
        self.assertEqual(gates.stage_entered(self.con, pid, "5-analysis"), 0.0)   # one forward entry: old behaviour
        db.event(self.con, "advanced", pid, frm="9-paper-review", to="5-analysis", by="test")
        self.assertGreater(gates.stage_entered(self.con, pid, "5-analysis"), 0.0)


    def test_m3_tags_of_the_result_before_the_send_back_are_carried(self):
        pid = "b5-tags"
        self.waiting_project(pid, "exploratory", "5-analysis")
        now = time.time()
        ins = lambda kind, body, run=None, t=now: self.con.execute(
            "INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
            (pid, kind, "5-analysis", json.dumps(body), run, "runner", t))
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                               (pid, "run_script", "5-analysis", "{}", now)).lastrowid
        for r in ("rA", "rB"):
            self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (r, tid, "runner", now))
        ins("plan", {"numbers": [{"name": "a", "meaning": "estimate"}, {"name": "b", "meaning": "slope"}], "primary": "a"})
        ins("result", {"source": "analysis", "numbers": {"a": {"value": 1.0}, "b": {"value": 2.0}}}, "rA")
        ins("rederivation", {"result_run": "rA", "comparison": [{"name": "a", "match": True, "derived": 1.0},
                                                                {"name": "b", "match": False, "derived": 9.0}]})
        before = pack.main_tags(self.con, pid)[1]
        self.assertEqual(before, {"b": "mismatch"})
        db.event(self.con, "advanced", pid, frm="9-paper-review", to="5-analysis", by="test", point=7, main_run="rA", findings=[])
        ins("result", {"source": "analysis", "numbers": {"a": {"value": 1.0}, "b": {"value": 2.0}, "x": {"value": 3.0}}}, "rB")
        ins("rederivation", {"result_run": "rB", "comparison": [{"name": "a", "match": True, "derived": 1.0},
                                                                {"name": "b", "match": True, "derived": 2.0}]})   # b matches now
        run, tags, attempts = pack.main_tags(self.con, pid)
        self.assertEqual(run, "rB")
        self.assertTrue(set(before.items()) <= set(tags.items()), tags)              # a newer attempt never removes a tag
        self.assertTrue(any("carried from the result before send back 7" in a for a in attempts), attempts)
        self.assertNotIn("rB:b", pack.confirmed_keys(self.con, pid))

    def test_m7_a_re_entered_stage_gets_its_own_fix_rounds(self):
        out = {}
        for pid, again in (("b5-fix1", False), ("b5-fix2", True)):
            proj = self.waiting_project(pid, "exploratory", "5-analysis")
            now = time.time() - 100
            self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                             (pid, "analysis_script", "5-analysis", json.dumps({"script": "analysis/main.py"}), "runner", now))
            for i in range(pack.limit(self.con, pid, "fix_rounds")):
                self.con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                                 (pid, "analysis_script", "5-analysis", "{}", f"fix loop r{i}", now + i))
            db.event(self.con, "advanced", pid, frm="4-access", to="5-analysis", by="test")
            if again:
                db.event(self.con, "advanced", pid, frm="9-paper-review", to="5-analysis", by="test")
            tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                                   (pid, "run_script", "5-analysis", "{}", time.time())).lastrowid
            task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            out[again] = pack.on_check_failure(self.con, proj, task, "script failed", "r-x")
        self.assertEqual(out, {False: "hold", True: "requeued"})

    def limit_point(self, pid, stage="9-paper-review"):
        return self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                                (pid, "interaction_point", stage, json.dumps({
                                    "action": f"revise_limit:{stage}", "question": "q",
                                    "options": ["allow 6 more rounds", pack.BACK_TO_ANALYSIS, "stop the project"]}),
                                 "runner", time.time())).lastrowid

    def test_m8_open_work_or_no_wait_refuses_and_asks_again(self):
        pid = "b5-busy"
        self.waiting_project(pid, "exploratory")
        self.con.execute("INSERT INTO tasks(project, type, stage, status, input, created) VALUES(?,?,?,?,?,?)",
                         (pid, "adjudicator", "9-paper-review", "hold", "{}", time.time()))
        cli.main(["answer", str(self.limit_point(pid)), pack.BACK_TO_ANALYSIS, "--writer", "test"])
        self.assertEqual((self.proj(pid)["stage"], self.proj(pid)["status"]), ("9-paper-review", "waiting"))
        self.assertEqual(len(self.points(pid, "revise_limit:9-paper-review")), 2)
        ev = self.con.execute("SELECT body FROM events WHERE project=? AND kind='answer_applied' ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        self.assertIn("refused: open tasks", json.loads(ev[0])["effect"])
        pid = "b5-nowait"
        self.waiting_project(pid, "exploratory")
        self.con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
        cli.main(["answer", str(self.limit_point(pid)), pack.BACK_TO_ANALYSIS, "--writer", "test"])
        self.assertEqual(self.proj(pid)["stage"], "9-paper-review")
        self.assertEqual(len(self.points(pid, "revise_limit:9-paper-review")), 2)

    def test_m8_a_stale_adjudicator_does_not_move_the_project(self):
        pid = "b5-staleadj"
        self.waiting_project(pid, "exploratory", "5-analysis")
        self.con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                               (pid, "adjudicator", "9-paper-review", "{}", time.time())).lastrowid
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", ("r-staleadj", tid, "adjudicator", time.time()))
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        pack.ingest(self.con, self.proj(pid), task, "r-staleadj",
                    {"handoff": "h", "verdict": "REVISE", "findings": [{"severity": "major", "issue": "i", "evidence": "e", "fix": "f"}]})
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE project=? AND type='write_report'", (pid,)).fetchone())

    def test_m9_a_project_made_at_stage_6_is_scoped_after_a_send_back(self):
        pid = "b5-made6"
        self.waiting_project(pid, "exploratory", "6-claims")
        self.con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))
        t0 = time.time() - 50
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, status, input, created) VALUES(?,?,?,?,?,?)",
                               (pid, "interpret", "6-claims", "done", "{}", t0)).lastrowid
        self.con.execute("INSERT INTO runs(id, task, role, started, outcome) VALUES(?,?,?,?,?)", ("r-made6", tid, "interpreter", t0, "passed"))
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "claim", "6-claims", json.dumps({"id": "C1"}), "r-made6", "runner", t0))
        missing = lambda: gates.gate_status(self.con, pack, pid)["missing"]
        self.assertFalse(any("record 'claim'" in m for m in missing()))          # first pass: the claim counts
        for a, b in (("6-claims", "7-verification"), ("7-verification", "8-writing"), ("8-writing", "9-paper-review"),
                     ("9-paper-review", "5-analysis"), ("5-analysis", "6-claims")):
            db.event(self.con, "advanced", pid, frm=a, to=b, by="test")
        self.assertGreater(gates.stage_entered(self.con, pid, "6-claims"), 0)   # one entry, but after a backward move
        self.assertTrue(any("record 'claim'" in m for m in missing()))
        lifecycle.step(self.con, pack, pid)                                     # the stage 6 round failed: nothing queued
        self.assertEqual(self.proj(pid)["stage"], "6-claims")


if __name__ == "__main__":
    unittest.main()
