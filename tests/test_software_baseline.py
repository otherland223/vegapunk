"""Software pack: saved working versions, and the owner's question when a project hangs.

The lifecycle runs with the fake claude in its own process (tests/sw_hang_driver.py); the other tests attack single
rules: what must not become a baseline, and what must not be excused.
Run: python3 -m unittest tests.test_software_baseline  (needs bwrap and node; npm reaches the registry once)
"""
import argparse, json, os, signal, sqlite3, subprocess, sys, tarfile, tempfile, time, unittest, urllib.request
from pathlib import Path
from unittest import mock

from tests.test_software_units import BASE, build, check, ledger, pack, repo
from factory.core import hips, lifecycle, owner_actions, points, runner  # noqa: E402
from factory.packs.software import baseline  # noqa: E402

OWNER = "owner, relayed by the test"
HERE = Path(__file__).resolve().parent
MANIFEST = json.dumps({"packages": [], "build": [], "tests": [{"name": "unit", "run": ["node", "--test"]}],
                       "smoke": {"start": {"run": ["node", "a.js"], "env": {"PORT": "{port}"}}}})


def req(i, **k):
    return {"id": i, "title": f"title {i}", "statement": f"does {i}", "acceptance": ["holds"], "priority": "MUST", "verification": "test", **k}


def git(d, *a):
    return subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True, text=True).stdout.strip()


