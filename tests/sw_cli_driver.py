"""Driver for tests/test_software_cli.py: a Python package with a command, from the charter to the release, in its own process
(own FACTORY_STATE and FACTORY_PACK, fake claude first on PATH). Usage: python3 tests/sw_cli_driver.py <tmp dir>"""
import os, sys
from pathlib import Path

TMP = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, runner  # noqa: E402
from factory.packs.software import pack  # noqa: E402
from factory import cli  # noqa: E402

pack.flow.NEW = False   # the way before: a project goes from stage to stage
(TMP / "charter.md").write_text("# Lab C\nBuild a command that adds two numbers, in Python.\n")
os.environ["FAKE_SW"] = "cli"
assert cli.main(["lab", "labC", "--title", "Lab C", "--charter-file", str(TMP / "charter.md"), "--judge-level", "4"]) in (0, None)
con = db.connect()
for _ in range(120):
    if not runner.work(con, pack, max_tasks=1):
        runner.tick(con, pack)
        if not con.execute("SELECT 1 FROM tasks WHERE status='queued'").fetchone():
            break
