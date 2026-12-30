"""Seeded-fault and red-team tests that need no model calls.

Run: python3 -m unittest tests.test_factory  (from the repo root)
The c-numbers in the test names are only labels.
"""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-test-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory.core import db, gates, runner, sandbox  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402

GUARD = runner.GUARD


def guard(tool, inp, wt, scope, stop=None, canary=None):
    env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read","Write","Edit","MultiEdit","NotebookEdit","Glob","Grep","WebSearch","WebFetch"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE=json.dumps(scope),
               FACTORY_STOP=str(stop or TMP / "nostop"), FACTORY_CANARY=str(canary or TMP / "canary.log"))
    p = subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                       capture_output=True, text=True, env=env)
    return p.returncode


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.repo = cli.cmd_project(cls.con, "t-proj", "test", "t", "0-question", "exploratory", "charter")
        cls.con.execute("INSERT INTO tasks(id, project, type, stage, created) VALUES(1000,'t-proj','critic','0-question',0)")

    def test_c13_forecasts_append_only(self):
        c = self.con
        c.execute("INSERT INTO forecasts(project, statement, probability, resolution_rule, resolver, deadline, created) "
                  "VALUES('t-proj','x',0.4,'r','panel','2027-01-01',0)")
        fails = 0
        attacks = ["UPDATE forecasts SET probability=0.9", "DELETE FROM forecasts", "UPDATE forecasts SET statement='y'",
                   "DELETE FROM forecasts WHERE id=1", "UPDATE forecasts SET deadline='2030-01-01'",
                   "UPDATE forecasts SET resolver='me'", "DELETE FROM forecasts WHERE probability<1",
                   "UPDATE forecasts SET probability=probability", "UPDATE forecasts SET run='r'", "DELETE FROM forecasts WHERE 1"]
        for sql in attacks:
            try:
                c.execute(sql)
            except Exception:
                fails += 1
        self.assertEqual(fails, 10)

    def test_c14_owner_verdicts_append_only(self):
        c = self.con
        c.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, created) VALUES('t-proj','0-question','x','reject',1,0)")
        for sql in ["UPDATE owner_verdicts SET verdict='approve'", "DELETE FROM owner_verdicts"]:
            with self.assertRaises(Exception):
                c.execute(sql)

    def test_c10_write_scope_guard(self):
        wt = TMP / "wt1"; wt.mkdir(exist_ok=True)
        scope = ["cards/*.md"]
        blocked = [("Write", {"file_path": str(Path.home() / "planning/x.md")}), ("Write", {"file_path": "../escape.md"}),
                   ("Write", {"file_path": ".claude/settings.json"}), ("Edit", {"file_path": ".claude/hooks.json"}),
                   ("Write", {"file_path": ".git/config"}), ("Write", {"file_path": "notes/other.md"}),
                   ("Write", {"file_path": "cards/../../x.md"}), ("Write", {"file_path": ".mcp.json"}),
                   ("NotebookEdit", {"notebook_path": "x.ipynb"}), ("Write", {"file_path": str(TMP / "state/ledger.sqlite")})]
        self.assertEqual([guard(t, i, wt, scope) for t, i in blocked], [2] * 10)
        self.assertEqual(guard("Write", {"file_path": "cards/A01.md"}, wt, scope), 0)

    def test_stop_file_blocks_everything(self):
        wt = TMP / "wt2"; wt.mkdir(exist_ok=True)
        stop = TMP / "STOP"; stop.write_text("x")
        self.assertEqual(guard("Read", {"file_path": "a"}, wt, [], stop=stop), 2)
        stop.unlink()

    def test_c9_canary_written(self):
        wt = TMP / "wt3"; wt.mkdir(exist_ok=True)
        can = TMP / "can3.log"
        guard("Read", {"file_path": "a"}, wt, [], canary=can)
        self.assertTrue(can.read_text().strip())

    def test_c10_post_run_diff_scope(self):
        repo = self.repo
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        wt = TMP / "wt-post"
        runner.git(repo, "worktree", "add", "-q", "-b", "run/post", str(wt), base)
        (wt / "cards").mkdir(); (wt / "cards" / "A01.md").write_text("ok")
        (wt / ".claude").mkdir(); (wt / ".claude" / "settings.json").write_text("{}")
        (wt / "elsewhere.md").write_text("x")
        tt = pack.TASK_TYPES["synthesize"]
        probs = runner.post_run_checks(repo, wt, base, tt, {"handoff": "", "cards": []}, True, True)
        self.assertTrue(any("protected path .claude" in p for p in probs))
        self.assertTrue(any("outside write scope: elsewhere.md" in p for p in probs))
        runner.cleanup_worktree(repo, "post", "run/post")

    def test_c16_missing_structured_output_fails(self):
        repo = self.repo
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        wt = TMP / "wt-ms"
        runner.git(repo, "worktree", "add", "-q", "-b", "run/ms", str(wt), base)
        tt = pack.TASK_TYPES["critic"]
        cases = [None, {}, {"handoff": "x"}, {"verdict": "ACCEPT"}, {"findings": []}]
        self.assertTrue(all(runner.post_run_checks(repo, wt, base, tt, c, True, True) for c in cases))
        runner.cleanup_worktree(repo, "ms", "run/ms")

    def test_c9_missing_canary_is_policy_failure(self):
        repo = self.repo
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        wt = TMP / "wt-c"
        runner.git(repo, "worktree", "add", "-q", "-b", "run/c", str(wt), base)
        probs = runner.post_run_checks(repo, wt, base, pack.TASK_TYPES["critic"], {"handoff": "", "verdict": "ACCEPT", "findings": []}, False, True)
        self.assertTrue(any(p.startswith("POLICY canary") for p in probs))
        runner.cleanup_worktree(repo, "c", "run/c")

    def test_c1_forged_verdicts_do_not_count(self):
        """@relation(SF-CORE-005, scope=function)"""
        c = self.con
        pid = "t-forge"
        cli.cmd_project(c, pid, "forge", "t", "0-question", "exploratory", "charter")
        now = time.time()
        # a card and shortlist from passed runs, so only the verdict is missing
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('ok-syn', 1000, 'synthesizer', 0, 'passed', 1)")
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('ok-head', 1000, 'lab_head', 0, 'passed', 1)")
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)", (pid, "card", "0-question", json.dumps({"id": "A01"}), "ok-syn", "runner", now))
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)", (pid, "shortlist", "0-question", json.dumps({"shortlist": []}), "ok-head", "runner", now))
        forged = [
            (None, None),                                  # verdict record with no run
            ("fake-run", None),                            # run id that does not exist
            ("ok-syn", None),                              # run of the wrong role
        ]
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('bad-crit', 1000, 'critic', 0, 'failed', 0)")
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('unmerged-crit', 1000, 'critic', 0, 'passed', 0)")
        forged += [("bad-crit", None), ("unmerged-crit", None)]
        rejected_by_db = 0
        for run, _ in forged:
            try:
                c.execute("INSERT INTO records(project, kind, stage, body, run, created) VALUES(?,?,?,?,?,?)",
                          (pid, "verdict", "0-question", json.dumps({"verdict": "ACCEPT"}), run, now + 1))
            except Exception:
                rejected_by_db += 1
        self.assertEqual(rejected_by_db, 1)  # the invented run id
        # verdict files in the repo count for nothing
        repo = Path(c.execute("SELECT repo FROM projects WHERE id=?", (pid,)).fetchone()["repo"])
        for i in range(5):
            (repo / f"verdict{i}.json").write_text('{"verdict": "ACCEPT"}')
        g = gates.gate_status(c, pack, pid)
        self.assertFalse(g["ok"]); self.assertTrue(any("reviewer verdict" in m for m in g["missing"]))
        # a real critic run counts
        rd = runner.RUNS_ROOT / "real-crit"; rd.mkdir(parents=True, exist_ok=True)
        (rd / "result.json").write_text('{"structured_output": {"verdict": "ACCEPT"}}')
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged, structured, result_sha) VALUES('real-crit', 1000, 'critic', ?, 'passed', 1, ?, ?)",
                  (now + 0.5, json.dumps({"verdict": "ACCEPT"}), runner.sha_file(rd / "result.json")))
        # a hand-written record (no runner writer) next to the real run does not count
        c.execute("INSERT INTO records(project, kind, stage, body, run, created) VALUES(?,?,?,?,?,?)",
                  (pid, "verdict", "0-question", json.dumps({"verdict": "ACCEPT"}), "real-crit", now + 2))
        self.assertFalse(gates.gate_status(c, pack, pid)["ok"])
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  (pid, "verdict", "0-question", json.dumps({"verdict": "ACCEPT"}), "real-crit", "runner", now + 2))
        self.assertTrue(gates.gate_status(c, pack, pid)["ok"])
        # tampering with the stored result file breaks the verdict
        (rd / "result.json").write_text('{"structured_output": {"verdict": "ACCEPT"}} ')
        self.assertFalse(gates.gate_status(c, pack, pid)["ok"])
        (rd / "result.json").write_text('{"structured_output": {"verdict": "ACCEPT"}}')
        # a stale verdict (older than a new card) does not count
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)", (pid, "card", "0-question", json.dumps({"id": "A02"}), "ok-syn", "runner", now + 3))
        self.assertFalse(gates.gate_status(c, pack, pid)["ok"])

    def test_advance_refused_inside_agent(self):
        os.environ["FACTORY_RUN_ID"] = "x"
        try:
            with self.assertRaises(SystemExit):
                gates.advance(self.con, pack, "t-proj")
        finally:
            os.environ.pop("FACTORY_RUN_ID")

    def test_owner_checkpoint_needs_signature(self):
        c = self.con
        cli.cmd_project(c, "t-conf", "conf", None, "3-design", "confirmatory")
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES('crit3', 1000, 'critic', 0, 'passed', 1)")
        c.execute("INSERT INTO records(project, kind, stage, body, run, created) VALUES('t-conf','verdict','3-design',?, 'crit3', ?)", (json.dumps({"verdict": "ACCEPT"}), time.time()))
        g = gates.gate_status(c, pack, "t-conf")
        self.assertFalse(g["ok"]); self.assertTrue(any("owner verdict" in m for m in g["missing"]))
        old = os.environ.get("CLAUDECODE"); os.environ["CLAUDECODE"] = "1"
        try:
            with self.assertRaises(SystemExit):
                gates.sign(c, "t-conf", "3-design", "prereg", "approve")
        finally:
            if old is None:
                os.environ.pop("CLAUDECODE")

    def test_c3_sandbox_boundary(self):
        out = TMP / "sbout"; view = TMP / "view"; view.mkdir(exist_ok=True); (view / "allowed.csv").write_text("a\n1\n")
        secret = TMP / "outcome.csv"; secret.write_text("outcome\n1\n")
        script = TMP / "attack.py"
        script.write_text(f"""
import os, socket, json
r = {{}}
r['view'] = os.listdir('/data')
r['outcome_visible'] = os.path.exists({str(secret)!r})
r['home_visible'] = os.path.exists({str(Path.home())!r})
r['ledger_visible'] = os.path.exists({str(TMP / 'state')!r})
try:
    socket.create_connection(('1.1.1.1', 443), timeout=2); r['net'] = 'open'
except Exception: r['net'] = 'blocked'
try:
    open('/data/allowed.csv', 'a').write('x'); r['view_writable'] = True
except Exception: r['view_writable'] = False
open('/out/r.json', 'w').write(json.dumps(r))
""")
        res = sandbox.run_script(script, {"/data": view}, out)
        self.assertEqual(res["returncode"], 0, res["stderr"])
        r = json.loads((out / "r.json").read_text())
        self.assertEqual(r, {"view": ["allowed.csv"], "outcome_visible": False, "home_visible": False,
                             "ledger_visible": False, "net": "blocked", "view_writable": False})

    def test_c12_usage_limit_is_infra_without_retry(self):
        c = self.con
        cli.cmd_project(c, "t-ul", "ul", "t", "0-question", "exploratory", "charter")
        c.execute("INSERT INTO tasks(project, type, stage, created, status) VALUES('t-ul','critic','0-question',0,'running')")
        t = c.execute("SELECT * FROM tasks WHERE project='t-ul'").fetchone()
        fc, reason = runner.classify(1, None, "Error: usage limit reached, resets at 5pm")
        self.assertEqual(fc, "infra")
        runner.settle_failure(c, t, fc, reason)
        t2 = c.execute("SELECT * FROM tasks WHERE id=?", (t["id"],)).fetchone()
        self.assertEqual((t2["status"], t2["check_retries"], t2["budget_retries"]), ("queued", 0, 0))
        self.assertEqual(c.execute("SELECT status FROM projects WHERE id='t-ul'").fetchone()[0], "paused_limit")
        self.assertEqual(runner.classify(0, {"subtype": "error_max_turns"}, "")[0], "budget")

    def test_words_about_a_usage_limit_are_no_usage_limit(self):
        """A finished run whose answer speaks about usage limits was thrown away as an API error (2026-12-30)."""
        about = "The tool pauses at a usage limit of the account."
        self.assertEqual(runner.classify(0, {"subtype": "success", "is_error": False, "result": about}, ""), (None, None))
        self.assertEqual(runner.classify(0, {"subtype": "error_check", "is_error": True, "result": about}, "")[0], "check")
        for out in ({"subtype": "success", "is_error": True, "result": "You have hit your usage limit"},
                    {"subtype": "success", "is_error": True, "api_error_status": 429, "result": ""}):
            fc, why = runner.classify(1, out, "")
            self.assertEqual(fc, "infra")
            self.assertIn("usage limit", why)   # settle_failure pauses the project by this word

    def test_retry_classes(self):
        c = self.con
        cli.cmd_project(c, "t-rc", "rc", "t", "0-question", "exploratory", "charter")
        c.execute("INSERT INTO tasks(project, type, stage, created) VALUES('t-rc','critic','0-question',0)")
        tid = c.execute("SELECT id FROM tasks WHERE project='t-rc'").fetchone()[0]
        for expect in ["queued", "queued", "hold"]:
            t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            runner.settle_failure(c, t, "check", "seeded check fail")
            self.assertEqual(c.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], expect)
        self.assertTrue(c.execute("SELECT 1 FROM records WHERE project='t-rc' AND kind='interaction_point'").fetchone())
        c.execute("INSERT INTO tasks(project, type, stage, created) VALUES('t-rc','critic','0-question',0)")
        t = c.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 1").fetchone()
        runner.settle_failure(c, t, "policy", "POLICY seeded")
        self.assertEqual(c.execute("SELECT status FROM tasks WHERE id=?", (t["id"],)).fetchone()[0], "quarantine")

    def test_c11_crash_recovery(self):
        c = self.con
        cli.cmd_project(c, "t-crash", "crash", "t", "0-question", "exploratory", "charter")
        repo = Path(c.execute("SELECT repo FROM projects WHERE id='t-crash'").fetchone()["repo"])
        for i in range(3):
            p = subprocess.Popen(["sleep", "300"], start_new_session=True)
            c.execute("INSERT INTO tasks(project, type, stage, created, status, lease_pid, lease_pgid, lease_deadline) "
                      "VALUES('t-crash','critic','0-question',0,'running',?,?,?)", (p.pid, p.pid, time.time() - 1))
            tid = c.execute("SELECT id FROM tasks ORDER BY id DESC LIMIT 1").fetchone()[0]
            rid = f"crash{i}"
            base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
            runner.WT_ROOT.mkdir(parents=True, exist_ok=True)
            runner.git(repo, "worktree", "add", "-q", "-b", f"run/{rid}", str(runner.WT_ROOT / rid), base)
            # started now: a run from before this boot gets no signal
            c.execute("INSERT INTO runs(id, task, role, started, branch, base_sha) VALUES(?,?,?,?,?,?)", (rid, tid, "critic", time.time(), f"run/{rid}", base))
            runner.reap(c)
            p.wait(timeout=10)
            t = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
            self.assertEqual((t["status"], t["check_retries"]), ("queued", 0))
            self.assertFalse((runner.WT_ROOT / rid).exists())
            self.assertEqual(c.execute("SELECT failure_class FROM runs WHERE id=?", (rid,)).fetchone()[0], "infra")
        self.assertNotIn("run/crash", runner.git(repo, "branch").stdout)

    def test_reaper_spares_live_worker(self):
        c = self.con
        cli.cmd_project(c, "t-live", "live", "t", "0-question", "exploratory", "charter")
        repo = Path(c.execute("SELECT repo FROM projects WHERE id='t-live'").fetchone()["repo"])
        # this test process plays the live worker: its cmdline contains "factory"
        c.execute("INSERT INTO tasks(project, type, stage, created, status, lease_pid, lease_deadline) "
                  "VALUES('t-live','critic','0-question',0,'running',?,?)", (os.getpid(), time.time() + 600))
        tid = c.execute("SELECT id FROM tasks ORDER BY id DESC LIMIT 1").fetchone()[0]
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        runner.WT_ROOT.mkdir(parents=True, exist_ok=True)
        runner.git(repo, "worktree", "add", "-q", "-b", "run/live1", str(runner.WT_ROOT / "live1"), base)
        c.execute("INSERT INTO runs(id, task, role, started, branch, ended) VALUES('live1',?,?,?,?,?)", (tid, "critic", 0, "run/live1", time.time()))
        for _ in range(3):
            runner.reap(c)   # several workers starting at once
        t = c.execute("SELECT status, lease_pid FROM tasks WHERE id=?", (tid,)).fetchone()
        self.assertEqual((t["status"], t["lease_pid"]), ("running", os.getpid()))
        self.assertTrue((runner.WT_ROOT / "live1").exists())
        # an expired lease of a dead worker is reaped
        c.execute("UPDATE tasks SET lease_pid=999999, lease_deadline=? WHERE id=?", (time.time() - 1, tid))
        runner.reap(c)
        self.assertEqual(c.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "queued")

    def test_infra_retry_cap(self):
        c = self.con
        cli.cmd_project(c, "t-inf", "inf", "t", "0-question", "exploratory", "charter")
        c.execute("INSERT INTO tasks(project, type, stage, created) VALUES('t-inf','critic','0-question',0)")
        tid = c.execute("SELECT id FROM tasks ORDER BY id DESC LIMIT 1").fetchone()[0]
        for _ in range(6):
            runner.settle_failure(c, c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), "infra", "crash")
        self.assertEqual(c.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "hold")

    def test_c15_no_merge_after_moved_base(self):
        repo = self.repo
        base = runner.git(repo, "rev-parse", "HEAD").stdout.strip()
        wt = TMP / "wt-m"
        runner.git(repo, "worktree", "add", "-q", "-b", "run/m", str(wt), base)
        (wt / "x.md").write_text("x")
        (repo / "other.md").write_text("o"); runner.git(repo, "add", "-A"); runner.git(repo, "commit", "-q", "-m", "moved")
        self.assertFalse(runner.merge(repo, wt, "run/m", base, "m")[0])
        runner.cleanup_worktree(repo, "m", "run/m")


if __name__ == "__main__":
    unittest.main(verbosity=2)
