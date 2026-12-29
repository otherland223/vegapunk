"""The tools behind the checks of this repository: the texts, the parts of the suite and the notes of a release."""
import ast
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import check_docs, notes, parts  # noqa: E401, E402

TEXT = "# List\n\n## 0.2.0, not released yet\n\nTwo.\n\n## 0.1.1, 2026-02-01\n\nOne b.\n\n## 0.1.0, 2026-01-01\n\nOne.\n"


def twice(tree):
    """Functions and classes with the same name in one scope: the later one silently replaces the earlier one."""
    out = []
    for scope in ast.walk(tree):
        seen = {}
        for n in getattr(scope, "body", []) if isinstance(scope, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) else []:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if n.name in seen and not n.decorator_list:
                    out.append(f"{n.name} in lines {seen[n.name]} and {n.lineno}")
                seen[n.name] = n.lineno
    return out


class Tools(unittest.TestCase):
    def test_no_name_is_defined_twice(self):
        self.assertEqual(twice(ast.parse("def a(): 1\nclass B:\n  def c(self): 1\n  def c(self): 2\ndef a(): 2")), ["a in lines 1 and 5", "c in lines 3 and 4"])
        files = check_docs.tracked("*.py")
        self.assertGreater(len(files), 50)
        self.assertEqual([f"{p.name}: {t}" for p in files for t in twice(ast.parse(p.read_bytes()))], [])

    def test_private_shapes_are_found_and_neutral_ones_are_not(self):
        home = "/home/"   # put together here, so that this file passes its own check
        for bad in (home + "anna/x", "a.b@" + "mail.com", "see D-" + "024", "PHASE4-" + "LOG item 3", "DATA-READERS-" + "PLAN", "docs/" + "review/x",
                    "task " + "1416"):
            self.assertTrue(check_docs.PRIVATE.search(bad), bad)
        for good in (home + "trial", "~/.local/bin", "t@t", "a@example.com", "SF-BLD-001", "/home/**", "card A01", "labT-t36", "#A30a1b", "0xC41"):
            self.assertFalse(check_docs.PRIVATE.search(good), good)

    def test_every_module_is_in_exactly_one_part(self):
        mods = [p.stem for p in HERE.glob("test_*.py")]
        for n in (1, 4, 7):
            got = parts.split(mods, n)
            self.assertEqual(len(got), n)
            self.assertEqual(sorted(m for g in got for m in g), sorted(mods))
        self.assertEqual(set(parts.SECONDS) - set(mods), set())   # no time for a module that is gone

    def test_notes_take_the_versions_since_the_last_release_and_need_a_date(self):
        self.assertEqual(notes.notes("v0.1.0", "", TEXT), "One.")
        self.assertEqual(notes.notes("v0.1.1", "v0.1.0", TEXT), "One b.")
        both = notes.notes("v0.2.0", "v0.1.0", TEXT, dry=True)
        self.assertTrue(both.startswith("Two.") and "One b." in both and not both.endswith("One."))
        with self.assertRaises(SystemExit) as e:
            notes.notes("v0.2.0", "v0.1.1", TEXT)
        self.assertIn("no date", str(e.exception.code))


if __name__ == "__main__":
    unittest.main()
