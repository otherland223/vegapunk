"""Experts for every team (core/experts.py): a team that has only the declaration, one without it, and the discovery team.

Run: python3 -m unittest tests.test_experts
"""
import json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, types, unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-experts-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")   # before the first factory import
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from factory import cli  # noqa: E402
from factory.core import db, experts, gates, interviews as iv, lifecycle, points, runner, teams  # noqa: E402
from factory.packs.discovery import pack as discovery  # noqa: E402
from factory.packs.experiment import pack as experiment  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402
from factory.packs.software import pack as software  # noqa: E402

OWNER = "owner, relayed by claude from the chat"
ASK = {"purpose": "decide", "field": "law", "why": "The text is a contract.", "cost_if_wrong": "A wrong word binds.", "hold_stage": None, "sources": [],
       "topics": [{"question": "Which word?", "decides": "the title", "options": [], "done_when": "a word is named", "looked": [{"where": "charter", "found": "no"}, {"where": "source", "found": "no"}], "assumption": "bail"}]}
CARD = {"topic": "T1", "type": "decision", "strength": "must", "statement": "Say bail, not location.", "quotes": ["bail"]}
SCHEMA = {"type": "object", "properties": {"handoff": {"type": "string"}}, "required": ["handoff"]}
VERDICT = {**SCHEMA, "properties": {**SCHEMA["properties"], "verdict": {"type": "string"}}}


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def team(name, **more):
    """A team as a module: it writes, prints and reviews. Nothing in it knows of interviews."""
    m = types.ModuleType(f"factory.packs.{name}.pack")
    m.NAME, m.FIRST_STAGE = name, "0-plan"
    m.STAGES = {"0-plan": {"next": "1-write", "needs": []}, "1-write": {"next": "2-review", "needs": []}, "2-review": {"next": "reported", "needs": []}}
    m.TASK_TYPES = {"plan": {"role": "planner", "schema": SCHEMA}, "write": {"role": "writer", "schema": SCHEMA}, "print": {"role": "runner", "schema": SCHEMA}, "review": {"role": "critic", "schema": VERDICT}}
    m.stage_plan = lambda stage, mode: {"0-plan": ["plan"], "1-write": ["write", "print"], "2-review": ["review"]}[stage]
    m.__dict__.update(more)
    sys.modules[m.__name__] = m
    return m


ASKER = team("askers", EXPERTS={"asks": {"write": "1-write"}, "reads": ["review"]})
PLAIN = team("plain")


class Base(unittest.TestCase):
    n = 0

    def setUp(self):
        self.con = db.connect()
        self.addCleanup(self.con.close)
        env = mock.patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDECODE", "FACTORY_RUN_ID", "FACTORY_CHANNEL"):
            os.environ.pop(k, None)

    def make(self, stage="1-write", pack=ASKER, on=True):
        Base.n += 1
        pid, repo = f"ex{Base.n}-a", TMP / "repo"   # one repository for all: no test here writes a file
        if not repo.exists():
            cli.new_repo(repo)
        self.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, created, kind) VALUES(?,?,?,?,?,'exploratory',?,?,'project')", (pid, pack.NAME, f"ex{Base.n}", pid, stage, str(repo), time.time()))
        if on:
            iv.switch_on(self.con, pid, "runner")
        return self.proj(pid)

    def proj(self, pid):
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def task(self, p, tt, status="queued", stage=None):
        i = self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES(?,?,?,'{}',?,?)", (p["id"], tt, stage or self.proj(p["id"])["stage"], status, time.time())).lastrowid
        return self.con.execute("SELECT * FROM tasks WHERE id=?", (i,)).fetchone()

    def ran(self, p, tt, stage):
        """A run of this worker that passed."""
        t = self.task(p, tt, "done", stage)
        self.con.execute("INSERT INTO runs(id, task, role, started, ended, outcome, merged) VALUES(?,?,?,?,?,'passed',1)", (f"r{t['id']}", t["id"], tt, time.time(), time.time()))

    def talk(self, p, **new):
        """An approved talk that runs. Returns the call that confirms its card."""
        rid = iv.request(self.con, p, None, None, "writer", {**ASK, **new})
        self.assertEqual(iv.approve(self.con, rid, "expert", "lawyer", 25, "en", [], OWNER, "test")["status"], "applied")
        self.assertTrue(iv.begin(self.con, rid))
        return lambda **card: iv.confirm(self.con, rid, [{**CARD, **card}], "s", "lawyer")

    def queued(self, p):
        return [(r["type"], r["stage"]) for r in self.con.execute("SELECT type, stage FROM tasks WHERE project=? AND status='queued' ORDER BY created", (p["id"],))]

    def points(self, p):
        return [b for b in (json.loads(r[0]) for r in self.con.execute("SELECT body FROM records WHERE project=? AND kind='interaction_point'", (p["id"],))) if b.get("status") != "applied"]


