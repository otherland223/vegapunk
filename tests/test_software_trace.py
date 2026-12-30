"""The software factory's own system requirements (docs/requirements/software-factory.sdoc) are traced with StrictDoc:
the export succeeds, every requirement is cited by an implementation relation, and every requirement verified by
test is cited by a test. Run: python3 -m unittest tests.test_software_trace"""
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "requirements" / "software-factory.sdoc"
REL = re.compile(r"@relation\(([^)]*)\)")


def relations(*folders):
    """{requirement: {file: how many markers}}"""
    out = {}
    for f in (f for folder in folders for kind in ("*.py", "*.ts") for f in (ROOT / folder).rglob(kind)):
        for m in REL.finditer(f.read_text(errors="replace")):
            for uid in (x.strip() for x in m.group(1).split(",")):
                if uid.startswith("SF-"):
                    files, name = out.setdefault(uid, {}), str(f.relative_to(ROOT))
                    files[name] = files.get(name, 0) + ("range_end" not in m.group(1))
    return out


class SystemTrace(unittest.TestCase):
    def test_every_requirement_is_traced(self):
        """@relation(SF-TRC-004, scope=function)"""
        wrong = [f"{f.relative_to(ROOT)}: {m.group(0)}" for f in (ROOT / "cp").rglob("*.ts") if "node_modules" not in f.parts
                 for m in REL.finditer(f.read_text(errors="replace")) if "scope=function" in m.group(0)]
        self.assertEqual(wrong, [], "StrictDoc knows functions only in Python: use scope=file, or range_start and range_end")
        text = DOC.read_text()
        uids = re.findall(r"^UID: (SF-[A-Z]+-\d{3})$", text, re.M)
        by_test = set(re.findall(r"^UID: (SF-[A-Z]+-\d{3})\n(?:(?!\[REQUIREMENT\]).)*?^VERIFICATION: TEST$", text, re.M | re.S))
        impl, tests = relations("factory", "cp/lib"), relations("tests", "cp/test")
        self.assertGreater(len(uids), 20)
        self.assertEqual([u for u in uids if u not in impl and u != "SF-TRC-004"], [], "requirements without an implementation relation")
        self.assertEqual([u for u in by_test if u not in tests], [], "test-verified requirements without a test relation")
        stray = sorted((set(impl) | set(tests)) - set(uids))
        self.assertEqual(stray, [], "relations to unknown requirements")

    def test_strictdoc_export(self):
        """Every marker in the code is a link in the pages, counted one by one.
        @relation(SF-TRC-004, scope=function)"""
        exe = shutil.which("strictdoc")
        if not exe:
            self.skipTest("strictdoc not installed")
        out = Path(tempfile.mkdtemp(prefix="sf-trace-"))
        self.addCleanup(shutil.rmtree, out, True)
        p = subprocess.run([exe, "export", "--formats", "html", "--no-parallelization", ".", "--output-dir", str(out)], cwd=ROOT,
                           capture_output=True, text=True, timeout=900)
        self.assertEqual(p.returncode, 0, p.stdout[-2000:] + p.stderr[-2000:])
        self.assertTrue((out / "html" / "source_coverage.html").is_file())
        # StrictDoc skips a marker without a word when it is not at the start of a line, or names a function outside Python
        page = next((out / "html").rglob("software-factory*.html")).read_text()
        links = [(uid, f) for f, uid, _ in set(re.findall(r'_source_files/([^"#]+)\.html#([^"#]+)#([\d#]+)"', page))]
        unread = {(uid, f): (n, links.count((uid, f))) for uid, files in relations("factory", "tests", "cp/lib", "cp/test").items()
                  for f, n in files.items() if links.count((uid, f)) != n}
        self.assertEqual(unread, {}, "markers in the code, and how many of them StrictDoc links")


if __name__ == "__main__":
    unittest.main()
