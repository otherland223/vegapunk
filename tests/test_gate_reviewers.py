"""A reviewer joins two gates of the software team by a change of team.toml and one prompt file alone.

@relation(SF-LAB-016, scope=file)
"""
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["FACTORY_STATE"] = tempfile.mkdtemp(prefix="factory-gate-state-")
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import needs  # noqa: E402
from factory.core import db, teams  # noqa: E402
from factory.packs.software import flow, pack  # noqa: E402

BASE = Path(os.path.expanduser("~/.cache/factory-test-tmp"))
BASE.mkdir(parents=True, exist_ok=True)
P = "labP-s01"
ENTRY = """
[roles.security]
as = "security_reviewer"
reviews = true
prompt = "prompts/security.md"
sees = ["requirements", "files"]
tools = ["Read", "Glob", "Grep"]
turns = 20
minutes = 20
usd = 3
usd_usual = 0.5
records = ["review"]
"""


def with_security(home):
    """A copy of the factory whose Design and Release have one reviewer more. Design names it for the plan alone."""
    for d in ("factory", "tests"):
        shutil.copytree(ROOT / d, home / d, ignore=shutil.ignore_patterns("__pycache__"))
    team = home / "factory" / "packs" / "software"
    text = (team / "team.toml").read_text()
    for step, old, new in (("1-design", '"review_unprimed"]', '"review_unprimed", "security"]'), ("5-release", '"review_ux"]', '"review_ux", "security"]')):
        at = text.index(old, text.index(f'id = "{step}"'))
        text = text[:at] + new + text[at + len(old):]
    (team / "team.toml").write_text(text + ENTRY)
    (team / "prompts" / "security.md").write_text("## Your role: security reviewer\nYou look for ways in.\n")
    return team


