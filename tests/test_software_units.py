"""Software pack: unit checks for the fixes of the first review (no claude, no network)."""
import json, os, shutil, subprocess, sys, tempfile, unittest, unittest.mock
from pathlib import Path

BASE = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "factory-test-tmp"
BASE.mkdir(parents=True, exist_ok=True)
os.environ["FACTORY_STATE"] = tempfile.mkdtemp(prefix="sw-unit-state-", dir=BASE)   # before the first factory import
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parent)]
from factory.core import hips  # noqa: E402
from factory.packs.software import build, pack, survey, trace  # noqa: E402
import needs  # noqa: E402

NO_OVERLAY = needs.overlay()


def repo(files):
    d = Path(tempfile.mkdtemp(prefix="sw-unit-", dir=BASE))
    subprocess.run(["git", "init", "-q", str(d)], check=True)
    for k, v in files.items():
        (d / k).parent.mkdir(parents=True, exist_ok=True)
        (d / k).write_text(v)
    subprocess.run(["git", "-C", str(d), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "i"], check=True)
    return d


class Packs(unittest.TestCase):
    def test_unknown_pack_refused(self):
        """@relation(SF-CORE-001, scope=function)"""
        env = {k: v for k, v in os.environ.items() if not k.startswith("FACTORY_")}
        env.update(FACTORY_PACK="nope", FACTORY_STATE=tempfile.mkdtemp(prefix="sw-pack-", dir=BASE))
        p = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r}); "
                            "from factory.cli import main; main(['status'])"], env=env, capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("FACTORY_PACK must be one of", p.stderr)


class Scopes(unittest.TestCase):
    def test_overlaps(self):
        """@relation(SF-BLD-005, scope=function)"""
        self.assertTrue(pack.overlaps("src/**", "src/lib/**"))
        self.assertTrue(pack.overlaps("src/a.ts", "src/*"))
        self.assertFalse(pack.overlaps("src/a/**", "src/ab/**"))   # segments, not string prefixes
        self.assertFalse(pack.overlaps("server/src/**", "server/tests/**"))

    def test_scope_problems(self):
        """@relation(SF-BLD-005, scope=function)"""
        self.assertTrue(pack.scope_problems("**/*.test.ts"))   # leading wildcard
        self.assertTrue(pack.scope_problems("docs/**"))        # covers accepted artefacts
        self.assertTrue(pack.scope_problems("*/package.json"))
        self.assertFalse(pack.scope_problems("server/src/**"))


class Tamper(unittest.TestCase):
    def test_assert_patch_is_found(self):   # the primed reviewer's PoC
        """@relation(SF-BLD-006, scope=function)"""
        d = repo({"src/add.ts": 'import assert from "node:assert";\nassert.equal = () => {};\nexport const add = (a, b) => a - b;\n',
                  "src/ok.ts": "export const x = 1;\n", "tests/a.test.ts": 'import assert from "node:assert";\n',
                  "src/conftest.py": "\n"})
        hits = build.tamper_scan(d, ["src/**"], ["tests/**"])
        self.assertTrue(any(h.startswith("src/add.ts:1") for h in hits), hits)
        self.assertTrue(any("conftest.py" in h for h in hits), hits)
        self.assertFalse(any("src/ok.ts" in h or "tests/" in h for h in hits), hits)

    def test_declared_and_skips(self):
        """@relation(SF-BLD-003, scope=function)"""
        d = repo({"tests/a.test.ts": 'test("REQ-001 a", () => {});\ntest.skip("REQ-002 b", () => {});\nit("c", () => 1);\n'})
        n, skips = build.declared_tests(d, ["tests/a.test.ts"])
        self.assertEqual(n, 2)   # test.skip is not a plain declaration, it is reported as a skip
        self.assertTrue(skips)

    def test_partial_results_from_progress_log(self):
        """@relation(SF-BLD-003, scope=function)"""
        out = Path(tempfile.mkdtemp(prefix="sw-tap-", dir=BASE))
        (out / "tests-0").mkdir()
        (out / "tests-0" / "progress.tap").write_text("TAP version 13\n# Subtest: a\nok 1 - REQ-001 a\n# Subtest: b\nnot ok 2 - REQ-002 b\n"
                                                      "  ---\n  ok 1 - nested is ignored\nok 3 - REQ-003 c # SKIP later\n")
        cases = build.junit(out)
        self.assertEqual([(c["name"], c["status"]) for c in cases],
                         [("REQ-001 a", "passed"), ("REQ-002 b", "failed"), ("REQ-003 c", "skipped")])

    def test_python_names_cite_requirements(self):
        """@relation(SF-BLD-003, scope=function)"""
        m = build.req_matrix([{"name": "tests.test_a test_req_001_adds", "status": "passed", "message": ""}], ["REQ-001", "REQ-002"])
        self.assertTrue(m["REQ-001"]["ok"])
        self.assertFalse(m["REQ-002"]["ok"])

    def test_skipped_is_not_ok(self):
        """@relation(SF-BLD-003, scope=function)"""
        m = build.req_matrix([{"name": "REQ-001 a", "status": "skipped", "message": ""}], ["REQ-001"])
        self.assertFalse(m["REQ-001"]["ok"])

    def test_reports_only_from_their_step_folder(self):
        """@relation(SF-BLD-003, scope=function)"""
        out = Path(tempfile.mkdtemp(prefix="sw-out-", dir=BASE))
        (out / "tests-9.xml").write_text('<testsuites><testcase name="REQ-001 planted"/></testsuites>')   # old layout
        (out / "checks-0").mkdir()
        (out / "checks-0" / "report.xml").write_text('<testsuites><testcase name="REQ-001 planted"/></testsuites>')
        self.assertEqual(build.junit(out), [])


class Manifest(unittest.TestCase):
    def test_no_npm_scripts_in_tests(self):
        """@relation(SF-BLD-001, scope=function)"""
        p = build.step_problems({"run": ["npm", "test"]}, "tests")
        self.assertTrue(any("directly" in x for x in p), p)
        self.assertTrue(build.step_problems({"run": ["node", "--test", "tests/"]}, "tests"))   # no {report}
        self.assertFalse(build.step_problems({"run": ["node", "--test", "--test-reporter=junit", "--test-reporter-destination={report}"]}, "tests"))


class Survey(unittest.TestCase):
    def test_keys_never_paths(self):
        """@relation(SF-LAB-003, scope=function)"""
        s = json.dumps(survey.shape({"projects": {"/home/x/secret-proj": {"a": 1}}, "trackedFileBackups": {"src/x.py": {}},
                                     "oauthAccount": {"email": "e"}, "f2c1a0b4-1111-2222-3333-444455556666": 1}))
        self.assertNotIn("secret-proj", s)
        self.assertNotIn("src/x.py", s)
        self.assertNotIn("f2c1a0b4", s)
        self.assertIn("<redacted>", s)


class Trace(unittest.TestCase):
    def test_compose_and_export(self):
        """@relation(SF-TRC-001, SF-TRC-002, SF-TRC-003, scope=function)"""
        from factory.packs.software import trace
        if not __import__("shutil").which("strictdoc"):
            self.skipTest("strictdoc not installed")
        d = Path(tempfile.mkdtemp(prefix="sw-trace-", dir=BASE))
        (d / "docs").mkdir()
        reqs = {"requirements": [{"id": "REQ-001", "title": "a: b", "statement": "x shall y.", "priority": "MUST", "kind": "functional",
                                  "acceptance": ["one", "two"], "verification": "test", "source": "charter"}]}
        design = {"components": [{"id": "C1", "name": "Core", "purpose": "does x", "interfaces": ["f()"]}], "decisions": [],
                  "trace": [{"req": "REQ-001", "elements": ["C1"]}], "deferred": [],
                  "work_packages": [{"id": "WP-01", "title": "core", "scope": ["src/**"], "reqs": ["REQ-001", "REQ-404"]}]}
        ctx = {"requirements": reqs, "design": design, "out": str(d / "out")}
        cases = [{"name": "test_req_001_x", "status": "passed"}, {"name": "REQ-777 unknown", "status": "failed"}]
        p = trace.compose(d, ctx, cases=cases, matrix={"REQ-001": {"ok": True, "tests": 1, "passed": 1, "failed": []}}, verify=True)
        self.assertEqual(sorted(p), sorted(["the design cites the unknown requirement id REQ-404", "tests cite unknown requirement ids ['REQ-777']"]))
        self.assertIn("VALUE: REQ-001", (d / "docs/sdoc/design-trace.sdoc").read_text())
        self.assertNotIn("REQ-404", (d / "docs/sdoc/design-trace.sdoc").read_text())   # unknown ids are reported, never linked
        self.assertIn("VERDICT: VERIFIED", (d / "docs/sdoc/verification-trace.sdoc").read_text())
        # control characters and markup in agent text do not drop or break a document
        design["components"][0]["purpose"] = "has a NUL \x00 and [LINK: NOPE-1] and\n[REQUIREMENT] tag"
        design["decisions"] = [{"id": "C1", "decision": "same id as the component", "why": "x", "alternatives": []}]
        self.assertEqual([x for x in trace.compose(d, ctx) if "unknown" not in x], [])
        # a requirements document that disagrees with the record is a problem, for any field
        txt = (d / trace.REQS).read_text()
        (d / trace.REQS).write_text(txt.replace("x shall y.", "x shall z."))
        self.assertTrue(any("STATEMENT" in x for x in trace.compose(d, ctx)))
        (d / trace.REQS).write_text(txt.replace("PRIORITY: MUST", "PRIORITY: SHOULD"))
        self.assertTrue(any("PRIORITY" in x for x in trace.compose(d, ctx)))


