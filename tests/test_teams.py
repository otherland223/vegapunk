"""Team folders (docs/TEAMS.md): each team.toml says the same as its pack.py, and each mistake gets a clear sentence."""
import contextlib
import importlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import time
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-teams-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import team_testkit as kit  # noqa: E402
os.environ.pop("FACTORY_PACK", None)   # the reader of docs/TEAMS.md may have set it to a team of their own
from factory import cli, packs  # noqa: E402
from factory.core import db, hips, runner, teams  # noqa: E402
from factory.packs.discovery import pack as discovery  # noqa: E402
from factory.packs.experiment import pack as experiment  # noqa: E402
from factory.packs.research import pack as research  # noqa: E402
from factory.packs.software import baseline, flow, pack as software, size, state  # noqa: E402

INCLUDED = {"discovery": discovery, "research": research, "software": software, "experiment": experiment}
PACKS = {n: importlib.import_module(f"factory.packs.{n}.pack") for n in teams.folders()}   # your own team too, when there is one
# the functions that read what a step takes, when it is not build_prompt alone
READS = {"research": ["build_prompt", "signable"], "experiment": ["build_prompt", "design_state"], "software": ["build_prompt", "runner_context", "see_charter", "see_requirements", "see_design"]}
# the software team queues the build in parts: the packages first, then the check and the reviews
DRIFT = {"software": {"plan": lambda st, mode: software.round_plan(st) if st == "3-build" else software.stage_plan(st, mode), "not_ours": hips.TASK_TYPES}}


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def ONLY_INCLUDED(folder, names):
    """For copytree: no compiled files, and no team that somebody added to factory/packs."""
    return [n for n in names if n == "__pycache__" or (Path(folder) == teams.PACKS and (Path(folder) / n).is_dir() and n not in INCLUDED)]


def example(name="translation"):
    """A copy of the example team of docs/TEAMS.md."""
    return Path(shutil.copytree(ROOT / "docs" / "examples" / name, Path(tempfile.mkdtemp(dir=TMP)) / name, ignore=shutil.ignore_patterns("__pycache__")))