class OnlyTheDeclaration(Base):
    def parts(self, p, tt, pack=ASKER, stage="1-write"):
        t = {"type": tt, "stage": stage, "input": "{}"}
        return experts.result_schema(self.con, pack, p, t, pack.TASK_TYPES[tt]["schema"]), experts.add_to_prompt(self.con, pack, p, t, "PROMPT")

    def test_who_gets_what(self):
        """@relation(SF-INT-013, scope=function)"""
        p = self.make()
        schema, text = self.parts(p, "write")
        self.assertEqual((set(schema["properties"]), schema["required"]), ({"handoff", "interview_request", "expert_cards"}, ["handoff"]))
        self.assertEqual(schema["properties"]["interview_request"]["anyOf"][0]["properties"]["hold_stage"]["anyOf"][0]["enum"], ["1-write"])
        self.assertTrue(text.startswith("PROMPT") and "You may ask for a talk" in text and "The expert cards" not in text)
        self.assertEqual(self.parts(p, "review"), (VERDICT, "PROMPT"))
        self.talk(p)()
        self.assertIn("The expert cards", self.parts(p, "write")[1])
        self.assertNotIn("You may ask", self.parts(p, "write", stage="0-plan")[1])   # it asks only in its step, and reads everywhere
        schema, text = self.parts(p, "review")
        self.assertTrue(schema is VERDICT and "Say bail" in text and "Check each claim in `use`" in text and "You may ask" not in text)
        self.assertEqual(self.parts(p, "plan"), (SCHEMA, "PROMPT"))

    def test_the_request_and_the_answers(self):
        """@relation(SF-INT-013, scope=function)"""
        p = self.make()
        t = self.task(p, "write", "running")
        said = lambda **out: "; ".join(experts.check(self.con, ASKER, p, t, {"handoff": "x", **out}))
        self.assertEqual((said(), said(interview_request=ASK), experts.check(self.con, ASKER, p, t, None)), ("", "", []))
        self.assertIn("different places", said(interview_request={**ASK, "topics": [dict(ASK["topics"][0], looked=[])]}))
        out = {"handoff": "x", "interview_request": ASK}
        experts.take(self.con, ASKER, p, t, None, out)
        self.assertEqual((out, [x["asked_by"] for x in iv.listed(self.con, p["id"])]), ({"handoff": "x"}, ["writer"]))
        rid = iv.listed(self.con, p["id"])[0]["record"]
        iv.approve(self.con, rid, "expert", "lawyer", 25, "en", [], OWNER, "test")
        iv.begin(self.con, rid)
        iv.confirm(self.con, rid, [CARD], "s", "lawyer")
        gate = lambda: " ".join(gates.gate_status(self.con, ASKER, p["id"])["missing"])
        self.assertIn("EC-01 of the expert has no answer at 1-write", gate())
        self.assertIn("no answer for EC-01", said())
        self.assertIn("nothing follows it yet", said(expert_cards=[{"card": "EC-01", "status": "not here", "where": "", "why": "x"}]))   # nobody after this step answers
        experts.take(self.con, ASKER, p, t, None, {"expert_cards": [{"card": "EC-01", "status": "follows", "where": "title", "why": ""}]})
        self.assertEqual(gate(), "")

    def test_a_team_or_a_project_without_it_is_unchanged(self):
        """@relation(SF-INT-019, scope=function)"""
        for pack, on in ((PLAIN, True), (ASKER, False)):
            p = self.make(pack=pack, on=on)
            self.talk(p)()
            t = self.task(p, "write", "running")
            out = {"interview_request": ASK, "expert_cards": []}
            self.assertEqual(self.parts(p, "write", pack), (SCHEMA, "PROMPT"))
            self.assertIs(self.parts(p, "write", pack)[0], SCHEMA)
            self.assertEqual(experts.check(self.con, pack, p, t, out), [])
            experts.take(self.con, pack, p, t, None, out)
            self.assertEqual((len(out), len(iv.listed(self.con, p["id"]))), (2, 1))
            self.assertEqual(gates.gate_status(self.con, pack, p["id"])["missing"], [])
            self.assertEqual([b["action"] for b in self.points(p)], ["cards_unread"] if pack is ASKER else [])   # its owner expects work from the cards