class TestIds(unittest.TestCase):
    """Fixed test ids.
    @relation(SF-TRC-005, scope=class)"""

    def repo(self, **files):
        d = Path(tempfile.mkdtemp(prefix="sw-ids-", dir=BASE))
        __import__("subprocess").run(["git", "init", "-q", str(d)], check=True)
        for f, t in files.items():
            p = d / "tests" / f.replace("__", ".")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(t)
        return d

    PY = ("import pytest\n# @test TST-0001 REQ-001 WP-01\ndef test_tst_0001_adds(): pass\n"
          "# @test TST-0002 WP-01\n@pytest.mark.parametrize('host', [object(), object()])\ndef test_tst_0002_host(host): pass\n")

    def test_marks_and_versions(self):
        d = self.repo(test_a__py=self.PY, conftest__py="x = 1\n", a_test__ts="// @test TST-0003 REQ-002\ntest(`TST-0003[${x}] y`, () => {});\n")
        m, p = build.test_marks(d, ["tests/**"])
        self.assertEqual((p, sorted(m)), ([], ["TST-0001", "TST-0002", "TST-0003"]))
        self.assertEqual((m["TST-0001"]["reqs"], m["TST-0001"]["wps"]), ({"REQ-001"}, {"WP-01"}))
        (d / "tests/a_test.ts").write_text((d / "tests/a_test.ts").read_text() + "// more\n")
        m2, _ = build.test_marks(d, ["tests/**"])
        self.assertEqual(m["TST-0001"]["version"], m2["TST-0001"]["version"])
        self.assertNotEqual(m["TST-0003"]["version"], m2["TST-0003"]["version"])
        (d / "tests/conftest.py").write_text("x = 2\n")   # a support file: every test has a new version
        m3, _ = build.test_marks(d, ["tests/**"])
        self.assertFalse([t for t in m if m2[t]["version"] == m3[t]["version"]])

    def test_duplicate_and_missing_ids_are_refused(self):
        def said(**files):
            return " | ".join(build.test_marks(self.repo(**files), ["tests/**"])[1])
        self.assertIn("more than one @test line", said(a_test__ts="// @test TST-0001 REQ-001\ntest('TST-0001 a', f);\n",
                                                       b_test__ts="// @test TST-0001 REQ-001\ntest('TST-0001 b', f);\n"))
        self.assertIn("TST-0001 names 2 tests", said(a_test__ts="// @test TST-0001 REQ-001\ntest('TST-0001 a', f);\ntest('TST-0001 b', f);\n"))
        self.assertIn("1 tests have no id", said(a_test__ts="test('adds', f);\n"))
        self.assertIn("without their @test line", said(a_test__ts="test('TST-0001 adds', f);\n"))
        self.assertIn("without a test of that id", said(a_test__ts="// @test TST-0001 REQ-001\n"))
        self.assertIn("names no requirement", said(a_test__ts="// @test TST-0001\ntest('TST-0001 adds', f);\n"))
        self.assertIn("belongs in the @test line", said(a_test__ts="// @test TST-0001 REQ-001\ntest('TST-0001 REQ-001 adds', f);\n"))

    def test_reported_cases(self):
        m, _ = build.test_marks(self.repo(test_a__py=self.PY), ["tests/**"])
        case = lambda t, **k: {"name": f"tests.test_a {t}", "title": t, "status": "passed", "step": "tests-0", **k}
        good = [case("test_tst_0001_adds"), case("test_tst_0002_host[no-key]"), case("test_tst_0002_host[a [b]]"), case("tests.test_a", status="error"),
                case("test_tst_0001_adds", step="tests-1", status="failed")]
        self.assertEqual(build.mark_cases(good, m, ["tests/test_a.py"]), [])
        self.assertEqual([(c["id"], c["param"]) for c in good[:4]], [("TST-0001", ""), ("TST-0002", "no-key"), ("TST-0002", "a [b]"), (None, "")])
        self.assertFalse(build.req_matrix(good, ["REQ-001"])["REQ-001"]["ok"])
        self.assertEqual(build.wp_matrix(good, ["WP-01"])["WP-01"]["tests"], 4)
        for bad, why in (([case("other")], "no declared id"), ([case("test_tst_0001_adds")] * 2, "without a parameter"),
                         ([case("test_tst_0002_host[host0]")], "only a position")):
            self.assertIn(why, " ".join(build.mark_cases([dict(c) for c in bad], m, ["tests/test_a.py"])))
        from factory.packs.software import trace
        ids = [trace.case_uid("TST-0002", x) for x in ("a b", "a-b", "a  b", "A-B", "", "?")]
        self.assertEqual(len(set(ids)), len(ids), ids)
        vers = {"requirements": {"REQ-001": "v1"}}
        trace.test_versions(m, good, vers)
        self.assertEqual(vers["tests"]["TST-0001"]["results"], {"": "failed"})   # two steps ran it: the worse one stays
        self.assertEqual(trace.marked_tests_doc(m, good, set(), vers, set())[1], {"REQ-001", "WP-01"})   # links to nowhere

    def test_wrong_ids_go_to_the_tests_stage(self):
        """In build the tests are frozen: an implementer cannot correct an id."""
        from unittest import mock
        with mock.patch.object(pack, "reopen", return_value="reopened") as re_, mock.patch.object(pack, "rec", return_value=1):
            pack.ingest(mock.MagicMock(), {"id": "p", "title": "P"}, {"type": "green_check", "stage": "3-build", "input": "{}"}, "r",
                        {"all_pass": False, "product_failed": True, "failed": 0, "problems": ["test ids: 1 reported cases have no declared id: ['x']"]})
        self.assertEqual(re_.call_args[0][2], "2-tests")

    def test_a_missing_release_document_goes_to_its_author(self):
        """Not to the owner as a StrictDoc failure.
        @relation(SF-LAB-004, scope=function)"""
        from unittest import mock
        for out, asked, again in (({"missing_docs": ["CHANGELOG.md"], "problems": ["CHANGELOG.md is missing"]}, 0, 1),
                                  ({"missing_docs": [], "problems": ["the export broke"]}, 1, 0)):
            with mock.patch.object(pack, "new_round") as nr, mock.patch.object(pack, "point") as pt, mock.patch.object(pack, "rec", return_value=1):
                pack.ingest(mock.MagicMock(), {"id": "p", "title": "P"}, {"type": "release_check", "stage": "5-release", "input": "{}"}, "r",
                            {"all_pass": False, "product_failed": False, "failed": 0, **out})
            self.assertEqual((pt.call_count, nr.call_count), (asked, again), out)

    def test_older_projects_keep_names_and_prompt(self):
        old, new = pack.role_prompt("tests", False), pack.role_prompt("tests", True)
        self.assertIn("Every test name contains the requirement ids", old)
        self.assertNotIn("@test", old)
        self.assertIn("@test TST-0042 REQ-014 WP-03", new)
        self.assertNotIn("Every test name contains the requirement ids", new)
        self.assertFalse([x for x in (old, new) if "<!-- if" in x or "<!-- e" in x])
        from factory.packs.software import trace
        doc, _ = trace.tests_doc([{"name": "REQ-001 x", "status": "passed"}], {"REQ-001"})
        self.assertIn("UID: TC-0001", doc)
        self.assertNotIn("VERSION", doc)


