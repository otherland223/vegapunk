"""Daily oversight (docs/OPERATIONS.md): `factory oversee` with its lock and steps,
backup pruning, the unit files, the reversal check at line-synthesis ingest, the re-verify sweep, forecast
resolution and scoring, the digest additions, and the lab head's owner question.
The oversee runs use their own temp state in a subprocess. A fake clock moves time.time for the re-verify sweep.
Run: python3 -m unittest tests.test_phase7  (from the repo root)
"""
import contextlib, fcntl, json, os, shutil, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-p7-"))
(TMP / "TEST_STATE").touch()   # its folders are states of tests, also those that a test fills before it opens the ledger
NOWT = TMP / "nowt"   # an empty worktree: a run that changed no file (a folder that is no worktree is refused)
subprocess.run(["git", "init", "-q", str(NOWT)], check=True)
subprocess.run(["git", "-C", str(NOWT), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "empty"], check=True)
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from factory.core import backup, dashboard, db, digest, forecasts, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
import needs  # noqa: E402

REAL_TIME = time.time
DAY = 86400


def clock(days):
    """Fake clock: every time.time() call is `days` later."""
    return mock.patch.object(time, "time", lambda: REAL_TIME() + days * DAY)


@contextlib.contextmanager
def owner_shell():
    """The owner's own terminal: no agent run, no control plane, no Claude session (tests started from one inherit CLAUDECODE)."""
    with mock.patch.dict(os.environ):
        for k in ("CLAUDECODE", "FACTORY_RUN_ID", "FACTORY_CHANNEL"):
            os.environ.pop(k, None)
        yield


def factory(state, *args, prefix=""):
    """Run the CLI in a subprocess against its own state (the module state may be another test module's)."""
    code = f"import sys; sys.path.insert(0, {str(ROOT)!r})\n{prefix}\nfrom factory.cli import main; raise SystemExit(main({list(args)!r}))"
    env = {**os.environ, "FACTORY_STATE": str(state)}
    return subprocess.run([sys.executable, "-I", "-c", code], env=env, capture_output=True, text=True, timeout=300)


def fresh_state(name):
    st = TMP / name
    db.connect(st / "ledger.sqlite").close()
    return st


def events(state, kind):
    con = db.connect(state / "ledger.sqlite", readonly=True)
    rows = [json.loads(r["body"]) for r in con.execute("SELECT body FROM events WHERE kind=? ORDER BY id", (kind,))]
    con.close()
    return rows


def section(text, title):
    return text.split(f"## {title}\n", 1)[1].split("\n## ", 1)[0]