class LateCards(Base):
    def rounds(self, p):
        return [json.loads(r[0])["effect"] for r in self.con.execute("SELECT body FROM events WHERE project=? AND kind='card_round_started'", (p["id"],))]

    def test_the_step_that_asked_works_once_more(self):
        """@relation(SF-INT-019, scope=function)"""
        for stage in ("1-write", "2-review"):   # still there with nothing to do, and gone past it
            p = self.make(stage)
            self.ran(p, "write", "1-write")
            confirm = self.talk(p)
            if stage == "2-review":
                self.task(p, "review")
            confirm()
            self.assertEqual((self.proj(p["id"])["stage"], self.queued(p), self.rounds(p)), ("1-write", [("write", "1-write"), ("print", "1-write")], ["one more round at 1-write"]))
            text = experts.prompt(self.con, ASKER, p, {"type": "write", "stage": "1-write"})[1]
            self.assertEqual(text["expert_round"]["new"], [{"new_expert_cards": ["EC-01"]}])
            self.con.execute("UPDATE tasks SET status='done' WHERE project=?", (p["id"],))
            self.assertEqual((experts.changed(self.con, ASKER, self.proj(p["id"])), self.queued(p)), ("", []))   # once for each talk

    def test_the_author_is_still_to_come(self):
        p = self.make("0-plan")
        self.talk(p)()
        self.assertEqual((self.queued(p), self.rounds(p)), ([], ["the author at 1-write gets the cards"]))
        p = self.make()
        confirm = self.talk(p)
        self.task(p, "write")
        confirm()
        self.assertEqual((self.queued(p), self.rounds(p)), ([("write", "1-write")], ["the waiting round takes the cards"]))

    def test_nothing_moves_while_a_run_works(self):
        p = self.make("2-review")
        self.ran(p, "write", "1-write")
        confirm = self.talk(p)
        t = self.task(p, "review", "running")
        confirm()
        self.assertEqual((self.queued(p), self.rounds(p), self.proj(p["id"])["stage"]), ([], [], "2-review"))
        self.con.execute("UPDATE tasks SET status='done' WHERE id=?", (t["id"],))
        lifecycle.step(self.con, ASKER, p["id"])   # also when that run ended without a word: the gate is open, and the project does not slip away
        self.assertEqual((self.proj(p["id"])["stage"], self.queued(p)[0]), ("1-write", ("write", "1-write")))

    def test_a_question_or_a_held_task_comes_first(self):
        p = self.make("2-review")
        self.ran(p, "write", "1-write")
        confirm = self.talk(p)
        held = self.task(p, "review", "hold")
        confirm()
        self.assertEqual((self.rounds(p), self.queued(p)), ([], []))
        q = points.add(self.con, p["id"], "2-review", {"type": "decision", "blocking": True, "action": "hip", "short": "x", "question": "Which?", "options": ["a", "b"]})
        self.con.execute("UPDATE tasks SET status='done' WHERE id=?", (held["id"],))
        lifecycle.step(self.con, ASKER, p["id"])
        self.assertEqual((self.rounds(p), self.proj(p["id"])["stage"]), ([], "2-review"))
        self.con.execute("UPDATE records SET body=json_set(body, '$.status', 'applied') WHERE id=?", (q,))
        lifecycle.step(self.con, ASKER, p["id"])
        self.assertEqual(self.proj(p["id"])["stage"], "1-write")

    def test_no_work_planned_is_settled_by_the_round(self):
        p = self.make()
        self.ran(p, "write", "1-write")
        confirm = self.talk(p)
        points.add(self.con, p["id"], "1-write", {"type": "decision", "action": "idle:1-write", "short": "no work planned", "question": "?", "options": ["a", "b"]})
        confirm()
        self.assertEqual((self.points(p), len(self.queued(p))), ([], 2))

    def test_an_author_who_ran_meanwhile_has_them(self):
        p = self.make("2-review")
        confirm = self.talk(p)
        t = self.task(p, "review", "running")
        confirm()
        self.con.execute("UPDATE tasks SET status='done' WHERE id=?", (t["id"],))
        self.ran(p, "write", "1-write")
        self.assertEqual((experts.changed(self.con, ASKER, p), self.queued(p)), ("the author has taken the cards", []))

    def test_an_ended_project_tells_the_owner(self):
        """@relation(SF-INT-019, scope=function)"""
        p = self.make()
        confirm = self.talk(p)
        self.con.execute("UPDATE projects SET status='stopped' WHERE id=?", (p["id"],))
        confirm()
        experts.changed(self.con, ASKER, p)
        self.assertEqual((self.queued(p), [(b["action"], b["type"], "the project is stopped" in b["question"]) for b in self.points(p)]), ([], [("cards_unread", "information", True)]))

    def test_follow_the_card_reaches_the_author(self):
        """@relation(SF-INT-013, scope=function)"""
        p = self.make()
        self.talk(p)()
        self.con.execute("UPDATE tasks SET status='done' WHERE project=?", (p["id"],))
        self.ran(p, "write", "1-write")
        iv.use(self.con, p, "1-write", None, [{"card": "EC-01", "status": "departs", "where": "", "why": "x"}])
        r, = [r for r in self.con.execute("SELECT * FROM records WHERE project=? AND kind='interaction_point'", (p["id"],)) if json.loads(r["body"])["action"].startswith(iv.DEPARTURE)]
        self.assertEqual(iv.answered(self.con, r, {**json.loads(r["body"]), "note": "Please."}, iv.FOLLOW), "one more round at 1-write")
        self.assertEqual(experts.prompt(self.con, ASKER, p, {"type": "write", "stage": "1-write"})[1]["expert_round"]["new"], [{"follow_the_card": "EC-01", "owner_note": "Please."}])

    def test_discovery_goes_back_to_its_brief(self):
        """@relation(SF-INT-019, scope=function)"""
        p = self.make("3-review", discovery)
        self.ran(p, "brief", "2-brief")
        confirm = self.talk(p)
        self.task(p, "review_blind")
        confirm()
        self.assertEqual((self.proj(p["id"])["stage"], self.queued(p)), ("2-brief", [("brief", "2-brief")]))

    def test_the_hook_of_a_team_comes_first(self):
        own = team("ownway", EXPERTS=ASKER.EXPERTS, cards_changed=lambda con, proj: "my way")
        p = self.make(pack=own)
        self.ran(p, "write", "1-write")
        self.talk(p)()
        self.assertEqual((experts.changed(self.con, own, p), self.queued(p), experts.waiting(self.con, own, p)), ("my way", [], False))