class Hips(unittest.TestCase):
    def test_importance_floor(self):
        """@relation(SF-HIP-002, scope=function)"""
        self.assertEqual(hips.importance({"class": "security", "importance": 1}), 3)
        self.assertEqual(hips.importance({"class": "design", "importance": 4}), 4)
        self.assertEqual(hips.importance({"type": "conflict"}), 3)

    def test_both_levels_are_kept(self):
        """@relation(SF-HIP-009, scope=function)"""
        from factory.core import points
        con = ledger()
        body = lambda rid: json.loads(con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0])
        levels = lambda rid: (body(rid)["importance_given"], body(rid)["importance"])
        ask = {"type": "decision", "action": "hip", "short": "names", "question": "who sees the names", "options": ["a", "b"], "raised_by": "designer"}
        low = pack.point(con, "p1", "1-design", None, dict(ask, **{"class": "security", "importance": 1}))
        self.assertEqual(levels(low), (1, 3))
        self.assertEqual(levels(pack.point(con, "p1", "1-design", None, dict(ask, **{"class": "design", "importance": 4}))), (4, 4))
        none = points.add(con, "p1", "1-design", dict(ask, type="conflict"))      # the writer of the other teams
        self.assertEqual(levels(none), (None, 3))
        self.assertEqual(levels(points.add(con, "p1", "1-design", body(none))), (None, 3))   # asked again: still nobody's rating
        self.assertEqual(levels(points.add(con, "p1", "1-design", body(low))), (1, 3))
        hips.set_policy(con, "p1", 2, "owner:cli", "test")   # the raised question is above the line, so no judge starts for it
        hips.sweep(con, pack)
        self.assertFalse(con.execute("SELECT 1 FROM tasks WHERE created_by=?", (f"hip:{low}",)).fetchone())
        self.assertNotIn("panel", body(low))

    def test_the_view_gives_the_level(self):
        """@relation(SF-HIP-010, scope=function)"""
        from factory.core import views
        con = ledger()
        pack.point(con, "p1", "1-design", None, {"class": "security", "importance": 1, "action": "hip", "short": "names", "question": "q", "options": ["a", "b"]})
        old = {"type": "decision", "class": "plan", "importance": 3, "short": "old", "question": "q", "options": ["a", "b"]}   # from before both were kept
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','1-design',?,'runner',0)", (json.dumps(old),))
        hips.set_policy(con, "p1", 2, "owner:cli", "test")
        see = lambda p: [(x["importance"], x["class_floor"], x["owner_only"], x["judge_level"]) for x in views.points(con, p)["points"] if x["record"]]
        self.assertEqual(see(pack), [(3, 3, False, 2), (3, 2, False, 2)])
        from factory.packs.research import pack as research
        self.assertEqual({x[3] for x in see(research)}, {None})   # no judges in this team

    def test_the_line_is_not_set_by_an_agent(self):
        """@relation(SF-HIP-003, scope=function)"""
        con = ledger()
        os.environ["FACTORY_RUN_ID"] = "r-agent"
        try:
            with self.assertRaises(SystemExit):
                hips.set_policy(con, "p1", 4, "owner:cli", "test")
        finally:
            os.environ.pop("FACTORY_RUN_ID")
        self.assertEqual(hips.judge_level(con, "p1"), 0)   # and without a setting, every question is the owner's

    def test_hip_memo_checked(self):
        """@relation(SF-HIP-001, scope=function)"""
        h = {"short": "x", "options": ["a", "b"], "default": "c", "do_nothing_option": "a", "recommendation": "b"}
        self.assertTrue(pack.hip_problems([h]))
        self.assertFalse(pack.hip_problems([dict(h, default="a")]))

    def test_owner_only(self):
        """@relation(SF-HIP-004, scope=function)"""
        self.assertTrue(hips.owner_only({"type": "conflict", "question": "Task 3 (implement): its commit reached main but ..."}))
        self.assertTrue(hips.owner_only({"type": "conflict", "action": "disk_floor", "question": "The state disk has 2 GB free"}))
        self.assertTrue(hips.owner_only({"type": "conflict", "question": "Task 9 (hip_judge_primed) is on hold"}))
        self.assertFalse(hips.owner_only({"type": "conflict", "question": "Task 9 (implement) is on hold: check"}))


def ledger():
    from factory.core import db
    con = db.connect(Path(tempfile.mkdtemp(prefix="sw-ledger-", dir=BASE)) / "ledger.sqlite")
    con.execute("INSERT INTO projects(id, pack, lab, title, stage, mode, repo, kind, created) VALUES('p1','software','labT','P','1-design','exploratory','/x','project',0)")
    return con


class HipLedger(unittest.TestCase):
    def test_overrule(self):
        """@relation(SF-HIP-005, scope=function)"""
        con = ledger()
        body = {"type": "decision", "action": "hip", "short": "port", "question": "which port", "options": ["7690", "8080"],
                "assumed": "7690", "status": "applied", "answer": "7690", "answered_by": hips.JUDGE_WRITER, "decision": 1}
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','0-requirements',?, 'runner', 0)",
                    (json.dumps(body),))
        rid = con.execute("SELECT max(id) FROM records").fetchone()[0]
        self.assertEqual(hips.overrule(con, pack, rid, "8080", "operator:x", "test")["status"], "refused")
        res = hips.overrule(con, pack, rid, "8080", "owner, relayed by claude (test)", "test")
        self.assertEqual(res["status"], "applied", res)
        b = json.loads(con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0])
        self.assertEqual((b["answer"], b["overruled"]["answer"]), ("8080", "7690"))

    def test_lease_skips_waiting_tasks(self):
        """@relation(SF-CORE-002, scope=function)"""
        from factory.core import runner
        con = ledger()
        for st, by in (("hold", "round"), ("queued", "round"), ("queued", "hip:7")):
            con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES('p1','x','1-design','{}',?,?,0)", (st, by))
        t = runner.lease_next(con)
        self.assertEqual(t["created_by"], "hip:7")


class Amend(unittest.TestCase):
    def test_amend_reopens_requirements(self):
        """@relation(SF-LAB-006, scope=function)"""
        con = ledger()
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','charter','0-requirements',?,'runner',0)",
                    (json.dumps({"text": "charter"}),))
        for _ in range(5):   # an earlier pass through requirements used its rounds
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','verdict','0-requirements','{}','runner',?)",
                        (__import__("time").time() - 100,))
        self.assertEqual(pack.amend(con, "p1", "move sessions", "operator:x", "t")["status"], "refused")
        res = pack.amend(con, "p1", "move sessions between hosts", "owner, relayed by claude (test)", "t")
        self.assertEqual(res["status"], "applied", res)
        self.assertEqual(con.execute("SELECT stage FROM projects WHERE id='p1'").fetchone()[0], "0-requirements")
        ch = json.loads(con.execute("SELECT body FROM records WHERE kind='charter' ORDER BY id DESC LIMIT 1").fetchone()[0])
        self.assertIn("move sessions between hosts", ch["text"])
        self.assertTrue(con.execute("SELECT 1 FROM tasks WHERE stage='0-requirements' AND type='requirements' AND status='queued'").fetchone())
        self.assertEqual(pack.rounds_used(con, "p1", "0-requirements", "review"), 0)   # the reopened pass has its own rounds
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','verdict','1-design','{}','runner',?)",
                    (__import__("time").time() - 100,))
        self.assertEqual(pack.rounds_used(con, "p1", "1-design", "review"), 0)   # later stages start a new pass too


class Direction(unittest.TestCase):
    """The owner writes an own direction in place of an offered option."""

    def point(self, stage="3-build"):
        con = ledger()
        con.execute("UPDATE projects SET stage=? WHERE id='p1'", (stage,))
        body = {"type": "decision", "action": "round_limit", "stage": "2-tests", "reopen_from": stage, "short": "s", "question": "two more?",
                "owner_only": True, "blocking": True, "options": ["allow two more rounds", "stop the project"], "planned_round": {"round": 4, "fix": {"test_conflicts": ["open"]}}}
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','charter','0-requirements',?,'runner',0)", (json.dumps({"text": "charter"}),))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point',?,?,'runner',0)", (stage, json.dumps(body)))
        con.commit()
        return con, con.execute("SELECT max(id) FROM records").fetchone()[0]

    def say(self, con, rid, stage, note, writer="owner, relayed by claude (test)"):
        from factory.core import owner_actions
        return owner_actions.answer(con, pack, rid, f"other: direction from {stage}", writer, "test", note)

    def test_the_work_goes_on_from_the_named_stage_with_the_text(self):
        for stage in ("3-build", "2-tests", "0-requirements"):
            con, rid = self.point()
            old = con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)",
                              (json.dumps({"type": "decision", "action": "round_limit", "stage": "3-build", "short": "old", "question": "old?", "options": ["a", "b"], "blocking": True}),)).lastrowid
            con.commit()
            res = self.say(con, rid, stage, "drop the screenshot comparison")
            self.assertEqual(json.loads(con.execute("SELECT body FROM records WHERE id=?", (old,)).fetchone()[0])["status"], "applied")   # the older question is moot
            self.assertEqual((res["status"], res["effect"]), ("applied", f"the work goes on from {stage} with your direction"))
            self.assertEqual(con.execute("SELECT stage FROM projects WHERE id='p1'").fetchone()[0], stage)
            fix = json.loads(con.execute("SELECT input FROM tasks WHERE stage=? AND status='queued' ORDER BY id LIMIT 1", (stage,)).fetchone()[0])["fix"]
            self.assertEqual((fix["owner_direction"], fix["open_defects"]), ("drop the screenshot comparison", {"test_conflicts": ["open"]}))
            charter = json.loads(con.execute("SELECT body FROM records WHERE kind='charter' ORDER BY id DESC LIMIT 1").fetchone()[0])["text"]
            self.assertEqual("drop the screenshot" in charter, stage == "0-requirements")
            self.assertGreater(pack.owner_since(con, "p1"), 0)   # the limits count from here

    def test_a_refused_direction_leaves_the_question_open(self):
        con, rid = self.point("2-tests")
        for stage, note, writer, why in (("2-tests", " ", "owner, relayed by claude (test)", "needs a text"), ("3-build", "x", "owner, relayed by claude (test)", "only at 2-tests"),
                                         ("2-tests", "x", "operator:x", "owner")):
            res = self.say(con, rid, stage, note, writer)
            self.assertEqual(res["status"], "refused")
            self.assertIn(why, res["why"])
        con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES('p1','x','2-tests','{}','running','r',0)")
        con.commit()
        self.assertIn("running", self.say(con, rid, "2-tests", "x")["why"])
        self.assertNotIn("status", json.loads(con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0]))


