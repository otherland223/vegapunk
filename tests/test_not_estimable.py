"""Not estimable numbers: a planned number the data cannot estimate (too few rows, zero variance, k = 0) is a status,
not an error and not a sentinel. factoryplot writes NaN or None as {"value": null, "not_estimable": true}, the runner
reads it (and a bare NaN or null from older scripts), compares it, registers it as NULL and renders it as words.

Run: python3 -m unittest tests.test_not_estimable  (from the repo root)
"""
import builtins, json, os, sqlite3, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-ne-"))
(TMP / "TEST_STATE").touch()   # its folders are states of tests, also those that a test fills before it opens the ledger
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "factory" / "core" / "sandbox_lib"))
import factoryplot  # noqa: E402
from factory.core import analysis, db, report  # noqa: E402
from factory.packs.research import pack  # noqa: E402

NE = {"value": None, "not_estimable": True}


def write(out, numbers_text):
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text('{"numbers": %s}' % numbers_text)
    return out


class Helper(unittest.TestCase):
    def run_results(self, numbers, **kw):
        out = TMP / f"helper-{self.id().rsplit('.', 1)[-1]}"
        real_open, real_makedirs = builtins.open, os.makedirs
        to_tmp = lambda p: str(out / os.path.relpath(p, "/out")) if str(p).startswith("/out") else p
        with mock.patch.object(factoryplot, "open", create=True, new=lambda p, *a, **k: real_open(to_tmp(p), *a, **k)), \
                mock.patch.object(factoryplot.os, "makedirs", new=lambda p, **k: real_makedirs(to_tmp(p), **k)):
            factoryplot.results(numbers, **kw)
        return out, json.loads((out / "results.json").read_text())

    def test_nan_and_none_are_written_as_not_estimable(self):
        out, res = self.run_results({"a": float("nan"), "b": None, "c": 0.42, "d": {"value": float("nan"), "tolerance": 0.1}, "t": 1.5},
                                    measurements=["t"])
        n = res["numbers"]
        self.assertEqual(n["a"], NE)
        self.assertEqual(n["b"], NE)
        self.assertEqual(n["c"], 0.42)
        self.assertEqual(n["d"], {"value": None, "tolerance": 0.1, "not_estimable": True})
        self.assertEqual(n["t"], {"value": 1.5, "measurement": True})   # the measurement handling stays
        self.assertNotIn("NaN", (out / "results.json").read_text())       # strict JSON, no NaN token
        numbers, _, _ = analysis.read_results(out)
        self.assertEqual(numbers["a"], NE)
        self.assertEqual(numbers["d"], NE)
        self.assertEqual(numbers["c"], {"value": 0.42})

    def test_a_not_estimable_measurement_keeps_its_flag(self):
        _, res = self.run_results({"t": None, "x": 1}, measurements=["t"])
        self.assertEqual(res["numbers"]["t"], {"value": None, "not_estimable": True, "measurement": True})

    def test_infinity_is_an_error(self):
        for bad in (float("inf"), float("-inf"), {"value": float("inf")}):
            with self.assertRaisesRegex(ValueError, "infinite"):
                self.run_results({"x": bad})


