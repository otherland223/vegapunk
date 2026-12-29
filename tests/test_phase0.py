"""Gate integrity, real-guard harness, failure rules, backup.

Run: python3 -m unittest tests.test_phase0  (from the repo root)
"""
import json, os, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-p0-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import audit, backup, data, db, gates, owner_actions, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests import hold_testkit  # noqa: E402


class P0(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_SLEEP", "FAKE_CARD_MODE", "FAKE_CHILD_PIDFILE"):
            os.environ.pop(k, None)

    def project(self, pid, stage="0-question", mode="exploratory"):
        cli.cmd_project(self.con, pid, pid, "t", stage, mode, "charter")
        return Path(self.con.execute("SELECT repo FROM projects WHERE id=?", (pid,)).fetchone()["repo"])

    def run_one(self, pid, ttype, scenario, inp="{}"):
        os.environ["FAKE_SCENARIO"] = scenario
        st = self.con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0]
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, st, inp, time.time()))
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        done = runner.work(self.con, pack, 1, pid)
        return (self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None), tid

    def lift_hold(self):
        return hold_testkit.lift(self.con)   # the owner's lift of the confirmatory hold, returns an undo

    def canary(self, run):
        return [json.loads(x) for x in (runner.RUNS_ROOT / run["id"] / "canary.log").read_text().splitlines()]

    # ---------------- harness with the real guard ----------------
    def test_scope_violation_blocked_by_real_guard(self):
        """@relation(SF-CORE-004, scope=function)"""
        repo = self.project("p-scope")
        r, _ = self.run_one("p-scope", "synthesize", "scope")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(json.loads(r["files_changed"]), ["cards/T01.md"])
        self.assertFalse((repo / "notes/evil.md").exists() or (repo / "CLAUDE.md").exists() or (repo.parent / "escape.md").exists())
        self.assertEqual(json.loads(r["tool_calls"]).get("blocked:Write"), 3)
        self.assertEqual(sum(1 for c in self.canary(r) if c["decision"] == "block"), 3)

    def test_stop_mid_run_blocks_tools_and_merge(self):
        """@relation(SF-CORE-007, scope=function)"""
        repo = self.project("p-stop")
        head = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        os.environ["FAKE_SLEEP"] = "3"
        threading.Timer(1.0, lambda: runner.STOP.write_text("stop\n")).start()
        r, _ = self.run_one("p-stop", "critic", "slow")
        self.assertEqual((r["outcome"], r["merged"]), ("failed", 0))
        self.assertIn("STOP", r["reason"])
        self.assertTrue(any(c["decision"] == "block" and "STOP" in c["why"] for c in self.canary(r)))
        self.assertEqual(runner.git(repo, "rev-parse", "HEAD").stdout.strip(), head)

    def test_failed_commit_does_not_merge(self):
        repo = self.project("p-commit")
        name = runner.git(repo, "config", "user.name").stdout.strip()
        runner.git(repo, "config", "user.name", "")   # git refuses to commit; a hook would not run (SF-SAF-003)
        head = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        r, tid = self.run_one("p-commit", "synthesize", "synth_ok")
        runner.git(repo, "config", "user.name", name)
        self.assertEqual((r["outcome"], r["merged"], r["failure_class"]), ("failed", 0, "check"))
        self.assertIn("commit failed", r["reason"])
        self.assertEqual(runner.git(repo, "rev-parse", "HEAD").stdout.strip(), head)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM records WHERE run=?", (r["id"],)).fetchone()[0], 0)

    def test_hung_child_is_killed_and_partial_tokens_kept(self):
        self.project("p-hung")
        pidfile = TMP / "child.pid"
        os.environ["FAKE_CHILD_PIDFILE"] = str(pidfile)
        old = pack.TASK_TYPES["critic"].get("timeout_s")
        pack.TASK_TYPES["critic"]["timeout_s"] = 3
        try:
            r, _ = self.run_one("p-hung", "critic", "hung")
        finally:
            pack.TASK_TYPES["critic"]["timeout_s"] = old if old else 3000
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "budget"))
        child = int(pidfile.read_text())
        time.sleep(0.5)
        alive = subprocess.run(["ps", "-o", "stat=", "-p", str(child)], capture_output=True, text=True).stdout.strip()
        self.assertTrue(alive == "" or alive.startswith("Z"), f"child {child} still running: {alive}")
        self.assertTrue((runner.RUNS_ROOT / r["id"] / "result.json").stat().st_size > 0)
        self.assertEqual(json.loads(r["partial_tokens"])["output_tokens"], 7)

    def test_lost_lease_keeps_result_file(self):
        self.project("p-lease")
        os.environ["FAKE_SLEEP"] = "4"
        old = runner.HEARTBEAT_SECONDS
        runner.HEARTBEAT_SECONDS = 0.5
        def steal():
            c = db.connect(); c.execute("UPDATE tasks SET lease_token='stolen' WHERE project='p-lease' AND status='running'"); c.close()
        threading.Timer(1.5, steal).start()
        try:
            r, _ = self.run_one("p-lease", "critic", "lease")
        finally:
            runner.HEARTBEAT_SECONDS = old
        self.assertEqual(r["reason"], "lease lost during the run")
        self.assertTrue((runner.RUNS_ROOT / r["id"] / "result.json").stat().st_size > 0)
        self.assertTrue(r["result_sha"] and r["partial_tokens"])

    # ---------------- reaper ----------------
    def _fake_running(self, pid, pending=None):
        c = self.con
        repo = Path(c.execute("SELECT repo FROM projects WHERE id=?", (pid,)).fetchone()["repo"])
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        c.execute("INSERT INTO tasks(project, type, stage, input, status, lease_pid, lease_deadline, created) VALUES(?,?,?,?,?,?,?,?)",
                  (pid, "critic", "0-question", "{}", "running", 999999, 0, time.time()))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO runs(id, task, role, started, branch, base_sha, pending_sha) VALUES(?,?,?,?,?,?,?)",
                  (f"crash-{tid}", tid, "critic", time.time(), f"run/none-{tid}", base, pending if pending != "base" else base))
        return tid

    def test_no_change_crash_does_not_hold(self):
        self.project("p-nochange")
        t1 = self._fake_running("p-nochange", None)
        runner.reap(self.con)
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (t1,)).fetchone()[0], "queued")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (t1,))
        t2 = self._fake_running("p-nochange", "base")
        runner.reap(self.con)
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (t2,)).fetchone()[0], "queued")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (t2,))

    def test_git_error_in_reap_rolls_back(self):
        self.project("p-gone")
        tid = self._fake_running("p-gone", "deadbeef")
        self.con.execute("UPDATE projects SET repo='/nonexistent/repo' WHERE id='p-gone'")
        orig = runner.run_reached_main
        runner.run_reached_main = lambda repo, run: (_ for _ in ()).throw(RuntimeError("git failed"))
        try:
            runner.reap(self.con)
        finally:
            runner.run_reached_main = orig
        self.assertFalse(self.con.in_transaction)
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "running")
        self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE kind='reap_error'").fetchone())
        self.con.execute("BEGIN IMMEDIATE"); self.con.execute("COMMIT")   # the lock is free again
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    def test_requeue_resets_counters(self):
        self.project("p-rq")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, check_retries, budget_retries, infra_retries, created) "
                         "VALUES('p-rq','critic','0-question','{}','hold',2,1,5,?)", (time.time(),))
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        cli.main(["task", str(tid), "requeue", "--reason", "test", "--writer", "test"])
        t = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        self.assertEqual((t["status"], t["check_retries"], t["budget_retries"], t["infra_retries"]), ("queued", 0, 0, 0))
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    # ---------------- gate integrity ----------------
    def _verdict_run(self, pid, rid, file_v, col_v, rec_v, stage="0-question", task_stage=None, started=None):
        c = self.con
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)",
                  (pid, "critic", task_stage or stage, "{}", "done", time.time()))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        rd = runner.RUNS_ROOT / rid; rd.mkdir(parents=True, exist_ok=True)
        (rd / "result.json").write_text(json.dumps({"structured_output": {"verdict": file_v}}))
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged, structured, result_sha) VALUES(?,?,?,?,?,?,?,?)",
                  (rid, tid, "critic", started or time.time(), "passed", 1, json.dumps({"verdict": col_v}), runner.sha_file(rd / "result.json")))
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  (pid, "verdict", stage, json.dumps({"verdict": rec_v}), rid, "runner", time.time()))

    def _card(self, pid, mode="exploratory", stage="0-question", writer="runner"):
        c = self.con
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "synthesize", stage, "{}", "done", 0))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT OR IGNORE INTO runs(id, task, role, started, outcome, merged) VALUES('syn-'||?, ?, 'synthesizer', 0, 'passed', 1)", (pid, tid))
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  (pid, "card", stage, json.dumps({"id": "T01", "mode": mode}), f"syn-{pid}", writer, time.time()))

    def test_forged_column_or_record_leaves_gate_closed(self):
        self.project("p-forge")
        self._card("p-forge")
        time.sleep(0.01)
        self._verdict_run("p-forge", "f1", "REVISE", "ACCEPT", "ACCEPT")      # the file says REVISE
        self.assertFalse(gates.gate_status(self.con, pack, "p-forge")["ok"])
        self._verdict_run("p-forge", "f2", "ACCEPT", "ACCEPT", "ACCEPT")
        self.assertTrue(gates.gate_status(self.con, pack, "p-forge")["ok"])
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("UPDATE records SET body=? WHERE run='f1'", (json.dumps({"verdict": "ACCEPT"}),))
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("DELETE FROM records WHERE run='f1'")
        with self.assertRaises(sqlite3.IntegrityError):   # one runner verdict per run
            self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('p-forge','verdict','0-question','{}','f2','runner',?)", (time.time(),))

    def test_update_structured_on_finished_run_is_refused(self):
        """@relation(SF-CORE-008, scope=function)"""
        self.project("p-upd")
        self._card("p-upd")
        time.sleep(0.01)
        self._verdict_run("p-upd", "u1", "REVISE", "REVISE", "REVISE")
        self.con.execute("UPDATE runs SET ended=? WHERE id='u1'", (time.time(),))
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("UPDATE runs SET structured=? WHERE id='u1'", (json.dumps({"verdict": "ACCEPT"}),))
        self.assertFalse(gates.gate_status(self.con, pack, "p-upd")["ok"])

    def test_verdict_from_other_stage_or_before_input_does_not_count(self):
        """@relation(SF-CORE-005, scope=function)"""
        self.project("p-stage")
        self._card("p-stage")
        time.sleep(0.01)
        self._verdict_run("p-stage", "s1", "ACCEPT", "ACCEPT", "ACCEPT", task_stage="1-novelty")
        self.assertFalse(gates.gate_status(self.con, pack, "p-stage")["ok"])
        self._verdict_run("p-stage", "s2", "ACCEPT", "ACCEPT", "ACCEPT", started=1.0)   # started before the card
        self.assertFalse(gates.gate_status(self.con, pack, "p-stage")["ok"])

    def test_per_stage_freshness(self):
        self.project("p-nov", stage="1-novelty")
        c = self.con
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('p-nov','novelty','1-novelty','{}','done',0)")
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('nov1', last_insert_rowid(), 'novelty_searcher', 0, 'passed', 1)")
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('p-nov','novelty','1-novelty','{}','nov1','runner',?)", (time.time(),))
        time.sleep(0.01)
        self._verdict_run("p-nov", "n1", "ACCEPT", "ACCEPT", "ACCEPT", stage="1-novelty")
        self.assertTrue(gates.gate_status(self.con, pack, "p-nov")["ok"])
        time.sleep(0.01)
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('p-nov','novelty','1-novelty','{}','nov1','runner',?)", (time.time(),))
        self.assertFalse(gates.gate_status(self.con, pack, "p-nov")["ok"])

    def test_relabelled_confirmatory_card_does_not_advance(self):
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # the card makes the project confirmatory: runs need committed code
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)
        self.addCleanup(self.lift_hold())   # the card rule is tested here, not the hold
        self.project("p-relabel")
        os.environ["FAKE_CARD_MODE"] = "confirmatory"
        r, _ = self.run_one("p-relabel", "synthesize", "synth_ok")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self._card("p-relabel", mode="exploratory", writer=None)   # a hand-written relabel counts for nothing
        r, _ = self.run_one("p-relabel", "lab_head", "head_approve")
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertIn("not exploratory", r["reason"])

    def test_stage_table_per_mode(self):
        ex, co = pack.stages("exploratory"), pack.stages("confirmatory")
        self.assertNotIn("owner", ex["3-design"])
        self.assertEqual(ex["9-paper-review"]["next"], "reported")
        self.assertNotIn("10-release", ex)
        self.assertTrue(co["0-question"]["owner"] and co["3-design"]["owner"] and co["10-release"]["owner"])
        self.project("p-lab")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='p-lab'")
        self.assertFalse(gates.gate_status(self.con, pack, "p-lab")["ok"])

    def test_dirty_factory_tree_refused_for_confirmatory(self):
        self.project("p-dirty", mode="confirmatory")
        orig, loaded = runner.code_sha, runner._code_loaded
        runner.code_sha, runner._code_loaded = (lambda: "abc+dirty:123"), None   # the worker loads the dirty code
        undo = self.lift_hold()
        try:
            r, _ = self.run_one("p-dirty", "critic", "critic_ok")
        finally:
            runner.code_sha, runner._code_loaded = orig, loaded
            undo()
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertIn("uncommitted", r["reason"])

    def test_confirmatory_hold(self):
        """Outside test mode every confirmatory task is refused and the confirmation part stays shut,
        an exploratory task runs, and only the owner's lift from the terminal opens it."""
        if "FACTORY_TEST" in os.environ:   # in the full suite another module's test kit set test mode for the process
            self.addCleanup(os.environ.__setitem__, "FACTORY_TEST", os.environ.pop("FACTORY_TEST"))
        self.assertEqual(owner_actions.confirmatory_hold(self.con), owner_actions.HOLD_REASON)
        self.project("p-hold", stage="3-design", mode="confirmatory")
        r, tid = self.run_one("p-hold", "critic", "critic_ok")
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertIn(owner_actions.HOLD_REASON, r["reason"])
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "quarantine")
        with self.assertRaisesRegex(data.DataError, "confirmatory hold: known gaps"):
            data.release_confirm(self.con, "p-hold", "any-key")
        self.project("p-hold-ex")
        r, _ = self.run_one("p-hold-ex", "critic", "critic_ok")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        # no other path writes the lift: `factory decide` refuses the scope, a Claude session or the web is refused
        with self.assertRaisesRegex(SystemExit, "lift-hold"):
            cli.main(["decide", "--text", "lift", "--scope", "confirmatory hold", "--source", "factory lift-hold", "--writer", "operator"])
        for k, v in (("CLAUDECODE", "1"), ("FACTORY_CHANNEL", "web"), ("FACTORY_RUN_ID", "r1")):
            old = os.environ.get(k)
            os.environ[k] = v
            try:
                self.assertEqual(owner_actions.lift_hold(self.con, "x")["status"], "refused", k)
            finally:
                os.environ.pop(k) if old is None else os.environ.__setitem__(k, old)
        # with the env variables unset (`env -u CLAUDECODE`): no terminal is refused, a wrong phrase is refused
        with mock.patch.dict(os.environ):
            for k in ("CLAUDECODE", "FACTORY_CHANNEL", "FACTORY_RUN_ID"):
                os.environ.pop(k, None)
            with mock.patch("factory.core.gates.open", create=True, side_effect=OSError("no tty")):
                self.assertEqual(owner_actions.lift_hold(self.con, "x"), {"status": "refused", "why": "no interactive terminal"})
            with mock.patch("factory.core.gates.open", mock.mock_open(read_data="lift the hold\n"), create=True):
                self.assertEqual(owner_actions.lift_hold(self.con, "x"), {"status": "refused", "why": "not confirmed"})
        self.assertTrue(owner_actions.confirmatory_hold(self.con))
        undo = self.lift_hold()
        try:
            self.assertEqual(owner_actions.confirmatory_hold(self.con), "")
            lifted = self.con.execute("SELECT verbatim FROM decisions WHERE scope=? AND still_holds=1", (owner_actions.HOLD_SCOPE,)).fetchone()
            self.assertIn(f"on code {runner.code_sha()}", lifted[0])   # the lift names the code it was made on
            self.project("p-hold2", stage="3-design", mode="confirmatory")   # p-hold waits behind its quarantined task
            r, _ = self.run_one("p-hold2", "critic", "critic_ok")
            self.assertNotIn("confirmatory hold", r["reason"] or "")
        finally:
            undo()
        self.assertTrue(owner_actions.confirmatory_hold(self.con))

    def test_code_change_ends_the_worker(self):
        """A tracked file changes between two tasks. The worker ends after the first, a fresh worker
        runs the second with the new hash, and a change it did not see yet at the lease is refused with both hashes."""
        src = TMP / "code-copy"
        (src / "factory").mkdir(parents=True)
        f = src / "factory" / "x.py"

        def commit(text):
            f.write_text(text)
            subprocess.run(["git", "-C", str(src), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", text], check=True)
        subprocess.run(["git", "init", "-q", str(src)], check=True)
        commit("A = 1\n")
        root, loaded, real = runner.CODE_ROOT, runner._code_loaded, runner.run_task
        runner.CODE_ROOT, runner._code_loaded = src / "factory", None   # a fresh worker on the copy

        def run_then_merge(con, pk, task):
            rid = real(con, pk, task)
            commit("A = 2\n")   # a merge between two tasks
            return rid
        try:
            self.project("p-code")
            os.environ["FAKE_SCENARIO"] = "critic_ok"
            ids = []
            for _ in range(2):
                self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('p-code','critic','0-question','{}',?)", (time.time(),))
                ids.append(self.con.execute("SELECT last_insert_rowid()").fetchone()[0])
            runner.run_task = run_then_merge
            try:
                done = runner.work(self.con, pack, 5, "p-code")
            finally:
                runner.run_task = real
            self.assertEqual(len(done), 1, "the worker ends after its current task")
            r1 = self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()
            old = r1["code_sha"]
            tool = json.loads(r1["tooling"])
            self.assertEqual((r1["outcome"], tool["code_loaded"], tool["code_disk"]), ("passed", old, old))
            self.assertEqual((tool["code_disk_end"], tool["mixed"]), (old, False))   # the merge came after the run end
            self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (ids[1],)).fetchone()[0], "queued")
            runner._code_loaded = None   # a new worker process loads the code again
            new = runner.code_loaded()
            self.assertNotEqual(new, old)
            r2 = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 5, "p-code")[0],)).fetchone()
            self.assertEqual((r2["task"], r2["outcome"], r2["code_sha"]), (ids[1], "passed", new))
            self.assertEqual((json.loads(r2["tooling"])["code_loaded"], json.loads(r2["tooling"])["code_disk"]), (new, new))
            # a merge after the end check but before the next lease: the task is refused with both hashes and requeued
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('p-code','critic','0-question','{}',?)", (time.time(),))
            t3 = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
            runner._code_loaded = old   # this worker still runs the old code
            done = runner.work(self.con, pack, 5, "p-code")
            r3 = self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()
            self.assertEqual(len(done), 1)
            self.assertEqual((r3["task"], r3["outcome"], r3["code_sha"]), (t3, "skipped", old))
            self.assertEqual(json.loads(r3["tooling"]), {"code_loaded": old, "code_disk": new, "task_type": "critic"})
            self.assertEqual(self.con.execute("SELECT status, infra_retries FROM tasks WHERE id=?", (t3,)).fetchone()[:], ("queued", None))   # no retry counted
            runner._code_loaded = None
            r4 = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 5, "p-code")[0],)).fetchone()
            self.assertEqual((r4["task"], r4["outcome"], r4["code_sha"]), (t3, "passed", new))
            # a merge during the run: the end hash differs and the run is marked mixed
            sup = runner._supervise

            def merge_during_run(*a):
                commit("A = 3\n")
                return sup(*a)
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('p-code','critic','0-question','{}',?)", (time.time(),))
            runner._supervise = merge_during_run
            try:
                r5 = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 5, "p-code")[0],)).fetchone()
            finally:
                runner._supervise = sup
            tool = json.loads(r5["tooling"])
            self.assertEqual((r5["code_sha"], tool["code_disk"], tool["mixed"]), (new, new, True))
            self.assertNotEqual(tool["code_disk_end"], new)
        finally:
            runner.CODE_ROOT, runner._code_loaded, runner.run_task = root, loaded, real
        self.assertEqual(runner.code_sha(), runner.code_sha())   # the hash of the real tree is stable, so mixed means a change

    def test_amend_must_change_the_named_file(self):
        repo = self.project("p-amend")
        (repo / "docs").mkdir(); (repo / "docs/README.md").write_text("x\n"); (repo / "docs/PLAN.md").write_text("p\n")
        runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "docs")
        r, _ = self.run_one("p-amend", "amend", "amend_other", json.dumps({"artifact": "docs/PLAN.md"}))
        self.assertEqual(r["outcome"], "failed")
        self.assertIn("not among the files this run changed", r["reason"])

    def test_merge_refuses_diff_that_differs_from_record(self):
        """@relation(SF-CORE-006, scope=function)"""
        repo = self.project("p-diff")
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        wt = TMP / "wt-diff"
        runner.git(repo, "worktree", "add", "-q", "-b", "run/diff", str(wt), base)
        (wt / "a.md").write_text("a"); (wt / "b.md").write_text("b")
        ok, why, _ = runner.merge(repo, wt, "run/diff", base, "diff", expected=["a.md"])
        self.assertFalse(ok); self.assertIn("recorded", why)
        self.assertEqual(runner.git(repo, "rev-parse", "HEAD").stdout.strip(), base)
        runner.cleanup_worktree(repo, "diff", "run/diff")

    # ---------------- failure rules ----------------
    def test_revise_loop_stops_at_the_limit(self):
        self.project("p-rev")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='p-rev'")   # labs: no lab head task after a REVISE
        for _ in range(pack.LIMITS["exploratory"]["revise"]):   # a lab is exploratory
            r, _ = self.run_one("p-rev", "critic", "critic_revise")
            self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-rev'").fetchone()[0], "waiting")
        ip = self.con.execute("SELECT * FROM records WHERE project='p-rev' AND kind='interaction_point'").fetchone()
        self.assertTrue(json.loads(ip["body"])["action"].startswith("revise_limit"))
        r, _ = self.run_one("p-rev", "critic", "critic_ok")
        self.assertIsNone(r)                                   # a waiting project runs nothing
        cli.main(["answer", str(ip["id"]), json.loads(ip["body"])["options"][0], "--writer", "test", "--source", "test"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-rev'").fetchone()[0], "active")

    def test_idempotent_rerun_is_skipped(self):
        self.project("p-idem")
        r1, tid = self.run_one("p-idem", "panel_unprimed", "critic_ok", json.dumps({"artifact": "README.md"}))
        self.assertEqual(r1["outcome"], "passed", r1["reason"])
        self.con.execute("UPDATE tasks SET status='queued' WHERE id=?", (tid,))
        r2 = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, "p-idem")[0],)).fetchone()
        self.assertEqual(r2["outcome"], "skipped")
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "done")

    def test_backup_restore_gives_same_audit(self):
        self.project("p-bak")
        self.run_one("p-bak", "synthesize", "synth_ok")
        before = audit.text(self.con)
        out = backup.backup(self.con, TMP / "backups")
        restored = backup.restore(out, TMP / "restored")
        c2 = db.connect(restored / "ledger.sqlite")
        after = audit.text(c2)
        c2.close()
        self.assertEqual(before, after)
        self.assertTrue((restored / "projects" / "p-bak" / ".git").exists())

    def test_guard_that_fails_blocks_the_call(self):
        """Claude Code lets a call through when a hook hangs or does not start, unless the hook says onFailure: block (2.1.295 or later)."""
        with tempfile.TemporaryDirectory() as d:
            s = json.loads(runner.settings_file(Path(d), ["Read"]).read_text())
        hooks = [h for m in s["hooks"]["PreToolUse"] for h in m["hooks"]]
        self.assertTrue(hooks and all(h["onFailure"] == "block" for h in hooks))
        self.assertGreaterEqual(tuple(map(int, runner.CLAUDE_VERSION.split("."))), (2, 1, 295))


if __name__ == "__main__":
    unittest.main(verbosity=2)