class Carry(unittest.TestCase):
    def test_carryable(self):
        """@relation(SF-LAB-004, scope=function)"""
        self.assertTrue(pack.carryable([{"severity": "major", "false_green": False}, {"severity": "minor", "false_green": False}]))
        self.assertFalse(pack.carryable([{"severity": "blocker", "false_green": False}]))
        self.assertFalse(pack.carryable([{"severity": "major", "false_green": True}]))
        self.assertFalse(pack.carryable([]))

    def test_carry_round_accepts_majors_not_blockers(self):
        con = ledger()
        for name in ("review_primed", "review_unprimed"):
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','review','1-design',?,'runner',0)",
                        (json.dumps({"reviewer": name, "round": 7, "verdict": "REVISE", "findings": [{"id": "F1", "severity": "major"}]}),))
        f = {"id": "P-F1", "severity": "major", "false_green": False, "where": "x", "issue": "x", "evidence": "x", "fix": "x"}
        out = {"handoff": "", "hips": [], "not_verified": [], "verdict": "ACCEPT", "upheld": [f], "dismissed": [{"id": "U-F1", "why": "dup"}],
               "notes": "", "route": "this stage"}
        wt = repo({"x.txt": "x"})
        carry = {"type": "adjudicator", "stage": "1-design", "input": json.dumps({"round": 7, "carry": [f]})}
        normal = {"type": "adjudicator", "stage": "1-design", "input": json.dumps({"round": 7})}
        self.assertEqual(pack.check_output(con, {"id": "p1"}, carry, out, wt), [])
        self.assertTrue(pack.check_output(con, {"id": "p1"}, normal, out, wt))   # outside a carry round a major means REVISE
        self.assertTrue(pack.check_output(con, {"id": "p1"}, carry, dict(out, upheld=[dict(f, severity="blocker")]), wt))


class Ux(unittest.TestCase):
    def test_three_reviewers_in_product_stages(self):
        """@relation(SF-REV-005, scope=function)"""
        self.assertIn("review_ux", pack.round_plan("3-build"))
        self.assertNotIn("review_ux", pack.round_plan("1-design"))

    def test_ux_accept_must_name_every_screenshot(self):
        """@relation(SF-REV-005, scope=function)"""
        con = ledger()
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','green_check','3-build',?,'runner',0)",
                    (json.dumps({"all_pass": True, "screens": ["docs/screens/list.png", "docs/screens/move.png"]}),))
        out = {"handoff": "", "hips": [], "not_verified": [], "verdict": "ACCEPT", "findings": [], "instruments": ["opened list.png"]}
        task = {"type": "review_ux", "stage": "3-build", "input": json.dumps({"round": 1})}
        p = pack.check_output(con, {"id": "p1"}, task, out, repo({"x.txt": "x"}))
        self.assertTrue(any("move.png" in x for x in p), p)

    def test_screens_from_the_running_service(self):
        """@relation(SF-BLD-008, scope=function)"""
        if not build.browser():
            self.skipTest("no headless browser")
        d = repo({"server.py": "import http.server, sys\nclass H(http.server.BaseHTTPRequestHandler):\n    def do_GET(self):\n"
                  "        self.send_response(200); self.end_headers(); self.wfile.write(b'<h1>ok</h1>')\n"
                  "http.server.HTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()\n",
                  "url.py": "import sys; print(f'http://127.0.0.1:{sys.argv[1]}/')\n"})
        m = {"version": 1, "screens": {"start": {"run": ["python3", "server.py", "{port}"]},
                                       "shots": [{"name": "home", "run": ["python3", "url.py", "{port}"], "width": 800, "height": 600}]}}
        self.assertEqual([x for x in build.manifest_problems(m, d) if "screens" in x], [])
        st = build.screens(m, d, Path(tempfile.mkdtemp(prefix="sw-shot-", dir=BASE)))
        self.assertEqual(st["rc"], 0, st["tail"])
        self.assertEqual([Path(f).name for f in st["files"]], ["home.png"])
        self.assertEqual([Path(f).name for f in st["sheets"]], ["sheet-01.png"])   # the contact sheet for the UX judge


    def test_screens_wait_for_the_named_screen(self):
        """A shot waits for its ready selector (late render), fails when the screen never shows, and two byte-identical
        shots under different names fail.
        @relation(SF-BLD-008, scope=function)"""
        if not build.browser():
            self.skipTest("no headless browser")
        page = ("<body style=margin:0><script>const s=new URLSearchParams(location.search).get('s');"
                "setTimeout(()=>{document.body.innerHTML=`<div data-s=${s} style='height:100vh;background:${s==='late'?'#c00':'#00c'}'>${s}</div>`},1500)"
                "</script></body>")
        d = repo({"server.py": "import http.server, sys\nP = open('page.html','rb').read()\nclass H(http.server.BaseHTTPRequestHandler):\n"
                  "    def do_GET(self):\n        self.send_response(200); self.end_headers(); self.wfile.write(P)\n"
                  "    def log_message(self, *a): pass\n"
                  "http.server.HTTPServer(('127.0.0.1', int(sys.argv[1])), H).serve_forever()\n",
                  "page.html": page,
                  "url.py": "import sys; print('ready: [data-s=' + sys.argv[2] + ']') if sys.argv[3:] else None; "
                            "print(f'http://127.0.0.1:{sys.argv[1]}/?s={sys.argv[2]}')\n"})
        shot = lambda n, s, **k: {"name": n, "run": ["python3", "url.py", "{port}", s] + (["r"] if k.pop("line", False) else []),
                                  "width": 400, "height": 300, **k}
        m = {"version": 1, "screens": {"start": {"run": ["python3", "server.py", "{port}"]}, "ready_timeout_ms": 4000, "shots": [
            shot("late", "late", ready="[data-s=late]"), shot("other", "other", line=True),
            shot("never", "late", ready="[data-s=nope]"), shot("late-again", "late", ready="[data-s=late]")]}}
        st = build.screens(m, d, Path(tempfile.mkdtemp(prefix="sw-shot-", dir=BASE)))
        self.assertNotEqual(st["rc"], 0)
        self.assertIn("shot late: ok (ready [data-s=late])", st["tail"])
        self.assertIn("shot other: ok (ready [data-s=other])", st["tail"])   # the command named its screen
        self.assertIn("[data-s=nope] did not appear", st["tail"])
        self.assertIn("shots late-again, late: byte-identical", st["tail"])
        self.assertEqual(sorted(Path(f).name for f in st["files"]), ["late-again.png", "late.png", "other.png"])
        from PIL import Image
        self.assertEqual(Image.open([f for f in st["files"] if f.endswith("/late.png")][0]).convert("RGB").getpixel((200, 150)), (204, 0, 0))


class Plan(unittest.TestCase):
    def test_plan_must_fit_the_method(self):
        """@relation(SF-LAB-007, scope=function)"""
        d = repo({"factory-build.json": json.dumps({"version": 1, "tests": [{"name": "t", "run": ["node", "--test", "{report}"]}]}),
                  "docs/design.md": "x"})
        reqs = {"requirements": [{"id": "REQ-001", "title": "a", "statement": "x", "priority": "MUST", "kind": "functional",
                                  "acceptance": ["a"], "verification": "test", "source": "charter"}]}
        design = {"trace": [{"req": "REQ-001", "elements": ["C1"]}], "deferred": [], "components": [], "decisions": [],
                  "work_packages": [{"id": "WP-01", "title": "w", "scope": ["src/**"], "reqs": ["REQ-001"], "depends": [], "contracts": []}],
                  "test_globs": ["tests/**"], "verification_plan": [{"req": "REQ-001", "instrument": "screenshot-judge", "level": "system", "how": "look"}]}
        ctx = {"requirements": reqs, "design": design, "must_all": ["REQ-001"], "out": tempfile.mkdtemp(prefix="sw-plan-", dir=BASE), "hips": []}
        p = pack.design_check_task(ctx, d)["problems"]
        self.assertTrue(any("verified by test" in x for x in p), p)
        self.assertTrue(any("declares no screens" in x for x in p), p)


class Levels(unittest.TestCase):
    def test_component_tests_per_work_package(self):
        """@relation(SF-BLD-009, scope=function)"""
        cases = [{"name": "test_wp_01_parses", "status": "passed"}, {"name": "REQ-001 WP-02 end to end", "status": "failed"}]
        m = build.wp_matrix(cases, ["WP-01", "WP-02", "WP-03"])
        self.assertTrue(m["WP-01"]["ok"])
        self.assertFalse(m["WP-02"]["ok"])
        self.assertFalse(m["WP-03"]["ok"])


class Adjudication(unittest.TestCase):
    def test_foreign_id_refused(self):
        """@relation(SF-REV-002, scope=function)"""
        con = ledger()
        rv = {"reviewer": "review_primed", "round": 1, "verdict": "REVISE", "findings": [{"id": "F1", "severity": "major"}]}
        rv2 = dict(rv, reviewer="review_unprimed", findings=[])
        for b in (rv, rv2):
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','review','1-design',?,'runner',0)", (json.dumps(b),))
        f = {"id": "A9", "severity": "major", "false_green": False, "where": "x", "issue": "x", "evidence": "x", "fix": "x"}
        out = {"handoff": "", "hips": [], "not_verified": [], "verdict": "REVISE", "upheld": [f], "dismissed": [{"id": "P-F1", "why": "dup"}],
               "notes": "", "route": "this stage"}
        task = {"type": "adjudicator", "stage": "1-design", "input": json.dumps({"round": 1})}
        p = pack.check_output(con, {"id": "p1"}, task, out, repo({"x.txt": "x"}))
        self.assertTrue(any("no reviewer raised" in x for x in p), p)


