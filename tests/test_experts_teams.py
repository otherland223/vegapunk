"""The research and the experiment team ask an expert (factory/core/experts.py): from the request to the cards, with the real runner and a fake claude.

Run: python3 -m unittest tests.test_experts_teams
"""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="factory-experts-teams-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")   # before the first factory import
sys.path.insert(0, str(HERE.parent))
from tests.test_experiment import spec  # noqa: E402
from tests.test_phase3 import FULL, make_split  # noqa: E402
from factory import cli  # noqa: E402
from factory.core import db, experts, gates, interviews as iv, lifecycle, runner  # noqa: E402
from factory.packs.experiment import design as xd, pack as experiment  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402

OWNER = "owner, relayed by claude from the chat"
TOPIC = {"question": "Which difference matters?", "decides": "the bound", "options": [], "done_when": "a size is named", "assumption": "a fifth",
         "looked": [{"where": "README.md", "found": "nothing"}, {"where": "the card", "found": "nothing"}]}
ASK = {"purpose": "decide", "field": "choice tasks", "why": "The bound rests on it.", "cost_if_wrong": "The study answers nothing.", "sources": [], "topics": [TOPIC]}
CARD = {"topic": "T1", "type": "decision", "strength": "must", "statement": "A tenth matters.", "quotes": ["a tenth"]}
FOLLOWS = [{"card": "EC-01", "status": "follows", "where": "the bound", "why": ""}]
# around tests/fake_claude: the worker that asks adds the request without a card, and the answer with one
WRAP = '''#!/usr/bin/env python3
"""factory-fake-claude: tests/fake_claude, and the worker that may ask also asks and answers."""
import json, os, subprocess, sys
if "--version" in sys.argv:
    sys.exit(subprocess.run([sys.executable, FAKE, *sys.argv[1:]]).returncode)
prompt, schema = sys.stdin.read(), json.loads(sys.argv[sys.argv.index("--json-schema") + 1])["properties"]
p = subprocess.run([sys.executable, FAKE, *sys.argv[1:]], input=prompt, capture_output=True, text=True)
for line in p.stdout.splitlines():
    x = json.loads(line)
    if x.get("type") == "result" and "interview_request" in schema:
        x["structured_output"].update({"expert_cards": FOLLOWS} if '"EC-01"' in prompt else {"interview_request": ASK} if os.environ.get("FAKE_ASK") else {})
        if "interview_request" in x["structured_output"]:
            x["structured_output"]["interview_request"]["hold_stage"] = None if os.environ["FAKE_ASK"] == "none" else os.environ["FAKE_ASK"]
        if os.path.exists("analysis/plan.md") and '"EC-01"' in prompt:
            open("analysis/plan.md", "a").write("The bound is a tenth [EC-01] (psychologist).\\n")
    print(json.dumps(x))
sys.exit(p.returncode)
'''


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        (TMP / "bin").mkdir(exist_ok=True)
        fake = TMP / "bin/claude"
        fake.write_text(WRAP.replace("FAKE,", f"{str(HERE / 'fake_claude/claude')!r},").replace("FOLLOWS}", f"{FOLLOWS!r}}}").replace("ASK}", f"{ASK!r}}}"))
        fake.chmod(0o755)

    def setUp(self):
        env = mock.patch.dict(os.environ, {"PATH": f"{TMP / 'bin'}:{os.environ['PATH']}", "FAKE_TASKS": json.dumps({**FULL, "design_review": "critic_ok"})})
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "FACTORY_RUN_ID", "FACTORY_CHANNEL", "FAKE_ASK"):
            os.environ.pop(k, None)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def runs(self, pid):
        return [tuple(r) for r in self.con.execute("SELECT t.type, u.outcome FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND u.role!='interviewer' AND t.type!='split' ORDER BY u.started", (pid,))]

    def prompts(self, pid, worker):
        return [(runner.RUNS_ROOT / r[0] / "prompt.md").read_text() for r in self.con.execute(
            "SELECT u.id FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project=? AND t.type=? ORDER BY u.started", (pid, worker))]

    def begin(self, pid):
        """The talk runs. Returns the call that confirms its card."""
        rid = iv.listed(self.con, pid)[0]["record"]
        self.assertEqual(iv.approve(self.con, rid, "expert", "psychologist", 25, "en", [], OWNER, "test")["status"], "applied")
        self.assertTrue(iv.begin(self.con, rid))
        return lambda: iv.confirm(self.con, rid, [CARD], "s", "psychologist")

    def uses(self, pid):
        return [json.loads(r[0])["status"] for r in self.con.execute("SELECT body FROM records WHERE project=? AND kind='card_use'", (pid,))]


