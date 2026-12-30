"""The profile of a team (core/profile.py): made from the settings that run, true to the sandbox commands, and up to date in docs/teams."""
import ast
import contextlib
import inspect
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-profile-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from factory.core import analysis, hips, profile, profile_text, runner, team_view, teams  # noqa: E402
from factory.packs.experiment import grading, harness  # noqa: E402
from factory.packs.software import build  # noqa: E402

INCLUDED = ["discovery", "experiment", "research", "software"]


def tearDownModule():
    shutil.rmtree(TMP, ignore_errors=True)


def example():
    return Path(shutil.copytree(ROOT / "docs" / "examples" / "translation", Path(tempfile.mkdtemp(dir=TMP)) / "translation", ignore=shutil.ignore_patterns("__pycache__")))


def change(folder, file, old, new):
    text = (folder / file).read_text()
    assert old in text, old
    (folder / file).write_text(text.replace(old, new, 1))


class Profiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = {n: profile.profile(teams.PACKS / n) for n in INCLUDED}
        cls.w = {n: {w["name"]: w for w in p["workers"]} for n, p in cls.p.items()}

    def test_same_form_and_up_to_date(self):
        """@relation(SF-TEAM-001, scope=function)"""
        for n, p in self.p.items():
            text = profile_text.page(p)
            self.assertEqual(re.findall(r"(?m)^## (.+)$", text), profile_text.HEADINGS)
            self.assertIn(profile.FRESH, text)
            self.assertEqual((ROOT / "docs" / "teams" / f"{n}.md").read_text(), text, f"docs/teams/{n}.md is old: run `factory teams docs`")
            self.assertNotRegex(text, "[;\u2013\u2014]")
            self.assertIn(f"docs/teams/{n}.md", (teams.PACKS / n / "README.md").read_text())

    def test_rights_are_those_of_the_task_types(self):
        """@relation(SF-TEAM-001, scope=function)"""
        for n in INCLUDED:
            types = profile.code(teams.PACKS / n).TASK_TYPES
            self.assertEqual(set(self.w[n]), set(types))
            for k, w in self.w[n].items():
                t = types[k]
                self.assertEqual(w["tools"] + w["tools_off"], list(t.get("tools", [])))
                self.assertEqual((w["writes"], w["turns"], w["usd"]), (list(t.get("scope", [])), t.get("max_turns", 0), t.get("max_budget_usd") or 0))
        source = inspect.getsource(runner)
        self.assertIn(f'tt.get("timeout_s", {profile.TIME_S})', source)
        self.assertIn(f'tt.get("model", "{profile.MODEL}")', source)
        self.assertIn("--no-session-persistence", source)   # an agent cannot remember an earlier task

    def test_places_in_a_sandbox_are_those_of_the_real_command(self):
        """@relation(SF-TEAM-001, scope=function)"""
        def said(team, name):
            return set(next(b for b in self.p[team]["boxes"] if b["name"] == name)["places"])

        def real(cmd):
            n = {"--ro-bind": 2, "--ro-bind-try": 2, "--bind": 2, "--tmpfs": 1, "--overlay": 3}
            return {str(cmd[i + n[x]]) for i, x in enumerate(cmd) if x in n} - set(profile.PLUMBING)

        def catch(cmd, *a, **k):
            seen.append([str(x) for x in cmd])
            raise InterruptedError
        d, seen = Path(tempfile.mkdtemp(dir=TMP)), []
        for x in ("wt/.git", "job", "browser", "data"):
            (d / x).mkdir(parents=True)
        (d / "words.csv").write_text("")
        with mock.patch.object(build, "run_capped", catch), mock.patch.object(build, "CACHE", d / "cache"), mock.patch.object(build, "own_uv", lambda: "/x/uv"), mock.patch.object(build, "git_state", lambda wt: None):
            for more in ({"network": True}, {"overlay": True, "browser_dir": d / "browser", "job": d / "job"}):
                with self.assertRaises(InterruptedError):
                    build.bwrap(["true"], d / "wt", ".", d / "out", **more)
        got = {p for c in seen for p in real(c)}
        self.assertEqual(got - said("software", "build.bwrap"), set())
        self.assertEqual({p for p in said("software", "build.bwrap") - got if not p.startswith("/etc/")}, set())   # some files of /etc are not on every computer
        seen.clear()
        with mock.patch.object(analysis.subprocess, "Popen", catch), self.assertRaises(InterruptedError):
            analysis.run(d / "words.csv", {"set": d / "data"}, d / "out2", {"venv": "/v", "python_home": "/p"}, vocabulary=d / "words.csv", ckpt=d / "data", extra={"/job/harness.json": d / "words.csv"})
        self.assertEqual({{"/v": "<venv>", "/p": "<python_home>", "/data/set": "/data/<name>", "/job/harness.json": "<dst>"}.get(p, p) for p in real(seen[0])}, said("research", "analysis.run"))
        self.assertEqual(real(grading.sandbox_cmd(d)), said("experiment", "grading.sandbox_cmd"))
        with mock.patch.object(harness, "access_of", lambda c: "app-only"), mock.patch.object(harness, "sandbox_env", lambda *a: {}), mock.patch.object(harness, "claude_args", lambda *a: []):
            self.assertEqual(real(harness.sandbox_cmd("/usr/bin/true", "/x", "/y", "/z", {}, {}, "api_key")), said("experiment", "harness.sandbox_cmd"))

    def test_risk(self):
        """@relation(SF-TEAM-003, scope=function)"""
        base = {"kind": "agent", "tools": [], "agent_code": "", "online": "", "pays": False}
        for more, level in (({}, 1), ({"tools": ["Read", "Glob"]}, 1), ({"agent_code": "closed"}, 2), ({"tools": ["WebFetch"]}, 3), ({"online": "to ask. Held"}, 3), ({"agent_code": "closed", "online": "to install. Held"}, 3),
                            ({"tools": ["Read", "WebSearch"]}, 4), ({"agent_code": "online", "online": "to ask. Held"}, 4), ({"pays": True, "online": "x. Held"}, 4)):
            self.assertEqual(profile.rate({**base, **more})[0], level, more)
        self.assertEqual({n: (p["risk"]["level"], p["risk"]["workers"]) for n, p in self.p.items() if p["risk"]["level"] == 4}, {"research": (4, ["scout", "verify", "novelty"]), "experiment": (4, ["trial"])})
        self.assertEqual((self.p["discovery"]["risk"]["level"], self.p["software"]["risk"]["level"]), (3, 3))
        self.assertEqual([x["name"] for x in self.p["research"]["risk"]["after_yes"]], ["gpu_script"])

    def test_levels_and_answers_of_questions(self):
        """@relation(SF-TEAM-001, scope=function)"""
        q = {n: {x["id"]: x for x in p["people"]} for n, p in self.p.items()}
        self.assertEqual((q["software"]["hang"]["levels"], q["software"]["hang"]["who"]), ([4], "owner"))
        self.assertEqual((q["software"]["stuck"]["levels"], q["software"]["stuck"]["who"]), ([3], "judges"))
        self.assertEqual((q["software"]["disk_floor"]["who"], q["research"]["gpu_rent"]["levels"]), ("owner", [4]))
        self.assertFalse(any(x["who"] == "judges" for n in ("discovery", "research", "experiment") for x in q[n].values()))
        for n in INCLUDED:
            self.assertTrue(all(x["say"]["level"] for x in q[n].values()), n)
        self.assertEqual(sorted(profile.SCALE), sorted(hips.IMPORTANCE))

    def test_web_gets_the_same(self):
        d = {t["name"]: t for t in team_view.teams()["teams"]}
        for n in INCLUDED:
            self.assertEqual(d[n]["profile"], self.p[n])
            json.dumps(d[n]["profile"])


