"""Run-path hardening (docs/HARDENING.md): the heartbeat on a busy ledger, the disk
floor before sandbox and fetch tasks, backups while tasks run (and with the data store left out on a low disk), and
fetch_docs without dropped cards. The reproduce folder, the unit name markers, the total checkpoint cap and the restore
with reproduce need the sandbox and are tests 9 to 12 in tests/test_checkpoints.py.
Run: python3 -m unittest tests.test_hardening  (from the repo root, TMPDIR on disk)
"""
import json, os, shutil, sqlite3, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-hard-"))
(TMP / "TEST_STATE").touch()   # its folders are states of tests, also those that a test fills before it opens the ledger
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import backup, data, db, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402


class Hardening(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    @classmethod
    def tearDownClass(cls):   # this module's folder goes (read-only result and store copies need write access first)
        import shutil
        cls.con.close()
        for root, dirs, files in os.walk(TMP):
            os.chmod(root, 0o755)
        shutil.rmtree(TMP, ignore_errors=True)

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in ("FAKE_TASKS", "FAKE_ROLES"):   # set by other test modules: they would pick another scenario
            os.environ.pop(k, None)

    def project(self, pid, stage="0-question"):
        cli.cmd_project(self.con, pid, pid, "t", stage, "exploratory", "charter")

    def queue(self, pid, ttype, stage="0-question"):
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, stage, "{}", time.time()))
        return self.con.execute("SELECT last_insert_rowid()").fetchone()[0]

    def hold_lock(self, tid, seconds, held):
        """A second connection takes the write lock once the task's agent runs, and keeps it for `seconds`."""
        other = sqlite3.connect(db.DB_PATH, timeout=60, isolation_level=None)
        t0 = time.time()
        while time.time() - t0 < 60:
            if other.execute("SELECT child_pid FROM tasks WHERE id=?", (tid,)).fetchone()[0]:
                break
            time.sleep(0.05)
        other.execute("BEGIN IMMEDIATE")
        held.append(time.time())
        time.sleep(seconds)
        other.execute("COMMIT")
        held.append(time.time())
        other.close()

    # ---------- heartbeat ----------
    def test_heartbeat_survives_a_lock_held_90_s(self):
        pid = "h-beat"
        self.project(pid)
        tid = self.queue(pid, "critic")
        os.environ.update(FAKE_SCENARIO="slow", FAKE_SLEEP="95")
        held = []
        th = threading.Thread(target=self.hold_lock, args=(tid, 90, held))
        th.start()
        self.con.execute("PRAGMA busy_timeout=2000")   # each attempt fails after 2 s, so the retry path really runs
        try:
            rid = runner.work(self.con, pack, 1, pid)[0]
        finally:
            self.con.execute("PRAGMA busy_timeout=30000")
            os.environ.pop("FAKE_SLEEP", None)
            th.join()
        r = self.con.execute("SELECT * FROM runs WHERE id=?", (rid,)).fetchone()
        self.assertGreaterEqual(held[1] - held[0], 90)
        self.assertEqual((r["outcome"], r["merged"]), ("passed", 1), r["reason"])   # the fake run completes
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0], "done")
        beats = [json.loads(e["body"]) for e in self.con.execute("SELECT body FROM events WHERE kind='heartbeat_busy' AND project=?", (pid,))]
        self.assertTrue(beats and beats[0]["retries"] >= 1, beats)

    def test_heartbeat_gives_up_before_the_lease_runs_out_and_a_waiting_worker_reaps(self):
        pid = "h-busy"
        self.project(pid)
        tid = self.queue(pid, "critic")
        os.environ.update(FAKE_SCENARIO="slow", FAKE_SLEEP="60")
        held = []
        def lock_then_fast():
            self.hold_lock(tid, 25, held)
            os.environ["FAKE_SLEEP"] = "1"   # the second run, after the reap, ends quickly
        th = threading.Thread(target=lock_then_fast)
        th.start()
        self.con.execute("PRAGMA busy_timeout=1000")
        try:
            with mock.patch.object(runner, "LEASE_SECONDS", 40), mock.patch.object(runner, "HEARTBEAT_SECONDS", 1):
                done = runner.work(self.con, pack, 2, pid, wait=True)   # a pilot worker: no manual reap, no lease edit
        finally:
            self.con.execute("PRAGMA busy_timeout=30000")
            os.environ.pop("FAKE_SLEEP", None)
            th.join()
        self.assertEqual(len(done), 2, done)
        first, second = (self.con.execute("SELECT * FROM runs WHERE id=?", (r,)).fetchone() for r in done)
        self.assertEqual(first["reason"], "reaped: worker gone or lease expired")   # closed by the reaper, not by the give-up
        self.assertLess(first["started"] + 40 - runner.BUSY_MARGIN_S, held[1] + 1)   # the give-up came while the lock was held
        ev = [json.loads(e["body"]) for e in self.con.execute("SELECT body FROM events WHERE kind IN ('lease_lost','reaped') AND project=?", (pid,))]
        texts = [x.get("why") or " ".join(x.get("lease_lost") or []) for x in ev]
        self.assertTrue(any("ledger busy" in x and "database is locked" in x for x in texts), ev)   # the error text is kept
        self.assertEqual((second["outcome"], second["merged"]), ("passed", 1), second["reason"])
        t = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        self.assertEqual((t["status"], t["infra_retries"]), ("done", 1))

    # ---------- disk floor ----------
    def test_disk_floor_holds_sandbox_and_fetch_tasks_with_one_owner_point(self):
        """@relation(SF-CORE-010, scope=function)"""
        self.project("h-disk", "5-analysis")
        self.project("h-disk2")
        sand = self.queue("h-disk", "run_script", "5-analysis")
        crit = self.queue("h-disk2", "critic")
        self.assertEqual(runner.DISK_FLOOR, 25 << 30)
        points = lambda: [r for r in self.con.execute("SELECT body FROM records WHERE kind='interaction_point' AND project='h-disk'")
                          if json.loads(r["body"]).get("action") == "disk_floor"]
        with mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": str(1 << 62)}):   # more than any disk has
            self.assertIsNone(runner.lease_next(self.con, "h-disk"))
            self.assertIsNone(runner.lease_next(self.con, "h-disk"))
            t = runner.lease_next(self.con, "h-disk2")             # other task types go on
            self.assertEqual(t["id"], crit)
        self.assertEqual(len(points()), 1)                        # one point, not one per attempt
        b = json.loads(points()[0]["body"])
        self.assertIn("below the floor", b["question"])
        self.assertEqual(self.con.execute("SELECT status FROM tasks WHERE id=?", (sand,)).fetchone()[0], "queued")
        with mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": "1"}):   # enough space again: leased
            t = runner.lease_next(self.con, "h-disk")
        self.assertEqual(t["id"], sand)
        self.con.execute("UPDATE tasks SET status='cancelled', lease_token=NULL WHERE id IN (?,?)", (sand, crit))
        for typ in ("run_rederive", "simulate", "fetch", "fetch_docs"):
            self.assertIn(typ, runner.FLOOR_TYPES)

    def test_each_team_names_its_own_heavy_tasks(self):
        """@relation(SF-CORE-010, scope=function)"""
        from factory.packs.software import pack as software
        self.assertLessEqual(set(software.HEAVY_TASKS), set(software.TASK_TYPES))
        for pid, team, typ, held in (("h-sw1", "software", "green_check", True), ("h-sw2", "software", "requirements", False), ("h-sw3", "software", "fetch", False),
                                     ("h-xp1", "experiment", "trial", True), ("h-xp2", "experiment", "design_review", False)):
            self.project(pid)
            tid = self.queue(pid, typ)
            self.con.execute("UPDATE projects SET pack=? WHERE id=?", (team, pid))
            with self.subTest(pid), mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": str(1 << 62)}):
                t = runner.lease_next(self.con, pid, software if team == "software" else pack)
                self.assertEqual(t and t["id"], None if held else tid)
            self.con.execute("UPDATE tasks SET status='cancelled', lease_token=NULL WHERE id=?", (tid,))

    def test_disk_floor_override_only_lowers_the_floor_for_a_test_state(self):
        with mock.patch.object(db, "DEFAULT_STATE", db.STATE):   # as if this were the live state
            for v, want in (("0", runner.DISK_FLOOR), ("1", runner.DISK_FLOOR), (str(1 << 40), 1 << 40)):
                with mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": v}):
                    self.assertEqual(runner.disk_floor(), want, v)
        with mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": "0"}):
            self.assertEqual(runner.disk_floor(), 0)                 # a test state may lower it
        with mock.patch.dict(os.environ, {"FACTORY_DISK_FLOOR": "30G"}):
            with self.assertRaises(SystemExit) as e:
                runner.work(self.con, pack, 1, "h-none")            # a bad value stops the worker before any lease
            self.assertIn("not a whole number", str(e.exception))
        runner.work(self.con, pack, 1, "h-none")
        ev = json.loads(self.con.execute("SELECT body FROM events WHERE kind='work_started' ORDER BY id DESC LIMIT 1").fetchone()[0])
        self.assertEqual(ev["disk_floor"], runner.disk_floor())     # the floor in force is in the ledger

    # ---------- backup ----------
    def own_state(self, name):
        """A state of this test only, with one folder of each kind the backup keeps: the module state may be another's."""
        st = TMP / name
        for d in ("runs/r1", "projects/p1", "results/r1", "signatures/p1", "data/store/k1"):
            (st / d).mkdir(parents=True, exist_ok=True)
        (st / "runs/r1/result.json").write_text("{}")
        (st / "results/r1/script.py").write_text("print(1)")
        (st / "signatures/p1/1.json.sig").write_text("sig")
        (st / "data/store/k1/t.tab").write_text("table")
        (st / "data/notes.txt").write_text("notes")
        return st, db.connect(st / "ledger.sqlite")

    def test_backup_runs_while_another_connection_writes(self):
        st, con = self.own_state("bk-busy")
        for i in range(2000):
            db.event(con, "filler", None, i=i, pad="x" * 200)
        other = sqlite3.connect(st / "ledger.sqlite", timeout=60, isolation_level=None, check_same_thread=False)
        other.execute("BEGIN IMMEDIATE")                          # a task holds the write lock for 3 s, as a merge does
        other.execute("INSERT INTO events(kind, created) VALUES('uncommitted', 0)")
        threading.Timer(3, lambda: other.execute("ROLLBACK")).start()
        stop, writes = threading.Event(), []
        def writer():   # commits while the backup runs
            w = sqlite3.connect(st / "ledger.sqlite", timeout=60, isolation_level=None)
            while not stop.is_set():
                try:
                    w.execute("INSERT INTO events(kind, created) VALUES('w', 0)")
                    writes.append(1)
                except sqlite3.OperationalError:
                    pass
                time.sleep(0.01)
            w.close()
        during = []
        real_copy = backup.shutil.copytree
        def copy_and_write(*a, **k):   # a task writes the ledger while the files are copied: no lock is held
            w = sqlite3.connect(st / "ledger.sqlite", timeout=10, isolation_level=None)   # waits for the 3 s task lock only
            w.execute("INSERT INTO events(kind, created) VALUES('during', 0)")
            w.close()
            during.append(1)
            return real_copy(*a, **k)
        with mock.patch.object(db, "STATE", st):
            t0 = time.time()
            with mock.patch.object(backup.shutil, "copytree", copy_and_write):
                out = backup.backup(con, TMP / "bk-busy-out")
            took = time.time() - t0
            th = threading.Thread(target=writer)
            th.start()
            while not writes:
                time.sleep(0.01)
            out2 = backup.backup(con, TMP / "bk-busy-out2")   # one step: the writer's commits never restart it
            n = len(writes)
            stop.set()
            th.join()
        other.close()
        self.assertTrue(during)
        self.assertTrue(n >= 1 and writes)
        self.assertEqual(backup.PAGES, -1)
        self.assertLess(took, 20)                                 # the ledger copy did not wait for the lock
        for o in (out, out2):
            c = sqlite3.connect(o / "ledger.sqlite")
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE kind='filler'").fetchone()[0], 2000)
            c.close()
            self.assertEqual((o / "signatures/p1/1.json.sig").read_text(), "sig")
        c = sqlite3.connect(out / "ledger.sqlite")
        self.assertEqual(c.execute("SELECT COUNT(*) FROM events WHERE kind='uncommitted'").fetchone()[0], 0)   # committed state only
        c.close()
        con.close()

    def test_backup_skips_vanished_and_transient_files(self):
        st, con = self.own_state("bk-vanish")
        (st / "projects/p1/gone.txt").write_text("deleted by a task after the listing")
        (st / "projects/p1/.git").mkdir(exist_ok=True)
        (st / "projects/p1/.git/index.lock").write_text("git lock")
        (st / "projects/p1/.git/worktrees/run1").mkdir(parents=True, exist_ok=True)
        (st / "projects/p1/.git/worktrees/run1/HEAD").write_text("ref")
        (st / "projects/p1/uv.lock").write_text("a lock file that is data")
        (st / "projects/p1/tmp_obj_ab12").write_text("git temp object")
        (st / "projects/p1/run-tmp").mkdir(exist_ok=True)
        (st / "projects/p1/run-tmp/x.txt").write_text("a folder a finished run removes during the copy")
        real = backup.shutil.copy2
        def racing(src, dst, *a, **k):
            if str(src).endswith("gone.txt"):
                os.unlink(src)
                shutil.rmtree(st / "projects/p1/run-tmp", ignore_errors=True)   # a whole folder goes away mid-copy
            return real(src, dst, *a, **k)
        with mock.patch.object(db, "STATE", st), mock.patch.object(backup.shutil, "copy2", racing):
            out = backup.backup(con, TMP / "bk-vanish-out")
        self.assertTrue((out / "projects/p1").is_dir())
        self.assertFalse((out / "projects/p1/gone.txt").exists())
        self.assertFalse((out / "projects/p1/.git/index.lock").exists())
        self.assertFalse((out / "projects/p1/.git/worktrees").exists())
        self.assertTrue((out / "projects/p1/uv.lock").exists())   # a .lock file outside .git is data
        self.assertFalse((out / "projects/p1/tmp_obj_ab12").exists())
        self.assertTrue((out / "results/r1/script.py").exists())
        con.close()

    def test_low_disk_backup_leaves_out_the_data_store_and_keeps_a_full_one(self):
        from factory.core import oversight
        st, con = self.own_state("bk-low")
        with mock.patch.object(db, "STATE", st):
            self.assertEqual(oversight.backup_step(con)[0], "ok")    # a full backup to measure against
            for _ in range(2):                                       # two low-disk backups in a row: both leave the store out
                time.sleep(1.1)                                      # backup names have whole seconds
                with mock.patch.object(oversight.shutil, "disk_usage", return_value=mock.Mock(free=1)):
                    outcome, why = oversight.backup_step(con)
                self.assertEqual(outcome, "ok")
                self.assertIn("data store skipped (low disk)", why)  # measured against the full one, not the small one
            got = backup.backups(st / "backups")
        self.assertEqual([backup.is_full(p) for p in got], [True, False, False])
        self.assertFalse((got[-1] / "data/store").exists())
        self.assertEqual((got[-1] / "data/notes.txt").read_text(), "notes")
        self.assertEqual(json.loads((got[-1] / "backup.json").read_text())["skipped"], ["data/store"])
        # prune keeps the newest full backup also after 8 store-less ones
        out = TMP / "prune-full"
        for i in range(9):
            d = out / f"factory-2026020{i}-000000"
            d.mkdir(parents=True)
            (d / "backup.json").write_text(json.dumps({"skipped": [] if i == 0 else ["data/store"]}))
        backup.prune(out, 7)
        names = [p.name for p in backup.backups(out)]
        self.assertIn("factory-20260200-000000", names)
        self.assertEqual(len(names), 8)
        con.close()

    def test_restore_keeps_what_the_backup_lacks_and_clears_old_pids(self):
        st, con = self.own_state("rs-src")
        con.execute("INSERT INTO projects(id, pack, title, stage, repo, created) VALUES('rs','research','rs','0-question','/x',0)")
        con.execute("INSERT INTO tasks(project, type, stage, status, lease_pid, lease_pgid, child_pid, child_pgid, created) "
                    "VALUES('rs','critic','0-question','running',1,1,1,1,0)")
        with mock.patch.object(db, "STATE", st):
            full = backup.backup(con, TMP / "rs-bk")
            time.sleep(1.1)
            low = backup.backup(con, TMP / "rs-bk", skip_store=True)
        con.close()
        old = TMP / "rs-old"   # an old backup: no results, no signatures, no backup.json
        import shutil
        shutil.copytree(full, old)
        for d in ("results", "signatures"):
            shutil.rmtree(old / d)
        (old / "backup.json").unlink()
        target, tc = self.own_state("rs-target")
        (target / "results/r1/script.py").write_text("live result")
        tc.close()
        backup.restore(old, target)
        self.assertEqual((target / "results/r1/script.py").read_text(), "live result")   # not in the backup: kept
        self.assertEqual((target / "signatures/p1/1.json.sig").read_text(), "sig")
        c = db.connect(target / "ledger.sqlite")
        row = c.execute("SELECT * FROM tasks WHERE project='rs'").fetchone()
        self.assertEqual([row[k] for k in ("lease_pid", "lease_pgid", "child_pid", "child_pgid")], [None] * 4)   # the reaper signals none
        c.close()
        bare = TMP / "rs-bare"   # a low-disk backup into a state without a data store: refused, nothing changed
        bare.mkdir()
        with self.assertRaises(SystemExit) as e:
            backup.restore(low, bare)
        self.assertIn("no data store", str(e.exception))
        self.assertFalse((bare / "ledger.sqlite").exists())
        live = TMP / "rs-live"   # with a live store: the store stays, the rest is replaced
        (live / "data/store/live").mkdir(parents=True)
        (live / "data/store/live/x").write_text("live store")
        (live / "data/stale.txt").write_text("stale")
        backup.restore(low, live)
        self.assertEqual((live / "data/store/live/x").read_text(), "live store")
        self.assertFalse((live / "data/stale.txt").exists())
        self.assertEqual((live / "data/notes.txt").read_text(), "notes")

    def test_agents_may_not_read_reproduce_folders(self):
        self.assertIn(str((db.STATE / "results" / "repro").resolve()), runner.deny_paths())

    # ---------- fetch_docs ----------
    def test_fetch_docs_skips_dropped_cards(self):
        lab = "labH"
        cli.cmd_project(self.con, "labH-lab", "lab H", lab, "0-question", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='lab' WHERE id='labH-lab'")
        for card, doi in (("H01", "doi:10.7910/DVN/AAAAAA"), ("H02", "doi:10.7910/DVN/BBBBBB")):
            self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                             ("labH-lab", "card", "0-question", json.dumps({"id": card, "question": "q", "data": f"Data: {doi}"}), "runner", time.time()))
        cli.cmd_project(self.con, "labh-h01", "H01: q", lab, "0-question", "exploratory")
        self.con.execute("UPDATE projects SET kind='project', card='H01', status='dropped' WHERE id='labh-h01'")
        proj = self.con.execute("SELECT * FROM projects WHERE id='labH-lab'").fetchone()
        task = {"type": "fetch_docs", "stage": "0-question", "project": "labH-lab", "id": 0}
        prompt, ids = pack.build_prompt(self.con, proj, task, {})
        specs = json.loads(prompt)["datasets"]
        self.assertEqual([s["id"] for s in specs], ["H02-dvn-bbbbbb"])   # the dropped card's dataset is not fetched
        self.assertEqual(len(ids), 1)
        # a holdout lock on the dropped card's record does not refuse the fetch of the others, one on a live card does
        self.con.execute("INSERT INTO holdout_locks(seed_key, project, created) VALUES(?,?,?)",
                         (data.seed_key("dataverse", "doi:10.7910/DVN/AAAAAA"), "other", time.time()))
        self.assertEqual(pack.task_refusal(self.con, proj, task), "")
        self.con.execute("INSERT INTO holdout_locks(seed_key, project, created) VALUES(?,?,?)",
                         (data.seed_key("dataverse", "doi:10.7910/DVN/BBBBBB"), "other", time.time()))
        self.assertIn("refused", pack.task_refusal(self.con, proj, task))


if __name__ == "__main__":
    unittest.main(verbosity=2)