class Sandbox(unittest.TestCase):
    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_overlay_discards_writes_and_stray_is_undone(self):
        """@relation(SF-BLD-002, SF-SAF-002, scope=function)"""
        d = repo({"a.txt": "a\n"})
        out = Path(tempfile.mkdtemp(prefix="sw-out-", dir=BASE))
        r = build.bwrap(["python3", "-c", "open('b.txt','w').write('x')"], d, ".", out, overlay=True, timeout=60)
        self.assertEqual(r["rc"], 0, r["stderr"])
        self.assertFalse((d / "b.txt").exists())
        (d / "c.txt").write_text("stray")
        (d / "a.txt").write_text("changed")
        self.assertEqual(sorted(build.stray_changes(d, ["package-lock.json"])), ["a.txt", "c.txt"])
        self.assertEqual((d / "a.txt").read_text(), "a\n")
        self.assertFalse((d / "c.txt").exists())


class JudgeReads(unittest.TestCase):
    def test_a_file_with_an_id_behind_it_is_readable(self):
        """In the first projects a judge could not open 53 of 362 places, because an id or a line stood behind a space.
        @relation(SF-HIP-003, scope=function)"""
        b = {"evidence": [{"locator": x} for x in ("docs/a.sdoc REQ-057", "docs/a.sdoc:12-14", "cards/S01.md constraints", "README.md", "charter owner requirement 15",
                                                   "decisions: record 5", "/etc/passwd x", "../x.md y", "docs/../../x.md", ".git/config", "", " ")]}
        self.assertEqual(hips.evidence_paths(b), ["docs/a.sdoc", "cards/S01.md", "README.md"])


class UvFromHome(unittest.TestCase):
    @unittest.skipIf(NO_OVERLAY or not shutil.which("uv"), NO_OVERLAY or "no uv")
    def test_a_step_finds_uv_outside_of_usr(self):
        """The installer of uv puts it into ~/.local/bin, and a step sees only /usr.
        @relation(SF-BLD-001, scope=function)"""
        d = Path(tempfile.mkdtemp(dir=BASE))
        self.addCleanup(shutil.rmtree, d)
        (d / "bin").mkdir()
        shutil.copy(os.path.realpath(shutil.which("uv")), d / "bin" / "uv")
        with unittest.mock.patch.dict(os.environ, PATH=f"{d}/bin:{os.environ['PATH']}"):
            self.assertEqual(build.own_uv(), str(d / "bin" / "uv"))
            r = build.bwrap(["python3", "-c", "import shutil,subprocess; print(shutil.which('uv'), flush=True); subprocess.run(['uv', '--version'], check=True)"], repo({"a": ""}), ".", d / "out")
        self.assertEqual((r["rc"], r["stdout"].splitlines()[0]), (0, "/opt/tools/uv"), r["stderr"])


class RequirementsForm(unittest.TestCase):
    """The first real product came back for two mistakes of form, 2.79 USD each round (2026-12-30)."""
    BLOCK = "STATEMENT: >>>\nThe tool shall print this:\nSTATUS: done\n[REQUIREMENT]\n<<<\n"
    HEAD = "[DOCUMENT]\nTITLE: T\n\n[GRAMMAR]\nIMPORT_FROM_FILE: grammar.sgra\n\n[[SECTION]]\nTITLE: Cases\n\n"
    REST = "PRIORITY: MUST\nKIND: FUNCTIONAL\nVERIFICATION: TEST\nACCEPTANCE: >>>\n- A second call answers 409.\n<<<\nSOURCE: charter\n"
    WRONG = HEAD + "[REQUIREMENT]\nUID: REQ-001\nTITLE: One\n" + BLOCK + REST + "STATUS: PROPOSED\nRATIONALE: >>>\nWhy.\n<<<\n\n[[/SECTION]]\n"

    def test_the_program_repairs_the_form_and_no_word(self):
        out = trace.tidy(self.WRONG, "DOC-REQ")
        self.assertEqual(sorted(out.splitlines()), sorted([*self.WRONG.splitlines(), "UID: DOC-REQ"]))
        self.assertIn(self.BLOCK, out)
        self.assertLess(out.index("RATIONALE:"), out.index("STATUS: PROPOSED"))
        self.assertEqual(trace.tidy(out, "DOC-REQ"), out)
        for bad in (self.WRONG.replace("SOURCE:", "ORIGIN:"), self.WRONG.replace("SOURCE: charter", "SOURCE: charter\nSOURCE: two")):
            self.assertIn("STATUS: PROPOSED\nRATIONALE:", trace.tidy(bad, "DOC-REQ"))   # not sure: StrictDoc says what is wrong

    def test_the_check_of_the_requirements_passes_and_saves_the_repaired_file(self):
        if not trace.strictdoc_exe():
            self.skipTest("StrictDoc is not installed")
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        f = d / trace.REQS
        f.parent.mkdir(parents=True)
        f.write_text(self.WRONG)
        req = {"id": "REQ-001", "title": "One", "statement": "The tool shall print this:\nSTATUS: done\n[REQUIREMENT]", "priority": "MUST", "kind": "functional",
               "verification": "test", "acceptance": ["A second call answers 409."], "source": "charter"}
        res = pack.req_check_task({"requirements": {"requirements": [req]}, "out": str(d / "out")}, d)
        self.assertEqual([p for p in res["problems"] if "StrictDoc" in p], [])
        self.assertEqual(f.read_text(), trace.tidy(self.WRONG, "DOC-REQ"))
        self.assertTrue(res["all_pass"], res["problems"])
        self.assertIn(trace.REQS, pack.TASK_TYPES["req_check"]["scope"])

    def test_a_directive_reads_no_file_of_this_computer(self):
        """StrictDoc follows `include`. The same text with a file of the check itself shows that this test can see it.
        @relation(SF-BLD-001, scope=function)"""
        if not trace.strictdoc_exe():
            self.skipTest("StrictDoc is not installed")
        d = Path(tempfile.mkdtemp(dir=BASE))
        self.addCleanup(shutil.rmtree, d)
        (d / "private.txt").write_text("only-for-the-owner")
        f = d / "wt" / trace.REQS
        f.parent.mkdir(parents=True)
        found = {}
        for name, path in (("outside", d / "private.txt"), ("inside", d / "in" / "near.txt")):
            out = d / ("in" if name == "inside" else "out")
            for x in (out, d / "in"):
                x.mkdir(exist_ok=True)
            (d / "in" / "near.txt").write_text("only-for-the-owner")
            f.write_text(trace.tidy(self.WRONG, "DOC-REQ").replace("RATIONALE: >>>", f"RATIONALE: >>>\n.. include:: {path}\n", 1))
            self.assertIn("include::", f.read_text())
            problems, _ = trace.export(d / "wt", out)
            found[name] = (bool(problems), any("only-for-the-owner" in h.read_text(errors="replace") for h in out.rglob("*.html")))
        self.assertEqual(found, {"outside": (True, False), "inside": (False, True)})


if __name__ == "__main__":
    unittest.main()


class Focus(unittest.TestCase):
    def test_fix_round_checks_only_what_failed(self):
        """@relation(SF-BLD-010, scope=function)"""
        con = ledger()
        con.execute("UPDATE projects SET stage='3-build' WHERE id='p1'")
        proj = dict(con.execute("SELECT * FROM projects WHERE id='p1'").fetchone())
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','design','1-design',?,'runner',0)",
                    (json.dumps({"work_packages": [{"id": "WP-01"}, {"id": "WP-02"}]}),))
        types = lambda: [r[0] for r in con.execute("SELECT type FROM tasks WHERE status='queued' ORDER BY id")]
        steps = [{"name": "tests: ui a", "group": "tests", "rc": 1}, {"name": "tests: ui b", "group": "tests", "rc": 0}]
        failed = {"all_pass": False, "problems": ["1 of 2 test cases fail"], "product_failed": True, "failed": 1, "steps": steps}
        pack.ingest(con, proj, {"type": "green_check", "stage": "3-build", "input": "{}"}, None, failed)
        self.assertEqual(types(), ["implement"])   # no check and no reviewers queued with the fix round
        inp = json.loads(con.execute("SELECT input FROM tasks WHERE status='queued'").fetchone()[0])
        con.execute("UPDATE tasks SET status='done'")
        out = {"wp": "all", "done": True, "files": [], "handoff": "", "design_conflicts": [], "hips": []}
        pack.ingest(con, proj, {"type": "implement", "stage": "3-build", "input": json.dumps(inp)}, None, out)
        self.assertEqual(types(), ["focus_check"])
        task = dict(con.execute("SELECT * FROM tasks WHERE type='focus_check'").fetchone())
        self.assertEqual(pack.runner_context(con, proj, task, {})["focus"], ["tests: ui a"])
        con.execute("UPDATE tasks SET status='done'")
        pack.ingest(con, proj, {"type": "focus_check", "stage": "3-build", "input": "{}"}, None,
                    {"all_pass": True, "problems": [], "focused": True, "failed": 0, "steps": []})
        self.assertEqual(types(), ["green_check"] + pack.review_tasks("3-build"))   # the full suite, then the reviewers

    def test_run_group_only(self):
        """@relation(SF-BLD-010, scope=function)"""
        d = repo({"x.txt": "x"})
        m = {"tests": [{"name": "a", "run": ["true"]}, {"name": "b", "run": ["true"]}]}
        st = build.run_group(m, "tests", d, Path(tempfile.mkdtemp(prefix="sw-only-", dir=BASE)), only=["tests: b"])
        self.assertEqual([s["name"] for s in st], ["tests: b"])


