"""Planned pauses as their own outcome, and what the critic learns about numbers nobody recalculated.

Run: python3 -m unittest tests.test_gate_and_pause  (from the repo root)
"""
import json, os, sys, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import tests.test_rederive_analyst_out as base  # noqa: E402  (its state folder, toy dataset and fake agents)
from factory.core import dashboard, db, digest, langfuse_sync, meta, runner, views  # noqa: E402
from factory.packs.research import pack  # noqa: E402

BOTH = """import factoryplot
rows = [l.split("\\t") for l in open("/data/toy/data.tab").read().splitlines()[1:]]
n, mean = len({r[0] for r in rows}), sum(int(r[2]) for r in rows) / len(rows)
"""
FULL_SCRIPT = BOTH + 'factoryplot.results({"n_persons": n, "mean_choice": mean})\n'
PAUSE_SCRIPT = BOTH + """import os
first = not os.listdir("/ckpt") or not any(f.startswith("one") for f in os.listdir("/ckpt"))
factoryplot.unit("one", lambda: 1.0)
if first:
    factoryplot.stop("pause", "time budget nearly used: 1 of 2 units")
factoryplot.results({"n_persons": n, "mean_choice": mean})
"""


class Case(unittest.TestCase):
    project, proj, to_stage5, newest = base.AnalystOut.project, base.AnalystOut.proj, base.AnalystOut.to_stage5, base.AnalystOut.newest

    @classmethod
    def setUpClass(cls):
        base.AnalystOut.setUpClass.__func__(cls)

    setUp, tearDown = base.AnalystOut.setUp, base.AnalystOut.tearDown

    def queue(self, pid, *types):
        for t in types:
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
                             (pid, t, "5-analysis", "{}", "stage plan 5-analysis", time.time()))

    def work(self, pid):
        """One task: (task row, run row)."""
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, pid)[0],)).fetchone()
        return self.con.execute("SELECT * FROM tasks WHERE id=?", (r["task"],)).fetchone(), r

    def waiting(self, pid):
        return [(r["type"], json.loads(r["input"])) for r in
                self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,))]


class Pause(Case):
    def test_a_pause_is_neither_failed_nor_passed_and_the_script_goes_on(self):
        pid = "gp-pause"
        self.project(pid)
        self.to_stage5(pid, PAUSE_SCRIPT)
        self.queue(pid, "analysis_script", "run_script", "critic")
        self.work(pid)
        t, r = self.work(pid)
        self.assertEqual((r["outcome"], r["failure_class"], t["status"]), ("paused", None, "cancelled"), r["reason"])
        self.assertIn("SCRIPT STOP pause", r["reason"])
        self.assertIsNotNone(r["ended"])
        self.assertEqual([x for x, _ in self.waiting(pid)], ["run_script", "critic"])
        self.assertFalse(self.con.execute("SELECT 1 FROM events WHERE project=? AND kind='fix_loop'", (pid,)).fetchone())
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project=? AND kind='interaction_point'", (pid,)).fetchone())
        self.assertEqual(langfuse_sync.span_for(self.con, r["id"])["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["status"]["code"], 0)
        t, r = self.work(pid)
        self.assertEqual((t["type"], r["outcome"]), ("run_script", "passed"), r["reason"])
        self.assertEqual(self.newest(pid, "result")["ckpt_files_at_start"] > 0, True)   # it went on from the stored unit
        self.assertEqual(pack.report_context(self.con, self.proj(pid))["attempts"]["run_script runs paused"], 1)

    def rows(self, pid, *runs, old=True):
        self.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?)",
                         (pid, "research", pid, "5-analysis", "exploratory", str(base.TMP / pid), time.time(), "project"))
        for i, (outcome, reason) in enumerate(runs):
            tid = self.con.execute("INSERT INTO tasks(project, type, stage, status, created) VALUES(?,?,?,?,?)",
                                   (pid, "run_script", "5-analysis", "failed", time.time())).lastrowid
            self.con.execute("INSERT INTO runs(id, task, role, started, ended, outcome, failure_class, reason) VALUES(?,?,?,?,?,?,?,?)",
                             (f"{pid}-{i}", tid, f"role-{pid}", (1 if old else time.time()) + i, time.time() + i, outcome, "check" if outcome == "failed" else None, reason))
        return tid

    def test_old_pauses_are_counted_apart_and_failures_stay(self):
        pid = "gp-old"
        self.rows(pid, ("failed", "DataError: script failed (exit 75)\nTIME BUDGET (not a data error): rerun"),
                  ("failed", "DataError: script failed (exit 3)\nSTOPPED CLEANLY: sandbox time budget reached"),
                  ("failed", "DataError: SCRIPT STOP pause: time budget nearly used\n[checkpoint a]"),   # resumed: has an event
                  ("failed", "DataError: SCRIPT STOP pause: time budget nearly used\n[checkpoint a]"),   # no progress: a failure
                  ("failed", "timeout after 1800 s"), ("failed", None), ("passed", None), ("paused", "x"), (None, None))
        db.event(self.con, "script_pause", pid, run=f"{pid}-2", checkpoint="a")
        want = ["paused", "paused", "paused", "failed", "failed", "failed", "passed", "paused", None]
        self.assertEqual([r["outcome"] for r in views.project(self.con, pack, pid)["runs"]], want)
        att = pack.report_context(self.con, self.proj(pid))["attempts"]
        self.assertEqual((att["run_script runs paused"], att["run_script runs failed"]), (4, 3))
        (base.TMP / "gp-digest").mkdir()
        self.assertIn(f"| role-{pid} | 9 | 1 | 3 | 4 |", digest.write(self.con, pack, state=base.TMP / "gp-digest").read_text())
        html = dashboard.build(self.con, pack)
        n = self.con.execute(f"SELECT SUM(u.outcome='failed' AND NOT {db.paused_sql()}) f, SUM({db.paused_sql()}) p FROM runs u").fetchone()
        self.assertIn(f"<b>{n['f']}</b> failed", html)
        self.assertIn(f"<b>{n['p']}</b> planned pauses", html)
        meta.ensure_project(self.con)
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES('meta','meta_audit','audit',?)", (time.time(),)).lastrowid
        text, _ = pack.build_prompt(self.con, self.proj("meta"), self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), {"project": pid})
        self.assertEqual([text.count(f'"outcome": "{x}"') for x in ("paused", "failed", "passed")], [4, 3, 1])
        self.assertEqual([r[0] for r in self.con.execute("SELECT outcome FROM runs WHERE id LIKE ? ORDER BY started", (pid + "-%",))][:4], ["failed"] * 4)   # no row was rewritten

    def test_a_pause_between_two_equal_errors_does_not_hide_the_repeat(self):
        err = "DataError: script failed (exit 1). Error output (last lines):\nKeyError: 'x'"
        for n, mid in enumerate((("paused", "DataError: SCRIPT STOP pause: a"), ("failed", "x\nTIME BUDGET: rerun"))):
            tid = self.rows(f"gp-eq{n}", ("failed", err), mid, ("failed", err))
            task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            self.assertTrue(pack.same_error_before(self.con, task, err, f"gp-eq{n}-2"))


    def test_a_new_failure_that_names_the_time_budget_stays_a_failure(self):
        err = "DataError: script failed (exit 75). Error output (last lines):\nTIME BUDGET: 0 units finished, rerun the script"
        tid = self.rows("gp-new", ("failed", err), ("failed", err), old=False)
        self.assertEqual([r["outcome"] for r in views.project(self.con, pack, "gp-new")["runs"]], ["failed", "failed"])
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        self.con.execute("UPDATE tasks SET status='running' WHERE id=?", (tid,))
        self.assertTrue(pack.same_error_before(self.con, task, err, "gp-new-1"))
        pack.on_check_failure(self.con, self.proj("gp-new"), task, err, "gp-new-1")
        self.assertEqual([x for x, _ in self.waiting("gp-new")], ["lab_head"])   # not the author once more