class Reader(unittest.TestCase):
    def out(self):
        return TMP / f"read-{self.id().rsplit('.', 1)[-1]}"

    def test_accepts_the_flag_a_bare_nan_and_null(self):
        out = write(self.out(), '{"a": {"value": null, "not_estimable": true}, "b": NaN, "c": null, "d": {"value": NaN}, "e": 3}')
        numbers, _, _ = analysis.read_results(out)
        for k in "abcd":
            self.assertEqual(numbers[k], NE, k)
        self.assertEqual(numbers["e"], {"value": 3.0})

    def test_every_number_not_estimable_is_still_valid(self):
        numbers, _, _ = analysis.read_results(write(self.out(), '{"a": null}'))
        self.assertEqual(numbers, {"a": NE})

    def test_rejects_infinity_non_numbers_and_contradictions(self):
        for i, text in enumerate(('{"a": Infinity}', '{"a": -Infinity}', '{"a": "0.4"}', '{"a": true}', '{"a": [1]}',
                                  '{"a": {"value": 0.4, "not_estimable": true}}', '{"a": {"tolerance": 1}}')):
            with self.assertRaises(analysis.AnalysisError, msg=text):
                analysis.read_results(write(self.out() / str(i), text))

    def test_no_number_is_still_an_error(self):
        with self.assertRaisesRegex(analysis.AnalysisError, "names no number"):
            analysis.read_results(write(self.out(), "{}"))

    def test_a_figure_needs_a_finite_inferential_n(self):
        out = write(self.out(), '{"n_units": null}')
        (out / "figures").mkdir()
        (out / "figures" / "f.png").write_bytes(b"png")
        (out / "figures" / "f.json").write_text(json.dumps({"name": "f", "labels": [], "n_plotted": 3, "n_inferential": "n_units"}))
        with self.assertRaisesRegex(analysis.AnalysisError, "not estimable"):
            analysis.read_results(out)


class Compare(unittest.TestCase):
    def test_rules(self):
        claimed = {"both": NE, "left": NE, "right": {"value": 0.42}, "num": {"value": 1.5}}
        derived = {"both": NE, "left": {"value": 0.42}, "right": NE, "num": {"value": 1.5}}
        rows = {r["name"]: r for r in analysis.compare(claimed, derived)}
        self.assertTrue(rows["both"]["match"])
        self.assertEqual(rows["both"]["rule"], "not estimable")
        self.assertFalse(rows["left"]["match"])
        self.assertEqual(rows["left"]["why"], "not estimable vs 0.42")
        self.assertFalse(rows["right"]["match"])
        self.assertEqual(rows["right"]["why"], "0.42 vs not estimable")
        self.assertTrue(rows["num"]["match"])

    def test_a_ledger_null_compares_as_not_estimable(self):
        rows = analysis.compare({"x": {"value": None}}, {"x": NE}, rel=analysis.REPRODUCE_REL)   # reproduce reads the registry
        self.assertTrue(rows[0]["match"])

    def test_one_sided_not_estimable_is_a_mismatch_tag(self):
        body = {"comparison": analysis.compare({"a": NE, "b": {"value": 1.0}}, {"a": {"value": 2.0}})}
        tags = {t["name"]: t["status"] for t in pack.rederivation_tags(body, {"a", "b"})}
        self.assertEqual(tags, {"a": "mismatch", "b": "not re-derived"})


# ---------- run check, claims and send back ----------
ENV = {"lock_sha": "l", "python": "p", "bwrap": "b"}
REP = {"returncode": 0, "stdout": "", "stderr": "", "seconds": 1.0, "ckpt_files_at_start": 0}


def run_checked(ctx, numbers, required):
    """pack._run_checked with the sandbox replaced: only the checks after the run are real."""
    with mock.patch.object(analysis, "run", return_value=dict(REP)), mock.patch.object(analysis, "ckpt_seconds", return_value=1.0), \
            mock.patch.object(analysis, "read_results", return_value=(numbers, [], {})), \
            mock.patch.object(analysis, "store", return_value=TMP / "store"), mock.patch.object(analysis, "sha_file", return_value="s"):
        return pack._run_checked({"grants": [], **ctx}, TMP / "s.py", "analysis/s.py", {}, TMP / "o", ENV, None, {}, "run1",
                                 required, "k", TMP / "ck" / "k")