class NewReviewer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if why := needs.overlay() or needs.strictdoc():
            raise unittest.SkipTest(why)
        cls.home = Path(tempfile.mkdtemp(prefix="factory-gate-", dir=BASE))
        cls.addClassCleanup(shutil.rmtree, cls.home, ignore_errors=True)
        cls.team = teams.load(with_security(cls.home))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_"))}
        env.update(FLOW_OWNER='[["1-design", "cancel: security"]]', FACTORY_STATE=str(cls.home / "state"), FACTORY_PACK="software", FACTORY_DISK_FLOOR="0", FACTORY_QUIET_WAIT_S="0", PATH=f"{cls.home / 'tests' / 'fake_claude_parts'}:{env['PATH']}")
        p = subprocess.run([sys.executable, "-W", "ignore", str(cls.home / "tests" / "sw_flow_driver.py"), str(cls.home), "security"], env=env, capture_output=True, text=True, timeout=900)
        assert p.returncode == 0, p.stderr[-3000:]
        cls.con = sqlite3.connect(cls.home / "state" / "ledger.sqlite")
        cls.addClassCleanup(cls.con.close)

    def bodies(self, kind, stage):
        return [json.loads(r[0]) for r in self.con.execute("SELECT body FROM records WHERE project=? AND kind=? AND stage=? ORDER BY id", (P, kind, stage))]

    def prompts(self, task, stage):
        return [next((self.home / "state" / "runs" / r[0]).glob("prompt*")).read_text() for r in
                self.con.execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type=? AND t.stage=? ORDER BY u.started", (P, task, stage))]

    def test_it_works_where_the_gates_name_it(self):
        ran = {r[0] for r in self.con.execute("SELECT stage FROM tasks WHERE project=? AND type='security' AND status='done'", (P,))}
        self.assertEqual(ran, {"1-design", "5-release"})
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id=?", (P,)).fetchone()[0], "reported")

    def test_a_reviewer_of_the_plan_works_in_the_first_review_of_design(self):
        """The first review is about the plan and the offers. Somebody cancels its first task, and the gate does not open without it.

        @relation(SF-LAB-016, SF-LAB-010, scope=function)"""
        checks = [j for j in self.bodies("job_end", "1-design") if j["kind"] == "check"]
        self.assertEqual([(j["outcome"], j["why"]) for j in checks[:1]], [("lost", "the task security was cancelled")])
        self.assertLessEqual({"check plan", "offer:WP-01"}, set(checks[0]["parts"]))
        self.assertEqual(checks[0]["parts"], checks[1]["parts"])   # the same review again
        self.assertEqual([r[0] for r in self.con.execute("SELECT status FROM tasks WHERE project=? AND type='security' AND stage='1-design' ORDER BY id", (P,))][:2], ["cancelled", "done"])
        said = [r["reviewer"] for r in self.bodies("review", "1-design")]
        self.assertIn("security", said)

    def test_its_finding_is_decided_and_counts(self):
        first, last = self.bodies("verdict", "1-design")[0], self.bodies("verdict", "1-design")[-1]
        self.assertEqual((first["verdict"], [f["id"] for f in first["upheld"]], last["verdict"]), ("REVISE", ["S-F1"], "ACCEPT"))
        self.assertIn('"reviewer": "security"', self.prompts("adjudicator", "1-design")[0])
        self.assertIn("never below 0", (self.home / "state" / "projects" / P / "docs" / "offers" / "WP-01.md").read_text())   # the designer repaired it

    def test_its_task_is_its_prompt_the_brief_and_what_it_sees(self):
        briefs = {}
        for stage in ("1-design", "5-release"):
            step = next(s for s in self.team["steps"] if s["id"] == stage)
            all_of_it = [g["brief"].strip() for g in step["gate"] if g["kind"] == "review"]   # Design: of the plan and of the offers
            brief = all_of_it[0]
            for who in ("security", "review_primed", "review_unprimed"):   # one text for all
                text = self.prompts(who, stage)[0]
                own = (self.home / "factory/packs/software" / self.team["roles"][who]["prompt"]).read_text().strip().splitlines()[-1]
                self.assertEqual([text.count(b) for b in all_of_it], [1] * len(all_of_it))
                self.assertTrue(0 < text.index(own) < text.index(brief) < text.index("## Context"), (who, stage))
            briefs[stage] = brief
            ctx = json.loads(self.prompts("security", stage)[0].rsplit("```json", 1)[1].split("```", 1)[0])
            self.assertTrue({"requirements", "files_under_review"} <= set(ctx) and not {"charter", "decisions", "check", "design"} & set(ctx), sorted(ctx))
        self.assertNotEqual(briefs["1-design"], briefs["5-release"])
        self.assertNotIn(briefs["5-release"], self.prompts("security", "1-design")[0])


    def test_the_lab_has_a_gate_too(self):
        """Its charter is written by the owner and not by the program."""
        run = self.con.execute("SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='labP' AND t.type='review_primed'").fetchone()[0]
        text = next((self.home / "state" / "runs" / run).glob("prompt*")).read_text()
        self.assertIn(self.team["lab"]["gate"][0]["brief"].strip(), text)
        self.assertIn("Build a server that doubles numbers", text)


class Rules(unittest.TestCase):
    def test_one_refusal_is_enough_where_nobody_decides(self):
        job, bad = {"id": 7, "kind": "review", "group": "package", "parts": ["WP-01"], "project": "x"}, {"id": "F1", "severity": "major", "part": "WP-01"}
        out = {"verdict": "ACCEPT", "findings": [], "reports": [], "not_verified": []}
        for verdicts, want in ((("REVISE", "ACCEPT"), "REVISE"), (("ACCEPT", "ACCEPT"), "ACCEPT")):
            reviews = [{"reviewer": r, "verdict": v, "findings": [bad] * (v == "REVISE")} for r, v in zip(("review_primed", "review_unprimed"), verdicts)]
            with mock.patch.multiple(flow, job_of=mock.Mock(return_value=dict(job)), now=mock.Mock(return_value=mock.Mock(running=["7/WP-01"])), plan_of_job=mock.Mock(return_value=["review_primed", "review_unprimed"]), decided=mock.DEFAULT, end=mock.DEFAULT) as m, \
                    mock.patch.object(pack, "review_inputs", return_value=([], reviews)), mock.patch.object(pack, "rec"):
                flow.ingest(mock.MagicMock(), {"id": "x"}, {"id": 1, "type": "review_unprimed", "stage": "3-build", "input": '{"job": 7}'}, "r", dict(out))
            self.assertEqual(m["decided"].call_args.args[4:6], (want, [bad] * (want == "REVISE")))
        with mock.patch.multiple(flow, job_of=mock.Mock(return_value=dict(job)), now=mock.Mock(return_value=mock.Mock(running=["7/WP-01"])), plan_of_job=mock.Mock(return_value=["review_primed", "review_unprimed"]), decided=mock.DEFAULT, end=mock.DEFAULT) as m, \
                mock.patch.object(pack, "review_inputs", return_value=([], reviews[1:])), mock.patch.object(pack, "rec"):   # the first one was cancelled
            flow.ingest(mock.MagicMock(), {"id": "x"}, {"id": 1, "type": "review_unprimed", "stage": "3-build", "input": '{"job": 7}'}, "r", dict(out))
        self.assertFalse(m["decided"].called)
        self.assertEqual(m["end"].call_args.args[3:5], ("lost", "no complete review by review_primed"))

    def test_the_marks_of_the_reviewers_differ(self):
        self.assertEqual({n: pack.marks()[n] for n in ("review_primed", "review_unprimed", "review_ux")}, {"review_primed": "P", "review_unprimed": "U", "review_ux": "X"})

    def test_the_blind_reviewer_and_the_judge_see_no_more_than_today(self):
        """Their rights stand in team.toml alone, so this test holds them.

        @relation(SF-REV-001, scope=function)"""
        for who, sees in (("review_unprimed", {"check", "files", "plan"}), ("adjudicator", {"work", "check", "files", "reviews"})):
            t = pack.TASK_TYPES[who]
            self.assertEqual((t["tools"], t["scope"], t.get("read_scoped"), set(pack.sees(who))), (["Read"], [], True, sees), who)
        self.assertFalse(any("reviews" in pack.sees(n) for n in pack.REVIEWING if n not in pack.JUDGES))

    def broken(self, old, new):
        d = Path(tempfile.mkdtemp(dir=BASE))
        self.addCleanup(shutil.rmtree, d)
        team = Path(shutil.copytree(ROOT / "factory/packs/software", d / "software", ignore=shutil.ignore_patterns("__pycache__")))
        text = (team / "team.toml").read_text()
        at = text.index(old[0]) if isinstance(old, tuple) else 0
        old = old[1] if isinstance(old, tuple) else old
        self.assertIn(old, text[at:])
        (team / "team.toml").write_text(text[:at] + text[at:].replace(old, new, 1))
        return " ".join(teams.problems(team))

    def test_the_checker_refuses_wide_rights_and_a_gate_without_a_review(self):
        blind = ("[roles.review_unprimed]", 'tools = ["Read"]')
        self.assertIn("reviews and may use Write, WebFetch", self.broken(blind, 'tools = ["Read", "Write", "WebFetch"]'))
        self.assertEqual("", self.broken(blind, 'tools = ["Read", "WebFetch"]\nbeyond_reading = "it looks up known holes"'))
        first = ('run = "too_large"', 'agents = ["review_primed", "review_unprimed"]\ndecides = "adjudicator"\n')
        for new in ('agents = ["adjudicator"]\n', 'agents = ["review_primed"]\nlater = ["adjudicator"]\ndecides = "adjudicator"\n'):
            self.assertIn("'adjudicator' decides over reviews", self.broken(first, new))
        self.assertIn("nobody in 'agents'", self.broken(first, 'agents = []\ndecides = "adjudicator"\n'))

    def old_way(self, *reviewers):
        """The third round of Build in a project of the old way: (type, status, has a review)."""
        con = db.connect(Path(tempfile.mkdtemp(dir=os.environ["FACTORY_STATE"])) / "ledger.sqlite")
        self.addCleanup(con.close)
        con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('p1','software','l','P','3-build','exploratory','/x','project',0)")
        for t, status, said in (("green_check", "done", False), *reviewers, ("adjudicator", "running", False)):
            con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES('p1',?,'3-build','{\"round\": 3}',?,'round',0)", (t, status))
            if said:
                con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','review','3-build',?,'runner',0)", (json.dumps({"reviewer": t, "round": 3, "verdict": "ACCEPT", "findings": [{"id": "F1"}]}),))
        out = {"handoff": "", "hips": [], "not_verified": [], "verdict": "ACCEPT", "upheld": [], "notes": "", "route": "this stage",
               "dismissed": [{"id": f["id"], "why": "no"} for r in pack.review_inputs(con, "p1", "3-build", 3)[1] for f in r["findings"]]}
        task = {"id": 9, "type": "adjudicator", "stage": "3-build", "input": '{"round": 3}'}
        with mock.patch.object(pack, "changed_files", return_value=[]):
            refused = pack.check_output(con, {"id": "p1"}, task, out, Path("/"))
        return " ".join(refused), [f["id"] for r in pack.review_inputs(con, "p1", "3-build", 3)[1] for f in r["findings"]]

    def test_nobody_decides_when_a_reviewer_was_cancelled(self):
        two = ("review_primed", "done", True), ("review_unprimed", "done", True)
        self.assertEqual(self.old_way(*two, ("review_ux", "done", True))[0], "")
        self.assertIn("no complete review of this round by ['review_ux']", self.old_way(*two, ("review_ux", "cancelled", False))[0])

    def test_a_reviewer_who_left_the_team_still_counts_in_its_round(self):
        three = [(t, "done", True) for t in ("review_primed", "review_unprimed", "review_ux")]
        self.assertIn("by ['security']", self.old_way(*three, ("security", "failed", False))[0])
        self.assertEqual(self.old_way(*three, ("security", "done", True)), ("", ["P-F1", "U-F1", "X-F1", "security-F1"]))

    def test_the_size_counts_the_charter_of_any_writer(self):
        con = db.connect(Path(tempfile.mkdtemp(dir=os.environ["FACTORY_STATE"])) / "ledger.sqlite")
        self.addCleanup(con.close)
        for kind, body, writer in (("charter", {"text": "word " * 1000}, "cli"), ("requirements", {"requirements": [{"id": "REQ-001", "statement": "word " * 1600, "acceptance": []}]}, "runner")):
            con.execute("INSERT INTO records(project, kind, body, writer, created) VALUES('p1',?,?,?,0)", (kind, json.dumps(body), writer))
        self.assertEqual((pack.size_now(con, "p1")["words_allowed"], pack.too_large(con, "p1")), (1500, True))

    def test_the_profile_says_what_differs(self):
        page = (ROOT / "docs" / "teams" / "software.md").read_text()
        for text in ("so does the one who decides", "cut once for this charter", "no reviewer has that as its only task", "one more review by all reviewers", "whoever wrote it"):
            self.assertIn(text, page)
        brief = {s["id"]: teams.reviews_of(s)[-1]["brief"] for s in pack.TEAM["steps"]}
        self.assertTrue(all("false_green" in brief[s] for s in ("2-tests", "3-build", "4-verify", "5-release")))   # the blind reviewer looked for these in each of them before

    def test_a_round_ends_with_the_reviewers_it_began_with(self):
        task = {"project": "x", "type": "adjudicator", "stage": "1-design", "input": "{}"}
        with mock.patch.object(flow, "job_of", return_value={"id": 7}), mock.patch.object(flow, "plan_of_job", return_value=["review_primed", "adjudicator"]):
            self.assertEqual(pack.asked(None, task), ["review_primed"])   # the gate names two today

    def test_a_change_of_the_definition_is_a_change_of_the_code(self):
        """A worker that began before starts again with the new gates."""
        from factory.core import runner
        with tempfile.TemporaryDirectory() as d, mock.patch.object(runner, "CODE_ROOT", Path(d)):
            (Path(d) / "team.toml").write_text("a = 1")
            before = runner.code_sha()
            (Path(d) / "team.toml").write_text("a = 2")
            self.assertNotEqual(runner.code_sha(), before)


if __name__ == "__main__":
    unittest.main()
