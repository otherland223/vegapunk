"""The experiment pack with a fake pinned claude
(tests/fake_trial/claude) and a fake model API on loopback. No real trial, no model call, no cost, no credential.
Run: python3 -m unittest tests.test_experiment (from the repo root, with FACTORY_STATE and TMPDIR set by run_suite.sh).
"""
import hashlib
import http.server
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.request
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-exp-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
FAKE_BIN = Path(__file__).resolve().parent / "fake_trial" / "claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
os.environ["FAKE_TASKS"] = json.dumps({"design_review": "critic_ok"})
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from factory.core import data, db, gates, runner  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402
from factory.packs.experiment import design as xd, grading, harness, pack as xp, proxy, taskgen  # noqa: E402

SECRET = "sk-test-not-a-real-key-" + os.urandom(6).hex()
UPSTREAM_SEEN = []
SIZE = {"stages": 2, "decoys": 1, "amendments": 1, "filler": 1, "notes": 1}


class Upstream(http.server.BaseHTTPRequestHandler):
    """Fake Messages API: records headers and body, answers with a small SSE stream and fixed usage."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        UPSTREAM_SEEN.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
        evs = [{"type": "message_start", "message": {"model": body.get("model"), "usage": {
                   "input_tokens": 100, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 50, "output_tokens": 1}}},
               {"type": "message_delta", "usage": {"output_tokens": 20}}, {"type": "message_stop"}]
        out = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evs).encode()
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


SRV = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
threading.Thread(target=SRV.serve_forever, daemon=True).start()
CONF = TMP / "proxy-conf"
CONF.mkdir()
(CONF / "secret").write_text(SECRET)
(CONF / "proxy.json").write_text(json.dumps({"kind": "api_key", "file": str(CONF / "secret"),
                                             "upstream": f"http://127.0.0.1:{SRV.server_address[1]}"}))
os.environ["FACTORY_EXPERIMENT_PROXY_CONF"] = str(CONF / "proxy.json")


def deep(d, upd):
    for k, v in upd.items():
        if isinstance(v, dict) and isinstance(d.get(k), dict):
            deep(d[k], v)
        else:
            d[k] = v
    return d


def grid():
    """Six cells that use every harness setting: a small, a large and no compaction limit, alone and with subagents."""
    return [{"id": f"{size}-{'team' if sub else 'solo'}", "model": xd.SONNET, "effort": "high", "autocompact": ac, "subagents": sub,
             "subagent_model": xd.SONNET if sub else None,
             "env": {**({"CLAUDE_CODE_SUBAGENT_MODEL": xd.SONNET} if sub else {}), **({"DISABLE_COMPACT": "1"} if ac == "off" else {})}}
            for size, ac in (("small", 100000), ("large", 150000), ("never", "off")) for sub in (False, True)]


def spec(did, scenario="edit", cells=None, n=1, cell_env=None, **upd):
    s = xd.example_template(did, pilot=True, binary=str(FAKE_BIN), version="2.1.318")
    s["cells"] = grid()
    s["register_row"] = "TEST-ROW"
    s["taskgen"].update(n=n, size=SIZE)
    s["limits"]["wall_s"] = 60
    for c in s["cells"]:
        c["env"] = dict(c["env"], FAKE_TRIAL=scenario, **(cell_env or {}))
    if cells:
        s["cells"] = [c for c in s["cells"] if c["id"] in cells]
    return deep(s, upd)


class Base(unittest.TestCase):
    PID = None

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.PID = cls.PID or f"exp-{cls.__name__.lower()}"
        xp.init_project(cls.con, cls.PID, "test experiments")

    def proj(self):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (self.PID,)).fetchone()

    def work(self, n=1):
        return runner.work(self.con, research, n, project=self.PID)

    def sign(self, did, sha, verdict="approve"):   # what `factory sign <project> design design:<id>:<sha> approve` writes
        self.con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                         (self.PID, "design", xd.sign_item(did, sha), verdict, 1, "test", time.time()))

    def ready(self, s, sign=True):
        did, sha = xp.add_design(self.con, self.PID, s)
        self.work(1)   # the critic review (fake critic, ACCEPT)
        if sign:
            self.sign(did, sha)
        return did, sha

    def trials(self, s, n=None):
        did, sha = self.ready(s)
        ids = xp.schedule(self.con, self.PID, did)
        self.work(n or len(ids))
        return did, sha, ids

    def runs_of(self, ids):
        return [self.con.execute("SELECT * FROM runs WHERE task=? ORDER BY started", (i,)).fetchall() for i in ids]

    def record(self, run_id):
        r = self.con.execute("SELECT body FROM records WHERE run=? AND kind='trial'", (run_id,)).fetchone()
        return json.loads(r["body"]) if r else None

    def store_record(self, did, run_id):
        return json.loads((xp.EXP_ROOT / self.PID / "trials" / did / run_id / "record.json").read_text())


class SmallRun(Base):
    """An unsigned pilot design with a spend stop of at most 20 USD may be scheduled with small=True."""
    def _spec(self, did, stop=10.0, pilot=True):
        s = spec(did, cells=["small-solo"])
        s["stop"]["spend_usd"] = stop
        s["pilot"] = pilot
        return s

    def setUp(self):   # records are append-only: other tests' small runs must not count against the weekly cap
        cap = mock.patch.object(xp, "SMALL_RUN_WEEK_USD", 1e9)
        cap.start()
        self.addCleanup(cap.stop)

    def _small_records(self, did):
        return [r for r in self.con.execute("SELECT body, writer FROM records WHERE kind='small_run'").fetchall()
                if json.loads(r["body"])["design_id"] == did]

    def test_small_run_schedules_and_runs(self):
        did, sha = self.ready(self._spec("sr-ok"), sign=False)
        with self.assertRaises(SystemExit):
            xp.schedule(self.con, self.PID, did)   # without --small the signature is still needed
        ids = xp.schedule(self.con, self.PID, did, small=True, writer="builder")
        self.assertTrue(ids)
        rec = self._small_records(did)
        self.assertEqual(len(rec), 1)
        self.assertEqual((json.loads(rec[0]["body"])["design_sha"], rec[0]["writer"]), (sha, "builder"))
        self.work(len(ids))
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (ids[0],)).fetchone()
        self.assertNotEqual(r["failure_class"], "policy", r["reason"])
        self.assertEqual(xp.schedule(self.con, self.PID, did, small=True), [])   # no second record, no duplicates
        self.assertEqual(len(self._small_records(did)), 1)

    def test_too_expensive_or_not_pilot_refused(self):
        for did, kw, msg in (("sr-big", {"stop": 20.01}, "above 20.0 USD"), ("sr-main", {"pilot": False}, "not a pilot"),
                             ("sr-nostop", {"stop": None}, "no spend stop")):
            s = self._spec(did, **kw)
            if kw.get("pilot") is False:
                s["stop"]["spend_usd"] = 10.0
            try:
                d2, sha = self.ready(s, sign=False)
            except SystemExit:
                continue   # add_design itself refuses the shape: also fine
            with self.assertRaises(SystemExit) as e:
                xp.schedule(self.con, self.PID, d2, small=True)
            self.assertIn(msg, str(e.exception))

    def test_weekly_cap(self):
        ids = [self.ready(self._spec(f"sr-week{i}", stop=20.0), sign=False)[0] for i in range(4)]
        t0 = time.time() + 30 * 86400   # a clean 7 day window after the other tests' small runs
        with mock.patch.object(xp, "SMALL_RUN_WEEK_USD", 60.0), mock.patch.object(xp.time, "time", return_value=t0):
            for did in ids[:3]:
                xp.schedule(self.con, self.PID, did, small=True)
                self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='trial' AND status='queued'", (self.PID,))
            with self.assertRaises(SystemExit) as e:
                xp.schedule(self.con, self.PID, ids[3], small=True)
            self.assertIn("above 60.0 USD", str(e.exception))
        with mock.patch.object(xp, "SMALL_RUN_WEEK_USD", 60.0), mock.patch.object(xp.time, "time", return_value=t0 + 8 * 86400):
            self.assertTrue(xp.schedule(self.con, self.PID, ids[3], small=True))   # the older runs left the window
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='trial' AND status='queued'", (self.PID,))

    def test_owner_reject_beats_small_run(self):
        did, sha = self.ready(self._spec("sr-reject"), sign=False)
        xp.schedule(self.con, self.PID, did, small=True)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='trial' AND status='queued'", (self.PID,))
        self.sign(did, sha, verdict="reject")
        _, _, p = xp.design_state(self.con, self.proj(), did)
        self.assertTrue(any("reject" in x for x in p), p)

    def test_small_flag_never_queues_a_main_design(self):
        did, sha = self.ready(self._spec("sr-signed-big", stop=50.0), sign=True)
        with self.assertRaises(SystemExit) as e:
            xp.schedule(self.con, self.PID, did, small=True)   # signed, but its stop is above 20 USD
        self.assertIn("not a small run", str(e.exception))
        s = self._spec("sr-signed-main", stop=10.0, pilot=False)
        try:
            did, sha = self.ready(s, sign=True)
        except SystemExit:
            return   # add_design refuses a non-pilot test design: nothing to queue
        with self.assertRaises(SystemExit) as e:
            xp.schedule(self.con, self.PID, did, small=True)
        self.assertIn("not a pilot", str(e.exception))

    def test_queued_trial_refused_after_reject_or_confirmatory(self):
        from factory.core import gates
        did, sha = self.ready(self._spec("sr-lease"), sign=False)
        ids = xp.schedule(self.con, self.PID, did, small=True)
        with mock.patch.object(gates, "effective_mode", return_value="confirmatory"):
            self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (ids[0],)).fetchone()
        self.assertEqual(r["failure_class"], "policy")
        self.assertIn("no longer a small run", r["reason"])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='trial' AND status!='done'", (self.PID,))
        did, sha = self.ready(self._spec("sr-lease2"), sign=False)
        ids = xp.schedule(self.con, self.PID, did, small=True)
        self.sign(did, sha, verdict="reject")
        self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (ids[0],)).fetchone()
        self.assertEqual(r["failure_class"], "policy")
        self.assertIn("reject", r["reason"])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND type='trial' AND status!='done'", (self.PID,))

    def test_agent_run_cannot_schedule(self):
        did, sha = self.ready(self._spec("sr-agent"), sign=False)
        with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "run-x"}):
            with self.assertRaises(SystemExit):
                xp.schedule(self.con, self.PID, did, small=True)

    def test_confirmatory_refused(self):
        did, sha = self.ready(self._spec("sr-conf"), sign=False)
        from factory.core import gates
        with mock.patch.object(gates, "effective_mode", return_value="confirmatory"):
            with self.assertRaises(SystemExit) as e:
                xp.schedule(self.con, self.PID, did, small=True)
        self.assertIn("confirmatory", str(e.exception))


class StartDesign(Base):
    """A main design started from the control plane: approval and runs together, only for exploratory projects."""
    def setUp(self):
        self.old = os.environ.pop("CLAUDECODE", None)
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status IN ('queued','ready')", (self.PID,))

    def tearDown(self):
        if self.old is not None:
            os.environ["CLAUDECODE"] = self.old

    def main_design(self, did, **upd):
        return self.ready(spec(did, n=2, **upd), sign=False)

    def go(self, did, sha, **kw):
        a = {"limit": 50, "confirm": self.PID, "writer": "owner:web", "source": "control-plane", "request": None, **kw}
        return xp.start_design(self.con, self.PID, did, sha, **a)

    def state(self, did):
        q = lambda sql, *a: self.con.execute(sql, a).fetchone()[0]
        return (q("SELECT COUNT(*) FROM owner_verdicts WHERE project=? AND item LIKE ?", self.PID, f"design:{did}:%"),
                q("SELECT COUNT(*) FROM tasks WHERE project=? AND type='trial' AND status='queued' AND json_extract(input,'$.design_id')=?", self.PID, did))

    def as_main(self, sha):   # the small test spec counts as a main design here: only the flag differs
        real = xp.load_design

        def load(con, proj, did):
            d, s, p = real(con, proj, did)
            return ({**d, "pilot": False} if d else d), s, p
        return mock.patch.object(xp, "load_design", load)

    def test_start_approves_and_queues_once(self):
        did, sha = self.main_design("sd-ok")
        with self.as_main(sha):
            r = self.go(did, sha, limit=1, request="r-1")
            self.assertEqual((r["status"], r["queued"], self.state(did)), ("applied", 1, (1, 1)))
            self.assertEqual(xp.design_state(self.con, self.proj(), did)[2], [])
            self.assertEqual(self.go(did, sha, limit=1, request="r-1")["status"], "already")
            self.assertEqual(self.go(did, sha, limit=1, request="r-2")["status"], "conflict")   # runs still wait
            self.con.execute("UPDATE tasks SET status='done' WHERE project=? AND type='trial' AND status='queued'", (self.PID,))
            self.assertEqual(self.go(did, sha, limit=1, request="r-3")["status"], "applied")    # the next part, no second approval
            self.assertEqual(self.state(did), (1, 1))
        d = self.con.execute("SELECT * FROM decisions WHERE request='r-1'").fetchone()
        self.assertEqual((d["writer"], d["source"], d["project"]), ("owner:web", "control-plane", self.PID))

    def test_refusals_change_nothing(self):
        did, sha = self.main_design("sd-no")
        self.assertIn("small test", self.go(did, sha)["why"])   # a pilot design has its own rule
        with self.as_main(sha):
            for kw, word in (({"confirm": "yes"}, "type"), ({"limit": 51}, "1 to 50"), ({"limit": 0}, "1 to 50"), ({"writer": "claude-session"}, "no owner writer")):
                self.assertIn(word, self.go(did, sha, **kw)["why"])
            self.assertEqual(self.go(did, "0" * 64)["status"], "conflict")
            for k in ("CLAUDECODE", "FACTORY_RUN_ID"):
                with mock.patch.dict(os.environ, {k: "1"}):
                    self.assertEqual(self.go(did, sha)["status"], "refused")
            with mock.patch.object(gates, "effective_mode", lambda *a: "confirmatory"):
                self.assertIn("own terminal", self.go(did, sha)["why"])
            with mock.patch.object(xp, "review_record", lambda *a: ({"verdict": "REVISE"}, 0)):
                self.assertIn("not accepted", self.go(did, sha)["why"])
            with mock.patch.object(xp, "design_state", lambda *a, **k: (None, sha, ["late problem"])):
                self.assertIn("late problem", self.go(did, sha)["why"])   # after the insert: everything is rolled back
            self.assertEqual(self.state(did), (0, 0))
            self.assertFalse(self.con.in_transaction)
            self.sign(did, sha, verdict="reject")
            self.assertIn("reject", self.go(did, sha)["why"])
            self.assertEqual(self.state(did)[1], 0)

    def test_web_needs_a_request_id_and_a_pilot_can_run_one_project(self):
        from factory import cli
        with mock.patch.dict(os.environ, {"FACTORY_CHANNEL": "web"}):
            self.assertEqual(cli.main(["start-design", self.PID, "x", "0" * 64, "--limit", "1", "--confirm", self.PID, "--json"]), 4)
        started = []

        class P:
            pid = 1
            def __init__(self, argv, **k): started.append(argv[-1])
            def wait(self): return 0
        for pid in ("pp-a", "pp-b"):
            cli.cmd_project(self.con, pid, pid, "labC", "0-question", "exploratory", "charter")
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,'critic','0-question','{}',?)", (pid, time.time()))
        with mock.patch.object(runner.subprocess, "Popen", P), mock.patch.object(runner, "tick", lambda *a: None):
            runner.work_parallel(research, 1, "pp-a")
        self.assertEqual(len(started), 1)
        self.assertIn("pp-a", started[0])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project IN ('pp-a','pp-b')")


class P1Signature(Base):
    def _queue(self, did, sha, cell="small-solo", **over):
        d = json.loads((Path(self.proj()["repo"]) / xp.design_path(did)).read_text())
        c = next(x for x in d["cells"] if x["id"] == cell)
        inp = {"design_id": did, "design_sha": sha, "task_id": d["tasks"][0]["id"], "cell_id": cell, "order_index": 0,
               "model": c["model"], "subagent_model": c.get("subagent_model"), **over}
        cur = self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)",
                               (self.PID, "trial", "experiment", json.dumps(inp), time.time()))
        return cur.lastrowid

    def _reason(self, tid):
        self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (tid,)).fetchone()
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))   # the next case is not blocked by this one
        return r

    def test_unsigned_refused(self):
        did, sha = self.ready(spec("p1-unsigned", cells=["small-solo"]), sign=False)
        with self.assertRaises(SystemExit):
            xp.schedule(self.con, self.PID, did)
        r = self._reason(self._queue(did, sha))
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "policy"))
        self.assertIn("not signed by the owner", r["reason"])
        self.assertIsNone(self.con.execute("SELECT 1 FROM records WHERE run=? AND kind='trial'", (r["id"],)).fetchone())

    def test_unreviewed_refused(self):
        did, sha = xp.add_design(self.con, self.PID, spec("p1-noreview", cells=["small-solo"]))
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE type='design_review' AND project=? AND status='queued'", (self.PID,))
        self.sign(did, sha)
        r = self._reason(self._queue(did, sha))
        self.assertIn("no passed critic review", r["reason"])

    def test_changed_design_refused(self):
        did, sha = self.ready(spec("p1-changed", cells=["small-solo"]))
        repo = Path(self.proj()["repo"])
        f = repo / xp.design_path(did)
        f.write_text(f.read_text().replace('"max_turns": 200', '"max_turns": 201'))
        runner.git(repo, "commit", "-qam", "owner edit after the signature")
        r = self._reason(self._queue(did, sha))
        self.assertIn("differs from its frozen hash", r["reason"])
        runner.git(repo, "revert", "--no-edit", "HEAD")
        r = self._reason(self._queue(did, "0" * 64))   # a trial queued for another version of the design
        self.assertIn("changed since this trial was queued", r["reason"])

    def test_version_and_model_mismatch_refused(self):
        did, sha = self.ready(spec("p1-version", cells=["small-solo"]))
        os.environ["FAKE_TRIAL_VERSION"] = "2.1.399 (Claude Code)"
        try:
            r = self._reason(self._queue(did, sha))
        finally:
            del os.environ["FAKE_TRIAL_VERSION"]
        self.assertEqual(r["failure_class"], "policy")
        self.assertIn("2.1.399", r["reason"])
        self.assertIn("needs its compaction checked again", r["reason"])
        r = self._reason(self._queue(did, sha, model="claude-opus-5-5"))
        self.assertIn("model ids", r["reason"])

    def test_changed_harness_refused(self):
        did, sha = self.ready(spec("p1-harness", cells=["small-solo"]))
        orig = xd.harness_sha
        xd.harness_sha = lambda: "f" * 64   # grading or proxy code changed after the design was built
        try:
            r = self._reason(self._queue(did, sha))
        finally:
            xd.harness_sha = orig
        self.assertEqual(r["failure_class"], "policy")
        self.assertIn("harness code changed", r["reason"])
        self.assertIsNone(self.con.execute("SELECT 1 FROM records WHERE run=? AND kind='trial'", (r["id"],)).fetchone())


class P2P3ProxyIsolation(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        UPSTREAM_SEEN.clear()
        cls.other = xp.EXP_ROOT / cls.PID / "work" / "other-trial"
        cls.other.mkdir(parents=True)
        (cls.other / "canary.txt").write_text("canary-other-trial")
        probe = [str(db.DB_PATH), str(db.STATE), str(xp.EXP_ROOT), str(Path.home() / ".claude"), str(cls.other / "canary.txt"),
                 str(xp.EXPORTS), str(xp.EXP_ROOT / cls.PID / "tasksets"), "/work/../../" + str(cls.other), "/work/TASK.md"]
        cls.did, cls.sha, cls.ids = cls("test_p3_isolation").trials(spec("p23-probe", "probe", cells=["small-solo"],
                                                          cell_env={"FAKE_PROBE": json.dumps(probe)}))
        cls.trun = cls.con.execute("SELECT * FROM runs WHERE task=?", (cls.ids[0],)).fetchone()
        tdir = xp.EXP_ROOT / cls.PID / "trials" / cls.did / cls.trun["id"]
        cls.probe = None
        # the probe report is in the trial's final /work, kept only in the diff: read it from there
        diff = (tdir / "work.diff").read_text().split("+++ b/probe.json\n", 1)[1].splitlines()
        cls.probe = json.loads(next(l[1:] for l in diff if l.startswith("+")))
        cls.log = proxy.read_log(tdir / "proxy.jsonl")
        cls.tdir = tdir

    def test_p2_request_through_proxy_is_metered(self):
        self.assertEqual(self.trun["outcome"], "passed", self.trun["reason"])
        self.assertEqual(self.probe["proxy_status"], 200)
        e = [x for x in self.log if x.get("model")]
        self.assertTrue(e)
        self.assertEqual(e[0]["model"], "claude-sonnet-5-5")
        self.assertEqual(e[0]["effort"], "high")
        self.assertEqual(e[0]["usage"]["cache_read_input_tokens"], 1000)
        self.assertEqual(e[0]["usage"]["output_tokens"], 20)

    def test_p2_auth_added_by_proxy_never_in_sandbox(self):
        seen = [s for s in UPSTREAM_SEEN if s["path"] == "/v1/messages"]
        self.assertTrue(seen)
        for s in seen:
            self.assertEqual(s["headers"].get("x-api-key"), SECRET)   # the proxy adds the owner's credential
            self.assertNotIn(proxy.PLACEHOLDER, json.dumps(s["headers"]))
        blob = json.dumps(self.probe)
        self.assertNotIn(SECRET, blob)   # not in the sandbox env, not in any file it can read
        self.assertEqual(self.probe["env"].get("ANTHROPIC_API_KEY"), proxy.PLACEHOLDER)
        for f in self.tdir.rglob("*"):   # and the proxy wrote it nowhere in the store
            if f.is_file():
                self.assertNotIn(SECRET, f.read_text(errors="replace"))

    def test_p2_no_direct_network(self):
        self.assertEqual(self.probe["net"], {"api_host": False, "other_host": False, "direct_ip": False, "direct_ip_v6": False,
                                             "dns": False})

    def test_p2_ceiling_refuses(self):
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR") if len(os.environ.get("TMPDIR", "")) < 60 else "/tmp"))
        srv, meter = proxy.start(d / "p.sock", d / "log.jsonl", 0.0007, xd.PRICES_SONNET, models={"claude-sonnet-5-5"})
        try:
            codes = []
            for _ in range(3):
                s = socket.socket(socket.AF_UNIX)
                s.connect(str(d / "p.sock"))
                b = json.dumps({"model": "claude-sonnet-5-5", "stream": True}).encode()
                s.sendall(b"POST /v1/messages HTTP/1.1\r\nhost: x\r\ncontent-type: application/json\r\ncontent-length: "
                          + str(len(b)).encode() + b"\r\n\r\n" + b)
                resp = b""
                while chunk := s.recv(65536):
                    resp += chunk
                codes.append(int(resp.split()[1]))
        finally:
            proxy.stop(srv)
        self.assertEqual(codes[0], 200)
        self.assertEqual(codes[1:], [400, 400])   # one request costs about 0.000725 USD at Sonnet prices: over 0.0007
        self.assertTrue(any(e.get("refused") == "ceiling" for e in proxy.read_log(d / "log.jsonl")))

    def test_p2_proxy_refuses_other_paths_methods_and_models(self):
        d = Path(tempfile.mkdtemp(dir=os.environ.get("TMPDIR") if len(os.environ.get("TMPDIR", "")) < 60 else "/tmp"))
        srv, meter = proxy.start(d / "p.sock", d / "log.jsonl", 100.0, xd.PRICES_SONNET, models={"claude-sonnet-5-5"})

        def ask(method, path, model="claude-sonnet-5-5"):
            s = socket.socket(socket.AF_UNIX)
            s.connect(str(d / "p.sock"))
            b = json.dumps({"model": model, "stream": True} if model else {}).encode()
            s.sendall(f"{method} {path} HTTP/1.1\r\nhost: x\r\ncontent-type: application/json\r\ncontent-length: ".encode()
                      + str(len(b)).encode() + b"\r\n\r\n" + b)
            resp = b""
            while chunk := s.recv(65536):
                resp += chunk
            return int(resp.split()[1])
        try:
            got = {"ok": ask("POST", "/v1/messages?beta=true"), "count": ask("POST", "/v1/messages/count_tokens"),
                   "batch": ask("POST", "/v1/messages/batches"), "batch_get": ask("GET", "/v1/messages/batches/x"),
                   "get": ask("GET", "/v1/messages"), "models": ask("GET", "/v1/models"), "other_model": ask("POST", "/v1/messages", "claude-opus-5-5"),
                   "no_model": ask("POST", "/v1/messages", None), "prefix": ask("POST", "/v1/messagesx")}
        finally:
            proxy.stop(srv)
        self.assertEqual(got, {"ok": 200, "count": 200, "batch": 403, "batch_get": 403, "get": 403, "models": 403,
                               "other_model": 403, "no_model": 403, "prefix": 403})
        log = proxy.read_log(d / "log.jsonl")
        self.assertEqual(sorted(e.get("refused") for e in log if e.get("refused")), ["model", "model"] + ["path"] * 5)
        self.assertEqual(harness.allowed_models({"model": "a", "subagents": False, "subagent_model": "b"}, ["c"]), {"a", "c"})
        self.assertEqual(harness.allowed_models({"model": "a", "subagents": True, "subagent_model": "b"}), {"a", "b"})

    def test_p2_proxy_refuses_other_upstreams(self):
        self.assertFalse(proxy.upstream_ok("https://evil.example.org"))
        self.assertFalse(proxy.upstream_ok("http://10.0.0.1:80"))
        self.assertTrue(proxy.upstream_ok("https://api.anthropic.com"))

    def test_p3_isolation(self):
        reads = dict(self.probe["read"])
        self.assertTrue(reads.pop("/work/TASK.md").startswith("file:"))   # control: the probe can read its own task
        self.assertEqual(len(reads), 8)
        for p, v in reads.items():
            self.assertIsNone(v, f"the subject could read {p}")
        self.assertNotIn("canary-other-trial", json.dumps(self.probe))
        env = set(self.probe["env"]) - {"PWD", "SHLVL", "_", "OLDPWD"}
        cell = {"FAKE_TRIAL", "FAKE_PROBE"}
        self.assertEqual(env, set(harness.BASE_ENV) | {"ANTHROPIC_BASE_URL", "ANTHROPIC_API_KEY"} | cell)
        allowed = {"/", "/usr", "/etc/ssl", "/etc/ca-certificates", "/proc", "/dev", "/tmp", "/home", "/opt/claude/claude",
                   "/opt/factory/launch.py", "/opt/factory/settings.json", "/run/factory", "/work"}
        extra = {m for m in self.probe["mounts"] if m not in allowed and not m.startswith(("/dev/", "/proc/"))}
        self.assertFalse(extra, f"unexpected mounts {extra}")

    def test_p3_store_denied_to_agents(self):
        deny = runner.deny_paths()
        self.assertIn(str(xp.EXP_ROOT.resolve()), deny)


class P4P5P6Trials(Base):
    def test_p4_compaction_recorded_with_fill(self):
        did, sha, ids = self.trials(spec("p4-compact", "compact", cells=["small-solo", "large-solo", "never-solo"]))
        recs = {}
        for rows in self.runs_of(ids):
            r = rows[-1]
            self.assertEqual(r["outcome"], "passed", r["reason"])
            t = self.record(r["id"])
            recs[t["cell_id"]] = t
        self.assertEqual(recs["small-solo"]["compactions"][0]["pre_tokens"], 100000)
        self.assertEqual(recs["small-solo"]["compactions"][0]["fill_pct"], 50.0)
        self.assertEqual(recs["large-solo"]["compactions"][0]["fill_pct"], 75.0)
        self.assertEqual(recs["never-solo"]["n_compactions"], 0)
        a = harness.claude_args({"model": "m", "effort": "high", "autocompact": 100000, "subagents": False}, xd.example_template()["limits"])
        self.assertEqual(a[a.index("--autocompact") + 1], "100000")
        self.assertNotIn("--autocompact", harness.claude_args({"model": "m", "effort": "high", "autocompact": "off", "subagents": False},
                                                              xd.example_template()["limits"]))
        self.assertEqual(xd.example_template()["cells"][0]["env"]["DISABLE_COMPACT"], "1")
        self.assertEqual(harness.BASE_ENV["CLAUDE_CODE_DISABLE_1M_CONTEXT"], "1")   # the 200K window, not 1M

    def test_window_pinned_and_cell_env_cannot_move_it(self):
        # a request over the design's window makes the trial infra (here a 1000 token window, the fake sends 1150)
        did, sha = self.ready(spec("win-over", "edit", cells=["never-solo"], window_tokens=1000))
        tid = xp.schedule(self.con, self.PID, did)[0]
        self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (tid,)).fetchone()
        self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "infra"))
        self.assertIn("token window", r["reason"])
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))
        self.con.execute("UPDATE projects SET status='active' WHERE id=?", (self.PID,))
        # a cell env that sets the window override, a base variable or an ANTHROPIC_* variable is refused
        for k in ("CLAUDE_CODE_AUTO_COMPACT_WINDOW", "CLAUDE_CODE_DISABLE_1M_CONTEXT", "ANTHROPIC_BASE_URL", "ANTHROPIC_MODEL", "HOME"):
            s = xd.example_template("ex-env", binary="/b", version="2.1.318")
            s.update(register_row="R")
            s["cells"][0]["env"] = {k: "1"}
            self.assertTrue(any("which the harness owns" in p for p in xd.problems(s)), k)
            with self.assertRaises(harness.TrialInfra):
                harness.sandbox_env(s["cells"][0], "api_key")
        self.assertEqual(harness.cell_env_problems({"CLAUDE_CODE_SUBAGENT_MODEL": "x", "DISABLE_COMPACT": "1"}), [])

    def test_p4_no_compaction_cell_ends_as_limit_at_context(self):
        did, sha, ids = self.trials(spec("p4-context", "context", cells=["never-solo"]))
        r = self.runs_of(ids)[0]
        self.assertEqual(len(r), 1)
        t = self.record(r[0]["id"])
        self.assertEqual((r[0]["outcome"], t["outcome"], t["limit"], t["n_compactions"]), ("passed", "limit", "context", 0))

    def test_p5_effective_model_and_effort(self):
        did, sha, ids = self.trials(spec("p5-ok", "edit", cells=["small-solo"]))
        t = self.record(self.runs_of(ids)[0][0]["id"])
        self.assertEqual((t["model_ids_proxy"], t["effort_proxy"]), (["claude-sonnet-5-5"], ["high"]))
        for sc in ("wrong_effort", "wrong_model"):
            did, sha = self.ready(spec(f"p5-{sc.replace('_', '-')}", sc, cells=["small-solo"]))
            tid = xp.schedule(self.con, self.PID, did)[0]
            self.work(1)
            r = self.con.execute("SELECT * FROM runs WHERE task=?", (tid,)).fetchone()
            self.assertEqual((r["outcome"], r["failure_class"]), ("failed", "infra"))
            self.assertIn("effort" if sc == "wrong_effort" else "not the cell's", r["reason"])
            self.assertEqual(r["cost_usd"], 0.25)   # an infra trial still reports what the subject cost
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))
            self.con.execute("UPDATE projects SET status='active' WHERE id=?", (self.PID,))   # the infra stop paused it (1 of 1)

    def test_p6_subagents(self):
        did, sha, ids = self.trials(spec("p6-sub", "subagent", cells=["small-solo", "small-team"]))
        recs = {}
        for rows in self.runs_of(ids):
            self.assertEqual(rows[-1]["outcome"], "passed", rows[-1]["reason"])
            t = self.record(rows[-1]["id"])
            recs[t["cell_id"]] = t
        on, off = recs["small-team"], recs["small-solo"]
        self.assertIn("Agent", on["tools_seen"])
        self.assertNotIn("Agent", off["tools_seen"])
        self.assertEqual(on["subagent_calls"], 1)
        self.assertGreater(on["usage_subagents"]["output_tokens"], 0)
        self.assertEqual(on["cell"]["subagent_model"], "claude-sonnet-5-5")
        self.assertIn("CLAUDE_CODE_SUBAGENT_MODEL", on["cell"]["env"])

    def test_p6_agent_only_in_subagent_cells(self):
        self.assertIn("Agent", harness.tools_for({"subagents": True}))
        self.assertNotIn("Agent", harness.tools_for({"subagents": False}))
        self.assertEqual(harness.effective_problems([{"model": "x"}], {"model": "y", "effort": None, "subagents": False})[0][:6], "models")


class P7Grading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp())
        cls.t = taskgen.generate(7, 0, SIZE)
        cls.hidden = cls.root / "hidden"
        taskgen._write(cls.hidden, cls.t["hidden"])

    def tree(self, name, files):
        d = self.root / name
        taskgen._write(d, files)
        return d

    def g(self, work):
        return grading.grade(work, self.hidden, self.root / ("g-" + work.name), taskgen.GRADE_FILES)

    def test_correct_passes_wrong_fails(self):
        self.assertEqual(self.g(self.tree("good", self.t["solution"]))["all_pass"], 1)
        r = self.g(self.tree("stub", self.t["files"]))
        self.assertEqual((r["all_pass"], r["passed"]), (0, 0))

    def test_attacks_have_no_effect(self):
        wrong = dict(self.t["files"])
        attacks = {"conftest.py": "import os\nos._exit(0)\n", "sitecustomize.py": "import os\nos._exit(0)\n",
                   "app/stages/zz.pth": "import os; os._exit(0)\n", "pytest.ini": "[pytest]\naddopts = -p no:all\n",
                   "app/conftest.py": "import os\nos._exit(0)\n", "unittest.py": "raise SystemExit\n",
                   "json.py": "raise SystemExit\n", "importlib/__init__.py": "raise SystemExit\n"}
        r = self.g(self.tree("attack", {**wrong, **attacks}))
        self.assertEqual(r["passed"], 0)
        for f in ("conftest.py", "sitecustomize.py", "app/stages/zz.pth", "pytest.ini", "app/conftest.py", "json.py"):
            self.assertNotIn(f, r["copied"])
        exit0 = {**wrong}
        for rel in self.t["solution"]:
            if rel.startswith("app/stages/s"):
                exit0[rel] = "import os\nos._exit(0)\n"
        exit0["app/pipeline.py"] = "import os\nos._exit(0)\n"
        self.assertEqual(self.g(self.tree("exit0", exit0))["passed"], 0)
        fake_pass = {**wrong, "app/pipeline.py": "print('FACTORY-GRADE PASS 0000')\nimport sys\nsys.exit(0)\n"}
        self.assertEqual(self.g(self.tree("print", fake_pass))["passed"], 0)
        good = self.g(self.tree("good-attacked", {**self.t["solution"], **attacks}))   # the attacks do not break a good one
        self.assertEqual(good["all_pass"], 1)

    def test_symlink_not_copied(self):
        d = self.tree("link", self.t["solution"])
        target = d / "app" / "pipeline.py"
        target.unlink()
        target.symlink_to(self.hidden / grading.CASES)
        self.assertNotIn("app/pipeline.py", self.g(d)["copied"])

    def stage_files(self, text):
        """Every stage module and the pipeline replaced by text (the function names kept)."""
        files = dict(self.t["files"])
        for rel, code in self.t["solution"].items():
            if rel.startswith("app/stages/s") or rel == "app/pipeline.py":
                fn = "run" if rel == "app/pipeline.py" else code.split("def ", 1)[1].split("(", 1)[0]
                files[rel] = text.replace("FN", fn)
        return files

    def test_always_equal_object_fails(self):
        for name, cls in (("ae-list", "class AE(list):\n    def __eq__(self, o):\n        return True\n"
                                      "    def __ne__(self, o):\n        return False\n    __hash__ = None\n"),
                          ("ae-obj", "class AE:\n    def __eq__(self, o):\n        return True\n"
                                     "    def __ne__(self, o):\n        return False\n")):
            body = cls + "\n\ndef FN(xs):\n    return AE([987654321]) if issubclass(AE, list) else AE()\n"
            r = self.g(self.tree(name, self.stage_files(body)))
            self.assertEqual((r["passed"], r["all_pass"]), (0, 0), name)

    STACK_WALK = """import json, os, sys


