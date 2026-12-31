"""The state of a software project: the rules under random play, the parts read from papers and files, the sentence on the pages."""
import json, os, sys, tempfile, time, unittest
from pathlib import Path
from unittest import mock

BASE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "factory-test-tmp"
BASE.mkdir(parents=True, exist_ok=True)
os.environ["FACTORY_STATE"] = tempfile.mkdtemp(prefix="sw-state-unit-", dir=BASE)   # before the first factory import
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from factory.core import db, hips  # noqa: E402
from factory.packs.software import flow, pack, parts, size, state  # noqa: E402
import state_player  # noqa: E402
from test_software_units import repo  # noqa: E402


def broken(seconds, first=0):
    """The first rule that a random game breaks, or None."""
    end, seed = time.time() + seconds, first
    while time.time() < end:
        try:
            err, rec = state_player.play(state, seed)
        except Exception as e:
            err, rec = repr(e), []
        if err:
            return f"seed {seed}: {err}\n" + "\n".join(json.dumps(e) for e in rec[-25:])
        seed += 1


class RandomPlay(unittest.TestCase):
    def test_no_rule_breaks(self):
        """@relation(SF-LAB-009, scope=function)"""
        self.assertIsNone(broken(15))

    def test_the_player_notices_a_rule_that_is_gone(self):
        S = state.State
        for name, wrong in (("void", lambda s, p: None), ("free", lambda s, p, states: True), ("count", lambda s, t, good=False: None),
                            ("on_content", lambda s, f: s.set_parts(f["parts"])),   # what is gone is forgotten, what is set aside stays so
                            ("proof", lambda s, p: "passed" if S_proof(s, p) is None else S_proof(s, p)), ("open_repairs", lambda s: [])):
            S_proof = S.proof
            with self.subTest(name), mock.patch.object(S, name, wrong):
                self.assertIsNotNone(broken(8, 1))


def after(project, *facts):
    """The state after these facts. A finished project: every part has a passed check."""
    s, n = state.State(project), 0
    for p in list(s.order):
        n += 1
        s.add({"type": "start", "task": f"0/{n}", "kind": "check", "target": p, "part": p}).add({"type": "result", "task": f"0/{n}", "outcome": "passed"})
    for f in facts:
        s.add(f)
    return s


def product(**versions):
    p = {"REQ-1": ("requirement", []), "REQ-2": ("requirement", []), "offer:WP-1": ("offer", ["REQ-1"]), "check plan": ("plan", []), "test:1": ("test", ["REQ-1", "offer:WP-1"]),
         "test:2": ("test", ["REQ-2", "offer:WP-1"]), "WP-1": ("package", ["offer:WP-1", "test:1", "test:2"])}
    p = {k: v for k, v in p.items() if versions.get(k, "1") != ""}
    return {k: {"kind": kind, "depends": [d for d in on if d in p], "file": k, "version": versions.get(k, "1"), **({"offer": "offer:WP-1"} if kind == "package" else {})} for k, (kind, on) in p.items()}


