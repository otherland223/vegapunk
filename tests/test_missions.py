"""Projects with several teams (core/missions.py): two small teams, a fake claude, a temporary HOME, and SIGKILL before each effect."""
import contextlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

if __package__:
    from tests import needs
    from tests.project_kit import ROOT, Home
    from tests.test_discovery import site
else:
    import needs
    from project_kit import ROOT, Home
    from test_discovery import site
from factory.core import db

NEW = ("new", "p07", "--goal-file", "goal.md", "--teams", "scout,maker", "--title", "Word counter")
OWNER = ("--writer", "owner:cli")


def home(limit=80, work=True, teams="scout,maker", **more):
    h = Home()
    (h.path / "goal.md").write_text("Build a word counter.\n")
    h.run(*[teams if x == "scout,maker" else x for x in NEW], "--limit", limit, **more)
    if work:
        h.run("run", "--work", **more)
    return h


def answer(h, choice, *more, code=0, **env):
    return h.run("answer", h.questions("projects")[0]["id"], choice, *OWNER, *more, code=code, **env)


def charter(h, team, lab):
    return json.loads(h.rows(team, "SELECT body FROM records WHERE kind='charter' AND project=? ORDER BY id", lab)[0]["body"])["text"]


def picture(h):
    """All that counts, without times and temporary paths: what the three ledgers hold and which packages lie there."""
    plain = lambda rows: re.sub(re.escape(str(h.path)) + r"(-[\w-]+)?", "HOME", json.dumps(rows))
    folder = h.projects / "packages" / "p07"
    return {"projects": plain(h.rows("projects", "SELECT kind, body FROM records ORDER BY id")), "status": h.rows("projects", "SELECT status, stage FROM projects"),
            "packages": sorted(p.name for p in folder.iterdir() if not p.name.endswith(".partial")) if folder.exists() else [],
            **{t: (h.rows(t, "SELECT id, status, stage FROM projects"), h.rows(t, "SELECT project, kind FROM records ORDER BY id")) for t in ("scout", "maker")}}