class Oversee(unittest.TestCase):
    def test_oversee_runs_each_step_once_and_locks(self):
        st = fresh_state("o1")
        r = factory(st, "oversee")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        steps = events(st, "oversee_step")
        self.assertEqual([s["step"] for s in steps], ["backup", "audit", "reverify", "forecasts", "digest"])
        self.assertTrue(all(s["outcome"] == "ok" for s in steps if s["step"] != "forecasts"), steps)   # skipped in a Claude session
        self.assertEqual(len(backup.backups(st / "backups")), 1)
        self.assertTrue((st / "digest.md").is_file())
        self.assertEqual(len(list((st / "digests").glob("*.md"))), 1)
        self.assertFalse(list((st / "backups").glob("*.partial")))
        with open(st / "oversee.lock", "w") as lock:   # a second run while the lock is held
            fcntl.flock(lock, fcntl.LOCK_EX)
            r = factory(st, "oversee")
        self.assertEqual(r.returncode, 75, r.stdout + r.stderr)
        self.assertEqual(len(events(st, "oversee_busy")), 1)
        self.assertEqual(len(events(st, "oversee_step")), 5)

    def test_oversee_without_ledger_creates_nothing(self):
        st = TMP / "o-none"
        r = factory(st, "oversee")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no ledger", r.stderr)
        self.assertFalse(st.exists())

    def test_failing_audit_does_not_stop_the_other_steps(self):
        st = fresh_state("o2")
        r = factory(st, "oversee", prefix="from factory.core import audit\ndef boom(con): raise RuntimeError('forced')\naudit.run = boom")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        steps = {s["step"]: s for s in events(st, "oversee_step")}
        self.assertEqual(steps["audit"]["outcome"], "failed")
        self.assertIn("forced", steps["audit"]["reason"])
        for name in ("backup", "reverify", "digest"):
            self.assertEqual(steps[name]["outcome"], "ok", steps[name])
        text = (st / "digest.md").read_text()
        self.assertIn("## Oversight steps", text.split("## Needs the owner")[0])
        self.assertIn("- audit: failed (RuntimeError: forced)", section(text, "Oversight steps"))

    # the backup does not hold the write lock, so it runs while a task runs
    def test_backup_runs_while_a_task_runs(self):
        st = fresh_state("o3")
        con = db.connect(st / "ledger.sqlite")
        con.execute("INSERT INTO projects(id, pack, title, stage, repo, created) VALUES('b3','research','b3','0-question','/nonexistent',?)", (time.time(),))
        con.execute("INSERT INTO tasks(project, type, stage, status, created) VALUES('b3','critic','0-question','running',?)", (time.time(),))
        con.close()
        factory(st, "oversee")
        b = [s for s in events(st, "oversee_step") if s["step"] == "backup"]
        self.assertEqual(b[0]["outcome"], "ok", b)
        self.assertEqual(len(backup.backups(st / "backups")), 1)

    def test_prune_keeps_seven_and_handles_read_only_files(self):
        out = TMP / "prune"
        for i in range(8):
            d = out / f"factory-2026010{i}-000000" / "data" / "store"
            d.mkdir(parents=True)
            (d / "table.tab").write_text("x\n")
            (d / "table.tab").chmod(0o444)
            d.chmod(0o555)   # the data store copy is read-only by design
        gone = backup.prune(out, 7)
        self.assertEqual(gone, ["factory-20260100-000000"])
        self.assertEqual([p.name for p in backup.backups(out)], [f"factory-2026010{i}-000000" for i in range(1, 8)])

    def test_failed_backup_leaves_no_directory(self):
        con = db.connect()
        (db.STATE / "control").mkdir(parents=True, exist_ok=True)   # one KEEP tree, so a copy is attempted
        out = TMP / "bfail"
        out.mkdir()
        with mock.patch.object(backup.shutil, "copytree", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                backup.backup(con, out)
        self.assertEqual(list(out.iterdir()), [])

    def test_partial_backup_is_never_a_backup(self):
        out = TMP / "partial"
        for name in ("factory-20251231-000000", "factory-20260101-000000.partial"):
            (out / name).mkdir(parents=True)
            (out / name / "ledger.sqlite").write_text("")
        self.assertEqual([p.name for p in backup.backups(out)], ["factory-20251231-000000"])   # also the low-disk reference
        with self.assertRaises(SystemExit) as e:
            backup.restore(out / "factory-20260101-000000.partial", state=TMP / "restore-target")
        self.assertIn("partial", str(e.exception))
        old = out / "factory-20260101-000000.partial"
        os.utime(old, (time.time() - 2 * 86400,) * 2)   # a backup that died two days ago is pruned
        self.assertIn(old.name, backup.prune(out, keep=7))
        self.assertFalse(old.exists())

    @unittest.skipUnless(shutil.which("systemd-analyze") and Path("/run/systemd/system").exists(), "systemd does not run on this machine")
    def test_unit_files_verify(self):
        units = [ROOT / "systemd" / "factory-oversight.service", ROOT / "systemd" / "factory-oversight.timer"]
        r = subprocess.run(["systemd-analyze", "--user", "verify", *map(str, units)], capture_output=True, text=True,
                           env=needs.installed(TMP / "home"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        svc, timer = (u.read_text() for u in units)
        self.assertRegex(svc, r"(?m)^ExecStart=(/|%h/)\S+ oversee$")
        self.assertRegex(svc, r"(?m)^Environment=FACTORY_STATE=(/|%h/)\S+$")
        self.assertIn("Persistent=true", timer)


class Ledger(unittest.TestCase):
    """Tests on the shared module ledger, with their own project ids."""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_SCENARIO", "FAKE_REFUTE", "FAKE_CNV", "FAKE_REVERIFY_MODE", "FAKE_OWNER_QUESTION", "FAKE_ROLES", "FAKE_TASKS"):
            os.environ.pop(k, None)

    def lab(self, lid):
        cli.cmd_project(self.con, lid, lid, lid.split("-")[0], "0-question", "exploratory", "lab charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id=?", (lid,))
        return self.con.execute("SELECT * FROM projects WHERE id=?", (lid,)).fetchone()

    def project(self, pid, lab, stage, status, mode="exploratory", kind="project"):
        self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, status, mode, repo, kind, created) VALUES(?,?,?,?,?,?,?,?,?,?)",
                         (pid, "research", lab, pid, stage, status, mode, str(TMP / pid), kind, time.time()))

    def record(self, project, kind, body, stage="0-question", created=None, writer="runner"):
        cur = self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                               (project, kind, stage, json.dumps(body), writer, created or time.time()))
        return cur.lastrowid

    def points(self, pid, action):
        return [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point' ORDER BY id", (pid,))
                if json.loads(r["body"]).get("action") == action or json.loads(r["body"]).get("action", "").startswith(action + ":")]

    def mine(self, lid):
        return self.con.execute("SELECT * FROM tasks WHERE project=? AND created_by='reverify' ORDER BY id", (lid,)).fetchall()

    def drop_others(self, lid):
        """The fake clock makes older reported projects of other tests due too: their re-verify tasks never run."""
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE created_by='reverify' AND project!=? AND status='queued'", (lid,))

    def reported_project(self, pid, lab, n):
        """A reported exploratory project whose report uses n verified sources S1..Sn."""
        self.project(pid, lab, "reported", "reported")
        self.record(pid, "verify", {"checks": [{"card": "V01", "result": "confirmed", "tag": "V", "item": f"item {i}",
                                                "url": f"https://example.org/{pid}/{i}", "quote": f"the quote number {i} here"}
                                               for i in range(1, n + 1)], "notes_file": "notes/verify/v.md"})
        self.record(pid, "report", {"path": "report/report.md", "sha256": "x",
                                    "used": {"numbers": {}, "claims": [], "sources": [f"S{i}" for i in range(1, n + 1)]}}, stage="8-writing")

    def reverify_task(self, lid, pid, status="queued"):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES(?,?,?,?,?,?,?)",
                         (lid, "verify", "0-question", json.dumps({"reverify": pid, "sources": pack.due_sources(self.con, pid)[0]}),
                          status, "reverify", time.time()))

    def line(self, key, reverses, cover_with):
        """A lab with an earlier line synthesis on {a:C1, a:C2}, and a new one that drops a:C2 and adds b:C1."""
        a, b = f"r{key}-a", f"r{key}-b"
        return self.synth(key, [f"{a}:C1", f"{a}:C2"], [f"{a}:C1", f"{b}:C1"],
                          [{"earlier": "C2 held", "because": {"new": b, "old": a}[cover_with], "premise": f"{a}:C2"}] if reverses else [])

    def synth(self, key, before, after, reverses, a_status="reported"):
        """Projects a (reported before the earlier synthesis) and b (reported after it). Ingest a new line synthesis."""
        lid, a, b = f"labR{key}-lab", f"r{key}-a", f"r{key}-b"
        lab = self.lab(lid)
        now = time.time()
        for pid, t in ((a, now - 1000), (b, now - 100)):
            self.project(pid, f"labR{key}", "reported", "reported")
            self.con.execute("INSERT INTO events(project, kind, body, created) VALUES(?,?,?,?)",
                             (pid, "advanced", json.dumps({"frm": "9-paper-review", "to": "reported", "by": "lifecycle"}), t))
        if a_status != "reported":   # sent back to writing after the earlier synthesis
            self.con.execute("UPDATE projects SET status=?, stage='8-writing' WHERE id=?", (a_status, a))
        self.record(lid, "line_synthesis", {"projects": [a], "premises": [{"claim": c, "text": "t"} for c in before]}, created=now - 500)
        cur = self.con.execute("INSERT INTO tasks(project, type, stage, status, created) VALUES(?,?,?,?,?)",
                               (lid, "synthesize_line", "0-question", "done", now))
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (cur.lastrowid,)).fetchone()
        run = f"run-line-{key}"
        self.con.execute("INSERT INTO runs(id, task, role, started) VALUES(?,?,?,?)", (run, task["id"], "synthesis", now))
        out = {"handoff": "h", "file": "lines/main.md", "projects": [a, b],
               "premises": [{"claim": c, "text": "t"} for c in after], "narrative": "n",
               "emergent_conclusions": [], "remaining_gaps": [], "proposed_follow_up": [], "reverses": reverses}
        pack.ingest(self.con, lab, task, run, out)
        metas = [t for t in self.con.execute("SELECT input FROM tasks WHERE project='meta' AND type='meta_audit'")
                 if json.loads(t["input"]).get("event") == "reversal" and json.loads(t["input"]).get("project") == lid]
        return self.points(lid, "reversal"), metas

    def test_reversal_drop_without_reverses(self):
        pts, metas = self.line("7a", False, None)
        self.assertEqual((len(pts), len(metas)), (1, 1))
        self.assertIn("r7a-a:C2", json.loads(pts[0]["body"])["question"])
        self.assertFalse(json.loads(pts[0]["body"])["blocking"])

    def test_reversal_covered_by_new_project(self):
        pts, metas = self.line("7b", True, "new")
        self.assertEqual((len(pts), len(metas)), (0, 0))

    def test_reversal_because_old_project(self):
        pts, metas = self.line("7c", True, "old")
        self.assertEqual((len(pts), len(metas)), (1, 1))
        self.assertIn("was not reported after the previous line synthesis", json.loads(pts[0]["body"])["question"])

    def test_reversal_per_premise(self):
        a, b = "r7d-a", "r7d-b"
        pts, metas = self.synth("7d", [f"{a}:C1", f"{a}:C2", f"{a}:C3", f"{a}:C4"], [f"{a}:C1", f"{b}:C1"],
                                [{"earlier": "C2 held", "because": b, "premise": f"{a}:C2"}])
        self.assertEqual((len(pts), len(metas)), (1, 1))
        faults = [l for l in json.loads(pts[0]["body"])["question"].splitlines() if l.startswith("- premise")]
        self.assertEqual(len(faults), 2)
        self.assertTrue(any(f"{a}:C3" in l for l in faults) and any(f"{a}:C4" in l for l in faults))
        self.assertFalse(any(f"{a}:C2" in l for l in faults))
        pts, metas = self.synth("7e", ["r7e-a:C1", "r7e-b:C1"], ["r7e-b:C1"], [], a_status="active")   # a was sent back to writing
        self.assertEqual((len(pts), len(metas)), (0, 0))

    def test_line_context_has_previous_premises(self):
        lab = self.lab("labP7-lab")
        self.record("labP7-lab", "line_synthesis", {"premises": [{"claim": "p7-a:C1", "text": "the first claim"}]})
        prompt, _ = pack.build_prompt(self.con, lab, {"id": 0, "type": "synthesize_line", "stage": "0-question"}, {})
        ctx = json.loads(prompt.split("## Context (from the ledger)\n```json\n", 1)[1].rsplit("\n```", 1)[0])
        self.assertEqual(ctx["previous_premises"], [{"claim": "p7-a:C1", "text": "the first claim"}])

    def test_held_reverify_blocks_nothing(self):
        for lid, held, held_by, want in (("labH7-lab", "verify", "reverify", "lab_head"), ("labI7-lab", "critic", None, "verify")):
            self.lab(lid)
            self.con.execute("INSERT INTO tasks(project, type, stage, status, created_by, created) VALUES(?,?,?,?,?,?)",
                             (lid, held, "0-question", "hold", held_by, time.time()))
            self.con.execute("INSERT INTO tasks(project, type, stage, status, created_by, created) VALUES(?,?,?,?,?,?)",
                             (lid, want, "0-question", "queued", None if held_by else "reverify", time.time()))
            t = runner.lease_next(self.con, lid)
            self.assertEqual(t["type"] if t else None, want)
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (lid,))

    def test_reverify_must_check_every_source(self):
        lid = "labW7-lab"
        self.lab(lid)
        self.reported_project("w7-exp", "labW7", 2)
        for mode, why in (("drop", "re-verify: no check for source https://example.org/w7-exp/2"),
                          ("slash", "which is no input source")):
            self.reverify_task(lid, "w7-exp")
            due = pack.due_sources(self.con, "w7-exp")[1]
            os.environ.update(FAKE_SCENARIO="reverify_ok", FAKE_REVERIFY_MODE=mode)
            r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, lid)[0],)).fetchone()
            self.assertEqual(r["outcome"], "failed")
            self.assertIn(why, r["reason"])
            self.assertEqual(pack.reverify_records(self.con, "w7-exp"), [])
            self.assertEqual(pack.due_sources(self.con, "w7-exp")[1], due)   # the clock of the left-out source does not reset
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (lid,))

    def test_cancelled_reverify_is_not_requeued_and_is_listed(self):
        lid = "labC7-lab"
        self.lab(lid)
        self.reported_project("c7-exp", "labC7", 1)
        try:
            with clock(181):
                pack.reverify_sweep(self.con)
                self.assertEqual(len(self.mine(lid)), 1)
                self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=?", (lid,))
            with clock(182):
                pack.reverify_sweep(self.con)
                self.assertEqual(len(self.mine(lid)), 1)
                lines = pack.reverify_lines(self.con)
            self.assertIn(f"- c7-exp: re-verify task {self.mine(lid)[0]['id']} is cancelled, 1 days old", lines)
            with clock(189):   # a cancelled re-verify is tried again after a week, not after 180 days
                pack.reverify_sweep(self.con)
                self.assertEqual(len(self.mine(lid)), 2)
                self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (lid,))   # not part of the next check
        finally:
            self.drop_others(lid)
        self.reported_project("c7-two", "labC7", 2)   # two refuted sources: two points, neither stale
        self.reverify_task(lid, "c7-two")
        os.environ.update(FAKE_SCENARIO="reverify_ok", FAKE_REFUTE="S1,S2")
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (runner.work(self.con, pack, 1, lid)[0],)).fetchone()
        self.assertEqual(r["outcome"], "passed", r["reason"])
        pts = self.points("c7-two", "reverify_refuted")
        self.assertEqual([json.loads(p["body"])["action"] for p in pts], ["reverify_refuted:S1", "reverify_refuted:S2"])
        stale = digest.stale_lines(self.con, time.time())
        self.assertFalse([l for l in stale if any(f"point {p['id']} " in l for p in pts)])

    def test_adopted_project_due_is_listed(self):
        self.project("a7-adopt", None, "11-after", "active", "confirmatory", kind=None)
        self.record("a7-adopt", "after", {"sources": {"S1": {"item": "i", "url": "https://example.org/a7", "quote": "a quote here"}},
                                          "reverify_by": "2026-01-01"}, stage="11-after")
        pack.reverify_sweep(self.con)
        self.assertFalse([t for t in self.con.execute("SELECT input FROM tasks WHERE created_by='reverify'")
                          if json.loads(t["input"]).get("reverify") == "a7-adopt"])
        self.assertIn("- re-verify due, no lab to run it on: a7-adopt, due 2026-01-01", pack.reverify_lines(self.con))

    def test_reverify_sweep_both_modes(self):
        lid = "labV7-lab"
        self.lab(lid)
        self.reported_project("v7-exp", "labV7", 3)
        self.project("v7-conf", "labV7", "11-after", "active", "confirmatory")
        self.record("v7-conf", "verify", {"checks": [{"card": "V01", "result": "confirmed", "tag": "V", "item": f"item {i}",
                                                     "url": f"https://example.org/v7-conf/{i}", "quote": f"the quote number {i} here"}
                                                    for i in (1, 2, 3)], "notes_file": "notes/verify/v.md"})
        self.record("v7-conf", "after", {"sources": pack.verified_sources(self.con, "v7-conf"),
                                         "reverify_by": time.strftime("%Y-%m-%d", time.localtime(time.time() + 180 * DAY))}, stage="11-after")
        before = {p: pack.verified_sources(self.con, p) for p in ("v7-exp", "v7-conf")}

        def run_all(n):
            for rid in runner.work(self.con, pack, n, lid):
                r = self.con.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
                self.assertEqual(r["outcome"], "passed", r["reason"])
        try:
            pack.reverify_sweep(self.con)   # not due yet
            self.assertEqual(self.mine(lid), [])
            os.environ.update(FAKE_SCENARIO="reverify_ok", FAKE_REFUTE="S1", FAKE_CNV="S3")
            with clock(181):
                pack.reverify_sweep(self.con)
                ts = self.mine(lid)
                self.assertEqual(sorted(json.loads(t["input"])["reverify"] for t in ts), ["v7-conf", "v7-exp"])
                self.assertEqual({t["type"] for t in ts} | {t["stage"] for t in ts}, {"verify", "0-question"})
                self.assertEqual([s["id"] for s in json.loads(ts[0]["input"])["sources"]], ["S1", "S2", "S3"])
                run_all(2)
                self.assertEqual([t["status"] for t in self.mine(lid)], ["done", "done"])
                pack.reverify_sweep(self.con)   # the same day
                self.assertEqual(len(self.mine(lid)), 2)
            with clock(182):   # the day after: S3 could not be verified, so it is tried once more
                pack.reverify_sweep(self.con)
                retry = self.mine(lid)[2:]
                self.assertEqual([[s["id"] for s in json.loads(t["input"])["sources"]] for t in retry], [["S3"], ["S3"]])
                run_all(2)
            with clock(183):   # two attempts: no more retries until the next 180 days
                pack.reverify_sweep(self.con)
            self.assertEqual(len(self.mine(lid)), 4)
            for pid in ("v7-exp", "v7-conf"):
                self.assertEqual([json.loads(p["body"])["action"] for p in self.points(pid, "reverify_refuted")], ["reverify_refuted:S1"])
                self.assertEqual(pack.verified_sources(self.con, pid), before[pid])   # the report's sources stay as they were
                rv = pack.reverify_records(self.con, pid)
                self.assertEqual(len(rv), 2)
                self.assertEqual({self.con.execute("SELECT project FROM records WHERE id=?", (r["id"],)).fetchone()[0] for r in rv}, {lid})
                self.assertEqual(pack.due_sources(self.con, pid)[1], rv[-1]["created"] + 180 * DAY)
            text = digest.write(self.con, pack, state=TMP).read_text()
            for pid in ("v7-exp", "v7-conf"):
                self.assertIn(f"- {pid}: refuted at re-verify: https://example.org/{pid}/1", section(text, "Re-verify"))
                self.assertIn(f"- {pid}: could not verify after 2 attempts: https://example.org/{pid}/3", section(text, "Re-verify"))
        finally:
            self.drop_others(lid)

    def test_forecast_scores(self):
        con = db.connect(TMP / "f7" / "ledger.sqlite")
        t0 = time.mktime(time.strptime("2025-12-01", "%Y-%m-%d"))

        def fc(c, project, statement, p, deadline="2026-01-01", created=None):
            return c.execute("INSERT INTO forecasts(project, statement, probability, resolution_rule, resolver, deadline, created) VALUES(?,?,?,?,?,?,?)",
                             (project, statement, p, "r", "owner", deadline, created or t0 + c.execute("SELECT COUNT(*) FROM forecasts").fetchone()[0])).lastrowid
        with owner_shell():
            a1, a2 = fc(con, "f-a", "A01: holds", 0.6), fc(con, "f-a", "A01: holds", 0.8)   # one question, two rows
            b = fc(con, "f-a", "A02: holds", 0.3)
            q = fc(con, "f-a", "A03: holds", 0.5, deadline="2027-Q2")
            fc(con, "f-a", "A01: holds", 0.99, deadline="2099-01-01", created=time.time())   # written after the deadline: not scored
            self.assertEqual(forecasts.resolve(con, a2, "1", "paper out")["status"], "applied")
            self.assertEqual(forecasts.resolve(con, b, "0", "no paper")["status"], "applied")
            again = forecasts.resolve(con, b, "1", "second look")
            self.assertEqual(again["status"], "refused")
            self.assertIn("--correct", again["why"])
            self.assertEqual(forecasts.resolve(con, a1, "0", "sibling row")["status"], "refused")   # the same question
            self.assertEqual(forecasts.resolve(con, a1, "0", "sibling row", correct="  ")["status"], "refused")
            with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "r1"}):
                self.assertEqual(forecasts.resolve(con, a1, "1", "x", correct="c")["status"], "refused")
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
                self.assertEqual(forecasts.resolve(con, a1, "1", "x", correct="c")["status"], "refused")
        with self.assertRaises(Exception):
            con.execute("UPDATE forecast_resolutions SET outcome=0")
        text = "\n".join(forecasts.score_lines(con))
        row = next(l for l in text.splitlines() if l.startswith("| overall |"))
        # A01 scored with its newest forecast before the deadline 0.8 -> 0.04, A02 0.3 -> 0.09; base rate 0.5 -> 0.25; skill 1 - 0.065 / 0.25
        self.assertEqual(row, "| overall | 2 | 0 | 5 | 0 | 0.065 | 0.250 | 0.740 |")
        self.assertIn("score not yet meaningful", text)
        self.assertIn(f"forecast {q} (f-a): deadline unreadable (2027-Q2)", text)
        self.assertIn("written after the question's deadline 2026-01-01", text)
        self.assertIn("reference, not a target", text)
        con2 = db.connect(TMP / "f7b" / "ledger.sqlite")
        with owner_shell():
            for s in ("X: one", "X: two"):
                forecasts.resolve(con2, fc(con2, "f-b", s, 0.7), "1", "s")
            late = fc(con2, "f-b", "Y: open", 0.4)
            fc(con2, "f-b", "Y: open", 0.4, deadline="2099-01-01", created=time.time())   # a later deadline does not move the question
        lines = "\n".join(forecasts.score_lines(con2))
        self.assertIn("skill undefined: all outcomes equal", lines)
        self.assertIn(f"- forecast {late + 1} (f-b), deadline 2026-01-01: Y: open", lines)
        self.assertIn("| overall | 2 | 0 | 4 | 1 |", lines)
        con3 = db.connect(TMP / "f7c" / "ledger.sqlite")   # a question whose only row came after its deadline is not scored
        with owner_shell():
            forecasts.resolve(con3, fc(con3, "f-d", "Z: late", 0.99, created=time.time()), "1", "s")
        self.assertIn("| overall | 0 | 0 | 1 | 0 |", "\n".join(forecasts.score_lines(con3)))
        # the CLI: an agent run, a Claude session and the control plane are refused
        f = fc(self.con, "f-c", "C: holds", 0.5)
        with owner_shell():
            with mock.patch.dict(os.environ, {"FACTORY_RUN_ID": "r1"}):
                self.assertEqual(cli.main(["resolve", str(f), "1", "--source", "x"]), 4)
            with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
                self.assertEqual(cli.main(["resolve", str(f), "1", "--source", "x"]), 4)
            with mock.patch.dict(os.environ, {"FACTORY_CHANNEL": "web"}):
                self.assertEqual(cli.main(["resolve", str(f), "1", "--source", "x"]), 4)
            self.assertEqual(cli.main(["resolve", str(f), "1", "--source", "x"]), 0)
            self.assertEqual(cli.main(["resolve", str(f), "0", "--source", "x"]), 4)
            self.assertEqual(cli.main(["resolve", str(f), "0", "--source", "x", "--correct", "misread the paper"]), 0)
        self.assertEqual(self.con.execute("SELECT resolver FROM forecast_resolutions WHERE forecast=? ORDER BY rowid DESC", (f,)).fetchone()[0], "owner:cli")

    def test_deadline_must_be_a_real_date(self):
        lab = self.lab("labF7-lab")
        out = {"cards": [], "forecasts": [{"statement": "s", "probability": 0.5, "resolution_rule": "r", "resolver": "x", "deadline": d}
                                          for d in ("2026-13-45", "2026-1-5", "2099-02-28", "2020-01-01")]}
        p = pack.check_output(self.con, lab, {"id": 0, "type": "synthesize", "stage": "0-question", "input": "{}"}, out, str(NOWT))
        self.assertIn("forecast deadline '2026-13-45' must be a date YYYY-MM-DD", p)
        self.assertIn("forecast deadline '2026-1-5' must be a date YYYY-MM-DD", p)
        self.assertFalse([x for x in p if "2099-02-28" in x])
        self.assertIn("forecast deadline 2020-01-01 must lie in the future", p)   # a deadline already past invites hindsight

    def test_digest_from_fixture_ledger(self):
        st = TMP / "d8"
        con = db.connect(st / "ledger.sqlite")
        now = time.time()
        for pid, kind, stage in (("labD8-lab", "lab", "0-question"), ("d8-p", "project", "3-design")):
            con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES(?,?,?,?,?,?,?,?,?)",
                        (pid, "research", "labD8", pid, stage, "exploratory", "/nonexistent", kind, now))
        runs = {}
        for i, (tt, cost, turns) in enumerate([("critic", 9.0, 3), ("critic", 8.0, 4), ("scout", 7.0, 5), ("verify", 6.0, 6),
                                               ("verify", 5.0, 7), ("critic", 0.5, 2), ("lab_head", 0.1, 15)]):
            t = con.execute("INSERT INTO tasks(project, type, stage, status, created) VALUES(?,?,?,?,?)", ("d8-p", tt, "3-design", "done", now)).lastrowid
            runs[i] = f"d8-run{i}"
            con.execute("INSERT INTO runs(id, task, role, started, ended, outcome, cost_usd, turns) VALUES(?,?,?,?,?,?,?,?)",
                        (runs[i], t, tt, now - 3600, now - 3000, "passed", cost, turns))

        def point(created, stage, action, status=None):
            b = {"type": "decision", "blocking": False, "action": action, "short": f"short {action}", "question": f"question {action} {created:.0f}"}
            if status:
                b["status"] = status
            return con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                               ("d8-p", "interaction_point", stage, json.dumps(b), "runner", created)).lastrowid
        old = point(now - 8 * DAY, "3-design", "old_one")
        stale = point(now - DAY, "3-design", "lab_head_wait")
        point(now - 60, "3-design", "lab_head_wait")
        answered = point(now - 120, "3-design", "answered_one", status="applied")
        con.execute("INSERT INTO decisions(project, verbatim, writer, record, source, created) VALUES(?,?,?,?,?,?)",
                    ("d8-p", "answered", "claude-session", answered, "test", now - 100))
        sl = con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         ("labD8-lab", "shortlist", "0-question", json.dumps({"shortlist": [], "exploratory_approved": ["D01"]}), "runner", now - 50)).lastrowid
        text = digest.write(con, pack, state=st).read_text()
        out = section(text, "Outliers in the window")
        for i in range(5):
            self.assertIn(f"- run {runs[i]} (d8-p, ", out.split("Most turns:")[0])
        self.assertNotIn(runs[5], out.split("Most turns:")[0])
        self.assertIn(f"- run {runs[6]} (d8-p, lab_head, lab_head): reached max_turns 15", out.split("At their cap:")[1])
        turns = out.split("Most turns:")[1].split("At their cap:")[0]
        for i in (6, 4, 3, 2, 1):
            self.assertIn(f"- run {runs[i]} (", turns)
        self.assertFalse(runs[0] in turns or runs[5] in turns)
        sample = section(text, "Audit sample")
        self.assertRegex(sample, r"^Seed \d+ \(from os.urandom\)")
        self.assertIn(f"interaction point {answered} (d8-p), answered by claude-session", sample)
        self.assertIn(f"shortlist record {sl} (labD8-lab): the lab head approved D01", sample)
        old_stale = section(text, "Old and stale points")
        self.assertIn(f"- point {old} (d8-p), 8 days open", old_stale.split("Stale:")[0])
        self.assertIn(f"- point {stale} (d8-p): a newer open point has the same action lab_head_wait", old_stale.split("Stale:")[1])
        self.assertNotIn(f"(point {answered})", section(text, "Needs the owner"))
        self.assertIn(f"(point {stale})", section(text, "Needs the owner"))
        self.assertNotIn("status", json.loads(con.execute("SELECT body FROM records WHERE id=?", (stale,)).fetchone()[0]))   # never closed
        ev = con.execute("SELECT body FROM events WHERE kind='digest'").fetchall()
        self.assertEqual(len(ev), 1)
        self.assertAlmostEqual(json.loads(ev[0][0])["start"], now - 7 * DAY, delta=60)   # the first window is 7 days
        digest.write(con, pack, now=json.loads(ev[0][0])["end"] + 5, state=st)   # a second digest the same day keeps its own file
        self.assertEqual(len(list((st / "digests").glob(time.strftime("%Y-%m-%d-*.md")))), 2)

    def test_newest_oversee_run_only(self):
        con = db.connect(TMP / "o11" / "ledger.sqlite")
        now = time.time()
        for run, failing in ((now - 300, "audit"), (now - 100, None)):
            for i, step in enumerate(("backup", "audit", "reverify", "digest")):
                con.execute("INSERT INTO events(kind, body, created) VALUES('oversee_step',?,?)",
                            (json.dumps({"step": step, "outcome": "failed" if step == failing else "ok", "reason": "", "run": run}), run + i))
        first = section(digest.write(con, pack, state=TMP / "o11").read_text(), "Oversight steps")
        self.assertIn("- audit: ok", first)
        self.assertNotIn("failed", first)
        self.assertIn("pill ok", dashboard.oversee_line(con))
        con.execute("INSERT INTO events(kind, body, created) VALUES('oversee_step',?,?)",
                    (json.dumps({"step": "backup", "outcome": "failed", "reason": "x", "run": now}), now))
        self.assertIn("pill bad", dashboard.oversee_line(con))
        self.assertIn("1 step failed", dashboard.oversee_line(con))

    def test_lab_head_owner_question(self):
        lid = "labQ7-lab"
        self.lab(lid)
        self.record(lid, "card", {"id": "T01", "question": "q", "mode": "confirmatory"})
        for q in ("Which dataset should the lab use first?", "none"):
            os.environ["FAKE_OWNER_QUESTION"] = q
            self.addCleanup(os.environ.pop, "FAKE_OWNER_QUESTION", None)
            os.environ["FAKE_SCENARIO"] = "head_unready"
            self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (lid, "lab_head", "0-question", "{}", time.time()))
            done = runner.work(self.con, pack, 1, lid)
            r = self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone()
            self.assertEqual(r["outcome"], "passed" if q != "none" else "failed", r["reason"])
        self.assertIn("needs owner_question", r["reason"])   # a wait without a decision card is refused
        pts = self.points(lid, "lab_head_wait")
        self.assertEqual([json.loads(p["body"])["question"] for p in pts], ["T01 is the core question. Which dataset should the lab use first?"])


if __name__ == "__main__":
    unittest.main()