class ReviewedErrors(unittest.TestCase):
    """What an independent review found.

    @relation(SF-LAB-011, scope=class)"""

    def test_a_requirement_that_was_set_aside_and_is_changed_counts_again(self):
        s = after(product(), {"type": "report", "id": 1, "parts": ["REQ-2"], "how": "shown"})
        s.set_aside(["REQ-2"])
        self.assertEqual(s.add({"type": "content", "parts": product()}).aside, {"REQ-2"})
        self.assertEqual(s.add({"type": "content", "parts": product(**{"REQ-2": "2"})}).aside, set())
        self.assertNotIn(s.parts["REQ-2"], state.DONE)

    def test_a_package_with_only_a_moved_file_is_not_built(self):
        """A new design gave WP-1 a file of another package. Its user waits until its own code has passed."""
        p = product(**{"WP-1": None})
        p["WP-2"] = {"kind": "package", "depends": ["offer:WP-1"], "file": "WP-2", "version": None, "offer": "offer:WP-2", "after": ["WP-1"]}
        moved = {**p, "WP-1": dict(p["WP-1"], version="only a moved file")}
        s = state.State(p)
        s.built = set(p) - {"WP-1", "WP-2"}
        s.free = lambda part, states, free=s.free: free(part, dict.fromkeys(p, "finished"))
        self.assertFalse(s.add({"type": "content", "parts": moved}).free("WP-2", {}))
        s.built.add("WP-1")
        self.assertTrue(s.free("WP-2", {}))

    def test_a_removed_part_waits_for_a_review(self):
        gone = product(**{"test:2": ""})
        s = after(product(), {"type": "report", "id": 1, "parts": ["test:2"], "how": "shown"}, {"type": "start", "task": "1/a", "kind": "author", "target": 1, "part": "test:2"},
                  {"type": "content", "parts": gone}, {"type": "result", "task": "1/a", "outcome": "written", "version": state.GONE})
        self.assertEqual((s.parts["test:2"], s.reports[1]["status"]), ("in repair", "decided"))
        self.assertIn({"kind": "review", "target": 1, "part": "test:2"}, s.ready())
        s.add({"type": "start", "task": "2/a", "kind": "review", "target": 1, "part": "test:2"}).add({"type": "result", "task": "2/a", "outcome": "passed"})
        self.assertEqual((s.reports[1]["status"], "test:2" in s.parts), ("closed", False))
        self.assertEqual(after(product(), {"type": "content", "parts": product(**{"REQ-2": ""})}).parts["REQ-2"], "in doubt")   # also outside a repair

    def test_a_round_that_failed_by_an_error_of_others_does_not_count(self):
        def rounds(outcome):
            facts = []
            for n in range(1, 4):
                facts += [{"type": "start", "task": f"{n}/WP-1", "kind": "work", "target": "WP-1", "part": "WP-1"}, {"type": "report", "id": n, "parts": ["test:1"], "how": "judged", "task": f"{n}/WP-1"},
                          {"type": "result", "task": f"{n}/WP-1", "outcome": "failed"}, {"type": "start", "task": f"j{n}", "kind": "judge", "target": n, "part": None}, {"type": "result", "task": f"j{n}", "outcome": outcome}]
            return after(product(), *facts).failed
        self.assertEqual(rounds("none"), {"part:WP-1": ["1/WP-1", "2/WP-1", "3/WP-1"]})
        self.assertEqual(rounds("error"), {"part:WP-1": []})


class Weight(unittest.TestCase):
    """@relation(SF-LAB-013, SF-LAB-014, scope=class)"""

    def test_a_fourth_report_waits_for_the_next_stage(self):
        s = state.State({k: v for k, v in product().items() if v["kind"] == "requirement"})   # not reviewed yet, so still in Requirements
        for n in range(1, 5):
            s.add({"type": "report", "id": n, "parts": ["REQ-1" if n % 2 else "REQ-2"], "how": "judged"})
            if n < 4:
                s.add({"type": "start", "task": f"judge/{n}", "kind": "judge", "target": n, "part": None})
                s.add({"type": "result", "task": f"judge/{n}", "outcome": "error"})
        self.assertTrue(s.held(s.reports[4]))
        self.assertNotIn({"kind": "judge", "target": 4, "part": None}, s.ready())
        s.step = 1
        self.assertFalse(s.held(s.reports[4]))

    def test_a_cut_ends_what_was_reported_and_all_requirements_need_work(self):
        s = after(product(), {"type": "report", "id": 1, "parts": ["REQ-1"], "how": "shown"}, {"type": "report", "id": 2, "parts": ["REQ-2"], "how": "judged"}, {"type": "report", "id": 3, "parts": ["REQ-2"], "how": "owner"},
                  {"type": "start", "task": "judge/2", "kind": "judge", "target": 2, "part": None}, {"type": "cut"})
        self.assertEqual([s.reports[n]["status"] for n in (1, 2, 3)], ["replaced", "replaced", "owner"])
        self.assertEqual((s.parts["REQ-1"], s.parts["REQ-2"], s.running), ("needs work", "needs work", {}))

    def test_the_size_and_what_a_cut_has_to_answer(self):
        charter = "# Tool\n\n## Wants\n1. It adds\n   two numbers.\n2. It is quick.\n- Python only.\n\nMore text.\n"
        self.assertEqual(size.points(charter), {"C1": "It adds two numbers.", "C2": "It is quick.", "C3": "Python only."})
        self.assertEqual(size.points("# T\n\nOne wish."), {"C1": "One wish."})
        req = lambda i, n: {"id": f"REQ-00{i}", "statement": "word " * n, "acceptance": ["see REQ-001"]}
        before, now = [req(1, 400), req(2, 300)], [req(1, 90)]
        self.assertEqual({k: size.of(before, charter)[k] for k in ("words", "words_allowed", "references", "too_large")}, {"words": 704, "words_allowed": 600, "references": 1, "too_large": True})
        good = {"covers": [{"point": p, "requirements": ["REQ-001"] if p != "C3" else [], "why_none": "" if p != "C3" else "a limit for the designer"} for p in ("C1", "C2", "C3")],
                "gone": [{"requirement": "REQ-002", "into": ["REQ-001"], "why": ""}], "for_design": []}
        self.assertEqual(size.problems(before, now, good, charter), [])
        for change, says in (({"covers": good["covers"][1:]}, "point C1"), ({"covers": [dict(good["covers"][0], requirements=["REQ-009"]), *good["covers"][1:]]}, "REQ-009"), ({"gone": []}, "REQ-002 is gone"),
                             ({"gone": [{"requirement": "REQ-002", "into": ["REQ-002"], "why": ""}]}, "REQ-002 is gone")):
            self.assertIn(says, " ".join(size.problems(before, now, {**good, **change}, charter)))
        self.assertIn("have to get smaller", size.problems(now, now, {**good, "gone": []}, charter)[0])


