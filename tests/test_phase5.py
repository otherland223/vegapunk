"""Phase 5 pass criteria (BUILD-PLAN-v2.1): writing, review, release, after.

A fake project produces a report whose every number and sentence resolves. An unlinked sentence, a typed
number, an unknown number or an unverified citation fails. The paper review sends a REVISE back to writing.
An exploratory project ends "reported", and its lab gets a line synthesis.
Run: python3 -m unittest tests.test_phase5  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p5-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
from factory.core import db, gates, lifecycle, report, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests.test_phase3 import make_split, FULL  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK
ALL = {**FULL, "write_report": "report_ok", "panel_primed": "critic_ok", "panel_unprimed": "critic_ok", "adjudicator": "critic_ok",
       "synthesize_line": "line_ok"}


class P5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in [k for k in os.environ if k.startswith("FAKE_")]:   # other test modules may leave variants behind
            os.environ.pop(k)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def to_stage8(self, pid, lab=None):
        cli.cmd_project(self.con, pid, pid, lab or "labR", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        make_split(self.con, pid, f"test-{pid}-v1")
        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        for _ in range(30):
            if self.proj(pid)["stage"] == "8-writing":
                break
            runner.work(self.con, pack, 1, pid)
        self.assertEqual(self.proj(pid)["stage"], "8-writing")

    # ---------- the rule engine ----------
    def draft(self, results):
        return ("## Summary\nIt was found {{claim:C1}}.\n\n## Question\nq\n\n## Data\nd\n\n## Method\nm\n\n## Results\n" + results +
                "\n\n## Limitations\nl\n\n## Discussion\nexploratory\n")

    def test_rules(self):
        nums = {"mean_choice": ("r1", 0.5), "r1:mean_choice": 0.5}
        claims = {"C1": {"id": "C1", "strength": "moderate"}}
        sources = {"S1": {"item": "a paper", "url": "https://doi.org/x", "quote": "a fetched quote"}}
        ok = self.draft("The mean was {{num:mean_choice}} {{claim:C1}} as in {{cite:S1}}.")
        text, used, problems = report.build(ok, nums, claims, sources)
        self.assertEqual(problems, [])
        self.assertIn("0.5", text); self.assertIn("[C1]", text); self.assertIn("[S1]", text)
        self.assertEqual(used["numbers"], {"r1:mean_choice": 0.5})
        for bad, why in (("The mean was 0.5 {{claim:C1}}.", "typed number"),
                         ("The mean was {{num:mean_choice}} {{claim:C1}}. This sentence has no claim marker in it at all.", "no claim marker"),
                         ("The mean was {{num:other}} {{claim:C1}}.", "not registered"),
                         ("The mean was {{num:mean_choice}} {{claim:C9}}.", "does not exist"),
                         ("Earlier work agrees {{cite:S7}} {{claim:C1}}.", "not a verified source"),
                         ("The mean was {{num:mean_choice}} {{claim:C1}} {{fig:x}}.", "unknown marker")):
            _, _, problems = report.build(self.draft(bad), nums, claims, sources)
            self.assertTrue(any(why in p for p in problems), (bad, problems))
        _, _, problems = report.build("## Summary\nx {{claim:C1}}\n", nums, claims, sources)
        self.assertTrue(any("'## Results' is missing" in p for p in problems))

    # ---------- the stages ----------
    def test_stage_8_to_reported_with_a_line_synthesis(self):
        cli.cmd_project(self.con, "labF5-lab", "labF5", "labF5", "0-question", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='labF5-lab'")
        self.to_stage8("r-full", lab="labF5")
        for _ in range(10):
            if self.proj("r-full")["status"] == "reported":
                break
            runner.work(self.con, pack, 1, "r-full")
        p = self.proj("r-full")
        types = [r[0] for r in self.con.execute("SELECT t.type FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='r-full' AND t.stage IN ('8-writing','9-paper-review') ORDER BY u.started")]
        self.assertEqual((p["stage"], p["status"]), ("reported", "reported"), types)
        self.assertEqual(types, ["write_report", "build_report", "panel_primed", "panel_unprimed", "adjudicator"])
        rep = (Path(p["repo"]) / "report/report.md").read_text()
        self.assertIn("[C1]", rep); self.assertIn("Appendix: provenance", rep); self.assertIn("| mean_choice | 0.5 |", rep)
        self.assertNotIn("{{", rep)
        rec = json.loads(self.con.execute("SELECT body FROM records WHERE project='r-full' AND kind='report'").fetchone()["body"])
        self.assertIn("C1", rec["used"]["claims"])
        line = self.con.execute("SELECT * FROM tasks WHERE project='labF5-lab' AND type='synthesize_line'").fetchone()
        self.assertEqual(json.loads(line["input"])["reported"], "r-full")
        r = runner.work(self.con, pack, 1, "labF5-lab")
        out = self.con.execute("SELECT outcome FROM runs WHERE id=?", (r[0],)).fetchone()[0]
        self.assertEqual(out, "passed")
        self.assertTrue(self.con.execute("SELECT 1 FROM records WHERE project='labF5-lab' AND kind='line_synthesis'").fetchone())

    def test_typed_number_fails_the_build(self):
        os.environ["FAKE_REPORT"] = "typed"   # before stage 8 starts: the writer may run in the same work call
        self.to_stage8("r-typed")
        for _ in range(3):
            runner.work(self.con, pack, 1, "r-typed")
            r = self.con.execute("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='r-typed' AND t.type='build_report' "
                                 "ORDER BY u.started DESC LIMIT 1").fetchone()
            if r:
                break
        self.assertEqual(r["failure_class"], "check")
        self.assertIn("typed number", r["reason"])
        self.assertFalse(gates.gate_status(self.con, pack, "r-typed")["ok"])

    def test_paper_review_revise_goes_back_to_writing(self):
        self.to_stage8("r-rev")
        for _ in range(2):
            runner.work(self.con, pack, 1, "r-rev")
        os.environ["FAKE_TASKS"] = json.dumps({**ALL, "adjudicator": "adj_revise"})
        for _ in range(5):
            if self.proj("r-rev")["stage"] == "8-writing" and self.con.execute(
                    "SELECT 1 FROM tasks WHERE project='r-rev' AND created_by LIKE 'adjudicator run %'").fetchone():
                break
            runner.work(self.con, pack, 1, "r-rev")
        self.assertEqual(self.proj("r-rev")["stage"], "8-writing")
        t = self.con.execute("SELECT input FROM tasks WHERE project='r-rev' AND type='write_report' AND created_by LIKE 'adjudicator run %'").fetchone()
        self.assertEqual(json.loads(t["input"])["review_findings"][0]["issue"], "the summary overstates")

    def test_confirmatory_stage_11_after(self):
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # confirmatory runs refuse uncommitted factory code (the test tree is dirty)
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)
        cli.cmd_project(self.con, "r-after", "r-after", "labR", "11-after", "confirmatory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='r-after'")
        lifecycle.queue_plan(self.con, pack, "r-after", "11-after", "confirmatory")
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, "r-after")[0],)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertTrue(self.con.execute("SELECT 1 FROM records WHERE project='r-after' AND kind='after'").fetchone())


if __name__ == "__main__":
    unittest.main(verbosity=2)
