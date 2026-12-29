"""Questions to the owner: every one has choices that act, a recommendation or an honest none, and says what waits.

Run: python3 -m unittest tests.test_questions  (from the repo root)
"""
import json, os, re, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-qu-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory.core import dashboard, db, digest, lifecycle, owner_actions, points, runner, views  # noqa: E402
from factory.packs.experiment import pack as xpack  # noqa: E402
from factory.packs.research import pack  # noqa: E402

OWNER = "owner, relayed by claude from the chat"
CARD = {"happened": "The gate failed.", "question": "Close it or amend it?", "blocks": "Stage 5.", "recommendation": "close it", "reason": "The rule was fixed first.",
        "if_nothing": "The project waits.", "options": [{"choice": "close it", "effect": "A null report.", "then": "plan_again"},
                                                        {"choice": "amend the gate", "effect": "Stages 3 to 5 again.", "then": "back_to_design"},
                                                        {"choice": "end the project", "effect": "No report.", "then": "stop"}]}


class Questions(unittest.TestCase):
    n = 0

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def make(self, stage="5-analysis", kind="project", mode="exploratory", pack_name="research"):
        Questions.n += 1
        pid = f"qu{Questions.n}"
        repo = TMP / pid
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,?,?,?,?)",
                         (pid, pack_name, pid, pid, stage, mode, str(repo), time.time(), kind))
        return pid

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def task(self, pid, tt="critic", status="queued", reason=None):
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,?,?,?)",
                               (pid, tt, self.proj(pid)["stage"], "{}", status, time.time())).lastrowid
        run = f"r-{pid}-{tid}"
        self.con.execute("INSERT INTO runs(id, task, role, started, outcome, reason) VALUES(?,?,?,?,?,?)", (run, tid, "x", time.time(), "failed", reason))
        return self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone(), run

    def point(self, pid):
        r = pack.records(self.con, pid, "interaction_point")[-1]
        return r, json.loads(r["body"])

    def answer(self, rec, choice, note="", writer=OWNER):
        return owner_actions.answer(self.con, runner.pack_for(self.proj(rec["project"]), pack), rec["id"], choice, writer, "test", note)

    def held(self, tt="critic", fclass="check", **kw):
        pid = self.make(**kw)
        t, run = self.task(pid, tt, reason="output is wrong")
        for _ in range(3):
            t = self.con.execute("SELECT * FROM tasks WHERE id=?", (t["id"],)).fetchone()
            if t["status"] == "queued":
                runner.settle_failure(self.con, t, fclass, "output is wrong", run, pack)
        return pid, t["id"], *self.point(pid)

    def status(self, tid):
        return self.con.execute("SELECT status FROM tasks WHERE id=?", (tid,)).fetchone()[0]

    # ---- the form ----
    def test_only_one_place_writes_a_question(self):
        # the software pack keeps its own memo (class, importance, evidence, options), which the judge panel reads (core/hips.py)
        raw = [str(f) for f in (ROOT / "factory").rglob("*.py") if f.name != "points.py" and f.parent.name != "software" and re.search(r'INSERT INTO records[^;]{0,200}?"interaction_point"', f.read_text(), re.S)]
        self.assertEqual(raw, [])

    def test_every_fixed_question_is_complete(self):
        seen = []

        def check(pid):
            b = self.point(pid)[1]
            self.assertEqual(points.problems(b), [], b)
            seen.append(b.get("action", "").split(":")[0])
        for fclass in ("check", "budget", "policy", "infra"):
            for tt in ("critic", "lab_head"):
                pid = self.make(); t, run = self.task(pid, tt)
                points.hold(self.con, pack, t, "why", run, fclass); check(pid)
        for kw, confirm in (({"merged": True}, False), ({}, True)):
            pid = self.make(); t, run = self.task(pid)
            if confirm:
                self.mount(pid, run)
            points.hold(self.con, pack, t, "why", run, "infra", **kw); check(pid)
        pid = self.make(); points.disk(self.con, self.task(pid)[0], 1, 2, "/x"); check(pid)
        pid = self.make("0-question"); lifecycle.step(self.con, pack, pid); check(pid)
        for st in ("5-analysis", "9-paper-review"):
            pid = self.make(st)
            for k in range(6):
                self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,'verdict',?,?,'runner',?)",
                                 (pid, st, json.dumps({"verdict": "REVISE", "findings": [{"severity": "major"}] * (6 - k)}), time.time()))
            pack.revise_limit(self.con, self.proj(pid), {"stage": st}, None); check(pid)
            self.assertEqual(self.point(pid)[1]["recommendation"], "allow 6 more rounds")   # 6 serious findings fell to 1
        pid = self.make(); pack.round_limit_point(self.con, self.proj(pid), "5-analysis", None, 5, "More.", {}); check(pid)
        pid = self.make(); t, run = self.task(pid, "run_script")
        with mock.patch.object(pack, "primary_key", return_value="a"):
            pack.on_check_failure(self.con, self.proj(pid), t, "NotEstimablePrimary: a", run); check(pid)
        pid = self.make()
        with mock.patch.multiple(pack, primary_key=lambda *a: "a", current_tags=lambda *a: ({"id": 1}, "r1", {}), main_tags=lambda *a: (0, {"a": "mismatch"}, [])):
            pack.write_tags(self.con, pid, "5-analysis", None, time.time()); check(pid)
        lab = self.make("0-question", "lab"); t, run = self.task(lab, "lab_head")
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,'card','0-question',?,'runner',0)",
                         (lab, json.dumps({"id": "T01", "mode": "confirmatory"})))
        pack.ingest(self.con, self.proj(lab), t, run, {"handoff": "h", "shortlist": [{"card": "T01", "reason": "r", "ready_for_owner": True}], "exploratory_approved": [], "status": "done"})
        check(lab)
        pid = self.make("4-access", mode="confirmatory"); t, run = self.task(pid, "access")
        pack.ingest(self.con, self.proj(pid), t, run, {"handoff": "h", "grants": [{"part": "confirm", "key": "nope"}]}); check(pid)
        self.assertIn("access task queued", self.answer(self.point(pid)[0], "try the release again")["effect"])
        pid = self.make("audit", "meta"); t, run = self.task(pid, "meta_audit")
        pack.ingest(self.con, self.proj(pid), t, run, {"handoff": "h", "proposal_file": "p", "issues": [], "changes": [{"loosens": True}], "not_recommended": [], "metrics": []}); check(pid)
        pid = self.make("experiment", "experiment", pack_name="experiment"); t, _ = self.task(pid, "trial")
        t = dict(t, input=json.dumps({"design_id": "d", "cell_id": "c"}))
        with mock.patch.multiple(xpack, load_design=lambda *a: ({"id": "d", "stop": {"infra_rate": .1}}, 0, []), ceiling=lambda *a: 5, trial_runs=lambda *a: [{"failure_class": "infra"}]):
            with mock.patch.object(xpack, "spent", return_value=9):
                xpack.after_run(self.con, self.proj(pid), t, None)
            for r in pack.records(self.con, pid, "interaction_point"):
                self.assertEqual(points.problems(json.loads(r["body"])), []); seen.append(json.loads(r["body"])["action"].split(":")[0])
        self.assertLessEqual({"task_hold", "disk_floor", "idle", "revise_limit", "round_limit", "not_estimable_primary", "carried_primary",
                              "pick_candidate", "confirm_release", "spend_stop", "infra_stop"}, set(seen))

    def test_a_mismatch_on_the_confirmation_part(self):
        pid = self.make("7-verification", mode="confirmatory"); t, run = self.task(pid, "run_rederive")
        with mock.patch.object(pack, "write_tags"):
            pack.ingest(self.con, self.proj(pid), t, run, {"handoff": "h", "mounts": [], "confirm": True, "comparison": [], "all_pass": False, "result_run": "r"})
        rec, b = self.point(pid)
        self.assertEqual(points.problems(b), [])
        self.answer(rec, "pause the project")
        self.assertEqual(self.proj(pid)["status"], "paused")

    # ---- a held task ----
    def test_the_choices_of_a_held_task_act(self):
        pid, tid, rec, b = self.held()
        self.assertEqual((b["options"], b["recommendation"]), ([points.RUN, points.ASK, points.CANCEL, points.STOP], points.ASK))
        self.assertTrue(b["question"].startswith(f"Task {tid} (critic) is on hold: "))   # the control plane reads the task id here
        self.answer(rec, points.RUN)
        t = self.con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        self.assertEqual((t["status"], t["check_retries"]), ("queued", 0))
        pid, tid, rec, _ = self.held()
        self.answer(rec, points.CANCEL)
        self.assertEqual((self.status(tid), self.proj(pid)["status"]), ("cancelled", "active"))
        pid, tid, rec, _ = self.held()
        self.answer(rec, points.STOP)
        self.assertEqual((self.status(tid), self.proj(pid)["status"]), ("cancelled", "stopped"))
        for tt, after in (("critic", "held_task"), ("run_script", "same_error")):
            pid, tid, rec, _ = self.held(tt)
            self.answer(rec, points.ASK)
            q = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued'", (pid,)).fetchall()
            self.assertEqual([r["type"] for r in q], ["lab_head"])
            inp = json.loads(q[0]["input"])
            self.assertEqual((inp["after"], (inp.get("problem") or inp.get("held_task"))["text"]), (after, "output is wrong"))

    def test_a_settled_task_is_left_alone(self):
        pid, tid, rec, _ = self.held()
        self.con.execute("UPDATE tasks SET status='done' WHERE id=?", (tid,))
        self.assertIn("nothing changed", self.answer(rec, points.STOP)["effect"])
        self.assertEqual((self.status(tid), self.proj(pid)["status"]), ("done", "active"))

    def test_a_commit_on_main_is_requeued_only_from_the_terminal(self):
        pid = self.make(); t, run = self.task(pid, status="hold")
        rec = self.con.execute("SELECT * FROM records WHERE id=?", (points.hold(self.con, None, t, "x", run, "infra", merged=True),)).fetchone()
        with mock.patch.dict(os.environ, {"FACTORY_CHANNEL": "web"}):
            self.assertEqual(self.answer(rec, points.RUN)["status"], "refused")
        self.assertEqual((self.status(t["id"]), json.loads(self.point(pid)[0]["body"]).get("status")), ("hold", None))   # still open
        self.assertEqual(self.answer(rec, points.RUN)["status"], "applied")

    def test_no_second_run_on_the_confirmation_part(self):
        pid = self.make(mode="confirmatory"); t, run = self.task(pid, "run_script", "hold")
        self.mount(pid, run)
        points.hold(self.con, pack, t, "x", run, "check")
        self.assertEqual(self.point(pid)[1]["options"], [points.CANCEL, points.STOP])

    def mount(self, pid, run):
        self.con.execute("INSERT INTO data_access(dataset, project, run, kind, part, created) VALUES('d',?,?,'mount','confirm',?)", (pid, run, time.time()))

    def test_no_path_offers_a_second_confirmatory_run(self):
        def fresh():
            pid = self.make(mode="confirmatory"); t, run = self.task(pid, "run_script", "running")
            self.mount(pid, run)
            return pid, t, run

        def check(pid, tid, merged):
            rec, b = self.point(pid)
            self.assertEqual((b["options"], b["recommendation"], b["merged"]), ([points.CANCEL, points.STOP], "", merged))
            old = {**b, "options": [points.RUN, *b["options"]]}   # a question from before this rule still offers it
            self.con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(old), rec["id"]))
            got = self.answer(rec, points.RUN)
            self.assertEqual((got["status"], self.status(tid)), ("refused", "hold"))
            self.assertIn("used once", got["why"])
        for merged in (False, True):   # the reaper
            pid, t, run = fresh()
            self.con.execute("UPDATE tasks SET infra_retries=5, lease_pid=999999, lease_deadline=0 WHERE id=?", (t["id"],))
            self.con.execute("UPDATE runs SET outcome=NULL WHERE id=?", (run,))
            with mock.patch.object(runner, "run_reached_main", return_value=merged):
                runner._reap_one(self.con, t["id"], time.time())
            check(pid, t["id"], merged)
        for merged in (False, True):   # an exception inside the run
            pid, t, run = fresh()
            self.con.execute("UPDATE tasks SET status='queued', infra_retries=5 WHERE id=?", (t["id"],))
            self.con.execute("UPDATE runs SET ended=NULL WHERE id=?", (run,))
            with mock.patch.object(runner, "run_reached_main", return_value=merged), mock.patch.object(runner, "run_task", side_effect=OSError("x")), \
                    mock.patch.object(runner, "tick"):
                runner.work(self.con, pack, 1, pid)
            check(pid, t["id"], merged)

    # ---- a project that is not active ----
    def test_a_project_that_ended_starts_nothing(self):
        for ended in points.ENDED:
            pid = self.make(); t, run = self.task(pid, status="hold")
            self.con.execute("UPDATE projects SET status=? WHERE id=?", (ended, pid))
            points.hold(self.con, pack, t, "x", run, "infra")
            rec, b = self.point(pid)
            self.assertEqual((points.problems(b), b["options"], b["recommendation"]), ([], [points.CANCEL, points.KEEP], points.CANCEL))
            self.assertIn("stays on hold", self.answer(rec, points.KEEP)["effect"])
            self.assertEqual(self.status(t["id"]), "hold")
            pid, tid, rec, _ = self.held()   # asked while the project was active
            self.con.execute("UPDATE projects SET status=? WHERE id=?", (ended, pid))
            for c in (points.RUN, points.ASK):
                self.assertIn(f"the project is {ended}", self.answer(rec, c)["why"])
            self.assertEqual(self.status(tid), "hold")
            self.answer(rec, points.STOP)
            self.assertEqual((self.status(tid), self.proj(pid)["status"]), ("cancelled", ended))   # a stop does not rewrite how it ended

    def test_a_project_that_waits_says_when_the_task_starts(self):
        for status, how in (("waiting", "other open question"), ("paused", "resume`"), ("paused_limit", "`factory resume`"), ("paused_infra", "other open question")):
            for c in (points.RUN, points.ASK):
                pid = self.make(); t, run = self.task(pid, status="hold")
                self.con.execute("UPDATE projects SET status=? WHERE id=?", (status, pid))
                points.hold(self.con, pack, t, "x", run, "infra")
                rec, b = self.point(pid)
                for text in (b["effects"][c], self.answer(rec, c)["effect"]):
                    self.assertIn(f"does not start yet: the project is {status}", text)
                    self.assertIn(how, text)
        pid, _, rec, b = self.held()
        self.assertNotIn("not start", b["effects"][points.RUN] + self.answer(rec, points.RUN)["effect"])
        pid = self.make("0-question"); lifecycle.step(self.con, pack, pid)
        self.con.execute("UPDATE projects SET status='paused' WHERE id=?", (pid,))
        rec, b = self.point(pid)
        self.assertIn("does not start yet", self.answer(rec, next(o for o in b["options"] if o.startswith("queue")))["effect"])

    def test_an_old_question_without_choices_stays_answerable(self):
        pid = self.make(); t, _ = self.task(pid, status="hold")
        rid = points.add(self.con, pid, "5-analysis", {"type": "conflict", "blocking": True, "raised_by": "runner", "question": f"Task {t['id']} (critic) is on hold: x"})
        self.assertNotIn("reason", next(p for p in views.points(self.con, pack)["points"] if p["record"] == rid))
        self.assertEqual(self.answer(self.con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone(), "other", "fixed by hand")["status"], "applied")
        self.assertEqual(self.status(t["id"]), "hold")

    def test_the_low_disk_is_not_asked_again_at_once(self):
        pid = self.make(); t, _ = self.task(pid, "run_script")
        for r in self.con.execute("SELECT * FROM records WHERE body LIKE '%disk_floor%'").fetchall():   # of the other tests
            self.con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps({**json.loads(r["body"]), "status": "applied"}), r["id"]))
        points.disk(self.con, t, 1, 2, "/x")
        rec = self.point(pid)[0]
        self.assertTrue(points.disk_asked(self.con))
        self.answer(rec, points.DISK_WAIT)
        self.assertTrue(points.disk_asked(self.con))
        with mock.patch.object(points, "DISK_AGAIN", 0):
            self.assertFalse(points.disk_asked(self.con))

    def test_change_the_plan_changes_the_plan(self):
        pid = self.make(); t, run = self.task(pid, "run_script", "hold")
        with mock.patch.object(pack, "primary_key", return_value="a"):
            pack.on_check_failure(self.con, self.proj(pid), t, "NotEstimablePrimary: a", run)
        runner.settle_failure(self.con, dict(t, check_retries=2), "check", "x", run, pack)
        self.assertEqual(len(pack.records(self.con, pid, "interaction_point")), 1)   # one question about one event, not two
        self.assertIn("sent back to 3-design", self.answer(self.point(pid)[0], "change the plan")["effect"])
        self.assertEqual((self.proj(pid)["stage"], self.status(t["id"])), ("3-design", "cancelled"))

    def not_estimable(self):
        pid = self.make(); t, run = self.task(pid, "run_script", "hold")
        with mock.patch.object(pack, "primary_key", return_value="a"):
            pack.on_check_failure(self.con, self.proj(pid), t, "NotEstimablePrimary: a", run)
        return pid, t["id"], self.point(pid)[0]

    def test_an_outdated_not_estimable_question_closes(self):
        def later(pid, tid):
            self.con.execute("UPDATE projects SET stage='6-claims' WHERE id=?", (pid,))

        def passed(pid, tid):
            _, run = self.task(pid, "run_script", "done")
            self.con.execute("UPDATE runs SET outcome='passed' WHERE id=?", (run,))

        def done(pid, tid):
            self.con.execute("UPDATE tasks SET status='done' WHERE id=?", (tid,))

        def dropped(pid, tid):
            self.con.execute("UPDATE projects SET status='dropped' WHERE id=?", (pid,))
        for make in (later, passed, done, dropped):
            for choice in ("change the plan", "other: it is solved"):
                for task_field in (True, False):   # False: a point from before 2026-12-28
                    pid, tid, rec = self.not_estimable()
                    if not task_field:
                        self.con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps({k: v for k, v in json.loads(rec["body"]).items() if k != "task"}), rec["id"]))
                    make(pid, tid)
                    before = (self.proj(pid)["stage"], self.proj(pid)["status"], self.status(tid))
                    self.assertIn("outdated", self.answer(rec, choice)["effect"], make.__name__)
                    self.assertEqual((self.proj(pid)["stage"], self.proj(pid)["status"], self.status(tid)), before)
                    rows = pack.records(self.con, pid, "interaction_point")
                    self.assertEqual((len(rows), json.loads(rows[0]["body"])["status"]), (1, "applied"))   # not raised again
        pid, tid, rec = self.not_estimable(); later(pid, tid)
        self.answer(rec, "stop the project")
        self.assertEqual(self.proj(pid)["status"], "stopped")

    def test_an_outdated_question_is_seen_by_the_records_not_the_time(self):
        pid, tid, rec = self.not_estimable()      # (a) the script passed, and only then a note raised the question again
        _, run = self.task(pid, "run_script", "done")
        self.answer(rec, "other: let me think")
        self.con.execute("UPDATE runs SET outcome='passed' WHERE id=?", (run,))
        again = self.point(pid)[0] if len(pack.records(self.con, pid, "interaction_point")) > 1 else None
        self.assertIsNotNone(again)
        self.assertIn("has passed since", self.answer(again, "change the plan")["effect"])
        self.assertEqual(self.proj(pid)["stage"], "5-analysis")
        for how in ("event", "plan"):             # (b) through design and back to stage 5, also for a question raised again
            for raised in (False, True):
                pid, tid, rec = self.not_estimable()
                if how == "event":
                    db.event(self.con, "advanced", pid, frm="5-analysis", to="3-design")
                    db.event(self.con, "advanced", pid, frm="4-access", to="5-analysis")
                else:
                    self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,'plan','3-design','{}','runner',0)", (pid,))
                if raised:
                    pack.raise_again(self.con, rec, json.loads(rec["body"]), "note")
                    rec = self.point(pid)[0]
                self.assertIn("come back", self.answer(rec, "change the plan")["effect"])
                self.assertEqual((self.proj(pid)["stage"], self.status(tid)), ("5-analysis", "hold"))
        pid, tid, rec = self.not_estimable()      # entered stage 5 before the question, and a note alone changes nothing
        self.answer(rec, "other: let me think")
        self.assertIn("sent back to 3-design", self.answer(self.point(pid)[0], "change the plan")["effect"])

    def test_a_free_note_is_never_a_choice(self):
        ask = {"carried_primary:r": ["carry it as a tag", "stop the project"], "not_estimable_primary:r": ["change the plan", "stop the project"],
               "revise_limit:9-paper-review": ["allow 6 more rounds", pack.BACK_TO_ANALYSIS, "stop the project"], "idle:5-analysis": ["queue a lab head round", "stop the project"],
               "confirm_release:r": ["try the release again", "pause the project", "stop the project"], "round_limit": ["allow 5 more rounds", "stop here"],
               "lab_head_wait": ["continue with the planned tasks", pack.BACK_TO_DESIGN, "stop the lab loop"]}
        for action, opts in ask.items():
            for note in ["stop asking, this is solved", "stop the project", *(o + " is what I would never do" for o in opts), "allow me a day", "queue it later", "carry on", "change nothing"]:
                pid = self.make()
                self.con.execute("UPDATE projects SET status='waiting' WHERE id=?", (pid,))
                rid = points.add(self.con, pid, "5-analysis", {"action": action, "question": "q", "happened": "h", "options": opts})
                rec = self.con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
                self.assertIn("raised again", self.answer(rec, "other: " + note)["effect"], (action, note))
                self.assertEqual((self.proj(pid)["status"], self.proj(pid)["stage"]), ("waiting", "5-analysis"))
                self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project=?", (pid,)).fetchone()[0], 0)
        pid = self.make("experiment", "experiment", pack_name="experiment")
        rid = points.add(self.con, pid, "experiment", {"action": "infra_stop:d", "design_id": "d", "question": "q", "options": ["resume", "stop"]})
        rec = self.con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
        with self.assertRaises(ValueError):
            self.answer(rec, "other: stop")
        self.assertIn("stopped", self.answer(rec, "stop")["effect"])

    def test_a_refused_change_puts_the_hold_back(self):
        pid, tid, rec = self.not_estimable()
        self.assertIn("refused: only the owner", self.answer(rec, "change the plan", writer="claude")["effect"])
        self.assertEqual((self.proj(pid)["stage"], self.status(tid)), ("5-analysis", "hold"))
        self.assertIsNone(self.point(pid)[1].get("status"))   # asked again

    # ---- the lab head's question ----
    def head(self, card, stage="5-analysis", kind="project", tasks=()):
        pid = self.make(stage, kind); t, run = self.task(pid, "lab_head", "done")
        out = {"handoff": "h", "shortlist": [], "exploratory_approved": [], "status": "waiting_for_owner", "next_tasks": [{"type": x, "reason": "r"} for x in tasks]}
        out |= {"owner_question": card} if card is not None else {}
        with mock.patch("factory.core.sandbox.git_text", return_value=""):
            p = pack.check_output(self.con, self.proj(pid), t, out, str(TMP))
        if not p:
            pack.plan_next(self.con, self.proj(pid), t, run, out)
        return pid, p

    def test_an_incomplete_question_is_refused(self):
        opt = CARD["options"]
        for bad, say in ((None, "needs owner_question"), ("Which?", "needs owner_question"), ({**CARD, "reason": " "}, "reason is empty"),
                         ({**CARD, "blocks": ""}, "blocks is empty"), ({**CARD, "if_nothing": ""}, "if_nothing is empty"), ({**CARD, "happened": ""}, "happened is empty"),
                         ({**CARD, "recommendation": "something else"}, "not one of the choices"), ({**CARD, "options": opt[:1]}, "two to four"),
                         ({**CARD, "options": opt * 2}, "two to four"), ({**CARD, "options": [opt[0], opt[0]]}, "its own text"),
                         ({**CARD, "options": [*opt[:2], {"choice": "other data", "effect": "x", "then": "stop"}]}, "'other'"),
                         ({**CARD, "options": [*opt[:2], {"choice": "more", "effect": "", "then": "stop"}]}, "what happens then"),
                         ({**CARD, "options": [*opt[:2], {"choice": "more", "effect": "x", "then": "buy_data"}]}, "is not one of planned_tasks"),
                         ({**CARD, "options": [*opt[:2], {"choice": "more", "effect": "x", "then": "planned_tasks"}]}, "next_tasks has none")):
            p = self.head(bad)[1]
            self.assertTrue([x for x in p if say in x], (say, p))
        self.assertTrue([x for x in self.head(CARD, "2-data")[1] if "back to design" in x])
        self.assertEqual(self.head({**CARD, "recommendation": ""})[1], [])   # an honest "no recommendation" passes

    def test_each_choice_of_the_lab_head_does_what_it_says(self):
        pid, p = self.head(CARD)
        self.assertEqual(p, [])
        rec, b = self.point(pid)
        self.assertEqual((points.problems(b), b["options"], b["recommendation"]), ([], ["close it", "amend the gate", "end the project"], "close it"))
        self.answer(rec, "close it", "say why in the report")
        q = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued'", (pid,)).fetchall()
        self.assertEqual([r["type"] for r in q], ["lab_head"])
        inp = json.loads(q[0]["input"])
        self.assertEqual((inp["after"], inp["owner_answer"]["answer"], inp["owner_answer"]["note"]), ("owner_answer", "close it", "say why in the report"))
        self.assertEqual(self.proj(pid)["status"], "active")
        pid = self.head(CARD)[0]
        self.answer(self.point(pid)[0], "amend the gate")
        self.assertEqual(self.proj(pid)["stage"], "3-design")
        self.assertIn("amend the gate", self.con.execute("SELECT input FROM tasks WHERE project=? AND status='queued'", (pid,)).fetchone()[0])
        pid = self.head(CARD)[0]
        self.answer(self.point(pid)[0], "end the project")
        self.assertEqual(self.proj(pid)["status"], "stopped")
        run = {**CARD, "recommendation": "", "options": [{"choice": "do it", "effect": "x", "then": "planned_tasks"}, CARD["options"][2]]}
        pid, p = self.head(run, tasks=["analysis_script", "run_script"])
        self.assertEqual(p, [])
        self.answer(self.point(pid)[0], "do it")
        self.assertEqual([r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,))],
                         ["analysis_script", "run_script", "lab_head"])

    def test_no_new_round_where_the_stage_has_none(self):
        card = {**CARD, "options": [CARD["options"][0], CARD["options"][2]]}
        self.assertTrue([x for x in self.head(card, "11-after")[1] if "11-after has none" in x])
        self.assertEqual(self.head(card, "6-claims")[1], [])
        pid = self.make("11-after"); t, run = self.task(pid, "lab_head", "done")   # a question from before this rule
        for opts in (["close it", "end the project"], ["continue with the planned tasks", "stop the lab loop"]):
            rid = points.add(self.con, pid, "11-after", {"action": "lab_head_wait", "question": "q", "options": opts, "effects": {},
                                                         "then": {"close it": "plan_again", "end the project": "stop"}}, run)
            self.con.execute("UPDATE projects SET status='active' WHERE id=?", (pid,))   # an ended project takes no answer at all
            rec = self.con.execute("SELECT * FROM records WHERE id=?", (rid,)).fetchone()
            got = self.answer(rec, opts[0])
            self.assertEqual(got["status"], "refused")
            self.assertIn("11-after has no such round", got["why"])
            self.assertEqual(self.answer(rec, opts[1])["status"], "applied")   # still open for the other choice

    def test_the_owner_answer_survives_the_round_limit(self):
        pid = self.head(CARD)[0]
        with mock.patch.object(pack, "lab_head_rounds", return_value=(9, 5)):
            self.assertIn("round limit", self.answer(self.point(pid)[0], "close it", "say why")["effect"])
        rec, b = self.point(pid)
        self.answer(rec, b["options"][0])
        q = self.con.execute("SELECT type, input FROM tasks WHERE project=? AND status='queued'", (pid,)).fetchall()
        self.assertEqual([r["type"] for r in q], ["lab_head"])
        inp = json.loads(q[0]["input"])
        self.assertEqual((inp["after"], inp["owner_answer"]), ("owner_answer", {"question": "The gate failed. Close it or amend it?", "answer": "close it", "note": "say why"}))

    def test_a_dropped_project_offers_no_reopening(self):
        pid = self.make("1-novelty"); t, run = self.task(pid, "lab_head", "done")
        pack.plan_next(self.con, self.proj(pid), t, run, {"handoff": "h", "status": "drop", "next_tasks": []})
        rec, b = self.point(pid)
        self.assertEqual((b["action"], b["options"]), ("dropped", ["noted"]))
        self.assertEqual(self.answer(rec, "Reopen")["status"], "refused")
        self.answer(rec, "noted")
        self.assertEqual(self.proj(pid)["status"], "dropped")

    # ---- where the owner reads it ----
    def test_the_views_and_the_digest_carry_the_new_fields(self):
        pid, _, rec, b = self.held()
        v = next(p for p in views.points(self.con, pack)["points"] if p["record"] == rec["id"])
        self.assertEqual({k: v[k] for k in points.FIELDS}, {k: b[k] for k in points.FIELDS})
        text = digest.write(self.con, pack, state=TMP).read_text()
        self.assertIn(f"Recommendation: {points.ASK}. {b['reason']}", text)
        self.assertIn("If you do nothing: The task stays on hold", text)


if __name__ == "__main__":
    unittest.main()