class RunCheck(unittest.TestCase):
    def test_m1_a_context_without_primary_fails_closed(self):
        with self.assertRaisesRegex(Exception, "older runner"):
            run_checked({}, {"a": {"value": 1.0}}, ["a"])

    def test_m1_no_declared_primary_and_a_not_estimable_secondary_pass(self):
        r = run_checked({"primary": None}, {"a": {"value": 1.0}, "b": NE}, ["a", "b"])
        self.assertEqual(r["numbers"]["b"], NE)

    def test_m1_a_not_estimable_primary_fails_with_the_marker(self):
        with self.assertRaisesRegex(Exception, r"^NotEstimablePrimary: .*primary number b"):
            run_checked({"primary": "b"}, {"a": {"value": 1.0}, "b": NE}, ["a", "b"])

    def test_m4_sentinels_on_key_numbers(self):
        for v in (-999999.0, -999.0, -9999.0):
            with self.assertRaisesRegex(Exception, "sentinel"):
                run_checked({"primary": None}, {"a": {"value": v}}, ["a"])
        for v in (999.0, -999.5, -998.0):
            run_checked({"primary": None}, {"a": {"value": v}}, ["a"])
        run_checked({"primary": None}, {"a": {"value": 1.0}, "other": {"value": -999.0}}, ["a"])   # not a key number

    def test_m4_the_reader_still_accepts_a_sentinel(self):
        numbers, _, _ = analysis.read_results(write(TMP / "read-sentinel", '{"a": -999}'))
        self.assertEqual(numbers["a"], {"value": -999.0})


class Simulation(unittest.TestCase):
    def results(self, planned=None, null=None):
        rep = {"id": "rep", "seed": 1, "scenario": "planned"}
        items = [({"id": "p1", "seed": 1, "scenario": "planned"}, planned or {"decision": 1.0, "est": 0.4, "sec": 1.0}, None),
                 ({"id": "n1", "seed": 2, "scenario": "null"}, null or {"decision": 0.0, "est": 0.0, "sec": 1.0}, None),
                 (rep, planned or {"decision": 1.0, "est": 0.4, "sec": 1.0}, None)]
        return items, rep

    def problems(self, **kw):
        items, rep = self.results(**kw)
        return pack.sim_problems(items, ["decision", "est", "sec"], "est", 1, 0.05, 0.0, rep)[0]

    def test_m3_a_not_estimable_decision_or_primary_is_an_error(self):
        self.assertEqual(self.problems(), [])
        p = self.problems(null={"decision": None, "est": 0.0, "sec": 1.0})
        self.assertTrue(any("not estimable primary or decision in 1 of 3" in x for x in p), p)
        p = self.problems(planned={"decision": 1.0, "est": None, "sec": 1.0})
        self.assertTrue(any("not estimable primary or decision in 2 of 3" in x for x in p), p)

    def test_m3_a_not_estimable_secondary_is_allowed(self):
        self.assertEqual(self.problems(planned={"decision": 1.0, "est": 0.4, "sec": None}), [])