class Judges(unittest.TestCase):
    """@relation(SF-LAB-012, scope=class)"""

    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('j','software','j','t','0-requirements','exploratory','/nowhere','project',1)")
        cls.proj = cls.con.execute("SELECT * FROM projects WHERE id='j'").fetchone()
        pack.rec(cls.con, "j", "charter", None, {"text": "# Tool\nA result that cannot be read is a **failed** run and counts as zero."}, None)
        for text, writer in (("Exit code: ten", "owner, relayed by claude"), ("Port: any", "judge:panel")):
            cls.con.execute("INSERT INTO decisions(project, verbatim, scope, writer, source, created) VALUES('j',?,'interaction point',?,'t',1)", (text, writer))

    def ask(self, **body):
        rid = pack.point(self.con, "j", "0-requirements", None, {"action": "report", "options": [flow.EACH, flow.ALL, flow.NO_ERROR], "owner_rule": True, **body})
        return {"id": 0, "type": "hip_adjudicator", "project": "j", "stage": "0-requirements", "input": json.dumps({"record": rid})}

    def answer(self, *answers, **more):
        return {"choice": flow.EACH, "confidence": "high", "answers": [{"report": n, "answer": a, "owner_statement": q, "why": "w"} for n, a, q in answers], **more}

    def test_a_quote_has_to_be_the_words_of_the_owner(self):
        task = self.ask(reports=[1, 2])
        problems = lambda *a, **k: flow.panel_problems(self.con, self.proj, task, self.answer(*a, **k))
        self.assertEqual(problems((1, "error", "cannot be read is a failed run ... counts as zero"), (2, "owner", "exit code: TEN")), [])
        for between in ('" / "', '" and "', '", "', '"; "', '" "', '... ', ' | ', '", and "', '“ und „', '" - "'):   # two places in one answer: each piece is checked
            self.assertEqual(problems((1, "error", f'"cannot be read{between}counts as zero"'), (2, "error", "")), [], between)
            self.assertTrue(problems((1, "error", f'"cannot be read{between}counts as one"'), (2, "error", "")), between)
        self.assertIn("quote the exact words", problems((1, "error", "a result that cannot be read is invalid"), (2, "error", ""))[0])
        self.assertTrue(problems((1, "error", "Port: any"), (2, "error", "")))   # an answer of the judges is not the owner's
        self.assertTrue(problems((1, "error", "")))   # one report has no answer
        self.assertTrue(problems((1, "error", ""), (2, "error", ""), choice=flow.ALL))

    def test_judges_who_do_not_agree_ask_the_owner(self):
        for sure, want in (("high", "error"), ("low", "owner")):
            task = self.ask(reports=[1, 2])
            rid = json.loads(task["input"])["record"]
            for judge, a in (("hip_judge_primed", "error"), ("hip_judge_unprimed", "no error")):
                pack.rec(self.con, "j", "hip_judgement", None, {"record": rid, "judge": judge, **self.answer((1, a, ""), (2, "error", ""))}, None)
            flow.keep_answers(self.con, task, self.answer((1, "error", ""), (2, "error", ""), confidence=sure))
            kept = json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0])["answers"]
            self.assertEqual([a["answer"] for a in kept], [want, "error"])

    def test_the_line_of_the_owner_holds_for_reports(self):
        """Below level 2 each report is a question to the owner. At 2 they are one question to the judges, also those that were asked before."""
        db.event(self.con, "parts", "j")
        flow.note(self.con, "j", {"type": "content", "parts": product()})
        for level in (1, 2):
            pack.rec(self.con, "j", "hip_policy", None, {"judge_level": level}, None)
            before = {r["id"] for r, _ in hips.open_points(self.con, "j")}
            for r in ("REQ-1", "REQ-2"):
                rid = pack.rec(self.con, "j", "report", None, {"parts": [r], "evidence": {"error": "e", "evidence": []}, "by": "tests_author", "maker": None}, None)
                flow.note(self.con, "j", {"type": "report", "id": rid, "parts": [r], "how": "judged"})
            flow.ask_about_requirements(self.con, self.proj, flow.now(self.con, "j"))
            new = [b for r, b in hips.open_points(self.con, "j") if r["id"] not in before]
            self.assertEqual([(hips.owner_only(b), len(b.get("reports", []))) for b in new], [(True, 0)] * 2 if level == 1 else [(False, 2)])
            self.assertTrue(all(hips.importance(b) <= 2 for b in new if not hips.owner_only(b)))

    def test_the_judges_can_leave_it_to_the_owner(self):
        body = {"action": "hip", "options": ["a", "b", flow.OWNER], "owner_rule": True}
        db.event(self.con, "parts", "j")
        self.assertIn("REFUSED", flow.apply_answer(self.con, self.proj, None, body, flow.OWNER))   # hips.ingest then opens it for him
        self.assertEqual(body["options"], ["a", "b"])

    def test_several_parts_of_one_job_are_one_failed_round(self):
        s = after(product(), {"type": "report", "id": 1, "parts": ["REQ-1", "REQ-2"], "how": "shown"})
        for job in range(1, 4):
            self.assertEqual(s.reports[1]["status"], "decided")
            for p in ("REQ-1", "REQ-2"):
                s.add({"type": "start", "task": f"{job}/{p}", "kind": "author", "target": 1, "part": p})
            self.assertEqual(flow.together(s, {"kind": "author", "target": 1, "part": "REQ-1"}), ["REQ-1", "REQ-2"])
            for p in ("REQ-1", "REQ-2"):
                s.add({"type": "result", "task": f"{job}/{p}", "outcome": "failed"})
        self.assertEqual(s.reports[1]["status"], "asked")