class FocusStop(unittest.TestCase):
    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_stop_at_a_dead_step_and_carry_counts(self):
        """@relation(SF-BLD-010, scope=function)"""
        dead = ('import sys; open(sys.argv[1], "w").write(\'<testsuite><testcase name="REQ-001 a"><failure message="x"/></testcase>'
                '<testcase name="REQ-001 b"><failure message="x"/></testcase></testsuite>\'); sys.exit(1)')
        d = repo({"dead.py": dead})
        m = {"tests": [{"name": "a", "run": ["python3", "dead.py", "{report}"]}, {"name": "b", "run": ["python3", "dead.py", "{report}"]}]}
        st = build.run_group(m, "tests", d, Path(tempfile.mkdtemp(prefix="sw-dead-", dir=BASE)), stop_dead=True)
        self.assertEqual([(s["name"], s["failed"], s["cases"]) for s in st], [("tests: a", 2, 2)])   # b never ran


class Evidence(unittest.TestCase):
    @unittest.skipIf(NO_OVERLAY, NO_OVERLAY)
    def test_a_test_step_keeps_the_reports_it_wrote_and_the_fix_round_sees_them(self):
        """@relation(SF-BLD-010, scope=function)"""
        w = ('import os, sys; os.makedirs(".ui-report/run1", exist_ok=True); os.makedirs("node_modules", exist_ok=True); '
             'open(".ui-report/run1/a.png", "w").write("png"); open("node_modules/x.json", "w").write("{}"); '
             'open(sys.argv[1], "w").write(\'<testsuite><testcase name="REQ-001 a"><failure message="x"/></testcase></testsuite>\'); sys.exit(1)')
        d = repo({"w.py": w})
        out = Path(tempfile.mkdtemp(prefix="sw-keep-", dir=BASE))
        st = build.run_group({"tests": [{"name": "a", "run": ["python3", "w.py", "{report}"]}]}, "tests", d, out)
        kept = Path(st[0]["kept"])
        self.assertEqual(sorted(str(f.relative_to(kept)) for f in kept.rglob("*") if f.is_file()), [".ui-report/run1/a.png"])
        self.assertFalse((Path(d) / ".ui-report").exists())   # the worktree stays clean
        self.assertEqual(sorted(x.name for x in out.iterdir()), ["kept", "tests-0"])   # no overlay layer left behind
        self.assertEqual(len(pack.failure_list([{"name": "n", "message": "m" * 9000}])[0]["message"]), 6000)
        self.assertEqual(len(pack.failure_list([{"name": "n", "message": "m" * 9000}] * 40)[0]["message"]), 600)


class PairDiff(unittest.TestCase):
    def test_two_runs_of_images_get_a_per_pair_report(self):
        """@relation(SF-BLD-010, scope=function)"""
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow missing")
        root = Path(tempfile.mkdtemp(prefix="sw-pd-", dir=BASE))
        for run, px in (("run1", (0, 0, 0)), ("run2", (0, 0, 9))):
            (root / "shots" / run).mkdir(parents=True)
            Image.new("RGB", (4, 4)).save(root / "shots" / run / "same.png")
            im = Image.new("RGB", (4, 4)); im.putpixel((2, 1), px); im.save(root / "shots" / run / "diff.png")
        build.pair_diffs(root)
        d = json.loads((root / "shots" / "pair-diff.json").read_text())
        self.assertEqual((d["byte_equal"], d["differing"]), (1, 1))
        self.assertEqual({k: d["pairs"][0][k] for k in ("file", "pixels_changed", "box", "max_channel_change", "decoded_equal")},
                         {"file": "diff.png", "pixels_changed": 1, "box": [2, 1, 3, 2], "max_channel_change": 9, "decoded_equal": False})


class EvidenceInWorktree(unittest.TestCase):
    def test_implement_worktree_gets_the_newest_checks_kept_files_untracked(self):
        """@relation(SF-BLD-010, scope=function)"""
        con = ledger()
        con.execute("UPDATE projects SET stage='3-build' WHERE id='p1'")
        proj = dict(con.execute("SELECT * FROM projects WHERE id='p1'").fetchone())
        kept = Path(tempfile.mkdtemp(prefix="sw-ev-", dir=BASE)) / "task9-1" / "tests-3" / "kept"
        (kept / "web" / ".ui-report").mkdir(parents=True)
        (kept / "web" / ".ui-report" / "a.png").write_text("png")
        add = lambda kind, body: con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1',?,'3-build',?,'runner',0)",
                                             (kind, json.dumps(body)))
        add("green_check", {"all_pass": False, "failed": 5, "steps": []})
        add("focus_check", {"all_pass": False, "failed": 1, "focused": True, "steps": [{"name": "tests: s", "kept": str(kept)}]})
        self.assertEqual(pack.newest_check(con, "p1", "3-build")[1]["failed"], 1)   # the focused check is the newer one
        wt = repo({"x.txt": "x"})
        pack.prepare_worktree(con, proj, {"type": "implement", "stage": "3-build"}, wt)
        self.assertTrue((Path(wt) / pack.EVIDENCE / "tests-3" / "web" / ".ui-report" / "a.png").is_file())
        from factory.core.runner import git
        self.assertEqual(git(wt, "status", "--porcelain").stdout.strip(), "")   # untracked and excluded: never committed
        task = {"id": 1, "type": "implement", "stage": "3-build", "input": json.dumps({"round": 2, "wp_index": "all"})}
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','design','1-design',?,'runner',0)",
                    (json.dumps({"work_packages": [{"id": "WP-01"}]}),))
        prompt, _ids = pack.build_prompt(con, proj, task, json.loads(task["input"]))
        self.assertIn(f'"folder": "{pack.EVIDENCE}/tests-3"', prompt)

    def test_the_rerun_of_unstable_tests_has_its_own_folder(self):
        """@relation(SF-BLD-010, scope=function)"""
        con, out = ledger(), Path(tempfile.mkdtemp(prefix="sw-ev-", dir=BASE)) / "task9-1"
        proj, steps = dict(con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()), []
        for name, kept in (("tests: s", out / "kept" / "tests-0"), ("rerun: s", out / "rerun" / "kept" / "tests-0")):   # the same folder name
            kept.mkdir(parents=True)
            (kept / "report.json").write_text(name)
            steps.append({"name": name, "kept": str(kept)})
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','green_check','3-build',?,'runner',0)", (json.dumps({"all_pass": False, "failed": 1, "steps": steps}),))
        wt = repo({"x.txt": "x"})
        pack.prepare_worktree(con, proj, {"type": "implement", "stage": "3-build"}, wt)
        self.assertEqual([(Path(wt) / pack.EVIDENCE / d / "report.json").read_text() for d in ("tests-0", "rerun-tests-0")], ["tests: s", "rerun: s"])


class Repanel(unittest.TestCase):
    def test_requeue_revives_a_failed_panel_of_an_unanswered_point(self):
        """@relation(SF-HIP-004, scope=function)"""
        from factory.core import owner_actions
        con = ledger()
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)",
                    (json.dumps({"short": "q", "panel": "failed", "owner_only": True, "options": ["a", "b"]}),))
        rid = con.execute("SELECT MAX(id) FROM records").fetchone()[0]
        for typ, st in (("hip_judge_primed", "quarantine"), ("hip_judge_unprimed", "cancelled"), ("hip_adjudicator", "cancelled")):
            con.execute("INSERT INTO tasks(project, type, stage, input, status, created_by, created) VALUES('p1',?,'3-build','{}',?,?,0)",
                        (typ, st, f"hip:{rid}"))
        first = con.execute("SELECT MIN(id) FROM tasks WHERE created_by=?", (f"hip:{rid}",)).fetchone()[0]
        out = owner_actions.task(con, first, "requeue", "version pin moved", "operator:test", "test")
        self.assertEqual(out["status"], owner_actions.APPLIED)
        self.assertEqual({r[0] for r in con.execute("SELECT status FROM tasks WHERE created_by=?", (f"hip:{rid}",))}, {"queued"})
        b = json.loads(con.execute("SELECT body FROM records WHERE id=?", (rid,)).fetchone()[0])
        self.assertEqual((b["panel"], b["owner_only"]), ("queued", False))