class Project(unittest.TestCase):
    """A small exploratory project in the test ledger: a plan with a primary and a main result with a not estimable number."""
    n = 0

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def make(self, primary="a", values=None, plan_primary=True):
        Project.n += 1
        pid = f"ne{Project.n}"
        now = time.time()
        self.con.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?)",
                         (pid, "research", pid, "5-analysis", "exploratory", str(TMP / pid), now, "project"))
        plan = {"numbers": [{"name": "a", "meaning": "estimate"}, {"name": "b", "meaning": "interaction"},
                            {"name": "n_units", "meaning": "Number of units"}]}
        if plan_primary:
            plan["primary"] = primary
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "plan", "3-design", json.dumps(plan), "runner", now))
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES(?,?,?,?)", (pid, "run_script", "5-analysis", now)).lastrowid
        run = f"r-{pid}"
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (run, tid, "runner", now))
        vals = values or {"a": 0.5, "b": None, "n_units": 40.0}
        out = {"script": "analysis/main.py", "script_sha": "s", "env": ENV, "input_hashes": {}, "mounts": [], "figures": [], "files": {},
               "store": "x", "seconds": 1.0, "source": "analysis", "handoff": "ran",
               "numbers": {k: ({"value": None, "not_estimable": True} if v is None else {"value": v}) for k, v in vals.items()}}
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        pack.ingest(self.con, self.proj(pid), task, run, out)   # the real registration path
        return pid, run, task

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def test_m8_registration_stores_null_and_the_report_says_not_estimable(self):
        pid, run, _ = self.make()
        self.assertIsNone(self.con.execute("SELECT value FROM numbers WHERE run=? AND name='b'", (run,)).fetchone()[0])
        self.assertEqual(json.loads(pack.main_result(self.con, pid)["body"])["numbers"]["b"], NE)
        ctx = pack.report_context(self.con, self.proj(pid))
        self.assertIsNone(ctx["numbers"]["b"][1])
        self.assertIsNone(ctx["numbers"][f"{run}:b"])
        self.assertEqual(report.fmt(ctx["numbers"]["b"][1]), "not estimable")

    def test_m8_confirmed_keys_leave_out_a_both_not_estimable_row(self):
        pid, run, _ = self.make()
        comp = analysis.compare({"a": {"value": 0.5}, "b": NE}, {"a": {"value": 0.5}, "b": NE})
        self.assertTrue(all(x["match"] for x in comp))
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "rederivation", "5-analysis", json.dumps({"comparison": comp, "result_run": run}), "runner", time.time()))
        self.assertEqual(pack.confirmed_keys(self.con, pid), {f"{run}:a"})

    def test_m2_a_not_estimable_primary_goes_to_the_owner(self):
        pid, run, task = self.make()
        reason = "NotEstimablePrimary: the plan's primary number a is not estimable on this data."
        self.assertEqual(pack.on_check_failure(self.con, self.proj(pid), task, reason, run), "hold")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND created_by LIKE 'fix loop %'", (pid,)).fetchone()[0], 0)
        pts = [json.loads(r["body"]) for r in pack.records(self.con, pid, "interaction_point")]
        self.assertEqual(len(pts), 1)
        self.assertEqual(pts[0]["options"], ["change the plan", "stop the project"])
        self.assertTrue(pts[0]["blocking"])
        self.assertEqual(pts[0]["default"], "stop the project")
        pid2, run2, task2 = self.make()
        self.assertEqual(pack.on_check_failure(self.con, self.proj(pid2), task2, "script analysis/main.py failed (exit 1)", run2), "requeued")
        self.assertFalse(pack.records(self.con, pid2, "interaction_point"))

    def test_m6_plan_primary_refuses_a_not_estimable_number(self):
        pid, _, _ = self.make(plan_primary=False)
        with self.assertRaisesRegex(ValueError, "not estimable"):
            pack.set_plan_primary(self.con, pid, "b", "the main estimate", "owner")
        self.assertTrue(pack.set_plan_primary(self.con, pid, "a", "the main estimate", "owner"))

    def test_m6_the_carried_gate_refuses_a_not_estimable_primary(self):
        pid, run, _ = self.make(primary="b")
        comp = analysis.compare({"a": {"value": 0.5}, "b": NE}, {"a": {"value": 0.5}, "b": NE})
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "rederivation", "5-analysis", json.dumps({"comparison": comp, "result_run": run}), "runner", time.time()))
        missing = pack.carried_missing(self.con, pid, "5-analysis", "rederivation")
        self.assertTrue(any("b is not estimable in the main result" in m for m in missing), missing)

    def interpret_problems(self, pid, refs):
        task = {"type": "interpret", "input": "{}", "id": 0, "stage": "6-claims"}
        out = {"claims": [{"id": "C1", "number_refs": refs, "evidence_class": "DATA"}]}
        with mock.patch("factory.core.sandbox.git_text", return_value=""):
            p = pack.check_output(self.con, self.proj(pid), task, out, str(TMP))
        return [x for x in p if "not estimable" in x]

    def test_m5_interpret_claim_rule_does_not_depend_on_order(self):
        pid, _, _ = self.make()
        self.assertTrue(self.interpret_problems(pid, ["n_units", "b"]))
        self.assertTrue(self.interpret_problems(pid, ["b", "a"]))
        self.assertEqual(self.interpret_problems(pid, ["a", "b"]), [])

    def test_m8_confirm_run_logs_a_not_estimable_primary(self):
        pid, _, _ = self.make()
        out = TMP / "confirm-out"
        ctx = {"project": pid, "script": pack.MAIN_PY, "grants": [{"id": "ds", "key": "k", "part": "confirm"}], "required": ["a", "b"],
               "primary": "b"}
        sha = "f" * 64
        with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "rc1"}), \
                mock.patch("factory.core.data.release_confirm", return_value=str(TMP)), \
                mock.patch("factory.core.data.log_access"), \
                mock.patch.object(pack, "signed_base", return_value={"files": {pack.MAIN_PY: sha}}), \
                mock.patch.object(pack, "signed_chain", return_value=({pack.MAIN_PY: sha, pack.VOCAB: sha}, [], None)), \
                mock.patch.object(pack, "confirm_copies", return_value={pack.MAIN_PY: (TMP / "m.py", sha), pack.VOCAB: (TMP / "v.csv", sha)}), \
                mock.patch.object(pack, "mount_role", return_value="primary"), \
                mock.patch.object(analysis, "ensure_env", return_value={**ENV, "python": analysis.PYTHON_PIN}), \
                mock.patch.object(analysis, "harness_call", return_value=(dict(REP), out, None)), \
                mock.patch.object(analysis, "read_results", return_value=({"a": {"value": 1.0}, "b": NE}, [], {})):
            with self.assertRaisesRegex(Exception, "NotEstimablePrimary"):
                pack._confirm_run(ctx, str(TMP), "run_script")
        ev = [json.loads(r[0]) for r in self.con.execute("SELECT body FROM events WHERE project=? AND kind='confirm_run_failed'", (pid,))]
        self.assertEqual([(e["run"], e["error_class"]) for e in ev], [("rc1", "NotEstimablePrimary")])
        with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "rc2"}), self.assertRaisesRegex(Exception, "older runner"):
            pack._confirm_run({k: v for k, v in ctx.items() if k != "primary"}, str(TMP), "run_script")   # fail closed, before any mount


