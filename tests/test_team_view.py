"""`factory view teams`: the teams for the web page. It reads files, opens no ledger, and the control plane may run it.
@relation(SF-CORE-001, scope=file)
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("FACTORY_STATE", tempfile.mkdtemp(prefix="factory-team-view-"))   # the profiles import the code of the teams
from factory.core import team_view, teams  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class TeamView(unittest.TestCase):
    def test_web_channel_reads_it_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "state"
            p = subprocess.run([sys.executable, "-m", "factory.cli", "view", "teams", "--json"], cwd=ROOT, capture_output=True, text=True,
                               env={**os.environ, "FACTORY_STATE": str(state), "FACTORY_CHANNEL": "web"})
            self.assertEqual(p.returncode, 0, p.stderr[-800:])
            made = {x.name for x in state.rglob("*") if x.is_file()} if state.exists() else set()
            self.assertLessEqual(made, {"TEST_STATE"})   # the mark that every state folder of a test run gets, and no ledger
        out = json.loads(p.stdout)
        self.assertEqual(out["contract"], team_view.CONTRACT)
        self.assertEqual([t["name"] for t in out["teams"]], sorted(teams.folders()))
        for t in out["teams"]:
            for name, r in t["roles"].items():
                self.assertEqual(bool(r.get("about")), "prompt" in r, (t["name"], name))
                self.assertLessEqual(len(r.get("about", "")), 301)

    def test_a_team_with_a_problem_hides_no_other(self):
        good, bad = [{"name": n, "team": t, "problems": p, "startable": True} for n, t, p in (("a", {"roles": {}, "steps": []}, []), ("b", None, ["No steps."]))]
        with mock.patch.object(teams, "described", return_value={"teams": [bad, good], "core_questions": {}}), mock.patch.object(teams, "folders", return_value={}):
            self.assertEqual(team_view.teams()["teams"], [{"name": "b", "problem": "No steps."}, {"roles": {}, "steps": [], "name": "a", "startable": True}])

    def test_about_is_the_start_of_the_prompt(self):
        self.assertEqual(team_view.about("# Title\n\nWrite scope: `x`. You are the `critic`. You read.\n\nMore."), "You are the critic. You read.")
        self.assertEqual(team_view.about(""), "")
        self.assertTrue(team_view.about("word " * 200).endswith("…"))


if __name__ == "__main__":
    unittest.main()
