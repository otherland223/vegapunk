"""The analysis path.

A fake script runs in the sandbox, its numbers become claims, the critic's blind re-derivation matches,
a mismatch keeps the gate closed, `factory reproduce` gives the same numbers, and a script that writes
outside /out fails. Seeded mechanical faults (5 of 5 caught by scripts): write outside /out, an unknown
figure label, plotted n differs from inferential n, a claim citing an unregistered number, a read of the
confirmation part, plus a closed network.
The sandbox venv here is built from an empty lock (the test scripts use the standard library only).
Run: python3 -m unittest tests.test_phase3  (from the repo root)
"""
import json, os, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-p3-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import analysis, data, db, gates, lifecycle, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)   # also for the runner-task subprocesses
pack.ANALYSIS_LOCK = EMPTY_LOCK
FULL = {"analysis_plan": "plan_ok", "critic": "critic_ok", "analysis_script": "script_ok", "critic_rederive": "rederive_ok",
        "interpret": "interpret_ok", "converge": "converge_ok"}


def make_split(con, pid, key):
    """A split dataset in the store and its runner records, as the data path leaves them."""
    root = data.store_dir(key)
    if not root.exists():
        for part, rng in (("explore", range(0, 60)), ("confirm", range(60, 100))):
            d = root / "split" / part
            d.mkdir(parents=True)
            (d / "data.tab").write_text("pid\tage\tchoice\n" + "".join(f"p{i:03d}\t{20 + i % 40}\t{i % 2}\n" for i in rng))
        (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": key, "files": []}))
        data.make_read_only(root)
    con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "split", "2-data", "{}", "done", 0))
    tid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    rid = f"split-{pid}"
    con.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", (rid, tid, "runner", 0, "passed", 1))
    con.execute("INSERT OR IGNORE INTO datasets(key, host, record, version, licence, project, run, created) VALUES(?,?,?,?,?,?,?,?)",
                (key, "test", key, "1", "CC0-1.0", pid, rid, time.time()))
    con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                (pid, "split", "2-data", json.dumps({"id": "toy", "key": key, "unit_column": "pid", "units": 100}), rid, "runner", time.time()))
    return root


def _pin_available():
    r = subprocess.run(["uv", "--no-config", "python", "find", "--python-preference", "only-managed",
                        analysis.PYTHON_PIN], capture_output=True)
    return r.returncode == 0


