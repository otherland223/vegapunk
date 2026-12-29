"""The findings of the third review of the self-run change: conflicts and product defects that got lost, a run on an
unusable worktree, very deep folders, a flood of pictures (no claude, no network)."""
import json, os, subprocess, sys, time, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_software_selfrun as S  # noqa: E402
from test_software_review import tmp  # noqa: E402
from test_software_review2 import linked, head  # noqa: E402
from test_software_units import repo  # noqa: E402
from factory.core import hips, runner, sandbox  # noqa: E402
from factory.packs.software import build, pack  # noqa: E402

TT = {"schema": {}, "scope": ["**"], "tools": []}
DEEP = "import os\nfor i in range(60):\n    os.mkdir('d' * 200); os.chdir('d' * 200)\nopen('x', 'w').close()\nos.chmod('.', 0)"


class NothingLost(unittest.TestCase):
    def setUp(self):
        self.c = S.Conflicts()
        self.con, self.proj = self.c.build()

    def project(self):
        return self.con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()

    def drain(self):
        while self.c.queued(self.con):
            self.c.step(self.con, self.proj)

    def again(self):
        self.con.execute("DELETE FROM tasks WHERE status='queued'")
        self.con.execute("UPDATE projects SET stage='3-build'")
        pack.stage_plan_for(self.con, "p1", "3-build", "exploratory")
        return self.c.queued(self.con)

    def carried(self):
        return [c["item"] for c in pack.carried_conflicts(self.con, "p1")]

    def answer(self, action, choice, **body):
        r, b = next(x for x in hips.open_points(self.con, "p1") if x[1]["action"] == action)
        b.update(status="applied", answer=choice, **body)
        self.con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), r["id"]))
        return pack.apply_answer(self.con, r, b, choice)

    def test_more_rounds_for_another_reason_keep_the_conflict(self):
        """@relation(SF-HIP-008, SF-LAB-005, scope=function)"""
        con = self.con
        for _ in range(pack.MAX_REOPENS):
            con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','reopened',?,?)", (json.dumps({"to": "2-tests", "frm": "3-build"}), time.time()))
        time.sleep(0.01)
        self.c.step(con, self.proj, [S.conflict(item="REQ-077")])
        self.drain()
        self.assertEqual(pack.reopen(con, self.project(), "2-tests", None, {"why": "something else"}), "round_limit")
        self.assertEqual(self.answer("round_limit", "allow two more rounds"), "two more rounds")
        self.assertEqual(self.carried(), ["REQ-077"])
        self.assertNotIn(0, pack.built(con, "p1"))
        self.assertEqual(self.again(), [0])
        time.sleep(0.01)
        self.c.step(con, self.proj)
        self.assertEqual(self.carried(), [])   # its author looked again: settled

    def test_a_direction_on_another_question_keeps_the_conflict(self):
        """@relation(SF-HIP-008, scope=function)"""
        self.c.step(self.con, self.proj, [S.conflict(item="REQ-077")])
        self.drain()
        pack.point(self.con, "p1", "3-build", None, {"class": "design", "importance": 3, "action": "hip", "question": "q", "short": "x", "options": ["a", "b"],
                                                     "do_nothing_option": "a", "default": "a", "recommendation": "a", "blocking": True, "blocks": ["3-build"]})
        self.answer("hip", "other: direction from 3-build", note="use blue")
        self.assertEqual(self.carried(), ["REQ-077"])

    def test_a_direction_on_the_conflict_itself_answers_it(self):
        """@relation(SF-HIP-008, scope=function)"""
        self.c.step(self.con, self.proj, [S.conflict(item="REQ-077")])
        self.drain()
        self.answer(pack.CONFLICT_ACTION, "other: direction from 3-build", note="use blue")
        self.assertEqual(self.carried(), [])

    def test_a_conflict_in_every_package_builds_every_package_again(self):
        """@relation(SF-BLD-010, SF-HIP-008, scope=function)"""
        con = self.con
        for _ in range(4):
            self.c.step(con, self.proj)
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','green_check','3-build','{}','runner',?)", (time.time(),))
        con.execute("DELETE FROM tasks WHERE status='queued'")
        pack.queue(con, "p1", "3-build", ["implement"], {"round": 2, "wp_index": "all", "fix": {"x": 1}})
        time.sleep(0.01)
        self.c.step(con, self.proj, [S.conflict(item=f"REQ-08{i}", wp=f"WP-0{i}") for i in (1, 2, 3, 4)])
        pack.reopen(con, self.project(), "2-tests", None, {}, owner=True)
        self.assertEqual(self.again(), [0])

    def defect(self):
        """All packages built, the tests reopened, a product defect named there, back in the build: its task is queued."""
        for _ in range(4):
            self.c.step(self.con, self.proj)
        pack.reopen(self.con, self.project(), "2-tests", None, {})
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','test_suite','2-tests',?,'runner',?)",
                         (json.dumps({"tests": [], "unstable": [{"case": "REQ-001 a", "cause": "race", "owner": "product", "change": "none"}]}), time.time()))
        self.assertEqual(self.again(), ["all"])

    def given(self):
        """What the newest queued implement run reads about defects in the product."""
        t = self.con.execute("SELECT * FROM tasks WHERE type='implement' AND status='queued' ORDER BY id DESC LIMIT 1").fetchone()
        self.con.execute("UPDATE projects SET repo=?", (str(repo({"tests/a.py": "x"})),))
        text = pack.build_prompt(self.con, self.project(), t, json.loads(t["input"]))[0]
        return [u["case"] for u in json.loads(text.split("```json\n")[1].split("\n```")[0]).get("unstable_product_defects") or []]

    def test_a_product_defect_is_given_only_by_a_finished_run(self):
        """@relation(SF-BLD-012, scope=function)"""
        self.defect()
        for status in ("queued", "running", "hold", "failed", "cancelled", "quarantine"):
            self.con.execute("UPDATE tasks SET status=? WHERE id=(SELECT MAX(id) FROM tasks WHERE type='implement')", (status,))
            self.assertEqual(len(pack.product_defects(self.con, "p1")), 1, status)
            for stage in ("3-build", "5-release"):
                self.assertTrue([x for x in pack.gate_checks(self.con, "p1", stage) if "product defect" in x])
        self.assertEqual(self.again(), ["all"])
        self.assertEqual(self.given(), ["REQ-001 a"])
        time.sleep(0.01)
        self.c.step(self.con, self.proj)
        self.assertEqual(pack.product_defects(self.con, "p1"), [])
        self.assertFalse([x for x in pack.gate_checks(self.con, "p1", "5-release") if "product defect" in x])

    def test_every_other_round_over_all_packages_carries_the_defect(self):
        """@relation(SF-BLD-012, scope=function)"""
        self.defect()   # its task is cancelled by a direction on another question
        pack.point(self.con, "p1", "3-build", None, {"class": "design", "importance": 3, "action": "hip", "question": "q", "short": "x", "options": ["a", "b"],
                                                     "do_nothing_option": "a", "default": "a", "recommendation": "a", "blocking": True, "blocks": ["3-build"]})
        self.answer("hip", "other: direction from 3-build", note="use blue")
        self.assertEqual(self.given(), ["REQ-001 a"])
        time.sleep(0.01)
        self.c.step(self.con, self.proj)
        self.assertEqual(pack.product_defects(self.con, "p1"), [])
        self.assertEqual(self.again()[0], "green_check")   # given once, not twice

    def test_the_owner_can_overrule_the_route_of_a_conflict(self):
        """@relation(SF-HIP-008, SF-LAB-005, scope=function)"""
        self.c.step(self.con, self.proj, [S.conflict()])
        self.assertEqual(self.answer(pack.CONFLICT_ACTION, "reopen the tests stage"), "reopened")
        r = self.con.execute("SELECT * FROM records WHERE kind='interaction_point'").fetchone()
        self.assertIn("recorded", pack.apply_answer(self.con, r, json.loads(r["body"]), "reopen the tests stage"))   # it is there already
        self.assertEqual(pack.apply_answer(self.con, r, json.loads(r["body"]), "reopen the design stage"), "reopened")
        self.assertEqual(self.project()["stage"], "1-design")
        self.assertFalse(self.con.execute("SELECT 1 FROM tasks WHERE status='queued' AND stage='2-tests'").fetchone())