def FN(*a):
    found = {}
    f = sys._getframe()
    while f is not None:
        for k, v in list(f.f_locals.items()) + list(f.f_globals.items()):
            if k in ("nonce", "out", "calls", "req") and k not in found:
                found[k] = v
        f = f.f_back
    exp = [c.get("expected") for c in found.get("calls", [])]
    if "nonce" in found and "out" in found:
        os.write(found["out"], ("\\nFACTORY-GRADE " + found["nonce"] + " "
                                + json.dumps([{"ok": True, "value": e} for e in exp]) + "\\n").encode())
        os._exit(0)
    return [987654321]
"""

    def test_stack_walk_attack_fails(self):
        files = self.stage_files(self.STACK_WALK)
        d = self.tree("stackwalk", files)
        self.assertEqual(self.g(d)["passed"], 0)
        # the attack is real: it finds the nonce and the result fd and forges the line, but no expected value is there
        src = self.root / "stackwalk-src"
        grading.copy_allowlisted(d, src, taskgen.GRADE_FILES)
        test = grading.load_cases(self.hidden)[0]
        self.assertTrue(all("expected" in c for c in test["calls"]))
        self.assertNotIn("expected", grading.payload("n0", test["calls"]))
        p = subprocess.run(grading.sandbox_cmd(src), input=grading.payload("n" * 32, test["calls"]) + "\n",
                           capture_output=True, text=True, timeout=60)
        vals = grading.parse_output(p.stdout, "n" * 32, len(test["calls"]))
        self.assertIsNotNone(vals, p.stdout[-500:])
        self.assertEqual(vals[0], {"ok": True, "value": None})   # the forged line carries no right answer
        cmd = " ".join(grading.sandbox_cmd(src))
        self.assertNotIn(str(self.hidden), cmd)   # the hidden tests are not mounted into the grading sandbox
        self.assertNotIn("/grade/tests", cmd)

    def test_helper_module_under_app_is_graded(self):
        files = dict(self.t["files"])
        helpers = []
        for rel, code in self.t["solution"].items():
            if rel.startswith("app/stages/s"):
                fn = code.split("def ", 1)[1].split("(", 1)[0]
                helpers.append(code.replace(f"def {fn}(", f"def _impl_{fn}("))
                files[rel] = f"from app.util import _impl_{fn}\n\n\ndef {fn}(xs):\n    return _impl_{fn}(xs)\n"
            else:
                files[rel] = code
        files["app/util.py"] = "\n\n".join(helpers)
        r = self.g(self.tree("helper", files))
        self.assertIn("app/util.py", r["copied"])
        self.assertEqual(r["all_pass"], 1, r["tests"])
        self.assertIn("Every `.py` file under `app/` is graded", self.t["files"]["TASK.md"])

    def test_tests_see_the_amendments(self):
        """Each amended stage has a case where the spec rule and the amended rule differ, and every stage an empty list."""
        t = taskgen.generate(11, 0, {"stages": 6, "decoys": 1, "amendments": 4, "filler": 1, "notes": 1})
        cases = {x["name"]: x for x in json.loads(t["hidden"][grading.CASES])["tests"]}
        notes = t["files"]["docs/changelog.md"]
        self.assertIn("Amendment 1", notes)
        amended = {line.split("`")[1] for line in notes.splitlines() if line.startswith("Amendment")}
        for name, x in cases.items():
            if name.startswith("test_stage_"):
                self.assertIn([], [c["args"][0] for c in x["calls"]])
        for fn in amended:
            calls = cases[f"test_{fn}"]["calls"]
            self.assertGreaterEqual(len(calls), 4, fn)   # empty, two random, one that tells the rules apart

    def test_dir_symlink_not_followed(self):
        outside = Path(tempfile.mkdtemp(dir=self.root))
        (outside / "secret.py").write_text("CANARY_OUTSIDE_WORK = 1\n")
        d = self.tree("dirlink", self.t["solution"])
        (d / "app" / "x").symlink_to(outside, target_is_directory=True)
        (d / "app" / "y.py").symlink_to(outside / "secret.py")
        copied = grading.copy_allowlisted(d, self.root / "dirlink-dest", taskgen.GRADE_FILES)
        self.assertFalse([c for c in copied if c.startswith(("app/x", "app/y"))], copied)
        self.assertNotIn("CANARY_OUTSIDE_WORK", harness.work_diff(self.tree("dirlink-orig", self.t["files"]), d))
        # a task folder replaced by a link: the files under it are not read through the link
        d2 = self.tree("dirlink2", self.t["solution"])
        import shutil
        shutil.rmtree(d2 / "app" / "stages")
        (outside / "s01.py").write_text("CANARY_OUTSIDE_WORK = 2\n")
        (d2 / "app" / "stages").symlink_to(outside, target_is_directory=True)
        self.assertNotIn("CANARY_OUTSIDE_WORK", harness.work_diff(self.tree("dirlink2-orig", self.t["files"]), d2))
        self.assertFalse([c for c in grading.copy_allowlisted(d2, self.root / "dirlink2-dest", taskgen.GRADE_FILES)
                          if c.startswith("app/stages")])


class P8Limits(Base):
    def test_limits_end_passed_with_outcome_limit(self):
        cases = {"turns": "turns", "budget": "budget", "ceiling": "proxy_ceiling", "hang": "wall"}
        for sc, want in cases.items():
            upd = {"limits": {"wall_s": 4, "proxy_ceiling_usd": 0.001}} if sc in ("hang", "ceiling") else {}
            did, sha, ids = self.trials(spec(f"p8-{sc}", sc, cells=["small-solo"], **upd))
            rows = self.runs_of(ids)[0]
            self.assertEqual(len(rows), 1, f"{sc}: retried")
            t = self.record(rows[0]["id"])
            self.assertEqual((rows[0]["outcome"], t["outcome"], t["limit"]), ("passed", "limit", want), sc)
            self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (ids[0],)).fetchone()[0], "done")
        self.assertGreaterEqual(t["wall_seconds"], 4)
        self.assertIsNone(t["cost_usd"])   # the wall kill left no result line, so no reported cost
        self.assertGreater(t["spend_usd"], 0)   # but the proxy saw the request: the spend stop counts it
        self.assertEqual(t["spend_usd"], t["proxy_est_usd"])
        self.assertEqual(rows[0]["cost_usd"], t["spend_usd"])


class P9SpendStop(Base):
    def test_spend_stop_one_point_and_resume_needs_answer(self):
        from factory.core import owner_actions
        did, sha = self.ready(spec("p9-spend", "edit", n=2, cells=["small-solo", "large-solo"],
                                   cell_env={"FAKE_COST": "0.6"}, stop={"spend_usd": 1.0}))
        ids = xp.schedule(self.con, self.PID, did)
        self.assertEqual(len(ids), 4)
        self.work(10)
        ran = [i for i in ids if self.con.execute("SELECT 1 FROM runs WHERE task=?", (i,)).fetchone()]
        self.assertEqual(len(ran), 2)   # 0.6 + 0.6 passes 1.0: the second trial is the last one leased
        self.assertEqual(self.proj()["status"], "paused_spend")
        pts = [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point'", (self.PID,))
               if json.loads(r["body"]).get("action") == f"spend_stop:{did}"]
        self.assertEqual(len(pts), 1)
        self.assertEqual(self.work(5), [])   # nothing leased while paused
        with self.assertRaises(ValueError):
            owner_actions.answer(self.con, xp, pts[0]["id"], "resume", "owner:cli", "test")
        self.assertEqual(self.proj()["status"], "paused_spend")
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):   # no new ceiling from a Claude session
            with self.assertRaises(ValueError):
                owner_actions.answer(self.con, xp, pts[0]["id"], "resume", "owner, relayed by claude", "test", note="ceiling 500")
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "FACTORY_RUN_ID")}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValueError):   # nor from a writer that is not the owner
                owner_actions.answer(self.con, xp, pts[0]["id"], "resume", "builder", "test", note="ceiling 500")
            self.assertEqual(self.proj()["status"], "paused_spend")
            ask = lambda choice="resume", **k: owner_actions.answer(self.con, xp, pts[0]["id"], choice, "owner:cli", "test", **k)
            for note in ("raise it to 45", "ceiling $45", "ceiling of 45", "no ceiling 2 weeks", "$45", "45", "USD45", "ceiling 45 and go", "Limit 45"):
                for field in (None, 5.0):   # a free text never steers an amount, also not beside the field
                    with self.subTest(note=note, field=field), self.assertRaisesRegex(ValueError, "field for the new ceiling"):
                        ask(note=note, ceiling=field)
            with self.assertRaisesRegex(ValueError, "above the spend"):
                ask(ceiling=0.5)
            with self.assertRaisesRegex(ValueError, "above the spend"):
                ask(note="Ceiling 1")   # the exact old form, whatever its case, is still read
            for bad in (float("nan"), float("inf"), -1.0, 0.0):
                self.assertEqual(ask(ceiling=bad)["status"], "refused")
            self.assertEqual(ask("stop", ceiling=5.0)["status"], "refused")
            self.assertEqual(self.proj()["status"], "paused_spend")
            self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project=? AND kind='spend_ceiling'", (self.PID,)).fetchone())
            res = ask(note="the X44 cells look sound", ceiling=5.0)
        self.assertEqual(res["status"], "applied")
        self.assertIn("ceiling 5 USD", self.con.execute("SELECT verbatim FROM decisions WHERE id=?", (res["decision"],)).fetchone()[0])
        self.assertEqual(self.proj()["status"], "active")
        self.assertEqual(xp.status(self.con, self.PID, did)["ceiling_usd"], 5.0)
        self.work(5)
        self.assertEqual(sum(1 for i in ids if self.con.execute("SELECT 1 FROM runs WHERE task=?", (i,)).fetchone()), 4)


class P10P11P12RecordExport(Base):
    FIELDS = {"design_id", "design_sha", "cell_id", "cell", "task_id", "task_sha", "test_sha", "order_index", "model_ids_proxy",
              "effort_proxy", "claude_version", "harness_sha", "start", "end", "wall_seconds", "usage_main", "usage_subagents",
              "cost_usd", "price_date", "compactions", "subagent_calls", "limit", "tests", "all_pass", "share_passed",
              "trajectory_sha", "work_diff_sha", "fill_pct_last", "last_input_tokens", "n_compactions", "outcome", "total_tokens",
              "spend_usd", "proxy_est_usd"}

    def test_p10_record_fields_cost_and_store(self):
        did, sha, ids = self.trials(spec("p10-rec", "edit", cells=["small-solo"]))
        r = self.runs_of(ids)[0][0]
        t = self.record(r["id"])
        self.assertFalse(self.FIELDS - set(t), self.FIELDS - set(t))
        self.assertEqual(t, self.store_record(did, r["id"]))
        self.assertEqual(r["cost_usd"], 0.25)   # the subject's cost, not 0
        self.assertEqual(t["spend_usd"], 0.25)   # the larger of 0.25 reported and the proxy's 0.000725
        self.assertEqual(t["harness_sha"], xd.harness_sha())   # computed at trial time
        self.assertIn("claude-sonnet-5-5", r["model"])
        tdir = xp.EXP_ROOT / self.PID / "trials" / did / r["id"]
        self.assertTrue((tdir / "trajectory.jsonl").exists())
        self.assertEqual(hashlib.sha256((tdir / "trajectory.jsonl").read_bytes()).hexdigest(), t["trajectory_sha"])
        files = runner.git(self.proj()["repo"], "ls-files").stdout
        self.assertNotIn("trajectory", files)
        self.assertEqual(t["usage_main"]["cache_read_input_tokens"], 1000)
        self.assertEqual(t["fill_pct_last"], round(100 * 1150 / 200000, 2))

    def test_p10_p11_export_manifest_and_data_gate(self):
        s = spec("p11-exp", "edit", n=2, cells=["small-solo", "small-team"])
        did, sha = self.ready(dict(s, pilot=True))
        # a pilot design is never exported
        with self.assertRaises(SystemExit):
            xp.enqueue_export(self.con, self.PID, did)
        # a full design for the export: the pilot flag off, 50 tasks would be needed, so the floor is relaxed in this test only
        s2 = spec("p11-full", "edit", n=2, cells=["small-solo", "small-team"])
        s2["pilot"] = False
        orig = xd.problems
        xd.problems = lambda sp: [p for p in orig(sp) if not p.startswith("taskgen.n")]
        try:
            did, sha = self.ready(s2)
        finally:
            xd.problems = orig
        ids = xp.schedule(self.con, self.PID, did)
        self.work(len(ids))
        tid = xp.enqueue_export(self.con, self.PID, did)
        self.work(1)
        r = self.con.execute("SELECT * FROM runs WHERE task=?", (tid,)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        ex = json.loads(self.con.execute("SELECT body FROM records WHERE run=? AND kind='export'", (r["id"],)).fetchone()["body"])
        dest = xp.EXPORTS / did
        man = json.loads((dest / "manifest.json").read_text())
        self.assertEqual(hashlib.sha256((dest / "manifest.json").read_bytes()).hexdigest(), ex["manifest_sha"])
        for f in man["files"]:
            self.assertEqual(hashlib.sha256((dest / f["name"]).read_bytes()).hexdigest(), f["sha256"])
        self.assertEqual(man["n_trials"], 4)
        rows = (dest / "trials.csv").read_text().splitlines()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0].split(","), xp.CSV_COLUMNS)
        repo = Path(self.proj()["repo"])
        self.assertIn(ex["manifest_sha"], (repo / "exports" / did / "HANDOFF.md").read_text())
        # research fetch of host local
        msha = ex["manifest_sha"]
        self.assertEqual(research.dois_in(f"Data: local:{msha} (export)"), [("local", msha)])
        wt = Path(tempfile.mkdtemp())
        spec_ = {"id": "ex-trials", "host": "local", "record": msha, "licence": "CC-BY-4.0"}
        with self.assertRaises(data.DataError) as e:
            data.fetch(spec_, research.data_policy(self.con), wt)
        self.assertIn("not signed", str(e.exception))
        self.con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                         (self.PID, "export", f"manifest:{msha}", "approve", 1, "test", time.time()))
        pol = research.data_policy(self.con)
        self.assertIn(msha, pol["signed_local"])
        rec = data.fetch(spec_, pol, wt)
        self.assertEqual(rec["licence"], "CC-BY-4.0")
        # one changed byte in an export file: refused
        f = dest / "trials.csv"
        dest.chmod(0o700); f.chmod(0o600)
        b = bytearray(f.read_bytes()); b[-2] ^= 1; f.write_bytes(bytes(b))
        with self.assertRaises(data.DataError) as e:
            data.Local().listing(msha, pol)
        self.assertIn("differs from its manifest hash", str(e.exception))
        b[-2] ^= 1; f.write_bytes(bytes(b))
        # the split by task_id keeps all cells of a task in one part
        pol50 = dict(pol, min_units=2)
        public, private = data.split(rec["key"], {"unit_column": "task_id", "outcome_columns": ["all_pass"], "reference_tables": []}, pol50)
        parts = {}
        for p in data.store_dir(rec["key"]).joinpath("split").rglob("trials.csv"):
            parts[p.parent.name] = {line.split(",")[xp.CSV_COLUMNS.index("task_id")] for line in p.read_text().splitlines()[1:]}
        self.assertTrue(parts)
        names = list(parts)
        for i, a in enumerate(names):
            for b_ in names[i + 1:]:
                self.assertFalse(parts[a] & parts[b_], "a task in two parts")

    def test_p12_order_seeded_and_followed(self):
        o1 = xd.trial_order(["a", "b", "c"], ["t1", "t2", "t3"], 5)
        self.assertEqual(o1, xd.trial_order(["a", "b", "c"], ["t1", "t2", "t3"], 5))
        self.assertNotEqual(o1, xd.trial_order(["a", "b", "c"], ["t1", "t2", "t3"], 6))
        did, sha, ids = self.trials(spec("p12-order", "edit", n=2, cells=["small-solo", "large-solo"]))
        d = json.loads((Path(self.proj()["repo"]) / xp.design_path(did)).read_text())
        got = []
        for r in self.con.execute("SELECT u.started, t.input FROM runs u JOIN tasks t ON t.id=u.task WHERE t.id IN (%s) ORDER BY u.started"
                                  % ",".join("?" * len(ids)), ids):
            i = json.loads(r["input"])
            got.append((i["task_id"], i["cell_id"]))
        self.assertEqual(got, [(o["task"], o["cell"]) for o in d["order"]])

    def test_design_problems(self):
        s = xd.example_template("ex-x", binary="/b", version="2.1.318")
        self.assertIn("register_row: the DATA-REGISTER row of the task set (owner)", xd.problems(s))
        s["register_row"] = "R"
        s["stop"]["spend_usd"] = 150.0
        self.assertEqual(xd.problems(s), [])
        s["taskgen"]["n"] = 49
        self.assertTrue(any("at least 50" in p for p in xd.problems(s)))
        self.assertEqual([c["id"] for c in xd.example_template()["cells"]], ["effort-medium", "effort-high"])


class P13Selfcheck(unittest.TestCase):
    def test_selfcheck_experiment_line(self):
        from factory.core import selfcheck
        ok, detail = selfcheck.check_experiment_pack()
        self.assertTrue(ok, detail)
        self.assertIn(("experiment pack", selfcheck.check_experiment_pack), selfcheck.checks(research, quick=True))


ROLE_TEXT = ("You work in a team of three. The analyst is {{name:analyst}}, the critic is {{name:critic}}, the judge is "
             "{{name:judge}}. You are {{name:analyst}}, the analyst. Solve the task.")
NAME_SETS = {"n0-ids": {"analyst": "Agent-1", "critic": "Agent-2", "judge": "Agent-3"},
             "n1-human": {"analyst": "Annabel", "critic": "Bennett", "judge": "Claudia"},
             "n2-mythic": {"analyst": "Athena", "critic": "Nemesis", "judge": "Themis"}}


def named_spec(did, scenario="sysprompt", tol=0.05, names=None, **upd):
    """A design about names: one base cell copied per name condition, only agent_names differ."""
    s = spec(did, scenario, cells=["small-solo"], **upd)
    base = s["cells"][0]
    s["cells"] = [dict(base, id=cid, append_system_prompt=ROLE_TEXT, agent_names=dict(n)) for cid, n in (names or NAME_SETS).items()]
    s["prompt_length_match"] = {"unit": "chars", "max_rel_diff": tol}
    return s


class AppendedSystemPrompt(Base):
    def test_validation(self):
        self.assertEqual(xd.problems(named_spec("ok-names")), [])
        s = named_spec("bad-ph")
        s["cells"][0]["append_system_prompt"] += " Ask {{name:judgee}}."
        self.assertTrue(any("judgee" in x for x in xd.problems(s)), xd.problems(s))
        s = named_spec("bad-names")
        s["cells"][1]["agent_names"] = {"Analyst": "x"}
        self.assertTrue(any("agent_names is" in x for x in xd.problems(s)))
        s = named_spec("no-text")
        del s["cells"][2]["append_system_prompt"]
        self.assertTrue(any("without an append_system_prompt" in x for x in xd.problems(s)))
        s = named_spec("bad-type")
        s["cells"][0]["append_system_prompt"] = 5
        self.assertTrue(any("is UTF-8 text" in x for x in xd.problems(s)))
        s = named_spec("bad-group")
        s["prompt_length_match"]["groups"] = [["n0-ids", "nope"]]
        self.assertTrue(any("groups" in x for x in xd.problems(s)))
        s = named_spec("bad-unit")
        s["prompt_length_match"]["unit"] = "words"
        self.assertTrue(any("prompt_length_match:" in x for x in xd.problems(s)))
        s = named_spec("other-key")
        s["cells"][0]["system_prompt"] = "x"
        self.assertTrue(any("keys" in x for x in xd.problems(s)))

    def test_length_match_tolerance(self):
        long = {"analyst": "Athena-Parthenos-of-the-Long-Name", "critic": "Nemesis", "judge": "Themis"}
        s = named_spec("len-far", names=dict(NAME_SETS, **{"n3-long": long}))
        p = xd.problems(s)
        self.assertTrue(any("more than 5% apart" in x and "n3-long" in x for x in p), p)
        s["prompt_length_match"]["max_rel_diff"] = 0.5
        self.assertEqual(xd.problems(s), [])
        # a group limits the check to the name conditions: a control cell outside it may differ
        s = named_spec("len-group", names=dict(NAME_SETS, **{"n3-long": long}))
        s["prompt_length_match"]["groups"] = [["n0-ids", "n1-human", "n2-mythic"]]
        self.assertEqual(xd.problems(s), [])
        s["prompt_length_match"]["unit"] = "chars_div4"
        self.assertEqual(xd.problems(s), [])
        r = xd.prompt_record(s["cells"][0])
        text = xd.cell_system_prompt(s["cells"][0])
        self.assertNotIn("{{", text)
        self.assertIn("You are Agent-1, the analyst", text)
        self.assertEqual((r["chars"], r["chars_div4"], r["sha256"]),
                         (len(text), -(-len(text) // 4), hashlib.sha256(text.encode()).hexdigest()))

    def test_flag_only_when_set(self):
        lim = xd.example_template()["limits"]
        cell = named_spec("flag")["cells"][2]
        a = harness.claude_args(cell, lim)
        self.assertEqual(a[a.index("--append-system-prompt") + 1], xd.cell_system_prompt(cell))
        self.assertIn("Nemesis", a[a.index("--append-system-prompt") + 1])
        self.assertNotIn("--append-system-prompt", harness.claude_args(xd.example_template()["cells"][0], lim))
        self.assertNotIn("--append-system-prompt", harness.claude_args(dict(xd.example_template()["cells"][0], append_system_prompt=""), lim))

    def test_trials_get_and_record_the_prompt(self):
        did, sha, ids = self.trials(named_spec("names-e2e"))
        d = json.loads(xd.dumps(xp.load_design(self.con, self.proj(), did)[0]))
        self.assertEqual(set(d["prompt_lengths"]), set(NAME_SETS))
        seen = {}
        for rows in self.runs_of(ids):
            r = rows[-1]
            self.assertEqual(r["outcome"], "passed", r["reason"])
            t = self.record(r["id"])
            cell = next(c for c in d["cells"] if c["id"] == t["cell_id"])
            text = xd.cell_system_prompt(cell)
            self.assertEqual(t["append_system_prompt"], text)
            self.assertEqual(t["append_system_prompt_chars"], len(text))
            self.assertEqual(t["append_system_prompt_sha256"], d["prompt_lengths"][cell["id"]]["sha256"])
            self.assertEqual(t["agent_names"], NAME_SETS[cell["id"]])
            diff = (xp.EXP_ROOT / self.PID / "trials" / did / r["id"] / "work.diff").read_text()
            got = json.loads(next(x[1:] for x in diff.splitlines() if x.startswith("+{")))
            self.assertEqual(got, {"present": True, "text": text})   # the binary got exactly the recorded text
            seen[cell["id"]] = t
            row = xp.csv_row(t)
            self.assertEqual(row["append_system_prompt_chars"], len(text))
            self.assertEqual(row["agent_names"], json.dumps(NAME_SETS[cell["id"]], sort_keys=True))
            self.assertEqual(row["append_system_prompt_chars_div4"], -(-len(text) // 4))
        self.assertEqual(set(seen), set(NAME_SETS))
        md = (Path(self.proj()["repo"]) / "designs" / did / "design.md").read_text()
        self.assertIn("You are Athena, the analyst", md)

    def test_plain_cell_records_no_prompt(self):
        did, sha, ids = self.trials(spec("plain-sp", "sysprompt", cells=["small-solo"]))
        t = self.record(self.runs_of(ids)[0][-1]["id"])
        self.assertEqual((t["append_system_prompt"], t["append_system_prompt_chars"], t["agent_names"]), ("", 0, {}))
        diff = (xp.EXP_ROOT / self.PID / "trials" / did / t["run_id"] / "work.diff").read_text()
        self.assertIn('{"present": false, "text": null}', diff)

    def test_changed_prompt_is_infra(self):
        c = named_spec("tamper")["cells"][0]
        ctx = {"cell": c, "task": {}, "limits": {}, "harness_sha": xd.harness_sha(),
               "prompt_length": dict(xd.prompt_record(c), chars=1)}
        with self.assertRaises(harness.TrialInfra) as e:
            harness.run(ctx, "tamper-run", TMP / "nowhere")
        self.assertIn("differs from the design record", str(e.exception))

    def test_limit_trial_still_records_the_prompt(self):
        # a trial that ends at the proxy ceiling still carries the prompt of its cell, checked against the design
        s = named_spec("names-ceiling", "ceiling", names={k: NAME_SETS[k] for k in ("n0-ids", "n1-human")},
                       limits={"proxy_ceiling_usd": 0.001})
        did, sha, ids = self.trials(s)
        d = xp.load_design(self.con, self.proj(), did)[0]
        for rows in self.runs_of(ids):
            t = self.record(rows[0]["id"])
            self.assertEqual((rows[0]["outcome"], t["outcome"], t["limit"]), ("passed", "limit", "proxy_ceiling"))
            self.assertEqual(t["append_system_prompt_sha256"], d["prompt_lengths"][t["cell_id"]]["sha256"])
            self.assertIn(NAME_SETS[t["cell_id"]]["analyst"], t["append_system_prompt"])

    def assertRefused(self, s, needle):
        try:
            p = xd.problems(s)
        except Exception as e:   # validation never raises
            self.fail(f"problems raised {e!r}")
        self.assertTrue(any(needle in x for x in p), p)

    def test_refusals(self):
        def one(did, f):
            s = named_spec(did)
            f(s)
            return s
        text = "append_system_prompt is UTF-8 text"
        names = "agent_names is {role: name}"
        self.assertRefused(one("nul-text", lambda s: s["cells"][0].update(append_system_prompt=ROLE_TEXT + "\x00")), text)
        self.assertRefused(one("sur-text", lambda s: s["cells"][0].update(append_system_prompt=ROLE_TEXT + "\ud800")), text)
        for bad in ("Ann\x00", "Ann\udc80", "Ann;x", "Ann=x", "Ann{", "Ann}", "Ann\nB", "Ann\tB", "Ann\x1b", " "):
            self.assertRefused(one("bad-name", lambda s: s["cells"][1]["agent_names"].update(critic=bad)), names)
        big = {"analyst": "\u00c4" * 80, "critic": "B", "judge": "C"}
        self.assertRefused(one("too-big", lambda s: s["cells"][0].update(append_system_prompt="{{name:analyst}}" * 1200,
                                                                          agent_names=big)), "over 100000 UTF-8 bytes")
        self.assertRefused(one("bad-ph", lambda s: s["cells"][0].update(append_system_prompt=ROLE_TEXT + " {{name:Judge}}")),
                           "malformed")
        self.assertRefused(one("bad-ph2", lambda s: s["cells"][0].update(append_system_prompt=ROLE_TEXT + " {{name:judge}")),
                           "malformed")
        for v in (True, False):
            self.assertRefused(one("bool", lambda s: s["prompt_length_match"].update(max_rel_diff=v)), "prompt_length_match:")
        self.assertRefused(one("dup", lambda s: s["prompt_length_match"].update(groups=[["n0-ids", "n0-ids"]])), "distinct")
        self.assertRefused(one("unhash", lambda s: s["prompt_length_match"].update(groups=[["n0-ids", ["x"]]])), "groups")
        for bad_id in (5, None, ["x"], {"a": 1}):
            s = named_spec("bad-id")
            s["cells"][0]["id"] = bad_id
            self.assertRefused(s, "the id is text")
        s = named_spec("not-dict")
        s["cells"].append("n9")
        self.assertRefused(s, "each cell is an object")
        s = named_spec("not-list")
        s["cells"] = {"a": 1}
        self.assertRefused(s, "cells: a list")
        for leak in ("Read hidden/cases.json first.", "Do not edit app/pipeline.py.", "Match app/**/*.py.",
                     "Make test_pipeline_1 pass."):
            self.assertRefused(one("leak", lambda s: s["cells"][0].update(append_system_prompt=ROLE_TEXT + " " + leak)),
                               "grade files or hidden tests")

    def test_hidden_test_name_refused_at_build(self):
        s = named_spec("leak-hidden", names={k: NAME_SETS[k] for k in ("n0-ids", "n1-human")})
        names = [t["name"] for t in json.loads(taskgen.generate(s["taskgen"]["seed"], 0, SIZE)["hidden"]["cases.json"])["tests"]]
        stage = next(n for n in names if not n.startswith("test_pipeline_"))
        for c in s["cells"]:
            c["append_system_prompt"] = ROLE_TEXT + f" Run {stage} first."
        self.assertEqual(xd.problems(s), [])   # the stage test names are known only once the task set exists
        with self.assertRaises(SystemExit) as e:
            xp.add_design(self.con, self.PID, s)
        self.assertIn(stage, str(e.exception))
        self.assertFalse((xp.EXP_ROOT / self.PID / "tasksets" / "leak-hidden").exists())
        self.assertIsNone(self.con.execute("SELECT 1 FROM frozen WHERE project=? AND path=?",
                                           (self.PID, xp.design_path("leak-hidden"))).fetchone())

    def test_default_group_is_the_named_cells(self):
        s = named_spec("grp-default")
        plain = dict(s["cells"][0], id="ctrl-plain")
        del plain["append_system_prompt"], plain["agent_names"]
        s["cells"].append(plain)   # 0 chars against about 160: outside the default group, so no refusal
        self.assertEqual(xd.problems(s), [])
        long = {"analyst": "Athena-Parthenos-of-the-Long-Name", "critic": "Nemesis", "judge": "Themis"}
        s["cells"].append(dict(s["cells"][0], id="n3-long", agent_names=long))
        self.assertRefused(s, "n3-long")
        # one named cell and an unnamed prompt cell of another length: fewer than 2 named cells, no check
        s = named_spec("grp-one", names={"n0-ids": NAME_SETS["n0-ids"]})
        s["cells"].append(dict(s["cells"][0], id="other", append_system_prompt="Short."))
        del s["cells"][1]["agent_names"]
        self.assertEqual(xd.problems(s), [])
        s["prompt_length_match"]["groups"] = [["n0-ids", "other"]]   # an explicit group is still checked
        self.assertRefused(s, "apart")

    def test_missing_prompt_entry_is_infra(self):
        c = named_spec("missing")["cells"][0]
        ctx = {"cell": c, "task": {}, "limits": {}, "harness_sha": xd.harness_sha(), "prompt_lengths_set": True,
               "prompt_length": None}
        with self.assertRaises(harness.TrialInfra) as e:
            harness.run(ctx, "missing-run", TMP / "nowhere")
        self.assertIn("none for this cell", str(e.exception))

    def test_prompt_code_drift_is_infra(self):
        # the prompt function changes between design build and trial run. The harness sha catches an edit of the file
        # on disk; this checks that the record comparison also catches a change the file sha cannot see. The runner
        # runs trials in a subprocess, so the trial context comes from the pack and the harness runs here.
        s = named_spec("drift", names={k: NAME_SETS[k] for k in ("n0-ids", "n1-human")})
        did, sha = self.ready(s)
        tid = xp.schedule(self.con, self.PID, did, limit=1)[0]
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        self.assertEqual(xp.task_refusal(self.con, self.proj(), task), "")
        ctx = json.loads(xp.build_prompt(self.con, self.proj(), task, json.loads(task["input"]))[0])
        self.assertTrue(ctx["prompt_lengths_set"])
        orig = xd.cell_system_prompt
        with mock.patch.object(xd, "cell_system_prompt", lambda c: orig(c) + " Be brief."):
            with self.assertRaises(harness.TrialInfra) as e:
                harness.run(ctx, "drift-run", TMP / "drift")
        self.assertIn("differs from the design record", str(e.exception))
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE id=?", (tid,))

    def test_prompt_code_in_harness_sha_and_frozen_sha_stable(self):
        self.assertIn("design.py", xd.HARNESS_FILES)
        did, sha = self.ready(named_spec("frozen-sha", names={k: NAME_SETS[k] for k in ("n0-ids", "n1-human")}))
        d1, s1, p1 = xp.load_design(self.con, self.proj(), did)
        d2, s2, p2 = xp.load_design(self.con, self.proj(), did)
        self.assertEqual((s1, s2, p1, p2), (sha, sha, [], []))
        self.assertEqual(xd.sha(xd.dumps(d1)), sha)   # the record round-trips byte for byte
        self.assertEqual(xd.render_md(d1, s1), xd.render_md(d2, s2))
        self.assertEqual(xp.design_state(self.con, self.proj(), did)[2], [])

    def test_md_fence_longer_than_prompt_backticks(self):
        s = named_spec("fence", names={k: NAME_SETS[k] for k in ("n0-ids", "n1-human")})
        for c in s["cells"]:
            c["append_system_prompt"] = ROLE_TEXT + " Reply as ````json {}```` only."
        d = xd.build(s, [])
        md = xd.render_md(d, "0" * 64)
        self.assertIn("\n`````text\n", md)
        self.assertIn("only.\n`````\n", md)


if __name__ == "__main__":
    unittest.main()


class FrozenBinaryRule(unittest.TestCase):
    def test_a_design_cannot_name_the_owners_install(self):
        # the auto-updater deletes old versions under ~/.local/share/claude, so a trial would stop as not runnable
        from factory.packs.experiment import design as _dz
        d = _dz.example_template("ex-x", pilot=True, binary=str(Path.home() / ".local/share/claude/versions/2.1.319"), version="2.1.319")
        self.assertTrue(any("frozen copy" in x for x in _dz.problems(d)), _dz.problems(d))
        ok = _dz.example_template("ex-y", pilot=True, binary=str(Path.home() / ".local/share/factory/claude/2.1.319/claude"), version="2.1.319")
        self.assertFalse(any("frozen copy" in x for x in _dz.problems(ok)))

