"""Phase 5 pass criteria (BUILD-PLAN-v2.1): writing, review, release, after.

A fake project produces a report whose every number and sentence resolves. An unlinked sentence, a typed
number, an unknown number or an unverified citation fails. The paper review sends a REVISE back to writing.
An exploratory project ends "reported", and its lab gets a line synthesis.
Run: python3 -m unittest tests.test_phase5  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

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
from tests import hold_testkit  # noqa: E402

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
    def draft(self, results, summary="It was found {{claim:C1}}.", method="m", head="# Report\n\n", extra=""):
        return (head + "## Summary\n" + summary + "\n\n## Question\nq\n\n## Data\nversion one\n\n## Method\n" + method +
                "\n\n## Results\n" + results + "\n\n## Limitations\nl\n\n## Discussion\nexploratory\n" + extra)

    NUMS = {"mean_choice": ("r1", 0.5), "r1:mean_choice": 0.5, "r1:other": 2.0, "r0:mean_choice": 0.4}
    CLAIMS = {"C1": {"id": "C1", "strength": "moderate", "number_refs": ["r1:mean_choice"]}}
    SOURCES = {"S1": {"item": "a paper", "url": "https://doi.org/x", "quote": "a fetched quote"}}

    def problems(self, text, claims=None):
        return report.build(text, self.NUMS, claims or self.CLAIMS, self.SOURCES)[2]

    def test_tagged_numbers(self):
        """D-037: a tagged number is labelled in the report. The positive claim rule (adjudication): with tags, a claim needs a
        confirmed key number and its primary (first) number must not be tagged. The appendix shows a Tag column."""
        ok = self.draft("The mean was {{num:mean_choice}} {{claim:C1}}.")
        conf = {"r1:mean_choice"}
        text, used, problems = report.build(ok, self.NUMS, self.CLAIMS, self.SOURCES, {"r1:other": "not re-derived"}, conf)
        self.assertEqual(problems, [])
        self.assertIn("0.5 [C1]", text)                            # an untagged number has no label
        claims = {"C1": {"id": "C1", "strength": "weak", "number_refs": ["r1:mean_choice", "r1:other"]}}
        both = self.draft("The mean was {{num:mean_choice}} with {{num:r1:other}} {{claim:C1}}.")
        text, used, problems = report.build(both, self.NUMS, claims, self.SOURCES, {"r1:other": "not re-derived"}, conf)
        self.assertEqual(problems, [])                             # a confirmed primary carries a tagged secondary
        self.assertIn("2 (not re-derived)", text)
        app = report.appendix(used, claims, self.SOURCES, {}, [], {}, [], [], "env", tags={"r1:other": "not re-derived"},
                              rederivations=["re-derivation record 1 of run r1: 0 differ, 1 not re-derived"])
        self.assertIn("| Tag |", app)
        self.assertIn("| other | 2.0 | r1 |", app)
        self.assertTrue(any(l.startswith("| other |") and l.endswith("| not re-derived |") for l in app.splitlines()), app)
        self.assertTrue(any(l.startswith("| C1 |") and l.endswith("| other (not re-derived) |") for l in app.splitlines()), app)
        self.assertIn("- re-derivation record 1 of run r1: 0 differ, 1 not re-derived", app)
        # mixed claim: a tagged plan primary plus an untagged secondary fails, wherever the primary stands (fix check)
        flip = {"C1": {"id": "C1", "strength": "weak", "number_refs": ["r1:mean_choice", "r1:other"]}}
        problems = report.build(both, self.NUMS, flip, self.SOURCES, {"r1:other": "mismatch"}, conf, "r1:other")[2]
        self.assertTrue(any("cites the primary number other, which is tagged" in p for p in problems), problems)
        self.assertEqual(report.build(both, self.NUMS, flip, self.SOURCES, {"r1:other": "mismatch"}, conf, "r1:mean_choice")[2], [])
        # a count never carries a claim: not as the first ref, not as the only confirmed number (fix check, item 2)
        cc = lambda refs, confirmed, counts=(): report.carried_claim_problems({"C1": refs}, {"r1:other": "mismatch"}, confirmed,
                                                                              "r1:other", counts)
        self.assertTrue(any("first number n_persons is a count" in p for p in cc(["r1:n_persons", "r1:mean_choice"], conf)))
        self.assertTrue(any("not a count" in p for p in cc(["r1:mean_choice", "r1:n_persons"], {"r1:n_persons"})))
        self.assertTrue(any("first number persons is a count" in p for p in cc(["r1:persons", "r1:mean_choice"], conf, {"persons"})))
        self.assertEqual(cc(["r1:mean_choice", "r1:n_persons"], conf), [])
        self.assertEqual([report.is_count(*x) for x in (("n_persons",), ("units_n",), ("h1_n_units",), ("persons", "Number of persons"),
                                                        ("rows", "row count."), ("mean_choice", "mean of choice"), ("n1_effect",))],
                         [True, True, True, True, True, False, False])
        # an untagged number that is not a confirmed key number does not carry a claim
        problems = report.build(both, self.NUMS, claims, self.SOURCES, {"r0:mean_choice": "mismatch"}, set())[2]
        self.assertTrue(any("cites no key number that the blind re-derivation confirmed" in p for p in problems), problems)
        text, used, problems = report.build(ok, self.NUMS, self.CLAIMS, self.SOURCES, {"r1:mean_choice": "mismatch"}, set())
        self.assertIn("0.5 (differs from the re-derivation)", text)
        self.assertTrue(problems)
        app = report.appendix(used, self.CLAIMS, self.SOURCES, {}, [], {}, [], [], "env", tags={"r1:mean_choice": "mismatch"})
        self.assertIn("- mean_choice (run r1): differs from the re-derivation", app)
        self.assertEqual(report.carried_claim_problems({"C1": ["r1:x"]}, {}, set()), [])   # no tags: the rule is off
        line = "Exploratory work under the carried gate (D-037): 1 of 2 key numbers are not confirmed."
        out = report.with_summary_line(ok, line)
        self.assertEqual(report.sections(out)["Summary"].splitlines()[0], f"*{line}*")
        self.assertEqual(report.with_summary_line(ok, ""), ok)
        with self.assertRaises(report.ReportError):
            report.with_summary_line("# T\n\nno sections\n", line)

    def test_rules(self):
        ok = self.draft("The mean was {{num:mean_choice}} {{claim:C1}} as in {{cite:S1}}.")
        text, used, problems = report.build(ok, self.NUMS, self.CLAIMS, self.SOURCES)
        self.assertEqual(problems, [])
        self.assertIn("0.5", text); self.assertIn("[C1]", text); self.assertIn("[S1]", text)
        self.assertEqual(used["numbers"], {"r1:mean_choice": 0.5})
        bad = {"typed number": self.draft("The mean was 0.5 {{claim:C1}}."),
               "no claim marker": self.draft("The mean was {{num:mean_choice}} {{claim:C1}}. This sentence has no claim marker at all."),
               "not registered": self.draft("The mean was {{num:nope}} {{claim:C1}}."),
               "does not exist": self.draft("The mean was {{num:mean_choice}} {{claim:C1}} and {{claim:C9}}."),
               "not a verified source": self.draft("Earlier work agrees {{cite:S7}} {{claim:C1}}."),
               "brace is left": self.draft("The mean was {{num:mean_choice}} {{claim:C1}} {{cite:S9}."),
               "unknown marker": self.draft("The mean was {{num:mean_choice}} {{claim:C1}} {{fig:x}}.")}
        for why, d in bad.items():
            self.assertTrue(any(why in p for p in self.problems(d)), (why, self.problems(d)))

    def test_structure_bypasses_fail(self):
        good = "The mean was {{num:mean_choice}} {{claim:C1}}."
        cases = {"extra section": self.draft(good, extra="\n## Additional results\nThe mean was 0.7.\n"),
                 "second results": self.draft(good).replace("## Question", "## Results\nThe mean was 0.9.\n\n## Question"),
                 "text before summary": self.draft(good, head="# Report\n\nThe mean was 0.8.\n\n"),
                 "subheading": self.draft(good, extra="\n### Note\nx\n"),
                 "setext": self.draft(good, extra="\nFake\n---\n"),
                 "no title": self.draft(good, head="")}
        for name, d in cases.items():
            self.assertTrue(self.problems(d), name)

    def test_digit_link_list_table_and_strength_bypasses_fail(self):
        base = "The mean was {{num:mean_choice}} {{claim:C1}}"
        for name, results in {"full-width": base + " out of １０.", "arabic-indic": base + " of ١٢.",
                              "superscript": base + "².", "half": base + " near ½.", "typed id": base + " as [S9] says.",
                              "link": base + " [x](https://e.org).", "url": base + " see www.e.org.",
                              "list": "- " + base + ".", "table": "| a | b |\n" + base + ".", "strength": base + " and proves it.",
                              "semicolon": base + "; this part has no marker.", "cyrillic": base + " near О.ЗЗ.", "entity": base + " near &half;.",
                              "pipe table": "a | b | c\n" + base + ".", "establish": base + " and these establish it.", "lower start": base + ". then an unmarked clause follows here."}.items():
            self.assertTrue(self.problems(self.draft(results)), name)
        self.assertTrue(self.problems(self.draft(base + ".", method="p = 0.001 was the threshold.")), "method digits")
        for sec, word, typed in (("Question", "q", "q 2024"), ("Data", "version one", "version 1.0")):   # 8.5 U7: all seven are checked
            d = self.draft(base + ".").replace(f"## {sec}\n{word}\n", f"## {sec}\n{typed}\n")
            self.assertTrue(any(f"'{sec}' has a typed number" in p for p in self.problems(d)), sec)
        indented = self.draft(base + ".").replace("## Summary\nIt was found {{claim:C1}}.", "  ## Summary\nThe drug cured 93 of 100 patients.")
        self.assertTrue(any("indented" in p for p in self.problems(indented)), "indented heading")
        self.assertTrue(any("typed number" in p for p in self.problems(indented)), "indented heading hides the summary")
        self.assertEqual(self.problems(self.draft(base + ".").replace("exploratory\n", "an exploratory, not a confirmatory, result.\n")), [])

    def test_numbers_are_tied_to_claims(self):
        other = self.draft("The mean was {{num:r1:other}} {{claim:C1}}.")
        self.assertTrue(any("cited by no current claim" in p or "not cited by a claim" in p for p in self.problems(other)))
        two = {"C1": self.CLAIMS["C1"], "C2": {"id": "C2", "strength": "weak", "number_refs": ["r1:other"]}}
        self.assertTrue(any("C2 does not appear in Results" in p for p in self.problems(self.draft("The mean was {{num:mean_choice}} {{claim:C1}}."), two)))
        cross = self.draft("The mean was {{num:r1:other}} {{claim:C1}}. The other was {{num:mean_choice}} {{claim:C2}}.")
        self.assertTrue(any("same sentence" in p for p in self.problems(cross, two)))

    def test_verified_sources_and_current_claims(self):
        cli.cmd_project(self.con, "r-src", "r-src", "labR", "8-writing", "exploratory", "charter")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('r-src','verify','8-writing','{}','done',0)")
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        for rid in ("vr1", "vr2"):
            self.con.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", (rid, tid, "verifier", 0, "passed", 1))
        good = {"card": "x", "item": "a", "result": "confirmed", "tag": "V", "url": "https://a.org", "quote": "a long enough quote"}
        later = dict(good, url="https://b.org")
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('r-src','verify','8-writing',?, 'vr1','runner',1)",
                         (json.dumps({"checks": [good, later]}),))
        self.assertEqual(len(pack.verified_sources(self.con, "r-src")), 2)
        refuted = dict(later, result="refuted", tag="S")
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('r-src','verify','8-writing',?, 'vr2','runner',2)",
                         (json.dumps({"checks": [refuted]}),))
        self.assertEqual([s["url"] for s in pack.verified_sources(self.con, "r-src").values()], ["https://a.org"])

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

    def test_typed_number_in_data_fails_the_build(self):
        os.environ["FAKE_REPORT"] = "typed_data"   # 8.5 U7: a sample size typed in Data
        self.addCleanup(os.environ.pop, "FAKE_REPORT", None)
        self.to_stage8("r-typed-data")
        for _ in range(3):
            runner.work(self.con, pack, 1, "r-typed-data")
            r = self.con.execute("SELECT u.* FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='r-typed-data' AND t.type='build_report' "
                                 "ORDER BY u.started DESC LIMIT 1").fetchone()
            if r:
                break
        self.assertEqual(r["failure_class"], "check")
        self.assertIn("'Data' has a typed number", r["reason"])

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

    def test_bad_draft_goes_back_to_the_writer(self):
        os.environ["FAKE_REPORT"] = "typed_once"
        self.to_stage8("r-fixloop")
        for _ in range(8):
            if self.proj("r-fixloop")["stage"] != "8-writing":
                break
            runner.work(self.con, pack, 1, "r-fixloop")
        self.assertEqual(self.proj("r-fixloop")["stage"], "9-paper-review")
        inp = json.loads(self.con.execute("SELECT input FROM tasks WHERE project='r-fixloop' AND type='write_report' AND created_by LIKE 'fix loop%'").fetchone()[0])
        self.assertIn("typed number", inp["build_problems"])

    def test_revise_round_runs_to_accept(self):
        self.to_stage8("r-round")
        os.environ["FAKE_TASKS"] = json.dumps({**ALL, "adjudicator": "adj_revise"})
        for _ in range(5):
            if self.con.execute("SELECT 1 FROM tasks WHERE project='r-round' AND created_by LIKE 'adjudicator run %'").fetchone():
                break
            runner.work(self.con, pack, 1, "r-round")
        os.environ["FAKE_TASKS"] = json.dumps(ALL)
        for _ in range(8):
            if self.proj("r-round")["status"] == "reported":
                break
            runner.work(self.con, pack, 1, "r-round")
        self.assertEqual(self.proj("r-round")["status"], "reported")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records WHERE project='r-round' AND kind='report'").fetchone()[0], 2)

    @mock.patch.dict(pack.LIMITS["exploratory"], revise=2)   # the fake writer gives only two distinct drafts
    def test_owner_allow_at_the_review_limit_sends_back(self):
        self.to_stage8("r-lim")
        os.environ["FAKE_TASKS"] = json.dumps({**ALL, "adjudicator": "adj_revise"})
        for _ in range(16):
            if self.proj("r-lim")["status"] == "waiting":
                break
            runner.work(self.con, pack, 1, "r-lim")
        self.assertEqual((self.proj("r-lim")["status"], self.proj("r-lim")["stage"]), ("waiting", "9-paper-review"))
        ip = [r for r in self.con.execute("SELECT * FROM records WHERE project='r-lim' AND kind='interaction_point'")
              if json.loads(r["body"]).get("action") == "revise_limit:9-paper-review"][0]
        cli.main(["answer", str(ip["id"]), json.loads(ip["body"])["options"][0], "--writer", "test"])
        p = self.proj("r-lim")
        self.assertEqual((p["status"], p["stage"]), ("active", "8-writing"))
        t = self.con.execute("SELECT input FROM tasks WHERE project='r-lim' AND type='write_report' AND status='queued'").fetchone()
        self.assertTrue(json.loads(t["input"])["review_findings"])

    def test_gate_8_needs_a_report_of_the_newest_draft(self):
        self.to_stage8("r-g8")
        rec = lambda kind, w="runner": self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) "
                                                         "VALUES('r-g8', ?, '8-writing', '{}', ?, 0)", (kind, w))
        rec("report_draft")
        self.assertTrue(any("newest draft" in m for m in pack.gate_checks(self.con, "r-g8", "8-writing")))
        rec("report"); self.assertEqual(pack.gate_checks(self.con, "r-g8", "8-writing"), [])
        rec("report_draft"); self.assertTrue(pack.gate_checks(self.con, "r-g8", "8-writing"))

    def test_manual_advance_to_reported_queues_the_line_synthesis(self):
        cli.cmd_project(self.con, "labM5-lab", "labM5", "labM5", "0-question", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='labM5-lab'")
        cli.cmd_project(self.con, "r-man", "r-man", "labM5", "9-paper-review", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='r-man'")
        orig = gates.gate_status
        gates.gate_status = lambda con, pk, pid: {"ok": True, "stage": "9-paper-review", "next": "reported", "missing": []}
        try:
            gates.advance(self.con, pack, "r-man")
        finally:
            gates.gate_status = orig
        self.assertTrue(self.con.execute("SELECT 1 FROM tasks WHERE project='labM5-lab' AND type='synthesize_line'").fetchone())

    def test_confirmatory_report_is_refused(self):
        with self.assertRaises(Exception):
            pack.build_report_task({"mode": "confirmatory", "draft": "analysis/report.md"}, TMP)

    def test_confirmatory_stage_11_after(self):
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # confirmatory runs refuse uncommitted factory code (the test tree is dirty)
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)
        self.addCleanup(hold_testkit.lift(self.con))   # the stage 10 rule is tested here, not the confirmatory hold (8.5)
        cli.cmd_project(self.con, "r-after", "r-after", "labR", "11-after", "confirmatory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='r-after'")
        lifecycle.queue_plan(self.con, pack, "r-after", "11-after", "confirmatory")
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, "r-after")[0],)).fetchone()
        # Phase 6: without a stage 10 statement that holds, the after task writes no release record and says so
        self.assertEqual(r["outcome"], "failed", r["reason"])
        self.assertIn("stage 10 statement does not hold", r["reason"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
