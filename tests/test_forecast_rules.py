"""Forecasts that a ledger record answers: only the closed form, never a judgement, and the owner keeps the last word.

Run: python3 -m unittest tests.test_forecast_rules  (from the repo root)
"""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-fr-"))
(TMP / "TEST_STATE").touch()   # its folders are states of tests, also those that a test fills before it opens the ledger
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import db, forecast_rules as R, forecasts, oversight  # noqa: E402

T0 = time.time() - 30 * 86400
S, NOT_REVISE = "T04: the next critic review gives a verdict other than REVISE.", "Resolves yes if the next critic verdict on T04 is not REVISE. Resolves no if it is REVISE."
CLEAN = ("T04: the next critic run raises no major finding.", "Yes if the next critic verdict on T04 lists no finding of severity major or critical.")


class Rules(unittest.TestCase):
    n = 0

    def setUp(self):
        Rules.n += 1
        self.con = db.connect(TMP / f"l{Rules.n}.sqlite")
        for pid, kind, card in (("lab", "lab", None), ("p", "project", "T04"), ("p5", "project", "T05")):
            self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created, kind, card) VALUES(?,?,?,?,?,?,?,?,?,?)",
                             (pid, "research", "labT", pid, "0-question", "exploratory", "/x", T0, kind, card))

    def forecast(self, statement=S, rule=NOT_REVISE, project="p", at=0, deadline=None):
        return self.con.execute("INSERT INTO forecasts(project, statement, probability, resolution_rule, resolver, deadline, created) VALUES(?,?,?,?,?,?,?)",
                                (project, statement, .5, rule, "critic", deadline or time.strftime("%Y-%m-%d", time.localtime(T0 + 9 * 86400)), T0 + at)).lastrowid

    def verdict(self, verdict="ACCEPT", findings=(), project="p", at=100, start=None, stage="0-question", **body):
        run = f"r{self.con.execute('SELECT COUNT(*) FROM runs').fetchone()[0]}"
        t = self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES(?,?,?,?)", (project, "critic", stage, T0)).lastrowid
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (run, t, "critic", T0 + (at - 10 if start is None else start)))
        b = {"role": "critic", "verdict": verdict, "findings": [{"card": c, "severity": s} for c, s in findings], "body_md": "", **body}
        return self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                                (project, "verdict", stage, json.dumps(b), run, "runner", T0 + at)).lastrowid

    def got(self):
        return {a["forecast"]: (a["outcome"], a["record"]) for a in R.plan(self.con)[0]}

    def test_the_next_verdict_answers_and_later_ones_do_not(self):
        f = self.forecast()
        self.assertEqual(self.got(), {})
        self.verdict("ACCEPT", at=-50)                    # before the forecast
        self.verdict("ACCEPT", project="p5", at=50)        # another card
        r = self.verdict("REVISE", [("T04", "major")])
        self.verdict("ACCEPT", at=200)
        self.assertEqual(self.got(), {f: (0, r)})

    def test_only_the_closed_form_is_read(self):
        yes = "Yes if the next critic verdict on T04 "
        for st, rule in (("T04: the next critic run raises no new major finding.", CLEAN[1]),
                         ("T04: the next critic run raises no major finding on the baseline.", CLEAN[1]),
                         (S, yes + "is not REVISE on the card itself."), (CLEAN[0], yes + "lists no finding of severity major or critical about leakage."),
                         (CLEAN[0], yes + "lists no major finding apart from Gate 1."), (S, "Yes if the next critic verdict on T05 is not REVISE."),
                         ("T04: the next stage 1 critic review returns ACCEPT.", "Yes if the next critic verdict on T04 at stage 2 is ACCEPT."),
                         (S, "Yes if the critic is content."), ("T04: a novelty search finds no prior work.", "Yes if the panel finds none.")):
            self.assertIsNone(R.parse(st, rule), (st, rule))
        self.assertEqual(R.parse(S, NOT_REVISE), {"rule": "not_revise", "card": "T04", "stage": None, "severities": ["critical", "major"],
                                                      "says": ("not_revise", ["critical", "major"]), "no": "revise"})
        self.assertEqual(R.parse("T04: the next stage 2 critic review returns ACCEPT.", "Yes if the next critic verdict on T04 at stage 2 is ACCEPT.")["stage"], 2)

    def test_when_in_doubt_it_does_not_resolve(self):
        day = 86400
        for make in (lambda: self.verdict(at=100, start=-5),                                        # its run began before the forecast
                     lambda: self.verdict(at=12 * day),                                             # after the deadline
                     lambda: self.verdict(amendment=True), lambda: self.verdict("REVISE", [("all", "major")]),
                     lambda: self.verdict(findings=[("T04", "major")]),                            # ACCEPT with a serious finding
                     lambda: self.verdict(project="lab", body_md="T04 is fine")):                   # the lab reviewed it first
            self.setUp()
            self.forecast(rule="Yes if the next critic verdict on T04 is ACCEPT.", statement="T04: the next critic review returns ACCEPT.")
            make(); self.verdict(at=13 * day)
            self.assertEqual(self.got(), {})
            self.assertNotEqual(R.plan(self.con)[1][0]["why"], "needs judgement")   # the owner sees the reason
        self.setUp()
        self.forecast(); self.forecast(at=5); self.verdict()   # asked twice: two different "next" verdicts
        self.assertEqual(self.got(), {})

    ACC = "T04: the next critic review returns ACCEPT."
    LOOSE = "T04: the next critic review returns ACCEPT (accept or minor-only)."

    def on(self, statement, rule, verdict, *severities):
        """The outcome for one forecast and one verdict with these findings on the card, or None if it stays with the owner."""
        self.setUp()
        f = self.forecast(statement, "Yes if the next critic verdict on T04 " + rule); self.verdict(verdict, [("T04", s) for s in severities])
        return self.got().get(f, (None,))[0]

    def test_a_reject_is_never_a_yes(self):
        either = "is ACCEPT, or REVISE with zero findings of severity major or critical."
        for st, rule, sev, want in ((self.LOOSE, either, "minor", None), (self.LOOSE, either, "major", 0), (S, "is not REVISE.", "major", None),
                                    (S, "is not REVISE. Resolves no if REVISE or REJECT.", "major", None), (self.ACC, "is ACCEPT.", "minor", 0),
                                    (self.ACC, "is ACCEPT; no if REVISE or REJECT.", "major", 0), (self.ACC, "is ACCEPT; no if REVISE.", "major", None),
                                    (CLEAN[0], "lists no finding of severity major or critical.", "minor", None),
                                    (CLEAN[0], "lists no finding of severity major or critical.", "major", 0)):
            self.assertEqual(self.on(st, rule, "REJECT", sev), want, (st, rule, sev))
        self.assertEqual(self.on(self.LOOSE, either, "REVISE", "minor"), 1)

    def test_the_end_of_a_rule_is_read(self):
        clean = "lists no finding of severity major or critical"
        for st, rule in ((S, "is not REVISE. Resolves no if REVISE or REJECT."), (CLEAN[0], clean + "; no if REVISE."), (CLEAN[0], clean + "; no if REVISE or REJECT.")):
            self.assertIsNone(R.parse(st, "Yes if the next critic verdict on T04 " + rule), rule)   # the two halves contradict each other
        self.assertEqual(self.on(CLEAN[0], clean + "; no otherwise.", "REVISE", "minor"), 1)
        self.assertEqual(self.on(S, "is not REVISE. Resolves no if it is REVISE.", "REVISE", "major"), 0)

    def test_statement_and_rule_must_give_the_same_answer(self):
        clean = "lists no finding of severity major or critical."
        self.assertIsNone(self.on(self.ACC, clean, "REVISE", "minor"))      # the statement says no, the rule yes
        self.assertIsNone(self.on(self.ACC, clean, "ACCEPT", "major"))
        self.assertEqual(self.on(self.ACC, clean, "ACCEPT"), 1)             # both say yes
        self.assertEqual(self.on(self.ACC, clean, "REVISE", "major"), 0)    # both say no
        self.assertIsNone(self.on(CLEAN[0], "is ACCEPT.", "REVISE", "minor"))
        self.assertIsNone(self.on(CLEAN[0], clean, "REVISE", "critical"))   # the statement speaks only of major findings

    def test_a_lab_verdict_counts_only_for_the_card_it_names(self):
        f = self.forecast(*CLEAN, project="lab")
        self.verdict("REVISE", [("T05", "major")], project="lab")
        self.assertEqual(self.got(), {})
        self.setUp()
        f = self.forecast(*CLEAN, project="lab")
        r = self.verdict("REVISE", [("T05", "major"), ("T04 (Power)", "minor")], project="lab")
        self.assertEqual(self.got(), {f: (1, r)})
        self.setUp()
        self.forecast(*CLEAN, project="lab"); self.verdict("REVISE", [("T03-T06", "major")], project="lab", body_md="T04")
        self.assertEqual(self.got(), {})   # a range of cards

    def test_it_writes_its_own_name_and_the_owner_can_correct_it(self):
        f, r = self.forecast(), self.verdict()
        other = self.forecast("T04: something else.", "The owner decides.")
        self.assertEqual([a["forecast"] for a in R.resolve_all(self.con)], [f])
        self.assertEqual(R.resolve_all(self.con), [])   # once
        row = self.con.execute("SELECT * FROM forecast_resolutions").fetchall()
        self.assertEqual([(x["forecast"], x["outcome"], x["resolver"]) for x in row], [(f, 1, R.WRITER)])
        self.assertEqual({k: v for k, v in json.loads(row[0]["note"]).items() if k != "correct"}, {"source": f"record {r}", "rule": "not_revise"})
        with mock.patch.dict(os.environ):
            for k in ("CLAUDECODE", "FACTORY_RUN_ID"):
                os.environ.pop(k, None)
            self.assertEqual(forecasts.resolve(self.con, f, "0", "my reading")["status"], "refused")
            self.assertEqual(forecasts.resolve(self.con, f, "0", "my reading", correct="the review was withdrawn")["status"], "applied")
            self.assertEqual(forecasts.resolve(self.con, other, "1", "seen")["status"], "applied")
        self.assertEqual(R.resolve_all(self.con), [])   # never over an owner's answer
        self.assertEqual([q["resolution"]["outcome"] for q in forecasts.questions(self.con).values()], [0, 1])

    def test_no_agent_can_make_it_write(self):
        self.forecast(); self.verdict()
        for k in ("FACTORY_RUN_ID", "CLAUDECODE"):
            with mock.patch.dict(os.environ, {k: "x"}):
                self.assertEqual(oversight.forecast_step(self.con)[0], "skipped")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM forecast_resolutions").fetchone()[0], 0)
        with mock.patch.dict(os.environ):
            for k in ("CLAUDECODE", "FACTORY_RUN_ID"):
                os.environ.pop(k, None)
            self.assertEqual(oversight.forecast_step(self.con), ("ok", "1 forecasts resolved from ledger records"))

    def test_the_command_reads_only_unless_asked(self):
        st = TMP / "cli"; st.mkdir(exist_ok=True)
        self.con = db.connect(st / "ledger.sqlite")
        self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created, kind, card) VALUES('p','research','labT','p','0-question','exploratory','/x',0,'project','T04')")
        f = self.forecast(); self.verdict(); due = self.forecast("T04: hard to say.", "The owner decides.")

        def run(*a, **env):
            e = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "FACTORY_RUN_ID")} | {"FACTORY_STATE": str(st)} | env
            return subprocess.run([str(ROOT / "bin" / "factory"), "forecasts", *a], capture_output=True, text=True, env=e)
        n = lambda: self.con.execute("SELECT COUNT(*) FROM forecast_resolutions").fetchone()[0]
        text = run().stdout
        self.assertIn(f"- forecast {f} (p): 1", text)
        self.assertIn(f"- {due} (p, ", text)
        self.assertEqual((n(), run("--apply", CLAUDECODE="1").returncode, n()), (0, 1, 0))
        self.assertIn("Resolved 1", run("--apply").stdout)
        self.assertEqual(n(), 1)


if __name__ == "__main__":
    unittest.main()
