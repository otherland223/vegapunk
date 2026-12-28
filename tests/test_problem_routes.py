"""Problem routes: a script that ends on purpose, the same error twice, ordered numbers, missing packages.

Run: python3 -m unittest tests.test_problem_routes  (from the repo root)
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-pr-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "factory" / "core" / "sandbox_lib"))
import factoryplot  # noqa: E402
from factory.core import data, db  # noqa: E402
from factory.packs.research import pack  # noqa: E402

FAIL = "DataError: script analysis/main.py failed (exit 1). Error output (last lines):\n"


CARD = {"happened": "The gate failed.", "question": "which?", "blocks": "Stage 5.", "recommendation": "close it", "reason": "The rule was fixed first.",
        "if_nothing": "The project waits.", "options": [{"choice": "close it", "effect": "A null report.", "then": "plan_again"},
                                                        {"choice": "amend the gate", "effect": "Stages 3 to 5 again.", "then": "back_to_design"}]}


class Routes(unittest.TestCase):
    n = 0

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def make(self, mode="exploratory", stage="5-analysis"):
        Routes.n += 1
        pid = f"pr{Routes.n}"
        self.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?)",
                         (pid, "research", pid, stage, mode, str(TMP / pid), time.time(), "project"))
        return pid

    def fail(self, pid, reason, tt="run_script", inp="{}", after=()):
        """One failed run and the pack's answer; `after` are tasks queued behind it."""
        proj = self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        now = time.time()
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, tt, proj["stage"], inp, now)).lastrowid
        for t, i in after:
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, t, proj["stage"], i, now))
        run = f"r-{pid}-{tid}"
        self.con.execute("INSERT INTO runs(id, task, role, started, outcome, failure_class, reason) VALUES(?,?,?,?,?,?,?)",
                         (run, tid, "runner", now, "failed", "check", reason))
        got = pack.on_check_failure(self.con, proj, self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), reason, run)
        self.con.execute("UPDATE tasks SET status='failed' WHERE id=?", (tid,))
        q = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,)).fetchall()
        return got, [r["type"] for r in q], [json.loads(r["input"]) for r in q]

    def clear(self, pid):
        self.con.execute("UPDATE tasks SET status='done' WHERE project=? AND status='queued'", (pid,))

    def test_a_deliberate_stop_goes_to_the_lab_head_at_once(self):
        got, types, inp = self.fail(self.make(), "DataError: SCRIPT STOP tool: xgboost is not here", after=[("critic", "{}")])
        self.assertEqual((got, types), ("requeued", ["lab_head"]))
        self.assertEqual(inp[0]["after"], "stopped")
        self.assertIn("xgboost", inp[0]["problem"]["text"])

    def test_the_words_in_an_error_text_are_no_stop(self):
        _, types, _ = self.fail(self.make(), FAIL + "ValueError: SCRIPT STOP decision: faked in stderr")
        self.assertEqual(types[0], "analysis_script")

    def test_a_pause_runs_the_same_script_again_and_keeps_the_inputs(self):
        for tt in ("run_script", "run_rederive"):
            got, types, inp = self.fail(self.make(), "DataError: SCRIPT STOP pause: 3 of 9 folds\n[checkpoint a]", tt, '{"x": 1}', [("critic", '{"y": 2}')])
            self.assertEqual((got, types, inp), ("paused", [tt, "critic"], [{"x": 1}, {"y": 2}]))

    def test_pauses_are_bounded_and_need_progress(self):
        pid = self.make()
        with mock.patch.object(pack, "PAUSE_LIMIT", 2):
            for i, want in enumerate(("run_script", "run_script", "lab_head")):
                _, types, _ = self.fail(pid, f"DataError: SCRIPT STOP pause: more\n[checkpoint c{i}]")
                self.assertEqual(types, [want]); self.clear(pid)
        pid = self.make()
        for want in ("run_script", "lab_head"):   # the second pause finished no new unit
            _, types, _ = self.fail(pid, "DataError: SCRIPT STOP pause: more\n[checkpoint c]")
            self.assertEqual(types, [want]); self.clear(pid)

    def test_pauses_cost_no_fix_round_of_another_task(self):
        pid = self.make()
        for i in range(5):
            self.fail(pid, f"DataError: SCRIPT STOP pause: x\n[checkpoint c{i}]", after=[("critic_rederive", "{}"), ("run_rederive", "{}")] if not i else ())
            self.con.execute("UPDATE tasks SET status='done' WHERE project=? AND status='queued' AND type='run_script'", (pid,))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND created_by LIKE 'fix loop %'", (pid,)).fetchone()[0], 0)

    def test_a_split_problem_names_no_member(self):
        pid = self.make(stage="2-data")
        for _ in range(2):
            _, types, inp = self.fail(pid, "DataError: odd member sub-017.csv: 12 units", "split")
            self.assertNotIn("sub-017", json.dumps(inp)); self.clear(pid)
        self.assertEqual(types, ["lab_head"])

    def head(self, pid, out, inp):
        """A lab head run that answers a problem: its check problems, then what it queued."""
        proj = self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        tid = self.con.execute("SELECT id FROM tasks WHERE project=? AND type='lab_head' ORDER BY id DESC", (pid,)).fetchone()[0]
        self.clear(pid)
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        out = {"handoff": "SECRET WORDS", "shortlist": [], "exploratory_approved": [], **out}
        with mock.patch("factory.core.runner.git", return_value=mock.Mock(stdout="")):
            p = pack.check_output(self.con, proj, task, out, str(TMP))
        if not p:
            run = self.con.execute("SELECT r.id FROM runs r JOIN tasks t ON t.id=r.task WHERE t.project=? ORDER BY r.rowid DESC", (pid,)).fetchone()[0]
            pack.plan_next(self.con, proj, task, run, out)
        q = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,)).fetchall()
        return p, [(r["type"], json.loads(r["input"])) for r in q]

    def test_the_lab_head_cannot_end_an_open_problem_in_silence(self):
        for out in ({"status": "continue", "next_tasks": []}, {"status": "done", "next_tasks": [{"type": "verify", "reason": "x"}]},
                    {"status": "continue", "next_tasks": [{"type": "lab_head", "reason": "x"}]}):
            pid = self.make(); self.fail(pid, "DataError: SCRIPT STOP decision: gate")
            self.assertTrue([x for x in self.head(pid, out, None)[0] if "still open" in x], out)
        pid = self.make(); self.fail(pid, "DataError: SCRIPT STOP decision: gate")
        p, q = self.head(pid, {"status": "waiting_for_owner", "owner_question": CARD, "next_tasks": []}, None)
        self.assertEqual((p, q), ([], []))
        b = json.loads(pack.records(self.con, pid, "interaction_point")[-1]["body"])
        self.assertEqual((b["question"], b["problem"]["type"]), ("The gate failed. which?", "run_script"))

    def test_the_route_reaches_the_author_and_the_problem_stays_open(self):
        pid = self.make(); self.fail(pid, "DataError: SCRIPT STOP decision: gate 3")
        p, q = self.head(pid, {"status": "continue", "next_tasks": [{"type": "analysis_script", "reason": "use the marker file"}, {"type": "run_script", "reason": ""}]}, None)
        self.assertEqual((p, [t for t, _ in q]), ([], ["analysis_script", "run_script", "lab_head"]))
        self.assertEqual(q[0][1]["lab_head"], "use the marker file")
        self.assertIn("gate 3", q[0][1]["error"])
        self.assertEqual((q[2][1]["after"], q[2][1]["problem"]["type"]), ("problem_round", "run_script"))

    def test_the_blind_critic_gets_its_own_error_only(self):
        pid = self.make(); self.fail(pid, "DataError: SCRIPT STOP decision: no units", "run_rederive")
        p, q = self.head(pid, {"status": "continue", "next_tasks": [{"type": "critic_rederive", "reason": "the analyst found 0.42"}]}, None)
        self.assertEqual((p, q[0][0]), ([], "critic_rederive"))
        self.assertIn("no units", q[0][1]["error"])
        self.assertNotIn("0.42", json.dumps(q[0][1])); self.assertNotIn("lab_head", q[0][1])

    def test_the_same_error_twice_goes_to_the_lab_head_a_new_one_to_the_author(self):
        pid = self.make()
        _, types, _ = self.fail(pid, FAIL + "ValueError: 5 of 252 windows")
        self.assertEqual(types[0], "analysis_script"); self.clear(pid)
        _, types, _ = self.fail(pid, FAIL + "KeyError: 'rem'")
        self.assertEqual(types[0], "analysis_script"); self.clear(pid)
        _, types, inp = self.fail(pid, FAIL + "KeyError: 'rem'")
        self.assertEqual(types, ["lab_head"])
        self.assertEqual(inp[0]["after"], "same_error")
        pid = self.make(); self.fail(pid, FAIL + "KeyError: 'rem'"); self.clear(pid)
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, created, status) VALUES(?,?,?,?,'done')", (pid, "run_script", "5-analysis", time.time())).lastrowid
        self.con.execute("INSERT INTO runs(id, task, role, started, outcome) VALUES(?,?,?,?,?)", (f"ok-{pid}", tid, "runner", time.time(), "passed"))
        self.assertEqual(self.fail(pid, FAIL + "KeyError: 'rem'")[1][0], "analysis_script")   # a good run in between

    def test_which_errors_are_the_same(self):
        k = pack.error_key
        self.assertEqual(k(FAIL + "ValueError: 5 of 252 windows"), k(FAIL + "ValueError: 7 of 252 windows"))
        self.assertEqual(k("x\nTypeError: <f at 0x7f3a00>"), k("x\nTypeError: <f at 0x7f3b11>"))
        for a, b in (("KeyError: 'S01'", "KeyError: 'S02'"), ("DataError: no auc_h1", "DataError: no auc_h2"),
                     ("OSError: /data/a/x.csv", "OSError: /data/b/x.csv"), ("KeyError: '1'", "KeyError: '2'")):
            self.assertNotEqual(k(FAIL + a), k(FAIL + b))
        self.assertNotEqual(k("record 123", False), k("record 999", False))

    def test_other_routes_stay(self):
        pid = self.make(stage="2-data")
        for _ in range(2):
            self.assertEqual(self.fail(pid, "DataError: export manifest x is not signed by the owner", "fetch")[0], "hold")
        pid = self.make(mode="confirmatory")
        self.assertEqual(self.fail(pid, "DataError: SCRIPT STOP decision: gate")[0], "hold")
        self.assertEqual(self.fail(self.make(), "NotEstimablePrimary: no")[0], "hold")

    def verdict(self, pid, deliver):
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)", (pid, "verdict", "5-analysis", json.dumps(
            {"role": "critic", "verdict": "REVISE", "findings": [{"card": "C", "severity": "major", "issue": "i", "fix": "f", "deliver": deliver}]}), "runner", time.time()))

    def test_ordered_numbers_stay_open_until_a_result_has_them(self):
        pid = self.make(); proj = self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        self.assertEqual(pack.ordered_numbers(self.con, proj, "5-analysis"), [])
        self.verdict(pid, ["grid_seen", "hand ok!"])
        self.assertEqual(pack.ordered_numbers(self.con, proj, "5-analysis"), ["grid_seen", "hand_ok"])
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "result", "5-analysis", json.dumps({"numbers": {"grid_seen": {"value": 3}}}), "runner", time.time()))
        self.assertEqual(pack.ordered_numbers(self.con, proj, "5-analysis"), ["hand_ok"])

    def test_packages_are_checked_against_the_lock(self):
        self.assertEqual(pack.missing_packages(["numpy>=2", "scipy.stats", "json", "PIL", "sklearn", "xgboost==2.1"]), ["sklearn", "xgboost==2.1"])
        self.assertEqual(pack.missing_packages(["python>=3.12", "none", "Standard library", "numpy, scipy", "dateutil", "mpl_toolkits", "numpy>=2,<3"]), [])