class NewProjects(Base):
    def test_only_a_team_that_says_so(self):
        """@relation(SF-INT-019, scope=function)"""
        for pack, mode, on in ((ASKER, "exploratory", True), (ASKER, "confirmatory", False), (PLAIN, "exploratory", False)):
            lab = self.make(pack=pack, on=False)
            i = self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,'card','x',?,'runner',0)", (lab["id"], json.dumps({"id": "S01", "title": "t"}))).lastrowid
            pack.card_record = lambda con, lab, card: con.execute("SELECT * FROM records WHERE id=?", (i,)).fetchone()
            self.assertEqual(iv.is_on(self.con, lifecycle.spawn(self.con, pack, lab, "S01", mode, "t")), on, (pack.NAME, mode))

    def test_every_included_team_asks(self):
        """@relation(SF-INT-019, scope=function)"""
        self.assertEqual({p.NAME: experts.steps(p) for p in (research, discovery, software, experiment)},
                         {"research": ["3-design"], "discovery": ["2-brief"], "software": ["0-requirements", "1-design"], "experiment": ["experiment"]})


FAKE = '''#!/usr/bin/python3
"""factory-fake-claude: the example team with an expert. The translator asks once, leaves out the answer to the card once, then follows it."""
import json, os, shlex, subprocess, sys
from pathlib import Path
if "--version" in sys.argv:
    print("VERSION (Claude Code)"); sys.exit(0)
prompt, schema = sys.stdin.read(), json.loads(sys.argv[sys.argv.index("--json-schema") + 1])["properties"]
task = dict(kv.split("=", 1) for kv in os.environ["OTEL_RESOURCE_ATTRIBUTES"].split(","))["factory.task"]
hooks = json.loads(Path(sys.argv[sys.argv.index("--settings") + 1]).read_text())["hooks"]["PreToolUse"]
call = json.dumps({"tool_name": "Write" if task == "translate" else "Read", "tool_input": {"file_path": str(Path.cwd() / "translation.md"), "content": "x"}})
assert all(subprocess.run(shlex.split(h["command"]), input=call, text=True).returncode != 2 for m in hooks for h in m["hooks"])
card, tried = "Say bail" in prompt, Path(os.environ["HOME"]) / "tried"
if task == "translate":
    out = {"handoff": "translated"}
    Path("translation.md").write_text("Un bail.\\n\\nDeux.\\n" if card else "Un contrat.\\n\\nDeux.\\n")
    if not card:
        assert "interview_request" in schema and "You may ask for a talk" in prompt
        out["interview_request"] = ASK
    elif tried.exists():
        assert "expert_round" in prompt
        out["expert_cards"] = [{"card": "EC-01", "status": "follows", "where": "the title", "why": ""}]
    else:
        tried.touch()
else:
    assert "interview_request" not in schema
    out = {"handoff": f"card {card}", "verdict": "ACCEPT", "findings": []}
usage = {"input_tokens": 1, "output_tokens": 1}
print(json.dumps({"type": "assistant", "message": {"id": "m", "usage": usage}}))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": 1, "total_cost_usd": 0.01, "usage": usage, "modelUsage": {}, "session_id": "fake", "permission_denials": [], "structured_output": out}))
'''
TALK = '''
import sys
from factory.core import db, interviews as iv
con = db.connect()
rid = iv.listed(con, "texts-t1")[0]["record"]
assert iv.approve(con, rid, "expert", "lawyer", 25, "en", [], "owner:cli", "test")["status"] == "applied"
assert iv.begin(con, rid)
iv.confirm(con, rid, [CARD], "s", "lawyer")
'''


