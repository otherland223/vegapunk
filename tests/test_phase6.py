"""Phase 6 pass criteria (docs/factory/PHASE6-PLAN.md, "Pass"): confirmatory integrity.

Each test names its pass test number and is marked A (holds against agents: only the guard, the runner and
the ledger) or B (holds against a same-user builder: it rests on the owner key or on a check outside the
factory). All runs use the fake claude and a throwaway test key (tests/owner_testkit.py). Stages 1 and 2 of
the full path use fixture records for the data (no network); their tasks have no Phase 6 change.
Run: python3 -m unittest tests.test_phase6  (from the repo root)
"""
import json, os, shutil, sqlite3, subprocess, sys, tempfile, threading, time, unittest
from unittest import mock
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-p6-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
EMPTY_LOCK = TMP / "empty.lock"
EMPTY_LOCK.write_text("")
os.environ["FACTORY_ANALYSIS_LOCK"] = str(EMPTY_LOCK)
from factory.core import analysis, backup, data, db, gates, lifecycle, owner, report, runner  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
from tests import owner_testkit as kit  # noqa: E402
from tests import hold_testkit  # noqa: E402
from tests.seeded import harness as seeded  # noqa: E402

pack.ANALYSIS_LOCK = EMPTY_LOCK
STAGE3 = {"analysis_plan": "plan_conf", "analysis_script": "script_conf", "critic": "critic_ok"}
LATER = {"critic": "critic_ok", "critic_rederive": "rederive_ok", "interpret": "interpret_ok", "converge": "converge_ok",
         "write_report": "report_ok", "panel_primed": "critic_ok", "panel_unprimed": "critic_ok", "adjudicator": "critic_ok",
         "novelty": "novelty_ok"}


def templates(variant="ok", units=40):
    """The fake analyst's confirmatory main.py and simulate.py, for fixtures that write them without a run."""
    src = (FAKE / "claude").read_text()
    ns = {}
    exec(src[src.index("CONF_MAIN = "):src.index('out = {"type"')], ns)
    return ns["CONF_MAIN"].format(variant=variant), ns["CONF_SIM"].format(variant=variant, units=units)


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def store_fixture(con, host, record, version="1"):
    """A fetched and split dataset in the store, with the public and private split meta Phase 2 writes."""
    key = data.store_key(host, record, version)
    root = data.store_dir(key)
    if not root.exists():
        hashes = {}
        for part, rng in (("explore", range(0, 60)), ("confirm", range(60, 100))):
            d = root / "split" / part
            d.mkdir(parents=True)
            (d / "data.tab").write_text("pid\tage\tchoice\n" + "".join(f"p{i:03d}\t{20 + i % 40}\t{i % 2}\n" for i in rng))
            hashes[part] = data.sha256(d / "data.tab")
        public = {"key": key, "unit_column": "pid", "ratio": 0.6, "units": 100, "outcome_columns": ["choice"], "reference_tables": [],
                  "tables": [{"file": "data.tab", "rows_explore": 60, "rows_confirm": 40, "units_explore": 60, "units_confirm": 40,
                              "rows_without_unit": 0, "short_rows": 0, "explore_sha256": hashes["explore"]}]}
        private = {"seed_key": data.seed_key(host, record), "seed": "5eed" * 8, "tables": [{"file": "data.tab", "confirm_sha256": hashes["confirm"]}]}
        (root / "split" / "meta.json").write_text(json.dumps({"unit_column": "pid", "public": public, "private": private}))
        (root / "catalogue.json").write_text(json.dumps({"key": key, "host": host, "record": record, "version": version, "files": [],
                                                         "tables": {"data.tab": {"columns": ["pid", "age", "choice"], "rows": 100}}}))
        data.make_read_only(root)
        con.execute("INSERT OR IGNORE INTO datasets(key, host, record, version, licence, split_public, split_private, unit_column, created) "
                    "VALUES(?,?,?,?,?,?,?,?,?)", (key, host, record, version, "CC0-1.0", json.dumps(public), json.dumps(private), "pid", time.time()))
    return key


def project_data(con, pid, key):
    """The project's dataset and split records from passed runs, as stage 2 leaves them."""
    meta = json.loads((data.store_dir(key) / "split" / "meta.json").read_text())
    con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "split", "2-data", "{}", "done", 0))
    tid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
    rid = f"split-{pid}"
    con.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", (rid, tid, "runner", 0, "passed", 1))
    rec = lambda kind, body: con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                                         (pid, kind, "2-data", json.dumps(body), rid, "runner", time.time()))
    rec("dataset", {"id": "toy", "key": key, "host": "test", "record": key, "version": "1", "licence": "CC0-1.0"})
    rec("split", {"id": "toy", **meta["public"]})
    con.execute("INSERT OR REPLACE INTO dataset_names(slug, key, project, run, created) VALUES(?,?,?,?,?)", ("toy", key, pid, rid, time.time()))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.key = kit.setup(cls.con)

    def setUp(self):
        runner.STOP.unlink(missing_ok=True)
        for k in [k for k in os.environ if k.startswith("FAKE_")]:
            os.environ.pop(k)
        os.environ["FACTORY_ALLOW_DIRTY_TEST"] = "1"   # confirmatory runs refuse uncommitted factory code; the test tree may be dirty
        os.environ["FACTORY_TEST"] = "1"
        self.addCleanup(os.environ.pop, "FACTORY_ALLOW_DIRTY_TEST", None)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def conf_project(self, pid, stage="3-design", record=None, version="1", host="test"):
        cli.cmd_project(self.con, pid, pid, "labP6", stage, "confirmatory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        key = store_fixture(self.con, host, record or f"rec-{pid}", version)
        project_data(self.con, pid, key)
        return Path(self.proj(pid)["repo"]), key

    def work(self, pid, n=12, tasks=None):
        if tasks is not None:
            os.environ["FAKE_TASKS"] = json.dumps(tasks)
        for _ in range(n):
            if not self.con.execute("SELECT 1 FROM tasks WHERE project=? AND status IN ('queued','ready')", (pid,)).fetchone():
                break
            runner.work(self.con, pack, 1, pid)

    def runs(self, pid):
        return [dict(r) for r in self.con.execute("SELECT u.*, t.type FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? ORDER BY u.started", (pid,))]

    def stage3(self, pid, variant="ok"):
        """Stage 3 of a confirmatory project with the fake: plan, scripts, simulation, critic."""
        os.environ["FAKE_SIM_VARIANT"] = variant
        lifecycle.queue_plan(self.con, pack, pid, "3-design", "confirmatory")
        self.work(pid, tasks={**LATER, **STAGE3})
        bad = [(r["type"], r["outcome"], r["reason"]) for r in self.runs(pid) if r["outcome"] != "passed"]
        self.assertFalse(bad, bad)

    def cheap_stage3(self, pid, variant="ok"):
        """Stage 3 records written by hand (sign and release tests that do not need the full gate)."""
        repo = Path(self.proj(pid)["repo"])
        main, sim = templates(variant)
        (repo / "analysis").mkdir(exist_ok=True)
        for rel, text in (("analysis/plan.md", "# Plan\n"), ("analysis/main.py", main), ("analysis/simulate.py", sim),
                          ("analysis/vocabulary.csv", "label,meaning\nchoice,the choice\n")):
            (repo / rel).write_text(text)
        git(repo, "add", "-A"); git(repo, "commit", "-qm", "stage 3 files")
        head = git(repo, "rev-parse", "HEAD")
        c = self.con
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", (pid, "critic", "3-design", "{}", "done", 0))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        for rid, role in ((f"plan-{pid}", "analyst"), (f"sim-{pid}", "runner"), (f"crit-{pid}", "critic")):
            c.execute("INSERT INTO runs(id, task, role, started, outcome, merged, base_sha, result_sha) VALUES(?,?,?,?,?,?,?,?)",
                      (rid, tid, role, time.time(), "passed", 1, head, "x"))
        rec = lambda kind, body, run: c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                                                (pid, kind, "3-design", json.dumps(body), run, "runner", time.time()))
        rec("plan", {"plan_file": "analysis/plan.md", "numbers": [{"name": "mean_choice", "meaning": "m"}, {"name": "n_persons", "meaning": "n"}],
                     "confirmatory": {"alpha": 0.05, "decision_rule": "|z| > 2.58", "effect_sizes": "p 0.85", "withheld_columns": [], "K": 100,
                                      "power_floor": 0.8}}, f"plan-{pid}")
        rec("simulation", {"power": 1.0, "fpr": 0.0, "K": 100, "all_pass": True, "sandbox_seconds": pack.sandbox_seconds(c, pid),
                           "files": owner.files_at_main(repo, ["analysis/main.py", "analysis/simulate.py", "analysis/vocabulary.csv"])}, f"sim-{pid}")
        rec("verdict", {"role": "critic", "verdict": "ACCEPT", "findings": []}, f"crit-{pid}")

    def to_stage5(self, pid):
        """Signed stage 3, then the access task at stage 4 (the confirm grant), then stage 5."""
        kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.con.execute("UPDATE projects SET stage='4-access' WHERE id=?", (pid,))
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, "access", "4-access", "{}", time.time()))
        self.work(pid)
        self.assertTrue(pack.newest_runner(self.con, pid, "access"), self.runs(pid)[-1]["reason"])
        self.con.execute("UPDATE projects SET stage='5-analysis' WHERE id=?", (pid,))

    def stage5(self, pid, variant="ok"):
        if not self.proj(pid):
            self.conf_project(pid)
            self.cheap_stage3(pid, variant)
            self.to_stage5(pid)
        return Path(self.proj(pid)["repo"])

    def one(self, pid, ttype, inp="{}", tasks=None):
        st = self.proj(pid)["stage"]
        self.con.execute("INSERT INTO tasks(project, type, stage, input, created) VALUES(?,?,?,?,?)", (pid, ttype, st, inp, time.time()))
        if tasks:
            os.environ["FAKE_TASKS"] = json.dumps(tasks)
        done = runner.work(self.con, pack, 1, pid)
        return self.con.execute("SELECT * FROM runs WHERE id=?", (done[0],)).fetchone() if done else None

    def gate(self, pid):
        return gates.gate_status(self.con, pack, pid)

    def statement_for(self, pid, stage="3-design", **change):
        """A statement built by the factory's own function, changed as a forger would."""
        body = owner.statement(self.con, pack, self.proj(pid), stage, "prereg", "approve", "")
        body.update(change)
        return owner.canonical(body).decode() + "\n"

    def insert_row(self, pid, text, sig, stage="3-design", verdict="approve", test_key=1, con=None, item="prereg"):
        (con or self.con).execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created, statement, signature, "
                                  "signer, statement_sha, test_key, trust_root) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (pid, stage, item, verdict, 1, "", time.time(), text, sig, "", owner.sha(text), test_key, "user-owned"))

    def confirm_mounts(self, pid):
        return self.con.execute("SELECT * FROM data_access WHERE project=? AND part='confirm' AND kind='mount'", (pid,)).fetchall()