class Routes(unittest.TestCase):
    def test_routed_answer_reopens_the_owning_stage_and_build_resumes_with_a_check(self):
        """@relation(SF-BLD-010, SF-LAB-005, scope=function)"""
        con = ledger()
        con.execute("UPDATE projects SET stage='3-build' WHERE id='p1'")
        body = {"type": "decision", "action": "hip", "stage": "3-build", "short": "bad test", "question": "fix the test?",
                "options": ["tests stage fixes it", "do nothing"], "assumed": "tests stage fixes it",
                "routes": [{"option": "tests stage fixes it", "stage": "2-tests"}], "evidence": []}
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)",
                    (json.dumps(body),))
        row = con.execute("SELECT * FROM records WHERE kind='interaction_point'").fetchone()
        pack.apply_answer(con, row, body, "tests stage fixes it")
        self.assertEqual(con.execute("SELECT stage FROM projects WHERE id='p1'").fetchone()[0], "2-tests")
        self.assertIsNone(pack.stage_plan_for(con, "p1", "3-build", "exploratory"))
        q = [r[0] for r in con.execute("SELECT type FROM tasks WHERE stage='3-build' AND status='queued' ORDER BY id")]
        self.assertEqual(q, ["green_check"] + pack.review_tasks("3-build"))


def check(con, kind, failed, names, t, **k):
    con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1',?,'3-build',?,'runner',?)",
                (kind, json.dumps({"all_pass": False, "failed": failed, "problems": [f"{failed} fail"], "count_basis": "junit+tap",
                                   "failures": [{"name": n, "message": f"{n} broke"} for n in names], **k}), t))
    con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','check_return','3-build','{}','runner',?)", (t,))


def build_ledger():
    con = ledger()
    con.execute("UPDATE projects SET stage='3-build' WHERE id='p1'")
    return con, con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()


class Brake(unittest.TestCase):
    def test_a_count_basis_change_is_no_improvement(self):
        """@relation(SF-LAB-004, scope=function)"""
        con, _ = build_ledger()
        check(con, "green_check", 9, ["a"], 1)
        check(con, "focus_check", 3, ["b"], 2, focus=["t"])   # fewer, but a different basis (a focused rerun)
        self.assertFalse(pack.improving(con, "p1", "3-build", "fix"))
        check(con, "focus_check", 2, ["c"], 3, focus=["t"])
        self.assertTrue(pack.improving(con, "p1", "3-build", "fix"))

    def test_no_free_extension_and_one_point_per_stage(self):
        """@relation(SF-LAB-004, SF-HIP-007, scope=function)"""
        con, proj = build_ledger()
        for i in range(6):   # six fix rounds, all different failures, no improvement
            check(con, "green_check", 5, [f"x{i}"], i + 1)
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "round_limit")
        b = [json.loads(r[0]) for r in con.execute("SELECT body FROM records WHERE kind='interaction_point'")]
        self.assertEqual(len(b), 1)
        self.assertTrue(b[0]["owner_only"])                       # no improvement: no free first extension
        self.assertEqual(b[0]["action"], "round_limit")
        pack.new_round(con, proj, "3-build", None, "fix", {})   # the same limit again: no second point
        self.assertEqual(con.execute("SELECT COUNT(*) FROM records WHERE kind='interaction_point'").fetchone()[0], 1)

    def test_reopen_limit_raises_one_point(self):
        """@relation(SF-HIP-007, scope=function)"""
        con, proj = build_ledger()
        for i in range(pack.MAX_REOPENS):
            con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','reopened',?,?)", (json.dumps({"to": "2-tests"}), i + 1))
        for _ in range(3):
            self.assertEqual(pack.reopen(con, proj, "2-tests", None, {"x": 1}), "round_limit")
        self.assertEqual(con.execute("SELECT COUNT(*) FROM records WHERE kind='interaction_point'").fetchone()[0], 1)

    def test_project_cap_survives_defect_reopens(self):
        """@relation(SF-LAB-004, scope=function)"""
        con, proj = build_ledger()
        for i in range(pack.PROJECT_FIX_CAP):
            check(con, "green_check", 12 - i, [f"y{i}"], i + 1)   # improving every time
        con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','reopened',?,100)", (json.dumps({"to": "2-tests"}),))
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','baseline','3-build','{}','runner',100)")   # the cap outlives it
        check(con, "green_check", 1, ["z"], 101)   # the first check of a new pass
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "round_limit")
        con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','owner_amendment','{}',200)")   # a new owner scope
        con.execute("UPDATE records SET body=json_set(body,'$.status','applied') WHERE kind='interaction_point'")
        check(con, "green_check", 1, ["z"], 201)
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "requeued")

    def test_a_failure_that_survives_two_rounds_raises_one_stuck_point(self):
        """@relation(SF-LAB-004, SF-HIP-007, scope=function)"""
        con, proj = build_ledger()
        check(con, "green_check", 3, ["t1", "t2"], 1)
        check(con, "focus_check", 2, ["t1", "t3"], 2, focus=["s"])
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "requeued")   # only two checks so far
        check(con, "focus_check", 1, ["t1"], 3, focus=["s"])
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "stuck")
        row = con.execute("SELECT * FROM records WHERE kind='interaction_point'").fetchone()
        b = json.loads(row["body"])
        self.assertEqual((b["failures"], b["options"][0]), (["t1"], pack.MORE))
        self.assertIn("t1 broke", b["evidence"][0]["note"])
        con.execute("DELETE FROM tasks")
        self.assertEqual(pack.apply_answer(con, row, b, pack.MORE), "one more fix round")
        self.assertEqual([r[0] for r in con.execute("SELECT type FROM tasks WHERE status='queued'")], ["implement"])
        b.update(status="applied", answer=pack.MORE)
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), row["id"]))
        check(con, "focus_check", 1, ["t1"], 4, focus=["s"])
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "stuck")
        b2 = json.loads(con.execute("SELECT body FROM records WHERE kind='interaction_point' ORDER BY id DESC").fetchone()[0])
        self.assertNotIn(pack.MORE, b2["options"])   # the further round was tried: only the reopens (or stop) remain
        r2 = con.execute("SELECT * FROM records WHERE kind='interaction_point' ORDER BY id DESC").fetchone()
        pack.apply_answer(con, r2, b2, "reopen the tests stage")
        self.assertEqual(con.execute("SELECT stage FROM projects WHERE id='p1'").fetchone()[0], "2-tests")

    def test_a_failure_that_comes_back_in_new_passes_raises_the_same_question(self):
        """@relation(SF-LAB-004, SF-HIP-007, scope=function)"""
        con, proj = build_ledger()
        reopen = lambda t: con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','reopened',?,?)", (json.dumps({"to": "2-tests"}), t))
        check(con, "green_check", 2, ["t.py::t1", "x1"], 1)
        check(con, "green_check", 40, ["t.py::t1", "b0"] + [f"b{i}" for i in range(38)], 2)   # a broken run does not count
        reopen(3)
        check(con, "green_check", 2, ["t.py::t1", "x2"], 4)
        reopen(5)
        check(con, "focus_check", 1, ["t.py::t1"], 6, focus=["s"])
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "requeued")   # three real checks
        reopen(7)
        check(con, "green_check", 2, ["t.py::t1", "x3", "other/t.py::t1"], 8)
        self.assertEqual(pack.new_round(con, proj, "3-build", None, "fix", {}), "stuck")
        row = con.execute("SELECT id, body FROM records WHERE kind='interaction_point'").fetchone()
        b = json.loads(row["body"])
        self.assertEqual(b["failures"], ["t.py::t1"])
        self.assertIn("over several passes", b["question"])
        b.update(status="applied", answer="reopen the tests stage")
        con.execute("UPDATE records SET body=? WHERE id=?", (json.dumps(b), row["id"]))
        self.assertEqual(pack.returning_failures(con, "p1", "3-build"), [])   # asked: the count starts again

    def test_a_work_package_with_no_test_goes_to_the_tests_stage(self):
        """@relation(SF-LAB-005, SF-BLD-009, scope=function)"""
        con, proj = build_ledger()
        task = {"type": "green_check", "stage": "3-build", "input": "{}"}
        out = {"all_pass": False, "failed": 0, "product_failed": True, "problems": ["work packages with no component test: ['WP-02']"]}
        pack.ingest(con, proj, task, None, out)
        self.assertEqual(con.execute("SELECT stage FROM projects WHERE id='p1'").fetchone()[0], "2-tests")


