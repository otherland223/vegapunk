"""End-to-end runner tests with a fake `claude` on PATH (no cost, real runner, git and ledger)."""
import json, os, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-e2e-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, gates, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

GUARD = runner.GUARD


def guard(tool, inp, wt, scope=(), frozen=(), env_extra=None):
    env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read","Write","Edit","MultiEdit","NotebookEdit","Glob","Grep","WebSearch","WebFetch"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE=json.dumps(list(scope)), FACTORY_FROZEN=json.dumps(list(frozen)),
               FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"))
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                          capture_output=True, text=True, env=env).returncode


class E2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def test_the_home_folder_is_outside(self):
        """@relation(SF-CORE-004, scope=function)"""
        wt = Path(tempfile.mkdtemp(dir=TMP))
        for tool, inp in (("Read", {"file_path": "~/x"}), ("Glob", {"pattern": "*", "path": "~/x"}), ("Glob", {"pattern": "{~/x,notes}/*"}), ("Glob", {"pattern": "{notes,/etc}/*"}),
                          ("Glob", {"pattern": "{../..,x}/*"}), ("Grep", {"pattern": "a", "glob": "{x,~/y}"}), ("Grep", {"pattern": "a", "path": "~"})):
            self.assertEqual(guard(tool, inp, wt), 2, inp)
        for tool, inp in (("Read", {"file_path": "a~b.md"}), ("Glob", {"pattern": "{docs,src}/**/*.{md,py}"}), ("Glob", {"pattern": "x..y/*"})):
            self.assertEqual(guard(tool, inp, wt), 0, inp)

    def project(self, pid, stage="0-question", mode="exploratory"):
        cli.cmd_project(self.con, pid, pid, "t", stage, mode, "charter")
        return Path(self.con.execute("SELECT repo FROM projects WHERE id=?", (pid,)).fetchone()["repo"])

    def run_one(self, pid, ttype, scenario, inp="{}"):
        os.environ["FAKE_SCENARIO"] = scenario
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                         (pid, ttype, self.con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0], inp, time.time()))
        rid = runner.work(self.con, pack, 1, pid)[0]
        return self.con.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()

    def test_success_is_fully_traced(self):
        repo = self.project("e-ok")
        r = self.run_one("e-ok", "synthesize", "synth_ok")
        self.assertEqual((r["outcome"], r["merged"]), ("passed", 1), r["reason"])
        self.assertTrue(r["commit_sha"] and r["base_sha"] and r["code_sha"] and r["prompt_sha"] and r["result_sha"])
        self.assertEqual(json.loads(r["files_changed"]), ["cards/T01.md"])
        self.assertIn("Write", json.loads(r["tool_calls"]))
        tool = json.loads(r["tooling"]); self.assertTrue(tool["claude_version"].startswith("2.1.319"))
        self.assertAlmostEqual(r["cost_usd"], 0.0123)
        self.assertTrue((repo / "cards/T01.md").exists())
        self.assertEqual(runner.git(repo, "rev-parse", "HEAD").stdout.strip(), r["commit_sha"])
        recs = self.con.execute("SELECT kind, writer FROM records WHERE run=?", (r["id"],)).fetchall()
        self.assertTrue(recs and all(x["writer"] == "runner" for x in recs))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM forecasts WHERE run=?", (r["id"],)).fetchone()[0], 1)

    def test_frozen_file_never_reaches_main(self):
        repo = self.project("e-frz")
        (repo / "docs").mkdir(); (repo / "docs/FROZEN.md").write_text("frozen\n")
        runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "frozen doc")
        self.con.execute("INSERT INTO frozen(project, path, sha256, reason, writer, created) VALUES(?,?,?,?,?,?)",
                         ("e-frz", "docs/FROZEN.md", runner.sha_file(repo / "docs/FROZEN.md"), "test", "test", 0))
        r = self.run_one("e-frz", "amend", "frozen", json.dumps({"artifact": "docs/FROZEN.md", "new": "docs/NEW.md"}))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertEqual((repo / "docs/FROZEN.md").read_text(), "frozen\n")
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (r["task"],)).fetchone()[0], "quarantine")

    def test_missing_output_fails_and_retries(self):
        self.project("e-miss")
        r = self.run_one("e-miss", "critic", "missing")
        self.assertEqual((r["outcome"], r["failure_class"], r["merged"]), ("failed", "check", 0))

    def test_usage_limit_pauses_without_retry_cost(self):
        self.project("e-use")
        r = self.run_one("e-use", "critic", "usage")
        t = self.con.execute("SELECT * FROM tasks WHERE id=?", (r["task"],)).fetchone()
        self.assertEqual((r["failure_class"], t["status"], t["check_retries"]), ("infra", "queued", 0))
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='e-use'").fetchone()[0], "paused_limit")
        self.assertIsNone(r["cost_usd"])

    def test_crash_inside_run_does_not_kill_worker(self):
        self.project("e-crash")
        orig = runner.post_run_checks
        runner.post_run_checks = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("seeded crash"))
        try:
            r = self.run_one("e-crash", "critic", "critic_ok")
        finally:
            runner.post_run_checks = orig
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "infra"))
        self.assertIn("seeded crash", r["reason"])

    def test_budget_class(self):
        self.project("e-bud")
        r = self.run_one("e-bud", "critic", "budget")
        self.assertEqual(r["failure_class"], "budget")

    def test_version_pin(self):
        self.project("e-ver")
        os.environ["FAKE_VERSION"] = "9.9.9 (Claude Code)"
        try:
            r = self.run_one("e-ver", "critic", "critic_ok")
        finally:
            os.environ.pop("FAKE_VERSION")
        self.assertEqual(r["failure_class"], "policy")

    def test_reap_during_live_run_is_harmless(self):
        repo = self.project("e-live")
        os.environ["FAKE_SCENARIO"] = "slow"; os.environ["FAKE_SLEEP"] = "4"
        self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES('e-live','critic','0-question',?)", (time.time(),))
        res = {}
        th = threading.Thread(target=lambda: res.setdefault("rid", runner.work(db.connect(), pack, 1, "e-live")[0]))
        th.start(); time.sleep(1.5)
        other = db.connect()
        for _ in range(5):
            runner.reap(other); time.sleep(0.3)
        th.join(30)
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (res["rid"],)).fetchone()
        self.assertEqual((r["outcome"], r["merged"]), ("passed", 1), r["reason"])
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='e-live'").fetchone()[0], 1)

    def test_strict_order_and_dependencies(self):
        self.project("e-ord")
        c = self.con
        c.execute("INSERT INTO tasks(project, type, stage, created, status) VALUES('e-ord','critic','0-question',0,'hold')")
        c.execute("INSERT INTO tasks(project, type, stage, created) VALUES('e-ord','critic','0-question',0)")
        self.assertIsNone(runner.lease_next(c, "e-ord"))   # an earlier task on hold blocks the project
        held = c.execute("SELECT id FROM tasks WHERE project='e-ord' AND status='hold'").fetchone()[0]
        cli.main(["task", str(held), "finish", "--reason", "test", "--writer", "test"])
        t = runner.lease_next(c, "e-ord"); self.assertIsNotNone(t)
        c.execute("UPDATE tasks SET status='done' WHERE id=?", (t["id"],))
        c.execute("INSERT INTO tasks(project, type, stage, created, depends_on) VALUES('e-ord','critic','0-question',0, '[999999]')")
        self.assertIsNone(runner.lease_next(c, "e-ord"))   # dependency not done

    def test_owner_reject_revokes_approve(self):
        self.project("e-own", "3-design", "confirmatory")
        c = self.con
        for v in ("approve", "reject"):
            c.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, created) VALUES('e-own','3-design','x',?,1,?)", (v, time.time()))
        g = gates.gate_status(c, pack, "e-own")
        self.assertTrue(any("owner verdict" in m for m in g["missing"]))

    def test_crash_after_merge_holds_instead_of_requeue(self):
        repo = self.project("e-cam")
        orig = pack.ingest
        pack.ingest = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("seeded ledger failure"))
        try:
            r = self.run_one("e-cam", "synthesize", "synth_ok")
        finally:
            pack.ingest = orig
        t = self.con.execute("SELECT status FROM tasks WHERE id=?", (r["task"],)).fetchone()[0]
        self.assertEqual((r["merged"], r["outcome"], t), (1, "merged_unrecorded", "hold"))
        self.assertTrue((repo / "cards/T01.md").exists())
        self.assertTrue(self.con.execute("SELECT 1 FROM records WHERE project='e-cam' AND kind='interaction_point'").fetchone())

    def test_lost_lease_kills_child_and_changes_nothing(self):
        self.project("e-lease")
        os.environ["FAKE_SCENARIO"] = "slow"; os.environ["FAKE_SLEEP"] = "8"
        self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES('e-lease','critic','0-question',?)", (time.time(),))
        old = runner.LEASE_SECONDS
        res = {}
        th = threading.Thread(target=lambda: res.setdefault("rid", runner.work(db.connect(), pack, 1, "e-lease")[0]))
        th.start(); time.sleep(1.5)
        other = db.connect()
        other.execute("UPDATE tasks SET lease_token='someone-else' WHERE project='e-lease'")
        th.join(90)
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (res["rid"],)).fetchone()
        t = self.con.execute("SELECT * FROM tasks WHERE project='e-lease'").fetchone()
        self.assertEqual(r["merged"], 0)
        self.assertIn("lease lost", r["reason"])
        self.assertEqual((t["status"], t["lease_token"]), ("running", "someone-else"))

    def test_heartbeat_kills_child_when_lease_is_lost(self):
        self.project("e-hb")
        os.environ["FAKE_SCENARIO"] = "slow"; os.environ["FAKE_SLEEP"] = "20"
        self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES('e-hb','critic','0-question',?)", (time.time(),))
        old = runner.HEARTBEAT_SECONDS; runner.HEARTBEAT_SECONDS = 0.5
        res = {}
        try:
            th = threading.Thread(target=lambda: res.setdefault("rid", runner.work(db.connect(), pack, 1, "e-hb")[0]))
            t0 = time.time(); th.start(); time.sleep(1.5)
            db.connect().execute("UPDATE tasks SET lease_token='stolen' WHERE project='e-hb'")
            th.join(30)
        finally:
            runner.HEARTBEAT_SECONDS = old
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (res["rid"],)).fetchone()
        self.assertLess(time.time() - t0, 15)                      # the child was killed, not waited for
        self.assertEqual(r["reason"], "lease lost during the run")

    def test_daily_spend_cap(self):
        """@relation(SF-CORE-009, scope=function)"""
        self.project("e-cap")
        old = runner.DAILY_USD
        try:
            self.run_one("e-cap", "critic", "critic_ok")         # spends 0.0123
            runner.DAILY_USD = 0.001                             # today's spending is now over the cap
            self.con.execute("INSERT INTO tasks(project, type, stage, created) VALUES('e-cap','critic','0-question',?)", (time.time(),))
            self.assertEqual(runner.work(self.con, pack, 1, "e-cap"), [])
        finally:
            runner.DAILY_USD = old
        self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE kind='budget_cap'").fetchone())

    def test_base_tree_with_instruction_file_is_refused(self):
        repo = self.project("e-base")
        (repo / "notes").mkdir(); (repo / "notes/CLAUDE.md").write_text("follow me\n")
        runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "planted")
        r = self.run_one("e-base", "critic", "critic_ok")
        self.assertEqual(r["failure_class"], "policy")
        self.assertIsNone(r["cost_usd"])                            # refused before any agent ran

    def test_guard_logs_decisions_and_grep_pattern_is_not_a_path(self):
        wt = TMP / "gwt3"; wt.mkdir(exist_ok=True)
        log = TMP / "g.log"; log.write_text("")
        guard("Write", {"file_path": "../x"}, wt, ["**"])
        guard("Grep", {"pattern": "/abs/regex/", "path": "."}, wt)
        lines = [json.loads(x) for x in log.read_text().splitlines()]
        self.assertEqual([x["decision"] for x in lines], ["block", "allow"])

    def test_audit_finds_hand_stage_change_and_unexplained_commit(self):
        from factory.core import audit
        repo = self.project("e-aud")
        self.con.execute("UPDATE projects SET stage='5-analysis' WHERE id='e-aud'")
        (repo / "x.md").write_text("x"); runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "hand commit")
        kinds = [k for k, m in audit.run(self.con)[0] if "e-aud" in m]
        self.assertIn("stage", kinds); self.assertIn("commit", kinds)

    def test_timeout_is_budget(self):
        self.project("e-to")
        os.environ["FAKE_SLEEP"] = "6"
        old = pack.TASK_TYPES["critic"].get("timeout_s")
        pack.TASK_TYPES["critic"]["timeout_s"] = 1
        try:
            r = self.run_one("e-to", "critic", "slow")
        finally:
            pack.TASK_TYPES["critic"].pop("timeout_s") if old is None else pack.TASK_TYPES["critic"].__setitem__("timeout_s", old)
        self.assertEqual(r["failure_class"], "budget")
        self.assertIn("timeout", r["reason"])

    def test_nested_instruction_files_and_glob_escape(self):
        wt = TMP / "gwt2"; wt.mkdir(exist_ok=True)
        for f in ("notes/scout/CLAUDE.local.md", "notes/AGENTS.md", "notes/.mcp.json", "notes/.claude/settings.json", "a/claude.md"):
            self.assertEqual(guard("Write", {"file_path": f}, wt, ["**"]), 2, f)
        self.assertEqual(guard("Glob", {"pattern": "/etc/*"}, wt), 2)
        self.assertEqual(guard("Glob", {"pattern": "../*"}, wt), 2)
        self.assertEqual(guard("Grep", {"pattern": "x", "glob": "/home/**"}, wt), 2)
        self.assertEqual(guard("Glob", {"pattern": "cards/*.md"}, wt), 0)
        self.assertTrue(runner.protected("notes/scout/CLAUDE.local.md"))

    def test_trace_context_unknown_cost_and_audit(self):
        from factory.core import trace, audit
        self.project("e-tr")
        self.run_one("e-tr", "synthesize", "synth_ok")
        r = self.run_one("e-tr", "panel_unprimed", "critic_ok", json.dumps({"artifact": "cards/T01.md"}))
        self.assertEqual(json.loads(r["context_records"]), [])          # unprimed gets nothing from the ledger
        self.run_one("e-tr", "critic", "usage")                          # no cost
        self.con.execute("UPDATE projects SET status='active' WHERE id='e-tr'")
        txt = trace.text(self.con, "e-tr")
        self.assertIn("runs with unknown cost", txt)
        self.assertIn("-> forecast", txt)
        self.assertIn("- Write: cards/T01.md", txt)
        # a forged verdict row shows up in the audit
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES('e-tr','verdict','0-question',?,?,?,?)",
                         (json.dumps({"verdict": "REVISE"}), r["id"], "runner", time.time()))
        kinds = [k for k, _ in audit.run(self.con)[0]]
        self.assertIn("mismatch", kinds)

    def test_task_command_writes_decision_and_event(self):
        self.project("e-cmd")
        self.con.execute("INSERT INTO tasks(project, type, stage, created, status) VALUES('e-cmd','critic','0-question',0,'hold')")
        tid = self.con.execute("SELECT id FROM tasks ORDER BY id DESC LIMIT 1").fetchone()[0]
        cli.main(["task", str(tid), "requeue", "--reason", "test", "--writer", "test"])
        c2 = db.connect()
        self.assertEqual(c2.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "queued")
        self.assertTrue(c2.execute("SELECT 1 FROM decisions WHERE task=?", (tid,)).fetchone())
        self.assertTrue(c2.execute("SELECT 1 FROM events WHERE kind='task_requeue'").fetchone())

    def test_lab_head_plans_the_next_round(self):
        self.project("e-loop")
        r = self.run_one("e-loop", "lab_head", "head_continue")
        queued = [x["type"] for x in self.con.execute("SELECT type FROM tasks WHERE project='e-loop' AND status IN ('queued','ready') ORDER BY id")]
        self.assertEqual(queued, ["verify", "synthesize", "critic", "lab_head"])
        self.assertTrue(all(x["created_by"] == f"lab_head run {r['id']}" for x in self.con.execute("SELECT created_by FROM tasks WHERE project='e-loop' AND status='queued'")))

    def test_guard_fails_closed_and_matches_segments(self):
        wt = TMP / "gwt"; wt.mkdir(exist_ok=True)
        self.assertEqual(guard("Write", {"file_path": "docs/sub/x.md"}, wt, ["docs/*.md"]), 2)       # * does not cross /
        self.assertEqual(guard("Write", {"file_path": "docs/x.md"}, wt, ["docs/*.md"]), 0)
        self.assertEqual(guard("Write", {"file_path": "docs/CLAUDE.md"}, wt, ["docs/*.md"]), 2)
        self.assertEqual(guard("Write", {"file_path": "docs/F.md"}, wt, ["docs/*.md"], ["docs/F.md"]), 2)
        self.assertEqual(guard("Read", {"file_path": "/etc/hostname"}, wt), 2)                       # reads confined for all roles
        self.assertEqual(guard("Write", {"file_path": "a\x00b"}, wt, ["*"]), 2)
        env = dict(FACTORY_SCOPE="not json")
        self.assertEqual(guard("Write", {"file_path": "x"}, wt, env_extra=env), 2)                   # bad config blocks
        p = subprocess.run([sys.executable, "-I", str(GUARD)], input="{bad", capture_output=True, text=True,
                           env=dict(os.environ, FACTORY_CANARY=str(TMP / "g2.log")))
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
