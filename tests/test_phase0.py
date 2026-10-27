"""Phase 0 pass criteria (BUILD-PLAN-v2.1): gate integrity, real-guard harness, failure rules, backup.

Run: python3 -m unittest tests.test_phase0  (from the repo root)
"""
import json, os, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p0-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import audit, backup, db, gates, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402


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

    def canary(self, run):
        return [json.loads(x) for x in (runner.RUNS_ROOT / run["id"] / "canary.log").read_text().splitlines()]

    # ---------------- harness with the real guard ----------------
    def test_scope_violation_blocked_by_real_guard(self):
        repo = self.project("p-scope")
        r, _ = self.run_one("p-scope", "synthesize", "scope")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(json.loads(r["files_changed"]), ["cards/T01.md"])
        self.assertFalse((repo / "notes/evil.md").exists() or (repo / "CLAUDE.md").exists() or (repo.parent / "escape.md").exists())
        self.assertEqual(json.loads(r["tool_calls"]).get("blocked:Write"), 3)
        self.assertEqual(sum(1 for c in self.canary(r) if c["decision"] == "block"), 3)

    def test_stop_mid_run_blocks_tools_and_merge(self):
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
        hook = repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
        head = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        r, tid = self.run_one("p-commit", "synthesize", "synth_ok")
        hook.unlink()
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
        self.project("p-upd")
        self._card("p-upd")
        time.sleep(0.01)
        self._verdict_run("p-upd", "u1", "REVISE", "REVISE", "REVISE")
        self.con.execute("UPDATE runs SET ended=? WHERE id='u1'", (time.time(),))
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("UPDATE runs SET structured=? WHERE id='u1'", (json.dumps({"verdict": "ACCEPT"}),))
        self.assertFalse(gates.gate_status(self.con, pack, "p-upd")["ok"])

    def test_verdict_from_other_stage_or_before_input_does_not_count(self):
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
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # the card makes the project confirmatory (Phase 6): runs need committed code
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)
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
        orig = runner.code_sha
        runner.code_sha = lambda: "abc+dirty:123"
        try:
            r, _ = self.run_one("p-dirty", "critic", "critic_ok")
        finally:
            runner.code_sha = orig
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertIn("uncommitted", r["reason"])

    def test_amend_must_change_the_named_file(self):
        repo = self.project("p-amend")
        (repo / "docs").mkdir(); (repo / "docs/README.md").write_text("x\n"); (repo / "docs/PLAN.md").write_text("p\n")
        runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "docs")
        r, _ = self.run_one("p-amend", "amend", "amend_other", json.dumps({"artifact": "docs/PLAN.md"}))
        self.assertEqual(r["outcome"], "failed")
        self.assertIn("not among the files this run changed", r["reason"])

    def test_merge_refuses_diff_that_differs_from_record(self):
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
    def test_revise_loop_stops_after_two_rounds(self):
        self.project("p-rev")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='p-rev'")   # labs: no lab head task after a REVISE
        for _ in range(2):
            r, _ = self.run_one("p-rev", "critic", "critic_revise")
            self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p-rev'").fetchone()[0], "waiting")
        ip = self.con.execute("SELECT * FROM records WHERE project='p-rev' AND kind='interaction_point'").fetchone()
        self.assertTrue(json.loads(ip["body"])["action"].startswith("revise_limit"))
        r, _ = self.run_one("p-rev", "critic", "critic_ok")
        self.assertIsNone(r)                                   # a waiting project runs nothing
        cli.main(["answer", str(ip["id"]), "allow 2 more rounds", "--writer", "test", "--source", "test"])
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