class Case(unittest.TestCase):
    def setUp(self):
        self.con = ledger()
        self.dir = repo({"a.js": "1\n", "docs/verification.md": "x\n", build.MANIFEST: MANIFEST})
        for k in ("user.name", "user.email"):   # as in a project's own repository
            git(self.dir, "config", k, "t")
        self.con.execute("UPDATE projects SET stage='3-build', repo=? WHERE id='p1'", (str(self.dir),))
        self.rec("charter", {"text": "build it", "amendments": []}, "0-requirements")
        self.rec("requirements", {"requirements": [req("REQ-001"), req("REQ-002")]}, "0-requirements")
        self.rec("design", {"work_packages": [], "deferred": []}, "1-design")

    @property
    def proj(self):
        return self.con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()

    def rec(self, kind, body, stage="3-build", run=None):
        return pack.rec(self.con, "p1", kind, stage, body, run)

    def run_row(self, rid, sha, role="runner", **k):
        t = self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('p1','x','3-build','{}','done',0)").lastrowid
        cols = {"id": rid, "task": t, "role": role, "base_sha": sha, "commit_sha": sha, "outcome": "passed", "started": 0, **k}
        have = {r[1] for r in self.con.execute("PRAGMA table_info(runs)")}
        cols = {k: v for k, v in cols.items() if k in have}
        self.con.execute(f"INSERT INTO runs({','.join(cols)}) VALUES({','.join('?' * len(cols))})", list(cols.values()))
        return rid

    def failing(self, n=1, name="REQ-001 adds", kind="green_check", **k):
        for _ in range(n):
            rid = self.rec(kind, {"all_pass": False, "failed": 1, "problems": ["1 of 2 test cases fail"], "count_basis": "junit+tap", "parking": None,
                                  "failures": [{"name": name, "message": "broke"}], **k})
        return rid

    def hang(self):
        return pack.new_round(self.con, self.proj, "3-build", None, "fix", [{"id": "F"}])

    def points(self):
        return [b for r, b in hips.open_points(self.con, "p1") if b.get("action") == baseline.HANG]

    def answer(self, choice, writer=OWNER, note=""):
        return owner_actions.answer(self.con, pack, baseline.waiting(self.con, "p1")[0]["id"], choice, writer, "test", note)

    def queued(self):
        return [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE status='queued' ORDER BY id")]

    PARKING = {"reqs": ["REQ-001"], "cases": ["REQ-001 adds"], "failing": ["REQ-001 adds"]}


class Baseline(Case):
    def accepted(self, **k):
        """A build that every condition holds for; `k` breaks one of them."""
        n = k.get("tag", "")
        sha = git(self.dir, "rev-parse", "HEAD")
        code = build.commit_hash(self.dir, sha, pack.HASH_SKIP)
        steps = [{"name": "unit", "group": "tests", "rc": 0}, {"name": "smoke", "group": "smoke", "rc": 0}]
        verdict = lambda: self.rec("verdict", {"verdict": k.get("verdict", "ACCEPT"), "round": 1, "findings": []}, run=self.run_row(n + "a", sha, "adjudicator"))
        if k.get("old_verdict"):
            verdict()
        if k.get("old_ux_review"):
            self.rec("review", {"reviewer": "review_ux", "round": 1, "verdict": "ACCEPT", "findings": []}, run=self.run_row(n + "old", sha, "reviewer"))
        green = self.rec("green_check", {"all_pass": True, "code": code, "steps": steps, **k.get("green", {})}, run=self.run_row(n + "g", sha))
        for i, t in enumerate(k.get("reviewers", pack.review_tasks("3-build"))):
            self.rec("review", {"reviewer": t, "round": 1, "verdict": "ACCEPT", "findings": []}, run=self.run_row(f"{n}r{i}", k.get("seen", sha), "reviewer"))
        if not k.get("old_verdict"):
            verdict()
        if k.get("later"):
            (self.dir / "a.js").write_text("3\n")
            git(self.dir, "commit", "-qam", "after the review")
        return green, sha, code

    def save(self, **k):
        self.accepted(**k)
        return baseline.save(self.con, "p1")

    def test_saved_with_tag_archive_and_record(self):
        """@relation(SF-BLD-013, scope=function)"""
        self.assertEqual(self.save(), "B1", [dict(r) for r in self.con.execute("SELECT kind, body FROM events")])
        b = pack.newest(self.con, "p1", "baseline")[1]
        self.assertEqual(git(self.dir, "rev-parse", "B1^{commit}"), b["commit"])
        self.assertTrue(Path(b["archive"]["path"]).is_file())
        self.assertIn("env PORT=7799 node a.js", b["start"])

    def test_not_saved_unless_all_on_one_hash(self):
        """@relation(SF-BLD-013, scope=function)"""
        base = git(self.dir, "rev-parse", "HEAD")
        (self.dir / "a.js").write_text("2\n")
        git(self.dir, "commit", "-qam", "later")
        head = git(self.dir, "rev-parse", "HEAD")
        ok = {"name": "unit", "group": "tests", "rc": 0}
        for why, k in {"review on another hash": {"seen": base}, "check on another hash": {"green": {"code": "0" * 16}},
                       "service not started": {"green": {"steps": [ok]}},
                       "service start failed": {"green": {"steps": [ok, {"name": "smoke", "group": "smoke", "rc": 1}]}},
                       "service start skipped": {"green": {"steps": [ok, {"name": "smoke", "group": "smoke", "rc": None}]}},
                       "build failed": {"green": {"steps": [ok, {"name": "b", "group": "build", "rc": 1}, {"name": "smoke", "group": "smoke", "rc": 0}]}},
                       "suite failed": {"green": {"all_pass": False}}, "not accepted": {"verdict": "REVISE"},
                       "verdict older than the check": {"old_verdict": True}, "main on another hash": {"later": True},
                       "a reviewer is missing": {"reviewers": ["review_primed", "review_unprimed"]},
                       "a review from before the check": {"reviewers": ["review_primed", "review_unprimed"], "old_ux_review": True},
                       "other requirements were set aside at the check": {"green": {"set_aside": [{"req": "REQ-001"}]}}}.items():
            with self.subTest(why):
                self.con.execute("SAVEPOINT s")
                self.assertIsNone(self.save(**k))
                said = self.con.execute("SELECT body FROM events WHERE kind='baseline_refused'").fetchone()[0]
                self.assertIn("code hash of main" if k.get("later") else "", said)
                self.assertFalse([b for r, b in hips.open_points(self.con, "p1") if b.get("blocking")])   # said, not asked
                self.con.execute("ROLLBACK TO s")
                git(self.dir, "reset", "-q", "--hard", head)
        self.assertEqual(git(self.dir, "tag"), "")

    def test_the_archive_holds_exactly_the_checked_files(self):
        """The project's own .gitattributes must not take a file out of the archive or change one.

        @relation(SF-BLD-013, scope=function)"""
        for f, x in {"src/util.js": "module.exports=1\n", "src/v.js": "// $Format:%H$\n", "docs/context/environment.md": "host\n", "run.sh": "#!/bin/sh\n",
                     "src/.gitattributes": "util.js export-ignore\nv.js export-subst\n"}.items():
            (self.dir / f).parent.mkdir(parents=True, exist_ok=True)
            (self.dir / f).write_text(x)
        (self.dir / "run.sh").chmod(0o755)
        os.symlink("a.js", self.dir / "l")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "x")
        self.assertEqual(self.save(), "B1")
        b = pack.newest(self.con, "p1", "baseline")[1]
        with tarfile.open(b["archive"]["path"]) as x:
            self.assertEqual(set(x.getnames()), set(git(self.dir, "ls-files").split("\n")) - {"docs/context/environment.md"})
            self.assertEqual(x.extractfile("src/v.js").read(), b"// $Format:%H$\n")
            self.assertEqual((x.getmember("run.sh").mode, x.getmember("l").linkname), (0o755, "a.js"))
        self.assertEqual(b["archive"]["left_out"], ["docs/context/**"])

    def test_an_archive_with_other_files_is_no_baseline(self):
        """@relation(SF-BLD-013, scope=function)"""
        real = build.commit_files
        with mock.patch.object(build, "commit_files", lambda repo, sha, only=None: {f: x for f, x in real(repo, sha).items() if f != "a.js"}), \
                mock.patch.object(baseline, "unfit", lambda *a: ""):
            self.assertIsNone(self.save(green={"code": build.code_hash(self.dir, pack.HASH_SKIP)}))
        self.assertIn("other files than the check saw", self.con.execute("SELECT body FROM events WHERE kind='baseline_refused'").fetchone()[0])
        self.assertEqual(git(self.dir, "tag"), "")

    def test_the_release_archive_holds_exactly_the_checked_files(self):
        """@relation(SF-BLD-013, SF-TRC-003, scope=function)"""
        for f, x in {"src/util.js": "1\n", "src/.gitattributes": "util.js export-ignore\n"}.items():
            (self.dir / f).parent.mkdir(exist_ok=True)
            (self.dir / f).write_text(x)
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "x")
        for code, ok in ((build.code_hash(self.dir, pack.HASH_SKIP), True), ("0" * 16, False)):
            with mock.patch.object(pack, "_green", lambda *a, **k: {"code": code, "problems": []}):
                res = pack.release_check_task({"out": tempfile.mkdtemp(dir=BASE), "project": "p1"}, self.dir)
            self.assertEqual(any("other files than the check saw" in x for x in res["problems"]), not ok)
            with tarfile.open(res["artefact"]["path"]) as x:
                self.assertIn("src/util.js", x.getnames())

    def test_a_file_below_a_link_never_enters_an_archive(self):
        """@relation(SF-BLD-013, scope=function)"""
        (self.dir / "src").mkdir()
        (self.dir / "src/x").write_text("mine")
        git(self.dir, "add", "-A")
        outside = Path(tempfile.mkdtemp(dir=BASE))
        (outside / "x").write_text("host secret")
        (self.dir / "src/x").unlink()
        (self.dir / "src").rmdir()
        os.symlink(outside, self.dir / "src")
        self.assertNotIn("src/x", build.worktree_files(self.dir))

    def test_a_build_that_carries_its_open_findings_is_saved(self):
        """All reviewers of the gate review once more, on the same hash.

        @relation(SF-BLD-013, scope=function)"""
        _, sha, _ = self.accepted(verdict="REVISE")
        rid = pack.point(self.con, "p1", "3-build", None, {"action": "round_limit", "stage": "3-build", "short": "s", "question": "q", "options": [pack.CARRY],
                                                           "carry_findings": [{"id": "F"}]})
        pack.queue(self.con, "p1", "3-build", ["green_check"], {"round": 1})
        self.con.execute("UPDATE tasks SET status='done'")
        self.assertEqual(owner_actions.answer(self.con, pack, rid, pack.CARRY, OWNER, "test")["status"], "applied")
        self.assertEqual(self.queued(), ["review_primed", "review_unprimed", "review_ux", "adjudicator"])   # all that the gate names, else nobody can decide
        rnd = json.loads(self.con.execute("SELECT input FROM tasks WHERE type='adjudicator' AND status='queued'").fetchone()[0])["round"]
        for i, t in enumerate(x for x in self.queued() if x.startswith("review")):
            self.rec("review", {"reviewer": t, "round": rnd, "verdict": "ACCEPT", "findings": []}, run=self.run_row(f"c{i}", sha, "reviewer"))
        self.rec("verdict", {"verdict": "ACCEPT", "round": rnd}, run=self.run_row("c", sha, "adjudicator"))
        self.assertEqual(baseline.save(self.con, "p1"), "B1", [r[0] for r in self.con.execute("SELECT body FROM events WHERE kind='baseline_refused'")])

    def test_the_same_version_is_saved_once(self):
        """@relation(SF-BLD-013, SF-LAB-008, scope=function)"""
        self.run_row("m", "", cost_usd=50.0, tooling="{}")
        self.rec(pack.MONEY_LIMIT_KIND, {"usd": 10}, None)
        self.accepted()
        self.con.execute("UPDATE projects SET stage='4-verify'")
        lifecycle.queue_plan(self.con, pack, "p1", "4-verify", "exploratory")   # saves B1, then the money limit stops the work
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.answer(baseline.MORE)["status"], "applied")
        self.assertIn("verify_check", self.queued())
        names = lambda: [json.loads(r["body"])["baseline"] for r in pack.records(self.con, "p1", "baseline")]
        self.assertEqual(names(), ["B1"])
        self.rec("requirements", {"requirements": [req("REQ-001"), req("REQ-002", statement="more")]}, "0-requirements")   # other requirements, same code
        baseline.save(self.con, "p1")
        self.assertEqual(names(), ["B1", "B2"])
        (self.dir / "a.js").write_text("2\n")
        git(self.dir, "commit", "-qam", "more")
        self.accepted(tag="new-")
        baseline.save(self.con, "p1")
        self.assertEqual(names(), ["B1", "B2", "B3"])
        again = pack.newest(self.con, "p1", "green_check")[1]
        self.assertEqual(baseline.known_as(self.con, "p1", again), "B3")
        self.assertIsNone(baseline.known_as(self.con, "p1", dict(again, set_aside=[{"req": "REQ-001"}])))   # same code, a requirement set aside since

    def test_a_tag_is_never_moved(self):
        """@relation(SF-BLD-013, scope=function)"""
        old = git(self.dir, "rev-parse", "HEAD")
        git(self.dir, "tag", "B1")
        (self.dir / "a.js").write_text("2\n")
        git(self.dir, "commit", "-qam", "later")
        self.assertEqual(self.save(), "B2")
        self.assertEqual(git(self.dir, "rev-parse", "B1"), old)

    def test_commit_hash_is_the_checked_hash(self):
        """@relation(SF-BLD-013, scope=function)"""
        d = repo({"a.js": "1\n", "ü ber/x": "y", "docs/verification.md": "z"})
        os.symlink("a.js", d / "l")
        git(d, "add", "-A")
        git(d, "commit", "-qm", "l")
        self.assertEqual(build.commit_hash(d, "HEAD", pack.HASH_SKIP), build.code_hash(d, pack.HASH_SKIP))
        self.assertNotEqual(build.commit_hash(d, "HEAD", pack.HASH_SKIP), build.commit_hash(d, "HEAD~1", pack.HASH_SKIP))


