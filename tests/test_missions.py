"""Projects with several teams (core/missions.py): two small teams, a fake claude, a temporary HOME, and SIGKILL before each effect."""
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
    from tests.project_kit import NEW, OWNER, ROOT, Home, answer, home
    from tests.test_discovery import site
else:
    import needs
    from project_kit import NEW, OWNER, ROOT, Home, answer, home
    from test_discovery import site
from factory.core import db

def charter(h, team, lab):
    return json.loads(h.rows(team, "SELECT body FROM records WHERE kind='charter' AND project=? ORDER BY id", lab)[0]["body"])["text"]


def picture(h):
    """All that counts, without times and temporary paths: what the three ledgers hold and which packages lie there."""
    plain = lambda rows: re.sub(r'(ledger\W+)[0-9a-f]{32}|( of )[0-9a-f]{8}', r"\1\2ID", re.sub(re.escape(str(h.path)) + r"(-[\w-]+)?", "HOME", json.dumps(rows)))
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
        """`view` shows the turns, the costs and the questions, also when one team ledger cannot be read.
        @relation(SF-PRJ-006, SF-PRJ-009, scope=function)"""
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
        answer(h, "build")   # scout 1.00: a run of maker may cost 0.50, and 0.20 are left
        q, = h.questions("projects") or [h.run("run", "--work") and h.questions("projects")[0]]
        self.assertEqual((q["action"], h.questions("maker"), h.rows("maker", "SELECT 1 FROM runs")), ("spend_stop:2:1", [], []))   # one question, not one for each ledger
        self.assertIn("a limit of at least 1.50 USD", q["happened"])
        self.assertEqual(h.run("run", "--work").stdout, "")
        self.assertIn("needs a new limit", answer(h, "resume", code=4).stdout)
        self.assertIn("above the 1.00 USD", answer(h, "resume", "--ceiling", 0.9, code=4).stdout)
        answer(h, "resume", "--ceiling", 1.5)   # the sum that the question names is enough for one task
        h.run("run", "--work")
        self.assertEqual((len(h.rows("maker", "SELECT 1 FROM runs")), "at least 2.00 USD" in h.questions("projects")[0]["happened"]), (1, True))
        answer(h, "resume", "--ceiling", 5)
        self.assertIn("finished. 2.00 USD", h.run("run", "--work").stdout)
        h = home(limit=1)   # the first team alone uses it up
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
        for _ in range(2):
            whole.run("run")
        want = picture(whole)

        def one(i):
            c = h.copy(f"{self.turn}-{i}")
            self.assertEqual(c.run(*args, kill=i, code=None).returncode, -9, i)
            again = c.run(*args, code=None)   # 0: done now. 2 or 4: it was done before the kill
            self.assertIn(again.returncode, (0, 2, 4), again.stderr)
            for _ in range(2):   # the lab, then its first job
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
        self.assertIn("its limit is 0.1 USD. The next task may cost up to 0.50 USD, so it does not start. To go on: factory lab-limit own", h.run("pilot", team="scout").stdout)
        rows = json.loads(h.run("questions", "--json").stdout)
        self.assertEqual([(r["project"], re.split(" answer | lab-limit ", r["command"])[0].rsplit("/", 1)[-1]) for r in rows], [("p07", "factory-project"), ("own", "factory-scout factory")])
        p = subprocess.run(["sh", "-c", rows[1]["command"].replace("<0.50 or more>", "5")], env=h.env(), capture_output=True, text=True, timeout=60)   # the printed command works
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