class Report(unittest.TestCase):
    NUMS = {"est": ("r1", 0.5), "r1:est": 0.5, "r1:inter": None, "inter": ("r1", None)}
    SOURCES = {}

    def draft(self, results):
        return ("# Report\n\n## Summary\nIt was found {{claim:C1}}.\n\n## Question\nq\n\n## Data\nd\n\n## Method\nm\n\n"
                "## Results\n" + results + "\n\n## Limitations\nl\n\n## Discussion\nexploratory\n")

    def test_renders_as_words_after_an_estimated_number(self):
        claims = {"C1": {"id": "C1", "strength": "weak", "number_refs": ["r1:est", "r1:inter"]}}
        text, used, problems = report.build(self.draft("The mean was {{num:est}} and the interaction {{num:inter}} {{claim:C1}}."),
                                            self.NUMS, claims, self.SOURCES)
        self.assertEqual(problems, [])
        self.assertIn("The mean was 0.5 and the interaction not estimable [C1]", text)
        self.assertIn("| inter | not estimable | r1 |", report.appendix(used, claims, {}, {}, [], {}, [], [], ""))

    def test_a_claim_never_rests_on_a_not_estimable_number(self):
        claims = {"C1": {"id": "C1", "strength": "weak", "number_refs": ["r1:inter", "r1:est"]}}
        _, _, problems = report.build(self.draft("The interaction was {{num:inter}} {{claim:C1}}."), self.NUMS, claims, self.SOURCES)
        self.assertTrue(any("first number inter is not estimable" in p for p in problems), problems)

    def test_m5_the_claim_rule_does_not_depend_on_order(self):
        nums = {**self.NUMS, "r1:n_units": 40.0, "n_units": ("r1", 40.0)}
        def ne_problems(refs, text):
            claims = {"C1": {"id": "C1", "strength": "weak", "number_refs": refs}}
            return [p for p in report.build(self.draft(text), nums, claims, self.SOURCES)[2] if "not estimable" in p]
        self.assertTrue(ne_problems(["r1:n_units", "r1:inter"], "With {{num:n_units}} units {{num:inter}} {{claim:C1}}."))
        self.assertTrue(ne_problems(["r1:inter", "r1:est"], "It was {{num:inter}} and {{num:est}} {{claim:C1}}."))
        self.assertEqual(ne_problems(["r1:est", "r1:inter"], "It was {{num:est}} and {{num:inter}} {{claim:C1}}."), [])