class Counter(Case):
    def test_eight_checks_stop_the_work(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(5, name="REQ-001 a")
        self.rec("focus_check", {"all_pass": True, "failures": [], "parking": None})   # a clean focused check only opens the full one
        self.failing(2, kind="focus_check")
        self.assertEqual(baseline.checks_used(self.con, "p1"), 7)
        self.assertNotEqual(self.hang(), "hang")
        self.failing()
        pack.queue(self.con, "p1", "3-build", ["implement"], {})
        self.assertEqual(self.hang(), "hang")
        self.assertEqual(self.queued(), [])
        self.assertEqual(self.hang(), "hang")
        self.assertEqual(len(self.points()), 1)   # one question
        self.assertTrue(self.points()[0]["owner_only"])
        self.assertTrue(pack.waiting(self.con, "p1"))

    def test_no_reopen_and_no_owner_wish_resets_it(self):
        """@relation(SF-LAB-008, scope=function)"""
        from factory.core import db
        self.failing(8)
        for kind, body in (("reopened", {"to": "2-tests", "owner": True}), ("reopened", {"to": "3-build"}), ("owner_amendment", {}), ("round_extension", {"stage": "3-build"})):
            db.event(self.con, kind, "p1", **body)
        self.assertEqual(baseline.checks_used(self.con, "p1"), 8)
        self.assertEqual(pack.reopen(self.con, self.proj, "2-tests", None, {}), "hang")
        self.assertEqual(self.proj["stage"], "3-build")

    def test_a_baseline_resets_it(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8)
        self.rec("baseline", {"baseline": "B1", "commit": git(self.dir, "rev-parse", "HEAD"), "start": "x", "records": {}, "frozen": []})
        self.assertEqual(baseline.checks_used(self.con, "p1"), 0)

    def test_only_choices_that_make_sense(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8)
        self.hang()
        self.assertEqual(self.points()[0]["options"], [baseline.MORE, baseline.STOP])   # nothing to set aside, no baseline

    def test_only_the_owner_answers(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8)
        self.hang()
        for w in ("operator:x", hips.JUDGE_WRITER, "agent"):
            self.assertEqual(self.answer(baseline.MORE, w)["status"], "refused", w)
        self.assertEqual(self.answer("return to the last baseline (B1)")["status"], "refused")   # not offered
        row, body = baseline.waiting(self.con, "p1")
        self.assertTrue(baseline.apply(self.con, self.proj, row, dict(body, answered_by=hips.JUDGE_WRITER), baseline.MORE).startswith("REFUSED"))
        self.assertEqual(pack.amend(self.con, "p1", "one more thing", OWNER, "test")["status"], "refused")
        self.assertTrue(self.points())

    def test_another_budget_only_once(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8)
        self.hang()
        self.assertEqual(self.answer(baseline.MORE)["status"], "applied")
        self.assertIn("implement", self.queued())
        self.assertEqual(baseline.checks_used(self.con, "p1"), 0)
        self.failing(8, name="REQ-001 b")
        self.assertEqual(self.hang(), "hang")
        self.assertEqual(self.points()[0]["options"], [baseline.STOP])

    def test_nothing_paid_starts_while_the_question_waits(self):
        """@relation(SF-LAB-008, scope=function)"""
        hips.set_policy(self.con, "p1", 4, OWNER, "test")
        ask = lambda short: pack.point(self.con, "p1", "3-build", None, {"action": "hip", "class": "design", "importance": 2, "short": short, "question": "which",
                                                                         "options": ["a", "b"], "recommendation": "a", "default": "a", "assumed": "a"})
        ask("port")
        hips.sweep(self.con, pack)
        self.assertEqual(len(runner.runnable(self.con)), 2)   # the two judges could start
        ask("name")
        self.failing(8)
        self.hang()
        pack.sweep(self.con)
        self.assertEqual(self.queued(), list(hips.PANEL))   # no second panel
        self.assertEqual(runner.runnable(self.con), [])     # and the first one waits
        self.assertIsNone(runner.lease_next(self.con))
        self.answer(baseline.MORE)
        self.assertTrue(runner.runnable(self.con))
        pack.sweep(self.con)
        self.assertEqual(self.queued().count("hip_adjudicator"), 2)

    def test_no_other_answer_during_a_hang(self):
        """@relation(SF-LAB-008, scope=function)"""
        rid = pack.point(self.con, "p1", "3-build", None, {"action": "hip", "short": "port", "question": "which", "options": ["a", "b", baseline.STOP], "assumed": "a"})
        self.failing(8)
        self.hang()
        self.assertEqual(owner_actions.answer(self.con, pack, rid, "b", OWNER, "test")["status"], "refused")
        row = self.con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
        self.assertTrue(pack.apply_answer(self.con, row, json.loads(row["body"]), "b").startswith("REFUSED"))   # the panel's way in
        self.assertEqual(self.queued(), [])
        self.assertEqual(owner_actions.answer(self.con, pack, rid, baseline.STOP, OWNER, "test")["status"], "applied")

    def held(self):
        """A task on hold with its question, and an adjudicator that says "run the task again" to it."""
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('p1','implement','3-build','{}','hold',0)").lastrowid
        return tid, self.hold_again(tid)

    def hold_again(self, tid):
        task = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return points.hold(self.con, pack, task, "the agent crashed", None)

    def judge(self, rid, choice):
        task = {"type": "hip_adjudicator", "stage": "3-build", "input": json.dumps({"record": rid})}
        return hips.ingest(self.con, self.proj, task, None, {"choice": choice, "rationale": "r", "confidence": 0.9, "dissent": "", "conditions": []})

    def status(self, tid):
        return self.con.execute("SELECT status, note FROM tasks WHERE id=?", (tid,)).fetchone()

    def test_the_panel_restarts_a_held_task_once(self):
        """@relation(SF-HIP-003, SF-HIP-006, scope=function)"""
        tid, rid = self.held()
        self.assertIn("queued again", self.judge(rid, points.RUN))
        self.assertEqual(tuple(self.status(tid)), ("queued", "run again: panel answer"))
        self.con.execute("UPDATE tasks SET status='hold' WHERE id=?", (tid,))
        rid = self.hold_again(tid)
        self.assertIn("once already", self.judge(rid, points.RUN))
        self.assertEqual(self.status(tid)["status"], "hold")
        b = json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()["body"])
        self.assertNotIn("answered_by", b)
        self.assertEqual((b["status"], b["owner_only"]), ("open", True))   # back to the owner, whose answer works
        self.assertEqual(owner_actions.answer(self.con, pack, rid, points.RUN, OWNER, "test")["status"], "applied")
        self.assertEqual(tuple(self.status(tid)), ("queued", "run again: owner answer"))

    def test_the_panel_restarts_nothing_during_a_hang(self):
        """@relation(SF-LAB-008, SF-HIP-006, scope=function)"""
        tid, rid = self.held()
        self.failing(8)
        self.hang()
        self.assertIn("waits for the owner", self.judge(rid, points.RUN))
        self.assertEqual(self.status(tid)["status"], "hold")

    def test_the_owner_overrules_a_restart(self):
        """@relation(SF-HIP-005, scope=function)"""
        tid, rid = self.held()
        self.judge(rid, points.RUN)
        self.con.execute("UPDATE tasks SET status='hold' WHERE id=?", (tid,))
        self.assertEqual(hips.overrule(self.con, pack, rid, points.CANCEL, OWNER, "test")["status"], "applied")
        self.assertEqual(self.status(tid)["status"], "cancelled")

    def test_no_answer_while_a_task_runs_or_the_project_is_stopped(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8, parking=self.PARKING)
        self.hang()
        pack.queue(self.con, "p1", "3-build", ["implement"], {})
        self.con.execute("UPDATE tasks SET status='running' WHERE status='queued'")
        self.assertIn("running", self.answer(baseline.PARK)["why"])
        self.con.execute("UPDATE tasks SET status='done'")
        self.con.execute("UPDATE projects SET status='stopped'")
        for c in (baseline.PARK, baseline.MORE):
            self.assertIn("stopped", self.answer(c)["why"])
        self.assertEqual(self.queued(), [])

    def test_a_project_from_before_starts_at_zero(self):
        """Its older checks do not say what could be set aside.

        @relation(SF-LAB-008, scope=function)"""
        for _ in range(46):
            self.rec("green_check", {"all_pass": False, "failed": 1, "problems": ["x"], "failures": [{"name": "REQ-001 adds", "message": ""}]})
        self.assertEqual(baseline.checks_used(self.con, "p1"), 0)
        self.failing(7)
        self.assertNotEqual(self.hang(), "hang")
        self.failing()
        self.assertEqual(self.hang(), "hang")
        self.assertIn("8 checks since this limit exists (46 older ones are not counted)", self.points()[0]["question"])

    def test_a_direction_is_no_new_budget(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8)
        self.hang()
        r = self.answer("other: direction from 3-build", note="try the other library")
        self.assertEqual(r["status"], "applied", r)
        self.failing()
        self.assertEqual(self.hang(), "hang")


