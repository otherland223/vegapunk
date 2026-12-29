"""What reviews broke in the projects with several teams (core/missions.py), each as one test. Two small teams, a fake claude, a temporary HOME."""
import contextlib
import json
import os
import signal
import sqlite3
import subprocess
import time
import unittest
from pathlib import Path

if __package__:
    from tests.project_kit import NEW, OWNER, ROOT, Home, answer, home
else:
    from project_kit import NEW, OWNER, ROOT, Home, answer, home

SECOND = [x if x != "p07" else "p08" for x in NEW]


class Kit(unittest.TestCase):
    def edit(self, h, team, *pairs):
        f = h.path / "factory/packs" / team / "pack.py"
        s = f.read_text()
        for a, b in pairs:
            self.assertIn(a, s)
            s = s.replace(a, b)
        f.write_text(s)

    def cards(self, h, team, n, side_by_side=1):
        self.edit(h, team, ('return [("T1", "exploratory", "the order of the owner", None)]', f'return [(f"T{{i}}", "exploratory", "o", None) for i in range(1, {n + 1})]'),
                  ("FIRST_STAGE = ", f"MAX_ACTIVE_PER_LAB = {side_by_side}\nFIRST_STAGE = "))

    def note(self, h):
        f = h.path / "note.sh"
        f.write_text(f'#!/bin/sh\necho "$@" >> {h.path}/told\n')
        f.chmod(0o755)
        return {"FACTORY_PUSH_CMD": str(f)}, lambda: (h.path / "told").read_text() if (h.path / "told").exists() else ""

    def behind(self, h, *args, team=None, **env):
        p = subprocess.Popen(["factory" if team else "factory-project", *map(str, args)], env=h.env(team, **env), cwd=h.path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(lambda: p.stdout.closed or p.communicate())
        return p

    def until(self, what):
        end = time.time() + 40
        while time.time() < end:
            with contextlib.suppress(sqlite3.OperationalError):   # the ledger is just being made
                if what():
                    return
            time.sleep(0.1)
        self.fail("nothing happened")


class Repaired(Kit):
    def broken_package(self, h):
        """The owner says build, and the package was changed: a step_failed question of step 2. Returns the repair."""
        f = next((h.projects / "packages" / "p07").glob("*/files/brief.md"))
        old = f.read_text()
        f.chmod(0o644)
        f.write_text(old + "x")
        answer(h, "build")
        self.assertEqual([q["action"] for q in h.questions("projects")], ["step_failed:2:1"])
        return lambda: f.write_text(old)

    def test_a_question_ends_with_its_cause(self):
        """@relation(SF-PRJ-007, SF-PRJ-008, scope=function)"""
        h = home(limit=2.5)
        self.broken_package(h)()
        h.run("run")   # repaired: the team starts, and the question is settled
        self.assertEqual((h.questions("projects"), len(h.rows("maker", "SELECT 1 FROM projects WHERE kind='lab'"))), ([], 1))

    def test_one_round_at_a_time_and_one_limit(self):
        """@relation(SF-PRJ-007, SF-PRJ-008, scope=function)"""
        h = home(limit=2.5)
        answer(h, "build")
        old = self.behind(h, "pilot", team="maker", FAKE_SLEEP="2", FAKE_USD="1.4", FAKE_BUDGET="1.4")
        self.until(lambda: h.rows("maker", "SELECT 1 FROM tasks WHERE status='running'"))
        con = sqlite3.connect(h.projects / "ledger.sqlite")   # a change of direction that was answered while the team already works
        con.execute("INSERT INTO records(project, kind, body, writer, created) SELECT project, kind, json_set(body,'$.round',2,'$.lab','p07s2r2'), writer, created FROM records WHERE kind='mission_step' ORDER BY id DESC LIMIT 1")
        con.commit()
        con.close()
        self.assertIn("waits for the running task of p07s2-t1, then round 2 starts", h.run("run").stdout)
        old.wait(60)
        h.run("run")
        self.assertEqual(h.rows("maker", "SELECT status FROM projects WHERE lab='p07s2'"), [{"status": "stopped"}] * 2)
        self.assertEqual(h.rows("maker", "SELECT json_extract(body,'$.usd') usd FROM records WHERE project='p07s2r2' AND kind='lab_limit'"), [{"usd": 0.1}])   # 2.5 - 1.0 - 1.4

    def test_the_limit_reaches_the_lab_before_the_question(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(limit=2.5)
        answer(h, "build")
        h.run("tick", team="maker")
        h.run("lab-limit", "p07s2", "--usd", 50, *OWNER, team="maker")
        h.run("work", team="maker", FAKE_USD="1.2", FAKE_BUDGET="1.2")
        self.assertIn("the money limit is reached", h.run("run").stdout)
        h.run("pilot", team="maker")
        self.assertEqual(len(h.rows("maker", "SELECT 1 FROM runs")), 1)

    def test_jobs_side_by_side_share_the_limit(self):
        """@relation(SF-PRJ-005, scope=function)"""
        h = Home()
        (h.path / "goal.md").write_text("Goal.\n")
        self.cards(h, "scout", 3, side_by_side=3)
        h.run("lab", "own", "--title", "x", "--charter-file", "goal.md", "--limit", 0.9, team="scout")
        h.run("pilot", team="scout", FAKE_SLEEP="1")
        self.assertEqual(len(h.rows("scout", "SELECT 1 FROM projects WHERE kind='project'")), 3)
        self.assertEqual(len(h.rows("scout", "SELECT 1 FROM runs")), 1)

    def test_stop_holds_the_team_and_resume_lets_it_go_on(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        run = self.behind(h, "run", "--work", FAKE_SLEEP="3")
        self.until(lambda: h.rows("scout", "SELECT 1 FROM tasks WHERE status='running'"))
        self.assertIn("p07s1-t1 paused", h.run("stop", "--reason", "now", *OWNER).stdout)
        run.wait(60)
        h.run("pilot", team="scout")   # by hand or by the timer of the team
        self.assertEqual(len(h.rows("scout", "SELECT 1 FROM runs")), 1)
        h.run(*SECOND, "--limit", 9)
        self.assertIn("stopped: nothing starts", h.run("run", "--work").stdout)
        self.assertEqual(h.rows("scout", "SELECT id FROM projects WHERE id LIKE 'p08%'"), [])
        h.run("resume", "--reason", "go", *OWNER)
        h.run("run", "--work")
        self.assertEqual([q["action"] for q in h.questions("projects")], ["handover:1:1"] * 2)

    def test_a_pause_of_the_owner_stays(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run("run")
        h.run("project", "p07s1", "pause", "--reason", "wait", *OWNER, team="scout")
        self.assertEqual((h.run("run").stdout, h.questions("projects")), ("", []))   # paused is not failed
        self.assertEqual(h.rows("scout", "SELECT status FROM projects"), [{"status": "paused"}])

    def test_two_results_of_the_last_team(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        self.cards(h, "maker", 2)
        h.run("run", "--work")
        answer(h, "build")
        line = h.run("run", "--work").stdout.strip().splitlines()[-1]
        self.assertTrue("finished" in line and line.endswith("p07s2-t2") and "p07s2-t1," in line, line)
        h = home(work=False)
        self.cards(h, "scout", 2)   # not the last team: the next one takes one package
        h.run("run", "--work")
        self.assertIn("can take only one", h.questions("projects")[0]["happened"])

    def test_the_owner_hears_the_question_of_the_team(self):
        """@relation(SF-PRJ-009, scope=function)"""
        h = home(work=False)
        self.edit(h, "scout", ("    return []\n\n\ndef ingest", '    return ["always wrong"]\n\n\ndef ingest'))
        env, told = self.note(h)
        for _ in range(2):
            h.run("run", "--work", "--push", **env)
        self.assertEqual((told().count("p07s1-t1 waits for you"), "is on hold" in told(), "factory answer" in told()), (1, True, True), told())
        self.assertIn("p07s1-t1 waits for you: Task", h.run("status").stdout)

    def test_the_usage_limit_is_shown_with_its_command(self):
        """@relation(SF-PRJ-009, scope=function)"""
        h = home(work=False)
        env, told = self.note(h)
        f = h.path / "fake/claude"
        whole = f.read_text()
        f.write_text(whole.replace("usage = {", 'print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429, "result": "limit", "total_cost_usd": 0.1})); sys.exit(1)\nusage = {', 1))
        for _ in range(2):
            h.run("run", "--work", "--push", **env)
        f.write_text(whole)
        self.assertEqual(told().count("the usage limit"), 2, told())   # one message: in its text and in its command
        row, = json.loads(h.run("questions", "--json").stdout)
        self.assertIn(row["command"], h.run("status").stdout)
        self.assertEqual(subprocess.run(["sh", "-c", row["command"]], env=h.env(), capture_output=True, timeout=60).returncode, 0)
        h.run("run", "--work")
        self.assertEqual([q["action"] for q in h.questions("projects")], ["handover:1:1"])

    def test_a_title_that_looks_like_an_option(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = Home()
        (h.path / "goal.md").write_text("---\ntitle: x\n---\nBuild it.\n")
        h.run("new", "p07", "--goal-file", "goal.md", "--teams", "scout", "--limit", 9, "--title=--by me")
        h.run("new", "p08", "--goal-file", "goal.md", "--teams", "scout", "--limit", 9)
        h.run("run")
        self.assertEqual(h.rows("scout", "SELECT title FROM projects ORDER BY id"), [{"title": "--by me"}, {"title": "title: x"}])

    def test_a_lab_that_cannot_be_made_is_a_question(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        self.edit(h, "scout", ("def on_lab_created(con, lab):\n", "def on_lab_created(con, lab):\n    raise KeyError('broken')\n"))
        h.run("run")
        q, = h.questions("projects")
        self.assertEqual((q["action"], "KeyError: 'broken'" in q["happened"], "Traceback" in q["happened"]), ("step_failed:1:1", True, False))

    def test_a_message_after_each_pass(self):
        """@relation(SF-PRJ-009, scope=function)"""
        h = home(work=False)
        h.run(*SECOND, "--limit", 9)
        env, told = self.note(h)
        run = self.behind(h, "run", "--work", "--push", FAKE_SLEEP="2", **env)
        self.until(lambda: "p07 waits for you" in told())
        self.assertIsNone(run.poll())   # p08 still works
        self.assertEqual([q["project"] for q in h.rows("projects", "SELECT project FROM records WHERE kind='interaction_point'")], ["p07"])

    def test_a_lab_of_somebody_else_is_not_touched(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        (h.path / "other.md").write_text("Else.\n")
        h.run("lab", "p07s1", "--title", "mine", "--charter-file", "other.md", team="scout")
        h.run("tick", team="scout")
        h.run("run", "--work")
        self.assertIn("was not made for this project", h.questions("projects")[0]["happened"])
        self.assertEqual((h.rows("scout", "SELECT 1 FROM runs"), h.rows("scout", "SELECT 1 FROM records WHERE kind='lab_limit'")), ([], []))
        self.assertIn("p07: stopped", h.run("project", "p07", "stop", "--reason", "no", *OWNER).stdout)
        self.assertEqual(h.rows("scout", "SELECT DISTINCT status FROM projects"), [{"status": "active"}])

    def test_no_limit_question_while_a_task_runs(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(limit=3, work=False)   # the running task counts with its 2.5 USD, so the next one would not fit
        run = self.behind(h, "run", "--work", FAKE_SLEEP="2", FAKE_BUDGET="2.5")
        self.until(lambda: h.rows("scout", "SELECT 1 FROM runs WHERE tooling IS NOT NULL"))
        self.assertEqual((h.run("run", FAKE_BUDGET="2.5").stdout, h.questions("projects")), ("", []))
        run.wait(60)
        self.assertEqual([q["action"] for q in h.questions("projects", False)], ["handover:1:1"])

    def test_who_may_set_a_limit(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        h.run("run")
        for more, says in ((("--writer", "builder"), "only the owner"), (OWNER, "write it as a relay")):
            env = dict(CLAUDECODE="1", code=4)
            self.assertIn(says, h.run("new", "x", "--goal-file", "goal.md", "--teams", "scout", "--limit", 5, "--auto-work", *more, **env).stdout)
            self.assertIn(says, h.run("lab-limit", "p07s1", "--usd", 999, *more, team="scout", **env).stdout)
        self.assertIn("write it as a relay", h.run("answer", 1, "x", *OWNER, team="scout", code=4, CLAUDECODE="1").stdout)
        by = h.rows("scout", "SELECT json_extract(body,'$.by') b FROM records WHERE kind='lab_limit'")[0]["b"]   # a session read the name of the project
        self.assertIn("only the owner", h.run("lab-limit", "p07s1", "--usd", 999, "--by", by, "--writer", by, team="scout", code=4).stdout)

    def test_a_new_limit_reaches_the_lab_at_once_and_an_existing_tool_means_stop(self):
        """@relation(SF-PRJ-004, SF-PRJ-006, scope=function)"""
        h = home(work=False)
        h.run("run")
        h.run("budget", "p07", "--usd", 0.6, "--source", "terminal", *OWNER)   # no pass was called
        self.assertEqual(h.rows("scout", "SELECT json_extract(body,'$.usd') usd FROM records WHERE kind='lab_limit' ORDER BY id DESC LIMIT 1"), [{"usd": 0.6}])
        h = home(work=False)
        kit = h.path / "fake/claude"
        kit.write_text(kit.read_text().replace('"recommendation": "build"', '"recommendation": "use an existing tool"'))
        h.run("run", "--work")
        self.assertEqual(h.questions("projects")[0]["recommendation"], "stop")

    def test_a_broken_error_handler_does_not_skip_the_next_project(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run(*SECOND, "--limit", 9)
        con = sqlite3.connect(h.projects / "ledger.sqlite")
        con.execute("INSERT INTO records(project, kind, body, created) VALUES('p07', 'mission_step', 'no json', 1)")
        con.execute("CREATE TRIGGER full BEFORE INSERT ON events WHEN NEW.kind='mission_error' BEGIN SELECT RAISE(ABORT, 'full'); END")
        con.commit()
        con.close()
        env, told = self.note(h)
        for _ in range(2):
            self.assertIn("p07: this pass failed", h.run("run", "--push", **env).stdout)
        self.assertEqual(told().count("p07 cannot go on"), 1, told())
        self.assertEqual(h.rows("scout", "SELECT id FROM projects WHERE kind='lab'"), [{"id": "p08s1"}])

    def test_the_timer_works_only_where_it_may(self):
        """@relation(SF-PRJ-007, SF-PRJ-009, scope=function)"""
        h = home(work=False)
        h.run(*SECOND, "--limit", 9, "--auto-work")
        env, told = self.note(h)
        for _ in range(2):
            h.run("run", "--push", **env)
        self.assertEqual(h.rows("scout", "SELECT DISTINCT p.lab FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project"), [{"lab": "p08s1"}])
        self.assertEqual((told().count("ready, start with: factory-project run --work"), told().count("p08 waits for you")), (1, 1), told())
        unit = (ROOT / "systemd/factory-projects.service").read_text()
        self.assertIn("factory-project run --push\n", unit)

    def test_words_when_nothing_is_left(self):
        """@relation(SF-PRJ-008, scope=function)"""
        q, = home(limit=1).questions("projects")
        self.assertIn("only after you allow more", q["effects"]["build"])


class NeverSilent(Kit):
    """A project that cannot go on asks, and a stop stops."""

    def open(self, h, team="projects"):
        return [q["action"] for q in h.questions(team)]

    def runs(self, h, team="scout"):
        return len(h.rows(team, "SELECT 1 FROM runs"))

    def power_cut(self, h):
        for p in Path("/proc").iterdir():   # only the processes of this temporary HOME
            with contextlib.suppress(OSError):
                if p.name.isdigit() and f"HOME={h.path}".encode() + b"\0" in (p / "environ").read_bytes():
                    os.kill(int(p.name), signal.SIGKILL)
        time.sleep(0.3)

    def test_a_power_cut_in_a_run(self):
        """@relation(SF-PRJ-007, SF-PRJ-008, scope=function)"""
        for stop in (False, True):
            h = home(work=False)
            self.behind(h, "run", "--work", FAKE_SLEEP="20")
            self.until(lambda: h.rows("scout", "SELECT 1 FROM runs WHERE tooling IS NOT NULL"))
            self.power_cut(h)
            if stop:
                self.assertIn("p07: stopped", h.run("project", "p07", "stop", "--reason", "x", *OWNER).stdout)
                continue
            h.run("run", "--work")
            self.assertEqual(self.open(h), ["handover:1:1"])
            self.assertIn("active, 1.50 of 80 USD spent", h.run("status").stdout)   # the killed run counts with its budget

    def test_the_last_task_is_done_but_nobody_moved_the_job(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)   # the worker died before the gate
        h.run("run")
        h.run("tick", team="scout")
        h.run("work", "--project", "p07s1-t1", "--max", 2, team="scout")
        h.run("run")
        self.assertEqual(self.open(h), ["handover:1:1"])
        h = home(work=False)   # a stop during the last task
        run = self.behind(h, "run", "--work", FAKE_SLEEP="1.5")
        self.until(lambda: h.rows("scout", "SELECT 1 FROM tasks WHERE type='review' AND status='running'"))
        h.run("stop", "--reason", "x", *OWNER)
        run.communicate()
        h.run("resume", "--reason", "go", *OWNER)
        self.assertEqual(self.open(h), ["handover:1:1"])

    def test_a_cancelled_task_leads_to_a_question(self):
        """@relation(SF-PRJ-007, SF-PRJ-009, scope=function)"""
        h = home(work=False)
        self.edit(h, "scout", ("    return []\n\n\ndef ingest", '    return ["always wrong"] if task["type"] == "review" else []\n\n\ndef ingest'))
        h.run("run", "--work")
        h.run("answer", h.questions("scout")[-1]["id"], "cancel the task", *OWNER, team="scout")
        env, told = self.note(h)
        h.run("run", "--push", **env)
        self.assertEqual((self.open(h, "scout"), "no work planned" in told()), (["idle:0-write"], True), told())

    def test_the_last_guard(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run("run")
        job = h.state("scout") / "projects/p07s1-t1"
        job.mkdir()
        (job / "paid-work.md").write_text("x")   # the core cannot make the job, and only its ledger says so
        h.run("run")
        q, = h.questions("projects")
        self.assertEqual((q["action"], "p07s1-t1 or its repo already exists" in q["happened"], (job / "paid-work.md").exists()), ("step_failed:1:1", True, True), q["happened"])
        job.rename(job.with_name("away"))
        h.run("run")
        self.assertEqual(self.open(h), [])
        h.run("stop", "--reason", "x", team="scout")   # the team itself is stopped
        h.run("run", "--work")
        self.assertIn("team is stopped", h.questions("projects")[0]["happened"])

    def test_an_error_of_a_pass_is_one_question(self):
        """@relation(SF-PRJ-007, SF-PRJ-009, scope=function)"""
        h = home(work=False)
        (h.projects / "packages").mkdir(exist_ok=True)
        (h.projects / "packages").chmod(0o500)
        self.addCleanup((h.projects / "packages").chmod, 0o700)
        env, told = self.note(h)
        for _ in range(3):
            h.run("run", "--work", "--push", **env)
        self.assertEqual((self.open(h), told().count("p07 waits for you")), (["step_failed:1:1"], 1), told())
        self.assertIn("PermissionError", h.questions("projects")[0]["happened"])

    def test_stop_also_holds_a_job_that_waits_for_the_usage_limit(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        f = h.path / "fake/claude"
        whole = f.read_text()
        f.write_text(whole.replace("usage = {", 'print(json.dumps({"type": "result", "subtype": "success", "is_error": True, "api_error_status": 429, "result": "limit", "total_cost_usd": 0.1})); sys.exit(1)\nusage = {', 1))
        h.run("run", "--work")
        f.write_text(whole)
        h.run("stop", "--reason", "x", *OWNER)
        h.run("resume", "--reason", "over", team="scout")
        h.run("pilot", team="scout")
        self.assertEqual((self.runs(h), h.rows("scout", "SELECT DISTINCT status FROM projects")), (1, [{"status": "paused"}]))
        h.run("resume", "--reason", "go", *OWNER)
        h.run("run", "--work")
        self.assertEqual(self.open(h), ["handover:1:1"])

    def test_a_stop_while_the_lab_is_made(self):
        """@relation(SF-PRJ-007, scope=function)"""
        for cmd, wait, state in ((("project", "p07", "stop"), True, "stopped"), (("stop",), True, "paused"), (("stop",), False, "paused")):
            h = home(work=False)
            self.edit(h, "scout", ("def on_lab_created(con, lab):\n", "def on_lab_created(con, lab):\n    time.sleep(1.5)\n"))
            first = self.behind(h, "run")
            self.until((h.projects / "packages/p07/p07s1.charter.md").exists)
            if wait:
                h.run(*cmd, "--reason", "x", *OWNER)
            else:   # only the file: the command itself was killed
                (h.projects / "STOP").write_text("stop\n")
            first.communicate()
            self.assertEqual(h.rows("scout", "SELECT DISTINCT status FROM projects"), [{"status": state}], (cmd, wait))
            h.run("pilot", team="scout")
            self.assertEqual(self.runs(h), 0)

    def test_a_dear_run_is_cut_at_its_budget(self):
        """@relation(SF-PRJ-005, SF-PRJ-008, scope=function)"""
        h = home(limit=1.2, FAKE_USD="25")   # 0.5 at most for each run: two tries, then the task is on hold
        self.assertEqual(h.rows("scout", "SELECT SUM(cost_usd) usd, COUNT(*) n, MAX(json_extract(tooling,'$.max_budget_usd')) most FROM runs"), [{"usd": 1, "n": 2, "most": 0.5}])
        self.assertEqual(h.rows("scout", "SELECT DISTINCT failure_class c FROM runs"), [{"c": "budget"}])
        h = Home()
        (h.path / "goal.md").write_text("Goal.\n")
        h.run("lab", "own", "--title", "x", "--charter-file", "goal.md", team="scout")   # without a limit nothing changes
        h.run("pilot", team="scout", FAKE_USD="25")
        self.assertEqual(h.rows("scout", "SELECT DISTINCT cost_usd, json_extract(tooling,'$.max_budget_usd') most FROM runs"), [{"cost_usd": 25, "most": None}])

    def test_a_limit_that_the_owner_lowers_stays(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(work=False)
        h.run("run")
        h.run("lab-limit", "p07s1", "--usd", 0.7, *OWNER, team="scout")
        h.run("run", "--work")
        self.assertEqual((self.runs(h), "You gave the lab p07s1 a limit of 0.7 USD" in h.questions("projects")[0]["happened"]), (1, True))
        answer(h, "resume", "--ceiling", 9)   # the newer word counts
        h.run("run", "--work")
        self.assertEqual(self.open(h), ["handover:1:1"])
        self.assertIn("only the owner", h.run("budget", "p07", "--usd", 50, "--source", "terminal", "--writer", "builder", code=4).stdout)
        h.run("budget", "p07", "--usd", 1.2, "--source", "terminal", *OWNER)   # for the whole project, lower than before
        answer(h, "build")
        h.run("run", "--work")
        self.assertEqual((self.open(h), h.rows("maker", "SELECT 1 FROM runs")), (["spend_stop:2:1"], []))

    def test_a_tiny_raise_is_no_silence(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(limit=0.5)
        answer(h, "resume", "--ceiling", 0.504)
        h.run("run", "--work")
        self.assertEqual(self.open(h), ["spend_stop:1:1"])

    def test_who_acts_as_a_project(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        h.run("run")
        h.run("lab", "own", "--title", "Own", "--charter-file", "goal.md", "--limit", 0.1, team="scout")
        self.assertIn("or the project that made the lab", h.run("lab-limit", "own", "--usd", 999, "--writer", "project p07", team="scout", code=4).stdout)
        h.run("stop", "--reason", "owner", *OWNER)
        self.assertIn("only the owner", h.run("resume", "--reason", "me", CLAUDECODE="1", code=4).stdout)
        self.assertTrue((h.projects / "STOP").exists())

    def test_two_project_ledgers_with_the_same_name(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        h.run("run")
        other = {"FACTORY_PROJECT_STATE": str(h.path / ".local/share/other")}
        h.run(*NEW, "--limit", 5, **other)
        h.run("run", **other)
        h.run("project", "p07", "stop", "--reason", "x", *OWNER, **other)
        self.assertEqual(h.rows("scout", "SELECT p.status, json_extract(r.body,'$.usd') usd FROM projects p JOIN records r ON r.project=p.id AND r.kind='lab_limit' WHERE p.kind='lab'"), [{"status": "active", "usd": 80}])

    def test_money_of_a_ledger_that_is_gone(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(limit=2.2)
        answer(h, "build")
        h.state("scout").rename(h.path / "away")
        h.run("run", "--work")
        self.assertIn("nobody knows what it has spent", h.questions("projects")[0]["happened"])
        self.assertEqual((self.runs(h, "maker"), h.rows("maker", "SELECT json_extract(body,'$.usd') usd FROM records WHERE kind='lab_limit'")), (0, [{"usd": 1.2}]))
        (h.path / "away").rename(h.state("scout"))
        self.assertIn("finished. 2.00 USD", h.run("run", "--work").stdout)

    def test_another_pilot_is_busy(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run("lab", "own", "--title", "Own", "--charter-file", "goal.md", team="scout")
        h.run("tick", team="scout")
        self.behind(h, "pilot", "--project", "own-t1", team="scout", FAKE_SLEEP="2")
        self.until(lambda: h.rows("scout", "SELECT 1 FROM tasks WHERE status='running'"))
        self.assertIn("a pilot is already running", h.run("run", "--work").stdout + h.run("run", "--work").stdout)

    def test_the_timer_of_the_team_leaves_paid_work_alone(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run(*SECOND, "--limit", 9, "--auto-work")
        h.run("run", "--push")   # p08 worked, p07 waits for its owner
        h.run("pilot", "--writer", "factory-pilot.service", team="scout")
        self.assertEqual(h.rows("scout", "SELECT DISTINCT p.lab FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project"), [{"lab": "p08s1"}])
        self.assertIn('"runnable": 0', h.run("supervise", team="scout").stdout)
        h.run("pilot", team="scout")   # by hand it works
        self.assertEqual(len(h.rows("scout", "SELECT DISTINCT p.lab FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project")), 2)

    def test_many_first_starts_at_once(self):
        """@relation(SF-CORE-008, scope=function)"""
        from concurrent.futures import ThreadPoolExecutor
        from factory.core import db
        h = Home()
        with ThreadPoolExecutor(12) as ex:
            for n in range(6):
                (h.path / f"s{n}").mkdir()
                (h.path / f"s{n}" / "TEST_STATE").touch()
                for con in ex.map(lambda _: db.connect(h.path / f"s{n}" / "ledger.sqlite"), range(12)):
                    self.assertTrue(con)


if __name__ == "__main__":
    unittest.main()