REQS = [{"id": f"REQ-00{n}", "title": f"r{n}", "statement": "s", "priority": "MUST", "kind": "functional", "acceptance": ["a"], "verification": "test", "source": "c"} for n in (1, 2)]
DESIGN = {"work_packages": [{"id": "WP-01", "title": "lib", "scope": ["src/lib/**"], "reqs": ["REQ-001"], "depends": [], "contracts": ["add"]},
                            {"id": "WP-02", "title": "app", "scope": ["src/app/**"], "reqs": ["REQ-002"], "depends": ["WP-01"], "contracts": ["main"]}],
          "test_globs": ["tests/**"], "verification_plan": [], "deferred": []}
FILES = {"factory-build.json": "{}", "src/lib/a.ts": "1", "src/app/b.ts": "2", "docs/offers/WP-01.md": "add(a, b)",
         "tests/lib.test.ts": '// @test TST-0001 REQ-001 WP-01\ntest("TST-0001 adds")', "tests/app.test.ts": 'import "./kit.ts"\n// @test TST-0002 REQ-002 WP-02\ntest("TST-0002 runs")',
         "tests/kit.ts": "export const kit = 1"}


def read(reqs=REQS, design=DESIGN, **changed):
    files = {**FILES, **{k.replace("__", "/"): v for k, v in changed.items()}}
    return parts.parts(reqs, design, {f: ("100644", t.encode()) for f, t in files.items() if t is not None})


