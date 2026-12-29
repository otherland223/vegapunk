"""Selfcheck, the pilot unit, owner minutes, the facts the pages for operators must name.

Selfcheck is tested check by check against files in a temp folder and a temp ledger. The suite step is tested
with a stub command, never with the real suite. Nothing here reads the live state or a real planning repo.
Run: python3 -m unittest tests.test_consistency  (from the repo root)
"""
import io, json, os, re, shutil, subprocess, sys, tempfile, time, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

TMP = Path(tempfile.mkdtemp(prefix="factory-p83-"))
(TMP / "TEST_STATE").touch()   # its folders are states of tests, also those that a test fills before it opens the ledger
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
from factory.core import db, digest, owner_actions, runner, selfcheck  # noqa: E402
from factory.packs.research import pack  # noqa: E402
from factory import cli  # noqa: E402
import needs  # noqa: E402

APPENDIX = """# Plan

## Appendix A: spec-part list

| # | Part (spec name) | Spec status v0.22 | Target | What closes it |
|---|---|---|---|---|
| F1 | Ledger | built | built, Phase 0 | triggers |
| F3 | Interaction point router | not built | later | Deferred |
| P5 | Paper generation | not built | Phase 5 (checked Markdown report); Quarto later | report |

## Next section
| F9 | Not a part | x | y | z |
"""


def git(repo, *a):
    return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout.strip()