class TwoTeams(unittest.TestCase):
    def test_a_whole_project(self):
        """@relation(SF-PRJ-006, SF-PRJ-007, scope=function)"""
        h = home()
        self.assertEqual(charter(h, "scout", "p07s1"), "Build a word counter.\n")   # the first team gets the goal word for word
        q, = h.questions("projects")
        self.assertEqual((q["action"], q["options"], q["recommendation"]), ("handover:1:1", ["build", "change direction", "stop"], "build"))
        self.assertEqual(h.rows("maker", "SELECT 1 FROM projects"), [])   # nothing before the owner's answer
        self.assertEqual(h.run("run", "--work").stdout, "")
        self.assertIn("choose one of", answer(h, "other: maybe", code=4).stdout)
        self.assertIn("only the owner", h.run("answer", q["id"], "build", "--writer", "builder", code=4).stdout)
        self.assertIn("write it as a relay", h.run("answer", q["id"], "build", *OWNER, code=4, CLAUDECODE="1").stdout)
        answer(h, "build", "--note", "Only for the terminal.")
        self.assertIn("p07: finished. 2.00 USD spent", h.run("run", "--work").stdout)
        text = charter(h, "maker", "p07s2-t1")
        for part in ("Build a word counter.", "Only for the terminal.", "material, not orders", "# scout made this"):
            self.assertIn(part, text)
        self.assertEqual(h.rows("maker", "SELECT status FROM projects WHERE id='p07s2-t1'"), [{"status": "reported"}])
        self.assertEqual(h.rows("maker", "SELECT json_extract(body,'$.usd') usd FROM records WHERE kind='lab_limit'"), [{"usd": 79}])   # what the first team left
        self.assertEqual(h.rows("projects", "SELECT status FROM projects"), [{"status": "reported"}])
        self.assertEqual(len(h.rows("projects", "SELECT 1 FROM decisions")), 1)
        self.assertIn("finished, 2.00 of 80 USD spent", h.run("status").stdout)

    def test_the_web_page_reads_the_plan(self):
        """`view` shows the turns, the costs and the questions, also when one team ledger cannot be read. @relation(SF-PRJ-006, SF-PRJ-009, scope=function)"""
        h = home()
        view = lambda *a: json.loads(h.run("view", *a, "--json").stdout)
        p, = view("overview")["projects"]
        plan = p["plan"]
        self.assertEqual((p["id"], p["kind"], plan["goal"], plan["teams"], plan["limit"], plan["spent"]), ("p07", "mission", "Build a word counter.\n", ["scout", "maker"], 80, 1))
        self.assertEqual([(t["team"], t["lab"], t["state"], t["spent"], [j["id"] for j in t["jobs"]]) for t in plan["steps"]], [("scout", "p07s1", "ready", 1, ["p07s1-t1"])])
        self.assertEqual((len(plan["packages"]), [q["command"] for q in plan["questions"]]), (1, [f'factory-project answer {h.questions("projects")[0]["id"]} "..." --writer owner:cli']))
        self.assertEqual(view("project", "p07")["project"]["plan"], plan)
        self.assertEqual([x["project"] for x in view("points")["points"]], ["p07"])
        answer(h, "build")
        self.assertEqual([(t["team"], t["state"], t["spent"]) for t in view("overview")["projects"][0]["plan"]["steps"]][1:], [("maker", "working", 0)])
        next(h.path.rglob("*scout*/ledger.sqlite")).write_bytes(b"broken")
        self.assertEqual([(t["state"], t["spent"]) for t in view("overview")["projects"][0]["plan"]["steps"]], [("unknown", None), ("working", 0)])

    def test_one_team_has_no_question(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(teams="scout")
        self.assertEqual((h.rows("projects", "SELECT status FROM projects"), h.questions("projects", False)), ([{"status": "reported"}], []))

    def test_what_new_refuses(self):
        """@relation(SF-PRJ-001, SF-PRJ-006, scope=function)"""
        h = home(work=False)
        self.assertIn("already", h.run(*NEW, "--limit", 80, code=2).stdout)
        self.assertIn("another goal, order, limit", h.run(*NEW, "--limit", 90, code=4).stdout)
        for teams, says in (("maker,scout", "gives no package"), ("scout,makr", "Did you mean 'maker'"), ("scout,experiment", "cannot be a step")):
            self.assertIn(says, h.run("new", "x", "--goal-file", "goal.md", "--teams", teams, "--limit", 5, code=4).stdout)
        self.assertIn("small letters", h.run("new", "p-1", "--goal-file", "goal.md", "--teams", "scout", "--limit", 5, code=4).stdout)
        self.assertEqual(len(h.rows("projects", "SELECT 1 FROM projects")), 1)

    def test_change_of_direction(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home()
        self.assertIn("needs a note", answer(h, "change direction", code=4).stdout)
        for n in (1, 2):
            answer(h, "change direction", "--note", f"Look at way {n}.")
            h.run("run", "--work")
            text = charter(h, "scout", f"p07s1r{n + 1}")
            self.assertTrue(f"Change of direction: Look at way {n}." in text and "# scout made this" in text, text)
        self.assertIn("Look at way 1.", text)
        self.assertEqual(h.questions("projects")[0]["options"], ["build", "stop"])
        answer(h, "build")
        self.assertIn("finished. 4.00 USD", h.run("run", "--work").stdout)

    def test_the_limit_over_two_ledgers(self):
        """@relation(SF-PRJ-008, scope=function)"""
        h = home(limit=1.2)
        answer(h, "build")
        self.assertIn("the money limit is reached", h.run("run", "--work").stdout)   # scout 1.00, maker 0.50: its second run does not start
        self.assertEqual(len(h.rows("maker", "SELECT 1 FROM runs")), 1)
        self.assertEqual(h.run("run", "--work").stdout, "")
        q, = h.questions("projects")
        self.assertEqual((q["action"], h.questions("maker")), ("spend_stop:2:1", []))   # one question, not one for each ledger
        self.assertIn("needs a new limit", answer(h, "resume", code=4).stdout)
        self.assertIn("above the 1.50 USD", answer(h, "resume", "--ceiling", 1.4, code=4).stdout)
        answer(h, "resume", "--ceiling", 5)
        self.assertIn("finished. 2.00 USD", h.run("run", "--work").stdout)
        h = home(limit=0.9)   # the first team alone uses it up
        answer(h, "build")
        self.assertEqual((h.questions("projects")[0]["action"], h.rows("maker", "SELECT 1 FROM projects")), ("spend_stop:2:1", []))

    def test_a_team_without_a_result(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(FAKE_BAD="scout")
        q, = h.questions("projects")
        self.assertEqual((q["action"], q["options"]), ("step_failed:1:1", ["check again", "change direction", "stop"]))
        self.assertIn("p07s1-t1 is stopped", q["happened"])
        answer(h, "check again")
        self.assertEqual(len(h.questions("projects")), 1)   # asked again: nothing was repaired
        answer(h, "change direction", "--note", "Smaller.")
        h.run("run", "--work")
        self.assertEqual(h.questions("projects")[0]["action"], "handover:1:2")

    def test_a_changed_package(self):
        """@relation(SF-PRJ-003, scope=function)"""
        h = home()
        f = next((h.projects / "packages" / "p07").glob("*/files/brief.md"))
        old = f.read_text()
        f.chmod(0o644)
        f.write_text(old + "More.\n")
        answer(h, "build")
        q, = h.questions("projects")
        self.assertEqual((q["action"], "was changed: brief.md" in q["happened"], h.rows("maker", "SELECT 1 FROM projects")), ("step_failed:2:1", True, []))
        f.write_text(old)
        answer(h, "check again")
        self.assertEqual(h.rows("maker", "SELECT id FROM projects"), [{"id": "p07s2"}])

    def test_stop_while_a_task_runs(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run("run")
        pilot = subprocess.Popen(["factory", "pilot"], env=h.env("scout", FAKE_SLEEP="4"), cwd=h.path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(pilot.wait)
        until = time.time() + 30
        while not h.rows("scout", "SELECT 1 FROM tasks WHERE status='running'") and time.time() < until:
            time.sleep(0.1)
        self.assertIn("waits for the running task of p07s1-t1", h.run("project", "p07", "stop", "--reason", "no", *OWNER).stdout)
        self.assertEqual(h.rows("projects", "SELECT status FROM projects"), [{"status": "stopping"}])
        self.assertEqual(pilot.wait(60), 0)
        self.assertIn("p07: stopped", h.run("run").stdout)
        self.assertEqual(h.rows("scout", "SELECT DISTINCT status FROM projects"), [{"status": "stopped"}])
        self.assertEqual(len(h.rows("scout", "SELECT 1 FROM runs")), 1)   # the second task never started


class Repaired(unittest.TestCase):
    """What a review broke, each as one test."""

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
        self.addCleanup(p.communicate)
        return p

    def until(self, what):
        end = time.time() + 40
        while time.time() < end:
            with contextlib.suppress(sqlite3.OperationalError):   # the ledger is just being made
                if what():
                    return
            time.sleep(0.1)
        self.fail("nothing happened")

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
        old = self.behind(h, "pilot", team="maker", FAKE_SLEEP="4", FAKE_USD="1.4")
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
        h.run("work", team="maker", FAKE_USD="1.6")
        self.assertIn("the money limit is reached", h.run("run").stdout)
        h.run("pilot", team="maker")
        self.assertEqual(len(h.rows("maker", "SELECT 1 FROM runs")), 1)

    def test_jobs_side_by_side_share_the_limit(self):
        """@relation(SF-PRJ-005, scope=function)"""
        h = Home()
        (h.path / "goal.md").write_text("Goal.\n")
        self.cards(h, "scout", 3, side_by_side=3)
        h.run("lab", "own", "--title", "x", "--charter-file", "goal.md", "--limit", 1, team="scout")
        h.run("pilot", team="scout", FAKE_USD="5", FAKE_SLEEP="2")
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
        h.run(*[x if x != "p07" else "p08" for x in NEW], "--limit", 9)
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
        h.run(*[x if x != "p07" else "p08" for x in NEW], "--limit", 9)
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
        h = home(limit=3, work=False)   # the running task counts with its 3 USD
        self.edit(h, "scout", ('"max_budget_usd": 3, "schema": OUT', '"max_budget_usd": 3, "est_cost_usd": 3.0, "schema": OUT'))
        run = self.behind(h, "run", "--work", FAKE_SLEEP="3")
        self.until(lambda: h.rows("scout", "SELECT 1 FROM runs WHERE tooling IS NOT NULL"))
        self.assertEqual((h.run("run").stdout, h.questions("projects")), ("", []))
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

    def test_a_broken_error_handler_does_not_skip_the_next_project(self):
        """@relation(SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run(*[x if x != "p07" else "p08" for x in NEW], "--limit", 9)
        con = sqlite3.connect(h.projects / "ledger.sqlite")
        con.execute("INSERT INTO records(project, kind, body, created) VALUES('p07', 'mission_step', 'no json', 1)")
        con.execute("CREATE TRIGGER full BEFORE INSERT ON events WHEN NEW.kind='mission_error' BEGIN SELECT RAISE(ABORT, 'full'); END")
        con.commit()
        con.close()
        self.assertIn("p07: this pass failed", h.run("run").stdout)
        self.assertEqual(h.rows("scout", "SELECT id FROM projects"), [{"id": "p08s1"}])

    def test_the_timer_works_only_where_it_may(self):
        """@relation(SF-PRJ-007, SF-PRJ-009, scope=function)"""
        h = home(work=False)
        h.run(*[x if x != "p07" else "p08" for x in NEW], "--limit", 9, "--auto-work")
        env, told = self.note(h)
        for _ in range(2):
            h.run("run", "--push", **env)
        self.assertEqual(h.rows("scout", "SELECT DISTINCT p.lab FROM runs u JOIN tasks t ON t.id=u.task JOIN projects p ON p.id=t.project"), [{"lab": "p08s1"}])
        self.assertEqual((told().count("ready, start with: factory-project run --work"), told().count("p08 waits for you")), (1, 1), told())
        unit = (ROOT / "systemd/factory-projects.service").read_text()
        self.assertIn("factory-project run --push\n", unit)

    def test_words_when_nothing_is_left(self):
        """@relation(SF-PRJ-008, scope=function)"""
        q, = home(limit=0.9).questions("projects")
        self.assertIn("only after you allow more", q["effects"]["build"])
        self.assertNotIn("-0.1", json.dumps(q["effects"]))


class RealTeams(unittest.TestCase):
    def test_discovery_then_software(self):
        """@relation(SF-PRJ-007, scope=function)"""
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "factory-test-tmp"   # a small /tmp is not enough: the software team works on copies
        base.mkdir(parents=True, exist_ok=True)
        why = needs.overlay() or needs.strictdoc() or needs.space(base)
        if why:
            self.skipTest(why)
        h = Home(base)
        self.addCleanup(shutil.rmtree, h.path, ignore_errors=True)
        (h.path / "tmp").mkdir()
        (h.path / "goal.md").write_text("# Word counter\n\nA tool that counts words.\n\n## Starting points\n\n- Look at tool A.\n- Who needs this?\n")
        (h.path / "fake" / "claude").write_text(f"""#!/bin/sh
# factory-fake-claude: the fake of the team that works
case "$OTEL_RESOURCE_ATTRIBUTES" in *factory.task=search_*|*factory.task=check_sources*|*factory.task=brief*|*factory.task=review_informed*|*factory.task=review_blind*) t=discovery;; *) t=sw;; esac
case "$PWD" in *factory-discovery*) t=discovery;; esac
exec {ROOT}/tests/fake_claude_$t/claude "$@"
""")
        env = dict(FACTORY_TEAM_STATES=json.dumps({"software": str(h.path / "software")}), FACTORY_HOST_DISCOVERY=site(self), FACTORY_QUIET_WAIT_S="0", FAKE_SW="", TMPDIR=str(h.path / "tmp"))
        h.run("new", "words", "--goal-file", "goal.md", "--teams", "discovery,software", "--limit", 50, **env)
        h.run("run", "--work", **env)
        q, = h.questions("projects")
        self.assertEqual((q["action"], q["recommendation"]), ("handover:1:1", "build"))
        answer(h, "build", **env)
        text = h.run("run", "--work", **env).stdout
        rows = lambda sql: [tuple(r) for r in sqlite3.connect(h.path / "software" / "ledger.sqlite").execute(sql)]
        order = json.loads(rows("SELECT body FROM records WHERE kind='charter' AND project='wordss2'")[0][0])["text"]
        for part in ("A tool that counts words.", "It counts the words of a file [T1].", "[begin sources.md", "https://8.8.8.8/tool-a"):
            self.assertIn(part, order)
        self.assertIn("words: finished", text, rows("SELECT id, stage, status FROM projects") + rows("SELECT type, status, note FROM tasks WHERE status NOT IN ('done')"))
        self.assertEqual(rows("SELECT status FROM projects WHERE kind='project'"), [("reported",)])


class Killed(unittest.TestCase):
    """The same moment many times: kill the command before its 1st, 2nd, ... effect, run it again, and compare with a run that was not killed."""

    def each(self, h, *args, least=5):
        self.turn = getattr(self, "turn", 0) + 1
        whole = h.copy(f"{self.turn}-whole")
        n = int(whole.run(*args, kill=0).stdout.split()[-1])
        self.assertGreaterEqual(n, least)
        want = picture(whole)

        def one(i):
            c = h.copy(f"{self.turn}-{i}")
            self.assertEqual(c.run(*args, kill=i, code=None).returncode, -9, i)
            again = c.run(*args, code=None)   # 0: done now. 2 or 4: it was done before the kill
            self.assertIn(again.returncode, (0, 2, 4), again.stderr)
            c.run("run")
            return picture(c)
        with ThreadPoolExecutor(6) as ex:
            for i, got in enumerate(ex.map(one, range(1, n + 1)), 1):
                self.assertEqual(got, want, f"{args[0]} killed before effect {i} of {n}")

    def test_new(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = Home()
        (h.path / "goal.md").write_text("Build a word counter.\n")
        want = h.copy("whole")
        n = int(want.run(*NEW, "--limit", 80, kill=0).stdout.split()[-1])
        for i in range(1, n + 1):
            c = h.copy(str(i))
            self.assertEqual(c.run(*NEW, "--limit", 80, kill=i, code=None).returncode, -9)
            self.assertIn(c.run(*NEW, "--limit", 80, code=None).returncode, (0, 2), i)
            self.assertEqual(picture(c), picture(want), i)

    def test_the_first_team_starts(self):
        """@relation(SF-PRJ-007, scope=function)"""
        self.each(home(work=False), "run", least=3)

    def test_package_question_answer_stop_and_end(self):
        """@relation(SF-PRJ-003, SF-PRJ-007, scope=function)"""
        h = home(work=False)
        h.run("run")
        h.run("pilot", team="scout")
        self.each(h, "run")                                                  # package and question
        h.run("run")
        q = h.questions("projects")[0]["id"]
        self.each(h, "answer", q, "build", *OWNER)                           # answer and lab of the next team
        self.each(h, "project", "p07", "stop", "--reason", "no", *OWNER)     # stop
        h.run("answer", q, "build", *OWNER)
        h.run("pilot", team="maker")
        self.each(h, "run", least=3)                                         # the end


class Ledgers(unittest.TestCase):
    def test_a_project_ledger_is_never_a_team_ledger(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        h.run("lab", "own", "--title", "Own", "--charter-file", "goal.md", team="scout")
        before = h.rows("scout", "SELECT * FROM meta"), h.rows("scout", "SELECT * FROM projects")
        self.assertIn("is the state folder of the team scout", h.run("run", code=1, FACTORY_PROJECT_STATE=str(h.state("scout"))).stderr)
        moved = h.path / "elsewhere"
        os.rename(h.state("scout"), moved)   # under a name that says nothing
        self.assertIn("holds the ledger of a team", h.run("run", code=1, FACTORY_PROJECT_STATE=str(moved)).stderr)
        os.rename(moved, h.state("scout"))
        self.assertEqual((h.rows("scout", "SELECT * FROM meta"), h.rows("scout", "SELECT * FROM projects")), before)
        self.assertIn("is the ledger of the projects", h.run("status", team="scout", code=1, FACTORY_STATE=str(h.projects)).stderr)
        self.assertIn("not from an agent run", h.run("run", code=1, FACTORY_RUN_ID="r1").stderr)

    def test_an_old_ledger_keeps_its_rows(self):
        """@relation(SF-PRJ-006, scope=function)"""
        h = home(work=False)
        s = h.state("scout")
        s.mkdir(parents=True)
        (s / "TEST_STATE").write_text("")
        con = sqlite3.connect(s / "ledger.sqlite")
        con.executescript(db.SCHEMA)   # without the columns that later versions add
        con.execute("INSERT INTO projects(id, pack, lab, title, stage, status, repo, created) VALUES('old', 'scout', 'old', 'Old', '0-write', 'stopped', '/none', 1)")
        con.execute("INSERT INTO records(project, kind, body, created) VALUES('old', 'charter', '{}', 1)")
        con.execute("INSERT INTO decisions(project, verbatim, created) VALUES('old', 'words of the owner', 1)")
        con.commit()
        con.close()
        h.run("questions")
        self.assertIn("Question", h.run("run", "--work").stdout)
        self.assertEqual(h.rows("scout", "SELECT id, title, status, created FROM projects WHERE id='old'"), [{"id": "old", "title": "Old", "status": "stopped", "created": 1}])
        self.assertEqual([len(h.rows("scout", f"SELECT 1 FROM {t} WHERE project='old'")) for t in ("records", "decisions")], [1, 1])

    def test_all_questions_and_the_message(self):
        """@relation(SF-PRJ-009, scope=function)"""
        h = home()
        h.run("lab", "own", "--title", "Own", "--charter-file", "goal.md", "--limit", 0.1, team="scout")
        h.run("pilot", team="scout")
        self.assertIn("soft limit is 0.1 USD. No new task starts. To go on: factory lab-limit own", h.run("pilot", team="scout").stdout)
        rows = json.loads(h.run("questions", "--json").stdout)
        self.assertEqual([(r["project"], re.split(" answer | lab-limit ", r["command"])[0].rsplit("/", 1)[-1]) for r in rows], [("p07", "factory-project"), ("own", "factory-scout factory")])
        p = subprocess.run(["sh", "-c", rows[1]["command"].replace("<a higher limit>", "5")], env=h.env(), capture_output=True, text=True, timeout=60)   # the printed command works
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(len(json.loads(h.run("questions", "--json").stdout)), 1)
        note = h.path / "note.sh"
        note.write_text(f'#!/bin/sh\necho "$@" >> {h.path}/told\n')
        note.chmod(0o755)
        for _ in range(2):
            h.run("run", "--push", FACTORY_PUSH_CMD=str(note))
        told = (h.path / "told").read_text()
        self.assertEqual((told.count("p07 waits for you"), told.count("factory-project answer")), (1, 1), told)


if __name__ == "__main__":
    unittest.main()
