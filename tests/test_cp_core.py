"""Python safety, traceability and the view contract for the control plane.

Run: python3 -m unittest tests.test_cp_core  (from the repo root)
"""
import fcntl, json, os, sqlite3, subprocess, sys, tempfile, time, unittest, uuid
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-cp-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import audit, db, gates, owner_actions, runner, views  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402


def point(con, pid, options=("yes", "no")):
    con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                (pid, "interaction_point", "0-question", json.dumps({"type": "decision", "short": "q", "question": "q?", "options": list(options)}),
                 "runner", time.time()))
    return con.execute("SELECT last_insert_rowid()").fetchone()[0]


class CPCore(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        for k in ("FACTORY_CHANNEL", "CLAUDECODE"):   # also when a Claude session starts the tests
            os.environ.pop(k, None)
        runner.STOP.unlink(missing_ok=True)

    def project(self, pid):
        if not self.con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
            cli.cmd_project(self.con, pid, pid, "labC", "0-question", "exploratory", "charter")

    # ---------- answers: request id, applied points, stale text, options ----------
    def test_answer_once_per_request_and_per_point(self):
        self.project("c-ans")
        rid = point(self.con, "c-ans")
        req = str(uuid.uuid4())
        args = ["answer", str(rid), "yes", "--writer", "owner:web", "--source", "control-plane", "--request", req, "--json"]
        self.assertEqual(cli.main(args), 0)
        self.assertEqual(cli.main(args), 2)                                # the same request again: already applied
        self.assertEqual(cli.main(["answer", str(rid), "no", "--writer", "owner:web", "--request", str(uuid.uuid4())]), 2)   # the point is answered
        n = self.con.execute("SELECT COUNT(*) FROM decisions WHERE record=?", (rid,)).fetchone()[0]
        self.assertEqual(n, 1)
        d = self.con.execute("SELECT * FROM decisions WHERE record=?", (rid,)).fetchone()
        self.assertEqual((d["writer"], d["source"], d["request"]), ("owner:web", "control-plane", req))
        self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE kind='answer_applied' AND body LIKE ?", (f'%{req}%',)).fetchone())

    def test_stale_text_conflicts_and_bad_choice_is_refused(self):
        self.project("c-stale")
        rid = point(self.con, "c-stale")
        self.assertEqual(cli.main(["answer", str(rid), "yes", "--writer", "w", "--expect-body-sha", "0" * 64]), 3)
        self.assertEqual(cli.main(["answer", str(rid), "maybe", "--writer", "w"]), 4)
        self.assertFalse(self.con.execute("SELECT 1 FROM decisions WHERE record=?", (rid,)).fetchone())
        body = self.con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0]
        self.assertEqual(cli.main(["answer", str(rid), "yes", "--writer", "w", "--expect-body-sha", owner_actions.body_sha(body)]), 0)

    # ---------- a question about missing work, and the one that holds the next round ----------
    def asked(self, pid, action, options, stage="0-question", created=None, **more):
        return self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)", (pid, "interaction_point", stage,
            json.dumps({"type": "decision", "blocking": False, "action": action, "short": action, "question": "q?", "options": options, **more}), "runner", created or time.time())).lastrowid

    def open_tasks(self, pid):
        return self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=? AND status IN ('queued','ready','running','hold','quarantine')", (pid,)).fetchone()[0]

    def test_a_round_is_not_bought_twice(self):
        self.project("c-twice")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='c-twice'")
        limit = self.asked("c-twice", "round_limit", ["allow 15 more rounds", "stop here"], planned_tasks=["critic", "lab_head"])
        idle = self.asked("c-twice", "idle:0-question", ["queue a lab head round", "stop the project"])
        ask = lambda rec, choice: owner_actions.answer(self.con, pack, rec, choice, "owner:web", "test")
        no = ask(idle, "queue a lab head round")   # pressed first: the round it buys could not run
        self.assertEqual(no["status"], "refused"); self.assertIn(f"question {limit}", no["why"])
        self.assertEqual(self.open_tasks("c-twice"), 0)
        self.assertEqual(ask(limit, "allow 15 more rounds")["status"], "applied")
        n = self.open_tasks("c-twice")
        self.assertGreater(n, 0)
        no = ask(idle, "queue a lab head round")
        self.assertEqual(no["status"], "refused"); self.assertIn("already open", no["why"])
        self.assertEqual(self.open_tasks("c-twice"), n)
        self.assertNotIn("status", json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (idle,)).fetchone()[0]))   # still open, for later
        self.con.execute("UPDATE tasks SET status='done' WHERE project='c-twice'")
        self.assertEqual(ask(idle, "queue a lab head round")["status"], "applied")   # nothing is planned any more: now it is a real offer
        self.assertEqual(self.open_tasks("c-twice"), 1)

    def test_no_second_question_while_the_next_round_waits(self):
        from factory.core import lifecycle
        self.project("c-one")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project='c-one'")
        idle = lambda: self.con.execute("SELECT COUNT(*) FROM records WHERE project='c-one' AND body LIKE '%\"idle:%'").fetchone()[0]
        limit = self.asked("c-one", "round_limit", ["allow 15 more rounds", "stop here"])
        lifecycle.step(self.con, pack, "c-one")
        self.assertEqual(idle(), 0)
        self.con.execute("UPDATE records SET body=json_set(body, '$.status', 'applied') WHERE id=?", (limit,))
        lifecycle.step(self.con, pack, "c-one")
        self.assertEqual(idle(), 1)

    def quiet(self, pid):
        """An active study without work, and a function that lets the lifecycle look at it and counts its open idle questions."""
        from factory.core import lifecycle
        self.project(pid)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (pid,))
        def look():
            lifecycle.step(self.con, pack, pid)
            return self.con.execute("SELECT COUNT(*) FROM records WHERE project=? AND json_extract(body, '$.action') LIKE 'idle:%' AND "
                                    "COALESCE(json_extract(body, '$.status'), '')!='applied'", (pid,)).fetchone()[0]
        return look

    def test_a_study_without_work_never_stands_still_in_silence(self):
        old = time.time() - 30 * 86400
        for name, stage, action, status, asks in (("here", "0-question", "round_limit", None, 0), ("left", "2-data", "round_limit", None, 1), ("done", "0-question", "round_limit", "applied", 1),
                                                  ("wait", "2-data", "lab_head_wait", None, 1), ("pick", "0-question", "pick_candidate:X1", None, 1), ("note", "0-question", "", None, 1)):
            with self.subTest(name):
                look = self.quiet(f"c-q-{name}")
                self.asked(f"c-q-{name}", action, ["allow 15 more rounds", "stop here"], stage, old, **({"status": status} if status else {}))   # its age never counts
                self.assertEqual(look(), asks)
                self.assertEqual(look(), asks)   # and never a second one

    def test_a_settled_idle_question_is_asked_again_when_the_work_runs_out_again(self):
        look = self.quiet("c-again")
        self.assertEqual(look(), 1)
        rec = self.con.execute("SELECT MAX(id) FROM records WHERE project='c-again'").fetchone()[0]
        self.assertEqual(owner_actions.answer(self.con, pack, rec, "queue a lab head round", "owner:web", "test")["status"], "applied")
        self.assertEqual(look(), 0)   # work is queued
        self.con.execute("UPDATE tasks SET status='failed' WHERE project='c-again'")   # and leads nowhere
        self.assertEqual(look(), 1)

    def test_a_round_limit_is_no_second_way_to_buy_the_round(self):
        look = self.quiet("c-second")
        r = self.asked("c-second", "round_limit", ["allow 15 more rounds", "stop here"], planned_tasks=["critic"])
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('c-second','lab_head','0-question','{}',1)")
        self.assertIn("already open", owner_actions.answer(self.con, pack, r, "allow 15 more rounds", "owner:web", "test")["why"])
        self.assertEqual(self.open_tasks("c-second"), 1)

    def test_an_ended_study_takes_no_answer(self):
        self.project("c-end")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('c-end','critic','0-question','{}','failed',1)")
        self.con.execute("UPDATE projects SET status='reported' WHERE id='c-end'")
        asks = [(a, ["go", "queue a lab head round", "allow 6 more rounds", "stop the project", "resume", "stop"]) for a in ("idle:0-question", "round_limit", "revise_limit:0-question", "lab_head_wait")]
        for action, options in asks:
            r = self.asked("c-end", action, options)
            for choice in options + ["other: go on"]:
                res = owner_actions.answer(self.con, pack, r, choice, "owner:web", "test")
                self.assertEqual(res["status"], "refused", (action, choice)); self.assertIn("the project is reported", res["why"])
        t = self.con.execute("SELECT id FROM tasks WHERE project='c-end' LIMIT 1").fetchone()[0]
        self.assertEqual(owner_actions.task(self.con, t, "requeue", "r", "owner:web", "test")["status"], "refused")
        self.assertEqual(self.open_tasks("c-end"), 0)
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='c-end'").fetchone()[0], "reported")
        self.assertEqual(owner_actions.answer(self.con, pack, point(self.con, "c-end"), "yes", "owner:web", "test")["status"], "applied")   # a plain note can still be closed

    def test_a_refusal_while_acting_has_its_reason(self):
        import contextlib, io
        from unittest import mock
        self.project("c-why")
        rid, said = point(self.con, "c-why"), io.StringIO()
        with mock.patch.object(pack, "apply_answer", side_effect=ValueError("resume needs a ceiling above 25.00 USD")), contextlib.redirect_stdout(said):
            self.assertEqual(cli.main(["answer", str(rid), "yes", "--writer", "owner:web", "--json"]), 4)
        self.assertEqual(json.loads(said.getvalue().strip().splitlines()[-1])["why"], "resume needs a ceiling above 25.00 USD")
        self.assertFalse(self.con.execute("SELECT 1 FROM decisions WHERE record=?", (rid,)).fetchone())

    def test_answer_needs_a_writer(self):
        self.project("c-wr")
        rid = point(self.con, "c-wr")
        with self.assertRaises(SystemExit):   # argparse: --writer is required
            cli._main(["answer", str(rid), "yes"])

    # ---------- the web cannot do terminal-only actions ----------
    def test_web_refuses_terminal_only_actions(self):
        self.project("c-web")
        os.environ["FACTORY_CHANNEL"] = "web"
        cases = [["sign", "c-web", "0-question", "x", "approve"], ["freeze", "c-web", "README.md", "--reason", "r", "--writer", "w"],
                 ["restore", "/nonexistent"], ["lab", "labW-x", "--title", "t", "--charter-file", "/dev/null"],
                 ["adopt", "c-x", "--title", "t", "--stage", "3-design"], ["decide", "--text", "t", "--source", "s", "--writer", "w"],
                 ["enqueue", "c-web", "critic"], ["backup", "--out", str(TMP)], ["advance", "c-web"],
                 ["spawn", "labC-x", "T01", "--mode", "confirmatory", "--writer", "w", "--reason", "r"],
                 ["task", "1", "finish", "--reason", "r", "--writer", "w"]]
        for argv in cases:
            self.assertEqual(cli.main(argv + ["--json"] if argv[0] in ("task",) else argv), 4, argv)
        with self.assertRaises(SystemExit):
            gates.sign(self.con, "c-web", "0-question", "x", "approve")
        self.assertFalse(self.con.execute("SELECT 1 FROM decisions WHERE verbatim='t'").fetchone())

    # ---------- stop, resume, pause and pilot leave decision rows ----------
    def test_stop_resume_and_project_pause_are_recorded(self):
        self.project("c-sr")
        os.environ.pop("CLAUDECODE", None)
        self.assertEqual(cli.main(["stop", "--reason", "test stop"]), 0)
        self.assertTrue(runner.STOP.exists())
        self.assertEqual(cli.main(["resume", "--reason", "test resume"]), 0)
        rows = [dict(r) for r in self.con.execute("SELECT verbatim, writer, source FROM decisions WHERE scope='factory' ORDER BY id DESC LIMIT 2")]
        self.assertTrue(all(r["writer"] == "owner:cli" for r in rows))
        os.environ["CLAUDECODE"] = "1"
        try:
            self.assertEqual(cli.main(["stop", "--reason", "from a session"]), 0)
            self.assertEqual(self.con.execute("SELECT writer FROM decisions ORDER BY id DESC LIMIT 1").fetchone()[0], "claude-session")
        finally:
            os.environ.pop("CLAUDECODE")
            runner.STOP.unlink(missing_ok=True)
        self.assertEqual(cli.main(["project", "c-sr", "pause", "--reason", "r", "--writer", "owner:web"]), 0)
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='c-sr'").fetchone()[0], "paused")
        self.assertEqual(cli.main(["project", "c-sr", "pause", "--reason", "r", "--writer", "owner:web"]), 4)
        self.assertEqual(cli.main(["project", "c-sr", "resume", "--reason", "r", "--writer", "owner:web"]), 0)

    def test_second_pilot_is_refused(self):
        lock = open(db.STATE / "pilot.lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            self.assertEqual(cli.main(["pilot", "--writer", "owner:web"]), 4)
        finally:
            lock.close()

    # ---------- remarks ----------
    def test_remarks_add_list_resolve(self):
        req = str(uuid.uuid4())
        self.assertEqual(cli.main(["remark", "add", "--page", "spec", "--anchor", "#build", "--quote", "q", "--body", "make it bigger",
                                   "--writer", "owner:web", "--request", req]), 0)
        self.assertEqual(cli.main(["remark", "add", "--page", "spec", "--body", "make it bigger", "--writer", "owner:web", "--request", req]), 2)
        rid = self.con.execute("SELECT id FROM remarks WHERE request=?", (req,)).fetchone()[0]
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("UPDATE remarks SET body='changed' WHERE id=?", (rid,))
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("DELETE FROM remarks WHERE id=?", (rid,))
        self.assertEqual(cli.main(["remark", "resolve", str(rid), "--reply", "done", "--writer", "claude"]), 0)
        self.assertEqual(self.con.execute("SELECT status FROM remarks WHERE id=?", (rid,)).fetchone()[0], "resolved")

    # ---------- agents get an allow-listed environment ----------
    def test_agent_env_is_allow_listed(self):
        self.project("c-env")
        out = TMP / "env.json"
        os.environ.update(SECRET_TOKEN_X="s", FAKE_ENV_OUT=str(out), FAKE_SCENARIO="critic_ok", FACTORY_CHANNEL_X="x",
                          FACTORY_SECRET="s", ANTHROPIC_API_KEY="k", HTTPS_PROXY="http://proxy.example:3128")
        try:
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES('c-env','critic','0-question','{}',?)", (time.time(),))
            runner.work(self.con, pack, 1, "c-env")
        finally:
            for k in ("SECRET_TOKEN_X", "FAKE_ENV_OUT", "FACTORY_CHANNEL_X", "FACTORY_SECRET", "ANTHROPIC_API_KEY", "HTTPS_PROXY"):
                os.environ.pop(k)
        names = json.loads(out.read_text())
        for leak in ("SECRET_TOKEN_X", "FACTORY_SECRET", "FACTORY_CHANNEL_X", "ANTHROPIC_API_KEY"):
            self.assertNotIn(leak, names)
        self.assertIn("HTTPS_PROXY", names)
        self.assertIn("PATH", names); self.assertIn("FACTORY_RUN_ID", names)
        allowed = runner.ENV_ALLOW | {"CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH", "CLAUDE_CODE_DISABLE_AUTO_MEMORY", "OTEL_RESOURCE_ATTRIBUTES",
                                      "FACTORY_RUN_ID", "FACTORY_WORKTREE", "FACTORY_CANARY", "FACTORY_STOP", "FACTORY_SCOPE", "FACTORY_TOOLS",
                                      "FACTORY_FROZEN", "FACTORY_BLOCKED_URLS", "FACTORY_DENY_PATHS", "FACTORY_READ_SCOPE"}
        odd = [n for n in names if n not in allowed and not n.startswith(runner.ENV_ALLOW_PREFIX + ("OTEL_", "CLAUDE_CODE_ENABLE", "CLAUDE_CODE_ENHANCED"))]
        self.assertEqual([n for n in odd if not n.startswith(("PWD", "SHLVL", "_", "OLDPWD"))], [])

    def test_guard_denies_control_paths(self):
        ctl = db.STATE / "control"; ctl.mkdir(exist_ok=True); (ctl / "requests.jsonl").write_text("{}\n")
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read", "Write"]), FACTORY_WORKTREE=str(db.STATE), FACTORY_SCOPE=json.dumps(["**"]),
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"), FACTORY_DENY_PATHS=json.dumps(runner.deny_paths()))
        for tool, inp in (("Read", {"file_path": "control/requests.jsonl"}), ("Write", {"file_path": str(ctl / "x"), "content": "x"}),
                          ("Read", {"file_path": str(Path.home() / ".config/factory-cp/token")})):
            rc = subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                                capture_output=True, text=True, env=env).returncode
            self.assertEqual(rc, 2, (tool, inp))

    # ---------- the view contract is read-only ----------
    def test_view_contract_and_read_only(self):
        self.project("c-view")
        point(self.con, "c-view")
        before = self.con.execute("PRAGMA data_version").fetchone()[0]
        res = {}
        for what in ("overview", "points"):
            p = subprocess.run([sys.executable, "-m", "factory.cli", "view", what, "--json"], cwd=ROOT, capture_output=True, text=True,
                               env=dict(os.environ, FACTORY_STATE=str(db.STATE)))
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            res[what] = json.loads(p.stdout)
        p = subprocess.run([sys.executable, "-m", "factory.cli", "view", "project", "c-view", "--json"], cwd=ROOT, capture_output=True, text=True,
                           env=dict(os.environ, FACTORY_STATE=str(db.STATE)))
        res["project"] = json.loads(p.stdout)
        self.assertEqual(self.con.execute("PRAGMA data_version").fetchone()[0], before)   # nobody committed a write
        self.assertEqual(res["overview"]["contract"], views.CONTRACT)
        proj = next(x for x in res["overview"]["projects"] if x["id"] == "c-view")
        for k in ("kind", "stage", "stage_label", "status", "state_text", "gate", "details"):
            self.assertIn(k, proj)
        pt = next(x for x in res["points"]["points"] if x["project"] == "c-view")
        self.assertTrue(pt["body_sha"] and pt["options"])
        self.assertEqual(res["project"]["project"]["id"], "c-view")
        ro = db.connect(readonly=True)
        with self.assertRaises(sqlite3.OperationalError):
            ro.execute("INSERT INTO events(kind, created) VALUES('x', 0)")

    # ---------- names, answers and statuses ----------
    def web(self, argv):
        os.environ["FACTORY_CHANNEL"] = "web"
        try:
            return cli.main(argv)
        finally:
            os.environ.pop("FACTORY_CHANNEL", None)

    def test_web_allow_list(self):
        self.project("c-allow")
        before = self.con.execute("PRAGMA data_version").fetchone()[0]
        outf = TMP / "dash-out.html"
        for argv in (["spawn", "labC-x", "T01", "--writer", "w", "--reason", "r"], ["tick"], ["work"], ["work-parallel"], ["reap"],
                     ["audit"], ["digest"], ["dashboard", "--out", str(outf)], ["points", "--out", str(outf)], ["status"],
                     ["gate", "c-allow"], ["trace", "c-allow"], ["remark", "resolve", "1", "--request", str(uuid.uuid4())]):
            self.assertEqual(self.web(argv), 4, argv)
        self.assertFalse(outf.exists())
        self.assertEqual(self.con.execute("PRAGMA data_version").fetchone()[0], before)

    def test_web_forces_attribution_and_needs_a_request(self):
        self.project("c-attr")
        rid = point(self.con, "c-attr")
        self.assertEqual(self.web(["answer", str(rid), "yes", "--writer", "owner:cli"]), 4)        # no --request
        self.assertFalse(self.con.execute("SELECT 1 FROM decisions WHERE record=?", (rid,)).fetchone())
        req = str(uuid.uuid4())
        self.assertEqual(self.web(["stop", "--writer=owner:cli", "--source=terminal", f"--request={req}"]), 0)
        d = self.con.execute("SELECT writer, source FROM decisions WHERE request=?", (req,)).fetchone()
        self.assertEqual(tuple(d), ("owner:web", "control-plane"))
        self.assertEqual(self.web(["resume", f"--request={uuid.uuid4()}"]), 0)

    def test_web_usage_error_is_a_json_refusal(self):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.web(["answer", "1", "yes", "--request", str(uuid.uuid4())])   # --writer missing
        self.assertEqual(code, 4)
        self.assertEqual(json.loads(buf.getvalue().strip().splitlines()[-1])["status"], "refused")

    def test_stop_works_while_the_ledger_is_busy(self):
        locker = db.connect(); locker.execute("BEGIN IMMEDIATE")
        try:
            p = subprocess.run([sys.executable, "-m", "factory.cli", "stop", "--reason", "busy test", "--writer", "w"], cwd=ROOT,
                               capture_output=True, text=True, env=dict(os.environ, FACTORY_STATE=str(db.STATE)), timeout=90)
        finally:
            locker.execute("ROLLBACK"); locker.close()
        self.assertEqual(p.returncode, 75, p.stdout + p.stderr[-300:])
        self.assertTrue(runner.STOP.exists())

    def test_resume_keeps_owner_pauses_and_leaves_stop_on_failure(self):
        self.project("c-p1"); self.project("c-p2")
        self.con.execute("UPDATE projects SET status='paused' WHERE id='c-p1'")
        self.con.execute("UPDATE projects SET status='paused_limit' WHERE id='c-p2'")
        self.assertEqual(cli.main(["resume", "--reason", "r", "--writer", "w"]), 0)
        st = dict(self.con.execute("SELECT id, status FROM projects WHERE id IN ('c-p1','c-p2')").fetchall())
        self.assertEqual(st, {"c-p1": "paused", "c-p2": "active"})
        runner.STOP.write_text("stop\n")
        orig = owner_actions._decide
        owner_actions._decide = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("record failed"))
        try:
            with self.assertRaises(RuntimeError):
                owner_actions.resume(self.con, runner.STOP, "r", "w", "s")
        finally:
            owner_actions._decide = orig
        self.assertTrue(runner.STOP.exists())

    def test_other_answer_has_no_effect(self):
        self.project("c-oth")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         ("c-oth", "interaction_point", "0-question", json.dumps({"type": "decision", "short": "lim", "question": "q",
                          "action": "revise_limit:0-question", "options": ["allow 2 more rounds", "stop the project"]}), "runner", time.time()))
        rid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.assertEqual(cli.main(["answer", str(rid), "other: wait", "--note", "later", "--writer", "w"]), 0)
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='c-oth'").fetchone()[0], "active")

    def test_web_task_states(self):
        self.project("c-ts")
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('c-ts','critic','0-question','{}','hold',?)", (time.time(),))
        tid = self.con.execute("SELECT last_insert_rowid()").fetchone()[0]
        self.assertEqual(self.web(["task", str(tid), "requeue", "--reason", "r", "--writer", "w", "--request", str(uuid.uuid4())]), 4)
        self.assertEqual(self.web(["task", str(tid), "cancel", "--reason", "r", "--writer", "w", "--request", str(uuid.uuid4())]), 0)

    def test_checkpoint_shows_beside_an_applied_point(self):
        from factory.core import dashboard
        cli.cmd_project(self.con, "c-chk", "c-chk", "labC", "3-design", "confirmatory", "charter")
        rid = point(self.con, "c-chk")
        cli.main(["answer", str(rid), "yes", "--writer", "w"])
        pts = [p for p in dashboard.owner_points(self.con, pack) if p["project"] == "c-chk"]
        self.assertTrue(any(p["kind"] == "checkpoint" for p in pts))
        cls, text, g, v = dashboard.project_state(self.con, pack, self.con.execute("SELECT * FROM projects WHERE id='c-chk'").fetchone(), [])
        self.assertNotIn("Your decision is open", text)

    def test_guard_deny_paths_resolve_symlinks(self):
        link = TMP / "state-link"
        if not link.exists():
            link.symlink_to(db.STATE)
        ctl = db.STATE / "control"; ctl.mkdir(exist_ok=True); (ctl / "requests.jsonl").write_text("{}\n")
        env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read"]), FACTORY_WORKTREE=str(link), FACTORY_SCOPE="[]",
                   FACTORY_STOP=str(TMP / "nostop"), FACTORY_CANARY=str(TMP / "g.log"), FACTORY_DENY_PATHS=json.dumps(runner.deny_paths()))
        rc = subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": "control/requests.jsonl"}}),
                            capture_output=True, text=True, env=env).returncode
        self.assertEqual(rc, 2)

    def test_worker_exit_code_is_kept(self):
        p = subprocess.run(["/usr/bin/python3", "-I", "-c", f"import sys; sys.path.insert(0, {str(ROOT)!r}); from factory.cli import main; "
                            "raise SystemExit(main(['work', '--project', 'none', '--max', '1']))"],
                           env=dict(os.environ, FACTORY_STATE=str(db.STATE), FACTORY_CHANNEL="web"), capture_output=True, text=True)
        self.assertEqual(p.returncode, 4)

    def test_view_fixtures_match(self):
        self.project("c-fix")
        def keys(x, depth=0):
            if isinstance(x, dict):
                return {k: keys(v, depth + 1) for k, v in x.items()} if depth < 3 else sorted(x)
            if isinstance(x, list) and x:
                return [keys(x[0], depth + 1)]
            return None
        for what in ("overview", "points"):
            fx = json.loads((ROOT / "tests" / "fixtures" / f"view_{what}.json").read_text())
            got = views.build(db.connect(readonly=True), pack, what)
            def shape(fx_part, got_part, path=what):
                if isinstance(fx_part, dict):
                    for k in fx_part:
                        self.assertIn(k, got_part, f"{path}.{k}")
                        if isinstance(fx_part[k], (dict, list)) and got_part.get(k):
                            shape(fx_part[k], got_part[k], f"{path}.{k}")
                elif isinstance(fx_part, list) and fx_part and got_part:
                    shape(fx_part[0], got_part[0], path + "[0]")
            shape(fx, got)

    # ---------- the audit checks control-plane writes ----------
    def test_audit_checks_control_plane_writes(self):
        self.project("c-aud")
        self.con.execute("INSERT INTO decisions(project, verbatim, writer, source, request, created) VALUES('c-aud','x','owner:web','control-plane','req-missing',?)", (time.time(),))
        ctl = db.STATE / "control"; ctl.mkdir(exist_ok=True)
        (ctl / "requests.jsonl").write_text("\n".join(json.dumps(x) for x in (
            {"request": "req-sign", "argv": ["factory", "sign", "c-aud", "0-question", "x", "approve"]},
            {"request": "req-noprefix", "argv": ["answer", "--", "1", "yes"]},
            {"request": "req-finish", "argv": ["factory", "task", "--", "1", "finish"]},
            {"request": "req-ok", "argv": ["factory", "remark", "--body=finish the plan", "--", "add"]})) + "\n")
        msgs = [m for k, m in audit.run(self.con)[0] if k == "web-terminal-only"]
        self.assertTrue(any("req-sign" in m for m in msgs) and any("req-noprefix" in m for m in msgs) and any("req-finish" in m for m in msgs))
        self.assertFalse(any("req-ok" in m for m in msgs))
        self.assertIn("journal", {k for k, _ in audit.run(self.con)[0]})
        (ctl / "requests.jsonl").unlink()


if __name__ == "__main__":
    unittest.main(verbosity=2)