def new_repo(path, files):
    """A git repo with one commit on main and one on a side branch. Returns (main commit, side commit)."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    for k, v in (("user.name", "t"), ("user.email", "t@t")):
        git(path, "config", k, v)
    for rel, text in files.items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text)
    git(path, "add", "-A")
    git(path, "commit", "-qm", "init")
    main = git(path, "rev-parse", "HEAD")
    git(path, "checkout", "-qb", "side")
    (path / "side.txt").write_text("x")
    git(path, "add", "-A")
    git(path, "commit", "-qm", "side")
    side = git(path, "rev-parse", "HEAD")
    git(path, "checkout", "-q", "main")
    return main, side


def spec_html(parts, banner="2 built, 0 partial, 1 later"):
    return (f'<html><div class="banner">Status: {banner}, 0 blocked.</div>\n'
            f'<script type="application/json" id="factory-parts">{json.dumps({"parts": parts})}</script></html>')


class Selfcheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()
        cls.planning = TMP / "planning"
        cls.pcommit, _ = new_repo(cls.planning, {
            "docs/factory/BUILD-PLAN-v2.1.md": APPENDIX,
            "docs/DECISIONS.md": "# Decisions\n\n## D-028\nThe charter record was inserted by hand. Accepts HASH.\n\n## D-029\nAnother decision that names no finding.\n",
            "docs/accepted-findings.json": '{"accepted": []}\n',
            "docs/DATA-REGISTER.md": "| Example survey (doi 10.7910/DVN/TESTAA) | ok |\n| Second set (zenodo 4421000) | ok |\n"})
        cls.frepo = TMP / "factory-repo"   # stands for the factory repo with its main branch
        cls.commit, cls.side = new_repo(cls.frepo, {"README.md": "factory\n"})

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"FACTORY_PLANNING": str(self.planning)})
        self.env.start()
        self.addCleanup(self.env.stop)
        for k in ("FACTORY_CHANNEL", "FACTORY_SPEC", "FACTORY_BUILD_PLAN", "FACTORY_DATA_REGISTER", "FACTORY_DECISIONS_MD",
                  "FACTORY_ACCEPTED_FINDINGS"):
            os.environ.pop(k, None)
        self.accept('{"accepted": []}\n')
        self.path = mock.patch.object(selfcheck, "PILOT_PATH", str(FAKE))   # never the real ~/.local/bin/claude in a test
        self.path.start()
        self.addCleanup(self.path.stop)
        self.repo = mock.patch.object(selfcheck, "REPO", self.frepo)
        self.repo.start()
        self.addCleanup(self.repo.stop)

    def accept(self, text):
        """Write and commit the accepted-findings.json of the stand-in planning repo."""
        f = self.planning / "docs" / "accepted-findings.json"
        if not f.exists() or f.read_text() != text:
            f.write_text(text)
            git(self.planning, "commit", "-qm", "accepted findings", "--", "docs/accepted-findings.json")

    def parts(self, **change):
        p = [{"id": "F1", "name": "Ledger", "status": "built", "commit": self.commit},
             {"id": "F3", "name": "Interaction point router", "status": "later", "commit": ""},
             {"id": "P5", "name": "Paper generation", "status": "built", "commit": self.commit}]
        for pid, fields in change.items():
            next(x for x in p if x["id"] == pid).update(fields)
        return p

    def write_spec(self, text):
        (self.planning / "docs" / "factory" / "spec.html").write_text(text)

    # ---------- spec parts ----------
    def test_parts_agree(self):
        self.write_spec(spec_html(self.parts()))
        ok, detail = selfcheck.check_parts()
        self.assertTrue(ok, detail)
        with mock.patch.dict(os.environ, {"FACTORY_SPEC": str(self.planning / "docs" / "factory" / "spec.html")}):
            self.assertIn("(override)", selfcheck.check_parts()[1])   # one moved file, and the line says so
        self.assertEqual(selfcheck.appendix_parts(APPENDIX)["P5"][0], "Paper generation")
        self.assertNotIn("F9", selfcheck.appendix_parts(APPENDIX))   # rows after the appendix table do not count

    def test_spec_without_a_part_block_fails(self):
        self.write_spec("<html><p>Construction status: 20 built, 11 partial, 7 not built</p></html>")
        ok, detail = selfcheck.check_parts()
        self.assertFalse(ok)
        self.assertIn("no JSON part block", detail)

    def test_part_mismatches_fail(self):
        block = lambda parts: f'<script type="application/json" id="factory-parts">{json.dumps(parts)}</script>'
        cases = {"ids differ": spec_html(self.parts()[:2], "1 built, 0 partial, 1 later"),
                 "name": spec_html(self.parts(F1={"name": "The ledger"})),
                 "not on main": spec_html(self.parts(P5={"commit": self.side})),
                 "is not on main": spec_html(self.parts(P5={"commit": ""})),
                 "later as a whole": spec_html(self.parts(F3={"status": "partial"}), "2 built, 1 partial, 0 later"),
                 "is not one of": spec_html(self.parts(F3={"status": "maybe"}), "2 built, 0 partial, 0 later"),
                 "the banner says": spec_html(self.parts(), "20 built, 11 partial, 7 not built"),
                 "not readable": '<script type="application/json" id="factory-parts">{broken</script>',
                 "gives no": '<div class="banner">Thirty built and seven partial.</div>' + block(self.parts()),
                 "gives no ": '<div class="banner">nothing</div><p>2 built, 0 partial, 1 later</p>' + block(self.parts()),
                 "duplicate part ids": spec_html(self.parts() + [self.parts()[0]], "3 built, 0 partial, 1 later"),
                 "has no later part": spec_html(self.parts(F1={"status": "later"}, P5={"status": "later"}), "0 built, 0 partial, 3 later"),
                 "is not on main ": spec_html(self.parts(P5={"commit": self.pcommit}))}   # a commit of another repo does not count
        for why, html in cases.items():
            with self.subTest(why):
                self.write_spec(html)
                ok, detail = selfcheck.check_parts()
                self.assertFalse(ok)
                self.assertIn(why.strip(), detail)

    def test_repo_without_main_gives_one_line(self):
        r = TMP / "no-main"
        r.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "work", str(r)], check=True)
        self.write_spec(spec_html(self.parts(P5={"commit": self.side})))
        with mock.patch.object(selfcheck, "REPO", r):
            ok, detail = selfcheck.check_parts()
        self.assertFalse(ok)
        self.assertIn(f"no branch main in {r}", detail)
        self.assertNotIn("is not on main", detail)

    # ---------- ledger and audit, accepted findings ----------
    def unattributed(self, con):
        con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES('x', 'note', '0', '{}', NULL, 0)")
        findings, _ = __import__("factory.core.audit", fromlist=["run"]).run(con)
        return [(k, m) for k, m in findings if k == "unattributed"][0]

    def test_findings_need_an_accepted_line_with_a_decision(self):
        con = db.connect(TMP / "audit.sqlite")
        kind, msg = self.unattributed(con)
        h = selfcheck.finding_hash(kind, msg)
        ok, detail = selfcheck.check_ledger_audit(con)
        self.assertFalse(ok)
        self.assertIn(h, detail)
        md = self.planning / "docs" / "DECISIONS.md"
        md.write_text(md.read_text().replace("HASH", h))
        owner_h = con.execute("INSERT INTO decisions(verbatim, writer, created) VALUES(?, 'owner:cli', 0)", (f"accept {h}",)).lastrowid
        # only a D-NNN section that names the hash counts: a ledger decision does not, even an owner's that names it
        for decision, expect in (("D-028", True), ("D-029", False), ("D-099", False), (owner_h, False), (str(owner_h), False),
                                 ("28", False), (True, False)):
            with self.subTest(decision=decision):
                self.accept(json.dumps({"accepted": [{"hash": h, "decision": decision, "finding": f"{kind}: {msg}"}]}))
                ok, detail = selfcheck.check_ledger_audit(con)
                self.assertEqual(ok, expect, detail)
        self.accept(json.dumps({"accepted": [{"hash": "not-a-hash", "decision": "D-028"}]}))
        self.assertFalse(selfcheck.check_ledger_audit(con)[0])
        self.accept("{broken")
        self.assertIn("not readable", selfcheck.check_ledger_audit(con)[1])
        self.assertFalse(selfcheck.check_ledger_audit(None)[0])

    def test_accepted_file_must_be_the_committed_one_in_the_planning_repo(self):
        con = db.connect(TMP / "audit2.sqlite")
        ok, detail = selfcheck.check_ledger_audit(con)
        self.assertTrue(ok, detail)
        f = self.planning / "docs" / "accepted-findings.json"
        f.write_text('{"accepted": []}\n\n')
        self.addCleanup(f.write_text, '{"accepted": []}\n')
        ok, detail = selfcheck.check_ledger_audit(con)
        self.assertFalse(ok)
        self.assertIn("differs from the committed copy", detail)
        f.write_text('{"accepted": []}\n')
        outside = TMP / "accepted-outside.json"
        outside.write_text('{"accepted": []}\n')
        with mock.patch.dict(os.environ, {"FACTORY_ACCEPTED_FINDINGS": str(outside)}):
            ok, detail = selfcheck.check_ledger_audit(con)
        self.assertFalse(ok)
        self.assertIn("outside the planning repo", detail)

    def test_without_a_planning_repo_its_lines_are_skipped_and_no_finding_is_accepted(self):
        con = db.connect(TMP / "no-planning.sqlite")
        with mock.patch.dict(os.environ):
            os.environ.pop("FACTORY_PLANNING")
            for check in (selfcheck.check_parts, lambda: selfcheck.check_dois(con)):
                ok, detail = check()
                self.assertIsNone(ok)
                self.assertIn("FACTORY_PLANNING", detail)
            ok, detail = selfcheck.check_ledger_audit(con)
            self.assertTrue(ok, detail)   # no finding, nothing to accept
            self.unattributed(con)
            ok, detail = selfcheck.check_ledger_audit(con)
            self.assertFalse(ok)          # a finding still fails
            self.assertIn("FACTORY_PLANNING", detail)
            with mock.patch.object(selfcheck, "checks", lambda p, q: [("spec parts", selfcheck.check_parts)]):
                self.assertEqual(selfcheck.run(pack)[0][:2], ("spec parts", "SKIP"))

    def test_no_ledger_is_a_failure_and_creates_nothing(self):
        missing = TMP / "no-state" / "ledger.sqlite"
        with mock.patch.object(db, "DB_PATH", missing), mock.patch.object(selfcheck, "check_suite", lambda: (True, "stub")):
            rows = {n: (s, d) for n, s, d in selfcheck.run(pack, quick=True)}
        self.assertEqual(rows["ledger and audit"][0], "FAIL")
        self.assertIn("no ledger", rows["ledger and audit"][1])
        self.assertEqual(rows["data register"][0], "FAIL")
        self.assertFalse(missing.exists())
        self.assertFalse(missing.parent.exists())

    # ---------- the other quick checks ----------
    def test_prompt_provenance(self):
        ok, detail = selfcheck.check_prompts(pack)
        self.assertTrue(ok, detail)   # every shipped prompt file has its header
        d = TMP / "prompts"
        d.mkdir()
        (d / "a.md").write_text("<!-- Provenance: written for this factory. -->\n## Task\n")
        (d / "b.md").write_text("## Task without a header\n")
        ok, detail = selfcheck.check_prompts(type("P", (), {"PROMPTS": d}))
        self.assertFalse(ok)
        self.assertIn("b.md", detail)
        self.assertNotIn("a.md", detail)
        self.assertFalse(selfcheck.check_prompts(type("P", (), {"PROMPTS": TMP / "empty-prompts"}))[0])   # no files is no pass

    def test_every_dataset_doi_needs_a_register_row(self):
        con = db.connect(TMP / "dois.sqlite")
        ins = "INSERT INTO datasets(key, host, record, version, created) VALUES(?,?,?,?,0)"
        con.execute(ins, ("dataverse-10-7910-dvn-testaa-v1.0", "dataverse", "doi:10.7910/DVN/TESTAA", "1.0"))
        con.execute(ins, ("zenodo-4421000-v1", "zenodo", "4421000", "1"))
        ok, detail = selfcheck.check_dois(con)
        self.assertTrue(ok, detail)
        reg = self.planning / "docs" / "DATA-REGISTER.md"
        for why, row, text in (("has no row", ("dataverse-10-0-new-v1", "dataverse", "doi:10.0/NEW", "1"), None),
                               ("has no row", ("zenodo-442-v1", "zenodo", "442", "1"), None),          # a prefix of 4421000
                               ("says banned", ("dv-banset-v1", "dataverse", "doi:10.9/BANSET", "1"), "| BANSET (doi 10.9/BANSET) | **AI use banned [V]** | banned for AI use |\n"),
                               ("says excluded", ("dv-mm-v1", "dataverse", "doi:10.9/MM", "1"), "| MM (doi 10.9/MM) | excluded |\n"),
                               ("has no row", ("dv-text-v1", "dataverse", "doi:10.9/TXT", "1"), "Notes: doi 10.9/TXT is named outside the table.\n"),
                               ("empty record", ("dv-empty-v1", "dataverse", "", "1"), None),
                               ("has no row", ("dv-bare-v1", "dataverse", "TESTAA", "1"), None),          # no boundary before
                               ("has no row", ("dv-one-v1", "dataverse", "1", "1"), "| Other (doi 10.9/X) | 1,000 | x |\n"),
                               ("says to verify", ("dv-tv-v1", "dataverse", "doi:10.9/TV", "1"), "| TV (doi 10.9/TV) | 81 | **to verify** | ok |\n"),
                               ("says do not fetch", ("dv-dnf-v1", "dataverse", "doi:10.9/DNF", "1"), "| DNF (doi 10.9/DNF) | x | not usable, do not fetch |\n"),
                               ("has no row", ("dv-later-v1", "dataverse", "doi:10.9/LATE", "1"), "| Other | see doi 10.9/LATE in the notes |\n")):
            with self.subTest(row=row[0]):
                c2 = db.connect(TMP / f"dois-{row[0]}.sqlite")
                c2.execute(ins, row)
                old = reg.read_text()
                if text:
                    reg.write_text(old + text)
                try:
                    ok, detail = selfcheck.check_dois(c2)
                finally:
                    reg.write_text(old)
                self.assertFalse(ok)
                self.assertIn(why, detail)
        for n, (doi, text) in enumerate((("10.9/NX", "| NX (doi 10.9/NX) | not excluded, usable |\n"),
                                         ("10.9/NB", "| NB (doi 10.9/NB) | AI use banned in the EU only, licence CC0 |\n"))):
            with self.subTest(doi=doi):   # words inside a cell's text do not block, only a status word at its start
                c3 = db.connect(TMP / f"dois-ok-{n}.sqlite")
                c3.execute(ins, (f"dv-ok-{n}", "dataverse", "doi:" + doi, "1"))
                old = reg.read_text()
                reg.write_text(old + text)
                try:
                    ok, detail = selfcheck.check_dois(c3)
                finally:
                    reg.write_text(old)
                self.assertTrue(ok, detail)
        os.environ["FACTORY_DATA_REGISTER"] = str(TMP / "nowhere.md")
        self.assertIn("no data register", selfcheck.check_dois(con)[1])

    def test_disk_floors(self):
        with mock.patch.object(selfcheck, "TMP_FLOOR", 0), mock.patch.object(selfcheck, "STATE_FLOOR", 0):
            self.assertTrue(selfcheck.check_disk()[0])
        with mock.patch.object(selfcheck, "TMP_FLOOR", 1 << 60):
            ok, detail = selfcheck.check_disk()
            self.assertFalse(ok)
            self.assertIn("/tmp", detail)
        with mock.patch.object(selfcheck, "STATE_FLOOR", 1 << 60):
            ok, detail = selfcheck.check_disk()
            self.assertFalse(ok)
            self.assertIn("state disk", detail)
        self.assertEqual((selfcheck.TMP_FLOOR, selfcheck.STATE_FLOOR), (4 << 30, 25 << 30))

    def test_zero_byte_tracked_files(self):
        with mock.patch.object(selfcheck, "REPO", ROOT):
            ok, detail = selfcheck.check_zero_bytes()
        self.assertTrue(ok, detail)   # this repo
        r = TMP / "repo0"
        (r / "tests").mkdir(parents=True)
        (r / "factory").mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(r)], check=True)
        (r / "tests" / "run_suite.sh").write_text("")
        (r / "factory" / "ok.py").write_text("x = 1\n")
        (r / "empty-outside.txt").write_text("")
        git(r, "add", "-A")
        with mock.patch.object(selfcheck, "REPO", r):
            ok, detail = selfcheck.check_zero_bytes()
        self.assertFalse(ok)
        self.assertIn("tests/run_suite.sh", detail)
        self.assertNotIn("empty-outside", detail)

    def test_guard_units_version_and_env(self):
        """@relation(SF-CORE-003, scope=function)"""
        with mock.patch.object(selfcheck, "REPO", ROOT):
            ok, detail = selfcheck.check_guard_and_units()
            self.assertTrue(ok, detail)
            with mock.patch.object(selfcheck, "UNIT_FILES", selfcheck.UNIT_FILES + ("systemd/nope.service",)):
                self.assertIn("nope.service", selfcheck.check_guard_and_units()[1])
        with mock.patch.object(selfcheck, "PILOT_PATH", str(FAKE)):
            self.assertTrue(selfcheck.check_claude_version()[0])   # the fake claude reports the pinned version
            for v in ("2.1.999 (Claude Code)", "2.1.3140 (Claude Code)"):
                with mock.patch.dict(os.environ, {"FAKE_VERSION": v}):
                    ok, detail = selfcheck.check_claude_version()
                    self.assertFalse(ok, v)
                    self.assertIn(v.split()[0], detail)
        stub = TMP / "stub-claude"
        stub.mkdir()
        (stub / "claude").write_text("#!/bin/sh\n# factory-fake-claude\necho '2.1.319 (Claude Code)'\nexit 3\n")
        (stub / "claude").chmod(0o755)
        with mock.patch.object(selfcheck, "PILOT_PATH", str(stub)):
            ok, detail = selfcheck.check_claude_version()
        self.assertFalse(ok)
        self.assertIn("exit 3", detail)
        with mock.patch.object(selfcheck, "PILOT_PATH", str(TMP / "no-bin")):
            self.assertFalse(selfcheck.check_claude_version()[0])
        self.assertTrue(self.path.temp_original.startswith(str(Path.home() / ".local/bin")))   # the unpatched value
        lock = TMP / "env.lock"
        lock.write_text("pinned==1\n")
        p = type("P", (), {"ANALYSIS_LOCK": lock})
        self.assertFalse(selfcheck.check_analysis_env(p)[0])
        from factory.core import analysis
        root = analysis.ENV_ROOT / analysis.sha_file(lock)[:16]
        (root / "venv" / "bin").mkdir(parents=True)
        (root / "venv" / "bin" / "python").write_text("")
        self.assertFalse(selfcheck.check_analysis_env(p)[0])   # a venv without ready.json is half built
        (root / "ready.json").write_text("{}")
        self.assertFalse(selfcheck.check_analysis_env(p)[0])   # an empty record is not a built environment
        empty = TMP / "empty.lock"
        empty.write_text("")
        good = analysis.ensure_env(empty)   # a real build: the pinned uv-managed Python
        (root / "ready.json").write_text(json.dumps(dict(good, python_home="/usr")))
        self.assertFalse(selfcheck.check_analysis_env(p)[0])   # a venv on the system Python
        (root / "ready.json").write_text(json.dumps(good))
        self.assertTrue(selfcheck.check_analysis_env(p)[0])

    def test_the_sandbox_line_runs_a_script(self):
        from factory.core import analysis
        lock = TMP / "sandbox.lock"
        lock.write_text("pinned==2\n")
        p = type("P", (), {"ANALYSIS_LOCK": lock})
        self.assertFalse(selfcheck.check_sandbox(p)[0])           # no environment
        root = analysis.ENV_ROOT / analysis.sha_file(lock)[:16]
        root.mkdir(parents=True)
        (root / "ready.json").write_text("{}")
        self.assertFalse(selfcheck.check_sandbox(p)[0])           # an environment that was not finished
        (root / "ready.json").write_text(json.dumps({"venv": "/v", "python_home": "/h"}))

        def ran(script, mounts, out, env, timeout):
            self.assertEqual((env["venv"], env["python_home"]), ("/v", "/h"))   # all that the sandbox mounts
            out.mkdir()
            (out / "hello.txt").write_text("3.14.8")
            return {"returncode": 0, "stderr": ""}
        with mock.patch.object(analysis, "run", side_effect=ran):
            self.assertEqual(selfcheck.check_sandbox(p), (True, "a script ran in the sandbox with Python 3.14.8"))
        with mock.patch.object(analysis, "run", return_value={"returncode": 127, "stderr": "prlimit: failed to execute python"}):
            ok, detail = selfcheck.check_sandbox(p)
        self.assertFalse(ok)
        self.assertIn("failed to execute python", detail)

    # ---------- the full-only lines ----------
    def test_suite_step_keeps_the_floor_and_a_timeout(self):
        seen = TMP / "seen.json"
        stub = [sys.executable, "-c", f"import json, os, sys; json.dump(dict(os.environ), open({str(seen)!r}, 'w')); "
                                      "print('Ran 300 tests in 1s'); sys.exit(0)"]
        with mock.patch.dict(os.environ, {"FACTORY_MIN_TESTS": "1", "FACTORY_CHANNEL": "web"}):
            ok, detail = selfcheck.check_suite(stub)
        self.assertTrue(ok, detail)
        self.assertIn("Ran 300 tests", detail)
        env = json.loads(seen.read_text())
        self.assertNotIn("FACTORY_MIN_TESTS", env)   # the caller cannot lower the floor of run_suite.sh
        self.assertNotIn("FACTORY_CHANNEL", env)
        # a stub run_suite.sh that applies the floor as the real one does: 5 tests with the floor left at 250 fail
        fake = TMP / "suite-floor.sh"
        fake.write_text('echo "Ran 5 tests in 0.1s" >&2\nif [ 5 -lt "${FACTORY_MIN_TESTS:-250}" ]; then echo "run_suite: only 5 tests ran" >&2; exit 1; fi\n')
        with mock.patch.dict(os.environ, {"FACTORY_MIN_TESTS": "1"}):
            ok, detail = selfcheck.check_suite(["sh", str(fake)])
        self.assertFalse(ok)
        self.assertIn("only 5 tests", detail)
        ok, detail = selfcheck.check_suite([sys.executable, "-c", "print('all good')"])
        self.assertFalse(ok)   # exit 0 without a "Ran N tests" line is no pass
        self.assertIn("no 'Ran N tests' line", detail)

    def test_suite_timeout_kills_the_group_and_removes_its_folder(self):
        cache = TMP / "cache-timeout"
        base = cache / "factory-test-tmp"
        base.mkdir(parents=True)
        other = base / "run-other-1"   # a folder of another run: never touched
        other.mkdir()
        pidfile = TMP / "grandchild.pid"
        stub = TMP / "slow-suite.sh"
        stub.write_text(f'run="$XDG_CACHE_HOME/factory-test-tmp/run-T-$$"\nmkdir -p "$run"\necho x > "$run.log"\n'
                        f'sleep 60 &\necho $! > {pidfile}\nwait\n')
        with mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(cache)}):
            ok, detail = selfcheck.check_suite(["sh", str(stub)], timeout=2)
        self.assertFalse(ok)
        self.assertIn("longer than 2 s", detail)
        self.assertEqual(sorted(x.name for x in base.iterdir()), ["run-other-1"])
        gpid = int(pidfile.read_text())
        time.sleep(0.2)
        stat = Path(f"/proc/{gpid}/stat")
        self.assertTrue(not stat.exists() or stat.read_text().split(") ")[1][0] == "Z", "the grandchild still runs")
        self.assertEqual(selfcheck.suite_cmd()[-1], str(selfcheck.REPO / "tests" / "run_suite.sh"))   # no arguments
        self.assertEqual(selfcheck.SUITE_TIMEOUT, 3600)

    def test_service_lines(self):
        units = TMP / "config" / "systemd" / "user"
        units.mkdir(parents=True, exist_ok=True)
        with mock.patch.object(selfcheck, "REPO", ROOT), mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(TMP / "config")}):
            for u, rels in selfcheck.UNIT_SOURCES.items():
                for rel in rels:
                    shutil.copy(ROOT / rel, units / Path(rel).name)
            st = lambda a, sub, res, f="enabled": {"UnitFileState": f, "ActiveState": a, "SubState": sub, "Result": res}
            cases = [("factory-pilot.service", st("active", "running", "success"), True),
                     ("factory-pilot.service", st("inactive", "dead", "success"), True),         # ended cleanly: no work
                     ("factory-pilot.service", st("failed", "failed", "exit-code"), False),
                     ("factory-pilot.service", st("activating", "auto-restart", "exit-code"), False),
                     ("factory-pilot.service", st("inactive", "dead", "success", "disabled"), False),
                     ("factory-pilot.service", st("inactive", "dead", "exit-code"), False),
                     ("factory-cp.service", st("active", "running", "success"), True),
                     ("factory-cp.service", st("inactive", "dead", "success"), False),
                     ("factory-oversight.timer", st("active", "waiting", "success"), True)]
            for unit, state, expect in cases:
                state = dict(state, ExecMainStartTimestamp="Thu 2026-10-30 10:00:00 CET", ExecMainStatus="0")
                with self.subTest(unit=unit, state=state), mock.patch.object(selfcheck, "unit_show", lambda u, s=state: s):
                    ok, detail = selfcheck.check_service(unit)
                    self.assertEqual(ok, expect, detail)
                    self.assertIn(f"SubState={state['SubState']}", detail)
            idle = st("inactive", "dead", "success")
            for extra, note in (({"ExecMainStartTimestamp": "", "ExecMainStatus": "0"}, "never ran"),
                                ({"ExecMainStartTimestamp": "Thu 2026-10-30 10:00:00 CET", "ExecMainStatus": "4"}, "ended 4 (second pilot)")):
                with self.subTest(note=note), mock.patch.object(selfcheck, "unit_show", lambda u, s=dict(idle, **extra): s):
                    ok, detail = selfcheck.check_service("factory-pilot.service")
                    self.assertTrue(ok, detail)   # idle is fine, and the line says how
                    self.assertIn(note, detail)
            good = st("active", "running", "success")
            with mock.patch.object(selfcheck, "unit_show", lambda u: good):
                (units / "factory-pilot.service").write_text("[Service]\nExecStart=/bin/true\n")   # a stale installed copy
                ok, detail = selfcheck.check_service("factory-pilot.service")
                self.assertFalse(ok)
                self.assertIn("installed copy differs", detail)
                (units / "factory-oversight.service").unlink()
                ok, detail = selfcheck.check_service("factory-oversight.timer")
                self.assertFalse(ok)
                self.assertIn("factory-oversight.service not installed", detail)

    def test_quick_skips_suite_and_services_and_exit_code(self):
        names = [n for n, fn in selfcheck.checks(pack, quick=True) if fn is None]
        self.assertEqual(names, ["suite"] + [f"service {u}" for u in selfcheck.SERVICES])
        self.assertTrue(all(fn is not None for _, fn in selfcheck.checks(pack, quick=False)))
        good = [("a", lambda: (True, "fine")), ("b", None)]
        with mock.patch.object(selfcheck, "checks", lambda p, q: good), redirect_stdout(io.StringIO()) as o:
            self.assertEqual(selfcheck.main(pack, quick=True), 0)
        self.assertIn("SKIP b: --quick", o.getvalue())
        bad = [("a", lambda: (True, "fine")), ("c", lambda: 1 / 0)]   # a check that raises fails
        with mock.patch.object(selfcheck, "checks", lambda p, q: bad), redirect_stdout(io.StringIO()) as o:
            self.assertEqual(selfcheck.main(pack), 1)
        self.assertIn("FAIL c: ZeroDivisionError", o.getvalue())

    def test_cli_selfcheck_is_read_only(self):
        self.write_spec(spec_html(self.parts()))
        before = (db.DB_PATH.stat().st_mtime_ns, self.con.execute("SELECT COUNT(*) FROM events").fetchone()[0])
        with redirect_stdout(io.StringIO()) as o:
            rc = cli.main(["selfcheck", "--quick"])
        lines = o.getvalue().splitlines()
        self.assertIn(rc, (0, 1))
        self.assertTrue(any(l.startswith("PASS spec parts") for l in lines), lines)
        self.assertTrue(any(l.startswith("SKIP suite") for l in lines))
        self.assertTrue(lines[-1].startswith("selfcheck --quick:"))
        self.assertEqual(before, (db.DB_PATH.stat().st_mtime_ns, self.con.execute("SELECT COUNT(*) FROM events").fetchone()[0]))
        with mock.patch.dict(os.environ, {"FACTORY_CHANNEL": "web"}), redirect_stdout(io.StringIO()) as o:
            self.assertEqual(cli.main(["selfcheck"]), 4)   # not a control-plane command
        self.assertIn("refused", o.getvalue())


class PilotUnit(unittest.TestCase):
    UNIT = ROOT / "systemd" / "factory-pilot.service"

    def test_unit_runs_the_pilot_with_an_absolute_state(self):
        text = self.UNIT.read_text()
        self.assertRegex(text, r"(?m)^SuccessExitStatus=2 4$")
        self.assertRegex(text, r"(?m)^StartLimitIntervalSec=1h$")
        self.assertRegex(text, r"(?m)^StartLimitBurst=5$")
        self.assertRegex(text, r"(?m)^Environment=FACTORY_STATE=(/|%h/)\S+$")
        self.assertRegex(text, r"(?m)^ExecStart=(/|%h/)\S+/factory pilot\b")
        self.assertRegex(text, r"(?m)^Restart=on-failure$")
        self.assertRegex(text, r"(?m)^WantedBy=default.target$")
        self.assertIn("--source factory-pilot.service", text)

    @unittest.skipUnless(shutil.which("systemd-analyze") and Path("/run/systemd/system").exists(), "systemd does not run on this machine")
    def test_unit_verifies(self):
        r = subprocess.run(["systemd-analyze", "--user", "verify", str(self.UNIT)], capture_output=True, text=True, timeout=60,
                           env=needs.installed(TMP / "home"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(self.UNIT.name, r.stderr)   # no warning about this unit


def point(con, pid="m-proj", options=("yes", "no")):
    if not con.execute("SELECT 1 FROM projects WHERE id=?", (pid,)).fetchone():
        cli.cmd_project(con, pid, pid, "labM", "0-question", "exploratory", "charter")
    return con.execute("INSERT INTO records(project, kind, stage, body, writer, created) VALUES(?,?,?,?,?,?)",
                       (pid, "interaction_point", "0-question", json.dumps({"type": "decision", "short": "q", "question": "q?",
                                                                            "options": list(options)}), "runner", time.time())).lastrowid


class OwnerMinutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.connect()

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {})
        self.env.start()
        self.addCleanup(self.env.stop)
        for k in ("FACTORY_CHANNEL", "CLAUDECODE", "FACTORY_RUN_ID", "FACTORY_AGENT"):
            os.environ.pop(k, None)
        runner.STOP.unlink(missing_ok=True)

    def actions(self, since, kind="owner_action"):
        return [json.loads(e["body"]) for e in self.con.execute("SELECT body FROM events WHERE kind=? AND id>? ORDER BY id", (kind, since))]

    def last_event(self):
        return self.con.execute("SELECT COALESCE(MAX(id), 0) FROM events").fetchone()[0]

    def quiet(self, argv):
        with redirect_stdout(io.StringIO()):
            return cli.main(argv)

    def test_answer_with_minutes_and_channels(self):
        e0 = self.last_event()
        self.assertEqual(self.quiet(["answer", str(point(self.con)), "yes", "--writer", "owner:cli", "--source", "t", "--minutes", "4.5"]), 0)
        self.assertEqual(self.quiet(["answer", str(point(self.con)), "no", "--writer", "owner, relayed by claude from the chat", "--source", "chat"]), 0)
        os.environ["FACTORY_CHANNEL"] = "web"
        self.assertEqual(self.quiet(["answer", str(point(self.con)), "yes", "--writer", "x", "--request", "req-m1", "--minutes", "2"]), 0)
        self.assertEqual(self.quiet(["answer", str(point(self.con)), "yes", "--writer", "x", "--request", "req-m1"]), 2)   # already: not counted
        os.environ.pop("FACTORY_CHANNEL")
        got = [(a["action"], a["channel"], a["minutes"]) for a in self.actions(e0)]
        self.assertEqual(got, [("answer", "cli", 4.5), ("answer", "relay", None), ("answer", "control plane", 2.0)])
        self.assertEqual(self.actions(e0)[2]["writer"], "owner:web")

    def test_bad_minutes_are_refused_before_anything_applies(self):
        e0 = self.last_event()
        pid = point(self.con)
        for m in ("-1", "481", "nan"):
            with self.subTest(m=m):
                self.assertEqual(self.quiet(["answer", str(pid), "yes", "--writer", "owner:cli", "--source", "t", "--minutes", m]), 4)
        self.assertEqual(json.loads(self.con.execute("SELECT body FROM records WHERE id=?", (pid,)).fetchone()[0]).get("status"), None)
        self.assertEqual(self.actions(e0), [])

    def test_budget_resolve_stop_resume_are_counted(self):
        e0 = self.last_event()
        point(self.con, "m-bud")
        self.assertEqual(self.quiet(["budget", "m-bud", "--sandbox-hours", "2", "--source", "owner", "--minutes", "1"]), 0)
        fid = self.con.execute("INSERT INTO forecasts(project, statement, probability, resolution_rule, resolver, deadline, created) "
                               "VALUES('m-bud', 's', 0.5, 'r', 'owner', '2026-01-01', 0)").lastrowid
        self.assertEqual(self.quiet(["resolve", str(fid), "1", "--source", "paper", "--minutes", "3"]), 0)
        self.assertEqual(self.quiet(["resolve", str(fid), "0", "--source", "again"]), 4)   # refused: not counted
        self.assertEqual(self.quiet(["stop", "--reason", "test"]), 0)
        self.assertEqual(self.quiet(["resume", "--reason", "test"]), 0)
        got = [(a["action"], a["channel"], a["minutes"]) for a in self.actions(e0)]
        self.assertEqual(got, [("budget", "cli", 1.0), ("resolve", "cli", 3.0), ("stop", "cli", None), ("resume", "cli", None)])

    def test_sign_takes_minutes_and_is_counted(self):
        # sign itself needs a terminal: the parser takes --minutes and a signed checkpoint is counted like the others
        ap_args = ["sign", "m-proj", "0-question", "T01", "approve", "--minutes", "6"]
        e0 = self.last_event()
        with mock.patch.object(cli.gates, "sign", lambda *a, **k: None):
            self.assertEqual(self.quiet(ap_args), 0)
        with mock.patch.object(cli.gates, "sign", mock.Mock(side_effect=SystemExit("not confirmed"))):
            with self.assertRaises(SystemExit):
                self.quiet(ap_args)
        self.assertEqual([(a["action"], a["minutes"], a["ref"]) for a in self.actions(e0)], [("sign", 6.0, "0-question T01 approve")])

    def test_channel_rules(self):
        self.assertEqual(owner_actions.channel("owner:cli"), "cli")
        self.assertEqual(owner_actions.channel("owner-via-dashboard, relayed by claude"), "relay")
        os.environ["CLAUDECODE"] = "1"
        self.assertEqual(owner_actions.channel("owner:cli"), "relay")
        os.environ["FACTORY_CHANNEL"] = "web"
        self.assertEqual(owner_actions.channel("anything"), "control plane")
        self.assertTrue(owner_actions.is_owner("owner, relayed by claude"))
        for w in ("owner", "Owner:cli", "owner relayed"):
            self.assertTrue(owner_actions.is_owner(w), w)
        for w in ("builder (claude)", "operator:claude", "claude-session", "factory-pilot.service", "", None, "ownerless-bot", "owners", "owner-bot"):
            self.assertFalse(owner_actions.is_owner(w), w)

    def test_other_writers_are_operator_actions(self):
        tid = self.con.execute("INSERT INTO tasks(project, type, stage, input, status, created) VALUES('m-proj', 'critic', '0-question', "
                               "'{}', 'failed', 0)").lastrowid
        point(self.con)   # makes the project
        for cc in (False, True):
            with self.subTest(claudecode=cc):
                e0 = self.last_event()
                if cc:
                    os.environ["CLAUDECODE"] = "1"
                self.assertEqual(self.quiet(["task", str(tid), "requeue", "--reason", "r", "--writer", "operator:claude"]), 0)
                self.con.execute("UPDATE tasks SET status='failed' WHERE id=?", (tid,))
                os.environ.pop("CLAUDECODE", None)
                self.assertEqual(self.actions(e0), [])
                self.assertEqual([a["action"] for a in self.actions(e0, "operator_action")], ["task"])
        e0 = self.last_event()
        os.environ["CLAUDECODE"] = "1"
        self.assertEqual(self.quiet(["answer", str(point(self.con)), "yes", "--writer", "owner, relayed by claude", "--source", "chat"]), 0)
        os.environ.pop("CLAUDECODE")
        self.assertEqual([(a["action"], a["channel"]) for a in self.actions(e0)], [("answer", "relay")])
        point(self.con, "m-bud2")
        self.assertEqual(self.quiet(["budget", "m-bud2", "--sandbox-hours", "2", "--source", "b", "--writer", "builder", "--minutes", "10"]), 4)
        self.assertFalse(self.con.execute("SELECT 1 FROM records WHERE project='m-bud2' AND kind='compute_budget'").fetchone())

    def test_pilot_start_by_the_unit_is_an_operator_action(self):
        from factory.core import analysis
        with mock.patch.object(runner, "work_parallel", lambda *a, **k: 0), mock.patch.object(analysis, "ensure_env", lambda *a, **k: {}):
            for writer, kind in (("factory-pilot.service", "operator_action"), ("owner:cli", "owner_action")):
                with self.subTest(writer=writer):
                    e0 = self.last_event()
                    self.assertEqual(self.quiet(["pilot", "--writer", writer, "--source", "factory-pilot.service"]), 0)
                    self.assertEqual([a["action"] for a in self.actions(e0, kind)], ["pilot"])
                    other = "owner_action" if kind == "operator_action" else "operator_action"
                    self.assertEqual(self.actions(e0, other), [])

    def test_decide_with_an_owner_writer_from_a_session_or_an_agent(self):
        n0 = self.con.execute("SELECT COUNT(*) FROM decisions").fetchone()[0]
        argv = lambda w: ["decide", "--text", "p83 decide writer test", "--source", "s", "--writer", w]   # text unique in the shared ledger
        self.assertEqual(self.quiet(argv("owner:cli")), 0)   # the owner's own terminal
        os.environ["CLAUDECODE"] = "1"
        with self.assertRaises(SystemExit) as e:
            self.quiet(argv("owner:cli"))
        self.assertIn("relay", str(e.exception.code))
        self.assertEqual(self.quiet(argv("owner, relayed by claude from the chat")), 0)
        self.assertEqual(self.quiet(argv("builder (claude)")), 0)   # no owner writer: a record of the builder
        os.environ.pop("CLAUDECODE")
        os.environ["FACTORY_RUN_ID"] = "r-agent"
        for w in ("owner:cli", "owner, relayed by claude"):
            with self.assertRaises(SystemExit):
                self.quiet(argv(w))
        os.environ.pop("FACTORY_RUN_ID")
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM decisions").fetchone()[0], n0 + 3)

    def test_a_failing_count_never_changes_the_exit_code(self):
        def boom(*a, **k):
            raise RuntimeError("count broke")
        with mock.patch.object(owner_actions, "count", boom), mock.patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(self.quiet(["stop", "--reason", "test"]), 0)
            self.assertEqual(self.quiet(["resume", "--reason", "test"]), 0)
        self.assertIn("count broke", err.getvalue())

    def test_digest_shows_minutes_stated_and_actions_per_week(self):
        con = db.connect(TMP / "digest.sqlite")
        self.assertEqual(digest.owner_time_lines(con, time.time()), ["- no owner actions recorded yet"])
        wk = lambda t: time.strftime("%G-W%V", time.localtime(t))
        t1, t2 = time.mktime((2026, 10, 19, 12, 0, 0, 0, 0, -1)), time.mktime((2026, 10, 27, 12, 0, 0, 0, 0, -1))
        rows = [(t1, "answer", "cli", 5), (t1, "sign", "cli", None), (t2, "answer", "relay", 2.5), (t2, "stop", "control plane", None),
                (t2 + 3600 * 5, "answer", "cli", 10)]   # five hours later: the time between events is never minutes
        for t, a, ch, m in rows:
            con.execute("INSERT INTO events(project, kind, body, created) VALUES(NULL, 'owner_action', ?, ?)",
                        (json.dumps({"action": a, "channel": ch, "minutes": m}), t))
        for t in (t2, t2 + 60):
            con.execute("INSERT INTO events(project, kind, body, created) VALUES(NULL, 'operator_action', ?, ?)",
                        (json.dumps({"action": "task", "channel": "relay", "minutes": None}), t))
        lines = digest.owner_time_lines(con, t2 + 86400)
        self.assertIn(f"| {wk(t1)} | 2 | 2 | 0 | 0 | 1 | 5 | 0 |", lines)
        self.assertIn(f"| {wk(t2)} | 3 | 1 | 1 | 1 | 2 | 12.5 | 2 |", lines)
        (TMP / "digest-state").mkdir()
        path = digest.write(con, pack, now=t2 + 86400, state=TMP / "digest-state")
        self.assertIn("## Owner time (per week)", path.read_text())


class OperationsPage(unittest.TestCase):
    def test_the_page_names_the_commands_and_limits(self):
        for page, words in {"OPERATIONS": ("factory selfcheck", "factory-pilot.service", "accepted-findings.json", "25 GB", "4 GB", "--minutes",
                                           "threat model", "does not hold against a same-user shell", "A copy to another disk is your job"),
                            "INSTALL": ("loginctl enable-linger", "DISABLE_AUTOUPDATER", "factory freeze-claude"),
                            "COSTS": ("FACTORY_DAILY_USD", "No limit is on until you set it")}.items():
            text = (ROOT / "docs" / f"{page}.md").read_text()
            for word in words:
                self.assertIn(word, text, page)


if __name__ == "__main__":
    unittest.main()