class Stop(unittest.TestCase):
    def checked(self, stop=None, rc=0, numbers=None, timed_out=False, **ctx):
        out = Path(tempfile.mkdtemp(dir=TMP))
        if stop is not None:
            (out / "stop.json").write_text(stop)
        (out / "results.json").write_text(json.dumps({"numbers": numbers or {"a": 1}}))
        rep = {"returncode": rc, "stderr": "ValueError: x", "timed_out": timed_out}
        with mock.patch("factory.core.analysis.run", return_value=rep), mock.patch("factory.core.analysis.ckpt_seconds", return_value=1):
            pack._run_checked({"primary": None, **ctx}, Path("x"), "analysis/main.py", {}, out, {}, None, {}, "r", [], "k", TMP / "ck")

    def test_the_runner_reads_the_stop_and_ignores_a_bad_file(self):
        with self.assertRaisesRegex(data.DataError, "^SCRIPT STOP decision: gate 3 failed"):
            self.checked('{"kind": "decision", "reason": "gate 3 failed"}', 75)
        for bad in ("{", "[]", '{"kind": "other", "reason": "x"}', '{"kind": "pause"}'):
            with self.assertRaisesRegex(data.DataError, "failed \\(exit 1\\)"):
                self.checked(bad, 1)

    def test_a_pause_needs_its_checkpoint(self):
        body = '{"kind": "pause", "reason": "3 of 9"}'
        with self.assertRaisesRegex(data.DataError, "^SCRIPT STOP pause: 3 of 9\n.checkpoint \\w+"):
            self.checked(body, 75)
        with mock.patch("factory.core.analysis.drop_ckpt"), self.assertRaisesRegex(data.DataError, "failed \\(exit 75"):
            self.checked(body, 75, timed_out=True)

    def test_an_ordered_number_that_is_missing_fails_the_run(self):
        with self.assertRaisesRegex(data.DataError, "critic ordered \\['hand_ok'\\]"):
            self.checked(deliver=["a", "hand_ok"])

    def test_the_helper_writes_the_file_and_ends(self):
        real = open
        with mock.patch.object(factoryplot, "open", create=True, new=lambda p, *a: real(TMP / "stop.json", *a)), \
                mock.patch.object(factoryplot.os, "makedirs"), self.assertRaises(SystemExit) as e:
            factoryplot.stop("tool", "no mne")
        self.assertEqual(e.exception.code, 75)
        self.assertEqual(pack.script_stop(TMP), {"kind": "tool", "reason": "no mne"})
        with self.assertRaises(ValueError):
            factoryplot.stop("whatever", "x")


if __name__ == "__main__":
    unittest.main()
