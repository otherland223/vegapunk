"""D-045: agent runs use a frozen copy of the pinned Claude Code, so an update of the owner's own Claude Code never
stops the factory.

Run: python3 -m unittest tests.test_frozenbin  (from the repo root)
"""
import os, sys, tempfile, unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="factory-fb-"))
os.environ["FACTORY_STATE"] = str(TMP / "state")
FAKE = Path(__file__).resolve().parent / "fake_claude"
os.environ["PATH"] = f"{FAKE}:{os.environ['PATH']}"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, runner  # noqa: E402


class FrozenBin(unittest.TestCase):
    def setUp(self):
        os.environ.pop("FACTORY_CLAUDE_BIN", None)
        frozen = db.STATE / "claude" / runner.CLAUDE_VERSION / "claude"
        if frozen.exists():
            frozen.chmod(0o755)
            frozen.unlink()

    def test_without_a_frozen_copy_the_path_claude_is_used(self):
        self.assertEqual(runner.claude_bin(), "claude")

    def test_freeze_copies_read_only_and_the_runner_uses_the_copy(self):
        src = TMP / "versions" / runner.CLAUDE_VERSION
        src.parent.mkdir(parents=True, exist_ok=True)
        src.write_text("#!/bin/sh\necho '%s (Claude Code)'\n" % runner.CLAUDE_VERSION)
        src.chmod(0o755)
        path, sha = runner.freeze_claude(runner.CLAUDE_VERSION, source=src)
        self.assertEqual(runner.claude_bin(), path)
        self.assertEqual(len(sha), 64)
        self.assertFalse(os.access(path, os.W_OK))   # read-only
        src.write_text("#!/bin/sh\necho 'changed'\n")   # the owner's install moves on: the frozen copy stays
        self.assertIn(runner.CLAUDE_VERSION, Path(path).read_text())

    def test_freeze_refuses_another_version_and_a_missing_source(self):
        with self.assertRaisesRegex(ValueError, "not the pinned"):
            runner.freeze_claude("9.9.999")
        with self.assertRaisesRegex(ValueError, "no Claude Code binary"):
            runner.freeze_claude(runner.CLAUDE_VERSION, source=TMP / "nope")

    def test_override_for_the_isolation_check_of_a_new_version(self):
        os.environ["FACTORY_CLAUDE_BIN"] = "/opt/x/claude"
        self.addCleanup(os.environ.pop, "FACTORY_CLAUDE_BIN", None)
        self.assertEqual(runner.claude_bin(), "/opt/x/claude")


if __name__ == "__main__":
    unittest.main()
