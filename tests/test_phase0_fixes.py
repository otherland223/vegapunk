"""Tests for the Phase 0 adjudication fixes (docs/review/factory-phase0/ADJUDICATION.md in studies).

Run: python3 -m unittest tests.test_phase0_fixes  (from the repo root)
"""
import json, os, shutil, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p0f-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import audit, backup, db, gates, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests import hold_testkit  # noqa: E402


class Fixes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_SLEEP", "FAKE_CARD_MODE", "FAKE_CHILD_PIDFILE", "FACTORY_ALLOW_DIRTY_TEST"):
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

    def findings(self, pid):
        return [f for f in audit.run(self.con)[0] if pid in f[1] or any(
            r["id"] in f[1] for r in self.con.execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=?", (pid,)))]

    # 1 C1: a real (fake-runner) critic opens the gate, and the audit is clean
    def test_c1_stream_json_verdict_opens_gate(self):
        self.project("x-c1")
        r, _ = self.run_one("x-c1", "synthesize", "synth_ok")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        r, _ = self.run_one("x-c1", "critic", "critic_ok")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        lines = (runner.RUNS_ROOT / r["id"] / "result.json").read_text().splitlines()
        self.assertGreater(len(lines), 1)                                  # really stream-json
        self.assertTrue(gates.gate_status(self.con, pack, "x-c1")["ok"])
        self.assertEqual([f for f in self.findings("x-c1") if f[0] in ("forged?", "mismatch", "tampered")], [])

    # 2 M3: a child that ignores SIGINT and SIGTERM is gone after the run
    def test_m3_signal_ignoring_child_is_killed(self):
        self.project("x-hung")
        pidfile = TMP / "child.pid"
        os.environ["FAKE_CHILD_PIDFILE"] = str(pidfile)
        old = pack.TASK_TYPES["critic"].get("timeout_s")
        pack.TASK_TYPES["critic"]["timeout_s"] = 2
        try:
            r, _ = self.run_one("x-hung", "critic", "hung")
        finally:
            pack.TASK_TYPES["critic"]["timeout_s"] = old if old else 3000
        self.assertEqual(r["failure_class"], "budget")
        time.sleep(0.5)
        st = subprocess.run(["ps", "-o", "stat=", "-p", pidfile.read_text()], capture_output=True, text=True).stdout.strip()
        self.assertTrue(st == "" or st.startswith("Z"), st)

    # 3 U-4: pilot workers run in their own session
    def test_u4_workers_in_own_session(self):
        seen = {}
        real = subprocess.Popen
        class Rec:
            def __init__(self, *a, **k):
                seen.update(k); self.pid = 1
            def wait(self):
                return 0
        self.project("x-sess")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('x-sess','critic','0-question','{}',?)", (time.time(),))
        runner.subprocess.Popen = Rec
        try:
            runner.work_parallel(pack, 1)
        finally:
            runner.subprocess.Popen = real
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='x-sess'")
        self.assertTrue(seen.get("start_new_session"))

    # 4 M5: the reaper ends the run while the worker lives: no crash, hash kept in an event
    def test_m5_reaped_live_worker_keeps_hash(self):
        self.project("x-reap")
        os.environ["FAKE_SLEEP"] = "3"
        def reap_it():
            c = db.connect()
            c.execute("UPDATE runs SET ended=?, outcome='failed', reason='reaped' WHERE ended IS NULL AND task IN "
                      "(SELECT id FROM tasks WHERE project='x-reap')", (time.time(),))
            c.execute("UPDATE tasks SET status='queued', lease_token=NULL WHERE project='x-reap' AND status='running'")
            c.close()
        threading.Timer(1.0, reap_it).start()
        r, tid = self.run_one("x-reap", "critic", "slow")
        self.assertEqual(r["reason"], "reaped")
        ev = self.con.execute("SELECT body FROM events WHERE kind='lease_lost' AND body LIKE ?", (f'%{r["id"]}%',)).fetchone()
        self.assertTrue(ev and json.loads(ev["body"])["result_sha"])
        self.assertFalse(self.con.execute("SELECT 1 FROM events WHERE kind='runner_exception' AND body LIKE ?", (f'%{tid}%',)).fetchone())
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    # 5 U-3: pilot ends when a round starts no run
    def test_u3_pilot_stops_on_held_tasks(self):
        self.project("x-spin")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('x-spin','critic','0-question','{}','hold',?)", (time.time(),))
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('x-spin','critic','0-question','{}',?)", (time.time(),))
        self.con.execute("UPDATE projects SET status='paused' WHERE id!='x-spin'")
        try:
            p = subprocess.run([sys.executable, "-m", "factory.cli", "pilot"], cwd=ROOT, timeout=90, capture_output=True, text=True)
        finally:
            self.con.execute("UPDATE projects SET status='active' WHERE status='paused'")
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='x-spin'")
        self.assertEqual(p.returncode, 0, p.stderr[-500:])

    # 6 M4: a changed main is a new input
    def test_m4_changed_repo_is_not_skipped(self):
        repo = self.project("x-idem")
        r1, tid = self.run_one("x-idem", "panel_unprimed", "critic_ok", json.dumps({"artifact": "README.md"}))
        self.assertEqual(r1["outcome"], "passed", r1["reason"])
        (repo / "README.md").write_text("changed\n"); runner.git(repo, "commit", "-qam", "edit")
        self.con.execute("UPDATE tasks SET status='queued' WHERE id=?", (tid,))
        r2 = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, "x-idem")[0],)).fetchone()
        self.assertEqual(r2["outcome"], "passed")

    # 7 M1: a second synthesizer run cannot relabel a confirmatory card
    def test_m1_card_stays_confirmatory(self):
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # the card makes the project confirmatory (Phase 6): runs need committed code
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)
        self.addCleanup(hold_testkit.lift(self.con))   # the card rule is tested here, not the confirmatory hold (8.5)
        self.project("x-mode")
        os.environ["FAKE_CARD_MODE"] = "confirmatory"
        self.run_one("x-mode", "synthesize", "synth_ok")
        os.environ["FAKE_CARD_MODE"] = "exploratory"
        self.run_one("x-mode", "synthesize", "synth_ok")
        r, _ = self.run_one("x-mode", "lab_head", "head_approve")
        self.assertEqual(r["failure_class"], "policy")
        self.run_one("x-mode", "critic", "critic_ok")
        g = gates.gate_status(self.con, pack, "x-mode")
        self.assertFalse(g["ok"]); self.assertTrue(any("owner" in m for m in g["missing"]))

    # 8 m1: factory lab makes a lab that never advances
    def test_m1_cli_lab_kind(self):
        ch = TMP / "charter.md"; ch.write_text("charter")
        cli.main(["lab", "labZ-test", "--title", "z", "--charter-file", str(ch)])
        self.assertEqual(self.con.execute("SELECT kind FROM projects WHERE id='labZ-test'").fetchone()[0], "lab")
        self.assertIn("lab does not advance", gates.gate_status(self.con, pack, "labZ-test")["missing"][0])

    # 9 M2: REVISE counts restart after an ACCEPT
    def test_m2_revise_count_since_accept(self):
        self.project("x-rev")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='x-rev'")   # labs: no lab head task after a REVISE
        self.run_one("x-rev", "critic", "critic_revise")
        self.run_one("x-rev", "critic", "critic_ok")
        for _ in range(pack.LIMITS["exploratory"]["revise"] - 1):   # D-044: a lab is exploratory
            self.run_one("x-rev", "critic", "critic_revise")
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='x-rev'").fetchone()[0], "active")
        self.run_one("x-rev", "critic", "critic_revise")
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='x-rev'").fetchone()[0], "waiting")

    # fixcheck residual: an owner extension counts for one REVISE cycle only
    def test_revise_extension_resets_after_accept(self):
        self.project("x-ext")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='x-ext'")   # labs: no lab head task after a REVISE
        for _ in range(pack.LIMITS["exploratory"]["revise"]):   # D-044: a lab is exploratory
            self.run_one("x-ext", "critic", "critic_revise")
        ip = self.con.execute("SELECT id, body FROM records WHERE project='x-ext' AND kind='interaction_point'").fetchone()
        cli.main(["answer", str(ip["id"]), json.loads(ip["body"])["options"][0], "--writer", "test", "--source", "test"])
        self.run_one("x-ext", "critic", "critic_ok")
        for _ in range(pack.LIMITS["exploratory"]["revise"]):
            self.run_one("x-ext", "critic", "critic_revise")
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='x-ext'").fetchone()[0], "waiting")

    # 10 m2: an interaction point may change only its body
    def test_m2_interaction_point_body_only(self):
        self.project("x-ip")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('x-ip','interaction_point','0-question','{}','runner',1)")
        rid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.con.execute("UPDATE records SET body='{\"status\": \"applied\"}' WHERE id=?", (rid,))
        for sql in ("UPDATE records SET kind='verdict' WHERE id=?", "UPDATE records SET writer='owner' WHERE id=?",
                    "UPDATE records SET run='x' WHERE id=?", "UPDATE records SET created=2 WHERE id=?"):
            with self.assertRaises(sqlite3.DatabaseError):
                self.con.execute(sql, (rid,))

    # 11 U-13: tools outside the role list are blocked, StructuredOutput is not
    def test_u13_guard_tool_list(self):
        wt = TMP / "gwt"; wt.mkdir(exist_ok=True)
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"))
        def call(tool, inp):
            return subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                                  capture_output=True, text=True, env=env).returncode
        self.assertEqual(call("Bash", {"command": "ls"}), 2)
        self.assertEqual(call("SomeNewTool", {}), 2)
        self.assertEqual(call("Write", {"file_path": str(wt / "x.md")}), 2)
        self.assertEqual(call("StructuredOutput", {"verdict": "ACCEPT"}), 0)
        self.assertEqual(call("Read", {"file_path": str(wt / "x.md")}), 0)
        env.pop("FACTORY_TOOLS")
        self.assertEqual(call("Read", {"file_path": str(wt / "x.md")}), 2)   # missing list fails closed

    # 12 m8: a notes file that this run did not write fails
    def test_m8_notes_file_must_be_written(self):
        self.project("x-notes")
        r, _ = self.run_one("x-notes", "scout", "scout_readme")
        self.assertEqual(r["outcome"], "failed")
        self.assertIn("not among the files this run changed", r["reason"])

    # 13 m4: killed runs count their estimate
    def test_m4_daily_spend_counts_estimate(self):
        before = runner.spent_today(self.con)
        self.project("x-cost")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('x-cost','critic','0-question','{}','done',0)")
        self.con.execute("INSERT INTO runs(id, task, role, started, est_cost_usd) VALUES('cost1', last_insert_rowid(), 'critic', ?, 2.0)", (time.time(),))
        self.assertAlmostEqual(runner.spent_today(self.con) - before, 2.0)

    # 14 m5: advance keeps a waiting project waiting
    def test_m5_advance_keeps_status(self):
        self.project("x-adv")
        r, _ = self.run_one("x-adv", "synthesize", "synth_ok")
        self.run_one("x-adv", "critic", "critic_ok")
        self.con.execute("UPDATE projects SET status='waiting' WHERE id='x-adv'")
        g = gates.advance(self.con, pack, "x-adv")
        self.assertTrue(g["ok"])
        self.assertEqual(tuple(self.con.execute("SELECT stage, status FROM projects WHERE id='x-adv'").fetchone()), ("1-novelty", "waiting"))

    # 15 m6: the dirty-tree bypass shows in the tooling record
    def test_m6_dirty_override_recorded(self):
        self.project("x-dirty", mode="confirmatory")
        self.addCleanup(hold_testkit.lift(self.con))   # the override is tested here, not the confirmatory hold (8.5)
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"
        r, _ = self.run_one("x-dirty", "critic", "critic_ok")
        self.assertTrue(json.loads(r["tooling"])["dirty_override"])

    # 16 U-14: non-object JSON lines are skipped
    def test_u14_parse_output_skips_non_objects(self):
        out, partial = runner.parse_output('429\n"x"\n{"type": "assistant", "message": {"id": "a", "usage": {"output_tokens": 3}}}\n'
                                           '{"type": "result", "structured_output": {"verdict": "ACCEPT"}}\n')
        self.assertEqual(out["structured_output"]["verdict"], "ACCEPT")
        self.assertEqual(partial["output_tokens"], 3)

    # 17 M6: a real restore, read by a fresh process, gives the audit from before the loss
    def test_m6_restore_in_fresh_process(self):
        self.project("x-bak")
        r, _ = self.run_one("x-bak", "synthesize", "synth_ok")
        self.run_one("x-bak", "critic", "critic_ok")
        before = audit.text(self.con)
        out = backup.backup(self.con, TMP / "backups")
        with self.assertRaises(SystemExit):
            backup.restore(out)                                   # no STOP file: refused
        crit = self.con.execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='x-bak' AND u.role='critic'").fetchone()[0]
        shutil.rmtree(runner.RUNS_ROOT / crit)                    # loss in the live state
        self.assertNotEqual(audit.text(self.con), before)
        restored = backup.restore(out, TMP / "restored")
        code = ("import sys; sys.path.insert(0, %r); from factory.core import db, audit; print(audit.text(db.connect()), end='')" % str(ROOT))
        p = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, FACTORY_STATE=str(restored)), capture_output=True, text=True)
        self.assertEqual(p.stdout, before, p.stderr[-500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
