"""Driver for tests/test_software.py: runs the software lifecycle in its own process (own FACTORY_STATE and
FACTORY_PACK, fake claude first on PATH), so nothing leaks into other test modules.
Usage: python3 tests/sw_driver.py <tmp dir>"""
import json, os, sys
from pathlib import Path

TMP = Path(sys.argv[1])
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from factory.core import db, runner  # noqa: E402
from factory.packs.software import pack  # noqa: E402
from factory import cli  # noqa: E402

pack.flow.NEW = False   # the way before: a project goes from stage to stage

def drive(con, limit=120):
    for _ in range(limit):
        if not runner.work(con, pack, max_tasks=1):
            runner.tick(con, pack)
            if not con.execute("SELECT 1 FROM tasks WHERE status='queued'").fetchone():
                return


charter = TMP / "charter.md"
charter.write_text("# Lab T\nBuild an adder service in TypeScript.\n")
os.environ["FAKE_SW"] = "revise_design,break_impl"
assert cli.main(["lab", "labT", "--title", "Lab T", "--charter-file", str(charter), "--judge-level", "4"]) in (0, None)
con = db.connect()
drive(con)
# the tests stage again: a new test in the middle of a file (the ids of the others stay)
os.environ["FAKE_SW"] = "middle_test"
with con:
    con.execute("UPDATE projects SET status='active' WHERE id='labT-s01'")
    pack.reopen(con, con.execute("SELECT * FROM projects WHERE id='labT-s01'").fetchone(), "2-tests", None, {"why": "one more test"}, owner=True)
drive(con)
# a later implementer that writes to a frozen test file
os.environ["FAKE_SW"] = "touch_tests"
con.execute("UPDATE projects SET status='active' WHERE id='labT-s01'")
con.execute("INSERT INTO tasks(project, type, stage, input, created_by, created) VALUES(?,?,?,?,?,?)",
            ("labT-s01", "implement", "3-build", json.dumps({"wp_index": "all", "round": 9}), "frozen test", 1e12))
runner.work(con, pack, max_tasks=1, project="labT-s01")
print("driver done")