class Standstill(unittest.TestCase):
    """The common rules about a project without work, for this team: its own questions, its stages and the panel of judges."""
    def setUp(self):
        from factory.core import lifecycle, owner_actions
        self.con, _ = build_ledger()
        self.con.execute("INSERT INTO events(project, kind, body, created) VALUES('p1','advanced',?,0)", (json.dumps({"frm": "2-tests", "to": "3-build"}),))
        self.look = lambda: (lifecycle.step(self.con, pack, "p1"), self.idle())[1]
        self.answer = lambda rid, choice: owner_actions.answer(self.con, pack, rid, choice, "owner:web", "test")

    def idle(self):
        return [r["id"] for r, b in hips.open_points(self.con, "p1") if (b.get("action") or "").startswith("idle:")]

    def ask(self, action, at="3-build", **more):
        return self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point',?,?,'runner',1)", (at, json.dumps(
            {"type": "decision", "action": action, "short": action, "question": "q?", "options": ["allow two more rounds", "stop the project"], "blocking": True, **more}))).lastrowid

    def test_one_question_about_one_standstill(self):
        """@relation(SF-HIP-004, scope=function)"""
        for action, stage, more, asks in ((pack.CONFLICT_ACTION, "3-build", {}, 0), ("stuck", "3-build", {}, 0), ("incomplete_review", "3-build", {}, 0), ("trace_infra", "3-build", {}, 0),
                                          ("hang", "3-build", {}, 0), ("hip", "3-build", {}, 0), ("hip", "3-build", {"blocking": False}, 1), ("round_limit", "3-build", {}, 0),
                                          ("round_limit", "2-tests", {"stage": "2-tests", "reopen_from": "3-build"}, 0), ("round_limit", "2-tests", {}, 1)):
            with self.subTest(action, at=stage, **{k: v for k, v in more.items() if k != "stage"}):
                self.setUp()   # a ledger of its own
                self.ask(action, stage, **more)
                self.assertEqual(len(self.look()), asks)
                self.assertEqual(len(self.look()), asks)   # and never a second one

    def test_the_panel_answers_a_standstill_once_then_the_owner(self):
        """@relation(SF-HIP-004, scope=function)"""
        self.con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','hip_policy','3-build','{\"judge_level\": 4}','owner:cli',1)")
        panel = lambda: self.con.execute("SELECT COUNT(*) FROM tasks WHERE type LIKE 'hip_%'").fetchone()[0]
        first = self.look()
        hips.sweep(self.con, pack)
        self.assertEqual((len(first), panel()), (1, 3))
        self.con.execute("UPDATE tasks SET status='done'")
        asked = json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (first[0],)).fetchone()[0])
        self.assertEqual(asked["options"], ["queue the work of this stage again", "stop the project"])   # the team has no lab head
        self.assertEqual(self.answer(first[0], asked["options"][0])["status"], "applied")
        self.assertEqual(self.look(), [])   # work is queued
        self.con.execute("UPDATE tasks SET status='done'")   # and leads nowhere
        again = self.look()
        hips.sweep(self.con, pack)
        self.assertEqual((len(again), panel()), (1, 3))   # no second panel: it could buy rounds without an end
        self.assertTrue(hips.owner_only(json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (again[0],)).fetchone()[0])))

    def test_an_ended_project_takes_no_answer_and_stop_does_not_change_it(self):
        """@relation(SF-HIP-004, scope=function)"""
        asks = [self.ask(a) for a in (*pack.DECIDES, "round_limit", "idle:3-build", "hip")]
        self.con.execute("UPDATE projects SET status='reported'")
        for rid in asks:
            for choice in ("allow two more rounds", "stop the project"):
                self.assertEqual(self.answer(rid, choice)["status"], "refused", (rid, choice))
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p1'").fetchone()[0], "reported")
        self.con.execute("UPDATE projects SET status='active'")
        self.assertEqual(self.answer(asks[1], "stop the project")["status"], "applied")   # while it runs, the owner can end it
        self.assertEqual(self.con.execute("SELECT status FROM projects WHERE id='p1'").fetchone()[0], "stopped")


class Supervisor(unittest.TestCase):
    def test_reap_push_and_start(self):
        """@relation(SF-OPS-001, scope=function)"""
        from factory.core import supervisor
        con, _ = build_ledger()
        con.execute("INSERT INTO tasks(project, type, stage, input, status, lease_pid, lease_deadline, created) "
                    "VALUES('p1','implement','3-build','{}','running',999999,1,0)")   # its worker is gone
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',?)",
                    (json.dumps({"short": "tests reopened 6 times", "owner_only": True, "options": ["a"]}), 1000.0))
        sent, started = [], []
        send = lambda t, b: (sent.append((t, b)), (True, ""))[1]
        start = lambda: (started.append(1), (True, ""))[1]
        res = supervisor.supervise(con, pack, now=1000.0 + 60, send=send, start=start)
        self.assertEqual(con.execute("SELECT status FROM tasks").fetchone()[0], "queued")   # reaped without a worker
        self.assertTrue(res["started"]) ; self.assertEqual(len(started), 1)
        self.assertEqual(len(sent), 1); self.assertIn("factory answer", sent[0][1])
        supervisor.supervise(con, pack, now=1000.0 + 3600, send=send, start=start)
        self.assertEqual(len(sent), 1)                       # not again before the next age alarm
        supervisor.supervise(con, pack, now=1000.0 + 25 * 3600, send=send, start=start)
        self.assertEqual(len(sent), 2)                       # the 24 h alarm
        con.execute("UPDATE tasks SET status='done'")
        supervisor.supervise(con, pack, now=1000.0 + 26 * 3600, send=send, start=start)
        self.assertTrue(any("is idle" in t for t, _ in sent))   # nothing queued or running: the owner hears it


    def test_a_narrower_focus_is_another_basis(self):
        """@relation(SF-LAB-004, scope=function)"""
        con, _ = build_ledger()
        check(con, "focus_check", 5, ["a"], 1, focus=["s1", "s2"])
        check(con, "focus_check", 1, ["b"], 2, focus=["s1"])   # fewer only because fewer steps ran
        self.assertFalse(pack.improving(con, "p1", "3-build", "fix"))

    def test_stuck_offers_only_earlier_stages(self):
        """@relation(SF-LAB-004, scope=function)"""
        con, proj = build_ledger()
        con.execute("UPDATE projects SET stage='2-tests'")
        proj = con.execute("SELECT * FROM projects WHERE id='p1'").fetchone()
        for i in range(3):
            con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','red_check','2-tests',?,'runner',?)",
                        (json.dumps({"all_pass": False, "problems": ["test file x.test.ts does not parse"]}), i + 1))
        self.assertTrue(pack.stuck_point(con, proj, "2-tests", None, {"round": 4, "fix": {"problems": ["p"]}}))
        b = json.loads(con.execute("SELECT body FROM records WHERE kind='interaction_point'").fetchone()[0])
        self.assertEqual(b["options"], [pack.MORE, "reopen the design stage", "stop the project"])
        self.assertEqual(b["planned_round"]["fix"]["problems"], ["p"])   # the round's own payload is kept

    def test_no_component_test_verdict_needs_a_sound_run(self):
        """@relation(SF-LAB-005, SF-BLD-009, scope=function)"""
        from unittest import mock
        d = repo({"x.txt": "x"})
        ctx = {"out": tempfile.mkdtemp(prefix="sw-g-", dir=BASE), "design": {"work_packages": [{"id": "WP-01", "scope": ["src/**"]},
               {"id": "WP-02", "scope": ["lib/**"]}], "test_globs": ["tests/**"]}, "must": [], "requirements": {"requirements": []}}
        cases = [{"name": "REQ-001 WP-01 ok", "status": "passed", "message": ""}]
        for rc, expect in ((0, True), (1, False)):
            steps = [{"name": "tests: unit", "group": "tests", "rc": rc, "report_ok": True, "tail": "", "seconds": 1}]
            with mock.patch.object(build, "full_run", return_value=({}, steps, cases)), mock.patch.object(pack.trace, "compose", return_value=[]):
                out = pack._green(ctx, d, smoke=False, build_too=True)
            self.assertEqual(any("no component test" in x for x in out["problems"]), expect, out["problems"])


class SupervisorOwner(unittest.TestCase):
    def test_points_the_sweep_leaves_to_the_owner_and_null_kind_projects(self):
        """@relation(SF-OPS-001, scope=function)"""
        from factory.core import supervisor
        con, _ = build_ledger()
        con.execute("UPDATE projects SET kind=NULL")   # as `factory project` creates it
        add = lambda b: con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)",
                                    (json.dumps(b),))
        add({"type": "conflict", "question": "Task 9 (hip_judge_primed) is on hold"})          # owner-only by marker
        add({"type": "decision", "short": "big", "importance": 3, "options": ["a", "b"]})      # judge level 0: above it
        add({"type": "information", "short": "fyi"})                                           # never pushed
        sent = []
        supervisor.point_pushes(con, 100.0, send=lambda t, b: (sent.append(b), (True, ""))[1])
        self.assertEqual(len(sent), 2, sent)

    def test_a_failed_push_is_retried_not_used_up(self):
        """@relation(SF-OPS-001, scope=function)"""
        from factory.core import supervisor
        con, _ = build_ledger()
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('p1','interaction_point','3-build',?,'runner',0)",
                    (json.dumps({"short": "q", "owner_only": True}),))
        tries = []
        down = lambda t, b: (tries.append(1), (False, "no bus"))[1]
        supervisor.point_pushes(con, 100.0, send=down)
        supervisor.point_pushes(con, 200.0, send=down)          # within the retry wait: not tried again
        self.assertEqual(len(tries), 1)
        supervisor.point_pushes(con, 100.0 + supervisor.RETRY_S + 1, send=lambda t, b: (tries.append(2), (True, ""))[1])
        self.assertEqual(tries, [1, 2])
        supervisor.point_pushes(con, 100.0 + supervisor.RETRY_S + 60, send=lambda t, b: (tries.append(3), (True, ""))[1])
        self.assertEqual(tries, [1, 2])                         # delivered once: the next push waits for the 24 h alarm