class WholeWay(unittest.TestCase):
    """The example team of docs/examples with the declaration from docs/TEAMS.md. Real runner and guard, a fake claude."""

    def start(self, more=""):
        """The first pilot. Returns the home, a function that runs a command there, and the ledger."""
        home = Path(tempfile.mkdtemp(dir=TMP))
        for d in ("factory", "bin"):
            shutil.copytree(ROOT / d, home / d, ignore=shutil.ignore_patterns("__pycache__"))
        folder = Path(shutil.copytree(ROOT / "docs/examples/translation", home / "factory/packs/translation"))
        lines, = re.findall(r"^```python\n(EXPERTS = .*?)^```", (ROOT / "docs/TEAMS.md").read_text(), re.M | re.S)
        (folder / "pack.py").write_text((folder / "pack.py").read_text() + "\n\n" + lines + more)
        toml = (folder / "team.toml").read_text()
        for w, say in (("translate", "asks"), ("review", "reads")):
            toml = toml.replace(f"[roles.{w}]\n", f'[roles.{w}]\nexpert = "{say}"\n')
        (folder / "team.toml").write_text(toml)
        self.assertEqual(teams.problems(folder), [])
        (home / "fake").mkdir()
        (home / "fake/claude").write_text(FAKE.replace("VERSION", runner.CLAUDE_VERSION).replace("= ASK", f"= {dict(ASK, hold_stage='0-translate')!r}"))
        (home / "fake/claude").chmod(0o755)
        (home / "charter.md").write_text("Translate into French.\n---\nOne.\n\nTwo.\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_", "CLAUDE"))}
        env.update(HOME=str(home), PATH=f"{home / 'fake'}:{env['PATH']}", FACTORY_PACK="translation", FACTORY_STATE=str(home / "state"), FACTORY_DISK_FLOOR="0", FACTORY_TEST_PROCESS="1")

        def run(*cmd):
            p = subprocess.run(cmd, cwd=home, env=env, capture_output=True, text=True, timeout=200)
            self.assertEqual(p.returncode, 0, p.stdout[-2000:] + p.stderr[-3000:])
        factory = str(home / "bin/factory")
        run(factory, "lab", "texts", "--title", "Texts", "--charter-file", str(home / "charter.md"))
        run(factory, "pilot")
        con = sqlite3.connect(home / "state/ledger.sqlite")
        con.row_factory = sqlite3.Row
        self.addCleanup(con.close)
        return factory, run, con

    def test_the_lines_of_the_page_are_enough(self):
        """@relation(SF-INT-013, SF-INT-019, scope=function)"""
        factory, run, con = self.start()
        runs = lambda: [(r[0], r[1]) for r in con.execute("SELECT t.type, u.outcome FROM runs u JOIN tasks t ON t.id=u.task ORDER BY u.started")]
        at = lambda: tuple(con.execute("SELECT stage, status FROM projects WHERE id='texts-t1'").fetchone())
        self.assertEqual((runs(), at()), ([("translate", "passed"), ("compare", "passed")], ("0-translate", "active")))   # the gate waits for the talk
        self.assertNotIn("interview_request", con.execute("SELECT body FROM records WHERE kind='translation'").fetchone()[0])
        run(sys.executable, "-W", "ignore", "-c", TALK.replace("CARD", repr(CARD)))
        run(factory, "pilot")
        self.assertEqual(runs()[2:], [("translate", "failed"), ("translate", "passed"), ("compare", "passed"), ("review", "passed")])
        self.assertEqual(at(), ("reported", "reported"))
        self.assertIn("no answer for EC-01", con.execute("SELECT reason FROM runs WHERE outcome='failed'").fetchone()[0])
        self.assertEqual([json.loads(r[0])["status"] for r in con.execute("SELECT body FROM records WHERE kind='card_use'")], ["follows"])
        self.assertIn("card True", con.execute("SELECT body FROM records WHERE kind='verdict'").fetchone()[0])
        self.assertEqual([r[0] for r in con.execute("SELECT body FROM events WHERE kind IN ('tick_error', 'lease_error')")], [])

    def test_the_hook_is_asked_after_every_run(self):
        _, _, con = self.start('\n\ndef cards_changed(con, proj):\n    db.event(con, "asked_hook", proj["id"])\n')
        self.assertEqual([con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("runs", "events WHERE kind='asked_hook'")], [2, 2])


if __name__ == "__main__":
    unittest.main()