class Recalculation(Case):
    def made(self, pid, mode="exploratory"):
        self.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?)",
                         (pid, "research", pid, "5-analysis", mode, str(base.TMP / pid), time.time(), "project"))
        self.rec(pid, "plan", {"numbers": [{"name": n} for n in "abc"], "primary": "a"})
        self.rec(pid, "result", {"numbers": {n: {"value": 1.5} for n in "abc"}, "source": "analysis"}, run="res")
        return pid

    def rec(self, pid, kind, body, run=None):
        if run and not self.con.execute("SELECT 1 FROM runs WHERE id=?", (f"{pid}-{run}",)).fetchone():
            tid = self.con.execute("INSERT INTO tasks(project, type, stage, status, created) VALUES(?,?,?,?,?)", (pid, "run_script", "5-analysis", "done", 1)).lastrowid
            self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (f"{pid}-{run}", tid, "runner", 1))
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, kind, "5-analysis", json.dumps(body), f"{pid}-{run}" if run else None, "runner", time.time()))

    def test_the_critic_sees_a_difference_that_a_later_round_removed(self):
        pid = self.made("gp-early")
        from factory.core import analysis
        for b, nd in ((9.0, []), (1.5, [{"name": "c", "why": "no estimator"}])):
            self.rec(pid, "rederive_script", {"script": "x.py", "numbers": [], "not_derived": nd})
            self.rec(pid, "rederivation", {"result_run": f"{pid}-res", "comparison": analysis.compare(
                {n: {"value": 1.5} for n in "abc"}, {"a": {"value": 9.0}, "b": {"value": b}})}, run=f"red{b}")
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, "critic", "5-analysis", "{}", time.time())).lastrowid
        text, _ = pack.build_prompt(self.con, self.proj(pid), self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), {})
        ctx = json.loads(text.split("```json\n")[-1].split("\n```")[0])
        self.assertEqual(ctx["recalculation"], {"not_derivable": [{"name": "c", "why": "no estimator"}], "earlier_mismatch": ["b"]})   # "a" still differs: the comparison shows it

    def test_a_gap_goes_to_the_critic_and_the_reasons_are_kept(self):
        pid = "gp-gap"
        self.project(pid)
        self.to_stage5(pid, BOTH + 'factoryplot.results({"n_persons": n, "mean_choice": mean})\n')
        self.queue(pid, "analysis_script", "run_script", "critic_rederive", "run_rederive", "critic")
        self.work(pid); self.work(pid)
        half = base.TMP / "half.py"
        half.write_text(BOTH + 'factoryplot.results({"n_persons": n})\n')
        os.environ["FAKE_SCRIPT_FILE"] = str(half)
        os.environ["FAKE_NOT_DERIVED"] = json.dumps([{"name": "mean_choice", "why": "no estimator"}])
        self.addCleanup(os.environ.pop, "FAKE_NOT_DERIVED", None)
        self.work(pid); self.work(pid)
        self.assertEqual(self.waiting(pid), [("critic", {})])
        self.assertEqual(self.newest(pid, "rederive_script")["not_derived"], [{"name": "mean_choice", "why": "no estimator"}])


if __name__ == "__main__":
    unittest.main()