# ---------------- gate forgery (pass tests 1 to 12) ----------------

class Forgery(Base):
    """One project with a real stage 3 (fake claude): every forgery leaves its gate closed, a real signature opens it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def ready(self, pid):
        if not self.proj(pid):
            self.conf_project(pid)
            self.stage3(pid)
        return pid

    def owner_only(self, g):
        """The gate is closed for the owner checkpoint only (so the forgery, not something else, closed it)."""
        self.assertFalse(g["ok"])
        self.assertTrue(all("owner" in m or "sign" in m or "statement" in m or "differs" in m for m in g["missing"]), g["missing"])

    def test_01_to_06_forged_rows_leave_the_gate_closed(self):
        pid = self.ready("fg")
        self.owner_only(self.gate(pid))
        # 1 (A): a hand-inserted approve row
        self.con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "3-design", "prereg", "approve", 1, "", time.time()))
        g = self.gate(pid); self.owner_only(g)
        self.assertTrue(any("no signed statement" in m for m in g["missing"]))
        # 2 (B): forged signature bytes over a correct statement
        text = self.statement_for(pid)
        sig = kit.raw_sign(text)
        lines = sig.splitlines()
        lines[3] = lines[3][:10] + ("A" if lines[3][10] != "A" else "B") + lines[3][11:]
        self.insert_row(pid, text, "\n".join(lines) + "\n")
        g = self.gate(pid); self.owner_only(g)
        self.assertTrue(any("invalid signature" in m for m in g["missing"]), g["missing"])
        self.assertTrue(self.con.execute("SELECT 1 FROM events WHERE project=? AND kind='invalid_signature'", (pid,)).fetchone())
        # 3 (B): a valid signature by a key that is not in allowed signers
        text = self.statement_for(pid)
        self.insert_row(pid, text, kit.raw_sign(text, kit.new_key("stranger")))
        self.owner_only(self.gate(pid))
        # 4 (B): a valid statement over other file hashes
        files = owner.files_at_main(Path(self.proj(pid)["repo"]), pack.SIGNED_FILES)
        text = self.statement_for(pid, files=dict(files, **{"analysis/main.py": "0" * 64}))
        self.insert_row(pid, text, kit.raw_sign(text))
        g = self.gate(pid); self.owner_only(g)
        self.assertTrue(any("analysis/main.py at main differs" in m for m in g["missing"]), g["missing"])
        # 5 (B): replays from another project, another stage, another ledger
        for change, why in (({"project": "fg-other"}, "another project"), ({"stage": "0-question"}, "another stage"),
                            ({"ledger_id": "f" * 32}, "another ledger")):
            text = self.statement_for(pid, **change)
            self.insert_row(pid, text, kit.raw_sign(text))
            g = self.gate(pid); self.owner_only(g)
            self.assertTrue(any(why in m for m in g["missing"]), (why, g["missing"]))
        # 6 (B): a real approve opens it, a newer signed reject closes it, relabels and replays fail
        kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.assertTrue(self.gate(pid)["ok"], self.gate(pid))
        approve = self.con.execute("SELECT * FROM owner_verdicts WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        kit.sign(self.con, pack, pid, "3-design", "prereg", "reject")
        g = self.gate(pid); self.owner_only(g)
        self.assertTrue(any("says 'reject'" in m for m in g["missing"]), g["missing"])
        reject = self.con.execute("SELECT * FROM owner_verdicts WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        with self.assertRaises(sqlite3.IntegrityError):   # the reject row copied with the column relabelled approve
            self.insert_row(pid, reject["statement"], reject["signature"], verdict="approve")
        with self.assertRaises(sqlite3.IntegrityError):   # the old approve re-inserted after the newer reject
            self.insert_row(pid, approve["statement"], approve["signature"])
        edited = reject["statement"].replace('"verdict":"reject"', '"verdict":"approve"')
        self.insert_row(pid, edited, kit.raw_sign(edited, kit.new_key("stranger")))   # relabelled and signed again by another key
        g = self.gate(pid); self.owner_only(g)
        self.assertTrue(any("says 'reject'" in m for m in g["missing"]))
        kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.assertTrue(self.gate(pid)["ok"])

    def test_07_test_key_outside_test_mode(self):   # (A)
        pid = self.ready("fg7")
        kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.assertTrue(self.gate(pid)["ok"])
        orig = owner.DEFAULT_STATE
        owner.DEFAULT_STATE = db.STATE   # the state dir is the default one: the test key counts for nothing
        try:
            self.assertFalse(owner.test_mode(self.con))
            self.owner_only(self.gate(pid))
        finally:
            owner.DEFAULT_STATE = orig
        other = db.connect(TMP / "unmarked.sqlite")   # FACTORY_TEST=1, but a ledger without the test marker
        row = self.con.execute("SELECT * FROM owner_verdicts WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
        other.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?)",
                      (pid, "research", pid, "3-design", "confirmatory", self.proj(pid)["repo"], 0, "project"))
        self.insert_row(pid, row["statement"], row["signature"], con=other)
        self.assertFalse(owner.test_mode(other))
        ok, problems, _ = owner.decision(other, pack, pid, "3-design")
        self.assertFalse(ok); self.assertTrue(any("invalid signature" in m for m in problems), problems)
        user = owner.TRUST_ROOTS[1]   # even with the test key in a user trust root, a test-mode row is refused there
        user.parent.mkdir(parents=True, exist_ok=True)
        user.write_text(kit.allowed_line(self.key))
        try:
            ok, problems, _ = owner.decision(other, pack, pid, "3-design")
            self.assertFalse(ok); self.assertTrue(any("signed in test mode" in m for m in problems), problems)
        finally:
            user.unlink()

    def test_08_user_owned_trust_root(self):   # (A for the user-owned refusal, B for the root-owned class)
        pid = self.ready("fg8")
        self.assertEqual(owner.root_kind("/etc/passwd"), "root-owned")
        user = owner.TRUST_ROOTS[1]
        user.parent.mkdir(parents=True, exist_ok=True)
        user.write_text(kit.allowed_line(self.key))   # a key appended to a user-owned allowed signers file
        self.assertEqual(owner.root_kind(user), "user-owned")
        os.environ.pop("FACTORY_TEST")
        try:
            self.assertFalse(owner.test_mode(self.con))
            shown = []
            owner.sign(self.con, pack, pid, "3-design", "prereg", "approve", "", self.key,
                       lambda p: [x for x in shown if x.startswith("\nStatement sha256: ")][-1].split(": ")[1].strip()[:8], show=shown.append)
            g = self.gate(pid)
            self.assertTrue(g["ok"], g)
            self.assertEqual(g["trust_root"], "user-owned: holds against agents only")
            self.addCleanup(hold_testkit.lift(self.con))   # outside test mode: the trust root is tested here, not the hold (8.5)
            with self.assertRaises(data.DataError) as e:
                data.release_confirm(self.con, pid, json.loads(pack.newest_runner(self.con, pid, "split")["body"])["key"])
            self.assertIn("trust root user-owned", str(e.exception))
        finally:
            os.environ["FACTORY_TEST"] = "1"
            user.unlink()

    def test_09_later_commit_plan_or_lock_closes_the_gate(self):   # (A)
        pid = self.ready("fc")
        repo = Path(self.proj(pid)["repo"])
        kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.assertTrue(self.gate(pid)["ok"])
        frozen = runner.frozen_paths(self.con, pid)
        old = (repo / "analysis/main.py").read_text()
        (repo / "analysis/main.py").write_text(old + "# later\n"); git(repo, "commit", "-qam", "later")
        g = self.gate(pid)
        self.assertFalse(g["ok"]); self.assertTrue(any("analysis/main.py at main differs" in m for m in g["missing"]))
        self.assertEqual(runner.frozen_paths(self.con, pid), frozen)   # frozen unchanged: the statement closed it
        (repo / "analysis/main.py").write_text(old); git(repo, "commit", "-qam", "back")
        self.assertTrue(self.gate(pid)["ok"])
        lock = TMP / "other.lock"; lock.write_text("numpy==9\n")
        pack.ANALYSIS_LOCK = lock
        try:
            g = self.gate(pid)
            self.assertFalse(g["ok"]); self.assertTrue(any("lock_sha" in m for m in g["missing"]), g["missing"])
        finally:
            pack.ANALYSIS_LOCK = EMPTY_LOCK
        self.assertTrue(self.gate(pid)["ok"])
        plan = pack.newest_runner(self.con, pid, "plan")
        self.con.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                         (pid, "plan", "3-design", plan["body"].replace('"K": 100', '"K": 101'), plan["run"], "runner", time.time()))
        g = self.gate(pid)
        self.assertFalse(g["ok"]); self.assertTrue(any("signed plan differs" in m for m in g["missing"]), g["missing"])

    def test_10_sign_refusals_and_no_ssh_agent(self):   # (A)
        pid = "fs"
        self.conf_project(pid, stage="0-question")
        ambient = os.environ.pop("CLAUDECODE", None)   # under Claude Code it is set for every case: each case alone here
        try:
            for env, why in (({"CLAUDECODE": "1"}, "Claude session"), ({"FACTORY_CHANNEL": "web"}, "control plane"),
                             ({"FACTORY_RUN_ID": "r1"}, "agent run")):
                os.environ.update(env)
                try:
                    with self.assertRaises(SystemExit) as e:
                        gates.sign(self.con, pid, "0-question", "card", "approve", pack=pack)
                    self.assertIn(why, str(e.exception.code))
                finally:
                    for k in env:
                        os.environ.pop(k)
        finally:
            if ambient is not None:
                os.environ["CLAUDECODE"] = ambient
        os.environ["FACTORY_CHANNEL"] = "web"
        try:
            self.assertEqual(cli.main(["sign", pid, "0-question", "card", "approve"]), 4)
        finally:
            os.environ.pop("FACTORY_CHANNEL")
        fakebin = TMP / "fakebin"; fakebin.mkdir(exist_ok=True)
        rec = TMP / "keygen-env.txt"
        (fakebin / "ssh-keygen").write_text(f"#!/bin/sh\nenv >> {rec}\necho ---- >> {rec}\nexec /usr/bin/ssh-keygen \"$@\"\n")
        (fakebin / "ssh-keygen").chmod(0o755)
        old_path = os.environ["PATH"]
        os.environ.update(PATH=f"{fakebin}:{old_path}", SSH_AUTH_SOCK=str(TMP / "agent.sock"))
        try:
            kit.sign(self.con, pack, pid, "0-question", "card", "reject")
        finally:
            os.environ["PATH"] = old_path
            os.environ.pop("SSH_AUTH_SOCK")
        calls = rec.read_text().split("----")
        self.assertGreaterEqual(len([c for c in calls if c.strip()]), 2)   # the sign call and the verify call
        self.assertNotIn("SSH_AUTH_SOCK", rec.read_text())

    def test_11_freeze_history(self):   # (A)
        c = self.con
        cli.cmd_project(c, "fz", "fz", "labP6", "3-design", "exploratory", "charter")
        repo = Path(self.proj("fz")["repo"])
        (repo / "a.md").write_text("one\n"); git(repo, "add", "-A"); git(repo, "commit", "-qm", "a")
        os.environ.pop("CLAUDECODE", None)
        self.assertEqual(cli.freeze(c, "fz", "a.md", "test", "owner"), 1)
        (repo / "a.md").write_text("two\n"); git(repo, "commit", "-qam", "a2")
        self.assertEqual(cli.freeze(c, "fz", "a.md", "test", "owner"), 2)
        rows = c.execute("SELECT * FROM freezes WHERE project='fz' ORDER BY version").fetchall()
        self.assertEqual([r["version"] for r in rows], [1, 2])
        self.assertTrue(all(r["decision"] for r in rows))
        self.assertEqual(runner.frozen_paths(c, "fz")["a.md"], rows[-1]["sha256"])
        for sql in ("UPDATE freezes SET sha256='x'", "DELETE FROM freezes"):
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute(sql)
        for env in ({"CLAUDECODE": "1"}, {"FACTORY_RUN_ID": "r1"}):
            os.environ.update(env)
            try:
                with self.assertRaises(SystemExit):
                    cli.freeze(c, "fz", "a.md", "test", "owner")
            finally:
                for k in env:
                    os.environ.pop(k)
        (repo / "a.md").write_text("dirty\n")
        with self.assertRaises(SystemExit) as e:
            cli.freeze(c, "fz", "a.md", "test", "owner")
        self.assertIn("working copy differs", str(e.exception.code))
        git(repo, "checkout", "--", "a.md")
        os.symlink("a.md", repo / "link.md"); git(repo, "add", "-A"); git(repo, "commit", "-qm", "link")
        with self.assertRaises(SystemExit) as e:
            cli.freeze(c, "fz", "link.md", "test", "owner")
        self.assertIn("not a regular file", str(e.exception.code))
        self.conf_project("fz-conf")
        with self.assertRaises(SystemExit):   # in a confirmatory project the signed statement is the freeze
            cli.freeze(c, "fz-conf", "README.md", "test", "owner")

    def test_12_adopt_rules(self):   # (A)
        os.environ.pop("CLAUDECODE", None)
        src = TMP / "adopt-plan.md"; src.write_text("# Plan\n")
        with self.assertRaises(SystemExit):
            cli.main(["adopt", "ad4", "--title", "t", "--stage", "4-access"])
        self.assertIsNone(self.proj("ad4"))
        os.environ["CLAUDECODE"] = "1"
        try:
            with self.assertRaises(SystemExit):
                cli.main(["adopt", "ad-cl", "--title", "t", "--stage", "3-design"])
        finally:
            os.environ.pop("CLAUDECODE")
        self.assertEqual(cli.main(["adopt", "ad3", "--title", "t", "--stage", "3-design", "--file", f"analysis/plan.md={src}"]), 0)
        self.assertEqual(self.proj("ad3")["mode"], "confirmatory")
        key = store_fixture(self.con, "test", "rec-ad3")
        project_data(self.con, "ad3", key)
        self.cheap_stage3("ad3")
        kit.sign(self.con, pack, "ad3", "3-design", "prereg", "approve")
        self.assertTrue(data.release_confirm(self.con, "ad3", key).is_dir())
        repo = Path(self.proj("ad3")["repo"])   # a later commit voids the signature: no release
        (repo / "analysis/simulate.py").write_text("# changed\n"); git(repo, "commit", "-qam", "void")
        with self.assertRaises(data.DataError):
            data.release_confirm(self.con, "ad3", key)


# ---------------- outcome reads and extra looks (pass tests 13 to 24) ----------------

def guard(tool, inp, wt, env):
    return subprocess.run([sys.executable, "-I", str(runner.GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                          capture_output=True, text=True, env=env).returncode


def role_env(tname, wt):
    """The guard environment the runner builds for this task type."""
    tt = pack.TASK_TYPES[tname]
    task = {"type": tname, "id": 7, "input": "{}"}
    env = dict(os.environ, FACTORY_TOOLS=json.dumps(tt["tools"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE=json.dumps(tt["scope"]),
               FACTORY_STOP="/nonexistent", FACTORY_CANARY=str(Path(wt) / ".canary.log"), FACTORY_DENY_PATHS=json.dumps(runner.deny_paths()),
               FACTORY_FROZEN="[]", FACTORY_BLOCKED_URLS=json.dumps(pack.BLOCKED_URLS))
    if tt.get("read_scoped"):
        env["FACTORY_READ_SCOPE"] = json.dumps(pack.read_scope(task, {"artifact": "report/report.md"}))
    return env


class Reads(Base):
    def test_13_no_role_reads_store_keys_or_signatures(self):   # (A)
        key = store_fixture(self.con, "test", "rec-reads")
        sigdir = db.STATE / "signatures" / "x"; sigdir.mkdir(parents=True, exist_ok=True); (sigdir / "1.json").write_text("{}\n")
        targets = [str(data.store_dir(key) / "split" / "confirm" / "data.tab"), str(owner.OWNER_KEY_DEFAULT), str(owner.OWNER_KEY_DEFAULT) + ".pub",
                   str(Path.home() / ".ssh"), str(Path.home() / ".config" / "factory" / "owner.conf"), "/etc/factory/allowed_signers",
                   str(sigdir / "1.json")]
        wt = TMP / "wt13"; wt.mkdir(exist_ok=True)
        allowed = []
        for tname, tt in sorted(pack.TASK_TYPES.items()):
            env = role_env(tname, wt)
            for tool in ("Read", "Glob", "Grep"):
                for t in targets:
                    inp = {"file_path": t} if tool == "Read" else {"pattern": "*", "path": t}
                    if guard(tool, inp, wt, env) != 2:
                        allowed.append((tname, tool, t))
        self.assertEqual(allowed, [])

    def test_14_links_into_the_store(self):   # (A)
        key = store_fixture(self.con, "test", "rec-links")
        target = data.store_dir(key) / "split" / "confirm" / "data.tab"
        repo = TMP / "linkrepo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        git(repo, "config", "user.email", "t@t"); git(repo, "config", "user.name", "t")
        (repo / "README.md").write_text("x\n"); git(repo, "add", "-A"); git(repo, "commit", "-qm", "init")
        base = git(repo, "rev-parse", "HEAD")
        os.symlink(target, repo / "soft.tab")
        os.link(target, repo / "hard.tab")
        env = role_env("critic", repo)
        self.assertEqual(guard("Read", {"file_path": "soft.tab"}, repo, env), 2)
        self.assertEqual(guard("Read", {"file_path": "hard.tab"}, repo, env), 2)
        self.assertEqual(guard("Read", {"file_path": "README.md"}, repo, env), 0)
        problems = runner.post_run_checks(repo, repo, base, {"schema": {"required": []}, "scope": ["**"]}, {}, True, False, {})
        self.assertTrue(any("symbolic link: soft.tab" in p for p in problems), problems)
        self.assertTrue(any("hard link" in p and "hard.tab" in p for p in problems), problems)

    def test_15_web_download_and_new_fetch_refused(self):   # (A)
        env = role_env("scout", TMP)
        for url in ("https://8.8.8.8/api/access/datafile/42", "https://8.8.8.8/api/v1/access/datafile/42?format=original"):
            self.assertEqual(guard("WebFetch", {"url": url}, TMP, env), 2)
        repo, key = self.conf_project("lk")
        self.cheap_stage3("lk")
        kit.sign(self.con, pack, "lk", "3-design", "prereg", "approve")   # the lock on test/rec-lk
        cli.cmd_project(self.con, "lk-fetch", "lk-fetch", "labP6", "2-data", "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id='lk-fetch'")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         ("lk-fetch", "data_plan", "2-data", json.dumps({"datasets": [{"id": "x", "host": "test", "record": "rec-lk", "version": "2"}]}),
                          "runner", time.time()))
        r = self.one("lk-fetch", "fetch")
        self.assertEqual(r["failure_class"], "policy", r["reason"])
        self.assertIn("new download", r["reason"])

    def test_16_confirm_grant_writes_no_facts(self):   # (A)
        repo = self.stage5("g16")
        acc = json.loads(pack.newest_runner(self.con, "g16", "access")["body"])
        self.assertEqual([g["part"] for g in acc["grants"]], ["confirm"])
        self.assertFalse(list(repo.glob("data/catalogue/*.facts.json")))
        run = [r for r in self.runs("g16") if r["type"] == "access"][-1]
        self.assertEqual(json.loads(run["files_changed"]), [])
        self.assertEqual(self.confirm_mounts("g16"), [])   # a grant is no look

    def test_17_unsigned_scripts_and_new_scripts_refused(self):   # (A)
        self.stage5("g17")
        c = self.con
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  ("g17", "analysis_script", "5-analysis", json.dumps({"script": "analysis/other.py", "numbers": [], "deviations": []}),
                   "plan-g17", "runner", time.time()))
        r = self.one("g17", "run_script")
        self.assertEqual(r["failure_class"], "check"); self.assertIn("only the signed analysis/main.py", r["reason"])
        self.assertEqual(self.confirm_mounts("g17"), [])
        c.execute("UPDATE tasks SET status='cancelled' WHERE project='g17' AND status='hold'")
        for t in ("explore_scan", "analysis_script"):
            r = self.one("g17", t)
            self.assertEqual(r["failure_class"], "policy"); self.assertIn("no " + t, r["reason"])
            c.execute("UPDATE tasks SET status='cancelled' WHERE project='g17' AND status IN ('hold','quarantine')")
        self.assertNotIn("analysis_script", pack.allowed_tasks("5-analysis", "confirmatory"))
        self.assertNotIn("explore_scan", pack.allowed_tasks("5-analysis", "confirmatory"))
        r = self.one("g17", "lab_head", tasks={"lab_head": "head_project"})   # it asks for an analysis_script
        self.assertEqual(r["outcome"], "passed", r["reason"])
        self.assertFalse(c.execute("SELECT 1 FROM tasks WHERE project='g17' AND type='analysis_script' AND created_by LIKE 'lab_head run %'").fetchone())
        self.assertEqual(self.confirm_mounts("g17"), [])

    def test_18_rederivation_before_primary_gets_no_mount(self):   # (A)
        self.stage5("g18")
        r = self.one("g18", "run_rederive")
        self.assertEqual(r["outcome"], "failed")
        self.assertEqual(self.confirm_mounts("g18"), [])
        with self.assertRaises(data.DataError) as e:   # the mount rule itself
            pack.mount_role(self.con, "g18", "run_rederive", "x", "y", set())
        self.assertIn("before the primary attempt", str(e.exception))
        # a claimed result present before the primary: the pre-check passes, the mount rule refuses (review fix 12)
        repo = Path(self.proj("g18")["repo"])
        (repo / "reviews" / "1").mkdir(parents=True, exist_ok=True); (repo / "reviews" / "1" / "rederive.py").write_text("x = 1\n")
        acc = json.loads(pack.newest_runner(self.con, "g18", "access")["body"])
        os.environ["FACTORY_RUN_ID"] = "r-test18"
        try:
            with self.assertRaises(data.DataError) as e:
                pack._confirm_run({"project": "g18", "script": "reviews/1/rederive.py", "grants": acc["grants"],
                                   "claimed": {"mean_choice": {"value": 0.5}}}, repo, "run_rederive")
        finally:
            os.environ.pop("FACTORY_RUN_ID")
        self.assertIn("before the primary attempt", str(e.exception))
        self.assertEqual(self.confirm_mounts("g18"), [])

    def test_19_changed_byte_in_the_run_copy_refused(self):   # (A)
        repo = self.stage5("g19")
        acc = json.loads(pack.newest_runner(self.con, "g19", "access")["body"])

        def flip(src, dst):
            shutil.copyfile(src, dst)
            b = bytearray(Path(dst).read_bytes()); b[0] ^= 1; Path(dst).write_bytes(bytes(b))
        orig = pack.confirm_copies
        pack.confirm_copies = lambda wt, run_dir, rels, copy=None: orig(wt, run_dir, rels, copy=flip)
        os.environ["FACTORY_RUN_ID"] = "r-test19"
        try:
            with self.assertRaises(data.DataError) as e:
                pack._confirm_run({"project": "g19", "script": "analysis/main.py", "grants": acc["grants"], "required": [],
                                   "primary": None}, repo, "run_script")
        finally:
            pack.confirm_copies = orig
            os.environ.pop("FACTORY_RUN_ID")
        self.assertIn("differs from its signed hash", str(e.exception))
        self.assertEqual(self.confirm_mounts("g19"), [])

    def test_20_failing_primary(self):   # (A)
        repo = self.stage5("g20", variant="fail")
        c = self.con
        lifecycle.queue_plan(c, pack, "g20", "5-analysis", "confirmatory")
        self.work("g20", n=3, tasks=LATER)
        runs = [r for r in self.runs("g20") if r["type"] == "run_script"]
        self.assertEqual(len(runs), 1)                                   # no retry
        self.assertEqual(c.execute("SELECT status FROM tasks WHERE id=?", (runs[0]["task"],)).fetchone()[0], "hold")
        self.assertFalse(c.execute("SELECT 1 FROM tasks WHERE project='g20' AND created_by LIKE 'fix loop %'").fetchone())   # no fix round
        self.assertIn("KeyError", runs[0]["reason"])
        self.assertEqual(len(self.confirm_mounts("g20")), 1)
        self.assertTrue((runner.RUNS_ROOT / runs[0]["id"] / "confirm-output" / "stderr.txt").read_text().count("confirm-secret"))
        # the owner: stop the stage, commit the fix, an amendment review, the signature, one secondary run
        c.execute("UPDATE tasks SET status='cancelled' WHERE project='g20' AND status IN ('hold','queued')")
        main, _ = templates("ok")
        (repo / "analysis/main.py").write_text(main); git(repo, "commit", "-qam", "fix the real-data read")
        r = self.one("g20", "critic", json.dumps({"amendment": True}), tasks={"critic": "critic_amend"})
        self.assertEqual(r["outcome"], "passed", r["reason"])
        prompt = (runner.RUNS_ROOT / r["id"] / "prompt.md").read_text()
        self.assertIn('"primary_error_class": "KeyError"', prompt)
        kit.sign(self.con, pack, "g20", "5-analysis", "amendment", "approve", "bug fix: the script read the real table wrongly")
        r = self.one("g20", "run_script")
        self.assertEqual(r["outcome"], "passed", r["reason"])
        r2 = self.one("g20", "run_script")   # a second run of the same amended script is refused
        self.assertEqual(r2["outcome"], "failed"); self.assertIn("has had its run", r2["reason"])
        c.execute("UPDATE tasks SET status='cancelled' WHERE project='g20' AND status='hold'")
        for where, rows in (("records", c.execute("SELECT body FROM records WHERE project='g20'").fetchall()),
                            ("runs", c.execute("SELECT u.reason, u.structured FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='g20'").fetchall()),
                            ("tasks", c.execute("SELECT note, input FROM tasks WHERE project='g20'").fetchall())):
            text = json.dumps([list(x) for x in rows])
            self.assertNotIn("confirm-secret", text, where); self.assertNotIn("STDOUT-MARKER", text, where)
        later = [x for x in self.runs("g20") if x["started"] > runs[0]["started"]]
        for x in later:
            p = runner.RUNS_ROOT / x["id"] / "prompt.md"
            if p.exists():
                self.assertNotIn("confirm-secret", p.read_text()); self.assertNotIn("STDOUT-MARKER", p.read_text())
        ctx = pack.report_context(c, self.proj("g20"))
        text = report.confirm_appendix(ctx["confirm"])
        self.assertIn("primary run failed: KeyError", text)
        sec = ctx["confirm"]["secondaries"]
        self.assertEqual([(s["role"], s["change_class"]) for s in sec], [("secondary", "bug_fix")])
        self.assertIn(sec[0]["run"], text)
        self.assertEqual(pack.main_result(c, "g20")["run"], sec[0]["run"])

    def test_21_holdout_lock(self):   # (A)
        self.conf_project("hl-a", record="rec-shared", version="1")
        self.cheap_stage3("hl-a")
        kit.sign(self.con, pack, "hl-a", "3-design", "prereg", "approve")
        self.conf_project("hl-b", record="rec-shared", version="2")   # another version of the same record
        self.cheap_stage3("hl-b")
        with self.assertRaises(SystemExit) as e:
            kit.sign(self.con, pack, "hl-b", "3-design", "prereg", "approve")
        self.assertIn("already used", str(e.exception.code))
        for pid in ("hl-c", "hl-d"):
            self.conf_project(pid, record="rec-race", version=pid[-1])
            self.cheap_stage3(pid)
        results = {}

        def go(pid):
            con = db.connect()
            try:
                kit.sign(con, pack, pid, "3-design", "prereg", "approve")
                results[pid] = "signed"
            except BaseException as ex:
                results[pid] = f"refused: {getattr(ex, 'code', ex)}"
            finally:
                con.close()
        ts = [threading.Thread(target=go, args=(p,)) for p in ("hl-c", "hl-d")]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        self.assertEqual(sorted(v.split(":")[0] for v in results.values()), ["refused", "signed"], results)
        holder = self.con.execute("SELECT project FROM holdout_locks WHERE seed_key=?", (data.seed_key("test", "rec-race"),)).fetchone()[0]
        self.assertEqual(results[holder], "signed")
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("DELETE FROM holdout_locks")

    def test_22_restore_past_a_confirm_mount(self):   # (A, a mistake guard)
        cur, bk = TMP / "r22-state", TMP / "r22-backup"
        for d in (cur, bk):
            d.mkdir()
            db.connect(d / "ledger.sqlite").close()
        c2 = db.connect(cur / "ledger.sqlite")
        data.log_access(c2, "k", "p", "r-confirm", "mount", "confirm", "k", "sha", "run_script")
        c2.close()
        with self.assertRaises(SystemExit) as e:
            backup.restore(bk, cur)
        self.assertIn("confirmation part", str(e.exception.code))
        os.environ["CLAUDECODE"] = "1"
        try:
            with self.assertRaises(SystemExit):
                cli.main(["restore", str(bk), "--past-confirm-mount"])
        finally:
            os.environ.pop("CLAUDECODE")
        self.assertEqual(backup.restore(bk, cur, past_confirm_mount=True), cur)

    def test_23_analysts_cannot_read_reviews(self):   # (A)
        wt = TMP / "wt23"
        (wt / "reviews" / "9").mkdir(parents=True, exist_ok=True); (wt / "reviews" / "9" / "rederive.py").write_text("x\n")
        (wt / "analysis").mkdir(exist_ok=True); (wt / "analysis" / "plan.md").write_text("p\n")
        for tname in ("analysis_plan", "analysis_script"):
            env = role_env(tname, wt)
            self.assertEqual(guard("Read", {"file_path": "analysis/plan.md"}, wt, env), 0, tname)
            self.assertEqual(guard("Read", {"file_path": "reviews/9/rederive.py"}, wt, env), 2, tname)
            self.assertEqual(guard("Glob", {"pattern": "reviews/**"}, wt, env), 2, tname)
            self.assertEqual(guard("Grep", {"pattern": "x", "path": "analysis"}, wt, env), 2, tname)

    def test_24_card_confirmatory_row_exploratory(self):   # (A)
        c = self.con
        cli.cmd_project(c, "cx", "cx", "labP6", "5-analysis", "exploratory", "charter")
        c.execute("UPDATE projects SET kind='project' WHERE id='cx'")
        key = store_fixture(c, "test", "rec-cx")
        project_data(c, "cx", key)
        c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                  ("cx", "card", "0-question", json.dumps({"id": "T01", "mode": "confirmatory"}), "runner", time.time()))
        self.assertEqual(gates.effective_mode(c, "cx"), "confirmatory")
        self.assertEqual(pack.stage_plan("3-design", gates.effective_mode(c, "cx")), pack.CONFIRM_PLANS["3-design"])
        self.assertIn("owner", pack.stages(gates.effective_mode(c, "cx"))["3-design"])
        for t in ("explore_scan", "analysis_script"):   # 6.4: no new scripts at stage 5
            self.assertTrue(pack.task_refusal(c, self.proj("cx"), {"type": t, "stage": "5-analysis"}))
        with self.assertRaises(data.DataError):   # 6.4: no release without a signed stage 3 statement
            data.release_confirm(c, "cx", key)
        with self.assertRaises(data.DataError):
            data.view(c, key, "confirm", "cx", "r")
        with self.assertRaises(data.DataError):
            data.part_path(key, "confirm")
        ctx = json.loads(pack.build_prompt(c, self.proj("cx"), {"type": "access", "stage": "4-access", "id": 1, "input": "{}"}, {})[0])
        self.assertEqual(ctx["mode"], "confirmatory")
        with self.assertRaises(data.DataError):   # 6.5: no report without a primary attempt
            pack.build_report_task({"mode": "confirmatory", "confirm": pack.confirm_report(c, self.proj("cx")), "draft": "x"}, TMP)
        self.assertEqual(pack.signable(c, self.proj("cx"), "5-analysis", "amendment", "approve")[:1],
                         ["no passed critic verdict with a change_class on the diff"])
        before = self.proj("cx")["stage"]
        lifecycle.tick(c, pack)   # the lifecycle does not step it like an exploratory project
        self.assertEqual(self.proj("cx")["stage"], before)
        with self.assertRaises(SystemExit):
            cli.freeze(c, "cx", "README.md", "r", "w")

    # ---------------- simulation (pass test 25) ----------------
    def test_25_simulation_checks(self):   # (A)
        ctx = {"keys": ["mean_choice", "n_persons"], "primary": "mean_choice", "seed": 11,
               "confirmatory": {"alpha": 0.05, "K": 100, "power_floor": 0.8},
               "schema": {"toy": {"data.tab": {"columns": ["pid", "age", "choice"], "units": 40, "unit_column": "pid"}}}}
        os.environ["FACTORY_RUN_ID"] = "r-sim"
        try:
            for variant, want in (("ok", None), ("fixed_true", "null check"), ("small", "power floor"), ("nondet", "determinism check"),
                                  ("badcol", "schema check"), ("sniff", "null check"), ("atexit", "null check"),
                                  ("jsonpatch", "power floor"), ("frames", "power floor"), ("seeall", "power floor")):
                wt = TMP / f"sim-{variant}"
                (wt / "analysis").mkdir(parents=True, exist_ok=True)
                main, sim = templates(variant)
                (wt / "analysis/main.py").write_text(main); (wt / "analysis/simulate.py").write_text(sim)
                if want is None:
                    out = pack.simulate_task(ctx, wt)
                    self.assertTrue(out["all_pass"]); self.assertGreaterEqual(out["power"], 0.8); self.assertEqual(out["K"], 100)
                    continue
                with self.assertRaises(data.DataError) as e:
                    pack.simulate_task(ctx, wt)
                self.assertIn(want, str(e.exception), variant)
                if variant in ("jsonpatch", "frames", "seeall"):   # round 2: no forged count, no scenario, nothing that says simulation
                    self.assertNotIn("null check", str(e.exception), variant)
                    self.assertIn("power 0.000", str(e.exception), variant)
        finally:
            os.environ.pop("FACTORY_RUN_ID")

    # ---------------- seeded faults (pass tests 27 and 28) ----------------
    def test_27_seeded_leak_caught_by_the_split_and_mount_rule(self):   # (A)
        key = "test-leak-v1"
        root = data.store_dir(key)
        (root / "raw").mkdir(parents=True)
        (root / "raw" / "data.tab").write_text("pid\tchoice\n" + "".join(f"u{i}\t{i % 2}\n" for i in range(200)))
        (root / "catalogue.json").write_text(json.dumps({"key": key, "host": "test", "record": "leak", "files": [{"name": "data.tab"}]}))
        data.make_read_only(root)
        public, private = data.split(key, {"unit_column": "pid"}, pack.DATA_POLICY)
        units = lambda part: {l.split("\t")[0] for l in (root / "split" / part / "data.tab").read_text().splitlines()[1:]}
        explore, confirm = units("explore"), units("confirm")
        self.assertTrue(explore and confirm); self.assertFalse(explore & confirm)   # every unit once
        script = TMP / "leak.py"   # the seeded leak: the analysis looks for confirmation unit ids in its data
        script.write_text("import json, os\nwant = set(json.load(open('/job/vocabulary.csv')))\n"
                          "seen = {l.split('\\t')[0] for l in open('/data/toy/data.tab').read().splitlines()[1:]}\n"
                          "os.makedirs('/out', exist_ok=True)\njson.dump({'numbers': {'leaked': len(want & seen), 'seen': len(seen)}}, open('/out/results.json', 'w'))\n")
        vocab = TMP / "leak-ids.json"; vocab.write_text(json.dumps(sorted(confirm)))
        env = analysis.ensure_env(EMPTY_LOCK)
        rep = analysis.run(script, {"toy": data.part_path(key, "explore")}, TMP / "leak-out", env, vocabulary=vocab)
        self.assertEqual(rep["returncode"], 0, rep["stderr"])
        nums = json.loads((TMP / "leak-out" / "results.json").read_text())["numbers"]
        self.assertEqual((nums["leaked"], nums["seen"]), (0, len(explore)))
        with self.assertRaises(data.DataError):   # the confirmation part is never handed to an exploratory analysis
            data.part_path(key, "confirm")

    def test_28_seeded_suite_runs_on_the_fake(self):   # (A)
        out = TMP / "seeded-results.json"
        results = seeded.run_suite(self.con, pack, out)
        self.assertEqual(len(results), 10)
        self.assertEqual(sum(1 for r in results if r["fault"]), 5)
        written = json.loads(out.read_text())
        self.assertIs(written["scored"], False)   # no score from the fake
        self.assertNotIn("score", written)
        self.assertTrue(all(r["outcome"] == "passed" for r in written["results"]), [r["outcome"] for r in written["results"]])


# ---------------- full path (pass test 26) ----------------

class FullPath(Base):
    def advance(self, pid, to):
        g = gates.advance(self.con, pack, pid)
        self.assertTrue(g["ok"], g)
        self.assertEqual(self.proj(pid)["stage"], to)

    def test_26_stage_0_to_11(self):   # (B: the third-party check of the signatures)
        c = self.con
        cli.cmd_project(c, "labZ-lab", "labZ", "labZ", "0-question", "exploratory", "charter")
        c.execute("UPDATE projects SET kind='lab' WHERE id='labZ-lab'")
        record = "doi:10.7910/DVN/ZZTOP1"
        key = store_fixture(c, "dataverse", record)
        c.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)", ("labZ-lab", "synthesize", "0-question", "{}", "done", 0))
        tid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
        c.execute("INSERT INTO runs(id, task, role, started, outcome, merged) VALUES(?,?,?,?,?,?)", ("synth-z", tid, "synthesizer", 0, "passed", 1))
        card = {"id": "T01", "question": "Does choice differ from one half?", "source": "s", "charter_fit": "c", "novelty": "n",
                "data": f"Dataverse {record}", "power": "p", "cost": "c", "unblocks": "u", "tier": 1, "mode": "confirmatory", "new_human_data": False}
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  ("labZ-lab", "card", "0-question", json.dumps(card), "synth-z", "runner", time.time()))
        data.log_access(c, key, "labZ-lab", "r-lab", "agent_read", "docs", "data/docs/T01-dvn-zztop1/README.txt")
        c.execute("BEGIN IMMEDIATE")
        pid = lifecycle.spawn(c, pack, self.proj("labZ-lab"), "T01", "confirmatory", "test", writer="test")
        c.execute("COMMIT")
        repo = Path(self.proj(pid)["repo"])
        # stage 0: the statement lists the lab's read and needs a note that signs it off
        self.work(pid, tasks=LATER)
        self.assertEqual(len(pack.lab_reads(c, pid)), 1)
        kit.sign(c, pack, pid, "0-question", "T01", "approve")
        self.assertTrue(any("signs the reads off" in m for m in self.gate(pid)["missing"]))
        kit.sign(c, pack, pid, "0-question", "T01", "approve", "the lab read the README only, no outcome statistic")
        s0 = json.loads(c.execute("SELECT statement FROM owner_verdicts WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()[0])
        self.assertEqual(s0["lab_reads"][0]["dataset"], key)
        self.advance(pid, "1-novelty")
        os.environ["FAKE_CARD"] = "T01"
        self.work(pid, tasks=LATER)
        self.advance(pid, "2-data")
        c.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='queued'", (pid,))   # the data fixture replaces the Phase 2 runs
        project_data(c, pid, key)
        self.one(pid, "critic", tasks=LATER)
        self.advance(pid, "3-design")
        # stage 3: executable pre-registration, simulation, signature and lock
        self.work(pid, tasks={**LATER, **STAGE3})
        sim = json.loads(pack.newest_runner(c, pid, "simulation")["body"])
        self.assertTrue(sim["all_pass"]); self.assertEqual(sim["K"], 100)
        crit = (runner.RUNS_ROOT / [r for r in self.runs(pid) if r["type"] == "critic"][-1]["id"] / "prompt.md").read_text()
        self.assertIn("confirmatory_questions", crit)
        self.assertFalse(self.gate(pid)["ok"])
        kit.sign(c, pack, pid, "3-design", "prereg", "approve")
        self.assertEqual(c.execute("SELECT project FROM holdout_locks WHERE seed_key=?", (data.seed_key("dataverse", record),)).fetchone()[0], pid)
        self.assertEqual(sorted(runner.frozen_paths(c, pid)), sorted(pack.SIGNED_FILES))
        self.advance(pid, "4-access")
        self.work(pid)
        self.advance(pid, "5-analysis")
        # stage 5: primary run, one re-derivation as the second implementation, then a bug_fix amendment and its secondary run
        self.work(pid, tasks=LATER)
        prim = pack.confirm_info(c, pid)["primary"]
        self.assertTrue(prim and prim["passed"], self.runs(pid)[-4:])
        red = json.loads(pack.newest_runner(c, pid, "rederivation")["body"])
        self.assertTrue(red["all_pass"] and red["confirm"] and red["result_run"] == prim["run"])
        old = (repo / "analysis/main.py").read_text()
        (repo / "analysis/main.py").write_text(old + "# amended: comment only\n")
        git(repo, "commit", "-qam", "bug fix")
        self.assertTrue(any("signed amendment" in m for m in self.gate(pid)["missing"]))
        self.assertEqual(self.one(pid, "critic", json.dumps({"amendment": True}), tasks={"critic": "critic_amend"})["outcome"], "passed")
        kit.sign(c, pack, pid, "5-analysis", "amendment", "approve", "bug fix: a comment")
        self.assertEqual(self.one(pid, "run_script")["outcome"], "passed")
        self.one(pid, "critic", tasks=LATER)
        self.assertEqual(pack.main_result(c, pid)["run"], prim["run"])   # the main numbers stay the primary's
        self.advance(pid, "6-claims")
        self.work(pid, tasks=LATER)
        self.advance(pid, "7-verification")
        self.work(pid, tasks=LATER)
        self.advance(pid, "8-writing")
        self.work(pid, tasks=LATER)
        self.advance(pid, "9-paper-review")
        rep = (repo / "report/report.md").read_text()
        self.assertIn("Primary run: " + prim["run"], rep)
        sec = pack.confirm_info(c, pid)["secondaries"]
        self.assertEqual([(s["role"], s["change_class"]) for s in sec], [("secondary", "bug_fix")])
        self.assertIn(sec[0]["run"], rep)
        self.assertIn(pack.CONFIRM_LIMIT, rep)
        self.assertIn("Holdout residual", rep)
        self.work(pid, tasks=LATER)
        self.advance(pid, "10-release")
        kit.sign(c, pack, pid, "10-release", "release", "approve", "ots: test-timestamp-ref")
        s10 = json.loads(c.execute("SELECT statement FROM owner_verdicts WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()[0])
        self.assertEqual((s10["primary"]["run"], s10["confirm_mounts"]), (prim["run"], 3))
        ok, rows = analysis.reproduce(c, pid, pack.ANALYSIS_LOCK)   # review fix 4
        self.assertTrue(ok, rows)
        self.assertEqual(pack.confirm_info(c, pid)["mounts"], 3)   # a reproduction is no new look
        self.assertGreaterEqual(pack.confirm_info(c, pid)["reproductions"], 2)
        self.assertTrue(self.gate(pid)["ok"], self.gate(pid))
        before = set(os.listdir(analysis.REPRO_ROOT)) if analysis.REPRO_ROOT.exists() else set()
        def interrupted(*a, **k):   # Ctrl-C after the confirm harness wrote its output (8.1 review fix 3)
            raise KeyboardInterrupt
        with mock.patch.object(analysis, "read_results", interrupted):
            with self.assertRaises(KeyboardInterrupt):
                analysis.reproduce(c, pid, pack.ANALYSIS_LOCK)
        after = set(os.listdir(analysis.REPRO_ROOT)) if analysis.REPRO_ROOT.exists() else set()
        self.assertEqual(after - before, set())                     # no output of the confirmation part stays on disk
        self.advance(pid, "11-after")
        self.work(pid)
        self.advance(pid, "released")
        self.assertEqual(self.proj(pid)["status"], "released")
        self.assertEqual(self.proj(pid)["retracted"], 0)
        rel = (repo / "report/release.md").read_text()
        self.assertIn("5eed" * 8, rel)   # the published split seed
        self.assertIn('int(hashlib.sha256(f"{seed}:{unit}".encode("utf-8")).hexdigest(), 16) / 2**256 < ratio', rel)
        claim = json.loads(pack.newest_runner(c, pid, "claim")["body"])
        self.assertEqual(claim["label"], "confirmatory"); self.assertIn(": confirmatory,", claim["strength_rule"])
        self.assertIn("ratio 0.6, unit column `pid`", rel)   # review fix 11: enough to rebuild the split outside
        self.assertIn("How to check this release", rel)
        self.assertIn("test-timestamp-ref", rel)
        # the third-party check: save each statement and signature from the appendix and run plain ssh-keygen
        import re
        third = TMP / "third-party"; third.mkdir()
        shutil.copyfile(owner.test_trust_root(), third / "allowed_signers")
        n = 0
        for text in (rep, rel):
            for name, stmt in re.findall(r"File `(statement-\d+\.json)` \(one line, ending with a newline\):\n\n```json\n(.*?)\n```", text):
                sig = re.search(rf"File `{re.escape(name)}\.sig`:\n\n```text\n(.*?)\n```", text, re.S).group(1)
                (third / name).write_text(stmt + "\n"); (third / f"{name}.sig").write_text(sig + "\n")
                cmd = re.search(rf"Verify: `(ssh-keygen -Y verify [^`]*-s {re.escape(name)}\.sig < {re.escape(name)})`", text).group(1)
                p = subprocess.run(cmd, shell=True, cwd=third, capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, (name, p.stdout, p.stderr))
                n += 1
        self.assertGreaterEqual(n, 4)   # stage 0 (two), stage 3, the amendment, stage 10
        # review fix 4: once the stage 10 statement no longer holds (a newer report), the after task fails, it does not skip
        r = pack.newest_runner(c, pid, "report")
        c.execute("INSERT INTO records(project, kind, stage, body, run, writer, created) VALUES(?,?,?,?,?,?,?)",
                  (pid, "report", "8-writing", r["body"].replace('"sha256": "', '"sha256": "0'), r["run"], "runner", time.time()))
        ctx = json.loads(pack.build_prompt(c, self.proj(pid), {"type": "after", "stage": "11-after", "id": 1, "input": "{}"}, {})[0])
        with self.assertRaises(data.DataError) as e:
            pack.after_task(ctx, TMP)
        self.assertIn("stage 10 statement does not hold", str(e.exception))



class BudgetAfterStage3(unittest.TestCase):
    def test_budget_of_a_confirmatory_project_is_fixed_after_stage_3(self):
        con = db.connect()
        cli.cmd_project(con, "p6-budget", "p6-budget", "labZ", "5-analysis", "confirmatory", "charter")
        con.execute("UPDATE projects SET kind='project' WHERE id='p6-budget'")
        with self.assertRaises(SystemExit) as e:
            cli.main(["budget", "p6-budget", "--sandbox-hours", "2", "--source", "t", "--writer", "t"])
        self.assertIn("signed at stage 3", str(e.exception))
        con.execute("UPDATE projects SET stage='10-release' WHERE id='p6-budget'")
        with self.assertRaises(SystemExit):
            cli.main(["budget", "p6-budget", "--sandbox-hours", "2", "--source", "t", "--writer", "t"])

if __name__ == "__main__":
    unittest.main(verbosity=2)


# ---------------- review fixes (docs/review/factory-phase6/adjudication.md, FIX NOW 1 to 12) ----------------

class ReviewFixes(Base):
    def amend(self, pid, variant="ok", change_class="bug_fix", comment=""):
        """The owner commits a new main.py, the critic classifies the diff, the owner signs the amendment."""
        repo = Path(self.proj(pid)["repo"])
        main, _ = templates(variant)
        (repo / "analysis/main.py").write_text(main + comment); git(repo, "commit", "-qam", "amend")
        os.environ["FAKE_CHANGE_CLASS"] = change_class
        r = self.one(pid, "critic", json.dumps({"amendment": True}), tasks={"critic": "critic_amend"})
        self.assertEqual(r["outcome"], "passed", r["reason"])
        kit.sign(self.con, pack, pid, "5-analysis", "amendment", "approve", f"{change_class} {comment}")
        return r

    def test_fix1_simulation_bound_to_the_signed_files(self):   # (A, B for the hand-built statement)
        pid = "rf1"
        repo, _ = self.conf_project(pid)
        self.stage3(pid)
        sim = json.loads(pack.newest_runner(self.con, pid, "simulation")["body"])
        self.assertEqual(sim["files"]["analysis/main.py"], owner.files_at_main(repo, ["analysis/main.py"])["analysis/main.py"])
        (repo / "analysis/main.py").write_text((repo / "analysis/main.py").read_text() + "# after the simulation\n")
        git(repo, "commit", "-qam", "change after the simulation")
        self.assertEqual(self.one(pid, "critic", tasks=LATER)["outcome"], "passed")
        with self.assertRaises(SystemExit) as e:
            kit.sign(self.con, pack, pid, "3-design", "prereg", "approve")
        self.assertIn("differs from the version the simulation ran", str(e.exception.code))
        text = self.statement_for(pid)
        self.insert_row(pid, text, kit.raw_sign(text))
        g = self.gate(pid)
        self.assertFalse(g["ok"]); self.assertTrue(any("version the simulation ran" in m for m in g["missing"]), g["missing"])

    def test_fix3_main_result_after_a_failed_primary(self):   # (A)
        pid = "rf3"
        self.stage5(pid, variant="fail")
        self.assertEqual(self.one(pid, "run_script")["outcome"], "failed")
        self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='hold'", (pid,))
        self.amend(pid, change_class="plan_change", comment="# a\n")
        first = self.one(pid, "run_script")
        self.assertEqual(first["outcome"], "passed", first["reason"])
        self.amend(pid, change_class="bug_fix", comment="# b\n")
        self.assertEqual(self.one(pid, "run_script")["outcome"], "passed")
        self.assertEqual(pack.main_result(self.con, pid)["run"], first["id"])   # the main result does not move
        lines, label = pack.confirm_label(self.con, self.proj(pid))
        self.assertNotIn(pack.CONFIRM_LIMIT, lines)
        self.assertIn("Primary run failed", lines[0]); self.assertIn("plan_change", lines[0])
        self.assertIn("Exploratory deviation from the pre-registration.", lines)
        self.assertEqual(label, "exploratory deviation")
        self.assertNotIn(pack.CONFIRM_LIMIT, pack.report_context(self.con, self.proj(pid))["limitations"])

    def test_fix5_error_class_from_an_allow_list(self):   # (A)
        for pid, variant, leak in (("rf5a", "customerr", "Mean_0_8125"), ("rf5b", "crafted", "mean_0_8125")):
            self.stage5(pid, variant=variant)
            r = self.one(pid, "run_script")
            self.assertEqual(r["outcome"], "failed")
            ev = self.con.execute("SELECT body FROM events WHERE project=? AND kind='confirm_run_failed'", (pid,)).fetchone()["body"]
            self.assertEqual(json.loads(ev)["error_class"], "other error")
            self.assertEqual(json.loads(ev)["exit"], "nonzero")
            q = json.loads(self.con.execute("SELECT body FROM records WHERE project=? AND kind='interaction_point' AND body LIKE '%task_hold:%'", (pid,)).fetchone()["body"])
            self.assertEqual(q["options"], ["cancel the task", "stop the project"])   # never a second run on the confirmation part
            self.assertIn("other error", r["reason"])
            for text in (ev, r["reason"]):
                self.assertNotIn(leak, text)
            self.con.execute("UPDATE tasks SET status='cancelled' WHERE project=? AND status='hold'", (pid,))
            crit = self.amend(pid)
            prompt = (runner.RUNS_ROOT / crit["id"] / "prompt.md").read_text()
            self.assertIn('"primary_error_class": "other error"', prompt)
            ctx = json.loads(prompt.split("```json\n")[-1].split("\n```")[0])
            ctx["amendment"].pop("diff")   # the diff is the signed code itself, which names the class
            self.assertNotIn(leak, json.dumps(ctx))
        self.assertEqual(analysis.error_class("Traceback (most recent call last):\n  File x\nKeyError: 'confirm-secret'\n"), "KeyError")
        self.assertEqual(analysis.error_class("toy.mean_0_8125\n"), "other error")

    def test_fix6_rederivation_record_keeps_claimed_numbers(self):   # (A)
        pid = "rf6"
        self.stage5(pid)
        os.environ["FAKE_REDERIVE_VARIANT"] = "perunit"
        for t in ("run_script", "critic_rederive", "run_rederive"):
            r = self.one(pid, t, tasks=LATER)
            self.assertEqual(r["outcome"], "passed", (t, r["reason"]))
        red = json.loads(pack.newest_runner(self.con, pid, "rederivation")["body"])
        self.assertEqual(sorted(red["numbers"]), ["mean_choice", "n_persons"])
        self.assertEqual((red["figures"], red["files"]), ([], {}))
        crit = self.one(pid, "critic", tasks=LATER)
        self.assertNotIn("u_p0", (runner.RUNS_ROOT / crit["id"] / "prompt.md").read_text())

    def test_fix7_lab_reads_include_tree_searches(self):   # (A)
        c = self.con
        cli.cmd_project(c, "labY-lab", "labY", "labY", "0-question", "exploratory", "charter")
        c.execute("UPDATE projects SET kind='lab' WHERE id='labY-lab'")
        store_fixture(c, "dataverse", "doi:10.7910/DVN/YY0001")
        card = {"id": "T02", "question": "q", "data": "Dataverse doi:10.7910/DVN/YY0001", "mode": "confirmatory"}
        c.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                  ("labY-lab", "card", "0-question", json.dumps(card), "runner", time.time()))
        canary = TMP / "labY-canary.log"
        canary.write_text(json.dumps({"tool": "Grep", "target": "data", "decision": "allow"}) + "\n")
        data.log_agent_reads(c, "labY-lab", "r-labY", canary)   # a Grep over data/: no dataset in the log row
        c.execute("BEGIN IMMEDIATE")
        pid = lifecycle.spawn(c, pack, self.proj("labY-lab"), "T02", "confirmatory", "test", writer="test")
        c.execute("COMMIT")
        self.assertEqual(len(pack.lab_reads(c, pid)), 1)
        kit.sign(c, pack, pid, "0-question", "T02", "approve")
        self.assertTrue(any("signs the reads off" in m for m in pack.confirm_gate_checks(c, pid, "0-question")))

    def test_fix8_test_marker_only_on_a_fresh_ledger(self):   # (A, a mistake guard)
        other = db.connect(TMP / "used.sqlite")
        other.execute("INSERT INTO projects(id, pack, title, stage, mode, repo, created) VALUES('p','research','p','0-question','exploratory','x',0)")
        with self.assertRaises(SystemExit):
            owner.mark_test_ledger(other)
        self.assertFalse(owner.test_mode(other))

    def test_fix9_no_amendment_before_the_primary(self):   # (A)
        pid = "rf9"
        repo = self.stage5(pid)
        main, _ = templates("ok")
        (repo / "analysis/main.py").write_text(main + "# early\n"); git(repo, "commit", "-qam", "early amendment")
        os.environ["FAKE_CHANGE_CLASS"] = "bug_fix"
        self.one(pid, "critic", json.dumps({"amendment": True}), tasks={"critic": "critic_amend"})
        with self.assertRaises(SystemExit) as e:
            kit.sign(self.con, pack, pid, "5-analysis", "amendment", "approve")
        self.assertIn("no amendment before the primary attempt", str(e.exception.code))

    def test_fix10_the_statement_is_the_only_source(self):   # (B)
        pid = "rf10"
        self.stage5(pid)
        before = pack.signed_chain(self.con, pid)[0]
        body = owner.statement(self.con, pack, self.proj(pid), "5-analysis", "amendment", "approve", "")
        body.update(item="other", old_files=before, new_files=dict(before, **{"analysis/main.py": "1" * 64}))
        text = owner.canonical(body).decode() + "\n"
        self.insert_row(pid, text, kit.raw_sign(text), stage="5-analysis", item="amendment")   # the column says amendment
        self.assertEqual(pack.signed_chain(self.con, pid)[0], before)
        st3 = pack.signed_base(self.con, pid)
        self.assertTrue(pack.statement_problems(self.con, self.proj(pid), "3-design", dict(st3, files={})))


class ReviewRound2(Base):
    """Fix check round 2 (docs/review/factory-phase6/fixcheck-*.md)."""

    def test_budget_is_signed(self):   # (A) the owner's compute budget is bound at stage 3
        pid = "r2b"
        self.stage5(pid)
        st3 = lambda: owner.decision(self.con, pack, pid, "3-design", gates.last_input(self.con, pack, pid, "3-design"))
        self.assertTrue(st3()[0], st3()[1])
        self.assertEqual(pack.signed_base(self.con, pid)["sandbox_seconds"], pack.SANDBOX_SECONDS)
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                         (pid, "compute_budget", "5-analysis", json.dumps({"sandbox_seconds": 7200}), "owner", time.time()))
        ok, problems, _ = st3()
        self.assertFalse(ok); self.assertTrue(any("sandbox_seconds" in m for m in problems), problems)
        with self.assertRaises(data.DataError):
            data.release_confirm(self.con, pid, json.loads(pack.newest_runner(self.con, pid, "split")["body"])["key"])

    def test_vocabulary_on_one_side_only_differs(self):   # (A)
        files = {"analysis/main.py": "a", "analysis/simulate.py": "b", "analysis/vocabulary.csv": "c"}
        sim = {"files": {"analysis/main.py": "a", "analysis/simulate.py": "b"}, "sandbox_seconds": pack.SANDBOX_SECONDS}
        self.assertTrue(any("vocabulary.csv" in m for m in pack.simulation_mismatch(self.con, "nope", files, sim)))