class Money(Case):
    def test_missing_costs_count_with_their_budget(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.run_row("a", "", cost_usd=5.0, tooling="{}", est_cost_usd=1)
        self.run_row("b", "", cost_usd=None, tooling='{"max_budget_usd": 7}', est_cost_usd=2, outcome="infra")
        self.run_row("c", "", cost_usd=None, tooling="{}", est_cost_usd=2, outcome="infra")
        self.run_row("d", "", cost_usd=None, tooling=None, est_cost_usd=9, outcome="policy")   # never started
        self.assertEqual(baseline.spent(self.con, "p1"), (14.0, 2, 9.0))

    def test_no_stage_starts_past_the_limit(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.con.execute("UPDATE projects SET stage='1-design'")
        self.run_row("a", "", cost_usd=5.0, tooling="{}")
        self.rec(pack.MONEY_LIMIT_KIND, {"usd": 4}, None)
        self.assertEqual(lifecycle.queue_plan(self.con, pack, "p1", "1-design", "exploratory"), [])
        self.assertEqual(self.queued(), [])
        self.assertTrue(self.points())

    def test_the_owner_sets_the_limit(self):
        """@relation(SF-LAB-008, scope=function)"""
        from factory import cli
        args = lambda w, usd, hours=None: argparse.Namespace(cmd="budget", project="p1", usd=usd, sandbox_hours=hours, source="test", writer=w)
        with mock.patch.object(cli, "PACK", pack):
            for w, usd in (("agent", 5.0), (OWNER, -1.0), (OWNER, None)):
                with self.assertRaises(SystemExit):
                    cli.dispatch(self.con, args(w, usd))
            cli.dispatch(self.con, args(OWNER, 5.0))
        self.assertEqual(baseline.money_limit(self.con, "p1")[0], 5.0)

    def test_the_limit_stops_the_work_in_any_stage(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.con.execute("UPDATE projects SET stage='1-design'")
        self.run_row("a", "", cost_usd=5.0, tooling="{}")
        self.assertEqual(baseline.money_limit(self.con, "p1")[0], None)   # no limit unless the owner sets one
        self.assertIsNone(baseline.hang(self.con, "p1", None, {"kind": "plan", "stage": "1-design"}))
        self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('labT','software','labT','L','lab','exploratory','/x','lab',0)")
        pack.rec(self.con, "labT", pack.MONEY_LIMIT_KIND, None, {"usd": 4}, None)   # the limit of the lab holds for its projects
        self.assertEqual(baseline.hang(self.con, "p1", None, {"kind": "plan", "stage": "1-design"}), "hang")
        self.assertEqual(self.points()[0]["options"], [baseline.MORE, baseline.STOP])
        r = self.answer(baseline.MORE)
        self.assertEqual(r["status"], "applied", r)
        self.assertTrue(self.queued())
        self.assertIsNone(baseline.hang(self.con, "p1", None, {"kind": "plan", "stage": "1-design"}))
        self.run_row("b", "", cost_usd=4.0, tooling="{}")
        self.assertEqual(baseline.hang(self.con, "p1", None, {"kind": "plan", "stage": "1-design"}), "hang")
        self.assertEqual(self.points()[0]["options"], [baseline.STOP])


class SetAside(Case):
    """Attacks on the excuse: a failing test passes only when it cites nothing but requirements set aside."""
    M = {"tests": [{"name": "unit", "run": ["node"]}]}
    ASIDE = {"reqs": [{"req": "REQ-001"}], "cases": ["REQ-001 adds", "REQ-001 and REQ-002", "REQ-001 WP-01 adds", "adds"]}

    def step(self, **k):
        return {"name": pack.step_of(self.M, "tests-0"), "group": "tests", "rc": 1, "tail": "", "report_ok": True, "failed": 1, **k}

    def case(self, name, status="failed", **k):
        return {"name": name, "status": status, "step": "tests-0", "message": "", "seconds": 0, **k}

    def test_what_counts_as_excused(self):
        """@relation(SF-BLD-014, scope=function)"""
        for name, ok in {"REQ-001 adds": True, "REQ-001 and REQ-002": False, "REQ-001 WP-01 adds": False, "adds": False,
                         "REQ-001 a test written or renamed later": False, "REQ-002 adds": False}.items():
            self.assertEqual(baseline.excused({"name": name}, self.ASIDE), ok, name)
        self.assertFalse(baseline.excused({"name": "REQ-001 adds"}, {}))

    def test_a_crash_is_never_excused(self):
        """@relation(SF-BLD-014, scope=function)"""
        for s, cases, ok in ((self.step(), [self.case("REQ-001 adds")], True), (self.step(rc=134), [self.case("REQ-001 adds")], False),
                             (self.step(report_ok=False), [self.case("REQ-001 adds")], False),
                             (self.step(), [self.case("REQ-001 adds"), self.case("REQ-002 x")], False),
                             (self.step(), [self.case("REQ-001 adds", partial=True)], False), (self.step(), [], False)):
            baseline.excuse(self.M, [s], cases, self.ASIDE)
            self.assertEqual(bool(s.get("excused")), ok, (s, cases))

    def green(self, cases, step=None, aside=None, unstable=(), **ctx):
        steps = [step or self.step()]
        ctx = {"out": tempfile.mkdtemp(dir=BASE), "must": ["REQ-002"], "set_aside": aside if aside is not None else dict(self.ASIDE, reqs=[{"req": "REQ-001", "title": "t"}]), **ctx}
        with mock.patch.object(build, "full_run", lambda *a, **k: (self.M, steps, cases)), mock.patch.object(pack, "unstable_cases", lambda *a: ([dict(x) for x in unstable], [])), \
                mock.patch.object(build, "licences", lambda *a: ([], [])), mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
            return pack._green(ctx, self.dir, False, False)

    def with_ids(self, links, aside=None, **k):
        """A check of a project with fixed test ids: TST-0001 fails and has these links, TST-0002 passes."""
        (self.dir / "tests").mkdir(exist_ok=True)
        (self.dir / "tests/a.test.ts").write_text(f"// @test TST-0001 {links}\ntest('TST-0001 adds', f);\n// @test TST-0002 REQ-002\ntest('TST-0002 x', f);\n")
        return self.green([self.case("TST-0001 adds"), self.case("TST-0002 x", "passed")], aside=aside or {}, test_ids=True, design={"test_globs": ["tests/**"]}, **k)

    def test_with_fixed_ids_the_links_decide(self):
        """@relation(SF-LAB-008, SF-BLD-014, SF-TRC-005, scope=function)"""
        parking = {"reqs": ["REQ-001"], "cases": ["TST-0001 adds"], "failing": ["TST-0001 adds"]}
        self.assertEqual(self.with_ids("REQ-001")["parking"], parking)
        self.assertEqual(self.ask(parking), [baseline.PARK, baseline.MORE, baseline.STOP])   # the owner gets the offer
        self.answer(baseline.PARK)
        aside = baseline.set_aside(self.con, "p1")
        g = self.with_ids("REQ-001", aside)
        self.assertTrue(g["all_pass"], g["problems"])
        self.assertEqual([f["name"] for f in g["excused"]], ["TST-0001 adds"])
        for links in ("REQ-001 REQ-002", "REQ-001 WP-01"):   # the name is on the owner's list, its links are not
            g = self.with_ids(links, aside)
            self.assertEqual((g["all_pass"], g["excused"]), (False, []), links)
        self.assertIsNone(self.with_ids("REQ-001 WP-01")["parking"])
        # an unstable case: judged from its record, by the links it had
        for reqs, wps, left in ((["REQ-001"], [], 0), (["REQ-001", "REQ-002"], [], 1), (["REQ-001"], ["WP-01"], 1)):
            self.rec("unstable", {"cases": [{"case": "TST-0001 adds", "reqs": reqs, "wps": wps}]})
            self.assertEqual(len(pack.open_unstable(self.con, "p1")), left, (reqs, wps))
            self.rec("test_suite", {"unstable": [{"case": "TST-0001 adds", "owner": "product", "cause": "a race"}]}, "2-tests")
            self.assertEqual(len(pack.product_defects(self.con, "p1")), left, (reqs, wps))

    def test_an_unstable_case_keeps_its_links(self):
        """@relation(SF-BLD-012, SF-TRC-005, scope=function)"""
        g = self.with_ids("REQ-001 WP-01", unstable=[{"case": "TST-0001 adds", "step": self.step()["name"], "message": ""}])
        self.assertEqual([(x["reqs"], x["wps"]) for x in g["unstable"]], [(["REQ-001"], ["WP-01"])])

    def test_the_check_passes_only_with_the_excused_failure(self):
        """@relation(SF-BLD-014, scope=function)"""
        good = self.case("REQ-002 x", "passed")
        g = self.green([self.case("REQ-001 adds"), good])
        self.assertTrue(g["all_pass"], g["problems"])
        self.assertEqual([f["name"] for f in g["excused"]], ["REQ-001 adds"])
        self.assertEqual([r["req"] for r in g["set_aside"]], ["REQ-001"])
        for why, r in {"nothing set aside": self.green([self.case("REQ-001 adds"), good], aside={}),
                       "another failure": self.green([self.case("REQ-001 adds"), self.case("REQ-002 y"), good]),
                       "crash": self.green([self.case("REQ-001 adds"), good], self.step(rc=2)),
                       "fewer cases than frozen": self.green([self.case("REQ-001 adds"), good], red={"cases": 3}),
                       "skipped": self.green([self.case("REQ-001 adds", "skipped"), good]),
                       "the other requirement has no test": self.green([self.case("REQ-001 adds")])}.items():
            self.assertFalse(r["all_pass"], why)

    def test_what_may_be_offered(self):
        """@relation(SF-LAB-008, SF-BLD-014, scope=function)"""
        good = self.case("REQ-002 x", "passed")
        self.assertEqual(self.green([self.case("REQ-001 adds"), good], aside={})["parking"], self.PARKING)
        for why, r in {"a work package's test fails": self.green([self.case("REQ-001 WP-01 adds"), good], aside={}),
                       "a test without a requirement fails": self.green([self.case("adds"), good], aside={}),
                       "crash": self.green([self.case("REQ-001 adds"), good], self.step(rc=2), aside={}),
                       "too many": self.green([self.case(f"REQ-001 {i}") for i in range(build.BROKEN_RUN)] + [good], aside={})}.items():
            self.assertIsNone(r["parking"], why)

    def ask(self, parking=None):
        self.failing(8, parking=parking or self.PARKING)
        self.hang()
        return self.points()[0]["options"]

    def test_the_answer_sets_aside_and_checks_again(self):
        """@relation(SF-LAB-008, SF-BLD-014, scope=function)"""
        self.assertEqual(self.ask(), [baseline.PARK, baseline.MORE, baseline.STOP])
        self.assertIn("REQ-001 (title REQ-001)", self.points()[0]["question"])
        r = self.answer(baseline.PARK)
        self.assertEqual(r["status"], "applied", r)
        self.assertEqual(self.queued()[0], "green_check")
        self.assertNotIn("implement", self.queued())
        self.assertEqual(pack.must_ids(self.con, "p1"), ["REQ-002"])
        self.assertEqual(baseline.note_for_prompt(self.con, "p1")["requirements"][0]["req"], "REQ-001")

    def test_a_changed_requirement_is_not_set_aside(self):
        """@relation(SF-BLD-014, scope=function)"""
        self.ask()
        self.answer(baseline.PARK)
        self.rec("requirements", {"requirements": [req("REQ-001", statement="something else"), req("REQ-002")]}, "0-requirements")
        self.assertEqual(baseline.aside_ids(self.con, "p1"), set())
        self.assertEqual(pack.must_ids(self.con, "p1"), ["REQ-001", "REQ-002"])

    def test_not_everything_can_be_set_aside(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.assertNotIn(baseline.PARK, self.ask({"reqs": ["REQ-001", "REQ-002"], "cases": [], "failing": []}))

    def test_an_outdated_offer_is_refused(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.ask()
        self.rec("implementation", {"wp_index": "all"})
        self.assertIn("changed since the question", self.answer(baseline.PARK)["why"])

    def test_prompts_without_anything_set_aside_are_the_old_ones(self):
        """@relation(SF-TRC-005, SF-BLD-014, scope=function)"""
        for tt, stage in (("verify", "4-verify"), ("release", "5-release")):
            ask = lambda: pack.build_prompt(self.con, self.proj, {"id": 1, "type": tt, "stage": stage}, {"round": 1})[0]
            self.assertNotIn("set_aside", ask())
        self.ask()
        self.answer(baseline.PARK)
        self.assertIn("requirements_set_aside", ask())
        self.assertIn("README.md and `known_limits`", ask())

    def test_not_offered_on_an_old_check(self):
        """@relation(SF-LAB-008, scope=function)"""
        self.failing(8, parking=self.PARKING)
        self.rec("implementation", {"wp_index": "all"})
        self.hang()
        self.assertNotIn(baseline.PARK, self.points()[0]["options"])

    def test_the_verifier_cannot_defer_a_requirement(self):
        """@relation(SF-BLD-014, scope=function)"""
        self.con.execute("UPDATE projects SET stage='4-verify'")
        self.rec("verification", {"residuals": [], "matrix": [{"req": r, "verdict": "deferred"} for r in ("REQ-001", "REQ-002")]}, "4-verify")
        with mock.patch.object(baseline, "aside_ids", lambda *a: {"REQ-001"}):
            self.assertEqual(pack.gate_checks(self.con, "p1", "4-verify"), ["MUST REQ-002 is deferred"])

    def test_the_papers_name_it(self):
        """@relation(SF-BLD-014, scope=function)"""
        self.ask()
        self.answer(baseline.PARK)
        self.assertEqual(baseline.unnamed(self.con, "p1", "all is well"), ["REQ-001"])
        self.assertEqual(baseline.unnamed(self.con, "p1", "Not met: REQ-001"), [])
        self.assertIn("REQ-001", str(baseline.sections(self.con, "p1")))
        self.con.execute("UPDATE projects SET stage='4-verify'")
        said = lambda tt, out: [x for x in pack.check_output(self.con, self.proj, {"type": tt, "stage": "4-verify", "input": "{}", "id": 1}, dict(
            {"handoff": tt, "residuals": [], "hips": [], "conflicts": [], "files": [], "install_steps": []}, **out), self.dir) if "set aside" in x]
        mat = lambda v: {"matrix": [{"req": "REQ-001", "verdict": v, "method": "test", "evidence": ["x"]}]}
        self.assertTrue(said("verify", mat("not_verified")))
        self.assertFalse(said("verify", mat("deferred")))
        self.assertEqual(len(said("release", {"known_limits": []})), 2)
        (self.dir / "README.md").write_text("Not met: REQ-001\n")
        self.assertFalse(said("release", {"known_limits": ["REQ-001 is not met"]}))


class Return(Case):
    def setUp(self):
        super().setUp()
        self.rec("test_suite", {"unstable": [{"case": "REQ-001 adds", "owner": "test", "cause": "clock"}]}, "2-tests")
        self.rec("implementation", {"wp_index": "all"})
        sha = git(self.dir, "rev-parse", "HEAD")
        green = self.rec("green_check", {"all_pass": True}, run=self.run_row("g", sha))
        ids = {k: self.con.execute("SELECT MAX(id) FROM records WHERE kind=?", (k,)).fetchone()[0] for k in ("charter", "requirements", "design", "test_suite", "implementation", "green_check")}
        git(self.dir, "tag", "B1")
        self.rec("baseline", {"baseline": "B1", "commit": sha, "code": build.commit_hash(self.dir, sha, pack.HASH_SKIP), "check": green, "start": "x",
                              "records": ids, "frozen": [["t.js", "aa", "red suite frozen"]]})
        self.sha, self.count = sha, self.con.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        (self.dir / "a.js").write_text("2\n")
        (self.dir / "new.js").write_text("n\n")
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "worse")
        self.head = git(self.dir, "rev-parse", "HEAD")

    def back(self):
        self.failing(8)
        self.hang()
        return self.answer("return to the last baseline (B1)")

    def test_new_commit_and_new_records(self):
        """@relation(SF-BLD-015, scope=function)"""
        before = [tuple(r) for r in self.con.execute("SELECT id, kind, body FROM records WHERE kind!='interaction_point'")]
        r = self.back()
        self.assertEqual(r["status"], "applied", r)
        self.assertEqual(git(self.dir, "rev-parse", "HEAD~1"), self.head)                       # history goes on
        self.assertEqual(git(self.dir, "rev-parse", "HEAD^{tree}"), git(self.dir, "rev-parse", "B1^{tree}"))
        self.assertEqual((self.dir / "a.js").read_text(), "1\n")
        self.assertFalse((self.dir / "new.js").exists())
        after = [tuple(r) for r in self.con.execute("SELECT id, kind, body FROM records WHERE kind!='interaction_point'")]
        self.assertEqual(after[:len(before)], before)
        self.assertEqual(self.proj["stage"], "4-verify")
        self.assertEqual([tuple(r) for r in self.con.execute("SELECT path, sha256 FROM frozen")], [("t.js", "aa")])
        self.assertEqual(baseline.checks_used(self.con, "p1"), 0)
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE kind='verdict'").fetchone())   # no accept is made up

    def test_what_came_after_the_baseline_is_out_of_force(self):
        """@relation(SF-BLD-015, scope=function)"""
        old = json.loads(self.con.execute("SELECT body FROM records WHERE kind='charter' ORDER BY id DESC").fetchone()[0])["text"]
        kept, base = self.rec("carried", {"conditions": ["early"]}), pack.newest(self.con, "p1", "baseline")[1]
        self.rec("baseline", dict(base, check=base["check"]))   # saved after the first condition
        self.rec("carried", {"conditions": ["about dropped work"]})
        pack.amend_charter(self.con, "p1", "It greets its user.", "owner")
        self.rec("set_aside", {"reqs": [{"req": "REQ-001", "title": "t", "why": "w", "fingerprint": baseline.fingerprint(req("REQ-001"))}], "cases": ["REQ-001 adds"]})
        self.con.execute("INSERT INTO frozen(project, path, sha256, reason, writer, created) VALUES('p1','later.js','bb','red suite frozen','runner',0)")
        self.assertEqual(baseline.aside_ids(self.con, "p1"), {"REQ-001"})
        self.assertEqual(self.back()["status"], "applied")
        self.assertEqual(baseline.aside_ids(self.con, "p1"), set())
        self.assertEqual([tuple(r) for r in self.con.execute("SELECT path, sha256 FROM frozen")], [("t.js", "aa")])
        now = json.loads(self.con.execute("SELECT body FROM records WHERE kind='charter' ORDER BY id DESC").fetchone()[0])
        self.assertTrue(now["text"].startswith(old + "\n\n## Owner decision"))
        self.assertIn("no longer apply:\n- It greets its user.", now["text"])
        self.assertEqual(now["amendments"], [])
        ctx = pack.build_prompt(self.con, self.proj, {"id": 1, "type": "verify", "stage": "4-verify"}, {"round": 1})[0]
        self.assertIn("early", ctx)
        self.assertNotIn("about dropped work", ctx)

    def test_a_moved_or_changed_baseline_is_refused(self):
        """@relation(SF-BLD-015, scope=function)"""
        self.failing(8)
        self.hang()
        with mock.patch.object(build, "commit_hash", lambda *a: "f" * 16):
            r = self.answer("return to the last baseline (B1)")
        self.assertEqual(r["status"], "refused", r)
        self.assertEqual(git(self.dir, "rev-parse", "HEAD"), self.head)
        self.assertTrue(self.points())

    def test_an_unstable_test_of_the_baseline_stays_open(self):
        """@relation(SF-BLD-015, scope=function)"""
        case = {"cases": [{"case": "REQ-002 waits"}]}
        gone = self.rec("unstable", {"cases": [{"case": "REQ-001 adds"}]}, run=self.run_row("u1", self.head))
        self.rec("unstable", case, run=self.run_row("u2", self.sha))
        self.back()
        self.assertEqual(pack.newest(self.con, "p1", "returned")[1]["dropped_unstable"], [gone])
        self.assertEqual([c["case"] for c in pack.open_unstable(self.con, "p1")], ["REQ-002 waits"])
        self.assertEqual(self.proj["stage"], "2-tests")

    def test_an_old_answer_explains_no_later_sighting(self):
        """@relation(SF-BLD-015, scope=function)"""
        self.rec("unstable", {"cases": [{"case": "REQ-001 adds"}]}, run=self.run_row("u2", self.sha))   # B1's suite once said "clock"
        self.back()
        self.assertEqual([c["case"] for c in pack.open_unstable(self.con, "p1")], ["REQ-001 adds"])


class TestIds(Case):
    """The suite is compared with the one the reviewers saw last."""
    SUITE = {1: ("REQ-001", "adds two numbers", "const sum = add(2, 3); assert.equal(sum, 5);"),
             2: ("REQ-002 WP-01", "answers unknown paths", "const reply = await fetch(base + '/nope'); assert.equal(reply.status, 404);"),
             3: ("REQ-002", "keeps its data", "write('list.json'); restart(server); assert.deepEqual(read('list.json'), wanted);")}

    def write(self, suite):
        (self.dir / "tests").mkdir(exist_ok=True)
        (self.dir / "tests/a.test.ts").write_text("".join(f"// @test TST-{i:04} {links}\ntest('TST-{i:04} {name}', async () => {{ {code} }});\n" for i, (links, name, code) in suite.items()))

    def changes(self, suite):
        self.write(self.SUITE)
        old = build.suite_tests(build.worktree_files(self.dir, ["tests/**"]))
        self.write(suite)
        return build.id_changes(old, build.suite_tests(build.worktree_files(self.dir, ["tests/**"])))

    def test_what_is_reported(self):
        """@relation(SF-TRC-005, scope=function)"""
        S, x = self.SUITE, "for (const day of month) expect(render(day)).toContain(title);"
        self.assertEqual(self.changes(S), [])
        self.assertEqual(self.changes({**S, 4: ("REQ-001", "another", x)}), [])
        self.assertEqual(self.changes({**S, 1: ("REQ-001 WP-01", "adds two whole numbers", "const sum = add(2, 4); assert.equal(sum, 6);")}), [])   # corrected
        self.assertEqual(self.changes({1: S[1], 3: S[3]}), ["TST-0002 is gone"])
        self.assertEqual(self.changes({**S, 2: ("REQ-002", *S[2][1:])}), ["TST-0002 lost its link to WP-01"])
        self.assertEqual(self.changes({**S, 3: ("REQ-001", *S[3][1:])}), ["TST-0003 lost its link to REQ-002: no earlier link is left"])
        self.assertEqual(self.changes({**S, 1: ("REQ-001", "shows a month", x)}), ["TST-0001 has another text: hardly a word of the earlier test is left"])
        self.assertEqual(self.changes({1: ("REQ-001", *S[2][1:]), 2: ("REQ-002 WP-01", *S[1][1:]), 3: S[3]}),
                         ["TST-0001 now names the test that was TST-0002", "TST-0002 now names the test that was TST-0001"])

    def test_the_check_reports_and_does_not_forbid(self):
        """@relation(SF-TRC-005, scope=function)"""
        from factory.core import db
        db.event(self.con, "test_ids", "p1")
        self.con.execute("UPDATE projects SET stage='2-tests'")
        self.rec("design", {"work_packages": [], "deferred": [], "test_globs": ["tests/**"]}, "1-design")
        self.write(self.SUITE)
        git(self.dir, "add", "-A")
        git(self.dir, "commit", "-qm", "suite")
        seen = self.rec("red_check", {"all_pass": True}, "2-tests", self.run_row("s", git(self.dir, "rev-parse", "HEAD")))
        self.rec("red_check", {"all_pass": False}, "2-tests", self.run_row("t", "0" * 40))   # no reviewer saw this one
        self.write({1: self.SUITE[1], 3: self.SUITE[3]})
        task = {"id": 1, "type": "red_check", "stage": "2-tests"}

        def red():
            with mock.patch.object(build, "load_manifest", lambda wt: {"tests": []}), mock.patch.object(build, "install", lambda *a: []), \
                    mock.patch.object(build, "run_group", lambda *a, **k: []), mock.patch.object(pack.trace, "compose", lambda *a, **k: []):
                return pack.red_check_task(pack.runner_context(self.con, self.proj, task, {}), self.dir)
        out = red()
        self.assertEqual(out["id_changes"], ["TST-0002 is gone"])
        self.assertNotIn("TST-0002", str(out["problems"]))
        self.rec("red_check", {"all_pass": True, "restored": {"baseline": "B1", "record": seen}}, "2-tests")   # after a return
        self.assertEqual(red()["id_changes"], ["TST-0002 is gone"])
        self.rec("red_check", out, "2-tests")
        for tt in ("tests", "review_primed", "review_unprimed", "adjudicator"):
            ctx = pack.build_prompt(self.con, self.proj, {"id": 1, "type": tt, "stage": "2-tests"}, {"round": 2})[0]
            self.assertIn('"test_id_changes"', ctx, tt)
            self.assertIn("TST-0002 is gone", ctx, tt)


class Lifecycle(unittest.TestCase):
    """Set aside, baseline, release; then an amendment that never works, and the return to B1."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="factory-sw-hang-", dir=BASE))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_"))}
        env.update(FACTORY_STATE=str(cls.tmp / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0",
                   PATH=f"{HERE / 'fake_claude_sw'}:{env['PATH']}")
        cls.proc = subprocess.run([sys.executable, "-W", "ignore", str(HERE / "sw_hang_driver.py"), str(cls.tmp)], env=env,
                                  capture_output=True, text=True, timeout=3000)
        cls.con = sqlite3.connect(cls.tmp / "state" / "ledger.sqlite")
        cls.con.row_factory = sqlite3.Row

    def body(self, kind, n=0):
        return json.loads(self.con.execute("SELECT body FROM records WHERE project='labT-s01' AND kind=? ORDER BY id", (kind,)).fetchall()[n]["body"])

    def test_released_twice(self):
        """@relation(SF-LAB-008, SF-BLD-014, SF-BLD-015, scope=function)"""
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr[-3000:])
        self.assertEqual(self.con.execute("SELECT stage FROM projects WHERE id='labT-s01'").fetchone()[0], "reported")
        kinds = [r[0] for r in self.con.execute("SELECT kind FROM events WHERE project='labT-s01' AND kind IN ('hang','hang_answered','baseline','returned') ORDER BY id")]
        self.assertEqual(kinds, ["hang", "hang_answered", "baseline", "hang", "hang_answered", "returned"])
        idle = [r[0] for r in self.con.execute("SELECT id FROM records WHERE kind='interaction_point' AND json_extract(body,'$.action') LIKE 'idle:%'")]
        self.assertEqual(idle, [])   # one question about one standstill
        for n in (0, -1):
            self.assertEqual([r["req"] for r in self.body("release_check", n)["set_aside"]], ["REQ-003"])
        repo_ = self.tmp / "state" / "projects" / "labT-s01"
        self.assertIn("REQ-003", (repo_ / "README.md").read_text())
        self.assertNotIn("REQ-004", str(pack.newest(self.con, "labT-s01", "requirements")[1]))

    def test_the_start_command_starts_the_archive(self):
        """@relation(SF-BLD-013, scope=function)"""
        b, d = self.body("baseline"), tempfile.mkdtemp(dir=self.tmp)
        p = subprocess.Popen(["sh", "-c", b["start"]], cwd=d, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                try:
                    got = urllib.request.urlopen(f"http://127.0.0.1:{build.SMOKE_PORT}/add?a=2&b=3", timeout=2).read()
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                self.fail("the service did not start")
            self.assertEqual(got.strip(), b"5")
        finally:
            os.killpg(p.pid, signal.SIGTERM)
            p.wait()


if __name__ == "__main__":
    unittest.main()