class Research(Base):
    def study(self, pid, on=True, stage="3-design"):
        cli.cmd_project(self.con, pid, pid, pid, stage, "exploratory", "charter")
        self.con.execute("UPDATE projects SET kind='project' WHERE id=?", (pid,))
        make_split(self.con, pid, f"test-{pid}-v1")
        if on:
            iv.switch_on(self.con, pid, "runner")

    def work(self, pid, n):
        for _ in range(n):
            runner.work(self.con, research, 1, pid)

    def test_from_the_question_to_the_cards(self):
        """The author of the plan asks, the design stage waits, and the next plan follows the card.
        @relation(SF-INT-019, scope=function)
        """
        self.study("ask")
        os.environ["FAKE_ASK"] = "3-design"
        lifecycle.queue_plan(self.con, research, "ask", "3-design", "exploratory")
        self.work("ask", 3)
        self.assertEqual((self.runs("ask"), self.proj("ask")["stage"]), ([("analysis_plan", "passed"), ("critic", "passed")], "3-design"))
        self.assertIn("the interview about choice tasks is not over", " ".join(gates.gate_status(self.con, research, "ask")["missing"]))
        self.assertIn("A card is never evidence", self.prompts("ask", "analysis_plan")[0])
        self.begin("ask")()
        self.work("ask", 2)
        lifecycle.tick(self.con, research)
        self.assertEqual((self.runs("ask")[2:], self.uses("ask"), self.proj("ask")["stage"]), ([("analysis_plan", "passed"), ("critic", "passed")], ["follows"], "4-access"))
        self.assertIn("A tenth matters.", self.prompts("ask", "critic")[-1])
        self.assertIn("[EC-01]", runner.git(self.proj("ask")["repo"], "show", "main:analysis/plan.md").stdout)
        self.assertNotIn("expert_cards", research.newest_runner(self.con, "ask", "plan")["body"])   # the blind critic gets this record

    def test_who_gets_the_cards(self):
        """Nobody who must stay blind and nobody who searches the web. A signed study gets nothing.
        @relation(SF-INT-019, scope=function)
        """
        self.study("who")
        iv.request(self.con, self.proj("who"), None, None, "analyst", {**ASK, "hold_stage": "3-design"})
        self.begin("who")()

        def readers():
            out = set()
            for n, (w, t) in enumerate(research.TASK_TYPES.items(), 1):
                if t.get("runner_task") or w in ("meta_audit", "synthesize_line"):
                    continue
                task = self.con.execute("SELECT ? AS id, ? AS type, '3-design' AS stage, '{}' AS input", (10 ** 6 + n, w)).fetchone()
                text = experts.add_to_prompt(self.con, research, self.proj("who"), task, research.build_prompt(self.con, self.proj("who"), task, {})[0])
                self.assertEqual("A tenth matters." in text, "A card is never evidence" in text, w)
                out |= {w} if "A tenth matters." in text else set()
            return out
        got = readers()
        self.assertEqual(got, {"analysis_plan", "critic", "lab_head", "interpret", "panel_primed"})
        self.assertFalse([w for w in got if {"WebSearch", "WebFetch"} & set(research.TASK_TYPES[w]["tools"])])
        self.con.execute("UPDATE projects SET mode='confirmatory' WHERE id='who'")
        self.assertEqual(readers(), set())

    def test_the_talk_always_holds_the_design(self):
        self.study("hold")
        os.environ["FAKE_ASK"] = "none"
        lifecycle.queue_plan(self.con, research, "hold", "3-design", "exploratory")
        self.work("hold", 1)
        self.assertEqual((self.runs("hold"), iv.listed(self.con, "hold")), ([("analysis_plan", "failed")], []))
        self.assertIn("`hold_stage` must be 3-design", self.con.execute("SELECT u.reason FROM runs u JOIN tasks t ON t.id=u.task WHERE t.project='hold' AND t.type='analysis_plan'").fetchone()[0])

    def test_advice_after_the_analysis_is_named_in_the_report(self):
        """Only the owner can start a talk that nothing waits for. The plan is opened again, and the report says so."""
        self.study("late", stage="5-analysis")
        said = lambda: [x for x in research.report_context(self.con, self.proj("late"))["limitations"] if "advice of an expert" in x]
        self.assertEqual(said(), [])
        iv.request(self.con, self.proj("late"), None, None, "owner", {**ASK, "hold_stage": None})
        self.begin("late")()
        self.assertEqual((self.proj("late")["stage"], len(said())), ("3-design", 1))