class Ledger(unittest.TestCase):
    OLD = """
CREATE TABLE numbers(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, run TEXT NOT NULL, name TEXT NOT NULL, value REAL NOT NULL, tolerance REAL,
  script_sha TEXT, env_sha TEXT, inputs TEXT, created REAL NOT NULL);
CREATE TRIGGER numbers_no_update BEFORE UPDATE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
CREATE TRIGGER numbers_no_delete BEFORE DELETE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
INSERT INTO numbers(id, project, run, name, value, tolerance, created) VALUES(7, 'p', 'r', 'x', 0.25, 0.1, 1.0);
INSERT INTO numbers(id, project, run, name, value, tolerance, created) VALUES(8, 'p', 'r', 'z', 3.0, NULL, 1.0);
"""

    def test_an_open_reader_does_not_block_the_migration(self):
        path = TMP / "old-reader.db"
        con = sqlite3.connect(path)
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(self.OLD)
        con.commit()
        reader = sqlite3.connect(path)
        reader.execute("BEGIN")
        cur = reader.execute("SELECT * FROM numbers")
        cur.fetchone()   # an open read on numbers during connect()
        new = db.connect(path)
        self.assertFalse(any(r[1] == "value" and r[3] for r in new.execute("PRAGMA table_info(numbers)")))
        self.assertEqual(new.execute("SELECT COUNT(*) FROM numbers").fetchone()[0], 2)
        reader.rollback()
        reader.close()
        con.close()

    def test_an_old_ledger_gets_a_nullable_value_and_keeps_rows_and_triggers(self):
        path = TMP / "old.db"
        con = sqlite3.connect(path)
        con.executescript("""
CREATE TABLE numbers(
  id INTEGER PRIMARY KEY, project TEXT NOT NULL, run TEXT NOT NULL, name TEXT NOT NULL, value REAL NOT NULL, tolerance REAL,
  script_sha TEXT, env_sha TEXT, inputs TEXT, created REAL NOT NULL);
CREATE TRIGGER numbers_no_update BEFORE UPDATE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
CREATE TRIGGER numbers_no_delete BEFORE DELETE ON numbers BEGIN SELECT RAISE(ABORT, 'the numbers registry is append-only'); END;
INSERT INTO numbers(id, project, run, name, value, tolerance, created) VALUES(7, 'p', 'r', 'x', 0.25, 0.1, 1.0);
""")
        con.commit()
        con.close()
        con = db.connect(path)
        ev = con.execute("SELECT body FROM events WHERE kind='migration'").fetchall()
        self.assertEqual([json.loads(e[0]) for e in ev], [{"name": "numbers_value_nullable", "rows": 1}])
        self.assertFalse(any(r[1] == "value" and r[3] for r in con.execute("PRAGMA table_info(numbers)")))
        self.assertEqual(tuple(con.execute("SELECT id, name, value, tolerance FROM numbers").fetchone()), (7, "x", 0.25, 0.1))
        con.execute("INSERT INTO numbers(project, run, name, value, created) VALUES('p', 'r', 'y', NULL, 2.0)")
        with self.assertRaisesRegex(sqlite3.DatabaseError, "append-only"):
            con.execute("UPDATE numbers SET value=1 WHERE id=7")
        with self.assertRaisesRegex(sqlite3.DatabaseError, "append-only"):
            con.execute("DELETE FROM numbers WHERE id=7")
        con.close()
        con = db.connect(path)   # a second connect leaves the table alone
        self.assertEqual(con.execute("SELECT COUNT(*) FROM numbers").fetchone()[0], 2)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM events WHERE kind='migration'").fetchone()[0], 1)

    def test_a_new_ledger_takes_null(self):
        con = db.connect(TMP / "new.db")
        con.execute("INSERT INTO numbers(project, run, name, value, created) VALUES('p', 'r', 'y', NULL, 2.0)")
        self.assertIsNone(con.execute("SELECT value FROM numbers").fetchone()[0])


if __name__ == "__main__":
    unittest.main()