class Check(unittest.TestCase):
    """@relation(SF-TEAM-002, scope=class)"""

    def test_example_is_clean(self):
        f = example()
        self.assertEqual(profile.lacks(f), [])
        self.assertEqual(profile.profile(f)["risk"]["level"], 1)
        self.assertNotIn("factory.packs.translation", sys.modules)

    def test_a_tool_that_nobody_named(self):
        f = example()
        change(f, "team.toml", 'tools = ["Read"', 'tools = ["WebSearch", "Read"')
        self.assertTrue(any("'tools' in team.toml" in x for x in profile.lacks(f)), profile.lacks(f))
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertEqual(teams.main("check", [f]), 1)
        self.assertIn("The factory runs with pack.py", o.getvalue())

    def test_network_and_sandbox_that_nobody_named(self):
        f = example()
        name = next(r["program"] for r in teams.load(f)["roles"].values() if "program" in r)
        node = next(n for n in ast.parse((f / "pack.py").read_text()).body if isinstance(n, ast.FunctionDef) and n.name == name)
        lines = (f / "pack.py").read_text().split("\n")
        body = node.body[1] if ast.get_docstring(node) else node.body[0]
        lines.insert(body.lineno - 1, "    helper()")
        (f / "pack.py").write_text("\n".join(lines) + '\n\ndef helper():\n    import urllib.request\n    box = ["bwrap", "--ro-bind", "/x", "/strange", "true"]\n    return urllib.request.urlopen, box\n')
        bad = " ".join(profile.lacks(f))
        self.assertIn("can reach the network (pack." + name + " > pack.helper)", bad)
        self.assertIn("starts a sandbox", bad)
        role = next(n for n, r in teams.load(f)["roles"].items() if "program" in r)
        change(f, "team.toml", f"[roles.{role}]\n", f'[roles.{role}]\nsandbox = "x"\nonline = "to ask. Held by nothing"\n')
        self.assertIn("does not say what '/strange' is", " ".join(profile.lacks(f)))
        (f / "team.toml").write_text((f / "team.toml").read_text() + '\n[sandbox]\n"/strange" = "a place"\n')
        self.assertEqual(profile.lacks(f), [])
        self.assertEqual(profile.profile(f)["risk"]["level"], 3)

    def test_fields(self):
        for new, says in (('agent_code = "open"', "'agent_code' is"), ('agent_code = "online"', "so it needs 'online'"), ('online = "a"\noffline = "b"', "has both"), ('after_yes = "gpu_rnet"', "no such question")):
            f = example()
            role = next(iter(teams.load(f)["roles"]))
            change(f, "team.toml", f"[roles.{role}]\n", f"[roles.{role}]\n{new}\n")
            self.assertTrue(any(says in x for x in teams.problems(f)), (new, teams.problems(f)))

    def test_show(self):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertEqual(teams.main("show", ["software"], as_json=True), 0)
        self.assertEqual(json.loads(o.getvalue())["name"], "software")
        with self.assertRaises(SystemExit) as e:
            teams.main("show", ["sofware"])
        self.assertIn("software", str(e.exception))


if __name__ == "__main__":
    unittest.main()
