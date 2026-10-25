import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
GUARD = Path(__file__).resolve().parents[1] / "factory/core/hooks/guard.py"

def g(tool, inp, wt, rs):
    env = dict(os.environ, FACTORY_TOOLS=json.dumps(["Read","Write","Edit","MultiEdit","NotebookEdit","Glob","Grep","WebSearch","WebFetch"]), FACTORY_WORKTREE=str(wt), FACTORY_SCOPE="[]", FACTORY_READ_SCOPE=json.dumps(rs),
               FACTORY_STOP="/nonexistent", FACTORY_CANARY=str(Path(wt) / "c.log"))
    return subprocess.run([sys.executable, "-I", str(GUARD)], input=json.dumps({"tool_name": tool, "tool_input": inp}),
                          capture_output=True, text=True, env=env).returncode

class T(unittest.TestCase):
    def test_c4_unprimed_cannot_read_canary(self):
        wt = Path(tempfile.mkdtemp())
        (wt / "docs").mkdir(); (wt / "docs/prereg.md").write_text("x"); (wt / "CANARY.md").write_text("canary")
        rs = ["docs/prereg.md"]
        self.assertEqual(g("Read", {"file_path": "docs/prereg.md"}, wt, rs), 0)
        blocked = [("Read", {"file_path": "CANARY.md"}), ("Read", {"file_path": str(wt / "CANARY.md")}),
                   ("Read", {"file_path": "docs/../CANARY.md"}), ("Read", {"file_path": "/etc/passwd"}),
                   ("Glob", {"pattern": "*"}), ("Grep", {"pattern": "canary"})]
        self.assertEqual([g(t, i, wt, rs) for t, i in blocked], [2] * 6)

if __name__ == "__main__":
    unittest.main()