class SameAsCode(unittest.TestCase):
    """Fails when a team.toml and its pack.py drift apart."""

    @classmethod
    def setUpClass(cls):
        cls.team = {n: teams.load(teams.PACKS / n) for n in PACKS}
        cls.con = db.connect()

    def test_every_team_folder_is_covered(self):
        self.assertEqual({p.parent.name for p in teams.PACKS.glob("*/pack.py")}, set(PACKS))
        self.assertLessEqual(set(INCLUDED), set(PACKS))
        self.assertEqual({n: teams.problems(f) for n, f in teams.folders().items()}, {n: [] for n in PACKS})

    def test_steps_gates_and_workers(self):
        for n, pack in PACKS.items():
            with self.subTest(n):
                self.assertEqual(kit.drift(teams, self.team[n], pack, **DRIFT.get(n, {})), [])

    def test_the_comparison_sees_a_change(self):
        t = self.team["research"]
        for change in ({"modes": ["exploratory"]}, {"steps": t["steps"][:-1]}, {"steps": [dict(t["steps"][0], work=["scout"])] + t["steps"][1:]},
                       {"steps": [dict(t["steps"][0], judged=[])] + t["steps"][1:]}, {"steps": [dict(t["steps"][0], label="Q")] + t["steps"][1:]},
                       {"questions": t["questions"][1:]}, {"questions": [dict(t["questions"][0], judges=True)] + t["questions"][1:]},
                       {"roles": {**t["roles"], "critic": {k: v for k, v in t["roles"]["critic"].items() if k != "reviews"}}},
                       {"roles": {**t["roles"], "critic": dict(t["roles"]["critic"], tools=["Read", "Write"])}},
                       {"roles": {**t["roles"], "fetch": dict(t["roles"]["fetch"], program="split_task")}}):
            self.assertTrue(kit.drift(teams, {**t, **change}, research), change)

    def test_records_of_every_worker(self):
        t = self.team["research"]
        self.assertEqual({n: set(r["records"]) for n, r in t["roles"].items()}, kit.written(research))
        con = mock.Mock()
        for n, r in self.team["experiment"]["roles"].items():
            experiment.ingest(con, {"id": "x"}, {"type": n, "input": '{"design_id": "d", "design_sha": "s"}'}, "run", {"trial": {}, "export": {}})
            self.assertEqual([con.execute.call_args.args[1][1]], r["records"])

    def test_what_a_step_takes_is_read_by_the_code(self):
        for n, pack in PACKS.items():
            known = kit.words(pack, *READS.get(n, ["build_prompt"]))
            for mode in self.team[n]["modes"]:
                for s in teams.steps_in(self.team[n], mode):
                    self.assertEqual([k for k in s.get("takes", []) if k not in known], [], f"{n} {s['id']}")

    def test_limits(self):
        t = self.team["research"]
        names = {"fix_rounds": "fix_rounds", "revise": "revise", "lab_head_rounds": "lab_head_rounds"}
        self.assertEqual(set(t["limits"]), {*names, "projects_at_once"})
        for mode in t["modes"]:
            self.assertEqual({n: teams.limit(t, n, mode) for n in names}, research.LIMITS[mode])
        self.assertEqual(teams.limit(t, "projects_at_once", "exploratory"), research.MAX_ACTIVE_PER_LAB)
        self.assertEqual({n: x["value"] for n, x in self.team["experiment"]["limits"].items()},
                         {"approval_batch": experiment.START_BATCH, "small_run_usd": experiment.SMALL_RUN_USD, "small_run_week_usd": experiment.SMALL_RUN_WEEK_USD})
        t, p = self.team["software"], software
        self.assertEqual({n: x["value"] for n, x in t["limits"].items() if n != "author_retries"}, {
            "review_rounds": p.REVIEW_ROUNDS, "fix_rounds": p.DEFAULT_FIX_ROUNDS, "fix_rounds_in_all": p.PROJECT_FIX_CAP, "reopens": p.MAX_REOPENS, "stuck_after": p.STUCK_ROUNDS,
            "failed_checks_of_one_test": p.RETURN_CHECKS, "checks_without_a_version": baseline.HANG_CHECKS, "conflict_questions": p.MAX_CONFLICTS, "projects_at_once": p.MAX_ACTIVE_PER_LAB,
            "repairs_from_reports": state.REPAIRS, "cutting_rounds": 1, "words_of_requirements": size.PERCENT})
        self.assertEqual({s["id"]: s["limits"]["fix_rounds"] for s in t["steps"] if "limits" in s}, p.FIX_ROUNDS)
        self.assertEqual({n: x["value"] for n, x in self.team["discovery"]["limits"].items()},
                         {"review_rounds": discovery.REVIEW_ROUNDS, "key_sources": discovery.KEY_SOURCES, "searches": discovery.SEARCHES})
        proj, n = self.project("retries", "1-design"), 0
        while (r := p.on_check_failure(self.con, proj, {"id": 1, "type": "design", "stage": "1-design", "input": "{}"}, "bad form", "r")) != "hold":
            n += 1
            self.assertLess(n, 20, r)
        self.assertEqual(n, t["limits"]["author_retries"]["value"])

    def test_the_gates_are_those_of_the_code(self):
        """What team.toml says about the gates of the software team, against the tasks that the code starts for each kind of part.

        @relation(SF-LAB-015, scope=function)"""
        said, real = {}, {}
        for s in self.team["software"]["steps"]:
            for g in s["gate"]:
                for of in g["of"]:
                    x = said.setdefault((s["id"], of), {"program": [], "review": []})
                    x[g["kind"]] += [g["run"]] if g["kind"] == "program" else teams.reviewers([g])
        program = lambda ts: [t for t in ts if software.TASK_TYPES[t].get("runner_task") and t != "survey"]
        agents = lambda ts: [t for t in ts if t in software.REVIEWING]
        with mock.patch.object(flow, "proved_once", return_value=False):
            for of in flow.AUTHORS:
                made, seen = flow.plan_of(self.con, {"id": "x"}, "work", of, ["p"]), flow.plan_of(self.con, {"id": "x"}, "check", of, ["p"])
                again = flow.plan_of(self.con, {"id": "x"}, "review", of, ["p"])
                real[flow.STAGE_OF[of], of] = {"program": program(made) + (["too_large"] if of == "requirement" else []), "review": agents(seen if of != "package" else again)}
        for of in flow.BIG:
            plan = flow.plan_of(self.con, {"id": "x"}, of, of, [])
            real[flow.STAGE_OF[of], "product"] = {"program": program(plan), "review": agents(plan)}
        self.assertEqual(said, real)
        with mock.patch.object(flow, "proved_once", return_value=True):   # `later` in the gate of Tests
            self.assertEqual(flow.plan_of(self.con, {"id": "x"}, "check", "test", ["p"]), ["review_primed"])
            self.assertEqual(flow.plan_of(self.con, {"id": "x"}, "review", "plan", ["p"]), ["review_primed"])
            self.assertEqual(flow.plan_of(self.con, {"id": "x"}, "review", "offer", ["p"]), ["review_primed", "review_unprimed", "adjudicator"])
            self.assertEqual(flow.plan_of(self.con, {"id": "x"}, "check", "requirement", ["p"]), ["review_primed", "review_unprimed", "adjudicator"])

    def test_the_lab_head_may_plan_the_labs_work(self):
        self.assertLessEqual(set(self.team["research"]["lab"]["may_add"]), set(research.LAB_HEAD_TASKS))

    def project(self, pid, stage, mode="exploratory"):
        cli.cmd_project(self.con, pid, pid, "t", stage, mode, "charter")
        return self.con.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()

    def test_ways_back_of_research(self):
        run = {"send_back_to_writing": lambda p: research.send_back_to_writing(self.con, p["id"], [], "t"),
               "send_back_to_analysis": lambda p: research.send_back_to_analysis(self.con, p["id"], [], "t", 1),
               "send_back_to_design": lambda p: research.send_back_to_design(self.con, p["id"], "note", "t", 1, 1)}
        seen = 0
        for i, b in enumerate(self.team["research"]["back"]):
            mode = b.get("modes", ["exploratory"])[0]
            if b["code"] == "on_check_failure":
                p = self.project(f"back-{i}", b["from"][0], mode)
                author, tail, _ = research.author_round(self.con, p, b["by"][0], b["from"][0], "error")
                self.assertEqual(b["work"], [author] + tail, b["when"])
            elif b["code"] in run:
                p = self.project(f"back-{i}", b["from"][0], mode)
                run[b["code"]](p)
                self.assertEqual(self.con.execute("SELECT stage FROM projects WHERE id=?", (p["id"],)).fetchone()[0], b["to"])
                self.assertEqual(b["work"], [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project=? ORDER BY id", (p["id"],))], b["when"])
            else:
                self.assertIn(b["code"], ("ingest", "plan_next"))
                continue
            seen += 1
        self.assertEqual(seen, 9)

    def queued(self, pid):
        return [r[0] for r in self.con.execute("SELECT type FROM tasks WHERE project=? AND status='queued' ORDER BY id", (pid,))]

    def test_ways_back_of_software(self):
        t, seen = self.team["software"], 0
        self.assertEqual(t["lab"]["work"], software.round_plan(software.LAB_STAGE))
        for i, b in enumerate(t["back"]):
            for at in b["from"]:
                pid, step = f"sw-back-{i}-{at}", next((s for s in t["steps"] if s["id"] == b.get("to", at)), t["lab"])
                p = self.project(pid, software.LAB_STAGE if at == "lab" else at)
                if b["code"] == "too_large":   # a duty of flow.py: tests/test_software_flow.py
                    continue
                if b["code"] == "reopen":
                    self.assertEqual(software.reopen(self.con, p, b["to"], None, {}), "reopened")
                    self.assertEqual(self.con.execute("SELECT stage FROM projects WHERE id=?", (pid,)).fetchone()[0], b["to"])
                elif b["code"] == "new_round":
                    self.assertEqual(software.new_round(self.con, p, p["stage"], None, "review" if b["by"] == ["adjudicator"] else "fix", {}), "requeued")
                else:
                    self.assertEqual((b["code"], b["by"]), ("apply_answer", ["owner"]))
                    continue
                work, seen = b.get("work", step["work"]), seen + 1
                if at == "3-build" and "focus_check" in b["by"] and "to" not in b:   # the later ones follow when the earlier ones pass
                    self.assertEqual(work, ["implement", "focus_check", "green_check"] + software.review_tasks(at))
                    work = work[:1]
                self.assertEqual(self.queued(pid), work, (b["when"], at))
        self.assertEqual(seen, 27)

    def test_records_of_the_software_workers(self):
        out = {"handoff": "x", "hips": [], "all_pass": True, "verdict": "ACCEPT", "findings": [], "upheld": [], "residuals": [], "cards": [{}], "done": True, "requirements": []}
        for i, (n, r) in enumerate(self.team["software"]["roles"].items()):
            if n == "package_check":   # it belongs to a job of flow.py: tests/test_software_flow.py
                continue
            p = self.project(f"sw-rec-{i}", "0-requirements")
            stage = next((s["id"] for s in self.team["software"]["steps"] if n in s["work"] + s.get("may_add", [])), "lab")
            software.ingest(self.con, p, {"id": 0, "type": n, "stage": stage, "input": "{}"}, None, dict(out))
            kinds = {x[0] for x in self.con.execute("SELECT kind FROM records WHERE project=? AND writer='runner'", (p["id"],))}
            self.assertEqual(kinds - {"handoff"}, set(r["records"]), n)

    def test_agents_get_the_named_prompts(self):
        t, p = self.team["research"], self.project("prompts", "0-question")
        shared = (teams.PACKS / "research" / t["shared_prompt"]).read_text()
        for n in ("scout", "critic", "lab_head"):
            text, _ = research.build_prompt(self.con, p, {"id": 1, "type": n, "stage": "0-question", "input": "{}"}, {})
            self.assertTrue(text.startswith(shared) and (teams.PACKS / "research" / t["roles"][n]["prompt"]).read_text() in text, n)


class Contract(unittest.TestCase):
    def test_hooks_are_what_the_core_asks(self):
        asked = kit.asked(ROOT / "factory")
        self.assertEqual(asked - set(teams.HOOKS), set(), "the core asks for something HOOKS does not explain")
        self.assertEqual(set(teams.HOOKS) - asked, set(), "HOOKS explains something nobody asks for")

    def test_questions_of_the_core(self):
        self.assertEqual(set(kit.questions(sorted(p for p in (ROOT / "factory" / "core").glob("*.py") if p.name != "missions.py"))),   # these belong to a project of several teams
                         set(teams.CORE_QUESTIONS))

    def test_every_field_is_explained(self):
        page = (ROOT / "docs" / "TEAMS.md").read_text()
        for spec in (teams.TEAM, teams.STEP, teams.BACK, teams.ROLE, teams.QUESTION, teams.LIMIT, teams.PACKAGE, teams.GATE):
            for f in set(spec) - {"limits", "roles", "lab", "steps", "back", "questions", "package", "sandbox", "mode", *teams.MODES}:
                self.assertIn(f"`{f}`", page)
        for f in teams.PACKAGE:
            self.assertRegex(teams.__doc__, rf"(?m)^    {f} = ")
        for f in ("[[steps]]", "[lab]", "[[back]]", "[[questions]]", "[package]", "[sandbox]", "[roles.<name>]", "[limits.<name>]", "[steps.mode.<mode>]", *teams.CORE_QUESTIONS):
            self.assertIn(f"`{f}`", page)

    def test_every_field_is_used_by_a_team(self):
        files = teams.PACKS.glob("*/team.toml")
        used = {"team": set(), "role": set(), "work": set(), "back": set(), "limit": set(), "question": set()}
        for t in (tomllib.loads(f.read_text()) for f in files):
            used["team"] |= set(t)
            for key, rows in (("role", t["roles"].values()), ("back", t.get("back", [])), ("question", t.get("questions", [])), ("limit", t.get("limits", {}).values()),
                              ("work", [*t["steps"], *[m for s in t["steps"] for m in s.get("mode", {}).values()]])):
                used[key] |= {k for r in rows for k in r}
        for key, spec in (("team", teams.TEAM), ("role", teams.ROLE), ("work", teams.STEP), ("back", teams.BACK), ("limit", teams.LIMIT), ("question", teams.QUESTION)):
            self.assertEqual(set(spec) - used[key], {"beyond_reading"} if key == "role" else set(), key)   # no included reviewer needs more than reading


class Example(unittest.TestCase):
    """The team of docs/examples: the checker, the page, and the steps of "Make your own team" as they stand there."""

    def test_checker_code_and_page(self):
        folder = example()
        team = teams.load(folder)
        shown = re.findall(r"^```toml\n(.*?)^```", (ROOT / "docs" / "TEAMS.md").read_text(), re.M | re.S)
        self.assertEqual([b for b in shown if b not in (folder / "team.toml").read_text()], [], "the page shows a part that is not in the file")
        self.assertTrue(shown)
        with mock.patch.object(packs, "__path__", [str(folder.parent)]), mock.patch.dict(sys.modules):
            for m in [m for m in sys.modules if m.startswith("factory.packs.translation")]:
                del sys.modules[m]   # not a team of the same name in factory/packs
            pack = importlib.import_module("factory.packs.translation.pack")
        self.assertEqual(kit.drift(teams, team, pack), [])
        self.assertEqual({n: r["records"] for n, r in team["roles"].items()}, {n: [k] for n, k in pack.KIND.items()})
        self.assertEqual(teams.limit(team, "rounds", "exploratory"), pack.LIMIT)

    def test_make_your_own_team(self):
        """@relation(SF-CORE-001, scope=function)"""
        home = Path(tempfile.mkdtemp(dir=TMP))
        tree = lambda: {str(p.relative_to(home)): p.read_bytes() for d in ("factory", "bin") for p in sorted((home / d).rglob("*"))
                        if p.is_file() and "__pycache__" not in p.parts}
        for d in ("factory", "bin", "docs/examples"):
            shutil.copytree(ROOT / d, home / d, ignore=ONLY_INCLUDED)
        before = tree()
        fake = home / "fake" / "claude"
        fake.parent.mkdir()
        fake.write_text(kit.FAKE.replace("VERSION", runner.CLAUDE_VERSION))
        fake.chmod(0o755)
        steps = re.search(r"^## Make your own team$(.*?)^## ", (ROOT / "docs" / "TEAMS.md").read_text(), re.M | re.S).group(1)
        blocks = [textwrap.dedent(b) for b in re.findall(r"^ *```bash\n(.*?)^ *```", steps, re.M | re.S)]
        self.assertEqual(len(blocks), 5)

        def sh(script, **more):
            env = {k: v for k, v in os.environ.items() if not k.startswith(("FACTORY_", "FAKE_", "CLAUDE"))}
            env.update(HOME=str(home), PATH=f"{fake.parent}:{home / 'bin'}:{env['PATH']}", FACTORY_DISK_FLOOR="0", FACTORY_STATE=str(home / "state"),
                       FACTORY_TEST_PROCESS="1", **more)
            p = subprocess.run(["bash", "-e", "-c", script], cwd=home, env=env, capture_output=True, text=True, timeout=200)
            self.assertEqual(p.returncode, 0, p.stdout[-2000:] + p.stderr[-3000:])
            return p.stdout

        def ledger():
            con = sqlite3.connect(state / "ledger.sqlite")
            con.row_factory = sqlite3.Row
            self.addCleanup(con.close)
            return con
        self.assertIn("translation: ok, 2 steps, 3 workers", sh(blocks[0] + blocks[1]))
        sh(blocks[2] + blocks[3])
        state = home / ".local/share/factory-translation"
        con = ledger()
        done = [(r["type"], r["outcome"]) for r in con.execute("SELECT t.type, u.outcome FROM runs u JOIN tasks t ON t.id=u.task ORDER BY u.started")]
        # a paragraph is missing: a small round. The critic says REVISE: the way back. Then ACCEPT
        self.assertEqual(done, [(w, "passed") for w in ("translate", "compare", "translate", "compare", "review", "translate", "compare", "review")])
        p = con.execute("SELECT * FROM projects WHERE id='texts-t1'").fetchone()
        self.assertEqual((p["stage"], p["status"], p["pack"]), ("reported", "reported", "translation"))
        self.assertEqual((state / "projects/texts-t1/translation.md").read_text(), "Un.\n\nDeux !\n")
        self.assertEqual([r[0] for r in con.execute("SELECT kind FROM events WHERE kind IN ('tick_error', 'lease_error')")], [])
        seen = json.loads(sh(f"export FACTORY_PACK=translation FACTORY_STATE={state}\nfactory view overview --json"))
        self.assertEqual((seen["pack"], seen["terms"]["stage_labels"]), ("translation", ["Translate", "Review"]))
        # a critic that is never content: the third translation ends in one question, and the answer stops the project
        env = "export FACTORY_PACK=translation FACTORY_STATE=~/.local/share/factory-translation2\n"
        state = home / ".local/share/factory-translation2"
        sh(env + blocks[2].split("\n", 1)[1] + blocks[3], FAKE_NEVER="1")
        con = ledger()
        asked = con.execute("SELECT id, body FROM records WHERE kind='interaction_point'").fetchall()
        self.assertEqual([json.loads(r["body"])["action"] for r in asked], ["rounds_used"])
        sh(env + f"factory answer {asked[0]['id']} 'one more translation' --writer owner\nfactory pilot", FAKE_NEVER="1")
        asked = con.execute("SELECT id, body FROM records WHERE kind='interaction_point' ORDER BY id").fetchall()
        self.assertEqual(len(asked), 2)
        sh(env + f"factory answer {asked[1]['id']} 'stop the project' --writer owner")
        self.assertEqual(con.execute("SELECT status FROM projects WHERE id='texts-t1'").fetchone()[0], "stopped")
        after = tree()
        self.assertEqual({k: v for k, v in after.items() if not k.startswith("factory/packs/translation/")}, before)   # the core needs no change
        self.assertEqual({t["name"]: t for t in json.loads(sh("factory teams --json"))["teams"]}["translation"]["gates"]["exploratory"]["1-review"]["next"], "reported")


    def test_your_own_team_passes_these_tests(self):
        """Steps 1, 2, 5 and 6 in a copy: this file is green with the example as it is, and with a team of another name."""
        if os.environ.get("TEAMS_TEST_IN_COPY"):
            self.skipTest("this is the copy")
        home = Path(tempfile.mkdtemp(dir=TMP))
        for d in ("factory", "bin", "docs", "tests"):
            shutil.copytree(ROOT / d, home / d, ignore=ONLY_INCLUDED)
        steps = re.search(r"^## Make your own team$(.*?)^## ", (ROOT / "docs" / "TEAMS.md").read_text(), re.M | re.S).group(1)
        copy, check, _, _, test = [textwrap.dedent(b) for b in re.findall(r"^ *```bash\n(.*?)^ *```", steps, re.M | re.S)]

        def sh(script, ok=True, **more):
            env = {**{k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}, "PATH": f"{home / 'bin'}:{os.environ['PATH']}", "TEAMS_TEST_IN_COPY": "1",
                   "FACTORY_TEST_PROCESS": "1", "FACTORY_DISK_FLOOR": "0", "FACTORY_STATE": str(home / "state"), **more}
            p = subprocess.run(["bash", "-e", "-c", script], cwd=home, env=env, capture_output=True, text=True, timeout=200)
            self.assertEqual(p.returncode == 0, ok, p.stdout[-2000:] + p.stderr[-4000:])
            return p.stdout + p.stderr
        sh(copy + check)
        self.assertIn("OK", sh(test))
        new = home / "factory" / "packs" / "letters"
        (home / "factory" / "packs" / "translation").rename(new)
        self.assertIn("translation", sh(check, ok=False, FACTORY_PACK="translation"))   # half renamed: the check works and says what is left
        for f, name in (("team.toml", 'name = "%s"'), ("pack.py", 'NAME = "%s"')):
            text = (new / f).read_text()
            self.assertIn(name % "translation", text)
            (new / f).write_text(text.replace(name % "translation", name % "letters", 1))
        self.assertIn("letters: ok", sh(check, FACTORY_PACK="translation"))
        self.assertIn("FACTORY_PACK must be one of", sh("factory status", ok=False, FACTORY_PACK="translation"))
        sh("factory status", FACTORY_PACK="letters")
        self.assertIn("OK", sh(test, FACTORY_PACK="letters"))


class Command(unittest.TestCase):
    def run_it(self, *a, **k):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            rc = teams.main(*a, **k)
        return rc, o.getvalue()

    def test_list_check_json(self):
        rc, text = self.run_it()
        self.assertEqual(rc, 0)
        for n in PACKS:
            self.assertIn(f"{n}: ", text)
        self.assertIn("steps:   Requirements, Design, Tests, Build, Verify, Release", text)
        folder = example()
        self.assertEqual(self.run_it("check", [folder])[0], 0)
        (folder / "README.md").unlink()
        rc, text = self.run_it("check", [folder])
        self.assertEqual((rc, "README.md is missing" in text), (1, True))
        d = json.loads(self.run_it("list", as_json=True)[1])
        self.assertEqual([t["name"] for t in d["teams"]], sorted(PACKS))
        self.assertEqual({t["name"]: t["startable"] for t in d["teams"] if t["name"] in INCLUDED}, {"discovery": True, "experiment": False, "research": True, "software": True})
        self.assertEqual({t["name"]: t["team"] for t in d["teams"]}, {n: teams.load(teams.PACKS / n) for n in PACKS})

    def test_a_broken_team_stops_no_other(self):
        root = Path(tempfile.mkdtemp(dir=TMP))
        for n, text in (("good", '[[steps]]\nid = "0-a"\n'), ("helper", '[[steps]]\nstage = "x"\n'), ("broken", "name = "), ("odd", "steps = 3"), ("Bad-Name", "")):
            (root / n).mkdir()
            (root / n / "team.toml").write_text(text)
        self.assertEqual(set(teams.folders(root)), {"good", "helper", "broken", "odd"})
        self.assertEqual(teams.startable(root), ["good"])
        self.assertEqual([n for n in teams.startable() if n in INCLUDED], ["discovery", "research", "software"])


class Mistakes(unittest.TestCase):
    """One wrong line in the example team, one sentence that says what to do."""

    def wrong(self, old, new, says, file="team.toml", count=1):
        folder = example()
        text = (folder / file).read_text()
        self.assertIn(old, text)
        (folder / file).write_text(text.replace(old, new, count))
        bad = teams.problems(folder)
        self.assertTrue(any(says in b for b in bad), bad)
        with self.assertRaises(teams.TeamError) as e:
            teams.load(folder)
        self.assertIn(says, str(e.exception))
        return bad

    def test_missing_files(self):
        for f, says in (("README.md", "README.md is missing"), ("team.toml", "team.toml is missing"), ("pack.py", "pack.py is missing"),
                        ("prompts/review.md", "Role 'review' points to the prompt prompts/review.md, which does not exist")):
            folder = example()
            (folder / f).unlink()
            self.assertTrue(any(says in b for b in teams.problems(folder)), f)

    def test_unreadable_files(self):
        self.wrong('name = "translation"', "name = ", "team.toml cannot be read")
        self.wrong("NAME = ", "NAME == = ", "pack.py cannot be read", "pack.py")

    def test_fields(self):
        self.wrong("work = [", "wrok = [", "step '0-translate': unknown field 'wrok'. Did you mean 'work'?")
        self.wrong('purpose = "Translate one text without losing or adding anything."\n', "", "the field 'purpose' is missing")
        self.wrong('work = ["review"]', 'work = "review"', "'work' must be a list of texts")
        self.wrong("value = 3", 'value = "3"', "'value' must be a whole number")
        self.wrong('modes = ["exploratory"]', "modes = []", "'modes' is empty")

    def test_gates(self):
        """@relation(SF-LAB-015, scope=function)"""
        whole = '[[steps]]\nid = "1-review"'
        text = (example() / "team.toml").read_text()
        self.assertIn(whole, text)
        gate = lambda *lines: "".join("\n[[steps.gate]]\npasses = \"yes\"\n" + x + "\n" for x in lines) + "\n" + whole   # at the end of the first step
        for lines, says in ((['kind = "vote"'], "A gate knows program, review, person."), (['kind = "program"'], "a condition of kind program without 'run'"),
                            (['kind = "program"\nrun = "nobody"'], "its gate runs 'nobody'"), (['kind = "review"\nagents = ["translate"]'], "does not review"),
                            (['kind = "person"\nwho = "judge"'], "It can be owner or expert"), (['kind = "person"\nwho = "owner"\nrun = "translate"'], "has no 'run'"),
                            (['kind = "person"\nwho = "owner"'], "do not say the same about a condition of kind person")):
            self.wrong(whole, gate(*lines), says)
        for lines, says in (('agents = ["nobody"]\nbrief = "look"', "names the agent 'nobody', but there is no role"), ('agents = ["review"]\nlater = ["nobody"]\nbrief = "look"', "names the agent 'nobody'"),
                            ('agents = ["review"]', "a review without a 'brief'"), ('agents = []\nbrief = "look"', "nobody in 'agents'"), ('agents = ["review"]\ndecides = "review"\nbrief = "look"', "'review' decides over reviews, so it cannot stand in 'agents'"),
                            ('agents = ["review"]\nbrief = "look"', "Role 'review' reviews at a gate, so it needs 'sees'"), ('agents = ["review"]\nlater = []\nbrief = "look"', "nobody in 'later'")):
            self.wrong('verdict = "ACCEPT"\n', 'verdict = "ACCEPT"\n\n[[steps.gate]]\nkind = "review"\npasses = "yes"\n' + lines + "\n", says)
        for lines, says in (("turns = 5", "so it also needs 'sees'"), ('sees = ["card", "sun"]\nturns = 5\nminutes = 5\nusd = 1\nusd_usual = 0.5', "has no function see_sun")):
            self.wrong("reviews = true", "reviews = true\n" + lines, says)
        full = 'turns = 5\nminutes = 5\nusd = 1\nusd_usual = 0.5'
        self.wrong('reviews = true\n', f'reviews = true\nsees = []\n{full}\nbeyond_reading = "why"\n', "but it only reads")
        self.wrong("[roles.translate]", '[roles.translate]\nsees = ["card"]', "only an agent with 'reviews' can have")

    def test_gates_that_follow_from_the_other_fields(self):
        t = teams.load(teams.PACKS / "research")
        for s in teams.steps_in(t, "confirmatory"):
            kinds = [g["kind"] for g in teams.conditions(t, s)]
            self.assertEqual((kinds.count("program"), "review" in kinds, "person" in kinds), (len(s.get("checks", [])) + len(s.get("carried_checks", [])), bool(s.get("verdict")), bool(s.get("owner"))), s["id"])

    def test_name_modes_ends(self):
        self.wrong('name = "translation"', 'name = "texts"', "They must be the same")
        self.wrong('modes = ["exploratory"]', 'modes = ["exploratory", "quick"]', "Unknown mode 'quick'")
        self.wrong('ends = { exploratory = "reported" }\n', "", "does not say how a project in mode 'exploratory' ends")
        self.wrong('exploratory = "reported"', 'exploratory = "printed"', "cannot end as 'printed'")
        self.wrong('exploratory = "reported"', 'exploratory = "reported", confirmatory = "released"', "which the team does not have")

    def test_steps(self):
        self.wrong('id = "1-review"', 'id = "2-review"', "its id must start with '1-'")
        self.wrong('id = "1-review"', 'id = "0-translate"', "Two steps are called '0-translate'")
        self.wrong('label = "Review"', 'label = "Review"\nstage = "x"', "Some steps have a 'stage' and some do not")
        self.wrong('label = "Review"', 'label = "Review"\nmodes = ["confirmatory"]', "names the mode 'confirmatory', which the team does not have")
        self.wrong('work = ["review"]', 'work = ["reviews"]', "no role with that name. Did you mean 'review'?")
        self.wrong('work = ["review"]\ntakes = ["card", "translation"]\nverdict = "ACCEPT"', "", "nobody who works and no owner")

    def test_what_comes_in_and_out(self):
        self.wrong('makes = ["translation"]', 'makes = ["summary"]', "must make 'summary', but nobody in this step makes it")
        self.wrong('checks = ["comparison"]', 'checks = ["spelling"]', "needs the check 'spelling', but nobody")
        self.wrong('hands_over = ["translation"]', 'hands_over = ["glossary"]', "hands over 'glossary', but nobody")
        self.wrong('hands_over = ["translation"]', "", "Step '1-review' takes 'translation', but nothing before it hands that over")
        self.wrong('files = ["translation.md"]', 'files = ["notes.md"]', "must leave the file notes.md, but nobody in it may write there")
        self.wrong('verdict = "ACCEPT"', 'verdict = "ACCEPT"\njudged = ["draft"]', "judges 'draft', but no role makes such a record")
        self.wrong('as = "critic"', 'as = "reader"', "no critic or adjudicator works in it")

    def test_ways_back(self):
        self.wrong('to = "0-translate"', 'to = "0-draft"', "leads to '0-draft', but there is no such step")
        self.wrong('from = ["1-review"]', 'from = ["2-print"]', "leads from '2-print', but there is no such step")
        self.wrong('from = ["0-translate"]', 'from = ["0-translate"]\nto = "1-review"', "forward to '1-review'")
        self.wrong('by = ["review"]', 'by = ["translate"]', "is started by 'translate', who does not work in 1-review")
        self.wrong('limit = "rounds"', 'limit = "round"', "limit 'round', which is not under [limits]. Did you mean 'rounds'?")
        self.wrong('code = "again"', 'code = "agian"', "Did you mean 'again'?")
        self.wrong('limit = "rounds"', 'limit = "rounds"\nwork = ["review"]', "gives work to 'review', who does not work in step '0-translate'")
        self.wrong('limit = "rounds"', 'limit = "rounds"\nmodes = ["confirmatory"]', "names the mode 'confirmatory'")

    def test_package(self):
        """@relation(SF-PRJ-001, scope=function)"""
        good = '[package]\ntakes = ["order"]\ngives = "text"\nrecord = "translation"\nfiles = ["translation.md"]\n\n[limits.rounds]'
        folder = example()
        text = (folder / "team.toml").read_text()
        (folder / "team.toml").write_text(text.replace("[limits.rounds]", good))
        self.assertEqual(teams.problems(folder), [])
        for old, new, says in (('"translation"', '"translations"', "nobody in a step makes it. Did you mean 'translation'?"),
                               ('["translation.md"]', '["other.md"]', "no step must leave it"), ('["translation.md"]', '["*.md"]', "must be the path of one file"),
                               ('["translation.md"]', '["../translation.md"]', "must be the path of one file"), ('gives = "text"\n', "", "has 'record', but no 'gives'"),
                               ('record = "translation"\n', "", "needs 'record'"), ('gives = "text"', 'gives = "A text"', "is no name of a package"),
                               ("takes", "take", "[package]: unknown field 'take'. Did you mean 'takes'?")):
            self.assertIn(old, good)
            self.wrong("[limits.rounds]", good.replace(old, new), says)
        self.wrong("[limits.rounds]", "[package]\n\n[limits.rounds]", "neither what the team takes nor what it gives")

    def test_experts(self):
        """EXPERTS in pack.py is read without running it."""
        folder, line = example(), 'EXPERTS = {"asks": {"translate": "0-translate"}, "reads": ["review"]}'
        toml, code = (folder / "team.toml").read_text().replace("[roles.translate]", '[roles.translate]\nexpert = "asks"').replace("[roles.review]", '[roles.review]\nexpert = "reads"'), (folder / "pack.py").read_text()

        def says(line, toml=toml):
            (folder / "team.toml").write_text(toml)
            (folder / "pack.py").write_text(code + "\n" + line + "\n")
            return " ".join(teams.problems(folder))
        self.assertEqual(says(line), "")
        for old, new, want in (("0-translate", "0-translat", "no such step with a gate in mode 'exploratory'. Did you mean '0-translate'?"), ("0-translate", "1-review", "does not work there"),
                               ('"translate"', '"translator"', "no role with that name. Did you mean 'translate'?"), ('"review"', '"compare"', "which is a program"), ('"review"', '"reviews"', "Did you mean 'review'?"),
                               ('"reads"', '"read"', "unknown key 'read'. Did you mean 'reads'?"), ('{"translate": "0-translate"}', "{}", "at least one worker that asks"), ('{"translate"', '{NAME', "must be written out"),
                               ('["review"]', "[]", "Role 'review' has 'expert', but EXPERTS"), ('["review"]}', '["review"], "own_prompt": True}', "never calls experts.prompt")):
            self.assertIn(old, line)
            self.assertIn(want, says(line.replace(old, new)), new)
        self.assertIn("Role 'review' must have expert = \"reads\"", says(line, toml.replace('expert = "reads"', 'expert = "asks"')))
        self.assertIn("pack.py does not define EXPERTS", says(""))
        flat = "".join(('stage = "all"\n' + x if x.startswith("work") else x) for x in toml.splitlines(keepends=True))   # a team without gates holds the work itself
        for more, want in (("", True), ("\ndef cards_changed(con, proj):\n    return ''", False)):
            self.assertEqual("a stage without a gate" in says(line.replace("0-translate", "all") + more, flat), want)

    def test_chain(self):
        """@relation(SF-PRJ-001, scope=function)"""
        root = Path(tempfile.mkdtemp(dir=TMP))
        for n, table in (("first", 'gives = "text"\nrecord = "translation"\nfiles = ["translation.md"]'), ("second", 'takes = ["text"]'), ("third", 'takes = ["data"]')):
            shutil.copytree(example(), root / n)
            for f, old, new in (("team.toml", 'name = "translation"', f'name = "{n}"'), ("team.toml", "[limits.rounds]", f"[package]\n{table}\n\n[limits.rounds]")):
                (root / n / f).write_text((root / n / f).read_text().replace(old, new))
        self.assertEqual(teams.chain_problems(["first", "second"], root), [])
        self.assertEqual(teams.chain_problems(["third"], root), [])
        self.assertIn("does not take 'text', which the team 'first' gives. It takes data", teams.chain_problems(["first", "third"], root)[0])
        self.assertIn("gives no package", teams.chain_problems(["second", "third"], root)[0])
        self.assertIn("there is no team 'secnd'. Did you mean 'second'?", teams.chain_problems(["first", "secnd"], root)[0])
        self.assertIn("has no lab that starts from a charter", teams.chain_problems(["experiment"])[0])

    def test_limits_and_code_of_a_step(self):
        self.wrong('label = "Review"', 'label = "Review"\nlimits = { tries = 2 }', "sets the limit 'tries', which is not under [limits]")
        self.wrong('label = "Review"', 'label = "Review"\nlimits = { rounds = "2" }', "is not a whole number")
        self.wrong('label = "Review"', 'label = "Review"\ncode = ["LIMIT"]', "names the code 'LIMIT', but pack.py has no such function")
        self.wrong("value = 3", "exploratory = 3\nvalue = 3", "needs either one 'value' or one number for each mode")

    def test_roles(self):
        self.wrong('program = "compare_task"', 'program = "compare_tasks"', "no such function. Did you mean 'compare_task'?")
        self.wrong('program = "compare_task"', "", "must have either a 'prompt' (an agent) or a 'program'")
        self.wrong('program = "compare_task"', 'program = "compare_task"\ntools = ["Read"]', "cannot have agent tools")
        self.wrong('tools = ["Read", "Write"]', 'tools = ["Read", "Bash"]', "unknown tool 'Bash'")
        self.wrong('tools = ["Read", "Write"]', 'tools = ["Read"]', "no tool to write them")
        self.wrong('as = "critic"', 'as = "critic"\noutside = "nobody"', "'outside' is wrong")
        self.wrong("[roles.review]", '[roles.editor]\nas = "editor"\nprompt = "prompts/review.md"\nrecords = []\n\n[roles.review]', "Role 'editor' works in no step")
        self.wrong('starts_with = ["charter", "card"]', 'starts_with = ["charter", "card"]\nshared_prompt = "prompts/all.md"', "shared prompt prompts/all.md does not exist")
        self.wrong('prompt = "prompts/review.md"', 'prompt = "../review.md"', "must be a file in the team's prompts folder")
        folder = example()
        (folder / "prompts" / "old.md").write_text("x")
        self.assertIn("No role uses the prompt prompts/old.md.", teams.problems(folder))

    def test_any_wrong_type_gets_a_sentence_not_a_crash(self):
        folder = example()
        good = teams.load(folder)

        def places(x, path=()):
            for k, v in x.items() if isinstance(x, dict) else enumerate(x) if isinstance(x, list) else ():
                yield (*path, k)
                yield from places(v, (*path, k))
        for path in places(good):
            for junk in (3, True, "x", [1], [], {}, {"a": 1}, [{"a": 1}]):
                t = json.loads(json.dumps(good))
                at = t
                for k in path[:-1]:
                    at = at[k]
                at[path[-1]] = junk
                with mock.patch.object(teams.tomllib, "loads", return_value=t):
                    self.assertIsInstance(teams.problems(folder), list, (path, junk))

    def test_questions(self):
        self.wrong('id = "rounds_used"', 'id = "rounds_used"\nfrom = ["1-reviews"]', "is asked in '1-reviews', but there is no such step. Did you mean '1-review'?")
        self.wrong('id = "rounds_used"', 'id = "idle"', "the core asks this for every team")
        self.wrong('id = "rounds_used"', 'id = "rounds_used"\njudges = true', "does not define sweep")
        self.wrong('id = "rounds_used"', 'id = "rounds_used"\nmodes = ["confirmatory"]', "names the mode 'confirmatory'")
        self.wrong('three translations were not good enough"\ncode = "again"', 'x"\ncode = "agian"', "Question 'rounds_used' names the code 'agian'")
        self.wrong("[roles.translate]", '[[questions]]\nid = "rounds_used"\nwhen = "x"\n\n[roles.translate]', "Two questions are called 'rounds_used'")

    def test_a_lab_is_needed_and_programs_give_no_verdict(self):
        text = (example() / "team.toml").read_text()
        self.wrong(text[text.index("[lab]"):text.index("[[steps]]")], "", "there is no [lab]")
        self.wrong('as = "runner"', 'as = "runner"\nreviews = true', "Only an agent gives a verdict")

    def test_readme_headings(self):
        self.wrong("## Its stages", "## Stages", "exactly these headings", "README.md")

    def test_hooks(self):
        self.wrong("def ingest(", "def ingests(", "pack.py does not define ingest: write the records", "pack.py")
        self.wrong("RUNNER_TASKS = ", "RUNNER = ", "does not define RUNNER_TASKS", "pack.py")
        self.wrong("def stage_plan(", "def plan(", "does not define stage_plan", "pack.py")
        self.wrong('records = ["verdict"]', 'records = ["verdict"]\nread_limited = true', "does not define read_scope")
        self.wrong('records = ["verdict"]', 'records = ["verdict"]\nwrite_limited = true', "does not define write_scope")
        self.wrong("def card_record(", "def card(", "does not define card_record", "pack.py")
        self.wrong("def apply_answer(", "def answer(", "does not define apply_answer", "pack.py")
        self.wrong("FIRST_STAGE = ", "FIRST = ", "does not define FIRST_STAGE", "pack.py")

    def test_signed_steps_need_the_signing_hooks(self):
        folder = example()
        text = (folder / "team.toml").read_text().replace('modes = ["exploratory"]', 'modes = ["confirmatory"]').replace(
            'exploratory = "reported"', 'confirmatory = "released"').replace('label = "Review"', 'label = "Review"\nowner = "signs the text"')
        (folder / "team.toml").write_text(text)
        bad = teams.problems(folder)
        self.assertEqual({b.split(":")[0].rsplit(" ", 1)[1] for b in bad}, {n for n, (need, _) in teams.HOOKS.items() if need == "signed"})


if __name__ == "__main__":
    unittest.main()