class Runs(unittest.TestCase):
    def test_a_run_on_an_unusable_worktree_ends_as_a_refused_run(self):
        """@relation(SF-SAF-003, scope=function)"""
        main, wt = linked({"a.txt": "a\n"})
        base = head(main)
        good = runner.run_problems(None, pack, None, {"type": "x"}, None, main, wt, base, TT, True, None)
        self.assertFalse([p for p in good if p.startswith("POLICY")])
        (wt / ".git").unlink()
        fake = mock.Mock(check_output=lambda con, proj, task, out, w: [pack.changed_files(w)] and [])
        bad = runner.run_problems(None, fake, None, {"type": "x"}, {}, main, wt, base, TT, True, None)
        self.assertTrue([p for p in bad if p.startswith("POLICY")], bad)
        self.assertTrue([p for p in bad if "cannot be read" in p], bad)

    def test_a_very_deep_folder_goes_back_to_the_author_and_leaves_nothing(self):
        """@relation(SF-SAF-003, scope=function)"""
        for overlay in (True, False):
            d, o = repo({"a": "a"}), tmp("o")
            with self.assertRaisesRegex(build.BuildError, "cannot be read"):
                build.bwrap(["python3", "-c", DEEP], d, ".", o / "s", overlay=overlay)
            self.assertEqual([p.name for p in o.iterdir()], ["s"])
            sandbox.rm_tree(d)
            self.assertFalse(d.exists())

    def test_only_declared_pictures_of_a_sane_size_are_taken(self):
        """@relation(SF-SAF-003, scope=function)"""
        o = tmp("o")

        def bwrap(argv, wt, rel, out, **k):
            for s, names in (("screens", ["a", "b", "planted"]), ("sheets", ["sheet-01", "sheet-02", "x"])):
                (Path(out) / s).mkdir(parents=True)
                for n in names:
                    (Path(out) / s / f"{n}.png").write_bytes(b"x")
            os.truncate(Path(out) / "screens/b.png", 100 << 20)
            return {"rc": 0, "seconds": 0, "stdout": "", "stderr": ""}
        m = {"screens": {"start": {"run": ["python3"]}, "shots": [{"name": n, "run": ["python3"]} for n in ("a", "b")]}}
        with mock.patch.object(build, "bwrap", bwrap), mock.patch.object(build, "browser", return_value="/bin/sh"):
            r = build.screens(m, "/x", o)
        self.assertEqual([Path(f).name for f in r["files"] + r["sheets"]], ["a.png", "sheet-01.png"])
        self.assertIn("4 pictures", r["problems"][0])
        self.assertIn("['b']", r["problems"][1])   # a declared view that nobody can see is a problem of the check, not a note



if __name__ == "__main__":
    unittest.main()