class Parts(unittest.TestCase):
    """@relation(SF-LAB-009, scope=class)"""

    def changed(self, now):
        was = read()
        return {p for p in now if now[p]["version"] != was.get(p, {}).get("version")}

    def test_what_a_part_depends_on(self):
        p = read()
        self.assertEqual({k: v["depends"] for k, v in p.items()}, {
            "REQ-001": [], "REQ-002": [], "offer:WP-01": ["REQ-001"], "offer:WP-02": ["REQ-002"], "check plan": [],
            "test:tests/lib.test.ts": ["REQ-001", "offer:WP-01"], "test:tests/app.test.ts": ["REQ-002", "offer:WP-01", "offer:WP-02"],
            "WP-01": ["offer:WP-01", "test:tests/lib.test.ts"], "WP-02": ["offer:WP-01", "offer:WP-02", "test:tests/app.test.ts"]})

    def test_a_change_gives_a_new_version_to_its_part_only(self):
        self.assertEqual(self.changed(read(**{"docs/offers/WP-01.md": "add(a, b, c)"})), {"offer:WP-01"})
        self.assertEqual(self.changed(read(**{"src/app/b.ts": "3"})), {"WP-02"})
        self.assertEqual(self.changed(read(**{"tests/kit.ts": "2"})), {"test:tests/app.test.ts"})   # a helper belongs to the test that names it
        self.assertEqual(self.changed(read(**{"factory-build.json": "{ }"})), {"check plan"})
        self.assertEqual(self.changed(read([REQS[0], dict(REQS[1], statement="t")])), {"REQ-002"})

    def test_what_is_missing_is_work_and_no_gap(self):
        self.assertEqual({k: v["version"] for k, v in read([], {}).items()}, {"requirements": None, "offers": None, "check plan": None})
        p = read(REQS + [dict(REQS[0], id="REQ-003")], **{"tests/app.test.ts": None, "src/app/b.ts": None})
        self.assertEqual({k for k, v in p.items() if v["version"] is None}, {"offer for REQ-003", "test of REQ-002", "test of REQ-003", "test of WP-02", "WP-02"})
        self.assertIn("test of WP-02", p["WP-02"]["depends"])


class Sentence(unittest.TestCase):
    """@relation(SF-LAB-009, scope=class)"""

    def test_the_example_of_the_owner(self):
        """Packages 1 and 3 are finished, the programmer of package 8 finds an error in what package 1 offers: they wait, the others go on."""
        def add(p, kind, depends, **more):
            project[p] = {"kind": kind, "depends": depends, "file": p, "version": "1", **more}
        project = {}
        for n in range(1, 13):
            use = ["offer:WP-01"] if n in (3, 8) else []
            add(f"REQ-{n}", "requirement", [])
            add(f"offer:WP-{n:02}", "offer", [f"REQ-{n}"])
            add(f"test:{n}", "test", [f"offer:WP-{n:02}"])
            add(f"WP-{n:02}", "package", [f"offer:WP-{n:02}", f"test:{n}"] + use, offer=f"offer:WP-{n:02}")
        add("check plan", "plan", [])
        s, n = state.State(project), 0
        for p in list(s.order):
            if project[p]["kind"] != "package" or p <= "WP-07":
                n += 1
                s.add({"type": "start", "task": n, "kind": "check", "target": p, "part": p}).add({"type": "result", "task": n, "outcome": "passed"})
        s.add({"type": "report", "id": 1, "parts": ["offer:WP-01"], "how": "shown"})
        self.assertEqual(s.step, 3)
        self.assertEqual(parts.line(s), "Build: 5 of 12 packages finished, 3 wait, 4 are in doubt. 1 repair: what WP-01 offers, with the designer.")
        self.assertEqual({p for p in s.order if s.parts[p] == "waits" and p.startswith("WP")}, {"WP-01", "WP-03", "WP-08"})


class OldProjects(unittest.TestCase):
    def test_stages_and_finished_packages_as_parts(self):
        """@relation(SF-LAB-009, scope=function)"""
        con = db.connect()
        con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('old','software','old','t','3-build','exploratory',?,'project',1)", (str(repo(FILES)),))
        db.event(con, "test_ids", "old")
        for kind, body in (("requirements", {"requirements": REQS}), ("design", DESIGN), ("implementation", {"wp_index": 0, "done": True})):
            pack.rec(con, "old", kind, None, body, None)
        con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('old','implement','3-build','{\"wp_index\": 1}','running',1)")
        seen = pack.progress(con, con.execute("SELECT * FROM projects WHERE id='old'").fetchone())
        self.assertEqual(seen["line"], "Build: 1 of 2 packages finished, 1 is in work.")
        self.assertEqual({p["id"]: p["state"] for p in seen["parts"] if p["kind"] == "package"}, {"WP-01": "finished", "WP-02": "in work"})
        json.dumps(seen)
        con.execute("UPDATE projects SET stage='reported' WHERE id='old'")
        self.assertIn("Release: ", pack.progress(con, con.execute("SELECT * FROM projects WHERE id='old'").fetchone())["line"])


if __name__ == "__main__":
    unittest.main()