class Experiment(Base):
    def study(self, pid, did="d1"):
        experiment.init_project(self.con, pid, "trials")
        return experiment.add_design(self.con, pid, spec(did))

    def work(self, pid, n=1):
        runner.work(self.con, research, n, project=pid)

    def sign(self, pid, did, sha):
        self.con.execute("INSERT INTO owner_verdicts(project, stage, item, verdict, reviewed, note, created) VALUES(?,?,?,?,?,?,?)", (pid, "design", xd.sign_item(did, sha), "approve", 1, "t", time.time()))

    def state(self, pid, did="d1"):
        return " ".join(experiment.design_state(self.con, self.proj(pid), did)[2])

    def test_from_the_question_to_the_cards(self):
        """The critic of the design asks, no trial starts, and the next review answers the card.
        @relation(SF-INT-019, scope=function)
        """
        os.environ["FAKE_ASK"] = "experiment"
        did, sha = self.study("x-ask")
        self.work("x-ask")
        self.sign("x-ask", did, sha)
        self.assertEqual(self.runs("x-ask"), [("design_review", "passed")])
        self.assertIn("the interview about choice tasks is not over", self.state("x-ask"))
        with self.assertRaisesRegex(SystemExit, "is not over"):
            experiment.schedule(self.con, "x-ask", did)
        confirm = self.begin("x-ask")
        confirm()
        self.assertIn("has not reviewed design d1 with the expert's cards EC-01", self.state("x-ask"))
        self.work("x-ask")
        self.assertEqual((self.runs("x-ask"), self.uses("x-ask")), ([("design_review", "passed")] * 2, ["follows"]))
        self.assertIn("new_expert_cards", self.prompts("x-ask", "design_review")[-1])
        self.assertIn("sign again", self.state("x-ask"))   # the owner approves what the critic said last
        self.sign("x-ask", did, sha)
        self.assertEqual((self.state("x-ask"), len(experiment.schedule(self.con, "x-ask", did, limit=1))), ("", 1))

    def test_a_design_with_a_trial_stays_as_it_is(self):
        """@relation(SF-INT-019, scope=function)"""
        did, sha = self.study("x-late")
        self.work("x-late")
        self.sign("x-late", did, sha)
        experiment.schedule(self.con, "x-late", did, limit=1)
        iv.request(self.con, self.proj("x-late"), None, None, "owner", {**ASK, "hold_stage": "experiment"})
        self.assertEqual(self.state("x-late"), "")
        self.begin("x-late")()
        tasks = [tuple(r) for r in self.con.execute("SELECT type, status FROM tasks WHERE project='x-late' AND type!='interview' ORDER BY id")]
        self.assertEqual((self.state("x-late"), tasks), ("", [("design_review", "done"), ("trial", "queued")]))
        self.assertEqual([json.loads(r[0])["action"] for r in self.con.execute("SELECT body FROM records WHERE project='x-late' AND kind='interaction_point'")][-1], "cards_unread")

    def test_the_start_from_the_page_waits_too(self):
        did, sha = self.study("x-page")
        self.work("x-page")
        iv.request(self.con, self.proj("x-page"), None, None, "owner", {**ASK, "hold_stage": "experiment"})
        d = experiment.load_design(self.con, self.proj("x-page"), did)[0]
        with mock.patch.object(experiment, "load_design", return_value=({**d, "pilot": False}, sha, [])):
            res = experiment.start_design(self.con, "x-page", did, sha, 1, "x-page", OWNER, "test")
        self.assertIn("is not over", res.get("why", ""))
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM tasks WHERE project='x-page' AND type='trial'").fetchone()[0], 0)

    def test_a_project_from_before_is_unchanged(self):
        """@relation(SF-INT-019, scope=function)"""
        with mock.patch.object(iv, "switch_on"):
            did, sha = self.study("x-old")
        task = self.con.execute("SELECT * FROM tasks WHERE project='x-old'").fetchone()
        text = experiment.build_prompt(self.con, self.proj("x-old"), task, json.loads(task["input"]))[0]
        self.assertEqual(text, (experiment.PROMPTS / "design_review.md").read_text() + f"\n\nDesign to review: `designs/{did}/design.md` and `design.json`, sha256 {sha}.\n")
        self.assertIs(experts.result_schema(self.con, experiment, self.proj("x-old"), task, experiment.REVIEW_SCHEMA), experiment.REVIEW_SCHEMA)


if __name__ == "__main__":
    unittest.main()