class P3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_TASKS", "FAKE_VARIANT", "FAKE_CONFIRM", "FAKE_DS", "FAKE_LINK", "FAKE_SCRIPT_PATH", "FAKE_PLAN_NAME", "FAKE_REFS", "FAKE_PLAN_PRIMARY"):
            os.environ.pop(k, None)

    def project(self, pid, stage="3-design"):
        cli.cmd_project(self.con, pid, pid, "labA", stage, "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        return make_split(self.con, pid, f"test-{pid}-v1")

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def runs(self, pid):
        return [dict(r) for r in self.con.execute("SELECT u.*, t.type FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started", (pid,))]

    def to_stage5(self, pid, tasks=None):
        """Stages 3 and 4 with the fake, so the project stands at 5-analysis with access granted."""
        os.environ["FAKE_TASKS"] = json.dumps(tasks or FULL)
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "exploratory")
        for _ in range(12):   # one task at a time, so nothing of stage 5 runs here
            if self.proj(pid)["stage"] == "5-analysis":
                break
            runner.work(self.con, pack, 1, pid)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND stage='5-analysis' AND status='queued'", (pid,))
        self.assertEqual(self.proj(pid)["stage"], "5-analysis", [(r["type"], r["outcome"], r["reason"]) for r in self.runs(pid)])

    def ctx_of(self, run):
        prompt = (runner.RUNS_ROOT / run["id"] / "prompt.md").read_text()
        return json.loads(prompt.split("## Context (from the ledger)\n```json\n", 1)[1].rsplit("\n```", 1)[0])

    def one(self, pid, ttype):
        st = self.proj(pid)["stage"]
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, st, "{}", time.time()))
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    # ---------- the whole path ----------
    def test_stage_3_to_8_by_itself(self):
        self.project("a-full")
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        lifecycle.queue_plan(self.con, pack, "a-full", "3-design", "exploratory")
        for _ in range(8):
            if self.proj("a-full")["stage"] == "8-writing":
                break
            runner.work(self.con, pack, 6, "a-full")
        types = [(r["type"], r["outcome"]) for r in self.runs("a-full")]
        self.assertEqual(self.proj("a-full")["stage"], "8-writing", types)
        self.assertEqual([t for t, _ in types][1:13], ["analysis_plan", "critic", "access", "analysis_script", "run_script", "critic_rederive",
                                                 "run_rederive", "critic", "interpret", "critic", "converge", "critic"])
        self.assertTrue(all(o == "passed" for _, o in types[:13]), types)
        nums = {r["name"]: r["value"] for r in self.con.execute("SELECT name, value FROM numbers WHERE project='a-full'")}
        self.assertEqual(nums["n_persons"], 60.0)                  # the exploration part only
        self.assertAlmostEqual(nums["mean_choice"], 0.5)
        red = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-full' AND kind='rederivation'").fetchone()["body"])
        self.assertTrue(red["all_pass"])
        claim = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-full' AND kind='claim'").fetchone()["body"])
        self.assertEqual(claim["strength"], "moderate")             # proposed strong, capped for exploratory work
        self.assertTrue(self.con.execute("SELECT split_final_at FROM datasets WHERE key='test-a-full-v1'").fetchone()[0])
        res = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-full' AND kind='result'").fetchone()["body"])
        self.assertTrue(Path(res["store"], "script.py").exists() and res["env"]["lock_sha"])
        mounts = [r["kind"] for r in self.con.execute("SELECT kind FROM data_access WHERE project='a-full'")]
        self.assertIn("mount", mounts)
        # reproduce: the same numbers again
        p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r})\nfrom factory.packs.research import pack\n"
                            f"pack.ANALYSIS_LOCK = {str(EMPTY_LOCK)!r}\nfrom factory.cli import main\nraise SystemExit(main(['reproduce', 'a-full']))"],
                           env=dict(os.environ, FACTORY_STATE=str(db.STATE)), capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr[-500:])
        self.assertIn("all numbers reproduced", p.stdout)
        with self.assertRaises(Exception):
            self.con.execute("UPDATE numbers SET value=0 WHERE project='a-full'")

    def test_blind_rederivation_sees_no_values_and_cannot_read_the_script(self):
        self.project("a-blind")
        self.to_stage5("a-blind")
        self.assertEqual(self.one("a-blind", "analysis_script")["outcome"], "passed")
        self.assertEqual(self.one("a-blind", "run_script")["outcome"], "passed")
        r = self.one("a-blind", "critic_rederive")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        prompt = (runner.RUNS_ROOT / r["id"] / "prompt.md").read_text()
        self.assertIn("mean_choice", prompt)
        ctx = prompt.split("## Context")[1]
        self.assertNotIn('"value"', ctx)                                # names only, no analyst values
        self.assertNotIn('"numbers": {', ctx)
        self.assertNotIn("analysis/main.py", prompt.split("## Context")[1])
        tid = self.con.execute("SELECT task FROM runs WHERE id=?", (r["id"],)).fetchone()[0]
        scope = pack.read_scope({"type": "critic_rederive", "id": tid}, {})
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read", "Write"]), FACTORY_WORKTREE=str(self.proj("a-blind")["repo"]), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"), FACTORY_READ_SCOPE=json.dumps(scope))
        for target, want in (("analysis/main.py", 2), ("analysis/plan.md", 0)):
            rc = subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": target}}),
                                capture_output=True, text=True, env=env).returncode
            self.assertEqual(rc, want, target)

    # ---------- seeded faults ----------
    def mismatch(self, pid, critic="critic_ok"):
        self.project(pid)
        self.to_stage5(pid)
        os.environ["FAKE_TASKS"] = json.dumps({**FULL, "critic_rederive": "rederive_bad", "critic": critic})
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive", "critic"):
            self.assertEqual(self.one(pid, t)["outcome"], "passed", t)
        red = json.loads(self.con.execute("SELECT body FROM records WHERE project=? AND kind='rederivation'", (pid,)).fetchone()["body"])
        self.assertFalse(red["all_pass"])
        return red

    def answer_primary(self, pid, choice="carry it as a tag"):
        from factory.core import owner_actions
        pt = [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' ORDER BY id", (pid,))
              if json.loads(r["body"]).get("action", "").startswith("carried_primary:")]
        self.assertEqual(len(pt), 1)                               # one point per result run
        return owner_actions.answer(self.con, pack, pt[0]["id"], choice, "test", "test")

    def test_rederivation_mismatch_is_carried_in_an_exploratory_project(self):
        """an exploratory project with a failing re-derivation and a critic ACCEPT leaves stage 5, and every
        key number that did not match is a tag taken from the runner's comparison. The plan's declared primary number
        (mean_choice) differs, so the owner must answer first."""
        red = self.mismatch("a-miss")
        g = gates.gate_status(self.con, pack, "a-miss")
        self.assertFalse(g["ok"])
        self.assertTrue(any("carry it as a tag" in m and "mean_choice" in m for m in g["missing"]), g["missing"])
        self.assertEqual(self.answer_primary("a-miss")["status"], "applied")
        g = gates.gate_status(self.con, pack, "a-miss")
        self.assertTrue(g["ok"], g["missing"])
        tags = [json.loads(r["body"]) for r in self.con.execute("SELECT body FROM records WHERE project='a-miss' AND kind='rederivation_tags'")]
        want = [{"name": x["name"], "status": "mismatch" if x["derived"] is not None else "not re-derived"}
                for x in red["comparison"] if not x["match"]]
        self.assertEqual(len(tags), 1)
        self.assertTrue(want)
        self.assertEqual(tags[0]["tags"], want)
        self.assertEqual(tags[0]["tags"], [{"name": "mean_choice", "status": "mismatch"}])
        self.assertEqual(pack.rederivation_tags({"comparison": [{"name": "a", "derived": None, "match": False},
                                                                {"name": "b", "derived": 1.0, "match": True}]}, {"a", "b", "c"}),
                         [{"name": "a", "status": "not re-derived"}, {"name": "c", "status": "not re-derived"}])
        self.assertEqual(gates.advance(self.con, pack, "a-miss")["next"], "6-claims")
        # the claims step checks the positive rule (class check): the plan primary mean_choice is tagged
        r = self.one("a-miss", "interpret")
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))
        self.assertIn("cites the primary number mean_choice, which is tagged", r["reason"])
        first = r
        self.assertNotIn("previous_check_failure", self.ctx_of(r))   # a first run has none
        os.environ["FAKE_REFS"] = '["n_persons", "mean_choice"]'   # a count first never carries a claim
        r = self.one("a-miss", "interpret")
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "check"))
        self.assertIn("first number n_persons is a count", r["reason"])
        self.assertIn("confirmed and that is not a count", r["reason"])   # n_persons is confirmed, but a count
        prompt = (runner.RUNS_ROOT / r["id"] / "prompt.md").read_text()
        self.assertIn('"carried_tags"', prompt)                    # stage 6 by stage_index, the full list with its count
        self.assertIn('"count": 1', prompt)
        # the retry sees why the last run failed and which key numbers the re-derivation confirmed
        ctx = self.ctx_of(r)
        self.assertEqual(ctx["previous_check_failure"]["run"], first["id"])
        self.assertIn("cites the primary number mean_choice, which is tagged", ctx["previous_check_failure"]["reason"])
        conf = ctx["carried_tags"]["confirmed"]
        self.assertEqual(conf, sorted(k.split(":", 1)[1] for k in pack.confirmed_keys(self.con, "a-miss")))
        self.assertNotIn("mean_choice", conf)                       # tagged
        self.assertNotIn("n_persons", conf)                         # a count
        tid = self.con.execute("SELECT task FROM runs WHERE id=?", (r["id"],)).fetchone()[0]
        cli.main(["task", str(tid), "requeue", "--reason", "retry with the hold reason", "--writer", "owner:test"])
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "queued")
        r3 = self.one("a-miss", "interpret")                        # an owner requeue overwrites the note: the reason comes from the run
        self.assertEqual(self.ctx_of(r3)["previous_check_failure"]["run"], r["id"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records WHERE project='a-miss' AND kind='rederivation_tags'").fetchone()[0], 1)
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project='a-miss' AND kind='claim'").fetchone())

    def test_tags_are_a_union_over_attempts(self):
        """a newer re-derivation that matches does not remove an earlier mismatch (no shopping), the
        report context keeps the tag, and every attempt is listed."""
        self.mismatch("a-union")
        red = self.con.execute("SELECT * FROM records WHERE project='a-union' AND kind='rederivation'").fetchone()
        b = json.loads(red["body"])
        good = dict(b, all_pass=True, comparison=[dict(x, match=True) for x in b["comparison"]])
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         ("a-union", "rederivation", red["stage"], json.dumps(good), red["run"], "runner", time.time()))
        self.assertEqual(pack.current_tags(self.con, "a-union")[2], [])      # the newest attempt alone has no tag
        run, tags, attempts = pack.main_tags(self.con, "a-union")
        self.assertEqual(tags, {"mean_choice": "mismatch"})
        self.assertEqual(len(attempts), 2)
        tagmap, confirmed, prim, counts = pack.carried_claims_context(self.con, "a-union")
        self.assertEqual(tagmap, {f"{run}:mean_choice": "mismatch"})
        self.assertEqual((confirmed, prim, counts), (set(), f"{run}:mean_choice", {"n_persons"}))   # a count is never confirmed
        self.assertTrue(any("carry it as a tag" in m for m in gates.gate_status(self.con, pack, "a-union")["missing"]))
        ctx = pack.report_context(self.con, self.proj("a-union"))
        self.assertEqual(ctx["tags"], tagmap)
        self.assertIn("1 of 2 key numbers are not confirmed", ctx["summary_line"])
        self.assertEqual(len(ctx["rederivations"]), 2)

    def test_a_later_match_clears_not_rederived_only(self):
        """A "not re-derived" tag of an earlier attempt goes when a later attempt derives and matches the number.
        A mismatch tag stays."""
        self.mismatch("a-clear")
        red = self.con.execute("SELECT * FROM records WHERE project='a-clear' AND kind='rederivation'").fetchone()
        b = json.loads(red["body"])
        def add(rows):
            self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                             ("a-clear", "rederivation", red["stage"], json.dumps(dict(b, comparison=b["comparison"] + rows)),
                              red["run"], "runner", time.time()))
        add([{"name": "extra_mean", "reported": 2.5, "derived": None, "match": False}])
        self.assertEqual(pack.main_tags(self.con, "a-clear")[1].get("extra_mean"), "not re-derived")
        add([{"name": "extra_mean", "reported": 2.5, "derived": 2.5, "match": True}])
        run, tags, attempts = pack.main_tags(self.con, "a-clear")
        self.assertNotIn("extra_mean", tags)
        self.assertEqual(tags.get("mean_choice"), "mismatch")       # a mismatch never goes
        self.assertEqual(len(attempts), 3)
        self.assertIn(f"{run}:extra_mean", pack.confirmed_keys(self.con, "a-clear"))
        add([{"name": "extra_mean", "reported": 2.5, "derived": None, "match": False}])   # a newer attempt that misses it
        self.assertEqual(pack.main_tags(self.con, "a-clear")[1].get("extra_mean"), "not re-derived")   # an older match never clears
        self.assertNotIn(f"{run}:extra_mean", pack.confirmed_keys(self.con, "a-clear"))

    def test_plan_primary_is_declared(self):
        """the plan check needs a declared primary that is a key number and no count, and
        primary_key reads the declared one, never the first key number."""
        cli.cmd_project(self.con, "a-prim", "a-prim", "labA", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='a-prim'")
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        for val, why in (("", "declares no `primary`"), ("n_persons", "is a count"), ("sd_choice", "not one of the plan's key numbers")):
            os.environ["FAKE_PLAN_PRIMARY"] = val
            r = self.one("a-prim", "analysis_plan")
            self.assertEqual(r["failure_class"], "check", r["reason"])
            self.assertIn(why, r["reason"])
        os.environ.pop("FAKE_PLAN_PRIMARY")
        ins = "INSERT INTO records(project, kind, stage, body, writer, created) VALUES('a-prim','plan','3-design',?,'runner',?)"
        nums = [{"name": "n_pilot", "meaning": "persons in the pilot"}, {"name": "r1_gain_mean", "meaning": "mean R1 gain"}]
        self.con.execute(ins, (json.dumps({"numbers": nums, "primary": "r1_gain_mean"}), time.time()))
        self.assertEqual(pack.primary_key(self.con, "a-prim"), "r1_gain_mean")   # count first, the declared one wins
        self.con.execute(ins, (json.dumps({"numbers": nums}), time.time()))
        self.assertIsNone(pack.primary_key(self.con, "a-prim"))                   # no fallback to the first number

    def test_plan_primary_command(self):
        """`factory plan-primary` for a plan stored without a primary, with its refusals. Until then
        the carried gate stays closed."""
        self.mismatch("a-pp")
        def pp(*a, env=None):
            old = {k: os.environ.get(k) for k in (env or {})}
            os.environ.update(env or {})
            try:
                with self.assertRaises(SystemExit) as cm:
                    cli.main(["plan-primary", "a-pp", *a, "--reason", "H1 names the mean", "--writer", "test"])
                return str(cm.exception)
            finally:
                for k, v in old.items():
                    os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        self.assertIn("already declares the primary 'mean_choice'", pp("mean_choice"))
        plan = pack.newest_runner(self.con, "a-pp", "plan")
        body = {k: v for k, v in json.loads(plan["body"]).items() if k != "primary"}   # a plan stored before a primary was declared
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         ("a-pp", "plan", plan["stage"], json.dumps(body), "runner", time.time()))
        new_plan = pack.newest_runner(self.con, "a-pp", "plan")["id"]
        self.assertIsNone(pack.primary_key(self.con, "a-pp"))
        g = gates.gate_status(self.con, pack, "a-pp")
        self.assertTrue(any("declared primary number" in m for m in g["missing"]), g["missing"])
        self.assertIn("not one of the key numbers", pp("sd_choice"))
        self.assertIn("is a count", pp("n_persons"))
        self.assertIn("not for an agent run", pp("mean_choice", env={"FACTORY_RUN_ID": "x"}))
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id='a-pp'")
        self.assertIn("signed plan", pp("mean_choice"))
        self.con.execute("UPDATE projects SET mode='exploratory' WHERE id='a-pp'")
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project='a-pp' AND kind='plan_primary'").fetchone())
        self.assertEqual(cli.main(["plan-primary", "a-pp", "mean_choice", "--reason", "H1 names the mean", "--writer", "test"]), 0)
        rec = self.con.execute("SELECT * FROM records WHERE project='a-pp' AND kind='plan_primary'").fetchone()
        self.assertEqual((rec["writer"], json.loads(rec["body"])), ("runner", {"plan": new_plan, "primary": "mean_choice", "basis": "H1 names the mean"}))
        d = self.con.execute("SELECT * FROM decisions WHERE project='a-pp' AND scope='plan_primary'").fetchall()
        self.assertEqual([(x["writer"], x["record"]) for x in d], [("test", rec["id"])])
        self.assertEqual(pack.primary_key(self.con, "a-pp"), "mean_choice")
        g = gates.gate_status(self.con, pack, "a-pp")                     # the mismatched primary now waits on the owner
        self.assertTrue(any("carry it as a tag" in m for m in g["missing"]), g["missing"])
        self.assertIs(pack.primary_point(self.con, "a-pp", pack.main_result(self.con, "a-pp")["run"])[1]["blocking"], True)
        self.assertIn("chosen once", pp("other_estimate"))   # no second pick after results are known
        from factory.core import report as _r
        for k in ("n", "N", "N_persons", "sample_size", "trials_count"):
            self.assertTrue(_r.is_count(k), k)   # case-insensitive backstop
        self.assertFalse(_r.is_count("mean_choice"))

    def test_primary_point_stop_and_free_note(self):
        self.mismatch("a-stop")
        self.assertEqual(self.answer_primary("a-stop", "other: let me think")["effect"], "note recorded, the point is raised again")
        self.assertFalse(gates.gate_status(self.con, pack, "a-stop")["ok"])
        pts = [r for r in self.con.execute("SELECT * FROM records WHERE project='a-stop' AND kind='interaction_point' ORDER BY id")
               if json.loads(r["body"]).get("action", "").startswith("carried_primary:")]
        from factory.core import owner_actions
        self.assertEqual(owner_actions.answer(self.con, pack, pts[-1]["id"], "stop the project", "test", "test")["effect"], "project stopped")
        self.assertEqual(self.proj("a-stop")["status"], "stopped")
        # write_tags counts only runner tag records: an agent-written one does not stop the runner's record
        red = self.con.execute("SELECT * FROM records WHERE project='a-stop' AND kind='rederivation'").fetchone()
        ins = "INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)"
        self.con.execute(ins, ("a-stop", "rederivation", red["stage"], red["body"], red["run"], "runner", time.time()))
        new_id = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.con.execute(ins, ("a-stop", "rederivation_tags", red["stage"], json.dumps({"rederivation": new_id, "result_run": "x", "tags": []}),
                               red["run"], "analyst", time.time()))
        pack.write_tags(self.con, "a-stop", "5-analysis", red["run"], time.time())
        rows = [(r["writer"], json.loads(r["body"])["rederivation"]) for r in
                self.con.execute("SELECT writer, body FROM records WHERE project='a-stop' AND kind='rederivation_tags' ORDER BY id")]
        self.assertEqual(rows[-2:], [("analyst", new_id), ("runner", new_id)])

    def test_rederivation_mismatch_without_accept_keeps_the_gate_closed(self):
        self.mismatch("a-miss-rev", critic="critic_revise")
        g = gates.gate_status(self.con, pack, "a-miss-rev")
        self.assertFalse(g["ok"])
        self.assertTrue(any("verdict ACCEPT" in m for m in g["missing"]), g["missing"])

    def test_rederivation_mismatch_keeps_the_confirmatory_gate_closed(self):
        self.mismatch("a-miss-conf")
        self.answer_primary("a-miss-conf")
        self.assertTrue(gates.gate_status(self.con, pack, "a-miss-conf")["ok"])
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id='a-miss-conf'")   # the same records under the confirmatory table
        g = gates.gate_status(self.con, pack, "a-miss-conf")
        self.assertFalse(g["ok"])
        self.assertTrue(any("passing rederivation" in m for m in g["missing"]), g["missing"])

    def script_fault(self, pid, variant, why, **env):
        root = self.project(pid)
        self.to_stage5(pid)
        os.environ["FAKE_VARIANT"] = variant
        os.environ.update(env)
        self.assertEqual(self.one(pid, "analysis_script")["outcome"], "passed")
        r = self.one(pid, "run_script")
        self.assertEqual(r["failure_class"], "check", r["reason"])
        self.assertIn(why, r["reason"])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status IN ('queued','ready')", (pid,))
        self.assertFalse(self.con.execute("SELECT 1 FROM numbers WHERE project=?", (pid,)).fetchone())
        return root

    def test_script_writing_outside_out_fails(self):
        self.script_fault("a-out", "outside", "Read-only file system")

    def test_unknown_figure_label_fails(self):
        self.script_fault("a-label", "badlabel", "not in the vocabulary")

    def test_quoted_vocabulary_label_with_a_comma(self):
        # an early project failed at its last figure because "corr(F+, F-)" was split at its comma
        out = Path(tempfile.mkdtemp(dir=TMP)) / "out"
        (out / "figures").mkdir(parents=True)
        (out / "results.json").write_text(json.dumps({"numbers": {"n": 5}}))
        (out / "figures" / "f.png").write_bytes(b"png")
        (out / "figures" / "f.json").write_text(json.dumps({"labels": ["corr(F+, F-)", "count"], "n_inferential": "n", "n_plotted": 5}))
        vocab = out.parent / "vocabulary.csv"
        vocab.write_bytes('\ufefflabel,meaning\r\n"corr(F+, F-)","figure axis: rho, -1 to 1"\r\n\r\ncount,"number, of replicates"\r\n'.encode())   # BOM, CRLF, a blank line
        self.assertEqual(len(analysis.read_results(out, vocab)[1]), 1)
        vocab.write_text('label,meaning\ncount,n\n')
        with self.assertRaisesRegex(analysis.AnalysisError, "not in the vocabulary"):
            analysis.read_results(out, vocab)   # an unknown label still fails

    def test_plotted_n_must_equal_inferential_n(self):
        self.script_fault("a-n", "nmismatch", "differs from the inferential n")

    def test_script_cannot_read_the_confirmation_part(self):
        confirm = str(data.store_dir("test-a-conf-v1") / "split" / "confirm" / "data.tab")
        self.script_fault("a-conf", "readconfirm", "No such file", FAKE_CONFIRM=confirm)
        self.assertTrue(Path(confirm).exists())                   # it exists on the host, the sandbox does not see it

    def test_script_has_no_network(self):
        self.script_fault("a-net", "nonet", "Network is unreachable")

    def test_claim_citing_an_unregistered_number_fails(self):
        self.project("a-claim")
        self.to_stage5("a-claim")
        for t in ("analysis_script", "run_script"):
            self.assertEqual(self.one("a-claim", t)["outcome"], "passed")
        self.con.execute("UPDATE projects SET stage='6-claims' WHERE id='a-claim'")
        os.environ["FAKE_TASKS"] = json.dumps({**FULL, "interpret": "interpret_bad"})
        r = self.one("a-claim", "interpret")
        self.assertIn("no script registered", r["reason"])

    def test_explorer_script_runs_too(self):
        self.project("a-expl")
        self.to_stage5("a-expl")
        os.environ["FAKE_TASKS"] = json.dumps({**FULL, "explore_scan": "explore_ok"})
        self.assertEqual(self.one("a-expl", "explore_scan")["outcome"], "passed")
        r = self.one("a-expl", "run_script")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        res = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-expl' AND kind='result'").fetchone()["body"])
        self.assertEqual(res["script"], "analysis/explore/scan.py")

    # ---------- edge cases ----------
    def test_symlink_in_out_fails_and_stores_nothing(self):
        host = TMP / "host-numbers.json"
        host.write_text(json.dumps({"numbers": {"mean_choice": 7, "n_persons": 7}}))
        before = set(analysis.RESULTS_ROOT.glob("r*"))
        self.script_fault("a-link", "symlink", "/out holds a link", FAKE_LINK=str(host))
        rid = self.con.execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='a-link' AND t.type='run_script' ORDER BY u.started DESC LIMIT 1").fetchone()[0]
        self.assertFalse((analysis.RESULTS_ROOT / rid).exists())           # nothing stored for the failed run
        self.assertFalse((analysis.RESULTS_ROOT / "tmp" / rid).exists())   # and no temporary folder left

    def test_script_tolerance_is_ignored(self):
        self.project("a-tol")
        self.to_stage5("a-tol")
        os.environ["FAKE_VARIANT"] = "inftol"
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive"):
            self.assertEqual(self.one("a-tol", t)["outcome"], "passed", t)
        red = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-tol' AND kind='rederivation'").fetchone()["body"])
        self.assertFalse(red["all_pass"])                      # 99 with tolerance Infinity does not match 0.5
        self.assertIsNone(self.con.execute("SELECT tolerance FROM numbers WHERE project='a-tol' AND name='mean_choice'").fetchone()[0])

    def test_missing_key_number_fails(self):
        self.script_fault("a-nokey", "nokey", "plan's key numbers")

    def test_pass_must_check_the_newest_result(self):
        self.project("a-tie")
        self.to_stage5("a-tie")
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive", "critic"):
            self.assertEqual(self.one("a-tie", t)["outcome"], "passed", t)
        self.assertEqual(self.one("a-tie", "run_script")["outcome"], "passed")   # a new result after the pass
        self.one("a-tie", "critic")
        g = gates.gate_status(self.con, pack, "a-tie")
        self.assertFalse(g["ok"])
        self.assertTrue(any("newest analysis result" in m for m in g["missing"]), g["missing"])

    def test_claim_strength_follows_its_numbers(self):
        self.project("a-str")
        self.to_stage5("a-str")
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive", "critic"):
            self.one("a-str", t)
        self.con.execute("UPDATE projects SET stage='6-claims' WHERE id='a-str'")
        os.environ["FAKE_REFS"] = json.dumps(["mean_choice", "n_rows"])   # n_rows is no key number
        self.assertEqual(self.one("a-str", "interpret")["outcome"], "passed")
        c = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-str' AND kind='claim' ORDER BY id DESC").fetchone()["body"])
        self.assertEqual((c["strength"], c["not_rederived"]), ("weak", ["n_rows"]))
        self.assertTrue(all(":" in r for r in c["number_refs"]))   # stored as run:name

    def test_critic_sandbox_has_no_vocabulary_and_analyst_sees_no_derived_values(self):
        self.project("a-voc")
        self.to_stage5("a-voc")
        for t in ("analysis_script", "run_script", "critic_rederive", "run_rederive"):
            self.one("a-voc", t)
        red = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-voc' AND kind='rederivation'").fetchone()["body"])
        self.assertEqual(red["numbers"]["vocab_seen"]["value"], 0.0)
        res = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-voc' AND kind='result'").fetchone()["body"])
        self.assertEqual(res["numbers"]["vocab_seen"]["value"], 1.0)
        r = self.one("a-voc", "analysis_script")                 # a second round for the analyst
        ctx = (runner.RUNS_ROOT / r["id"] / "prompt.md").read_text().split("## Context")[1]
        self.assertNotIn('"derived"', ctx)
        self.assertNotIn("rederive.py", ctx)

    def test_failing_script_goes_back_to_its_author(self):
        self.project("a-fix")
        self.to_stage5("a-fix")
        os.environ["FAKE_VARIANT"] = "keyerror"
        lifecycle.queue_plan(self.con, pack, "a-fix", "5-analysis", "exploratory")
        runner.work(self.con, pack, 8, "a-fix")
        tasks = [(t["type"], t["status"], t["created_by"] or "") for t in self.con.execute("SELECT * FROM tasks WHERE project='a-fix' AND stage='5-analysis' ORDER BY id")]
        self.assertIn(("run_script", "failed", "stage plan 5-analysis"), [(a, b, c) for a, b, c in tasks])
        fix = [t for t in tasks if t[2].startswith("fix loop")]
        self.assertEqual([t[0] for t in fix][:2], ["analysis_script", "run_script"])
        inp = json.loads(self.con.execute("SELECT input FROM tasks WHERE project='a-fix' AND created_by LIKE 'fix loop%' ORDER BY id LIMIT 1").fetchone()[0])
        self.assertIn("KeyError", inp["error"])
        self.assertTrue(self.con.execute("SELECT 1 FROM numbers WHERE project='a-fix'").fetchone())   # the fixed script ran

    def test_failures_hold_after_the_fix_rounds(self):
        self.project("a-hold")
        self.to_stage5("a-hold")
        os.environ["FAKE_VARIANT"] = "keyerror_always"
        lifecycle.queue_plan(self.con, pack, "a-hold", "5-analysis", "exploratory")
        with mock.patch.object(pack, "same_error_before", return_value=False):   # errors that differ: the round limit counts
            runner.work(self.con, pack, 20, "a-hold")
        st = [t["status"] for t in self.con.execute("SELECT status FROM tasks WHERE project='a-hold' AND type='run_script' AND status!='cancelled' ORDER BY id")]
        self.assertEqual(st, ["failed"] * pack.LIMITS["exploratory"]["fix_rounds"] + ["hold"])   # 4 fix rounds when exploratory

    def test_the_same_error_twice_reaches_the_lab_head(self):
        self.project("a-same")
        self.to_stage5("a-same")
        os.environ["FAKE_VARIANT"] = "keyerror_always"
        lifecycle.queue_plan(self.con, pack, "a-same", "5-analysis", "exploratory")
        runner.work(self.con, pack, 20, "a-same")
        rows = self.con.execute("SELECT type, status, input FROM tasks WHERE project='a-same' AND stage='5-analysis' AND status!='cancelled' ORDER BY id").fetchall()
        types = [r["type"] for r in rows]
        self.assertEqual(types.count("run_script"), 2)            # two equal failures, no third paid round
        head = rows[types.index("lab_head")]
        self.assertEqual(json.loads(head["input"])["after"], "same_error")

    def test_column_facts_and_input_hashes(self):
        root = self.project("a-facts")
        self.to_stage5("a-facts")
        repo = Path(self.proj("a-facts")["repo"])
        f = json.loads((repo / "data/catalogue/toy.data.facts.json").read_text())
        self.assertEqual((f["rows"], f["columns"]["choice"]["levels"]), (60, {"0": 30, "1": 30}))
        self.one("a-facts", "analysis_script"); self.one("a-facts", "run_script")
        res = json.loads(self.con.execute("SELECT body FROM records WHERE project='a-facts' AND kind='result'").fetchone()["body"])
        self.assertEqual(res["input_hashes"], {"toy/data.tab": analysis.sha_file(root / "split/explore/data.tab")})
        inputs = json.loads(self.con.execute("SELECT inputs FROM numbers WHERE project='a-facts' LIMIT 1").fetchone()[0])
        self.assertEqual(inputs, res["input_hashes"])

    def test_reproduce_reports_a_changed_environment(self):
        self.project("a-env")
        self.to_stage5("a-env")
        self.one("a-env", "analysis_script"); self.one("a-env", "run_script")
        other = TMP / "other.lock"; other.write_text("# another environment\n")
        ok, rows = analysis.reproduce(self.con, "a-env", other)
        self.assertFalse(ok)
        self.assertIn("environment:lock", [r["name"] for r in rows])

    def test_bad_paths_names_and_final_split(self):
        self.project("a-path")
        self.to_stage5("a-path")
        os.environ["FAKE_SCRIPT_PATH"] = "analysis/../reviews/1/rederive.py"
        r = self.one("a-path", "analysis_script")
        self.assertEqual(r["failure_class"], "policy" if "outside write scope" in (r["reason"] or "") else "check", r["reason"])
        os.environ.pop("FAKE_SCRIPT_PATH")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='a-path' AND status IN ('hold','queued','quarantine')")
        cli.cmd_project(self.con, "a-name", "a-name", "labA", "3-design", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='a-name'")
        os.environ["FAKE_PLAN_NAME"] = "m\u0435an"                     # a Cyrillic letter
        os.environ["FAKE_TASKS"] = json.dumps(FULL)
        r = self.one("a-name", "analysis_plan")
        self.assertIn("ASCII", r["reason"])
        key = "test-a-path-v1"
        with self.assertRaises(data.DataError):
            pack.split_task({"units": [{"id": "toy", "unit_column": "pid"}], "keys": {"toy": key}, "final": [key],
                             "policy": pack.DATA_POLICY}, TMP)

    def test_figure_png_without_facts_fails(self):
        out = TMP / "fig-out"; (out / "figures").mkdir(parents=True, exist_ok=True)
        (out / "results.json").write_text(json.dumps({"numbers": {"x": 1}}))
        (out / "figures" / "lonely.png").write_bytes(b"png")
        with self.assertRaises(analysis.AnalysisError):
            analysis.read_results(out)

    def test_env_must_run_the_pinned_python_from_its_own_home(self):
        if not _pin_available():
            self.skipTest(f"no uv-managed Python {analysis.PYTHON_PIN} on this host (uv python install {analysis.PYTHON_PIN})")
        good = analysis.ensure_env(EMPTY_LOCK)
        self.assertEqual(analysis.env_valid(good), "")
        self.assertEqual(good["python"], analysis.PYTHON_PIN)
        self.assertFalse(Path(good["python_home"]).resolve().is_relative_to("/usr"))
        # a venv on the system Python, or an old record without the home, is refused and rebuilt
        self.assertIn("not a uv-managed Python", analysis.env_valid(dict(good, python_home="/usr")))
        self.assertIn("no interpreter home", analysis.env_valid({k: v for k, v in good.items() if k != "python_home"}))
        self.assertIn("pinned", analysis.env_valid(dict(good, python="3.14.10")))
        self.assertTrue(good["python_build"].startswith(analysis.PYTHON_PIN))
        root = Path(good["venv"]).parent
        rec = json.loads((root / "ready.json").read_text())
        (root / "ready.json").write_text(json.dumps(dict(rec, python_home="/usr")))
        again = analysis.ensure_env(EMPTY_LOCK)
        self.assertEqual(analysis.env_valid(again), "")
        self.assertNotEqual(again["built"], rec["built"])

    def test_the_sandbox_runs_the_pinned_python_from_the_recorded_home(self):
        if not _pin_available():
            self.skipTest(f"no uv-managed Python {analysis.PYTHON_PIN} on this host (uv python install {analysis.PYTHON_PIN})")
        env = analysis.ensure_env(EMPTY_LOCK)
        s = TMP / "version.py"
        s.write_text("import json, sys\njson.dump({'v': sys.version.split()[0], 'home': sys.base_prefix}, "
                     "open('/out/v.json', 'w'))\n")
        out = TMP / "version-out"
        analysis.run(s, {}, out, env)
        got = json.loads((out / "v.json").read_text())
        self.assertEqual(got, {"v": analysis.PYTHON_PIN, "home": env["python_home"]})

    def test_a_failed_rebuild_keeps_the_old_environment(self):
        if not _pin_available():
            self.skipTest(f"no uv-managed Python {analysis.PYTHON_PIN} on this host (uv python install {analysis.PYTHON_PIN})")
        good = analysis.ensure_env(EMPTY_LOCK)
        root = Path(good["venv"]).parent
        bad = dict(good, python="3.14.7")   # an invalid record forces a rebuild
        (root / "ready.json").write_text(json.dumps(bad))
        real = analysis.subprocess.run
        def failing(cmd, *a, **k):
            if cmd[:3] == ["uv", "--no-config", "venv"]:
                return subprocess.CompletedProcess(cmd, 2, "", "no download")
            return real(cmd, *a, **k)
        analysis.subprocess.run = failing
        try:
            with self.assertRaises(analysis.EnvError) as e:
                analysis.ensure_env(EMPTY_LOCK)
        finally:
            analysis.subprocess.run = real
        self.assertIn("uv python install", str(e.exception))
        self.assertEqual(json.loads((root / "ready.json").read_text()), bad)   # the record is unchanged
        self.assertTrue(Path(good["venv"], "bin", "python").exists())        # and the old venv is still there
        (root / "ready.json").write_text(json.dumps(good))

    def test_sandbox_limits_are_set(self):
        seen = {}
        real = analysis.subprocess.Popen
        def spy(cmd, **k):   # the sandbox runs under Popen since the checkpoint cap is watched during the run
            seen["cmd"] = cmd
            return real(["true"], **k)
        analysis.subprocess.Popen = spy
        try:
            s = TMP / "noop.py"; s.write_text("pass\n")
            analysis.run(s, {}, TMP / "noop-out", {"venv": "/usr", "python_home": "/opt/py-home"})
        finally:
            analysis.subprocess.Popen = real
        i = seen["cmd"].index("/opt/py-home")   # the interpreter home is mounted read-only at its own path
        self.assertEqual(seen["cmd"][i - 1:i + 2], ["--ro-bind", "/opt/py-home", "/opt/py-home"])
        joined = " ".join(seen["cmd"])
        for part in ("--size 1073741824 --tmpfs /tmp", "--nproc=", "--fsize=1073741824", "--as="):
            self.assertIn(part, joined)



if __name__ == "__main__":
    unittest.main(verbosity=2)
